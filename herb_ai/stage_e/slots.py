"""E 단계 에이전트 호출 자리(구현 결정 docs/decisions/stage_e_paired.md 7장).

`herb_ai/stage_e/` 안에서 `herb_ai.agents`·`herb_ai.llm`을 import하는 파일은 이것 하나뿐이다.

- `agent3_report`: 에이전트3 S14 확인 재배 결과 보고서 초안(analyze 때, GUIDE·REPORT_ONLY 모드).
- `agent3_guide_text`: 에이전트3 S15 생장 가이드 설명문 초안(guide-build 때, E_CONFIRMED일 때만).
- 실패(호출 오류, 슬롯 검사에서 필수 절이 빠짐)는 예외가 아니라 (None, check)로 돌려준다. 흐름은 "초안 없음"으로 계속되고
  연구원이 `doc-template`·`doc-submit`으로 직접 쓴다.
- 결과 문서의 숫자는 Python 슬롯 값 표(`slot_table`)에서만 온다. AI가 낸 문자열은 실행하지 않는다.
"""
from __future__ import annotations

from herb_ai.agents.agent3_analysis import draft_guide_text, draft_report


def agent3_report(*, mode: str, values: dict, allowed_ids: set[str], context: dict, client, source_key: str):
    """(SlotDocument | None, check, Provenance | None)."""
    return draft_report(mode=mode, values=values, allowed_ids=allowed_ids, context=context, client=client,
                        source_key=source_key)


def agent3_guide_text(*, values: dict, allowed_ids: set[str], context: dict, client, source_key: str):
    """(SlotDocument | None, check, Provenance | None)."""
    return draft_guide_text(values=values, allowed_ids=allowed_ids, context=context, client=client,
                            source_key=source_key)
