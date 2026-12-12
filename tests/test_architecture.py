"""구조 규칙: 작물·성분명 하드코딩 금지, 결정론 모듈의 LLM import 금지, 실행 금지 함수, 금지 필드, 키 마스킹."""
import ast
import re
from pathlib import Path

from herb_ai.knowledge.catalogs import load_catalog, load_crop_profile
from herb_ai.llm.schemas import FORBIDDEN_FIELD_NAMES, SCHEMAS, schema_field_names

ROOT = Path(__file__).resolve().parents[1]
PY = sorted((ROOT / "herb_ai").rglob("*.py"))
CAT = load_catalog("basil-screening-2.2")


def test_no_crop_or_compound_names_in_code():
    prof = load_crop_profile("OCIMUM_BASILICUM__GENOVESE")
    words = {CAT.genus, CAT.reference_species.split()[1], "basil", "바질", "Genovese"}
    for c in CAT.compounds:
        words |= {n for n in c.names if len(n) > 4} | {c.ko_name}
    words.discard("정유")   # 일반 명사(essential oil)
    words |= {sp.split()[-1] for sp in CAT.other_species}
    words.discard(prof.crop_profile_id)
    pat = re.compile("|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)), re.I)
    hits = []
    for p in PY:
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            m = pat.search(line)
            if m:
                hits.append(f"{p.relative_to(ROOT)}:{i}: {m.group(0)}")
    assert not hits, hits


def _imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            yield from (a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module:
            yield n.module


def test_deterministic_modules_do_not_import_llm():
    for rel in ("herb_ai/knowledge/criteria.py", "herb_ai/knowledge/groups.py", "herb_ai/feasibility/assess.py",
                "herb_ai/knowledge/citation.py"):
        mods = list(_imports(ROOT / rel))
        assert not [m for m in mods if m.startswith(("herb_ai.llm", "herb_ai.agents", "anthropic"))], rel


def test_no_dynamic_execution():
    banned = re.compile(r"\b(eval|exec)\(|subprocess|os\.system|pickle\.loads")
    for p in PY:
        assert not banned.search(p.read_text(encoding="utf-8")), p


def test_llm_schemas_have_no_forbidden_fields():
    for name, schema in SCHEMAS.items():
        assert not (schema_field_names(schema) & FORBIDDEN_FIELD_NAMES), name


def test_llm_schema_rejects_extra_keys():
    import pytest
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        SCHEMAS["screen"].model_validate({"answers": [], "include": True})


def test_api_key_masked(monkeypatch):
    monkeypatch.setenv("SMARTFARM_ANTHROPIC_API_KEY", "sk-test-SECRET")
    from herb_ai.llm.client import anthropic_available
    if not anthropic_available():
        return
    from herb_ai.llm.claude_client import ClaudeClient
    assert "SECRET" not in repr(ClaudeClient())


def test_mode_selection(monkeypatch):
    from herb_ai.llm import client
    monkeypatch.delenv("SMARTFARM_ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert client.select_mode("AUTO") == "MOCK"
    assert client.select_mode("MOCK") == "MOCK"


def test_herb_ai_does_not_import_virtual_farm_and_b_rules_are_deterministic():
    for p in PY:
        assert not [m for m in _imports(p) if m.startswith("virtual_farm")], p
    for rel in ("herb_ai/stage_b/design.py", "herb_ai/stage_b/monitor.py", "herb_ai/stage_b/analysis.py",
                "herb_ai/stage_c/select.py", "herb_ai/stage_c/analysis.py", "herb_ai/stage_c/evidence_update.py"):
        mods = list(_imports(ROOT / rel))
        assert not [m for m in mods if m.startswith(("herb_ai.llm", "herb_ai.agents", "anthropic"))], rel
