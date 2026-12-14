"""E 단계 계측 판정(stage_e.judge) 단위 시험. 합성 트레이(가정값)만 쓴다."""
from __future__ import annotations

import pytest

from herb_ai.domain.round_e import EProvisional
from herb_ai.stage_d import combo as cb
from herb_ai.stage_e import judge as jd
from tests.fixtures.stage_e import D_INPUT, E_RUN, FINALIST, FORM, REF_KEYS, composition, judge, tray, trays


def test_one_run_one_tray_meets_without_unit_holds():
    """작기 1회·확정 조합 트레이 1개로도 판정한다(HOLD_UNITS·HOLD_ONE_SHELF 없음, 사용자 가정 B6)."""
    g = judge()
    assert g.cfm["acceptance"] == "MEETS" and g.cfm["hold_reason"] is None
    assert g.reference_hold is None and g.reference_ok
    assert g.cfm["role"] == "CONFIRM_TARGET" and g.cfm["treatment_id"] == FINALIST
    text = repr(g.model_dump())
    for word in ("HOLD_UNITS", "HOLD_ONE_SHELF", "CONTROL_DRIFT", "VARIANCE_"):
        assert word not in text


def test_judge_e_is_combo_judge_run():
    """E 판정은 combo.judge_run을 그대로 부른 결과와 같다."""
    ts = trays()
    g = judge(ts)
    gf = jd.group_of_e(e_run_no=E_RUN, cfm_shelves=["S1"], ctl_shelves=["S2"], ref_keys=REF_KEYS, include_e_ctl=False)
    per = cb.judge_run(ts, E_RUN, FORM, D_INPUT, group_of=gf, roles={jd.E_CFM: "CONFIRM_TARGET", jd.E_CTL: "CONTROL"},
                       treatment_of={jd.E_CFM: FINALIST, jd.E_CTL: "TRT001"})
    assert per["results"][jd.E_CFM].model_dump(mode="json") == g.cfm
    assert per["results"][jd.E_CTL].model_dump(mode="json") == g.e_control


def test_group_mapping_uses_frozen_reference_only():
    gf = jd.group_of_e(e_run_no=E_RUN, cfm_shelves=["S1"], ctl_shelves=["S2"], ref_keys=REF_KEYS, include_e_ctl=False)
    assert gf(tray(E_RUN, "S1", FINALIST)) == jd.E_CFM
    assert gf(tray(E_RUN, "S2", "TRT001")) == jd.E_CTL
    assert gf(tray(0, "S1", "TRT001")) == cb.REFERENCE
    assert gf(tray(2, "S1", "TRT001")) is None            # 동결 구성에 없는 대조 트레이는 쓰지 않는다
    assert gf(tray(1, "S1", FINALIST)) is None            # 앞 작기의 확정 조합은 작기별 판정에 쓰지 않는다


def test_reference_hold_makes_the_confirm_target_held():
    g = judge(trays(ref_gcms=1))
    assert g.reference_hold and g.reference_hold.startswith("HOLD_REFERENCE")
    assert g.cfm["acceptance"] == "HELD"


def test_reference_hash_mismatch_is_reported():
    ts = trays()
    comp = composition(ts)
    comp = {**comp, "entries": comp["entries"][:-1]}                       # 동결 구성과 다른 구성
    g = judge(ts, comp)
    assert not g.reference_ok
    assert any("해시" in x or "가운데" in x for x in g.method_trace)


def test_fails_when_fresh_weight_is_low():
    assert judge(trays(cfm_fw=30.0)).cfm["acceptance"] == "FAILS"


def test_e_control_can_join_the_reference():
    """[임시 결정 E1-a]를 켜면 E 대조 트레이는 기준 집단이 되고 따로 보고하지 않는다."""
    g = judge(provisional=EProvisional(reference_includes_e_control=True))
    assert g.e_control is None and g.e_control_vs_reference == {}
    g0 = judge()
    assert g0.e_control is not None and set(g0.e_control_vs_reference)


def test_cumulative_is_computed_only_for_the_cumulative_rule():
    assert judge().cumulative is None
    g = judge(provisional=EProvisional(final_rule="E_RUN_AND_CUMULATIVE"))
    assert g.cumulative["acceptance"] == "MEETS" and (1, "S1") in g.cumulative["trays"]


def test_expected_intervals_are_wider_than_observed_and_contain_the_point():
    g = judge()
    for name, key in (("fresh_weight_g_per_plant", "fresh_weight"), ("intensity_ratio_vs_reference", "intensity_ratio")):
        e = g.expected[name]
        assert e["lo"] <= e["point"] <= e["hi"] and e["level"] == jd.EXPECTED_LEVEL
        assert e["point"] == pytest.approx(g.cfm[key]["mean"])
    assert g.expected["aroma_distance"]["lo"] <= g.expected["aroma_distance"]["point"]


def test_no_confirm_tray_is_an_error():
    ts = [t for t in trays() if not (t.run_no == E_RUN and t.shelf_id == "S1")]
    with pytest.raises(jd.JudgeError):
        judge(ts)
