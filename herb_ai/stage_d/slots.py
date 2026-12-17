"""D 단계 에이전트 호출 자리(설계 docs/decisions/stage_d_design.md 7장, 11장 #27, 12.3·12.5절).

`herb_ai/stage_d/` 안에서 `herb_ai.agents`·`herb_ai.llm`을 import하는 파일은 이것 하나뿐이다.
`pipeline.py`는 에이전트 호출과 그 검증·등록 규칙을 이 모듈을 거쳐서만 쓴다(명세 D12보다 엄격한 잠정 결정).

- `agent2_round`: 에이전트2(슬롯 S18). 차수마다 1회, NEXT_ROUND v(k) 검수지를 만들기 직전에 부른다.
  CONTINUE가 허용 옵션에 있을 때만 부르는 것은 호출하는 쪽(pipeline)이 정한다.
- `agent3_round`: 에이전트3(슬롯 S11). INTERPRETATION v(k) 검수지를 만들기 직전에 부른다.
- `agent2_combo`: 새 경로(PAIRED_COMBO) 에이전트2(슬롯 S18) 조합 쌍 초안과 연구원 메모 답변. NEXT_ROUND v(k) 토의 회차마다
  부른다. 연구원 메모는 지시가 아니라 참고 데이터로 넘긴다.
- 실패(LLM 호출 오류, 검증 뒤 전부 제거, 빈 초안)는 예외가 아니라 빈 결과와 `check["status"] == "NO_DRAFT"`,
  `check["reason"]`으로 돌려준다. 흐름은 "초안 없음"으로 계속된다(명세 H10, 결정론 후보·Python 값 그대로).
- AI가 낸 문자열은 실행하지 않는다. 수치는 grounding의 검증과 6.2절 하드 필터(`point_checker`)가 검사한다.
"""
from __future__ import annotations

from typing import Callable, Iterable

from herb_ai.agents.agent2_decision import propose_combo_pairs, propose_round_modifications
from herb_ai.agents.agent3_analysis import draft_round_judgments
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round1 import FactorVariable
from herb_ai.domain.round_d import RoundArm, SearchSpace, StageDInput, TrustBox
from herb_ai.llm.grounding import (
    FILTER_REASON, LOCKED_ROLES, register_combo_expectations, register_round_expectations,
)
from herb_ai.stage_d.space import point_blocks, room_keys

__all__ = ["FILTER_REASON", "agent2_combo", "agent2_round", "agent3_round", "judgment_inputs",
           "point_checker", "register_combo_expectations", "register_expectations", "room_factor_codes", "slot_table"]

# 에이전트2 예상 결과의 등록 상태(DESIGN v(k+1), 설계 7.1절). pipeline은 이 이름으로 쓴다
register_expectations = register_round_expectations


def _status(check: dict, n_kept: int) -> dict:
    """호출 결과 상태: VALIDATED, PARTIAL(일부 제거 또는 기록 대상 일부 빠짐) 또는 NO_DRAFT(사유: H10:…, ALL_REMOVED,
    EMPTY_DRAFT). 일부만 남은 초안이 검증을 다 통과한 것처럼 보이지 않게 PARTIAL로 따로 둔다."""
    if check.get("error"):
        return {**check, "status": "NO_DRAFT", "reason": check["error"]}
    if n_kept == 0:
        return {**check, "status": "NO_DRAFT", "reason": "ALL_REMOVED" if check.get("removed") else "EMPTY_DRAFT"}
    if check.get("removed") or check.get("missing"):
        return {**check, "status": "PARTIAL",
                "reason": f"검증에서 뺀 항목 {len(check.get('removed') or [])}개, 기록 없는 대상 {check.get('missing') or []}"}
    return {**check, "status": "VALIDATED", "reason": None}


def agent2_round(context: dict, slots: dict, allowed_ids: Iterable[str], key_outcomes: Iterable[str],
                 point_check: Callable[[dict], list[str]], client, round_no: int, *, max_mods: int = 3,
                 max_pct: float = 300):
    """n차수 에이전트2 수정안·예상 결과(설계 7.1절). 출처 키 `round{k}:agent2`.

    slots: `slot_table`이 만든 {"arms", "factors", "room_factors"}. point_check: `point_checker`가 만든 호출 객체.
    max_mods·max_pct는 `d_input.max_modifications`와 예상 크기 상한(예시 300 %)을 넘긴다.
    돌려주는 값: (list[RoundModification], list[RoundExpectation](status=None, 등록 전 초안), check, Provenance | None).
    check = {"error", "removed": [(ref, 사유 코드)], "rejected", "n_modifications", "n_expected",
             "status": "VALIDATED" | "PARTIAL" | "NO_DRAFT", "reason", "slot_id": "S18", "source_key"}."""
    source_key = f"round{round_no}:agent2"
    mods, exps, check, prov = propose_round_modifications(
        context, slots, set(allowed_ids), set(key_outcomes), point_check, client, source_key,
        round_no=round_no, max_mods=max_mods, max_pct=max_pct)
    check = _status({**check, "slot_id": "S18", "source_key": source_key}, len(mods) + len(exps))
    return mods, exps, check, prov


def agent2_combo(context: dict, candidates: dict, factor_codes: list[str], resolve: Callable,
                 pair_problem: Callable, allowed_ids: Iterable[str], key_outcomes: Iterable[str], client, round_no: int,
                 revision: int, *, max_pairs: int = 3, max_pct: float = 300):
    """새 경로 에이전트2 조합 쌍 초안(명세 6장). 출처 키 `round{k}:agent2:r{회차}`(토의 회차마다 따로 기록한다).
    돌려주는 값: (pairs, expectations, reply, check, Provenance | None). check에 status(VALIDATED | PARTIAL | NO_DRAFT)·reason·
    slot_id·source_key를 더한다. 쌍이 없어도 답변이 있으면 VALIDATED다."""
    source_key = f"round{round_no}:agent2:r{revision:02d}"
    pairs, exps, reply, check, prov = propose_combo_pairs(
        context, candidates, factor_codes, resolve, pair_problem, set(allowed_ids), set(key_outcomes), client,
        source_key, round_no=round_no, max_pairs=max_pairs, max_pct=max_pct)
    check = _status({**check, "slot_id": "S18", "source_key": source_key}, len(pairs) + (1 if reply else 0))
    return pairs, exps, reply, check, prov


def agent3_round(report, allowed_ids: Iterable[str], numbers: dict[str, float], python: dict[str, dict], client, *,
                 reference: dict | None = None):
    """n차수 에이전트3 판정 기록 초안(설계 7.2절). 출처 키는 보고서 ID(`RPT-R{k}-001`).

    report: RoundReport 또는 그 dict. python·allowed_ids는 `judgment_inputs`가 만든다. numbers: 숫자 표.
    돌려주는 값: (list[RoundJudgmentRecord], check, Provenance | None).
    check = {"error", "removed": [(arm_id, 사유 코드)], "n_records", "status", "reason", "slot_id": "S11", "source_key"}."""
    source_key = report["report_id"] if isinstance(report, dict) else report.report_id
    recs, check, prov = draft_round_judgments(report, set(allowed_ids), numbers, python, client, source_key,
                                              reference=reference)
    check = _status({**check, "slot_id": "S11", "source_key": source_key}, len(recs))
    return recs, check, prov


# ---------------------------------------------------------------- 입력 만들기(결정론)

def room_factor_codes(factor_map: Iterable[FactorVariable], form: PurposeForm) -> list[str]:
    """에이전트2가 바꿀 수 없는 방 단위 요인 코드와 방 단위 설정값 키(ROOM_FACTOR 검사용)."""
    rooms = room_keys(form)
    codes = {f.factor_code for f in factor_map if f.granularity == "room" or f.setpoint_key in rooms}
    return sorted(codes | rooms)


def slot_table(arms: Iterable[RoundArm | dict], space: SearchSpace, box: TrustBox | None, *,
               evidence_by_factor: dict[str, Iterable[str]], room_factors: Iterable[str] = (),
               preds: dict[str, dict] | None = None) -> dict:
    """에이전트2 입력과 검증에 같이 쓰는 처리·요인 표.

    arms: 이번 차수 처리(CTL·INC·CAN…). 대조군·현 최적·확인 대상은 locked=True다.
    point: 탐색 차원 설정값(처리 설정값에 없으면 대조군 값). preds: arm_id → {결과: {mean(Δlog), …}}(모형 예측, 선택).
    evidence_by_factor: 요인 코드 → 그 요인의 허용 근거 ID(승인 묶음, C 효과 ID 등). 신뢰 영역이 없으면 허용 범위를 쓴다.
    돌려주는 값: {"arms": {arm_id: {role, locked, treatment_id, point, pred}},
                 "factors": {factor_code: {setpoint_key, unit, step, origin, lo, hi, trust, evidence_ids}},
                 "room_factors": [...]}"""
    dims = space.dimensions
    out_arms = {}
    for raw in arms:
        a = RoundArm.model_validate(raw)
        out_arms[a.arm_id] = {
            "role": a.role, "locked": a.role in LOCKED_ROLES, "treatment_id": a.treatment_id,
            "point": {d.setpoint_key: float(a.setpoints.get(d.setpoint_key, d.control_value)) for d in dims},
            "pred": dict((preds or {}).get(a.arm_id, {}))}
    factors = {}
    for d in dims:
        trust = box.bounds.get(d.setpoint_key) if box is not None else None
        factors[d.factor_code] = {
            "setpoint_key": d.setpoint_key, "unit": d.unit, "step": d.step, "origin": d.control_value,
            "lo": d.lo, "hi": d.hi, "trust": list(trust) if trust is not None else [d.lo, d.hi],
            "evidence_ids": sorted(set(evidence_by_factor.get(d.factor_code, ())))}
    return {"arms": out_arms, "factors": factors, "room_factors": sorted(set(room_factors))}


def point_checker(space: SearchSpace, box: TrustBox | None, measured: Iterable[dict], d_input: StageDInput,
                  base_setpoints: dict[str, float], form: PurposeForm, *, tank_per_shelf: bool
                  ) -> Callable[[dict], list[str]]:
    """6.2절 하드 필터(`space.point_blocks`)를 감싼 호출 객체. 후보 격자와 에이전트2 수정안이 **같은 함수**로 검사된다.
    measured: 측정한 설정들의 설정값(EXTRAP·DUPLICATE 기준). 돌려주는 호출 객체는 걸린 필터 이름 목록을 낸다."""
    meas = [dict(m) for m in measured]
    base = dict(base_setpoints)

    def check(point: dict) -> list[str]:
        return point_blocks(point, space, box, meas, d_input, base, form, tank_per_shelf=tank_per_shelf)

    return check


def _get(obj, name: str, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def judgment_inputs(report, *, bundle_ids: Iterable[str], c_effect_ids: Iterable[str],
                    combination: Iterable[str]) -> tuple[dict[str, dict], set[str]]:
    """에이전트3 검증 입력(설계 7.2절)을 보고서에서 만든다. report는 RoundReport 또는 그 dict.

    - 대조군이 아닌 처리마다 {treatment_id, judgment(효과 판정이 없으면 UNDETERMINED, 8.3절 HELD 규칙),
      acceptance_status, comparison, evidence_ids, combination, attribution_ids}.
    - comparison: 그 처리가 a인 비교의 결과. 여럿이면 b가 대조군이 아닌 것(현 최적 비교)을 쓴다. 없으면 None.
    - evidence_ids: 그 처리의 효과 ID(EFF-D), 그 처리가 들어간 비교 ID(CMP-D), 그 처리의 원장 예측 ID(PRD), 승인 묶음 ID.
    - combination: 여러 요인을 함께 바꾼 처리 ID들. 이런 처리에 C 효과 ID(attribution_ids)를 쓰면 ATTRIBUTION_IN_COMBINATION.
    돌려주는 값: (python, allowed_ids). allowed_ids = 모든 처리의 ID ∪ 묶음 ID ∪ C 효과 ID."""
    bundles, c_ids, combo = set(bundle_ids), sorted(set(c_effect_ids)), set(combination)
    arms = list(_get(report, "arms") or [])
    control = {_get(a, "treatment_id") for a in arms if _get(a, "role") == "CONTROL"}
    effects = list(_get(report, "effects") or [])
    comps = list(_get(report, "comparison") or [])
    preds = list(_get(report, "ledger_scoring") or [])
    python: dict[str, dict] = {}
    allowed = set(bundles) | set(c_ids)
    for a in arms:
        if _get(a, "role") == "CONTROL":
            continue
        tid = _get(a, "treatment_id")
        mine = [c for c in comps if _get(c, "a_treatment") == tid]
        mine.sort(key=lambda c: (_get(c, "b_treatment") in control, _get(c, "comparison_id")))
        own = ({_get(e, "effect_id") for e in effects if _get(e, "treatment_id") == tid}
               | {_get(c, "comparison_id") for c in comps if tid in (_get(c, "a_treatment"), _get(c, "b_treatment"))}
               | {_get(p, "prediction_id") for p in preds if _get(p, "treatment_id") == tid}
               | bundles)
        own.discard(None)
        python[_get(a, "arm_id")] = {
            "treatment_id": tid, "judgment": _get(a, "effect_judgment") or "UNDETERMINED",
            "acceptance_status": _get(a, "acceptance"), "comparison": _get(mine[0], "result") if mine else None,
            "evidence_ids": sorted(own), "combination": tid in combo, "attribution_ids": c_ids}
        allowed |= own
    return python, allowed
