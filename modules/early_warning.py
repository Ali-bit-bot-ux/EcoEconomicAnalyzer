"""
Phase 12 - modules/early_warning.py
===================================
Чистые функции проверки раннего предупреждения по
docs/science/PHASE12_PROTOCOL.md: без ввода-вывода, без изменения входов.

Соглашения (фиксированы до просмотра результатов):
  * Событие (истина): максимум NDVI композитов, целиком лежащих в 25.06-15.08,
    ниже среднего ДРУГИХ лет ячейки более чем на 1 sigma (ddof=1, sigma >= 0.01).
  * Тревога SMAI: k подряд идущих декад окна 21.05-31.07 с SMAI < порога
    (строго). Пропущенная декада прерывает серию. Дата тревоги - КОНЕЦ k-й декады.
  * Тревога NDVI: первый композит окна (start >= 21.05, end <= 31.07) с z < -1
    относительно того же композита (того же DOY) в других годах; дата - конец композита.
  * Упреждение = дата тревоги NDVI - дата тревоги SMAI, дни (> 0: SMAI раньше).
  * Всё, что считается для года Y, не использует Y в норме (включая норму событий).
  * Вложенность: при отложенном годе Y выбор правила идёт по годам Z != Y, а нормы
    этих лет считаются БЕЗ Y и БЕЗ Z, то есть Y не попадает даже в нормы.
  * Неопределённые единицы (нет нормы/нет данных для события) исключаются из
    метрик; отсутствие SMAI трактуется как отсутствие тревоги (консервативно).
"""

import math
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from modules.indices import MIN_BASELINE_YEARS, SMAI_STD_FLOOR, smai_dekadal

# --- Константы протокола -------------------------------------------------------
WINDOW_PERIODS = (53, 61, 62, 63, 71, 72, 73)      # декады 21.05-31.07 (месяц*10 + номер)
THRESHOLDS = (-1.5, -1.25, -1.0)
RUN_LENGTHS = (3, 2, 1)
# Порядок = порядок разрешения ничьих (строже первым): порог -1.5 и k=3 раньше.
RULES: Tuple[Tuple[float, int], ...] = tuple((t, k) for t in THRESHOLDS for k in RUN_LENGTHS)
EVENT_Z = -1.0
NDVI_ALARM_Z = -1.0
NDVI_STD_FLOOR = 0.01
LABEL_MIN_COMPOSITES = 2
POWER_PERCENTILE = 20.0
POWER_DAYS = 61                                      # 1 мая - 30 июня
REGION_SHARE = 0.5
MIN_REGION_POINTS = 5


def rule_col(rule: Tuple[float, int]) -> str:
    """Имя столбца даты тревоги для правила (порог, k)."""
    return f"smai_{rule[0]:.2f}_{rule[1]}"


# --- Даты и декады -------------------------------------------------------------
def dekad_end(year: int, period: int) -> pd.Timestamp:
    """Календарный конец декады: 1-я -> 10-е, 2-я -> 20-е, 3-я -> последний день месяца."""
    month, dekad = divmod(int(period), 10)
    if not (1 <= month <= 12 and dekad in (1, 2, 3)):
        raise ValueError(f"неверный ключ декады: {period}")
    if dekad == 3:
        return pd.Timestamp(year, month, 1) + pd.offsets.MonthEnd(0)
    return pd.Timestamp(year, month, dekad * 10)


def dekad_means(daily: pd.DataFrame) -> pd.DataFrame:
    """
    Суточные значения -> декадные средние (date, soil_moisture): date - последняя
    дата наблюдений декады, soil_moisture - среднее. Результат на входе
    smai_dekadal даёт те же SMAI, что и суточный вход (проверено тестом).
    """
    data = daily[["date", "soil_moisture"]].dropna().copy()
    data["date"] = pd.to_datetime(data["date"])
    key = data["date"].dt.year * 1000 + data["date"].dt.month * 10 + np.minimum((data["date"].dt.day - 1) // 10 + 1, 3)
    out = data.groupby(key).agg(date=("date", "max"), soil_moisture=("soil_moisture", "mean"))
    return out.reset_index(drop=True)


# --- SMAI ----------------------------------------------------------------------
def smai_window(dekads: pd.DataFrame, baseline_years: Iterable[int], year: int) -> Dict[int, float]:
    """SMAI по декадам окна тревоги для года year: {период: smai}, только конечные.
    Норма - baseline_years (smai_dekadal запрещает year в норме)."""
    if dekads.empty:
        return {}
    table = smai_dekadal(dekads, baseline_years, year)
    table = table[table["period"].isin(WINDOW_PERIODS)]
    return {int(p): float(s) for p, s in zip(table["period"], table["smai"]) if np.isfinite(s)}


def dekad_matrix(dekads: pd.DataFrame) -> pd.DataFrame:
    """Матрица декадных средних: строки - годы, столбцы - декады окна (WINDOW_PERIODS)."""
    if dekads.empty:
        return pd.DataFrame(columns=list(WINDOW_PERIODS), dtype=float)
    date = pd.to_datetime(dekads["date"])
    period = date.dt.month * 10 + np.minimum((date.dt.day - 1) // 10 + 1, 3)
    frame = pd.DataFrame({"year": date.dt.year, "period": period, "sm": dekads["soil_moisture"]}).dropna()
    return frame.groupby(["year", "period"])["sm"].mean().unstack("period").reindex(columns=list(WINDOW_PERIODS))


def smai_window_fast(matrix: pd.DataFrame, baseline_years: Iterable[int], year: int) -> Dict[int, float]:
    """
    То же, что smai_window, но по готовой матрице (быстро; эквивалентность
    smai_dekadal проверена тестом): mu, sigma (ddof=1, >= 0.01) по baseline_years,
    меньше MIN_BASELINE_YEARS лет нормы -> декада не определена.
    """
    years = {int(y) for y in baseline_years}
    if int(year) in years:
        raise ValueError(f"target_year {year} входит в baseline_years: утечка данных")
    if matrix.empty or int(year) not in matrix.index:
        return {}
    base = matrix[matrix.index.isin(years)]
    sigma = base.std(ddof=1).clip(lower=SMAI_STD_FLOOR)
    z = (matrix.loc[int(year)] - base.mean()) / sigma
    z[base.count() < MIN_BASELINE_YEARS] = np.nan
    return {int(p): float(v) for p, v in z.items() if np.isfinite(v)}


def smai_alarm_date(smai: Mapping[int, float], year: int, threshold: float, k: int) -> Optional[pd.Timestamp]:
    """
    Дата тревоги: конец k-й декады первой серии из k подряд идущих декад окна
    с SMAI < threshold. Отсутствующая или нечисловая декада обнуляет серию.
    """
    if k < 1:
        raise ValueError("k должно быть >= 1")
    run = 0
    for period in WINDOW_PERIODS:
        value = smai.get(period, math.nan)
        run = run + 1 if (value is not None and math.isfinite(value) and value < threshold) else 0
        if run == k:
            return dekad_end(year, period)
    return None


# --- NDVI: событие и тревога ---------------------------------------------------
def season_max_ndvi(ndvi: pd.DataFrame) -> Dict[int, float]:
    """Максимум NDVI за 25.06-15.08 по годам (композиты целиком в окне, не менее 2)."""
    result: Dict[int, float] = {}
    if ndvi.empty:
        return result
    for year, grp in ndvi.groupby(ndvi["start"].dt.year):
        lo, hi = pd.Timestamp(year, 6, 25), pd.Timestamp(year, 8, 15)
        inside = grp[(grp["start"] >= lo) & (grp["end"] <= hi) & np.isfinite(grp["ndvi"])]
        if len(inside) >= LABEL_MIN_COMPOSITES:
            result[int(year)] = float(inside["ndvi"].max())
    return result


def _z_against(values: Sequence[float], x: float) -> Optional[float]:
    """z-оценка x относительно values (ddof=1, sigma >= NDVI_STD_FLOOR); None, если лет мало."""
    arr = np.asarray([v for v in values if np.isfinite(v)], dtype=float)
    if arr.size < MIN_BASELINE_YEARS:
        return None
    sigma = max(float(arr.std(ddof=1)), NDVI_STD_FLOOR)
    return (x - float(arr.mean())) / sigma


def event_label(maxes: Mapping[int, float], year: int, baseline_years: Iterable[int]) -> Optional[bool]:
    """Событие года: z максимума NDVI < -1 к нормам baseline_years; None, если не определено."""
    years = {int(y) for y in baseline_years}
    if int(year) in years:
        raise ValueError(f"year {year} входит в baseline_years: утечка данных")
    if year not in maxes or not np.isfinite(maxes[year]):
        return None
    z = _z_against([maxes[y] for y in years if y in maxes], maxes[year])
    return None if z is None else bool(z < EVENT_Z)


def ndvi_alarm_date(ndvi: pd.DataFrame, year: int, baseline_years: Iterable[int]) -> Optional[pd.Timestamp]:
    """Конец первого композита окна тревоги с z < -1 к тому же DOY других лет."""
    years = {int(y) for y in baseline_years}
    if int(year) in years:
        raise ValueError(f"year {year} входит в baseline_years: утечка данных")
    if ndvi.empty:
        return None
    cur = ndvi[(ndvi["year"] == year) & (ndvi["start"] >= pd.Timestamp(year, 5, 21))
               & (ndvi["end"] <= pd.Timestamp(year, 7, 31)) & np.isfinite(ndvi["ndvi"])].sort_values("start")
    base = ndvi[ndvi["year"].isin(years)]
    for row in cur.itertuples():
        z = _z_against(base.loc[base["doy"] == row.doy, "ndvi"].tolist(), row.ndvi)
        if z is not None and z < NDVI_ALARM_Z:
            return pd.Timestamp(row.end)
    return None


def power_alarm_date(precip: pd.DataFrame, baseline_years: Iterable[int], year: int) -> Optional[pd.Timestamp]:
    """Контрольная тревога: сумма осадков POWER 1.05-30.06 ниже 20-го перцентиля других лет.
    Нужны все 61 сутки; иначе год неопределён (нет тревоги). Дата условная - 30 июня."""
    years = {int(y) for y in baseline_years}
    if int(year) in years:
        raise ValueError(f"year {year} входит в baseline_years: утечка данных")
    if precip.empty:
        return None
    full = precip.groupby(precip["date"].dt.year).agg(total=("precip_mm", "sum"), days=("precip_mm", "count"))
    full = full[full["days"] == POWER_DAYS]["total"]
    others = [float(full[y]) for y in years if y in full.index]
    if year not in full.index or len(others) < MIN_BASELINE_YEARS:
        return None
    return pd.Timestamp(year, 6, 30) if full[year] < np.percentile(others, POWER_PERCENTILE) else None


def lead_days(smai_date, ndvi_date) -> Optional[int]:
    """Упреждение, сутки: NDVI - SMAI (> 0: SMAI раньше). None, если нет любой из тревог."""
    if smai_date is None or ndvi_date is None or pd.isna(smai_date) or pd.isna(ndvi_date):
        return None
    return int((pd.Timestamp(ndvi_date) - pd.Timestamp(smai_date)).days)


# --- Таблица исходов ячейка-год ------------------------------------------------
def cell_year_outcomes(
    dekads_by_point: Mapping[str, pd.DataFrame],
    ndvi_by_point: Mapping[str, pd.DataFrame],
    precip_by_point: Mapping[str, pd.DataFrame],
    years: Sequence[int],
    target_years: Sequence[int],
    excluded: Iterable[int] = (),
    smai_baseline: Optional[Sequence[int]] = None,
    with_ndvi_alarm: bool = True,
    with_power: bool = True,
) -> pd.DataFrame:
    """
    Строка на (unit, year): event (1.0/0.0/NaN), даты тревог по 9 правилам,
    ndvi_alarm_date, power_alarm_date (NaT = нет тревоги).
    Норма года Z: years без Z и без excluded. smai_baseline (если задан) заменяет
    норму ТОЛЬКО для SMAI (исходная норма 2015-2020); события и NDVI-норма остаются
    "все годы кроме Z". Если Z входит в smai_baseline - ValueError (в smai_dekadal).
    """
    skip = {int(y) for y in excluded}
    rows = []
    for pid in sorted(dekads_by_point):
        matrix = dekad_matrix(dekads_by_point[pid])
        maxes = season_max_ndvi(ndvi_by_point.get(pid, pd.DataFrame()))
        for year in target_years:
            base = [y for y in years if y != year and y not in skip]
            smai = smai_window_fast(matrix, smai_baseline if smai_baseline is not None else base, year)
            label = event_label(maxes, year, [y for y in base if y in maxes])
            row = {"unit": pid, "year": int(year), "event": math.nan if label is None else float(label)}
            for rule in RULES:
                row[rule_col(rule)] = smai_alarm_date(smai, year, rule[0], rule[1]) or pd.NaT
            if with_ndvi_alarm:
                row["ndvi_alarm_date"] = ndvi_alarm_date(ndvi_by_point.get(pid, pd.DataFrame()), year, base) or pd.NaT
            if with_power:
                row["power_alarm_date"] = power_alarm_date(precip_by_point.get(pid, pd.DataFrame()), base, year) or pd.NaT
            rows.append(row)
    out = pd.DataFrame(rows)
    for col in [c for c in out.columns if c.endswith("_date") or c.startswith("smai_")]:
        out[col] = pd.to_datetime(out[col])
    return out


def region_outcomes(cell: pd.DataFrame, region_of: Mapping[str, str], min_points: int = MIN_REGION_POINTS) -> pd.DataFrame:
    """
    Агрегат области: событие, если у >= 50 % её точек с определённым событием;
    тревога области - дата, когда тревога была у >= 50 % таких точек (ceil(n/2)-я по
    порядку дат), иначе NaT. Область-год с менее чем min_points точек пропускается.
    """
    date_cols = [c for c in cell.columns if c.endswith("_date") or c.startswith("smai_")]
    data = cell[cell["event"].notna()].assign(region=lambda d: d["unit"].map(region_of))
    rows = []
    for (region, year), grp in data.groupby(["region", "year"]):
        n = len(grp)
        if n < min_points:
            continue
        need = math.ceil(REGION_SHARE * n)
        row = {"unit": region, "year": int(year), "n_points": n, "event": float(grp["event"].sum() >= need)}
        for col in date_cols:
            dates = grp[col].dropna().sort_values()
            row[col] = dates.iloc[need - 1] if len(dates) >= need else pd.NaT
        rows.append(row)
    out = pd.DataFrame(rows)
    for col in date_cols:
        if col in out:
            out[col] = pd.to_datetime(out[col])
    return out


# --- Метрики -------------------------------------------------------------------
def confusion_counts(pred: Iterable[bool], truth: Iterable[bool]) -> Dict[str, int]:
    """Таблица ошибок: tp, fp, fn, tn."""
    p = np.asarray(list(pred), dtype=bool)
    t = np.asarray(list(truth), dtype=bool)
    if p.shape != t.shape:
        raise ValueError("pred и truth разной длины")
    return {"tp": int((p & t).sum()), "fp": int((p & ~t).sum()),
            "fn": int((~p & t).sum()), "tn": int((~p & ~t).sum())}


def add_counts(items: Iterable[Mapping[str, int]]) -> Dict[str, int]:
    """Сумма таблиц ошибок."""
    total = {"tp": 0, "fp": 0, "fn": 0, "tn": 0}
    for item in items:
        for key in total:
            total[key] += int(item[key])
    return total


def _ratio(num: int, den: int) -> Optional[float]:
    return None if den == 0 else num / den


def rates(c: Mapping[str, int]) -> Dict[str, Optional[float]]:
    """precision, recall (TPR), false_alarm_rate (FPR), youden = TPR - FPR; None при нулевом знаменателе."""
    recall = _ratio(c["tp"], c["tp"] + c["fn"])
    fpr = _ratio(c["fp"], c["fp"] + c["tn"])
    youden = None if recall is None or fpr is None else recall - fpr
    return {"precision": _ratio(c["tp"], c["tp"] + c["fp"]), "recall": recall,
            "false_alarm_rate": fpr, "youden": youden}


def year_counts(outcomes: pd.DataFrame, date_col: str) -> Dict[int, Dict[str, int]]:
    """Таблицы ошибок по годам для столбца дат тревоги (определённые события)."""
    data = outcomes[outcomes["event"].notna()]
    return {int(y): confusion_counts(g[date_col].notna(), g["event"] == 1.0) for y, g in data.groupby("year")}


def select_rule(pooled: Mapping[Tuple[float, int], Mapping[str, int]]) -> Optional[Tuple[float, int]]:
    """Правило с максимальным Юденом; ничья - по порядку RULES (строже первым).
    None, если Юден не определён ни у одного правила (тогда тревог нет)."""
    best, best_value = None, -math.inf
    for rule in RULES:
        if rule not in pooled:
            continue
        value = rates(pooled[rule])["youden"]
        if value is not None and value > best_value:
            best, best_value = rule, value
    return best


def pooled_rule_counts(outcomes: pd.DataFrame) -> Dict[Tuple[float, int], Dict[str, int]]:
    """Суммарные таблицы ошибок по всем единицам и годам для каждого из правил."""
    return {rule: add_counts(year_counts(outcomes, rule_col(rule)).values()) for rule in RULES}


def apply_rules(outcomes: pd.DataFrame, selected: Mapping[int, Optional[Tuple[float, int]]]) -> pd.DataFrame:
    """Добавляет smai_alarm_date по правилу, выбранному для года строки (None -> NaT)."""
    dates = []
    for pos, year in enumerate(outcomes["year"].to_numpy()):
        rule = selected.get(int(year))
        dates.append(outcomes[rule_col(rule)].iloc[pos] if rule is not None else pd.NaT)
    return outcomes.assign(smai_alarm_date=pd.to_datetime(pd.Series(dates, index=outcomes.index)))


# --- Вложенный leave-one-year-out ---------------------------------------------
def nested_selection(
    dekads_by_point: Mapping[str, pd.DataFrame],
    ndvi_by_point: Mapping[str, pd.DataFrame],
    years: Sequence[int],
    region_of: Mapping[str, str],
    min_points: int = MIN_REGION_POINTS,
) -> Dict[int, Dict[str, Optional[Tuple[float, int]]]]:
    """
    Для каждого отложенного года Y выбирает правило (отдельно для уровня ячеек и областей)
    по годам Z != Y. Нормы лет Z считаются без Y и без Z; события Z - с теми же нормами.
    Метки, тревоги и NDVI года Y в выборе не участвуют.
    """
    folds: Dict[int, Dict[str, Optional[Tuple[float, int]]]] = {}
    for held in years:
        train = [y for y in years if y != held]
        cells = cell_year_outcomes(dekads_by_point, ndvi_by_point, {}, years, train, excluded=(held,),
                                   with_ndvi_alarm=False, with_power=False)
        regions = region_outcomes(cells, region_of, min_points)
        folds[int(held)] = {
            "cell": select_rule(pooled_rule_counts(cells)),
            "region": select_rule(pooled_rule_counts(regions)) if not regions.empty else None,
        }
    return folds


# --- Бутстреп по годам ---------------------------------------------------------
def bootstrap_by_year(per_year: Mapping[int, object], statistic: Callable[[List[object]], Optional[float]],
                      n_boot: int, seed: int) -> List[Optional[float]]:
    """
    Бутстреп с возвращением ПО ГОДАМ (точки одного года зависимы): каждая выборка -
    len(per_year) годов с повторами; statistic получает список per_year[год].
    Детерминирован при фиксированном seed.
    """
    keys = sorted(per_year)
    if not keys:
        return []
    rng = np.random.default_rng(seed)
    return [statistic([per_year[keys[i]] for i in rng.integers(0, len(keys), len(keys))]) for _ in range(n_boot)]


def percentile_ci(values: Iterable[Optional[float]], level: float = 95.0) -> Optional[Tuple[float, float]]:
    """Процентильный интервал по конечным значениям; None, если их нет."""
    arr = np.asarray([v for v in values if v is not None and np.isfinite(v)], dtype=float)
    if arr.size == 0:
        return None
    tail = (100.0 - level) / 2.0
    return float(np.percentile(arr, tail)), float(np.percentile(arr, 100.0 - tail))
