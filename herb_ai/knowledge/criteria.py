"""규칙표 엔진 (명세 0.5, 결정론). `agents`·`llm`을 import하지 않는다(D12).

입력은 질문표 답(`CriterionAnswer`)과 카탈로그 데이터뿐이다. 학술지·인용 수·연도는 입력에 넣지 않는다.
계산: 포함·제외, 데이터 층, V3 화학형, 실험 위험, 효과(lnRR), 묶음, 확실성, 근거 거리, 표시.
규칙표 수치는 모두 카탈로그의 예시값이다.

단순화(A 단계, docs/STATUS.md에 적음):
- 처리 범위 겹침은 같은 단위의 V9 수준 구간으로만 본다(표준 단위 환산 전).
- 통합 효과는 고정효과 역분산 가중 평균이다. 같은 실험의 처리 수준을 독립으로 본다.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

from herb_ai.domain.catalog import CriteriaCatalog, CropProfile
from herb_ai.domain.literature import (
    CERTAINTY_ORDER, CriterionAnswer, DataLayer, EvidenceBundle, EvidenceCell,
    ExperimentAssessment, ExperimentRecord, QuoteStatus, ScreeningDecision, ScreeningResult,
)

RISK_ORDER = {"LOW": 0, "CONCERN": 1, "HIGH": 2}


def publication_experiment_id(publication_key: str) -> str:
    """논문 단위 답(S1~S9, E1, E3)이 붙는 실험 ID."""
    return f"{publication_key}#P"


# ---------------------------------------------------------------- 답 색인

class AnswerIndex:
    """유효한 답만 담는다. NOT_FOUND 답은 어디에서도 쓰지 않는다(명세 6.3)."""

    def __init__(self, answers: list[CriterionAnswer]):
        self._by: dict[tuple[str, str], list[CriterionAnswer]] = defaultdict(list)
        for a in answers:
            if a.valid and a.quote_status != QuoteStatus.NOT_FOUND:
                self._by[(a.experiment_id, a.question_id)].append(a)

    def all(self, exp_id: str, qid: str, pub_key: str | None = None) -> list[CriterionAnswer]:
        got = self._by.get((exp_id, qid), [])
        if not got and pub_key is not None:
            got = self._by.get((publication_experiment_id(pub_key), qid), [])
        return got

    def first(self, exp_id: str, qid: str, pub_key: str | None = None) -> CriterionAnswer | None:
        got = self.all(exp_id, qid, pub_key)
        return got[0] if got else None

    def answer(self, exp_id: str, qid: str, pub_key: str | None = None, default: str = "UNCLEAR") -> str:
        a = self.first(exp_id, qid, pub_key)
        return a.answer if a and a.answer else default


# ---------------------------------------------------------------- ① 1차 선별

def screen_decision(publication_key: str, answers: list[CriterionAnswer],
                    catalog: CriteriaCatalog) -> ScreeningResult:
    r = catalog.rules
    idx = AnswerIndex(answers)
    eid = publication_experiment_id(publication_key)
    reasons, tags = [], []
    for rule in r.screen_exclude:
        if idx.answer(eid, rule["q"]) == rule["a"]:
            reasons.append(rule["reason"])
    if reasons:
        return ScreeningResult(publication_key=publication_key, decision=ScreeningDecision.EXCLUDE,
                               reasons=reasons, rule_version=r.rule_version, catalog_version=catalog.version)
    st = idx.answer(eid, r.study_type_question)
    decision = ScreeningDecision(r.study_type_map.get(st, "INCLUDE"))
    reasons.append(f"{r.study_type_question}={st} → {decision.value}")
    for t in r.scope_tags:
        if idx.answer(eid, t["q"]) == t["a"]:
            tags.append(t["tag"])
    invalid = [a.question_id for a in answers if a.experiment_id == eid and not a.valid]
    if invalid:
        tags.append("INVALID_ANSWERS:" + ",".join(sorted(set(invalid))))
    for q in ("S1", "S2", "S3"):
        if idx.answer(eid, q) == "UNCLEAR":
            tags.append(f"{q}_UNCLEAR_TO_FULLTEXT")
    return ScreeningResult(publication_key=publication_key, decision=decision, reasons=reasons, tags=tags,
                           rule_version=r.rule_version, catalog_version=catalog.version)


# ---------------------------------------------------------------- 종·화학형

def _species_aliases(species: str) -> list[str]:
    parts = species.split()
    out = [species.casefold()]
    if len(parts) >= 2:
        out.append(f"{parts[0][0]}. {' '.join(parts[1:])}".casefold())
        out.append(f"{parts[0][0]}.{' '.join(parts[1:])}".casefold())
    return out


def classify_species(text: str | None, catalog: CriteriaCatalog) -> str:
    t = (text or "").casefold()
    if not t.strip():
        return "UNCLEAR"
    for sp in catalog.other_species:
        if any(a in t for a in _species_aliases(sp)):
            return "OTHER_IN_GENUS"
    if any(a in t for a in _species_aliases(catalog.reference_species)):
        return "REFERENCE"
    if catalog.genus.casefold() in t:
        return "OTHER_IN_GENUS"
    return "UNCLEAR"


def compute_chemotype(v2: list[CriterionAnswer], catalog: CriteriaCatalog,
                      cultivar: str | None = None, crop: CropProfile | None = None) -> tuple[str, bool]:
    """V3 판정 규칙(v2.1): 1위가 2위의 `v3_ratio`배(예시 2) 이상이면 1위 성분형, 아니면 두 성분 혼합형."""
    totals: dict[str, float] = defaultdict(float)
    aroma_extra = set(catalog.terms.get("aroma_outcomes", []))
    for a in v2:
        name = (a.item.outcome if a.item else None) or a.answer
        if not name or not isinstance(a.value, (int, float)):
            continue
        c = catalog.compound_by_name(name)
        if c is None or c.id in aroma_extra:
            continue
        totals[c.id] = max(totals[c.id], float(a.value))
    ct = chemotype_from_values(dict(totals), catalog)
    if ct != "UNCLEAR":
        return ct, False
    if cultivar and crop:
        for name, ct in crop.known_cultivar_chemotypes.items():
            if name.casefold() in cultivar.casefold():
                return ct, True
    return "UNCLEAR", False


def chemotype_from_values(values: dict[str, float], catalog: CriteriaCatalog) -> str:
    """성분 ID → 함량(같은 척도)으로 V3 규칙을 적용한다. 문헌값과 실측값에 같이 쓴다."""
    aroma_extra = set(catalog.terms.get("aroma_outcomes", []))
    ranked = sorted(((k, v) for k, v in values.items() if k not in aroma_extra and v is not None),
                    key=lambda kv: (-kv[1], kv[0]))
    ko = {c.id: c.ko_name for c in catalog.compounds}
    if ranked and ranked[0][1] > 0:
        if len(ranked) == 1 or ranked[1][1] <= 0 or ranked[0][1] >= catalog.rules.v3_ratio * ranked[1][1]:
            return f"{ko[ranked[0][0]]}형"
        return f"{ko[ranked[0][0]]}-{ko[ranked[1][0]]}형"
    return "UNCLEAR"


# ---------------------------------------------------------------- ② 실험 평가

def data_layer(idx: AnswerIndex, eid: str, pub: str) -> DataLayer:
    e5, e6 = idx.answer(eid, "E5", pub), idx.answer(eid, "E6", pub)
    if e5 == "YES" and e6 == "YES":
        return DataLayer.NUMERIC_DISPERSION
    if e5 == "YES":
        return DataLayer.NUMERIC
    if idx.answer(eid, "E7", pub) == "YES" or idx.answer(eid, "E8", pub) == "YES":
        return DataLayer.DIRECTION
    return DataLayer.NONE


def experiment_risk(idx: AnswerIndex, eid: str, pub: str, catalog: CriteriaCatalog
                    ) -> tuple[dict[str, str], str, list[str]]:
    r = catalog.rules
    per, trace = {}, []
    for q, table in r.risk.items():
        cond = r.risk_only_if.get(q)
        if cond and not all(idx.answer(eid, cq, pub) in ok for cq, ok in cond.items()):
            continue
        a = idx.answer(eid, q, pub)
        if a in table:
            per[q] = table[a]
        elif a == "UNCLEAR":
            per[q] = "CONCERN"
    m = r.r1_mitigation
    if per.get(m["question"]) == m["from"] and all(idx.answer(eid, k, pub) == v for k, v in m["if_all"].items()):
        per[m["question"]] = m["to"]
        trace.append(f"{m['question']} {m['from']}→{m['to']} (재현 반복·챔버 교대)")
    overall = max(per.values(), key=lambda v: RISK_ORDER[v]) if per else "CONCERN"
    if not per:
        trace.append("위험 질문 답 없음 → CONCERN")
    return per, overall, trace


def transfer_weight(facility: str, medium: str, catalog: CriteriaCatalog) -> float:
    for rule in catalog.rules.transfer_weights:
        if facility in rule.facility and (rule.medium is None or medium in rule.medium):
            return rule.weight
    return catalog.rules.transfer_weight_default


def stage_label(idx: AnswerIndex, eid: str, pub: str, catalog: CriteriaCatalog) -> str:
    s7 = idx.answer(eid, catalog.rules.stage_question, pub)
    if s7 == "MICROGREEN":
        return "MICROGREEN"
    v13 = idx.answer(eid, catalog.rules.flowering_split_question, pub)
    if v13 in ("FLOWER_BUD", "FLOWERING"):
        return "ADULT_FLOWERING"
    if v13 == "VEGETATIVE" or s7 == "VEGETATIVE":
        return "ADULT_PRE_FLOWERING"
    return "STAGE_UNCLEAR"


def assess_experiment(rec: ExperimentRecord, idx: AnswerIndex, catalog: CriteriaCatalog,
                      crop: CropProfile | None = None) -> ExperimentAssessment:
    eid, pub = rec.experiment_id, rec.publication_key
    s4 = idx.first(eid, "S4", pub)
    species_text = " ".join(str(x) for x in (s4.value, s4.answer, s4.quote) if x) if s4 else None
    v1 = idx.first(eid, "V1", pub)
    cultivar = str(v1.value or v1.answer) if v1 else None
    chemotype, est = compute_chemotype(idx.all(eid, "V2", pub), catalog, cultivar, crop)
    per, overall, trace = experiment_risk(idx, eid, pub, catalog)
    tags = []
    if idx.answer(eid, "V11", pub) == "PRE_HARVEST_SHORT":
        tags.append("PRE_HARVEST_SHORT")
    if idx.answer(eid, "V4", pub) == "PURPLE":
        tags.append("PURPLE_LEAF")
    if idx.answer(eid, "V15", pub) == "HOT_AIR_DRIED":
        tags.append("HOT_AIR_DRIED")
    v5 = idx.all(eid, "V5", pub)
    if any(a.item and a.item.param == "LUX" for a in v5):
        tags.append("LUX_CONVERSION_UNCERTAIN")
    return ExperimentAssessment(
        experiment_id=eid, study_type=idx.answer(eid, "S5", pub), layer=data_layer(idx, eid, pub),
        chemotype=chemotype, chemotype_estimated=est, species_class=classify_species(species_text, catalog),
        risk_by_question=per, risk=overall, risk_trace=trace,
        transfer_weight=transfer_weight(idx.answer(eid, "S9", pub), idx.answer(eid, "S8", pub), catalog),
        stage=stage_label(idx, eid, pub, catalog), pre_harvest_short="PRE_HARVEST_SHORT" in tags, tags=tags)


# ---------------------------------------------------------------- 효과 셀

def _num(a: CriterionAnswer | None) -> float | None:
    return float(a.value) if a is not None and isinstance(a.value, (int, float)) else None


def _item_key(a: CriterionAnswer, drop_level=False):
    i = a.item
    if i is None:
        return None
    return (i.factor, None if drop_level else i.level, i.role, i.outcome, i.basis)


def _normalize_outcome(name: str | None, catalog: CriteriaCatalog) -> str | None:
    if not name:
        return None
    c = catalog.compound_by_name(name)
    if c:
        return c.id
    up = name.strip().upper().replace(" ", "_")
    return up if up in catalog.growth_outcomes else name.strip()


def _level_value(level: str | None) -> float | None:
    if level is None:
        return None
    try:
        return float(str(level).replace(",", ".").split()[0])
    except (ValueError, IndexError):
        return None


# 근거 칸을 만드는 실험 단위 답(build_cells). 묶음마다 질문 하나 이상에 유효한 답이 있어야 칸이 생긴다.
# 처리 수준(V9)과 결과(Y1 평균 또는 Y4 방향). Y2·Y3은 Y1에 딸린 분산·반복 수다.
CELL_ANSWER_GROUPS = (("V9",), ("Y1", "Y4"))
CELL_COMPANIONS = {"Y1": ("Y2", "Y3")}
CELL_QUESTIONS = frozenset({"V9", "Y1", "Y2", "Y3", "Y4"})


def treatment_or_unclear(answers: list[CriterionAnswer], pub_key: str) -> bool:
    """논문 연구 유형(S5)이 처리 실험이거나 답이 없거나 불명확하면 참(근거 칸이 있어야 하는 논문)."""
    s5 = [a for a in answers if a.experiment_id == publication_experiment_id(pub_key) and a.question_id == "S5"
          and a.valid]
    return not s5 or s5[0].answer in ("TREATMENT", "UNCLEAR")


def missing_cell_answers(records: list[ExperimentRecord], answers: list[CriterionAnswer]) -> dict[str, list[str]]:
    """실험 ID → 유효한 답이 하나도 없는 근거 칸 질문 묶음(CELL_ANSWER_GROUPS)의 질문 ID 목록."""
    have = {(a.experiment_id, a.question_id) for a in answers if a.valid}
    out = {}
    for r in records:
        miss = [q for g in CELL_ANSWER_GROUPS if not any((r.experiment_id, x) in have for x in g) for q in g]
        if miss:
            out[r.experiment_id] = miss
    return out


def cell_gaps(records: list[ExperimentRecord], answers: list[CriterionAnswer], table: "EvidenceTable",
              included: list[str], catalog: CriteriaCatalog) -> list[dict]:
    """포함 논문인데 근거 칸이 없는 곳(검수지에 보인다, 2026-12-17 실제 운영 누락 사례). 결정론.
    - 실험을 하나도 추출하지 못한 처리 실험 논문
    - 제외되지 않은 실험인데 근거 칸이 0개(빠진 답 또는 대조구 행 없음)
    - 선별(S6)에서 조작 요인으로 답했는데 그 논문에 그 요인 근거 칸이 없음"""
    idx = AnswerIndex(answers)
    out = []
    by_pub = defaultdict(list)
    for r in records:
        by_pub[r.publication_key].append(r)
    with_cells = defaultdict(set)
    for c in table.cells:
        with_cells[c.experiment_id].add(c.factor)
    for pk in included:
        if not treatment_or_unclear(answers, pk):
            continue
        recs = by_pub.get(pk, [])
        if not recs:
            out.append({"publication_key": pk, "experiment_id": None, "kind": "NO_EXPERIMENTS",
                        "reason": "처리 실험 논문인데 추출한 실험이 없다"})
            continue
        miss = missing_cell_answers(recs, answers)
        for r in recs:
            if r.experiment_id in table.excluded_experiments or with_cells.get(r.experiment_id):
                continue
            if r.experiment_id in miss:
                why = f"답 없음: {', '.join(miss[r.experiment_id])}"
            elif not any((a.item and (a.item.role or '').upper() == "CONTROL")
                         for a in idx.all(r.experiment_id, "Y1")) and not idx.all(r.experiment_id, "Y4"):
                why = "Y1에 대조구(role CONTROL) 행이 없고 Y4도 없다"
            else:
                why = "Y1·Y4 답에 요인(item.factor)·결과(item.outcome)가 빠졌거나 대조구와 짝이 맞지 않는다"
            out.append({"publication_key": pk, "experiment_id": r.experiment_id, "label": r.label,
                        "kind": "NO_CELLS", "reason": why})
        found = set().union(*(with_cells.get(r.experiment_id, set()) for r in recs))
        for a in idx.all(publication_experiment_id(pk), "S6"):
            if a.answer and a.answer in catalog.terms.get("factors", []) and a.answer not in found:
                out.append({"publication_key": pk, "experiment_id": None, "factor": a.answer,
                            "kind": "SCREENED_FACTOR_WITHOUT_CELLS",
                            "reason": f"선별(S6)에서 조작 요인 {a.answer}로 답했는데 이 논문에 그 요인 근거 칸이 없다"})
    return out


def build_cells(rec: ExperimentRecord, idx: AnswerIndex, catalog: CriteriaCatalog,
                start_no: int = 1) -> list[EvidenceCell]:
    eid, pub = rec.experiment_id, rec.publication_key
    y1 = [a for a in idx.all(eid, "Y1") if _num(a) is not None]
    y2 = {_item_key(a): a for a in idx.all(eid, "Y2")
          if _num(a) is not None and a.value >= 0 and (a.unit or "").upper() in ("SD", "SE")}
    y3 = {_item_key(a): a for a in idx.all(eid, "Y3")
          if _num(a) is not None and a.value > 0 and float(a.value).is_integer()}
    v9 = idx.all(eid, "V9")
    eps = catalog.rules.certainty.null_effect_abs_lnrr
    levels_by_factor: dict[str, list[float]] = defaultdict(list)
    unit_by_factor: dict[str, str | None] = {}
    for a in v9:
        if a.item and a.item.factor:
            v = _num(a) if _num(a) is not None else _level_value(a.item.level)
            if v is not None:
                levels_by_factor[a.item.factor].append(v)
                unit_by_factor.setdefault(a.item.factor, a.unit)
    cells: list[EvidenceCell] = []
    n = start_no
    groups: dict[tuple, dict] = defaultdict(lambda: {"control": None, "treat": []})
    for a in y1:
        if not a.item or not a.item.factor or not a.item.outcome:
            continue
        g = groups[(a.item.factor, _normalize_outcome(a.item.outcome, catalog), a.item.basis)]
        if (a.item.role or "").upper() == "CONTROL":
            g["control"] = a
        else:
            g["treat"].append(a)
    for (factor, outcome, basis), g in sorted(groups.items(), key=lambda kv: str(kv[0])):
        c = g["control"]
        if c is None:
            continue
        mc = _num(c)
        for t in g["treat"]:
            mt = _num(t)
            lnrr = var = None
            direction = "NONE"
            used = [c, t]
            if mc and mt and mc > 0 and mt > 0:
                lnrr = math.log(mt / mc)
                sc, st_ = y2.get(_item_key(c)), y2.get(_item_key(t))
                nc, nt = _num(y3.get(_item_key(c))), _num(y3.get(_item_key(t)))
                if sc and st_ and nc and nt and nc > 0 and nt > 0:
                    sdc = _num(sc) * (math.sqrt(nc) if (sc.unit or "").upper() == "SE" else 1)
                    sdt = _num(st_) * (math.sqrt(nt) if (st_.unit or "").upper() == "SE" else 1)
                    var = sdt ** 2 / (nt * mt ** 2) + sdc ** 2 / (nc * mc ** 2)
                    used.extend([sc, st_, y3[_item_key(c)], y3[_item_key(t)]])
                direction = "UP" if lnrr > eps else "DOWN" if lnrr < -eps else "NONE"
            lv = levels_by_factor.get(factor)
            cells.append(EvidenceCell(
                cell_id=f"LIT:{eid}:{n:02d}", experiment_id=eid, group_id=rec.group_id, factor=factor,
                outcome=f"{outcome}@{basis}" if basis else outcome,
                treatment_level=t.item.level, control_level=c.item.level,
                level_range=(min(lv), max(lv)) if lv else None, level_unit=unit_by_factor.get(factor),
                layer=DataLayer.NUMERIC_DISPERSION if var is not None else DataLayer.NUMERIC if lnrr is not None
                else DataLayer.NONE,
                lnrr=lnrr, var=var, direction=direction,
                quote_status=_weakest(used),
                answer_refs=sorted({f"{x.question_id}@{x.item.level if x.item else ''}" for x in used})))
            n += 1
    seen = {(cl.factor, cl.outcome.split("@")[0], cl.treatment_level) for cl in cells}
    for a in idx.all(eid, "Y4"):
        if a.answer == "UNCLEAR" or not a.item or not a.item.factor or not a.item.outcome:
            continue
        outcome = _normalize_outcome(a.item.outcome, catalog)
        if (a.item.factor, outcome, a.item.level) in seen:
            continue
        lv = levels_by_factor.get(a.item.factor)
        cells.append(EvidenceCell(
            cell_id=f"LIT:{eid}:{n:02d}", experiment_id=eid, group_id=rec.group_id, factor=a.item.factor,
            outcome=outcome, treatment_level=a.item.level, control_level=None,
            level_range=(min(lv), max(lv)) if lv else None, level_unit=unit_by_factor.get(a.item.factor),
            layer=DataLayer.DIRECTION, lnrr=None, var=None,
            direction={"INCREASE": "UP", "DECREASE": "DOWN"}.get(a.answer or "", "NONE"),
            quote_status=_weakest([a]), answer_refs=[f"Y4@{a.item.level or ''}"]))
        n += 1
    return cells


def _weakest(answers: list[CriterionAnswer]) -> QuoteStatus:
    order = [QuoteStatus.NOT_FOUND, QuoteStatus.UNVERIFIED, QuoteStatus.NOT_REQUIRED, QuoteStatus.VERIFIED]
    return min((a.quote_status for a in answers), key=order.index, default=QuoteStatus.UNVERIFIED)


# ---------------------------------------------------------------- 근거 거리

def evidence_distance(outcome: str, assess: ExperimentAssessment, catalog: CriteriaCatalog,
                      reference_chemotype: str | None, bundle_chemotype: str) -> int | None:
    base = outcome.split("@")[0]
    if assess.species_class == "OTHER_IN_GENUS":
        return 2
    if assess.species_class != "REFERENCE":
        return None
    if base not in catalog.aroma_outcomes():
        return 0                       # 생육 결과: 기준 종이면 화학형과 상관없이 0
    ref = reference_chemotype or bundle_chemotype
    if assess.chemotype == "UNCLEAR" or assess.chemotype != ref:
        return 1
    return 0


# ---------------------------------------------------------------- 묶음·확실성

@dataclass
class EvidenceTable:
    assessments: dict[str, ExperimentAssessment]
    cells: list[EvidenceCell]
    bundles: list[EvidenceBundle]
    excluded_experiments: dict[str, str] = field(default_factory=dict)
    rule_version: str = ""
    catalog_version: str = ""


def _direction_of(values: list[str]) -> str:
    up, down = values.count("UP"), values.count("DOWN")
    return "UP" if up > down else "DOWN" if down > up else "NONE"


def _pool(cells: list[EvidenceCell], eps: float):
    num = [c for c in cells if c.lnrr is not None]
    if not num:
        return None, None, _direction_of([c.direction for c in cells])
    if all(c.var for c in num):
        w = [1 / c.var for c in num]
        est = sum(wi * c.lnrr for wi, c in zip(w, num)) / sum(w)
        se = math.sqrt(1 / sum(w))
        ci = (est - 1.96 * se, est + 1.96 * se)
    else:
        est, ci = sum(c.lnrr for c in num) / len(num), None
    d = "UP" if est > eps else "DOWN" if est < -eps else "NONE"
    return est, ci, d


def _outcome_definition(outcome: str, idx: AnswerIndex, eid: str, pub: str, catalog: CriteriaCatalog) -> str:
    base, _, basis = outcome.partition("@")
    if base in catalog.aroma_outcomes():
        o4 = basis or idx.answer(eid, "O4", pub)
        return f"{idx.answer(eid, 'O2', pub)}|{idx.answer(eid, 'O3', pub)}|{o4}"
    return f"GROWTH|{idx.answer(eid, 'O6', pub)}"


def _range_clusters(cells: list[EvidenceCell]) -> list[list[EvidenceCell]]:
    """처리 수준 구간이 겹치는 셀끼리 묶는다. 구간이 없는 셀은 구간 없는 셀끼리 묶는다."""
    no_range = [c for c in cells if c.level_range is None]
    ranged = sorted([c for c in cells if c.level_range is not None],
                    key=lambda c: (c.level_unit or "", c.level_range[0]))
    clusters: list[list[EvidenceCell]] = []
    cur, cur_hi, cur_unit = [], None, None
    for c in ranged:
        lo, hi = c.level_range
        if cur and c.level_unit == cur_unit and lo <= cur_hi:
            cur.append(c); cur_hi = max(cur_hi, hi)
        else:
            if cur:
                clusters.append(cur)
            cur, cur_hi, cur_unit = [c], hi, c.level_unit
    if cur:
        clusters.append(cur)
    if no_range:
        clusters.append(no_range)
    return clusters


def build_evidence_table(records: list[ExperimentRecord], answers: list[CriterionAnswer],
                         screening: dict[str, ScreeningResult], catalog: CriteriaCatalog,
                         crop: CropProfile | None = None, reference_chemotype: str | None = None
                         ) -> EvidenceTable:
    idx = AnswerIndex(answers)
    r = catalog.rules
    eps = r.certainty.null_effect_abs_lnrr
    assessments, cells, excluded = {}, [], {}
    for rec in sorted(records, key=lambda x: x.experiment_id):
        a = assess_experiment(rec, idx, catalog, crop)
        assessments[rec.experiment_id] = a
        sr = screening.get(rec.publication_key)
        if sr is not None and sr.decision != ScreeningDecision.INCLUDE:
            excluded[rec.experiment_id] = f"선별 {sr.decision.value}"
            continue
        if rec.duplicate_of:
            excluded[rec.experiment_id] = f"중복 출판(→ {rec.duplicate_of})"
            continue
        if a.study_type != "TREATMENT":
            excluded[rec.experiment_id] = f"처리 실험 아님({a.study_type})"
            continue
        cells.extend(build_cells(rec, idx, catalog))
    rec_by = {r_.experiment_id: r_ for r_ in records}

    keyed: dict[tuple, list[EvidenceCell]] = defaultdict(list)
    for c in cells:
        a = assessments[c.experiment_id]
        pub = rec_by[c.experiment_id].publication_key
        base = c.outcome.split("@")[0]
        chem = a.chemotype if base in catalog.aroma_outcomes() else "-"
        key = (c.factor, c.outcome, chem, _outcome_definition(c.outcome, idx, c.experiment_id, pub, catalog),
               a.stage)
        keyed[key].append(c)

    bundles: list[EvidenceBundle] = []
    final_cells: list[EvidenceCell] = []
    bno = 1
    for key in sorted(keyed, key=str):
        factor, outcome, chem, odef, stage = key
        for cl in _range_clusters(keyed[key]):
            dist = {}
            for c in cl:
                d = evidence_distance(c.outcome, assessments[c.experiment_id], catalog, reference_chemotype, chem)
                dist[c.experiment_id] = d if d is not None else 2
            cl = [c.model_copy(update={"distance": dist[c.experiment_id]}) for c in cl]
            final_cells.extend(cl)
            b = _certainty(cl, assessments, dist, r, eps)
            exps = sorted({c.experiment_id for c in cl})
            bundles.append(EvidenceBundle(
                bundle_id=f"BND-{bno:04d}", factor=factor, outcome=outcome, chemotype=chem,
                outcome_definition=odef, stage=stage, cell_ids=[c.cell_id for c in cl], experiment_ids=exps,
                group_ids=sorted({c.group_id or "GRP-?" for c in cl}), distances=dist, **b))
            bno += 1
    _flags(bundles, final_cells, assessments, idx, rec_by, catalog)
    return EvidenceTable(assessments=assessments, cells=final_cells, bundles=bundles,
                         excluded_experiments=excluded, rule_version=r.rule_version,
                         catalog_version=catalog.version)


def _certainty(cl: list[EvidenceCell], assessments, dist, r, eps) -> dict:
    trace = []
    est, ci, direction = _pool(cl, eps)
    level = 0
    exps = sorted({c.experiment_id for c in cl})
    if len(exps) <= r.certainty.few_experiments_max:
        level += 1; trace.append(f"독립 실험 {len(exps)}개(≤{r.certainty.few_experiments_max}) → 한 단계 낮춤")
    keep = [c for c in cl if assessments[c.experiment_id].risk != "HIGH"]
    if len(keep) < len(cl):
        if not keep:
            level += 2; trace.append("높음 위험 실험을 빼면 남는 실험 없음 → 두 단계 낮춤")
        elif _pool(keep, eps)[2] != direction:
            level += 1; trace.append("높음 위험 실험을 빼면 결론 방향이 바뀜 → 한 단계 낮춤")
    exp_dirs = {e: _direction_of([c.direction for c in cl if c.experiment_id == e]) for e in exps}
    differ = sum(1 for d in exp_dirs.values() if d != direction)
    if exps and differ / len(exps) >= r.certainty.inconsistency_share:
        level += 1; trace.append(f"방향이 다른 실험 {differ}/{len(exps)} → 한 단계 낮춤(비일관성)")
    if ci is None or (ci[0] <= 0 <= ci[1]):
        level += 1
        trace.append("방향 층만 있거나 분산이 없어 신뢰구간 없음 → 한 단계 낮춤(부정확성)" if ci is None
                     else "통합 효과의 신뢰구간이 0을 포함 → 한 단계 낮춤(부정확성)")
    if all(d == 2 for d in dist.values()):
        level += 1; trace.append("근거 거리 2인 실험만 → 한 단계 낮춤(간접성)")
    groups0 = {c.group_id for c in cl if dist[c.experiment_id] == 0 and exp_dirs[c.experiment_id] == direction
               and direction != "NONE" and c.group_id}
    if level > 0 and len(groups0) >= r.certainty.upgrade_min_groups:
        level -= 1; trace.append(f"서로 다른 연구 그룹 {len(groups0)}곳에서 같은 방향 → 한 단계 되돌림(재현성)")
    level = min(level, 3)
    trace.insert(0, "높음에서 시작")
    return {"pooled_lnrr": est, "pooled_ci95": ci, "direction": direction,
            "certainty": CERTAINTY_ORDER[level], "certainty_trace": trace}


def _flags(bundles, cells, assessments, idx, rec_by, catalog: CriteriaCatalog) -> None:
    caution = {c.id: set(c.exception_chemotypes) for c in catalog.caution_compounds}
    aroma = catalog.aroma_outcomes()
    by_id = {c.cell_id: c for c in cells}
    r = catalog.rules
    # 같은 실험·요인·수준의 향/생육 셀
    for b in bundles:
        base = b.outcome.split("@")[0]
        if base in caution and b.direction == "UP" and b.chemotype not in caution[base]:
            b.flags.append("CR-CAUTION")
        for e in b.experiment_ids:
            pub = rec_by[e].publication_key
            if idx.answer(e, r.other_side_question, pub) in r.other_side_flag_answers:
                if "OTHER_SIDE_UNMEASURED" not in b.flags:
                    b.flags.append("OTHER_SIDE_UNMEASURED")
    per_key = defaultdict(list)
    for c in cells:
        per_key[(c.experiment_id, c.factor, c.treatment_level)].append(c)
    cell_bundle = {cid: b for b in bundles for cid in b.cell_ids}
    for group in per_key.values():
        aroma_up = [c for c in group if c.outcome.split("@")[0] in aroma and c.direction == "UP"]
        growth_down = [c for c in group if c.outcome.split("@")[0] not in aroma and c.direction == "DOWN"]
        if aroma_up and growth_down:
            for c in aroma_up + growth_down:
                b = cell_bundle[c.cell_id]
                if "AROMA_GROWTH_TRADEOFF" not in b.flags:
                    b.flags.append("AROMA_GROWTH_TRADEOFF")
        conc = {c.outcome.split("@")[0]: c for c in group if c.outcome.endswith(("@FW", "@DW")) and c.direction == "DOWN"}
        tot = {c.outcome.split("@")[0]: c for c in group
               if c.outcome.endswith(("@PER_PLANT", "@PER_AREA")) and c.direction == "UP"}
        for comp in set(conc) & set(tot):
            for c in (conc[comp], tot[comp]):
                b = cell_bundle[c.cell_id]
                if "DILUTION" not in b.flags:
                    b.flags.append("DILUTION")
    del by_id
