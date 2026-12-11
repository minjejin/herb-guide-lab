"""인용 대조, 수치 접지, 답 검증, 다시 추출."""
from herb_ai.agents.agent1_research import extract_publication
from herb_ai.domain.literature import QuoteStatus
from herb_ai.knowledge.catalogs import load_catalog
from herb_ai.knowledge.citation import find_pages, normalize, parse_page, value_in_quote, verify_quote
from herb_ai.llm.grounding import check_answer
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.llm.schemas import AnswerOut, complete_draft

CAT = load_catalog("basil-screening-2.2")
PAGES = ["Plants were grown at 22 °C.\nThe photo-\nsynthesis rate rose.", "Table 2. Linalool 0.80 ± 0.04 mg/g"]


def test_normalize_and_pages():
    assert normalize("“Linalool”  0.80") == normalize('"linalool" 0.80')
    assert find_pages("photosynthesis rate rose", PAGES) == [1]
    assert find_pages("rose. Table 2. Linalool", PAGES) == [1, 2]   # 쪽 경계
    assert find_pages("Eugenol", PAGES) == []
    assert parse_page("p.4, Table 2") == 4 and parse_page("Fig. 3") is None


def test_verify_quote_states():
    assert verify_quote("Linalool 0.80", PAGES) == (QuoteStatus.VERIFIED, [2])
    assert verify_quote("Linalool 0.90", PAGES)[0] == QuoteStatus.NOT_FOUND
    assert verify_quote("anything", None)[0] == QuoteStatus.UNVERIFIED


def test_numeric_grounding():
    assert value_in_quote(0.80, "Linalool 0.80 ± 0.04")
    assert not value_in_quote(0.85, "Linalool 0.80 ± 0.04")
    assert value_in_quote(52.3, "52,3 %")


def _chk(**kw):
    a = AnswerOut.model_validate(complete_draft({"answers": [kw]})["answers"][0])
    return check_answer(a, experiment_id="x#E1", phase="EXTRACT", catalog=CAT, pages=PAGES)


def test_check_answer_rules():
    assert _chk(question_id="R6", answer="YES", quote="Plants were grown at 22 °C.", location="p.1").valid
    assert _chk(question_id="R6", answer="MAYBE", quote="x").invalid_reason == "CHOICE_OUT_OF_RANGE"
    assert _chk(question_id="Z9", answer="YES").invalid_reason == "UNKNOWN_QUESTION"
    assert _chk(question_id="V3", answer="X").invalid_reason == "RULE_COMPUTED_QUESTION"
    assert _chk(question_id="S1", answer="YES", quote="Plants").invalid_reason == "UNKNOWN_QUESTION"  # 선별 단계 질문
    assert _chk(question_id="R6", answer="YES", quote="invented quote").invalid_reason == "QUOTE_NOT_FOUND"
    assert _chk(question_id="R6", answer="UNCLEAR").invalid_reason == "UNCLEAR_WITHOUT_KIND"
    ok = _chk(question_id="R6", answer="UNCLEAR", unclear_kind="NOT_STATED")
    assert ok.valid and ok.quote_status == QuoteStatus.NOT_REQUIRED
    item = {"factor": "UV", "level": "0", "role": "CONTROL", "outcome": "linalool"}
    assert _chk(question_id="Y1", value=0.85, quote="Linalool 0.80 ± 0.04", item=item).invalid_reason == \
        "NUMBER_NOT_IN_QUOTE"
    assert _chk(question_id="Y1", value=0.80, quote="Linalool 0.80 ± 0.04").invalid_reason == "ITEM_MISSING"
    assert _chk(question_id="V2N", answer="not-a-compound", quote="Linalool").invalid_reason == "TERM_OUT_OF_LIST"


def test_wrong_quote_is_reextracted_once():
    bad = {"publication_answers": [], "experiments": [{"label": "E", "answers": [
        {"question_id": "R6", "answer": "YES", "quote": "invented quote", "location": "p.1"}]}]}
    good = {"publication_answers": [], "experiments": [{"label": "E", "answers": [
        {"question_id": "R6", "answer": "YES", "quote": "Plants were grown at 22 °C.", "location": "p.1"}]}]}
    client = MockLLMClient({("extract", "k"): [bad, good]})
    recs, ans, provs = extract_publication("k", PAGES, CAT, client)
    assert len(provs) == 2 and len(client.calls) == 2
    assert ans[0].valid and ans[0].quote_status == QuoteStatus.VERIFIED

    client = MockLLMClient({("extract", "k"): [bad, bad]})
    _, ans, _ = extract_publication("k", PAGES, CAT, client)
    assert not ans[0].valid and ans[0].invalid_reason == "QUOTE_NOT_FOUND"
