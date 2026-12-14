"""D 단계(2차수~: 조합 최적화) 계약. 단계안 3장 D 13~15번, 설계 docs/decisions/stage_d_design.md 12.2절.

- 모든 클래스는 `extra="forbid"`, `allow_inf_nan=False`다(모르는 키와 NaN·무한대를 받지 않는다).
- 계수·임계값·횟수·기간은 모두 **예시값**이다. 예시값을 담는 클래스에는 `is_example=True`를 둔다.
  11장의 잠정 결정은 사용자가 아직 확인하지 않았다.
- 결과 이름은 목적 양식의 목표 성분 ID와 아래 상수(`FRESH_WEIGHT`, `INTENSITY`, `AROMA_DISTANCE`,
  `DESIRABILITY`)만 쓴다. 작물명·성분명은 코드에 두지 않는다.
- 이 모듈은 계약만 둔다. 계산은 `herb_ai/stage_d/`의 결정론 모듈이 한다.
"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator

from herb_ai.domain.review import NextRoundOption as MetaOption
from herb_ai.domain.round0 import VARIABLES

FRESH_WEIGHT = "FRESH_WEIGHT"        # log 주당 생체중(g)
INTENSITY = "INTENSITY"              # log(목표 성분 절대 함량 합)
AROMA_DISTANCE = "AROMA_DISTANCE"    # 목표 성분 부분조성과 목표의 Aitchison 거리(파생값)
DESIRABILITY = "DESIRABILITY"        # 바람직도(파생값)

# 분산 사전의 결과 묶음. 목표 성분은 모두 "aroma"다
VARIANCE_CLASSES = ("aroma", "fresh_weight", "intensity")

# COMBO·REGROW는 새 경로(PAIRED_COMBO, docs/decisions/stage_d_paired_combo.md)의 역할이다.
# COMBO = 새 조합 트레이, REGROW = 확정 후보를 예측을 미리 등록하고 다시 기른 트레이
Role = Literal["CONTROL", "INCUMBENT", "CANDIDATE", "CONFIRM_TARGET", "COMBO", "REGROW"]
AcceptanceStatus = Literal["MEETS", "BORDERLINE", "FAILS", "HELD"]
ComparisonResult = Literal["BETTER", "WORSE", "UNDETERMINED", "HELD"]
EffectJudgment = Literal["POSITIVE", "NEGATIVE", "UNDETERMINED"]


def variance_class(outcome: str) -> str:
    """결과 이름 → 분산 사전 묶음(`VariancePriorSpec`의 키)."""
    if outcome == FRESH_WEIGHT:
        return "fresh_weight"
    if outcome == INTENSITY:
        return "intensity"
    return "aroma"


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


def _check_keys(keys, what: str) -> None:
    bad = sorted(set(keys) - set(VARIABLES))
    if bad:
        raise ValueError(f"{what}: 연구실 설정값 이름이 아니다: {bad}")


# ---------------------------------------------------------------- 입력 사양(모두 예시값)

class TrustRegionSpec(_M):
    """신뢰 영역 반경(정규화 좌표, 설계 6.1절). 성공이면 ×expand, 실패·SURPRISE면 ×shrink, [min, max] 안."""
    init: float = Field(default=0.25, gt=0)
    min: float = Field(default=0.1, gt=0)
    max: float = Field(default=0.4, gt=0)
    expand: float = Field(default=1.5, ge=1)
    shrink: float = Field(default=0.5, gt=0, le=1)
    conservative_factor: float = Field(default=0.5, gt=0, le=1)   # 보수 모드에서 이번 선택에만 곱한다
    is_example: bool = True

    @model_validator(mode="after")
    def _order(self) -> "TrustRegionSpec":
        if not self.min <= self.init <= self.max:
            raise ValueError("신뢰 영역 반경은 min ≤ init ≤ max여야 한다")
        return self


class SurrogatePriorSpec(_M):
    """대리 모델 계수 사전(설계 5.3절). 문헌 사전은 민감도 검사에만 쓴다."""
    source: Literal["LAB_ONLY", "LAB_PLUS_LITERATURE"] = "LAB_ONLY"
    linear_sd: float = Field(default=1.0, gt=0)
    quadratic_sd: float = Field(default=0.5, gt=0)
    interaction_sd: float = Field(default=0.5, gt=0)
    literature_shrink: float = Field(default=0.5, gt=0, le=1)
    literature_sd_min: float = Field(default=0.3, gt=0)
    is_example: bool = True


class VariancePriorSpec(_M):
    """분산 사전(설계 8.1절, 11장 #6). `unit_var` = ω₀²(선반×작기), `run_var` = 작기 간 분산 사전, 자유도 ν₀."""
    nu0: int = Field(default=2, ge=1)
    unit_var: dict[str, float] = Field(default_factory=lambda: {
        "aroma": 0.005, "fresh_weight": 0.0025, "intensity": 0.005})
    run_var: dict[str, float] = Field(default_factory=lambda: {
        "aroma": 0.0025, "fresh_weight": 0.005, "intensity": 0.005})
    is_example: bool = True

    @model_validator(mode="after")
    def _classes(self) -> "VariancePriorSpec":
        for name, d in (("unit_var", self.unit_var), ("run_var", self.run_var)):
            if set(d) != set(VARIANCE_CLASSES):
                raise ValueError(f"{name}의 키는 {VARIANCE_CLASSES}여야 한다")
            if any(v <= 0 for v in d.values()):
                raise ValueError(f"{name}의 값은 0보다 커야 한다")
        return self

    def prior_for(self, outcome: str) -> tuple[float, float]:
        """결과 하나의 (ω₀², 작기 간 분산 사전)."""
        c = variance_class(outcome)
        return self.unit_var[c], self.run_var[c]


class StopRuleSpec(_M):
    """비교·정체·목표 조정 기준(설계 8.3·8.6절, 11장 #14·#15)."""
    delta_min: float = Field(default=0.02, ge=0)          # 의미 있는 바람직도 개선
    mde_fraction: float = Field(default=0.5, gt=0)        # 정체 기준 = max(delta_min, 이 값 × MDE_D)
    stagnation_rounds: int = Field(default=1, ge=1)
    better_prob: float = Field(default=0.9, gt=0, lt=1)   # BETTER: P(ΔD > 0) ≥ 이 값
    worse_prob: float = Field(default=0.1, gt=0, lt=1)    # WORSE: P(ΔD > 0) ≤ 이 값
    better_delta: float = Field(default=0.02, ge=0)       # BETTER: E[ΔD] ≥ 이 값
    surprise_z: float = Field(default=2.5, gt=0)
    p_meet_adjust: float = Field(default=0.05, gt=0, lt=1)   # pf* 미만이면 즉시 목표 조정
    p_meet_low: float = Field(default=0.2, gt=0, lt=1)       # pf* 미만 2회 연속이면 목표 조정
    p_meet_min: float = Field(default=0.3, gt=0, lt=1)       # EXPLOIT 자격
    is_example: bool = True

    @model_validator(mode="after")
    def _order(self) -> "StopRuleSpec":
        if self.worse_prob >= self.better_prob:
            raise ValueError("worse_prob < better_prob이어야 한다")
        if self.p_meet_adjust >= self.p_meet_low:
            raise ValueError("p_meet_adjust < p_meet_low여야 한다")
        return self


class SafetyCondition(_M):
    """부작용 규칙의 조건 하나: 전체 설정값[key] op value."""
    key: str
    op: Literal[">=", ">", "<=", "<"]
    value: float

    @field_validator("key")
    @classmethod
    def _known(cls, v: str) -> str:
        _check_keys([v], "부작용 규칙")
        return v

    def holds(self, setpoints: dict[str, float]) -> bool:
        if self.key not in setpoints:
            raise ValueError(f"부작용 규칙을 검사할 설정값이 없다: {self.key}")
        x = setpoints[self.key]
        if self.op == ">=":
            return x >= self.value
        if self.op == ">":
            return x > self.value
        if self.op == "<=":
            return x <= self.value
        return x < self.value


class SafetyRule(_M):
    """부작용 규칙(데이터, 설계 6.2절 SAFETY). 조건이 모두 성립하면 그 점을 막는다.
    예: {"rule_id": "SE-TIPBURN", "conditions": [{"key": "ec_ms_cm", "op": ">=", "value": 2.4},
    {"key": "ppfd_umol_m2_s", "op": ">=", "value": 350}]} (예시값). 문자열을 실행하지 않고 Python이 비교한다."""
    rule_id: str = Field(min_length=1)
    conditions: list[SafetyCondition] = Field(min_length=1)
    note: str | None = None
    is_example: bool = True

    def blocks(self, setpoints: dict[str, float]) -> bool:
        return all(c.holds(setpoints) for c in self.conditions)


class ComboSettings(_M):
    """새 경로(PAIRED_COMBO, docs/decisions/stage_d_paired_combo.md) 설정. 옛 CROSSOVER 경로는 이 값을 읽지 않는다.

    `[결정 P1~P4]` 값은 연구원이 확정한 값(2026-12-14)이며 이 클래스 한 곳에서만 읽는다(코드에 같은 값을 따로 두지 않는다).
    - tray_default: [결정 P1] 연구원 확정(2026-12-14). 차수(작기 하나, 트레이 두 개)의 기본 트레이 구성.
      TWO_NEW = {새 조합 a, 새 조합 b}(확정 후보가 있으면 {확정 후보 다시 재배, 새 조합}),
      CONTROL_PLUS_NEW = {대조, 새 조합}, INCUMBENT_PLUS_NEW = {현 최적 다시 재배, 새 조합}.
    - regrow_before_finalize: [결정 P2] 연구원 확정(2026-12-14). True면 첫 MEETS 뒤의 충족은 예측을 미리 등록한 REGROW 트레이여야
      하고 횟수는 목적 양식 `rounds_meeting_required`가 정한다. False면 MEETS 한 번으로 FINALIZE를 권고한다.
    - include_undetermined: [결정 P3] 연구원 확정(2026-12-14). NO = C POSITIVE만, RESEARCHER_CHOICE = UNDETERMINED는 연구원이
      토의 입력 include_factors로 더할 때만, ALL_BUT_NEGATIVE = NEGATIVE가 아닌 모든 판정.
    - level_mode: [결정 P4] 연구원 확정(2026-12-14). C_TESTED = 요인마다 {0차수 값, C 시험 값} 두 수준(켜짐/꺼짐).
      GRID는 예약값이고 아직 구현하지 않았다.
    - max_factors·max_runs: 요인 수 상한과 D 작기 상한. None이면 상한이 없다(요인 수와 차수 수는 변수다).
    """
    tray_default: Literal["TWO_NEW", "CONTROL_PLUS_NEW", "INCUMBENT_PLUS_NEW"] = "TWO_NEW"   # [결정 P1]
    regrow_before_finalize: bool = True                                                    # [결정 P2]
    include_undetermined: Literal["NO", "RESEARCHER_CHOICE", "ALL_BUT_NEGATIVE"] = "RESEARCHER_CHOICE"  # [결정 P3]
    level_mode: Literal["C_TESTED", "GRID"] = "C_TESTED"                                    # [결정 P4]
    max_factors: int | None = Field(default=None, ge=1)
    max_runs: int | None = Field(default=None, ge=1)
    is_example: bool = True


class StageDInput(_M):
    """D 단계 입력(`d/d_input.json`). NEXT_ROUND v2 승인 대상이다. 기본값은 설계 12.2절 표 그대로이며 모두 예시값이다.

    `factor_steps`(설정 간격, 장비 분해능)와 `safety_rules`(부작용 규칙)는 기본값이 없는 입력 데이터다.
    `combo`는 새 경로(PAIRED_COMBO) 설정이다. 키가 없는 옛 입력 파일은 기본값으로 읽는다.
    """
    # D 작기·차수 상한(옛 CROSSOVER 경로). None은 상한 없음이며 옛 경로는 받지 않는다(NEXT_ROUND v2에서 거부한다).
    # 새 경로(PAIRED_COMBO)는 이 두 값을 쓰지 않고 `combo.max_runs`(None이면 상한 없음)를 쓴다
    max_runs: int | None = Field(default=6, ge=2)
    max_rounds: int | None = Field(default=2, ge=1)
    deadline: str | None = None                           # 납기(ISO 날짜). 없으면 납기 검사를 하지 않는다
    run_cycle_days: int = Field(default=57, ge=1)
    gcms_turnaround_days: int = Field(default=14, ge=0)
    analysis_days: int = Field(default=7, ge=0)
    e_stage_days: int = Field(default=135, ge=0)
    report_days: int = Field(default=14, ge=0)
    gcms_samples_max: int | None = Field(default=None, ge=0)
    factor_steps: dict[str, float]                        # 설정값 키 → 설정 간격
    max_factors: int = Field(default=3, ge=1)
    evidence_margin: float = Field(default=0.1, ge=0)     # 허용 범위 = 근거 범위 ± 이 값 × 연구실 폭
    trust: TrustRegionSpec = Field(default_factory=TrustRegionSpec)
    extrapolation_max: float = Field(default=0.5, gt=0)   # 정규화 거리 차단
    extrapolation_flag: float = Field(default=0.3, gt=0)  # CR-EXTRAP 확인 필요
    posterior_sd_flag: float = Field(default=0.30, gt=0)
    min_new_distance: float = Field(default=0.05, ge=0)   # 측정 설정과 이보다 가까우면 DUPLICATE
    grid_max_points: int = Field(default=20000, ge=1)
    prior: SurrogatePriorSpec = Field(default_factory=SurrogatePriorSpec)
    variance_prior: VariancePriorSpec = Field(default_factory=VariancePriorSpec)
    lod_bound_share: float = Field(default=0.5, gt=0, le=1)   # 검출 비율이 이보다 낮으면 LOD_BOUND
    mc_variance_draws: int = Field(default=64, ge=1)
    mc_coef_draws: int = Field(default=16, ge=1)
    acceptance_draws: int = Field(default=2000, ge=100)
    acceptance_ci: float = Field(default=0.95, gt=0, lt=1)
    min_sample_share: float = Field(default=0.75, gt=0, le=1)
    min_gcms_samples: int = Field(default=6, ge=1)
    max_modifications: int = Field(default=3, ge=0)
    stop: StopRuleSpec = Field(default_factory=StopRuleSpec)
    desirability: dict[str, float] = Field(default_factory=lambda: {
        "aroma_ref_multiple": 2.0,    # 향 점수 0이 되는 거리 = 대조군 거리 × 이 값(C와 같음)
        "yield_ref_ratio": 1.2,       # 수량 점수 1이 되는 생체중 = 대조군 × 이 값(C와 같음)
    })
    # POOLED_REFERENCE: 새 경로의 합친 기준 자료 대비 강도비. 옛 경로 기본값은 SAME_ROUND_CONTROL 그대로다
    intensity_reference: Literal["SAME_ROUND_CONTROL", "REFERENCE_SAMPLE", "POOLED_REFERENCE"] = "SAME_ROUND_CONTROL"
    safety_rules: list[SafetyRule]
    seed: int = Field(default=20261214, ge=0)
    combo: ComboSettings = Field(default_factory=ComboSettings)
    is_example: bool = True

    @model_serializer(mode="wrap")
    def _omit_default_combo(self, handler):
        """combo가 기본값이면 직렬화에서 뺀다. 옛 입력 파일과 그 해시(NEXT_ROUND의 d_input_hash)가 그대로 유지된다."""
        d = handler(self)
        if isinstance(d, dict) and self.combo == ComboSettings():
            d.pop("combo", None)
        return d

    @field_validator("factor_steps")
    @classmethod
    def _steps(cls, v: dict[str, float]) -> dict[str, float]:
        if not v:
            raise ValueError("factor_steps가 비었다")
        _check_keys(v, "factor_steps")
        if any(s <= 0 for s in v.values()):
            raise ValueError("설정 간격은 0보다 커야 한다")
        return v

    @field_validator("deadline")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        if v is not None:
            date.fromisoformat(v)
        return v

    @model_validator(mode="after")
    def _consistent(self) -> "StageDInput":
        if self.extrapolation_flag >= self.extrapolation_max:
            raise ValueError("extrapolation_flag < extrapolation_max여야 한다")
        if set(self.desirability) != {"aroma_ref_multiple", "yield_ref_ratio"}:
            raise ValueError("desirability 키는 aroma_ref_multiple, yield_ref_ratio다")
        if any(x <= 0 for x in self.desirability.values()):
            raise ValueError("desirability 값은 0보다 커야 한다")
        ids = [r.rule_id for r in self.safety_rules]
        if len(set(ids)) != len(ids):
            raise ValueError("부작용 규칙 ID가 중복되었다")
        return self


# ---------------------------------------------------------------- 처리 등록부와 탐색 공간

TreatmentSource = Literal["CONTROL", "C_CONDITION", "D_CANDIDATE", "D_MODIFIED", "RESEARCHER"]


class TreatmentRecord(_M):
    """처리 등록부(`d/treatments.json`) 항목. TRT001은 대조군이다(설계 3.1·4.3절).
    `source`·`modified_by`는 **처음 등록할 때의 출처**다. 같은 설정이 나중에 다른 경로(연구원 직접 수정, 다른 수정안)로
    다시 나와도 등록부는 고치지 않는다(승인된 등록부 해시 보존). 차수마다의 출처는 `RoundArm.source`·`modified_by`다."""
    treatment_id: str = Field(pattern=r"^TRT\d{3,}$")
    setting_key: str                       # 설정값 전체·재배 일수·측정 절차서 해시로 만든 동일성 키
    setpoints: dict[str, float]            # 설정값 전체(0차수 기본값에 요인 값을 덮은 것, 간격으로 반올림)
    d_values: dict[str, float]             # D 요인 값만
    first_round: int = Field(ge=1)
    source: TreatmentSource                # 처음 등록할 때의 출처
    c_condition_id: str | None = None
    modified_by: list[str] = []            # 처음 등록할 때 채택한 에이전트2 수정안 ID 또는 연구원 직접 수정 ID(RES-)

    @model_validator(mode="after")
    def _keys(self) -> "TreatmentRecord":
        _check_keys(self.setpoints, "처리 설정값")
        if set(self.d_values) - set(self.setpoints):
            raise ValueError("D 요인 값의 키가 설정값 전체에 없다")
        return self


class SearchDimension(_M):
    """탐색 차원 하나(설계 4.2절). 정규화 좌표 z = (x − control_value) / (lab_hi − lab_lo)."""
    factor_code: str
    setpoint_key: str
    unit: str
    lab_lo: float
    lab_hi: float
    evidence_lo: float
    evidence_hi: float
    lo: float                              # 허용 범위
    hi: float
    step: float = Field(gt=0)              # 설정 간격
    control_value: float                   # 0차수 설정값(z = 0)
    tested_levels: list[float] = []
    source_condition_ids: list[str] = []
    # C_UNDETERMINED: 새 경로에서 연구원이 토의 입력 include_factors로 더한 C UNDETERMINED 요인
    origin: Literal["C_POSITIVE", "C_UNDETERMINED"] = "C_POSITIVE"
    added_in_round: int = Field(ge=1)

    @model_validator(mode="after")
    def _ranges(self) -> "SearchDimension":
        _check_keys([self.setpoint_key], "탐색 차원")
        if not self.lab_lo < self.lab_hi:
            raise ValueError(f"{self.setpoint_key}: 연구실 범위 폭이 0 이하다")
        if self.evidence_lo > self.evidence_hi or self.lo > self.hi:
            raise ValueError(f"{self.setpoint_key}: 하한이 상한보다 크다")
        tol = 1e-9 * (self.lab_hi - self.lab_lo)
        if self.lo < self.lab_lo - tol or self.hi > self.lab_hi + tol:
            raise ValueError(f"{self.setpoint_key}: 허용 범위가 연구실 범위를 벗어난다")
        return self

    @property
    def width(self) -> float:
        return self.lab_hi - self.lab_lo


class SearchSpace(_M):
    """탐색 공간 v1(NEXT_ROUND v2에서 만들고 승인, D 안에서는 바꾸지 않는다)."""
    version: int = Field(default=1, ge=1)
    dimensions: list[SearchDimension]
    fixed_setpoints: dict[str, float]      # 탐색하지 않는 설정값(방 단위 포함) = 0차수 값
    excluded: list[dict] = []              # 넣지 않은 요인과 사유
    farm_range: None = None                # 농장 범위는 아직 쓰지 않는다(명세 C5 미적용)
    trace: list[str] = []
    is_example: bool = True

    @model_validator(mode="after")
    def _unique(self) -> "SearchSpace":
        keys = [d.setpoint_key for d in self.dimensions]
        codes = [d.factor_code for d in self.dimensions]
        if len(set(keys)) != len(keys) or len(set(codes)) != len(codes):
            raise ValueError("탐색 차원의 설정값 키나 요인 코드가 중복되었다")
        _check_keys(self.fixed_setpoints, "고정 설정값")
        if set(keys) & set(self.fixed_setpoints):
            raise ValueError("탐색 차원과 고정 설정값이 겹친다")
        return self


class TrustBox(_M):
    radius: float = Field(gt=0)
    bounds: dict[str, tuple[float, float]]   # 설정값 키 → (하한, 상한)
    mode: Literal["NORMAL", "CONSERVATIVE"] = "NORMAL"
    history: list[str] = []

    @model_validator(mode="after")
    def _order(self) -> "TrustBox":
        if any(lo > hi for lo, hi in self.bounds.values()):
            raise ValueError("신뢰 영역의 하한이 상한보다 크다")
        return self


# ---------------------------------------------------------------- 측정 모형(판정 전용)

class UnitSummary(_M):
    """실험 단위(선반×작기) 요약. 승인 잠금 사본에서만 만든다(설계 8.1절).

    `y[결과]` = 단위 평균(FRESH_WEIGHT: log 생체중, 목표 성분: log 상대 조성(%), INTENSITY: log 절대 함량 합),
    `within_var[결과]` = 단위 안 식물 표본 분산(자료 2개 미만이면 None), `n_obs[결과]` = 그 결과의 식물 수."""
    run_no: int = Field(ge=1)
    round_no: int = Field(ge=1)
    shelf_id: str
    treatment_id: str
    n_fw: int = Field(ge=0)
    n_gcms: int = Field(ge=0)
    n_gcms_planned: int = Field(ge=0)
    y: dict[str, float | None]
    within_var: dict[str, float | None]
    n_obs: dict[str, int] = {}

    def m(self, outcome: str) -> int:
        """결과 하나의 단위 안 식물 수 m."""
        if outcome in self.n_obs:
            return self.n_obs[outcome]
        return self.n_fw if outcome == FRESH_WEIGHT else self.n_gcms


class VarianceEstimate(_M):
    """결과 하나의 합동 분산(설계 8.1절). 단위 분산 v = unit_var + plant_var / m."""
    outcome: str
    plant_var: float | None = Field(ge=0)          # ψ²(단위 안 식물 분산)
    plant_df: int = Field(ge=0)                    # Σ(m_u − 1)
    unit_var: float = Field(ge=0)                  # ω̂²(사전과 합친 값)
    unit_var_resid: float | None = None            # ω_res²(잔차 적률법, 자유도 0이면 None)
    unit_var_resid_df: int = Field(ge=0)           # ν_res
    unit_var_df: int = Field(ge=1)                 # ν = ν₀ + ν_res
    run_var: float = Field(ge=0)                   # σ̂_run²(사전과 합친 값)
    run_var_resid: float | None = None
    run_var_df: int = Field(ge=1)
    source: Literal["PRIOR", "POOLED"]
    trace: list[str] = []
    is_example: bool = True

    def unit_variance(self, m: int) -> float:
        """선반×작기 단위 평균의 분산 ω̂² + ψ̂²/m."""
        if m < 1:
            raise ValueError("단위 안 식물 수가 1보다 작다")
        return self.unit_var + (self.plant_var or 0.0) / m


class Interval(_M):
    """구간. 판정 지표(거리·생체중·강도비)는 원척도, 대비·최소제곱 평균은 log 척도다."""
    mean: float | None
    se: float | None = None
    df: int | None = None
    lo: float | None
    hi: float | None

    @model_validator(mode="after")
    def _order(self) -> "Interval":
        if self.lo is not None and self.hi is not None and self.lo > self.hi:
            raise ValueError("구간 하한이 상한보다 크다")
        return self


# ---------------------------------------------------------------- 대리 모델(후보 선택·예측 등록 전용)

class OutcomePosterior(_M):
    outcome: str
    basis: list[str]
    prior_mean: list[float]
    prior_sd: list[float]
    post_mean: list[float]
    post_cov: list[list[float]]

    @model_validator(mode="after")
    def _dims(self) -> "OutcomePosterior":
        k = len(self.basis)
        if (len(self.prior_mean), len(self.prior_sd), len(self.post_mean)) != (k, k, k) or \
                len(self.post_cov) != k or any(len(r) != k for r in self.post_cov):
            raise ValueError("사후 분포의 차원이 기저 수와 다르다")
        return self


class ControlBaseline(_M):
    """대조군 기준값(합동 최소제곱 평균, 스냅숏에 고정)."""
    composition: dict[str, float]          # 목표 성분 상대 조성(%)
    fresh_weight_g: float | None


class SurrogateSnapshot(_M):
    model_version: str
    after_round: int = Field(ge=1)
    lock_review_ids: list[str]
    space_version: int
    prior: SurrogatePriorSpec
    variance: dict[str, VarianceEstimate]
    outcomes: dict[str, OutcomePosterior]
    lod_bound: list[str]
    control_baseline: ControlBaseline
    cells_used: list[dict]
    cells_dropped: list[dict]
    diagnostics: dict
    status: Literal["OK", "MODEL_WARNING", "INSUFFICIENT", "MODEL_FAILED"]
    seed: int
    trace: list[str] = []
    is_example: bool = True


class CandidateScore(_M):
    """격자 점 하나의 채점(설계 6.3절). 필터에 막힌 점은 `blocked_by`만 채우고 점수는 None이다."""
    point: dict[str, float]                # 탐색 차원의 설정값
    z: list[float]
    p_meet: float | None = Field(default=None, ge=0, le=1)
    cei: float | None = None
    mean_improvement: float | None = None
    prob_improve_delta: float | None = Field(default=None, ge=0, le=1)
    mean_D: float | None = None
    D_q10: float | None = None
    D_q90: float | None = None
    pred: dict[str, dict] = {}             # 지표 → {mean, lo80, hi80, ...}
    max_sd: float | None = None
    extrapolation: float | None = None     # e(x)
    changed_factors: int = Field(default=0, ge=0)
    blocked_by: list[str] = []
    flags: list[str] = []
    rationale_template: str = ""


class RoundModification(_M):
    """에이전트2 후보 수정안(검증 뒤). 검증에서 버린 것은 valid=False와 사유 코드."""
    modification_id: str
    arm_id: str
    factor_code: str
    setpoint_key: str
    proposed_value: float
    unit: str
    evidence_ids: list[str]
    rationale: str
    valid: bool = True
    invalid_reason: str | None = None
    model_score: CandidateScore | None = None


class RoundExpectation(_M):
    """에이전트2 예상 결과(설계 7.1절). C `score_expectations`가 쓰는 속성
    (expectation_id, source, outcome, direction, magnitude_pct)과 이름이 같다.
    `status`는 DESIGN v(k+1)에서 등록할 때 정한다(None = 아직 등록 전 초안)."""
    expectation_id: str
    treatment_id: str | None = None
    arm_id: str
    outcome: str
    direction: Literal["UP", "DOWN", "NONE"]
    magnitude_pct: float | None
    evidence_ids: list[str]
    for_modifications: list[str] = []
    source: Literal["AGENT2"] = "AGENT2"
    status: Literal["REGISTERED", "NOT_SCORED_CONDITION_MISMATCH"] | None = None


# ---------------------------------------------------------------- 판정 이력과 정지 규칙

class AcceptanceEntry(_M):
    """동결된 차수 판정 하나(설계 4.3·8.3·8.6절). C 1차수 소급 판정은 role="C_CONDITION"(또는 CONTROL),
    G0-4를 통과하지 못하면 counts_toward_meeting=False로 둔다."""
    treatment_id: str
    setting_key: str
    round_no: int = Field(ge=1)
    role: Literal["CONTROL", "INCUMBENT", "CANDIDATE", "CONFIRM_TARGET", "C_CONDITION", "COMBO", "REGROW"]
    status: AcceptanceStatus
    comparison: ComparisonResult | None = None
    preregistered: bool                    # INC·확인 대상(새 경로는 REGROW)으로 사전 등록된 D 차수인가(P(s))
    surprise: bool = False                 # 그 차수 원장 예측에 SURPRISE가 있었는가
    counts_toward_meeting: bool = True     # 충족 차수로 세는가(C 1차수는 G0-4 통과 때만)
    lock_review_ids: list[str] = []
    frozen_in_review_id: str | None = None


class StopRuleCheck(_M):
    rule: int = Field(ge=0, le=6)
    inputs: dict
    thresholds: dict
    result: bool


class StopEvaluation(_M):
    """정지 규칙 평가(설계 8.6절). 권고는 다음 NEXT_ROUND 검수지의 기본값이고 확정은 연구원이 한다."""
    after_round: int = Field(ge=1)
    budget: dict                           # B_rem, R_rem, 납기 계산
    gates: dict                            # G0-1~G0-6, G-k 결과
    settings: dict[str, dict]              # 처리 ID → {M, F, last, P, surprise}
    eligible: list[str]
    incumbent_id: str | None
    incumbent_status: Literal["CONFIRMABLE", "PROVISIONAL", "CONTROL"]
    finalist_id: str | None = None
    stagnation: bool | None = None
    mde_D: float | None = None
    pf_star: float | None = None
    rules: list[StopRuleCheck]
    recommendation: MetaOption | None      # 규칙 0(BLOCKED)이면 None
    reason_code: str
    target_treatment: str | None = None
    allowed_options: list[MetaOption]
    requires_ack: list[str] = []
    trace: list[str] = []
    is_example: bool = True


# ---------------------------------------------------------------- 차수 설계

class RoundArm(_M):
    """차수 처리 칸. `source`·`modified_by`는 **이 차수 이 칸의 출처**다(검토 safety-F06): 후보는 D_CANDIDATE,
    채택한 에이전트2 수정안이 바꾼 칸은 D_MODIFIED와 수정안 ID(MOD-), 연구원이 직접 바꾼 칸은 RESEARCHER와 직접
    수정 ID(RES-, AI 검증 전 연구원 수정). 등록부의 출처(처음 등록)와 다를 수 있다. 대조군·현 최적·확인 대상은 None."""
    arm_id: str                            # R{k}-CTL·INC·CAN·CAN2·CFM
    role: Role
    treatment_id: str | None = None
    setpoints: dict[str, float]
    source: TreatmentSource | None = None
    modified_by: list[str] = []

    @model_validator(mode="after")
    def _keys(self) -> "RoundArm":
        _check_keys(self.setpoints, "처리 설정값")
        return self


class DRun(_M):
    run_no: int = Field(ge=1)              # 전역 작기 번호(C 최대 + 1부터)
    round_no: int = Field(ge=2)
    shelf_arms: dict[str, str] = Field(min_length=1)   # 선반 ID → 처리(arm) ID
    run_dir: str                           # 프로젝트 폴더 안 상대 경로(d/run<n>/)


class NextRoundProposal(_M):
    """NEXT_ROUND v(k) 산출물(`d/round{k}/next_round.json`)."""
    proposal_id: str
    round_no: int = Field(ge=2)
    d_input_hash: str
    search_space: SearchSpace | None       # 요인 0개면 None
    treatments_hash: str
    acceptance_history: list[AcceptanceEntry]
    incumbent: dict                        # {treatment_id, status}
    stop_eval: StopEvaluation
    surrogate_version: str | None = None
    trust_box: TrustBox | None = None
    ranking: list[CandidateScore] = []
    selection_mode: Literal["EXPLOIT", "FEASIBILITY_SEEK"] | None = None
    chosen: list[CandidateScore] = []      # CAN(현 최적이 대조군이면 CAN, CAN2)
    sensitivity: dict = {}
    flags: list[str] = []
    power: dict = {}
    modifications: list[RoundModification] = []
    expected: list[RoundExpectation] = []
    agent2_check: dict = {}
    accepted_modifications: list[str] = []
    final_arms: list[RoundArm] = []
    trace: list[str] = []
    is_example: bool = True


class LedgerPrediction(_M):
    """예측 원장 항목(설계 8.4절). 같은 차수 대조군 대비 대비와 바람직도만 예측한다(절대 수준은 예측하지 않는다).
    새 경로(PAIRED_COMBO)는 `reference_basis = "POOLED_REFERENCE"`(합친 기준 자료 대비)로 적는다."""
    prediction_id: str                     # PRD-R{k}-{TRT}-{지표}
    round_no: int = Field(ge=2)
    treatment_id: str
    arm_id: str
    metric: str
    scale: Literal["LOG", "LINEAR"]        # LOG = Δlog(대조군 대비), LINEAR = 바람직도
    # 기준: 옛 경로는 같은 차수 대조군, 새 경로(PAIRED_COMBO)는 합친 기준 자료(POOLED_REFERENCE). scale과 다른 뜻이다
    reference_basis: Literal["SAME_ROUND_CONTROL", "POOLED_REFERENCE"] = "SAME_ROUND_CONTROL"
    mean: float
    sd: float = Field(ge=0)
    lo80: float
    hi80: float
    observe_by: str
    model_version: str
    target_review_id: str
    design_id: str
    plan_hash: str

    @model_validator(mode="after")
    def _order(self) -> "LedgerPrediction":
        if self.lo80 > self.hi80:
            raise ValueError("80% 구간 하한이 상한보다 크다")
        return self

    @model_serializer(mode="wrap")
    def _omit_default_basis(self, handler):
        """reference_basis가 기본값(SAME_ROUND_CONTROL)이면 직렬화에서 뺀다. 옛 원장 항목과 예측 묶음 해시가 그대로다."""
        d = handler(self)
        if isinstance(d, dict) and self.reference_basis == "SAME_ROUND_CONTROL":
            d.pop("reference_basis", None)
        return d


class RoundDesign(_M):
    """DESIGN v(k+1) 산출물(`d/round{k}/design.json`)."""
    design_id: str                         # DSN-R{k}-001
    round_no: int = Field(ge=2)
    kind: Literal["EXPLORE", "CONFIRM", "COMBO_RUN"]   # COMBO_RUN: 새 경로의 작기 하나(트레이 두 개)
    next_round_review_id: str
    arms: list[RoundArm]
    runs: list[DRun]
    randomization: dict
    sample_plan: dict
    preregistration: dict
    plan_hash: str
    predictions: list[LedgerPrediction]
    predictions_hash: str
    expected: list[RoundExpectation]
    trace: list[str] = []
    is_example: bool = True


# ---------------------------------------------------------------- 차수 판정

class RoundEffect(_M):
    """대조군 대비 효과(C `EffectEstimate`와 같은 속성 이름: effect_id, outcome, lnrr, ci95, df).
    `ci95`는 판정용 보수 구간(단위 구간과 식물 단위 구간 가운데 넓은 쪽), `ci95_plant`는 참고용 식물 단위 구간."""
    effect_id: str                         # EFF-D:R{k}:{TRT}:{결과}
    treatment_id: str
    outcome: str
    lnrr: float | None
    ci95: tuple[float, float] | None
    ci95_plant: tuple[float, float] | None = None
    df: int | None


class RoundComparison(_M):
    """같은 차수 처리 사이 바람직도 비교(설계 8.3절). ΔD = D(a) − D(b).
    `prob_a_better` = P(ΔD > 0) + 0.5·P(ΔD = 0)(동률 표본은 반씩 센다)."""
    comparison_id: str                     # CMP-D:R{k}:{a}:{b}
    a_treatment: str
    b_treatment: str
    prob_a_better: float | None = Field(ge=0, le=1)
    mean_delta: float | None
    result: ComparisonResult
    draws: int = Field(ge=0)
    trace: list[str] = []


class ArmRoundResult(_M):
    arm_id: str
    treatment_id: str
    role: Role
    units_valid: int = Field(ge=0)
    shelves: list[str]
    n_gcms: int = Field(ge=0)
    n_gcms_planned: int = Field(ge=0)
    ls: dict[str, Interval]                # 결과 → 최소제곱 평균(log)
    contrast_vs_control: dict[str, Interval]
    plant_level: dict                      # 식물 단위 참고 구간(가반복 경고)
    aroma_distance: Interval | None
    fresh_weight: Interval | None
    intensity_ratio: Interval | None
    desirability: float | None
    acceptance: AcceptanceStatus
    acceptance_trace: list[str]
    effect_judgment: EffectJudgment | None
    effect_trace: list[str]
    hold_reason: str | None = None


class RoundReport(_M):
    """INTERPRETATION v(k) 보고서(`d/round{k}/report.json`). acceptance·comparison은 승인과 함께 동결한다."""
    report_id: str                         # RPT-R{k}-001
    round_no: int = Field(ge=2)
    design_id: str
    units: list[UnitSummary]
    variance: dict[str, VarianceEstimate]
    arms: list[ArmRoundResult]
    effects: list[RoundEffect]
    comparison: list[RoundComparison]
    round_outcome: Literal["IMPROVED", "NOT_IMPROVED", "HELD"]
    ledger_scoring: list[dict]
    expectation_scoring: list[dict]
    interaction_check: dict | None
    distance_dominance: float | None
    data_lock_ids: list[str]
    ledger_check: dict
    warnings: list[str]
    method_trace: list[str]
    # 새 경로(PAIRED_COMBO)만: 누적 판정(정보용), 합친 기준 자료 구성, 가법 대비, M_P 추적. 옛 경로는 None이고
    # 직렬화에서 빠진다(옛 보고서 해시가 그대로다)
    combo: dict | None = None
    is_example: bool = True

    @model_serializer(mode="wrap")
    def _omit_empty_combo(self, handler):
        d = handler(self)
        if isinstance(d, dict) and self.combo is None:
            d.pop("combo", None)
        return d


class RoundJudgmentRecord(_M):
    """에이전트3 판정 기록 초안(검증 뒤). 판정·합격·비교 값은 Python 값과 같아야 한다."""
    arm_id: str
    treatment_id: str
    judgment: EffectJudgment
    acceptance_status: AcceptanceStatus
    comparison: ComparisonResult | None
    evidence: list[str]
    counter_evidence: list[str]
    feedback_to_agent2: Literal["KEEP", "REVERT", "CHECK_MORE"]
    statement: str
    cited_numbers: list[str] = []


class HandoffE(_M):
    """E 단계로 넘기는 것(`d/handoff_e.json`, 설계 8.7절)."""
    finalist_id: str
    finalist_setpoints: dict[str, float]
    control_setpoints: dict[str, float]
    history: list[AcceptanceEntry]
    model_version: str | None
    predictions_draft: list[dict]
    measured_treatments: list[TreatmentRecord]
    validity_inputs: dict
    stop_eval_hash: str
    interpretation_chain: list[str]
    limitations: list[str]
    is_example: bool = True


# ---------------------------------------------------------------- 새 경로(PAIRED_COMBO): 작기 단위 조합 토의 반복
# 명세 docs/decisions/stage_d_paired_combo.md. 옛 CROSSOVER 경로는 아래 모델을 쓰지 않는다.
# 작기·선반(공간) 차이는 보정하지 않고 경고도 내지 않는다(사용자 가정 B6).

class TrayAssignment(_M):
    """NEXT_ROUND 검수지 `edits.tray_assignment`의 트레이 하나(명세 6장 3번). 연구원이 고르거나 Python 기본 쌍이 채운다.

    source: RANK(순위표 후보, ref = 후보 ID), AGENT2(에이전트2 쌍 초안, ref = 쌍 ID), REGROW(확정 후보 다시 재배,
    ref = 처리 ID), CTL(대조), INCUMBENT(현 최적 다시 재배, ref = 처리 ID). shelf_id가 None이면 정렬된 선반 순서로 채운다."""
    shelf_id: str | None = None
    source: Literal["RANK", "AGENT2", "REGROW", "CTL", "INCUMBENT"]
    ref: str | None = None
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def _ref(self) -> "TrayAssignment":
        if self.source in ("RANK", "AGENT2") and not self.ref:
            raise ValueError(f"트레이 출처 {self.source}에는 ref(후보 ID 또는 쌍 ID)가 필요하다")
        if self.source == "CTL" and self.ref is not None:
            raise ValueError("대조(CTL) 트레이에는 ref를 주지 않는다")
        return self


class IncludeFactor(_M):
    """토의 입력: 요인 표에 더할 요인(C UNDETERMINED 요인, [결정 P3])."""
    factor_code: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class FixFactor(_M):
    """토의 입력: 조합 열거에서 켜짐(on=True) 또는 꺼짐(on=False)으로 고정할 요인."""
    factor_code: str = Field(min_length=1)
    on: bool
    reason: str = Field(min_length=1)


class AddInteraction(_M):
    """토의 입력: 예측 모형 M_A에 더할 두 요인의 상호작용 열(연구원 승인)."""
    factors: list[str] = Field(min_length=2, max_length=2)
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def _distinct(self) -> "AddInteraction":
        if self.factors[0] == self.factors[1]:
            raise ValueError("상호작용은 서로 다른 두 요인이어야 한다")
        return self


class DiscussionInput(_M):
    """토의 회차 입력(`d/round{k}/discussion/input.json`, 명세 6장 2번). 연구원 메모는 지시가 아니라 참고 데이터다."""
    notes: str = ""
    include_factors: list[IncludeFactor] = []
    fix_factors: list[FixFactor] = []
    add_interaction: list[AddInteraction] = []

    @model_validator(mode="after")
    def _unique(self) -> "DiscussionInput":
        fixed = [f.factor_code for f in self.fix_factors]
        if len(set(fixed)) != len(fixed):
            raise ValueError("같은 요인을 두 번 고정했다")
        inc = [f.factor_code for f in self.include_factors]
        if len(set(inc)) != len(inc):
            raise ValueError("같은 요인을 두 번 더했다")
        pairs = [tuple(sorted(a.factors)) for a in self.add_interaction]
        if len(set(pairs)) != len(pairs):
            raise ValueError("같은 상호작용을 두 번 더했다")
        return self


class ReferenceEntry(_M):
    """합친 기준 자료 구성 한 줄(명세 3장). run_no 0은 0차수 트레이다."""
    run_no: int = Field(ge=0)
    shelf_id: str
    n_plants: int = Field(ge=0)
    lock_id: str | None = None


class ReferenceComposition(_M):
    """합친 기준 자료 구성과 해시(`next_round.json`에 남기고 DESIGN 승인 때 동결한다). 해시는 `stage_d.combo`가 만든다."""
    entries: list[ReferenceEntry]
    hash: str

    @model_validator(mode="after")
    def _unique(self) -> "ReferenceComposition":
        keys = [(e.run_no, e.shelf_id) for e in self.entries]
        if len(set(keys)) != len(keys):
            raise ValueError("합친 기준 자료 구성에 같은 작기·선반이 두 번 있다")
        return self


class ComboFactor(_M):
    """조합 요인 표 한 줄(명세 5장). C_TESTED 수준([결정 P4])에서 요인은 켜짐(tested_value)/꺼짐(control_value)이다.
    c_desirability_gain = C 보고서의 바람직도 차이(처리 − 대조군, 계산할 수 없으면 None)."""
    factor_code: str
    condition_id: str
    setpoint_key: str
    unit: str
    control_value: float
    tested_value: float
    origin: Literal["C_POSITIVE", "C_UNDETERMINED"]
    include_reason: str | None = None
    room_level: bool = False
    treatment_id: str | None = None        # 그 C 조건의 처리 ID(등록부를 받으면 채운다)
    c_desirability_gain: float | None = None


class ComboCandidate(_M):
    """조합 후보 하나(명세 5장). 하드 필터에 걸리면 filtered_reason만 채우고 점수는 None이다.
    pred_delta_d = 현 최적 대비 예측 바람직도 차이 평균, p_better = P(ΔD > 0)(동률 표본은 반씩),
    pred_sd = 판정 결과별 예측 log sd의 최댓값(정보 쪽 정렬 기준)."""
    candidate_id: str
    factors_on: list[str]
    setpoints: dict[str, float]
    p_meet: float | None = Field(default=None, ge=0, le=1)
    pred_delta_d: float | None = None
    p_better: float | None = Field(default=None, ge=0, le=1)
    pred_sd: float | None = Field(default=None, ge=0)
    pred: dict = {}
    filtered_reason: str | None = None


class ComboStopEvaluation(_M):
    """새 경로 정지 규칙 평가(명세 8장). 권고는 기본값일 뿐이고 연구원이 다르게 고르면 사유가 override로 남는다."""
    recommendation: MetaOption | None      # BLOCKED면 None
    reason_code: str
    target_treatment: str | None = None
    allowed_options: list[MetaOption]
    eligible: list[str]
    incumbent_id: str | None
    settings: dict[str, dict]
    rules: list[dict]
    requires_ack: list[str] = []
    trace: list[str] = []
    is_example: bool = True


class ComboRoundProposal(_M):
    """새 경로 NEXT_ROUND v(k) 산출물(`d/round{k}/next_round.json`, 명세 6장). 옛 `NextRoundProposal`과 파일 이름이
    같고 C 설계 layout으로 구분한다. 판정·후보·순위·정지 권고·기본 트레이 쌍은 모두 Python이 계산한 값이다.

    - discussion: 토의 회차 {revision(회차 번호), revise(--revise로 만들었는가), input(DiscussionInput),
      input_hash, cumulative(앞 차수 승인분을 합친 include_factors·add_interaction), notes_note}
    - reference: 합친 기준 자료 구성과 해시(DESIGN 승인 때 동결한다)
    - acceptance_history: 작기별 판정(C 작기 판정 + 승인한 D 차수 판정). 확정 자격은 이것만으로 센다
    - cumulative: 모든 작기를 합친 누적 판정(정보용) {처리 ID: {acceptance, desirability, ...}}
    - default_pairs: 메타 옵션별 Python 기본 트레이 쌍("CONTINUE", "CONFIRM_ROUND:<처리 ID>")과 그 처리 칸(pair_arms).
      기본 쌍의 새 처리는 이 산출물을 만들 때 처리 등록부에 등록한다(DESIGN 단계에서 등록하지 않는다)
    - approved_assignment·approved_arms: 연구원이 검수지 edits.tray_assignment로 바꾼 트레이(승인 반영 때 채운다)
    """
    proposal_id: str
    round_no: int = Field(ge=2)
    path: Literal["PAIRED_COMBO"] = "PAIRED_COMBO"
    d_input_hash: str
    discussion: dict
    factors: list[ComboFactor]
    excluded_factors: list[dict] = []
    search_space: SearchSpace | None
    reference: ReferenceComposition
    treatments_hash: str
    acceptance_history: list[AcceptanceEntry]
    cumulative: dict = {}
    incumbent: dict
    stop_eval: ComboStopEvaluation
    gates: dict
    budget: dict
    enumeration: dict = {}
    candidates: list[ComboCandidate] = []
    ranking: dict[str, list[str]] = {}
    additive: dict = {}
    additivity: list[dict] = []
    ledger_summary: dict = {}
    agent3_feedback: dict = {}
    agent2_pairs: list[dict] = []
    agent2_note_reply: str | None = None
    agent2_check: dict = {}
    expected: list[RoundExpectation] = []
    default_pairs: dict[str, list[TrayAssignment]] = {}
    pair_arms: dict[str, list[RoundArm]] = {}
    approved_assignment: list[TrayAssignment] | None = None
    approved_arms: list[RoundArm] | None = None
    trace: list[str] = []
    is_example: bool = True
