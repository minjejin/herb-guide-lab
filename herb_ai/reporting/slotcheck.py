"""슬롯 문서 검사 규칙(결정론). 구현 결정 docs/decisions/stage_e_paired.md 7장.

절(section) 단위 규칙에 걸리면 그 절을 버린다. 필수 절이 하나라도 빠지거나 문서 단위 규칙에 걸리면 문서를 받지 않는다
(ok=False → "초안 없음", 연구원이 `doc-template`·`doc-submit`으로 직접 쓴다).

- SLOT_KEY: 슬롯은 슬롯 값 표에 있는 키만 쓴다. 슬롯 모양이 아닌 중괄호(틀 주입)는 받지 않는다.
- LITERAL_NUMBER: 슬롯을 지운 뒤 글자에 숫자가 남으면 안 된다(숫자는 슬롯 값 표에서만 온다).
- REQUIRED_SECTION: 틀의 필수 절이 모두 있어야 한다(모르는 절 ID는 버린다).
- CAUSAL: 인과 표현을 쓰지 않는다(`herb_ai.llm.grounding.CAUSAL_WORDS`와 같은 목록).
- REPORT_ONLY_WORDS: 보고서만 모드에서 권장·추천·확정 선언 표현을 쓰지 않는다.
- EVIDENCE_ID: 인용 근거 ID는 허용 집합(슬롯 값 표의 근거 ID)에 있어야 한다.
- TEST_ONLY_BANNER: 제공 상태가 TEST_ONLY면 렌더링한 문서에 시험용 머리 문구가 있어야 한다.
- SPACE_TIME_PHRASE: 작기·선반 차이 보정이나 그에 관한 경고 문구를 쓰지 않는다(사용자 가정 B6).
"""
from __future__ import annotations

import re
from typing import Iterable, Mapping

from herb_ai.domain.documents import SlotCheckResult
from herb_ai.reporting.render import SLOT
from herb_ai.reporting.templates import TEST_ONLY_BANNER, required_ids

# herb_ai.llm.grounding.CAUSAL_WORDS와 같아야 한다(tests/test_stage_e_reporting.py가 대조한다).
# 결정론 모듈이 llm 패키지를 import하지 않도록 따로 둔다.
CAUSAL_WORDS = ("때문", "유발", "증가시킨", "감소시킨", "효과가 있")
REPORT_ONLY_WORDS = ("권장", "추천", "확정되었", "확정했", "확정한다", "따르면 된다", "그대로 적용")
SPACE_TIME_PHRASES = ("선반 보정", "작기 보정", "선반 효과", "작기 효과", "교대", "무작위", "가반복", "반복 단위",
                      "분산 동결", "대조 표류", "CONTROL_DRIFT", "VARIANCE_")
RULES = ("SLOT_KEY", "LITERAL_NUMBER", "REQUIRED_SECTION", "CAUSAL", "REPORT_ONLY_WORDS", "EVIDENCE_ID",
         "TEST_ONLY_BANNER", "SPACE_TIME_PHRASE")
DIGIT = re.compile(r"\d")


def _get(x, name, default=None):
    return x.get(name, default) if isinstance(x, dict) else getattr(x, name, default)


def text_problems(text: str, values: Mapping[str, str], mode: str) -> list[str]:
    """글자 하나(절 본문·질문)의 규칙 위반 코드."""
    codes = []
    keys = [f"{m.group(1)}:{m.group(2)}" for m in SLOT.finditer(text)]
    masked = SLOT.sub("", text)
    if any(k not in values for k in keys) or "{" in masked or "}" in masked:
        codes.append("SLOT_KEY")
    if DIGIT.search(masked):
        codes.append("LITERAL_NUMBER")
    if any(w in masked for w in CAUSAL_WORDS):
        codes.append("CAUSAL")
    if mode == "REPORT_ONLY" and any(w in masked for w in REPORT_ONLY_WORDS):
        codes.append("REPORT_ONLY_WORDS")
    if any(w in masked for w in SPACE_TIME_PHRASES):
        codes.append("SPACE_TIME_PHRASE")
    return codes


def check_document(draft, *, slot_id: str, mode: str, values: Mapping[str, str], allowed_ids: Iterable[str]
                   ) -> SlotCheckResult:
    """초안(sections[{section_id, body, cited_ids}], open_questions) 검사. 렌더링 전 규칙만 본다."""
    allowed = set(allowed_ids)
    need = required_ids(slot_id, mode)
    kept, dropped, problems, seen = [], [], [], set()
    for s in _get(draft, "sections") or []:
        sid, body = _get(s, "section_id"), _get(s, "body") or ""
        codes = text_problems(body, values, mode)
        if sid not in need:
            codes.append("REQUIRED_SECTION")
        elif sid in seen:
            codes.append("REQUIRED_SECTION")
        if any(c not in allowed for c in (_get(s, "cited_ids") or [])):
            codes.append("EVIDENCE_ID")
        if not body.strip():
            codes.append("REQUIRED_SECTION")
        if codes:
            dropped.append({"section_id": sid, "codes": sorted(set(codes))})
        else:
            kept.append(sid)
            seen.add(sid)
    for i, q in enumerate(_get(draft, "open_questions") or []):
        codes = text_problems(q or "", values, mode)
        if codes:
            dropped.append({"section_id": f"open_question:{i}", "codes": sorted(set(codes))})
    missing = [x for x in need if x not in seen]
    if missing:
        problems.append(f"REQUIRED_SECTION: 필수 절 {missing}이 없거나 검사에서 버려졌다")
    return SlotCheckResult(ok=not problems, kept=kept, dropped=dropped, problems=problems)


def check_rendered(text: str, *, delivery_status: str) -> list[str]:
    """렌더링한 문서 규칙(TEST_ONLY 머리 문구)."""
    if delivery_status == "TEST_ONLY" and TEST_ONLY_BANNER not in text:
        return ["TEST_ONLY_BANNER: 시험용 문서에 시험용 머리 문구가 없다"]
    return []
