"""D 단계 새 경로(PAIRED_COMBO) 끝까지 흐름 시험(모의 모드 + 가상 재배 시설, 정답 변형 V4).

NEXT_ROUND v2 → 토의 회차 한 번(--revise) → 트레이 배정(tray_assignment)으로 승인 → DESIGN → 가상 작기 → 잠금 →
분석 → INTERPRETATION → … → CONFIRM_ROUND(REGROW) → FINALIZE → E 단계 인계 파일. 그리고 [임시 결정 P2]를 끄면
(regrow_before_finalize = False) 더 일찍 확정할 수 있는지, 명령줄 경로(next-round --revise·review-apply·design)가
같은 일을 하는지 본다. 모든 계수·임계값·설정값은 예시값(가정값)이고 결과는 실제 연구 결과가 아니다.
"""
from __future__ import annotations

import json
import shutil

import pytest

from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_d import cli as d_cli
from tests.test_stage_d_combo_flow import (
    CASES, D_SEED_BASE, DIN, EDIT, acks, approve_next_round, build_paired_c, cultivate, open_project, proposal,
    sheet_of, write_discussion,
)

CASE = "factors3"              # 요인 3개(토의 입력으로 C 미결정 요인을 더한다): 에이전트2 쌍이 생기는 경우
MAX_ROUNDS = 6                 # 시험 안전장치(흐름이 끝나지 않으면 실패로 본다). 예시값
# 사용자 가정 B6: 새 경로 산출물에 작기·공간 보정, 그에 관한 경고, 무작위·교대 배치 문구를 남기지 않는다
B6_WORDS = ("보정", "교대", "무작위", "뒤집", "선반 효과", "작기 효과", "선반×작기", "가반복", "작기 간", "교차", "경고",
            "B6")


def _b6_hits(paths) -> list[tuple[str, str]]:
    """파일마다 B6 단어가 있으면 (파일 이름, 단어)."""
    out = []
    for p in paths:
        text = p.read_text(encoding="utf-8")
        out += [(p.name, w) for w in B6_WORDS if w in text]
    return out


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("combo_e2e")
    build_paired_c(root, CASES[CASE][0])
    return root


@pytest.fixture
def st(built, tmp_path):
    shutil.copytree(built, tmp_path / "proj")
    return open_project(tmp_path / "proj")


def _discussion():
    return {"notes": "C에서 미결정인 요인도 조합에 넣어 본다(시험 메모)",
            "include_factors": [{"factor_code": f, "reason": "시험"} for f in CASES[CASE][1]]}


def _run_round(st, k) -> dict:
    """승인된 NEXT_ROUND v(k)로 DESIGN → 승인 → 가상 작기 → 잠금 → 분석 → INTERPRETATION 승인. 보고를 돌려준다."""
    design = sheet_of(st.propose_design())["summary"]["design"]
    fill_sheet(st.sheet_path("DESIGN", k + 1), "APPROVED", "sim")
    st.apply_review("DESIGN", k + 1)
    for run in st._design_d(k).runs:
        cultivate(st, st.run_scope(run.run_no), D_SEED_BASE + 101 * run.run_no)
    report = sheet_of(st.analyze_round())["summary"]["report"]
    fill_sheet(st.sheet_path("INTERPRETATION", k), "APPROVED", "sim")
    st.apply_review("INTERPRETATION", k)
    return {"design": design, "report": report}


def test_full_flow_regrow_then_finalize_and_handoff(st):
    k = 2
    st.next_round(DIN)
    write_discussion(st, 2, _discussion())
    path = st.next_round(revise=True)
    s = sheet_of(path)
    prop = proposal(st, 2)
    assert prop["discussion"]["revision"] == 2 and prop["discussion"]["revise"] is True
    assert len(prop["factors"]) == 1 + len(CASES[CASE][0])
    assert s["recommendation"] == "CONFIRM_ROUND"                     # C에서 한 번 충족한 처리를 다시 기른다
    assert "FINALIZE" not in s["allowed_options"]                       # [임시 결정 P2]: 다시 기르기 전 확정 없음
    target = s["recommended_target"]
    pairs = s["summary"]["agent2_pairs"]
    assert pairs and s["summary"]["agent2_note_reply"]                  # 에이전트2가 쌍 초안과 메모 답을 냈다
    a2_tray = pairs[0]["trays"][0]["tray_id"]
    rows = [{"source": "REGROW", "ref": target, "reason": "확인 재배"},
            {"source": "AGENT2", "ref": a2_tray, "reason": "에이전트2 쌍 초안의 트레이"}]
    approve_next_round(st, 2, path, "CONFIRM_ROUND", target, edits={EDIT: rows})
    approved = proposal(st, 2)["approved_arms"]
    roles = {a["role"]: a["treatment_id"] for a in approved}
    assert roles["REGROW"] == target and "COMBO" in roles

    seen, outputs = [], []
    for _ in range(MAX_ROUNDS):
        out = _run_round(st, k)
        outputs += [st.sheet_path("DESIGN", k + 1), st.sheet_path("INTERPRETATION", k), st._p(f"d/round{k}/report.json"),
                    st._p(f"d/round{k}/design.json")]
        rep = out["report"]
        assert rep["combo"]["path"] == "PAIRED_COMBO" and rep["combo"]["model"] == "M_P"
        assert {a["arm_id"] for a in rep["arms"]} == {a["arm_id"] for a in out["design"]["arms"]}
        assert rep["ledger_scoring"]                                    # 등록한 원장 예측을 채점했다
        assert all(c["comparison_id"].startswith(f"CMP-D:R{k}:") for c in rep["comparison"])
        seen.append((k, [(a["role"], a["treatment_id"]) for a in out["design"]["arms"]]))
        k += 1
        path = st.next_round()
        s = sheet_of(path)
        rec = s["recommendation"]
        if rec not in ("CONTINUE", "CONFIRM_ROUND"):
            break
        approve_next_round(st, k, path)
    else:
        pytest.fail(f"{MAX_ROUNDS}차수 안에 끝나지 않았다: {seen}")
    assert ("REGROW", target) in seen[0][1]
    assert rec == "FINALIZE", (rec, s["summary"].get("reason_code"))
    final = s["recommended_target"]
    approve_next_round(st, k, path, "FINALIZE", final)
    with pytest.raises(StageError):
        st.propose_design()                                             # 확정 뒤에는 차수가 없다
    h = json.loads(st.handoff().read_text(encoding="utf-8"))
    v = h["validity_inputs"]
    assert h["finalist_id"] == final and v["path"] == "PAIRED_COMBO"
    assert v["intensity_reference"] == "POOLED_REFERENCE"
    assert v["reference_composition"] == proposal(st, k)["reference"]
    assert v["recommended_e_design"] == "E 설계에서 정함"
    assert v["measured_runs"] == st._rounds_runs(k)
    assert v["qualifying_rounds"] and len(v["qualifying_rounds"]) >= v["rounds_meeting_required"]
    assert h["predictions_draft"] and all(p["treatment_id"] == final for p in h["predictions_draft"])
    assert len(h["interpretation_chain"]) == k - 1                      # C 해석 + D 차수 해석
    assert h["limitations"]
    # B6: D 차수 DESIGN·INTERPRETATION 검수지, 보고서·설계 파일, 인계 파일에 보정·경고·무작위 배치 문구가 없다
    outputs.append(st._p("d/handoff_e.json"))
    assert all(p.exists() for p in outputs), outputs
    assert _b6_hits(outputs) == []
    combo = st.status()["D"]["combo"]
    assert combo["path"] == "PAIRED_COMBO" and combo["round"] == k


def test_p2_off_allows_finalize_in_the_first_round(st):
    """[임시 결정 P2]를 끄면(가정값) C에서 한 번 충족한 처리를 바로 확정할 수 있다. 켜면 다시 기르기 전에는 확정이 없다."""
    on = sheet_of(st.next_round(DIN))
    assert "FINALIZE" not in on["allowed_options"]
    off_input = {**DIN, "combo": {**DIN["combo"], "regrow_before_finalize": False}}
    s = sheet_of(st.next_round(off_input))
    assert s["recommendation"] == "FINALIZE" and "FINALIZE" in s["allowed_options"]
    path = st.sheet_path("NEXT_ROUND", 2)
    approve_next_round(st, 2, path, "FINALIZE", s["recommended_target"])
    h = json.loads(st.handoff().read_text(encoding="utf-8"))
    assert h["finalist_id"] == s["recommended_target"]
    assert h["validity_inputs"]["measured_runs"] == st._rounds_runs(2)   # D 작기 없이 0차수와 C 작기만
    assert h["validity_inputs"]["rounds_meeting_required"] >= 2           # 목적 양식의 횟수는 그대로이고 P2만 껐다
    assert not st._p("d/run3").exists()


def test_cli_next_round_revise_review_apply_and_design(st, capsys):
    pdir = st.dir
    args = ["--project", pdir.name, "--projects-dir", str(pdir.parent), "--corpus-dir", str(pdir.parent.parent / "c")]
    d_in = pdir / "d_input.draft.json"
    d_in.write_text(json.dumps(DIN, ensure_ascii=False), encoding="utf-8")
    assert d_cli.main(["design", "--revise"] + args) == 1               # --revise는 next-round에만
    assert "next-round에만" in capsys.readouterr().err
    assert d_cli.main(["next-round", "--mode", "MOCK", "--file", str(d_in)] + args) == 0
    assert d_cli.main(["next-round", "--mode", "MOCK", "--revise"] + args) == 1     # 토의 입력 파일이 없다
    assert "토의 입력" in capsys.readouterr().err
    write_discussion(st, 2, _discussion())
    assert d_cli.main(["next-round", "--mode", "MOCK", "--revise"] + args) == 0
    path = pdir / "reviews" / "NEXT_ROUND_v2.json"
    s = sheet_of(path)
    assert s["summary"]["discussion"]["revisions"] == ["r01", "r02"]
    fill_sheet(path, "APPROVED_WITH_EDITS", "sim", "트레이 고름", meta_option="CONFIRM_ROUND",
               meta_target=s["recommended_target"], flag_acks=acks(s),
               edits={EDIT: [{"source": "REGROW", "ref": s["recommended_target"], "reason": "확인 재배"},
                             {"source": "CTL", "reason": "대조"}]})
    capsys.readouterr()
    assert d_cli.main(["review-apply", "--kind", "NEXT_ROUND", "--version", "2"] + args) == 0
    captured = capsys.readouterr()
    assert "APPROVED_WITH_EDITS" in captured.out and "design" in captured.err
    assert d_cli.main(["design"] + args) == 0
    d = sheet_of(pdir / "reviews" / "DESIGN_v3.json")["summary"]["design"]
    assert sorted(a["role"] for a in d["arms"]) == ["CONTROL", "REGROW"]
    capsys.readouterr()
    assert d_cli.main(["status"] + args) == 0
    combo = json.loads(capsys.readouterr().out)["D"]["combo"]
    assert combo["discussion_revisions"] == 2 and combo["path"] == "PAIRED_COMBO"
