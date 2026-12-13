"""C 단계(1차수: 요인 선별 = 대표 논문 조건 재현) 계약. 단계안 3장 C 9~12번.

설계 결정(docs/decisions/stage_c_design.md 7장, 2026-12-12): 교차 설계(요인마다 2작기, 두 번째 작기에서
선반 교대), 작기 상한 4(요인 2개)(옛 방식, 지금은 CROSSOVER에만 적용), 바람직도 기하평균, 양액 탱크는 선반마다 따로, 에이전트2는 수정안·예상 결과만.
배치 방식 변경(사용자 결정 2026-12-13): 새 기본은 PAIRED_SCREEN이다. 작기 1은 {대조, 조건 1}, 이후 작기마다 두 트레이에
서로 다른 조건을 하나씩 두고, 남는 한 조건은 {대조, 그 조건}으로 둔다. 조건마다 처리 트레이를 합친 기준 자료(0차수 두 트레이와
C의 모든 대조 트레이)와 비교한다. 옛 교차 설계는 CROSSOVER로 남긴다(D 단계가 쓴다).
모든 수치는 예시값이다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from herb_ai.domain.round0 import VARIABLES, MeasurementProtocol


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FactorVariable(_M):
    """질문표 요인 코드 → 연구실 설정값 키. 문헌 수준을 연구실 단위로 바꾸는 방법도 데이터로 둔다."""
    factor_code: str
    setpoint_key: str
    granularity: Literal["shelf", "room", "plant"]
    literature_unit_hint: str | None = None
    conversion: Literal["identity", "fraction_of_ppfd"] = "identity"

    @field_validator("setpoint_key")
    @classmethod
    def _known_setpoint(cls, v: str) -> str:
        if v not in VARIABLES:
            raise ValueError(f"연구실 설정값 이름이 아니다: {v}")
        return v


CONTROL_ARM = "CTL"          # 작기 기록에서 대조(0차수 설정값) 트레이를 뜻하는 값


class Round1Input(_M):
    # 배치 방식(사용자 결정 2026-12-13). PAIRED_SCREEN: 새 기본. CROSSOVER: 옛 교차 설계(D 단계가 받는 배치)
    layout: Literal["PAIRED_SCREEN", "CROSSOVER"] = "PAIRED_SCREEN"
    # 작기 상한. None이면 필터를 통과한 조건을 모두 시험한다(PAIRED_SCREEN만). 정수면 그 작기 수 안에 드는 조건만
    max_runs: int | None = Field(default=None, ge=1)
    runs_per_condition: int = Field(default=2, ge=2)    # CROSSOVER에서만 쓴다
    duration_days: int | None = None          # 없으면 0차수와 같다
    factor_map: list[FactorVariable]
    protocol: MeasurementProtocol | None = None   # 없으면 0차수 측정 절차서
    desirability: dict = Field(default_factory=lambda: {
        "aroma_ref_multiple": 2.0,    # 향 점수 0이 되는 거리 = 대조군 거리 × 이 값(예시)
        "yield_ref_ratio": 1.2,       # 수량 점수 1이 되는 생체중 = 대조군 × 이 값(예시)
    })
    seed: int = 20261213
    # 선반마다 양액 탱크가 따로 있는가(사용자 확인 2026-12-12: 따로). 아니면 양액(EC) 요인은 처리로 나눌 수 없다
    tank_per_shelf: bool = True
    is_example: bool = True

    @model_validator(mode="after")
    def _layout_cap(self):
        if self.layout == "CROSSOVER":
            if self.max_runs is None:
                raise ValueError("교차 설계(CROSSOVER)는 작기 상한 max_runs가 필요하다")
            if self.max_runs < self.runs_per_condition:
                raise ValueError("교차 설계의 작기 상한은 조건당 작기 수 이상이어야 한다")
        return self


class FactorCandidate(_M):
    """에이전트1 요인 후보(검증 뒤). 수치 필드가 없다."""
    candidate_id: str
    factor_code: str
    direction: Literal["INCREASE", "DECREASE"]
    bundle_ids: list[str]
    rationale: str
    source: Literal["AGENT1", "BASE"] = "AGENT1"   # BASE: 근거 표에 있는 요인을 Python이 기본 후보로 넣음


class SelectedCondition(_M):
    condition_id: str
    factor_code: str
    setpoint_key: str
    unit: str
    control_value: float                     # 0차수 설정값(연구실 표준값)
    treatment_value: float
    source_levels: list[float]               # 문헌 처리 수준(연구실 단위로 바꾼 값)
    bundle_ids: list[str]
    group_count: int
    rank_score: float
    trace: list[str]
    modified_by: str | None = None           # 에이전트2 수정안을 연구원이 고르면 그 ID


class CrossoverRun(_M):
    """C 단계 작기 하나. shelf_arms: 선반 ID → 조건 ID 또는 CONTROL_ARM("CTL").
    CROSSOVER 작기는 condition_id·treatment_shelf·control_shelf도 남긴다(옛 프로젝트 JSON 호환, D 단계가 읽음).
    PAIRED_SCREEN 작기는 shelf_arms만 쓴다."""
    run_no: int
    run_dir: str                             # 프로젝트 폴더 안 상대 경로
    shelf_arms: dict[str, str] = {}
    condition_id: str | None = None
    treatment_shelf: str | None = None
    control_shelf: str | None = None

    @model_validator(mode="after")
    def _fill_arms(self):
        if not self.shelf_arms:
            if not (self.condition_id and self.treatment_shelf and self.control_shelf):
                raise ValueError("작기 기록에는 shelf_arms나 교차 설계 필드(condition_id·treatment_shelf·control_shelf)가 필요하다")
            self.shelf_arms = {self.treatment_shelf: self.condition_id, self.control_shelf: CONTROL_ARM}
        elif self.condition_id is not None:
            expect = {self.treatment_shelf: self.condition_id, self.control_shelf: CONTROL_ARM}
            if self.shelf_arms != expect:
                raise ValueError("교차 설계 필드와 shelf_arms가 다르다")
        return self

    def conditions(self) -> list[str]:
        """이 작기에 처리로 들어간 조건 ID(선반 정렬 순서)."""
        return [a for _, a in sorted(self.shelf_arms.items()) if a != CONTROL_ARM]

    def control_shelves(self) -> list[str]:
        return sorted(s for s, a in self.shelf_arms.items() if a == CONTROL_ARM)


class Modification(_M):
    """에이전트2 처리 조건 수정안(검증 뒤)."""
    modification_id: str
    condition_id: str
    proposed_value: float
    unit: str
    evidence_ids: list[str]
    rationale: str
    valid: bool = True
    invalid_reason: str | None = None


class ExpectedOutcome(_M):
    """실행 전에 등록하는 예상 결과(사후 끼워 맞추기 방지)."""
    expectation_id: str
    condition_id: str
    outcome: str                              # 성분 ID 또는 FRESH_WEIGHT
    direction: Literal["UP", "DOWN", "NONE"]
    magnitude_pct: float | None
    evidence_ids: list[str]
    source: Literal["AGENT2", "DETERMINISTIC"]


class Round1Design(_M):
    design_id: str
    project_id: str
    round1_input: Round1Input                 # 설계 입력도 DESIGN v2 승인 대상이다
    conditions: list[SelectedCondition]
    runs: list[CrossoverRun]
    not_tested: list[dict]                    # 필터 탈락·작기 상한 초과 후보와 사유
    candidates: list[FactorCandidate]
    modifications: list[Modification]
    expected: list[ExpectedOutcome]
    accepted_modifications: list[str] = []
    trace: list[str]
    seed: int
    is_example: bool = True

    @field_validator("round1_input", mode="before")
    @classmethod
    def _legacy_layout(cls, v):
        """2026-12-13 이전 설계 파일에는 layout 키가 없다. 그때 설계는 교차 설계였으므로 그대로 읽는다
        (Round1Input의 새 기본값은 PAIRED_SCREEN이다)."""
        if isinstance(v, dict) and "layout" not in v:
            return {**v, "layout": "CROSSOVER"}
        return v


class EffectEstimate(_M):
    effect_id: str                            # EFF:<조건>:<결과>
    condition_id: str
    outcome: str
    lnrr: float | None
    ci95: tuple[float, float] | None
    n: int
    df: int | None
    reproduction: Literal["REPRODUCED", "CONTRADICTED", "UNDETERMINED", "NO_LITERATURE"]
    literature_direction: Literal["UP", "DOWN", "NONE"] | None
    literature_bundles: list[str]


class ConditionResult(_M):
    condition_id: str
    effects: list[EffectEstimate]
    desirability_control: float | None
    desirability_treatment: float | None
    aroma_distance_control: float | None
    aroma_distance_treatment: float | None
    fresh_weight_control: float | None
    fresh_weight_treatment: float | None
    judgment: Literal["POSITIVE", "NEGATIVE", "UNDETERMINED"]
    judgment_trace: list[str]
    expected_scoring: list[dict]
    hold_reason: str | None = None
    control_sources: list[str] = []          # PAIRED_SCREEN: 합친 기준 자료에 쓴 트레이(작기·선반·식물 수)


class Round1Report(_M):
    report_id: str
    project_id: str
    design_id: str
    results: list[ConditionResult]
    data_lock_ids: list[str]
    warnings: list[str]
    method_trace: list[str]
    is_example: bool = True


class JudgmentRecord(_M):
    """에이전트3 판정 초안(명세 0.4.4의 단순화). 판정 값은 Python 판정과 같아야 한다."""
    condition_id: str
    judgment: Literal["POSITIVE", "NEGATIVE", "UNDETERMINED"]
    evidence: list[str]                       # 효과 ID(EFF:)
    counter_evidence: list[str]               # 효과 ID 또는 근거 묶음 ID. 없으면 빈 목록 + 문장에 "없음"
    feedback_to_agent2: Literal["KEEP", "REVERT", "CHECK_MORE"]
    statement: str
    cited_numbers: list[str] = []             # 문장에 쓴 숫자의 숫자 표 ID
