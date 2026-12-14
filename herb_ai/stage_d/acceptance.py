"""합격 판정(결정론). 설계 docs/decisions/stage_d_design.md 5.2·8.3·8.5절.

D 차수 판정과 C 1차수 소급 판정이 같은 함수를 쓰고, E 단계 17번도 이 모듈을 import해 쓴다.
- 판정 순서: HELD(자료 부족·잠금 무효) → FAILS(구간 전체가 불리한 쪽) → MEETS(구간 전체가 충족) → BORDERLINE.
- 향 거리는 목표 성분 부분조성의 Aitchison 거리다(C `_aitchison`과 같은 정의).
- `d_floor`는 목표 비율 유지 기준 거리이고 수학적 하한은 `d_floor_infimum`이다(검토 stats-D-STAT-02).
- HELD 사유 코드: HOLD_UNITS·HOLD_ONE_SHELF·HOLD_GCMS_SHARE·HOLD_GCMS_MIN·HOLD_LOCK(`hold_reason`),
  HOLD_CONTROL·HOLD_MODEL(`analysis`가 붙인다), HOLD_REFERENCE(새 경로 `combo`가 붙인다: 합친 기준 자료 부족).
- 검출 비율 기준(`lod_bound_share`), 시료 비율·최소 시료 수는 `StageDInput`의 예시값을 호출하는 쪽이 넘긴다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import math

from herb_ai.domain.purpose import AcceptanceCriteria
from herb_ai.domain.round_d import Interval
from herb_ai.stage_c.analysis import _aitchison

aitchison = _aitchison   # aitchison(a, b): 공통 양수 성분이 2개 미만이면 None


def lod_bound(detect_share: dict[str, float], share_min: float) -> set[str]:
    """승인한 C·D 시료 가운데 검출 비율이 share_min(예시 0.5) 미만인 목표 성분(LOD_BOUND, 설계 5.2절)."""
    return {k for k, s in detect_share.items() if s < share_min}


def d_floor(target_pct: dict[str, float], lod_bound: set[str], substitute_pct: float) -> float | None:
    """목표 비율 유지 기준 거리(설계 8.5절 G0-5의 d_floor): LOD_BOUND 성분은 대체값(%), 나머지 목표 성분은 목표와
    같을 때의 Aitchison 거리. 대체값은 C와 같은 `below_lod_relative_pct × lod_replacement_factor`를 넘긴다.

    이 값은 **도달 가능한 거리의 수학적 하한이 아니다**(검토 stats-D-STAT-02). Aitchison 거리는 목표 성분 사이
    비율에만 의존하므로, 나머지 목표 성분을 함께 옮기면 거리가 더 작아질 수 있다. 참 하한은 `d_floor_infimum`이다.
    G0-5는 이 값(나머지 목표 성분의 비율을 지킨다는 가정)으로 판단하고, 실측 MEETS가 있으면 실측을 앞세운다
    (`stop_rule.evaluate`)."""
    if not substitute_pct > 0:
        raise ValueError("미검출 대체값은 0보다 커야 한다")
    comp = {k: (substitute_pct if k in lod_bound else v) for k, v in target_pct.items()}
    return aitchison(comp, target_pct)


def d_floor_infimum(target_pct: dict[str, float], lod_bound: set[str], substitute_pct: float) -> float | None:
    """LOD_BOUND 성분을 대체값에 묶고 나머지 목표 성분을 마음대로 움직일 때의 Aitchison 거리 하한(참 하한).
    a_l = log 대체값 − log 목표(l ∈ LOD_BOUND)라 할 때 sqrt(Σ_l (a_l − 평균 a)²)이고, LOD_BOUND 성분이 0·1개면 0이다.
    나머지 목표 성분을 모두 LOD_BOUND 성분의 평균 log 비율만큼 함께 옮기면 이 값에 닿는다(현실성은 따지지 않는다).
    `d_floor`와 같이 목표 성분(목표 > 0)이 2개 미만이면 None."""
    if not substitute_pct > 0:
        raise ValueError("미검출 대체값은 0보다 커야 한다")
    keys = [k for k, v in target_pct.items() if v > 0]
    if len(keys) < 2:
        return None
    a = [math.log(substitute_pct) - math.log(target_pct[k]) for k in keys if k in lod_bound]
    if len(a) < 2:
        return 0.0
    # 목표 성분이 모두 LOD_BOUND면 움직일 성분이 없고, 아래 식은 d_floor와 같다
    m = sum(a) / len(a)
    return math.sqrt(sum((x - m) ** 2 for x in a))


def _clr_sq_terms(comp: dict[str, float], target: dict[str, float]) -> dict[str, float] | None:
    keys = [k for k in comp if k in target and comp[k] > 0 and target[k] > 0]
    if len(keys) < 2:
        return None
    la = {k: math.log(comp[k]) for k in keys}
    lb = {k: math.log(target[k]) for k in keys}
    ma, mb = sum(la.values()) / len(keys), sum(lb.values()) / len(keys)
    return {k: ((la[k] - ma) - (lb[k] - mb)) ** 2 for k in keys}


def distance_dominance(comp: dict[str, float], target: dict[str, float], lod_bound: set[str]) -> float | None:
    """거리 제곱(clr 제곱차 합) 가운데 LOD_BOUND 성분이 차지하는 비중(설계 8.3절). 0.5(예시)를 넘으면 경고.
    거리를 계산할 수 없으면 None, 거리가 0이면 0."""
    terms = _clr_sq_terms(comp, target)
    if terms is None:
        return None
    total = sum(terms.values())
    if total <= 0:
        return 0.0
    return sum(v for k, v in terms.items() if k in lod_bound) / total


def hold_reason(units_valid: int, shelves, n_gcms: int, n_planned: int, min_share: float, min_n: int, *,
                lock_valid: bool = True, unit_rules: bool = True) -> str | None:
    """판정 보류 사유(설계 8.3절 HELD, 명세 H02). 해당 없으면 None.
    shelves: 처리가 놓인 선반 목록(또는 선반 수). 사유가 여럿이면 " / "로 잇는다. 각 사유는 "코드: 설명"이다.
    unit_rules: False면 HOLD_UNITS·HOLD_ONE_SHELF를 검사하지 않는다(새 경로 PAIRED_COMBO의 식물 단위 모형,
    docs/decisions/stage_d_paired_combo.md 4장). 기본값 True는 지금 동작 그대로다(E 단계 접점)."""
    n_shelves = shelves if isinstance(shelves, int) else len(set(shelves))
    out = []
    if unit_rules and units_valid < 2:
        out.append(f"HOLD_UNITS: 유효 단위 {units_valid}개(< 2)")
    if unit_rules and n_shelves < 2:
        out.append(f"HOLD_ONE_SHELF: 선반 {n_shelves}개에만 놓임")
    if n_gcms < min_share * n_planned:
        out.append(f"HOLD_GCMS_SHARE: GC-MS 시료 {n_gcms}/{n_planned}(< {min_share:.0%}, 예시)")
    if n_gcms < min_n:
        out.append(f"HOLD_GCMS_MIN: GC-MS 시료 {n_gcms}개(< {min_n}, 예시)")
    if not lock_valid:
        out.append("HOLD_LOCK: 데이터 잠금 승인이 유효하지 않음")
    return " / ".join(out) if out else None


def control_intensity() -> Interval:
    """대조군의 강도비(같은 차수 대조군 대비)는 정의상 1이다."""
    return Interval(mean=1.0, se=0.0, df=None, lo=1.0, hi=1.0)


def acceptance_status(distance: Interval | None, fresh_weight: Interval | None, intensity_ratio: Interval | None,
                      criteria: AcceptanceCriteria, hold: str | None) -> tuple[str, list[str]]:
    """합격 판정(설계 8.3절). 구간은 원척도(거리, 주당 g, 강도비)의 양측 구간이다.

    HELD: hold 사유가 있거나 지표 구간이 없음(판정할 수 없는 지표로 FAILS를 확정하지 않는다).
    FAILS: 거리 하한 > 상한값, 또는 생체중 상한 < 하한값, 또는 강도비 상한 < 비율(구간 전체가 불리한 쪽).
    MEETS: 거리 상한 ≤ 상한값, 생체중 하한 ≥ 하한값, 강도비 하한 ≥ 비율을 모두 충족.
    그 밖은 BORDERLINE. 대조군 강도비는 `control_intensity()`를 넘긴다.
    """
    if hold:
        return "HELD", [f"판정 보류: {hold}"]
    metrics = {"aroma_distance": distance, "fresh_weight": fresh_weight, "intensity_ratio": intensity_ratio}
    missing = [k for k, v in metrics.items() if v is None or v.lo is None or v.hi is None]
    if missing:
        return "HELD", [f"판정 보류: 구간이 없는 지표 {missing}"]
    c = criteria
    fails, meets, trace = [], [], []
    fails.append(distance.lo > c.aroma_distance_max)
    meets.append(distance.hi <= c.aroma_distance_max)
    trace.append(f"향 거리 구간 [{distance.lo:.4g}, {distance.hi:.4g}] 대 상한 {c.aroma_distance_max}")
    fails.append(fresh_weight.hi < c.yield_min_g_per_plant)
    meets.append(fresh_weight.lo >= c.yield_min_g_per_plant)
    trace.append(f"생체중 구간 [{fresh_weight.lo:.4g}, {fresh_weight.hi:.4g}] g 대 하한 {c.yield_min_g_per_plant}")
    fails.append(intensity_ratio.hi < c.intensity_min_ratio)
    meets.append(intensity_ratio.lo >= c.intensity_min_ratio)
    trace.append(f"강도비 구간 [{intensity_ratio.lo:.4g}, {intensity_ratio.hi:.4g}] 대 하한 {c.intensity_min_ratio}")
    if any(fails):
        names = [k for k, f in zip(metrics, fails) if f]
        return "FAILS", trace + [f"구간 전체가 불리한 지표: {names}"]
    if all(meets):
        return "MEETS", trace + ["세 지표의 구간 전체가 기준을 충족"]
    names = [k for k, m in zip(metrics, meets) if not m]
    return "BORDERLINE", trace + [f"구간이 기준에 걸친 지표: {names}"]
