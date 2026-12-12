"""B 단계 7번: 데이터 잠금 검사와 기준 데이터 계산(결정론). `agents`·`llm`을 import하지 않는다.

계산(모두 log 척도, 방법과 예시값은 method_trace에 남긴다):
- 성분명 매핑: 카탈로그 성분 사전과 동의어. 미등록 이름은 격리하고 연구원이 DATA_LOCK에서 매핑한다.
- 식물별 상대 조성(%) = 성분 함량 / 매핑된 전체 성분 함량 합 × 100. 미검출은 검출 한계×대체 계수(예시)로 바꾼다.
- 품종 기준 향 = 식물별 상대 조성의 기하평균(0차수 실측, MEASURED).
- 분산 성분: 선반을 묶음으로 한 일원 무작위 효과(ANOVA 적률 추정). 선반 효과, 가장자리 효과.
- 필요한 반복 수(선반 단위): n = 2(z_{1-α/2}+z_{1-β})²·σ²_unit / ln(r)², σ²_unit = σ²_선반 + σ²_식물/m.
"""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import NormalDist

from herb_ai.domain.catalog import CriteriaCatalog
from herb_ai.domain.round0 import BaselineReport, CompoundStats, GcmsRow, HarvestRow, Round0Plan
from herb_ai.knowledge.criteria import chemotype_from_values


def map_compounds(rows: list[GcmsRow], catalog: CriteriaCatalog, manual: dict[str, str]) -> tuple[dict, list[str]]:
    """원래 이름 → 성분 ID. 매핑되지 않은 이름 목록."""
    mapping, unknown = {}, set()
    for r in rows:
        if r.compound_raw in mapping:
            continue
        if r.compound_raw in manual:
            mapping[r.compound_raw] = manual[r.compound_raw]
            continue
        c = catalog.compound_by_name(r.compound_raw)
        if c:
            mapping[r.compound_raw] = c.id
        else:
            unknown.add(r.compound_raw)
    return mapping, sorted(unknown)


def completeness(plan: Round0Plan, harvest: list[HarvestRow], gcms: list[GcmsRow],
                 excluded: set[str]) -> dict:
    planned = {p.plant_id for p in plan.plants}
    got = {h.plant_id for h in harvest}
    sampled = set(plan.gcms_samples)
    gc = {g.plant_id for g in gcms}
    return {
        "planned_plants": len(planned), "harvest_rows": len(got & planned),
        "missing_harvest": sorted(planned - got - excluded),
        "unplanned_harvest": sorted(got - planned),
        "missing_fresh_weight": sorted(h.plant_id for h in harvest if h.fresh_weight_g is None),
        "planned_gcms": len(sampled), "missing_gcms": sorted(sampled - gc - excluded),
        "unplanned_gcms": sorted(gc - sampled),
        "batches": sorted({g.batch_id for g in gcms}),
        "excluded": sorted(excluded),
    }


def _anova(groups: dict[str, list[float]]) -> tuple[float | None, float | None, dict[str, float]]:
    """일원 무작위 효과. (σ²_식물, σ²_선반, 선반 효과)."""
    gs = {k: v for k, v in groups.items() if v}
    N = sum(len(v) for v in gs.values())
    G = len(gs)
    if N == 0:
        return None, None, {}
    grand = sum(sum(v) for v in gs.values()) / N
    means = {k: sum(v) / len(v) for k, v in gs.items()}
    eff = {k: m - grand for k, m in means.items()}
    if N - G <= 0:
        return None, None, eff
    msw = sum((x - means[k]) ** 2 for k, v in gs.items() for x in v) / (N - G)
    if G < 2:
        return msw, None, eff
    msb = sum(len(v) * (means[k] - grand) ** 2 for k, v in gs.items()) / (G - 1)
    n0 = (N - sum(len(v) ** 2 for v in gs.values()) / N) / (G - 1)
    return msw, max(0.0, (msb - msw) / n0), eff


def _edge_effect(values: dict[str, float], plan: Round0Plan, shelf_eff: dict[str, float]) -> float | None:
    pos = {p.plant_id: p for p in plan.plants}
    e = [v - shelf_eff.get(pos[k].shelf_id, 0.0) for k, v in values.items() if pos[k].edge]
    c = [v - shelf_eff.get(pos[k].shelf_id, 0.0) for k, v in values.items() if not pos[k].edge]
    if not e or not c:
        return None
    return sum(e) / len(e) - sum(c) / len(c)


def shelves_needed(var_plant: float | None, var_shelf: float | None, m: int, target: dict) -> int | None:
    if var_plant is None:
        return None
    vs = var_shelf or 0.0
    s2 = vs + var_plant / max(m, 1)
    z = NormalDist().inv_cdf(1 - target["alpha"] / 2) + NormalDist().inv_cdf(target["power"])
    n = 2 * z * z * s2 / math.log(target["detect_ratio"]) ** 2
    return max(2, math.ceil(n))


def _stats(name: str, per_plant: dict[str, float], plan: Round0Plan, unit: str | None, detected_share: float,
           m: int, rel: dict[str, float] | None = None) -> CompoundStats:
    pos = {p.plant_id: p for p in plan.plants}
    logs = {k: math.log(v) for k, v in per_plant.items() if v and v > 0}
    groups: dict[str, list[float]] = defaultdict(list)
    for k, v in logs.items():
        groups[pos[k].shelf_id].append(v)
    vp, vs, eff = _anova(groups)
    n = len(logs)
    gm = math.exp(sum(logs.values()) / n) if n else None
    rel_gm = rel_sd = None
    if rel:
        rl = [math.log(v) for v in rel.values() if v > 0]
        if rl:
            rel_gm = math.exp(sum(rl) / len(rl))
            mu = sum(rl) / len(rl)
            rel_sd = math.sqrt(sum((x - mu) ** 2 for x in rl) / (len(rl) - 1)) if len(rl) > 1 else None
    return CompoundStats(compound_id=name, n=n, detected_share=detected_share, rel_pct_geomean=rel_gm,
                         rel_pct_sd_log=rel_sd, conc_geomean=gm, unit=unit, var_plant=vp, var_shelf=vs,
                         shelf_effect_log={k: round(v, 4) for k, v in eff.items()},
                         edge_effect_log=_edge_effect(logs, plan, eff),
                         shelves_needed=shelves_needed(vp, vs, m, plan.replicate_target))


def baseline_report(report_id: str, plan: Round0Plan, harvest: list[HarvestRow], gcms: list[GcmsRow],
                    mapping: dict[str, str], excluded: set[str], catalog: CriteriaCatalog,
                    key_compounds: list[str], data_lock_id: str) -> BaselineReport:
    f = catalog.rules.feasibility
    warnings, trace = [], []
    trace.append(f"미검출은 검출 한계×{f.lod_replacement_factor}(예시)로 바꿔 log 계산")
    conc: dict[str, dict[str, float]] = defaultdict(dict)       # 성분 → 식물 → 함량
    detected: dict[str, dict[str, bool]] = defaultdict(dict)
    units: dict[str, str] = {}
    for g in gcms:
        if g.plant_id in excluded or g.sample_id in excluded or g.compound_raw not in mapping:
            continue
        cid = mapping[g.compound_raw]
        lod = g.lod or 0.0
        is_det = g.conc is not None and g.conc >= lod and g.conc > 0
        v = g.conc if is_det else (lod * f.lod_replacement_factor if lod > 0 else None)
        if v is None:
            continue
        # 같은 식물·성분이 여러 행이면(동의어 중복 등) 더한다
        conc[cid][g.plant_id] = conc[cid].get(g.plant_id, 0.0) + v
        detected[cid][g.plant_id] = detected[cid].get(g.plant_id, False) or is_det
        units[cid] = g.unit
    plants = sorted({p for d in conc.values() for p in d})
    totals = {p: sum(conc[c].get(p, 0.0) for c in conc) for p in plants}
    rel = {c: {p: conc[c][p] / totals[p] * 100 for p in conc[c] if totals[p] > 0} for c in conc}
    m = plan.protocol.gcms_plants_per_shelf
    comps = []
    for c in sorted(conc):
        share = sum(detected[c].values()) / len(detected[c]) if detected[c] else 0.0
        st = _stats(c, conc[c], plan, units.get(c), share, m, rel[c])
        if share < 0.5:   # 예시: 시료 절반 미만에서만 검출되면 분산·반복 수를 계산하지 않는다
            st = st.model_copy(update={"var_plant": None, "var_shelf": None, "shelves_needed": None,
                                       "edge_effect_log": None, "shelf_effect_log": {}})
        comps.append(st)
    fw = {h.plant_id: h.fresh_weight_g for h in harvest if h.fresh_weight_g and h.plant_id not in excluded}
    fw_stats = _stats("FRESH_WEIGHT", fw, plan, "g_per_plant", 1.0, plan.layout.plants_per_shelf) if fw else None

    values = {c.compound_id: c.rel_pct_geomean for c in comps if c.detected_share >= 0.5}
    chem = chemotype_from_values(values, catalog)
    needed = [c.shelves_needed for c in comps if c.compound_id in key_compounds and c.shelves_needed]
    n_shelves = len(plan.layout.shelves)
    if n_shelves <= 2:
        warnings.append(f"선반 {n_shelves}개: 선반 분산의 자유도가 {n_shelves - 1}이라 선반 분산 추정이 불안정하다. "
                        "필요 반복 수는 대략값으로만 본다")
    if any(c.var_shelf == 0.0 for c in comps if c.compound_id in key_compounds):
        warnings.append("일부 핵심 성분의 선반 분산 추정이 0 이하로 나와 0으로 잘랐다(과소추정 가능)")
    for k in key_compounds:
        if k not in conc:
            warnings.append(f"목표 핵심 성분 {k}가 GC-MS 결과에 없다(미검출 또는 성분명 매핑 필요)")
    t = plan.replicate_target
    trace.append(f"필요 반복 수: 핵심 성분 {round((t['detect_ratio'] - 1) * 100)}% 차이, α={t['alpha']}, "
                 f"검정력 {t['power']}(예시), 선반당 시료 {m}주 기준")
    return BaselineReport(report_id=report_id, project_id=plan.project_id, plan_id=plan.plan_id,
                          cultivar=plan.cultivar, chemotype=chem, compounds=comps, fresh_weight=fw_stats,
                          key_compounds=key_compounds, shelves_needed_max=max(needed) if needed else None,
                          plants_per_shelf_sampled=m, data_lock_id=data_lock_id, warnings=warnings,
                          method_trace=trace)
