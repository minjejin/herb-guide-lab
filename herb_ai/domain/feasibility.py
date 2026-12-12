"""실현 가능성 판정 결과 (명세 4.1 8번, 단계안 5장).

명세의 `FeasibilityAssessment`에 `stage`(1차·2차)와 `provisional`(잠정 판정)을 더했다.
1차는 근거 DB가 비어 있어 "유도 근거 없음"이 항상 참이므로 R-F1 결과를 잠정으로 표시한다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from herb_ai.core.quantity import Quantity

Verdict = Literal["REACHABLE", "PARTIAL", "DIFFICULT", "INSUFFICIENT_EVIDENCE", "NOT_ASSESSED"]


class CompoundFeasibility(BaseModel):
    model_config = ConfigDict(extra="forbid")
    compound_id: str
    weight: float
    baseline: Quantity | None        # 품종 기준 상대 함량(%) (LITERATURE)
    target: Quantity                 # USER_INPUT
    below_lod_baseline: bool | None  # None = 문헌에 정보 없음
    gap_clr: float | None = None
    movable_range_clr: tuple[float, float] | None = None
    reachable: bool | None = None    # None = 이동 근거 없음
    induction_evidence: list[str] = []
    evidence_ids: list[str] = []


class FeasibilityAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assessment_id: str
    project_id: str
    stage: Literal[1, 2, 3]
    cultivar: str
    verdict: Verdict
    provisional: bool
    cultivar_chemotype: str | None
    per_compound: list[CompoundFeasibility]
    reachable_weight_share: float | None = None
    baseline_distance: float | None = None
    best_reachable_distance: float | None = None
    rule_trace: list[str]
    rule_values: dict[str, float]    # 판정에 쓴 예시값
    is_example: bool = True
