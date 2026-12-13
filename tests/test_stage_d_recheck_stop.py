"""D 정지 규칙 재검수. 가상 이력의 시료 예산 경계와 확인 대상 검증."""

import pytest

from herb_ai.stage_d import stop_rule as SR
from tests.test_stage_d_rules import DI, GATES, MODEL, REG, SPEC, _b, _r2, ev


@pytest.mark.parametrize("remaining, expected", [
    (0, "STOP"), (23, "STOP"), (24, "CONFIRM_ROUND"), (35, "CONFIRM_ROUND"), (36, "CONTINUE"),
])
def test_gcms_remaining_controls_both_recommendation_and_choice(remaining, expected):
    # D 3작기를 시작해 36개를 배정했다. C 소급 충족은 세지 않아 현 최적은 1회 더 확인해야 한다.
    budget = _b(gcms_samples_max=36 + remaining, gcms_samples_per_run=12)
    e = ev(_r2(counts=False), inc="TRT002", budget=budget)
    assert e.recommendation == expected
    assert e.budget["gcms_samples_used"] == 36
    assert e.budget["gcms_samples_remaining"] == remaining
    if expected == "STOP":
        assert e.reason_code == "BUDGET"
    SR.check_choice(e, expected, e.target_treatment)
    for option, target, need in [("CONTINUE", None, 36), ("CONFIRM_ROUND", "TRT002", 24)]:
        assert (option in e.allowed_options) == (remaining >= need)
        if remaining < need:
            with pytest.raises(ValueError, match="GC-MS"):
                SR.check_choice(e, option, target, reason="연구원 선택")


def test_gcms_cap_does_not_prevent_finalization():
    e = ev(_r2(), inc="TRT002", budget=_b(gcms_samples_max=36, gcms_samples_per_run=12))
    assert (e.recommendation, e.target_treatment) == ("FINALIZE", "TRT002")
    assert not {"CONTINUE", "CONFIRM_ROUND"}.intersection(e.allowed_options)
    SR.check_choice(e, "FINALIZE", "TRT002")


def test_gcms_budget_uses_protocol_and_preserves_unlimited_input():
    args = dict(runs_started=0, rounds_designed=0)
    assert SR.budget_inputs(DI, **args) == SR.budget_inputs(DI, gcms_samples_per_run=8, **args)
    limited = DI.model_copy(update={"gcms_samples_max": 24})
    budget = SR.budget_inputs(limited, gcms_samples_per_run=8, **args)
    e = ev(_r2(counts=False), inc="TRT002", budget=budget)
    assert e.recommendation == "CONTINUE"
    assert e.budget["gcms_samples_explore"] == 24
    assert e.budget["gcms_samples_confirm"] == 16
    for invalid in (None, 0, -1):
        with pytest.raises(ValueError, match="gcms_samples_per_run"):
            ev(_r2(), inc="TRT002", budget={**budget, "gcms_samples_per_run": invalid})


@pytest.mark.parametrize("other_in_space", [False, True])
def test_outside_incumbent_is_never_recommended_for_confirmation(other_in_space):
    in_space = {"TRT001", "TRT004"} if other_in_space else {"TRT001"}
    e = SR.evaluate(_r2(counts=False), REG, {"treatment_id": "TRT002"}, MODEL, _b(runs_started=4),
                    GATES, SPEC, 2, after_round=2, in_space=in_space)
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("STOP", "BUDGET", None)
    assert ("CONFIRM_ROUND" in e.allowed_options) == other_in_space
    with pytest.raises(ValueError, match="탐색 공간 안"):
        SR.check_choice(e, "CONFIRM_ROUND", "TRT002", reason="공간 밖")
    if other_in_space:
        SR.check_choice(e, "CONFIRM_ROUND", "TRT004", reason="공간 안 후보의 추가 확인")
