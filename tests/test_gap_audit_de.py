"""누락·늦은 발견 점검(2026-12-17) D·E 단계 회귀 시험.

검수 기록: docs/reviews/2026-12-17-누락-늦은발견-점검.md. 모든 계수·임계값·설정값은 예시값(가정값)이다.
"""
from __future__ import annotations

from herb_ai.domain.round_d import AcceptanceEntry, ComboCandidate, ComboSettings, StopRuleSpec
from herb_ai.stage_d import combo as cb


def _e(tid, r, status, role="COMBO", pre=False):
    return AcceptanceEntry(treatment_id=tid, setting_key=f"k{tid}", round_no=r, role=role, status=status,
                           comparison=None, preregistered=pre, counts_toward_meeting=True, lock_review_ids=["L"])


def _cand():
    return ComboCandidate(candidate_id="CMB:A+B", factors_on=["A", "B"], setpoints={}, p_meet=0.6, pred_delta_d=0.2,
                          p_better=0.7, pred_sd=0.1)


HIST = [_e("TRT002", 1, "MEETS", role="C_CONDITION"), _e("TRT002", 2, "MEETS", role="REGROW", pre=True)]


def test_treatment_e_cannot_take_is_neither_finalized_nor_regrown():
    """E 단계가 받을 수 없는 처리(요인 표로 표현 불가·하드 필터)는 자격이 있어도 확정·재실험 옵션이 없다."""
    ok = cb.combo_stop_evaluate(HIST, ComboSettings(), 2, StopRuleSpec(), [_cand()], runs_started=1,
                                incumbent_id="TRT002")
    assert ok.recommendation == "FINALIZE"
    ev = cb.combo_stop_evaluate(HIST, ComboSettings(), 2, StopRuleSpec(), [_cand()], runs_started=1,
                                incumbent_id="TRT002", not_finalizable={"TRT002": "하드 필터 ['RANGE']"})
    assert ev.recommendation == "CONTINUE"
    assert "FINALIZE" not in ev.allowed_options and "CONFIRM_ROUND" not in ev.allowed_options
    assert ev.settings["TRT002"]["blocked_reason"] == "하드 필터 ['RANGE']"
    assert any("확정·재실험 불가" in t for t in ev.trace)


def test_without_regrow_rule_finalize_needs_meets_that_reach_the_goal_with_one_e_run():
    """[결정 P2]가 꺼져 있으면 D 충족 + E 판정 1회가 목적 횟수에 닿아야 확정할 수 있다."""
    off = ComboSettings(regrow_before_finalize=False)
    one = [_e("TRT002", 1, "MEETS", role="C_CONDITION")]
    s2 = cb.combo_settings_summary(one, off, 2)["TRT002"]
    assert s2["can_finalize"] and s2["required"] == 1
    s3 = cb.combo_settings_summary(one, off, 3)["TRT002"]
    assert not s3["can_finalize"] and s3["required"] == 2 and s3["can_confirm"]
    two = one + [_e("TRT002", 2, "MEETS")]
    assert cb.combo_settings_summary(two, off, 3)["TRT002"]["can_finalize"]


def test_continue_needs_ack_when_remaining_runs_cannot_reach_qualification():
    """작기 상한이 남아도 확정 자격에 닿을 수 없으면 CONTINUE에 확인 플래그를 요구한다."""
    one = [_e("TRT002", 1, "MEETS", role="C_CONDITION")]
    tight = ComboSettings(max_runs=2)
    ev = cb.combo_stop_evaluate(one + [_e("TRT003", 2, "FAILS")], tight, 3, StopRuleSpec(), [_cand()],
                                runs_started=1, incumbent_id="TRT002")
    assert cb.BUDGET_CANNOT_QUALIFY in ev.requires_ack
    roomy = cb.combo_stop_evaluate(one, ComboSettings(max_runs=4), 3, StopRuleSpec(), [_cand()],
                                   runs_started=1, incumbent_id="TRT002")
    assert cb.BUDGET_CANNOT_QUALIFY not in roomy.requires_ack


def test_partly_kept_agent_draft_is_not_shown_as_validated():
    """검증에서 일부가 빠지거나 기록 대상 일부가 빠진 에이전트 초안은 PARTIAL이다."""
    from herb_ai.stage_d.slots import _status
    assert _status({"error": None, "removed": []}, 2)["status"] == "VALIDATED"
    assert _status({"error": None, "removed": [("A", "NO_EVIDENCE")]}, 1)["status"] == "PARTIAL"
    assert _status({"error": None, "removed": [], "missing": ["R3-CAN"]}, 1)["status"] == "PARTIAL"
    assert _status({"error": None, "removed": [("A", "X")]}, 0)["status"] == "NO_DRAFT"
