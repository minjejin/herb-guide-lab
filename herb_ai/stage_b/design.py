"""B 단계 5번: 0차수 계획서(결정론). 결과는 DESIGN 승인을 받는다.

- 설정값을 목적 양식의 연구실 조절 범위로 검사한다(범위 밖이면 계획을 만들지 않는다).
- 식물 위치를 정하고, GC-MS 시료를 선반·가장자리로 층화해 무작위로 뽑는다.
- 수확 순서와 GC-MS 분석 순서를 무작위로 정해 선반·위치가 순서·배치와 겹치지 않게 한다.
품종이 1개라 처리 배치(무작위 배정)는 없다. 시드를 고정해 같은 입력이면 같은 계획이 나온다.
"""
from __future__ import annotations

import numpy as np

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import RANGE_KEYS, PlantSlot, Round0Input, Round0Plan


class DesignError(ValueError):
    pass


def check_ranges(inp: Round0Input, form: PurposeForm) -> list[str]:
    """범위 밖 설정값 목록과 검사 기록."""
    sp = inp.setpoints.model_dump()
    problems, trace = [], []
    for r in form.lab_control_ranges:
        key = RANGE_KEYS.get(r.variable, r.variable)
        if key not in sp:
            trace.append(f"범위 '{r.variable}'에 대응하는 설정값 없음(검사 안 함)")
            continue
        keys = (key, "air_temp_night_c") if r.variable == "air_temp" else (key,)
        for name in keys:
            v = sp[name]
            if not (r.lo <= v <= r.hi):
                problems.append(f"{name}={v}가 연구실 조절 범위 {r.lo}~{r.hi} {r.unit} 밖")
            else:
                trace.append(f"{name}={v} 범위 {r.lo}~{r.hi} 안")
    if inp.setpoints.air_temp_night_c > inp.setpoints.air_temp_day_c:
        problems.append("야간 기온이 주간 기온보다 높다")
    if problems:
        raise DesignError("; ".join(problems))
    return trace


def make_plan(plan_id: str, form: PurposeForm, inp: Round0Input) -> Round0Plan:
    if inp.cultivar not in form.candidate_cultivars:
        raise DesignError(f"품종 '{inp.cultivar}'이 목적 양식의 후보 품종에 없다")
    trace = check_ranges(inp, form)
    rng = np.random.default_rng(inp.seed)
    lay = inp.layout
    plants: list[PlantSlot] = []
    for sh in lay.shelves:
        for r in range(1, lay.rows_per_shelf + 1):
            for c in range(1, lay.cols_per_shelf + 1):
                edge = c in (1, lay.cols_per_shelf)
                plants.append(PlantSlot(plant_id=f"{sh.shelf_id}-r{r}c{c}", shelf_id=sh.shelf_id, row=r, col=c,
                                        edge=edge))
    trace.append(f"식물 {len(plants)}주 = 선반 {len(lay.shelves)}개 × {lay.plants_per_shelf}주. "
                 "가장자리 = 선반 양 끝 열")

    k = inp.protocol.gcms_plants_per_shelf
    if k > lay.plants_per_shelf:
        raise DesignError("선반당 GC-MS 시료 수가 선반당 식물 수보다 많다")
    samples: list[str] = []
    for sh in lay.shelves:
        on = [p for p in plants if p.shelf_id == sh.shelf_id]
        edge = [p.plant_id for p in on if p.edge]
        center = [p.plant_id for p in on if not p.edge]
        n_edge = int(round(k * len(edge) / len(on)))
        if k >= 2 and edge and center:
            n_edge = min(max(n_edge, 1), k - 1)
        n_edge = min(n_edge, len(edge))
        pick = list(rng.choice(edge, n_edge, replace=False)) + \
            list(rng.choice(center, k - n_edge, replace=False))
        samples += sorted(str(x) for x in pick)
        trace.append(f"{sh.shelf_id}: GC-MS 시료 {k}주(가장자리 {n_edge}, 안쪽 {k - n_edge}) 층화 무작위")

    harvest_order = [str(x) for x in rng.permutation([p.plant_id for p in plants])]
    run_order = [str(x) for x in rng.permutation(samples)]
    bs = inp.protocol.gcms_batch_size
    batches = {f"B{i // bs + 1:02d}": run_order[i:i + bs] for i in range(0, len(run_order), bs)}
    shelf_of = {p.plant_id: p.shelf_id for p in plants}
    for b, ids in batches.items():
        shelves = {shelf_of[i] for i in ids}
        if len(lay.shelves) > 1 and len(shelves) == 1 and len(ids) > 1:
            trace.append(f"경고: 배치 {b}에 선반 하나의 시료만 있다(배치 편향과 선반 효과가 겹침)")
    trace.append(f"GC-MS 배치 {len(batches)}개(배치당 최대 {bs}, 예시). 분석 순서 무작위")
    return Round0Plan(plan_id=plan_id, project_id=form.project_id, cultivar=inp.cultivar,
                      duration_days=inp.duration_days, setpoints=inp.setpoints, layout=lay, protocol=inp.protocol,
                      bands=inp.bands, plants=plants, gcms_samples=samples, harvest_order=harvest_order,
                      gcms_run_order=run_order, gcms_batches=batches, replicate_target=inp.replicate_target,
                      seed=inp.seed, design_trace=trace)


def controller_config(plan: Round0Plan) -> dict:
    """재배 시설 제어기용 설정 파일(내보내기 전용). 실제 장비에 적용하지 않는다(명세 0.4 AG23)."""
    source = ("승인된 1차수 설계(DESIGN v2)로 만든 작기 계획의 설정값이다. 처리 선반은 shelf_setpoints 값을 쓴다"
              if plan.shelf_setpoints else "승인된 0차수 계획서의 설정값이다")
    cfg = {"export_only": True,
           "note": "내보내기 전용 파일이다. 실제 장비 작동 대상이 확정되지 않아 이 시스템은 장비에 적용하지 않는다. "
                   f"연구원이 제어기에 직접 입력한다. 모든 값은 {source}",
           "plan_id": plan.plan_id, "facility_id": plan.layout.facility_id,
           "duration_days": plan.duration_days,
           "setpoints": plan.setpoints.model_dump(),
           "shelves": [s.model_dump() for s in plan.layout.shelves]}
    if plan.shelf_setpoints:   # 1차수 작기만. 0차수 설정 파일은 검수(2026-12-12)된 형식 그대로다
        cfg.update(shelf_setpoints=plan.shelf_setpoints, run_label=plan.run_label,
                   tank_per_shelf=plan.layout.tank_per_shelf)
    return cfg
