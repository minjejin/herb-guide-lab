"""에이전트3: 0차수 기준 재배 해석문 초안(B 단계 8번). 서술 초안만 쓰고 판정·결정을 하지 않는다.

숫자는 결정론이 만든 숫자 표(`numbers`)에서만 가져오고, `check_interpretation`이 문장마다 대조한다.
검증을 통과하지 못하면 "초안 없음"으로 승인 묶음을 만들고 흐름은 계속된다(명세 0.3 AG11 OPTIONAL).
"""
from __future__ import annotations

import math

from herb_ai.core.hashing import content_hash
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.round0 import BaselineReport
from herb_ai.llm.client import Provenance, LLMFailure, now
from herb_ai.llm.grounding import VERDICT_LABELS, check_interpretation
from herb_ai.llm.prompts import PROMPT_VERSION, SYSTEM_PROMPTS, prompt_hash, render_input
from herb_ai.llm.schemas import InterpretationDraft

EFFORT = "medium"   # 예시


def number_table(report: BaselineReport, feas: FeasibilityAssessment) -> dict[str, float]:
    t: dict[str, float] = {"N:n_shelves": float(report.gcms_shelf_count),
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
                numbers[f"N:{e.effect_id}:pct"] = round((math.exp(e.lnrr) - 1) * 100, 1)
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
    missing = sorted({c["condition_id"] for c in conds} - {k.condition_id for k in kept})
    return [JudgmentRecord(**k.model_dump()) for k in kept], {"error": None, "removed": removed, "missing": missing}, prov


# ---------------------------------------------------------------- D 단계(n차수, 설계 7.2절, 슬롯 S11)

def _get(obj, name: str, default=None):
    """도메인 객체와 dict를 같이 받는다(보고서가 RoundReport이거나 그 dump일 수 있다)."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _significant(ci) -> bool:
    return bool(ci) and (ci[0] > 0 or ci[1] < 0)


def draft_round_judgments(report, allowed_ids: set[str], numbers: dict[str, float], python: dict[str, dict], client,
                          source_key: str, *, reference: dict | None = None):
    """n차수 처리별 판정 기록 초안(설계 7.2절). Python 값과 같은 기록만 남는다(`check_round_judgments`).

    report: RoundReport 또는 그 dict(effects[{effect_id, treatment_id, outcome, lnrr, ci95}], comparison, arms,
    round_outcome, ledger_scoring, expectation_scoring, warnings를 읽는다). python·allowed_ids·numbers는
    `check_round_judgments` 설명과 같다. reference: 참고로만 보일 자료(예: 정지 규칙 권고).
    돌려주는 값: (list[RoundJudgmentRecord], check{"error", "removed", "n_records"}, Provenance | None)."""
    from pydantic_core import to_jsonable_python

    from herb_ai.agents.common import call
    from herb_ai.domain.round_d import RoundJudgmentRecord
    from herb_ai.llm.grounding import check_round_judgments

    effects = [to_jsonable_python(e) for e in (_get(report, "effects") or [])]
    records = []
    for arm_id in sorted(python):
        p = python[arm_id]
        tid = p["treatment_id"]
        own = sorted(set(p.get("evidence_ids") or ()))
        records.append({
            "arm_id": arm_id, "treatment_id": tid, "python_judgment": p["judgment"],
            "python_acceptance": p["acceptance_status"], "python_comparison": p.get("comparison"),
            "evidence_ids": own, "combination": bool(p.get("combination")),
            "attribution_ids": sorted(set(p.get("attribution_ids") or ())),
            "significant_effect_ids": [e["effect_id"] for e in effects
                                       if e.get("treatment_id") == tid and _significant(e.get("ci95"))],
            "number_ids": sorted(i for i in numbers if tid in i.split(":"))})
    arms = [{k: to_jsonable_python(_get(a, k)) for k in ("arm_id", "treatment_id", "role", "acceptance",
                                                           "effect_judgment", "desirability", "hold_reason")}
            for a in (_get(report, "arms") or [])]
    payload = {"round_no": _get(report, "round_no"), "report_id": _get(report, "report_id"), "records": records,
               "numbers": numbers, "arms": arms, "effects": effects,
               "comparison": to_jsonable_python(_get(report, "comparison") or []),
               "round_outcome": _get(report, "round_outcome"),
               "ledger_scoring": to_jsonable_python(_get(report, "ledger_scoring") or []),
               "expectation_scoring": to_jsonable_python(_get(report, "expectation_scoring") or []),
               "warnings": list(_get(report, "warnings") or []),
               "reference": to_jsonable_python(reference or {})}
    draft, prov, err = call(client, "draft_round_judgment", "S11", payload, source_key)
    if draft is None:
        return [], {"error": err, "removed": [], "n_records": 0}, prov
    kept, removed = check_round_judgments(draft, python, set(allowed_ids), numbers)
    out = [RoundJudgmentRecord(arm_id=k.arm_id, treatment_id=python[k.arm_id]["treatment_id"], judgment=k.judgment,
                               acceptance_status=k.acceptance_status, comparison=k.comparison,
                               evidence=list(k.evidence or []), counter_evidence=list(k.counter_evidence or []),
                               feedback_to_agent2=k.feedback_to_agent2, statement=k.statement,
                               cited_numbers=list(k.cited_numbers or []))
           for k in kept]
    missing = sorted(set(python) - {k.arm_id for k in kept})
    return out, {"error": None, "removed": removed, "n_records": len(draft.records), "missing": missing}, prov


# ---------------------------------------------------------------- E 단계 결과 문서(슬롯 S14·S15)

def _draft_e_document(task: str, slot_id: str, *, mode: str, values: dict, allowed_ids: set[str], context: dict,
                      client, source_key: str):
    """에이전트3 결과 문서 초안. 문장에는 슬롯 참조만 쓰고(숫자는 Python 슬롯 값 표에서만), 검사를 통과한 절만 남긴다.
    필수 절이 빠지면 None("초안 없음" → 연구원 직접 작성 경로). 돌려주는 값: (SlotDocument | None, check, Provenance | None)."""
    from herb_ai.agents.common import call
    from herb_ai.domain.documents import DocSection, SlotDocument
    from herb_ai.llm.grounding import check_e_document
    from herb_ai.reporting.templates import sections_for

    payload = {"slot_id": slot_id, "mode": mode,
               "sections": [{"section_id": sid, "title": title, "guidance": guide}
                            for sid, title, guide in sections_for(slot_id, mode)],
               "slots": dict(sorted(values.items())), "allowed_evidence_ids": sorted(allowed_ids), **context}
    draft, prov, err = call(client, task, slot_id, payload, source_key)
    if draft is None:
        return None, {"ok": False, "error": err, "problems": [err], "dropped": [], "kept": []}, prov
    res = check_e_document(draft, slot_id=slot_id, mode=mode, values=values, allowed_ids=allowed_ids)
    check = {"ok": res.ok, "error": None, "problems": res.problems, "dropped": res.dropped, "kept": res.kept}
    if not res.ok:
        return None, check, prov
    keep = set(res.kept)
    secs = [DocSection(section_id=s.section_id, body=s.body, cited_ids=list(s.cited_ids or []))
            for s in draft.sections if s.section_id in keep]
    bad_q = {d["section_id"] for d in res.dropped if str(d["section_id"]).startswith("open_question:")}
    qs = [q for i, q in enumerate(draft.open_questions or []) if f"open_question:{i}" not in bad_q]
    doc = SlotDocument(doc_id=f"DOC-{slot_id}-{source_key}", slot_id=slot_id, mode=mode, sections=secs,
                       open_questions=qs, provenance=prov.model_dump(mode="json") if prov else None,
                       dropped=res.dropped)
    return doc, check, prov


def draft_report(*, mode: str, values: dict, allowed_ids: set[str], context: dict, client, source_key: str):
    """S14 확인 재배 결과 보고서 초안(GUIDE·REPORT_ONLY 모드)."""
    return _draft_e_document("draft_e_report", "S14", mode=mode, values=values, allowed_ids=allowed_ids,
                             context=context, client=client, source_key=source_key)


def draft_guide_text(*, values: dict, allowed_ids: set[str], context: dict, client, source_key: str):
    """S15 생장 가이드 설명문 초안(GUIDE 모드만). 실제 Claude 경로도 같은 스키마(EDocumentDraft)를 쓴다."""
    return _draft_e_document("draft_guide_text", "S15", mode="GUIDE", values=values, allowed_ids=allowed_ids,
                             context=context, client=client, source_key=source_key)
