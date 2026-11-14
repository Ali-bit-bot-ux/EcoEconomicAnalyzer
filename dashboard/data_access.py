"""Single place for dashboard data loading and regional slicing."""

import datetime
import json

import numpy as np
import pandas as pd
import streamlit as st

from config.settings import CURRENT_YEAR, PROCESSED_DIR


@st.cache_data(ttl=10)
def load_data():
    """Load all processed parquet files once per rerun."""
    data = {}

    files = {
        "economics": PROCESSED_DIR / "economics.parquet",
        "phenoshift": PROCESSED_DIR / "phenoshift.parquet",
        "phenological_norm": PROCESSED_DIR / "phenological_norm.parquet",
        "ndvi_current": PROCESSED_DIR / f"ndvi_current_{CURRENT_YEAR}.parquet",
        "ndvi_baseline_regions": PROCESSED_DIR / "ndvi_baseline_regions.parquet",
        "phenological_norm_regions": PROCESSED_DIR / "phenological_norm_regions.parquet",
        "phenoshift_regions": PROCESSED_DIR / "phenoshift_regions.parquet",
        "hydroborder": PROCESSED_DIR / "hydroborder.parquet",
        "hydroborder_regions": PROCESSED_DIR / "hydroborder_regions.parquet",
        "silos": PROCESSED_DIR / "silos.parquet",
        "agricontagion_nodes": PROCESSED_DIR / "agricontagion.parquet",
        "vuln_map": PROCESSED_DIR / "vuln_map.parquet",
        "vuln_map_regions": PROCESSED_DIR / "vuln_map_regions.parquet",
        "backtest_2021": PROCESSED_DIR / "backtest_2021_regions.parquet",
        "backtest_2021_summary": PROCESSED_DIR / "backtest_2021_summary.parquet",
    }

    for key, path in files.items():
        data[key] = pd.read_parquet(path) if path.exists() else None

    causality_path = PROCESSED_DIR / "causality_report.json"
    if causality_path.exists():
        with open(causality_path, encoding="utf-8") as f:
            data["causality"] = json.load(f)
    else:
        data["causality"] = None

    return data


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
