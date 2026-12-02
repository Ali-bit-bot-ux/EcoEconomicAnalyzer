"""Тесты modules/indices.py: SMAI, декады, тревога, радарные индексы."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules import indices as ix  # noqa: E402
from modules.indices import (  # noqa: E402
    calculate_radar_psi,
    calculate_rvi,
    db_to_linear,
    dekad_key,
    first_alarm,
    smai_dekadal,
    smai_rolling,
)

HYDRO_PATH = ROOT / "data" / "processed" / "hydroborder_regions.parquet"
REAL_2026_BASELINE = range(2015, 2026)  # SMAI_BASELINE_YEARS в scripts/build_real_2026.py


def _dekad_frame(values_by_year, month=6, day=5):
    """По одному наблюдению на год: {год: влажность}."""
    return pd.DataFrame({
        "date": [pd.Timestamp(year=y, month=month, day=day) for y in values_by_year],
        "soil_moisture": list(values_by_year.values()),
    })


class DekadKeyTests(unittest.TestCase):
    def test_edges(self):
        dates = pd.to_datetime(["2021-06-10", "2021-06-11", "2021-06-20", "2021-06-21", "2021-07-31"])
        self.assertEqual(dekad_key(dates).tolist(), [61, 62, 62, 63, 73])

    def test_feb_leap_and_common(self):
        dates = pd.to_datetime(["2020-02-28", "2020-02-29", "2021-02-28"])
        self.assertEqual(dekad_key(dates).tolist(), [23, 23, 23])

    def test_accepts_series_and_does_not_mutate(self):
        s = pd.Series(pd.to_datetime(["2021-01-01", "2021-12-31"]))
        before = s.copy()
        self.assertEqual(dekad_key(s).tolist(), [11, 123])
        pd.testing.assert_series_equal(s, before)

    def test_nat_rejected(self):
        with self.assertRaises(ValueError):
            dekad_key(pd.to_datetime(["2021-01-01", None]))


class SmaiDekadalTests(unittest.TestCase):
    def setUp(self):
        base = {2015: 0.20, 2016: 0.30, 2017: 0.25, 2018: 0.35}
        self.frame = _dekad_frame({**base, 2021: 0.10})
        self.years = [2015, 2016, 2017, 2018]

    def test_hand_computed(self):
        out = smai_dekadal(self.frame, self.years, 2021)
        self.assertEqual(len(out), 1)
        row = out.iloc[0]
        mu = 0.275
        sigma = float(np.std([0.20, 0.30, 0.25, 0.35], ddof=1))
        self.assertAlmostEqual(row["mu"], mu, places=12)
        self.assertAlmostEqual(row["sigma"], sigma, places=12)
        self.assertEqual(row["n_baseline_years"], 4)
        self.assertEqual(row["period"], 61)
        self.assertAlmostEqual(row["smai"], (0.10 - mu) / sigma, places=12)

    def test_leakage_raises(self):
        with self.assertRaises(ValueError):
            smai_dekadal(self.frame, self.years + [2021], 2021)

    def test_too_few_baseline_years_is_nan(self):
        out = smai_dekadal(self.frame, [2015, 2016], 2021)
        self.assertEqual(out.iloc[0]["n_baseline_years"], 2)
        self.assertTrue(np.isnan(out.iloc[0]["smai"]))
        self.assertEqual(ix.MIN_BASELINE_YEARS, 3)

    def test_constant_series_uses_sigma_floor(self):
        frame = _dekad_frame({2015: 0.2, 2016: 0.2, 2017: 0.2, 2021: 0.18})
        row = smai_dekadal(frame, [2015, 2016, 2017], 2021).iloc[0]
        self.assertEqual(row["sigma"], 0.01)
        self.assertAlmostEqual(row["smai"], -2.0, places=12)

    def test_empty_input(self):
        empty = pd.DataFrame({"date": pd.to_datetime([]), "soil_moisture": []})
        out = smai_dekadal(empty, self.years, 2021)
        self.assertTrue(out.empty)
        self.assertEqual(list(out.columns), ix.DEKADAL_COLUMNS)

    def test_nan_soil_moisture_ignored_and_not_mutated(self):
        frame = self.frame.copy()
        extra = pd.DataFrame({"date": [pd.Timestamp("2021-06-09")], "soil_moisture": [np.nan]})
        frame = pd.concat([frame, extra], ignore_index=True)
        before = frame.copy()
        out = smai_dekadal(frame, self.years, 2021)
        pd.testing.assert_frame_equal(frame, before)
        self.assertEqual(out.iloc[0]["date"], pd.Timestamp("2021-06-05"))
        self.assertAlmostEqual(out.iloc[0]["sm"], 0.10)

    def test_all_nan_target_dekad_dropped(self):
        frame = self.frame.copy()
        frame.loc[frame["date"].dt.year == 2021, "soil_moisture"] = np.nan
        self.assertTrue(smai_dekadal(frame, self.years, 2021).empty)

    def test_day_31_belongs_to_dekad_3(self):
        frame = pd.DataFrame({
            "date": pd.to_datetime(["2020-07-25", "2020-07-31", "2021-07-30", "2021-07-31"]),
            "soil_moisture": [0.2, 0.4, 0.1, 0.1],
        })
        out = smai_dekadal(frame, [2020], 2021)
        self.assertEqual(out["period"].tolist(), [73])
        self.assertAlmostEqual(out.iloc[0]["mu"], 0.3)
        self.assertEqual(out.iloc[0]["date"], pd.Timestamp("2021-07-31"))


class FirstAlarmTests(unittest.TestCase):
    def _dek(self, smais):
        n = len(smais)
        return pd.DataFrame({
            "period": [51 + i for i in range(n)],
            "date": pd.date_range("2021-05-10", periods=n, freq="10D"),
            "smai": smais,
        })

    def test_first_hit_and_not_censored(self):
        alarm = first_alarm(self._dek([0.0, -1.0, -1.6, -2.0]))
        self.assertEqual(alarm.period, 53)
        self.assertEqual(alarm.date, pd.Timestamp("2021-05-30"))
        self.assertFalse(alarm.left_censored)

    def test_left_censored_when_first_evaluated_dekad(self):
        alarm = first_alarm(self._dek([-2.0, -2.5]))
        self.assertTrue(alarm.left_censored)

    def test_nan_leading_dekads_not_counted_as_evaluated(self):
        alarm = first_alarm(self._dek([np.nan, -2.0, -2.5]))
        self.assertTrue(alarm.left_censored)
        self.assertEqual(alarm.period, 52)

    def test_threshold_is_strict_and_none(self):
        self.assertIsNone(first_alarm(self._dek([-1.5, -1.0])))
        self.assertIsNone(first_alarm(self._dek([np.nan])))
        self.assertIsNone(first_alarm(self._dek([])))


class SmaiRollingTests(unittest.TestCase):
    def _frame(self):
        dates = pd.date_range("2015-01-01", "2016-12-31", freq="D")
        sm = 0.2 + 0.05 * np.sin(np.arange(len(dates)) / 20.0)
        return pd.DataFrame({"date": dates, "soil_moisture": sm, "basin": "x"})

    def test_matches_manual_formula_and_keeps_inputs(self):
        frame = self._frame()
        before = frame.copy()
        out = smai_rolling(frame, [2015], window_days=90)
        pd.testing.assert_frame_equal(frame, before)
        roll = frame["soil_moisture"].rolling(90, min_periods=10).mean()
        np.testing.assert_allclose(out["sm_rolling_90d"], roll, equal_nan=True)
        mask = frame["date"].dt.year == 2015
        stats = roll[mask].groupby(frame["date"].dt.month[mask]).agg(["mean", "std"])
        i = 400
        month = frame["date"][i].month
        sigma = max(stats.loc[month, "std"], 0.01)
        expected = (roll[i] - stats.loc[month, "mean"]) / sigma
        self.assertAlmostEqual(out["smai"][i], expected, places=12)
        self.assertEqual(out["month"].dtype, np.int32)
        self.assertEqual(out["year"].dtype, np.int32)
        self.assertEqual(out.columns[0], "date")
        self.assertIn("basin", out.columns)

    def test_window_counts_rows_not_days(self):
        # 100 наблюдений раз в 10 суток: 90 строк = 900 суток
        dates = pd.date_range("2015-01-01", periods=100, freq="10D")
        frame = pd.DataFrame({"date": dates, "soil_moisture": np.arange(100) / 100.0})
        out = smai_rolling(frame, [2015], window_days=90)
        self.assertAlmostEqual(out["sm_rolling_90d"].iloc[-1], np.mean(np.arange(10, 100) / 100.0))

    def test_levels_and_nan_sigma_fallback(self):
        self.assertEqual(
            ix.classify_smai([-2.5, -1.5, -0.7, 0.0, 1.5, 2.5, np.nan]).tolist(),
            ["SEVERE_DRY", "DRY", "SLIGHTLY_DRY", "NORMAL", "SLIGHTLY_WET", "WET", "NORMAL"],
        )
        # один год нормы и один месяц: std не определено -> 0.02
        dates = pd.date_range("2015-03-01", periods=12, freq="D")
        frame = pd.DataFrame({"date": dates, "soil_moisture": 0.3})
        # единственная строка нормы в месяце невозможна при 12 днях, поэтому проверяем clip
        out = smai_rolling(frame, [2015])
        self.assertTrue((out["sm_std"] == 0.01).all())

    def test_empty_and_missing_columns(self):
        empty = pd.DataFrame({"date": pd.to_datetime([]), "soil_moisture": []})
        self.assertTrue(smai_rolling(empty, [2015]).empty)
        with self.assertRaises(ValueError):
            smai_rolling(pd.DataFrame({"date": []}), [2015])

    def test_nan_soil_moisture_does_not_break(self):
        frame = self._frame()
        frame.loc[100:110, "soil_moisture"] = np.nan
        out = smai_rolling(frame, [2015])
        self.assertEqual(len(out), len(frame))
        self.assertTrue(np.isfinite(out["smai"].iloc[400]))


@unittest.skipUnless(HYDRO_PATH.exists(), "hydroborder_regions.parquet отсутствует")
class StoredHydroRegressionTests(unittest.TestCase):
    """
    smai_rolling, применённый к сохранённым soil_moisture, воспроизводит
    сохранённый smai. В build_real_2026 из строк первых 9 наблюдений (rolling
    NaN) сделан dropna, поэтому на сохранённых данных:
      * sm_rolling_90d совпадает точно со строки 89 (окно из 90 строк уже не
        захватывает сброшенный прогрев) - допуск 1e-12;
      * норма (sm_mean/sm_std) по месяцам 4-7 искажена из-за строк 0..88 2015
        года, поэтому smai сравниваем только в месяцах 1-3 и 8-12 - допуск 1e-9.
    """

    def test_reproduces_stored_smai(self):
        stored = pd.read_parquet(HYDRO_PATH)
        checked = 0
        for region_id, group in stored.groupby("region_id"):
            group = group.sort_values("date").reset_index(drop=True)
            out = smai_rolling(
                group[["date", "soil_moisture"]], REAL_2026_BASELINE
            ).sort_values("date").reset_index(drop=True)
            tail = slice(89, None)
            np.testing.assert_allclose(
                out["sm_rolling_90d"][tail], group["sm_rolling_90d"][tail], atol=1e-12, err_msg=region_id
            )
            legit = (group.index >= 89) & ~group["month"].isin([4, 5, 6, 7])
            np.testing.assert_allclose(
                out["smai"][legit], group["smai"][legit], atol=1e-9, err_msg=region_id
            )
            self.assertTrue(
                (out["anomaly_level"][legit] == group["anomaly_level"][legit]).all(), region_id
            )
            checked += int(legit.sum())
        self.assertGreater(checked, 1000)


class RadarIndexTests(unittest.TestCase):
    def test_psi_reference_value(self):
        self.assertAlmostEqual(float(calculate_radar_psi(-11.5, -17.4)), 0.2045, places=3)

    def test_rvi_is_four_times_psi(self):
        vv = np.array([-11.5, -8.0, -20.0])
        vh = np.array([-17.4, -14.0, -19.0])
        np.testing.assert_allclose(calculate_rvi(vv, vh), 4 * calculate_radar_psi(vv, vh), rtol=1e-12)

    def test_hand_values_linear(self):
        self.assertAlmostEqual(float(calculate_radar_psi(0.1, 0.01, input_db=False)), 1 / 11, places=14)
        self.assertAlmostEqual(float(db_to_linear(-10)), 0.1)

    def test_psi_overflow_safe(self):
        self.assertAlmostEqual(float(calculate_radar_psi(3000, 3000)), 0.5)
        self.assertAlmostEqual(float(calculate_radar_psi(1e308, 1e308, input_db=False)), 0.5)

    def test_shared_validation(self):
        for func in (calculate_rvi, calculate_radar_psi):
            with self.assertRaises(ValueError):
                func([0.0, 1.0], [1.0], input_db=False)
            with self.assertRaises(ValueError):
                func(-1.0, 1.0, input_db=False)
            with self.assertRaises(ValueError):
                func(0.0, 0.0, input_db=False)
            with self.assertRaises(ValueError):
                func(np.nan, -10)
            self.assertEqual(func([], []).shape, (0,))

    def test_space_segment_reexports_same_functions(self):
        from modules import space_segment
        self.assertIs(space_segment.calculate_rvi, calculate_rvi)
        self.assertIs(space_segment.calculate_radar_psi, calculate_radar_psi)
        self.assertIs(space_segment.db_to_linear, db_to_linear)


if __name__ == "__main__":
    unittest.main()
