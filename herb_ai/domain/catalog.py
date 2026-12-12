"""질문 카탈로그와 작물 프로파일 모델 (명세 0.5 AG29·AG30).

질문, 선택지, 용어 목록, 종·화학형 목록, 목표·주의 성분, 규칙표 값은 모두 **데이터**다.
이 모듈은 그 데이터의 모양만 정하고, 작물명·성분명을 담지 않는다.
규칙표 값은 모두 예시값이다(시범 운영 뒤 조정).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Phase = Literal["SCREEN", "CHEMOTYPE", "EXTRACT"]
QuestionKind = Literal["CHOICE", "VALUE", "LIST"]
ItemKey = Literal["factor", "level", "outcome", "role", "basis", "param"]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    phases: list[Phase]
    kind: QuestionKind
    text: str
    choices: list[str] = []
    term_list: str | None = None          # LIST 질문이 고르는 용어 목록 이름
    multi_item: bool = False              # 실험 하나에 답이 여러 개(성분별, 처리 수준별)
    item_keys: list[ItemKey] = []
    numeric: bool = False                 # value가 수여야 하고 인용문 안에 있어야 한다
    level: Literal["PUBLICATION", "EXPERIMENT"] = "EXPERIMENT"
    decision_relevant: bool = False       # 묶음·등급을 바꾸는 질문(이중 추출 대상)


class CompoundEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    names: list[str]
    ko_name: str                          # 화학형 이름에 쓴다: 1위 성분형 "<ko_name>형", 혼합형 "<1위>-<2위>형"


class CautionCompound(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    exception_chemotypes: list[str] = []  # 이 화학형 묶음에서는 주의 성분이 아니다


class TransferRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facility: list[str]                   # S9 답
    medium: list[str] | None = None       # S8 답. None이면 아무 배지
    weight: float


class FeasibilityRules(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rf1_lod_multiple: float               # 예시 10
    below_lod_relative_pct: float         # 문헌에 LOD가 없을 때 LOD로 보는 상대 함량(%) 예시 0.1
    cap_log_ratio: float                  # 합산 이동 상한(배) 예시 4
    rf2_missing_share: float              # 예시 0.5
    rf3_partial_share: float              # 예시 0.5
    lod_replacement_factor: float         # 예시 0.5
    usable_certainty: list[str]           # 이동 구간에 쓰는 확실성


class CertaintyRules(BaseModel):
    model_config = ConfigDict(extra="forbid")
    few_experiments_max: int              # 이 수 이하이면 한 단계 낮춤 (예시 2)
    inconsistency_share: float            # 반대 방향 비율이 이 값 이상이면 낮춤 (예시 1/3)
    upgrade_min_groups: int               # 서로 다른 연구 그룹 수 (예시 2)
    null_effect_abs_lnrr: float           # 이 값 미만의 |lnRR|은 방향 없음으로 본다 (예시)


class RuleTable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_version: str
    screen_exclude: list[dict]            # {"q","a","reason"}
    study_type_question: str
    study_type_map: dict[str, str]        # 답 → INCLUDE / TAG_REFERENCE / TAG_CITATION_TRACE
    scope_tags: list[dict]                # {"q","a","tag"}
    v3_ratio: float                       # 예시 2.0
    risk: dict[str, dict[str, str]]       # 질문 → 답 → LOW/CONCERN/HIGH
    risk_only_if: dict[str, dict[str, list[str]]] = {}  # 질문 → {조건 질문: 허용 답}
    r1_mitigation: dict                   # {"question","if_all":{"R6":"YES","R6b":"YES"},"to":"CONCERN"}
    certainty: CertaintyRules
    transfer_weights: list[TransferRule]
    transfer_weight_default: float
    feasibility: FeasibilityRules
    flowering_split_question: str         # V13
    stage_question: str                   # S7
    outcome_definition_questions: list[str]  # O2, O3, O4, O6
    other_side_question: str              # O8
    other_side_flag_answers: list[str]


class CriteriaCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")
    catalog_id: str
    version: str
    is_example: bool = True
    note: str
    genus: str
    reference_species: str
    other_species: list[str]
    questions: list[Question]
    terms: dict[str, list[str]]
    compounds: list[CompoundEntry]
    target_compounds: list[str]
    caution_compounds: list[CautionCompound]
    growth_outcomes: list[str]
    search_terms: dict[str, list[str]]
    rules: RuleTable

    @model_validator(mode="after")
    def _check(self) -> "CriteriaCatalog":
        ids = [q.id for q in self.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("질문 ID가 겹친다")
        for q in self.questions:
            if q.kind == "CHOICE" and not q.choices:
                raise ValueError(f"{q.id}: 선택 질문에 선택지가 없다")
            if q.kind == "LIST" and q.term_list not in self.terms and q.term_list != "compounds":
                raise ValueError(f"{q.id}: 용어 목록 {q.term_list}이 없다")
        cids = {c.id for c in self.compounds}
        for c in self.target_compounds + [c.id for c in self.caution_compounds]:
            if c not in cids:
                raise ValueError(f"성분 사전에 없는 성분: {c}")
        return self

    def question(self, qid: str) -> Question | None:
        return next((q for q in self.questions if q.id == qid), None)

    def questions_for(self, phase: Phase) -> list[Question]:
        return [q for q in self.questions if phase in q.phases]

    def compound_by_name(self, name: str) -> CompoundEntry | None:
        n = name.strip().casefold()
        for c in self.compounds:
            if n == c.id.casefold() or n in (x.casefold() for x in c.names):
                return c
        return None

    def aroma_outcomes(self) -> set[str]:
        return {c.id for c in self.compounds} | set(self.terms.get("aroma_outcomes", []))


class CropProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    crop_profile_id: str
    display_name: str
    species: str
    criteria_catalog_id: str
    known_cultivar_chemotypes: dict[str, str] = Field(
        default_factory=dict,
        description="품종명 → 알려진 화학형(추정). 성분 데이터가 없을 때만 '추정' 표시로 쓴다. 예시값")
    is_example: bool = True
