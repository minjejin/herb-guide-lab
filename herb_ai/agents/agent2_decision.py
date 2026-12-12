"""에이전트2: 1차수 처리 조건 수정안과 예상 결과(사용자 결정: 수정안·예상 결과만, 운영 조절 없음).

수정안은 근거 ID·단위·연구실 범위 검사를 통과해야 남고, 연구원이 DESIGN 승인 때 고를 때만 반영된다.
예상 결과는 실행 전에 설계와 함께 등록되고, 결과가 나온 뒤 Python이 채점한다.
"""
from __future__ import annotations

from herb_ai.agents.common import call
from herb_ai.domain.round1 import ExpectedOutcome, Modification
from herb_ai.llm.grounding import check_agent2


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
