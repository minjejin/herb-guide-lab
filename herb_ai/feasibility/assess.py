"""실현 가능성 판정 (명세 4.1 8번, 단계안 5장). 결정론. `agents`·`llm`을 import하지 않는다.

- 1차(준비 2번): R-F1만. 근거 DB가 아직 없어 "유도 근거 없음"이 항상 참이므로 결과는 잠정이다.
- 2차(준비 4번 뒤): R-F1 → R-F2 → R-F3. 이동 구간은 확실성 높음·중간 묶음의 수치 효과만 쓴다.
모든 기준(10배, 0.1%, 4배, 50%, 할인 가중치)은 카탈로그의 예시값이다.
한계: 논문마다 품종·측정법이 다르고, 요인 효과를 더하기만 하므로 상호작용은 반영하지 않는다.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

from herb_ai.core.quantity import Quantity, ValueKind
from herb_ai.domain.catalog import CriteriaCatalog, CropProfile
from herb_ai.domain.feasibility import CompoundFeasibility, FeasibilityAssessment
from herb_ai.domain.literature import CriterionAnswer, ExperimentRecord, QuoteStatus
from herb_ai.domain.purpose import PurposeForm
from herb_ai.knowledge.criteria import AnswerIndex, EvidenceTable, compute_chemotype


@dataclass
class CultivarBaseline:
    cultivar: str
    chemotype: str
    chemotype_estimated: bool
    values: dict[str, float] = field(default_factory=dict)          # 상대 함량(%), 기하평균
    below_lod: dict[str, bool] = field(default_factory=dict)
    evidence: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    sources: list[str] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    kind: ValueKind = ValueKind.LITERATURE     # 0차수 실측이면 MEASURED (3차 판정)


def build_cultivar_baseline(cultivar: str, records: list[ExperimentRecord], answers: list[CriterionAnswer],
                            catalog: CriteriaCatalog, crop: CropProfile | None = None) -> CultivarBaseline:
    """화학형 문헌의 V1·V2·V2N·O3 답으로 품종 기준 향(문헌값)을 만든다."""
    idx = AnswerIndex(answers)
    thr = catalog.rules.feasibility.below_lod_relative_pct
    logs: dict[str, list[float]] = defaultdict(list)
    nd: dict[str, bool] = {}
    ev: dict[str, list[str]] = defaultdict(list)
    v2_all, sources, trace = [], [], []
    for rec in sorted(records, key=lambda r: r.experiment_id):
        eid, pub = rec.experiment_id, rec.publication_key
        v1 = idx.first(eid, "V1", pub)
        name = str(v1.value or v1.answer or "") if v1 else ""
        if not name or cultivar.casefold() not in name.casefold():
            continue
        o3 = idx.answer(eid, "O3", pub)
        if o3 not in ("RELATIVE", "UNCLEAR"):
            trace.append(f"{eid}: 정량 방식 {o3} → 상대 함량이 아니어서 기준 향에 쓰지 않음")
            continue
        sources.append(eid)
        for a in idx.all(eid, "V2", pub):
            c = catalog.compound_by_name((a.item.outcome if a.item else None) or a.answer or "")
            if c is None or not isinstance(a.value, (int, float)):
                continue
            v2_all.append(a)
            ev[c.id].append(f"LIT:{eid}:V2")
            if a.value < thr:
                nd[c.id] = nd.get(c.id, True)   # 다른 문헌에서 검출로 보고했으면 False를 유지
                logs[c.id].append(math.log(max(a.value, thr * catalog.rules.feasibility.lod_replacement_factor)))
            else:
                nd[c.id] = False
                logs[c.id].append(math.log(a.value))
        for a in idx.all(eid, "V2N", pub):
            c = catalog.compound_by_name(a.answer or "")
            if c is None:
                continue
            nd.setdefault(c.id, True)
            ev[c.id].append(f"LIT:{eid}:V2N")
    chem, est = compute_chemotype(v2_all, catalog, cultivar, crop) if v2_all else ("UNCLEAR", False)
    if not v2_all and crop:
        chem, est = compute_chemotype([], catalog, cultivar, crop)
    values = {c: math.exp(sum(v) / len(v)) for c, v in logs.items()}
    if not sources:
        trace.append(f"품종 '{cultivar}'의 화학형 문헌 답이 없음")
    return CultivarBaseline(cultivar=cultivar, chemotype=chem, chemotype_estimated=est, values=values,
                            below_lod=nd, evidence=ev, sources=sources, trace=trace)


def _rule_values(catalog: CriteriaCatalog) -> dict[str, float]:
    f = catalog.rules.feasibility
    return {"rf1_lod_multiple": f.rf1_lod_multiple, "below_lod_relative_pct": f.below_lod_relative_pct,
            "cap_log_ratio": f.cap_log_ratio, "rf2_missing_share": f.rf2_missing_share,
            "rf3_partial_share": f.rf3_partial_share, "lod_replacement_factor": f.lod_replacement_factor}


def _per_compound(form: PurposeForm, base: CultivarBaseline) -> list[CompoundFeasibility]:
    out = []
    for tc in form.target_aroma.compounds:
        b = None
        if tc.compound_id in base.values:
            b = Quantity(value=base.values[tc.compound_id], unit="pct_relative", kind=base.kind,
                         evidence_ids=tuple(sorted(set(base.evidence[tc.compound_id]))))
        out.append(CompoundFeasibility(
            compound_id=tc.compound_id, weight=tc.weight, baseline=b,
            target=Quantity(value=tc.target_pct, unit="pct_relative", kind=ValueKind.USER_INPUT,
                            evidence_ids=(f"USR:{form.project_id}:target:{tc.compound_id}",),
                            is_example=form.example_values),
            below_lod_baseline=base.below_lod.get(tc.compound_id),
            evidence_ids=sorted(set(base.evidence.get(tc.compound_id, [])))))
    return out


def _induction_evidence(compound: str, table: EvidenceTable | None, catalog: CriteriaCatalog) -> list[str]:
    if table is None:
        return []
    usable = set(catalog.rules.feasibility.usable_certainty)
    cells = {c.cell_id: c for c in table.cells}
    out = []
    for b in table.bundles:
        if b.outcome.split("@")[0] == compound and b.direction == "UP" and b.certainty.value in usable:
            if any(cells[cid].quote_status == QuoteStatus.VERIFIED for cid in b.cell_ids):
                out.append(b.bundle_id)
    return out


def _rf1(per: list[CompoundFeasibility], table, catalog, trace: list[str]) -> list[str]:
    f = catalog.rules.feasibility
    hits = []
    for cf in per:
        if cf.below_lod_baseline:
            need = cf.target.value >= f.rf1_lod_multiple * f.below_lod_relative_pct
            cf.induction_evidence = _induction_evidence(cf.compound_id, table, catalog)
            if need and not cf.induction_evidence:
                hits.append(cf.compound_id)
                trace.append(f"R-F1: {cf.compound_id} 품종 기준 향에서 검출 한계 미만, 목표 {cf.target.value}% ≥ "
                             f"{f.rf1_lod_multiple}×{f.below_lod_relative_pct}%(예시), 유도 근거 없음")
    return hits


def assess_stage1(assessment_id: str, form: PurposeForm, base: CultivarBaseline,
                  catalog: CriteriaCatalog) -> FeasibilityAssessment:
    trace = ["1차 판정(화학형 점검): R-F1만 적용. 근거 DB가 비어 있어 결과는 잠정이다"] + base.trace
    per = _per_compound(form, base)
    for cf in per:
        if cf.below_lod_baseline is None:
            trace.append(f"{cf.compound_id}: 품종 문헌에 함량·미검출 정보 없음 → R-F1 판단 불가")
    hits = _rf1(per, None, catalog, trace)
    if hits:
        verdict = "DIFFICULT"
        trace.append(f"품종 변경 후보(잠정): {', '.join(hits)}. 2차 판정에서 유도 근거로 다시 판정한다")
    else:
        verdict = "NOT_ASSESSED"
        trace.append("R-F1 해당 없음. 이동 가능 여부(R-F2·R-F3)는 2차 판정에서 계산한다")
    return FeasibilityAssessment(
        assessment_id=assessment_id, project_id=form.project_id, stage=1, cultivar=base.cultivar,
        verdict=verdict, provisional=True, cultivar_chemotype=base.chemotype, per_compound=per,
        rule_trace=trace, rule_values=_rule_values(catalog))


def _clr(values: dict[str, float]) -> dict[str, float]:
    logs = {k: math.log(v) for k, v in values.items()}
    m = sum(logs.values()) / len(logs)
    return {k: v - m for k, v in logs.items()}


def movable_shifts(compounds: list[str], chemotype: str, table: EvidenceTable, catalog: CriteriaCatalog,
                   trace: list[str], lab_factors: set[str] | None = None
                   ) -> dict[str, tuple[float, float, list[str]]]:
    """성분별 (최대 음 이동, 최대 양 이동, 근거 묶음 ID) - log 공간, 할인 가중치 적용, 상한 적용.
    lab_factors가 있으면 그 요인(연구실에서 1차수로 시험할 수 있는 요인)의 묶음만 쓴다(2026-12-18: 조절할 수 없는
    요인의 근거로 '도달 가능'이 나오던 문제)."""
    f = catalog.rules.feasibility
    usable = set(f.usable_certainty)
    cap = math.log(f.cap_log_ratio)
    out = {}
    skipped: set[str] = set()
    for comp in compounds:
        per_factor: dict[str, list[float]] = defaultdict(list)
        ids = []
        for b in table.bundles:
            if b.outcome.split("@")[0] != comp or b.pooled_lnrr is None or b.certainty.value not in usable:
                continue
            if chemotype != "UNCLEAR" and b.chemotype not in (chemotype, "-"):
                continue
            if lab_factors is not None and b.factor not in lab_factors:
                skipped.add(b.factor)
                continue
            tw = [table.assessments[e].transfer_weight for e in b.experiment_ids]
            per_factor[b.factor].append(b.pooled_lnrr * (sum(tw) / len(tw)))
            ids.append(b.bundle_id)
        if not per_factor:
            continue
        up = min(cap, sum(max(0.0, max(v)) for v in per_factor.values()))
        down = max(-cap, sum(min(0.0, min(v)) for v in per_factor.values()))
        out[comp] = (down, up, ids)
        trace.append(f"{comp}: 이동 폭 log({math.exp(down):.2f}~{math.exp(up):.2f}배), 근거 {', '.join(ids)}")
    if skipped:
        trace.append(f"연구실에서 1차수로 시험할 수 없는 요인의 묶음은 이동 폭에서 뺐다: {', '.join(sorted(skipped))}")
    return out


def _mean_shift(gaps: dict[str, float], shifts: dict[str, tuple[float, float, list[str]]]) -> float:
    """모든 성분에 공통으로 뺄 평균 log 이동을 구한다(명세 4.1 8번).

    평균 m에서 간극 g를 채우려면 lo ≤ g + m ≤ hi여야 한다. 구간이 겹치지
    않으면 구간 밖으로 벗어난 거리 제곱합의 기울기가 0인 지점을 이분 탐색한다.
    근거가 없는 성분은 평균의 상·하한에 이동량을 더하지 않고 판정을 보류한다.
    """
    lower = sum(lo for lo, _, _ in shifts.values()) / len(gaps)
    upper = sum(hi for _, hi, _ in shifts.values()) / len(gaps)
    intervals = [(lo - gaps[c], hi - gaps[c]) for c, (lo, hi, _) in shifts.items()]
    for _ in range(60):
        m = (lower + upper) / 2
        residual = sum(m - min(max(m, lo), hi) for lo, hi in intervals)
        if residual == 0:
            return m
        if residual > 0:
            upper = m
        else:
            lower = m
    return (lower + upper) / 2


def assess_stage2(assessment_id: str, form: PurposeForm, base: CultivarBaseline, table: EvidenceTable,
                  catalog: CriteriaCatalog, stage: int = 2, lab_factors: set[str] | None = None
                  ) -> FeasibilityAssessment:
    """2차(문헌 기준 향)와 3차(0차수 실측 기준 향) 판정. 규칙은 같고 품종 기준 향만 다르다."""
    f = catalog.rules.feasibility
    label = "2차 판정(문헌 기반)" if stage == 2 else "3차 판정(0차수 실측 기반)"
    trace = [f"{label}: R-F1 → R-F2 → R-F3"] + base.trace
    per = _per_compound(form, base)
    hits = _rf1(per, table, catalog, trace)
    common = dict(assessment_id=assessment_id, project_id=form.project_id, stage=stage, cultivar=base.cultivar,
                  provisional=False, cultivar_chemotype=base.chemotype, rule_values=_rule_values(catalog))
    if hits:
        return FeasibilityAssessment(verdict="DIFFICULT", per_compound=per, rule_trace=trace, **common)

    lod_sub = f.below_lod_relative_pct * f.lod_replacement_factor
    known = {}
    for cf in per:
        if cf.baseline is not None:
            known[cf.compound_id] = max(cf.baseline.value, lod_sub) if not cf.below_lod_baseline else lod_sub
        elif cf.below_lod_baseline:
            known[cf.compound_id] = lod_sub
            trace.append(f"{cf.compound_id}: 미검출 → 검출 한계×{f.lod_replacement_factor}(예시)로 대체")
    target = {cf.compound_id: max(cf.target.value, lod_sub) for cf in per if cf.compound_id in known}
    shifts = (movable_shifts(list(known), base.chemotype, table, catalog, trace, lab_factors)
              if len(known) >= 2 else {})
    if len(known) >= 2:
        cb, ct = _clr(known), _clr(target)
        gaps = {c: ct[c] - cb[c] for c in known}
        mid = _mean_shift(gaps, shifts)
        resid_sq = base_sq = 0.0
        for cf in per:
            if cf.compound_id not in known:
                continue
            gap = gaps[cf.compound_id]
            cf.gap_clr = gap
            base_sq += gap ** 2
            if cf.compound_id in shifts:
                lo, hi, ids = shifts[cf.compound_id]
                rng = (lo - mid, hi - mid)
                cf.movable_range_clr = rng
                residual = gap - min(max(gap, rng[0]), rng[1])
                cf.reachable = abs(residual) <= 1e-12  # 경계의 부동소수점 오차
                cf.evidence_ids = sorted(set(cf.evidence_ids) | set(ids))
                if not cf.reachable:
                    resid_sq += residual ** 2
            else:
                resid_sq += gap ** 2
        baseline_distance, best_distance = math.sqrt(base_sq), math.sqrt(resid_sq)
    else:
        trace.append("품종 기준 향을 아는 목표 성분이 2개 미만 → 간극(clr)을 계산할 수 없음")
        baseline_distance = best_distance = None

    total_w = sum(cf.weight for cf in per)
    missing_w = sum(cf.weight for cf in per if cf.reachable is None)
    reach_w = sum(cf.weight for cf in per if cf.reachable)
    share = reach_w / total_w if total_w else 0.0
    if missing_w / total_w > f.rf2_missing_share:
        verdict = "INSUFFICIENT_EVIDENCE"
        trace.append(f"R-F2: 이동 근거 없는 성분 가중 비중 {missing_w / total_w:.2f} > {f.rf2_missing_share}(예시)")
    elif share == 1.0:
        verdict = "REACHABLE"; trace.append("R-F3: 모든 성분의 간극이 이동 폭 안")
    elif share >= f.rf3_partial_share:
        verdict = "PARTIAL"; trace.append(f"R-F3: 도달 가중 비중 {share:.2f} ≥ {f.rf3_partial_share}(예시)")
    else:
        verdict = "DIFFICULT"; trace.append(f"R-F3: 도달 가중 비중 {share:.2f} < {f.rf3_partial_share}(예시)")
    return FeasibilityAssessment(verdict=verdict, per_compound=per, reachable_weight_share=share,
                                 baseline_distance=baseline_distance, best_reachable_distance=best_distance,
                                 rule_trace=trace, **common)
