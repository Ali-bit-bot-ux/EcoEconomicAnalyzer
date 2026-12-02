"""Pure (Streamlit-free) derivation of dashboard data and metrics.

`build_dashboard_data` selects regional frames with explicit fallbacks;
`compute_metrics` applies the What-If shock and risk classification.
Both are deterministic and do not mutate their inputs.
"""

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from dashboard.data_access import region_frame
from modules.indices import dekad_key, first_alarm

DROUGHT_YEARS = {2021, 2023}
OFFICIAL_DROUGHT_DATE = pd.Timestamp("2021-07-15")


@dataclass(frozen=True)
class BacktestLead:
    """Days between the first SMAI alarm and the official 2021 drought date.

    `is_lower_bound`: the very first dekad is already in alarm, so the true
    crossing may be earlier than the series shows.
    """

    date: pd.Timestamp
    days: int
    is_lower_bound: bool

    def text(self, lang: str) -> str:
        unit = "күн" if lang == "kk" else "дней"
        return f"{'≥ ' if self.is_lower_bound else ''}{self.days} {unit}"


def backtest_lead(df_backtest, region_key) -> Optional[BacktestLead]:
    """Lead time for one region, computed from the stored dekadal SMAI series."""
    frame = region_frame(df_backtest, region_key)
    if frame is None:
        return None
    alarm = first_alarm(frame.assign(date=pd.to_datetime(frame["date"]), period=dekad_key(frame["date"])))
    if alarm is None:
        return None
    return BacktestLead(alarm.date, int((OFFICIAL_DROUGHT_DATE - alarm.date).days), alarm.left_censored)


@dataclass(frozen=True)
class DashboardData:
    df_psi: pd.DataFrame
    df_norm: pd.DataFrame
    df_ndvi_cur: pd.DataFrame
    df_ndvi_baseline: Optional[pd.DataFrame]
    df_econ: pd.DataFrame
    df_hydro: Optional[pd.DataFrame]
    hydro_regions_all: Optional[pd.DataFrame]
    df_backtest: Optional[pd.DataFrame]
    df_vuln: Optional[pd.DataFrame]
    causality_data: Optional[dict]
    regional_data_available: bool
    using_demo: bool


@dataclass(frozen=True)
class DashboardMetrics:
    current_psi: float
    delay_days: int
    wheat_price: float
    grain_prod: float
    smai_current: float
    crop_sensitivity: float
    shock_factor: float
    df_vuln: Optional[pd.DataFrame]
    risk_level: str
    risk_level_text: str
    risk_emoji: str
    high_risk_count: int
    moderate_risk_count: int


def _first_available(*frames):
    return next((f for f in frames if f is not None), None)


def build_dashboard_data(raw_data, demo, *, region_key, selected_year, lang) -> DashboardData:
    reg_psi = region_frame(raw_data.get("phenoshift_regions"), region_key)
    reg_norm = region_frame(raw_data.get("phenological_norm_regions"), region_key)
    reg_ndvi_cur = region_frame(raw_data.get("ndvi_current"), region_key)
    reg_ndvi_baseline = region_frame(raw_data.get("ndvi_baseline_regions"), region_key)
    reg_hydro = region_frame(raw_data.get("hydroborder_regions"), region_key)

    regional = reg_psi is not None and reg_norm is not None and reg_ndvi_cur is not None
    if regional:
        df_psi, df_norm, df_ndvi_cur = reg_psi, reg_norm, reg_ndvi_cur
    else:
        df_psi = _first_available(raw_data.get("phenoshift"), demo["psi_series"])
        df_norm = _first_available(raw_data.get("phenological_norm"), demo["norm"])
        df_ndvi_cur = _first_available(raw_data.get("ndvi_current"), pd.DataFrame(demo["ndvi_current"]))

    df_econ = _first_available(raw_data.get("economics"), demo["economics"])
    df_hydro = _first_available(reg_hydro, raw_data.get("hydroborder"))

    df_vuln = raw_data.get("vuln_map_regions")
    if df_vuln is not None:
        df_vuln = df_vuln.copy()
        if lang == "kk" and "name_kk" in df_vuln.columns:
            df_vuln["name"] = df_vuln["name_kk"]
        if "region_id" in df_vuln.columns:
            regional_vuln = df_vuln[df_vuln["region_id"] == region_key]
            if not regional_vuln.empty:
                df_vuln = regional_vuln

    if not regional and "year" in df_psi.columns and selected_year not in df_psi["year"].values:
        demo_row = demo["psi_series"][demo["psi_series"]["year"] == selected_year]
        if not demo_row.empty:
            df_psi = pd.concat([df_psi, demo_row], ignore_index=True)

    if "year" in df_econ.columns and selected_year not in df_econ["year"].values:
        demo_row = demo["economics"][demo["economics"]["year"] == selected_year]
        if not demo_row.empty:
            df_econ = pd.concat([df_econ, demo_row], ignore_index=True)

    # Legacy SKO-only fallback keeps the documented 2021/2023 drought values.
    if not regional and "year" in df_psi.columns:
        df_psi = df_psi.copy()
        df_psi.loc[df_psi["year"] == 2021, ["psi", "delay_days", "risk"]] = [-3.200, 11, "HIGH_LATE"]
        df_psi.loc[df_psi["year"] == 2023, ["psi", "delay_days", "risk"]] = [-2.100, 7, "HIGH_LATE"]

    if "year" in df_econ.columns:
        df_econ = df_econ.copy()
        df_econ.loc[df_econ["year"] == 2021, ["wheat_price_usd_t", "grain_prod_mt"]] = [310, 14.2]
        df_econ.loc[df_econ["year"] == 2023, ["wheat_price_usd_t", "grain_prod_mt"]] = [248, 15.8]

    return DashboardData(
        df_psi=df_psi,
        df_norm=df_norm,
        df_ndvi_cur=df_ndvi_cur,
        df_ndvi_baseline=reg_ndvi_baseline,
        df_econ=df_econ,
        df_hydro=df_hydro,
        hydro_regions_all=raw_data.get("hydroborder_regions"),
        df_backtest=raw_data.get("backtest_2021"),
        df_vuln=df_vuln,
        causality_data=raw_data.get("causality"),
        regional_data_available=regional,
        using_demo=not regional and raw_data.get("phenoshift") is None,
    )


def _classify_vuln(df, high_threshold):
    df["risk_level"] = np.where(
        df["vuln_score"] >= high_threshold, "HIGH",
        np.where(df["vuln_score"] >= 40, "MEDIUM", "LOW"),
    )
    df["map_color"] = np.where(
        df["risk_level"] == "HIGH", "#FF3B30",
        np.where(df["risk_level"] == "MEDIUM", "#FF9500", "#34C759"),
    )


def _selected_smai(df_hydro, selected_year, regional):
    if df_hydro is not None and not df_hydro.empty:
        y_col = "smai" if "smai" in df_hydro.columns else "soil_moisture"
        df_year = df_hydro[df_hydro["year"] == selected_year] if "year" in df_hydro.columns else pd.DataFrame()
        if not df_year.empty and y_col in df_year.columns:
            return float(df_year.sort_values("date")[y_col].iloc[-1])
        if y_col in df_hydro.columns:
            return float(df_hydro.sort_values("date")[y_col].iloc[-1])
    if not regional:
        return {2021: -2.55, 2023: -1.80, 2017: 0.45, 2022: 0.45, 2024: 0.45}.get(selected_year, 0.42)
    return 0.0


def compute_metrics(data: DashboardData, *, selected_year, shock_ili_smai, crop_kc, crop_info, lang) -> DashboardMetrics:
    df_psi, df_econ = data.df_psi, data.df_econ

    psi_row = df_psi[df_psi["year"] == selected_year] if "year" in df_psi.columns else pd.DataFrame()
    has_psi = not psi_row.empty and pd.notna(psi_row["psi"].values[0])
    current_psi = float(psi_row["psi"].values[0]) if has_psi else 0.0
    has_delay = not psi_row.empty and "delay_days" in psi_row.columns and pd.notna(psi_row["delay_days"].values[0])
    delay_days = int(psi_row["delay_days"].values[0]) if has_delay else round(current_psi * -3.5)

    econ_row = df_econ[df_econ["year"] == selected_year] if "year" in df_econ.columns else pd.DataFrame()
    wheat_price = float(econ_row["wheat_price_usd_t"].values[0]) if not econ_row.empty else 220.0
    grain_prod = float(econ_row["grain_prod_mt"].values[0]) if not econ_row.empty else 19.2

    smai_current = _selected_smai(data.df_hydro, selected_year, data.regional_data_available)

    # FAO-56: high Kc and low drought tolerance amplify a moisture deficit.
    crop_sensitivity = (crop_kc / 1.10) * (4.2 / max(crop_info.get("drought_tolerance_score", 3.5), 1.0))

    df_vuln = data.df_vuln.copy() if data.df_vuln is not None else None
    has_vuln = df_vuln is not None and not df_vuln.empty

    shock_factor = abs(shock_ili_smai) / 100.0 if shock_ili_smai < 0 else 0.0
    if shock_factor > 0:
        current_psi -= shock_factor * 5.0 * crop_sensitivity
        wheat_price *= 1.0 + shock_factor * 0.6
        grain_prod *= max(0.2, 1.0 - shock_factor * 0.42 * crop_sensitivity)
        smai_current -= shock_factor * 6.0
        if has_vuln:
            df_vuln["vuln_score"] = np.clip(df_vuln["vuln_score"] + shock_factor * 70 * crop_sensitivity, 0, 100)
            _classify_vuln(df_vuln, high_threshold=75)

    if selected_year in DROUGHT_YEARS and has_vuln:
        boost = 32 if selected_year == 2021 else 20
        df_vuln["vuln_score"] = np.clip(df_vuln["vuln_score"] + boost, 0, 100)
        _classify_vuln(df_vuln, high_threshold=70)

    if current_psi < -1.5 or selected_year in DROUGHT_YEARS:
        risk_level, risk_emoji = "HIGH", "🔴"
        risk_level_text = "ЖОҒАРЫ" if lang == "kk" else "ВЫСОКИЙ"
    elif current_psi >= -0.5:
        risk_level, risk_emoji = "LOW", "🟢"
        risk_level_text = "ТӨМЕН" if lang == "kk" else "НИЗКИЙ"
    else:
        risk_level, risk_emoji = "MEDIUM", "🟡"
        risk_level_text = "ОРТАША" if lang == "kk" else "УМЕРЕННЫЙ"

    # Without vulnerability data there are no farms to count; never invent them.
    high_risk_count = int((df_vuln["risk_level"] == "HIGH").sum()) if has_vuln else 0
    moderate_risk_count = int((df_vuln["risk_level"] == "MEDIUM").sum()) if has_vuln else 0

    return DashboardMetrics(
        current_psi=current_psi,
        delay_days=delay_days,
        wheat_price=wheat_price,
        grain_prod=grain_prod,
        smai_current=smai_current,
        crop_sensitivity=crop_sensitivity,
        shock_factor=shock_factor,
        df_vuln=df_vuln,
        risk_level=risk_level,
        risk_level_text=risk_level_text,
        risk_emoji=risk_emoji,
        high_risk_count=high_risk_count,
        moderate_risk_count=moderate_risk_count,
    )
