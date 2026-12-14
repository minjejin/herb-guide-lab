"""E 단계 관능평가(stage_e.sensory) 단위 시험. 점수는 모두 가정값이다."""
from __future__ import annotations

import pytest

from herb_ai.domain.round_e import EProvisional, SensoryKey, SensoryProtocol
from herb_ai.stage_e import sensory as sn

KEY = SensoryKey(codes={"AB12": "R3-CFM", "CD34": "R3-CTL"})
PROTO = SensoryProtocol()


def rows(diffs_q, diffs_o=None, base_q=6.0, base_o=2.0):
    diffs_o = diffs_o or [0.0] * len(diffs_q)
    text = "panelist_id,sample_code,quality_score,offflavor_score,session_date\n"
    for i, (dq, do) in enumerate(zip(diffs_q, diffs_o), start=1):
        text += f"P{i:02d},AB12,{base_q + dq},{base_o + do},2026-12-14\n"
        text += f"P{i:02d},CD34,{base_q},{base_o},2026-12-14\n"
    return sn.parse_csv(text)


def analyze(r, gate=True, prov=None):
    return sn.analyze(r, KEY, cfm_arm="R3-CFM", ctl_arm="R3-CTL", protocol=PROTO, provisional=prov or EProvisional(),
                      gate=gate, run_no=4)


def test_new_key_codes_are_unique_and_well_formed():
    k = sn.new_key(["A", "B", "C"])
    assert sorted(k.codes.values()) == ["A", "B", "C"] and len(set(k.codes)) == 3
    assert all(len(c) == sn.CODE_LENGTH for c in k.codes)


def test_sample_assignment_uses_non_gcms_plants_in_sorted_order():
    plants = [(f"S1-{i:02d}", "S1") for i in range(6)] + [(f"S2-{i:02d}", "S2") for i in range(6)]
    out = sn.sample_assignment(plants, {"S1-00", "S2-01"}, {"S1": "CFM", "S2": "CTL"}, 2)
    assert out == {"CFM": ["S1-01", "S1-02"], "CTL": ["S2-00", "S2-02"]}
    with pytest.raises(sn.SensoryError):
        sn.sample_assignment(plants, set(), {"S1": "CFM"}, 7)


def test_parse_csv_requires_columns():
    with pytest.raises(sn.SensoryError, match="열"):
        sn.parse_csv("panelist_id,sample_code\nP01,AB12\n")


def test_noninferior_pass_and_not_pass():
    ok = analyze(rows([0.2, -0.1, 0.0, 0.3, 0.1, -0.2]))
    assert ok.status == "PASS" and ok.noninferior and ok.n_panelists == 6
    assert ok.quality_diff.lo >= -1.0 and ok.offflavor_diff.hi <= 1.0
    assert ok.evidence_ids[0] == "MEAS:SENS:4:P01"
    bad = analyze(rows([-2.0, -1.5, -2.2, -1.8, -2.5, -1.9]))
    assert bad.status == "NOT_PASS" and bad.noninferior is False
    off = analyze(rows([0.0] * 6, [2.0, 2.5, 1.8, 2.2, 2.1, 2.4]))
    assert off.status == "NOT_PASS"


def test_missing_and_too_few_panelists():
    assert analyze(None).status == "MISSING"
    few = analyze(rows([0.1, 0.0, 0.2]))                       # 3명 < 최소 5명(예시)
    assert few.status == "MISSING" and few.n_panelists == 3
    info = analyze(rows([0.1, 0.0, 0.2]), gate=False)
    assert info.role == "INFO" and info.status == "INFO_ONLY"
    assert analyze(None, gate=False).status == "MISSING"


def test_margins_come_from_the_provisional_settings():
    r = rows([-0.6, -0.4, -0.5, -0.7, -0.5, -0.3])
    assert analyze(r).status == "PASS"
    strict = EProvisional(sensory_quality_margin=-0.2)
    assert analyze(r, prov=strict).status == "NOT_PASS"


def test_bad_rows_are_rejected():
    text = ("panelist_id,sample_code,quality_score,offflavor_score,session_date\n"
            "P01,ZZ99,6,2,2026-12-14\nP01,AB12,12,2,2026-12-14\nP01,AB12,5,2,2026-12-14\n")
    problems = sn.check_rows(sn.parse_csv(text), KEY, PROTO, ["P01"])
    assert any("부호" in p for p in problems) and any("척도" in p for p in problems)
    assert any("두 번" in p for p in problems)
    with pytest.raises(sn.SensoryError):
        analyze(sn.parse_csv(text))


@pytest.mark.parametrize("role,required,gate", [("GATE", False, True), ("INFO", True, False),
                                                ("FOLLOW_FORM", True, True), ("FOLLOW_FORM", False, False)])
def test_sensory_gate_role(role, required, gate):
    assert sn.sensory_gate(role, required) is gate
