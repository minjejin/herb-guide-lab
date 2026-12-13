"""D 단계 조각 3 시험: 요인 공간·처리 등록부·신뢰 영역·격자·하드 필터(space), 배치(layout), 예측 원장(ledger).

설계 docs/decisions/stage_d_design.md 12.7절 3번(유든·교차 배치), 8번(신뢰 영역·격자·필터·반경 갱신 부분),
11번(처리 등록부), 12번(원장). 모의·결정론(난수는 고정 시드).
"""
import itertools
import json
import math

import numpy as np
import pytest

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import VARIABLES, Setpoints
from herb_ai.domain.round1 import ConditionResult, Round1Design, Round1Input, Round1Report, SelectedCondition
from herb_ai.domain.round_d import LedgerPrediction, SearchDimension, SearchSpace, StageDInput, TrustRegionSpec
from herb_ai.knowledge.catalogs import DATA_DIR
from herb_ai.stage_b.design import DesignError, check_ranges
from herb_ai.stage_d.layout import (
    confirm_runs, layout_seed, plan_hash, planned_counts, sample_plan, youden_layout, youden_runs,
)
from herb_ai.stage_d.ledger import GENESIS, Ledger, calibration, predictions_hash, score
from herb_ai.stage_d.space import (
    FILTERS, build_search_space, changed_factors, eligible_factors, extrapolation, from_z, full_setpoints, grid,
    levels_for_trust, near_boundary, on_step, point_blocks, register, room_keys, setpoint_problems, setting_key, snap,
    to_z, trust_box, update_radius,
)
from tests.fixtures.stage_a import papers as F
from tests.test_stage_b import CROP, INPUT

FORM = PurposeForm.model_validate(F.FORM)   # 연구실 범위: PPFD 150~400, 원적색 비율 0~0.3, EC 1.0~2.5
R1 = json.loads((DATA_DIR / "templates" / f"round1.{CROP}.json").read_text(encoding="utf-8"))
R1 = {**R1, "layout": "CROSSOVER", "max_runs": 4}   # 옛 교차 설계 시험(새 기본은 PAIRED_SCREEN)
BASE = Setpoints.model_validate(INPUT["setpoints"]).model_dump()   # PPFD 250, 원적색 0, EC 1.6, …
STEPS = {"ppfd_umol_m2_s": 10, "far_red_ratio": 0.01, "ec_ms_cm": 0.1, "ph": 0.1, "photoperiod_h": 0.5}   # 예시
TIPBURN = {"rule_id": "SE-TIPBURN", "conditions": [{"key": "ec_ms_cm", "op": ">=", "value": 2.4},
                                                   {"key": "ppfd_umol_m2_s", "op": ">=", "value": 350}]}   # 예시
FR_TREAT = (30 / 280 + 40 / 290) / 2    # C 원적색 처리 수준(µmol → 비율 뒤 중앙값, 간격 격자 밖)
PROTO = "sha256:protocol"


def _d_input(**kw):
    return StageDInput.model_validate({"factor_steps": STEPS, "safety_rules": [TIPBURN], **kw})


def _cond(cid, factor, key, unit, treat, levels):
    return SelectedCondition(condition_id=cid, factor_code=factor, setpoint_key=key, unit=unit,
                             control_value=BASE[key], treatment_value=treat, source_levels=levels, bundle_ids=["B1"],
                             group_count=2, rank_score=0.1, trace=[])


C1 = _cond("C1", "LIGHT_QUALITY", "far_red_ratio", "ratio", FR_TREAT, [30 / 280, 40 / 290])
C2 = _cond("C2", "EC_NUTRIENT_CONC", "ec_ms_cm", "mS_per_cm", 2.3, [2.2, 2.4])
C3 = _cond("C3", "LIGHT_INTENSITY", "ppfd_umol_m2_s", "umol_m2_s", 325.0, [300.0, 350.0])
C4 = _cond("C4", "PHOTOPERIOD", "photoperiod_h", "h", 18.0, [18.0, 20.0])


def _result(cid, judgment, d_ctrl=0.5, d_trt=0.6, hold=None):
    return ConditionResult(condition_id=cid, effects=[], desirability_control=d_ctrl, desirability_treatment=d_trt,
                           aroma_distance_control=2.0, aroma_distance_treatment=1.9, fresh_weight_control=50.0,
                           fresh_weight_treatment=55.0, judgment=judgment, judgment_trace=[], expected_scoring=[],
                           hold_reason=hold)


def _c_design(conds, not_tested=()):
    runs = []
    for i, c in enumerate(conds):
        for j in range(2):
            n = 2 * i + j + 1
            runs.append({"run_no": n, "condition_id": c.condition_id, "treatment_shelf": "S1" if j == 0 else "S2",
                         "control_shelf": "S2" if j == 0 else "S1", "run_dir": f"c/run{n}/"})
    return Round1Design(design_id="DSN-R1-001", project_id="P", round1_input=Round1Input.model_validate(R1),
                        conditions=conds, runs=runs, not_tested=list(not_tested), candidates=[], modifications=[],
                        expected=[], trace=[], seed=1)


def _c_report(results):
    return Round1Report(report_id="RPT-R1-001", project_id="P", design_id="DSN-R1-001", results=results,
                        data_lock_ids=[], warnings=[], method_trace=[])


def _space(*conds, margin=0.1):
    return build_search_space(list(conds), FORM, STEPS, margin, BASE)


def _wide_box(space):
    return trust_box(space, {d.setpoint_key: [d.lo, d.hi] for d in space.dimensions}, 0.4)


# ------------------------------------------------------------------ 4.1 들어오는 요인

def test_eligible_factors_takes_only_positive_shelf_factors():
    design = _c_design([C1, C2, C3, C4], not_tested=[
        {"factor": "TEMPERATURE", "reason": "방 단위 요인(방 1개라 처리를 나눌 수 없음)"},
        {"factor": "PHOTOPERIOD", "reason": "작기 상한 초과(상한 4작기 = 요인 2개)", "rank_score": 0.1},
        {"factor": "CO2", "reason": "확실성 높음·중간 묶음 없음"},
        {"candidate_check": {"removed": []}}])
    report = _c_report([_result("C1", "POSITIVE", 0.5, 0.7), _result("C2", "POSITIVE", 0.5, 0.55),
                        _result("C3", "NEGATIVE"), _result("C4", "POSITIVE")])
    conds, excluded = eligible_factors(design, report, FORM, True, STEPS, 3)
    assert [c.condition_id for c in conds] == ["C1", "C2"]
    codes = {(x["factor_code"], x["code"]) for x in excluded}
    assert ("LIGHT_INTENSITY", "C_NEGATIVE") in codes
    assert ("PHOTOPERIOD", "NO_LAB_RANGE") in codes            # 예시 목적 양식에 광주기 범위가 없다
    assert ("TEMPERATURE", "NOT_IDENTIFIABLE") in codes       # 방 단위(명세 H06)
    assert ("CO2", "NOT_IDENTIFIABLE") in codes               # factor_map에서 방 단위
    assert ("PHOTOPERIOD", "NOT_TESTED_CAP") in codes
    assert all(x["reason"] for x in excluded)
    # 선반이 탱크를 함께 쓰면 EC는 처리로 나눌 수 없다
    conds, excluded = eligible_factors(design, report, FORM, False, STEPS, 3)
    assert [c.condition_id for c in conds] == ["C1"]
    assert ("EC_NUTRIENT_CONC", "TANK_SHARED") in {(x["factor_code"], x["code"]) for x in excluded}
    # 요인 상한: C 바람직도 차이(처리 − 대조군)가 큰 것부터
    conds, excluded = eligible_factors(design, report, FORM, True, STEPS, 1)
    assert [c.condition_id for c in conds] == ["C1"]
    assert ("EC_NUTRIENT_CONC", "OVER_MAX_FACTORS") in {(x["factor_code"], x["code"]) for x in excluded}
    # 설정 간격이 없으면 넣지 않는다. 판정 보류도 넣지 않는다
    steps = {k: v for k, v in STEPS.items() if k != "far_red_ratio"}
    held = _c_report([_result("C1", "POSITIVE"), _result("C2", "POSITIVE", hold="시료 부족"),
                      _result("C3", "UNDETERMINED"), _result("C4", "POSITIVE")])
    conds, excluded = eligible_factors(design, held, FORM, True, steps, 3)
    assert conds == []
    codes = {(x["condition_id"], x["code"]) for x in excluded}
    assert {("C1", "NO_STEP"), ("C2", "C_HELD"), ("C3", "C_UNDETERMINED")} <= codes


def test_room_keys_cover_room_ranges():
    form = PurposeForm.model_validate({**F.FORM, "lab_control_ranges": F.FORM["lab_control_ranges"] + [
        {"variable": "air_temp", "lo": 20, "hi": 28, "unit": "degC", "granularity": "room"},
        {"variable": "photoperiod", "lo": 12, "hi": 18, "unit": "h", "granularity": "room"}]})
    keys = room_keys(form)
    assert {"air_temp_day_c", "air_temp_night_c", "rh_pct", "co2_ppm", "photoperiod_h"} <= keys
    assert "ppfd_umol_m2_s" not in keys


# ------------------------------------------------------------------ 4.2 탐색 공간

def test_build_search_space_ranges_and_coordinates():
    sp = _space(C1, C2, C3)
    by = {d.setpoint_key: d for d in sp.dimensions}
    fr, ec, pp = by["far_red_ratio"], by["ec_ms_cm"], by["ppfd_umol_m2_s"]
    # lo = max(연구실 lo, 근거 lo − 0.1·w), hi = min(연구실 hi, 근거 hi + 0.1·w)
    assert (fr.lo, fr.hi) == (0.0, pytest.approx(40 / 290 + 0.03))
    assert (ec.lo, ec.hi) == (pytest.approx(1.45), 2.5)
    assert (pp.lo, pp.hi) == (225.0, 375.0)
    assert (ec.evidence_lo, ec.evidence_hi) == (1.6, 2.4)
    assert fr.tested_levels == [0.0, 0.12]                    # 처리 수준은 간격 격자로 반올림해 기록
    assert set(sp.fixed_setpoints) == set(VARIABLES) - {"far_red_ratio", "ec_ms_cm", "ppfd_umol_m2_s"}
    assert any("원적색" in t and "PPFD" in t for t in sp.trace)   # 비율·광량 결합 경고
    assert np.allclose(to_z(BASE, sp), 0.0)                    # 대조군 = 원점
    p = {"far_red_ratio": 0.15, "ec_ms_cm": 2.2, "ppfd_umol_m2_s": 300.0}
    z = to_z(p, sp)
    assert z == pytest.approx([0.5, 0.4, 0.2])
    assert from_z(z, sp) == pytest.approx(p)
    with pytest.raises(ValueError, match="정규화할 설정값"):
        to_z({"ec_ms_cm": 2.0}, sp)
    with pytest.raises(ValueError, match="대조군 값"):
        build_search_space([C2.model_copy(update={"control_value": 1.7})], FORM, STEPS, 0.1, BASE)
    assert _space(C1, margin=0.0).dimensions[0].hi == pytest.approx(40 / 290)


# ------------------------------------------------------------------ 11. 처리 등록부

def test_registry_same_setting_same_id_and_modifications_get_new_id():
    reg = []
    kw = dict(steps=STEPS, duration_days=36, protocol_hash=PROTO, d_keys=["far_red_ratio"])
    with pytest.raises(ValueError, match="첫 처리는 대조군"):
        register(reg, BASE, round_no=1, source="C_CONDITION", **kw)
    ctl, reg = register(reg, BASE, round_no=1, source="CONTROL", **kw)
    assert ctl.treatment_id == "TRT001" and ctl.d_values == {"far_red_ratio": 0.0}
    c1, reg = register(reg, {**BASE, "far_red_ratio": FR_TREAT}, round_no=1, source="C_CONDITION",
                       c_condition_id="C1", **kw)
    assert c1.treatment_id == "TRT002" and c1.c_condition_id == "C1"
    assert c1.setpoints["far_red_ratio"] == 0.12                 # 간격 0.01로 반올림
    # 간격 반올림 뒤 같은 설정이면 같은 처리 ID(D 후보가 C 조건과 같으면 C 처리)
    same, reg2 = register(reg, {**BASE, "far_red_ratio": 0.1249}, round_no=2, source="D_CANDIDATE", **kw)
    assert same.treatment_id == "TRT002" and len(reg2) == 2
    # 채택한 에이전트2 수정안은 새 ID
    mod, reg = register(reg, {**BASE, "far_red_ratio": 0.13}, round_no=2, source="D_MODIFIED",
                        modified_by=["MOD-R2-001"], **kw)
    assert mod.treatment_id == "TRT003" and mod.modified_by == ["MOD-R2-001"] and mod.source == "D_MODIFIED"
    assert [r.treatment_id for r in reg] == ["TRT001", "TRT002", "TRT003"]
    # 대조군 재등록은 TRT001, 다른 대조군은 거부
    again, _ = register(reg, BASE, round_no=2, source="CONTROL", **kw)
    assert again.treatment_id == "TRT001"
    with pytest.raises(ValueError, match="TRT001과 다르다"):
        register(reg, {**BASE, "ph": 6.2}, round_no=2, source="CONTROL", **kw)
    # 반올림 뒤 대조군과 같아지는 C 조건은 대조군으로 세지 않는다
    with pytest.raises(ValueError, match="대조군과 같다"):
        register(reg, {**BASE, "far_red_ratio": 0.004}, round_no=1, source="C_CONDITION", c_condition_id="C9", **kw)
    # 재배 일수나 측정 절차서가 다르면 다른 처리
    other, _ = register(reg, {**BASE, "far_red_ratio": 0.12}, round_no=2, source="D_CANDIDATE",
                        **{**kw, "protocol_hash": "sha256:other"})
    assert other.treatment_id == "TRT004"
    assert setting_key(BASE, 36, PROTO) != setting_key(BASE, 40, PROTO)
    with pytest.raises(ValueError, match="설정값 전체"):
        setting_key({"ppfd_umol_m2_s": 250}, 36, PROTO)
    # 시험 수준: 쓸 수 있는 처리만
    sp = _space(C1)
    assert levels_for_trust(reg, {"TRT001", "TRT002"}, sp) == {"far_red_ratio": [0.0, 0.12]}


# ------------------------------------------------------------------ 8. 신뢰 영역·반경 갱신

def test_trust_box_bounds_conservative_mode_and_radius_update():
    sp = _space(C2, C3)
    tested = {"ec_ms_cm": [1.6, 2.3], "ppfd_umol_m2_s": [250.0, 325.0]}
    box = trust_box(sp, tested, 0.1)
    assert box.bounds["ec_ms_cm"] == pytest.approx((1.45, 2.45))          # [1.6 − 0.15, 2.3 + 0.15] ∩ [1.45, 2.5]
    assert box.bounds["ppfd_umol_m2_s"] == pytest.approx((225.0, 350.0))
    cons = trust_box(sp, tested, 0.25, "CONSERVATIVE")
    assert cons.radius == 0.25 and cons.mode == "CONSERVATIVE"
    assert cons.bounds["ec_ms_cm"] == pytest.approx((1.45, 2.3 + 0.125 * 1.5))   # 이번 선택만 ρ × 0.5
    assert any("보수 모드" in h for h in cons.history)
    normal = trust_box(sp, tested, 0.25)
    assert normal.bounds["ec_ms_cm"][1] > cons.bounds["ec_ms_cm"][1]
    fallback = trust_box(sp, {"ec_ms_cm": [2.3]}, 0.1)
    assert fallback.bounds["ppfd_umol_m2_s"] == pytest.approx((225.0, 275.0))   # 시험 수준 없음 → 대조군 수준
    assert any("대조군 수준" in h for h in fallback.history)
    with pytest.raises(ValueError, match="모드"):
        trust_box(sp, tested, 0.1, "WILD")
    spec = TrustRegionSpec()
    assert update_radius(0.25, "BETTER", False, spec)[0] == pytest.approx(0.375)
    assert update_radius(0.3, "BETTER", False, spec)[0] == pytest.approx(0.4)          # 상한
    assert update_radius(0.25, "WORSE", False, spec)[0] == pytest.approx(0.125)
    assert update_radius(0.15, "WORSE", False, spec)[0] == pytest.approx(0.1)          # 하한
    assert update_radius(0.25, "UNDETERMINED", True, spec)[0] == pytest.approx(0.125)  # SURPRISE
    assert update_radius(0.25, "BETTER", True, spec)[0] == pytest.approx(0.125)        # SURPRISE가 앞선다
    assert update_radius(0.25, "UNDETERMINED", False, spec)[0] == 0.25
    assert update_radius(0.25, "HELD", False, spec)[0] == 0.25


# ------------------------------------------------------------------ 8. 격자

def test_grid_is_full_step_grid_inside_trust_box_and_coarsens():
    sp = _space(C1, C2, C3)
    tested = {"far_red_ratio": [0.0, 0.12], "ec_ms_cm": [1.6, 2.3], "ppfd_umol_m2_s": [250.0, 330.0]}
    box = trust_box(sp, tested, 0.25)
    info = {}
    pts = grid(sp, box, 20000, info=info)
    assert info["multiplier"] == 1 and info["points"] == len(pts) == info["fine_points"]
    by = {d.setpoint_key: d for d in sp.dimensions}
    for p in pts:
        for k, v in p.items():
            d, (lo, hi) = by[k], box.bounds[k]
            assert on_step(v, d.step, d.control_value)
            assert d.lo - 1e-9 <= v <= d.hi + 1e-9 and lo - 1e-9 <= v <= hi + 1e-9
    axis = sorted({p["far_red_ratio"] for p in pts})
    assert axis[0] == 0.0 and axis[1] == 0.01 and len(axis) == math.floor(box.bounds["far_red_ratio"][1] / 0.01) + 1
    assert grid(sp, box, 20000) == pts                         # 재현
    small = {}
    coarse = grid(sp, box, 500, info=small)
    assert len(coarse) <= 500 and small["multiplier"] > 1
    for p in coarse:
        assert all(on_step(v, by[k].step * small["multiplier"], min(q[k] for q in coarse)) for k, v in p.items())
        assert all(on_step(v, by[k].step, by[k].control_value) for k, v in p.items())
    assert grid(SearchSpace(dimensions=[], fixed_setpoints=BASE), box, 10) == []


# ------------------------------------------------------------------ 8. 하드 필터

def _blocks(point, sp, box, measured, d_input=None, base=BASE, form=FORM, tank=True, **kw):
    return point_blocks(point, sp, box, measured, d_input or _d_input(), base, form, tank_per_shelf=tank, **kw)


MEASURED = [BASE, {**BASE, "ec_ms_cm": 2.3}, {**BASE, "ppfd_umol_m2_s": 325.0}]


def test_point_blocks_each_filter():
    sp = _space(C2, C3)
    box = trust_box(sp, {"ec_ms_cm": [1.6, 2.3], "ppfd_umol_m2_s": [250.0, 325.0]}, 0.1)
    wide = _wide_box(sp)
    ok = {"ec_ms_cm": 2.0, "ppfd_umol_m2_s": 300.0}
    assert _blocks(ok, sp, box, MEASURED) == []
    # RANGE: 허용 범위 밖(EC 하한 1.45)
    assert _blocks({"ec_ms_cm": 1.3, "ppfd_umol_m2_s": 250.0}, sp, None, [{**BASE, "ec_ms_cm": 1.4}]) == ["RANGE"]
    # TRUST: 신뢰 영역(PPFD ≤ 350) 밖, 허용 범위(≤ 375) 안
    assert _blocks({"ec_ms_cm": 2.3, "ppfd_umol_m2_s": 360.0}, sp, box, MEASURED) == ["TRUST"]
    # EXTRAP: 측정 설정(대조군뿐)까지 정규화 거리 > 0.5
    far = {"ec_ms_cm": 2.4, "ppfd_umol_m2_s": 340.0}
    assert _blocks(far, sp, wide, [BASE]) == ["EXTRAP"]
    assert extrapolation(far, sp, [BASE], BASE) == pytest.approx(math.hypot(0.8 / 1.5, 0.36))
    # SAFETY: SE-TIPBURN(EC ≥ 2.4 그리고 PPFD ≥ 350, 예시)
    tip = {"ec_ms_cm": 2.4, "ppfd_umol_m2_s": 350.0}
    assert _blocks(tip, sp, wide, MEASURED) == ["SAFETY"]
    assert _blocks(tip, sp, wide, MEASURED, d_input=_d_input(safety_rules=[])) == []   # 규칙은 데이터다
    # DUPLICATE: 측정 설정과 정규화 거리 < 0.05
    assert _blocks({"ec_ms_cm": 2.3, "ppfd_umol_m2_s": 260.0}, sp, box, MEASURED) == ["DUPLICATE"]
    assert _blocks({"ec_ms_cm": 2.3, "ppfd_umol_m2_s": 270.0}, sp, box, MEASURED) == []
    # GRANULARITY: 간격 격자 밖(반올림해 주지 않는다), 방 단위 키, 탱크 공유 때 탱크 키
    assert _blocks({"ec_ms_cm": 2.05, "ppfd_umol_m2_s": 300.0}, sp, box, MEASURED) == ["GRANULARITY"]
    assert _blocks({**ok, "co2_ppm": 900.0}, sp, box, MEASURED) == ["RANGE", "GRANULARITY"]
    assert _blocks({**ok, "co2_ppm": BASE["co2_ppm"]}, sp, box, MEASURED) == []        # 바꾸지 않으면 통과
    assert _blocks(ok, sp, box, MEASURED, tank=False) == ["GRANULARITY"]
    assert _blocks({"ec_ms_cm": 1.6, "ppfd_umol_m2_s": 300.0}, sp, box, MEASURED, tank=False) == []
    # SETPOINTS: 0차수에 덮은 전체 설정값 검사(야간 ≤ 주간 기온)
    hot_night = {**BASE, "air_temp_night_c": 25.0}
    assert _blocks(ok, sp, box, MEASURED, base=hot_night) == ["SETPOINTS"]
    assert _blocks({**ok, "air_temp_night_c": 26.0}, sp, box, MEASURED) == ["RANGE", "GRANULARITY", "SETPOINTS"]
    # 여러 필터가 겹치면 표 순서대로, skip과 사유 문장
    details = []
    got = _blocks({"ec_ms_cm": 2.45, "ppfd_umol_m2_s": 370.0}, sp, box, [BASE], details=details)
    assert got == ["TRUST", "EXTRAP", "SAFETY", "GRANULARITY"]
    assert {d.split(":")[0] for d in details} == set(got)
    assert _blocks({"ec_ms_cm": 2.3, "ppfd_umol_m2_s": 250.0}, sp, box, MEASURED, skip=["DUPLICATE"]) == []
    with pytest.raises(ValueError, match="알 수 없는 필터"):
        _blocks(ok, sp, box, MEASURED, skip=["NOPE"])
    assert set(FILTERS) == {"RANGE", "TRUST", "EXTRAP", "SAFETY", "DUPLICATE", "GRANULARITY", "SETPOINTS"}


def test_setpoint_check_matches_stage_b_rules():
    form = PurposeForm.model_validate({**F.FORM, "lab_control_ranges": F.FORM["lab_control_ranges"] + [
        {"variable": "air_temp", "lo": 20, "hi": 28, "unit": "degC", "granularity": "room"}]})
    assert setpoint_problems(BASE, form) == []
    for bad in ({"air_temp_night_c": 19.0}, {"ppfd_umol_m2_s": 600.0}, {"air_temp_night_c": 25.0},
                {"far_red_ratio": 1.5}, {"photoperiod_h": 25.0}):
        full = {**BASE, **bad}
        assert setpoint_problems(full, form), bad
        try:
            Setpoints.model_validate(full)
        except ValueError:
            continue          # 기본 범위 위반은 B 계획 이전에 막힌다
        with pytest.raises(DesignError):
            check_ranges(type("I", (), {"setpoints": Setpoints.model_validate(full)})(), form)


def test_candidates_always_inside_range_trust_and_step_grid():
    sp = _space(C1, C2, C3)
    d_input = _d_input()
    measured = MEASURED + [{**BASE, "far_red_ratio": 0.12}]
    box = trust_box(sp, {"far_red_ratio": [0.0, 0.12], "ec_ms_cm": [1.6, 2.3], "ppfd_umol_m2_s": [250.0, 325.0]},
                    0.25, "CONSERVATIVE")
    by = {d.setpoint_key: d for d in sp.dimensions}

    def inside(p):
        for k, v in p.items():
            d, (lo, hi) = by[k], box.bounds[k]
            assert d.lo - 1e-9 <= v <= d.hi + 1e-9 and lo - 1e-9 <= v <= hi + 1e-9
            assert on_step(v, d.step, d.control_value)
        e = extrapolation(p, sp, measured, BASE)
        assert d_input.min_new_distance <= e + 1e-9 and e <= d_input.extrapolation_max + 1e-9
        assert not (p["ec_ms_cm"] >= 2.4 and p["ppfd_umol_m2_s"] >= 350)

    pts = grid(sp, box, 20000)
    kept = [p for p in pts if not _blocks(p, sp, box, measured)]
    assert 0 < len(kept) < len(pts)
    for p in kept:
        inside(p)
    # 격자 밖 임의의 점도 통과하면 같은 성질을 가진다(에이전트2 수정안 검사가 같은 함수를 쓴다)
    rng = np.random.default_rng(7)
    passed = 0
    for _ in range(3000):
        p = {}
        for d in sp.dimensions:
            v = rng.uniform(d.lab_lo, d.lab_hi)
            p[d.setpoint_key] = snap(v, d.step, d.control_value) if rng.random() < 0.8 else float(v)
        if not _blocks(p, sp, box, measured):
            passed += 1
            inside(p)
    assert passed > 0


def test_space_helpers():
    sp = _space(C2, C3)
    assert on_step(2.3, 0.1, 1.6) and not on_step(2.35, 0.1, 1.6)
    assert snap(2.34, 0.1, 1.6) == 2.3 and snap(0.004, 0.01, 0.0) == 0.0
    assert full_setpoints({"ec_ms_cm": 2.0}, BASE)["ec_ms_cm"] == 2.0
    inc = {"ec_ms_cm": 2.3, "ppfd_umol_m2_s": 250.0}
    assert changed_factors({"ec_ms_cm": 2.3, "ppfd_umol_m2_s": 300.0}, inc, sp) == 1
    assert changed_factors({"ec_ms_cm": 2.0, "ppfd_umol_m2_s": 300.0}, inc, sp) == 2
    assert near_boundary({"ec_ms_cm": 2.5, "ppfd_umol_m2_s": 300.0}, sp) == ["ec_ms_cm"]
    assert extrapolation(inc, sp, [], BASE) == pytest.approx(0.7 / 1.5)      # 측정 없음 → 대조군까지


# ------------------------------------------------------------------ 3. 배치

ARMS = ["R2-CTL", "R2-INC", "R2-CAN"]


def _balanced(rows, arms):
    on1 = [a for a, _ in rows]
    on2 = [b for _, b in rows]
    pairs = [frozenset(r) for r in rows]
    return (sorted(on1) == sorted(arms) and sorted(on2) == sorted(arms)
            and sorted(map(sorted, pairs)) == sorted(map(sorted, map(frozenset, itertools.combinations(arms, 2)))))


def test_youden_balance_over_1000_seeds():
    c_max = 4                                             # 예시 양식 C: 조건 2개 × 2작기
    layouts = set()
    for seed in range(1000):
        runs, rand = youden_runs(ARMS, ["S1", "S2"], c_max + 1, 2, seed)
        rows = [(r.shelf_arms["S1"], r.shelf_arms["S2"]) for r in runs]
        assert _balanced(rows, ARMS), seed                   # 처리마다 선반별 1회, 쌍마다 작기 1회
        assert [r.run_no for r in runs] == [5, 6, 7] and runs[0].run_dir == "d/run5/"
        assert all(r.round_no == 2 for r in runs)
        assert rand["seed"] == seed + 2000 == layout_seed(seed, 2)
        layouts.add(tuple(rows))
    assert len(layouts) == 12                                 # 72가지 조합 → 서로 다른 배치 12가지
    a, b = youden_runs(ARMS, ["S1", "S2"], 5, 2, 42), youden_runs(ARMS, ["S1", "S2"], 5, 2, 42)
    assert a == b                                             # 같은 시드 = 같은 배치
    assert youden_runs(ARMS, ["S1", "S2"], 5, 3, 42)[1]["seed"] == 3042
    # 현 최적이 대조군이면 {CTL, CAN, CAN2}
    arms2 = ["R2-CTL", "R2-CAN", "R2-CAN2"]
    runs, _ = youden_runs(arms2, ["S1", "S2"], 3, 2, 9)
    assert _balanced([(r.shelf_arms["S1"], r.shelf_arms["S2"]) for r in runs], arms2)
    with pytest.raises(ValueError):
        youden_runs(ARMS[:2], ["S1", "S2"], 5, 2, 1)
    with pytest.raises(ValueError):
        youden_runs(ARMS, ["S1"], 5, 2, 1)


def test_all_72_randomizations_are_balanced():
    seen = {}
    for perm in itertools.permutations(range(3)):
        for order in itertools.permutations(range(3)):
            for flip in (False, True):
                rows = youden_layout(ARMS, perm, order, flip)
                assert _balanced(rows, ARMS)
                seen[tuple(rows)] = seen.get(tuple(rows), 0) + 1
    assert len(seen) == 12 and set(seen.values()) == {6}       # 배치마다 6가지 조합 → 같은 확률


def test_confirm_runs_crossover():
    firsts = set()
    for seed in range(1000):
        runs, rand = confirm_runs(["R3-INC", "R3-CTL"], ["S1", "S2"], 8, 3, seed)
        assert [r.run_no for r in runs] == [8, 9] and all(r.round_no == 3 for r in runs)
        assert runs[0].shelf_arms["S1"] == runs[1].shelf_arms["S2"]
        assert runs[0].shelf_arms["S2"] == runs[1].shelf_arms["S1"]
        assert set(runs[0].shelf_arms.values()) == {"R3-INC", "R3-CTL"}
        assert rand["seed"] == seed + 3000
        firsts.add(runs[0].shelf_arms["S1"])
    assert firsts == {"R3-INC", "R3-CTL"}
    assert confirm_runs(["A", "B"], ["S1", "S2"], 8, 3, 5) == confirm_runs(["A", "B"], ["S1", "S2"], 8, 3, 5)


def test_sample_plan_and_plan_hash():
    runs, rand = youden_runs(ARMS, ["S1", "S2"], 3, 2, 11)
    plan = sample_plan(runs, 6)
    assert plan["total_gcms"] == 36 and plan["is_example"]
    assert {a: v["units"] for a, v in plan["per_arm"].items()} == {a: 2 for a in ARMS}
    assert {a: v["gcms_planned"] for a, v in plan["per_arm"].items()} == {a: 12 for a in ARMS}
    counts = planned_counts(plan)
    assert len(counts) == 6 and set(counts.values()) == {6} and (3, "S1") in counts
    cruns, _ = confirm_runs(["R3-INC", "R3-CTL"], ["S1", "S2"], 6, 3, 11)
    assert sample_plan(cruns, 6)["total_gcms"] == 24
    obj = {"runs": [r.model_dump() for r in runs], "randomization": rand, "sample_plan": plan}
    assert plan_hash(obj) == plan_hash(json.loads(json.dumps(obj)))
    assert plan_hash(obj) != plan_hash({**obj, "sample_plan": sample_plan(runs, 5)})


# ------------------------------------------------------------------ 12. 예측 원장

T0 = "2026-12-12T00:00:00+00:00"
T1 = "2026-12-13T00:00:00+00:00"
START = "2026-12-20T00:00:00+00:00"
Z80 = 1.2815515655446004


def _pred(tid="TRT003", metric="FRESH_WEIGHT", mean=0.1, sd=0.05, design="DSN-R2-001", arm="R2-CAN"):
    return LedgerPrediction(prediction_id=f"PRD-R2-{tid}-{metric}", round_no=2, treatment_id=tid, arm_id=arm,
                            metric=metric, scale="LINEAR" if metric == "DESIRABILITY" else "LOG", mean=mean, sd=sd,
                            lo80=mean - Z80 * sd, hi80=mean + Z80 * sd, observe_by="2027-08-01",
                            model_version="sha256:model", target_review_id="REV-TARGET-3", design_id=design,
                            plan_hash="sha256:plan")


def _batch():
    return [_pred(t, m) for t in ("TRT002", "TRT003") for m in ("FRESH_WEIGHT", "INTENSITY", "DESIRABILITY")]


def test_ledger_chain_idempotent_and_tamper_detection(tmp_path):
    led = Ledger(tmp_path / "d" / "ledger.jsonl")
    assert led.verify() == {"ok": True, "n": 0, "head": GENESIS, "problems": []} and led.head() == GENESIS
    batch = _batch()
    head = led.append(batch, T0)
    v = led.verify()
    assert v["ok"] and v["n"] == 6 and v["head"] == head == led.head()
    es = led.entries()
    assert es[0]["prev_hash"] == GENESIS and all(es[i]["prev_hash"] == es[i - 1]["entry_hash"] for i in range(1, 6))
    assert [e["seq"] for e in es] == list(range(1, 7)) and all(e["registered_at"] == T0 for e in es)
    # 멱등: 같은 묶음을 다시 넣어도 줄이 늘지 않는다
    before = led.path.read_bytes()
    assert led.append(batch, T1) == head and led.path.read_bytes() == before
    # 같은 ID·다른 내용은 덮어쓰지 않는다
    with pytest.raises(ValueError, match="다른 내용"):
        led.append([_pred("TRT002", "FRESH_WEIGHT", mean=0.3)], T1)
    # 새 예측 추가는 사슬을 잇는다
    head2 = led.append(batch + [_pred("TRT004", "FRESH_WEIGHT", design="DSN-R3-001")], T1)
    assert head2 != head and led.verify()["ok"] and led.verify()["n"] == 7
    assert [p.prediction_id for p in led.for_design("DSN-R3-001")] == ["PRD-R2-TRT004-FRESH_WEIGHT"]
    assert len(led.for_design("DSN-R2-001")) == 6
    lines = led.path.read_text(encoding="utf-8").splitlines()
    # 한 줄의 예측 값을 고치면 entry_hash가 맞지 않는다
    e = json.loads(lines[2])
    e["prediction"]["mean"] = 9.0
    led.path.write_text("\n".join(lines[:2] + [json.dumps(e)] + lines[3:]) + "\n", encoding="utf-8")
    v = led.verify()
    assert not v["ok"] and any("entry_hash" in p for p in v["problems"])
    with pytest.raises(ValueError, match="사슬이 깨져"):
        led.append([_pred("TRT005")], T1)
    # 줄을 지우면 순번과 prev_hash가 끊긴다
    led.path.write_text("\n".join(lines[:2] + lines[3:]) + "\n", encoding="utf-8")
    v = led.verify()
    assert not v["ok"] and any("prev_hash" in p for p in v["problems"])
    # 순서를 바꿔도 잡는다
    led.path.write_text("\n".join([lines[1], lines[0]] + lines[2:]) + "\n", encoding="utf-8")
    assert not led.verify()["ok"]
    led.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert led.verify()["ok"]


def test_ledger_gate_and_registration_after_run_start(tmp_path):
    led = Ledger(tmp_path / "ledger.jsonl")
    batch = _batch()
    required = {(p.treatment_id, p.metric) for p in batch}
    # 처리 × 지표가 빠지면 작기 시작 거부
    led.append(batch[:-1], T0)
    g = led.check_gate("DSN-R2-001", required, predictions_hash(batch), START)
    assert not g["ok"] and any(p.startswith("MISSING") for p in g["problems"])
    assert any(p.startswith("HASH") for p in g["problems"])
    # 작기 시작 뒤에는 등록할 수 없다
    with pytest.raises(ValueError, match="작기 시작"):
        led.append(batch, "2026-12-21T00:00:00+00:00", started_at=START)
    led.append(batch, T1, started_at=START)
    g = led.check_gate("DSN-R2-001", required, predictions_hash(batch), START)
    assert g["ok"] and g["n_predictions"] == 6
    assert predictions_hash(batch) == predictions_hash(list(reversed(batch)))   # 순서와 무관
    # 해시가 DESIGN 산출물과 다르면 거부, 시작 시각이 등록보다 이르면 LATE
    assert not led.check_gate("DSN-R2-001", required, "sha256:other", START)["ok"]
    late = led.check_gate("DSN-R2-001", required, predictions_hash(batch), "2026-12-12T12:00:00+00:00")
    assert not late["ok"] and any(p.startswith("LATE") for p in late["problems"])
    # 원장이 변조되면 게이트도 거부(해석 게이트도 같은 검사, LEDGER_TAMPERED)
    lines = led.path.read_text(encoding="utf-8").splitlines()
    e = json.loads(lines[0])
    e["registered_at"] = "2026-12-01T00:00:00+00:00"
    led.path.write_text("\n".join([json.dumps(e)] + lines[1:]) + "\n", encoding="utf-8")
    g = led.check_gate("DSN-R2-001", required, predictions_hash(batch), START)
    assert not g["ok"] and g["problems"][0].startswith("CHAIN")


def test_ledger_scoring_grades_and_calibration():
    p = _pred(mean=0.1, sd=0.05)
    hit = score(p, 0.12, 0.0)
    assert hit["grade"] == "HIT" and hit["in80"] and hit["z"] == pytest.approx(0.4)
    assert hit["interval_score"] == pytest.approx(2 * Z80 * 0.05)
    miss = score(p, 0.2, 0.02)
    z = 0.1 / 0.05          # 등록 sd에 관측 잡음이 이미 들어 있어 se_obs를 다시 더하지 않는다(검토 stats-D-STAT-03)
    assert miss["grade"] == "MISS" and not miss["in80"] and miss["z"] == pytest.approx(z, abs=1e-6)
    assert miss["interval_score"] == pytest.approx(2 * Z80 * 0.05 + (2 / 0.2) * (0.2 - p.hi80))
    sur = score(p, -0.1, 0.01)
    assert sur["grade"] == "SURPRISE" and sur["z"] < -2.5
    held = score(p, None, None)
    assert held["grade"] == "UNOBSERVABLE" and held["z"] is None
    assert score(p, 0.1, 0.0, current_target_review_id="REV-TARGET-4")["comparison_break"]
    assert not score(p, 0.1, 0.0, current_target_review_id="REV-TARGET-3")["comparison_break"]
    # 보정 통계: 10개 미만은 표시만
    few = [hit] * 5 + [held]
    c = calibration(few)
    assert c["status"] == "INSUFFICIENT" and c["n"] == 5 and c["n_unobservable"] == 1 and c["coverage80"] == 1.0
    over = calibration([miss] * 8 + [sur] * 4 + [hit] * 2)
    assert over["status"] == "OVERCONFIDENT" and over["n_surprise"] == 4 and over["wilson95"][1] < 0.8
    ok = calibration([hit] * 8 + [miss] * 2)
    assert ok["status"] == "CALIBRATED" and ok["coverage80"] == pytest.approx(0.8)
    assert calibration([hit] * 40)["status"] == "UNDERCONFIDENT"
    assert calibration([])["status"] == "INSUFFICIENT"


def test_search_dimension_contract_used_by_space():
    sp = _space(C1)
    d = sp.dimensions[0]
    assert isinstance(d, SearchDimension) and d.origin == "C_POSITIVE" and d.added_in_round == 2
    assert d.width == pytest.approx(0.3) and d.source_condition_ids == ["C1"] and d.unit == "ratio"
