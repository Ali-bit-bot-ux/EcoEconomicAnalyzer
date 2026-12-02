"""
Daryn - modules/indices.py
==========================
Единое место для формул индексов проекта (чистые numpy/pandas, без ee,
streamlit и config). Функции не изменяют входные данные.

Содержит:
  * SMAI (Soil Moisture Anomaly Index) в двух вариантах:
      - smai_rolling : 90-строчное скользящее среднее и месячная норма
                       (рабочий вариант платформы: m2_hydroborder, build_real_2026);
      - smai_dekadal : декадная норма по научной работе (бэктест 2021).
  * first_alarm      : первая декада с SMAI ниже порога.
  * db_to_linear, calculate_rvi, calculate_radar_psi : радарные индексы.
"""

from dataclasses import dataclass
from typing import Iterable, Optional

import numpy as np
import pandas as pd

# --- Константы SMAI ---------------------------------------------------------
SMAI_STD_FLOOR = 0.01            # нижняя граница sigma (доли объёма), защита от деления на ~0
SMAI_STD_FALLBACK = 0.02         # sigma, если std не определено (один элемент нормы)
MIN_BASELINE_YEARS = 3           # меньше лет нормы для декады -> SMAI = NaN
ALARM_THRESHOLD = -1.5           # порог тревоги бэктеста (z-score)
ROLLING_WINDOW = 90              # окно по умолчанию (СТРОК, не дней)
ROLLING_MIN_PERIODS = 10         # минимум наблюдений в окне
ANOMALY_LABELS = ("SEVERE_DRY", "DRY", "SLIGHTLY_DRY", "WET", "SLIGHTLY_WET")
ANOMALY_DEFAULT = "NORMAL"

DEKADAL_COLUMNS = ["year", "period", "date", "sm", "mu", "sigma", "n_baseline_years", "smai"]


# --- Декады -----------------------------------------------------------------
def dekad_key(dates) -> np.ndarray:
    """
    Ключ декады: месяц*10 + номер декады (1..3), например 15 июня -> 62.

    Дни 1-10 -> 1, 11-20 -> 2, 21-31 -> 3 (31-е число входит в третью декаду).
    Принимает Series, Index или массив дат; возвращает ndarray int64.
    Пропущенные даты (NaT) недопустимы: ValueError.
    """
    index = pd.DatetimeIndex(pd.to_datetime(dates))
    if index.hasnans:
        raise ValueError("dekad_key: даты не должны содержать NaT")
    dekad = np.minimum((index.day.to_numpy() - 1) // 10 + 1, 3)
    return (index.month.to_numpy() * 10 + dekad).astype("int64")


# --- SMAI: декадный вариант (научная работа) --------------------------------
def smai_dekadal(frame: pd.DataFrame, baseline_years: Iterable[int], target_year: int) -> pd.DataFrame:
    """
    SMAI_t = (sm_t - mu) / sigma, где sm_t - среднее влажности за декаду
    года target_year, mu и sigma - среднее и выборочное std (ddof=1) средних
    той же календарной декады по baseline_years; sigma ограничена снизу 0.01.

    Вход: frame с колонками date, soil_moisture (доли объёма, 0..1).
    Строки с NaN в date/soil_moisture игнорируются.
    Если target_year входит в baseline_years - ValueError (утечка данных).
    Если для декады меньше MIN_BASELINE_YEARS лет нормы, smai = NaN.
    Колонка date - ПОСЛЕДНЯЯ дата наблюдений декады (момент, когда среднее
    известно). Возвращает по строке на декаду target_year, по порядку.
    """
    years = {int(y) for y in baseline_years}
    if int(target_year) in years:
        raise ValueError(f"target_year {target_year} входит в baseline_years: утечка данных")
    missing = {"date", "soil_moisture"} - set(frame.columns)
    if missing:
        raise ValueError(f"smai_dekadal: нет колонок {sorted(missing)}")

    data = frame[["date", "soil_moisture"]].dropna().copy()
    if data.empty:
        return pd.DataFrame(columns=DEKADAL_COLUMNS)
    data["date"] = pd.to_datetime(data["date"])
    data["year"] = data["date"].dt.year
    data["period"] = dekad_key(data["date"])
    per = data.groupby(["year", "period"], as_index=False).agg(
        date=("date", "max"), sm=("soil_moisture", "mean")
    )
    stats = (
        per[per["year"].isin(years)]
        .groupby("period")["sm"]
        .agg(mu="mean", sigma="std", n_baseline_years="count")
        .reset_index()
    )
    stats["sigma"] = stats["sigma"].clip(lower=SMAI_STD_FLOOR)
    out = per[per["year"] == int(target_year)].merge(stats, on="period", how="left")
    out["n_baseline_years"] = out["n_baseline_years"].fillna(0).astype("int64")
    out["smai"] = (out["sm"] - out["mu"]) / out["sigma"]
    out.loc[out["n_baseline_years"] < MIN_BASELINE_YEARS, "smai"] = np.nan
    return out.sort_values("period").reset_index(drop=True)[DEKADAL_COLUMNS]


@dataclass(frozen=True)
class Alarm:
    """Первая тревога: date - конец наблюдений декады; left_censored - тревога
    в самой первой оценённой декаде (срок упреждения - лишь нижняя оценка)."""
    date: pd.Timestamp
    period: int
    smai: float
    left_censored: bool


def first_alarm(dekadal: pd.DataFrame, threshold: float = ALARM_THRESHOLD) -> Optional[Alarm]:
    """
    Первая декада с smai < threshold (строгое неравенство) или None.
    Оцениваются только строки с конечным smai, в порядке date.
    left_censored=True, если сработала самая первая оцениваемая декада.
    """
    rows = dekadal[np.isfinite(dekadal["smai"].to_numpy(dtype=float))].sort_values("date")
    hits = rows[rows["smai"] < threshold]
    if hits.empty:
        return None
    hit = hits.iloc[0]
    return Alarm(
        date=pd.Timestamp(hit["date"]),
        period=int(hit["period"]),
        smai=float(hit["smai"]),
        left_censored=bool(hit.name == rows.index[0]),
    )


# --- SMAI: скользящий вариант (рабочий) -------------------------------------
def classify_smai(smai) -> np.ndarray:
    """Уровень аномалии: <-2 SEVERE_DRY, <-1 DRY, <-0.5 SLIGHTLY_DRY,
    >2 WET, >1 SLIGHTLY_WET, иначе NORMAL (NaN -> NORMAL)."""
    s = np.asarray(smai, dtype=float)
    conditions = [s < -2.0, s < -1.0, s < -0.5, s > 2.0, s > 1.0]
    return np.select(conditions, list(ANOMALY_LABELS), default=ANOMALY_DEFAULT)


def smai_rolling(
    frame: pd.DataFrame,
    baseline_years: Iterable[int],
    window_days: int = ROLLING_WINDOW,
) -> pd.DataFrame:
    """
    SMAI = (sm_roll - mu_month) / sigma_month.

    sm_roll - скользящее среднее soil_moisture (min_periods=10);
    mu_month, sigma_month - среднее и std (ddof=1) sm_roll по календарному
    месяцу в baseline_years; sigma: NaN -> 0.02, затем clip(lower=0.01).

    ВНИМАНИЕ: rolling(window=int) считает СТРОКИ, а не дни. При разреженных
    наблюдениях (SMAP) окно в 90 строк длиннее 90 суток. Поведение сохранено
    ради неизменности опубликованных результатов; окно '90D' дало бы другие
    значения.

    Вход: frame с колонками date, soil_moisture; прочие колонки сохраняются.
    Выход: date первой колонкой, далее исходные колонки и sm_rolling_90d
    (имя фиксировано), month, year (int32), sm_mean, sm_std, smai, anomaly_level.
    """
    missing = {"date", "soil_moisture"} - set(frame.columns)
    if missing:
        raise ValueError(f"smai_rolling: нет колонок {sorted(missing)}")
    raw = frame.sort_values("date").set_index("date")
    raw["sm_rolling_90d"] = (
        raw["soil_moisture"].rolling(window=window_days, min_periods=ROLLING_MIN_PERIODS).mean()
    )
    raw["month"] = raw.index.month.astype("int32")
    raw["year"] = raw.index.year.astype("int32")
    monthly = (
        raw[raw["year"].isin(list(baseline_years))]
        .groupby("month")["sm_rolling_90d"]
        .agg(sm_mean="mean", sm_std="std")
        .reset_index()
    )
    monthly["sm_std"] = monthly["sm_std"].fillna(SMAI_STD_FALLBACK).clip(lower=SMAI_STD_FLOOR)
    out = raw.reset_index().merge(monthly, on="month", how="left")
    out["smai"] = (out["sm_rolling_90d"] - out["sm_mean"]) / out["sm_std"]
    out["anomaly_level"] = classify_smai(out["smai"])
    return out


# --- Радарные индексы -------------------------------------------------------
def db_to_linear(db) -> np.ndarray:
    """Децибелы -> линейная мощность: 10**(dB/10). Конечные значения; результат
    должен быть ненулевым и конечным, иначе ValueError."""
    values = np.asarray(db, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Backscatter must be finite")
    with np.errstate(over="ignore", under="ignore"):
        power = np.power(10.0, values / 10.0)
    if not np.isfinite(power).all() or np.any(power == 0):
        raise ValueError("Backscatter is outside floating-point power range")
    return power


def _scaled_pair(vv, vh, input_db: bool):
    """Проверка VV/VH и нормировка на max(VV, VH): отношение сохраняется,
    сумма мощностей не переполняется."""
    vv = db_to_linear(vv) if input_db else np.asarray(vv, dtype=float)
    vh = db_to_linear(vh) if input_db else np.asarray(vh, dtype=float)
    if vv.shape != vh.shape:
        raise ValueError("VV and VH must have identical shapes")
    if not np.isfinite(vv).all() or not np.isfinite(vh).all() or np.any(vv < 0) or np.any(vh < 0):
        raise ValueError("Linear backscatter must be finite and nonnegative")
    scale = np.maximum(vv, vh)
    if np.any(scale == 0):
        raise ValueError("VV + VH must be positive")
    return vv / scale, vh / scale


def calculate_rvi(vv, vh, *, input_db=True):
    """Radar Vegetation Index: 4*VH/(VV+VH), диапазон 0..4 (линейные мощности)."""
    vv, vh = _scaled_pair(vv, vh, input_db)
    return 4.0 * vh / (vv + vh)


def calculate_radar_psi(vv, vh, *, input_db=True):
    """Plant Structure Index из научной работы: VH/(VV+VH), диапазон 0..1.
    Равен RVI/4."""
    vv, vh = _scaled_pair(vv, vh, input_db)
    return vh / (vv + vh)
