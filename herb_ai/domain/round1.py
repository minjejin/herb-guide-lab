"""C 단계(1차수: 요인 선별 = 대표 논문 조건 재현) 계약. 단계안 3장 C 9~12번.

설계 결정(docs/decisions/stage_c_design.md 7장, 2026-12-12): 교차 설계(요인마다 2작기, 두 번째 작기에서
선반 교대), 작기 상한 4(요인 2개), 바람직도 기하평균, 양액 탱크는 선반마다 따로, 에이전트2는 수정안·예상 결과만.
모든 수치는 예시값이다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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


class Round1Input(_M):
    max_runs: int = Field(default=4, ge=2)
    runs_per_condition: int = Field(default=2, ge=2)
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
    run_no: int
    condition_id: str
    treatment_shelf: str
    control_shelf: str
    run_dir: str                             # 프로젝트 폴더 안 상대 경로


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
