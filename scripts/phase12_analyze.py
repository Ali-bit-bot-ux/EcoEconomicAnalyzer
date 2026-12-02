"""
Phase 12 - scripts/phase12_analyze.py
=====================================
Оффлайн-анализ по docs/science/PHASE12_PROTOCOL.md из parquet-файлов
data/processed/phase12/. Пишет results.json. Детерминирован (SEED).
Ничего не настраивается по результатам: правило решения проверяется буквально.

Интерпретации, оставленные протоколом открытыми (выбраны консервативно):
  * Основной анализ - норма SMAI "все годы кроме проверяемого" (B1); норма 2015-2020
    (B2) оценивается отдельно, только для 2021-2024, теми же правилами, что выбраны
    вложенным LOYO при нормах B1.
  * Решение: "гипотеза поддержана" только если ОБА критерия выполнены и на уровне ячеек,
    и на уровне областей (основная норма B1).
  * Юден вне выборки и у базы POWER - по тем же единицам и годам.

Использование:  python scripts/phase12_analyze.py
"""

import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

sys.path.append(str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd

from modules import early_warning as ew

SEED = 20261203
N_BOOT = 2000
YEARS = tuple(range(2015, 2025))
B2_BASELINE = tuple(range(2015, 2021))
B2_TARGETS = tuple(range(2021, 2025))
DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "processed" / "phase12"


def _clean(obj):
    """Приведение к JSON: numpy -> python, float округляется до 6 знаков, NaN -> None."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return None if not np.isfinite(obj) else round(float(obj), 6)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def rule_name(rule) -> Optional[str]:
    return None if rule is None else f"smai<{rule[0]}_k{rule[1]}"


def load_inputs():
    points = pd.read_parquet(DATA_DIR / "points.parquet")
    smap = pd.read_parquet(DATA_DIR / "smap_daily.parquet")
    ndvi = pd.read_parquet(DATA_DIR / "ndvi_16day.parquet")
    power = pd.read_parquet(DATA_DIR / "power_precip.parquet")
    dek = {pid: ew.dekad_means(g.rename(columns={"soil_moisture": "soil_moisture"}))
           for pid, g in smap.groupby("point_id")}
    for pid in points["point_id"]:
        dek.setdefault(pid, pd.DataFrame(columns=["date", "soil_moisture"]))
    nd = {pid: g.reset_index(drop=True) for pid, g in ndvi.groupby("point_id")}
    pw = {pid: g.reset_index(drop=True) for pid, g in power.groupby("point_id")}
    region_of = dict(zip(points["point_id"], points["region_id"]))
    return points, dek, nd, pw, region_of


# --- Отчёт по одному уровню ----------------------------------------------------
def _baseline_counts(sel: pd.DataFrame) -> Dict[str, Dict[int, Dict[str, int]]]:
    data = sel[sel["event"].notna()]
    truth = lambda g: g["event"] == 1.0   # noqa: E731
    always = {int(y): ew.confusion_counts([True] * len(g), truth(g)) for y, g in data.groupby("year")}
    never = {int(y): ew.confusion_counts([False] * len(g), truth(g)) for y, g in data.groupby("year")}
    return {"always": always, "never": never,
            "power": ew.year_counts(sel, "power_alarm_date"),
            "smai": ew.year_counts(sel, "smai_alarm_date")}


def _pooled(per_year: Dict[int, Dict[str, int]]) -> dict:
    counts = ew.add_counts(per_year.values())
    return {"counts": counts, **ew.rates(counts)}


def _youden_stat(items: List[Dict[str, int]]) -> Optional[float]:
    return ew.rates(ew.add_counts(items))["youden"]


def _diff_stat(items) -> Optional[float]:
    a = ew.rates(ew.add_counts(i[0] for i in items))["youden"]
    b = ew.rates(ew.add_counts(i[1] for i in items))["youden"]
    return None if a is None or b is None else a - b


def _median_lead(items: List[List[int]]) -> Optional[float]:
    pooled = [x for lst in items for x in lst]
    return float(np.median(pooled)) if pooled else None


def level_report(sel: pd.DataFrame) -> dict:
    """Метрики одного уровня (ячейки или области) для таблицы с smai_alarm_date."""
    data = sel[sel["event"].notna()]
    base = _baseline_counts(sel)
    years = sorted(base["smai"])
    both = data[data["event"] == 1.0]
    leads_by_year: Dict[int, List[int]] = {}
    for y, g in both.groupby("year"):
        leads = [ew.lead_days(s, n) for s, n in zip(g["smai_alarm_date"], g["ndvi_alarm_date"])]
        leads_by_year[int(y)] = [x for x in leads if x is not None]
    pooled_leads = [x for v in leads_by_year.values() for x in v]
    lead_boot = ew.bootstrap_by_year({y: leads_by_year.get(y, []) for y in years}, _median_lead, N_BOOT, SEED)
    lead_ci = ew.percentile_ci(lead_boot)
    boot_smai = ew.bootstrap_by_year({y: base["smai"][y] for y in years}, _youden_stat, N_BOOT, SEED)
    boot_power = ew.bootstrap_by_year({y: base["power"].get(y, {"tp": 0, "fp": 0, "fn": 0, "tn": 0}) for y in years},
                                      _youden_stat, N_BOOT, SEED)
    boot_diff = ew.bootstrap_by_year(
        {y: (base["smai"][y], base["power"].get(y, {"tp": 0, "fp": 0, "fn": 0, "tn": 0})) for y in years},
        _diff_stat, N_BOOT, SEED)
    smai = _pooled(base["smai"])
    power = _pooled(base["power"])
    events = data[data["event"] == 1.0]
    has_s, has_n = events["smai_alarm_date"].notna(), events["ndvi_alarm_date"].notna()
    lead_median = float(np.median(pooled_leads)) if pooled_leads else None
    crit_lead = bool(lead_ci is not None and lead_ci[0] > 0)
    crit_youden = bool(smai["youden"] is not None and power["youden"] is not None
                       and smai["youden"] > power["youden"])
    return {
        "n_units_years": int(len(data)),
        "n_events": int((data["event"] == 1.0).sum()),
        "n_non_events": int((data["event"] == 0.0).sum()),
        "n_undefined_label": int(sel["event"].isna().sum()),
        "events_both_alarmed": int((has_s & has_n).sum()),
        "events_only_smai": int((has_s & ~has_n).sum()),
        "events_only_ndvi": int((~has_s & has_n).sum()),
        "events_neither": int((~has_s & ~has_n).sum()),
        "smai_selected_oos": {**smai, "youden_ci95": ew.percentile_ci(boot_smai)},
        "baseline_always": _pooled(base["always"]),
        "baseline_never": _pooled(base["never"]),
        "baseline_power_p20": {**power, "youden_ci95": ew.percentile_ci(boot_power)},
        "youden_diff_smai_minus_power": {
            "point": None if smai["youden"] is None or power["youden"] is None else smai["youden"] - power["youden"],
            "ci95": ew.percentile_ci(boot_diff)},
        "lead_days": {"n": len(pooled_leads), "median": lead_median, "ci95": lead_ci,
                      "share_of_events_with_lead": (len(pooled_leads) / int((data["event"] == 1.0).sum()))
                      if (data["event"] == 1.0).any() else None,
                      "n_bootstrap_resamples_without_lead": int(sum(v is None for v in lead_boot))},
        "criteria": {"lead_ci_lower_gt_0": crit_lead, "youden_oos_gt_power": crit_youden,
                     "level_supported": crit_lead and crit_youden},
    }


def all_rules_report(outcomes: pd.DataFrame) -> dict:
    """Описательные метрики всех 9 правил на всех годах (НЕ вне выборки: правило не выбиралось по годам)."""
    return {rule_name(r): {"rule": list(r), **_pooled(ew.year_counts(outcomes, ew.rule_col(r)))} for r in ew.RULES}


# --- Полный прогон -------------------------------------------------------------
def run(years, dek, nd, pw, region_of, b2: bool) -> dict:
    folds = ew.nested_selection(dek, nd, years, region_of)
    held = ew.cell_year_outcomes(dek, nd, pw, years, years)
    held_region = ew.region_outcomes(held, region_of)
    cell_sel = ew.apply_rules(held, {y: f["cell"] for y, f in folds.items()})
    region_sel = ew.apply_rules(held_region, {y: f["region"] for y, f in folds.items()})
    result = {
        "years": list(years),
        "selected_rule_per_fold": {str(y): {"cell": rule_name(f["cell"]), "region": rule_name(f["region"])}
                                   for y, f in folds.items()},
        "cell": level_report(cell_sel),
        "region": level_report(region_sel),
        "all_rules_descriptive_not_oos": {"cell": all_rules_report(held), "region": all_rules_report(held_region)},
        "n_region_years": int(len(held_region)),
    }
    result["supported_primary_baseline_B1"] = bool(result["cell"]["criteria"]["level_supported"]
                                                   and result["region"]["criteria"]["level_supported"])
    if b2:
        targets = [y for y in B2_TARGETS if y in years]
        held2 = ew.cell_year_outcomes(dek, nd, pw, years, targets, smai_baseline=B2_BASELINE)
        held2_region = ew.region_outcomes(held2, region_of)
        sel2 = ew.apply_rules(held2, {y: folds[y]["cell"] for y in targets})
        reg2 = ew.apply_rules(held2_region, {y: folds[y]["region"] for y in targets})
        same_b1_cell = cell_sel[cell_sel["year"].isin(targets)]
        same_b1_region = region_sel[region_sel["year"].isin(targets)]
        result["baseline_B2_2015_2020_years_2021_2024"] = {
            "note": "правила выбраны вложенным LOYO при нормах B1; оцениваются только 2021-2024",
            "cell": level_report(sel2), "region": level_report(reg2),
            "same_years_with_B1": {"cell": level_report(same_b1_cell), "region": level_report(same_b1_region)},
            "all_rules_descriptive_not_oos": {"cell": all_rules_report(held2), "region": all_rules_report(held2_region)},
        }
    return result


def coverage(points, dek, nd, pw, years) -> dict:
    """Охват данных: точки, число SMAP/NDVI-наблюдений в окне, ячейки без валидных декад."""
    n_no_window = 0
    for pid in points["point_id"]:
        for y in years:
            base = [b for b in years if b != y]
            if not ew.smai_window(dek[pid], base, y):
                n_no_window += 1
    ndvi = pd.concat(nd.values(), ignore_index=True)
    return {
        "points_per_region": points.groupby("region_id").size().to_dict(),
        "cell_years_without_any_valid_window_smai_dekad": int(n_no_window),
        "cell_years_total": int(len(points) * len(years)),
        "ndvi_composites": int(len(ndvi)),
        "ndvi_valid_frac_median": float(ndvi["valid_frac"].median()),
        "ndvi_valid_frac_p10": float(ndvi["valid_frac"].quantile(0.1)),
        "power_points": int(len(pw)),
    }


def main() -> None:
    points, dek, nd, pw, region_of = load_inputs()
    results = {
        "seed": SEED, "n_boot": N_BOOT,
        "protocol": "docs/science/PHASE12_PROTOCOL.md",
        "coverage": coverage(points, dek, nd, pw, YEARS),
        "primary": run(YEARS, dek, nd, pw, region_of, b2=True),
        "sensitivity_without_2021": run(tuple(y for y in YEARS if y != 2021), dek, nd, pw, region_of, b2=False),
    }
    results["decision"] = {
        "hypothesis_supported": results["primary"]["supported_primary_baseline_B1"],
        "rule": "нижняя граница 95% интервала упреждения > 0 И Юден вне выборки > Юден базы POWER; "
                "условие проверено на ячейках и областях (оба), основная норма B1",
        "cell": results["primary"]["cell"]["criteria"],
        "region": results["primary"]["region"]["criteria"],
        "text_if_not": "не подтверждено на имеющихся данных",
    }
    path = DATA_DIR / "results.json"
    path.write_text(json.dumps(_clean(results), indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    print(f"written {path}; hypothesis_supported={results['decision']['hypothesis_supported']}")


if __name__ == "__main__":
    main()
