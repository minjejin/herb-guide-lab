"""생장 가이드(`GrowthGuide`) 계약. 명세 docs/ARCHITECTURE.md 0.1 C7과 1.4절 모델의 최소형이다.

저장소에 같은 모델이 없어 여기서 처음 정의한다. 명세와 다른 점(E 단계 구현 결정 docs/decisions/stage_e_paired.md):
- 값은 `Quantity`(값, 단위, 값 구분, 근거 ID, 예시 표시)로 둔다. 구간은 `QuantityRange`(점, 하한, 상한)로 둔다.
- `StageSetpoints.stage`는 단계 이름 문자열이다(이번 범위는 한 단계 WHOLE_CYCLE).
- `GuideVariant`에 `observed`(E 실측 판정 구간), `sensory_confirmed`, `stage_setpoints_hash`를 더한다(명세 B12 보충).
- `GrowthGuide`에 `delivery_status`(TEST_ONLY / DELIVERABLE)와 `provenance_grade`를 더한다. 승인 상태는 두지 않는다
  (승인 기록과 지식 DB에 있다).
농장주용 이탈 점검 규칙(`FarmerRule`)은 정보 제공이며 제어 명령이 아니다. 작물명·성분명은 데이터에서만 온다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from herb_ai.core.quantity import Quantity


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class GuideScope(_M):
    request_type: Literal["STANDARD", "CUSTOM"] = "STANDARD"
    target_farm_ids: list[str] = []
    farm_class_id: str | None = None                 # 대표 농장 사양(아직 없다)


class EquipmentRequirement(_M):
    """농장 설비 요구 사항: 관행 조건과 다른 설정값이라 농장 장비가 지원하는지 확인이 필요한 변수."""
    variable: str
    required_range: tuple[float, float]
    reason: str
    evidence_ids: list[str]


class QuantityRange(_M):
    point: Quantity
    lo: Quantity
    hi: Quantity
    level: float | None = None
    n_units: int | None = None
    method_id: str

    @model_validator(mode="after")
    def _order(self) -> "QuantityRange":
        if not (self.lo.value <= self.point.value <= self.hi.value):
            raise ValueError("구간 하한 ≤ 점 ≤ 상한이어야 한다")
        if len({self.point.unit, self.lo.unit, self.hi.unit}) != 1:
            raise ValueError("구간의 단위가 같아야 한다")
        return self


class StageSetpoints(_M):
    stage: str
    start_day: int
    end_day: int
    setpoints: dict[str, Quantity]


class GuideVariant(_M):
    variant_id: str
    objective: dict
    is_primary: bool
    stage_recipe: list[StageSetpoints]
    stage_setpoints_hash: str
    expected: dict[str, QuantityRange]               # 다음 연구실 작기 80% 예측(ESTIMATED, 예시)
    observed: dict[str, QuantityRange]               # E 작기 판정 구간(DERIVED)
    constraint_probs: dict[str, float] = {}          # 보고하지 않는다(E 자료로 확률을 내면 과신이다)
    basis: Literal["MEASURED_CONFIRMED"] = "MEASURED_CONFIRMED"
    supporting_treatment_ids: list[str]
    equipment_requirements: list[EquipmentRequirement]
    requires_field_validation: bool = True
    sensory_confirmed: bool


class ValidityDomain(_M):
    crop_profile_id: str
    cultivar: str
    cultivation_method: str
    facility_class: Literal["LAB"] = "LAB"
    explored_ranges: dict[str, tuple[float, float]]
    fixed_conditions: dict[str, Quantity]
    target_id: str
    target_version: int
    measurement_basis: str
    data_lock_ids: list[str]
    model_version: str


class FarmerRule(_M):
    """농장주용 이탈 점검 규칙(정보 제공이며 제어 명령이 아니다)."""
    rule_id: str
    variable: str
    trigger: str
    check: str
    suggested_response: str
    derived_from: str
    tolerance: float | None = None
    tolerance_kind: Literal["ABS", "REL"] | None = None
    persist_days: int | None = None


class FieldValidationProtocol(_M):
    basis: Literal["LAB_SETPOINT_TEMPLATE", "FARMER_AGREED"] = "LAB_SETPOINT_TEMPLATE"
    cycles: int = 1
    acceptance: dict[str, Quantity]
    gcms_samples: int
    records_required: list[str]


class GrowthGuide(_M):
    guide_id: str
    version: int
    crop_profile_id: str
    target_id: str
    target_version: int
    scope: GuideScope
    variants: list[GuideVariant]
    validity: ValidityDomain
    deviation_playbook: list[FarmerRule]
    field_validation: FieldValidationProtocol
    limitations: list[str]
    evidence_ids: list[str]
    delivery_status: Literal["TEST_ONLY", "DELIVERABLE"]
    provenance_grade: dict
    is_example: bool = True
