"""D 단계 요인 공간·처리 등록부·신뢰 영역·격자·하드 필터(결정론). 설계 docs/decisions/stage_d_design.md 3.1·4.1~4.3·6.1·6.2절.

- 들어오는 요인(4.1): 승인된 C 보고서에서 Python 판정이 POSITIVE이고 판정 보류가 없는 조건의 요인 가운데
  연구실 범위가 있고, 선반 단위이고(탱크 키는 선반마다 탱크가 있을 때만), 설정 간격이 있는 것만 넣는다.
- 허용 범위(4.2): lo = max(연구실 lo, 근거 lo − 여유·w), hi = min(연구실 hi, 근거 hi + 여유·w), w = 연구실 폭.
  정규화 좌표 z = (x − 0차수 설정값) / w 라서 대조군이 z = 0이다.
- 처리 등록부(3.1·4.3): 설정값 전체를 설정 간격으로 반올림한 뒤 재배 일수·측정 절차서 해시와 함께 같으면 같은 처리다.
  `TRT001`은 대조군이다. 간격 격자의 원점은 대조군(0차수) 설정값이다.
- 신뢰 영역(6.1): 요인마다 [시험 수준 최소 − ρ·w, 최대 + ρ·w] ∩ 허용 범위. 반경 ρ의 처음 값·갱신 배수·범위는
  `TrustRegionSpec`의 예시값이다.
- 격자(6.2): 신뢰 영역 안의 설정 간격 전 격자다. 상한을 넘으면 간격의 정수배로 균등하게 성기게 한다. 무작위 풀은 없다.
- 하드 필터(6.2): RANGE·TRUST·EXTRAP·SAFETY·DUPLICATE·GRANULARITY·SETPOINTS를 `point_blocks` 하나로 검사한다.
  에이전트2 수정안 검증도 같은 함수를 쓴다. 부작용 규칙은 `StageDInput.safety_rules` 데이터로 받아 Python이 비교한다.
모든 거리 기준·반경·상한은 `StageDInput`의 예시값을 호출하는 쪽이 넘긴다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import itertools
import math
from typing import Iterable

import numpy as np
from pydantic import ValidationError

from herb_ai.core.hashing import content_hash
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import RANGE_KEYS, VARIABLES, Setpoints
from herb_ai.domain.round1 import Round1Design, Round1Report, SelectedCondition
from herb_ai.domain.round_d import (
    SearchDimension, SearchSpace, StageDInput, TreatmentRecord, TrustBox, TrustRegionSpec,
)
from herb_ai.stage_c.select import TANK_KEYS, lab_range

# 하드 필터 이름(설계 6.2절 표 순서). point_blocks는 이 순서로 돌려준다
FILTERS = ("RANGE", "TRUST", "EXTRAP", "SAFETY", "DUPLICATE", "GRANULARITY", "SETPOINTS")

# 방 1개 시설에서 방 단위인 설정값(기온·습도·CO2, 설계 2장). 작기 효과와 1:1로 교락해 탐색하지 않는다.
# 목적 양식에서 granularity가 "room"인 범위의 설정값도 방 단위로 본다(`room_keys`)
DEFAULT_ROOM_KEYS = frozenset({"air_temp_day_c", "air_temp_night_c", "rh_pct", "co2_ppm"})

_STEP_TOL = 1e-6      # 간격 격자 판정 허용 오차(간격 단위)
_DIST_EPS = 1e-9      # 정규화 거리 경계 비교의 부동소수 허용 오차
_ROUND = 10           # 설정값 부동소수 잡음 제거 자릿수


# ---------------------------------------------------------------- 간격 격자

def on_step(value: float, step: float, origin: float) -> bool:
    """value가 origin(대조군 설정값)에서 step의 정수배만큼 떨어져 있는가(설계 6.2절 GRANULARITY)."""
    if not step > 0:
        raise ValueError("설정 간격은 0보다 커야 한다")
    r = (float(value) - float(origin)) / float(step)
    return math.isfinite(r) and abs(r - round(r)) <= _STEP_TOL


def snap(value: float, step: float, origin: float) -> float:
    """origin에서 시작하는 간격 격자의 가장 가까운 점."""
    if not step > 0:
        raise ValueError("설정 간격은 0보다 커야 한다")
    k = round((float(value) - float(origin)) / float(step))
    return _clean(float(origin) + k * float(step))


def _clean(v: float) -> float:
    v = round(float(v), _ROUND)
    return 0.0 if v == 0 else v    # -0.0을 0.0으로


# ---------------------------------------------------------------- 4.1 들어오는 요인

def room_keys(form: PurposeForm) -> set[str]:
    """방 단위 설정값: 기본 방 단위 키(기온·습도·CO2) ∪ 목적 양식에서 granularity가 room인 범위의 설정값."""
    out = set(DEFAULT_ROOM_KEYS)
    for r in form.lab_control_ranges:
        if r.granularity == "room":
            key = RANGE_KEYS.get(r.variable, r.variable)
            out.add(key)
            if r.variable == "air_temp":
                out.add("air_temp_night_c")
    return out


def eligible_factors(c_design: Round1Design, c_report: Round1Report, form: PurposeForm, tank_per_shelf: bool,
                     steps: dict[str, float], max_factors: int | None, *, allow_room: bool = False,
                     undetermined_ok: bool | Iterable[str] = (), setpoint_conflict: bool = False
                     ) -> tuple[list[SelectedCondition], list[dict]]:
    """D 탐색 요인(설계 4.1절). 돌려주는 조건은 C 설계 순서(조건 ID 순)이고, 넣지 않은 요인은
    {factor_code, condition_id, code, reason}으로 기록한다.

    code: C_NEGATIVE·C_UNDETERMINED(판정), C_HELD(판정 보류), NO_RESULT(보고서에 없음), NO_FACTOR_MAP(연구실 설정값 없음),
    NOT_IDENTIFIABLE(방 단위, 명세 H06), PLANT_LEVEL(식물 단위), TANK_SHARED(탱크 공유), NO_LAB_RANGE, NO_STEP,
    OVER_MAX_FACTORS(상한 초과: C 바람직도 차이가 작은 쪽), NOT_TESTED_CAP(C 작기 상한 초과), NOT_TESTED(C 필터 탈락),
    SETPOINT_CONFLICT(같은 설정값 키의 앞 요인이 이미 들어감, setpoint_conflict일 때).

    아래 키워드는 새 경로(PAIRED_COMBO, docs/decisions/stage_d_paired_combo.md 5장)용이고 기본값은 옛 경로 동작 그대로다.
    - max_factors: None이면 요인 수 상한을 두지 않는다.
    - allow_room: 두 트레이가 다른 방이면 True. 방 단위 요인을 NOT_IDENTIFIABLE로 빼지 않는다.
    - undetermined_ok: C 판정이 UNDETERMINED인 조건도 넣는다. True면 모두, 요인 코드 목록이면 그 요인만
      (연구원 토의 입력 include_factors). 판정 보류(C_HELD)와 NEGATIVE는 넣지 않는다.
    - setpoint_conflict: 같은 setpoint_key에 대응하는 요인이 둘 이상이면 C 설계 순서로 뒤의 것을 SETPOINT_CONFLICT로 뺀다
      (상한 적용 전). False면 지금처럼 탐색 공간 생성이 ValueError로 멈춘다.
    """
    if max_factors is not None and max_factors < 1:
        raise ValueError("max_factors는 1 이상이어야 한다")
    und_codes = None if isinstance(undetermined_ok, bool) else set(undetermined_ok)

    def _und_ok(cond) -> bool:
        return bool(undetermined_ok) if und_codes is None else cond.factor_code in und_codes

    fmap = {f.factor_code: f for f in c_design.round1_input.factor_map}
    results = {r.condition_id: r for r in c_report.results}
    rooms = room_keys(form)
    passed, excluded = [], []

    def _ex(cond_id, factor, code, reason):
        excluded.append({"factor_code": factor, "condition_id": cond_id, "code": code, "reason": reason})

    for cond in c_design.conditions:
        res = results.get(cond.condition_id)
        fv = fmap.get(cond.factor_code)
        key = cond.setpoint_key
        if res is None:
            _ex(cond.condition_id, cond.factor_code, "NO_RESULT", "승인된 C 보고서에 판정이 없다")
        elif res.hold_reason:
            _ex(cond.condition_id, cond.factor_code, "C_HELD", f"C 판정 보류: {res.hold_reason}")
        elif res.judgment != "POSITIVE" and not (res.judgment == "UNDETERMINED" and _und_ok(cond)):
            _ex(cond.condition_id, cond.factor_code, f"C_{res.judgment}", f"C Python 판정 {res.judgment}")
        elif fv is None:
            _ex(cond.condition_id, cond.factor_code, "NO_FACTOR_MAP", "연구실 설정값에 대응하지 않음(factor_map 없음)")
        elif not allow_room and (fv.granularity == "room" or key in rooms):
            _ex(cond.condition_id, cond.factor_code, "NOT_IDENTIFIABLE",
                "방 단위 요인: 방 1개라 작기 효과와 교락한다(명세 H06)")
        elif fv.granularity == "plant":
            _ex(cond.condition_id, cond.factor_code, "PLANT_LEVEL", "식물 단위 요인은 선반 단위 처리로 시험하지 않는다")
        elif key in TANK_KEYS and not tank_per_shelf:
            _ex(cond.condition_id, cond.factor_code, "TANK_SHARED", "양액 탱크를 선반이 함께 써서 처리를 나눌 수 없다")
        elif lab_range(form, key) is None:
            _ex(cond.condition_id, cond.factor_code, "NO_LAB_RANGE", f"목적 양식에 {key}의 연구실 조절 범위가 없다")
        elif key not in steps:
            _ex(cond.condition_id, cond.factor_code, "NO_STEP", f"factor_steps에 {key}의 설정 간격이 없다")
        else:
            dc, dt = res.desirability_control, res.desirability_treatment
            gain = (dt - dc) if (dc is not None and dt is not None) else -math.inf
            passed.append((gain, cond))
    if setpoint_conflict:
        first_of: dict[str, str] = {}
        kept = []
        for gain, cond in passed:
            if cond.setpoint_key in first_of:
                _ex(cond.condition_id, cond.factor_code, "SETPOINT_CONFLICT",
                    f"설정값 {cond.setpoint_key}에 대응하는 앞 요인({first_of[cond.setpoint_key]})이 이미 들어감")
                continue
            first_of[cond.setpoint_key] = f"{cond.factor_code}, {cond.condition_id}"
            kept.append((gain, cond))
        passed = kept
    # 상한을 넘으면 C 바람직도 차이(처리 − 대조군)가 큰 순서로 고른다. 같으면 조건 ID 순
    ranked = sorted(passed, key=lambda x: (-x[0], x[1].condition_id))
    cap = len(ranked) if max_factors is None else max_factors
    keep = {c.condition_id for _, c in ranked[:cap]}
    for gain, cond in ranked[cap:]:
        _ex(cond.condition_id, cond.factor_code, "OVER_MAX_FACTORS",
            f"요인 상한 {max_factors}(예시) 초과: C 바람직도 차이 {gain:.4g}")
    selected = [c for _, c in passed if c.condition_id in keep]
    # C에서 시험하지 않은 요인(필터 탈락·작기 상한 초과)도 사유와 함께 남긴다
    seen = set()
    for item in c_design.not_tested:
        factor = item.get("factor")
        if not factor:
            continue
        fv = fmap.get(factor)
        reason = str(item.get("reason", ""))
        if not allow_room and fv is not None and (fv.granularity == "room" or fv.setpoint_key in rooms):
            code = "NOT_IDENTIFIABLE"
        elif "작기 상한 초과" in reason:
            code = "NOT_TESTED_CAP"
        else:
            code = "NOT_TESTED"
        if (factor, code) in seen:
            continue
        seen.add((factor, code))
        _ex(None, factor, code, f"C에서 시험하지 않음: {reason}")
    return selected, excluded


# ---------------------------------------------------------------- 4.2 탐색 공간

def build_search_space(conds: list[SelectedCondition], form: PurposeForm, steps: dict[str, float], margin: float,
                       base_setpoints: dict[str, float], *, round_no: int = 2,
                       excluded: Iterable[dict] = ()) -> SearchSpace:
    """탐색 공간 v1(설계 4.2절). base_setpoints는 0차수 설정값 전체이고 대조군(z = 0)이다.
    근거 범위 ev = C 조건의 문헌 수준(확실성 높음·중간, 연구실 단위) ∪ {대조군 값, 처리 값}."""
    if margin < 0:
        raise ValueError("근거 범위 여유는 0 이상이어야 한다")
    base = Setpoints.model_validate(base_setpoints).model_dump()
    dims, trace = [], []
    for cond in conds:
        key = cond.setpoint_key
        lab = lab_range(form, key)
        if lab is None:
            raise ValueError(f"{key}: 목적 양식에 연구실 조절 범위가 없다")
        if key not in steps:
            raise ValueError(f"{key}: 설정 간격이 없다")
        control = float(base[key])
        if not math.isclose(control, cond.control_value, rel_tol=1e-9, abs_tol=1e-12):
            raise ValueError(f"{key}: C 조건의 대조군 값 {cond.control_value}가 0차수 설정값 {control}와 다르다")
        w = lab.hi - lab.lo
        ev = [float(x) for x in cond.source_levels] + [control, float(cond.treatment_value)]
        ev_lo, ev_hi = min(ev), max(ev)
        lo, hi = max(lab.lo, ev_lo - margin * w), min(lab.hi, ev_hi + margin * w)
        step = float(steps[key])
        tested = sorted({control, snap(cond.treatment_value, step, control)})
        dims.append(SearchDimension(
            factor_code=cond.factor_code, setpoint_key=key, unit=lab.unit, lab_lo=lab.lo, lab_hi=lab.hi,
            evidence_lo=ev_lo, evidence_hi=ev_hi, lo=_clean(lo), hi=_clean(hi), step=step, control_value=control,
            tested_levels=tested, source_condition_ids=[cond.condition_id], added_in_round=round_no))
        trace.append(f"{key}({cond.factor_code}, {cond.condition_id}): 연구실 {lab.lo}~{lab.hi} {lab.unit}, "
                     f"근거 [{ev_lo:.4g}, {ev_hi:.4g}] ± {margin}×{w:.4g}(예시) → 허용 [{lo:.4g}, {hi:.4g}], "
                     f"간격 {step}(입력), 대조군 {control}")
    keys = {d.setpoint_key for d in dims}
    if {"far_red_ratio", "ppfd_umol_m2_s"} <= keys:
        trace.append("경고: 원적색은 PPFD에 대한 비율이라 PPFD가 함께 움직이면 원적색 절대 광량도 움직인다. "
                     "모형은 비율을 그대로 쓰고 이 결합은 상호작용 항이 흡수한다고 본다(설계 4.2절)")
    trace.append("탐색하지 않는 설정값(방 단위 포함)은 모두 0차수 값으로 고정한다. 농장 범위는 쓰지 않는다(명세 C5 미적용)")
    return SearchSpace(version=1, dimensions=dims, fixed_setpoints={k: v for k, v in base.items() if k not in keys},
                       excluded=list(excluded), trace=trace)


def to_z(point: dict[str, float], space: SearchSpace) -> np.ndarray:
    """정규화 좌표 z_j = (x_j − 대조군 값) / 연구실 폭. point에 탐색 차원 키가 모두 있어야 한다."""
    missing = [d.setpoint_key for d in space.dimensions if d.setpoint_key not in point]
    if missing:
        raise ValueError(f"정규화할 설정값이 없다: {missing}")
    return np.array([(float(point[d.setpoint_key]) - d.control_value) / d.width for d in space.dimensions], dtype=float)


def from_z(z, space: SearchSpace) -> dict[str, float]:
    """정규화 좌표 → 탐색 차원 설정값(간격으로 반올림하지 않는다)."""
    z = np.asarray(z, dtype=float).reshape(-1)
    if z.shape[0] != len(space.dimensions):
        raise ValueError("정규화 좌표의 차원 수가 탐색 차원 수와 다르다")
    return {d.setpoint_key: _clean(d.control_value + float(zj) * d.width) for d, zj in zip(space.dimensions, z)}


def full_setpoints(point: dict[str, float], base_setpoints: dict[str, float]) -> dict[str, float]:
    """0차수 설정값 전체에 point를 덮은 설정값."""
    return {**{k: float(v) for k, v in base_setpoints.items()}, **{k: float(v) for k, v in point.items()}}


# ---------------------------------------------------------------- 3.1·4.3 처리 등록부

def setting_key(setpoints: dict[str, float], duration_days: int, protocol_hash: str) -> str:
    """처리 동일성 키(설계 3.1절): 설정값 전체(간격 반올림은 호출하는 쪽, `register`가 한다), 재배 일수, 측정 절차서 해시."""
    if set(setpoints) != set(VARIABLES):
        raise ValueError(f"설정값 전체가 필요하다: 빠짐 {sorted(set(VARIABLES) - set(setpoints))}, "
                         f"모름 {sorted(set(setpoints) - set(VARIABLES))}")
    return content_hash({"setpoints": {k: _clean(v) for k, v in setpoints.items()},
                         "duration_days": int(duration_days), "protocol_hash": str(protocol_hash)})


def round_setpoints(setpoints: dict[str, float], steps: dict[str, float], origin: dict[str, float]) -> dict[str, float]:
    """설정 간격이 있는 키는 origin(대조군) 기준 간격 격자로, 나머지는 부동소수 잡음만 지운다."""
    return {k: (snap(v, steps[k], origin[k]) if k in steps else _clean(v)) for k, v in setpoints.items()}


def register(registry: list[TreatmentRecord], setpoints: dict[str, float], *, round_no: int, source: str,
             c_condition_id: str | None = None, modified_by: Iterable[str] = (), steps: dict[str, float],
             duration_days: int, protocol_hash: str, d_keys: Iterable[str] = ()
             ) -> tuple[TreatmentRecord, list[TreatmentRecord]]:
    """처리 등록(설계 3.1·4.3절). (등록된 처리, 새 등록부)를 돌려주고 입력 등록부는 바꾸지 않는다.

    - 설정값 전체를 대조군(`TRT001`, 등록부가 비었으면 이번 설정값) 기준 간격 격자로 반올림한 뒤 동일성 키를 만든다.
      같은 키가 이미 있으면 그 처리를 그대로 돌려준다(같은 설정 = 같은 처리 ID). 이때 이번 호출의 source·modified_by는
      등록부에 쓰지 않는다. 등록부의 source·modified_by는 **처음 등록할 때의 출처**이고, 이미 승인된 산출물의 등록부
      해시를 바꾸지 않기 위해 고치지 않는다. 차수마다의 출처(연구원 직접 수정·채택한 에이전트2 수정안)는 그 차수 처리
      칸(`RoundArm.source`·`modified_by`)에 남긴다(검토 safety-F06).
    - 첫 등록은 대조군(source="CONTROL")이어야 하고 `TRT001`을 받는다. 그 뒤 대조군 등록은 TRT001과 같아야 한다.
    - C 조건이 반올림 뒤 대조군과 같아지면 ValueError(대조군으로 잘못 세지 않는다).
    - d_keys: D 탐색 요인 설정값 키(`d_values`에 담는다).
    """
    if set(setpoints) != set(VARIABLES):
        raise ValueError("등록할 설정값은 연구실 설정값 전체여야 한다")
    if not registry and source != "CONTROL":
        raise ValueError("처리 등록부의 첫 처리는 대조군(TRT001)이어야 한다")
    origin = registry[0].setpoints if registry else setpoints
    rounded = round_setpoints(setpoints, steps, origin)
    Setpoints.model_validate(rounded)
    key = setting_key(rounded, duration_days, protocol_hash)
    for rec in registry:
        if rec.setting_key == key:
            if source == "C_CONDITION" and rec.source == "CONTROL":
                raise ValueError(f"C 조건 {c_condition_id}이 간격 반올림 뒤 대조군과 같다")
            return rec, list(registry)
    if registry and source == "CONTROL":
        raise ValueError("대조군 설정이 TRT001과 다르다")
    used = [int(r.treatment_id[3:]) for r in registry]
    n = (max(used) + 1) if used else 1
    d_keys = list(d_keys)
    rec = TreatmentRecord(
        treatment_id=f"TRT{n:03d}", setting_key=key, setpoints=rounded,
        d_values={k: rounded[k] for k in d_keys}, first_round=round_no, source=source,
        c_condition_id=c_condition_id, modified_by=list(modified_by))
    return rec, list(registry) + [rec]


def in_space_ids(records: Iterable[TreatmentRecord], space: SearchSpace | None) -> set[str]:
    """탐색 공간 안 처리 ID: 탐색하지 않는 설정값(`space.fixed_setpoints`)이 모두 0차수 값과 같은 처리(대조군 포함).
    POSITIVE가 아닌 요인을 바꾼 C 조건처럼 탐색 공간 밖 처리는 현 최적·확인·확정 대상이 아니다(검토 stop-F3).
    탐색 공간이 없으면(요인 0개) 빈 집합이다."""
    if space is None:
        return set()
    out = set()
    for r in records:
        off = [k for k, v in space.fixed_setpoints.items()
               if k in r.setpoints and abs(float(r.setpoints[k]) - float(v)) > 1e-9 * max(1.0, abs(float(v)))]
        missing = [k for k in space.fixed_setpoints if k not in r.setpoints]
        if not off and not missing:
            out.add(r.treatment_id)
    return out


def levels_for_trust(records: Iterable[TreatmentRecord], include_ids: Iterable[str], space: SearchSpace
                     ) -> dict[str, list[float]]:
    """신뢰 영역의 시험 수준 L_j(설계 6.1절): include_ids(측정했고 HELD·FAILS가 아닌 처리, 호출하는 쪽이 정한다)의
    탐색 차원 설정값."""
    ids = set(include_ids)
    out: dict[str, set] = {d.setpoint_key: set() for d in space.dimensions}
    for r in records:
        if r.treatment_id in ids:
            for k in out:
                out[k].add(float(r.setpoints[k]))
    return {k: sorted(v) for k, v in out.items()}


# ---------------------------------------------------------------- 6.1 신뢰 영역

def update_radius(radius: float, comparison: str | None, surprise: bool, spec: TrustRegionSpec
                  ) -> tuple[float, str]:
    """반경 갱신(설계 6.1절, 예시 배수). 직전 후보가 BETTER면 ×expand(상한 max), WORSE이거나 원장 SURPRISE면
    ×shrink(하한 min), 그 밖은 그대로. BETTER와 SURPRISE가 함께면 줄인다(모형이 틀렸다는 신호를 앞세운다)."""
    if surprise or comparison == "WORSE":
        new = max(spec.min, spec.shrink * radius)
        why = "원장 SURPRISE" if surprise else "직전 후보 WORSE"
        return new, f"{why}: ρ {radius:.4g} → {new:.4g}(×{spec.shrink}, 하한 {spec.min}, 예시)"
    if comparison == "BETTER":
        new = min(spec.max, spec.expand * radius)
        return new, f"직전 후보 BETTER: ρ {radius:.4g} → {new:.4g}(×{spec.expand}, 상한 {spec.max}, 예시)"
    return radius, f"비교 {comparison}: ρ {radius:.4g} 유지"


def trust_box(space: SearchSpace, tested: dict[str, list[float]], radius: float, mode: str = "NORMAL", *,
              spec: TrustRegionSpec | None = None, history: Iterable[str] = ()) -> TrustBox:
    """신뢰 영역 T_j = [min L_j − ρ_eff·w_j, max L_j + ρ_eff·w_j] ∩ [lo_j, hi_j] (설계 6.1절).

    `radius`는 차수 사이에 이어지는 반경 ρ이고 TrustBox.radius에 그대로 남긴다. 보수 모드(CONSERVATIVE)에서는
    이번 선택에 한해 ρ_eff = ρ × conservative_factor(예시 0.5)로 경계를 만들고 history에 적는다.
    시험 수준이 없는 차원은 대조군 수준을 쓰고 history에 적는다."""
    spec = spec or TrustRegionSpec()
    if mode not in ("NORMAL", "CONSERVATIVE"):
        raise ValueError(f"알 수 없는 신뢰 영역 모드: {mode}")
    if not radius > 0:
        raise ValueError("신뢰 영역 반경은 0보다 커야 한다")
    eff = radius * spec.conservative_factor if mode == "CONSERVATIVE" else radius
    hist = list(history)
    if mode == "CONSERVATIVE":
        hist.append(f"보수 모드: 이번 선택 반경 ρ {radius:.4g} × {spec.conservative_factor}(예시) = {eff:.4g}")
    bounds = {}
    for d in space.dimensions:
        levels = [float(x) for x in tested.get(d.setpoint_key, [])]
        if not levels:
            levels = [d.control_value]
            hist.append(f"{d.setpoint_key}: 쓸 수 있는 시험 수준이 없어 대조군 수준 {d.control_value}을 쓴다")
        b_lo = max(d.lo, min(levels) - eff * d.width)
        b_hi = min(d.hi, max(levels) + eff * d.width)
        if b_lo > b_hi:
            raise ValueError(f"{d.setpoint_key}: 신뢰 영역이 허용 범위와 겹치지 않는다(시험 수준 {levels})")
        bounds[d.setpoint_key] = (_clean(b_lo), _clean(b_hi))
    hist.append(f"신뢰 영역(ρ_eff {eff:.4g}): " + ", ".join(f"{k} [{lo:.4g}, {hi:.4g}]" for k, (lo, hi) in bounds.items()))
    return TrustBox(radius=radius, bounds=bounds, mode=mode, history=hist)


# ---------------------------------------------------------------- 6.2 격자

def _axis(d: SearchDimension, lo: float, hi: float) -> list[float]:
    tol = 1e-9 * d.width
    k_lo = math.ceil((lo - tol - d.control_value) / d.step - _STEP_TOL)
    k_hi = math.floor((hi + tol - d.control_value) / d.step + _STEP_TOL)
    vals = [_clean(d.control_value + k * d.step) for k in range(k_lo, k_hi + 1)]
    return [v for v in vals if lo - tol <= v <= hi + tol]


def grid(space: SearchSpace, box: TrustBox, max_points: int, *, info: dict | None = None) -> list[dict[str, float]]:
    """신뢰 영역 안의 설정 간격 전 격자(설계 6.2절). 점 수가 max_points(예시 20,000)를 넘으면 모든 차원에서
    간격의 같은 정수배 m으로 성기게 한다(각 축의 격자점을 m개마다 하나씩). 무작위 풀은 쓰지 않는다.
    탐색 차원이 없으면 빈 목록이다. info를 넘기면 {fine_points, multiplier, points, axes}를 채운다."""
    if max_points < 1:
        raise ValueError("격자 상한은 1 이상이어야 한다")
    if not space.dimensions:
        if info is not None:
            info.update(fine_points=0, multiplier=1, points=0, axes={})
        return []
    axes = []
    for d in space.dimensions:
        if d.setpoint_key not in box.bounds:
            raise ValueError(f"신뢰 영역에 {d.setpoint_key}가 없다")
        lo, hi = box.bounds[d.setpoint_key]
        axes.append(_axis(d, max(lo, d.lo), min(hi, d.hi)))
    fine = math.prod(len(a) for a in axes)
    m = 1
    while math.prod(len(a[::m]) for a in axes) > max_points:
        m += 1
    axes = [a[::m] for a in axes]
    keys = [d.setpoint_key for d in space.dimensions]
    pts = [dict(zip(keys, combo)) for combo in itertools.product(*axes)]
    if info is not None:
        info.update(fine_points=fine, multiplier=m, points=len(pts), axes={k: len(a) for k, a in zip(keys, axes)})
    return pts


# ---------------------------------------------------------------- 6.2 하드 필터

def setpoint_problems(full: dict[str, float], form: PurposeForm) -> list[str]:
    """전체 설정값을 `Setpoints` 기본 범위와 목적 양식의 연구실 범위로 검사한다(B 단계 `check_ranges`와 같은 규칙:
    기온 범위는 주간·야간 모두, 야간 ≤ 주간)."""
    try:
        sp = Setpoints.model_validate(full)
    except ValidationError as e:
        return [f"Setpoints 검증 실패: {err['loc']} {err['msg']}" for err in e.errors()]
    vals = sp.model_dump()
    problems = []
    for r in form.lab_control_ranges:
        key = RANGE_KEYS.get(r.variable, r.variable)
        if key not in vals:
            continue
        for name in ((key, "air_temp_night_c") if r.variable == "air_temp" else (key,)):
            if not r.lo <= vals[name] <= r.hi:
                problems.append(f"{name}={vals[name]}가 연구실 조절 범위 {r.lo}~{r.hi} {r.unit} 밖")
    if sp.air_temp_night_c > sp.air_temp_day_c:
        problems.append("야간 기온이 주간 기온보다 높다")
    return problems


def extrapolation(point: dict[str, float], space: SearchSpace, measured: list[dict], base_setpoints: dict[str, float]
                  ) -> float:
    """e(x): 측정 설정까지의 최소 정규화 유클리드 거리(설계 6.2절). 측정 설정이 없으면 대조군(z = 0)까지의 거리."""
    z = to_z(full_setpoints(point, base_setpoints), space)
    if measured:
        zm = np.array([to_z(full_setpoints(m, base_setpoints), space) for m in measured], dtype=float)
    else:
        zm = np.zeros((1, len(space.dimensions)))
    if zm.shape[1] == 0:
        return 0.0
    # 범위를 벗어난 큰 유한값도 제곱 오버플로 없이 필터 결과를 남긴다.
    return float(np.min(np.hypot.reduce(zm - z, axis=1)))


def changed_factors(point: dict[str, float], reference: dict[str, float], space: SearchSpace) -> int:
    """reference(예: 현 최적) 대비 값이 바뀐 탐색 차원 수(설계 6.4절 동률 처리)."""
    n = 0
    for d in space.dimensions:
        a, b = point.get(d.setpoint_key, d.control_value), reference.get(d.setpoint_key, d.control_value)
        if abs(float(a) - float(b)) > 0.5 * d.step:
            n += 1
    return n


def near_boundary(point: dict[str, float], space: SearchSpace, frac: float = 0.05) -> list[str]:
    """허용 범위 경계 frac(예시 5%) 안에 있는 탐색 차원(CR-BOUNDARY 플래그 재료, 설계 6.5절)."""
    out = []
    for d in space.dimensions:
        v = float(point.get(d.setpoint_key, d.control_value))
        span = d.hi - d.lo
        if span > 0 and (v - d.lo <= frac * span or d.hi - v <= frac * span):
            out.append(d.setpoint_key)
    return out


def point_blocks(point: dict[str, float], space: SearchSpace, box: TrustBox | None, measured: list[dict],
                 d_input: StageDInput, base_setpoints: dict[str, float], form: PurposeForm, *,
                 tank_per_shelf: bool, skip: Iterable[str] = (), details: list[str] | None = None) -> list[str]:
    """하드 필터(설계 6.2절). 걸린 필터 이름을 FILTERS 순서로 돌려준다(빈 목록이면 통과).

    point: 탐색 차원 설정값(다른 키도 받는다. 0차수 설정값에 덮어 전체 설정값을 만든다).
    measured: 측정한 설정들의 설정값(dict). EXTRAP·DUPLICATE의 기준이다.
    - RANGE: 탐색 차원 값이 허용 범위 밖, 또는 탐색 공간 밖 설정값을 0차수와 다르게 바꿈
    - TRUST: 신뢰 영역 밖(box가 None이면 검사하지 않는다)
    - EXTRAP: e(x) > extrapolation_max(예시 0.5)
    - SAFETY: 부작용 규칙(`d_input.safety_rules`) 가운데 하나라도 성립
    - DUPLICATE: e(x) < min_new_distance(예시 0.05)
    - GRANULARITY: 방 단위 키 변경, 선반마다 탱크가 없을 때 탱크 키 변경, 간격 격자 밖 값
    - SETPOINTS: 전체 설정값이 `Setpoints` 기본 범위·연구실 범위를 벗어남(야간 ≤ 주간 기온 포함)
    skip: 검사에서 뺄 필터(예: 측정한 현 최적을 다시 검사할 때 DUPLICATE). details를 넘기면 사유 문장을 덧붙인다.
    """
    bad = set(skip) - set(FILTERS)
    if bad:
        raise ValueError(f"알 수 없는 필터: {sorted(bad)}")
    if set(base_setpoints) != set(VARIABLES):
        raise ValueError("0차수 설정값 전체가 필요하다")
    hits: set[str] = set()
    notes: list[str] = []

    def _hit(code: str, why: str) -> None:
        hits.add(code)
        notes.append(f"{code}: {why}")

    dims = {d.setpoint_key: d for d in space.dimensions}
    rooms = room_keys(form)
    base = {k: float(v) for k, v in base_setpoints.items()}
    clean_point: dict[str, float] = {}
    for k, v in point.items():
        try:
            fv = float(v)
        except (TypeError, ValueError):
            _hit("SETPOINTS", f"{k}의 값이 수가 아니다")
            continue
        if not math.isfinite(fv):
            _hit("RANGE", f"{k}의 값이 유한하지 않다")
            continue
        if k not in VARIABLES:
            _hit("SETPOINTS", f"연구실 설정값이 아닌 키 {k}")
            continue
        clean_point[k] = fv
        changed = abs(fv - base[k]) > 1e-9 * max(1.0, abs(base[k]))
        if k in rooms and changed:
            _hit("GRANULARITY", f"방 단위 키 {k}는 선반 단위 처리로 바꿀 수 없다")
        if k in TANK_KEYS and not tank_per_shelf and changed:
            _hit("GRANULARITY", f"선반이 양액 탱크를 함께 써서 {k}를 선반마다 바꿀 수 없다")
        d = dims.get(k)
        if d is None:
            if changed:
                _hit("RANGE", f"{k}는 탐색 공간 밖 설정값이라 0차수 값 {base[k]}로 고정이다")
            continue
        tol = 1e-9 * d.width
        if fv < d.lo - tol or fv > d.hi + tol:
            _hit("RANGE", f"{k}={fv}가 허용 범위 [{d.lo}, {d.hi}] 밖")
        if not on_step(fv, d.step, d.control_value):
            _hit("GRANULARITY", f"{k}={fv}가 간격 {d.step} 격자(원점 {d.control_value}) 밖")
        if box is not None:
            if k not in box.bounds:
                raise ValueError(f"신뢰 영역에 {k}가 없다")
            b_lo, b_hi = box.bounds[k]
            if fv < b_lo - tol or fv > b_hi + tol:
                _hit("TRUST", f"{k}={fv}가 신뢰 영역 [{b_lo}, {b_hi}] 밖")
    full = full_setpoints(clean_point, base)
    if dims and all(k in full for k in dims):
        e = extrapolation(clean_point, space, measured, base)
        if e > d_input.extrapolation_max + _DIST_EPS:
            _hit("EXTRAP", f"측정 설정까지 정규화 거리 {e:.4g} > {d_input.extrapolation_max}(예시)")
        if e < d_input.min_new_distance - _DIST_EPS:
            _hit("DUPLICATE", f"측정 설정까지 정규화 거리 {e:.4g} < {d_input.min_new_distance}(예시)")
    if set(full) >= set(VARIABLES):
        for rule in d_input.safety_rules:
            if rule.blocks(full):
                _hit("SAFETY", f"부작용 규칙 {rule.rule_id}")
    for p in setpoint_problems(full, form):
        _hit("SETPOINTS", p)
    out = [c for c in FILTERS if c in hits and c not in set(skip)]
    if details is not None:
        details.extend(n for n in notes if n.split(":", 1)[0] in out)
    return out
