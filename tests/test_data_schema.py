"""Schema checks for dashboard data files (dashboard.data_access.read_processed)."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from config.settings import PROCESSED_DIR
from dashboard.context import build_dashboard_data, compute_metrics
from dashboard.data_access import DATA_FILES, REQUIRED_COLUMNS, get_demo_data, read_processed
from config.settings import TARGET_CROPS


class TestDataSchema(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for filename in list(DATA_FILES.values()) + ["causality_report.json"]:
            src = PROCESSED_DIR / filename
            if src.exists():
                shutil.copy2(src, self.tmp / filename)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_file_has_a_schema(self):
        self.assertEqual(set(DATA_FILES), set(REQUIRED_COLUMNS))

    def test_committed_data_passes_schema(self):
        data = read_processed(PROCESSED_DIR)
        self.assertEqual(data["schema_issues"], [])
        for key in DATA_FILES:
            self.assertIsNotNone(data[key], key)

    def test_missing_column_disables_frame_and_names_it(self):
        path = self.tmp / DATA_FILES["hydroborder_regions"]
        pd.read_parquet(path).drop(columns=["smai"]).to_parquet(path)
        data = read_processed(self.tmp)
        self.assertIsNone(data["hydroborder_regions"])
        issue = next(i for i in data["schema_issues"] if i["key"] == "hydroborder_regions")
        self.assertEqual(issue["missing"], ["smai"])
        self.assertEqual(issue["file"], "hydroborder_regions.parquet")
        self.assertIsNotNone(data["economics"])

    def test_corrupt_file_is_reported_not_raised(self):
        (self.tmp / DATA_FILES["vuln_map_regions"]).write_bytes(b"not a parquet file")
        data = read_processed(self.tmp)
        self.assertIsNone(data["vuln_map_regions"])
        issue = next(i for i in data["schema_issues"] if i["key"] == "vuln_map_regions")
        self.assertTrue(issue["error"])

    def test_corrupt_causality_json_is_reported(self):
        (self.tmp / "causality_report.json").write_text("{broken", encoding="utf-8")
        data = read_processed(self.tmp)
        self.assertIsNone(data["causality"])
        self.assertTrue(any(i["key"] == "causality" for i in data["schema_issues"]))

    def test_dashboard_still_computes_with_broken_files(self):
        for key in ("vuln_map_regions", "hydroborder_regions", "phenoshift_regions"):
            path = self.tmp / DATA_FILES[key]
            pd.read_parquet(path).drop(columns=["region_id"]).to_parquet(path)
        data_raw = read_processed(self.tmp)
        self.assertEqual(len(data_raw["schema_issues"]), 3)
        wheat = TARGET_CROPS["spring_wheat"]
        data = build_dashboard_data(data_raw, get_demo_data(), region_key="sko", selected_year=2026, lang="kk")
        self.assertFalse(data.regional_data_available)
        m = compute_metrics(data, selected_year=2026, shock_ili_smai=-20,
                            crop_kc=wheat["kc"], crop_info=wheat, lang="kk")
        self.assertIsNone(m.df_vuln)
        self.assertEqual(m.high_risk_count, 0)


if __name__ == "__main__":
    unittest.main()
