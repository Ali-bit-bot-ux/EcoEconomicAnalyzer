"""Срок упреждения бэктеста 2021 считается из данных и честно помечает нижнюю оценку."""

import sys
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import PROCESSED_DIR
from dashboard.context import backtest_lead
from modules.indices import first_alarm, smai_dekadal


class TestBacktestLead(unittest.TestCase):
    def setUp(self):
        self.backtest = pd.read_parquet(PROCESSED_DIR / "backtest_2021_regions.parquet")

    def test_committed_backtest_matches_formula(self):
        """Файл бэктеста соответствует текущей формуле (31-е число входит в третью декаду)."""
        hydro = pd.read_parquet(PROCESSED_DIR / "hydroborder_regions.parquet")
        for region, stored in self.backtest.groupby("region_id"):
            full = smai_dekadal(hydro[hydro["region_id"] == region], range(2015, 2021), 2021)
            season = full[full["period"].between(51, 93)]
            self.assertEqual(len(stored), 15, region)
            for got, want in zip(stored.sort_values("date")["smai"], season["smai"]):
                self.assertAlmostEqual(got, want, places=9)
            alarm, lead = first_alarm(season), backtest_lead(self.backtest, region)
            self.assertEqual(lead.date, alarm.date)
            self.assertEqual(lead.is_lower_bound, alarm.left_censored)

    def test_known_leads(self):
        leads = {r: backtest_lead(self.backtest, r) for r in ("sko", "kostanay", "akmola", "pavlodar")}
        self.assertEqual({r: v.days for r, v in leads.items()},
                         {"sko": 66, "kostanay": 45, "akmola": 25, "pavlodar": 35})
        self.assertEqual([r for r, v in leads.items() if v.is_lower_bound], ["sko"])

    def test_text_marks_lower_bound_in_both_languages(self):
        self.assertEqual(backtest_lead(self.backtest, "sko").text("ru"), "≥ 66 дней")
        self.assertEqual(backtest_lead(self.backtest, "sko").text("kk"), "≥ 66 күн")
        self.assertEqual(backtest_lead(self.backtest, "akmola").text("ru"), "25 дней")

    def test_no_data_or_no_alarm_gives_none(self):
        self.assertIsNone(backtest_lead(None, "sko"))
        self.assertIsNone(backtest_lead(self.backtest, "unknown"))
        self.assertIsNone(backtest_lead(self.backtest.assign(smai=0.0), "sko"))


if __name__ == "__main__":
    unittest.main()
