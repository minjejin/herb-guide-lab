"""결과 문서(reporting: templates·render·slotcheck)와 에이전트3 S14·S15 초안(모의 모드) 단위 시험."""
from __future__ import annotations

import pytest

from herb_ai.agents.agent3_analysis import draft_guide_text, draft_report
from herb_ai.domain.documents import DocSection, SlotDocument
from herb_ai.llm import grounding
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.llm.schemas import SCHEMAS, EDocumentDraft
from herb_ai.reporting import slotcheck
from herb_ai.reporting.render import fill, render
from herb_ai.reporting.templates import TEST_ONLY_BANNER, required_ids

VALUES = {"q:e_fresh_weight_g_per_plant_lo": "57.4", "v:outcome": "E_CONFIRMED", "v:finalist_id": "TRT009",
          "v:e_acceptance": "MEETS", "c:locks": "MEAS:LOCK:APR-1"}
ALLOWED = {"MEAS:LOCK:APR-1"}


def draft(bodies: dict, mode="GUIDE", slot="S14", cited=None):
    secs = [{"section_id": s, "body": bodies.get(s, "값은 {{v:outcome}}이다."), "cited_ids": (cited or {}).get(s, [])}
            for s in required_ids(slot, mode)]
    return {"sections": secs, "open_questions": []}


def check(d, mode="GUIDE", slot="S14"):
    return slotcheck.check_document(d, slot_id=slot, mode=mode, values=VALUES, allowed_ids=ALLOWED)


def test_clean_document_passes():
    r = check(draft({"summary": "처리 {{v:finalist_id}}의 생체중 하한은 {{q:e_fresh_weight_g_per_plant_lo}}이다."},
                    cited={"judgment": ["MEAS:LOCK:APR-1"]}))
    assert r.ok and not r.dropped


@pytest.mark.parametrize("body,code", [
    ("값은 {{q:unknown_key}}이다.", "SLOT_KEY"),
    ("값은 {outcome}이다.", "SLOT_KEY"),
    ("생체중은 57.4 g이다.", "LITERAL_NUMBER"),
    ("두번째로 3배 높다.", "LITERAL_NUMBER"),
    ("설정값 때문에 좋아졌다.", "CAUSAL"),
    ("선반 보정을 하지 않았다.", "SPACE_TIME_PHRASE"),
    ("트레이를 교대로 두었다.", "SPACE_TIME_PHRASE"),
    ("배치는 무작위였다.", "SPACE_TIME_PHRASE"),
])
def test_section_rules_drop_the_section(body, code):
    r = check(draft({"summary": body}))
    assert not r.ok and r.dropped[0]["section_id"] == "summary" and code in r.dropped[0]["codes"]


def test_required_sections_and_unknown_section():
    d = draft({})
    d["sections"] = d["sections"][1:] + [{"section_id": "extra", "body": "없음", "cited_ids": []}]
    r = check(d)
    assert not r.ok and any("REQUIRED_SECTION" in p for p in r.problems)


def test_evidence_ids_must_be_allowed():
    r = check(draft({}, cited={"summary": ["LIT:SOMETHING"]}))
    assert not r.ok and "EVIDENCE_ID" in r.dropped[0]["codes"]


def test_report_only_words():
    body = "이 조합을 권장한다."
    assert check(draft({"summary": body}, mode="GUIDE")).ok
    r = check(draft({"summary": body}, mode="REPORT_ONLY"), mode="REPORT_ONLY")
    assert not r.ok and "REPORT_ONLY_WORDS" in r.dropped[0]["codes"]


def test_render_uses_re_sub_once_and_adds_banners():
    vals = {**VALUES, "v:outcome": "{{v:finalist_id}}"}                   # 값 안의 슬롯 모양은 다시 해석하지 않는다
    assert fill("결과 {{v:outcome}}, 없는 {{q:none}}", vals) == "결과 {{v:finalist_id}}, 없는 [값 없음]"
    doc = SlotDocument(doc_id="D", slot_id="S14", mode="REPORT_ONLY",
                       sections=[DocSection(section_id="summary", body="{{v:outcome}}")])
    text = render(doc, VALUES, delivery_status="TEST_ONLY", limitations=["사실 문장"])
    assert text.startswith(TEST_ONLY_BANNER) and "보고서만 발행한다" in text and "- 사실 문장" in text
    assert slotcheck.check_rendered(text, delivery_status="TEST_ONLY") == []
    assert slotcheck.check_rendered("# 문서", delivery_status="TEST_ONLY")
    assert slotcheck.check_rendered("# 문서", delivery_status="DELIVERABLE") == []


def test_rule_set_and_causal_words_match_grounding():
    assert len(slotcheck.RULES) >= 8
    assert slotcheck.CAUSAL_WORDS == grounding.CAUSAL_WORDS


def test_schema_registered_for_both_slots():
    assert SCHEMAS["draft_e_report"] is EDocumentDraft and SCHEMAS["draft_guide_text"] is EDocumentDraft


def test_mock_agent3_report_passes_the_slot_check():
    vals = {**VALUES, "v:final_rule": "E_RUN_ONLY", "v:sensory_role": "INFO", "v:sensory_status": "INFO_ONLY",
            "v:reference_hold": "없음"}
    doc, chk, prov = draft_report(mode="GUIDE", values=vals, allowed_ids=ALLOWED, context={"limitations": []},
                                  client=MockLLMClient(), source_key="T")
    assert doc is not None and chk["ok"] and prov.slot_id == "S14" and prov.llm_mode == "MOCK"
    assert {s.section_id for s in doc.sections} == set(required_ids("S14", "GUIDE"))
    doc2, chk2, _ = draft_guide_text(values=vals, allowed_ids=ALLOWED, context={}, client=MockLLMClient(),
                                     source_key="T")
    assert doc2 is not None and doc2.slot_id == "S15"


def test_agent3_draft_with_numbers_is_rejected():
    client = MockLLMClient()
    bad = {"sections": [{"section_id": s, "body": "생체중 57 g", "cited_ids": []} for s in required_ids("S14", "GUIDE")],
           "open_questions": []}
    client.register("draft_e_report", "T", bad)
    doc, chk, _ = draft_report(mode="GUIDE", values=VALUES, allowed_ids=ALLOWED, context={}, client=client,
                               source_key="T")
    assert doc is None and not chk["ok"]
    client.register("draft_e_report", "U", {"sections": [{"section_id": "summary", "body": "x", "verdict": "MEETS"}]})
    doc, chk, _ = draft_report(mode="GUIDE", values=VALUES, allowed_ids=ALLOWED, context={}, client=client,
                               source_key="U")
    assert doc is None and chk["error"].startswith("H10")


def test_variable_names_with_digits_need_label_slots():
    """실제 API 시험(2026-12-14)에서 S15 설정값 절이 변수 키·단위의 숫자(m2, co2) 때문에 버려졌다.
    변수 이름은 이름 슬롯(v:setpoint_<키>_label)으로 쓰면 통과하고, 직접 쓰면 걸린다."""
    from herb_ai.stage_e.slot_table import VARIABLE_LABELS
    vals = {"q:setpoint_ppfd_umol_m2_s": "250", "v:setpoint_ppfd_umol_m2_s_label": VARIABLE_LABELS["ppfd_umol_m2_s"]}
    ok = slotcheck.text_problems("{{v:setpoint_ppfd_umol_m2_s_label}} 설정은 {{q:setpoint_ppfd_umol_m2_s}}이다.", vals, "GUIDE")
    bad = slotcheck.text_problems("ppfd_umol_m2_s 설정은 {{q:setpoint_ppfd_umol_m2_s}}이다.", vals, "GUIDE")
    assert ok == [] and bad == ["LITERAL_NUMBER"]
    assert all(k in VARIABLE_LABELS for k in ("ppfd_umol_m2_s", "co2_ppm", "ec_ms_cm"))
