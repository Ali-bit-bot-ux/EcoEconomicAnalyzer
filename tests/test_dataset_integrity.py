# -*- coding: utf-8 -*-
"""
Offline integrity tests for the AgroAdvisor dataset (dataset/*.json).

Guards the honesty rules of the project: no unverifiable citations, every
practice carries an evidence status, matrix entries only recommend practices
that are applicable to their soil, and every new text exists in KK and RU.
Run: python -m unittest tests.test_dataset_integrity
"""

import copy
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.dataset_loader import DroughtDataset, DATASET_DIR  # noqa: E402
from src.drought_advisor import DroughtAdvisor, evidence_label  # noqa: E402

ALLOWED_EVIDENCE = {"literature", "partial", "unverified"}
ALLOWED_ACCESS = {"abstract", "full_text", "metadata_only"}
KAZAKH_ONLY = re.compile(r"[әғқңөұүһіӘҒҚҢӨҰҮҺІ]")

REMOVED_IDS = [
    "REF-GALE-001", "REF-GALE-002", "REF-GALE-003", "REF-GALE-004", "REF-GALE-005",
    "REF-ICARDA-001", "REF-KAZNIIZIR-001", "ICARDA-RR-2021-07", "KAZ-AGRO-2023-PUB",
    "GALE|", "gale_reference_ids", "doi_or_gale_doc_id",
]
REMOVED_NAMES = re.compile(r"gale|icarda|казнии|қазнии|қазежөғзи", re.IGNORECASE)


def _read_json(directory, name):
    with open(os.path.join(directory, name), "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(directory, name, data):
    with open(os.path.join(directory, name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _scanned_files():
    files = []
    ds_dir = os.path.join(ROOT, "dataset")
    for name in sorted(os.listdir(ds_dir)):
        if name.endswith((".json", ".csv", ".py")):
            files.append(os.path.join(ds_dir, name))
    src_dir = os.path.join(ROOT, "src")
    for name in sorted(os.listdir(src_dir)):
        if name.endswith(".py"):
            files.append(os.path.join(src_dir, name))
    files.append(os.path.join(ROOT, "dashboard", "agroadvisor_tab.py"))
    return files


class TestDatasetCounts(unittest.TestCase):
    def test_entity_counts(self):
        ds = DroughtDataset()
        self.assertEqual(len(ds.soils), 7)
        self.assertEqual(len(ds.crops), 16)
        self.assertEqual(len(ds.practices), 17)
        self.assertEqual(len(ds.matrix), 10)

    def test_matrix_ids_unchanged(self):
        ids = {m["id"] for m in DroughtDataset().matrix}
        self.assertEqual(ids, {
            "MAT-WHEAT-CHESTNUT", "MAT-WHEAT-CHERNOZEM", "MAT-BARLEY-CHESTNUT",
            "MAT-SUNFLOWER-CHERNOZEM", "MAT-COTTON-SIEROZEM", "MAT-MAIZE-SIEROZEM",
            "MAT-CHICKPEA-CHESTNUT", "MAT-SAFFLOWER-SEMIARID", "MAT-CROPS-SANDY",
            "MAT-CROPS-SOLONETZ",
        })

    def test_loader_validation_is_clean(self):
        self.assertEqual(DroughtDataset().validate_integrity(), [])


class TestNoRemovedSources(unittest.TestCase):
    def test_removed_ids_absent(self):
        for path in _scanned_files():
            with open(path, "r", encoding="utf-8-sig") as f:
                text = f.read()
            for token in REMOVED_IDS:
                self.assertNotIn(token, text, f"{token!r} found in {path}")

    def test_removed_source_names_absent(self):
        for path in _scanned_files():
            with open(path, "r", encoding="utf-8-sig") as f:
                text = f.read()
            m = REMOVED_NAMES.search(text)
            self.assertIsNone(m, f"{m.group(0) if m else ''!r} found in {path}")


class TestReferences(unittest.TestCase):
    def setUp(self):
        self.refs = DroughtDataset().references

    def test_reference_fields(self):
        self.assertIn("REF-FAO-056", self.refs)
        self.assertGreaterEqual(len(self.refs), 8)
        for rid, ref in self.refs.items():
            for key in ("title", "authors", "year", "journal_or_publisher", "source",
                        "key_findings", "key_findings_kk"):
                self.assertTrue(ref.get(key), f"{rid}: missing {key}")
            self.assertTrue(ref.get("doi") or ref.get("url"), f"{rid}: no doi/url")
            self.assertIn(ref.get("access"), ALLOWED_ACCESS, rid)
            self.assertEqual(ref.get("verified_on"), "2026-12-03", rid)

    def test_metadata_only_has_no_numbers(self):
        for rid, ref in self.refs.items():
            if ref["access"] == "metadata_only":
                for key in ("key_findings", "key_findings_kk"):
                    self.assertIsNone(re.search(r"\d", ref[key]), f"{rid}: digits in {key}")

    def test_kk_and_ru_findings_are_in_their_language(self):
        for rid, ref in self.refs.items():
            self.assertRegex(ref["key_findings_kk"], KAZAKH_ONLY, rid)
            self.assertIsNone(KAZAKH_ONLY.search(ref["key_findings"]), rid)

    def test_doi_has_crossref_shape(self):
        for rid, ref in self.refs.items():
            if ref.get("doi"):
                self.assertRegex(ref["doi"], r"^10\.\d{4,9}/\S+$", rid)
                self.assertEqual(ref.get("url"), "https://doi.org/" + ref["doi"], rid)


class TestPracticesAndMatrix(unittest.TestCase):
    def setUp(self):
        self.ds = DroughtDataset()

    def test_practice_evidence_fields(self):
        for pid, p in self.ds.practices.items():
            self.assertIn(p.get("evidence"), ALLOWED_EVIDENCE, pid)
            self.assertIn("reference_ids", p, pid)
            self.assertNotIn("gale_reference_ids", p, pid)
            if p["evidence"] in ("literature", "partial"):
                self.assertTrue(p["reference_ids"], pid)
            self.assertTrue(p.get("evidence_note_ru"), pid)
            self.assertTrue(p.get("evidence_note_kk"), pid)
            self.assertRegex(p["evidence_note_kk"], KAZAKH_ONLY, pid)
            self.assertIsNone(KAZAKH_ONLY.search(p["evidence_note_ru"]), pid)

    def test_matrix_texts_bilingual_and_evidence(self):
        for m in self.ds.matrix:
            mid = m["id"]
            self.assertIn(m.get("evidence"), ALLOWED_EVIDENCE, mid)
            for key in ("scientific_basis", "evidence_note"):
                ru = m.get(key if key == "scientific_basis" else "evidence_note_ru")
                kk = m.get("scientific_basis_kk" if key == "scientific_basis" else "evidence_note_kk")
                self.assertTrue(ru, f"{mid}: {key} ru")
                self.assertTrue(kk, f"{mid}: {key} kk")
                self.assertRegex(kk, KAZAKH_ONLY, f"{mid}: {key} kk")
                self.assertIsNone(KAZAKH_ONLY.search(ru), f"{mid}: {key} ru")

    def test_matrix_practices_applicable_to_soil(self):
        for m in self.ds.matrix:
            for pid in m["recommended_practice_ids"]:
                self.assertIn(m["soil_id"], self.ds.practices[pid]["soil_applicability"],
                              f"{m['id']}: {pid} not applicable")

    def test_solonetz_and_safflower_no_longer_use_subsoiling(self):
        by_id = {m["id"]: m for m in self.ds.matrix}
        for mid in ("MAT-CROPS-SOLONETZ", "MAT-SAFFLOWER-SEMIARID"):
            self.assertNotIn("deep_subsoiling_chiseling", by_id[mid]["recommended_practice_ids"])
            blob = json.dumps(by_id[mid], ensure_ascii=False).lower()
            for word in ("чизел", "щелеван", "глубокую безотвальную", "терең жару"):
                self.assertNotIn(word, blob, f"{mid}: stale text {word!r}")

    def test_references_exist_for_every_practice(self):
        for pid, p in self.ds.practices.items():
            for rid in p["reference_ids"]:
                self.assertIn(rid, self.ds.references, f"{pid}: {rid}")

    def test_no_orphan_references(self):
        used = {rid for p in self.ds.practices.values() for rid in p["reference_ids"]}
        self.assertEqual(set(self.ds.references) - used, set(), "references not used by any practice")


class TestBrokenCopiesAreRejected(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agro_ds_")
        for name in os.listdir(DATASET_DIR):
            if name.endswith(".json"):
                shutil.copy(os.path.join(DATASET_DIR, name), self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _errors(self):
        return DroughtDataset(dataset_dir=self.tmp).validate_integrity()

    def test_pristine_copy_is_clean(self):
        self.assertEqual(self._errors(), [])

    def test_inapplicable_practice_in_matrix(self):
        matrix = _read_json(self.tmp, "soil_crop_mitigation_matrix.json")
        matrix[0]["recommended_practice_ids"].append("gypsum_amendment_solonetz")
        _write_json(self.tmp, "soil_crop_mitigation_matrix.json", matrix)
        self.assertTrue(any("not applicable" in e for e in self._errors()))

    def test_reference_without_doi_and_url(self):
        refs = _read_json(self.tmp, "references.json")
        refs[0].pop("doi", None)
        refs[0].pop("url", None)
        _write_json(self.tmp, "references.json", refs)
        self.assertTrue(any("doi or url" in e for e in self._errors()))

    def test_invalid_evidence_value(self):
        practices = _read_json(self.tmp, "drought_practices.json")
        practices[0]["evidence"] = "proven"
        _write_json(self.tmp, "drought_practices.json", practices)
        self.assertTrue(any("evidence" in e for e in self._errors()))

    def test_partial_without_references(self):
        practices = _read_json(self.tmp, "drought_practices.json")
        target = next(p for p in practices if p["evidence"] == "partial")
        target["reference_ids"] = []
        _write_json(self.tmp, "drought_practices.json", practices)
        self.assertTrue(any("requires at least one reference" in e for e in self._errors()))

    def test_literature_without_references(self):
        practices = _read_json(self.tmp, "drought_practices.json")
        practices[0]["evidence"] = "literature"
        practices[0]["reference_ids"] = []
        _write_json(self.tmp, "drought_practices.json", practices)
        self.assertTrue(any("requires at least one reference" in e for e in self._errors()))

    def test_unknown_reference_id(self):
        practices = _read_json(self.tmp, "drought_practices.json")
        practices[0]["reference_ids"] = list(practices[0]["reference_ids"]) + ["REF-DOES-NOT-EXIST"]
        _write_json(self.tmp, "drought_practices.json", practices)
        self.assertTrue(any("REF-DOES-NOT-EXIST" in e for e in self._errors()))

    def test_unknown_soil_in_matrix(self):
        matrix = _read_json(self.tmp, "soil_crop_mitigation_matrix.json")
        matrix[0]["soil_id"] = "no_such_soil"
        _write_json(self.tmp, "soil_crop_mitigation_matrix.json", matrix)
        self.assertTrue(any("no_such_soil" in e for e in self._errors()))

    def test_invalid_access_value(self):
        refs = _read_json(self.tmp, "references.json")
        refs[0]["access"] = "full_pdf_trust_me"
        _write_json(self.tmp, "references.json", refs)
        self.assertTrue(any("access" in e for e in self._errors()))


class TestAdvisorAllPairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = DroughtDataset()
        cls.advisor = DroughtAdvisor(cls.ds)

    def test_all_112_pairs_both_languages(self):
        self.assertEqual(len(self.ds.crops) * len(self.ds.soils), 112)
        for lang in ("kk", "ru"):
            for crop in self.ds.crops.values():
                for soil in self.ds.soils.values():
                    rm = self.advisor.generate_roadmap(
                        crop["name_ru"], soil["name_ru"], lang=lang)
                    ctx = f"{crop['id']}/{soil['id']}/{lang}"
                    self.assertEqual(rm["status"], "success", ctx)
                    self.assertTrue(rm["recommended_practices"], ctx)
                    self.assertTrue(rm["scientific_basis"], ctx)
                    self.assertIn(rm["evidence"], ALLOWED_EVIDENCE, ctx)
                    self.assertTrue(self.advisor.format_roadmap_markdown(rm), ctx)
                    for p in rm["recommended_practices"]:
                        self.assertIn(p["evidence"], ALLOWED_EVIDENCE, ctx)
                        self.assertEqual(p["evidence_label"], evidence_label(p["evidence"], lang), ctx)
                        self.assertTrue(p["evidence_note"], ctx)
                        if lang == "kk":
                            self.assertRegex(p["evidence_label"], KAZAKH_ONLY, ctx)
                            self.assertRegex(p["evidence_note"], KAZAKH_ONLY, ctx)
                        else:
                            self.assertIsNone(KAZAKH_ONLY.search(p["evidence_label"]), ctx)
                            self.assertIsNone(KAZAKH_ONLY.search(p["evidence_note"]), ctx)
                    text = json.dumps(rm, ensure_ascii=False)
                    self.assertIsNone(REMOVED_NAMES.search(text), ctx)
                    self.assertNotIn("GALE|", text, ctx)

    def test_citations_carry_links(self):
        rm = self.advisor.generate_roadmap("пшеница", "каштановые", lang="ru")
        self.assertTrue(rm["academic_citations"])
        for cite in rm["academic_citations"]:
            self.assertTrue(cite.get("doi") or cite.get("url"))

    def test_markdown_renders_doi_as_link_and_evidence(self):
        for lang in ("kk", "ru"):
            rm = self.advisor.generate_roadmap("пшеница", "каштановые", lang=lang)
            md = self.advisor.format_roadmap_markdown(rm)
            self.assertIn("https://doi.org/", md)
            self.assertIn(evidence_label("partial", lang), md)

    def test_evidence_label_values(self):
        self.assertEqual(evidence_label("unverified", "ru"), "Требует проверки агрономом")
        self.assertEqual(evidence_label("unverified", "kk"), "Агроном тексеруі қажет")
        for lang in ("kk", "ru"):
            labels = {evidence_label(e, lang) for e in ALLOWED_EVIDENCE}
            self.assertEqual(len(labels), 3)

    def test_unknown_evidence_falls_back_to_unverified(self):
        self.assertEqual(evidence_label("???", "ru"), evidence_label("unverified", "ru"))


if __name__ == "__main__":
    unittest.main()
