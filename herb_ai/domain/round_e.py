"""E 단계(확인 재배, 합격 판정과 생장 가이드·보고서, 지식 DB) 계약. 단계안 3장 E 16~18번,
구현 결정 docs/decisions/stage_e_paired.md(부록 B 사용자 진행 방식과 D 새 경로 PAIRED_COMBO에 맞춘 판).

- 모든 클래스는 `extra="forbid"`, `allow_inf_nan=False`다.
- 계수·임계값·인원·횟수는 모두 **예시값**이다. 예시값을 담는 클래스에는 `is_example=True`를 둔다.
- E 운영 결정 E1~E5(연구원 확정 2026-12-14, E4-a와 E1-b-cap만 임시 결정) 값은 `EProvisional` 한 곳에만 둔다(코드에 같은 값을 따로 두지 않는다).
- 작기·선반(공간) 차이는 보정하지 않고 그에 관한 경고 필드도 두지 않는다(사용자 가정 B6).
- 결과 이름은 목적 양식의 목표 성분 ID와 D 결과 상수만 쓴다. 작물명·성분명은 코드에 두지 않는다.
- 이 모듈은 계약만 둔다. 계산은 `herb_ai/stage_e/`의 결정론 모듈이 한다.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


# ---------------------------------------------------------------- 운영 결정(E4-a만 연구원 확인 전)

class EProvisional(_M):
    """E 단계 운영 결정 E1~E5. E4-a와 E1-b-cap만 연구원 확인 전 임시 결정이고 나머지는 연구원 확정(2026-12-14)이다.
    이 클래스 한 곳에서만 읽는다(클래스 이름은 옛 파일과 호환하려고 그대로 둔다).

    - e_run_layout: [결정 E1] 연구원 확정(2026-12-14). 확인 재배 작기 구성.
      CFM_PLUS_CTL = 작기 1회 {확정 조합 트레이, 관행 대조 트레이}(기본), CFM_TWO_TRAYS = 작기 1회 확정 조합 두 트레이,
      CROSSOVER_2 = 교차 2작기(이름만 예약, 구현하지 않음. design에서 거부한다).
    - reference_includes_e_control: [결정 E1-a] 연구원 확정(2026-12-14). E 대조 트레이를 판정 기준 자료에 넣는가.
      False면 기준 자료는 D 인계 구성 그대로이고 E 대조 트레이는 따로(E_CTL) 숫자만 보고한다.
    - regrow_on_hold: [결정 E1-b] 연구원 확정(2026-12-14). E 판정이 보류(HELD)로 끝나면 다시 기르는가.
      RESEARCHER_CHOICE(기본) = 연구원이 GUIDE_RELEASE에서 "보고서만"(REPORT_ONLY) 또는 "다시 기름"(REGROW, 사유 필수)을
      고른다. 다시 기르면 같은 구성(처리 칸·설정값·동결 기준 자료)으로 E 작기를 하나 더 기르고 **모든 E 작기를 합쳐** 판정한다.
      NONE = 늘 보고서만(옛 E 입력 파일이 그대로 읽히도록 남긴다).
    - regrow_max_e_runs: [임시 결정 E1-b-cap] 연구원 확인 전. 다시 기르기를 거듭할 때 E 작기 수 상한(첫 작기 포함, 예시값 3).
      상한에 이르면 REGROW를 고를 수 없다(보고서만).
    - sensory_role: [결정 E2] 연구원 확정(2026-12-14). FOLLOW_FORM = 목적 양식 sensory_required가 True면 관문, False면 정보.
      GATE = 늘 관문, INFO = 늘 정보. 관능은 늘 실시·기록한다.
    - sensory_quality_margin·sensory_offflavor_margin·sensory_ci·sensory_min_panelists: [결정 E2] 연구원 확정(2026-12-14).
      관문 판정 = 같은 작기 확정 조합 대 대조의 패널원 짝 차이 비열등(품질 점수 차 구간 하한 ≥ 품질 여유,
      이취 점수 차 구간 상한 ≤ 이취 여유, 패널원 수 ≥ 최소). 모두 예시값이다.
    - final_rule: [결정 E3] 연구원 확정(2026-12-14). E_RUN_ONLY = E 작기 판정만으로 확정(기본),
      E_RUN_AND_CUMULATIVE = E 작기 판정과 누적 판정(D·E 트레이 합동, 정보용 판정) 모두 MEETS.
      CUMULATIVE(누적만)는 E 작기 자료만으로 확정한다는 원칙과 맞지 않아 구현하지 않는다(design에서 거부).
    - count_d_runs_toward_required: [결정 E3-a] 연구원 확정(2026-12-14). 목적 양식 rounds_meeting_required를
      "D 작기별 충족 횟수 + E 작기 1"로 센다(True). False면 E 작기 하나만 센다.
    - guide_format: [결정 E4] 연구원 확정(2026-12-14). JSON_MARKDOWN = 생장 가이드 JSON 원본 + Python 결정론 Markdown 표 +
      에이전트3 S14 보고서·S15 설명문(PDF 없음).
    - guide_status_rule: [임시 결정 E4-a] 연구원 확인 전. CSV_ONLY_DELIVERABLE = 가상 재배 시설 자료가 섞이거나 예시
      계수가 들어가면 늘 TEST_ONLY. 실측 CSV만이고 예시값이 없을 때만 DELIVERABLE 후보다.
    - guide_release_approvers: [결정 E5] 연구원 확정(2026-12-14). GUIDE_RELEASE 승인자 수(1만 구현).
    """
    e_run_layout: Literal["CFM_PLUS_CTL", "CFM_TWO_TRAYS", "CROSSOVER_2"] = "CFM_PLUS_CTL"   # [결정 E1]
    reference_includes_e_control: bool = False                                              # [결정 E1-a]
    regrow_on_hold: Literal["NONE", "RESEARCHER_CHOICE"] = "RESEARCHER_CHOICE"               # [결정 E1-b]
    regrow_max_e_runs: int = Field(default=3, ge=2)                                          # [임시 결정 E1-b-cap] 예시
    sensory_role: Literal["FOLLOW_FORM", "GATE", "INFO"] = "FOLLOW_FORM"                     # [결정 E2]
    sensory_quality_margin: float = -1.0                                                     # [결정 E2] 예시
    sensory_offflavor_margin: float = 1.0                                                    # [결정 E2] 예시
    sensory_ci: float = Field(default=0.95, gt=0, lt=1)                                      # [결정 E2] 예시
    sensory_min_panelists: int = Field(default=5, ge=2)                                      # [결정 E2] 예시
    final_rule: Literal["E_RUN_ONLY", "E_RUN_AND_CUMULATIVE", "CUMULATIVE"] = "E_RUN_ONLY"   # [결정 E3]
    count_d_runs_toward_required: bool = True                                                # [결정 E3-a]
    guide_format: Literal["JSON_MARKDOWN"] = "JSON_MARKDOWN"                                 # [결정 E4]
    guide_status_rule: Literal["CSV_ONLY_DELIVERABLE"] = "CSV_ONLY_DELIVERABLE"              # [임시 결정 E4-a]
    guide_release_approvers: int = Field(default=1, ge=1)                                    # [결정 E5]
    is_example: bool = True


# ---------------------------------------------------------------- E 입력

class SensoryProtocol(_M):
    """관능평가 절차(예시값). 점수 척도는 품질(높을수록 좋음)과 이취(높을수록 강함) 두 가지다."""
    score_min: float = 1.0
    score_max: float = 9.0
    plants_per_sample: int = Field(default=2, ge=1)   # 시료 하나를 만드는 식물 수(GC-MS 시료가 아닌 식물에서)
    is_example: bool = True

    @model_validator(mode="after")
    def _scale(self) -> "SensoryProtocol":
        if self.score_min >= self.score_max:
            raise ValueError("관능 점수 하한이 상한보다 작아야 한다")
        return self


class PanelistRegistration(_M):
    """관능 패널원 등록. 이름 대신 연구실 내부 식별자만 쓴다(개인정보를 남기지 않는다)."""
    panelist_id: str = Field(pattern=r"^P[0-9A-Za-z_-]{1,16}$")
    trained: bool = True


class StageEInput(_M):
    """E 단계 입력(`e/e_input.json`). DESIGN v(K+1) 승인 대상이다(해시가 바뀌면 DESIGN 승인이 STALE이 된다).
    cultivation_method는 [결정 E5] 연구원 필수 입력이다(비어 있으면 design이 멈춘다).
    E 기간·보고 기한은 D 입력(e_stage_days, report_days)을 읽기만 한다."""
    project_id: str
    cultivation_method: str | None = None          # 예: 수경, 배지(연구원 입력, 작물·시설 데이터)
    panel: list[PanelistRegistration] = []
    sensory: SensoryProtocol = Field(default_factory=SensoryProtocol)
    provisional: EProvisional = Field(default_factory=EProvisional)
    seed: int = Field(default=20261214, ge=0)
    is_example: bool = True

    @field_validator("panel")
    @classmethod
    def _unique(cls, v: list[PanelistRegistration]) -> list[PanelistRegistration]:
        ids = [p.panelist_id for p in v]
        if len(set(ids)) != len(ids):
            raise ValueError("패널원 ID가 중복되었다")
        return v


# ---------------------------------------------------------------- 관능 자료

SAMPLE_CODE = re.compile(r"^[A-Z0-9]{3,8}$")


class SensoryKey(_M):
    """맹검 부호 → 처리 칸(arm) ID(`e/sensory_key.json`). 부호는 운영체제 난수(secrets)로 만든다.
    설계에는 이 파일의 해시만 둔다. 관능 점수를 받기 전에는 연구원·패널원에게 보이지 않는다."""
    codes: dict[str, str]                           # 부호 → arm_id

    @field_validator("codes")
    @classmethod
    def _codes(cls, v: dict[str, str]) -> dict[str, str]:
        if not v or any(not SAMPLE_CODE.match(c) for c in v):
            raise ValueError("맹검 부호 형식을 확인한다(영대문자·숫자 3~8자)")
        return v


class SensoryScoreRow(_M):
    """관능 점수 CSV 한 줄(열: panelist_id, sample_code, quality_score, offflavor_score, session_date)."""
    panelist_id: str
    sample_code: str
    quality_score: float
    offflavor_score: float
    session_date: str


class Interval(_M):
    mean: float
    lo: float
    hi: float
    df: int | None = None
    level: float


class SensoryResult(_M):
    """관능 분석 결과(`e/sensory_result.json`). status: PASS·NOT_PASS·MISSING(관문), INFO_ONLY·MISSING(정보).
    차이는 패널원별 (확정 조합 점수 − 대조 점수)의 평균과 정확한 t 구간이다."""
    role: Literal["GATE", "INFO"]
    status: Literal["PASS", "NOT_PASS", "MISSING", "INFO_ONLY"]
    noninferior: bool | None = None                  # 자료가 있으면 비열등 기준을 채우는가(정보 역할에도 계산)
    n_panelists: int = 0
    quality_diff: Interval | None = None
    offflavor_diff: Interval | None = None
    per_panelist: list[dict] = []
    data_hash: str | None = None
    evidence_ids: list[str] = []
    reasons: list[str] = []
    margins: dict = {}
    is_example: bool = True


# ---------------------------------------------------------------- 설계·판정·결과

class EDesignExtra(_M):
    """E 설계 부속(`e/e_design.json`). DESIGN v(K+1) 승인 대상이다."""
    round_no: int = Field(ge=2)                      # K(D가 FINALIZE한 차수)
    design_id: str
    run_no: int
    shelf_arms: dict[str, str]
    cfm_arm: str
    ctl_arm: str | None
    finalist_id: str
    finalist_setpoints_hash: str
    handoff_hash: str
    e_input_hash: str
    reference_composition: dict
    reference_hash: str
    reference_includes_e_control: bool
    sensory_key_hash: str
    sensory_codes: list[str]
    sensory_gate: bool                               # 관능이 관문인가(E2를 목적 양식과 함께 푼 값)
    provisional: dict
    cultivation_method: str
    d_meet_rounds: list[int] = []
    rounds_meeting_required: int
    e_stage_days: int
    report_days: int
    design_hash: str
    # [결정 E1-b] 연구원 확정(2026-12-14): 몇 번째 E 작기인가(1 = 첫 작기). 2 이상이면 앞 E 작기의 GUIDE_RELEASE REGROW
    # 승인 ID와 앞 E 작기들의 작기 번호(합쳐 판정할 작기)를 둔다
    attempt: int = Field(default=1, ge=1)
    regrow_review_id: str | None = None
    previous_runs: list[int] = []
    is_example: bool = True


class EGateResult(_M):
    """E 작기 계측 판정(`e/gate.json`). 판정 = `stage_d.combo.judge_run`(M_P, 그 작기 트레이 + 동결한 합친 기준 자료).
    E 대조 대 기준 자료 차이는 숫자만 둔다(플래그·보류·문구 없음, 사용자 가정 B6)."""
    run_no: int
    round_no: int
    cfm: dict                                        # ArmRoundResult dump(확정 조합 집단)
    e_control: dict | None                           # ArmRoundResult dump(E 대조 집단, 정보)
    reference: dict | None                           # 기준 자료 판정 요약
    reference_hold: str | None
    reference_hash: str
    reference_ok: bool
    cumulative: dict | None = None                   # 누적 판정(정보, final_rule E_RUN_AND_CUMULATIVE면 조건)
    expected: dict = {}                              # 다음 연구실 작기 80% 예측 구간(확정 조합, 예시)
    e_control_vs_reference: dict = {}                # E 대조 대 기준 자료 lnRR 구간(숫자만)
    method_trace: list[str] = []
    e_runs: list[int] = []                           # 합쳐 판정한 E 작기 번호([결정 E1-b], 작기 하나면 [run_no])
    is_example: bool = True


VerdictOutcome = Literal["E_CONFIRMED", "REPORT_ONLY"]


class EVerdict(_M):
    """종합 판정(`e/verdict.json`, Python). E_CONFIRMED는 conditions가 모두 참일 때만이다(조건부 가이드 없음).
    연구원은 GUIDE_RELEASE에서 낮추기만 할 수 있다(`stage_e.verdict.downgrade_only`)."""
    outcome: VerdictOutcome
    conditions: dict[str, bool]
    reasons: list[str]
    e_acceptance: str
    sensory_status: str
    d_meets_count: int
    rounds_meeting_required: int
    final_rule: str
    n_e_runs: int = 1                                # 합쳐 판정한 E 작기 수([결정 E1-b]). 합친 E 판정도 충족 1회로 센다(E3-a)
    is_example: bool = True


class ReportOnlySummary(_M):
    """보고서만 발행할 때의 요약(`e/guide/report_only.json`). 생장 가이드가 아니다."""
    source: Literal["E_NOT_CONFIRMED", "RESEARCHER_CHOICE"]
    reasons: list[str]
    finalist_id: str
    e_acceptance: str
    sensory_status: str
    conditions: dict[str, bool]
    limitations: list[str]
    note: str
    is_example: bool = True


class GuideReleaseBundle(_M):
    """GUIDE_RELEASE vi 검수 대상 묶음(i번째 E 작기, 첫 작기는 `e/guide/bundle.json`).
    allowed_options에 REGROW가 있으면 [결정 E1-b] 다시 기르기를 고를 수 있다(판정 보류일 때만)."""
    mode: Literal["GUIDE", "REPORT_ONLY"]
    interpretation_review_id: str
    verdict_hash: str
    guide_hash: str | None
    guide_markdown_hash: str | None
    report_only_hash: str | None
    documents: dict                                  # 슬롯 ID → {hash, rendered_hash, self_authored, author, check}
    delivery_status: Literal["TEST_ONLY", "DELIVERABLE"]
    allowed_options: list[str]
    requires_ack: list[str]
    attempt: int = 1
    is_example: bool = True
