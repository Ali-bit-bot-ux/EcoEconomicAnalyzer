"""Тесты modules/early_warning.py: офлайн, только синтетика внутри тестов."""

import math
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.append(str(Path(__file__).resolve().parent.parent))

from modules import early_warning as ew
from modules.indices import smai_dekadal

YEARS = list(range(2015, 2025))
COMPOSITE_DOYS = (129, 145, 161, 177, 193, 209, 225)


# --- Синтетические данные ------------------------------------------------------
def composites(point_id, year, values_by_doy):
    rows = []
    for doy, value in values_by_doy.items():
        start = pd.Timestamp(year, 1, 1) + pd.Timedelta(int(doy) - 1, unit="D")
        rows.append({"point_id": point_id, "year": year, "doy": doy, "start": start,
                     "end": start + pd.Timedelta(15, unit="D"), "ndvi": value})
    return rows


def daily_sm(rng, year, level, noise=0.01):
    days = pd.date_range(f"{year}-05-01", f"{year}-07-31")
    return pd.DataFrame({"date": days, "soil_moisture": level + rng.normal(0, noise, len(days))})


def make_world(n_points, years, seed, coupled):
    """Синтетика: coupled=True - засуха в SMAP предшествует провалу NDVI; иначе чистый шум."""
    rng = np.random.default_rng(seed)
    dek, nd = {}, {}
    year_dry = {y: rng.random() < 0.3 for y in years}
    for i in range(n_points):
        pid = f"p{i:02d}"
        dek_parts, nd_rows = [], []
        for y in years:
            dry = year_dry[y] and rng.random() < 0.8 if coupled else False
            level = 0.20 - (0.08 if dry else 0.0) if coupled else 0.20
            sm = daily_sm(rng, y, level, 0.02 if coupled else 0.03)
            if coupled:
                sm["soil_moisture"] += rng.normal(0, 0.004, len(sm))
            dek_parts.append(ew.dekad_means(sm))
            base = 0.70 + rng.normal(0, 0.02)
            crash = (-0.15 if dry else 0.0) if coupled else 0.0
            vals = {doy: base + (crash if doy >= 161 else 0.0) + rng.normal(0, 0.02) for doy in COMPOSITE_DOYS}
            nd_rows += composites(pid, y, vals)
        dek[pid] = pd.concat(dek_parts, ignore_index=True)
        nd[pid] = pd.DataFrame(nd_rows)
    return dek, nd


def oos_counts(dek, nd, years, level="cell"):
    region_of = {pid: "r1" for pid in dek}
    folds = ew.nested_selection(dek, nd, years, region_of, min_points=2)
    out = ew.cell_year_outcomes(dek, nd, {}, years, years, with_ndvi_alarm=False, with_power=False)
    out = ew.apply_rules(out, {y: f["cell"] for y, f in folds.items()})
    return ew.add_counts(ew.year_counts(out, "smai_alarm_date").values()), folds


# --- Даты и декады -------------------------------------------------------------
class DekadTests(unittest.TestCase):
    def test_dekad_end_calendar(self):
        self.assertEqual(ew.dekad_end(2021, 53), pd.Timestamp("2021-05-31"))
        self.assertEqual(ew.dekad_end(2021, 61), pd.Timestamp("2021-06-10"))
        self.assertEqual(ew.dekad_end(2020, 62), pd.Timestamp("2020-06-20"))
        self.assertEqual(ew.dekad_end(2020, 63), pd.Timestamp("2020-06-30"))
        self.assertEqual(ew.dekad_end(2021, 73), pd.Timestamp("2021-07-31"))

    def test_dekad_end_rejects_bad_key(self):
        with self.assertRaises(ValueError):
            ew.dekad_end(2021, 64)

    def test_nine_rules_strictest_first(self):
        self.assertEqual(len(ew.RULES), 9)
        self.assertEqual(ew.RULES[0], (-1.5, 3))
        self.assertEqual(ew.RULES[-1], (-1.0, 1))

    def test_dekad_means_equal_to_daily_smai(self):
        rng = np.random.default_rng(1)
        daily = pd.concat([daily_sm(rng, y, 0.2 + 0.01 * (y % 3)) for y in YEARS[:6]], ignore_index=True)
        daily_res = smai_dekadal(daily, YEARS[:5], 2020)
        dek_res = smai_dekadal(ew.dekad_means(daily), YEARS[:5], 2020)
        pd.testing.assert_frame_equal(daily_res[["period", "smai", "date"]], dek_res[["period", "smai", "date"]])


class FastSmaiTests(unittest.TestCase):
    def test_fast_equals_reference(self):
        rng = np.random.default_rng(4)
        daily = pd.concat([daily_sm(rng, y, 0.2 + 0.03 * rng.normal()) for y in YEARS], ignore_index=True)
        daily = daily.drop(daily.sample(frac=0.15, random_state=1).index)           # разреженные наблюдения
        dek = ew.dekad_means(daily)
        for target, base in ((2020, [y for y in YEARS if y != 2020]), (2022, list(range(2015, 2021)))):
            ref = ew.smai_window(dek, base, target)
            fast = ew.smai_window_fast(ew.dekad_matrix(dek), base, target)
            self.assertEqual(set(ref), set(fast))
            for period in ref:
                self.assertAlmostEqual(ref[period], fast[period], places=9)

    def test_fast_refuses_leakage(self):
        rng = np.random.default_rng(4)
        matrix = ew.dekad_matrix(ew.dekad_means(daily_sm(rng, 2020, 0.2)))
        with self.assertRaises(ValueError):
            ew.smai_window_fast(matrix, [2019, 2020], 2020)

    def test_fast_needs_three_baseline_years(self):
        rng = np.random.default_rng(4)
        daily = pd.concat([daily_sm(rng, y, 0.2) for y in (2015, 2016, 2020)], ignore_index=True)
        self.assertEqual(ew.smai_window_fast(ew.dekad_matrix(ew.dekad_means(daily)), [2015, 2016], 2020), {})


# --- Тревога SMAI --------------------------------------------------------------
class SmaiAlarmTests(unittest.TestCase):
    def test_k1_date_is_dekad_end(self):
        self.assertEqual(ew.smai_alarm_date({62: -1.6}, 2021, -1.5, 1), pd.Timestamp("2021-06-20"))

    def test_k2_alarm_dated_at_end_of_second_dekad(self):
        smai = {61: -2.0, 62: -2.0}
        self.assertEqual(ew.smai_alarm_date(smai, 2021, -1.5, 2), pd.Timestamp("2021-06-20"))

    def test_k3_run(self):
        smai = {61: -2.0, 62: -2.0, 63: -2.0}
        self.assertEqual(ew.smai_alarm_date(smai, 2021, -1.5, 3), pd.Timestamp("2021-06-30"))

    def test_gap_breaks_run(self):
        self.assertIsNone(ew.smai_alarm_date({61: -2.0, 63: -2.0}, 2021, -1.5, 2))
        self.assertIsNone(ew.smai_alarm_date({61: -2.0, 62: math.nan, 63: -2.0}, 2021, -1.5, 2))

    def test_run_restarts_after_interruption(self):
        smai = {61: -2.0, 62: 0.0, 63: -2.0, 71: -2.0}
        self.assertEqual(ew.smai_alarm_date(smai, 2021, -1.5, 2), pd.Timestamp("2021-07-10"))

    def test_run_crosses_month_boundary(self):
        smai = {53: -2.0, 61: -2.0}
        self.assertEqual(ew.smai_alarm_date(smai, 2021, -1.5, 2), pd.Timestamp("2021-06-10"))

    def test_threshold_is_strict(self):
        self.assertIsNone(ew.smai_alarm_date({62: -1.5}, 2021, -1.5, 1))

    def test_outside_window_ignored(self):
        self.assertIsNone(ew.smai_alarm_date({51: -3.0, 52: -3.0, 81: -3.0}, 2021, -1.0, 1))
        self.assertEqual(ew.smai_alarm_date({53: -3.0}, 2021, -1.0, 1), pd.Timestamp("2021-05-31"))

    def test_no_alarm(self):
        self.assertIsNone(ew.smai_alarm_date({}, 2021, -1.0, 1))

    def test_smai_window_never_uses_target_year_in_baseline(self):
        rng = np.random.default_rng(2)
        daily = pd.concat([daily_sm(rng, y, 0.2) for y in YEARS[:5]], ignore_index=True)
        with self.assertRaises(ValueError):
            ew.smai_window(ew.dekad_means(daily), YEARS[:5], 2017)


# --- События и NDVI ------------------------------------------------------------
class EventTests(unittest.TestCase):
    MAXES = {2015: 0.50, 2016: 0.60, 2017: 0.70, 2018: 0.49, 2019: 0.51}

    def test_hand_computed_labels(self):
        # норма 2015-2017: mean 0.60, sd 0.10; 0.49 -> z=-1.1 (событие), 0.51 -> z=-0.9
        self.assertTrue(ew.event_label(self.MAXES, 2018, [2015, 2016, 2017]))
        self.assertFalse(ew.event_label(self.MAXES, 2019, [2015, 2016, 2017]))

    def test_label_requires_three_baseline_years(self):
        self.assertIsNone(ew.event_label(self.MAXES, 2018, [2015, 2016]))

    def test_label_missing_year(self):
        self.assertIsNone(ew.event_label(self.MAXES, 2024, [2015, 2016, 2017]))

    def test_label_refuses_leakage(self):
        with self.assertRaises(ValueError):
            ew.event_label(self.MAXES, 2018, [2015, 2016, 2018])

    def test_label_sigma_floor(self):
        maxes = {2015: 0.5, 2016: 0.5, 2017: 0.5, 2018: 0.485}
        self.assertTrue(ew.event_label(maxes, 2018, [2015, 2016, 2017]))     # z = -1.5 при sigma 0.01

    def test_label_ignores_changes_in_target_year_normals(self):
        base = ew.event_label(self.MAXES, 2018, [2015, 2016, 2017])
        changed = {**self.MAXES, 2019: 0.0}
        self.assertEqual(base, ew.event_label(changed, 2018, [2015, 2016, 2017]))

    def test_season_max_window(self):
        rows = composites("p", 2020, {161: 0.99, 177: 0.50, 193: 0.60, 209: 0.55, 225: 0.95})
        # 161 (10.06-25.06): старт раньше 25.06; 225 (12.08-27.08): конец позже 15.08
        self.assertEqual(ew.season_max_ndvi(pd.DataFrame(rows)), {2020: 0.60})

    def test_season_max_needs_two_composites(self):
        rows = composites("p", 2020, {177: 0.50})
        self.assertEqual(ew.season_max_ndvi(pd.DataFrame(rows)), {})

    def _ndvi_world(self, drop_doy):
        rows = []
        for y in range(2015, 2020):
            rows += composites("p", y, {129: 0.3, 145: 0.50 + 0.01 * (y - 2015), 161: 0.60 + 0.01 * (y - 2015),
                                         177: 0.70 + 0.01 * (y - 2015)})
        cur = {129: 0.0, 145: 0.52, 161: 0.62, 177: 0.72}
        cur[drop_doy] = 0.10
        rows += composites("p", 2020, cur)
        return pd.DataFrame(rows)

    def test_ndvi_alarm_date_is_composite_end(self):
        nd = self._ndvi_world(161)
        expected = pd.Timestamp(2020, 1, 1) + pd.Timedelta(175, unit="D")
        self.assertEqual(ew.ndvi_alarm_date(nd, 2020, range(2015, 2020)), expected)

    def test_ndvi_alarm_ignores_composite_before_window(self):
        nd = self._ndvi_world(129)          # провал 9 мая: старт раньше 21 мая
        self.assertIsNone(ew.ndvi_alarm_date(nd, 2020, range(2015, 2020)))

    def test_ndvi_alarm_refuses_leakage(self):
        with self.assertRaises(ValueError):
            ew.ndvi_alarm_date(self._ndvi_world(161), 2020, [2015, 2020])

    def test_power_alarm(self):
        days = []
        for y in range(2015, 2021):
            for d in pd.date_range(f"{y}-05-01", f"{y}-06-30"):
                days.append({"date": d, "precip_mm": 1.0 + (y - 2015) * 0.5 if y != 2020 else 0.1})
        df = pd.DataFrame(days)
        self.assertEqual(ew.power_alarm_date(df, range(2015, 2020), 2020), pd.Timestamp("2020-06-30"))
        self.assertIsNone(ew.power_alarm_date(df, [2015, 2016, 2017, 2018], 2019))


# --- Упреждение, метрики, выбор -----------------------------------------------
class LeadAndMetricTests(unittest.TestCase):
    def test_lead_sign(self):
        self.assertEqual(ew.lead_days(pd.Timestamp("2021-06-10"), pd.Timestamp("2021-06-30")), 20)
        self.assertEqual(ew.lead_days(pd.Timestamp("2021-06-30"), pd.Timestamp("2021-06-10")), -20)
        self.assertEqual(ew.lead_days(pd.Timestamp("2021-06-10"), pd.Timestamp("2021-06-10")), 0)

    def test_lead_none_when_missing(self):
        self.assertIsNone(ew.lead_days(None, pd.Timestamp("2021-06-10")))
        self.assertIsNone(ew.lead_days(pd.Timestamp("2021-06-10"), pd.NaT))

    def test_confusion_and_rates_by_hand(self):
        pred = [1, 1, 1, 0, 0, 0, 0, 1]
        truth = [1, 1, 0, 1, 0, 0, 0, 0]
        c = ew.confusion_counts(pred, truth)
        self.assertEqual(c, {"tp": 2, "fp": 2, "fn": 1, "tn": 3})
        r = ew.rates(c)
        self.assertAlmostEqual(r["precision"], 0.5)
        self.assertAlmostEqual(r["recall"], 2 / 3)
        self.assertAlmostEqual(r["false_alarm_rate"], 0.4)
        self.assertAlmostEqual(r["youden"], 2 / 3 - 0.4)

    def test_degenerate_no_events(self):
        r = ew.rates(ew.confusion_counts([1, 0, 1], [0, 0, 0]))
        self.assertIsNone(r["recall"])
        self.assertIsNone(r["youden"])
        self.assertEqual(r["precision"], 0.0)

    def test_degenerate_all_events(self):
        r = ew.rates(ew.confusion_counts([1, 0], [1, 1]))
        self.assertIsNone(r["false_alarm_rate"])
        self.assertIsNone(r["youden"])

    def test_degenerate_no_alarms(self):
        r = ew.rates(ew.confusion_counts([0, 0, 0, 0], [1, 0, 1, 0]))
        self.assertIsNone(r["precision"])
        self.assertEqual(r["recall"], 0.0)
        self.assertEqual(r["youden"], 0.0)

    def test_always_and_never_have_zero_youden(self):
        truth = [1, 0, 0, 1, 0]
        self.assertEqual(ew.rates(ew.confusion_counts([1] * 5, truth))["youden"], 0.0)
        self.assertEqual(ew.rates(ew.confusion_counts([0] * 5, truth))["youden"], 0.0)

    def test_select_rule_max_youden_and_tiebreak(self):
        good = {"tp": 8, "fp": 1, "fn": 2, "tn": 9}
        worse = {"tp": 5, "fp": 5, "fn": 5, "tn": 5}
        pooled = {rule: worse for rule in ew.RULES}
        pooled[(-1.25, 2)] = good
        self.assertEqual(ew.select_rule(pooled), (-1.25, 2))
        pooled[(-1.0, 1)] = good                      # ничья -> строже первым (в RULES раньше)
        self.assertEqual(ew.select_rule(pooled), (-1.25, 2))

    def test_select_rule_none_when_undefined(self):
        empty = {"tp": 0, "fp": 2, "fn": 0, "tn": 3}      # нет событий -> Юден не определён
        self.assertIsNone(ew.select_rule({rule: empty for rule in ew.RULES}))

    def test_add_counts(self):
        total = ew.add_counts([{"tp": 1, "fp": 2, "fn": 3, "tn": 4}, {"tp": 1, "fp": 1, "fn": 1, "tn": 1}])
        self.assertEqual(total, {"tp": 2, "fp": 3, "fn": 4, "tn": 5})


# --- Бутстреп ------------------------------------------------------------------
class BootstrapTests(unittest.TestCase):
    def test_resamples_years_with_replacement(self):
        per_year = {y: y for y in YEARS}
        samples = []
        ew.bootstrap_by_year(per_year, lambda s: samples.append(list(s)) or 0.0, 200, seed=7)
        self.assertEqual(len(samples), 200)
        self.assertTrue(all(len(s) == len(YEARS) and set(s) <= set(YEARS) for s in samples))
        self.assertTrue(any(len(set(s)) < len(s) for s in samples))         # есть повторы лет
        self.assertTrue(any(len(set(s)) < len(YEARS) for s in samples))     # не всегда все годы

    def test_deterministic(self):
        per_year = {y: float(y) for y in YEARS}
        a = ew.bootstrap_by_year(per_year, lambda s: float(np.mean(s)), 50, seed=3)
        b = ew.bootstrap_by_year(per_year, lambda s: float(np.mean(s)), 50, seed=3)
        self.assertEqual(a, b)

    def test_points_are_not_resampled_independently(self):
        # единицей выборки является год целиком: объект года неделим
        per_year = {y: ("block", y) for y in YEARS}
        out = ew.bootstrap_by_year(per_year, lambda s: float(all(item[0] == "block" for item in s)), 20, seed=1)
        self.assertEqual(set(out), {1.0})

    def test_percentile_ci(self):
        lo, hi = ew.percentile_ci(list(range(101)))
        self.assertAlmostEqual(lo, 2.5)
        self.assertAlmostEqual(hi, 97.5)
        self.assertIsNone(ew.percentile_ci([None, math.nan]))


# --- Исходы, регион, утечки, нулевой тест -------------------------------------
class OutcomeTests(unittest.TestCase):
    def test_region_event_needs_half_of_points(self):
        cell = pd.DataFrame({
            "unit": ["a", "b", "c", "d"], "year": [2020] * 4, "event": [1.0, 1.0, 0.0, 0.0],
            "smai_-1.50_3": pd.to_datetime(["2020-06-10", "2020-06-20", pd.NaT, "2020-07-10"])})
        reg = ew.region_outcomes(cell, {k: "r" for k in "abcd"}, min_points=2)
        self.assertEqual(len(reg), 1)
        self.assertEqual(reg["event"].iloc[0], 1.0)                      # 2 из 4 = 50 %
        self.assertEqual(reg["smai_-1.50_3"].iloc[0], pd.Timestamp("2020-06-20"))   # 2-я по порядку дата

    def test_region_alarm_absent_below_half(self):
        cell = pd.DataFrame({
            "unit": ["a", "b", "c", "d", "e"], "year": [2020] * 5, "event": [0.0] * 5,
            "smai_-1.50_3": pd.to_datetime(["2020-06-10", "2020-06-20", pd.NaT, pd.NaT, pd.NaT])})
        reg = ew.region_outcomes(cell, {k: "r" for k in "abcde"}, min_points=2)
        self.assertTrue(pd.isna(reg["smai_-1.50_3"].iloc[0]))            # 2 < ceil(5/2)=3

    def test_region_skipped_when_few_points(self):
        cell = pd.DataFrame({"unit": ["a"], "year": [2020], "event": [1.0],
                             "smai_-1.50_3": pd.to_datetime([pd.NaT])})
        self.assertTrue(ew.region_outcomes(cell, {"a": "r"}, min_points=5).empty)

    def test_undefined_events_excluded_from_counts(self):
        out = pd.DataFrame({"unit": ["a", "b"], "year": [2020, 2020], "event": [math.nan, 1.0],
                            "x": pd.to_datetime(["2020-06-10", "2020-06-10"])})
        self.assertEqual(ew.year_counts(out, "x"), {2020: {"tp": 1, "fp": 0, "fn": 0, "tn": 0}})


class LeakageTests(unittest.TestCase):
    YEARS8 = list(range(2015, 2023))

    def test_changing_year_Y_does_not_change_fold_Y_rule(self):
        dek, nd = make_world(10, self.YEARS8, seed=11, coupled=True)
        region_of = {pid: "r" for pid in dek}
        base = ew.nested_selection(dek, nd, self.YEARS8, region_of, min_points=2)
        for held in (2016, 2019, 2022):
            dek2 = {pid: df.copy() for pid, df in dek.items()}
            nd2 = {pid: df.copy() for pid, df in nd.items()}
            for pid in dek2:
                mask = dek2[pid]["date"].dt.year == held
                dek2[pid].loc[mask, "soil_moisture"] = 0.02           # экстремальная засуха в году Y
                nd2[pid].loc[nd2[pid]["year"] == held, "ndvi"] = 0.05  # и обвал NDVI
            changed = ew.nested_selection(dek2, nd2, self.YEARS8, region_of, min_points=2)
            self.assertEqual(base[held], changed[held], f"утечка года {held} в выбор правила для фолда {held}")

    def test_mutation_actually_changes_heldout_outcome(self):
        dek, nd = make_world(6, self.YEARS8, seed=11, coupled=True)
        out = ew.cell_year_outcomes(dek, nd, {}, self.YEARS8, [2019], with_ndvi_alarm=False, with_power=False)
        dek2 = {pid: df.assign(soil_moisture=np.where(df["date"].dt.year == 2019, 0.02, df["soil_moisture"]))
                for pid, df in dek.items()}
        out2 = ew.cell_year_outcomes(dek2, nd, {}, self.YEARS8, [2019], with_ndvi_alarm=False, with_power=False)
        self.assertFalse(out.equals(out2))

    def test_training_outcomes_exclude_heldout_from_norms(self):
        dek, nd = make_world(4, self.YEARS8, seed=5, coupled=True)
        a = ew.cell_year_outcomes(dek, nd, {}, self.YEARS8, [2016], excluded=(2019,),
                                  with_ndvi_alarm=False, with_power=False)
        for pid in dek:
            dek[pid].loc[dek[pid]["date"].dt.year == 2019, "soil_moisture"] = 0.0
        nd = {pid: df.assign(ndvi=np.where(df["year"] == 2019, 0.0, df["ndvi"])) for pid, df in nd.items()}
        b = ew.cell_year_outcomes(dek, nd, {}, self.YEARS8, [2016], excluded=(2019,),
                                  with_ndvi_alarm=False, with_power=False)
        pd.testing.assert_frame_equal(a, b)

    def test_smai_baseline_override_refuses_target_in_baseline(self):
        dek, nd = make_world(2, self.YEARS8, seed=5, coupled=True)
        with self.assertRaises(ValueError):
            ew.cell_year_outcomes(dek, nd, {}, self.YEARS8, [2016], smai_baseline=[2015, 2016, 2017],
                                  with_ndvi_alarm=False, with_power=False)


class NullAndSignalTests(unittest.TestCase):
    def test_null_noise_out_of_sample_youden_near_zero(self):
        years = list(range(2015, 2025))
        dek, nd = make_world(40, years, seed=2026, coupled=False)
        counts, _ = oos_counts(dek, nd, years)
        youden = ew.rates(counts)["youden"]
        self.assertIsNotNone(youden)
        self.assertLess(abs(youden), 0.2, f"out-of-sample Youden на шуме = {youden:.3f}")

    def test_signal_is_detected_out_of_sample(self):
        years = list(range(2015, 2025))
        dek, nd = make_world(12, years, seed=5, coupled=True)
        counts, _ = oos_counts(dek, nd, years)
        self.assertGreater(ew.rates(counts)["youden"], 0.3)


if __name__ == "__main__":
    unittest.main()
