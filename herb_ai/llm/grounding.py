"""에이전트1 답 검증 (명세 7.6 1~4번 가운데 선별·추출에 해당하는 것).

답 하나씩 검사하고, 걸린 답은 사유와 함께 무효로 둔다(버리지 않고 검수지에 보인다).
1. 질문 ID가 카탈로그·단계에 있는가(V3는 규칙표가 계산하므로 답하면 무효)
2. 선택지·용어 목록 안의 답인가
3. multi_item 질문에 item이 있는가
4. 인용문이 원문에 글자 그대로 있는가(`verify_quote`). 다르면 NOT_FOUND → 무효
5. 수치 질문의 값이 수이고 인용문 안에 있는가(수치 접지)
"""
from __future__ import annotations

from herb_ai.domain.catalog import CriteriaCatalog
from herb_ai.domain.literature import AnswerItem, CriterionAnswer, QuoteStatus
from herb_ai.knowledge.citation import value_in_quote, verify_quote
from herb_ai.llm.schemas import AnswerOut

COMPUTED_BY_RULES = {"V3", "E4"}


def _list_ok(answer: str | None, term_list: str | None, catalog: CriteriaCatalog) -> bool:
    if not answer:
        return False
    if answer.startswith("OTHER:"):
        return True
    if term_list == "compounds":
        return catalog.compound_by_name(answer) is not None
    return answer in catalog.terms.get(term_list or "", [])


def check_answer(out: AnswerOut, *, experiment_id: str, phase: str, catalog: CriteriaCatalog,
                 pages: list[str] | None) -> CriterionAnswer:
    item = AnswerItem(**out.item.model_dump()) if out.item else None
    rec = CriterionAnswer(experiment_id=experiment_id, question_id=out.question_id, answer=out.answer,
                          value=out.value, unit=out.unit, quote=out.quote, location=out.location,
                          unclear_kind=out.unclear_kind, catalog_version=catalog.version, item=item)

    def bad(reason: str, status: QuoteStatus | None = None) -> CriterionAnswer:
        upd = {"valid": False, "invalid_reason": reason}
        if status is not None:
            upd["quote_status"] = status
        return rec.model_copy(update=upd)

    q = catalog.question(out.question_id)
    if out.question_id in COMPUTED_BY_RULES:
        return bad("RULE_COMPUTED_QUESTION")
    if q is None or phase not in q.phases:
        return bad("UNKNOWN_QUESTION")
    unclear = out.answer == "UNCLEAR"
    if unclear and out.unclear_kind is None:
        return bad("UNCLEAR_WITHOUT_KIND")
    if not unclear:
        if q.kind == "CHOICE" and out.answer not in q.choices:
            return bad("CHOICE_OUT_OF_RANGE")
        if q.kind == "LIST" and not _list_ok(out.answer, q.term_list, catalog):
            return bad("TERM_OUT_OF_LIST")
        if q.multi_item and item is None:
            return bad("ITEM_MISSING")
        if q.multi_item:
            missing = [k for k in q.item_keys if k != "basis" and not getattr(item, k)]
            if missing:
                return bad("ITEM_KEY_MISSING:" + ",".join(missing))
            if item.factor and not (item.factor.startswith("OTHER:") or item.factor in catalog.terms.get("factors", [])):
                return bad("FACTOR_OUT_OF_LIST")
    if unclear and out.unclear_kind == "NOT_STATED" and not out.quote:
        return rec.model_copy(update={"quote_status": QuoteStatus.NOT_REQUIRED})
    status, found = verify_quote(out.quote, pages)
    rec = rec.model_copy(update={"quote_status": status, "found_pages": found})
    if status == QuoteStatus.NOT_FOUND:
        return bad("QUOTE_NOT_FOUND", QuoteStatus.NOT_FOUND)
    if q.numeric and not unclear:
        if not isinstance(out.value, (int, float)):
            return bad("NUMBER_NOT_NUMERIC")
        if not value_in_quote(float(out.value), out.quote or ""):
            return bad("NUMBER_NOT_IN_QUOTE")
    return rec
