"""단계 시작점 만들기 도구(tools/make_stage_start.py) 시험.

B·C·D 시작점마다 그 단계 명령줄의 `status`와 첫 명령이 거부되지 않는지 본다. 시연용 프로젝트는 모의 LLM,
SIMULATED 연구원, 가상 재배 시설로 만든다(가정값, 실제 결과 아님).
"""
import importlib.util
import json
from pathlib import Path

import pytest

from herb_ai.stage_b import cli as b_cli
from herb_ai.stage_c import cli as c_cli
from herb_ai.stage_d import cli as d_cli

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("make_stage_start", ROOT / "tools" / "make_stage_start.py")
mss = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mss)
CROP = mss.REACHABLE_FORM["crop_profile_id"]


def _make(tmp_path, until, project="DEMO", extra=()):
    dirs = ["--projects-dir", str(tmp_path / "projects"), "--corpus-dir", str(tmp_path / "corpus")]
    code = mss.main(["--until", until, "--project", project] + dirs + list(extra))
    return code, ["--project", project] + dirs, tmp_path / "projects" / project


def _status(cli, capsys, args) -> dict:
    capsys.readouterr()
    assert cli.main(["status"] + args) == 0
    return json.loads(capsys.readouterr().out)


def test_until_b_then_round0_template_and_submit(tmp_path, capsys):
    code, args, pdir = _make(tmp_path, "B")
    assert code == 0 and (pdir / "DEMO_README.txt").exists()
    st = _status(b_cli, capsys, args)
    assert st["TARGET_v2"] is True and st["DESIGN"] is False
    assert b_cli.main(["round0-template", "--crop", CROP] + args) == 0
    assert b_cli.main(["submit-round0", "--file", str(pdir / "round0_input.draft.json")] + args) == 0
    assert (pdir / "reviews" / "DESIGN_v1.json").exists()


def test_until_c_then_round1_template_and_propose(tmp_path, capsys):
    code, args, pdir = _make(tmp_path, "C")
    assert code == 0
    st = _status(c_cli, capsys, args)
    assert st["TARGET_v3"] is True and st["DESIGN_v2"] is False
    assert c_cli.main(["round1-template", "--crop", CROP] + args) == 0
    assert c_cli.main(["propose", "--mode", "MOCK", "--file", str(pdir / "round1_input.draft.json")] + args) == 0
    assert (pdir / "reviews" / "DESIGN_v2.json").exists()


@pytest.mark.parametrize("layout,path", [(None, "PAIRED_COMBO"), ("crossover", None)])
def test_until_d_then_d_template_and_next_round(tmp_path, capsys, layout, path):
    """기본은 짝 배치 C → D 새 경로(PAIRED_COMBO), --d-layout crossover는 옛 교차 설계 C → D 옛 경로."""
    code, args, pdir = _make(tmp_path, "D", extra=["--d-layout", layout] if layout else [])
    assert code == 0
    c_layout = json.loads((pdir / "round1_design.json").read_text(encoding="utf-8"))["round1_input"]["layout"]
    assert c_layout == ("CROSSOVER" if layout == "crossover" else "PAIRED_SCREEN")
    st = _status(c_cli, capsys, args)
    assert st["INTERPRETATION"] is True and st["EVIDENCE_TABLE_v2"] is True and st["evidence_db_v2"] is True
    # 정답 변형은 0차수부터 V1로 고정되어 뒤 가상 재배 명령이 같은 변형을 쓴다
    assert json.loads((pdir / "virtual_farm_variant.json").read_text(encoding="utf-8"))["truth_variant"] == "V1"
    assert d_cli.main(["d-template", "--crop", CROP] + args) == 0
    assert d_cli.main(["next-round", "--mode", "MOCK", "--file", str(pdir / "d_input.draft.json")] + args) == 0
    sheet = json.loads((pdir / "reviews" / "NEXT_ROUND_v2.json").read_text(encoding="utf-8"))
    assert sheet["recommendation"] in sheet["allowed_options"]
    d = _status(d_cli, capsys, args)["D"]
    assert d.get("combo", {}).get("path") == path
    if path:                       # 새 경로 검수지에는 트레이 배정 수정 항목이 있다
        assert sheet["edits"] == {"tray_assignment": []}


def test_existing_project_refused_without_force(tmp_path, capsys):
    assert _make(tmp_path, "B")[0] == 0
    assert _make(tmp_path, "B")[0] == 2
    assert "이미 있다" in capsys.readouterr().err
    dirs = ["--projects-dir", str(tmp_path / "projects"), "--corpus-dir", str(tmp_path / "corpus")]
    assert mss.main(["--until", "B", "--project", "DEMO", "--force"] + dirs) == 0


def test_unknown_variant_is_refused(tmp_path, capsys):
    dirs = ["--projects-dir", str(tmp_path / "projects"), "--corpus-dir", str(tmp_path / "corpus")]
    assert mss.main(["--until", "C", "--project", "X", "--variant", "NOPE"] + dirs) == 1


@pytest.mark.parametrize("until", ["B", "C", "D"])
def test_next_commands_printed(tmp_path, capsys, until):
    assert _make(tmp_path, until)[0] == 0
    out = capsys.readouterr().out
    assert f"--crop {CROP}" in out and "status --project DEMO" in out
