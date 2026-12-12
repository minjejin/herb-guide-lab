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
    if unclear and out.value is not None:
        return bad("UNCLEAR_WITH_VALUE")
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


# ---------------------------------------------------------------- 해석문(에이전트3, B 단계 8번)

import re as _re

from herb_ai.knowledge.citation import numbers_in

VERDICT_LABELS = {"REACHABLE": "가능", "PARTIAL": "부분", "DIFFICULT": "어려움",
                  "INSUFFICIENT_EVIDENCE": "근거 부족", "NOT_ASSESSED": "판정 안 함"}
CAUSAL_WORDS = ("때문", "유발", "증가시킨", "감소시킨", "효과가 있")
_ID_TOKEN = _re.compile(r"[A-Za-z]+[-_]?\d+[\w.-]*|\d+차|\d+번")


def check_interpretation(draft, numbers: dict[str, float], verdict: str, max_removed_share: float = 0.3):
    """문장마다: 인용 ID가 숫자 표에 있는가, 문장의 숫자가 표의 값과 맞는가, 판정 표현이 결정론 판정과 같은가,
    인과 표현이 없는가. 어긴 문장은 버린다(고쳐 쓰지 않는다). 버린 비율이 30%(예시)를 넘거나 한계가 없으면 실패."""
    kept, removed = [], []
    own = VERDICT_LABELS.get(verdict, verdict)
    others = [lab for code, lab in VERDICT_LABELS.items() if code != verdict and lab not in own]
    sentences = list(draft.sentences) + list(draft.limitations)
    ids = [s.sentence_id for s in sentences]
    if len(set(ids)) != len(ids) or any(not i.strip() for i in ids):
        return {"kept": [], "removed": [], "passed": False, "reason": "INVALID_SENTENCE_ID"}
    for s in sentences:
        bad = [i for i in s.cited_ids if i not in numbers]
        cited_values = {numbers[i] for i in s.cited_ids if i in numbers}
        text_wo_ids = _ID_TOKEN.sub(" ", s.text)
        nums = numbers_in(text_wo_ids)
        if bad:
            removed.append((s.sentence_id, f"UNKNOWN_ID:{','.join(bad)}"))
        elif any(n not in cited_values for n in nums):
            removed.append((s.sentence_id, "NUMBER_NOT_IN_TABLE"))
        elif any(code in s.text for code in VERDICT_LABELS if code != verdict) or \
                any(f"판정은 {lab}" in s.text or f"'{lab}'" in s.text for lab in others):
            removed.append((s.sentence_id, "VERDICT_MISMATCH"))
        elif any(w in s.text for w in CAUSAL_WORDS):
            removed.append((s.sentence_id, "CAUSAL_CLAIM"))
        else:
            kept.append(s.sentence_id)
    total = len(draft.sentences) + len(draft.limitations)
    has_limit = any(s.sentence_id in kept for s in draft.limitations)
    passed = total > 0 and has_limit and len(removed) / total <= max_removed_share
    return {"kept": kept, "removed": removed, "passed": passed,
            "reason": None if passed else ("NO_LIMITATION" if not has_limit else "TOO_MANY_REMOVED")}


# ---------------------------------------------------------------- C 단계(요인 후보·수정안·판정 기록)

def check_factor_proposals(draft, factor_codes: set[str], bundle_ids: set[str]):
    kept, removed = [], []
    for i, p in enumerate(draft.proposals):
        if p.factor_code not in factor_codes:
            removed.append((i, "UNKNOWN_FACTOR"))
        elif not p.bundle_ids or any(b not in bundle_ids for b in p.bundle_ids):
            removed.append((i, "UNKNOWN_OR_EMPTY_BUNDLE"))
        elif numbers_in(p.rationale):
            removed.append((i, "NUMBER_IN_RATIONALE"))
        else:
            kept.append(p)
    return kept, removed


def check_agent2(draft, conditions: dict, allowed_ids: set[str], key_outcomes: set[str]):
    """conditions: 조건 ID → {"unit", "lo", "hi", "treatment_value"}."""
    mods, exps, removed = [], [], []
    for i, m in enumerate(draft.modifications):
        c = conditions.get(m.condition_id)
        if c is None:
            removed.append((f"M{i}", "UNKNOWN_CONDITION"))
        elif m.unit != c["unit"]:
            removed.append((f"M{i}", "UNIT_MISMATCH"))
        elif not m.evidence_ids or any(e not in allowed_ids for e in m.evidence_ids):
            removed.append((f"M{i}", "UNGROUNDED_SETPOINT"))
        elif not (c["lo"] <= m.value <= c["hi"]):
            removed.append((f"M{i}", "OUT_OF_RANGE_SETPOINT"))
        elif m.value == c["treatment_value"]:
            removed.append((f"M{i}", "NO_CHANGE"))
        else:
            mods.append(m)
    for i, e in enumerate(draft.expected):
        if e.condition_id not in conditions:
            removed.append((f"X{i}", "UNKNOWN_CONDITION"))
        elif e.outcome not in key_outcomes:
            removed.append((f"X{i}", "UNKNOWN_OUTCOME"))
        elif any(x not in allowed_ids for x in e.evidence_ids):
            removed.append((f"X{i}", "UNKNOWN_EVIDENCE"))
        else:
            exps.append(e)
    return mods, exps, removed


def check_judgments(draft, python_judgment: dict[str, str], allowed_ids: set[str], numbers: dict[str, float]):
    kept, removed = [], []
    seen = set()
    for r in draft.records:
        if r.condition_id not in python_judgment or r.condition_id in seen:
            removed.append((r.condition_id, "UNKNOWN_OR_DUPLICATE_CONDITION"))
        elif r.judgment != python_judgment[r.condition_id]:
            removed.append((r.condition_id, "JUDGMENT_MISMATCH"))
        elif any(x not in allowed_ids for x in r.evidence + r.counter_evidence):
            removed.append((r.condition_id, "UNKNOWN_ID"))
        elif r.judgment != "UNDETERMINED" and not r.evidence:
            removed.append((r.condition_id, "NO_EVIDENCE"))
        elif not r.counter_evidence and "없음" not in r.statement:
            removed.append((r.condition_id, "COUNTER_EVIDENCE_NOT_STATED"))
        elif any(i not in numbers for i in r.cited_numbers):
            removed.append((r.condition_id, "UNKNOWN_NUMBER_ID"))
        elif any(n not in {numbers[i] for i in r.cited_numbers}
                 for n in numbers_in(_ID_TOKEN.sub(" ", r.statement))):
            # B 단계 검수(2026-12-12)와 같은 규칙: 문장이 인용한 숫자와만 대조한다
            removed.append((r.condition_id, "NUMBER_NOT_IN_TABLE"))
        elif any(w in r.statement for w in CAUSAL_WORDS):
            removed.append((r.condition_id, "CAUSAL_CLAIM"))
        else:
            kept.append(r)
            seen.add(r.condition_id)
    return kept, removed
