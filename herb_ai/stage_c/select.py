"""C 단계 9번: 대표 조건 고르기와 트레이 배치(짝 배치 기본, 옛 교차 설계)(결정론). `agents`·`llm`을 import하지 않는다.

필터(설계안 5.1, 수치는 예시값):
- 요인이 연구실 설정값에 대응한다(factor_map). 방 단위 요인은 두 트레이가 서로 다른 방에 있을 때만 통과한다
  (사용자 확인 2026-12-13: 트레이 두 개는 독립 공간이라 방 전체 요인도 다르게 설정할 수 있다).
- 확실성 높음·중간 묶음이 있고, 그 묶음의 근거 거리 0 실험이 서로 다른 연구 그룹 2곳 이상이다.
- 처리 수준(문헌 수준 중앙값을 연구실 단위로 바꾸고 연구실 범위로 자름)이 대조군(0차수 설정값)과 다르다.
순위: 목표 간극을 줄이는 방향의 효과(핵심 성분 가중합) → 확실성 → 연구 그룹 수.
- 후보: 근거 표에 있는 모든 요인을 기본 후보(BASE)로 넣고, 에이전트1 후보를 더한다. 에이전트1이 빠뜨린 요인도
  필터를 거친다(명세 0.3.6의 기본 요인과 같은 취지). 실제 API 시험에서 에이전트1이 효과가 있는 요인을 빠뜨린 일이 있었다.
- 목표 간극 방향은 성분별 ln(목표 % / 실측 %)로 본다. clr 간극은 미검출 성분의 대체값에 크게 끌려
  방향이 뒤집힐 수 있다(docs/STATUS.md 한계).
작기 상한은 배치마다 다르다(run_cap). 넘는 후보는 "작기 상한 초과"로 기록한다.
PAIRED_SCREEN(새 기본, 사용자 방식 2026-12-13): 작기 수 = 1 + ⌈(N−1)/2⌉. 상한 max_runs작기면 요인은 2·max_runs−1개까지다.
  예시 숫자에 묶이지 않는다. 요인 수 N은 근거와 선별로 정해진다.
CROSSOVER(옛 교차 설계): 요인 수 = max_runs // runs_per_condition.
"""
from __future__ import annotations

import math
import re
from statistics import median

import numpy as np

from herb_ai.domain.catalog import CriteriaCatalog
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.literature import CERTAINTY_ORDER
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import RANGE_KEYS, Setpoints
from herb_ai.domain.round1 import CONTROL_ARM, CrossoverRun, FactorCandidate, Round1Input, SelectedCondition
from herb_ai.knowledge.criteria import EvidenceTable

MIN_GROUPS = 2   # 예시: evidence.factor_min_groups


def _num(level: str | None) -> float | None:
    if level is None:
        return None
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", str(level))
    return float(m.group(0).replace(",", ".")) if m else None


_SUP = str.maketrans({"⁻": "-", "¹": "1", "²": "2", "³": "3", "µ": "u", "μ": "u"})


def unit_key(unit: str | None) -> str | None:
    """단위 비교용 정규형: 괄호 설명·공백·곱 기호를 빼고 위첨자와 /m2·/s·/d를 지수 표기로 바꾼다.
    shortcut: 같은 양의 다른 단위(예: dS/m와 mS/cm)는 같다고 보지 않는다. 그런 요인은 힌트를 두지 않는다."""
    if not unit:
        return None
    u = re.sub(r"\(.*?\)", "", unit).translate(_SUP).lower()
    u = re.sub(r"[\s·*.]", "", u)
    for a, b in (("/m2", "m-2"), ("/s", "s-1"), ("/day", "d-1"), ("/d", "d-1")):
        u = u.replace(a, b)
    return u or None


def lab_range(form: PurposeForm, setpoint_key: str):
    """목적 양식의 연구실 조절 범위. 범위 이름이 설정값 이름과 같아도 받는다(B 단계 설계 검사와 같은 규칙)."""
    for r in form.lab_control_ranges:
        if RANGE_KEYS.get(r.variable, r.variable) == setpoint_key:
            return r
    return None


TANK_KEYS = {"ec_ms_cm", "ph"}   # 양액 탱크 단위 설정값


def convert(level: float, conversion: str, setpoints: Setpoints) -> float:
    if conversion == "fraction_of_ppfd":     # 원적색 광량(µmol) → 원적색 비율(연구실 광량 기준, 근사)
        return level / (setpoints.ppfd_umol_m2_s + level)
    return level


def run_cap(inp: Round1Input) -> int | None:
    """이 배치에서 시험할 요인 수 상한. None이면 제한 없음(PAIRED_SCREEN에서 max_runs가 None일 때)."""
    if inp.layout == "CROSSOVER":
        return inp.max_runs // inp.runs_per_condition
    return None if inp.max_runs is None else 2 * inp.max_runs - 1


def _rooms_split(shelf_rooms: dict[str, str] | None) -> bool:
    """두 트레이가 서로 다른 방에 있는가(방 단위 요인을 처리로 나눌 수 있는 조건)."""
    return bool(shelf_rooms) and len(set(shelf_rooms.values())) >= 2


def select_conditions(candidates: list[FactorCandidate], table: EvidenceTable, catalog: CriteriaCatalog,
                      form: PurposeForm, setpoints: Setpoints, feas: FeasibilityAssessment | None,
                      inp: Round1Input, shelf_rooms: dict[str, str] | None = None
                      ) -> tuple[list[SelectedCondition], list[dict]]:
    usable = set(catalog.rules.feasibility.usable_certainty)
    fmap = {f.factor_code: f for f in inp.factor_map}
    bundles = {b.bundle_id: b for b in table.bundles}
    cells = {c.cell_id: c for c in table.cells}
    gaps = {c.compound_id: (math.log(c.target.value / c.baseline.value), c.weight)
            for c in (feas.per_compound if feas else [])
            if c.baseline is not None and c.baseline.value > 0 and c.target.value > 0 and not c.below_lod_baseline}
    proposed = {c.factor_code for c in candidates}
    base = [FactorCandidate(candidate_id=f"BASE-{f}", factor_code=f, direction="INCREASE", bundle_ids=[],
                            rationale="근거 표의 요인(기본 후보)", source="BASE")
            for f in sorted({b.factor for b in table.bundles} - proposed)]
    passed, rejected = [], []
    seen = set()
    for cand in list(candidates) + base:
        why = []
        fv = fmap.get(cand.factor_code)
        if cand.factor_code in seen:
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code, "reason": "같은 요인 중복"})
            continue
        if fv is None:
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                             "reason": "연구실 설정값에 대응하지 않음(factor_map 없음)"})
            continue
        room_note = None
        if fv.granularity == "room":
            if not _rooms_split(shelf_rooms):
                rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                                 "reason": "방 단위 요인인데 두 트레이가 같은 방에 있어 처리를 나눌 수 없음"
                                 if shelf_rooms else "방 단위 요인(방 정보가 없어 처리를 나눌 수 없음)"})
                continue
            room_note = f"두 트레이가 서로 다른 방({', '.join(sorted(set(shelf_rooms.values())))})에 있어 방 단위 처리 가능"
        if fv.setpoint_key in TANK_KEYS and not inp.tank_per_shelf:
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                             "reason": "양액 탱크를 선반이 함께 써서 처리를 나눌 수 없음"})
            continue
        # 인용 묶음이 아니라 근거 표 전체에서 같은 요인의 묶음을 다시 모은다(에이전트 인용에 기대지 않는다)
        bs = [b for b in table.bundles if b.factor == cand.factor_code and b.certainty.value in usable]
        bad_refs = [i for i in cand.bundle_ids if i not in bundles]
        if bad_refs:
            why.append(f"에이전트1이 인용한 묶음 중 근거 표에 없는 것 무시: {bad_refs}")
        groups = {c.group_id for b in bs for cid in b.cell_ids for c in [cells[cid]] if c.distance == 0 and c.group_id}
        if not bs:
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                             "reason": "확실성 높음·중간 묶음 없음"})
            continue
        if len(groups) < MIN_GROUPS:
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                             "reason": f"서로 다른 연구 그룹 {len(groups)}곳(< {MIN_GROUPS}, 예시)"})
            continue
        r = lab_range(form, fv.setpoint_key)
        if r is None:
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                             "reason": f"목적 양식에 {fv.setpoint_key}의 연구실 조절 범위가 없음"})
            continue
        # 문헌 단위가 1차수 입력의 단위 힌트와 다르면 그 수준은 쓰지 않는다(예: PPFD 자리에 DLI, 2026-12-18 점검)
        hint = unit_key(fv.literature_unit_hint)
        used_cells, bad_units, no_unit = [], set(), 0
        for b in bs:
            for cid in b.cell_ids:
                u = unit_key(cells[cid].level_unit)
                if hint and u and u != hint:
                    bad_units.add(cells[cid].level_unit)
                    continue
                no_unit += hint is not None and u is None
                used_cells.append(cells[cid])
        unit_notes = []
        if bad_units:
            unit_notes.append(f"문헌 단위 {sorted(bad_units)}가 단위 힌트 {fv.literature_unit_hint}와 달라 그 수준을 뺐다")
        if no_unit:
            unit_notes.append(f"단위가 없는 문헌 수준 {no_unit}개는 단위 힌트({fv.literature_unit_hint})로 가정했다")
        levels = sorted({convert(v, fv.conversion, setpoints) for c in used_cells
                         for v in [_num(c.treatment_level)] if v is not None})
        control = getattr(setpoints, fv.setpoint_key)
        if not levels:
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                             "reason": "문헌 처리 수준을 수로 읽을 수 없음"
                             + (f"(단위 힌트와 다른 단위 {sorted(bad_units)} 제외)" if bad_units else "")})
            continue
        raw = median(levels)
        treat = min(max(raw, r.lo), r.hi)
        if treat != raw:
            why.append(f"문헌 중앙값 {raw:.4g}를 연구실 범위 {r.lo}~{r.hi}로 자름 → {treat:.4g}")
        if math.isclose(treat, control, rel_tol=1e-9, abs_tol=1e-12):
            rejected.append({"candidate_id": cand.candidate_id, "factor": cand.factor_code,
                             "reason": "처리 수준이 대조군(0차수 설정값)과 같음"})
            continue
        score, parts = 0.0, []
        for b in bs:
            base = b.outcome.split("@")[0]
            if base in gaps and b.pooled_lnrr is not None:
                gap, w = gaps[base]
                contrib = w * b.pooled_lnrr * (1 if gap > 0 else -1 if gap < 0 else 0)
                score += contrib
                parts.append(f"{base}: {contrib:+.3f}")
        best = min(CERTAINTY_ORDER.index(b.certainty) for b in bs)
        seen.add(cand.factor_code)
        why += [f"후보 출처 {cand.source}({cand.candidate_id})"] + ([room_note] if room_note else []) + unit_notes + [
                f"근거 묶음 {', '.join(b.bundle_id for b in bs)}, 연구 그룹 {len(groups)}곳",
                f"처리 수준 = 문헌 수준 {[round(x, 4) for x in levels]}의 중앙값(연구실 단위, 변환 {fv.conversion})",
                f"목표 간극 방향 점수 {score:+.3f} ({'; '.join(parts) or '핵심 성분 근거 없음'})",
                "논문에 없는 나머지 조건은 0차수 설정값(연구실 표준값)으로 채움"]
        passed.append((score, -best, len(groups), cand.factor_code, SelectedCondition(
            condition_id="", factor_code=cand.factor_code, setpoint_key=fv.setpoint_key, unit=r.unit,
            control_value=control, treatment_value=round(treat, 6), source_levels=levels,
            bundle_ids=[b.bundle_id for b in bs], group_count=len(groups), rank_score=round(score, 6), trace=why)))
    passed.sort(key=lambda x: (-x[0], -x[1], -x[2], x[3]))
    k = run_cap(inp)
    selected = []
    for i, (*_, cond) in enumerate(passed):
        if k is None or i < k:
            selected.append(cond.model_copy(update={"condition_id": f"C{i + 1}"}))
        else:
            rejected.append({"factor": cond.factor_code, "reason": f"작기 상한 초과(작기 {inp.max_runs}개 = "
                                                                  f"요인 {k}개까지)", "rank_score": cond.rank_score})
    return selected, rejected


def round1_template(crop_profile_id: str) -> Round1Input | None:
    """작물별 1차수 입력 템플릿(`knowledge/templates/round1.<작물>.json`). 없으면 None."""
    import json

    from herb_ai.knowledge.catalogs import DATA_DIR
    p = DATA_DIR / "templates" / f"round1.{crop_profile_id}.json"
    return Round1Input.model_validate(json.loads(p.read_text(encoding="utf-8"))) if p.exists() else None


def testable_factors(table: EvidenceTable, catalog: CriteriaCatalog, form: PurposeForm, setpoints: Setpoints,
                     inp: Round1Input | None, shelf_rooms: dict[str, str] | None, basis: str) -> dict:
    """C 단계 9번 필터만 미리 돌린다(2026-12-18 실제 운영 사례: 0차수 재배를 마친 뒤 1차수 설계에서야 "시험할 수 있는
    조건이 없다"로 막힘). 후보는 근거 표 요인 전체, 에이전트1·목표 간극·작기 상한은 쓰지 않는다. 필터는 select_conditions
    그대로라 C 결과와 같다(1차수 입력·0차수 입력이 이 기준과 같다면). basis: 어떤 입력으로 봤는지(검수지 표시용)."""
    if inp is None:
        return {"basis": basis, "checked": False, "testable": [], "not_testable": [],
                "note": "1차수 입력 템플릿이 없어 미리 보지 못했다"}
    loose = inp.model_copy(update={"layout": "PAIRED_SCREEN", "max_runs": None})
    conds, rejected = select_conditions([], table, catalog, form, setpoints, None, loose, shelf_rooms=shelf_rooms)
    return {"basis": basis, "checked": True, "testable": [c.factor_code for c in conds],
            "not_testable": [{"factor": r["factor"], "reason": r["reason"]} for r in rejected],
            "note": ("연구실에서 1차수로 시험할 수 있는 요인이 없다. 이대로면 0차수 재배 뒤 1차수 설계에서 막힌다. 근거 표 "
                     "검수(answer_edits)로 빠진 근거를 보완하거나 1차수 입력(factor_map)·목적 양식의 연구실 범위를 확인한다")
            if not conds else "1차수 필터를 통과하는 요인이 있다(근거 표·입력이 바뀌면 다시 본다)"}


def crossover_runs(conditions: list[SelectedCondition], shelves: list[str], inp: Round1Input
                   ) -> list[CrossoverRun]:
    if len(shelves) != 2:
        raise ValueError("교차 설계는 선반 2개를 가정한다")
    rng = np.random.default_rng(inp.seed)
    runs, n = [], 0
    for c in conditions:
        first = str(rng.choice(shelves))
        other = shelves[1] if first == shelves[0] else shelves[0]
        for j in range(inp.runs_per_condition):
            n += 1
            t, ctl = (first, other) if j % 2 == 0 else (other, first)
            runs.append(CrossoverRun(run_no=n, condition_id=c.condition_id, treatment_shelf=t, control_shelf=ctl,
                                     run_dir=f"c/run{n}/"))
    return runs


def paired_run_count(n_conditions: int) -> int:
    """PAIRED_SCREEN 작기 수 = 1 + ⌈(N−1)/2⌉(N = 0이면 0). 작기 1은 {대조, 조건 1}이다."""
    if n_conditions <= 0:
        return 0
    return 1 + math.ceil((n_conditions - 1) / 2)


def paired_screen_runs(conditions: list[SelectedCondition], shelves: list[str], inp: Round1Input
                       ) -> list[CrossoverRun]:
    """PAIRED_SCREEN 배치(사용자 방식 2026-12-13, 제안 ③ 그대로).
    작기 1: {대조, 조건 1}. 이후 작기마다 남은 조건 두 개를 두 트레이에 하나씩 둔다.
    조건이 홀수로 남으면 마지막 작기는 {대조, 그 조건}이다. 두 트레이의 배정은 정렬된 선반 순서대로 고정한다.
    작기 중에는 조건을 바꾸지 않는다. 대조 트레이 자료는 작기마다 쌓아 기준 자료로 합친다(analysis 참고)."""
    if len(shelves) != 2 or len(set(shelves)) != 2:
        raise ValueError("PAIRED_SCREEN 배치는 서로 다른 선반 2개를 가정한다")
    first, second = sorted(shelves)
    ids = [c.condition_id for c in conditions]
    arms_per_run: list[tuple[str, str]] = []
    if ids:
        arms_per_run.append((CONTROL_ARM, ids[0]))
        rest = ids[1:]
        for i in range(0, len(rest), 2):
            pair = rest[i:i + 2]
            arms_per_run.append((pair[0], pair[1]) if len(pair) == 2 else (CONTROL_ARM, pair[0]))
    runs = []
    for n, (a, b) in enumerate(arms_per_run, start=1):
        runs.append(CrossoverRun(run_no=n, run_dir=f"c/run{n}/", shelf_arms={first: a, second: b}))
    if len(runs) != paired_run_count(len(ids)):
        raise ValueError("PAIRED_SCREEN 작기 수 계산이 맞지 않는다")
    return runs


def deterministic_expectations(conditions: list[SelectedCondition], table: EvidenceTable, key_outcomes: list[str]):
    """근거 묶음 통합 효과 × 할인 가중치로 만든 결정론 예상(방향·크기). 에이전트2 예상과 함께 등록한다."""
    from herb_ai.domain.round1 import ExpectedOutcome
    out = []
    bundles = {b.bundle_id: b for b in table.bundles}
    for c in conditions:
        for bid in c.bundle_ids:
            b = bundles[bid]
            base = b.outcome.split("@")[0]
            if base not in key_outcomes or b.pooled_lnrr is None:
                continue
            tw = [table.assessments[e].transfer_weight for e in b.experiment_ids]
            l = b.pooled_lnrr * sum(tw) / len(tw)
            out.append(ExpectedOutcome(
                expectation_id=f"EXP-D-{c.condition_id}-{base}", condition_id=c.condition_id, outcome=base,
                direction="UP" if l > 0 else "DOWN" if l < 0 else "NONE",
                magnitude_pct=round((math.exp(l) - 1) * 100, 1), evidence_ids=[bid], source="DETERMINISTIC"))
    return out
