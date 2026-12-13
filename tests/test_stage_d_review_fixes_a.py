"""D 단계 검토 수정 묶음 A 회귀 시험(결정론 모듈: analysis·stats·ledger·acceptance·stop_rule·space·round_d).

검토 기준 커밋 e5b97af의 결함마다 고친 동작을 잡는다. 모의·결정론(난수는 고정 시드)이고, 합성 자료의 조성·생체중·효과,
문턱과 예시 목적 양식 값은 모두 시험용 가정값이다. 목표 성분 이름은 작물 성분명이 아닌 시험용 ID다.
- stats-D-STAT-01: 향 거리 하한이 점추정을 넘지 않고, 참 거리 = 상한값에서 거짓 FAILS가 명목 수준 근처다.
- stats-D-STAT-02: d_floor는 하한이 아니다(참 하한 `d_floor_infimum`). 실측 MEETS가 있으면 G0-5가 확정을 막지 않는다.
- stats-D-STAT-03: 원장 z는 관측 잡음을 두 번 세지 않는다.
- stats-D-STAT-04: 단위 하나 손실로 순위가 모자라도 선반 효과 사전으로 다시 맞추고, HELD에는 늘 사유 코드가 있다.
- stats-D-STAT-05: 동률 표본(ΔD = 0)은 반씩 센다(같은 두 처리는 WORSE가 아니다).
- stats-D-STAT-06: 숫자 표 구간 끝값은 바깥쪽으로 반올림한다.
- safety-F06: 차수 처리 칸에 이 차수 출처(연구원 직접 수정·채택 수정안)가 남는다.
- safety-F13: 부작용 규칙이 비면 SAFETY_RULES_MISSING 확인이 필요하다.
- stop-F1·F3·F7·F8: 정지 규칙(실측 우선 G0-5, 탐색 공간 안 제한, I_conf 진리표, 요인 0개 우선).
"""
import copy
import math

import numpy as np
import pytest

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round_d import (
    FRESH_WEIGHT, LedgerPrediction, NextRoundProposal, RoundArm, StageDInput, TreatmentRecord,
)
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d import analysis as AN
from herb_ai.stage_d import space as sp
from herb_ai.stage_d import stop_rule as SR
from herb_ai.stage_d.analysis import _log_dist, distance_interval
from herb_ai.stage_d.ledger import score
from herb_ai.stage_d.stats import round_fit, shelf_effects
from tests.test_stage_d import DIN, _acks, _sheet
from tests.test_stage_d_more import _copy, c_designed, t3, v1_c  # noqa: F401  (모듈 범위 고정 장치)
from tests.test_stage_d_rules import (
    BASE, C_EC, C_FR, DI, E, FORM, OUTS, REG, REG_SIMPLE, SIMPLE, SIMPLE_ARMS, STEPS, VAR, _b, _design, _eff, _pred,
    _unit, _units_for, _ve, _world, ev,
)


def _arm(rep, arm_id):
    return next(a for a in rep.arms if a.arm_id == arm_id)


# ================================================================== stats-D-STAT-01 향 거리 구간

def test_distance_lower_bound_never_exceeds_point_estimate():
    """후보 조성이 목표와 정확히 같으면(점추정 거리 0) 하한은 0이고, 아주 작은 상한값에서도 FAILS가 아니다."""
    var = {o: _ve(o, unit_var=0.01, plant_var=0.01, df=30) for o in OUTS}
    eff = {**SIMPLE, "TRT003": _eff(45, 15, 8, 62, 1150)}          # 목표 조성 {45, 15, 8}과 같다
    design = _design(SIMPLE_ARMS)
    units = _units_for(design, eff)
    rep = AN.analyze_round(design, units, var, REG_SIMPLE, FORM, DI, [], [], [], None)
    can = _arm(rep, "R2-CAN")
    d = can.aroma_distance
    assert d.mean == pytest.approx(0.0, abs=1e-12) and d.lo == 0.0 and d.hi > 0.0
    for a in rep.arms:                                              # 모든 처리에서 하한 ≤ 점추정 ≤ 상한
        assert a.aroma_distance.lo <= a.aroma_distance.mean + 1e-12 <= a.aroma_distance.hi + 2e-12
    tiny = PurposeForm.model_validate({**FORM.model_dump(by_alias=True), "acceptance": {
        **FORM.acceptance.model_dump(), "aroma_distance_max": 0.0033}})
    rep2 = AN.analyze_round(design, units, var, REG_SIMPLE, tiny, DI, [], [], [], None)
    can2 = _arm(rep2, "R2-CAN")
    assert can2.acceptance == "BORDERLINE" and not can2.acceptance_trace[-1].startswith("구간 전체가 불리한")


def test_distance_interval_false_fails_rate_near_nominal():
    """목표 4성분, 성분별 sd 0.1, ν 큼, 참 거리 = 상한 0.3(검토 재현 조건): 고치기 전 백분위 하한은 거짓 FAILS가
    약 8%였다. 기본 붓스트랩 하한은 명목 2.5% 근처(< 5%)이고, 참 거리가 상한의 두 배면 대부분 FAILS다."""
    lt = np.log(np.array([45.0, 15.0, 8.0, 7.0]))

    def at(d):
        a = np.zeros(4)
        a[0] = d / math.sqrt(3 / 4)
        return lt + a

    rng = np.random.default_rng(7)
    sd, df, dmax, n_rep = 0.1, 1000, 0.3, 400
    cov = np.full(4, sd * sd)
    fails_at_max = fails_far = 0
    for _ in range(n_rep):
        est = at(dmax) + rng.normal(0.0, sd, 4)
        lo, hi = distance_interval(est, cov, df, lt, 2000, rng, 0.95)
        dh = float(_log_dist(est.reshape(1, -1), lt)[0])
        assert 0.0 <= lo <= dh <= hi
        fails_at_max += lo > dmax
        est2 = at(2 * dmax) + rng.normal(0.0, sd, 4)
        fails_far += distance_interval(est2, cov, df, lt, 2000, rng, 0.95)[0] > dmax
    assert fails_at_max / n_rep < 0.05
    assert fails_far / n_rep > 0.6


# ================================================================== stats-D-STAT-02 d_floor와 참 하한

def test_d_floor_is_not_a_lower_bound_and_infimum_is_reported():
    target = {"a": 50.0, "b": 20.0, "c": 0.5, "d": 0.2}
    sub = 0.05
    floor = acc.d_floor(target, {"c", "d"}, sub)
    inf = acc.d_floor_infimum(target, {"c", "d"}, sub)
    assert floor == pytest.approx(1.955, abs=1e-3) and inf == pytest.approx(0.648, abs=1e-3)
    # 참 하한에 닿는 조성: 나머지 목표 성분을 LOD_BOUND 성분의 평균 log 비율만큼 함께 옮긴다
    shift = (math.log(sub / 0.5) + math.log(sub / 0.2)) / 2
    comp = {"a": 50.0 * math.exp(shift), "b": 20.0 * math.exp(shift), "c": sub, "d": sub}
    assert acc.aitchison(comp, target) == pytest.approx(inf, abs=1e-9) and inf < floor
    one = {"a": 55.0, "b": 14.0, "c": 7.0, "d": 0.5}                 # LOD_BOUND 성분이 하나면 참 하한 0
    assert acc.d_floor(one, {"d"}, sub) == pytest.approx(math.log(10) * math.sqrt(3 / 4))
    assert acc.d_floor_infimum(one, {"d"}, sub) == 0.0 and acc.d_floor_infimum(one, set(), sub) == 0.0
    all_lod = {"a": 0.5, "b": 0.2}                                   # 모두 LOD_BOUND면 d_floor와 같다
    assert acc.d_floor_infimum(all_lod, {"a", "b"}, sub) == pytest.approx(acc.d_floor(all_lod, {"a", "b"}, sub))
    assert acc.d_floor_infimum({"a": 1.0}, set(), sub) is None
    with pytest.raises(ValueError):
        acc.d_floor_infimum(target, {"c"}, 0.0)


def test_eligible_treatment_is_not_blocked_by_d_floor_when_measured_meets():
    """검토 재현: d_floor 1.955 > 상한 1.0인데 TRT002가 C 소급과 사전 등록 2차수 모두 MEETS(Eligible)면
    ADJUST_TARGET 대신 FINALIZE(GOAL_MET)이고 FINALIZE를 고를 수 있다. 참 하한은 정지 평가에 보인다."""
    target = {"a": 50.0, "b": 20.0, "c": 0.5, "d": 0.2}
    hist = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION"),
            E("TRT001", 2, "MEETS", "CONTROL"), E("TRT002", 2, "MEETS", "INCUMBENT")]
    gates = {"d_floor": acc.d_floor(target, {"c", "d"}, 0.05), "aroma_distance_max": 1.0,
             "d_floor_infimum": acc.d_floor_infimum(target, {"c", "d"}, 0.05)}
    e = ev(hist, inc="TRT002", gates=gates)
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("FINALIZE", "GOAL_MET", "TRT002")
    assert e.gates["G0-5"] and not e.gates["G0-5_d_floor"] and e.gates["G0-5_measured"] == ["TRT001", "TRT002"]
    assert "FINALIZE" in e.allowed_options and e.eligible == ["TRT002"]
    assert SR.check_choice(e, "FINALIZE", "TRT002")["override_of_recommendation"] is False
    assert any("참 하한 0.6479" in t for t in e.trace)


# ================================================================== stop-F1 G0-5 실측 우선

def test_g05_measured_meets_overrides_floor_from_diluted_detection_share():
    """검토 재현(stop-F1): 미량 목표 성분을 TRT002만 검출 한계 위로 올려 C 소급과 2차수(사전 등록 INC) 모두 MEETS인데,
    대조군·후보 시료에 희석되어 LOD_BOUND가 되고 d_floor 1.994 > 0.5다. 실측 MEETS가 있으므로 G0-5는 통과이고
    FINALIZE(TRT002)를 권고·허용한다. CONTINUE·CONFIRM_ROUND도 G0-5로 거부되지 않는다."""
    hist = [E("TRT001", 1, "BORDERLINE", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION"),
            E("TRT001", 2, "BORDERLINE", "CONTROL"), E("TRT002", 2, "MEETS", "INCUMBENT"),
            E("TRT004", 2, "BORDERLINE", cmp="UNDETERMINED")]
    floor = acc.d_floor({"a": 55.0, "b": 14.0, "c": 7.0, "d": 0.5}, {"d"}, 0.05)
    assert floor == pytest.approx(1.994, abs=1e-3)
    e = ev(hist, inc="TRT002", gates={"d_floor": floor})
    assert (e.recommendation, e.reason_code) == ("FINALIZE", "GOAL_MET") and e.gates["G0-5"]
    assert e.allowed_options == ["FINALIZE", "CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET"]
    SR.check_choice(e, "FINALIZE", "TRT002")
    SR.check_choice(e, "CONFIRM_ROUND", "TRT004", reason="후보 확인")
    assert SR.measured_meets(hist) == ["TRT002"]
    # 실측 MEETS가 없거나 G0-4 실패로 충족 차수로 세지 않는 MEETS뿐이면 G0-5는 d_floor 그대로 실패다
    no_meet = [E("TRT001", 1, "BORDERLINE", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION", counts=False)]
    e = ev(no_meet, inc="TRT002", k=1, gates={"d_floor": floor})
    assert (e.recommendation, e.reason_code) == ("ADJUST_TARGET", "UNREACHABLE_FLOOR")
    assert not e.gates["G0-5"] and e.gates["G0-5_measured"] == []
    assert e.allowed_options == ["STOP", "ADJUST_TARGET"]


# ================================================================== stats-D-STAT-03 원장 z

def test_ledger_z_does_not_double_count_observation_noise():
    """검토 재현: 예측 sd 0.0691(모형 + 설계 잡음), 관측 se 0.0494. 예측 분포 기준 3.0 sd만큼 벗어난 관측의 z는 3.0이라
    SURPRISE다(고치기 전 √(sd² + se²)로 나누면 2.44라 MISS)."""
    p = LedgerPrediction(prediction_id="PRD-R2-TRT004-FRESH_WEIGHT", round_no=2, treatment_id="TRT004",
                         arm_id="R2-CAN", metric=FRESH_WEIGHT, scale="LOG", mean=0.1, sd=0.0691,
                         lo80=0.1 - 1.2816 * 0.0691, hi80=0.1 + 1.2816 * 0.0691, observe_by="2027-12-31",
                         model_version="sha256:m", target_review_id="APR-T3", design_id="DSN-R2-001",
                         plan_hash="sha256:plan")
    obs = 0.1 + 3.0 * 0.0691
    s = score(p, obs, 0.0494)
    assert s["z"] == pytest.approx(3.0) and s["grade"] == "SURPRISE" and s["z_denominator"] == "PREDICTIVE_SD"
    assert s["se_obs"] == 0.0494                                      # se_obs는 기록만 한다
    old = score(p, obs, 0.0494, sd_includes_obs_noise=False)          # 모형 sd만 넘기는 경우의 식
    assert old["z"] == pytest.approx(3.0 * 0.0691 / math.sqrt(0.0691 ** 2 + 0.0494 ** 2))
    assert old["grade"] == "MISS" and old["z_denominator"] == "SD_AND_SE_OBS"
    zero = p.model_copy(update={"sd": 0.0, "lo80": 0.1, "hi80": 0.1})
    assert score(zero, 0.2, 0.05)["z"] == pytest.approx(2.0)          # sd 0이면 관측 se로 나눈다


def test_round_report_ledger_z_uses_predictive_sd():
    preds = [_pred("TRT003", "R2-CAN", FRESH_WEIGHT, 0.0, 0.05)]
    design = _design(SIMPLE_ARMS)
    rep = AN.analyze_round(design, _units_for(design, SIMPLE), VAR, REG_SIMPLE, FORM, DI, preds, [], [], None)
    s = rep.ledger_scoring[0]
    assert s["se_obs"] > 0 and s["z"] == pytest.approx((s["observed"] - 0.0) / 0.05)


# ================================================================== stats-D-STAT-04 순위 부족

def _c_units_simple():
    """SIMPLE 세계의 C 교차 2작기(TRT002 대 대조군, 선반 교대). 선반 효과 0.01(가정값)을 추정할 수 있다."""
    out = []
    for run, (t_shelf, c_shelf) in zip((1, 2), (("S1", "S2"), ("S2", "S1"))):
        out += [_unit(run, t_shelf, "TRT002", SIMPLE, rnd=1), _unit(run, c_shelf, "TRT001", SIMPLE, rnd=1)]
    return out


def test_lost_unit_uses_prior_shelf_effect_instead_of_holding_whole_round():
    """검토 재현: 유든 차수에서 INC 단위 하나(작기 6 S1)를 잃으면 순위가 모자란다. 이전 차수(C) 선반 효과를 사전으로
    더해 다시 맞추면 자료가 온전한 대조군·후보는 판정되고, 단위가 모자란 INC만 사유와 함께 HELD다."""
    design = _design(SIMPLE_ARMS)
    inc_units = [(r.run_no, s) for r in design.runs for s, a in r.shelf_arms.items() if a == "R2-INC"]
    c_units = _c_units_simple()
    lost = _units_for(design, SIMPLE, drop=inc_units[:1])
    rep = AN.analyze_round(design, c_units + lost, VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    ctl, inc, can = _arm(rep, "R2-CTL"), _arm(rep, "R2-INC"), _arm(rep, "R2-CAN")
    assert (ctl.acceptance, can.acceptance) == ("MEETS", "MEETS")
    assert ctl.hold_reason is None and can.hold_reason is None
    assert inc.acceptance == "HELD" and "HOLD_UNITS" in inc.hold_reason
    assert any("선반 효과 사전" in w for w in rep.warnings) and len(rep.units) == 5
    full = AN.analyze_round(design, c_units + _units_for(design, SIMPLE), VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    fcan = _arm(full, "R2-CAN")                                       # 정보가 줄어 구간은 온전한 자료보다 넓다
    assert can.fresh_weight.hi - can.fresh_weight.lo > fcan.fresh_weight.hi - fcan.fresh_weight.lo
    assert not any("선반 효과 사전" in w for w in full.warnings)      # 순위가 충분하면 사전을 쓰지 않는다
    # 이전 차수가 없으면 다시 맞출 수 없지만, HELD에는 사유 코드(HOLD_MODEL)가 남는다
    rep0 = AN.analyze_round(design, lost, VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    assert all(a.acceptance == "HELD" and a.hold_reason for a in rep0.arms)
    assert "HOLD_MODEL" in _arm(rep0, "R2-CTL").hold_reason and "HOLD_MODEL" in _arm(rep0, "R2-CAN").hold_reason


def test_round_fit_shelf_prior_only_when_rank_deficient():
    design = _design(SIMPLE_ARMS)
    arm_of = {"TRT001": "R2-CTL", "TRT002": "R2-INC", "TRT003": "R2-CAN"}
    inc_units = [(r.run_no, s) for r in design.runs for s, a in r.shelf_arms.items() if a == "R2-INC"]
    lost = _units_for(design, SIMPLE, drop=inc_units[:1])
    c_units = _c_units_simple()
    prior = shelf_effects(round_fit(c_units, VAR, {u.treatment_id: u.treatment_id for u in c_units},
                                    control_arm="TRT001"))
    assert set(prior) == set(OUTS) and prior[FRESH_WEIGHT]["SH:S2"][0] == pytest.approx(0.01, abs=1e-9)
    bare = round_fit(lost, VAR, arm_of, control_arm="R2-CTL")
    assert set(bare.failed) == set(OUTS) and not bare.outcomes
    fit = round_fit(lost, VAR, arm_of, control_arm="R2-CTL", shelf_prior=prior)
    assert not fit.failed and set(fit.shelf_prior_used) == set(OUTS)
    of = fit.outcomes[FRESH_WEIGHT]
    assert of.vs_control["R2-CAN"][0] == pytest.approx(SIMPLE["TRT003"][FRESH_WEIGHT], abs=1e-9)
    ok = round_fit(_units_for(design, SIMPLE), VAR, arm_of, control_arm="R2-CTL", shelf_prior=prior)
    assert ok.shelf_prior_used == {}                                  # 순위가 충분하면 쓰지 않는다


def test_shelf_prior_with_other_reference_shelf_is_not_used():
    """재확인(2026-12-12): 선반 효과는 기준 선반 대비다. 사전의 기준 선반이 이 차수 적합의 기준 선반과 다르면
    같은 이름의 선반 열이어도 뜻이 달라 쓰지 않는다(순위 부족이면 예전처럼 적합 실패로 남는다)."""
    design = _design(SIMPLE_ARMS)
    arm_of = {"TRT001": "R2-CTL", "TRT002": "R2-INC", "TRT003": "R2-CAN"}
    inc_units = [(r.run_no, s) for r in design.runs for s, a in r.shelf_arms.items() if a == "R2-INC"]
    lost = _units_for(design, SIMPLE, drop=inc_units[:1])
    c_units = _c_units_simple()
    prior = shelf_effects(round_fit(c_units, VAR, {u.treatment_id: u.treatment_id for u in c_units},
                                    control_arm="TRT001"))
    assert all(d.get("REF:S1") == (0.0, 0.0) for d in prior.values())   # 기준 선반을 함께 적는다
    other = {o: {**{c: mv for c, mv in d.items() if not c.startswith("REF:")}, "REF:S0": (0.0, 0.0)}
             for o, d in prior.items()}
    fit = round_fit(lost, VAR, arm_of, control_arm="R2-CTL", shelf_prior=other)
    assert set(fit.failed) == set(OUTS) and not fit.shelf_prior_used
    bare = {o: {c: mv for c, mv in d.items() if not c.startswith("REF:")} for o, d in prior.items()}
    assert not round_fit(lost, VAR, arm_of, control_arm="R2-CTL", shelf_prior=bare).failed   # 표시 없는 사전은 같은 기준


# ================================================================== stats-D-STAT-05 동률

def test_tied_desirability_draws_are_not_worse():
    """검토 재현: 현 최적과 후보의 생체중이 모두 하한 밑(바람직도 0으로 잘림)이면 ΔD = 0이다. P = 0.5라 WORSE가 아니다."""
    eff = {**SIMPLE, "TRT002": _eff(43, 16, 8, 25, 1000), "TRT003": _eff(44, 15.5, 8, 25, 1000)}
    design = _design(SIMPLE_ARMS)
    rep = AN.analyze_round(design, _units_for(design, eff), VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    c = next(x for x in rep.comparison if x.comparison_id == "CMP-D:R2:TRT003:TRT002")
    assert (c.result, c.prob_a_better, c.mean_delta) == ("UNDETERMINED", 0.5, 0.0)
    assert any("동률" in t for t in c.trace)
    assert sp.update_radius(0.25, c.result, False, DI.trust)[0] == 0.25   # 반경을 줄이지 않는다
    # 동률이 없는 비교는 그대로다(현 최적 대 대조군은 WORSE)
    assert next(x for x in rep.comparison if x.comparison_id == "CMP-D:R2:TRT002:TRT001").result == "WORSE"


# ================================================================== stats-D-STAT-06 숫자 표 반올림

def test_number_table_rounds_interval_endpoints_outward():
    assert AN._display(39.97, 1, "lo") == 39.9 and AN._display(52.46, 1, "hi") == 52.5
    assert AN._display(0.5004, 3, "hi") == 0.501 and AN._display(0.3, 1, "hi") == 0.3      # 부동소수 잡음 없음
    assert AN._display(40.0, 1, "lo") == 40.0 and AN._display(39.97, 1) == 40.0
    design = _design(SIMPLE_ARMS)
    rep = AN.analyze_round(design, _units_for(design, SIMPLE), VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    arms = []
    for a in rep.arms:
        if a.arm_id == "R2-CAN":
            a = a.model_copy(update={
                "fresh_weight": a.fresh_weight.model_copy(update={"lo": 39.97, "hi": 52.46}),
                "aroma_distance": a.aroma_distance.model_copy(update={"hi": 0.5004})})
        arms.append(a)
    nt = AN.number_table(rep.model_copy(update={"arms": arms}))
    assert nt["N:R2:TRT003:fw_lo"] == 39.9 and nt["N:R2:TRT003:fw_lo"] < FORM.acceptance.yield_min_g_per_plant
    assert nt["N:R2:TRT003:fw_hi"] == 52.5 and nt["N:R2:TRT003:dist_hi"] == 0.501
    assert nt["N:R2:TRT003:dist_hi"] > FORM.acceptance.aroma_distance_max


# ================================================================== stop-F3 탐색 공간 안

def test_demotion_and_confirm_are_limited_to_search_space():
    """검토 재현: C1(원적색)만 탐색 공간에 있고 C2(EC)는 POSITIVE가 아니어서 빠졌다. 현 최적 TRT002가 FAILS면
    합동 바람직도가 가장 큰 TRT003(EC 2.0, 탐색 공간 밖) 대신 탐색 공간 안 TRT004로 강등하고, TRT003은
    CONFIRM_ROUND 대상이 아니다."""
    _, reg, *_ = _world()
    space = sp.build_search_space([C_FR], FORM, STEPS, 0.1, BASE)
    fr_only = [r for r in reg if r.treatment_id != "TRT004"] + [
        TreatmentRecord(treatment_id="TRT004", setting_key="sha256:TRT004", setpoints={**BASE, "far_red_ratio": 0.15},
                        d_values={"far_red_ratio": 0.15}, first_round=2, source="D_CANDIDATE")]
    inside = sp.in_space_ids(fr_only, space)
    assert inside == {"TRT001", "TRT002", "TRT004"} and sp.in_space_ids(reg, None) == set()
    two = sp.build_search_space([C_FR, C_EC], FORM, STEPS, 0.1, BASE)
    assert sp.in_space_ids(reg, two) == {"TRT001", "TRT002", "TRT003", "TRT004"}
    hist = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION"),
            E("TRT003", 1, "BORDERLINE", "C_CONDITION"),
            E("TRT001", 2, "MEETS", "CONTROL"), E("TRT002", 2, "FAILS", "INCUMBENT"),
            E("TRT004", 2, "BORDERLINE", cmp="UNDETERMINED")]
    rr = {"TRT001": "MEETS", "TRT002": "FAILS", "TRT004": "BORDERLINE"}
    pd = {"TRT002": 0.5, "TRT003": 0.9, "TRT004": 0.6}
    assert SR.next_incumbent("TRT002", "CONFIRMABLE", rr, [], pd, history=hist)[0] == "TRT003"   # 제한 없으면(옛 동작)
    new, st, trace = SR.next_incumbent("TRT002", "CONFIRMABLE", rr, [], pd, history=hist, in_space=inside)
    assert (new, st) == ("TRT004", "PROVISIONAL") and any("탐색 공간 밖" in t for t in trace)
    e = SR.evaluate(hist, REG, {"treatment_id": new, "status": st},
                    {"status": "OK", "pf_star": 0.6, "max_mean_improvement": 0.1, "mde_D": 0.1, "pooled_D": pd},
                    _b(), {"d_floor": 0.1, "aroma_distance_max": 0.5}, DI.stop, 2, after_round=2, in_space=inside)
    assert not e.settings["TRT003"]["can_confirm"] and not e.settings["TRT003"]["in_space"]
    assert e.settings["TRT004"]["can_confirm"]
    with pytest.raises(ValueError, match="탐색 공간 안"):
        SR.check_choice(e, "CONFIRM_ROUND", "TRT003", reason="확인")
    SR.check_choice(e, "CONFIRM_ROUND", "TRT004", reason="확인")


# ================================================================== stop-F7 I_conf

def test_confirm_round_for_incumbent_with_two_meets_but_no_preregistered_replication():
    """설계 8.6절 표의 I_conf(M = 요구 − 1)와 달리 구현은 M ≥ 요구 − 1이고 Eligible이 아니면 확인 차수를 권고한다.
    C 소급 MEETS와 2차수 후보 MEETS로 M(TRT004) = 2, P 없음, 남은 작기 2 → CONFIRM_ROUND(TRT004)."""
    hist = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT004", 1, "MEETS", "C_CONDITION"),
            E("TRT001", 2, "MEETS", "CONTROL"), E("TRT002", 2, "BORDERLINE", "INCUMBENT"),
            E("TRT004", 2, "MEETS", cmp="BETTER")]
    e = ev(hist, inc="TRT004", budget=_b(runs_started=4))
    s = e.settings["TRT004"]
    assert (s["M"], s["P"], s["eligible"]) == (2, False, False)
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("CONFIRM_ROUND", "CONFIRM_INCUMBENT", "TRT004")
    assert e.rules[4].result and e.rules[4].thresholds["M_min"] == 1


# ================================================================== stop-F8 요인 0개

def test_no_factor_recommends_stop_even_when_g05_fails():
    e = ev([E("TRT001", 1, "BORDERLINE", "CONTROL"), E("TRT002", 1, "BORDERLINE", "C_CONDITION")], k=1,
           gates={"d_floor": 1.99, "no_factor": True})        # 실측 MEETS가 없어 G0-5 실패
    assert (e.recommendation, e.reason_code) == ("STOP", "NO_CONFIRMED_FACTOR")
    assert e.allowed_options == ["STOP", "ADJUST_TARGET"] and not e.gates["G0-5"]
    assert not e.rules[1].result and any("UNREACHABLE_FLOOR" in t for t in e.trace)
    assert SR.check_choice(e, "ADJUST_TARGET", reason="목표 조정")["override_of_recommendation"]


# ================================================================== safety-F13 부작용 규칙

def test_empty_safety_rules_require_ack_for_runs():
    hist = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION")]
    e = ev(hist, inc="TRT002", k=1, gates={"safety_rule_ids": []})
    assert SR.SAFETY_RULES_MISSING in e.requires_ack and any("SAFETY" in t for t in e.trace)
    with pytest.raises(ValueError, match="SAFETY_RULES_MISSING"):
        SR.check_choice(e, "CONTINUE")
    ack = [{"flag": SR.SAFETY_RULES_MISSING, "reason": "이번 작물은 부작용 규칙 없이 진행(시험)"}]
    SR.check_choice(e, "CONTINUE", acks=ack)
    with pytest.raises(ValueError, match="SAFETY_RULES_MISSING"):
        SR.check_choice(e, "CONFIRM_ROUND", "TRT002", reason="확인")
    SR.check_choice(e, "CONFIRM_ROUND", "TRT002", reason="확인", acks=ack)
    SR.check_choice(e, "STOP", reason="중단")                         # 작기를 열지 않는 선택은 확인이 필요 없다
    assert SR.SAFETY_RULES_MISSING not in ev(hist, inc="TRT002", k=1,
                                             gates={"safety_rule_ids": ["SE-X"]}).requires_ack
    assert SR.SAFETY_RULES_MISSING not in ev(hist, inc="TRT002", k=1).requires_ack     # 정보가 없으면 검사하지 않는다


def test_next_round_with_empty_safety_rules_needs_ack(v1_c, tmp_path):
    st = _copy(v1_c, tmp_path / "s")
    p = st.next_round({**DIN, "safety_rules": []})
    s = _sheet(p)
    assert SR.SAFETY_RULES_MISSING in s["requires_ack"]
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    assert prop.stop_eval.gates["safety_rule_ids"] == [] and "CONTINUE" in s["allowed_options"]
    others = [a for a in _acks(s) if a["flag"] != SR.SAFETY_RULES_MISSING]
    fill_sheet(p, "APPROVED", "sim", meta_option="CONTINUE", flag_acks=others)
    with pytest.raises(StageError, match="SAFETY_RULES_MISSING"):
        st.apply_review("NEXT_ROUND", 2)
    fill_sheet(p, "APPROVED", "sim", meta_option="CONTINUE", flag_acks=_acks(s))
    assert st.apply_review("NEXT_ROUND", 2).meta_option == "CONTINUE"


def test_safety_rule_removed_or_weakened_from_crop_template_needs_ack(v1_c, tmp_path):
    """재확인(2026-12-12, safety-F13 잔여): 규칙 목록이 비지 않아도 작물 양식의 잎끝 마름 규칙을 지우거나 문턱을 바꾸면
    SAFETY 필터가 약해진다. 검수지에 SAFETY_RULES_MISSING 확인이 요구되고 확인 없이 CONTINUE는 거부된다.
    규칙을 더하기만 한 입력은 묻지 않는다."""
    tip = copy.deepcopy(DIN["safety_rules"][0])
    extra = {"rule_id": "SE-TEST-X", "conditions": [{"key": "ec_ms_cm", "op": ">=", "value": 3.0}], "is_example": True}
    weak = copy.deepcopy(tip)
    weak["conditions"][0]["value"] = 3.5
    for name, rules, flagged in (("removed", [extra], True), ("weakened", [weak], True),
                                 ("added", [tip, extra], False)):
        st = _copy(v1_c, tmp_path / name)
        s = _sheet(st.next_round({**DIN, "safety_rules": rules}))
        prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
        assert prop.stop_eval.gates["safety_rules_changed"] == (["SE-TIPBURN"] if flagged else []), name
        assert (SR.SAFETY_RULES_MISSING in s["requires_ack"]) is flagged, name
        if flagged:
            others = [a for a in _acks(s) if a["flag"] != SR.SAFETY_RULES_MISSING]
            fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED", "sim", meta_option="CONTINUE", flag_acks=others)
            with pytest.raises(StageError, match="SAFETY_RULES_MISSING"):
                st.apply_review("NEXT_ROUND", 2)


# ================================================================== safety-F06 처리 칸 출처

def test_round_arm_keeps_this_round_provenance_when_registry_collides(v1_c, tmp_path):
    """검토 재현: 에이전트2 수정안으로 승인해 TRT00x(D_MODIFIED)를 등록한 뒤, 다시 만든 NEXT_ROUND에서 연구원이 같은
    값을 직접 넣으면 등록부는 처음 출처(D_MODIFIED)를 지키고, 이번 차수 처리 칸과 DESIGN에는 RESEARCHER·RES- ID가 남는다."""
    st = _copy(v1_c, tmp_path / "f")
    p = st.next_round(DIN)
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    can0 = next(a for a in prop.final_arms if a.arm_id == "R2-CAN")
    assert can0.source == "D_CANDIDATE" and can0.modified_by == []
    mod = next(m for m in prop.modifications if m.valid and m.modification_id.startswith("MOD-")
               and m.arm_id == "R2-CAN")
    fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "AI 수정안 채택", meta_option="CONTINUE", flag_acks=_acks(s),
               edits={"accept_modifications": [{"modification_id": mod.modification_id, "reason": "채택"}],
                      "set_candidate_value": []})
    st.apply_review("NEXT_ROUND", 2)
    can1 = next(a for a in st._proposal(2).final_arms if a.arm_id == "R2-CAN")
    assert (can1.source, can1.modified_by) == ("D_MODIFIED", [mod.modification_id])
    first = st._reg_map()[can1.treatment_id]
    assert (first.source, first.modified_by) == ("D_MODIFIED", [mod.modification_id])
    # NEXT_ROUND를 다시 만들고 연구원이 같은 값을 직접 넣는다(등록부의 같은 처리와 충돌)
    p = st.next_round()
    s = _sheet(p)
    fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "직접 수정", meta_option="CONTINUE", flag_acks=_acks(s),
               edits={"accept_modifications": [], "set_candidate_value": [
                   {"arm_id": "R2-CAN", "factor_code": mod.factor_code, "value": mod.proposed_value,
                    "reason": "연구원 판단(시험)"}]})
    st.apply_review("NEXT_ROUND", 2)
    can2 = next(a for a in st._proposal(2).final_arms if a.arm_id == "R2-CAN")
    assert can2.treatment_id == can1.treatment_id
    assert (can2.source, can2.modified_by) == ("RESEARCHER", ["RES-R2-001"])
    rec = st._reg_map()[can2.treatment_id]                            # 등록부는 처음 등록 출처를 지킨다
    assert (rec.source, rec.modified_by) == ("D_MODIFIED", [mod.modification_id])
    st.propose_design()
    arm = next(a for a in st._design_d(2).arms if a.arm_id == "R2-CAN")
    assert (arm.source, arm.modified_by) == ("RESEARCHER", ["RES-R2-001"])
    assert all(a.source is None for a in st._design_d(2).arms if a.role != "CANDIDATE")


def test_round_arm_provenance_fields_are_optional():
    a = RoundArm(arm_id="R2-CTL", role="CONTROL", treatment_id="TRT001", setpoints=BASE)
    assert a.source is None and a.modified_by == []
    b = RoundArm(arm_id="R2-CAN", role="CANDIDATE", treatment_id="TRT003", setpoints=BASE, source="RESEARCHER",
                 modified_by=["RES-R2-001"])
    assert RoundArm.model_validate(b.model_dump()) == b
    with pytest.raises(ValueError):
        RoundArm(arm_id="R2-CAN", role="CANDIDATE", setpoints=BASE, source="AI")
    assert StageDInput.model_validate({"factor_steps": STEPS, "safety_rules": []}).safety_rules == []
