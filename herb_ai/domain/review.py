"""연구원 검수 기록 (명세 5.2 `ApprovalRecord`의 단순화판).

승인 종류 이름은 명세의 12종 가운데 A 단계에 쓰는 것만 쓴다. 새 종류를 만들지 않는다.
- REQUIREMENTS: 목적 양식 확정
- TARGET: 목표·합격 기준 + 실현 가능성 판정 (1차는 버전 1, 2차는 버전 2로 재승인)
- SCREENING: 1차 선별 결과
- EVIDENCE_TABLE: 추출 답·묶음·확실성 → 근거 DB 저장
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

ReviewKind = Literal["REQUIREMENTS", "TARGET", "SCREENING", "EVIDENCE_TABLE"]
Decision = Literal["APPROVED", "APPROVED_WITH_EDITS", "REJECTED"]


class ReviewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_id: str
    project_id: str
    kind: ReviewKind
    version: int
    decision: Decision
    reviewer: str
    reason: str | None
    artifact_hash: str               # 검수한 산출물의 내용 해시
    edits: list[dict] = []
    override_feasibility: bool = False
    decided_at: str
    actor: Literal["HUMAN", "SIMULATED"] = "HUMAN"
