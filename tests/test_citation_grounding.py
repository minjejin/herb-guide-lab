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


def test_numeric_sign_and_quote_boundaries():
    assert value_in_quote(-0.8, "−0.80") and not value_in_quote(0.8, "−0.80")
    assert value_in_quote(-0.8, "− 0.80") and not find_pages("0.80", ["− 0.80"])
    assert value_in_quote(20, "10–20 mg") and not value_in_quote(-20, "10–20 mg")
    assert value_in_quote(0.0012, "1.2e-3") and not find_pages("1.2", ["1.2e-3"])
    assert not value_in_quote(-0.8, "0.80")
    assert value_in_quote(0, "0.0") and not value_in_quote(0, "0.000000001")
    for needle, source in [("0.80", "−0.80"), ("0.80", "10.80"), ("향 0.80", "향 0.805"),
                           ("향 -0.80", "향 0.80"), ("0", "0.8")]:
        assert not find_pages(needle, [source])
    assert find_pages("-0.80", ["−0.80."]) == [1]
    assert not _chk(question_id="Y1", value=9, answer="UNCLEAR", unclear_kind="NOT_STATED").valid


def test_title_only_mock_does_not_create_punctuation():
    from herb_ai.agents.agent1_research import screen_publication
    from herb_ai.domain.literature import Publication
    p = Publication(publication_key="x", title="Effect of light on basil")
    answers, _ = screen_publication(p, CAT, MockLLMClient())
    assert all(a.valid for a in answers)
    assert any(a.quote == p.title and a.location == "title" for a in answers)


def test_retry_keeps_valid_items_and_unresolved_failures():
    def result(level, value, quote):
        return dict(question_id="Y1", value=value, quote=quote,
                    item=dict(factor="UV", level=level, role="TREATMENT", outcome="linalool"))

    def draft(*answers):
        return {"publication_answers": [], "experiments": [{"label": "E", "answers": list(answers)}]}

    first = draft(result("1", .80, "Linalool 0.80"), result("2", .80, "missing"), result("3", .80, "missing"))
    retry = draft(result("1", .04, "0.04"), result("2", .80, "Linalool 0.80"))
    _, answers, _ = extract_publication("k", PAGES, CAT, MockLLMClient({("extract", "k"): [first, retry]}))
    assert [(a.item.level, a.value, a.valid) for a in answers] == [
        ("1", .80, True), ("2", .80, True), ("3", .80, False)]


# ------------------------------------------------------------------ 빠진 근거 칸 답(2026-12-17 실제 운영 누락 사례)
# 한 논문의 처리 수준(V9)·결과(Y1/Y4) 답이 통째로 비어 근거 칸 0개가 조용히 되던 문제. 그 질문만 한 번 다시 묻는다.

def _v9(level, role="TREATMENT", quote="22 °C"):
    return dict(question_id="V9", value=float(level), unit="°C", quote=f"grown at {quote}", location="p.1",
                item=dict(factor="TEMPERATURE", level=level, role=role))


def _y1(level, role, value, quote):
    return dict(question_id="Y1", value=value, quote=quote, location="p.2",
                item=dict(factor="TEMPERATURE", level=level, role=role, outcome="linalool"))


S5_TREAT = {"question_id": "S5", "answer": "TREATMENT", "quote": "Plants were grown at 22 °C.", "location": "p.1"}
PARTIAL = {"question_id": "S8", "answer": "POT_SOIL", "quote": "Plants were grown at 22 °C.", "location": "p.1"}


def _payload_of(client_user: str) -> dict:
    import json as _j
    s = client_user[client_user.index("<data>") + 6:client_user.rindex("</data>")]
    return _j.loads(s)


class _Spy(MockLLMClient):
    def structured(self, **kw):
        self.users = getattr(self, "users", []) + [kw["user"]]
        return super().structured(**kw)


def test_missing_cell_answers_are_asked_again_and_filled():
    first = {"publication_answers": [S5_TREAT], "experiments": [{"label": "E1", "answers": [PARTIAL]}]}
    retry = {"publication_answers": [], "experiments": [{"label": "E1", "answers": [
        _v9("22"), _y1("22", "TREATMENT", .80, "Linalool 0.80")]}]}
    client = _Spy({("extract", "k"): [first, retry]})
    recs, ans, provs = extract_publication("k", PAGES, CAT, client)
    assert len(provs) == 2
    asked = _payload_of(client.users[1])["retry"]["missing"]["experiments"]
    assert asked == [{"label": "E1", "question_ids": ["V9", "Y1", "Y2", "Y3", "Y4"]}]
    got = {(a.question_id, a.valid) for a in ans if a.experiment_id == recs[0].experiment_id}
    assert ("V9", True) in got and ("Y1", True) in got and ("S8", True) in got


def test_complete_or_non_treatment_paper_is_not_asked_again():
    done = {"publication_answers": [S5_TREAT], "experiments": [{"label": "E1", "answers": [
        _v9("22"), _y1("22", "TREATMENT", .80, "Linalool 0.80")]}]}
    client = MockLLMClient({("extract", "k"): [done]})
    extract_publication("k", PAGES, CAT, client)
    assert len(client.calls) == 1
    obs = {"publication_answers": [dict(S5_TREAT, answer="OBSERVATIONAL")],
           "experiments": [{"label": "E1", "answers": [PARTIAL]}]}
    client = MockLLMClient({("extract", "k"): [obs]})
    extract_publication("k", PAGES, CAT, client)
    assert len(client.calls) == 1                       # 처리 실험이 아니면 근거 칸 답을 요구하지 않는다


def test_publication_level_cell_answers_move_to_the_single_experiment_or_are_asked_again():
    one = {"publication_answers": [S5_TREAT, _v9("22"), _y1("22", "TREATMENT", .80, "Linalool 0.80")],
           "experiments": [{"label": "E1", "answers": [PARTIAL]}]}
    client = MockLLMClient({("extract", "k"): [one]})
    recs, ans, _ = extract_publication("k", PAGES, CAT, client)
    assert len(client.calls) == 1
    assert {a.question_id for a in ans if a.experiment_id == recs[0].experiment_id} >= {"V9", "Y1"}
    two = {"publication_answers": [S5_TREAT, _v9("22")],
           "experiments": [{"label": "E1", "answers": [PARTIAL]}, {"label": "E2", "answers": [PARTIAL]}]}
    client = _Spy({("extract", "k"): [two, two]})
    _, ans, _ = extract_publication("k", PAGES, CAT, client)
    lm = [a for a in ans if a.question_id == "V9"]
    assert len(lm) == 1 and not lm[0].valid and lm[0].invalid_reason == "LEVEL_MISMATCH"
    assert _payload_of(client.users[1])["retry"]["failed"][0]["reason"] == "LEVEL_MISMATCH"


def test_treatment_paper_without_experiments_is_asked_again():
    empty = {"publication_answers": [S5_TREAT], "experiments": []}
    retry = {"publication_answers": [], "experiments": [{"label": "E1", "answers": [
        _v9("22"), _y1("22", "TREATMENT", .80, "Linalool 0.80")]}]}
    client = _Spy({("extract", "k"): [empty, retry]})
    recs, ans, _ = extract_publication("k", PAGES, CAT, client)
    assert "no_experiments" in _payload_of(client.users[1])["retry"]
    assert [r.label for r in recs] == ["E1"] and any(a.question_id == "V9" and a.valid for a in ans)
