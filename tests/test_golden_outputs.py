"""골든 출력 비교(간결화 계획 docs/decisions/simplification_plan.md 4.1, SP-00).

고정 시계에서 기본 시나리오 4개(b_only, c_only, d_finalize, d_stop_example)를 돌려 산출 파일 바이트, 승인 기록과
유효성, status 문자열, D 점검 결과, 기대한 거부 문구가 `tests/golden/expected/<시나리오>.json`과 같은지 본다.
기대값은 기준 커밋(58d9997) 제품 코드로 `python -m tests.golden write --all --update-expected`를 돌려 만들었다.
edits 시나리오는 `python -m tests.golden check --all`에서만 돈다. 환경 버전(python·numpy·pydantic·pydantic_core)이나
OpenBLAS 실행 커널이 기대값과 다르면 이유를 밝혀 건너뛴다(numpy 버전이나 커널이 바뀌면 코드와 무관하게 대리 모델
계산의 마지막 비트가 바뀐다).
"""
import ast
import re
import sys
from pathlib import Path

import pytest

from tests.golden.manifest import compare, env_mismatch, expected_path, load_expected, run_scenario
from tests.golden.scenarios import DEFAULT_SCENARIOS, SCENARIOS

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
ALLOWED_ROOTS = {"herb_ai", "virtual_farm", "numpy", "pydantic"}
# 표준 라이브러리라도 골든에서 쓰지 않는 것: 동적 import(시험 모듈을 문자열로 부를 수 있다), 프로세스 실행(E-23).
# posix·nt는 os의 프로세스 실행 함수를 그대로 담은 모듈이다
FORBIDDEN_MODULES = {"importlib", "runpy", "subprocess", "multiprocessing", "pkgutil", "zipimport", "pty", "posix",
                     "nt"}
FORBIDDEN_NAMES = {"__import__", "exec", "eval"}
# os 모듈의 프로세스 실행 함수(os.system, os.popen, os.exec*, os.spawn*, os.posix_spawn*, os.fork 등)
OS_PROCESS_ATTR = re.compile(r"system|popen|fork|forkpty|startfile|exec\w*|spawn\w*|posix_spawn\w*")
FORBIDDEN_TEXT = re.compile(r"fixtures|\btest_|tests[/.]test")     # 시험 모듈·고정 장치 경로를 문자열로 가리키는 것
SHOWN_DIFF_LINES = 80


@pytest.mark.parametrize("name", DEFAULT_SCENARIOS)
def test_golden_outputs_match(name, tmp_path):
    expected = load_expected(name)
    env = env_mismatch(expected)
    if env:
        pytest.skip(f"환경 버전이나 OpenBLAS 실행 커널이 골든 기대값과 달라 비교하지 않는다({'; '.join(env)}). "
                    f"tests/golden/constraints.txt의 환경으로 맞춘다")
    actual = run_scenario(name, tmp_path / name)
    diff = compare(expected, actual)
    more = [f"... ({len(diff) - SHOWN_DIFF_LINES}줄 더)"] if len(diff) > SHOWN_DIFF_LINES else []
    assert not diff, f"{name} 골든 출력이 다르다(python -m tests.golden check --scenario {name} --keep <폴더>로 본다)\n" \
        + "\n".join(diff[:SHOWN_DIFF_LINES] + more)


def _imports(path: Path) -> list[str]:
    """파일의 import 대상(점 경로). 상대 import는 tests.golden 기준으로 푼다."""
    package = ["tests"] + list(path.relative_to(GOLDEN_DIR.parent).with_suffix("").parts[:-1])
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[:len(package) - node.level + 1]
                out.append(".".join(base + ([node.module] if node.module else [])))
            else:
                out.append(node.module)
    return out


def _docstrings(tree: ast.AST) -> set[int]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value,
                                                                                                    str):
                out.add(id(first.value))
    return out


def _os_names(tree: ast.AST) -> set[str]:
    """os 모듈에 묶인 이름(`import os`, `import os as o`, `import os.path`는 os에 묶인다)."""
    return {a.asname or "os" for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names
            if a.name == "os" or (a.name.startswith("os.") and not a.asname)}


def _dynamic_uses(path: Path) -> list[str]:
    """동적 import·실행 이름, os의 프로세스 실행 함수, 시험 모듈·고정 장치를 가리키는 문자열(docstring 제외)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs, os_names, out = _docstrings(tree), _os_names(tree), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            out.append(f"{node.lineno}: {node.id}")
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in os_names
              and OS_PROCESS_ATTR.fullmatch(node.attr)):
            out.append(f"{node.lineno}: {ast.unparse(node)}")
        elif isinstance(node, ast.ImportFrom) and node.module == "os" and not node.level and any(
                a.name == "*" or OS_PROCESS_ATTR.fullmatch(a.name) for a in node.names):
            out.append(f"{node.lineno}: from os import {', '.join(a.name for a in node.names)}")
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
              and FORBIDDEN_TEXT.search(node.value)):
            out.append(f"{node.lineno}: {node.value!r}")
    return out


def test_golden_is_self_contained():
    """골든 장치는 시험 모듈·시험 고정 장치를 쓰지 않는다(기준선이라 시험을 고쳐도 바뀌지 않아야 한다).

    검사하는 것: (1) import는 herb_ai, virtual_farm, tests.golden, 표준 라이브러리(동적 import·프로세스 실행 모듈
    `FORBIDDEN_MODULES` 제외), numpy, pydantic만. (2) `__import__`·`exec`·`eval` 이름, os의 프로세스 실행 함수
    (`os.system`, `os.popen`, `os.exec*`, `os.spawn*`, `os.posix_spawn*`, `os.fork` 등을 os에 묶인 이름의 속성으로 읽는 것과
    `from os import` 그 이름·`*`), `fixtures`·`test_`·`tests/test`를 담은 문자열이 없다(docstring 제외). (3) 시나리오마다
    기대값이 있고 기준 커밋 제품 코드로 만든 것이다. (4) 동결 입력 파일이 있다.
    검사하지 못하는 것: 문자열을 조합해 만든 경로로 다른 파일을 읽는 것(입력은 `tests/golden/inputs`만 읽도록 짰다),
    이름을 문자열로 찾는 것(`getattr(os, "system")`, 조합한 모듈 이름), 다른 모듈의 속성을 거쳐 닿는 os
    (`shutil.os.system`)."""
    files = sorted(GOLDEN_DIR.rglob("*.py"))
    assert {p.name for p in files} >= {"__init__.py", "__main__.py", "clock.py", "scenarios.py", "manifest.py",
                                       "tamper.py", "sheets.py", "cli_matrix.py", "harvest_llm.py", "resolve.py"}
    bad = []
    for path in files:
        rel = path.relative_to(GOLDEN_DIR.parent.parent).as_posix()
        for mod in _imports(path):
            root = mod.split(".")[0]
            if mod == "tests.golden" or mod.startswith("tests.golden."):
                continue
            if root in ALLOWED_ROOTS or (root in sys.stdlib_module_names and root not in FORBIDDEN_MODULES):
                continue
            bad.append(f"{rel}: import {mod}")
        bad += [f"{rel}:{use}" for use in _dynamic_uses(path)]
    assert not bad, bad
    for name in SCENARIOS:
        assert expected_path(name).exists(), name
        m = load_expected(name)
        assert m["scenario"] == name
        assert m["product_code"]["matches_baseline"] is True, (name, m["product_code"])
    inputs = {p.name for p in (GOLDEN_DIR / "inputs").glob("*.json")}
    assert inputs >= {"forms.json", "mock_registry.json", "sources.json", "round0_input.json", "round1_input.json",
                      "stage_d_input.json", "faults.json", "edits.json", "chem_below_lod.json", "d_budget.json"}
    assert (GOLDEN_DIR / "baseline_product.json").exists()


def test_golden_recorders_import(tmp_path):
    """보조 기록기(SP-01: 변조 행렬, 검수지 변조 행렬, 명령줄 행렬)가 import되고 기대값이 기준 제품 코드의 전체 모드
    결과인지 본다. 기록기 자체는 느려서(변조 행렬 약 10분(프로세스 4개)·한 프로세스 약 40분, 검수지 약 40초, 명령줄
    약 15초) 기본 시험에서 돌리지 않는다
    (`python -m tests.golden tamper|sheets|cli --check`). 여기서는 시나리오를 돌리지 않는 가벼운 부분만 본다:
    변조 방식이 임시 파일에 적용되는가, 빠른 모드·조각의 부분집합 고르기, 검수지 변조 행 조합, 명령줄 행 정의."""
    import json

    from tests.golden import cli_matrix, sheets, tamper

    for name in ("tamper", "sheets", "cli"):
        m = load_expected(name)
        assert m["recorder"] == name
        assert m["product_code"]["matches_baseline"] is True, (name, m["product_code"])
    assert load_expected("tamper")["mode"] == "full" and load_expected("tamper")["shard"] is None
    # 변조 방식: 확장자별 방식 목록, 해당 없음, 빠른 모드 부분집합
    sample = {"a.json": {"x": 1, "y": [1]}, "b.jsonl": None, "c.csv": None}
    (tmp_path / "b.jsonl").write_text('{"event": "E1"}\n{"event": "E2"}\n', encoding="utf-8")
    (tmp_path / "c.csv").write_bytes("\ufeffa,b\n1,2\n".encode("utf-8"))
    for rel in sample:
        if rel.endswith(".json"):
            (tmp_path / rel).write_text(json.dumps(sample[rel]), encoding="utf-8")
        for method in tamper.methods_for(rel, quick=False):
            path = tmp_path / f"{method}_{rel}"
            path.write_bytes((tmp_path / rel).read_bytes())
            tamper.METHODS[method].apply(path)
            assert not path.exists() or path.read_bytes() != (tmp_path / rel).read_bytes(), (rel, method)
    empty = tmp_path / "empty.json"
    empty.write_text("{}", encoding="utf-8")
    with pytest.raises(tamper.NotApplicable):
        tamper.METHODS["drop_first_key"].apply(empty)
    files = {"d_finalize": ["p/a.json", "p/b.jsonl"], "c_only": ["p/c.csv"]}
    full = tamper.case_list(files, quick=False)
    quick = tamper.case_list(files, quick=True)
    assert set(quick) < set(full) and {m for _, _, m in quick} <= tamper.QUICK_METHODS
    shards = [tamper.case_list(files, quick=False, shard=(k, 3)) for k in range(3)]
    assert sorted(c for s in shards for c in s) == sorted(full)
    # 조각 합치기: 조각 결과를 합치면 한 번에 돈 결과와 같은 꼴(사례 순서 포함)이고, 빠진 조각은 거부한다
    whole = {"recorder": "tamper", "mode": "full", "shard": None, "scenarios": {
        name: {"files": len(rels), "baseline": {}, "cases": {}} for name, rels in files.items()}}
    for name, rel, method in full:
        whole["scenarios"][name]["cases"].setdefault(rel, {})[method] = {"case": f"{rel} {method}"}
    parts = [tamper.subset(whole, quick=False, shard=(k, 3)) for k in range(3)]
    assert json.dumps(tamper.merge_shards(parts)) == json.dumps(whole)
    with pytest.raises(ValueError):
        tamper.merge_shards(parts[:2])
    # 검수지 변조: 행 이름이 겹치지 않고 조합의 각 부분이 정의되어 있다
    names = sheets.row_names()
    assert len(names) == len(set(names)) and len(sheets.COMBOS) == len(set(sheets.COMBOS)) == 19
    assert all(part in sheets.ROWS for combo in sheets.COMBOS for part in combo)
    for kv in sheets.TARGETS:      # 수정 키 자리표시(<KEY>, <KEY2>)가 대상마다 서로 다른 키로 풀린다
        s = {"decision": "APPROVED", "reason": None}
        sheets.ROWS["edits_reason_then_not_list"](s, kv)
        assert len(s["edits"]) == 2 and s["decision"] == "APPROVED_WITH_EDITS", (kv, s)
    # D NEXT_ROUND 갈래(meta_option 누락, 올바른 수정 행)와 끝 상태 재반영 행이 있다(SP-01a 검증 2회차 지적)
    assert {"meta_option_missing", "edits_valid"} <= set(sheets.ROWS)
    assert {kv for src, kv, _ in sheets.SPECIAL if src == sheets.END} == {("NEXT_ROUND", 2), ("NEXT_ROUND", 4),
                                                                          ("DESIGN", 3)}
    # D NEXT_ROUND 갈래 안의 meta_option 없음 ↔ CONTINUE 전용 수정 쌍과 5→13(빈 reason 정리 → APPROVED_WITH_EDITS 요건)
    # 조합이 있다(SP-01a 검증 3회차 지적)
    assert {("meta_option_missing", "edits_valid"), ("edits_valid", "reason_blank")} <= set(sheets.COMBOS)
    s = {"decision": "APPROVED", "reason": "원래 사유", "meta_option": "CONTINUE"}
    for part in ("edits_valid", "reason_blank"):
        sheets.ROWS[part](s, ("DESIGN", 2))
    assert s["decision"] == "APPROVED_WITH_EDITS" and s["reason"] == "  " and s["edits"], s
    # 명령줄 행: 다섯 명령줄 모두 도움말·--project 누락·잘못된 --kind 행이 있고, 상태 이름이 정의되어 있다
    groups = cli_matrix.groups()
    assert {g.state for g in groups} <= set(cli_matrix.STATES)
    for cli in cli_matrix.MAIN:
        assert {f"{cli}:help", f"{cli}:no_project", f"{cli}:bad_kind"} <= {g.name for g in groups}, cli
    # C 명령줄 복구 판정의 조건마다 그 조건이 거부를 결정하는 행이 있다(SP-01a 검증 지적)
    assert {"C:recovery", "C:recovery_rejected_after_d", "C:propose_on_d"} <= {g.name for g in groups}
    # D 재잠금 미리보기 표준 오류의 세 꼴(목록, 복구 불가, 없음)을 저마다 돌리는 묶음이 있다(SP-01a 검증 2회차 지적)
    assert {"C:recovery", "D:relock_end", "D:relock_no_downstream"} <= {g.name for g in groups}
    assert len({g.name for g in groups}) == len(groups)
