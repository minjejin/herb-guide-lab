"""에이전트2: 처리 조건 수정안과 예상 결과(사용자 결정: 수정안·예상 결과만, 운영 조절 없음).

- C 단계(1차수): `propose_modifications`. 수정안은 근거 ID·단위·연구실 범위 검사를 통과해야 남고,
  연구원이 DESIGN 승인 때 고를 때만 반영된다.
- D 단계(n차수, 설계 7.1절): `propose_round_modifications`. 후보 처리 수정안과 예상 결과를 내고,
  `check_round_agent2`가 6.2절 필터(호출 객체)까지 검사한다. 채택은 NEXT_ROUND 검수지에서 연구원이 한다.
- D 새 경로(PAIRED_COMBO, docs/decisions/stage_d_paired_combo.md 6장): `propose_combo_pairs`. 조합 쌍 초안과 이유·근거 ID·
  예상 결과, 연구원 메모 답변을 내고 `check_combo_pairs`가 같은 하드 필터·방 규칙으로 검사한다. 쌍을 쓸지는 연구원이
  검수지 edits.tray_assignment(AGENT2:<쌍 ID>)로 정한다.
예상 결과는 실행 전에 설계와 함께 등록되고, 결과가 나온 뒤 Python이 채점한다.
"""
from __future__ import annotations

import math

from pydantic_core import to_jsonable_python

from herb_ai.agents.common import call
from herb_ai.domain.round1 import ExpectedOutcome, Modification
from herb_ai.domain.round_d import RoundExpectation, RoundModification
from herb_ai.llm.grounding import check_agent2, check_combo_pairs, check_round_agent2


def propose_modifications(conditions, ranges: dict, reference: list[ExpectedOutcome], key_outcomes: list[str],
                          bundles_by_id: dict, client):
    cond_info = {c.condition_id: {"unit": c.unit, "lo": ranges[c.condition_id][0], "hi": ranges[c.condition_id][1],
                                  "treatment_value": c.treatment_value} for c in conditions}
    allowed = sorted({b for c in conditions for b in c.bundle_ids})
    payload = {
        "conditions": [{"condition_id": c.condition_id, "factor": c.factor_code, "setpoint_key": c.setpoint_key,
                        "unit": c.unit, "control_value": c.control_value, "treatment_value": c.treatment_value,
                        "lab_range": list(ranges[c.condition_id]), "literature_levels": c.source_levels,
                        "bundle_ids": c.bundle_ids} for c in conditions],
        "evidence": {bid: {"factor": b.factor, "outcome": b.outcome, "certainty": b.certainty.value,
                           "pooled_lnrr": b.pooled_lnrr, "direction": b.direction}
                     for bid, b in bundles_by_id.items() if bid in allowed},
        "allowed_evidence_ids": allowed, "key_outcomes": key_outcomes,
        "reference_expectations": [x.model_dump() for x in reference]}
    draft, prov, err = call(client, "propose_modification", "S18", payload, "round1:agent2")
    if draft is None:
        return [], [], {"error": err, "removed": []}, prov
    mods, exps, removed = check_agent2(draft, cond_info, set(allowed), set(key_outcomes))
    m_out = [Modification(modification_id=f"MOD-{i + 1:03d}", condition_id=m.condition_id, proposed_value=m.value,
                          unit=m.unit, evidence_ids=m.evidence_ids, rationale=m.rationale) for i, m in enumerate(mods)]
    e_out = [ExpectedOutcome(expectation_id=f"EXP-A-{e.condition_id}-{e.outcome}", condition_id=e.condition_id,
                             outcome=e.outcome, direction=e.direction, magnitude_pct=e.magnitude_pct,
                             evidence_ids=e.evidence_ids, source="AGENT2") for e in exps]
    # 같은 (조건, 결과)는 첫 예상만 등록한다
    seen, uniq = set(), []
    for e in e_out:
        if (e.condition_id, e.outcome) not in seen:
            seen.add((e.condition_id, e.outcome)); uniq.append(e)
    return m_out, uniq, {"error": None, "removed": removed}, prov


# ---------------------------------------------------------------- D 단계(n차수, 설계 7.1절, 슬롯 S18)

def _mod_id(round_no: int, ref: str) -> str:
    """초안 순번 M{i} → 수정안 ID MOD-R{k}-{i+1:03d}. 버린 수정안의 번호는 비워 둔다(초안과 대조할 수 있게)."""
    return f"MOD-R{round_no}-{int(ref[1:]) + 1:03d}"


def _exp_id(arm_id: str, outcome: str, premise: list[str]) -> str:
    """예상 ID: EXP-A-{arm_id}-{결과}[-M001+M002]. 처리 ID는 DESIGN 등록 때 정해지므로 처리 역할 ID로 만든다."""
    tail = "+".join("M" + m.rsplit("-", 1)[-1] for m in premise)
    return f"EXP-A-{arm_id}-{outcome}" + (f"-{tail}" if tail else "")


def propose_round_modifications(context: dict, slots: dict, allowed_ids: set[str], key_outcomes: set[str],
                                point_check, client, source_key: str, *, round_no: int, max_mods: int = 3,
                                max_pct: float = 300):
    """n차수 후보 처리 수정안과 예상 결과(설계 7.1절). Python 검증 `check_round_agent2`를 통과한 것만 돌려준다.

    context: 에이전트2에게 보일 자료(탐색 공간, 신뢰 영역, 설정 간격, 부작용 규칙, 후보 상위 표, 승인된 feedback_to_agent2,
    지난 예상 채점 등). slots·allowed_ids·key_outcomes·point_check는 `check_round_agent2` 설명과 같다.
    돌려주는 값: (list[RoundModification], list[RoundExpectation](status=None), check, Provenance | None).
    check = {"error": "H10:…" | None, "removed": [(ref, 사유 코드)], "rejected": [버린 수정안 요약],
             "n_modifications", "n_expected"}. 호출이 실패하면 빈 목록과 error를 돌려준다(초안 없음으로 진행)."""
    payload = {**to_jsonable_python(context), "round_no": round_no,
               "arms": to_jsonable_python(slots.get("arms", {})),
               "factors": to_jsonable_python(slots.get("factors", {})),
               "room_factors": sorted(slots.get("room_factors") or ()),
               "allowed_evidence_ids": sorted(allowed_ids), "key_outcomes": sorted(key_outcomes),
               "max_modifications": max_mods, "max_magnitude_pct": max_pct}
    draft, prov, err = call(client, "propose_round_modification", "S18", payload, source_key)
    if draft is None:
        return [], [], {"error": err, "removed": [], "rejected": [], "n_modifications": 0, "n_expected": 0}, prov
    mods, exps, removed = check_round_agent2(draft, slots, set(allowed_ids), set(key_outcomes), point_check,
                                             max_mods=max_mods, max_pct=max_pct)
    m_out = [RoundModification(modification_id=_mod_id(round_no, m["ref"]), arm_id=m["arm_id"],
                               factor_code=m["factor_code"], setpoint_key=m["setpoint_key"], proposed_value=m["value"],
                               unit=m["unit"], evidence_ids=m["evidence_ids"], rationale=m["rationale"])
             for m in mods]
    arms = slots.get("arms", {})
    e_out = []
    for e in exps:
        premise = [_mod_id(round_no, p) for p in e["for_modifications"]]
        e_out.append(RoundExpectation(
            expectation_id=_exp_id(e["arm_id"], e["outcome"], premise),
            treatment_id=None if premise else arms.get(e["arm_id"], {}).get("treatment_id"),
            arm_id=e["arm_id"], outcome=e["outcome"], direction=e["direction"], magnitude_pct=e["magnitude_pct"],
            evidence_ids=e["evidence_ids"], for_modifications=premise))
    bad = {ref for ref, _ in removed}
    rejected = []
    for i, m in enumerate(draft.modifications):
        if f"M{i}" in bad:
            v = m.value if isinstance(m.value, (int, float)) and math.isfinite(m.value) else None
            rejected.append({"ref": f"M{i}", "arm_id": m.arm_id, "factor_code": m.factor_code, "value": v,
                             "unit": m.unit, "code": dict(removed)[f"M{i}"]})
    check = {"error": None, "removed": removed, "rejected": rejected,
             "n_modifications": len(draft.modifications), "n_expected": len(draft.expected)}
    return m_out, e_out, check, prov


# ---------------------------------------------------------------- D 새 경로(PAIRED_COMBO, 슬롯 S18)

def propose_combo_pairs(context: dict, candidates: dict, factor_codes: list[str], resolve, pair_problem,
                        allowed_ids: set[str], key_outcomes: set[str], client, source_key: str, *, round_no: int,
                        max_pairs: int = 3, max_pct: float = 300):
    """새 경로 조합 쌍 초안(명세 6장). Python 검증 `check_combo_pairs`를 통과한 쌍만 돌려준다.

    context: 에이전트2에게 보일 자료(요인 표, 순위표 두 정렬, 판정 이력 요약, 합친 기준 자료 구성, 가법 벗어남 목록,
    원장 채점 요약, 정지 권고, 에이전트3 의견, 지난 회차 초안, 연구원 메모 — 메모는 참고 데이터다).
    candidates·factor_codes·resolve·pair_problem은 `check_combo_pairs` 설명과 같다.
    돌려주는 값: (pairs, expectations(list[RoundExpectation], status=None), reply, check, Provenance | None).
    pairs = [{pair_id("A2-R{k}-P{i}", i = 초안 순번 + 1), trays: [{tray_id, candidate_id, factors_on, setpoints}],
              rationale, evidence_ids}]. 예상의 arm_id는 쌍 트레이 ID(`A2-R{k}-P{i}-T{j}`)다.
    check = {"error", "removed", "n_pairs"}. 호출이 실패하면 빈 결과와 error(초안 없음으로 진행, H10)."""
    payload = {**to_jsonable_python(context), "round_no": round_no, "allowed_evidence_ids": sorted(allowed_ids),
               "key_outcomes": sorted(key_outcomes), "max_pairs": max_pairs, "max_magnitude_pct": max_pct}
    draft, prov, err = call(client, "propose_combo_pairs", "S18", payload, source_key)
    if draft is None:
        return [], [], None, {"error": err, "removed": [], "n_pairs": 0}, prov
    pairs, reply, removed = check_combo_pairs(draft, candidates, factor_codes, resolve, pair_problem,
                                              set(allowed_ids), set(key_outcomes), max_pairs=max_pairs,
                                              max_pct=max_pct)
    out, exps = [], []
    for p in pairs:
        pid = f"A2-R{round_no}-P{int(p['ref'][1:]) + 1}"
        trays = [{"tray_id": f"{pid}-T{j}", **t} for j, t in enumerate(p["trays"], start=1)]
        out.append({"pair_id": pid, "trays": trays, "rationale": p["rationale"], "evidence_ids": p["evidence_ids"]})
        for e in p["expected"]:
            tray = f"{pid}-{e['arm_id']}"
            exps.append(RoundExpectation(
                expectation_id=f"EXP-{tray}-{e['outcome']}", treatment_id=None, arm_id=tray, outcome=e["outcome"],
                direction=e["direction"], magnitude_pct=e["magnitude_pct"], evidence_ids=e["evidence_ids"]))
    check = {"error": None, "removed": removed, "n_pairs": len(draft.tray_pairs or [])}
    return out, exps, reply, check, prov
