"""tools/inspect_code.py(코드 구성 자동 점검 도구) 시험.

도구를 별도 프로세스가 아니라 함수 호출(build_report, main)로 돌린다. 현재 저장소에서 경계 위반·순환이 없는지,
작은 임시 저장소(tmp_path)에 금지 import·순환·위험 호출·작물명 하드코딩·할 일 표시를 넣으면 잡는지 본다.
임시 저장소의 작물·성분 이름은 시험용 가정 데이터다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

try:
    from tools import inspect_code
except ImportError:   # 같은 이름의 바깥 패키지가 먼저 잡히면 tools 폴더를 경로에 넣어 읽는다
    sys.path.insert(0, str(ROOT / "tools"))
    import inspect_code

EXPECTED_TITLES = [
    "1. 패키지·모듈 목록",
    "2. 저장소 안 import 그래프",
    "3. 경계 규칙 점검",
    "4. LLM·에이전트 호출 위치",
    "5. 위험 호출",
    "6. 작물명·성분명 하드코딩 후보",
    "7. 예시값 표시 점검(휴리스틱)",
    "8. 시험 대응",
    "9. TODO·FIXME·XXX 목록",
    "10. 요약",
]


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _rule(data: dict, rule_id: str) -> dict:
    return next(r for r in data["boundaries"]["rules"] if r["id"] == rule_id)


@pytest.fixture(scope="module")
def current():
    return inspect_code.build_report(ROOT)


def test_report_lists_every_section_in_order(current):
    markdown, data = current
    assert list(inspect_code.SECTION_TITLES) == EXPECTED_TITLES
    headings = [line[3:] for line in markdown.splitlines() if line.startswith("## ")]
    assert headings == EXPECTED_TITLES
    for key in ("modules", "imports", "boundaries", "llm_agents", "dangerous", "hardcoding", "examples", "tests",
                "tasks", "summary"):
        assert key in data, key
    # 이 도구와 이 시험 파일도 점검 대상에 들어간다
    files = {m["file"] for m in data["modules"]["modules"]}
    assert {"tools/inspect_code.py", "tests/test_inspect_code.py"} <= files


def test_current_repository_has_no_boundary_violation_or_cycle(current):
    _, data = current
    s = data["summary"]
    assert s["boundary_violations"] == 0, [r for r in data["boundaries"]["rules"] if r["enforced"] and r["violations"]]
    assert s["cycles"] == 0, data["imports"]["cycles"]
    assert s["import_time_cycles"] == 0
    assert s["syntax_errors"] == 0
    # 규칙 값은 tests/test_architecture.py에서 읽었다(도구 안 기본 표로 떨어지지 않았다)
    sources = data["boundaries"]["rule_sources"]
    assert all(v.endswith("에서 읽음") for v in sources.values()), sources
    assert "slots.py" in data["boundaries"]["rule_values"]["stage_d_importers"]
    # 시험이 강제하는 규칙 B1~B7이 모두 실제로 점검되었다
    enforced = [r for r in data["boundaries"]["rules"] if r["enforced"]]
    assert [r["id"] for r in enforced] == [f"B{i}" for i in range(1, 8)]
    assert all(r["status"] == "점검함" for r in enforced)


def test_current_dangerous_calls_are_allowlisted_and_strict_passes(current, tmp_path):
    _, data = current
    rows = data["dangerous"]["rows"]
    assert data["summary"]["dangerous_unallowed"] == 0, [r for r in rows if not r["allowed_reason"]]
    assert not [r for r in rows if r["file"].startswith(("herb_ai/", "virtual_farm/"))]
    # 메서드 이름만 같은 호출(tools/oc_stage_d.py의 truth.eval 등)은 위험 호출로 세지 않는다
    assert not [r for r in rows if r["name"] == "eval"]
    out, js = tmp_path / "r.md", tmp_path / "r.json"
    assert inspect_code.main(["--strict", "--out", str(out), "--json", str(js)]) == 0
    assert out.read_text(encoding="utf-8").startswith("# 코드 구성 점검 보고서")
    assert json.loads(js.read_text(encoding="utf-8"))["summary"]["strict_failures"] == 0


TEMP_PACKAGE = {
    "herb_ai/__init__.py": "",
    "herb_ai/llm/__init__.py": "",
    "herb_ai/llm/client.py": "X = 1\n",
    "herb_ai/agents/__init__.py": "",
    "herb_ai/agents/agent9.py": "from herb_ai.llm import client\n\n\ndef draft(x):\n    return client.X\n",
    "herb_ai/knowledge/__init__.py": "",
    "herb_ai/knowledge/helper.py": "from herb_ai.agents.agent9 import draft\n",
    "herb_ai/knowledge/criteria.py": "from herb_ai.llm.client import X\n",
    "herb_ai/stage_d/__init__.py": "",
    "herb_ai/stage_d/space.py": "from herb_ai.knowledge import helper\n",
    "herb_ai/stage_d/stats.py": "from herb_ai.agents import agent9\n",
    "herb_ai/stage_d/slots.py": "from herb_ai.agents.agent9 import draft\n\n\ndef run():\n    return draft(1)\n",
    "herb_ai/core/__init__.py": "",
    "herb_ai/core/a.py": "from herb_ai.core import b\n",
    "herb_ai/core/b.py": "from herb_ai.core import a\n",
    "herb_ai/core/c.py": "import virtual_farm.lab\n\n\ndef run(text):\n    return eval(text)\n",
    "virtual_farm/__init__.py": "",
    "virtual_farm/lab.py": "VALUE = 2\n",
    "tests/__init__.py": "",
    "tests/test_sample.py": "from herb_ai.core import a\n",
}


def test_temp_package_violations_are_caught(tmp_path):
    _write(tmp_path, TEMP_PACKAGE)
    markdown, data = inspect_code.build_report(tmp_path)

    # 시험 파일이 없으니 규칙 값은 도구 안 기본 표에서 왔다
    assert all(v.startswith("도구 안 기본 표") for v in data["boundaries"]["rule_sources"].values())

    b1 = _rule(data, "B1")["violations"]
    assert any(v["file"] == "herb_ai/knowledge/criteria.py" and "herb_ai.llm.client" in v["detail"] for v in b1), b1
    b2 = _rule(data, "B2")["violations"]
    assert any(v["file"] == "herb_ai/stage_d/stats.py" and "herb_ai.agents" in v["detail"] for v in b2), b2
    b3 = _rule(data, "B3")["violations"]
    chain = [v["detail"] for v in b3 if v["file"] == "herb_ai/stage_d/space.py"]
    assert any("herb_ai.knowledge.helper" in d and "herb_ai.agents.agent9" in d for d in chain), b3
    b4 = _rule(data, "B4")["violations"]
    assert any(v["file"] == "herb_ai/stage_d/stats.py" for v in b4), b4
    assert not any(v["file"] == "herb_ai/stage_d/slots.py" for v in b4), b4
    b5 = _rule(data, "B5")["violations"]
    assert [(v["file"], v["line"]) for v in b5] == [("herb_ai/core/c.py", 1)]
    b7 = _rule(data, "B7")["violations"]
    assert [(v["file"], v["line"]) for v in b7] == [("herb_ai/core/c.py", 5)]

    cycles = data["imports"]["cycles"]
    assert [c["members"] for c in cycles] == [["herb_ai.core.a", "herb_ai.core.b"]]

    dangerous = [(r["file"], r["line"], r["name"], bool(r["allowed_reason"])) for r in data["dangerous"]["rows"]]
    assert dangerous == [("herb_ai/core/c.py", 5, "eval", False)]

    calls = [(c["file"], c["line"], c["calls"]) for c in data["llm_agents"]["agent_calls"]]
    assert ("herb_ai/stage_d/slots.py", 5, "herb_ai.agents.agent9.draft") in calls

    mapping = {r["file"]: r["imports"] for r in data["tests"]["test_files"]}
    assert mapping == {"tests/test_sample.py": ["herb_ai.core.a"]}
    assert "herb_ai.core.c" in {r["module"] for r in data["tests"]["not_reached"]}

    s = data["summary"]
    assert s["boundary_violations"] > 0 and s["cycles"] == 1 and s["dangerous_unallowed"] == 1
    assert "**허용 목록 밖**" in markdown

    out, js = tmp_path / "out" / "r.md", tmp_path / "out" / "r.json"
    assert inspect_code.main(["--root", str(tmp_path), "--strict", "--out", str(out), "--json", str(js)]) == 1
    assert inspect_code.main(["--root", str(tmp_path), "--out", str(out)]) == 0
    assert json.loads(js.read_text(encoding="utf-8"))["summary"]["cycles"] == 1


def test_crop_and_compound_names_from_data_are_matched(tmp_path):
    crop = {"crop_profile_id": "MENTHA_SPICATA__TEST", "display_name": "스피어민트 (시험 계열)",
            "species": "Mentha spicata", "criteria_catalog_id": "mint-test", "is_example": True}
    criteria = {"catalog_id": "mint-test", "genus": "Mentha",
                "compounds": [{"id": "carvone", "names": ["carvone", "neral", "카르본"], "ko_name": "카르본"}]}
    _write(tmp_path, {
        "herb_ai/__init__.py": "",
        "herb_ai/knowledge/crops/MENTHA_SPICATA__TEST.json": json.dumps(crop, ensure_ascii=False),
        "herb_ai/knowledge/criteria/mint-test.json": json.dumps(criteria, ensure_ascii=False),
        "herb_ai/stage_x/__init__.py": "",
        "herb_ai/stage_x/run.py": (
            '"""모듈 설명. 예: Mentha 잎을 쓰는 경우."""\n'
            "\n"
            'NAME = "carvone"  # 민트 전용 값\n'
            "carvone_share = 0.5  # 예시값\n"
            "\n"
            "\n"
            "def general_case():\n"
            "    return NAME\n"),
    })
    _, data = inspect_code.build_report(tmp_path)
    hc = data["hardcoding"]
    terms = {t["term"] for t in hc["terms"]}
    assert {"Mentha", "spicata", "Mentha spicata", "carvone", "카르본", "스피어민트", "민트"} <= terms
    assert "계열" not in terms   # 짧은 일반 낱말은 표시 이름에서 떼어 쓰지 않는다
    found = {(h["line"], h["category"], h["term"].lower()) for h in hc["candidates"]}
    assert (3, "문자열 상수", "carvone") in found
    assert (3, "주석", "민트") in found
    assert (4, "식별자", "carvone_share") not in found and (4, "식별자", "carvone") in found
    # 앞뒤가 영문자인 일치(general 안의 neral)는 세지 않는다
    assert not [h for h in hc["candidates"] if h["term"].lower() == "neral"]
    # docstring 안 일치는 따로 표시하고 후보 수에 넣지 않는다
    assert [(h["line"], h["term"]) for h in hc["docstring_hits"]] == [(1, "Mentha")]
    assert data["summary"]["hardcoding_candidates"] == len(hc["candidates"]) == 3


def test_task_marks_and_unmarked_numbers_are_listed(tmp_path):
    _write(tmp_path, {
        "herb_ai/__init__.py": "",
        "herb_ai/core/__init__.py": "",
        "herb_ai/core/limits.py": (
            "# TODO 정리할 것\n"
            "LIMIT = 30\n"
            "RATIO = 0.5  # 예시값\n"
            "\n"
            "\n"
            "\n"
            "def scale(x, k=7, flag=True, unit=1):\n"
            "    return x * k\n"
            "\n"
            "\n"
            "\n"
            "def shift(x, d=2.5):\n"
            '    """d는 예시값이다."""\n'
            "    return x + d\n"),
    })
    _, data = inspect_code.build_report(tmp_path)
    assert [(r["file"], r["line"], r["mark"]) for r in data["tasks"]["rows"]] == [("herb_ai/core/limits.py", 1, "TODO")]
    rows = {(r["kind"], r["name"]) for r in data["examples"]["rows"]}
    assert rows == {("모듈 상수", "LIMIT"), ("함수 기본값", "scale(k)")}
