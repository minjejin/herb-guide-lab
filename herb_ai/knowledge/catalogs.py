"""작물 프로파일·질문 카탈로그 읽기. 작물은 데이터로 받는다(D11)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from herb_ai.domain.catalog import CriteriaCatalog, CropProfile

DATA_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def load_catalog(catalog_id: str, base: Path = DATA_DIR) -> CriteriaCatalog:
    path = Path(base) / "criteria" / f"{catalog_id}.json"
    return CriteriaCatalog.model_validate(json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=None)
def load_crop_profile(crop_profile_id: str, base: Path = DATA_DIR) -> CropProfile:
    path = Path(base) / "crops" / f"{crop_profile_id}.json"
    prof = CropProfile.model_validate(json.loads(path.read_text(encoding="utf-8")))
    load_catalog(prof.criteria_catalog_id, base)  # 카탈로그 ID가 해결되는지 확인
    return prof


def list_crop_profiles(base: Path = DATA_DIR) -> list[str]:
    return sorted(p.stem for p in (Path(base) / "crops").glob("*.json"))
