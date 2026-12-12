"""A 단계 1번: 연구원 목적 입력 양식.

명세의 `ProjectRegistration`(4.1)을 A 단계에 필요한 만큼 줄인 것이다.
주 목적 가중치(향 근접·수량)는 사용자 결정(2026-12-11)이며 명세 0.2 B21(향 근접 단일 목적)과 다르다.
다른 점은 docs/decisions/lab_workflow_stages.md 8장에 적었다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TargetCompound(BaseModel):
    model_config = ConfigDict(extra="forbid")
    compound_id: str                 # 질문 카탈로그 성분 사전 ID
    target_pct: float = Field(ge=0, le=100)  # 상대 함량(%) 목표
    weight: float = Field(default=1.0, gt=0, allow_inf_nan=False)


class TargetAroma(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_type: Literal["REFERENCE_SAMPLE", "COMPONENT_SPEC"]
    basis: Literal["RELATIVE"] = "RELATIVE"   # A 단계는 상대 조성만 받는다
    compounds: list[TargetCompound] = Field(min_length=1)
    reference_sample_note: str | None = None
    target_chemotype: str | None = None       # 근거 거리 기준 화학형(선택, evidence.reference_chemotype)

    @model_validator(mode="after")
    def _composition(self) -> "TargetAroma":
        if len({c.compound_id for c in self.compounds}) != len(self.compounds):
            raise ValueError("목표 성분 ID가 중복되었다")
        if sum(c.target_pct for c in self.compounds) > 100 + 1e-9:
            raise ValueError("목표 상대 함량의 합이 100%를 넘는다")
        return self


class ObjectiveWeights(BaseModel):
    """주 목적 가중치. 합은 1이다."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True, serialize_by_alias=True)
    aroma_proximity: float = Field(ge=0, le=1)
    yield_: float = Field(ge=0, le=1, alias="yield")

    @model_validator(mode="after")
    def _sum(self) -> "ObjectiveWeights":
        if abs(self.aroma_proximity + self.yield_ - 1.0) > 1e-9:
            raise ValueError("주 목적 가중치의 합은 1이어야 한다")
        return self


class ControlRange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variable: str
    lo: float
    hi: float
    unit: str
    granularity: Literal["room", "shelf", "tank_group"]

    @model_validator(mode="after")
    def _order(self) -> "ControlRange":
        if self.lo > self.hi:
            raise ValueError(f"{self.variable}: 하한이 상한보다 크다")
        return self


class AcceptanceCriteria(BaseModel):
    """합격 기준. E 단계 17번에서 Python이 이 기준으로 부합도를 판정한다."""
    model_config = ConfigDict(extra="forbid")
    aroma_distance_max: float = Field(gt=0, description="목표 향과의 Aitchison 거리 상한")
    intensity_min_ratio: float = Field(gt=0, le=1.5, description="핵심 성분 총함량 하한(기준 시료 대비 비율)")
    yield_min_g_per_plant: float = Field(ge=0)
    # 잠정 결정(docs/decisions/stage_d_design.md 11장 #5, 사용자 확인 전): 서로 다른 차수에서 충족하면 되고
    # 연속일 필요는 없다. 여기에 최근 판정 MEETS, FAILS 이력 없음, D 사전 등록 재현 1회를 함께 요구한다(8.6절)
    rounds_meeting_required: int = Field(
        default=2, ge=1, description="서로 다른 충족 차수(연속 불요, 최근 MEETS, FAILS 없음)")
    sensory_required: bool = False


class PurposeForm(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    project_id: str
    crop_profile_id: str
    candidate_cultivars: list[str] = Field(min_length=1)
    target_aroma: TargetAroma
    yield_floor_g_per_plant: float = Field(ge=0)
    objective_weights: ObjectiveWeights
    lab_control_ranges: list[ControlRange] = Field(min_length=1)
    acceptance: AcceptanceCriteria
    notes: str | None = None
    example_values: bool = Field(
        default=True, description="이 양식의 수치가 예시값인지. 실제 프로젝트 값이면 연구원이 false로 바꾼다")
