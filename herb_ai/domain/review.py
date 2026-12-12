"""연구원 검수 기록 (명세 5.2 `ApprovalRecord`의 단순화판).

승인 종류 이름은 명세의 12종 가운데 A·B 단계에 쓰는 것만 쓴다. 새 종류를 만들지 않는다.
- REQUIREMENTS: 목적 양식 확정
- TARGET: 목표·합격 기준 + 실현 가능성 판정 (1차는 버전 1, 2차는 버전 2로 재승인)
- SCREENING: 1차 선별 결과
- EVIDENCE_TABLE: 추출 답·묶음·확실성 → 근거 DB 저장
B 단계(0차수):
- DESIGN: 0차수 계획서·측정 절차서
- OPERATION_EVENT: 작기 중 이상과 보정안(설정값 복귀만)
- DATA_LOCK: 수확·GC-MS 데이터 잠금(완결성, 성분명 매핑, 제외)
- TARGET 버전 3: 실측 기준 향 3차 판정 + 에이전트3 해석문 초안 + 품종 결정
C 단계(1차수):
- DESIGN 버전 2: 대표 조건·교차 배치·에이전트2 수정안·예상 결과 등록
- OPERATION_EVENT·DATA_LOCK: 작기마다(버전 번호로 구분)
- INTERPRETATION: 효과·재현 판정(Python) + 에이전트3 판정 기록 초안
- EVIDENCE_TABLE 버전 2: 연구실 재현 결과로 갱신한 근거 표
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

ReviewKind = Literal["REQUIREMENTS", "TARGET", "SCREENING", "EVIDENCE_TABLE",
                     "DESIGN", "OPERATION_EVENT", "DATA_LOCK", "INTERPRETATION"]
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
    cultivar_decision: Literal["CONFIRM", "ADJUST_TARGET", "STOP"] | None = None
    decided_at: str
    actor: Literal["HUMAN", "SIMULATED"] = "HUMAN"
