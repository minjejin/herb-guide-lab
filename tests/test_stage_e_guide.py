"""생장 가이드 조립(stage_e.guide)과 슬롯 값 표(stage_e.slot_table) 단위 시험. 값은 모두 가정값이다."""
from __future__ import annotations

import pytest

from herb_ai.core.hashing import content_hash
from herb_ai.domain.round0 import MonitorBand
from herb_ai.domain.round_e import EProvisional, SensoryResult
from herb_ai.stage_e import guide as gd
from herb_ai.stage_e import verdict as vd
from herb_ai.stage_e.slot_table import allowed_evidence, slot_values
from tests.fixtures.stage_e import FINALIST, FORM, judge

SETPOINTS = {"ppfd_umol_m2_s": 320.0, "photoperiod_h": 16.0, "far_red_ratio": 0.12, "air_temp_day_c": 24.0,
             "air_temp_night_c": 20.0, "rh_pct": 65.0, "co2_ppm": 800.0, "ec_ms_cm": 1.6, "ph": 6.0}
CONTROL = {**SETPOINTS, "ppfd_umol_m2_s": 250.0, "far_red_ratio": 0.0}
HANDOFF = {"finalist_id": FINALIST, "control_setpoints": CONTROL, "model_version": "MA-TEST",
           "validity_inputs": {"tested_levels_range": {"ppfd_umol_m2_s": [250.0, 320.0], "far_red_ratio": [0.0, 0.12]},
                               "fixed_conditions": {"co2_ppm": 800.0}, "cultivar": "CULTIVAR-A"}}
BANDS = [MonitorBand(variable="air_temp_day_c", abs_tol=2.0, persist_days=2),
         MonitorBand(variable="ec_ms_cm", rel_tol=0.1)]
SENS = SensoryResult(role="INFO", status="INFO_ONLY", evidence_ids=["MEAS:SENS:5:P01"])


def verdict(sp=True):
    return vd.decide(judge(), SENS, frozen_reference_hash=judge().reference_hash, chain_ok=True, chain_problems=[],
                     setpoint_hash_ok=sp, d_meets_count=2, rounds_meeting_required=2, provisional=EProvisional())


def build(origins=("VIRTUAL_FARM",), reasons=("예시값",), v=None, prov=None):
    return gd.build_guide(project_id="PRJ", form=FORM, handoff=HANDOFF, verdict=v or verdict(), gate=judge(),
                          sensory=SENS, provisional=prov or EProvisional(), cultivation_method="수경(시험)",
                          bands=BANDS, setpoints=SETPOINTS, design_id="DSN-R3-001", design_review_id="APR-000010",
                          data_lock_ids=["APR-000011"], origins=origins, example_reasons=reasons, duration_days=36,
                          gcms_samples=6, acceptance_ci=0.95, band_source="MonitorBand:PLAN-R3-RUN5")


def test_guide_is_deterministic():
    a, b = build(), build()
    assert content_hash(a) == content_hash(b) and a.guide_id == b.guide_id and a.guide_id.startswith("GG-")
    assert gd.render_guide_markdown(a) == gd.render_guide_markdown(b)


def test_delivery_status_rule():
    assert build().delivery_status == "TEST_ONLY"
    assert build(origins=("CSV",), reasons=("예시값",)).delivery_status == "TEST_ONLY"
    assert build(origins=("CSV", "VIRTUAL_FARM"), reasons=()).delivery_status == "TEST_ONLY"
    assert build(origins=("CSV",), reasons=()).delivery_status == "DELIVERABLE"
    assert gd.delivery_status([], [], EProvisional()) == "TEST_ONLY"


def test_report_only_verdict_has_no_guide():
    v = verdict(sp=False)
    with pytest.raises(gd.GuideError):
        build(v=v)
    ro = gd.build_report_only(source="E_NOT_CONFIRMED", verdict=v, handoff=HANDOFF, gate=None, sensory=None, note="시험")
    assert ro.finalist_id == FINALIST and not ro.conditions["SETPOINT_HASH"]


def test_guide_content():
    g = build()
    var = g.variants[0]
    assert var.stage_recipe[0].stage == gd.WHOLE_CYCLE and var.supporting_treatment_ids == [FINALIST]
    assert set(var.observed) == set(gd.METRICS) and var.observed["fresh_weight_g_per_plant"].point.kind == "derived"
    assert var.expected["fresh_weight_g_per_plant"].point.kind == "estimated"
    assert {e.variable for e in var.equipment_requirements} == {"ppfd_umol_m2_s", "far_red_ratio"}
    assert g.validity.facility_class == "LAB" and g.validity.cultivation_method == "수경(시험)"
    assert g.validity.explored_ranges["ppfd_umol_m2_s"] == (250.0, 320.0)
    rules = {r.rule_id for r in g.deviation_playbook}
    assert {"FR-air_temp_day_c", "FR-ec_ms_cm", "FR-CHECK-ph"} <= rules
    assert var.sensory_confirmed is False and "관능평가는 정보로만 기록했다(관문이 아니다)" in g.limitations
    md = gd.render_guide_markdown(g)
    assert md.startswith("> 농장 제공 불가(완성본 아님, TEST_ONLY)")
    text = md + repr(g.model_dump())
    for word in ("무작위", "교대", "선반 보정", "작기 보정", "CONTROL_DRIFT", "VARIANCE_"):
        assert word not in text, word


def test_slot_values_are_strings_from_python_only():
    g = build()
    vals = slot_values(verdict=verdict(), gate=judge(), sensory=SENS, form=FORM, handoff=HANDOFF, guide=g, mode="GUIDE",
                       lock_ids=["APR-000011"], design_id="DSN-R3-001")
    assert all(isinstance(v, str) for v in vals.values())
    assert vals["v:outcome"] == "E_CONFIRMED" and vals["v:guide_id"] == g.guide_id
    assert float(vals["q:setpoint_ppfd_umol_m2_s"]) == 320.0
    assert "MEAS:LOCK:APR-000011" in allowed_evidence(vals)
    assert all(k.split(":", 1)[0] in ("q", "v", "c") for k in vals)
