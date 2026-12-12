"""에이전트3: 0차수 기준 재배 해석문 초안(B 단계 8번). 서술 초안만 쓰고 판정·결정을 하지 않는다.

숫자는 결정론이 만든 숫자 표(`numbers`)에서만 가져오고, `check_interpretation`이 문장마다 대조한다.
검증을 통과하지 못하면 "초안 없음"으로 승인 묶음을 만들고 흐름은 계속된다(명세 0.3 AG11 OPTIONAL).
"""
from __future__ import annotations

from herb_ai.core.hashing import content_hash
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.round0 import BaselineReport
from herb_ai.llm.client import Provenance, LLMFailure, now
from herb_ai.llm.grounding import VERDICT_LABELS, check_interpretation
from herb_ai.llm.prompts import PROMPT_VERSION, SYSTEM_PROMPTS, prompt_hash, render_input
from herb_ai.llm.schemas import InterpretationDraft

EFFORT = "medium"   # 예시


def number_table(report: BaselineReport, feas: FeasibilityAssessment) -> dict[str, float]:
    t: dict[str, float] = {"N:n_shelves": float(len(report.fresh_weight.shelf_effect_log) if report.fresh_weight else 0),
                           "N:plants_sampled_per_shelf": float(report.plants_per_shelf_sampled)}
    if report.shelves_needed_max is not None:
        t["N:shelves_needed_max"] = float(report.shelves_needed_max)
    if report.fresh_weight and report.fresh_weight.conc_geomean:
        t["N:fresh_weight_g"] = round(report.fresh_weight.conc_geomean, 1)
        if report.fresh_weight.edge_effect_log is not None:
            t["N:fresh_weight_edge_pct"] = round((2.718281828 ** report.fresh_weight.edge_effect_log - 1) * 100, 1)
    for c in report.compounds:
        t[f"N:{c.compound_id}:detected_pct"] = round(c.detected_share * 100, 0)
        if c.rel_pct_geomean is not None and c.detected_share >= 0.5:
            t[f"N:{c.compound_id}:rel_pct"] = round(c.rel_pct_geomean, 2)
        if c.compound_id in report.key_compounds and c.shelves_needed is not None:
            t[f"N:{c.compound_id}:shelves_needed"] = float(c.shelves_needed)
    for cf in feas.per_compound:
        t[f"N:{cf.compound_id}:target_pct"] = round(cf.target.value, 2)
    if feas.reachable_weight_share is not None:
        t["N:reachable_share"] = round(feas.reachable_weight_share, 2)
    # 개수처럼 정수인 값은 정수로 준다("2.0개"처럼 쓰지 않게)
    return {k: int(v) if float(v).is_integer() else v for k, v in t.items()}


def draft_baseline_interpretation(report: BaselineReport, feas: FeasibilityAssessment, client
                                  ) -> tuple[InterpretationDraft | None, dict, Provenance | None]:
    numbers = number_table(report, feas)
    payload = {"cultivar": report.cultivar, "measured_chemotype": report.chemotype,
               "key_compounds": report.key_compounds, "numbers": numbers,
               "feasibility": {"stage": feas.stage, "verdict": feas.verdict,
                               "verdict_label": VERDICT_LABELS.get(feas.verdict, feas.verdict),
                               "rule_trace": feas.rule_trace},
               "warnings": report.warnings, "method_trace": report.method_trace}
    user = render_input("draft_interpretation", payload)
    try:
        draft, meta = client.structured(task="draft_interpretation", system=SYSTEM_PROMPTS["draft_interpretation"],
                                        user=user, schema=InterpretationDraft, effort=EFFORT,
                                        source_key=report.report_id)
    except LLMFailure as e:
        return None, {"passed": False, "reason": f"H10:{e.kind}", "kept": [], "removed": []}, None
    check = check_interpretation(draft, numbers, feas.verdict)
    prov = Provenance(llm_mode=client.mode, model=meta.get("model"), served_model=meta.get("served_model"),
                      fallback_used=bool(meta.get("fallback_used")), task="draft_interpretation", slot_id="B8",
                      prompt_version=PROMPT_VERSION, prompt_hash=prompt_hash("draft_interpretation"),
                      input_hash=content_hash(user), output_hash=content_hash(draft),
                      schema_name="InterpretationDraft", effort=EFFORT, input_tokens=meta.get("input_tokens"),
                      output_tokens=meta.get("output_tokens"), latency_ms=meta.get("latency_ms"), started_at=now())
    if not check["passed"]:
        return None, check, prov
    keep = set(check["kept"])
    kept = InterpretationDraft(sentences=[s for s in draft.sentences if s.sentence_id in keep],
                               limitations=[s for s in draft.limitations if s.sentence_id in keep])
    return kept, check, prov


def draft_judgments(report, bundle_ids: set[str], client):
    """C 단계 11번: 조건별 판정 기록 초안. 판정 값은 Python 판정과 같아야 남는다."""
    from herb_ai.agents.common import call
    from herb_ai.domain.round1 import JudgmentRecord
    from herb_ai.llm.grounding import check_judgments
    numbers, conds = {}, []
    for r in report.results:
        effs = []
        for e in r.effects:
            sig = bool(e.ci95 and (e.ci95[0] > 0 or e.ci95[1] < 0))
            if e.lnrr is not None:
                numbers[f"N:{e.effect_id}:pct"] = round((2.718281828 ** e.lnrr - 1) * 100, 1)
            effs.append({"effect_id": e.effect_id, "outcome": e.outcome, "lnrr": e.lnrr, "ci95": e.ci95,
                         "significant": sig, "reproduction": e.reproduction,
                         "literature_bundles": e.literature_bundles})
        for k, v in (("desirability_control", r.desirability_control),
                     ("desirability_treatment", r.desirability_treatment)):
            if v is not None:
                numbers[f"N:{r.condition_id}:{k}"] = round(v, 3)
        conds.append({"condition_id": r.condition_id, "python_judgment": r.judgment, "effects": effs,
                      "judgment_trace": r.judgment_trace, "hold_reason": r.hold_reason})
    ids = {e["effect_id"] for c in conds for e in c["effects"]} | set(bundle_ids)
    draft, prov, err = call(client, "draft_judgment", "S11", {"conditions": conds, "numbers": numbers,
                                                              "effect_ids": sorted(ids)}, report.report_id)
    if draft is None:
        return [], {"error": err, "removed": []}, prov
    kept, removed = check_judgments(draft, {c["condition_id"]: c["python_judgment"] for c in conds}, ids, numbers)
    return [JudgmentRecord(**k.model_dump()) for k in kept], {"error": None, "removed": removed}, prov
