"""문헌 계약 (명세 0.5.4, 6.3).

- `CriterionAnswer`: 에이전트1의 질문표 답 하나. 명세 AG29의 9개 필드에 더해
  `item`(성분별·처리 수준별 답을 가르는 하위 키)과 인용 검증 결과 필드를 둔다.
  `item`은 명세와 다른 점이다(docs/decisions/lab_workflow_stages.md 8장).
- `ExperimentRecord`: 분석 단위(독립 실험). `publication_key`는 명세의 `study_key`.
- 판정 결과(포함·제외, 위험, 확실성, 거리)는 결정론 규칙표만 채운다.
"""
from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class QuoteStatus(StrEnum):
    VERIFIED = "VERIFIED"            # 저장된 원문에서 인용문 확인
    NOT_FOUND = "NOT_FOUND"          # 인용문 불일치 → 답 무효
    NOT_REQUIRED = "NOT_REQUIRED"    # "원문에 서술 없음" 답
    UNVERIFIED = "UNVERIFIED"        # 원문 없음


class AnswerItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    factor: str | None = None
    level: str | None = None
    outcome: str | None = None
    role: str | None = None          # CONTROL / TREATMENT
    basis: str | None = None         # FW / DW / PER_PLANT / PER_AREA
    param: str | None = None         # 예: PPFD, PHOTOPERIOD

    def key(self) -> tuple:
        return (self.factor, self.level, self.outcome, self.role, self.basis, self.param)


class CriterionAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experiment_id: str
    question_id: str
    answer: str | None = None        # 선택지 코드 또는 목록 항목
    value: float | str | None = None
    unit: str | None = None
    quote: str | None = None
    location: str | None = None      # 예: "p.4, Table 2"
    unclear_kind: Literal["NOT_STATED", "AMBIGUOUS"] | None = None
    catalog_version: str
    item: AnswerItem | None = None
    # 결정론 검증 결과 (코드가 채운다)
    quote_status: QuoteStatus = QuoteStatus.UNVERIFIED
    found_pages: list[int] = []
    valid: bool = True
    invalid_reason: str | None = None
    edited_by_researcher: bool = False


class Publication(BaseModel):
    model_config = ConfigDict(extra="forbid")
    publication_key: str             # 정규화한 DOI, 없으면 서지 ID (코드가 만든다)
    title: str
    abstract: str | None = None
    doi: str | None = None
    year: int | None = None
    venue: str | None = None
    authors: list[str] = []
    affiliations: list[str] = []
    url: str | None = None           # 연구원에게 보이는 논문 링크
    oa_pdf_url: str | None = None
    source_db: list[str] = []        # OpenAlex / PubMed / EuropePMC / MANUAL
    retraction_status: Literal["NONE", "RETRACTED", "CORRECTED", "NOT_CHECKED"] = "NOT_CHECKED"
    fixture: bool = False            # 테스트 픽스처(가짜 논문)


class ScreeningDecision(StrEnum):
    INCLUDE = "INCLUDE"
    TAG_REFERENCE = "TAG_REFERENCE"
    TAG_CITATION_TRACE = "TAG_CITATION_TRACE"
    EXCLUDE = "EXCLUDE"


class ScreeningResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    publication_key: str
    decision: ScreeningDecision
    reasons: list[str]
    tags: list[str] = []
    rule_version: str
    catalog_version: str


class ExperimentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    experiment_id: str
    publication_key: str
    label: str                       # 논문 안 실험 이름(에이전트1이 붙인 이름)
    group_id: str | None = None
    duplicate_of: str | None = None
    catalog_version: str
    rule_version: str


class DataLayer(StrEnum):
    NUMERIC_DISPERSION = "NUMERIC_DISPERSION"
    NUMERIC = "NUMERIC"
    DIRECTION = "DIRECTION"
    NONE = "NONE"


class Certainty(StrEnum):
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    VERY_LOW = "VERY_LOW"


CERTAINTY_ORDER = [Certainty.HIGH, Certainty.MODERATE, Certainty.LOW, Certainty.VERY_LOW]


class ExperimentAssessment(BaseModel):
    """규칙표가 실험 하나에 대해 계산한 것."""
    model_config = ConfigDict(extra="forbid")
    experiment_id: str
    study_type: str
    layer: DataLayer
    chemotype: str                   # V3 결과. 불명확이면 "UNCLEAR"
    chemotype_estimated: bool = False
    species_class: Literal["REFERENCE", "OTHER_IN_GENUS", "OUTSIDE", "UNCLEAR"]
    risk_by_question: dict[str, str]
    risk: Literal["LOW", "CONCERN", "HIGH"]
    risk_trace: list[str]
    transfer_weight: float
    stage: str
    pre_harvest_short: bool = False
    tags: list[str] = []


class EvidenceCell(BaseModel):
    """실험 하나의 요인·결과 효과 (규칙표 출력)."""
    model_config = ConfigDict(extra="forbid")
    cell_id: str                     # LIT:<실험 ID>:<번호>
    experiment_id: str
    group_id: str | None
    factor: str
    outcome: str
    treatment_level: str | None
    control_level: str | None
    level_range: tuple[float, float] | None
    level_unit: str | None
    layer: DataLayer
    lnrr: float | None
    var: float | None
    direction: Literal["UP", "DOWN", "NONE"]
    distance: int | None = None
    quote_status: QuoteStatus
    answer_refs: list[str]           # 이 셀이 쓴 답의 위치(질문 ID@item)


class EvidenceBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bundle_id: str
    factor: str
    outcome: str
    chemotype: str
    outcome_definition: str
    stage: str
    cell_ids: list[str]
    experiment_ids: list[str]
    group_ids: list[str]
    pooled_lnrr: float | None
    pooled_ci95: tuple[float, float] | None
    direction: Literal["UP", "DOWN", "NONE"]
    certainty: Certainty
    certainty_trace: list[str]
    flags: list[str] = []
    distances: dict[str, int]
