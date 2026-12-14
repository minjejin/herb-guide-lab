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


def _statement_numbers_ok(statement: str, cited: list[str], numbers: dict[str, float],
                          known_ids: _Iterable[str] = ()) -> bool:
    """D 문장의 숫자가 인용한 숫자 ID의 값과만 같은가. 알려진 ID와 D ID 모양만 빼고 대조한다(`_strip_ids`)."""
    allowed = {numbers[i] for i in cited}
    return all(n in allowed for n in numbers_in(_strip_ids(statement, known_ids)))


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

# 대조군·현 최적·확인 대상은 에이전트2가 바꿀 수 없다(설계 7.1절 ARM_LOCKED). 새 경로(PAIRED_COMBO)의 확정 후보
# 다시 재배(REGROW)도 예측을 미리 등록하고 그대로 다시 기르는 트레이라 바꿀 수 없다. 새 조합(COMBO)은 잠그지 않는다
LOCKED_ROLES = frozenset({"CONTROL", "INCUMBENT", "CONFIRM_TARGET", "REGROW"})

# 하드 필터 이름(stage_d.space.FILTERS) → 에이전트2 사유 코드. 이미 사유 코드이면 그대로 둔다
FILTER_REASON = {"RANGE": "OUT_OF_RANGE", "SETPOINTS": "OUT_OF_RANGE", "TRUST": "OUT_OF_TRUST_REGION",
                 "SAFETY": "SAFETY_RULE", "EXTRAP": "EXTRAPOLATION_LIMIT", "DUPLICATE": "TOO_CLOSE_TO_MEASURED",
                 "GRANULARITY": "RESOLUTION"}

# 설계 7.1절 사유 코드 + MISSING_FIELD(null로 온 필수 내용: 수정값, 예상 방향)
# + DIRECTION_MAGNITUDE_MISMATCH(예상 방향과 크기 부호가 어긋남, D 검수 2026-12-12)
ROUND_AGENT2_CODES = (
    "ARM_LOCKED", "UNKNOWN_ARM", "UNKNOWN_FACTOR", "ROOM_FACTOR", "UNIT_MISMATCH", "NON_FINITE", "MISSING_FIELD",
    "UNGROUNDED_SETPOINT", "OUT_OF_RANGE", "OUT_OF_TRUST_REGION", "SAFETY_RULE", "EXTRAPOLATION_LIMIT",
    "TOO_CLOSE_TO_MEASURED", "RESOLUTION", "NO_CHANGE", "DUPLICATE_FACTOR_EDIT", "TOO_MANY_MODIFICATIONS",
    "NUMBER_IN_RATIONALE", "EXPECTATION_NO_EVIDENCE", "UNKNOWN_EVIDENCE", "UNKNOWN_OUTCOME", "UNKNOWN_MODIFICATION",
    "DUPLICATE_EXPECTATION", "MAGNITUDE_OUT_OF_BOUNDS", "DIRECTION_MAGNITUDE_MISMATCH")

# 설계 7.2절: C `check_judgments` 규칙 + JUDGMENT_MISMATCH 확장 + ATTRIBUTION_IN_COMBINATION
# + NOT_OWN_EVIDENCE(다른 처리의 ID) + MISSING_FIELD(null로 온 의견·문장)
# + VERDICT_MISMATCH(문장에 Python 값과 다른 판정·합격·비교 코드, B 단계 check_interpretation과 같은 방식)
# + NEXT_ACTION_CLAIM(문장에 다음 행동 결정. 에이전트3은 정지·다음 행동을 정하지 않는다)
# + NOT_OWN_NUMBER(다른 처리의 숫자를 문장이 그 처리를 밝히지 않고 인용, D 검수 2026-12-12)
ROUND_JUDGMENT_CODES = (
    "UNKNOWN_OR_DUPLICATE_ARM", "JUDGMENT_MISMATCH", "MISSING_FIELD", "ATTRIBUTION_IN_COMBINATION", "UNKNOWN_ID",
    "NOT_OWN_EVIDENCE", "NO_EVIDENCE", "COUNTER_EVIDENCE_NOT_STATED", "UNKNOWN_NUMBER_ID", "NOT_OWN_NUMBER",
    "NUMBER_NOT_IN_TABLE", "VERDICT_MISMATCH", "NEXT_ACTION_CLAIM", "CAUSAL_CLAIM")

# DIRECTION_MAGNITUDE_MISMATCH(에이전트2 예상): UP은 크기 > 0, DOWN은 크기 < 0, NONE은 크기가 없거나 |크기| ≤ 이 값(%, 예시값)
NONE_MAX_PCT = 5.0

# 판정 기록 문장에서 검사하는 코드(설계 8.3절 값). 문장에는 그 처리의 Python 값과 같은 코드만 쓸 수 있다
_VERDICT_CODES = ("MEETS", "BORDERLINE", "FAILS", "HELD", "BETTER", "WORSE", "UNDETERMINED", "POSITIVE", "NEGATIVE")
# 다음 행동(메타 옵션) 코드와 그 한국어 결정 표현. 에이전트3 문장에 쓰면 버린다
_NEXT_ACTION_CODES = ("FINALIZE", "CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET")
_NEXT_ACTION_WORDS = ("확정 가능", "확정해야", "확정한다", "확정하자", "확정할 수", "확정으로", "중단해야", "중단한다",
                      "중단하자", "목표 조정", "계속 탐색")

_GRID_TOL = 1e-6   # 간격 격자 판정 허용 오차(간격 단위, stage_d.space.on_step과 같은 값)

# D ID 모양(설계 9.4절): 숫자 대조에서 빼는 토큰. 글자 바로 뒤에 숫자를 붙인 모든 토큰(EC2.4, PPFD350, D0.95)을 ID로
# 보던 `_ID_TOKEN`과 달리, 알려진 ID 모양과 호출하는 쪽이 넘긴 ID만 뺀다(D 검수 2026-12-12)
_D_ID_TOKEN = _re.compile(
    r"(?<![A-Za-z0-9_])(?:(?:EFF-D|CMP-D|EFF|PRD|MOD|RES|EXP|DSN|RPT|NXT|N)[-:][A-Za-z][A-Za-z0-9_:.+-]*"
    r"|TRT\d+|R\d+-(?:CTL|INC|CAN\d*|CFM)|[CMX]\d+(?![A-Za-z0-9_]|\.\d))"
    r"|\d+\s*(?:차수|차|번|작기)")


def _code_in(code: str, text: str) -> bool:
    return _re.search(rf"(?<![A-Za-z_]){code}(?![A-Za-z_])", text) is not None


def _strip_ids(text: str | None, known_ids: _Iterable[str] = ()) -> str:
    """숫자 대조 전에 ID를 지운다: 호출하는 쪽이 넘긴 알려진 ID(허용 근거·숫자 ID·처리·요인·설정값 키·결과 이름)를
    긴 것부터 지우고, 그다음 D ID 모양(`_D_ID_TOKEN`)을 지운다. 그 밖의 글자+숫자 토큰은 숫자로 센다."""
    out = text or ""
    for tok in sorted({t for t in known_ids if t}, key=len, reverse=True):
        out = out.replace(tok, " ")
    return _D_ID_TOKEN.sub(" ", out)


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and _math.isfinite(x)


def _has_number(text: str | None, known_ids: _Iterable[str] = ()) -> bool:
    """근거 문장에 숫자가 있는가. 알려진 ID와 D ID 모양(TRT003, R2-CAN, BND-0001, 2차 등)은 숫자로 세지 않는다."""
    return bool(numbers_in(_strip_ids(text, known_ids)))


def _snap(value: float, step: float, origin: float) -> float:
    """간격 격자의 가장 가까운 점(처리 등록부가 저장하는 값, stage_d.space.snap과 같은 계산)."""
    v = round(float(origin) + round((float(value) - float(origin)) / float(step)) * float(step), 10)
    return 0.0 if v == 0 else v


def _mod_problem(m, arms: dict, factors: dict, rooms: set, allowed: set, point_check,
                 known: _Iterable[str] = ()) -> str | None:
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
    own = set(f.get("evidence_ids") or ())
    if own and not any(e in own for e in m.evidence_ids):
        # 바꾸는 요인 자신의 근거(그 요인의 승인 묶음·C 효과 ID)가 하나도 없다(다른 요인의 근거만 인용, D 검수 2026-12-12)
        return "UNGROUNDED_SETPOINT"
    if _has_number(m.rationale, known):
        return "NUMBER_IN_RATIONALE"
    key, step, origin = f["setpoint_key"], float(f["step"]), float(f["origin"])
    steps = (m.value - origin) / step
    if not _math.isfinite(steps):   # 제안 값이 유한해도 간격으로 나누면 넘칠 수 있다
        return "OUT_OF_RANGE"
    if abs(steps - round(steps)) > _GRID_TOL:
        return "RESOLUTION"          # 반올림해 주지 않고 버린다
    point = {k: float(v) for k, v in (arm.get("point") or {}).items()}
    if abs(float(m.value) - point.get(key, origin)) < step / 2:
        return "NO_CHANGE"           # C의 == 비교 대신 간격의 절반 미만이면 변화 없음
    point[key] = float(m.value)
    for name in point_check(point):  # 6.2절 필터와 같은 함수(호출하는 쪽이 넘긴다)
        return FILTER_REASON.get(name, name)
    # 등록부는 값을 격자로 반올림해 저장한다. 실제로 등록·재배될 값도 같은 필터로 검사한다(임계값 바로 아래 값이
    # 반올림되어 부작용 규칙 위로 올라가는 경우, D 검수 2026-12-12)
    snapped = {**point, key: _snap(m.value, step, origin)}
    for name in point_check(snapped):
        return FILTER_REASON.get(name, name)
    return None


def check_round_agent2(draft, slots: dict, allowed_ids: set[str], key_outcomes: set[str],
                       point_check: _Callable[[dict], list[str]], max_mods: int = 3, max_pct: float = 300):
    """에이전트2 n차수 초안 검증(설계 7.1절). 어긴 항목은 버리고 사유 코드를 남긴다. AI 수치를 고쳐 쓰지 않는다.

    slots = {"arms": {arm_id: {"role", "locked", "treatment_id", "point": {설정값 키: 값}}},
             "factors": {factor_code: {"setpoint_key", "unit", "step", "origin"(대조군 값), …}},
             "room_factors": [방 단위 요인 코드·설정값 키]}
    수정안의 근거 ID에는 바꾸는 요인 자신의 근거(factors[코드]["evidence_ids"], 비어 있지 않을 때)가 하나 이상 있어야 하고,
    6.2절 필터는 원래 값과 격자로 반올림한 값(등록부가 저장하는 값)에 모두 적용한다. 예상은 방향과 크기 부호가 맞아야 한다.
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
    # 근거 문장의 숫자 검사에서 뺄 알려진 ID: 처리 역할·처리 ID, 요인 코드·설정값 키, 방 단위 요인, 허용 근거, 결과 이름
    known = (set(arms) | {a.get("treatment_id") for a in arms.values() if isinstance(a, dict)} | set(factors)
             | {f.get("setpoint_key") for f in factors.values() if isinstance(f, dict)} | rooms | allowed | keys)
    known.discard(None)
    code: dict[str, str | None] = {}
    mod_refs = []
    for i, m in enumerate(draft.modifications):
        ref = f"M{i}"
        mod_refs.append(ref)
        code[ref] = _mod_problem(m, arms, factors, rooms, allowed, point_check, known)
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
        elif e.magnitude_pct is not None and not (
                (e.direction == "UP" and e.magnitude_pct > 0) or (e.direction == "DOWN" and e.magnitude_pct < 0)
                or (e.direction == "NONE" and abs(e.magnitude_pct) <= NONE_MAX_PCT)):
            c = "DIRECTION_MAGNITUDE_MISMATCH"   # 방향과 크기 부호가 다르면 채점이 엇갈린다
        elif not e.evidence_ids:
            c = "EXPECTATION_NO_EVIDENCE"
        elif any(x not in allowed for x in e.evidence_ids):
            c = "UNKNOWN_EVIDENCE"
        elif any(kept_arm.get(p) != e.arm_id for p in premise):
            c = "UNKNOWN_MODIFICATION"   # 버려졌거나 없는 수정안, 또는 다른 처리의 수정안을 전제함
        elif _has_number(e.rationale, known):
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


def _number_owner_ok(number_id: str, p: dict, statement: str, arm_of: dict) -> bool:
    """인용한 숫자 ID(`N:R{k}:{처리}:{지표}`)가 이 기록의 처리 것인가. 이 처리가 들어간 비교 행(`…_{처리}`)과 기록
    대상이 아닌 처리(대조군)의 숫자는 된다. 다른 기록 대상 처리의 숫자는 문장이 그 처리(처리 ID나 역할 ID)를 밝힐 때만 된다."""
    parts = number_id.split(":")
    if len(parts) < 4:
        return True
    owner, metric, own = parts[2], ":".join(parts[3:]), p.get("treatment_id")
    if owner == own or metric.endswith(f"_{own}"):
        return True
    other = arm_of.get(owner)
    if other is None:
        return True
    # R2-CAN2가 R2-CAN을 인용한 것으로 처리되지 않도록 ID 양 끝을 확인한다.
    token = rf"(?<![A-Za-z0-9_])(?:{_re.escape(owner)}|{_re.escape(other)})(?![A-Za-z0-9_])"
    return _re.search(token, statement) is not None


def check_round_judgments(draft, python: dict[str, dict], allowed_ids: set[str], numbers: dict[str, float]):
    """에이전트3 n차수 판정 기록 검증(설계 7.2절). C `check_judgments` 규칙 전부와 D 규칙을 쓴다.

    python = {arm_id: {"treatment_id", "judgment", "acceptance_status", "comparison"(None 가능),
                       "evidence_ids"(그 처리가 쓸 수 있는 ID: 그 처리의 EFF-D·CMP-D·PRD와 승인 묶음 ID),
                       "combination"(여러 요인을 함께 바꾼 처리인가), "attribution_ids"(개별 요인 C 효과 ID)}}
    allowed_ids: 차수 전체에서 알려진 ID(모든 처리의 ID ∪ 묶음 ID ∪ C 효과 ID). 여기에도 없으면 UNKNOWN_ID다.
    numbers: 숫자 표(표시 자릿수로 반올림한 값). 문장은 인용한 ID의 값 그대로만 쓸 수 있다. 다른 기록 대상 처리의
    숫자는 문장이 그 처리를 밝힐 때만 인용할 수 있다(NOT_OWN_NUMBER). 문장의 숫자 대조에서는 알려진 ID와 D ID 모양만 뺀다.
    문장에는 그 처리의 Python 값과 다른 판정·합격·비교 코드(VERDICT_MISMATCH)와 다음 행동(NEXT_ACTION_CLAIM)을 쓸 수 없다.
    돌려주는 값: (kept: 통과한 RoundJudgmentOut 목록, removed: [(arm_id, 사유 코드)]).
    """
    kept, removed, seen = [], [], set()
    allowed = set(allowed_ids)
    arm_of = {v.get("treatment_id"): a for a, v in python.items()}    # 기록 대상 처리 ID → 처리 역할 ID
    known = allowed | set(numbers) | set(python) | set(arm_of)
    known.discard(None)
    for r in draft.records:
        p = python.get(r.arm_id) if r.arm_id is not None else None
        ev, ce, cited = list(r.evidence or []), list(r.counter_evidence or []), list(r.cited_numbers or [])
        ids = ev + ce
        if p is None or r.arm_id in seen:
            c = "UNKNOWN_OR_DUPLICATE_ARM"
        elif (r.judgment, r.acceptance_status, r.comparison) != (
                p["judgment"], p["acceptance_status"], p.get("comparison")):
            c = "JUDGMENT_MISMATCH"
        elif r.feedback_to_agent2 is None or not (r.statement or "").strip():
            c = "MISSING_FIELD"
        elif p.get("combination") and any(x in set(p.get("attribution_ids") or ()) for x in ids):
            c = "ATTRIBUTION_IN_COMBINATION"   # 조합 처리의 결과를 개별 요인의 C 효과로 돌림
        elif any(x not in allowed for x in ids):
            c = "UNKNOWN_ID"
        elif any(x not in set(p.get("evidence_ids") or ()) for x in ids):
            c = "NOT_OWN_EVIDENCE"             # 다른 처리(또는 다른 요인)의 ID
        elif r.judgment != "UNDETERMINED" and not any(x.startswith("EFF-D:") for x in ev):
            c = "NO_EVIDENCE"
        elif not ce and "반대 근거 없음" not in r.statement:
            c = "COUNTER_EVIDENCE_NOT_STATED"
        elif any(i not in numbers for i in cited):
            c = "UNKNOWN_NUMBER_ID"
        elif any(not _number_owner_ok(i, p, r.statement, arm_of) for i in cited):
            c = "NOT_OWN_NUMBER"               # 다른 처리의 숫자를 그 처리를 밝히지 않고 인용
        elif not _statement_numbers_ok(r.statement, cited, numbers, known):
            c = "NUMBER_NOT_IN_TABLE"
        elif any(_code_in(x, r.statement) for x in _VERDICT_CODES
                 if x not in {p["judgment"], p["acceptance_status"], p.get("comparison")}):
            c = "VERDICT_MISMATCH"             # Python 값과 다른 판정·합격·비교 코드를 문장에 씀
        elif any(_code_in(x, r.statement) for x in _NEXT_ACTION_CODES) or any(
                w in r.statement for w in _NEXT_ACTION_WORDS):
            c = "NEXT_ACTION_CLAIM"            # 정지·다음 행동은 Python 권고와 연구원이 정한다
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


# ---------------------------------------------------------------- 새 경로(PAIRED_COMBO) 조합 쌍 초안 검증
# 명세 docs/decisions/stage_d_paired_combo.md 5·6장. 에이전트2는 순위표 밖 조합도 제안할 수 있지만 같은 필터를 통과해야
# 하고 수치 예측은 Python이 다시 계산한다. 쌍 하나 = 트레이 두 개. 사유 코드:
# - PAIR_SIZE(트레이가 두 개가 아님), MISSING_FIELD(트레이에 후보 ID와 요인 목록이 모두 없거나 둘 다 있음),
#   UNKNOWN_CANDIDATE(순위표에 없는 후보 ID), UNKNOWN_FACTOR(요인 표에 없는 요인), FILTERED_CANDIDATE(하드 필터에 걸린
#   후보), ALREADY_MEASURED(이미 잰 조합. 확정 후보 다시 재배 대상은 예외), SAME_SETTING(두 트레이가 같은 설정),
#   ROOM_MISMATCH(같은 방 두 트레이의 방 단위 값이 다름), DUPLICATE_PAIR(같은 쌍을 두 번), TOO_MANY_PAIRS(상한 초과),
#   EXPECTATION_NO_EVIDENCE·UNKNOWN_EVIDENCE(쌍 근거 ID), NUMBER_IN_RATIONALE(이유 문장에 숫자),
#   하드 필터 사유(FILTER_REASON 값: OUT_OF_RANGE, SAFETY_RULE, RESOLUTION, TOO_CLOSE_TO_MEASURED 등)
# - 예상 결과(쌍 안): UNKNOWN_ARM(T1·T2가 아님), UNKNOWN_OUTCOME, MISSING_FIELD, NON_FINITE, MAGNITUDE_OUT_OF_BOUNDS,
#   DIRECTION_MAGNITUDE_MISMATCH, EXPECTATION_NO_EVIDENCE, UNKNOWN_EVIDENCE, NUMBER_IN_RATIONALE, DUPLICATE_EXPECTATION
# - 연구원 메모 답변: NUMBER_IN_REPLY(답변에 숫자가 있으면 답변을 버린다. 수치는 Python 표에만 있다)
COMBO_PAIR_CODES = (
    "PAIR_SIZE", "MISSING_FIELD", "UNKNOWN_CANDIDATE", "UNKNOWN_FACTOR", "FILTERED_CANDIDATE", "ALREADY_MEASURED",
    "SAME_SETTING", "ROOM_MISMATCH", "DUPLICATE_PAIR", "TOO_MANY_PAIRS", "EXPECTATION_NO_EVIDENCE",
    "UNKNOWN_EVIDENCE", "NUMBER_IN_RATIONALE", "UNKNOWN_ARM", "UNKNOWN_OUTCOME", "NON_FINITE",
    "MAGNITUDE_OUT_OF_BOUNDS", "DIRECTION_MAGNITUDE_MISMATCH", "DUPLICATE_EXPECTATION", "NUMBER_IN_REPLY",
    *sorted(set(FILTER_REASON.values())))


def _combo_expectation_problem(e, keys: set, allowed: set, known, max_pct: float) -> str | None:
    if e.arm_id not in ("T1", "T2"):
        return "UNKNOWN_ARM"
    if e.outcome not in keys:
        return "UNKNOWN_OUTCOME"
    if e.direction is None:
        return "MISSING_FIELD"
    if e.magnitude_pct is not None and not _finite(e.magnitude_pct):
        return "NON_FINITE"
    if e.magnitude_pct is not None and abs(e.magnitude_pct) > max_pct:
        return "MAGNITUDE_OUT_OF_BOUNDS"
    if e.magnitude_pct is not None and not (
            (e.direction == "UP" and e.magnitude_pct > 0) or (e.direction == "DOWN" and e.magnitude_pct < 0)
            or (e.direction == "NONE" and abs(e.magnitude_pct) <= NONE_MAX_PCT)):
        return "DIRECTION_MAGNITUDE_MISMATCH"
    if not e.evidence_ids:
        return "EXPECTATION_NO_EVIDENCE"
    if any(x not in allowed for x in e.evidence_ids):
        return "UNKNOWN_EVIDENCE"
    if _has_number(e.rationale, known):
        return "NUMBER_IN_RATIONALE"
    return None


def check_combo_pairs(draft, candidates: dict, factor_codes: _Iterable[str],
                      resolve: _Callable[[list[str]], tuple[dict | None, str | None]],
                      pair_problem: _Callable[[dict, dict], str | None], allowed_ids: set[str],
                      key_outcomes: set[str], *, max_pairs: int = 3, max_pct: float = 300):
    """새 경로 에이전트2 조합 쌍 초안 검증(명세 5·6장). 어긴 쌍은 버리고 사유 코드를 남긴다. AI 수치를 고쳐 쓰지 않는다.

    candidates: {후보 ID: {"factors_on": [요인 코드], "filtered": 걸린 필터 이름 | None}}(Python 순위표·열거 결과).
    factor_codes: 요인 표의 요인 코드(순서가 요인 표 순서다).
    resolve(켜진 요인 코드 목록) → (설정값 전체 | None, 사유 코드 | None): Python이 요인 표로 설정값을 만들고 하드 필터·
    이미 잰 조합을 검사한다(사유는 FILTER_REASON 값 또는 ALREADY_MEASURED). pair_problem(설정값 a, 설정값 b) →
    "ROOM_MISMATCH..." | None(방 규칙). max_pairs(예시 3)·max_pct(예시 300 %)는 D 입력의 예시값을 넘긴다.

    돌려주는 값: (pairs, reply, removed)
    - pairs: [{ref("P0"…, 초안 순번), trays: [{candidate_id | None, factors_on, setpoints}], rationale, evidence_ids,
               expected: [{ref, arm_id("T1"·"T2"), outcome, direction, magnitude_pct, evidence_ids, rationale}]}]
    - reply: 연구원 메모 답변(숫자가 있으면 None)
    - removed: [(ref, 사유 코드)](쌍 순번 → 쌍 안 예상 순번 "P0.X1" 순서, 답변은 "REPLY")"""
    codes = list(dict.fromkeys(factor_codes))
    allowed = set(allowed_ids)
    keys = set(key_outcomes)
    known = set(candidates) | set(codes) | allowed | keys | {"T1", "T2"}
    pairs, removed, seen = [], [], set()
    for i, p in enumerate(draft.tray_pairs or []):
        ref = f"P{i}"
        trays = list(p.trays or [])
        code, out_trays = None, []
        if len(trays) != 2:
            code = "PAIR_SIZE"
        for t in trays if code is None else []:
            has_c, has_f = t.candidate_id is not None, t.factors_on is not None
            if has_c == has_f:
                code = "MISSING_FIELD"
                break
            if has_c:
                c = candidates.get(t.candidate_id)
                if c is None:
                    code = "UNKNOWN_CANDIDATE"
                    break
                if c.get("filtered"):
                    code = "FILTERED_CANDIDATE"
                    break
                on = list(c["factors_on"])
            else:
                bad = [f for f in t.factors_on if f not in codes]
                if bad or not t.factors_on:
                    code = "UNKNOWN_FACTOR"
                    break
                on = [f for f in codes if f in set(t.factors_on)]
            sps, why = resolve(on)
            if sps is None:
                code = FILTER_REASON.get(why, why) or "FILTERED_CANDIDATE"
                break
            out_trays.append({"candidate_id": t.candidate_id, "factors_on": on, "setpoints": sps})
        if code is None and out_trays[0]["factors_on"] == out_trays[1]["factors_on"]:
            code = "SAME_SETTING"
        if code is None:
            room = pair_problem(out_trays[0]["setpoints"], out_trays[1]["setpoints"])
            if room:
                code = "ROOM_MISMATCH"
        if code is None:
            key = frozenset(tuple(t["factors_on"]) for t in out_trays)
            if key in seen:
                code = "DUPLICATE_PAIR"
        if code is None and not p.evidence_ids:
            code = "EXPECTATION_NO_EVIDENCE"
        if code is None and any(x not in allowed for x in p.evidence_ids):
            code = "UNKNOWN_EVIDENCE"
        if code is None and _has_number(p.rationale, known):
            code = "NUMBER_IN_RATIONALE"
        if code is None and len(pairs) >= max(0, int(max_pairs)):
            code = "TOO_MANY_PAIRS"
        if code is not None:
            removed.append((ref, code))
            continue
        seen.add(frozenset(tuple(t["factors_on"]) for t in out_trays))
        exps, eseen = [], set()
        for j, e in enumerate(p.expected or []):
            eref = f"{ref}.X{j}"
            c = _combo_expectation_problem(e, keys, allowed, known, max_pct)
            if c is None and (e.arm_id, e.outcome) in eseen:
                c = "DUPLICATE_EXPECTATION"
            if c is not None:
                removed.append((eref, c))
                continue
            eseen.add((e.arm_id, e.outcome))
            exps.append({"ref": eref, "arm_id": e.arm_id, "outcome": e.outcome, "direction": e.direction,
                         "magnitude_pct": None if e.magnitude_pct is None else float(e.magnitude_pct),
                         "evidence_ids": list(e.evidence_ids), "rationale": e.rationale or ""})
        pairs.append({"ref": ref, "trays": out_trays, "rationale": p.rationale or "",
                      "evidence_ids": list(p.evidence_ids), "expected": exps})
    reply = draft.note_reply
    if reply is not None and _has_number(reply, known):
        removed.append(("REPLY", "NUMBER_IN_REPLY"))
        reply = None
    return pairs, reply, removed


def register_combo_expectations(expectations, tray_treatment: dict[str, str | None],
                                arm_of_treatment: dict[str, str]) -> list[_RoundExpectation]:
    """새 경로 에이전트2 예상 결과의 등록 상태(DESIGN v(k+1), 명세 7장).

    expectations의 arm_id는 쌍 트레이 ID(`A2-R{k}-P{i}-T{j}`)다. tray_treatment: {쌍 트레이 ID: 그 설정의 처리 ID}
    (처리 등록부에 없으면 None), arm_of_treatment: {처리 ID: 이번 차수 설계의 처리 칸 ID}.
    그 트레이 설정이 이번 차수에 실제로 놓인 처리(새 조합 COMBO, 확정 후보 다시 재배 REGROW 모두)와 같으면 REGISTERED이고
    treatment_id·arm_id를 설계 값으로 채운다. 다르면 NOT_SCORED_CONDITION_MISMATCH(등록만 하고 채점하지 않는다)."""
    out = []
    for raw in expectations:
        e = _RoundExpectation.model_validate(raw)
        tid = tray_treatment.get(e.arm_id)
        arm = arm_of_treatment.get(tid) if tid else None
        out.append(_RoundExpectation.model_validate({
            **e.model_dump(), "treatment_id": tid if arm else e.treatment_id, "arm_id": arm or e.arm_id,
            "status": "REGISTERED" if arm else "NOT_SCORED_CONDITION_MISMATCH"}))
    return out


# ---------------------------------------------------------------- E 단계 결과 문서(S14·S15)

def check_e_document(draft, *, slot_id: str, mode: str, values: dict, allowed_ids: _Iterable[str]):
    """에이전트3 결과 문서 초안 검사. 규칙은 결정론 모듈 `herb_ai.reporting.slotcheck`가 정한다(같은 규칙을 연구원 직접
    작성 문서에도 쓴다). 인과 표현 목록은 이 모듈의 CAUSAL_WORDS와 같다."""
    from herb_ai.reporting.slotcheck import check_document
    return check_document(draft, slot_id=slot_id, mode=mode, values=values, allowed_ids=allowed_ids)
