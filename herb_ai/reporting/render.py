"""슬롯 채우기와 문서 조립(결정론). 슬롯 치환은 `re.sub` 한 번만 쓴다(치환한 값은 다시 해석하지 않는다).
문자열 서식 함수에 AI 문자열을 넘기지 않는다."""
from __future__ import annotations

import re
from typing import Mapping

from herb_ai.domain.documents import SlotDocument
from herb_ai.reporting.templates import (
    REPORT_ONLY_BANNER,
    SELF_AUTHORED_NOTE,
    TEST_ONLY_BANNER,
    TITLES,
    sections_for,
)

SLOT = re.compile(r"\{\{(q|v|c):([A-Za-z0-9_.\-]{1,60})\}\}")
MISSING = "[값 없음]"


def fill(text: str, values: Mapping[str, str]) -> str:
    """`{{q:키}}`·`{{v:키}}`·`{{c:키}}`를 슬롯 값 표의 문자열로 바꾼다. 없는 키는 `[값 없음]`."""
    return SLOT.sub(lambda m: str(values.get(f"{m.group(1)}:{m.group(2)}", MISSING)), text)


def render(doc: SlotDocument, values: Mapping[str, str], *, delivery_status: str, limitations: list[str]) -> str:
    """슬롯 문서 → Markdown. 머리 문구(TEST_ONLY, 보고서만, 연구원 작성)와 한계 절은 Python이 붙인다."""
    titles = {sid: title for sid, title, _ in sections_for(doc.slot_id, doc.mode)}
    lines = []
    if delivery_status == "TEST_ONLY":
        lines.append(TEST_ONLY_BANNER)
    if doc.mode == "REPORT_ONLY":
        lines.append(REPORT_ONLY_BANNER)
    if doc.self_authored:
        lines.append(SELF_AUTHORED_NOTE)
    lines += ["", "# " + TITLES[doc.slot_id], ""]
    for s in doc.sections:
        lines += ["## " + titles.get(s.section_id, s.section_id), "", fill(s.body, values), ""]
        if s.cited_ids:
            lines += ["근거: " + ", ".join(s.cited_ids), ""]
    if doc.open_questions:
        lines += ["## 연구원 확인 질문", ""] + ["- " + fill(q, values) for q in doc.open_questions] + [""]
    lines += ["## 한계", ""] + ["- " + x for x in limitations] + [""]
    return "\n".join(lines)
