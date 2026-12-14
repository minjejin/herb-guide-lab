"""결과 문서 계약: 슬롯 문서(S14 연구 보고서, S15 농장주용 설명문)와 슬롯 검사 결과.

명세 0.3 AG6: 결과 문서 문장에는 숫자를 쓰지 않고 슬롯 참조(`{{q:키}}` 숫자, `{{v:키}}` 판정·상태·ID 값,
`{{c:키}}` 근거 ID 목록)만 쓴다. 슬롯 값 표는 `herb_ai.stage_e.slot_table`이 만든다.
값·단위·표시는 Python 결정론 렌더러(`herb_ai.reporting.render`)가 붙인다. 결과 문서는 판정·가이드 수치에 쓰지 않는다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class DocSection(_M):
    section_id: str
    body: str
    cited_ids: list[str] = []


class SlotDocument(_M):
    """슬롯 문서. 에이전트3 초안(검사 뒤 남은 절) 또는 연구원 직접 작성(self_authored)."""
    doc_id: str
    slot_id: Literal["S14", "S15"]
    mode: Literal["GUIDE", "REPORT_ONLY"]
    sections: list[DocSection]
    open_questions: list[str] = []
    self_authored: bool = False
    author: str | None = None
    provenance: dict | None = None
    dropped: list[dict] = []                         # 검사에서 버린 절·질문과 사유


class SlotCheckResult(_M):
    """슬롯 검사 결과(`herb_ai.reporting.slotcheck.check_document`). ok면 남은 절로 문서를 만들 수 있다."""
    ok: bool
    kept: list[str]
    dropped: list[dict]                              # [{section_id, codes}]
    problems: list[str]
