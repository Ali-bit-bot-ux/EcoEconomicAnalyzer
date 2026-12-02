"""
Dataset loader and validator for Drought Mitigation & Soil-Plant Interaction.
Provides indexing, fuzzy query resolution and referential integrity checks.
"""

import json
import os
from typing import Dict, List, Optional, Any

DATASET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dataset")

# Evidence status of a practice or matrix entry (see docs/science/REFERENCE_AUDIT.md):
#   literature - cited source supports the practice AND its effect number
#   partial    - source supports the practice, but not this number or region
#   unverified - no source; requires an agronomist's check
EVIDENCE_VALUES = ("literature", "partial", "unverified")
# How much of a reference was actually read when it was verified.
ACCESS_VALUES = ("abstract", "full_text", "metadata_only")


class DroughtDataset:
    def __init__(self, dataset_dir: str = DATASET_DIR):
        self.dataset_dir = dataset_dir
        self.soils: Dict[str, Dict[str, Any]] = {}
        self.crops: Dict[str, Dict[str, Any]] = {}
        self.practices: Dict[str, Dict[str, Any]] = {}
        self.matrix: List[Dict[str, Any]] = []
        self.references: Dict[str, Dict[str, Any]] = {}
        self.load_all()

    def _load_json(self, filename: str) -> Any:
        filepath = os.path.join(self.dataset_dir, filename)
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"Dataset file not found: {filepath}")
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def load_all(self):
        soils_data = self._load_json("soils.json")
        self.soils = {item["id"]: item for item in soils_data}

        crops_data = self._load_json("crops.json")
        self.crops = {item["id"]: item for item in crops_data}

        practices_data = self._load_json("drought_practices.json")
        self.practices = {item["id"]: item for item in practices_data}

        self.matrix = self._load_json("soil_crop_mitigation_matrix.json")

        refs_data = self._load_json("references.json")
        self.references = {item["id"]: item for item in refs_data}

    def validate_integrity(self) -> List[str]:
        """Validates cross-references and the evidence rules of the dataset."""
        errors = []

        # References: must be traceable (doi or url) and declare how they were read
        for rid, ref in self.references.items():
            if not (ref.get("doi") or ref.get("url")):
                errors.append(f"Reference {rid}: has neither doi or url.")
            if ref.get("access") not in ACCESS_VALUES:
                errors.append(f"Reference {rid}: access '{ref.get('access')}' not in {ACCESS_VALUES}.")

        # Matrix: referential integrity, applicability and evidence value
        for item in self.matrix:
            m_id = item.get("id", "UNKNOWN")
            c_id = item.get("crop_id")
            s_id = item.get("soil_id")

            if c_id not in self.crops:
                errors.append(f"Matrix {m_id}: crop_id '{c_id}' not found in crops.")
            if s_id not in self.soils:
                errors.append(f"Matrix {m_id}: soil_id '{s_id}' not found in soils.")
            if item.get("evidence") not in EVIDENCE_VALUES:
                errors.append(f"Matrix {m_id}: evidence '{item.get('evidence')}' not in {EVIDENCE_VALUES}.")

            for pid in item.get("recommended_practice_ids", []):
                practice = self.practices.get(pid)
                if practice is None:
                    errors.append(f"Matrix {m_id}: practice '{pid}' not found in practices.")
                elif s_id in self.soils and s_id not in practice.get("soil_applicability", []):
                    errors.append(
                        f"Matrix {m_id}: practice '{pid}' is not applicable to soil '{s_id}'.")

        # Practices: references exist, evidence value allowed and backed by references
        for pid, practice in self.practices.items():
            ref_ids = practice.get("reference_ids", [])
            for ref_id in ref_ids:
                if ref_id not in self.references:
                    errors.append(f"Practice {pid}: reference '{ref_id}' not found in references.")
            evidence = practice.get("evidence")
            if evidence not in EVIDENCE_VALUES:
                errors.append(f"Practice {pid}: evidence '{evidence}' not in {EVIDENCE_VALUES}.")
            elif evidence in ("literature", "partial") and not ref_ids:
                errors.append(f"Practice {pid}: evidence '{evidence}' requires at least one reference.")

        return errors

    def search_crop(self, query: str) -> Optional[Dict[str, Any]]:
        """Finds crop by exact id, or fuzzy substring in Russian / Latin name."""
        q = query.strip().lower()
        if not q:
            return None

        # 1. Exact ID
        if q in self.crops:
            return self.crops[q]

        # 2. Exact or substring in name_ru or latin_name
        for crop_id, crop in self.crops.items():
            name_ru = crop.get("name_ru", "").lower()
            latin_name = crop.get("latin_name", "").lower()
            if q == name_ru or q == latin_name:
                return crop
            if q in name_ru or q in latin_name:
                return crop

        # 3. Stemming/root heuristics for common agricultural words in Russian
        aliases = {
            "пшениц": "spring_wheat",
            "пшенич": "spring_wheat",
            "озим": "winter_wheat",
            "ячмен": "spring_barley",
            "овес": "oats",
            "овс": "oats",
            "кукуруз": "maize_corn",
            "прос": "millet",
            "сорго": "sorghum",
            "подсолн": "sunflower",
            "семечк": "sunflower",
            "сафлор": "safflower",
            "рапс": "spring_rapeseed",
            "лен": "flax_linseed",
            "льн": "flax_linseed",
            "нут": "chickpea",
            "чечевиц": "lentil",
            "горох": "pea",
            "люцерн": "alfalfa",
            "хлопок": "cotton",
            "хлопчат": "cotton"
        }
        for root, cid in aliases.items():
            if root in q and cid in self.crops:
                return self.crops[cid]

        return None

    def search_soil(self, query: str) -> Optional[Dict[str, Any]]:
        """Finds soil by exact id or fuzzy substring in Russian / WRB name."""
        q = query.strip().lower()
        if not q:
            return None

        # 1. Exact ID
        if q in self.soils:
            return self.soils[q]

        # 2. Substring in name or wrb
        for soil_id, soil in self.soils.items():
            name_ru = soil.get("name_ru", "").lower()
            wrb = soil.get("wrb_classification", "").lower()
            if q in name_ru or q in wrb:
                return soil

        # 3. Aliases
        soil_aliases = {
            "чернозем": "chernozem_southern_ordinary",
            "каштан": "chestnut_dark_light",
            "серозем": "sierozem_calcareous",
            "солончак": "solonchak_solonetz",
            "солонец": "solonchak_solonetz",
            "песок": "sandy_arenosol",
            "песчан": "sandy_arenosol",
            "супес": "sandy_arenosol",
            "пойм": "alluvial_meadow",
            "аллюви": "alluvial_meadow",
            "пустын": "brown_semi_desert",
            "бурая": "brown_semi_desert"
        }
        for root, sid in soil_aliases.items():
            if root in q and sid in self.soils:
                return self.soils[sid]

        return None

    def get_matrix_entry(self, crop_id: str, soil_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves exact or best-matching rule from the matrix."""
        # 1. Exact match
        for entry in self.matrix:
            if entry.get("crop_id") == crop_id and entry.get("soil_id") == soil_id:
                return entry

        # 2. General soil rule fallback (e.g. any crop on sand or solonetz)
        for entry in self.matrix:
            if entry.get("soil_id") == soil_id:
                return entry

        return None
