"""D 단계 조각 시험: 정지 규칙(stop_rule)과 차수 판정(analysis).

설계 docs/decisions/stage_d_design.md 12.7절 10번(정지 규칙 진리표 전체, 연구원 선택 거부), 4.4절(현 최적 갱신),
4.3·8.1~8.4절(소급 판정, 차수 판정·비교·원장 채점·숫자 표, HELD). 모의·결정론(난수는 고정 시드).
합성 자료의 조성·생체중·효과는 모두 시험용 가정값이다.
"""
import json
import math
import re

import numpy as np
import pytest

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import Setpoints
from herb_ai.domain.round1 import (
    ConditionResult, CrossoverRun, EffectEstimate, Round1Design, Round1Input, Round1Report, SelectedCondition,
)
from herb_ai.domain.round_d import (
    AROMA_DISTANCE, DESIRABILITY, FRESH_WEIGHT, INTENSITY, AcceptanceEntry, LedgerPrediction, RoundArm,
    RoundComparison, RoundDesign, RoundExpectation, StageDInput, StopRuleSpec, SurrogatePriorSpec, TreatmentRecord,
    UnitSummary, VarianceEstimate, VariancePriorSpec,
)
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_c.analysis import desirability
from herb_ai.stage_d import analysis as AN
from herb_ai.stage_d import slots as S
from herb_ai.stage_d import space as sp
from herb_ai.stage_d import stop_rule as SR
from herb_ai.stage_d import surrogate as sg
from herb_ai.stage_d.layout import confirm_runs, sample_plan, youden_runs
from herb_ai.stage_d.stats import pooled_variance, t_quantile_exact
from tests.fixtures.stage_a import papers as F
from tests.test_stage_b import INPUT

BASE = Setpoints.model_validate(INPUT["setpoints"]).model_dump()
STEPS = {"ppfd_umol_m2_s": 10, "far_red_ratio": 0.01, "ec_ms_cm": 0.1, "ph": 0.1, "photoperiod_h": 0.5}   # 예시
DI = StageDInput.model_validate({"factor_steps": STEPS, "safety_rules": []})
# 시험 목적 양식(가정값): 목표 성분 k1·k2·k3(작물 성분명이 아닌 시험용 ID), 합격 기준은 예시 양식과 같다
FORM = PurposeForm.model_validate({**F.FORM, "target_aroma": {
    "target_type": "COMPONENT_SPEC", "basis": "RELATIVE", "compounds": [
        {"compound_id": "k1", "target_pct": 45.0}, {"compound_id": "k2", "target_pct": 15.0},
        {"compound_id": "k3", "target_pct": 8.0}]}})
KEYS = ["k1", "k2", "k3"]
OUTS = KEYS + [FRESH_WEIGHT, INTENSITY]
CTRL = {"k1": 40.0, "k2": 18.0, "k3": 8.0, FRESH_WEIGHT: 50.0, INTENSITY: 1000.0}   # 대조군(가정값)
RUN_EFF = {1: 0.0, 2: 0.02, 3: -0.01, 4: 0.015, 5: 0.0, 6: 0.03, 7: -0.02, 8: 0.01, 9: -0.015}


def _eff(k1, k2, k3, fw, total):
    """대조군 대비 log 효과(가정값)."""
    v = {"k1": k1, "k2": k2, "k3": k3, FRESH_WEIGHT: fw, INTENSITY: total}
    return {o: math.log(v[o] / CTRL[o]) for o in OUTS}


SIMPLE = {"TRT001": {o: 0.0 for o in OUTS},
          "TRT002": _eff(43, 16, 8, 41, 1000),        # 현 최적: 생체중이 하한 근처
          "TRT003": _eff(44, 15.5, 8, 62, 1150)}      # 후보: 목표에 가깝고 생체중이 높다


def _unit(run, shelf, tid, effects, rnd=2, gc=True):
    e = RUN_EFF.get(run, 0.0) + (0.01 if shelf == "S2" else 0.0)
    y = {o: math.log(CTRL[o]) + effects[tid][o] + e for o in OUTS}
    if not gc:
        y.update({o: None for o in KEYS + [INTENSITY]})
    return UnitSummary(run_no=run, round_no=rnd, shelf_id=shelf, treatment_id=tid, n_fw=12, n_gcms=6 if gc else 0,
                       n_gcms_planned=6, y=y, within_var={o: (0.01 if y[o] is not None else None) for o in OUTS},
                       n_obs={o: (12 if o == FRESH_WEIGHT else (6 if gc else 0)) for o in OUTS})


def _ve(o, unit_var=0.002, plant_var=0.01, df=4):
    return VarianceEstimate(outcome=o, plant_var=plant_var, plant_df=60, unit_var=unit_var, unit_var_resid_df=df - 2,
                            unit_var_df=df, run_var=0.002, run_var_df=4, source="POOLED")


VAR = {o: _ve(o) for o in OUTS}


def _rec(tid, setpoints, source, cond=None):
    return TreatmentRecord(treatment_id=tid, setting_key=f"sha256:{tid}", setpoints=setpoints,
                           d_values={k: setpoints[k] for k in ("far_red_ratio", "ec_ms_cm")}, first_round=1,
                           source=source, c_condition_id=cond)


REG_SIMPLE = [_rec("TRT001", BASE, "CONTROL"), _rec("TRT002", {**BASE, "far_red_ratio": 0.12}, "C_CONDITION", "C1"),
              _rec("TRT003", {**BASE, "far_red_ratio": 0.15}, "D_CANDIDATE")]


def _design(arm_tids: dict[str, tuple[str, str]], kind="EXPLORE", run_start=5, k=2, preds=()):
    """arm_tids: {arm_id: (role, treatment_id)}. 탐색은 유든 3작기, 확인은 교차 2작기."""
    ids = list(arm_tids)
    runs, rand = (youden_runs if kind == "EXPLORE" else confirm_runs)(ids, ["S1", "S2"], run_start, k, DI.seed)
    arms = [RoundArm(arm_id=a, role=r, treatment_id=t, setpoints=BASE) for a, (r, t) in arm_tids.items()]
    return RoundDesign(design_id=f"DSN-R{k}-001", round_no=k, kind=kind, next_round_review_id="APR-NXT",
                       arms=arms, runs=runs, randomization=rand, sample_plan=sample_plan(runs, 6),
                       preregistration={}, plan_hash="sha256:plan", predictions=list(preds),
                       predictions_hash="sha256:pred", expected=[])


SIMPLE_ARMS = {"R2-CTL": ("CONTROL", "TRT001"), "R2-INC": ("INCUMBENT", "TRT002"), "R2-CAN": ("CANDIDATE", "TRT003")}


def _units_for(design, effects, rnd=None, drop=(), no_gc=()):
    tid = {a.arm_id: a.treatment_id for a in design.arms}
    out = []
    for r in design.runs:
        for shelf, arm in r.shelf_arms.items():
            if (r.run_no, shelf) in drop:
                continue
            out.append(_unit(r.run_no, shelf, tid[arm], effects, rnd or design.round_no,
                             gc=(r.run_no, shelf) not in no_gc))
    return out


def _pred(tid, arm, metric, mean, sd, scale="LOG", k=2):
    return LedgerPrediction(prediction_id=f"PRD-R{k}-{tid}-{metric}", round_no=k, treatment_id=tid, arm_id=arm,
                            metric=metric, scale=scale, mean=mean, sd=sd, lo80=mean - 1.2816 * sd,
                            hi80=mean + 1.2816 * sd, observe_by="2027-12-31", model_version="sha256:m",
                            target_review_id="APR-T3", design_id=f"DSN-R{k}-001", plan_hash="sha256:plan")


def _simple_report(**kw):
    design = _design(SIMPLE_ARMS)
    units = _units_for(design, SIMPLE)
    return design, units, AN.analyze_round(design, units, VAR, REG_SIMPLE, FORM, DI, kw.pop("preds", []),
                                           kw.pop("exps", []), [], None, **kw)


# ================================================================== 차수 판정(analysis)

def test_analyze_round_youden_judgments_comparisons_and_effects():
    design, units, rep = _simple_report()
    arms = {a.arm_id: a for a in rep.arms}
    ctl, inc, can = arms["R2-CTL"], arms["R2-INC"], arms["R2-CAN"]
    # 합격: 대조군·후보는 구간 전체가 기준 안(MEETS), 현 최적은 생체중 구간이 하한 40 g에 걸침(BORDERLINE)
    assert (ctl.acceptance, inc.acceptance, can.acceptance) == ("MEETS", "BORDERLINE", "MEETS")
    assert inc.fresh_weight.lo < 40.0 < inc.fresh_weight.hi
    assert (ctl.intensity_ratio.lo, ctl.intensity_ratio.mean, ctl.intensity_ratio.hi) == (1.0, 1.0, 1.0)   # 대조군 강도비 1
    assert can.intensity_ratio.mean == pytest.approx(1.15, rel=1e-9)
    assert ctl.aroma_distance.mean == pytest.approx(
        AN.acc.aitchison({"k1": 40, "k2": 18, "k3": 8}, {"k1": 45, "k2": 15, "k3": 8}), abs=1e-9)
    assert ctl.aroma_distance.lo < ctl.aroma_distance.mean < ctl.aroma_distance.hi
    assert all(a.units_valid == 2 and a.shelves == ["S1", "S2"] and a.n_gcms == 12 and a.n_gcms_planned == 12
               for a in rep.arms)
    # 효과 판정(C 규칙): 후보는 생체중 증가가 유의하고 바람직도가 대조군보다 높다 → POSITIVE, 현 최적은 NEGATIVE
    assert (ctl.effect_judgment, inc.effect_judgment, can.effect_judgment) == (None, "NEGATIVE", "POSITIVE")
    assert can.desirability > ctl.desirability > inc.desirability
    assert ctl.desirability == pytest.approx(desirability(ctl.aroma_distance.mean, ctl.aroma_distance.mean,
                                                          ctl.fresh_weight.mean, ctl.fresh_weight.mean, FORM, DI))
    # 비교: 후보 대 현 최적(주 비교), 현 최적 대 대조군(정보)
    cmp_ = {c.comparison_id: c for c in rep.comparison}
    assert list(cmp_) == ["CMP-D:R2:TRT003:TRT002", "CMP-D:R2:TRT002:TRT001"]
    better = cmp_["CMP-D:R2:TRT003:TRT002"]
    assert better.result == "BETTER" and better.prob_a_better >= 0.9 and better.mean_delta >= 0.02
    assert better.draws == DI.acceptance_draws
    assert cmp_["CMP-D:R2:TRT002:TRT001"].result == "WORSE"
    assert rep.round_outcome == "IMPROVED" and rep.report_id == "RPT-R2-001"
    # 효과 ID·대비: 작기·선반 효과가 상쇄된 log 대비, 판정 구간은 단위·식물 단위 구간을 모두 덮는다
    eff = {e.effect_id: e for e in rep.effects}
    assert set(eff) == {f"EFF-D:R2:{t}:{o}" for t in ("TRT002", "TRT003") for o in OUTS}
    e = eff["EFF-D:R2:TRT003:FRESH_WEIGHT"]
    assert e.lnrr == pytest.approx(math.log(62 / 50), abs=1e-6) and e.df == VAR[FRESH_WEIGHT].unit_var_df
    iv = can.contrast_vs_control[FRESH_WEIGHT]
    q = t_quantile_exact(0.975, iv.df)
    unit = (iv.mean - q * iv.se, iv.mean + q * iv.se)
    plant = can.plant_level[f"vs_control:{FRESH_WEIGHT}"]
    assert e.ci95_plant == pytest.approx(tuple(plant), abs=1e-6)
    assert iv.lo == pytest.approx(min(unit[0], plant[0])) and iv.hi == pytest.approx(max(unit[1], plant[1]))
    assert (unit[1] - unit[0]) > (plant[1] - plant[0])          # 단위 분산이 크면 단위 구간이 판정을 정한다
    # 유든 대비 분산 4/3·v(단위 분산 v = ω̂² + ψ̂²/m)
    assert iv.se ** 2 == pytest.approx(4 / 3 * VAR[FRESH_WEIGHT].unit_variance(12), rel=1e-9)
    assert "가반복" in can.plant_level["note"] and any("가반복" in w for w in rep.warnings)
    assert rep.interaction_check["status"] == "SKIPPED" and rep.distance_dominance == 0.0
    # 같은 입력이면 같은 보고서
    again = AN.analyze_round(design, units, VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    assert again.model_dump_json() == rep.model_dump_json()


def test_judgment_interval_follows_plant_level_when_it_is_wider():
    """식물 분산이 크고 단위 분산 사전이 아주 작으면 식물 단위 구간이 넓다 → 판정 구간은 식물 단위 구간을 덮는다."""
    design = _design(SIMPLE_ARMS)
    units = [u.model_copy(update={"within_var": {o: (1.0 if v is not None else None) for o, v in u.within_var.items()}})
             for u in _units_for(design, SIMPLE)]
    var = {o: _ve(o, unit_var=1e-6, plant_var=1e-6, df=30) for o in OUTS}
    rep = AN.analyze_round(design, units, var, REG_SIMPLE, FORM, DI, [], [], [], None)
    can = next(a for a in rep.arms if a.arm_id == "R2-CAN")
    iv = can.contrast_vs_control["k1"]
    plant = can.plant_level["vs_control:k1"]
    assert (iv.lo, iv.hi) == pytest.approx(tuple(plant))
    assert iv.hi - iv.lo > 2 * t_quantile_exact(0.975, iv.df) * iv.se


def test_ledger_and_expectation_scoring():
    obs_fw = math.log(62 / 50)
    preds = [_pred("TRT003", "R2-CAN", FRESH_WEIGHT, obs_fw, 0.05),               # 맞음 → HIT
             _pred("TRT003", "R2-CAN", "k2", 1.0, 0.01),                          # 크게 빗나감 → SURPRISE
             _pred("TRT003", "R2-CAN", AROMA_DISTANCE, -1.0, 0.5),
             _pred("TRT002", "R2-INC", DESIRABILITY, 0.3, 0.1, scale="LINEAR")]
    exps = [RoundExpectation(expectation_id="EXP-A-R2-CAN-FRESH_WEIGHT", treatment_id="TRT003", arm_id="R2-CAN",
                             outcome=FRESH_WEIGHT, direction="UP", magnitude_pct=20.0, evidence_ids=["B1"],
                             status="REGISTERED"),
            RoundExpectation(expectation_id="EXP-A-R2-CAN-k1-M001", treatment_id="TRT003", arm_id="R2-CAN",
                             outcome="k1", direction="UP", magnitude_pct=5.0, evidence_ids=["B1"],
                             for_modifications=["MOD-R2-001"], status="NOT_SCORED_CONDITION_MISMATCH"),
            RoundExpectation(expectation_id="EXP-A-R2-X", treatment_id="TRT009", arm_id="R2-X", outcome="k1",
                             direction="UP", magnitude_pct=None, evidence_ids=["B1"], status="REGISTERED")]
    design, units, rep = _simple_report(preds=preds, exps=exps, current_target_review_id="APR-T3",
                                        data_lock_ids=["L1", "L2", "L3"], ledger_check={"ok": True})
    sc = {s["prediction_id"]: s for s in rep.ledger_scoring}
    assert sc["PRD-R2-TRT003-FRESH_WEIGHT"]["grade"] == "HIT"
    assert sc["PRD-R2-TRT003-FRESH_WEIGHT"]["observed"] == pytest.approx(obs_fw, abs=1e-9)
    assert sc["PRD-R2-TRT003-k2"]["grade"] == "SURPRISE"
    can = next(a for a in rep.arms if a.arm_id == "R2-CAN")
    ctl = next(a for a in rep.arms if a.arm_id == "R2-CTL")
    d = sc[f"PRD-R2-TRT003-{AROMA_DISTANCE}"]
    assert d["observed"] == pytest.approx(math.log(can.aroma_distance.mean / ctl.aroma_distance.mean))
    assert d["se_obs"] > 0
    inc = next(a for a in rep.arms if a.arm_id == "R2-INC")
    assert sc[f"PRD-R2-TRT002-{DESIRABILITY}"]["observed"] == pytest.approx(inc.desirability)
    assert all(not s["comparison_break"] for s in rep.ledger_scoring)
    rows = {r["expectation_id"]: r for r in rep.expectation_scoring}
    assert rows["EXP-A-R2-CAN-FRESH_WEIGHT"]["result"] == "DIRECTION_HIT"
    assert rows["EXP-A-R2-CAN-FRESH_WEIGHT"]["treatment_id"] == "TRT003"
    assert rows["EXP-A-R2-CAN-k1-M001"]["result"] == "NOT_SCORED_CONDITION_MISMATCH"
    assert rows["EXP-A-R2-X"]["result"] == "NOT_IN_ROUND"
    assert rep.data_lock_ids == ["L1", "L2", "L3"] and rep.ledger_check == {"ok": True}
    # 이력 항목: 현 최적은 사전 등록, 후보 비교는 현 최적 대비, SURPRISE 표시
    ent = {e.treatment_id: e for e in AN.acceptance_entries(rep, design, REG_SIMPLE, frozen_in_review_id="APR-I2",
                                                            lock_review_ids=["L1"])}
    assert (ent["TRT002"].preregistered, ent["TRT003"].preregistered, ent["TRT001"].preregistered) == (
        True, False, False)
    assert (ent["TRT003"].comparison, ent["TRT002"].comparison, ent["TRT001"].comparison) == (
        "BETTER", "WORSE", None)
    assert ent["TRT003"].surprise and not ent["TRT002"].surprise
    assert ent["TRT003"].setting_key == "sha256:TRT003" and ent["TRT003"].frozen_in_review_id == "APR-I2"
    # 잘못된 예측은 받지 않는다
    for bad in (_pred("TRT001", "R2-CTL", FRESH_WEIGHT, 0, 0.1), _pred("TRT003", "R2-CAN", "UNKNOWN", 0, 0.1),
                _pred("TRT003", "R2-CAN", FRESH_WEIGHT, 0, 0.1, k=3)):
        with pytest.raises(ValueError):
            AN.analyze_round(design, units, VAR, REG_SIMPLE, FORM, DI, [bad], [], [], None)


def test_number_table_ids_and_display_rounding():
    _, _, rep = _simple_report(preds=[_pred("TRT003", "R2-CAN", FRESH_WEIGHT, 0.2, 0.05)])
    nt = AN.number_table(rep)
    assert nt == AN.number_table(json.loads(rep.model_dump_json()))            # 도메인 객체와 dict 모두
    assert all(re.fullmatch(r"N:R2:TRT00[123]:[A-Za-z0-9_]+", k) for k in nt)
    can = next(a for a in rep.arms if a.arm_id == "R2-CAN")
    # 구간 끝값은 바깥쪽으로 반올림한다(하한 내림, 상한 올림, 검토 stats-D-STAT-06)
    assert nt["N:R2:TRT003:dist_hi"] == math.ceil(round(can.aroma_distance.hi * 1000, 9)) / 1000
    assert nt["N:R2:TRT003:fw_lo"] == math.floor(round(can.fresh_weight.lo * 10, 9)) / 10
    assert nt["N:R2:TRT003:int"] == round(can.intensity_ratio.mean, 3)
    assert nt["N:R2:TRT003:D"] == round(can.desirability, 3)
    assert nt["N:R2:TRT001:int_lo"] == 1.0
    assert nt["N:R2:TRT003:lnrr_FRESH_WEIGHT"] == round(math.log(62 / 50), 3)
    c = next(c for c in rep.comparison if c.a_treatment == "TRT003")
    assert nt["N:R2:TRT003:p_better_TRT002"] == round(c.prob_a_better, 3)
    assert nt["N:R2:TRT003:dD_TRT002"] == round(c.mean_delta, 3)
    assert "N:R2:TRT003:z_FRESH_WEIGHT" in nt
    assert all(v == round(v, 3) for v in nt.values())


def test_report_feeds_agent3_slot_without_removals():
    """보고서 → judgment_inputs → 숫자 표 → 모의 에이전트3: 숫자 표 값을 그대로 인용한 기록이 모두 검증을 통과한다."""
    _, _, rep = _simple_report()
    py, allowed = S.judgment_inputs(rep, bundle_ids={"B1"}, c_effect_ids=set(), combination=set())
    numbers = AN.number_table(rep)
    recs, check, prov = S.agent3_round(rep, allowed, numbers, py, MockLLMClient())
    assert check["status"] == "VALIDATED" and check["removed"] == []
    by = {r.arm_id: r for r in recs}
    assert set(by) == {"R2-INC", "R2-CAN"}
    assert (by["R2-CAN"].judgment, by["R2-CAN"].acceptance_status, by["R2-CAN"].comparison) == (
        "POSITIVE", "MEETS", "BETTER")
    assert all(r.cited_numbers and set(r.cited_numbers) <= set(numbers) for r in recs)


def test_held_cases():
    design = _design(SIMPLE_ARMS)
    can_units = [(r.run_no, s) for r in design.runs for s, a in r.shelf_arms.items() if a == "R2-CAN"]
    inc_units = [(r.run_no, s) for r in design.runs for s, a in r.shelf_arms.items() if a == "R2-INC"]
    ctl_runs = [r.run_no for r in design.runs if "R2-CTL" in r.shelf_arms.values()]
    preds = [_pred("TRT003", "R2-CAN", FRESH_WEIGHT, 0.2, 0.05)]
    # 1. 후보의 한 단위에 GC-MS가 없다 → 유효 단위 1, 한 선반, 시료 6/12 → HELD
    units = _units_for(design, SIMPLE, no_gc=can_units[:1])
    rep = AN.analyze_round(design, units, VAR, REG_SIMPLE, FORM, DI, preds, [], [], None)
    can = next(a for a in rep.arms if a.arm_id == "R2-CAN")
    assert can.acceptance == "HELD" and can.effect_judgment == "UNDETERMINED" and can.desirability is None
    for code in ("HOLD_UNITS", "HOLD_ONE_SHELF", "HOLD_GCMS_SHARE"):
        assert code in can.hold_reason
    assert (can.units_valid, can.n_gcms, can.n_gcms_planned) == (1, 6, 12)
    assert next(c for c in rep.comparison if c.a_treatment == "TRT003").result == "HELD"
    assert rep.round_outcome == "HELD"
    assert all(e.lnrr is None and e.ci95 is None for e in rep.effects if e.treatment_id == "TRT003")
    assert rep.ledger_scoring[0]["grade"] == "UNOBSERVABLE"
    assert "N:R2:TRT003:D" not in AN.number_table(rep)
    assert any("판정 보류" in w for w in rep.warnings)
    # 2. 현 최적 단위 하나가 아예 없다(계획 시료는 설계 기준으로 센다)
    rep = AN.analyze_round(design, _units_for(design, SIMPLE, drop=inc_units[:1]), VAR, REG_SIMPLE, FORM, DI, [],
                           [], [], None)
    inc = next(a for a in rep.arms if a.arm_id == "R2-INC")
    assert inc.acceptance == "HELD" and inc.n_gcms_planned == 12 and "HOLD_UNITS" in inc.hold_reason
    assert next(c for c in rep.comparison if c.a_treatment == "TRT003").result == "HELD"
    # 3. 대조군이 있는 작기의 잠금이 무효 → 대조군 HELD(HOLD_LOCK), 대조군 기준 지표를 쓰는 처리도 HELD
    rep = AN.analyze_round(design, _units_for(design, SIMPLE), VAR, REG_SIMPLE, FORM, DI, [], [], [], None,
                           invalid_lock_runs=ctl_runs[:1])
    assert all(a.acceptance == "HELD" for a in rep.arms)
    assert "HOLD_LOCK" in next(a for a in rep.arms if a.role == "CONTROL").hold_reason
    assert all("HOLD_CONTROL" in a.hold_reason for a in rep.arms if a.role != "CONTROL")
    assert all(c.result == "HELD" for c in rep.comparison) and rep.round_outcome == "HELD"


def test_confirm_round_fails_and_design_mismatch():
    effects = {**SIMPLE, "TRT002": _eff(43, 16, 8, 30, 1000)}                 # 생체중 구간 전체가 하한 밑
    design = _design({"R3-CTL": ("CONTROL", "TRT001"), "R3-CFM": ("CONFIRM_TARGET", "TRT002")}, kind="CONFIRM",
                     run_start=8, k=3)
    units = _units_for(design, effects)
    rep = AN.analyze_round(design, units, VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    cfm = next(a for a in rep.arms if a.arm_id == "R3-CFM")
    assert cfm.acceptance == "FAILS" and cfm.fresh_weight.hi < 40.0
    assert [c.comparison_id for c in rep.comparison] == ["CMP-D:R3:TRT002:TRT001"]
    assert rep.round_outcome == "NOT_IMPROVED"
    assert cfm.contrast_vs_control[FRESH_WEIGHT].se ** 2 == pytest.approx(VAR[FRESH_WEIGHT].unit_variance(12))
    bad = [u.model_copy(update={"treatment_id": "TRT003"}) if u.treatment_id == "TRT002" else u for u in units]
    with pytest.raises(ValueError, match="설계 배치"):
        AN.analyze_round(design, bad, VAR, REG_SIMPLE, FORM, DI, [], [], [], None)
    with pytest.raises(ValueError, match="등록부"):
        AN.analyze_round(design, units, VAR, REG_SIMPLE[:1], FORM, DI, [], [], [], None)
    ref = DI.model_copy(update={"intensity_reference": "REFERENCE_SAMPLE"})
    with pytest.raises(ValueError, match="기준 시료"):
        AN.analyze_round(design, units, VAR, REG_SIMPLE, FORM, ref, [], [], [], None)
    rep2 = AN.analyze_round(design, units, VAR, REG_SIMPLE, FORM, ref, [], [], [], None, reference_intensity=1250.0)
    ctl2 = next(a for a in rep2.arms if a.role == "CONTROL")
    assert ctl2.intensity_ratio.mean == pytest.approx(math.exp(ctl2.ls[INTENSITY].mean) / 1250.0)


# ------------------------------------------------------------------ 2요인 세계: 소급 판정, 상호작용 확인, 2차 추정

def _cond(cid, factor, key, unit, treat, levels):
    return SelectedCondition(condition_id=cid, factor_code=factor, setpoint_key=key, unit=unit,
                             control_value=BASE[key], treatment_value=treat, source_levels=levels, bundle_ids=["B1"],
                             group_count=2, rank_score=0.1, trace=[])


C_FR = _cond("C1", "LIGHT_QUALITY", "far_red_ratio", "ratio", 0.12, [0.1, 0.14])
C_EC = _cond("C2", "EC_NUTRIENT_CONC", "ec_ms_cm", "mS_per_cm", 2.0, [1.9, 2.1])
FR_EFF = _eff(43, 16, 8, 55, 1050)                    # 원적색 단독(가정값)
EC_EFF = _eff(40, 19, 7.6, 54, 1000)                  # EC 단독(가정값)
WORLD = {"TRT001": {o: 0.0 for o in OUTS}, "TRT002": FR_EFF, "TRT003": EC_EFF,
         # 조합: 가법 합 + 생체중 상호작용 −0.30(가정값)
         "TRT004": {o: FR_EFF[o] + EC_EFF[o] + (-0.30 if o == FRESH_WEIGHT else 0.0) for o in OUTS}}
C_LAYOUT = [(1, "C1", "S1", "S2"), (2, "C1", "S2", "S1"), (3, "C2", "S1", "S2"), (4, "C2", "S2", "S1")]


def _world():
    space = sp.build_search_space([C_FR, C_EC], FORM, STEPS, 0.1, BASE)
    kw = dict(steps=STEPS, duration_days=36, protocol_hash="sha256:protocol",
              d_keys=[d.setpoint_key for d in space.dimensions])
    reg = []
    _, reg = sp.register(reg, BASE, round_no=1, source="CONTROL", **kw)
    _, reg = sp.register(reg, {**BASE, "far_red_ratio": 0.12}, round_no=1, source="C_CONDITION", c_condition_id="C1",
                         **kw)
    _, reg = sp.register(reg, {**BASE, "ec_ms_cm": 2.0}, round_no=1, source="C_CONDITION", c_condition_id="C2", **kw)
    _, reg = sp.register(reg, {**BASE, "far_red_ratio": 0.12, "ec_ms_cm": 2.0}, round_no=2, source="D_CANDIDATE",
                         **kw)
    tid_of = {"C1": "TRT002", "C2": "TRT003"}
    c_units = []
    for run, cid, t_shelf, c_shelf in C_LAYOUT:
        c_units += [_unit(run, t_shelf, tid_of[cid], WORLD, rnd=1), _unit(run, c_shelf, "TRT001", WORLD, rnd=1)]
    c_design = Round1Design(
        design_id="DSN-R1-001", project_id="P", round1_input=Round1Input(factor_map=[]), conditions=[C_FR, C_EC],
        runs=[CrossoverRun(run_no=r, condition_id=c, treatment_shelf=t, control_shelf=s, run_dir=f"c/run{r}/")
              for r, c, t, s in C_LAYOUT],
        not_tested=[], candidates=[], modifications=[], expected=[], trace=[], seed=1)
    var = pooled_variance(c_units, VariancePriorSpec())
    return space, reg, c_units, c_design, var


def _c_report(sig_outcome):
    eff = EffectEstimate(effect_id=f"EFF:C1:{sig_outcome}", condition_id="C1", outcome=sig_outcome, lnrr=0.07,
                         ci95=(0.02, 0.12), n=24, df=20, reproduction="NO_LITERATURE", literature_direction=None,
                         literature_bundles=[])
    res = ConditionResult(condition_id="C1", effects=[eff], desirability_control=None, desirability_treatment=None,
                          aroma_distance_control=None, aroma_distance_treatment=None, fresh_weight_control=None,
                          fresh_weight_treatment=None, judgment="POSITIVE", judgment_trace=[], expected_scoring=[])
    return Round1Report(report_id="RPT-R1-001", project_id="P", design_id="DSN-R1-001", results=[res],
                        data_lock_ids=[], warnings=[], method_trace=[])


def test_retro_round1_uses_crossover_pairs_and_g0_4():
    space, reg, c_units, c_design, var = _world()
    locks = {1: "APR-L1", 2: "APR-L2", 3: "APR-L3", 4: "APR-L4"}
    entries, det = AN.retro_round1(c_design, c_units, var, reg, FORM, DI, g0_4_passed=True, lock_review_ids=locks,
                                   c_report=_c_report("k1"), frozen_in_review_id="APR-NXT2")
    by = {e.treatment_id: e for e in entries}
    assert [e.treatment_id for e in entries] == ["TRT001", "TRT002", "TRT003"]
    assert (by["TRT001"].role, by["TRT002"].role) == ("CONTROL", "C_CONDITION")
    assert all(e.round_no == 1 and e.counts_toward_meeting and not e.preregistered for e in entries)
    assert by["TRT001"].lock_review_ids == ["APR-L1", "APR-L2", "APR-L3", "APR-L4"]   # 대조군은 C 모든 작기
    assert by["TRT002"].lock_review_ids == ["APR-L1", "APR-L2"]                       # 조건은 그 교차 쌍
    assert by["TRT002"].setting_key == next(r for r in reg if r.treatment_id == "TRT002").setting_key
    arms = det["arms"]
    assert arms["TRT001"].units_valid == 4 and arms["TRT002"].units_valid == 2 and arms["TRT002"].n_gcms == 12
    assert det["condition_treatments"] == {"C1": "TRT002", "C2": "TRT003"}
    iv = arms["TRT002"].contrast_vs_control["k1"]
    assert iv.mean == pytest.approx(FR_EFF["k1"], abs=1e-9) and iv.df == var["k1"].unit_var_df
    assert [c.comparison_id for c in det["comparison"]] == ["CMP-D:R1:TRT002:TRT001", "CMP-D:R1:TRT003:TRT001"]
    assert by["TRT002"].comparison == det["comparison"][0].result
    assert {e.effect_id for e in det["effects"]} >= {"EFF-D:R1:TRT002:k1", "EFF-D:R1:TRT003:FRESH_WEIGHT"}
    # C에서 유의했던 k1 효과가 단위 분석(ν 작음)에서는 0을 포함 → PLANT_LEVEL_DEPENDENT 재료
    assert det["plant_level_dependent"] == {"C1": ["k1"]}
    assert set(det["desirability"]) == {"TRT001", "TRT002", "TRT003"}
    # G0-4를 통과하지 못하면 충족 차수로 세지 않는다(판정 자체는 같다)
    e2, det2 = AN.retro_round1(c_design, c_units, var, reg, FORM, DI, g0_4_passed=False)
    assert [e.status for e in e2] == [e.status for e in entries]
    assert not any(e.counts_toward_meeting for e in e2) and not det2["g0_4_passed"]
    # 같은 입력이면 같은 결과
    e3, _ = AN.retro_round1(c_design, c_units, var, reg, FORM, DI, g0_4_passed=True, lock_review_ids=locks,
                            c_report=_c_report("k1"), frozen_in_review_id="APR-NXT2")
    assert [e.model_dump() for e in e3] == [e.model_dump() for e in entries]
    # C 배치와 다른 단위는 받지 않는다
    bad = [u.model_copy(update={"treatment_id": "TRT003"}) if u.run_no == 1 and u.treatment_id == "TRT002" else u
           for u in c_units]
    with pytest.raises(ValueError, match="C 배치"):
        AN.retro_round1(c_design, bad, var, reg, FORM, DI, g0_4_passed=True)


def test_interaction_check_and_pooled_desirability():
    space, reg, c_units, c_design, var = _world()
    cells, dropped = sg.build_cells(c_units, reg, space)
    base = sg.pooled_control_baseline(c_units, var, KEYS, [], 0.05)
    snap = sg.fit_surrogate(cells, space, var, SurrogatePriorSpec(), [], base, ["APR-L1"], 1, seed=DI.seed,
                            dropped=dropped, run_loso=False)
    design = _design({"R2-CTL": ("CONTROL", "TRT001"), "R2-INC": ("INCUMBENT", "TRT002"),
                      "R2-CAN": ("CANDIDATE", "TRT004")})
    d_units = _units_for(design, WORLD)
    rep = AN.analyze_round(design, c_units + d_units, var, reg, FORM, DI, [], [], [], snap)
    ic = rep.interaction_check
    assert ic["status"] == "COMPUTED" and ic["treatment_id"] == "TRT004" and ic["arm_id"] == "R2-CAN"
    assert set(ic["changed_keys"]) == {"far_red_ratio", "ec_ms_cm"} and ic["model_version"] == snap.model_version
    rows = {r["outcome"]: r for r in ic["rows"]}
    assert rows[FRESH_WEIGHT]["difference"] == pytest.approx(-0.30, abs=0.05)     # 숨긴 상호작용을 드러낸다
    assert rows[FRESH_WEIGHT]["hi"] < 0
    assert abs(rows["k3"]["difference"]) < 0.05 and rows["k3"]["lo"] < 0 < rows["k3"]["hi"]
    assert len(rep.units) == 6 and all(u.round_no == 2 for u in rep.units)        # 이 차수 단위만 쓴다
    # 한 요인만 바꾼 처리뿐이면 생략 표시
    design1 = _design(SIMPLE_ARMS)
    rep1 = AN.analyze_round(design1, _units_for(design1, SIMPLE), VAR, REG_SIMPLE, FORM, DI, [], [], [], snap)
    assert rep1.interaction_check["status"] == "SKIPPED"
    # 2차 추정: C·D 모든 단위 합동 최소제곱 평균의 바람직도(합동 대조군 기준)
    pooled = AN.pooled_desirability(c_units + d_units, var, FORM, DI, draws=500)
    assert set(pooled) == {"TRT001", "TRT002", "TRT003", "TRT004"}
    p1 = pooled["TRT001"]
    assert p1["D"] == pytest.approx(desirability(p1["distance"], p1["distance"], p1["fresh_weight_g"],
                                                 p1["fresh_weight_g"], FORM, DI))
    assert p1["intensity_ratio"] == 1.0 and p1["n_units"] == 6                   # C 4단위 + 2차수 2단위
    assert pooled["TRT002"]["fresh_weight_g"] == pytest.approx(
        p1["fresh_weight_g"] * math.exp(FR_EFF[FRESH_WEIGHT]), rel=1e-9)
    assert all(v["D_lo"] is not None and v["D_lo"] <= v["D_hi"] for v in pooled.values())
    assert AN.pooled_desirability(c_units + d_units, var, FORM, DI, draws=500) == pooled
    with pytest.raises(ValueError):
        AN.pooled_desirability([u for u in d_units if u.treatment_id != "TRT001"], var, FORM, DI)


# ================================================================== 현 최적(4.4절)

def E(tid, rnd, status, role="CANDIDATE", cmp=None, prereg=None, surprise=False, counts=True):
    return AcceptanceEntry(treatment_id=tid, setting_key=f"sha256:{tid}", round_no=rnd, role=role, status=status,
                           comparison=cmp, preregistered=(role in ("INCUMBENT", "CONFIRM_TARGET")) if prereg is None
                           else prereg, surprise=surprise, counts_toward_meeting=counts)


def C(a, b, result):
    return RoundComparison(comparison_id=f"CMP-D:R2:{a}:{b}", a_treatment=a, b_treatment=b,
                           prob_a_better=None, mean_delta=None, result=result, draws=0)


def test_initial_incumbent_order():
    hist = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "BORDERLINE", "C_CONDITION"),
            E("TRT003", 1, "MEETS", "C_CONDITION"), E("TRT004", 1, "MEETS", "C_CONDITION"),
            E("TRT005", 1, "FAILS", "C_CONDITION")]
    D = {"TRT002": 0.9, "TRT003": 0.5, "TRT004": 0.6, "TRT005": 0.99}
    cond = {"TRT002": "C1", "TRT003": "C2", "TRT004": "C3", "TRT005": "C4"}
    tid, st, _ = SR.initial_incumbent(hist, ["TRT002", "TRT003", "TRT004", "TRT005"], D, condition_of=cond)
    assert (tid, st) == ("TRT004", "CONFIRMABLE")          # MEETS > BORDERLINE, 그다음 바람직도
    tid, st, _ = SR.initial_incumbent(hist, ["TRT003", "TRT004"], {"TRT003": 0.6, "TRT004": 0.6}, condition_of=cond)
    assert tid == "TRT003"                                 # 동률이면 condition_id 순
    tid, st, _ = SR.initial_incumbent(hist, ["TRT002"], D)
    assert (tid, st) == ("TRT002", "PROVISIONAL")
    nc = [E(t, 1, s, "C_CONDITION", counts=False) for t, s in (("TRT003", "MEETS"),)]
    assert SR.initial_incumbent(nc, ["TRT003"], D)[:2] == ("TRT003", "PROVISIONAL")   # G0-4 실패면 충족으로 세지 않음
    assert SR.initial_incumbent(hist, ["TRT005"], D)[:2] == (None, "CONTROL")         # 모두 FAILS


def test_next_incumbent_rules():
    base = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION"),
            E("TRT003", 1, "BORDERLINE", "C_CONDITION")]
    pd = {"TRT002": 0.5, "TRT003": 0.7, "TRT004": 0.8, "TRT005": 0.9}
    # 규칙 1: 현 최적 FAILS → FAILS 없고 최근 MEETS·BORDERLINE인 측정 처리 가운데 합동 바람직도 최대
    h = base + [E("TRT001", 2, "MEETS", "CONTROL"), E("TRT002", 2, "FAILS", "INCUMBENT"),
                E("TRT004", 2, "BORDERLINE", cmp="UNDETERMINED")]
    rr = {"TRT001": "MEETS", "TRT002": "FAILS", "TRT004": "BORDERLINE"}
    assert SR.next_incumbent("TRT002", "CONFIRMABLE", rr, [C("TRT004", "TRT002", "BETTER")], pd,
                             history=h)[:2] == ("TRT004", "PROVISIONAL")
    h_only = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION"),
              E("TRT002", 2, "FAILS", "INCUMBENT"), E("TRT004", 2, "FAILS")]
    assert SR.next_incumbent("TRT002", "CONFIRMABLE", {"TRT002": "FAILS", "TRT004": "FAILS"}, [], pd,
                             history=h_only)[:2] == (None, "CONTROL")
    # 규칙 2: 후보가 BETTER이고 등급이 같거나 높으면 교체
    h2 = base + [E("TRT002", 2, "MEETS", "INCUMBENT"), E("TRT004", 2, "MEETS", cmp="BETTER")]
    rr2 = {"TRT001": "MEETS", "TRT002": "MEETS", "TRT004": "MEETS"}
    assert SR.next_incumbent("TRT002", "CONFIRMABLE", rr2, [C("TRT004", "TRT002", "BETTER")], pd,
                             history=h2)[:2] == ("TRT004", "CONFIRMABLE")
    # 등급이 낮거나(BORDERLINE < MEETS) BETTER가 아니면 유지(교체 문턱)
    rr3 = {**rr2, "TRT004": "BORDERLINE"}
    assert SR.next_incumbent("TRT002", "CONFIRMABLE", rr3, [C("TRT004", "TRT002", "BETTER")], pd,
                             history=h2)[:2] == ("TRT002", "CONFIRMABLE")
    assert SR.next_incumbent("TRT002", "CONFIRMABLE", rr2, [C("TRT004", "TRT002", "UNDETERMINED")], pd,
                             history=h2)[0] == "TRT002"
    # 규칙 3: 현 최적이 대조군이면 대조군 대비 BETTER이고 FAILS·HELD가 아닌 후보 중 합동 바람직도 최대
    h3 = [E("TRT001", 2, "MEETS", "CONTROL"), E("TRT004", 2, "BORDERLINE", cmp="BETTER"),
          E("TRT005", 2, "FAILS", cmp="BETTER")]
    rr4 = {"TRT001": "MEETS", "TRT004": "BORDERLINE", "TRT005": "FAILS"}
    cmps = [C("TRT004", "TRT001", "BETTER"), C("TRT005", "TRT001", "BETTER")]
    assert SR.next_incumbent(None, "CONTROL", rr4, cmps, pd, history=h3)[:2] == ("TRT004", "PROVISIONAL")
    assert SR.next_incumbent("TRT001", "CONTROL", {**rr4, "TRT004": "HELD"}, cmps, pd,
                             history=h3)[:2] == (None, "CONTROL")
    # 규칙 4: 유지하면서 상태만 갱신
    h4 = [E("TRT002", 1, "BORDERLINE", "C_CONDITION"), E("TRT002", 2, "MEETS", "INCUMBENT")]
    assert SR.next_incumbent("TRT002", "PROVISIONAL", {"TRT002": "MEETS"}, [], pd,
                             history=h4)[:2] == ("TRT002", "CONFIRMABLE")
    with pytest.raises(ValueError):
        SR.next_incumbent("TRT002", "CONTROL", {}, [], pd, history=h4)
    with pytest.raises(ValueError):
        SR.next_incumbent("TRT002", "PROVISIONAL", {"TRT002": "GOOD"}, [], pd, history=h4)


# ================================================================== 정지 규칙 진리표(12.7 #10)

SPEC = StopRuleSpec()
REG = [TreatmentRecord(treatment_id=f"TRT{i:03d}", setting_key=f"sha256:TRT{i:03d}",
                       setpoints={"far_red_ratio": 0.01 * i}, d_values={}, first_round=1,
                       source="CONTROL" if i == 1 else "D_CANDIDATE") for i in range(1, 8)]
GATES = {"blocked": [], "d_floor": 0.1, "aroma_distance_max": 0.5, "no_factor": False}
MODEL = {"status": "OK", "pf_star": 0.6, "pf_star_prev": None, "max_mean_improvement": 0.1, "mde_D": 0.1,
         "pooled_D": {}, "requires_ack": []}
C_MEET = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "MEETS", "C_CONDITION")]


def _b(runs_started=3, rounds_designed=1, **kw):
    return {"max_runs": 6, "runs_started": runs_started, "max_rounds": 2, "rounds_designed": rounds_designed, **kw}


def ev(history, inc=None, model=None, budget=None, gates=None, k=2, m_req=2, acks=()):
    st = SR.incumbent_status(inc, SR.setting_summary(history, m_req))
    return SR.evaluate(history, REG, {"treatment_id": inc, "status": st}, {**MODEL, **(model or {})},
                       budget or _b(), {**GATES, **(gates or {})}, SPEC, m_req, after_round=k, surprise_acks=acks)


def _r2(inc_status="MEETS", can_status="BORDERLINE", cmp="UNDETERMINED", surprise=False, counts=True):
    """C 소급 MEETS + 2차수(현 최적 TRT002 사전 등록, 후보 TRT004)."""
    return [E("TRT001", 1, "MEETS", "CONTROL", counts=counts), E("TRT002", 1, "MEETS", "C_CONDITION", counts=counts),
            E("TRT001", 2, "MEETS", "CONTROL"), E("TRT002", 2, inc_status, "INCUMBENT", surprise=surprise),
            E("TRT004", 2, can_status, cmp=cmp)]


def test_rule0_blocked():
    e = ev(_r2(), inc="TRT002", gates={"blocked": ["원장 검증 실패(LEDGER_TAMPERED)"]})
    assert (e.recommendation, e.reason_code, e.allowed_options) == (None, "BLOCKED", [])
    assert e.rules[0].result and e.rules[0].inputs["blocked"]
    with pytest.raises(ValueError, match="BLOCKED"):
        SR.check_choice(e, "STOP", reason="중단")


def test_rule1_adjust_target_codes_and_priority():
    # 목표 도달 불가(d_floor > 상한)이고 실측 MEETS가 없으면 규칙 1이다. 실측 MEETS가 있으면 G0-5는 실측으로
    # 통과한다(검토 stop-F1, tests/test_stage_d_review_fixes_a.py)
    no_meet = [E("TRT001", 1, "BORDERLINE", "CONTROL"), E("TRT002", 1, "BORDERLINE", "C_CONDITION")]
    e = ev(no_meet, inc="TRT002", k=1, gates={"d_floor": 1.99})
    assert (e.recommendation, e.reason_code) == ("ADJUST_TARGET", "UNREACHABLE_FLOOR")
    assert e.allowed_options == ["STOP", "ADJUST_TARGET"] and not e.gates["G0-5"]
    for opt, target in (("CONTINUE", None), ("FINALIZE", "TRT002"), ("CONFIRM_ROUND", "TRT002")):
        with pytest.raises(ValueError, match="G0-5"):
            SR.check_choice(e, opt, target, reason="계속", acks=[])
    assert SR.check_choice(e, "STOP", reason="중단 보고로 간다")["override_of_recommendation"]
    assert ev(_r2(), inc="TRT002", model={"pf_star": 0.03}).reason_code == "NO_FEASIBLE"
    e = ev([E("TRT001", 1, "MEETS", "CONTROL")], k=1, model={"pf_star": 0.15, "pf_star_prev": 0.18})
    assert (e.recommendation, e.reason_code) == ("ADJUST_TARGET", "LOW_FEASIBLE_TWICE")
    assert "CONTINUE" in e.allowed_options                     # 후보가 있으면 연구원은 사유를 달고 계속할 수 있다
    for prev in (None, 0.25):                                  # 한 번만 낮으면 목표 조정 권고가 아니다
        assert ev([E("TRT001", 1, "MEETS", "CONTROL")], k=1,
                  model={"pf_star": 0.15, "pf_star_prev": prev}).recommendation == "CONTINUE"


def test_rule2_goal_met_counts_distinct_rounds():
    e = ev(_r2(), inc="TRT002")
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("FINALIZE", "GOAL_MET", "TRT002")
    assert e.eligible == ["TRT002"] and e.settings["TRT002"]["meet_rounds"] == [1, 2]
    assert e.finalist_id == "TRT002" and e.incumbent_status == "CONFIRMABLE"
    assert SR.check_choice(e, "FINALIZE", "TRT002") == {"override_of_recommendation": False, "required_acks": []}
    # 연속이 아니어도 서로 다른 차수 2개면 된다(2·4차수 MEETS, 3차수 BORDERLINE), C 소급은 세지 않음
    h = [E("TRT001", 1, "MEETS", "CONTROL", counts=False), E("TRT002", 1, "BORDERLINE", "C_CONDITION", counts=False),
         E("TRT002", 2, "MEETS", "INCUMBENT"), E("TRT002", 3, "BORDERLINE", "INCUMBENT"),
         E("TRT002", 4, "MEETS", "INCUMBENT")]
    e = ev(h, inc="TRT002", k=4, budget=_b(runs_started=9, rounds_designed=3, max_runs=12, max_rounds=4))
    assert (e.reason_code, e.settings["TRT002"]["meet_rounds"]) == ("GOAL_MET", [2, 4])
    # 대조군은 Eligible에 넣지 않는다
    assert "TRT001" not in ev(_r2(), inc="TRT002").eligible


def test_c_retro_counts_only_when_g0_4_passes():
    e = ev(_r2(counts=False), inc="TRT002")                    # G0-4 실패: C 소급 MEETS를 세지 않는다
    assert e.settings["TRT002"]["M"] == 1 and e.eligible == []
    assert (e.recommendation, e.reason_code) == ("CONTINUE", "CONTINUE")
    e = ev(_r2(counts=False), inc="TRT002", model={"status": "NO_CANDIDATE"})
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("CONFIRM_ROUND", "CONFIRM_INCUMBENT", "TRT002")
    assert ev(_r2(counts=True), inc="TRT002").reason_code == "GOAL_MET"


def test_preregistered_reproduction_required():
    # C 소급 MEETS + 2차수 후보로 MEETS: 충족 차수는 2개지만 사전 등록 재현(P)이 없다
    h = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT004", 1, "MEETS", "C_CONDITION"),
         E("TRT001", 2, "MEETS", "CONTROL"), E("TRT004", 2, "MEETS", cmp="BETTER")]
    e = ev(h, inc="TRT004", model={"status": "NO_CANDIDATE"})
    assert e.settings["TRT004"]["M"] == 2 and not e.settings["TRT004"]["P"] and e.eligible == []
    assert (e.recommendation, e.target_treatment) == ("CONFIRM_ROUND", "TRT004")
    with pytest.raises(ValueError, match="Eligible"):
        SR.check_choice(e, "FINALIZE", "TRT004", reason="확정")
    # 확인 차수에서 사전 등록 대상으로 MEETS → 확정 자격
    h2 = h + [E("TRT001", 3, "MEETS", "CONTROL"), E("TRT004", 3, "MEETS", "CONFIRM_TARGET")]
    e = ev(h2, inc="TRT004", k=3, budget=_b(runs_started=5, rounds_designed=2))
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("FINALIZE", "GOAL_MET", "TRT004")


def test_surprise_requires_acknowledgement():
    e = ev(_r2(surprise=True), inc="TRT002")
    assert e.eligible == [] and e.settings["TRT002"]["surprise_pending"]
    assert "SURPRISE_ON_FINALIST" in e.requires_ack and "FINALIZE" in e.allowed_options
    assert e.recommendation == "CONTINUE"
    with pytest.raises(ValueError, match="SURPRISE_ON_FINALIST"):
        SR.check_choice(e, "FINALIZE", "TRT002", reason="원장 놀람을 검토했다")
    with pytest.raises(ValueError, match="사유"):
        SR.check_choice(e, "FINALIZE", "TRT002", reason="검토",
                        acks=[{"flag": "SURPRISE_ON_FINALIST", "reason": " "}])
    out = SR.check_choice(e, "FINALIZE", "TRT002", reason="원장 놀람을 검토했다",
                          acks=[{"flag": "SURPRISE_ON_FINALIST", "reason": "측정 기록 확인"}])
    assert out == {"override_of_recommendation": True, "required_acks": ["SURPRISE_ON_FINALIST"]}
    assert SR.check_choice(e, "CONTINUE")["required_acks"] == []      # CONTINUE에는 SURPRISE 확인이 필요 없다
    e = ev(_r2(surprise=True), inc="TRT002", acks=["TRT002"])       # 이미 확인했으면 확정 자격
    assert e.reason_code == "GOAL_MET" and "SURPRISE_ON_FINALIST" not in e.requires_ack


def test_rule3_continue_records_provisional_finalist():
    # TRT002가 자격을 얻은 뒤 더 나은 후보 TRT004가 현 최적이 되었다 → CONTINUE, 예비 확정 후보 e* = TRT002
    h = _r2(can_status="MEETS", cmp="BETTER")
    e = ev(h, inc="TRT004", model={"pooled_D": {"TRT002": 0.6, "TRT004": 0.7}})
    assert (e.recommendation, e.reason_code, e.finalist_id, e.eligible) == ("CONTINUE", "CONTINUE", "TRT002",
                                                                             ["TRT002"])
    assert e.allowed_options == ["FINALIZE", "CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET"]
    assert e.target_treatment is None and e.stagnation is False


def test_rule4_confirm_incumbent_when_budget_is_two():
    e = ev(_r2(counts=False), inc="TRT002", budget=_b(runs_started=4))
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("CONFIRM_ROUND", "CONFIRM_INCUMBENT", "TRT002")
    assert "CONTINUE" not in e.allowed_options and e.budget["B_rem"] == 2
    with pytest.raises(ValueError, match="상한"):
        SR.check_choice(e, "CONTINUE", reason="더 탐색")


def test_rule5_finalize_eligible_at_cap_stagnation_or_no_candidate():
    h = _r2(can_status="MEETS", cmp="BETTER")
    h_inc_border = h + [E("TRT001", 3, "MEETS", "CONTROL"), E("TRT004", 3, "BORDERLINE", "INCUMBENT"),
                        E("TRT005", 3, "BORDERLINE", cmp="WORSE")]
    big = dict(max_runs=9, max_rounds=3)
    pd = {"pooled_D": {"TRT002": 0.6}}
    e = ev(h_inc_border, inc="TRT004", k=3, budget=_b(runs_started=6, rounds_designed=2), model=pd)
    assert (e.recommendation, e.reason_code, e.target_treatment) == ("FINALIZE", "CONFIRMED_AT_CAP", "TRT002")
    e = ev(h_inc_border, inc="TRT004", k=3, budget=_b(runs_started=6, rounds_designed=2, **big),
           model={**pd, "max_mean_improvement": 0.01})
    assert e.stagnation and (e.recommendation, e.reason_code) == ("FINALIZE", "CONFIRMED_AT_STAGNATION")
    e = ev(h_inc_border, inc="TRT004", k=3, budget=_b(runs_started=6, rounds_designed=2, **big),
           model={**pd, "status": "NO_CANDIDATE"})
    assert not e.stagnation and e.reason_code == "CONFIRMED_NO_CANDIDATE"


def test_rule6_stop_codes():
    h = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "BORDERLINE", "C_CONDITION"),
         E("TRT001", 2, "MEETS", "CONTROL"), E("TRT002", 2, "BORDERLINE", "INCUMBENT"),
         E("TRT004", 2, "BORDERLINE", cmp="UNDETERMINED")]
    e = ev(h, inc="TRT002", budget=_b(runs_started=6, rounds_designed=2))
    assert (e.recommendation, e.reason_code) == ("STOP", "BUDGET")
    assert e.allowed_options == ["STOP", "ADJUST_TARGET"]
    with pytest.raises(ValueError, match="상한"):                  # 상한(마지막 NEXT_ROUND)에서 CONTINUE 거부
        SR.check_choice(e, "CONTINUE", reason="한 차수 더")
    # 요인 0개면 현 최적·확정 자격이 남아 있어도 STOP(NO_CONFIRMED_FACTOR)이다
    nf = ev(_r2(), inc="TRT002", gates={"no_factor": True}, model={"status": "NOT_RUN"})
    assert (nf.recommendation, nf.reason_code) == ("STOP", "NO_CONFIRMED_FACTOR")
    assert any("관행 조건" in t for t in e.trace)                 # 대조군이 충족했다는 사실을 남긴다
    e = ev(h, inc="TRT002", model={"max_mean_improvement": 0.01})
    assert e.stagnation and (e.recommendation, e.reason_code) == ("STOP", "STAGNATION")
    assert "CONTINUE" in e.allowed_options                       # 정체여도 연구원은 사유를 달고 계속할 수 있다
    assert ev(h, inc="TRT002", model={"status": "NO_CANDIDATE"}).reason_code == "NO_CANDIDATE"
    assert ev(h, inc="TRT002", model={"status": "MODEL_FAILED", "max_mean_improvement": None}
              ).reason_code == "NO_CANDIDATE"
    e = ev([E("TRT001", 1, "MEETS", "CONTROL")], k=1, gates={"no_factor": True}, model={"status": "NOT_RUN"})
    assert (e.recommendation, e.reason_code, e.allowed_options) == ("STOP", "NO_CONFIRMED_FACTOR",
                                                                    ["STOP", "ADJUST_TARGET"])
    with pytest.raises(ValueError, match="NO_CONFIRMED_FACTOR"):
        SR.check_choice(e, "CONFIRM_ROUND", "TRT001", reason="확인")
    assert set(SR.REASON_CODES[6]) == {"BUDGET", "STAGNATION", "NO_CANDIDATE", "NO_CONFIRMED_FACTOR"}


def test_stagnation_definition():
    h = [E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "BORDERLINE", "C_CONDITION"),
         E("TRT002", 2, "BORDERLINE", "INCUMBENT"), E("TRT004", 2, "BORDERLINE", cmp="WORSE")]
    flat = {"max_mean_improvement": 0.0}
    # k = 1에서는 정체를 판정하지 않는다
    e1 = ev(h[:2], inc="TRT002", k=1, model=flat)
    assert e1.stagnation is None and e1.recommendation == "CONTINUE"
    # HELD 비교는 정체로 세지 않는다
    held = h[:3] + [E("TRT004", 2, "HELD", cmp="HELD")]
    assert ev(held, inc="TRT002", model=flat).stagnation is False
    # 문턱 = max(0.02, 0.5 × MDE): MDE 0.1이면 0.05, MDE 0.02면 0.02
    assert ev(h, inc="TRT002", model={"max_mean_improvement": 0.04, "mde_D": 0.1}).stagnation is True
    assert ev(h, inc="TRT002", model={"max_mean_improvement": 0.04, "mde_D": 0.02}).stagnation is False
    assert ev(h, inc="TRT002", model={"max_mean_improvement": 0.04, "mde_D": None}).stagnation is False
    # 후보가 BETTER였으면 정체가 아니다
    better = h[:3] + [E("TRT004", 2, "BORDERLINE", cmp="BETTER")]
    assert ev(better, inc="TRT002", model=flat).stagnation is False
    # 두 후보(현 최적이 대조군)면 둘 다 BETTER가 아니어야 정체
    two = [E("TRT001", 2, "MEETS", "CONTROL"), E("TRT004", 2, "BORDERLINE", cmp="WORSE"),
           E("TRT005", 2, "BORDERLINE", cmp="UNDETERMINED")]
    assert ev(two, model=flat).stagnation is True


def test_deadline_limits_rounds():
    # 2027-01-01 평가, 납기는 확인 차수(135일) + E 135일 + 보고 14일에 딱 맞는다 → 탐색 차수(192일)는 열 수 없다
    b = _b(deadline="2027-10-12", today="2027-01-01")
    e = ev(_r2(counts=False), inc="TRT002", budget=b)
    assert e.budget["R_rem_explore"] == 0 and e.budget["R_rem_confirm"] == 1 and e.budget["source"] == "DERIVED"
    assert e.budget["confirm_end"] == "2027-05-16" and e.budget["latest_round_end"] == "2027-05-16"
    assert (e.recommendation, e.reason_code) == ("CONFIRM_ROUND", "CONFIRM_INCUMBENT")
    with pytest.raises(ValueError, match="납기"):
        SR.check_choice(e, "CONTINUE", reason="계속")
    e = ev(_r2(counts=False), inc="TRT002", budget=_b(deadline="2027-10-11", today="2027-01-01"))
    assert e.budget["R_rem_confirm"] == 0 and e.recommendation == "STOP" and e.reason_code == "BUDGET"
    with pytest.raises(ValueError, match="평가일"):
        ev(_r2(), inc="TRT002", budget=_b(deadline="2027-10-12"))
    full = SR.budget_inputs(DI, runs_started=2, rounds_designed=1, today="2027-01-01")
    assert (full["max_runs"], full["max_rounds"], full["deadline"]) == (6, 2, None)


def test_researcher_choice_rejections():
    e = ev(_r2(counts=False), inc="TRT002", model={"requires_ack": ["CR-EXTRAP"]})
    assert e.recommendation == "CONTINUE" and e.requires_ack == ["CR-EXTRAP"]
    # 필요한 플래그 확인이 없거나 사유가 없으면 거부, 있으면 통과
    with pytest.raises(ValueError, match="CR-EXTRAP"):
        SR.check_choice(e, "CONTINUE")
    with pytest.raises(ValueError, match="사유"):
        SR.check_choice(e, "CONTINUE", acks=[{"flag": "CR-EXTRAP", "reason": ""}])
    with pytest.raises(ValueError, match="형식"):
        SR.check_choice(e, "CONTINUE", acks=["CR-EXTRAP"])
    assert SR.check_choice(e, "CONTINUE", acks=[{"flag": "CR-EXTRAP", "reason": "외삽 거리 확인"}]) == {
        "override_of_recommendation": False, "required_acks": ["CR-EXTRAP"]}
    # 권고와 다르면 사유가 필요하다
    with pytest.raises(ValueError, match="사유"):
        SR.check_choice(e, "STOP")
    with pytest.raises(ValueError, match="사유"):
        SR.check_choice(e, "ADJUST_TARGET", reason="  ")
    assert SR.check_choice(e, "STOP", reason="예산 사정")["override_of_recommendation"]
    # 대상 규칙: FINALIZE·CONFIRM_ROUND에는 대상이 필요하고, 그 밖에는 대상을 주지 않는다
    with pytest.raises(ValueError, match="meta_target"):
        SR.check_choice(e, "CONFIRM_ROUND", None, reason="확인")
    with pytest.raises(ValueError, match="대상"):
        SR.check_choice(e, "STOP", "TRT002", reason="중단")
    with pytest.raises(ValueError, match="Eligible"):
        SR.check_choice(e, "FINALIZE", "TRT002", reason="확정")              # 조건 밖 FINALIZE
    assert "FINALIZE" not in e.allowed_options
    # 확인 대상: FAILS 이력이 있거나 대조군이면 거부, 최근 MEETS·BORDERLINE이면 사유를 달고 허용
    h = _r2(counts=False) + [E("TRT005", 2, "FAILS", cmp="WORSE")]
    e2 = ev(h, inc="TRT002")
    for bad in ("TRT005", "TRT001", "TRT007"):
        with pytest.raises(ValueError, match="CONFIRM_ROUND"):
            SR.check_choice(e2, "CONFIRM_ROUND", bad, reason="확인")
    assert SR.check_choice(e2, "CONFIRM_ROUND", "TRT004", reason="후보를 재현")["override_of_recommendation"]
    with pytest.raises(ValueError, match="알 수 없는"):
        SR.check_choice(e2, "MAYBE")
    # 2차수 평가(v2)의 PLANT_LEVEL_DEPENDENT는 CONTINUE 때 확인이 필요하다(3차수부터는 없음)
    e3 = ev([E("TRT001", 1, "MEETS", "CONTROL"), E("TRT002", 1, "BORDERLINE", "C_CONDITION")], inc="TRT002", k=1,
            gates={"plant_level_dependent": ["LIGHT_QUALITY"]})
    assert e3.requires_ack == ["PLANT_LEVEL_DEPENDENT"]
    with pytest.raises(ValueError, match="PLANT_LEVEL_DEPENDENT"):
        SR.check_choice(e3, "CONTINUE")
    assert ev(_r2(), inc="TRT002", gates={"plant_level_dependent": ["LIGHT_QUALITY"]}).requires_ack == []


def test_evaluate_rejects_bad_inputs():
    with pytest.raises(ValueError, match="등록부"):
        ev(_r2() + [E("TRT099", 2, "MEETS")], inc="TRT002")
    with pytest.raises(ValueError, match="현 최적"):
        SR.evaluate(_r2(), REG, {"treatment_id": "TRT002", "status": "CONTROL"}, MODEL, _b(), GATES, SPEC, 2,
                    after_round=2)
    with pytest.raises(ValueError, match="aroma_distance_max"):
        SR.evaluate(_r2(), REG, {"treatment_id": None, "status": "CONTROL"}, MODEL, _b(), {}, SPEC, 2, after_round=2)
    # 모든 규칙 확인 기록이 남고, 결과는 JSON으로 저장할 수 있다
    e = ev(_r2(), inc="TRT002")
    assert [r.rule for r in e.rules] == list(range(7)) and e.rules[6].result
    assert json.loads(e.model_dump_json())["reason_code"] == "GOAL_MET"


def test_stop_rule_does_not_import_acquire():
    import ast
    from pathlib import Path
    tree = ast.parse(Path(SR.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
            names.update(f"{node.module}.{a.name}" for a in node.names)
        elif isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
    assert not any("acquire" in n or n.startswith(("herb_ai.llm", "herb_ai.agents", "anthropic")) for n in names)
