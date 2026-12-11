"""규칙표(결정론). 에이전트1의 답(CriterionAnswer)만 입력으로 받아 포함·제외, 데이터 층, 실험 위험,
연구 그룹, 묶음, 확실성, 근거 거리, 실현 가능성을 계산한다.

모든 수치·임계값은 **예시값**이다(질문표 v2.1 ⑥, 명세 0.5.3, 단계안 5장). 시범 운영 뒤 조정한다.
학술지 영향력·인용 수·출판 연도는 입력에 넣지 않는다.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass, field

RULE_VERSION = "stage-a-rules-0.1(예시값)"

# ------------------------------------------------------------------ 예시값
EX = {
    "v3_ratio": 2.0,                 # V3: 1위가 2위의 2배 이상이면 1위 성분형 (예시)
    "certainty_min_experiments": 2,  # 독립 실험 2개 이하 → 한 단계 낮춤 (예시)
    "inconsistency_share": 1 / 3,    # 반대 방향 1/3 이상 → 낮춤 (예시)
    "min_groups_upgrade": 2,         # 서로 다른 연구 그룹 2곳 이상 같은 방향 → 한 단계 올림 (예시)
    "transfer_weight": {             # 재배 방식별 효과 할인 (예시, 단계안 5장)
        ("plant_factory_growth_chamber", "hydroponic"): 1.0,
        ("plant_factory_growth_chamber", "substrate"): 0.8,
        ("plant_factory_growth_chamber", "soil"): 0.8,
        ("greenhouse", "*"): 0.5,
        ("field", "*"): 0.25,
    },
    "transfer_weight_unclear": 0.5,  # 시설 불명확 → 온실값 적용 (예시, 검수 질문)
    "effect_cap_log": math.log(4),   # 합산 효과 상한 4배 (예시)
    "lod_rel_percent": 0.05,         # 상대 함량(%)의 검출 한계 가정 (예시)
    "rf1_lod_multiple": 10,          # R-F1: 목표가 LOD의 10배 이상 (예시)
    "rf2_weight_share": 0.5,         # R-F2: 가중치 50% 초과 성분에 근거 없음 (예시)
    "rf3_partial_share": 0.5,        # R-F3: 도달 가중 비중 0.5 이상이면 부분 (예시)
}

CERT_LEVELS = ["높음", "중간", "낮음", "매우 낮음"]

# ------------------------------------------------------------------ ① 1차 선별


def screening_decision(ans: dict[str, dict]) -> dict:
    """ans: question_id → CriterionAnswer. 반환 {decision: 포함|참고|제외, tags, reasons, rule_trace}."""
    a = lambda q: (ans.get(q) or {}).get("answer")  # noqa: E731
    trace, tags = [], []
    if a("S1") == "no":
        return {"decision": "제외", "tags": [], "reasons": ["S1=아니오(Ocimum 아님)"], "rule_trace": ["S1"]}
    if a("S2") == "no":
        return {"decision": "제외", "tags": [], "reasons": ["S2=아니오(정유·향·생육 미측정)"], "rule_trace": ["S2"]}
    if a("S3") == "yes":
        return {"decision": "제외", "tags": [], "reasons": ["S3=예(수확 후 처리만 조작)"], "rule_trace": ["S3"]}
    s5 = a("S5")
    if s5 == "treatment_experiment":
        decision = "포함"; trace.append("S5=처리 실험→본 근거")
    elif s5 == "review_meta":
        decision = "참고"; tags.append("인용 추적"); trace.append("S5=종설·메타분석→인용 추적 태그")
    elif s5 in ("observational", "method_mechanism"):
        decision = "참고"; tags.append("참고"); trace.append(f"S5={s5}→참고 태그")
    elif s5 == "other":
        decision = "참고"; tags.append("기타(연구원 확인)"); trace.append("S5=기타→참고(예시 규칙)")
    else:
        decision = "포함"; tags.append("원문 확인(S5 불명확)"); trace.append("S5 불명확→원문 단계로(제외 사유 아님)")
    for q in ("S1", "S2"):
        if a(q) == "unclear":
            tags.append(f"원문 확인({q} 불명확)")
    if a("S7") == "microgreen_sprout":
        tags.append("마이크로그린 범위")
    return {"decision": decision, "tags": tags, "reasons": [], "rule_trace": trace}


# ------------------------------------------------------------------ V3 화학형


def chemotype_from_v2(components: list[tuple[str, float]], name_map: dict[str, str]) -> str:
    """components: [(성분 키, 함량%)] 대조구 주성분. name_map: 성분 키 → 화학형 이름(카탈로그).

    규칙(v2.1, 예시 배수 2): 1위가 2위의 2배 이상 → 1위 성분형, 아니면 1위·2위 두 성분 혼합형."""
    comps = sorted([c for c in components if c[1] is not None], key=lambda x: -x[1])
    if not comps:
        return "불명확"
    short = lambda k: name_map.get(k, k).replace("형", "").split("(")[0]  # noqa: E731
    if len(comps) == 1 or comps[0][1] >= EX["v3_ratio"] * comps[1][1]:
        return name_map.get(comps[0][0], comps[0][0] + "형")
    return f"{short(comps[0][0])}-{short(comps[1][0])}형"


# ------------------------------------------------------------------ ② 데이터 층


def data_layer(ans: dict[str, dict]) -> str:
    a = lambda q: (ans.get(q) or {}).get("answer")  # noqa: E731
    if a("E5") == "yes" and a("E6") == "yes":
        return "수치+분산"
    if a("E5") == "yes":
        return "수치"
    if a("E7") == "yes":
        return "방향"
    if a("E8") == "yes":
        return "방향(효과 없음)"
    return "없음"


# ------------------------------------------------------------------ ⑤ 실험 위험
RISK_MAP = {
    "R1": {"matches_independent_unit": "낮음", "pseudo_replication": "높음", "unclear": "우려"},
    "R2": {"same_or_reason": "낮음", "not_reported": "우려", "differs_no_reason": "높음"},
    "R3": {"standards_or_RI_and_library": "낮음", "library_only": "우려", "not_described": "높음"},
    "R4": {"yes": "낮음", "no": "우려"},
    "R5": {"all": "낮음", "partial_with_criteria": "우려", "partial_no_criteria": "높음"},
    "R7": {"matched_measured": "낮음", "described_only": "우려", "differs_or_not_reported": "높음"},
    "R8": {"blind": "낮음", "not_blind_or_not_reported": "우려"},
}
_RANK = {"낮음": 0, "우려": 1, "높음": 2}


def experiment_risk(ans: dict[str, dict], absolute_layer: bool) -> dict:
    a = lambda q: (ans.get(q) or {}).get("answer")  # noqa: E731
    per = {}
    for q, m in RISK_MAP.items():
        v = a(q)
        if q == "R4" and not absolute_layer:
            continue                                 # R4는 절대 함량 층에만 적용
        if v in m:
            per[q] = m[v]
        elif v in (None, "unclear") and q not in ("R4", "R8"):
            per[q] = "우려" if q != "R3" else per.get(q, "우려")
    trace = []
    if per.get("R1") == "높음" and a("R6") == "yes" and a("R6b") == "yes":
        per["R1"] = "우려"
        trace.append("R1 높음 → 우려(R6·R6b 예, 완화 조건)")
    overall = max(per.values(), key=lambda x: _RANK[x]) if per else "우려"
    return {"overall": overall, "per_question": per, "rule_trace": trace}


# ------------------------------------------------------------------ 연구 그룹


def _norm_name(n: str) -> str:
    n = re.sub(r"[^a-z ]", "", (n or "").lower().replace("-", " "))
    parts = n.split()
    return parts[-1] if parts else ""


def research_groups(pubs: dict[str, dict]) -> dict[str, str]:
    """pubs: pub_id → {authors: [{name, institutions}]}. 반환 pub_id → group_id.

    규칙(예시): 두 논문이 (a) 같은 교신 후보(마지막 저자) 성(姓)+같은 기관을 공유하거나 (b) 저자 성 3개 이상을
    공유하면 같은 연구 그룹으로 묶는다(합집합). 애매한 병합은 연구원이 검수한다."""
    ids = list(pubs)
    parent = {i: i for i in ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def sig(p):
        au = p.get("authors") or []
        names = {_norm_name(a["name"]) for a in au if a.get("name")}
        last = au[-1] if au else {}
        insts = {i for a in au for i in (a.get("institutions") or [])}
        return names, (_norm_name(last.get("name", "")), frozenset(last.get("institutions") or [])), insts

    sigs = {i: sig(pubs[i]) for i in ids}
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            i, j = ids[x], ids[y]
            ni, (li, lii), ii = sigs[i]
            nj, (lj, lij), ij = sigs[j]
            same_last = li and li == lj and (lii & lij or ii & ij)
            if same_last or len(ni & nj) >= 3:
                parent[find(i)] = find(j)
    roots = sorted({find(i) for i in ids})
    gid = {r: f"G{k + 1:03d}" for k, r in enumerate(roots)}
    return {i: gid[find(i)] for i in ids}


# ------------------------------------------------------------------ 효과 크기


def effect_size(e: dict) -> dict:
    """효과 행(04_effects) → lnRR·분산·방향. 수치가 없으면 방향 층."""
    mc, mt = e.get("mean_ctrl"), e.get("mean_trt")
    out = {"lnRR": None, "var": None, "direction": None, "layer": "방향"}
    sig = e.get("significance")
    if isinstance(mc, (int, float)) and isinstance(mt, (int, float)) and mc > 0 and mt > 0:
        out["lnRR"] = math.log(mt / mc)
        out["layer"] = "수치"
        n = e.get("n")
        dt, sc, st = e.get("dispersion_type"), e.get("disp_ctrl"), e.get("disp_trt")
        if n and dt in ("SD", "SE") and isinstance(sc, (int, float)) and isinstance(st, (int, float)):
            if dt == "SE":
                sc, st = sc * math.sqrt(n), st * math.sqrt(n)
            out["var"] = st ** 2 / (n * mt ** 2) + sc ** 2 / (n * mc ** 2)
            out["layer"] = "수치+분산"
        if sig == "ns":
            out["direction"] = "효과 없음"
        else:
            out["direction"] = "증가" if out["lnRR"] > 0 else ("감소" if out["lnRR"] < 0 else "효과 없음")
    else:
        d = e.get("direction_reported")
        out["direction"] = {"up": "증가", "down": "감소", "none": "효과 없음"}.get(d)
        if sig == "ns":
            out["direction"] = "효과 없음"
    return out


# ------------------------------------------------------------------ 근거 거리


def evidence_distance(species: str, chemotype: str, bundle_chemotype: str, aroma: bool) -> int:
    sp = (species or "").lower()
    if "basilicum" not in sp:
        return 2 if "ocimum" in sp or sp.startswith("o.") else 2
    if not aroma:
        return 0
    if chemotype in (None, "", "불명확") or chemotype.endswith("(추정)") and False:
        return 1
    return 0 if chemotype == bundle_chemotype else 1


# ------------------------------------------------------------------ 묶음과 확실성


def bundle_key(row: dict) -> tuple:
    """묶음 축: 질문(요인·결과), 화학형(향만), 결과 정의, 처리 방향·단위, 생육 단계."""
    aroma = row["outcome_domain"] == "향"
    return (row["factor"], row["contrast_class"], row["outcome"],
            row["chemotype"] if aroma else "-",
            row["outcome_def"], row["stage"])


def certainty(rows: list[dict]) -> dict:
    """rows: 한 묶음의 효과 행(실험별 대표 1행으로 요약된 것). 확실성과 낮춘 이유."""
    level, trace = 0, []
    exps = {r["experiment_id"] for r in rows}
    if len(exps) <= EX["certainty_min_experiments"]:
        level += 1; trace.append(f"독립 실험 {len(exps)}개(≤{EX['certainty_min_experiments']})")
    dirs = [r["direction"] for r in rows if r["direction"]]
    major = max(set(dirs), key=dirs.count) if dirs else None
    low = [r for r in rows if r["risk"] != "높음"]
    if any(r["risk"] == "높음" for r in rows):
        if not low:
            level += 2; trace.append("모든 실험이 위험 높음(두 단계)")
        else:
            d2 = [r["direction"] for r in low if r["direction"]]
            m2 = max(set(d2), key=d2.count) if d2 else None
            if m2 != major:
                level += 1; trace.append("위험 높음 실험 제외 시 방향 바뀜")
    if dirs and sum(d != major for d in dirs) / len(dirs) >= EX["inconsistency_share"]:
        level += 1; trace.append("반대·다른 방향 1/3 이상")
    num = [r for r in rows if r["lnRR"] is not None and r["var"]]
    if num:
        w = [1 / r["var"] for r in num]
        pooled = sum(wi * r["lnRR"] for wi, r in zip(w, num)) / sum(w)
        se = math.sqrt(1 / sum(w))
        ci = (pooled - 1.96 * se, pooled + 1.96 * se)
        if ci[0] <= 0 <= ci[1]:
            level += 1; trace.append(f"통합 효과 95% 신뢰구간이 0 포함({ci[0]:.2f}~{ci[1]:.2f})")
    else:
        pooled, ci = None, None
        level += 1; trace.append("분산 있는 수치 층 없음(통합 신뢰구간 계산 불가·방향 층만 포함, 예시 규칙)")
    if rows and all(r["distance"] == 2 for r in rows):
        level += 1; trace.append("근거 거리 2만")
    groups = {r["group_id"] for r in rows if r["direction"] == major and r["distance"] == 0}
    if level > 0 and len(groups) >= EX["min_groups_upgrade"] and major in ("증가", "감소"):
        level -= 1; trace.append(f"서로 다른 연구 그룹 {len(groups)}곳 같은 방향 → 한 단계 올림")
    level = min(level, 3)
    return {"certainty": CERT_LEVELS[level], "direction": major, "pooled_lnRR": pooled, "ci95": ci,
            "n_experiments": len(exps), "n_groups_same_direction_d0": len(groups), "rule_trace": trace}


# ------------------------------------------------------------------ 실현 가능성 (명세 4.1 8번, 단계안 5장)


def closure(d: dict[str, float]) -> dict[str, float]:
    s = sum(d.values())
    return {k: v / s for k, v in d.items()}


def clr(d: dict[str, float]) -> dict[str, float]:
    logs = {k: math.log(v) for k, v in d.items()}
    m = statistics.fmean(logs.values())
    return {k: v - m for k, v in logs.items()}


def transfer_weight(s9: str | None, s8: str | None) -> float:
    s8g = "hydroponic" if (s8 or "").startswith("hydroponic") else ("substrate" if s8 == "substrate" else "soil")
    tw = EX["transfer_weight"]
    if s9 == "plant_factory_growth_chamber":
        return tw[(s9, s8g)]
    if s9 in ("greenhouse", "field"):
        return tw[(s9, "*")]
    return EX["transfer_weight_unclear"]


def feasibility(target: dict[str, float], baseline: dict[str, float], weights: dict[str, float],
                movable: dict[str, tuple[float, float]] | None, induction_evidence: set[str],
                rules: tuple[str, ...] = ("R-F1", "R-F2", "R-F3")) -> dict:
    """target·baseline: 성분 → 상대 함량(%). movable: 성분 → (최대 음 이동, 최대 양 이동) log 단위(요인 합산 전).
    LOD 미만(baseline < LOD)은 LOD/2로 대체(예시)."""
    lod = EX["lod_rel_percent"]
    comps = list(target)
    trace, per = [], {}
    below = {c: (baseline.get(c) or 0) < lod for c in comps}
    # R-F1
    if "R-F1" in rules:
        hit = [c for c in comps if below[c] and target[c] >= EX["rf1_lod_multiple"] * lod and c not in induction_evidence]
        trace.append(f"R-F1 검사: LOD 미만 성분 {[c for c in comps if below[c]] or '없음'}, 걸린 성분 {hit or '없음'}")
        if hit:
            return {"verdict": "DIFFICULT", "verdict_ko": "어려움", "rule": "R-F1", "per_compound": {}, "rule_trace": trace}
        if rules == ("R-F1",):
            return {"verdict": "R-F1 통과", "verdict_ko": "R-F1 통과(어려움 아님)", "rule": "R-F1", "per_compound": {},
                    "rule_trace": trace}
    t = clr(closure({c: max(target[c], lod / 2) for c in comps}))
    b = clr(closure({c: max(baseline.get(c) or 0, lod / 2) for c in comps}))
    gap = {c: t[c] - b[c] for c in comps}
    movable = movable or {}
    # clr 구간 근사: 성분 이동에서 평균 이동(구간 중점의 평균)을 뺀다(예시 근사)
    mids = [(movable.get(c, (0.0, 0.0))[0] + movable.get(c, (0.0, 0.0))[1]) / 2 for c in comps]
    center = statistics.fmean(mids) if mids else 0.0
    wsum = sum(weights.get(c, 1.0) for c in comps)
    no_ev = sum(weights.get(c, 1.0) for c in comps if c not in movable) / wsum
    reach_w = 0.0
    for c in comps:
        lo, hi = movable.get(c, (0.0, 0.0))
        lo_c, hi_c = lo - center, hi - center
        ok = (lo_c - 1e-9) <= gap[c] <= (hi_c + 1e-9) if c in movable else None
        per[c] = {"target_pct": target[c], "baseline_pct": baseline.get(c), "gap_clr": round(gap[c], 3),
                  "movable_clr": (round(lo_c, 3), round(hi_c, 3)) if c in movable else None, "reachable": ok,
                  "below_lod_baseline": below[c]}
        if ok:
            reach_w += weights.get(c, 1.0)
    trace.append(f"R-F2 검사: 이동 폭 근거 없는 성분 가중 비중 {no_ev:.2f} (기준 >{EX['rf2_weight_share']})")
    if "R-F2" in rules and no_ev > EX["rf2_weight_share"]:
        return {"verdict": "INSUFFICIENT_EVIDENCE", "verdict_ko": "근거 부족", "rule": "R-F2", "per_compound": per,
                "rule_trace": trace}
    share = reach_w / wsum
    trace.append(f"R-F3 검사: 도달 가중 비중 {share:.2f}")
    if all(p["reachable"] for p in per.values()):
        v = ("REACHABLE", "가능")
    elif share >= EX["rf3_partial_share"]:
        v = ("PARTIAL", "부분")
    else:
        v = ("DIFFICULT", "어려움")
    return {"verdict": v[0], "verdict_ko": v[1], "rule": "R-F3", "per_compound": per, "rule_trace": trace,
            "reachable_weight_share": share}
