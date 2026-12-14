"""에이전트1 출력 스키마 (명세 7.1 `ScreeningDraft`·`ExtractionDraft`, v1.4 답 레코드 형식).

답만 담는다. 포함·제외, 확실성, 위험, 연구 그룹, 버전, 실험 ID, 출판물 키 필드는 없다.
그런 키가 응답에 있으면 `extra="forbid"`로 거부된다(명세 7.2 2번).
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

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


# ---------------------------------------------------------------- D 단계(n차수, 설계 7장)
# 항목의 모든 키는 "필수, null 허용"이다(기본값을 두지 않는다. 위 AnswerItemOut 주석과 같은 이유).
# NaN·무한대는 스키마에서 먼저 막는다(allow_inf_nan=False). null 값의 처리는 grounding의 검증 규칙이 정한다.

class _StrictNum(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


# 수치 필드는 엄격 모드로 받는다: 정수·실수만 받고 true/false, "0.08", "1_8" 같은 문자열은 스키마 오류다
# (느슨한 모드는 true를 1.0으로, "1_8"을 18.0으로 바꿔 받아 설정값 제안으로 통과시켰다, D 검수 2026-12-12)
StrictNumber = Annotated[float, Field(strict=True)]


class RoundModificationOut(_StrictNum):
    """에이전트2 후보 처리 수정안(설계 7.1절). 수치는 value 하나로만 낸다(설정값·명령 필드 없음).
    순번은 목록 순서(M0, M1, …)이고 예상 결과의 for_modifications가 이 순번을 가리킨다."""
    arm_id: str | None
    factor_code: str | None
    value: StrictNumber | None
    unit: str | None
    evidence_ids: list[str] | None
    rationale: str | None


class RoundExpectationOut(_StrictNum):
    """에이전트2 예상 결과(같은 차수 대조군 대비 방향과 크기 %). for_modifications는 전제한 수정안 순번(M0, …)."""
    arm_id: str | None
    outcome: str | None
    direction: Literal["UP", "DOWN", "NONE"] | None
    magnitude_pct: StrictNumber | None
    evidence_ids: list[str] | None
    rationale: str | None
    for_modifications: list[str] | None


class ComboTrayOut(_StrictNum):
    """새 경로(PAIRED_COMBO) 조합 쌍의 트레이 하나: 순위표 후보 ID(candidate_id) 또는 켤 요인 코드 목록(factors_on)
    가운데 하나만 쓴다. 설정값 수치는 내지 않는다(설정값은 Python이 요인 표에서 만든다)."""
    candidate_id: str | None
    factors_on: list[str] | None


class ComboPairOut(_StrictNum):
    """조합 쌍 초안(트레이 두 개, 이유, 근거 ID, 예상 결과). expected의 arm_id는 "T1"·"T2"(trays 순서)이고
    예상은 합친 기준 자료 대비 방향과 크기(%)다. for_modifications는 쓰지 않는다(빈 목록이나 null)."""
    trays: list[ComboTrayOut] | None
    rationale: str | None
    evidence_ids: list[str] | None
    expected: list[RoundExpectationOut] | None


class RoundAgent2Draft(_StrictNum):
    """n차수 에이전트2 초안(슬롯 S18). 옛 경로는 modifications·expected만 쓴다. 새 경로(PAIRED_COMBO)는 조합 쌍
    초안(tray_pairs)과 연구원 메모에 대한 답변(note_reply)을 더한다. 두 필드는 선택이라 옛 응답 형식은 그대로 받는다."""
    modifications: list[RoundModificationOut]
    expected: list[RoundExpectationOut]
    tray_pairs: list[ComboPairOut] | None = None
    note_reply: str | None = None


class RoundJudgmentOut(_StrictNum):
    """에이전트3 차수 판정 기록(설계 7.2절). 판정·합격·비교 값은 Python 값을 옮겨 적기만 한다."""
    arm_id: str | None
    judgment: Literal["POSITIVE", "NEGATIVE", "UNDETERMINED"] | None
    acceptance_status: Literal["MEETS", "BORDERLINE", "FAILS", "HELD"] | None
    comparison: Literal["BETTER", "WORSE", "UNDETERMINED", "HELD"] | None
    evidence: list[str] | None
    counter_evidence: list[str] | None
    feedback_to_agent2: Literal["KEEP", "REVERT", "CHECK_MORE"] | None
    statement: str | None
    cited_numbers: list[str] | None


class RoundJudgmentDraft(_StrictNum):
    records: list[RoundJudgmentOut]


# ---------------------------------------------------------------- E 단계 결과 문서(슬롯 S14·S15)
# 문장에는 숫자를 쓰지 않고 슬롯 참조만 쓴다(검사: herb_ai.reporting.slotcheck). 판정·발행 필드는 없다.

class EDocSectionOut(_StrictNum):
    section_id: str | None
    body: str | None
    cited_ids: list[str] | None


class EDocumentDraft(_StrictNum):
    """에이전트3 결과 문서 초안(S14 확인 재배 결과 보고서, S15 생장 가이드 설명문). 같은 스키마를 쓴다."""
    sections: list[EDocSectionOut]
    open_questions: list[str] | None


SCHEMAS = {"screen": ScreeningDraft, "extract": ExtractionDraft, "draft_interpretation": InterpretationDraft,
           "propose_factors": FactorProposalDraft, "propose_modification": Agent2Draft,
           "draft_judgment": JudgmentDraft, "propose_round_modification": RoundAgent2Draft,
           "draft_round_judgment": RoundJudgmentDraft,
           # 새 경로(PAIRED_COMBO) 조합 쌍 초안: 같은 슬롯(S18), 같은 스키마(새 필드 tray_pairs·note_reply를 쓴다)
           "propose_combo_pairs": RoundAgent2Draft,
           # E 단계 결과 문서(S14 보고서, S15 생장 가이드 설명문): 같은 스키마
           "draft_e_report": EDocumentDraft, "draft_guide_text": EDocumentDraft}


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
