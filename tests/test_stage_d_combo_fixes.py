"""D 단계 새 경로(PAIRED_COMBO) 수정 회귀 시험(2026-12-14 반박 검수와 실제 API 시험 실패에서 나온 지적).

검수 기록: docs/reviews/2026-12-14-d-paired-combo-fix.md. 지적 번호는 그 기록의 번호다.
- 지적 1: 현 최적이 그 작기에 없을 때 등급 비교는 동결된 작기별 판정의 최신 값으로 한다.
- 지적 2·실제 API 빈틈: 에이전트2 트레이가 현 최적·확정 대상과 설정이 같으면 REGROW로 해석되어 배정된다.
- 지적 4: 원장 예측 없는 REGROW는 거부된다(설계 거부, 판정 이력의 preregistered도 예측이 있을 때만).
- 지적 6: 정체 규칙(새 조합이 없는 작기는 건너뛰고, 예측 개선 조건을 함께 본다).
- 지적 7: AGENT2 쌍 ID를 한 줄에만 쓰면 오류.
- 지적 8: 토의 입력 JSON 오류 메시지에 파일 이름.
(지적 5 B6 단어 검사는 tests/test_stage_d_combo_e2e.py의 끝까지 흐름 시험에 넣었다.)
모의 LLM, SIMULATED 연구원, 가상 재배 시설(정답 변형 V4)만 쓴다. 모든 계수·임계값·설정값은 예시값(가정값)이다.
"""
from __future__ import annotations

import json
import shutil

import pytest

from herb_ai.domain.round_d import AcceptanceEntry, ComboCandidate, ComboSettings, RoundComparison, StopRuleSpec
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_d import analysis as an
from herb_ai.stage_d import combo as cb
from herb_ai.stage_d import stop_rule as sr
from herb_ai.stage_d.combo_flow import CONTROL_ID, _latest_status
from tests.test_stage_d_combo_flow import (
    CASES, D_SEED_BASE, DIN, EDIT, acks, approve_next_round, build_paired_c, cultivate, open_project, proposal,
    sheet_of, write_discussion,
)

CASE = "factors3"              # 요인 3개(토의 입력으로 C 미결정 요인을 더한다): 순위표 후보가 여럿이다


def _e(tid, r, status, role="COMBO", pre=False, cmp=None):
    return AcceptanceEntry(treatment_id=tid, setting_key=f"k{tid}", round_no=r, role=role, status=status,
                           comparison=cmp, preregistered=pre, counts_toward_meeting=True, lock_review_ids=["L"])


def _cand(dd):
    return ComboCandidate(candidate_id="CMB:A+B", factors_on=["A", "B"], setpoints={}, p_meet=0.6, pred_delta_d=dd,
                          p_better=0.7, pred_sd=0.1)


# ------------------------------------------------------------------ 지적 1: 현 최적 등급(단위)

def _swap_inputs():
    hist = [_e("TRT002", 1, "MEETS", role="C_CONDITION"),
            _e("TRT010", 2, "BORDERLINE", cmp="BETTER"), _e("TRT011", 2, "FAILS", cmp="WORSE")]
    cmp_ = [RoundComparison(comparison_id="CMP-D:R2:TRT010:TRT002", a_treatment="TRT010", b_treatment="TRT002",
                            prob_a_better=0.95, mean_delta=0.05, result="BETTER", draws=100, trace=[])]
    return hist, cmp_, {"TRT010": "BORDERLINE", "TRT011": "FAILS"}


def test_absent_incumbent_is_not_replaced_by_a_lower_grade_combo():
    """현 최적(MEETS)이 이번 작기에 없고 새 조합이 BORDERLINE이면 BETTER여도 바꾸지 않는다."""
    hist, cmp_, rr = _swap_inputs()
    grade = _latest_status(hist, "TRT002")
    assert grade == "MEETS"
    inc, _, trace = sr.next_incumbent("TRT002", "PROVISIONAL", rr, cmp_, {"TRT002": 0.6, "TRT010": 0.65},
                                      history=hist, m_req=2, incumbent_grade=grade)
    assert inc == "TRT002"
    assert any("동결된 작기별 판정의 최신 값 MEETS" in t for t in trace)
    # 같은 등급 이상이면 바꾼다
    inc2, _, _ = sr.next_incumbent("TRT002", "PROVISIONAL", {**rr, "TRT010": "MEETS"}, cmp_,
                                   {"TRT002": 0.6, "TRT010": 0.65}, history=hist, m_req=2, incumbent_grade=grade)
    assert inc2 == "TRT010"


def test_incumbent_grade_default_keeps_the_old_path_rule():
    """incumbent_grade를 주지 않으면(옛 경로) 이번 차수에 없는 현 최적 등급은 지금처럼 HELD로 본다."""
    hist, cmp_, rr = _swap_inputs()
    inc, _, _ = sr.next_incumbent("TRT002", "PROVISIONAL", rr, cmp_, {"TRT002": 0.6, "TRT010": 0.65},
                                  history=hist, m_req=2)
    assert inc == "TRT010"
    # 현 최적이 이번 차수에 있으면 incumbent_grade보다 이번 판정이 앞선다
    inc3, _, _ = sr.next_incumbent("TRT002", "PROVISIONAL", {**rr, "TRT002": "BORDERLINE"}, cmp_,
                                   {"TRT002": 0.6, "TRT010": 0.65}, history=hist, m_req=2, incumbent_grade="MEETS")
    assert inc3 == "TRT010"
    with pytest.raises(ValueError, match="현 최적 등급"):
        sr.next_incumbent("TRT002", "PROVISIONAL", rr, cmp_, {}, history=hist, incumbent_grade="GOOD")


def test_latest_status_takes_the_last_run_and_the_lower_grade():
    hist = [_e("T", 1, "MEETS", role="C_CONDITION"), _e("T", 3, "MEETS", role="REGROW"),
            _e("T", 3, "BORDERLINE", role="REGROW"), _e("U", 2, "FAILS")]
    assert _latest_status(hist, "T") == "BORDERLINE" and _latest_status(hist, "X") is None


# ------------------------------------------------------------------ 지적 6: 정체 규칙(단위)

SPEC2 = StopRuleSpec(stagnation_rounds=2)


def _stop(history, dd, spec=SPEC2):
    return cb.combo_stop_evaluate(history, ComboSettings(), 2, spec, [_cand(dd)], runs_started=3, incumbent_id=None,
                                  gates={"d_floor": 0.1, "aroma_distance_max": 0.5})


def test_stagnation_skips_runs_without_a_new_combo():
    hist = [_e("TRT010", 2, "BORDERLINE", cmp="UNDETERMINED"), _e("TRT002", 3, "BORDERLINE", role="REGROW", pre=True)]
    assert cb._combo_stagnation(hist) == 1                          # REGROW만 기른 작기 3은 세지 않는다
    assert _stop(hist, 0.001).recommendation == "CONTINUE"
    hist2 = hist + [_e("TRT012", 4, "BORDERLINE", cmp="WORSE"), _e(CONTROL_ID, 4, "MEETS", role="CONTROL")]
    assert cb._combo_stagnation(hist2) == 2
    ev = _stop(hist2, 0.001)
    assert (ev.recommendation, ev.reason_code) == ("STOP", "STAGNATION")
    assert any("BETTER 없는 연속 작기 2" in t for t in ev.trace)


def test_stagnation_needs_flat_predictions_and_breaks_on_better_or_held():
    hist = [_e("TRT010", 2, "BORDERLINE", cmp="UNDETERMINED"), _e("TRT012", 3, "BORDERLINE", cmp="WORSE")]
    assert _stop(hist, SPEC2.delta_min + 0.01).recommendation == "CONTINUE"     # 예측 개선이 남으면 정체 아님
    assert _stop(hist, SPEC2.delta_min / 2).reason_code == "STAGNATION"
    for cut in ("BETTER", "HELD"):
        h = [_e("TRT010", 2, "BORDERLINE", cmp=cut), _e("TRT002", 3, "MEETS", role="REGROW", pre=True),
             _e("TRT012", 4, "BORDERLINE", cmp="WORSE")]
        assert cb._combo_stagnation(h) == 1, cut


# ------------------------------------------------------------------ 흐름 픽스처

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("combo_fixes")
    build_paired_c(root, CASES[CASE][0])
    return root


@pytest.fixture
def st(built, tmp_path):
    shutil.copytree(built, tmp_path / "proj")
    return open_project(tmp_path / "proj")


def _v2(st):
    """NEXT_ROUND v2(토의 회차 2까지). 회차 2의 에이전트2 초안을 바꾸려면 호출 전에 모의 응답을 등록한다."""
    st.next_round(DIN)
    write_discussion(st, 2, {"notes": "시험 메모", "include_factors": [{"factor_code": f, "reason": "시험"}
                                                                   for f in CASES[CASE][1]]})
    return st.next_round(revise=True)


def _run(st, k):
    fill_sheet(st.sheet_path("DESIGN", k + 1), "APPROVED", "sim")
    st.apply_review("DESIGN", k + 1)
    for run in st._design_d(k).runs:
        cultivate(st, st.run_scope(run.run_no), D_SEED_BASE + 101 * run.run_no)
    st.analyze_round()
    fill_sheet(st.sheet_path("INTERPRETATION", k), "APPROVED", "sim")
    st.apply_review("INTERPRETATION", k)


# ------------------------------------------------------------------ 지적 1: 흐름이 동결 이력의 최신 판정을 넘긴다

def test_next_round_passes_the_frozen_grade_of_an_absent_incumbent(st, monkeypatch):
    path = _v2(st)
    s = sheet_of(path)
    assert "CONTINUE" in s["allowed_options"]
    ranked = proposal(st, 2)["ranking"]["confirm"]
    rows = [{"source": "RANK", "ref": ranked[0], "reason": "시험"}, {"source": "RANK", "ref": ranked[1], "reason": "시험"}]
    approve_next_round(st, 2, path, "CONTINUE", None, edits={EDIT: rows}, reason="새 조합 두 개(시험)")
    inc = proposal(st, 2)["incumbent"]["treatment_id"]
    assert inc not in (None, CONTROL_ID)
    st.propose_design()
    _run(st, 2)
    assert inc not in {a.treatment_id for a in st._report_d(2).arms}      # 현 최적은 이번 작기에 없다
    seen = {}
    real = sr.next_incumbent

    def spy(*a, **kw):
        seen.update(kw)
        return real(*a, **kw)

    monkeypatch.setattr(sr, "next_incumbent", spy)
    st.next_round()
    hist = proposal(st, 3)["acceptance_history"]
    c_grade = next(h["status"] for h in hist if h["treatment_id"] == inc and h["round_no"] == 1)
    assert seen["incumbent_grade"] == c_grade


# ------------------------------------------------------------------ 지적 2·실제 API 빈틈·지적 7

def _inject_regrow_pair(st):
    """회차 2 에이전트2 초안: 첫 트레이는 확정 대상(현 최적)과 같은 조합을 factors_on으로, 둘째는 순위표 1위 후보."""
    st.next_round(DIN)
    prop = st._proposal(2)
    target = prop.stop_eval.target_treatment
    assert prop.stop_eval.recommendation == "CONFIRM_ROUND" and target == prop.incumbent["treatment_id"]
    on_t = sorted(cb.factors_on(st._reg_map()[target].setpoints, prop.factors, st._base_setpoints()))
    _, allowed = st._combo_evidence(prop.factors, 2)
    draft = {"modifications": [], "expected": [], "note_reply": "메모를 참고 자료로 읽었다.",
             "tray_pairs": [{"trays": [{"candidate_id": None, "factors_on": on_t},
                                       {"candidate_id": prop.ranking["confirm"][0], "factors_on": None}],
                             "rationale": "현 최적 확정 재배와 순위표 첫 후보를 함께 둔다.",
                             "evidence_ids": [sorted(allowed)[0]], "expected": []}]}
    st.client.registry[("propose_combo_pairs", "round2:agent2:r02")] = draft
    path = st.next_round()
    return path, target


def test_agent2_tray_equal_to_the_incumbent_is_resolved_as_regrow(st):
    path, target = _inject_regrow_pair(st)
    s = sheet_of(path)
    pairs = s["summary"]["agent2_pairs"]
    assert len(pairs) == 1, proposal(st, 2)["agent2_check"]           # Python 검증을 통과했다
    pid = pairs[0]["pair_id"]
    tray_ids = [t["tray_id"] for t in pairs[0]["trays"]]
    # 실제 API 시험과 같은 미리 보기(CONTINUE, 대상 없음)에서도 REGROW로 해석되어 배정된다
    reg = st._registry()
    arms, _, _ = st._combo_resolve(2, [{"source": "AGENT2", "ref": t, "reason": "검사"} for t in tray_ids],
                                   st._combo_ctx(2, st._proposal(2), reg), reg, "CONTINUE", None)
    assert [(a.role, a.treatment_id) for a in arms][0] == ("REGROW", target) and arms[1].role == "COMBO"
    assert arms[0].source is None and arms[1].source == "D_MODIFIED" and arms[1].modified_by == [pid]
    # 쌍 ID 두 줄로 CONFIRM_ROUND 승인: 대상의 REGROW 트레이로 센다
    rows = [{"source": "AGENT2", "ref": pid, "reason": "에이전트2 쌍"}] * 2
    approve_next_round(st, 2, path, "CONFIRM_ROUND", target, edits={EDIT: rows})
    roles = {a["role"]: a["treatment_id"] for a in proposal(st, 2)["approved_arms"]}
    assert roles["REGROW"] == target and "COMBO" in roles
    d = sheet_of(st.propose_design())["summary"]["design"]
    regrow_arm = next(a["arm_id"] for a in d["arms"] if a["role"] == "REGROW")
    assert any(p["arm_id"] == regrow_arm for p in d["predictions"])        # 예측을 미리 등록한 다시 재배


def test_agent2_role_reading_by_setpoints(st):
    _inject_regrow_pair(st)
    prop = st._proposal(2)
    regm = st._reg_map()
    ctx = {**st._combo_ctx(2, prop, st._registry()), "regrow_target": None}
    inc = prop.incumbent["treatment_id"]
    assert st._combo_agent2_same(dict(regm[inc].setpoints), ctx, regm, "CONTINUE", None) == inc
    assert st._combo_agent2_same(dict(regm[CONTROL_ID].setpoints), ctx, regm, "CONTINUE", None) == CONTROL_ID
    top = next(c for c in prop.candidates if c.candidate_id == prop.ranking["confirm"][0])
    assert st._combo_agent2_same(dict(top.setpoints), ctx, regm, "CONTINUE", None) is None


@pytest.mark.parametrize("other", ["REGROW", "RANK"])
def test_agent2_pair_id_on_one_row_is_refused(st, other):
    path, target = _inject_regrow_pair(st)
    s = sheet_of(path)
    pid = s["summary"]["agent2_pairs"][0]["pair_id"]
    second = ({"source": "REGROW", "ref": target, "reason": "시험"} if other == "REGROW"
              else {"source": "RANK", "ref": proposal(st, 2)["ranking"]["confirm"][-1], "reason": "시험"})
    rows = [second, {"source": "AGENT2", "ref": pid, "reason": "시험"}]
    fill_sheet(path, "APPROVED_WITH_EDITS", "sim", "시험", meta_option="CONFIRM_ROUND", meta_target=target,
               flag_acks=acks(s), edits={EDIT: rows})
    before = len(st.reviews())
    with pytest.raises(StageError, match=f"트레이 ID\\({pid}-T1 또는 {pid}-T2\\)"):
        st.apply_review("NEXT_ROUND", 2)
    assert len(st.reviews()) == before and st.approved("NEXT_ROUND", 2) is None


# ------------------------------------------------------------------ 지적 4: 원장 예측 없는 REGROW

def test_regrow_without_ledger_predictions_is_refused(st):
    path = _v2(st)
    s = sheet_of(path)
    assert s["recommendation"] == "CONFIRM_ROUND"
    approve_next_round(st, 2, path)                                    # 기본 쌍 {REGROW, 새 조합}
    real = st._combo_fit
    st._combo_fit = lambda *a, **kw: {**real(*a, **kw), "ma": None}    # 예측 모형이 없는 경우를 흉내 낸다
    with pytest.raises(StageError, match="원장 예측"):
        st.propose_design()
    assert not st._p("d/round2/design.json").exists()
    del st._combo_fit
    d = sheet_of(st.propose_design())["summary"]["design"]
    assert any(a["role"] == "REGROW" for a in d["arms"]) and d["predictions"]
    _run(st, 2)
    design, report = st._design_d(2), st._report_d(2)
    reg = st._registry()
    real_e = {e.role: e.preregistered for e in an.acceptance_entries(report, design, reg)}
    assert real_e["REGROW"] is True and real_e["COMBO"] is False
    none = {e.role: e.preregistered for e in an.acceptance_entries(report, design.model_copy(
        update={"predictions": []}), reg)}
    assert none["REGROW"] is False                                     # 예측이 없으면 미리 등록으로 세지 않는다


# ------------------------------------------------------------------ 지적 8: 토의 입력 JSON 오류

def test_discussion_input_json_error_names_the_file(st):
    st.next_round(DIN)
    p = st._p("d/round2/discussion/input.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text('{"notes": "끝나지 않은 문자열', encoding="utf-8")
    with pytest.raises(StageError, match=r"토의 입력 d/round2/discussion/input\.json의 JSON 형식 오류: "):
        st.next_round(revise=True)
    assert len(st._combo_revisions(2)) == 1
    json.loads(st._p("d/round2/next_round.json").read_text(encoding="utf-8"))      # 제안 파일은 그대로다
