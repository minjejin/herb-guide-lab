"""E 단계 종합 판정(stage_e.verdict) 단위 시험: 조건 진리표, [임시 결정 E3-a] 두 값, 낮추기만."""
from __future__ import annotations

import itertools

import pytest

from herb_ai.domain.round_e import EGateResult, EProvisional, SensoryResult
from herb_ai.stage_e import verdict as vd

REF_HASH = "sha256:ref"


def gate(acc="MEETS", hold=None, ref_ok=True, ref_hash=REF_HASH, cumulative=None):
    return EGateResult(run_no=4, round_no=3, cfm={"acceptance": acc, "hold_reason": None}, e_control=None,
                       reference=None, reference_hold=hold, reference_hash=ref_hash, reference_ok=ref_ok,
                       cumulative=cumulative)


def sens(role="GATE", status="PASS"):
    return SensoryResult(role=role, status=status)


def decide(g=None, s=None, chain=True, sp=True, d=2, req=2, prov=None):
    return vd.decide(g or gate(), s or sens(), frozen_reference_hash=REF_HASH, chain_ok=chain, chain_problems=[],
                     setpoint_hash_ok=sp, d_meets_count=d, rounds_meeting_required=req,
                     provisional=prov or EProvisional())


def test_all_conditions_true_confirms():
    v = decide()
    assert v.outcome == "E_CONFIRMED" and all(v.conditions.values()) and not v.reasons


@pytest.mark.parametrize("e_meets,ref_ok,sens_ok,chain,sp", list(itertools.product([True, False], repeat=5)))
def test_truth_table(e_meets, ref_ok, sens_ok, chain, sp):
    v = decide(gate("MEETS" if e_meets else "BORDERLINE", ref_ok=ref_ok), sens(status="PASS" if sens_ok else "NOT_PASS"),
               chain=chain, sp=sp)
    want = e_meets and ref_ok and sens_ok and chain and sp
    assert (v.outcome == "E_CONFIRMED") is want
    assert v.conditions == {"E_RUN_MEETS": e_meets, "REFERENCE_OK": ref_ok, "SENSORY_GATE": sens_ok,
                            "CHAIN_VALID": chain, "SETPOINT_HASH": sp, "MEETS_COUNT": True}   # D 2 + E 0 ≥ 2
    assert bool(v.reasons) is (not want)


def test_reference_hold_or_other_hash_blocks():
    assert decide(gate(hold="HOLD_REFERENCE: x")).outcome == "REPORT_ONLY"
    assert decide(gate(ref_hash="sha256:other")).outcome == "REPORT_ONLY"


def test_sensory_info_role_does_not_gate_but_missing_gate_does():
    assert decide(s=sens("INFO", "MISSING")).outcome == "E_CONFIRMED"
    v = decide(s=sens("GATE", "MISSING"))
    assert v.outcome == "REPORT_ONLY" and not v.conditions["SENSORY_GATE"]


def test_meets_count_rule_e3a():
    assert decide(d=1, req=2).outcome == "E_CONFIRMED"                          # D 1 + E 1
    assert decide(d=0, req=2).outcome == "REPORT_ONLY"
    off = EProvisional(count_d_runs_toward_required=False)
    assert decide(d=5, req=2, prov=off).outcome == "REPORT_ONLY"                 # E 작기 하나만 센다
    assert decide(d=0, req=1, prov=off).outcome == "E_CONFIRMED"
    assert vd.meets_count(True, 3, EProvisional()) == 4


def test_final_rules():
    with pytest.raises(vd.VerdictError):
        decide(prov=EProvisional(final_rule="CUMULATIVE"))
    both = EProvisional(final_rule="E_RUN_AND_CUMULATIVE")
    assert decide(gate(cumulative={"acceptance": "MEETS"}), prov=both).outcome == "E_CONFIRMED"
    v = decide(gate(cumulative={"acceptance": "BORDERLINE"}), prov=both)
    assert v.outcome == "REPORT_ONLY" and v.conditions["CUMULATIVE_MEETS"] is False


def test_downgrade_only():
    ok, no = decide(), decide(sp=False)
    assert vd.allowed_options(ok) == ["RELEASE", "REPORT_ONLY"] and vd.allowed_options(no) == ["REPORT_ONLY"]
    assert vd.downgrade_only(ok, "RELEASE") == "RELEASE"
    assert vd.downgrade_only(ok, "REPORT_ONLY") == "REPORT_ONLY"
    assert vd.downgrade_only(no, "REPORT_ONLY") == "REPORT_ONLY"
    with pytest.raises(vd.VerdictError, match="낮추기만"):
        vd.downgrade_only(no, "RELEASE")
    with pytest.raises(vd.VerdictError):
        vd.downgrade_only(ok, None)
