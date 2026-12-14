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


# D 단계 결정론 모듈(설계 12.3절, 12.7 #15). 9개 모두 있어야 한다
STAGE_D_DETERMINISTIC = ("space", "layout", "stats", "acceptance", "surrogate", "acquire", "stop_rule", "ledger",
                         "analysis")
_AGENT_PREFIXES = ("herb_ai.llm", "herb_ai.agents", "anthropic")


def _imports_full(path):
    """import 이름을 점 경로로(`from herb_ai import llm`과 상대 import도 herb_ai.llm처럼 센다)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = list(path.relative_to(ROOT).with_suffix("").parts[:-1])
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            yield from (a.name for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            base = package[:len(package) - n.level + 1] if n.level else []
            module = ".".join(base + ([n.module] if n.module else []))
            if module:
                yield module
                yield from (f"{module}.{a.name}" for a in n.names)


def test_stage_d_deterministic_modules_do_not_import_llm():
    for name in STAGE_D_DETERMINISTIC:
        p = ROOT / "herb_ai" / "stage_d" / f"{name}.py"
        assert p.exists(), p
        assert not [m for m in _imports_full(p) if m.startswith(_AGENT_PREFIXES)], p


def _module_file(module):
    """herb_ai 점 경로 → 파일(모듈이면 .py, 패키지면 __init__.py). herb_ai 밖이거나 없으면 None."""
    if not module.startswith("herb_ai"):
        return None
    base = ROOT.joinpath(*module.split("."))
    for p in (base.with_suffix(".py"), base / "__init__.py"):
        if p.exists():
            return p
    return None


def _import_closure(path):
    """한 파일이 import로 불러오는 herb_ai 파일 전체(부모 패키지 __init__ 포함)와 바깥 모듈 이름."""
    seen, outside, todo = set(), set(), [path]
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        rel = p.relative_to(ROOT).with_suffix("").parts
        parents = [".".join(rel[:i]) for i in range(1, len(rel) - (1 if rel[-1] == "__init__" else 0))]
        for m in list(_imports_full(p)) + parents:
            f = _module_file(m)
            if f is not None:
                todo.append(f)
            elif not m.startswith("herb_ai") or m.startswith(_AGENT_PREFIXES):
                outside.add(m)
    return seen, outside


def test_stage_d_deterministic_modules_do_not_import_llm_transitively():
    """12.7 #15: 결정론 모듈이 다른 herb_ai 모듈을 거쳐서도 에이전트·LLM·anthropic을 불러오지 않는다(정적 import 닫힘)."""
    for name in STAGE_D_DETERMINISTIC:
        files, outside = _import_closure(ROOT / "herb_ai" / "stage_d" / f"{name}.py")
        bad = sorted(str(f.relative_to(ROOT)) for f in files
                     if f.relative_to(ROOT).as_posix().startswith(("herb_ai/llm/", "herb_ai/agents/")))
        assert not bad, (name, bad)
        assert not [m for m in outside if m.startswith(_AGENT_PREFIXES)], (name, outside)
        assert not any(f.name in ("pipeline.py", "slots.py", "cli.py") for f in files), name


def test_only_slots_imports_agents_in_stage_d():
    """설계 11장 #27: herb_ai/stage_d 안에서 에이전트·LLM을 직접 import하는 파일은 slots.py뿐이다."""
    files = sorted((ROOT / "herb_ai" / "stage_d").rglob("*.py"))
    importers = sorted(p.name for p in files
                       if [m for m in _imports_full(p) if m.startswith(("herb_ai.llm", "herb_ai.agents"))])
    assert importers == ["slots.py"], importers
    assert not [p for p in files if [m for m in _imports_full(p) if m.startswith("anthropic")]]


# E 단계 결정론 모듈과 보고서 조립 모듈(E 계획 3장). 문서 수치는 Python 슬롯 값에서만 나온다
STAGE_E_DETERMINISTIC = ("herb_ai/stage_e/judge.py", "herb_ai/stage_e/sensory.py", "herb_ai/stage_e/verdict.py",
                         "herb_ai/stage_e/guide.py", "herb_ai/stage_e/slot_table.py", "herb_ai/reporting/render.py",
                         "herb_ai/reporting/slotcheck.py", "herb_ai/reporting/templates.py",
                         "herb_ai/knowledge/store.py")


def test_stage_e_deterministic_modules_do_not_import_llm_transitively():
    for rel in STAGE_E_DETERMINISTIC:
        files, outside = _import_closure(ROOT / rel)
        bad = sorted(str(f.relative_to(ROOT)) for f in files
                     if f.relative_to(ROOT).as_posix().startswith(("herb_ai/llm/", "herb_ai/agents/")))
        assert not bad, (rel, bad)
        assert not [m for m in outside if m.startswith(_AGENT_PREFIXES)], (rel, outside)
        assert not any(f.name in ("pipeline.py", "slots.py", "cli.py") for f in files), rel


def test_only_slots_imports_agents_in_stage_e():
    """herb_ai/stage_e 안에서 에이전트·LLM을 직접 import하는 파일은 slots.py뿐이다. reporting은 하나도 없다."""
    files = sorted((ROOT / "herb_ai" / "stage_e").rglob("*.py"))
    importers = sorted(p.name for p in files
                       if [m for m in _imports_full(p) if m.startswith(("herb_ai.llm", "herb_ai.agents"))])
    assert importers == ["slots.py"], importers
    rep = sorted((ROOT / "herb_ai" / "reporting").rglob("*.py"))
    assert not [p for p in files + rep if [m for m in _imports_full(p) if m.startswith(_AGENT_PREFIXES)]
                and p.name != "slots.py"]


def test_reporting_fills_templates_without_format():
    """문서 틀 채우기는 정해진 슬롯 정규식(re.sub)으로만 한다. str.format·f-string 틀 채우기를 쓰지 않는다."""
    for p in sorted((ROOT / "herb_ai" / "reporting").rglob("*.py")) + [ROOT / "herb_ai" / "stage_e" / "slots.py"]:
        text = p.read_text(encoding="utf-8")
        assert ".format(" not in text and "format_map(" not in text, p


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
    # D 단계 스키마도 금지 필드 검사를 받도록 등록되어 있다(설계 12.5절)
    assert {"propose_round_modification", "draft_round_judgment"} <= set(SCHEMAS)
    for task, body in (("propose_round_modification", {"modifications": [], "expected": []}),
                       ("draft_round_judgment", {"records": []})):
        SCHEMAS[task].model_validate(body)
        with pytest.raises(ValidationError):
            SCHEMAS[task].model_validate({**body, "approved": True})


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
