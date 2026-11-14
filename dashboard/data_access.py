"""Single place for dashboard data loading, schema checks and regional slicing."""

import datetime
import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from config.settings import CURRENT_YEAR, PROCESSED_DIR

DATA_FILES = {
    "economics": "economics.parquet",
    "phenoshift": "phenoshift.parquet",
    "phenological_norm": "phenological_norm.parquet",
    "ndvi_current": f"ndvi_current_{CURRENT_YEAR}.parquet",
    "ndvi_baseline_regions": "ndvi_baseline_regions.parquet",
    "phenological_norm_regions": "phenological_norm_regions.parquet",
    "phenoshift_regions": "phenoshift_regions.parquet",
    "hydroborder": "hydroborder.parquet",
    "hydroborder_regions": "hydroborder_regions.parquet",
    "vuln_map_regions": "vuln_map_regions.parquet",
    "backtest_2021": "backtest_2021_regions.parquet",
}

# Only the columns the dashboard actually reads; extra columns are allowed.
REQUIRED_COLUMNS = {
    "economics": {"year", "wheat_price_usd_t", "grain_prod_mt"},
    "phenoshift": {"year", "psi"},
    "phenological_norm": {"doy", "ndvi_mean", "ndvi_upper", "ndvi_lower"},
    "ndvi_current": {"doy", "ndvi"},
    "ndvi_baseline_regions": {"region_id", "year", "doy", "ndvi"},
    "phenological_norm_regions": {"region_id", "doy", "ndvi_mean", "ndvi_upper", "ndvi_lower"},
    "phenoshift_regions": {"region_id", "year", "psi"},
    "hydroborder": {"date", "basin"},
    "hydroborder_regions": {"region_id", "date", "basin", "smai"},
    "vuln_map_regions": {"region_id", "name", "lat", "lon", "area_ha",
                         "nearest_elevator_km", "vuln_score", "risk_level"},
    "backtest_2021": {"region_id", "date", "smai"},
}


def read_processed(processed_dir: Path) -> dict:
    """Read processed files; frames that fail to load or miss columns become None.

    Problems are reported in data["schema_issues"] so the UI can name the file
    instead of failing later inside a tab.
    """
    data, issues = {}, []

    for key, filename in DATA_FILES.items():
        path = Path(processed_dir) / filename
        data[key] = None
        if not path.exists():
            continue
        try:
            df = pd.read_parquet(path)
        except Exception as e:
            issues.append({"key": key, "file": filename, "error": f"{type(e).__name__}: {e}", "missing": []})
            continue
        missing = sorted(REQUIRED_COLUMNS.get(key, set()) - set(df.columns))
        if missing:
            issues.append({"key": key, "file": filename, "error": None, "missing": missing})
            continue
        data[key] = df

    causality_path = Path(processed_dir) / "causality_report.json"
    data["causality"] = None
    if causality_path.exists():
        try:
            with open(causality_path, encoding="utf-8") as f:
                data["causality"] = json.load(f)
        except (OSError, json.JSONDecodeError) as e:
            issues.append({"key": "causality", "file": causality_path.name,
                           "error": f"{type(e).__name__}: {e}", "missing": []})

    data["schema_issues"] = issues
    return data


@st.cache_data(ttl=10)
def load_data():
    """Load all processed data once per rerun."""
    return read_processed(PROCESSED_DIR)


@st.cache_data(ttl=300)
def load_ndvi_timeseries():
    """Legacy SKO NDVI archive used only when regional baseline lacks the selected year."""
    path = PROCESSED_DIR / "ndvi_timeseries.parquet"
    if not path.exists():
        return None
    try:
        return pd.read_parquet(path)
    except Exception:
        return None


def region_frame(frame, region_key: str):
    """Return one region's rows without mutating the cached source frame."""
    if frame is None or "region_id" not in frame.columns:
        return None
    selected = frame[frame["region_id"] == region_key].copy()
    return selected.drop(columns=["region_id"]) if not selected.empty else None


def get_demo_data():
    """Deterministic fallback used only when regional files are unavailable."""
    current_year = datetime.datetime.now().year
    years = list(range(2015, current_year + 1))
    doy_range = list(range(120, 281))

    norm_ndvi = [0.15 + 0.55 * np.sin(np.pi * (d - 120) / 160) for d in doy_range]
    norm_std = [0.06 + 0.02 * np.sin(np.pi * (d - 120) / 160) for d in doy_range]

    base_psi = [-0.3, 0.2, 1.1, -0.4, 0.5, -0.2, -3.2, 0.8, -2.1, -1.1]
    extra = len(years) - len(base_psi)
    if extra > 0:
        recent_psi = [-0.35, -1.25][:extra]
        while len(recent_psi) < extra:
            recent_psi.append(-1.1)
        psi_values = base_psi + recent_psi
    else:
        psi_values = base_psi[:len(years)]

    base_prices = [153, 148, 152, 168, 172, 175, 310, 290, 248, 220]
    base_prod = [18.6, 18.0, 22.7, 19.6, 20.6, 20.0, 14.2, 22.8, 15.8, 19.2]
    if extra > 0:
        recent_prices = [232, 246][:extra]
        recent_prod = [18.5, 17.9][:extra]
        while len(recent_prices) < extra:
            recent_prices.append(235)
            recent_prod.append(18.0)
        prices = base_prices + recent_prices
        prods = base_prod + recent_prod
    else:
        prices = base_prices[:len(years)]
        prods = base_prod[:len(years)]

    smap_dates = pd.date_range("2015-01-01", f"{current_year}-12-31", freq="W")
    rng = np.random.default_rng(42)

    return {
        "psi_series": pd.DataFrame({
            "year": years,
            "psi": psi_values,
            "risk": [
                "LOW" if abs(p) <= 1.0 else ("HIGH_EARLY" if p > 0 else "HIGH_LATE")
                for p in psi_values
            ],
            "delay_days": [round(p * (-3.5)) for p in psi_values],
        }),
        "norm": pd.DataFrame({
            "doy": doy_range,
            "ndvi_mean": norm_ndvi,
            "ndvi_std": norm_std,
            "ndvi_upper": [m + s for m, s in zip(norm_ndvi, norm_std)],
            "ndvi_lower": [m - s for m, s in zip(norm_ndvi, norm_std)],
        }),
        "ndvi_current": pd.DataFrame({
            "doy": doy_range,
            "ndvi": [
                max(0, m - 0.08 * np.sin(np.pi * (d - 140) / 100) - 0.03)
                for d, m in zip(doy_range, norm_ndvi)
            ],
        }),
        "economics": pd.DataFrame({
            "year": years,
            "wheat_price_usd_t": prices,
            "grain_prod_mt": prods,
        }),
        "smap_demo": pd.concat([
            pd.DataFrame({
                "date": smap_dates,
                "smai": rng.normal(mean, 0.75, size=len(smap_dates)),
                "basin": b,
            })
            for b, mean in [("tobol", -0.2), ("ishim", 0.05), ("nura", -0.35)]
        ], ignore_index=True),
    }
