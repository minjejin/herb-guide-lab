"""D 재검수. 결정론적 합성 자료의 수치·문턱은 전부 시험값이다."""
import math
from copy import deepcopy

import pytest

from herb_ai.stage_d.stats import unit_summaries
from tests import test_stage_d_rules as t
from tests.test_stage_d_review_fixes_a import _c_units_simple


def _analyze(design, units, *, form=t.FORM, inp=t.DI, preds=(), exps=(), **kwargs):
    return t.AN.analyze_round(design, units, t.VAR, t.REG_SIMPLE, form, inp, preds, exps, [], None, **kwargs)


def _expectation():
    return t.RoundExpectation(expectation_id="EXP-A-R2-CAN-k1", treatment_id="TRT003", arm_id="R2-CAN",
                              outcome="k1", direction="UP", magnitude_pct=5.0, evidence_ids=["B1"],
                              status="REGISTERED")


@pytest.mark.parametrize("rel", [{"k1": 30}, {"k1": 30, "k2": 0}])
def test_incomplete_locked_profiles_do_not_count_as_gcms(rel):
    row = dict(run_no=3, shelf_id="S1", round_no=2, treatment_id="TRT003", plant_id="p1",
               fw=50, rel=rel, abs_total=None, measured=list(rel), detected=["k1"])
    outcomes = ["k1", "k2", t.INTENSITY, t.FRESH_WEIGHT]
    unit, = unit_summaries([row], outcomes, 0.05, planned={(3, "S1"): 1})
    assert unit.n_gcms == 0 and unit.n_gcms_planned == 1
    assert all(unit.y[o] is None for o in outcomes[:-1])
    assert unit.y[t.FRESH_WEIGHT] == pytest.approx(math.log(50))
    # 미검출 성분(detected에 없음)은 총함량에서 나온 값(0.01) 대신 고정 대체값 0.05를 쓴다(2026-12-13 규칙 통일,
    # 검토 RNM-01). 검출된 미량값이면 하한을 다시 씌우지 않고 0.01을 그대로 쓴다.
    row.update(rel={"k1": 30, "k2": 0.01}, abs_total=10, measured=["k1", "k2"])
    unit, = unit_summaries([row], outcomes, 0.05, planned={(3, "S1"): 1})
    assert unit.n_gcms == 1 and unit.y["k2"] == pytest.approx(math.log(0.05))
    row.update(detected=["k1", "k2"])
    unit, = unit_summaries([row], outcomes, 0.05, planned={(3, "S1"): 1})
    assert unit.n_gcms == 1 and unit.y["k2"] == pytest.approx(math.log(0.01))


def test_iterator_keeps_c_shelf_prior_after_unit_loss():
    design = t._design(t.SIMPLE_ARMS)
    inc = [(r.run_no, s) for r in design.runs for s, a in r.shelf_arms.items() if a == "R2-INC"]
    units = _c_units_simple() + t._units_for(design, t.SIMPLE, drop=inc[:1])
    report = _analyze(design, iter(units))
    assert [a.acceptance for a in report.arms] == ["MEETS", "HELD", "MEETS"]
    assert report == _analyze(design, units)


def test_duplicate_shelf_run_is_not_independent_replication():
    design = t._design(t.SIMPLE_ARMS)
    units = t._units_for(design, t.SIMPLE)
    with pytest.raises(ValueError, match="중복"):
        _analyze(design, units + [units[0]])


@pytest.mark.parametrize("arm", [0, 2])
def test_exact_target_has_no_log_distance_ratio(arm):
    design, units, ref = t._simple_report()
    form = t.FORM.model_copy(deep=True)
    for compound in form.target_aroma.compounds:
        compound.target_pct = math.exp(ref.arms[arm].ls[compound.compound_id].mean)
    pred = t._pred("TRT003", "R2-CAN", t.AROMA_DISTANCE, -1, 0.5)
    report = _analyze(design, units, form=form, preds=[pred])
    assert report.arms[arm].aroma_distance.mean == 0
    assert report.ledger_scoring[0]["grade"] == "UNOBSERVABLE"
    if arm == 0:
        assert all(a.desirability is None and a.effect_judgment == "UNDETERMINED" for a in report.arms[1:])


def test_expectation_direction_uses_unrounded_interval():
    design, _, ref = t._simple_report()
    iv = ref.arms[2].contrast_vs_control["k1"]
    effects = deepcopy(t.SIMPLE)
    effects["TRT003"]["k1"] = iv.mean - iv.lo + 3e-7
    report = _analyze(design, t._units_for(design, effects), exps=[_expectation()])
    assert 0 < report.arms[2].contrast_vs_control["k1"].lo < 5e-7
    assert report.expectation_scoring[0]["result"] == "DIRECTION_HIT"
    assert t.AN.number_table(report)["N:R2:TRT003:lnrr_k1_lo"] == 0


def test_agent_number_table_covers_scored_expectations():
    _, _, report = t._simple_report(exps=[_expectation()])
    table = t.AN.number_table(report)
    for field in ("expected_pct", "observed_pct", "abs_error_pct"):
        assert table[f"N:R2:TRT003:{field}_EXP-A-R2-CAN-k1"] == report.expectation_scoring[0][field]


def test_reference_sample_interval_covers_plant_interval_and_trace():
    design = t._design(t.SIMPLE_ARMS)
    units = t._units_for(design, t.SIMPLE)
    for unit in units:
        unit.within_var[t.INTENSITY] = 1.0
    inp = t.DI.model_copy(update={"intensity_reference": "REFERENCE_SAMPLE", "acceptance_ci": 0.9})
    report = _analyze(design, units, inp=inp, reference_intensity=1000)
    assert report.arms[0].acceptance == "BORDERLINE"
    for arm in report.arms:
        lo, hi = arm.plant_level[f"ls:{t.INTENSITY}"]
        assert arm.intensity_ratio.lo <= math.exp(lo) / 1000 + 1e-10
        assert arm.intensity_ratio.hi >= math.exp(hi) / 1000 - 1e-10
    assert any("기준 시료" in line and "95% 분위" in line for line in report.method_trace)


def test_trace_concentrations_keep_c_recheck_effect():
    # C 재검수의 대조 0.01%, 처리 0.02% 사례. 측정값을 상대 대체값 0.05%로 끌어올리지 않는다.
    rows = [dict(run_no=3, shelf_id=f"S{i}", round_no=2, treatment_id=f"TRT00{i}", plant_id=f"p{i}",
                 fw=50, rel={"k1": 0.01 * i, "k2": 10}, abs_total=10, measured=["k1", "k2"],
                 detected=["k1", "k2"]) for i in (1, 2)]
    control, treated = unit_summaries(rows, ["k1", "k2", t.INTENSITY, t.FRESH_WEIGHT], 0.05, planned={})
    assert treated.y["k1"] - control.y["k1"] == pytest.approx(math.log(2))
