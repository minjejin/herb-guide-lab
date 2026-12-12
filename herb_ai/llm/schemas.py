"""에이전트1 출력 스키마 (명세 7.1 `ScreeningDraft`·`ExtractionDraft`, v1.4 답 레코드 형식).

답만 담는다. 포함·제외, 확실성, 위험, 연구 그룹, 버전, 실험 ID, 출판물 키 필드는 없다.
그런 키가 응답에 있으면 `extra="forbid"`로 거부된다(명세 7.2 2번).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

FORBIDDEN_FIELD_NAMES = frozenset({
    "approved", "approval", "execute", "command", "setpoint", "risk_level", "support_grade", "verdict",
    "rank", "priority", "exclude", "hold", "origin", "rule_id", "flag_id", "study_key", "ack",
    "acknowledged", "acknowledged_by", "adopted",
    # v1.4 답 레코드 스키마에 두지 않는 이름 (명세 7.2 2번, A 단계에서 금지 필드로 확정)
    "include", "certainty", "group_id", "catalog_version", "rule_version", "experiment_id",
    "publication_key", "decision",
})


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# 모든 키를 "필수, null 허용"으로 둔다. 기본값이 있으면 구조화 출력에서 선택 키가 되어
# 모델이 키를 빼먹는 일이 실제 API 시험에서 확인되었다(2026-12-11, item.outcome 누락).
class AnswerItemOut(_Strict):
    factor: str | None
    level: str | None
    outcome: str | None
    role: Literal["CONTROL", "TREATMENT"] | None
    basis: Literal["FW", "DW", "PER_PLANT", "PER_AREA"] | None
    param: str | None


class AnswerOut(_Strict):
    question_id: str
    answer: str | None
    value: float | str | None
    unit: str | None
    item: AnswerItemOut | None
    quote: str | None
    location: str | None
    unclear_kind: Literal["NOT_STATED", "AMBIGUOUS"] | None


_ANSWER_KEYS = ("answer", "value", "unit", "item", "quote", "location", "unclear_kind")
_ITEM_KEYS = ("factor", "level", "outcome", "role", "basis", "param")


def complete_draft(draft: dict) -> dict:
    """빠진 키를 null로 채운다(모의 픽스처·연구원 작성 초안용). 모르는 키는 그대로 두어 스키마가 거부하게 한다."""
    def fix(a: dict) -> dict:
        a = {**{k: None for k in _ANSWER_KEYS}, **a}
        if isinstance(a.get("item"), dict):
            a["item"] = {**{k: None for k in _ITEM_KEYS}, **a["item"]}
        return a
    d = dict(draft)
    if "answers" in d:
        d["answers"] = [fix(a) for a in d["answers"]]
    if "publication_answers" in d:
        d["publication_answers"] = [fix(a) for a in d["publication_answers"]]
    if "experiments" in d:
        d["experiments"] = [{**e, "answers": [fix(a) for a in e["answers"]]} for e in d["experiments"]]
    return d


class ScreeningDraft(_Strict):
    answers: list[AnswerOut]


class ExperimentOut(_Strict):
    label: str
    answers: list[AnswerOut]


class ExtractionDraft(_Strict):
    publication_answers: list[AnswerOut]
    experiments: list[ExperimentOut]


class InterpretationSentence(_Strict):
    sentence_id: str
    text: str
    cited_ids: list[str]             # 입력 숫자 표의 ID만 인용한다


class InterpretationDraft(_Strict):
    """에이전트3 해석문 초안(B 단계 8번). 판정·결정 필드가 없다. 숫자는 숫자 표에서만 가져온다."""
    sentences: list[InterpretationSentence]
    limitations: list[InterpretationSentence]


class FactorProposalOut(_Strict):
    """에이전트1 요인 후보(C 단계 9번). 범위·크기·수준 같은 수치 필드가 없다(명세 0.3.6)."""
    factor_code: str
    direction: Literal["INCREASE", "DECREASE"]
    bundle_ids: list[str]
    rationale: str


class FactorProposalDraft(_Strict):
    proposals: list[FactorProposalOut]


class ModificationOut(_Strict):
    """에이전트2 처리 조건 수정안. 수치는 value로 낸다(setpoint·command 필드 없음, 명세 7.2)."""
    condition_id: str
    value: float
    unit: str
    evidence_ids: list[str]
    rationale: str


class ExpectationOut(_Strict):
    condition_id: str
    outcome: str
    direction: Literal["UP", "DOWN", "NONE"]
    magnitude_pct: float | None
    evidence_ids: list[str]
    rationale: str


class Agent2Draft(_Strict):
    modifications: list[ModificationOut]
    expected: list[ExpectationOut]


class JudgmentOut(_Strict):
    condition_id: str
    judgment: Literal["POSITIVE", "NEGATIVE", "UNDETERMINED"]
    evidence: list[str]
    counter_evidence: list[str]
    feedback_to_agent2: Literal["KEEP", "REVERT", "CHECK_MORE"]
    statement: str
    cited_numbers: list[str]


class JudgmentDraft(_Strict):
    records: list[JudgmentOut]


SCHEMAS = {"screen": ScreeningDraft, "extract": ExtractionDraft, "draft_interpretation": InterpretationDraft,
           "propose_factors": FactorProposalDraft, "propose_modification": Agent2Draft,
           "draft_judgment": JudgmentDraft}


def schema_field_names(model: type[BaseModel]) -> set[str]:
    names = set()
    for name, f in model.model_fields.items():
        names.add(name)
        ann = f.annotation
        for sub in getattr(ann, "__args__", ()) + (ann,):
            if isinstance(sub, type) and issubclass(sub, BaseModel):
                names |= schema_field_names(sub)
            for subsub in getattr(sub, "__args__", ()):
                if isinstance(subsub, type) and issubclass(subsub, BaseModel):
                    names |= schema_field_names(subsub)
    return names
