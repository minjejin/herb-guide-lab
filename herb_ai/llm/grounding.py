"""에이전트1 답 검증 (명세 7.6 1~4번 가운데 선별·추출에 해당하는 것).

답 하나씩 검사하고, 걸린 답은 사유와 함께 무효로 둔다(버리지 않고 검수지에 보인다).
1. 질문 ID가 카탈로그·단계에 있는가(V3는 규칙표가 계산하므로 답하면 무효)
2. 선택지·용어 목록 안의 답인가
3. multi_item 질문에 item이 있는가
4. 인용문이 원문에 글자 그대로 있는가(`verify_quote`). 다르면 NOT_FOUND → 무효
5. 수치 질문의 값이 수이고 인용문 안에 있는가(수치 접지)
"""
from __future__ import annotations

from herb_ai.domain.catalog import CriteriaCatalog
from herb_ai.domain.literature import AnswerItem, CriterionAnswer, QuoteStatus
from herb_ai.knowledge.citation import value_in_quote, verify_quote
from herb_ai.llm.schemas import AnswerOut

COMPUTED_BY_RULES = {"V3", "E4"}


def _list_ok(answer: str | None, term_list: str | None, catalog: CriteriaCatalog) -> bool:
    if not answer:
        return False
    if answer.startswith("OTHER:"):
        return True
    if term_list == "compounds":
        return catalog.compound_by_name(answer) is not None
    return answer in catalog.terms.get(term_list or "", [])


def check_answer(out: AnswerOut, *, experiment_id: str, phase: str, catalog: CriteriaCatalog,
                 pages: list[str] | None) -> CriterionAnswer:
    item = AnswerItem(**out.item.model_dump()) if out.item else None
    rec = CriterionAnswer(experiment_id=experiment_id, question_id=out.question_id, answer=out.answer,
                          value=out.value, unit=out.unit, quote=out.quote, location=out.location,
                          unclear_kind=out.unclear_kind, catalog_version=catalog.version, item=item)

    def bad(reason: str, status: QuoteStatus | None = None) -> CriterionAnswer:
        upd = {"valid": False, "invalid_reason": reason}
        if status is not None:
            upd["quote_status"] = status
        return rec.model_copy(update=upd)

    q = catalog.question(out.question_id)
    if out.question_id in COMPUTED_BY_RULES:
        return bad("RULE_COMPUTED_QUESTION")
    if q is None or phase not in q.phases:
        return bad("UNKNOWN_QUESTION")
    unclear = out.answer == "UNCLEAR"
    if unclear and out.unclear_kind is None:
        return bad("UNCLEAR_WITHOUT_KIND")
    if unclear and out.value is not None:
        return bad("UNCLEAR_WITH_VALUE")
    if not unclear:
        if q.kind == "CHOICE" and out.answer not in q.choices:
            return bad("CHOICE_OUT_OF_RANGE")
        if q.kind == "LIST" and not _list_ok(out.answer, q.term_list, catalog):
            return bad("TERM_OUT_OF_LIST")
        if q.multi_item and item is None:
            return bad("ITEM_MISSING")
        if q.multi_item:
            missing = [k for k in q.item_keys if k != "basis" and not getattr(item, k)]
            if missing:
                return bad("ITEM_KEY_MISSING:" + ",".join(missing))
            if item.factor and not (item.factor.startswith("OTHER:") or item.factor in catalog.terms.get("factors", [])):
                return bad("FACTOR_OUT_OF_LIST")
    if unclear and out.unclear_kind == "NOT_STATED" and not out.quote:
        return rec.model_copy(update={"quote_status": QuoteStatus.NOT_REQUIRED})
    status, found = verify_quote(out.quote, pages)
    rec = rec.model_copy(update={"quote_status": status, "found_pages": found})
    if status == QuoteStatus.NOT_FOUND:
        return bad("QUOTE_NOT_FOUND", QuoteStatus.NOT_FOUND)
    if q.numeric and not unclear:
        if not isinstance(out.value, (int, float)):
            return bad("NUMBER_NOT_NUMERIC")
        if not value_in_quote(float(out.value), out.quote or ""):
            return bad("NUMBER_NOT_IN_QUOTE")
    return rec


# ---------------------------------------------------------------- 해석문(에이전트3, B 단계 8번)

import re as _re

from herb_ai.knowledge.citation import numbers_in

VERDICT_LABELS = {"REACHABLE": "가능", "PARTIAL": "부분", "DIFFICULT": "어려움",
                  "INSUFFICIENT_EVIDENCE": "근거 부족", "NOT_ASSESSED": "판정 안 함"}
CAUSAL_WORDS = ("때문", "유발", "증가시킨", "감소시킨", "효과가 있")
_ID_TOKEN = _re.compile(r"[A-Za-z]+[-_]?\d+[\w.-]*|\d+차|\d+번")


def check_interpretation(draft, numbers: dict[str, float], verdict: str, max_removed_share: float = 0.3):
    """문장마다: 인용 ID가 숫자 표에 있는가, 문장의 숫자가 표의 값과 맞는가, 판정 표현이 결정론 판정과 같은가,
    인과 표현이 없는가. 어긴 문장은 버린다(고쳐 쓰지 않는다). 버린 비율이 30%(예시)를 넘거나 한계가 없으면 실패."""
    kept, removed = [], []
    own = VERDICT_LABELS.get(verdict, verdict)
    others = [lab for code, lab in VERDICT_LABELS.items() if code != verdict and lab not in own]
    sentences = list(draft.sentences) + list(draft.limitations)
    ids = [s.sentence_id for s in sentences]
    if len(set(ids)) != len(ids) or any(not i.strip() for i in ids):
        return {"kept": [], "removed": [], "passed": False, "reason": "INVALID_SENTENCE_ID"}
    for s in sentences:
        bad = [i for i in s.cited_ids if i not in numbers]
        cited_values = {numbers[i] for i in s.cited_ids if i in numbers}
        text_wo_ids = _ID_TOKEN.sub(" ", s.text)
        nums = numbers_in(text_wo_ids)
        if bad:
            removed.append((s.sentence_id, f"UNKNOWN_ID:{','.join(bad)}"))
        elif any(n not in cited_values for n in nums):
            removed.append((s.sentence_id, "NUMBER_NOT_IN_TABLE"))
        elif any(code in s.text for code in VERDICT_LABELS if code != verdict) or \
                any(f"판정은 {lab}" in s.text or f"'{lab}'" in s.text for lab in others):
            removed.append((s.sentence_id, "VERDICT_MISMATCH"))
        elif any(w in s.text for w in CAUSAL_WORDS):
            removed.append((s.sentence_id, "CAUSAL_CLAIM"))
        else:
            kept.append(s.sentence_id)
    total = len(draft.sentences) + len(draft.limitations)
    has_limit = any(s.sentence_id in kept for s in draft.limitations)
    passed = total > 0 and has_limit and len(removed) / total <= max_removed_share
    return {"kept": kept, "removed": removed, "passed": passed,
            "reason": None if passed else ("NO_LIMITATION" if not has_limit else "TOO_MANY_REMOVED")}


# ---------------------------------------------------------------- C 단계(요인 후보·수정안·판정 기록)

def check_factor_proposals(draft, factor_codes: set[str], bundle_ids: set[str]):
    kept, removed = [], []
    for i, p in enumerate(draft.proposals):
        if p.factor_code not in factor_codes:
            removed.append((i, "UNKNOWN_FACTOR"))
        elif not p.bundle_ids or any(b not in bundle_ids for b in p.bundle_ids):
            removed.append((i, "UNKNOWN_OR_EMPTY_BUNDLE"))
        elif numbers_in(p.rationale):
            removed.append((i, "NUMBER_IN_RATIONALE"))
        else:
            kept.append(p)
    return kept, removed


def check_agent2(draft, conditions: dict, allowed_ids: set[str], key_outcomes: set[str]):
    """conditions: 조건 ID → {"unit", "lo", "hi", "treatment_value"}."""
    mods, exps, removed = [], [], []
    for i, m in enumerate(draft.modifications):
        c = conditions.get(m.condition_id)
        if c is None:
            removed.append((f"M{i}", "UNKNOWN_CONDITION"))
        elif m.unit != c["unit"]:
            removed.append((f"M{i}", "UNIT_MISMATCH"))
        elif not m.evidence_ids or any(e not in allowed_ids for e in m.evidence_ids):
            removed.append((f"M{i}", "UNGROUNDED_SETPOINT"))
        elif not (c["lo"] <= m.value <= c["hi"]):
            removed.append((f"M{i}", "OUT_OF_RANGE_SETPOINT"))
        elif m.value == c["treatment_value"]:
            removed.append((f"M{i}", "NO_CHANGE"))
        else:
            mods.append(m)
    for i, e in enumerate(draft.expected):
        if e.condition_id not in conditions:
            removed.append((f"X{i}", "UNKNOWN_CONDITION"))
        elif e.outcome not in key_outcomes:
            removed.append((f"X{i}", "UNKNOWN_OUTCOME"))
        elif any(x not in allowed_ids for x in e.evidence_ids):
            removed.append((f"X{i}", "UNKNOWN_EVIDENCE"))
        else:
            exps.append(e)
    return mods, exps, removed


def _statement_numbers_ok(statement: str, cited: list[str], numbers: dict[str, float]) -> bool:
    """문장의 숫자가 인용한 숫자 ID의 값과만 같은가(ID 모양 토큰은 빼고 대조한다)."""
    allowed = {numbers[i] for i in cited}
    return all(n in allowed for n in numbers_in(_ID_TOKEN.sub(" ", statement)))


def check_judgments(draft, python_judgment: dict[str, str], allowed_ids: set[str], numbers: dict[str, float]):
    kept, removed = [], []
    seen = set()
    for r in draft.records:
        if r.condition_id not in python_judgment or r.condition_id in seen:
            removed.append((r.condition_id, "UNKNOWN_OR_DUPLICATE_CONDITION"))
        elif r.judgment != python_judgment[r.condition_id]:
            removed.append((r.condition_id, "JUDGMENT_MISMATCH"))
        elif any(x not in allowed_ids for x in r.evidence + r.counter_evidence):
            removed.append((r.condition_id, "UNKNOWN_ID"))
        elif r.judgment != "UNDETERMINED" and not r.evidence:
            removed.append((r.condition_id, "NO_EVIDENCE"))
        elif not r.counter_evidence and "없음" not in r.statement:
            removed.append((r.condition_id, "COUNTER_EVIDENCE_NOT_STATED"))
        elif any(i not in numbers for i in r.cited_numbers):
            removed.append((r.condition_id, "UNKNOWN_NUMBER_ID"))
        elif any(n not in {numbers[i] for i in r.cited_numbers}
                 for n in numbers_in(_ID_TOKEN.sub(" ", r.statement))):
            # B 단계 검수(2026-12-12)와 같은 규칙: 문장이 인용한 숫자와만 대조한다
            removed.append((r.condition_id, "NUMBER_NOT_IN_TABLE"))
        elif any(w in r.statement for w in CAUSAL_WORDS):
            removed.append((r.condition_id, "CAUSAL_CLAIM"))
        else:
            kept.append(r)
            seen.add(r.condition_id)
    return kept, removed


# ---------------------------------------------------------------- D 단계(n차수, 설계 7.1·7.2절)
# grounding은 stage_d를 import하지 않는다. 6.2절 하드 필터는 호출하는 쪽이 `point_check` 호출 객체로 넘긴다
# (stage_d.slots.point_checker가 stage_d.space.point_blocks를 감싼다). 여기서는 필터 이름을 사유 코드로 옮기기만 한다.

import math as _math
from collections import Counter as _Counter
from typing import Callable as _Callable, Iterable as _Iterable

from herb_ai.domain.round_d import RoundExpectation as _RoundExpectation

# 대조군·현 최적·확인 대상은 에이전트2가 바꿀 수 없다(설계 7.1절 ARM_LOCKED)
LOCKED_ROLES = frozenset({"CONTROL", "INCUMBENT", "CONFIRM_TARGET"})

# 하드 필터 이름(stage_d.space.FILTERS) → 에이전트2 사유 코드. 이미 사유 코드이면 그대로 둔다
FILTER_REASON = {"RANGE": "OUT_OF_RANGE", "SETPOINTS": "OUT_OF_RANGE", "TRUST": "OUT_OF_TRUST_REGION",
                 "SAFETY": "SAFETY_RULE", "EXTRAP": "EXTRAPOLATION_LIMIT", "DUPLICATE": "TOO_CLOSE_TO_MEASURED",
                 "GRANULARITY": "RESOLUTION"}

# 설계 7.1절 사유 코드 + MISSING_FIELD(null로 온 필수 내용: 수정값, 예상 방향)
ROUND_AGENT2_CODES = (
    "ARM_LOCKED", "UNKNOWN_ARM", "UNKNOWN_FACTOR", "ROOM_FACTOR", "UNIT_MISMATCH", "NON_FINITE", "MISSING_FIELD",
    "UNGROUNDED_SETPOINT", "OUT_OF_RANGE", "OUT_OF_TRUST_REGION", "SAFETY_RULE", "EXTRAPOLATION_LIMIT",
    "TOO_CLOSE_TO_MEASURED", "RESOLUTION", "NO_CHANGE", "DUPLICATE_FACTOR_EDIT", "TOO_MANY_MODIFICATIONS",
    "NUMBER_IN_RATIONALE", "EXPECTATION_NO_EVIDENCE", "UNKNOWN_EVIDENCE", "UNKNOWN_OUTCOME", "UNKNOWN_MODIFICATION",
    "DUPLICATE_EXPECTATION", "MAGNITUDE_OUT_OF_BOUNDS")

# 설계 7.2절: C `check_judgments` 규칙 + JUDGMENT_MISMATCH 확장 + ATTRIBUTION_IN_COMBINATION
# + NOT_OWN_EVIDENCE(다른 처리의 ID) + MISSING_FIELD(null로 온 의견·문장)
ROUND_JUDGMENT_CODES = (
    "UNKNOWN_OR_DUPLICATE_ARM", "JUDGMENT_MISMATCH", "MISSING_FIELD", "ATTRIBUTION_IN_COMBINATION", "UNKNOWN_ID",
    "NOT_OWN_EVIDENCE", "NO_EVIDENCE", "COUNTER_EVIDENCE_NOT_STATED", "UNKNOWN_NUMBER_ID", "NUMBER_NOT_IN_TABLE",
    "CAUSAL_CLAIM")

_GRID_TOL = 1e-6   # 간격 격자 판정 허용 오차(간격 단위, stage_d.space.on_step과 같은 값)


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and _math.isfinite(x)


def _has_number(text: str | None) -> bool:
    """근거 문장에 숫자가 있는가. ID 모양 토큰(B12, CO2, TRT003, 2차 등)은 숫자로 세지 않는다."""
    return bool(numbers_in(_ID_TOKEN.sub(" ", text or "")))


def _on_grid(value: float, step: float, origin: float) -> bool:
    r = (float(value) - float(origin)) / float(step)
    return abs(r - round(r)) <= _GRID_TOL


def _mod_problem(m, arms: dict, factors: dict, rooms: set, allowed: set, point_check) -> str | None:
    """수정안 하나의 첫 위반 사유 코드(없으면 None). 순서: 처리 → 요인 → 단위 → 값 → 근거 → 문장 → 격자 → 변화 → 6.2절 필터."""
    arm = arms.get(m.arm_id) if m.arm_id is not None else None
    if arm is None:
        return "UNKNOWN_ARM"
    if arm.get("locked") or arm.get("role") in LOCKED_ROLES:
        return "ARM_LOCKED"
    if m.factor_code is not None and m.factor_code in rooms:
        return "ROOM_FACTOR"
    f = factors.get(m.factor_code) if m.factor_code is not None else None
    if f is None:
        return "UNKNOWN_FACTOR"
    if m.unit != f["unit"]:
        return "UNIT_MISMATCH"
    if m.value is None:
        return "MISSING_FIELD"
    if not _finite(m.value):
        return "NON_FINITE"
    if not m.evidence_ids or any(e not in allowed for e in m.evidence_ids):
        return "UNGROUNDED_SETPOINT"
    if _has_number(m.rationale):
        return "NUMBER_IN_RATIONALE"
    key, step, origin = f["setpoint_key"], float(f["step"]), float(f["origin"])
    if not _on_grid(m.value, step, origin):
        return "RESOLUTION"          # 반올림해 주지 않고 버린다
    point = {k: float(v) for k, v in (arm.get("point") or {}).items()}
    if abs(float(m.value) - point.get(key, origin)) < step / 2:
        return "NO_CHANGE"           # C의 == 비교 대신 간격의 절반 미만이면 변화 없음
    point[key] = float(m.value)
    for name in point_check(point):  # 6.2절 필터와 같은 함수(호출하는 쪽이 넘긴다)
        return FILTER_REASON.get(name, name)
    return None


def check_round_agent2(draft, slots: dict, allowed_ids: set[str], key_outcomes: set[str],
                       point_check: _Callable[[dict], list[str]], max_mods: int = 3, max_pct: float = 300):
    """에이전트2 n차수 초안 검증(설계 7.1절). 어긴 항목은 버리고 사유 코드를 남긴다. AI 수치를 고쳐 쓰지 않는다.

    slots = {"arms": {arm_id: {"role", "locked", "treatment_id", "point": {설정값 키: 값}}},
             "factors": {factor_code: {"setpoint_key", "unit", "step", "origin"(대조군 값), …}},
             "room_factors": [방 단위 요인 코드·설정값 키]}
    point_check(탐색 차원 설정값 dict) → 걸린 필터 이름 목록(stage_d.space.FILTERS 이름 또는 사유 코드).
    max_mods(예시 3), max_pct(예시 300 %)는 d_input의 예시값을 넘긴다.

    돌려주는 값:
    - mods: [{ref("M0"…, 초안 순번), arm_id, factor_code, setpoint_key, value, unit, evidence_ids, rationale}]
    - exps: [{ref("X0"…), arm_id, outcome, direction, magnitude_pct, evidence_ids, rationale,
              for_modifications(수정안 ref)}]
    - removed: [(ref, 사유 코드)] (수정안 순번 → 예상 순번 순서)
    """
    arms = dict(slots.get("arms") or {})
    factors = dict(slots.get("factors") or {})
    rooms = set(slots.get("room_factors") or ())
    allowed = set(allowed_ids)
    keys = set(key_outcomes)
    code: dict[str, str | None] = {}
    mod_refs = []
    for i, m in enumerate(draft.modifications):
        ref = f"M{i}"
        mod_refs.append(ref)
        code[ref] = _mod_problem(m, arms, factors, rooms, allowed, point_check)
    # 같은 처리의 같은 요인 수정안이 2개 이상이면 그 요인 것을 모두 버린다(어느 값인지 정할 수 없다)
    groups = _Counter((m.arm_id, m.factor_code) for m in draft.modifications)
    for ref, m in zip(mod_refs, draft.modifications):
        if code[ref] is None and groups[(m.arm_id, m.factor_code)] >= 2:
            code[ref] = "DUPLICATE_FACTOR_EDIT"
    # 상한(예시 3개)을 넘는 것은 초안 순서로 뒤의 것을 버린다
    for ref in [r for r in mod_refs if code[r] is None][max(0, int(max_mods)):]:
        code[ref] = "TOO_MANY_MODIFICATIONS"
    mods, removed = [], []
    kept_arm: dict[str, str] = {}
    for ref, m in zip(mod_refs, draft.modifications):
        if code[ref] is not None:
            removed.append((ref, code[ref]))
            continue
        kept_arm[ref] = m.arm_id
        mods.append({"ref": ref, "arm_id": m.arm_id, "factor_code": m.factor_code,
                     "setpoint_key": factors[m.factor_code]["setpoint_key"], "value": float(m.value), "unit": m.unit,
                     "evidence_ids": list(m.evidence_ids), "rationale": m.rationale or ""})
    exps, seen = [], set()
    for i, e in enumerate(draft.expected):
        ref = f"X{i}"
        arm = arms.get(e.arm_id) if e.arm_id is not None else None
        premise = list(dict.fromkeys(e.for_modifications or []))   # null은 전제 없음(빈 목록)으로 본다
        if arm is None or arm.get("role") == "CONTROL":
            c = "UNKNOWN_ARM"            # 예상은 대조군 대비이므로 대조군 자신은 대상이 아니다
        elif e.outcome not in keys:
            c = "UNKNOWN_OUTCOME"
        elif e.direction is None:
            c = "MISSING_FIELD"
        elif e.magnitude_pct is not None and not _finite(e.magnitude_pct):
            c = "NON_FINITE"
        elif e.magnitude_pct is not None and abs(e.magnitude_pct) > max_pct:
            c = "MAGNITUDE_OUT_OF_BOUNDS"
        elif not e.evidence_ids:
            c = "EXPECTATION_NO_EVIDENCE"
        elif any(x not in allowed for x in e.evidence_ids):
            c = "UNKNOWN_EVIDENCE"
        elif any(kept_arm.get(p) != e.arm_id for p in premise):
            c = "UNKNOWN_MODIFICATION"   # 버려졌거나 없는 수정안, 또는 다른 처리의 수정안을 전제함
        elif _has_number(e.rationale):
            c = "NUMBER_IN_RATIONALE"
        elif (e.arm_id, e.outcome, frozenset(premise)) in seen:
            c = "DUPLICATE_EXPECTATION"
        else:
            c = None
        if c is not None:
            removed.append((ref, c))
            continue
        seen.add((e.arm_id, e.outcome, frozenset(premise)))
        exps.append({"ref": ref, "arm_id": e.arm_id, "outcome": e.outcome, "direction": e.direction,
                     "magnitude_pct": None if e.magnitude_pct is None else float(e.magnitude_pct),
                     "evidence_ids": list(e.evidence_ids), "rationale": e.rationale or "",
                     "for_modifications": sorted(premise, key=lambda p: int(p[1:]))})
    return mods, exps, removed


def register_round_expectations(expectations, accepted: dict[str, _Iterable[str]], researcher_arms: _Iterable[str],
                                treatment_of: dict[str, str]) -> list[_RoundExpectation]:
    """에이전트2 예상 결과의 등록 상태(설계 7.1절, DESIGN v(k+1)).

    - 전제(for_modifications, 수정안 ID)가 그 처리에 채택한 수정안 집합과 **정확히 같으면** REGISTERED다.
      현 최적은 채택 수정안이 늘 없으므로 전제가 빈 목록인 예상만 REGISTERED다.
    - 다르면 NOT_SCORED_CONDITION_MISMATCH(등록만 하고 채점하지 않는다).
    - 연구원이 직접 값을 바꾼 처리(researcher_arms)의 예상과 최종 설계에 없는 처리의 예상은 모두 미채점이다.
    treatment_id는 최종 처리 ID(treatment_of[arm_id])로 채운다. 입력은 RoundExpectation 또는 dict다."""
    researcher = set(researcher_arms)
    out = []
    for raw in expectations:
        e = _RoundExpectation.model_validate(raw)
        arm = e.arm_id
        same = set(e.for_modifications) == set(accepted.get(arm, ()))
        ok = same and arm not in researcher and arm in treatment_of
        out.append(_RoundExpectation.model_validate({
            **e.model_dump(), "treatment_id": treatment_of.get(arm),
            "status": "REGISTERED" if ok else "NOT_SCORED_CONDITION_MISMATCH"}))
    return out


def check_round_judgments(draft, python: dict[str, dict], allowed_ids: set[str], numbers: dict[str, float]):
    """에이전트3 n차수 판정 기록 검증(설계 7.2절). C `check_judgments` 규칙 전부와 D 규칙을 쓴다.

    python = {arm_id: {"treatment_id", "judgment", "acceptance_status", "comparison"(None 가능),
                       "evidence_ids"(그 처리가 쓸 수 있는 ID: 그 처리의 EFF-D·CMP-D·PRD와 승인 묶음 ID),
                       "combination"(여러 요인을 함께 바꾼 처리인가), "attribution_ids"(개별 요인 C 효과 ID)}}
    allowed_ids: 차수 전체에서 알려진 ID(모든 처리의 ID ∪ 묶음 ID ∪ C 효과 ID). 여기에도 없으면 UNKNOWN_ID다.
    numbers: 숫자 표(표시 자릿수로 반올림한 값). 문장은 인용한 ID의 값 그대로만 쓸 수 있다.
    돌려주는 값: (kept: 통과한 RoundJudgmentOut 목록, removed: [(arm_id, 사유 코드)]).
    """
    kept, removed, seen = [], [], set()
    allowed = set(allowed_ids)
    for r in draft.records:
        p = python.get(r.arm_id) if r.arm_id is not None else None
        ev, ce, cited = list(r.evidence or []), list(r.counter_evidence or []), list(r.cited_numbers or [])
        ids = ev + ce
        if p is None or r.arm_id in seen:
            c = "UNKNOWN_OR_DUPLICATE_ARM"
        elif (r.judgment, r.acceptance_status, r.comparison) != (
                p["judgment"], p["acceptance_status"], p.get("comparison")):
            c = "JUDGMENT_MISMATCH"
        elif r.feedback_to_agent2 is None or r.statement is None:
            c = "MISSING_FIELD"
        elif p.get("combination") and any(x in set(p.get("attribution_ids") or ()) for x in ids):
            c = "ATTRIBUTION_IN_COMBINATION"   # 조합 처리의 결과를 개별 요인의 C 효과로 돌림
        elif any(x not in allowed for x in ids):
            c = "UNKNOWN_ID"
        elif any(x not in set(p.get("evidence_ids") or ()) for x in ids):
            c = "NOT_OWN_EVIDENCE"             # 다른 처리(또는 다른 요인)의 ID
        elif r.judgment != "UNDETERMINED" and not ev:
            c = "NO_EVIDENCE"
        elif not ce and "없음" not in r.statement:
            c = "COUNTER_EVIDENCE_NOT_STATED"
        elif any(i not in numbers for i in cited):
            c = "UNKNOWN_NUMBER_ID"
        elif not _statement_numbers_ok(r.statement, cited, numbers):
            c = "NUMBER_NOT_IN_TABLE"
        elif any(w in r.statement for w in CAUSAL_WORDS):
            c = "CAUSAL_CLAIM"
        else:
            c = None
        if c is not None:
            removed.append((r.arm_id, c))
            continue
        kept.append(r)
        seen.add(r.arm_id)
    return kept, removed
