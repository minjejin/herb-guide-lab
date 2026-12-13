"""D 단계 검수. 모의 에이전트의 수정안과 판정문을 실제 슬롯에서 검증한다."""
import pytest

from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_d.slots import agent2_round, agent3_round, judgment_inputs
from tests.test_stage_d_agents import EC, KEYS, NUMBERS, _check, _exp, _mod, _rec, _report, _slots


def test_huge_finite_modification_preserves_other_draft_items():
    client = MockLLMClient()
    client.register("propose_round_modification", "round2:agent2", {
        "modifications": [_mod(factor=EC, value=1e308, unit="mS_per_cm")],
        "expected": [_exp(premise=("M0",)), _exp()]})
    mods, exps, check, _ = agent2_round({}, _slots(), {"B1"}, KEYS, _check(), client, 2)
    assert not mods and len(exps) == 1 and not exps[0].for_modifications
    assert check["removed"] == [("M0", "OUT_OF_RANGE"), ("X0", "UNKNOWN_MODIFICATION")]


def _validate(records, report=None):
    report = report or _report()
    python, allowed = judgment_inputs(report, bundle_ids={"B1"}, c_effect_ids=set(), combination=set())
    client = MockLLMClient()
    client.register("draft_round_judgment", report.report_id, {"records": records})
    kept, check, _ = agent3_round(report, allowed, NUMBERS, python, client)
    return kept, check


@pytest.mark.parametrize("ref", ["B1", "PRD-R2-TRT002-FRESH_WEIGHT", "CMP-D:R2:TRT002:TRT001"])
def test_positive_draft_needs_own_effect_alongside_other_references(ref):
    bad = _rec("R2-INC", evidence=[ref])
    good = _rec("R2-INC", evidence=[ref, "EFF-D:R2:TRT002:FRESH_WEIGHT"])
    kept, check = _validate([bad, good])
    assert check["removed"] == [("R2-INC", "NO_EVIDENCE")]
    assert len(kept) == 1 and kept[0].evidence == good["evidence"]


def test_unrelated_absence_in_text_does_not_declare_counter_evidence():
    kept, check = _validate([_rec(statement="같은 차수 비교 값은 없음.")])
    assert check["removed"] == [("R2-CAN", "COUNTER_EVIDENCE_NOT_STATED")]
    assert not kept and check["status"] == "NO_DRAFT"


def test_second_candidate_name_is_not_a_citation_of_first_candidate():
    report = _report()
    first, second = report.arms[1:]
    first.arm_id, first.role = "R2-CAN", "CANDIDATE"
    second.arm_id = "R2-CAN2"
    base = dict(_rec(cited_numbers=["N:R2:TRT002:fw_lo"]), arm_id=second.arm_id)
    bad = dict(base, statement="R2-CAN2의 생체중 하한은 50.1 g이다. 반대 근거 없음.")
    good = dict(base, statement="R2-CAN의 생체중 하한은 50.1 g이다. 반대 근거 없음.")
    kept, check = _validate([bad, good], report)
    assert check["removed"] == [("R2-CAN2", "NOT_OWN_NUMBER")]
    assert len(kept) == 1 and kept[0].statement == good["statement"]


def test_counter_evidence_id_does_not_replace_required_statement():
    kept, check = _validate([_rec(statement="   ", counter_evidence=["B1"])])
    assert not kept and check["removed"] == [("R2-CAN", "MISSING_FIELD")]
