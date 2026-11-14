"""Unit tests for dashboard.context: data selection, What-If shock and risk counts."""

import sys
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import GRAIN_BELT_REGIONS, TARGET_CROPS
from dashboard.context import build_dashboard_data, compute_metrics
from dashboard.data_access import get_demo_data, load_data

WHEAT = TARGET_CROPS["spring_wheat"]


class TestDashboardContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = load_data()
        cls.demo = get_demo_data()

    def _data(self, region="sko", year=2026, lang="ru"):
        return build_dashboard_data(self.raw, self.demo, region_key=region, selected_year=year, lang=lang)

    def _metrics(self, data, year=2026, shock=0, crop=WHEAT, lang="ru"):
        return compute_metrics(data, selected_year=year, shock_ili_smai=shock,
                               crop_kc=crop["kc"], crop_info=crop, lang=lang)

    def test_regional_data_is_used_for_every_region(self):
        for region in GRAIN_BELT_REGIONS:
            data = self._data(region)
            self.assertTrue(data.regional_data_available, region)
            self.assertFalse(data.using_demo, region)
            if data.df_vuln is not None and "region_id" in data.df_vuln.columns:
                self.assertEqual(set(data.df_vuln["region_id"]), {region})

    def test_regions_produce_different_psi(self):
        values = {r: self._metrics(self._data(r)).current_psi for r in GRAIN_BELT_REGIONS}
        self.assertGreater(len(set(round(v, 6) for v in values.values())), 1, values)

    def test_no_shock_means_zero_shock_factor(self):
        m = self._metrics(self._data(), shock=0)
        self.assertEqual(m.shock_factor, 0.0)

    def test_shock_lowers_psi_and_smai_and_raises_price(self):
        data = self._data()
        base = self._metrics(data, shock=0)
        shocked = self._metrics(data, shock=-30)
        self.assertAlmostEqual(shocked.shock_factor, 0.30)
        self.assertLess(shocked.current_psi, base.current_psi)
        self.assertLess(shocked.smai_current, base.smai_current)
        self.assertGreater(shocked.wheat_price, base.wheat_price)
        self.assertLess(shocked.grain_prod, base.grain_prod)

    def test_shock_does_not_mutate_inputs(self):
        data = self._data()
        before = data.df_vuln["vuln_score"].copy()
        self._metrics(data, shock=-50)
        pd.testing.assert_series_equal(data.df_vuln["vuln_score"], before)

    def test_sensitive_crop_suffers_more_than_tolerant(self):
        data = self._data()
        crops = sorted(TARGET_CROPS.values(), key=lambda c: c["kc"] / max(c.get("drought_tolerance_score", 3.5), 1.0))
        tolerant, sensitive = crops[0], crops[-1]
        m_tol = self._metrics(data, shock=-30, crop=tolerant)
        m_sen = self._metrics(data, shock=-30, crop=sensitive)
        self.assertGreater(m_sen.crop_sensitivity, m_tol.crop_sensitivity)
        self.assertLess(m_sen.current_psi, m_tol.current_psi)

    def test_risk_counts_match_vulnerability_frame(self):
        m = self._metrics(self._data(), shock=-40)
        self.assertEqual(m.high_risk_count, int((m.df_vuln["risk_level"] == "HIGH").sum()))
        self.assertEqual(m.moderate_risk_count, int((m.df_vuln["risk_level"] == "MEDIUM").sum()))

    def test_missing_vulnerability_does_not_invent_farms(self):
        raw = dict(self.raw, vuln_map_regions=None, vuln_map=None)
        data = build_dashboard_data(raw, self.demo, region_key="sko", selected_year=2026, lang="ru")
        m = self._metrics(data, shock=-50)
        self.assertIsNone(m.df_vuln)
        self.assertEqual((m.high_risk_count, m.moderate_risk_count), (0, 0))

    def test_drought_year_is_high_risk_and_bilingual(self):
        data = self._data(year=2021)
        self.assertEqual(self._metrics(data, year=2021, lang="kk").risk_level_text, "ЖОҒАРЫ")
        self.assertEqual(self._metrics(data, year=2021, lang="ru").risk_level, "HIGH")


if __name__ == "__main__":
    unittest.main()
