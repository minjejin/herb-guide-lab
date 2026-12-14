"""D 단계 차수 배치(결정론). 설계 docs/decisions/stage_d_design.md 3.1·3.2절.

- 탐색 차수: 유든 방진(작기 3 × 선반 2). 기준 배치는 작기 j의 S1에 p_j, S2에 p_(j+1 mod 3)이다.
  그러면 각 처리가 두 선반에 한 번씩 놓이고(선반 = 완전 블록), 처리 쌍은 한 작기에서 한 번씩 만난다
  (작기 = λ = 1인 균형 불완비 블록).
- 무작위화(PCG64, 시드 = d_input.seed + 1000·k, 예시): 처리와 p0·p1·p2의 대응(6), 작기 순서(6), 선반 뒤집기(2).
  난수 조합 72가지가 모두 위 균형을 가진다. 72가지는 서로 다른 배치 12가지(유향 3-순환 2개 × 작기 순서 6)로
  모이고, 배치마다 6가지 조합이 대응해 12가지가 같은 확률로 나온다.
- 확인 차수: 교차 2작기(C 방식). 첫 작기에서 어느 처리를 첫 선반에 둘지만 무작위로 정하고 둘째 작기에서 바꾼다.
- 처리가 대조군이면 처리는 {CTL, CAN, CAN2}이고 같은 유든 배치를 쓴다(처리 ID 3개를 받는다).
- 새 경로(PAIRED_COMBO): 작기 하나에 트레이 두 개를 정렬된 선반 순서로 고정 배정한다(`combo_run`, 무작위화 없음).
- GC-MS 시료는 선반당 6주(예시, 0차수 절차서)다. 시료 식물 선택·분석 순서는 작기 계획(B `make_plan`)이 정한다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import numpy as np

from herb_ai.core.hashing import content_hash
from herb_ai.domain.round_d import DRun

LAYOUT_SEED_STRIDE = 1000   # 배치 시드 = d_input.seed + 1000·k (예시, 설계 9.4절)


def layout_seed(seed: int, round_no: int) -> int:
    """차수 k의 배치 시드."""
    return int(seed) + LAYOUT_SEED_STRIDE * int(round_no)


def _check(arm_ids: list[str], shelves: list[str], n_arms: int, run_start: int, round_no: int) -> None:
    if len(shelves) != 2 or len(set(shelves)) != 2:
        raise ValueError("D 배치는 서로 다른 선반 2개를 가정한다")
    if len(arm_ids) != n_arms or len(set(arm_ids)) != n_arms:
        raise ValueError(f"서로 다른 처리 {n_arms}개가 필요하다: {arm_ids}")
    if run_start < 1:
        raise ValueError("작기 번호는 1부터다")
    if round_no < 2:
        raise ValueError("D 차수는 2부터다")


def youden_layout(arm_ids: list[str], perm, order, flip: bool) -> list[tuple[str, str]]:
    """난수 조합 하나(처리 순열 perm, 작기 순서 order, 선반 뒤집기 flip)의 작기별 (첫 선반, 둘째 선반) 처리."""
    p = [arm_ids[int(i)] for i in perm]
    rows = []
    for j in order:
        a, b = p[int(j)], p[(int(j) + 1) % 3]
        rows.append((b, a) if flip else (a, b))
    return rows


def youden_runs(arm_ids: list[str], shelves: list[str], run_start: int, round_no: int, seed: int
                ) -> tuple[list[DRun], dict]:
    """탐색 차수의 유든 3작기 배치. seed는 `d_input.seed`이고 배치 시드는 seed + 1000·round_no다.
    작기 번호는 run_start(C 설계 최대 작기 번호 + 1 또는 직전 D 차수 다음)부터 차례로 매긴다."""
    _check(arm_ids, shelves, 3, run_start, round_no)
    s = layout_seed(seed, round_no)
    rng = np.random.default_rng(np.random.PCG64(s))
    perm = [int(x) for x in rng.permutation(3)]
    order = [int(x) for x in rng.permutation(3)]
    flip = bool(rng.integers(2))
    rows = youden_layout(arm_ids, perm, order, flip)
    runs = [DRun(run_no=run_start + i, round_no=round_no, shelf_arms={shelves[0]: a, shelves[1]: b},
                 run_dir=f"d/run{run_start + i}/") for i, (a, b) in enumerate(rows)]
    rand = {"design": "YOUDEN_3RUN", "rng": "PCG64", "base_seed": int(seed), "round_no": round_no, "seed": s,
            "arm_positions": [arm_ids[i] for i in perm], "run_order": order, "flip": flip,
            "combinations": 72, "distinct_layouts": 12,
            "table": [{"run_no": r.run_no, **r.shelf_arms} for r in runs],
            "rule": "작기 j의 첫 선반에 p_j, 둘째 선반에 p_(j+1 mod 3). 처리마다 선반별 1회, 처리 쌍마다 작기 1회",
            "is_example": True}
    return runs, rand


def confirm_runs(arm_ids: list[str], shelves: list[str], run_start: int, round_no: int, seed: int
                 ) -> tuple[list[DRun], dict]:
    """확인 차수의 교차 2작기 배치. 처리 2개가 두 작기에서 선반을 바꾼다. 배치 시드는 seed + 1000·round_no다."""
    _check(arm_ids, shelves, 2, run_start, round_no)
    s = layout_seed(seed, round_no)
    rng = np.random.default_rng(np.random.PCG64(s))
    first = int(rng.integers(2))
    a, b = arm_ids[first], arm_ids[1 - first]
    rows = [(a, b), (b, a)]
    runs = [DRun(run_no=run_start + i, round_no=round_no, shelf_arms={shelves[0]: x, shelves[1]: y},
                 run_dir=f"d/run{run_start + i}/") for i, (x, y) in enumerate(rows)]
    rand = {"design": "CROSSOVER_2RUN", "rng": "PCG64", "base_seed": int(seed), "round_no": round_no, "seed": s,
            "first_shelf_arm": a, "combinations": 2, "distinct_layouts": 2,
            "table": [{"run_no": r.run_no, **r.shelf_arms} for r in runs],
            "rule": "두 처리가 두 작기에서 선반을 바꾼다(C 교차 방식)", "is_example": True}
    return runs, rand


def combo_run(arms: list[str], shelves: list[str], run_no: int, round_no: int) -> tuple[list[DRun], dict]:
    """새 경로(PAIRED_COMBO, docs/decisions/stage_d_paired_combo.md 2장)의 작기 하나 배치. 차수 하나 = 작기 하나 = 트레이 두 개.

    arms[i]를 정렬된 선반 순서의 i번째 선반에 고정 배정한다(C `paired_screen_runs`와 같은 규칙). 같은 처리를 두 트레이에
    두는 것(식물 수 늘림)도 받는다. 무작위화·교대·뒤집기는 하지 않는다(사용자 가정 B6). 배치 기록(산출물)의 rule 문구는
    "정렬된 선반 순서로 고정 배정한다"까지만 쓴다(하지 않는 일과 그 이유를 산출물에 적지 않는다).
    돌려주는 값은 `youden_runs`·`confirm_runs`와 같은 형식이다: ([DRun 하나], 배치 기록)."""
    if len(shelves) != 2 or len(set(shelves)) != 2:
        raise ValueError("새 경로 배치는 서로 다른 선반 2개를 가정한다")
    if len(arms) != 2 or not all(isinstance(a, str) and a for a in arms):
        raise ValueError(f"트레이 두 개에 놓을 처리 2개가 필요하다: {arms}")
    if run_no < 1:
        raise ValueError("작기 번호는 1부터다")
    if round_no < 2:
        raise ValueError("D 차수는 2부터다")
    ordered = sorted(shelves)
    run = DRun(run_no=run_no, round_no=round_no, shelf_arms={ordered[0]: arms[0], ordered[1]: arms[1]},
               run_dir=f"d/run{run_no}/")
    info = {"design": "COMBO_RUN_FIXED", "round_no": round_no, "table": [{"run_no": run_no, **run.shelf_arms}],
            "same_treatment_both_trays": arms[0] == arms[1],
            "rule": "정렬된 선반 순서로 고정 배정한다"}
    return [run], info


def sample_plan(runs: list[DRun], gcms_per_shelf: int) -> dict:
    """차수의 측정 계획(GC-MS 시료 수). 선반당 gcms_per_shelf주(예시 6, 0차수 절차서)를 계획한다.
    식물 선택·분석 순서·배치는 작기 계획(B `make_plan`, 시드 d_input.seed + n)이 정하고, 한 작기 시료는 같은 배치에서
    분석한다. `units`의 키는 "작기:선반"이다."""
    if gcms_per_shelf < 1:
        raise ValueError("선반당 GC-MS 시료 수는 1 이상이어야 한다")
    units, per_arm = {}, {}
    for r in runs:
        for shelf, arm in r.shelf_arms.items():
            units[f"{r.run_no}:{shelf}"] = {"run_no": r.run_no, "shelf_id": shelf, "arm_id": arm,
                                            "gcms_planned": gcms_per_shelf}
            pa = per_arm.setdefault(arm, {"units": 0, "gcms_planned": 0})
            pa["units"] += 1
            pa["gcms_planned"] += gcms_per_shelf
    return {"gcms_per_shelf": gcms_per_shelf, "units": units, "per_arm": per_arm,
            "total_gcms": gcms_per_shelf * len(units), "runs": [r.run_no for r in runs],
            "rule": "한 작기의 시료는 같은 GC-MS 배치에서 분석하고 분석 순서는 무작위(작기 계획이 정한다)",
            "is_example": True}


def planned_counts(plan: dict) -> dict[tuple[int, str], int]:
    """`sample_plan` 결과 → {(작기, 선반): 계획 GC-MS 수}(`stats.unit_summaries`의 planned 인자)."""
    return {(int(u["run_no"]), str(u["shelf_id"])): int(u["gcms_planned"]) for u in plan["units"].values()}


def plan_hash(obj) -> str:
    """계획 해시(정렬 JSON의 SHA-256). 배치·측정 계획·사전 등록을 묶은 객체에 쓴다."""
    return content_hash(obj)
