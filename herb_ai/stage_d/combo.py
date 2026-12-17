"""D 단계 새 경로(PAIRED_COMBO): 작기 단위 조합 토의 반복의 Python 계산(결정론, 파일 입출력 없음).

명세 docs/decisions/stage_d_paired_combo.md. C 설계 layout이 PAIRED_SCREEN일 때 파이프라인이 이 모듈을 부른다.
옛 CROSSOVER 경로(측정 모형 M1, 유든·교차 배치, 교차 쌍 소급 판정)는 이 모듈을 쓰지 않는다.

- 판정 모형 M_P(4장): log y_식물 = μ_기준 + θ_집단 + e, Var(e) = ψ²(공통), θ_기준 = 0. 집단은 합친 기준 자료 하나와 처리
  ID마다 하나다(같은 처리는 작기·트레이가 달라도 한 집단). 트레이 충분 통계(평균, 단위 안 분산, 식물 수)로 계수는
  식물 수 가중 최소제곱(`stats.fit_ols`), ψ̂² = (트레이 사이 가중 제곱합 + Σ(n_i − 1)·단위 안 분산_i)/(N − 집단 수),
  자유도 N − 집단 수, 구간은 정확한 t(`stats.t_interval`)다.
- 확정 판정은 작기별 판정(그 작기의 그 처리 트레이 + 합친 기준 자료, `judge_run`)으로 한다. 모든 작기를 합친 누적
  판정(`judge_groups`)은 정보용이다(선택 효과).
- 예측 모형 M_A(5장): log y = μ_기준 + Σ β_f x_f [+ 연구원이 승인한 상호작용 γ_fg x_f x_g] + e. 요인은 켜짐/꺼짐이다
  ([결정 P4] 연구원 확정(2026-12-14), `ComboSettings.level_mode`).
- 작기·선반(공간) 차이는 보정하지 않고 경고도 내지 않는다(사용자 가정 B6). 작기 더미·선반 더미, ω²·작기 간 분산,
  선반 효과 사전, 가반복 경고, 교차 쌍 소급 판정은 부르지 않는다.
- [결정 P1~P4] 값은 `StageDInput.combo`(`ComboSettings`) 한 곳에서만 읽는다. 문턱(합격 구간 수준, 비교 확률,
  p_meet 문턱, grid_max_points, 시료 수 기준)은 모두 `StageDInput`의 예시값이다.
- 요인 수는 변수다. 이 모듈은 특정 요인 개수를 가정하지 않는다.
결과 이름은 목적 양식의 목표 성분 ID와 FRESH_WEIGHT·INTENSITY·AROMA_DISTANCE·DESIRABILITY만 쓴다(작물명·성분명 없음).
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다. 에이전트 문자열은 실행하지 않는다.
"""
from __future__ import annotations

import hashlib
import itertools
import math
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Callable, Iterable, Mapping

import numpy as np

from herb_ai.core.hashing import content_hash
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.review import META_OPTIONS
from herb_ai.domain.round1 import Round1Design, Round1Report
from herb_ai.domain.round_d import (
    AROMA_DISTANCE, DESIRABILITY, FRESH_WEIGHT, INTENSITY, AcceptanceEntry, ArmRoundResult, ComboCandidate,
    ComboFactor, ComboSettings, ComboStopEvaluation, ControlBaseline, IncludeFactor, Interval, ReferenceComposition,
    ReferenceEntry, RoundComparison, RoundEffect, SearchSpace, StageDInput, StopRuleSpec, TrayAssignment,
    TreatmentRecord,
)
from herb_ai.stage_c.analysis import desirability
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d import space as sp
from herb_ai.stage_d.analysis import TIE_TOL, _log_dist, _outcomes, _targets, comparison_from_draws, distance_interval
from herb_ai.stage_d.stats import (
    INTERCEPT, OlsFit, cholesky_jitter, contrast, draw_mvt, fit_ols, t_interval, unit_summaries,
)
from herb_ai.stage_d.stop_rule import GRADE, SURPRISE_ON_FINALIST, measured_meets
from herb_ai.stage_d.surrogate import UndefinedAromaScore, desirability_array, metrics_from

REFERENCE = "REF"            # M_P·M_A에서 합친 기준 자료 집단 이름(θ_기준 = 0)
CONTROL_ID = "TRT001"        # 처리 등록부의 대조군 ID(설계 3.1절)
SCORE_CHUNK = 256            # 채점할 때 한 번에 계산하는 후보 수(메모리 관리용 계산 설정이며 판단 기준이 아니다)
# 산출물(보고서 method_trace·적합 trace)에 들어가는 문구. 작기·선반 차이를 다루지 않는다는 문구도 넣지 않는다(사용자 가정 B6)
METHOD_NOTE = "새 경로 식물 단위 모형 M_P: 합친 기준 자료 대비"
# [결정 P2] 연구원 확정(2026-12-14): 다시 기른 결과가 이상하면(깨끗한 MEETS가 아니면) 재실험 여부를 연구원이 매번 정한다
REGROW_RESULT_ODD = "REGROW_RESULT_ODD"
BUDGET_CANNOT_QUALIFY = "BUDGET_CANNOT_QUALIFY"   # 남은 작기로는 어떤 처리도 확정 자격에 닿지 못함(CONTINUE에 확인 필요)


class ComboError(ValueError):
    """새 경로 계산을 진행할 수 없다(연구원에게 보일 사유를 담는다)."""


# ---------------------------------------------------------------- 트레이 요약

@dataclass(frozen=True)
class Tray:
    """트레이(작기×선반) 충분 통계. `UnitSummary`와 같은 속성을 가지되 0차수(run_no 0)도 받는다.
    y[결과] = 트레이 평균(log), within_var[결과] = 트레이 안 식물 표본 분산(식물 2개 미만이면 None),
    n_obs[결과] = 그 결과의 식물 수."""
    run_no: int
    shelf_id: str
    treatment_id: str
    y: dict
    within_var: dict
    n_obs: dict
    n_fw: int
    n_gcms: int
    n_gcms_planned: int
    lock_id: str | None = None

    def m(self, outcome: str) -> int:
        if outcome in self.n_obs:
            return int(self.n_obs[outcome])
        return self.n_fw if outcome == FRESH_WEIGHT else self.n_gcms


def summarize_trays(plant_rows: list[dict], outcomes: list[str], lod_sub_rel: float, *,
                    planned: dict[tuple[int, str], int], lock_ids: Mapping[int, str] | None = None) -> list[Tray]:
    """식물 행 → 트레이 요약. 행 형식과 규칙은 `stats.unit_summaries`와 같고 run_no 0(0차수 트레이)도 받는다.
    lock_ids: {작기 번호: 잠금 ID}(합친 기준 자료 구성에 남긴다)."""
    shifted = [{**r, "run_no": int(r["run_no"]) + 1, "round_no": 1} for r in plant_rows]
    plan = {(int(k[0]) + 1, str(k[1])): int(v) for k, v in planned.items()}
    locks = dict(lock_ids or {})
    out = []
    for u in unit_summaries(shifted, outcomes, lod_sub_rel, planned=plan):
        run = u.run_no - 1
        out.append(Tray(run_no=run, shelf_id=u.shelf_id, treatment_id=u.treatment_id, y=dict(u.y),
                        within_var=dict(u.within_var), n_obs={o: u.m(o) for o in u.y}, n_fw=u.n_fw,
                        n_gcms=u.n_gcms, n_gcms_planned=u.n_gcms_planned, lock_id=locks.get(run)))
    return sorted(out, key=lambda t: (t.run_no, t.shelf_id))


def reference_composition(trays: Iterable, lock_ids: Mapping[int, str] | None = None) -> ReferenceComposition:
    """합친 기준 자료 구성(작기, 선반, 식물 수, 잠금 ID)과 해시(명세 3장). trays: 기준 자료 트레이(`Tray`·`UnitSummary`).
    식물 수는 생체중을 잰 식물 수다. 같은 구성이면 같은 해시다(순서 무관)."""
    locks = dict(lock_ids or {})
    entries = sorted((ReferenceEntry(run_no=int(t.run_no), shelf_id=str(t.shelf_id), n_plants=int(t.n_fw),
                                     lock_id=getattr(t, "lock_id", None) or locks.get(int(t.run_no)))
                      for t in trays), key=lambda e: (e.run_no, e.shelf_id))
    h = content_hash([e.model_dump(mode="json") for e in entries])
    return ReferenceComposition(entries=entries, hash=h)


def _group_fn(group_of) -> Callable:
    """group_of: None(대조군 TRT001 → 기준, 그 밖은 처리 ID), dict(처리 ID → 집단, 없으면 제외), 또는 함수(단위 → 집단|None)."""
    if group_of is None:
        return lambda u: REFERENCE if u.treatment_id == CONTROL_ID else u.treatment_id
    if callable(group_of):
        return group_of
    if isinstance(group_of, Mapping):
        return lambda u: group_of.get(u.treatment_id)
    raise TypeError("group_of는 None, dict, 함수 가운데 하나다")


def _seeded(d_input: StageDInput, *parts) -> np.random.Generator:
    """고정 시드 난수(d_input.seed와 부분 키). 문자열 부분 키는 SHA-256 앞 8바이트 정수로 바꾼다."""
    keys = [int(d_input.seed)]
    for p in parts:
        if isinstance(p, str):
            keys.append(int(hashlib.sha256(p.encode("utf-8")).hexdigest()[:16], 16))
        else:
            keys.append(int(p))
    return np.random.default_rng(keys)


# ---------------------------------------------------------------- 4장 판정 모형 M_P

@dataclass(frozen=True)
class OutcomePlantFit:
    """결과 하나의 M_P 적합. mu = μ_기준(log), theta[집단] = θ(기준은 0), cov = 계수 공분산 ψ̂²·(XᵀWX)⁻¹(열 순서 columns),
    psi2 = ψ̂², df = 전체 식물 수 − 집단 수."""
    outcome: str
    fit: OlsFit
    reference: str
    groups: tuple[str, ...]
    mu: float
    theta: dict[str, float]
    cov: np.ndarray
    psi2: float
    df: int
    n_plants: dict[str, int]
    n_trays: dict[str, int]

    @property
    def columns(self) -> tuple[str, ...]:
        return self.fit.columns

    def vector(self, group: str, *, level: bool) -> dict[str, float]:
        """대비 벡터: level이면 절대 수준 μ + θ_g, 아니면 θ_g(기준 대비 lnRR)."""
        c = {INTERCEPT: 1.0} if level else {}
        if group != self.reference:
            c[f"G:{group}"] = 1.0
        return c

    def estimate(self, c: dict[str, float]) -> tuple[float, float]:
        """대비의 (추정값, 표준오차). 분산 = ψ̂²·cᵀ(XᵀWX)⁻¹c."""
        return contrast(self.fit, c, var_scale=self.psi2)


@dataclass(frozen=True)
class PlantModel:
    reference: str
    outcomes: dict[str, OutcomePlantFit]
    failed: dict[str, str] = field(default_factory=dict)
    trace: tuple[str, ...] = ()

    def has(self, group: str, outcome: str) -> bool:
        of = self.outcomes.get(outcome)
        return of is not None and group in of.groups


def _within_ss(units: list, o: str) -> float:
    """트레이 안 제곱합 Σ(m_i − 1)·within_var_i(식물 1개이거나 within_var가 None인 트레이는 기여 0). M_P·M_A 공통."""
    return sum((u.m(o) - 1) * float(u.within_var[o]) for u in units
               if u.m(o) >= 2 and u.within_var.get(o) is not None)


def fit_plant_model(units: Iterable, group_of=None, outcomes: Iterable[str] | None = None, *,
                    reference: str = REFERENCE) -> PlantModel:
    """판정 모형 M_P(명세 4장)를 트레이 충분 통계로 맞춘다.

    units: `UnitSummary` 또는 `Tray`(합친 기준 자료 트레이와 처리 트레이). group_of: `_group_fn` 참고(집단이 None인
    단위는 쓰지 않는다). 결과마다 식물 수가 다를 수 있다(n_obs). 결과마다 쓸 수 있는 트레이만 쓴다.
    - 계수: 열 [상수항, 기준이 아닌 집단 더미], 가중치 = 그 결과의 식물 수 m_i(식물 행 최소제곱과 같은 계수).
    - ψ̂² = (가중 잔차 제곱합 + Σ(m_i − 1)·within_var_i)/(N − 집단 수). within_var가 None(식물 1개)이면 기여 0.
    기준 집단이 없거나 자유도가 1보다 작으면 그 결과는 failed에 사유를 남긴다."""
    gf = _group_fn(group_of)
    units = list(units)
    if outcomes is None:
        outcomes = list(dict.fromkeys(o for u in units for o in u.y))
    out, failed, trace = {}, {}, [METHOD_NOTE]
    for o in outcomes:
        us = []
        for u in units:
            g = gf(u)
            if g is None or u.y.get(o) is None or u.m(o) < 1:
                continue
            us.append((u, str(g)))
        groups_all = sorted({g for _, g in us})
        if reference not in groups_all:
            failed[o] = "합친 기준 자료 트레이가 없음"
            continue
        others = [g for g in groups_all if g != reference]
        cols = [INTERCEPT] + [f"G:{g}" for g in others]
        rows = [{"y": float(u.y[o]), **({f"G:{g}": 1.0} if g != reference else {})} for u, g in us]
        w = [float(u.m(o)) for u, _ in us]
        fit = fit_ols(rows, cols, weights=w)
        if fit is None:
            failed[o] = "모형을 식별할 수 없음(계수 행렬 순위 부족)"
            continue
        within = _within_ss([u for u, _ in us], o)
        N = int(sum(u.m(o) for u, _ in us))
        df = N - len(cols)
        if df < 1:
            failed[o] = f"자유도가 없음(식물 {N}주, 집단 {len(cols)}개)"
            continue
        psi2 = (fit.rss + within) / df
        groups = (reference, *others)
        theta = {reference: 0.0, **{g: float(fit.coef[f"G:{g}"]) for g in others}}
        n_plants = {g: int(sum(u.m(o) for u, gg in us if gg == g)) for g in groups}
        n_trays = {g: sum(1 for _, gg in us if gg == g) for g in groups}
        out[o] = OutcomePlantFit(outcome=o, fit=fit, reference=reference, groups=groups,
                                 mu=float(fit.coef[INTERCEPT]), theta=theta, cov=psi2 * fit.xtwx_inv, psi2=psi2,
                                 df=df, n_plants=n_plants, n_trays=n_trays)
        trace.append(f"{o}: 식물 {N}주, 집단 {len(groups)}개, ψ̂² {psi2:.6g}(자유도 {df}), 트레이 사이 가중 제곱합 "
                     f"{fit.rss:.6g}, 트레이 안 제곱합 {within:.6g}")
    return PlantModel(reference=reference, outcomes=out, failed=failed, trace=tuple(trace))


def theta_interval(model: PlantModel, group: str, outcome: str, level: float, *, absolute: bool = False
                   ) -> Interval | None:
    """θ_집단(기준 대비 lnRR) 또는 absolute면 μ + θ(log 절대 수준)의 정확한 t 구간. 집단이 없으면 None."""
    if not model.has(group, outcome):
        return None
    of = model.outcomes[outcome]
    if group == model.reference and not absolute:
        return None
    est, se = of.estimate(of.vector(group, level=absolute))
    lo, hi = t_interval(est, se, of.df, level)
    return Interval(mean=est, se=se, df=of.df, lo=lo, hi=hi)


def group_counts(units: Iterable, group: str, group_of=None, *, planned: Mapping[tuple[int, str], int] | None = None,
                 invalid_runs: Iterable[int] = ()) -> dict:
    """집단 하나의 판정 보류 재료: {valid(생체중과 GC-MS가 있는 트레이 수), shelves, n_gcms, n_planned, lock_valid, trays}.
    planned가 없으면 트레이의 계획 시료 수를 쓴다. invalid_runs(잠금 승인이 유효하지 않은 작기)에 트레이가 있으면
    lock_valid = False."""
    gf = _group_fn(group_of)
    invalid = {int(r) for r in invalid_runs}
    mine = [u for u in units if gf(u) == group]
    valid = [u for u in mine if u.y.get(FRESH_WEIGHT) is not None and u.n_gcms > 0]
    if planned:
        n_planned = sum(int(planned.get((int(u.run_no), str(u.shelf_id)), 0)) for u in mine)
    else:
        n_planned = sum(int(u.n_gcms_planned) for u in mine)
    return {"valid": len(valid), "shelves": sorted({u.shelf_id for u in valid}), "n_gcms": sum(u.n_gcms for u in mine),
            "n_planned": int(n_planned), "lock_valid": not any(int(u.run_no) in invalid for u in mine),
            "trays": [(int(u.run_no), str(u.shelf_id)) for u in mine]}


def reference_hold(model: PlantModel, ref_counts: dict, form: PurposeForm, d_input: StageDInput) -> str | None:
    """합친 기준 자료가 판정에 모자라면 "HOLD_REFERENCE: ..."(명세 4장). 기준: 판정 결과(목표 성분, 생체중, 강도)마다
    기준 집단 적합이 있고, 기준 GC-MS 시료가 `min_gcms_samples`(예시) 이상이고, 잠금이 유효해야 한다."""
    out = []
    need = _outcomes(form)
    missing = [o for o in need if not model.has(model.reference, o)]
    if missing:
        why = {o: model.failed.get(o, "기준 자료 없음") for o in missing}
        out.append(f"HOLD_REFERENCE: 기준 자료로 적합하지 못한 결과 {why}")
    if ref_counts.get("n_gcms", 0) < d_input.min_gcms_samples:
        out.append(f"HOLD_REFERENCE: 기준 자료 GC-MS 시료 {ref_counts.get('n_gcms', 0)}개"
                   f"(< {d_input.min_gcms_samples}, 예시)")
    if not ref_counts.get("lock_valid", True):
        out.append("HOLD_REFERENCE: 기준 자료 트레이의 데이터 잠금 승인이 유효하지 않음")
    return " / ".join(out) if out else None


def _reference_points(model: PlantModel, form: PurposeForm) -> tuple[float | None, float | None]:
    """기준 집단의 (향 거리 점추정, 생체중 점추정 g)."""
    targets = _targets(form)
    comp = {}
    for k in targets:
        if not model.has(model.reference, k):
            return None, None
        comp[k] = math.exp(model.outcomes[k].mu)
    d_ref = acc.aitchison(comp, targets)
    y_ref = math.exp(model.outcomes[FRESH_WEIGHT].mu) if model.has(model.reference, FRESH_WEIGHT) else None
    return d_ref, y_ref


def arm_intervals(model: PlantModel, group: str, form: PurposeForm, d_input: StageDInput, *, counts: dict,
                  ref_hold: str | None, treatment_id: str | None = None, arm_id: str | None = None,
                  role: str | None = None, reference_intensity: float | None = None, seed_key: int = 0
                  ) -> ArmRoundResult:
    """집단 하나의 판정(명세 4장). `ArmRoundResult` 형식으로 돌려준다(새 경로에서 contrast_vs_control은 합친 기준 자료
    대비 lnRR이고 ls는 log 절대 수준 μ + θ다).

    - 절대 수준: 생체중 exp(μ + θ) 구간, 향 거리는 성분별 μ + θ와 그 분산으로 `analysis.distance_interval`(몬테카를로
      `acceptance_draws`회, 예시), 강도비 exp(θ_log 강도)(기준 = POOLED_REFERENCE, 기준 집단은 정의상 1).
      d_input.intensity_reference가 REFERENCE_SAMPLE이면 기준 시료 총함량 대비다.
    - 보류: `acceptance.hold_reason(..., unit_rules=False)`(HOLD_UNITS·HOLD_ONE_SHELF를 쓰지 않음) + ref_hold
      (`reference_hold`) + 구간을 낼 수 없는 지표가 있으면 HOLD_MODEL. 합격 판정은 `acceptance.acceptance_status` 그대로다.
    - 효과 판정은 옛 경로와 같은 규칙(핵심 효과 구간이 0을 벗어나고 바람직도가 기준보다 높으면 POSITIVE)이다.
    counts: `group_counts` 결과."""
    level = d_input.acceptance_ci
    targets = _targets(form)
    tkeys = sorted(targets)
    outcomes = _outcomes(form)
    is_ref = group == model.reference
    ls, cvc = {}, {}
    for o in outcomes:
        iv = theta_interval(model, group, o, level, absolute=True)
        if iv is not None:
            ls[o] = iv
        if not is_ref:
            c = theta_interval(model, group, o, level)
            if c is not None:
                cvc[o] = c
    fw = None
    if FRESH_WEIGHT in ls:
        iv = ls[FRESH_WEIGHT]
        fw = Interval(mean=math.exp(iv.mean), se=iv.se, df=iv.df, lo=math.exp(iv.lo), hi=math.exp(iv.hi))
    if d_input.intensity_reference == "REFERENCE_SAMPLE":
        if reference_intensity is None or not reference_intensity > 0:
            raise ComboError("강도 기준점이 기준 시료(REFERENCE_SAMPLE)인데 기준 시료 총함량이 없다(G0-6)")
        lr = math.log(reference_intensity)
        iv = ls.get(INTENSITY)
        inten = None if iv is None else Interval(mean=math.exp(iv.mean - lr), se=iv.se, df=iv.df,
                                                 lo=math.exp(iv.lo - lr), hi=math.exp(iv.hi - lr))
        basis = "REFERENCE_SAMPLE"
    elif is_ref:
        inten = acc.control_intensity() if model.has(group, INTENSITY) else None
        basis = "POOLED_REFERENCE"
    else:
        iv = cvc.get(INTENSITY)
        inten = None if iv is None else Interval(mean=math.exp(iv.mean), se=iv.se, df=iv.df,
                                                 lo=math.exp(iv.lo), hi=math.exp(iv.hi))
        basis = "POOLED_REFERENCE"
    dist = None
    if all(k in ls for k in tkeys):
        means = [ls[k].mean for k in tkeys]
        point = acc.aitchison({k: math.exp(m) for k, m in zip(tkeys, means)}, targets)
        if point is not None:
            lt = np.log(np.array([targets[k] for k in tkeys]))
            df = min(ls[k].df for k in tkeys)
            lo, hi = distance_interval(means, [ls[k].se ** 2 for k in tkeys], df, lt, d_input.acceptance_draws,
                                       _seeded(d_input, seed_key, 1, group), level)
            dist = Interval(mean=point, se=None, df=df, lo=lo, hi=hi)
    hold = acc.hold_reason(counts["valid"], counts["shelves"], counts["n_gcms"], counts["n_planned"],
                           d_input.min_sample_share, d_input.min_gcms_samples, lock_valid=counts["lock_valid"],
                           unit_rules=False)
    if ref_hold:
        hold = f"{hold} / {ref_hold}" if hold else ref_hold
    if hold is None:
        gone = [n for n, iv in (("aroma_distance", dist), ("fresh_weight", fw), ("intensity_ratio", inten))
                if iv is None or iv.lo is None or iv.hi is None]
        if gone:
            why = {o: model.failed[o] for o in outcomes if o in model.failed} or "그 집단의 자료 없음"
            hold = f"HOLD_MODEL: 식물 단위 모형으로 구간을 낼 수 없는 지표 {gone}({why})"
    status, atrace = acc.acceptance_status(dist, fw, inten, form.acceptance, hold)
    d_ref, y_ref = _reference_points(model, form)
    D = None
    if status != "HELD" and dist is not None and fw is not None:
        D = desirability(dist.mean, d_ref, fw.mean, y_ref, form, d_input)
    ej, etrace = None, []
    if not is_ref:
        if status == "HELD":
            ej = "UNDETERMINED"
            etrace.append("판정 보류(HELD)라 효과 판정은 UNDETERMINED")
        else:
            sig = [o for o in tkeys + [FRESH_WEIGHT] if o in cvc and (cvc[o].lo > 0 or cvc[o].hi < 0)]
            D_ref = desirability(d_ref, d_ref, y_ref, y_ref, form, d_input)
            if not sig:
                ej = "UNDETERMINED"
                etrace.append("판정 구간이 0을 포함하지 않는 핵심 효과가 없음")
            elif D is None or D_ref is None:
                ej = "UNDETERMINED"
                etrace.append("처리 또는 기준 자료의 바람직도를 계산할 수 없어 비교 불가")
            elif D > D_ref:
                ej = "POSITIVE"
                etrace.append(f"유의한 효과 {sig}, 바람직도 {D:.3f} > 합친 기준 자료 {D_ref:.3f}")
            else:
                ej = "NEGATIVE"
                etrace.append(f"유의한 효과 {sig}, 바람직도가 합친 기준 자료보다 높지 않음")
    note = {"model": "M_P", "basis": basis,
            "note": "식물 단위 모형(합친 기준 자료 대비). ls는 log 절대 수준, contrast_vs_control은 합친 기준 자료 대비 lnRR",
            "n_plants": {o: model.outcomes[o].n_plants.get(group) for o in outcomes if model.has(group, o)}}
    return ArmRoundResult(
        arm_id=arm_id or group, treatment_id=treatment_id or group,
        role=role or ("CONTROL" if is_ref else "COMBO"), units_valid=counts["valid"], shelves=counts["shelves"],
        n_gcms=counts["n_gcms"], n_gcms_planned=counts["n_planned"], ls=ls, contrast_vs_control=cvc,
        plant_level=note, aroma_distance=dist, fresh_weight=fw, intensity_ratio=inten, desirability=D,
        acceptance=status, acceptance_trace=atrace, effect_judgment=ej, effect_trace=etrace, hold_reason=hold)


def judge_groups(units: Iterable, form: PurposeForm, d_input: StageDInput, *, group_of=None,
                 roles: Mapping[str, str] | None = None, treatment_of: Mapping[str, str] | None = None,
                 planned: Mapping[tuple[int, str], int] | None = None, invalid_runs: Iterable[int] = (),
                 round_no: int | None = None, seed_key: int = 0, reference_intensity: float | None = None) -> dict:
    """주어진 단위로 M_P를 맞추고 모든 집단을 판정한다(누적 판정, 정보용). 잠금이 유효하지 않은 작기의 트레이는
    적합에서 빼고 그 집단은 HOLD_LOCK이 된다.
    roles: {집단: 역할}(기본: 기준 CONTROL, 그 밖 COMBO). treatment_of: {집단: 처리 ID}(기본: 기준은 TRT001, 그 밖은 집단 이름).
    round_no를 주면 효과 목록(RoundEffect, ID `EFF-D:R{k}:{처리}:{결과}`)도 만든다.
    돌려주는 값: {"model", "results": {집단: ArmRoundResult}, "effects", "reference_hold", "reference_counts"}."""
    gf = _group_fn(group_of)
    units = list(units)
    invalid = {int(r) for r in invalid_runs}
    used = [u for u in units if int(u.run_no) not in invalid]
    model = fit_plant_model(used, gf, _outcomes(form))
    ref_counts = group_counts(units, model.reference, gf, planned=planned, invalid_runs=invalid)
    rhold = reference_hold(model, ref_counts, form, d_input)
    groups = sorted({g for g in (gf(u) for u in units) if g is not None}, key=lambda g: (g != model.reference, g))
    roles = dict(roles or {})
    tids = dict(treatment_of or {})
    results, effects = {}, []
    for g in groups:
        cnt = group_counts(units, g, gf, planned=planned, invalid_runs=invalid)
        tid = tids.get(g, CONTROL_ID if g == model.reference else g)
        r = arm_intervals(model, g, form, d_input, counts=cnt, ref_hold=rhold, treatment_id=tid, arm_id=g,
                          role=roles.get(g), reference_intensity=reference_intensity, seed_key=seed_key)
        results[g] = r
        if round_no is not None and g != model.reference:
            for o in _outcomes(form):
                iv = r.contrast_vs_control.get(o)
                held = r.acceptance == "HELD" or iv is None
                effects.append(RoundEffect(effect_id=f"EFF-D:R{round_no}:{tid}:{o}", treatment_id=tid, outcome=o,
                                           lnrr=None if held else iv.mean, ci95=None if held else (iv.lo, iv.hi),
                                           ci95_plant=None, df=None if held else iv.df))
    return {"model": model, "results": results, "effects": effects, "reference_hold": rhold,
            "reference_counts": ref_counts}


def judge_run(units: Iterable, run_no: int, form: PurposeForm, d_input: StageDInput, *, group_of=None, **kw) -> dict:
    """작기별 판정(확정 판정의 근거, 명세 4장): 합친 기준 자료 트레이 + 그 작기의 트레이만으로 M_P를 맞춘다.
    같은 처리를 앞 작기에서 잰 자료는 쓰지 않는다(선택 효과를 피한다). 반환 형식은 `judge_groups`와 같고
    results에는 그 작기에 놓인 집단(과 기준)만 있다. 그 작기의 대조 트레이를 기준에 넣을지는 group_of가 정한다."""
    gf = _group_fn(group_of)
    units = list(units)
    sel = [u for u in units if gf(u) == REFERENCE or int(u.run_no) == int(run_no)]
    if not any(int(u.run_no) == int(run_no) and gf(u) not in (None, REFERENCE) for u in sel):
        raise ComboError(f"작기 {run_no}에 판정할 처리 트레이가 없다")
    return judge_groups(sel, form, d_input, group_of=gf, seed_key=int(run_no), **kw)


# ---------------------------------------------------------------- 4장 비교(결합 표본)

def joint_draws(model: PlantModel, groups: Iterable[str], form: PurposeForm, d_input: StageDInput,
                rng: np.random.Generator) -> tuple[dict[str, dict[str, np.ndarray]], int]:
    """집단 절대 수준(μ + θ)의 결합 표본 → 집단별 {d(향 거리), y(생체중 g), D(바람직도, 기준 표본 기준)}.
    결과마다 집단 사이 공분산은 ψ̂²·C(XᵀWX)⁻¹Cᵀ이고, 결과 사이 상관은 0, 척도 ν/χ²_ν(ν = 결과별 자유도의 최솟값)는
    결과에 공통이다(옛 경로 `_joint_draws`와 같은 규칙). 기준 집단은 늘 포함한다. 모든 집단이 같은 기준 자료를 공유하므로
    서로 다른 작기에서 잰 처리끼리도 공분산이 맞게 들어간다."""
    targets = _targets(form)
    tk = sorted(targets)
    need = tk + [FRESH_WEIGHT]
    gs = [model.reference] + [g for g in dict.fromkeys(groups) if g != model.reference]
    missing = [(g, o) for o in need for g in gs if not model.has(g, o)]
    if missing:
        raise ComboError(f"결합 표본을 만들 수 없다(적합에 없는 집단·결과 {missing})")
    n = d_input.acceptance_draws
    df = min(model.outcomes[o].df for o in need)
    scale = np.sqrt(df / rng.chisquare(df, size=n))
    per: dict[str, np.ndarray] = {}
    for o in sorted(need):
        of = model.outcomes[o]
        cols = list(of.columns)
        C = np.array([[of.vector(g, level=True).get(c, 0.0) for c in cols] for g in gs])
        beta = np.array([of.fit.coef[c] for c in cols])
        L = cholesky_jitter(C @ of.cov @ C.T)
        per[o] = C @ beta + (rng.standard_normal((n, len(gs))) @ L.T) * scale[:, None]
    lt = np.log(np.array([targets[k] for k in tk]))
    out: dict[str, dict[str, np.ndarray]] = {}
    for i, g in enumerate(gs):
        out[g] = {"d": _log_dist(np.column_stack([per[k][:, i] for k in tk]), lt),
                  "y": np.exp(per[FRESH_WEIGHT][:, i])}
    kd, r = d_input.desirability["aroma_ref_multiple"], d_input.desirability["yield_ref_ratio"]
    w = form.objective_weights
    dc, yc = out[model.reference]["d"], out[model.reference]["y"]
    for g in gs:
        out[g]["D"] = desirability_array(out[g]["d"], dc, out[g]["y"], yc, form.yield_floor_g_per_plant, kd, r,
                                         w.aroma_proximity, w.yield_)
    return out, int(df)


def compare_arms(model: PlantModel, a: str, b: str, form: PurposeForm, d_input: StageDInput, *,
                 results: Mapping[str, ArmRoundResult] | None = None, comparison_id: str | None = None,
                 treatment_of: Mapping[str, str] | None = None, seed_key: int = 0,
                 draws: tuple[dict, int] | None = None) -> RoundComparison:
    """처리 a 대 b의 바람직도 비교(명세 4장). 결합 표본(`joint_draws`)의 ΔD = D(a) − D(b)에 옛 경로와 같은 규칙
    (`analysis.comparison_from_draws`: P ≥ better_prob이고 E[ΔD] ≥ better_delta면 BETTER, P ≤ worse_prob면 WORSE,
    문턱은 `StopRuleSpec` 예시값)을 쓴다. results를 주면 한쪽이라도 HELD면 HELD다."""
    tids = dict(treatment_of or {})
    ta = tids.get(a, CONTROL_ID if a == model.reference else a)
    tb = tids.get(b, CONTROL_ID if b == model.reference else b)
    base = {"comparison_id": comparison_id or f"CMP-D:{ta}:{tb}", "a_treatment": ta, "b_treatment": tb}
    if results is not None:
        held = [results[g].treatment_id for g in (a, b) if g in results and results[g].acceptance == "HELD"]
        if held:
            return RoundComparison(**base, prob_a_better=None, mean_delta=None, result="HELD", draws=0,
                                   trace=[f"판정 보류 처리 {held}가 있어 비교하지 않는다"])
    try:
        dr, df = draws if draws is not None else joint_draws(model, [a, b], form, d_input,
                                                             _seeded(d_input, seed_key, 2, a, b))
    except (ComboError, np.linalg.LinAlgError) as e:
        return RoundComparison(**base, prob_a_better=None, mean_delta=None, result="HELD", draws=0,
                               trace=[f"비교 표본이 없다: {e}"])
    if a not in dr or b not in dr:
        return RoundComparison(**base, prob_a_better=None, mean_delta=None, result="HELD", draws=0,
                               trace=["비교 표본에 처리가 없다"])
    return comparison_from_draws(base, dr[a]["D"] - dr[b]["D"], d_input.stop, df)


def additivity_contrast(model: PlantModel, combo_group: str, factor_groups: Iterable[str], *,
                        outcomes: Iterable[str] | None = None, level: float = 0.95) -> dict:
    """가법 대비 L = θ_c − Σ_{f∈S} θ_f와 정확한 t 구간(명세 4장). factor_groups: 조합 c가 켠 요인마다 그 요인 하나만 바꾼
    처리(C 조건)의 집단. 구간이 0을 벗어나면 departs = True(다음 토의 검수지에 "가법에서 벗어남"으로 올린다).
    돌려주는 값: {"rows": [{outcome, L, se, df, lo, hi, departs}], "skipped": {결과: 사유}, "departs": [결과]}."""
    fg = list(factor_groups)
    if not fg:
        raise ComboError("가법 대비에는 요인 집단이 하나 이상 필요하다")
    if combo_group in fg or model.reference in fg or combo_group == model.reference:
        raise ComboError("가법 대비의 조합 집단·요인 집단·기준 집단이 겹친다")
    rows, skipped = [], {}
    for o in (list(outcomes) if outcomes is not None else sorted(model.outcomes)):
        if o not in model.outcomes:
            skipped[o] = model.failed.get(o, "적합 없음")
            continue
        of = model.outcomes[o]
        absent = [g for g in [combo_group] + fg if g not in of.groups]
        if absent:
            skipped[o] = f"적합에 없는 집단 {absent}"
            continue
        c = {f"G:{combo_group}": 1.0}
        for g in fg:
            c[f"G:{g}"] = c.get(f"G:{g}", 0.0) - 1.0
        est, se = of.estimate(c)
        lo, hi = t_interval(est, se, of.df, level)
        rows.append({"outcome": o, "L": est, "se": se, "df": of.df, "lo": lo, "hi": hi, "departs": lo > 0 or hi < 0})
    return {"rows": rows, "skipped": skipped, "departs": [r["outcome"] for r in rows if r["departs"]],
            "note": "L = θ_조합 − Σ θ_요인(log 척도, 합친 기준 자료 대비). 구간이 0을 벗어나면 가법에서 벗어남"}


# ---------------------------------------------------------------- 5장 요인 표

def _check_level_mode(settings: ComboSettings) -> None:
    # [결정 P4] 연구원 확정(2026-12-14): C_TESTED만 구현했다. GRID는 예약값이다
    if settings.level_mode != "C_TESTED":
        raise ComboError(f"수준 방식 {settings.level_mode}는 아직 구현하지 않음([결정 P4] 연구원 확정(2026-12-14), "
                         "지금은 C_TESTED만 받는다)")


def eligible_combo_factors(c_report: Round1Report, c_design: Round1Design, form: PurposeForm,
                           d_input: StageDInput, *, include_factors: Iterable = (), rooms_split: bool,
                           registry: Iterable[TreatmentRecord] = ()) -> tuple[list[ComboFactor], list[dict]]:
    """조합 요인 표와 제외 사유(명세 5장). `space.eligible_factors`를 새 경로 키워드로 부른다.

    - C 보고서에서 POSITIVE이고 보류 없는 조건의 요인. UNDETERMINED 요인은 [결정 P3] 연구원 확정(2026-12-14)
      `combo.include_undetermined`에 따라 넣는다(RESEARCHER_CHOICE: include_factors에 있을 때만, ALL_BUT_NEGATIVE: 모두).
    - 같은 setpoint_key 요인 둘은 뒤의 것을 SETPOINT_CONFLICT로 뺀다. 상한은 `combo.max_factors`(None이면 없음).
    - rooms_split(두 트레이가 다른 방)이면 방 단위 요인을 NOT_IDENTIFIABLE로 빼지 않는다. 설정 간격이 없으면 NO_STEP.
    - 수준은 [결정 P4] 연구원 확정(2026-12-14) C_TESTED: {0차수 값, C 시험 값을 설정 간격에 맞춘 값}.
    include_factors: `IncludeFactor` 또는 {factor_code, reason}. registry를 주면 C 조건의 처리 ID를 채운다."""
    settings = d_input.combo
    _check_level_mode(settings)
    inc = [x if isinstance(x, IncludeFactor) else IncludeFactor.model_validate(x) for x in include_factors]
    inc_reason = {x.factor_code: x.reason for x in inc}
    mode = settings.include_undetermined     # [결정 P3] 연구원 확정(2026-12-14)
    und_ok = False if mode == "NO" else True if mode == "ALL_BUT_NEGATIVE" else set(inc_reason)
    conds, excluded = sp.eligible_factors(c_design, c_report, form, c_design.round1_input.tank_per_shelf,
                                          d_input.factor_steps, settings.max_factors, allow_room=rooms_split,
                                          undetermined_ok=und_ok, setpoint_conflict=True)
    known = {c.factor_code for c in c_design.conditions}
    for code, why in sorted(inc_reason.items()):
        if code not in known:
            excluded.append({"factor_code": code, "condition_id": None, "code": "INCLUDE_UNKNOWN",
                             "reason": f"연구원이 더하려 한 요인이 C 설계에 없다(사유: {why})"})
        elif mode == "NO":
            excluded.append({"factor_code": code, "condition_id": None, "code": "INCLUDE_IGNORED",
                             "reason": "[결정 P3] include_undetermined = NO라 UNDETERMINED 요인을 더하지 않는다"})
    results = {r.condition_id: r for r in c_report.results}
    fmap = {f.factor_code: f for f in c_design.round1_input.factor_map}
    rooms = sp.room_keys(form)
    by_cond = {t.c_condition_id: t.treatment_id for t in registry if t.c_condition_id}
    out = []
    for cond in conds:
        res = results[cond.condition_id]
        step = float(d_input.factor_steps[cond.setpoint_key])
        tested = sp.snap(cond.treatment_value, step, cond.control_value)
        if abs(tested - cond.control_value) <= 1e-9 * max(1.0, abs(cond.control_value)):
            excluded.append({"factor_code": cond.factor_code, "condition_id": cond.condition_id, "code": "NO_LEVEL",
                             "reason": "C 시험 값을 설정 간격에 맞추면 0차수 값과 같다"})
            continue
        und = res.judgment == "UNDETERMINED"
        fv = fmap.get(cond.factor_code)
        dc, dt = res.desirability_control, res.desirability_treatment
        out.append(ComboFactor(
            factor_code=cond.factor_code, condition_id=cond.condition_id, setpoint_key=cond.setpoint_key,
            unit=cond.unit, control_value=float(cond.control_value), tested_value=float(tested),
            origin="C_UNDETERMINED" if und else "C_POSITIVE",
            include_reason=(inc_reason.get(cond.factor_code) or "[결정 P3] include_undetermined = ALL_BUT_NEGATIVE")
            if und else None,
            room_level=bool((fv is not None and fv.granularity == "room") or cond.setpoint_key in rooms),
            treatment_id=by_cond.get(cond.condition_id),
            c_desirability_gain=(dt - dc) if (dc is not None and dt is not None) else None))
    return out, excluded


def combo_search_space(c_design: Round1Design, factors: list[ComboFactor], form: PurposeForm, d_input: StageDInput,
                       base_setpoints: dict[str, float], *, round_no: int = 2,
                       excluded: Iterable[dict] = ()) -> SearchSpace:
    """요인 표 → 탐색 공간(`space.build_search_space`, 하드 필터 RANGE·SETPOINTS 기준). 연구원이 더한 UNDETERMINED
    요인은 origin = C_UNDETERMINED로 적는다."""
    conds = {c.condition_id: c for c in c_design.conditions}
    sel = [conds[f.condition_id] for f in factors]
    space = sp.build_search_space(sel, form, d_input.factor_steps, d_input.evidence_margin, base_setpoints,
                                  round_no=round_no, excluded=excluded)
    origin = {f.setpoint_key: f.origin for f in factors}
    dims = [d.model_copy(update={"origin": origin.get(d.setpoint_key, d.origin)}) for d in space.dimensions]
    return space.model_copy(update={"dimensions": dims})


def combo_setpoints(on: Iterable[str], factors: list[ComboFactor], base_setpoints: dict[str, float]) -> dict[str, float]:
    """켜진 요인 집합 → 설정값 전체(0차수 값에 켜진 요인의 C 시험 값을 덮음)."""
    by = {f.factor_code: f for f in factors}
    unknown = sorted(set(on) - set(by))
    if unknown:
        raise ComboError(f"요인 표에 없는 요인: {unknown}")
    out = {k: float(v) for k, v in base_setpoints.items()}
    for code in on:
        out[by[code].setpoint_key] = by[code].tested_value
    return out


def factors_on(setpoints: dict[str, float], factors: list[ComboFactor], base_setpoints: dict[str, float]
               ) -> frozenset | None:
    """설정값 → 켜진 요인 집합. 요인 표 밖 설정값이 0차수와 다르거나 요인 값이 두 수준이 아니면 None(M_A로 표현 불가)."""
    by_key = {f.setpoint_key: f for f in factors}
    on = set()
    for k, base in base_setpoints.items():
        v = float(setpoints.get(k, base))
        tol = 1e-9 * max(1.0, abs(float(base)))
        if abs(v - float(base)) <= tol:
            continue
        f = by_key.get(k)
        if f is None or abs(v - f.tested_value) > 1e-9 * max(1.0, abs(f.tested_value)):
            return None
        on.add(f.factor_code)
    return frozenset(on)


# ---------------------------------------------------------------- 5장 예측 모형 M_A

@dataclass(frozen=True)
class OutcomeAdditive:
    outcome: str
    coef: np.ndarray              # 열 순서 AdditiveModel.columns
    xtwx_inv: np.ndarray
    psi2: float
    df: int
    n_plants: int

    @property
    def cov(self) -> np.ndarray:
        return self.psi2 * self.xtwx_inv


@dataclass(frozen=True)
class AdditiveModel:
    """예측 모형 M_A. columns = [상수항, F:<요인>..., I:<요인a>*<요인b>...]."""
    factor_codes: tuple[str, ...]
    interactions: tuple[tuple[str, str], ...]
    columns: tuple[str, ...]
    outcomes: dict[str, OutcomeAdditive]
    failed: dict[str, str] = field(default_factory=dict)
    trace: tuple[str, ...] = ()

    def row(self, on: Iterable[str]) -> np.ndarray:
        """켜진 요인 집합의 설계 행(상수항 포함)."""
        s = set(on)
        unknown = sorted(s - set(self.factor_codes))
        if unknown:
            raise ComboError(f"예측 모형에 없는 요인: {unknown}")
        x = [1.0] + [1.0 if c in s else 0.0 for c in self.factor_codes]
        x += [1.0 if (a in s and b in s) else 0.0 for a, b in self.interactions]
        return np.array(x)

    def predict(self, on: Iterable[str], outcome: str) -> tuple[float, float]:
        """기준 대비 Δlog 예측 (평균, 분산)(계수 불확실성만)."""
        oa = self.outcomes[outcome]
        x = self.row(on)
        x[0] = 0.0
        return float(x @ oa.coef), float(x @ oa.cov @ x)


def _icol(a: str, b: str) -> str:
    return f"I:{a}*{b}"


def fit_additive(units: Iterable, factors_of, factor_codes: Iterable[str], *,
                 interactions: Iterable = (), outcomes: Iterable[str] | None = None, group_of=None) -> AdditiveModel:
    """예측 모형 M_A(명세 5장)를 맞춘다. 자료는 합친 기준 자료와 지금까지 잰 모든 처리의 트레이다.

    factors_of: {집단: 켜진 요인 집합}(기준 집단은 빈 집합). 여기에 없는 집단(두 수준으로 표현할 수 없는 처리)은 빼고
    추적에 남긴다. interactions: 연구원이 승인한 상호작용 [(요인 a, 요인 b)] 또는 `AddInteraction`.
    가중치·ψ̂²·자유도는 M_P와 같은 규칙(식물 수 가중, 트레이 안 제곱합 포함, N − 열 수)이다.
    자료에 두 요인을 함께 켠 처리가 없어 상호작용 열이 모두 0이면 그 열은 빼고 추적에 남긴다.
    C 단일 요인 처리만 있으면 β_f = M_P의 θ_f다."""
    gf = _group_fn(group_of)
    codes = list(dict.fromkeys(factor_codes))
    fo = {str(g): frozenset(v) for g, v in dict(factors_of).items()}
    pairs = []
    for it in interactions:
        a, b = (it.factors if hasattr(it, "factors") else it)
        if a not in codes or b not in codes:
            raise ComboError(f"상호작용 요인이 요인 표에 없다: {a}, {b}")
        p = tuple(sorted((a, b)))
        if p not in pairs:
            pairs.append(p)
    units = list(units)
    trace = ["예측 모형 M_A: log y = μ_기준 + Σ β_f x_f [+ 연구원 승인 상호작용](식물 수 가중, 합친 기준 자료 대비)"]
    rows_all = []
    dropped_groups = set()
    for u in units:
        g = gf(u)
        if g is None:
            continue
        if str(g) not in fo:
            dropped_groups.add(str(g))
            continue
        on = fo[str(g)]
        bad = sorted(on - set(codes))
        if bad:
            raise ComboError(f"집단 {g}의 켜진 요인 {bad}가 요인 표에 없다")
        rows_all.append((u, on))
    if dropped_groups:
        trace.append(f"두 수준(켜짐/꺼짐)으로 표현할 수 없어 뺀 집단 {sorted(dropped_groups)}")
    keep = [p for p in pairs if any(p[0] in on and p[1] in on for _, on in rows_all)]
    for p in pairs:
        if p not in keep:
            trace.append(f"상호작용 {p[0]}×{p[1]}: 두 요인을 함께 켠 처리를 아직 재지 않아 식별할 수 없어 뺐다")
    cols = [INTERCEPT] + [f"F:{c}" for c in codes] + [_icol(a, b) for a, b in keep]
    if outcomes is None:
        outcomes = list(dict.fromkeys(o for u, _ in rows_all for o in u.y))
    out, failed = {}, {}
    for o in outcomes:
        data = [(u, on) for u, on in rows_all if u.y.get(o) is not None and u.m(o) >= 1]
        rows = []
        for u, on in data:
            r = {"y": float(u.y[o])}
            r.update({f"F:{c}": 1.0 for c in on})
            r.update({_icol(a, b): 1.0 for a, b in keep if a in on and b in on})
            rows.append(r)
        fit = fit_ols(rows, cols, weights=[float(u.m(o)) for u, _ in data]) if rows else None
        if fit is None:
            failed[o] = "모형을 식별할 수 없음(기준 자료나 어떤 요인을 켠 처리의 자료가 없음)"
            continue
        within = _within_ss([u for u, _ in data], o)
        N = int(sum(u.m(o) for u, _ in data))
        df = N - len(cols)
        if df < 1:
            failed[o] = f"자유도가 없음(식물 {N}주, 열 {len(cols)}개)"
            continue
        psi2 = (fit.rss + within) / df
        out[o] = OutcomeAdditive(outcome=o, coef=np.array([fit.coef[c] for c in cols]), xtwx_inv=fit.xtwx_inv,
                                 psi2=psi2, df=df, n_plants=N)
    return AdditiveModel(factor_codes=tuple(codes), interactions=tuple(keep), columns=tuple(cols), outcomes=out,
                         failed=failed, trace=tuple(trace))


# ---------------------------------------------------------------- 5장 열거·필터

def enumerate_combos(factors: list[ComboFactor], base_setpoints: dict[str, float], d_input: StageDInput, *,
                     measured: Iterable[Iterable[str]] = (), fix_factors: Iterable = (),
                     hard_filter: Callable[[dict], list[str]] | None = None) -> tuple[list[ComboCandidate], dict]:
    """켜진 요인 부분집합 가운데 아직 재지 않은 조합을 모두 열거한다(명세 5장, 무작위 표본 없음).

    measured: 이미 잰 처리의 켜진 요인 집합(기준 자료 = 빈 집합, C 단일 요인 처리 포함). fix_factors: `FixFactor` 또는
    {factor_code, on, reason}(연구원 토의 입력). hard_filter(설정값 전체) → 걸린 필터 이름 목록(`combo_hard_filter`).
    걸린 후보는 filtered_reason에 필터 이름을 적고 목록에 남긴다.
    후보 수(빈 집합·잰 조합 제외)가 `grid_max_points`(예시)를 넘으면 ComboError로 멈추고 연구원에게 요인 고정을 요청한다."""
    _check_level_mode(d_input.combo)
    codes = [f.factor_code for f in factors]
    if len(set(codes)) != len(codes):
        raise ComboError("요인 표에 같은 요인 코드가 두 번 있다")
    fixed: dict[str, bool] = {}
    for x in fix_factors:
        code, on = (x.factor_code, x.on) if hasattr(x, "factor_code") else (x["factor_code"], bool(x["on"]))
        if code not in codes:
            raise ComboError(f"고정할 요인 {code}가 요인 표에 없다")
        fixed[code] = on
    free = [c for c in codes if c not in fixed]
    base_on = frozenset(c for c, v in fixed.items() if v)
    seen = {frozenset(m) for m in measured}
    consistent = [m for m in seen if all((c in m) == v for c, v in fixed.items()) and m <= set(codes)]
    total = 2 ** len(free) - (1 if not base_on else 0) - sum(1 for m in consistent if m)
    info = {"factors": codes, "fixed": dict(sorted(fixed.items())), "free": free, "count": total,
            "measured_skipped": sum(1 for m in consistent if m), "grid_max_points": d_input.grid_max_points,
            "is_example": True}
    if total > d_input.grid_max_points:
        raise ComboError(f"조합 후보 {total}개가 grid_max_points {d_input.grid_max_points}(예시)를 넘는다. 연구원 토의 입력 "
                         f"fix_factors로 일부 요인을 켜짐 또는 꺼짐으로 고정해 달라(고정하지 않은 요인 {len(free)}개). "
                         "무작위 표본으로 대신하지 않는다")
    out = []
    for bits in itertools.product((False, True), repeat=len(free)):
        on = base_on | {c for c, b in zip(free, bits) if b}
        if not on or on in seen:
            continue
        sps = combo_setpoints(on, factors, base_setpoints)
        hit = list(hard_filter(sps)) if hard_filter is not None else []
        order = [c for c in codes if c in on]
        out.append(ComboCandidate(candidate_id="CMB:" + "+".join(order), factors_on=order, setpoints=sps,
                                  filtered_reason=",".join(hit) if hit else None))
    out.sort(key=lambda c: (len(c.factors_on), [codes.index(x) for x in c.factors_on]))
    info["filtered"] = sum(1 for c in out if c.filtered_reason)
    return out, info


def combo_hard_filter(space: SearchSpace, form: PurposeForm, d_input: StageDInput, base_setpoints: dict[str, float],
                      measured_setpoints: list[dict], *, tank_per_shelf: bool, rooms_split: bool
                      ) -> Callable[[dict], list[str]]:
    """하드 필터 콜백(명세 5장: RANGE·SAFETY·SETPOINTS·DUPLICATE). `space.point_blocks`를 TRUST·EXTRAP 없이 부른다
    (두 수준 모드에서는 신뢰 영역을 쓰지 않는다). 방이 나뉘면(rooms_split) 방 단위 키 변경으로 생긴 GRANULARITY만 빼고,
    간격 격자·탱크 공유 GRANULARITY는 남긴다."""
    def f(setpoints: dict) -> list[str]:
        details: list[str] = []
        codes = sp.point_blocks(setpoints, space, None, measured_setpoints, d_input, base_setpoints, form,
                                tank_per_shelf=tank_per_shelf, skip=("TRUST", "EXTRAP"), details=details)
        if rooms_split and "GRANULARITY" in codes:
            other = [n for n in details if n.startswith("GRANULARITY") and "방 단위 키" not in n]
            if not other:
                codes = [c for c in codes if c != "GRANULARITY"]
        return codes
    return f


def pair_room_problem(a_setpoints: dict, b_setpoints: dict, room_keys: Iterable[str], *, same_room: bool
                      ) -> str | None:
    """두 트레이 설정의 방 규칙(명세 2장, B5): 같은 방이면 두 조합의 방 단위 값이 같아야 한다. 다른 방이면 문제 없음."""
    if not same_room:
        return None
    diff = sorted(k for k in room_keys if k in a_setpoints and k in b_setpoints
                  and abs(float(a_setpoints[k]) - float(b_setpoints[k])) > 1e-9 * max(1.0, abs(float(b_setpoints[k]))))
    return f"ROOM_MISMATCH: 같은 방의 두 트레이인데 방 단위 값이 다르다 {diff}" if diff else None


# ---------------------------------------------------------------- 5장 점수·순위

def _additive_draws(model: AdditiveModel, outcomes: list[str], n: int, rng: np.random.Generator
                    ) -> dict[str, np.ndarray]:
    """결과마다 계수 표본 (n, 열 수) ~ 다변량 t(β̂, ψ̂²(XᵀWX)⁻¹, 자유도). 결과 사이 상관은 0(옛 경로 가정과 같음)."""
    out = {}
    for o in sorted(outcomes):
        oa = model.outcomes[o]
        out[o] = draw_mvt(oa.coef, oa.cov, oa.df, n, rng)
    return out


def _metric_samples(model: AdditiveModel, B: dict[str, np.ndarray], X: np.ndarray, form: PurposeForm,
                    d_input: StageDInput, lod_bound: Iterable[str], noise_sd: dict[str, float] | None = None,
                    rng: np.random.Generator | None = None) -> tuple[dict, dict[str, np.ndarray]]:
    """계수 표본 B와 설계 행 X (후보 수, 열 수) → 지표 표본(`surrogate.metrics_from`). 기준값(조성·생체중)은 M_A 상수항
    점추정이고(기준값 어댑터), 성분·생체중 표본은 절대 수준 μ_s + Σβ_s에서 점추정 μ̂를 뺀 값이라 μ 불확실성도 들어간다.
    강도는 기준 대비 대비(Σβ_s)만 쓴다(강도비 = exp(θ)). noise_sd를 주면 결과마다 N(0, sd²) 잡음을 더한다(원장 예측용).
    돌려주는 값: (지표 표본, 결과별 기준 대비 Δlog 표본)."""
    targets = _targets(form)
    comp = {k: math.exp(float(model.outcomes[k].coef[0])) for k in targets}
    base = SimpleNamespace(control_baseline=ControlBaseline(
        composition=comp, fresh_weight_g=math.exp(float(model.outcomes[FRESH_WEIGHT].coef[0]))),
        lod_bound=sorted(set(lod_bound)))
    X0 = X.copy()
    X0[:, 0] = 0.0
    deltas: dict[str, np.ndarray] = {}
    S = next(iter(B.values())).shape[0]

    def noise(o):
        if not noise_sd or not noise_sd.get(o):
            return 0.0
        return rng.normal(0.0, noise_sd[o], size=(S, X.shape[0]))

    def get_f(o):
        f_delta = B[o] @ X0.T + noise(o)
        deltas[o] = f_delta
        if o == INTENSITY:
            return f_delta
        return f_delta + (B[o][:, [0]] - float(model.outcomes[o].coef[0]))

    try:
        met = metrics_from(get_f, (S, X.shape[0]), base, form, d_input, False)
    except UndefinedAromaScore as e:
        raise ComboError(f"바람직도를 정의할 수 없다: {e}") from e
    for o in model.outcomes:
        if o not in deltas:
            get_f(o)
    return met, deltas


def score_combos(model: AdditiveModel, candidates: list[ComboCandidate], incumbent_on: Iterable[str],
                 form: PurposeForm, d_input: StageDInput, *, lod_bound: Iterable[str] = (), seed_key: int = 0
                 ) -> list[ComboCandidate]:
    """후보 채점(명세 5장): p_meet(합격 기준 셋의 결합 충족 확률), 현 최적 대비 예측 ΔD 평균, P(ΔD > 0)(동률 표본은 반씩),
    예측 sd(결과별 기준 대비 Δlog 표본 sd의 최댓값). 바람직도는 `surrogate.metrics_from`(→ `desirability_array`)로 계산한다.
    계수 표본(`acceptance_draws`회, 예시)은 한 번 뽑아 모든 후보와 현 최적에 같이 쓴다(짝지은 비교). 필터에 걸린 후보는
    그대로 돌려준다. incumbent_on: 현 최적의 켜진 요인 집합(현 최적이 대조군이면 빈 집합)."""
    targets = _targets(form)
    need = sorted(targets) + [FRESH_WEIGHT, INTENSITY]
    gone = [o for o in need if o not in model.outcomes]
    if gone:
        raise ComboError(f"예측 모형을 맞추지 못한 결과가 있어 채점할 수 없다: { {o: model.failed.get(o) for o in gone} }")
    rng = _seeded(d_input, seed_key, 3)
    S = d_input.acceptance_draws
    B = _additive_draws(model, list(model.outcomes), S, rng)
    lod = list(lod_bound)
    m_inc, _ = _metric_samples(model, B, model.row(incumbent_on).reshape(1, -1), form, d_input, lod)
    D_inc = m_inc["D"]
    out = list(candidates)
    idx = [i for i, c in enumerate(out) if not c.filtered_reason]
    for start in range(0, len(idx), SCORE_CHUNK):
        sel = idx[start:start + SCORE_CHUNK]
        X = np.vstack([model.row(out[i].factors_on) for i in sel])
        met, deltas = _metric_samples(model, B, X, form, d_input, lod)
        dD = met["D"] - D_inc
        tie = np.abs(dD) <= TIE_TOL
        p_better = (dD > TIE_TOL).mean(axis=0) + 0.5 * tie.mean(axis=0)
        sds = np.vstack([deltas[o].std(axis=0, ddof=1) for o in sorted(deltas)])
        max_sd = sds.max(axis=0)
        qD = np.quantile(met["D"], [0.1, 0.9], axis=0)
        for j, i in enumerate(sel):
            pred = {
                DESIRABILITY: {"mean": float(met["D"][:, j].mean()), "lo80": float(qD[0][j]), "hi80": float(qD[1][j])},
                AROMA_DISTANCE: {"mean": float(met["d"][:, j].mean())},
                FRESH_WEIGHT: {"mean": float(met["y"][:, j].mean()), "unit": "g_per_plant"},
                INTENSITY: {"mean": float(met["I"][:, j].mean()), "unit": "ratio_vs_pooled_reference"},
                "LOG_DELTA": {o: float(deltas[o][:, j].mean()) for o in sorted(deltas)},
                "LOG_SD": {o: float(deltas[o][:, j].std(ddof=1)) for o in sorted(deltas)},
                "basis": "POOLED_REFERENCE",
            }
            out[i] = out[i].model_copy(update={
                "p_meet": float(min(max(met["F"][:, j].mean(), 0.0), 1.0)),
                "pred_delta_d": float(dD[:, j].mean()), "p_better": float(min(max(p_better[j], 0.0), 1.0)),
                "pred_sd": float(max_sd[j]), "pred": pred})
    return out


def predict_combo(model: AdditiveModel, on: Iterable[str], form: PurposeForm, d_input: StageDInput, *,
                  plants: Mapping[str, int] | None = None, seed_key: int = 0) -> dict[str, dict]:
    """원장 예측 재료(명세 7장): 합친 기준 자료 대비 결과별 Δlog(scale LOG), 향 거리 log(d/d_기준)(LOG), 바람직도(LINEAR)의
    {mean, sd, lo80, hi80, scale, reference_basis}. plants({결과: 트레이 식물 수})를 주면 M_A 예측에 ψ̂²/식물 수 잡음을 더한다."""
    rng = _seeded(d_input, seed_key, 4)
    S = d_input.acceptance_draws
    B = _additive_draws(model, list(model.outcomes), S, rng)
    noise = {o: math.sqrt(model.outcomes[o].psi2 / plants[o]) for o in model.outcomes
             if plants and plants.get(o)} if plants else None
    X = model.row(on).reshape(1, -1)
    met, deltas = _metric_samples(model, B, X, form, d_input, (), noise, rng)
    met0, _ = _metric_samples(model, B, model.row(()).reshape(1, -1), form, d_input, ())

    def summ(x, scale):
        x = np.asarray(x, dtype=float).reshape(-1)
        x = x[np.isfinite(x)]
        lo, hi = np.quantile(x, [0.1, 0.9])
        return {"mean": float(x.mean()), "sd": float(x.std(ddof=1)), "lo80": float(lo), "hi80": float(hi),
                "scale": scale, "reference_basis": "POOLED_REFERENCE"}

    out = {o: summ(deltas[o], "LOG") for o in sorted(deltas)}
    with np.errstate(divide="ignore"):
        out[AROMA_DISTANCE] = summ(np.log(met["d"]) - math.log(float(met["d_ctrl"])), "LOG")
    out[DESIRABILITY] = summ(met["D"], "LINEAR")
    out[DESIRABILITY]["reference_D"] = float(np.mean(met0["D"]))
    return out


def rank_tables(scored: Iterable[ComboCandidate]) -> dict[str, list[ComboCandidate]]:
    """순위표 두 정렬(명세 5장). 확정 쪽: p_meet 내림차순 → 예측 ΔD 내림차순 → 후보 ID. 정보 쪽: 예측 sd 내림차순 → 후보 ID.
    필터에 걸리거나 채점하지 않은 후보는 넣지 않는다."""
    ok = [c for c in scored if not c.filtered_reason and c.p_meet is not None]
    confirm = sorted(ok, key=lambda c: (-c.p_meet, -(c.pred_delta_d if c.pred_delta_d is not None else -math.inf),
                                        c.candidate_id))
    info = sorted(ok, key=lambda c: (-(c.pred_sd if c.pred_sd is not None else -math.inf), c.candidate_id))
    return {"confirm": confirm, "info": info}


def default_pair(confirm_rank: list[ComboCandidate], settings: ComboSettings, shelves: list[str], *,
                 regrow_target: str | None = None, incumbent_id: str | None = None,
                 pair_ok: Callable[[ComboCandidate, ComboCandidate], bool] | None = None) -> list[TrayAssignment]:
    """Python 기본 트레이 쌍(명세 2·5장). 정렬된 선반 순서로 shelf_id를 채운다.

    - regrow_target(확정 후보 다시 재배, CONFIRM_ROUND)이 있으면 {REGROW, 확정 쪽 1위}.
    - 아니면 [결정 P1] 연구원 확정(2026-12-14) `combo.tray_default`: TWO_NEW = {확정 쪽 1위, 그것과 요인 집합이 다르고
      pair_ok(방 규칙)를 통과하는 다음 순위}, CONTROL_PLUS_NEW = {대조, 1위}, INCUMBENT_PLUS_NEW = {현 최적 다시 재배, 1위}
      (현 최적이 대조군이면 대조).
    - 후보가 모자라면 남는 트레이는 대조로 기른다(그 식물은 다음 차수부터 합친 기준 자료에 더해진다). 후보도 다시 재배할
      처리도 없으면 빈 목록이다."""
    if len(shelves) != 2 or len(set(shelves)) != 2:
        raise ComboError("트레이 쌍은 서로 다른 선반 2개를 가정한다")
    first, second = sorted(shelves)
    top = confirm_rank[0] if confirm_rank else None
    trays: list[TrayAssignment] = []

    def rank(c: ComboCandidate, why: str) -> TrayAssignment:
        return TrayAssignment(source="RANK", ref=c.candidate_id, reason=why)

    ctl_why = "남은 조합 후보가 모자라 대조로 기른다(다음 차수부터 합친 기준 자료에 더해진다)"
    if regrow_target is not None:
        trays.append(TrayAssignment(source="REGROW", ref=regrow_target,
                                    reason="확정 후보를 예측을 미리 등록하고 다시 기른다(작기별 판정으로 재현 확인)"))
        trays.append(rank(top, "확정 쪽 순위 1위 새 조합") if top else TrayAssignment(source="CTL", reason=ctl_why))
    elif top is None:
        return []
    else:
        mode = settings.tray_default        # [결정 P1] 연구원 확정(2026-12-14)
        if mode == "TWO_NEW":
            trays.append(rank(top, "[결정 P1] TWO_NEW: 확정 쪽 순위 1위"))
            nxt = next((c for c in confirm_rank[1:] if set(c.factors_on) != set(top.factors_on)
                        and (pair_ok is None or pair_ok(top, c))), None)
            trays.append(rank(nxt, "[결정 P1] TWO_NEW: 1위와 요인 집합이 다른 다음 순위") if nxt
                         else TrayAssignment(source="CTL", reason=ctl_why))
        elif mode == "CONTROL_PLUS_NEW":
            trays.append(TrayAssignment(source="CTL", reason="[결정 P1] CONTROL_PLUS_NEW: 대조 트레이"))
            trays.append(rank(top, "[결정 P1] CONTROL_PLUS_NEW: 확정 쪽 순위 1위"))
        else:
            if incumbent_id is not None and incumbent_id != CONTROL_ID:
                trays.append(TrayAssignment(source="INCUMBENT", ref=incumbent_id,
                                            reason="[결정 P1] INCUMBENT_PLUS_NEW: 현 최적 다시 재배"))
            else:
                trays.append(TrayAssignment(source="CTL", reason="[결정 P1] INCUMBENT_PLUS_NEW: 현 최적이 "
                                                                  "대조군이라 대조 트레이"))
            trays.append(rank(top, "[결정 P1] INCUMBENT_PLUS_NEW: 확정 쪽 순위 1위"))
    return [t.model_copy(update={"shelf_id": s}) for t, s in zip(trays, (first, second))]


# ---------------------------------------------------------------- 8장 정지 규칙

def combo_settings_summary(history: Iterable[AcceptanceEntry], settings: ComboSettings, rounds_meeting_required: int,
                           *, control_id: str = CONTROL_ID, surprise_acks: Iterable[str] = (),
                           not_finalizable: dict[str, str] | None = None) -> dict[str, dict]:
    """처리마다 확정 자격 재료(명세 8장). history는 **작기별 판정**(동결한 AcceptanceEntry, 차수 = 작기)과 M_P로 다시 판정한
    C 처리 판정이다. 누적 판정은 넣지 않는다(정보용).

    - meet_rounds: counts_toward_meeting인 MEETS 작기(서로 다른 작기).
    - [결정 P2] 연구원 확정(2026-12-14) `regrow_before_finalize`가 True면, 첫 충족 뒤의 충족은 예측을 미리 등록한 REGROW
      트레이(role = REGROW, preregistered)만 센다(qualifying). 필요 횟수 = rounds_meeting_required(목적 양식).
      False면 MEETS 한 번으로 충분하다(재현 확인은 E 단계).
    - eligible: 대조군이 아님, 최신 작기별 판정이 FAILS가 아님, qualifying ≥ 필요 횟수, 최신 작기 SURPRISE 없음 또는 확인.
    - regrow_odd: [결정 P2] 연구원 확정(2026-12-14). 이력의 가장 최근 작기가 그 처리를 예측을 미리 등록하고 다시 기른 작기(REGROW)이고 그 결과가 깨끗한 MEETS가
      아님(BORDERLINE·HELD·FAILS, 또는 확인하지 않은 SURPRISE). 이때 재실험(CONFIRM_ROUND) 여부는 연구원이 매번 정한다.
    - can_confirm: 대조군이 아님, 자격 없음, 그리고 최신 판정 MEETS·BORDERLINE 또는 regrow_odd(CONFIRM_ROUND로 다시 기를
      수 있음).
    - not_finalizable: {처리 ID: 사유}. E 단계가 받을 수 없는 처리(요인 표로 표현할 수 없음, 하드 필터에 걸림 등)는 확정도
      재실험도 할 수 없다(can_finalize·can_confirm False, blocked_reason에 사유). 확정한 뒤 E 설계에서야 막히는 일을 막는다.
    - [결정 P2]가 꺼져 있으면 필요 충족 = max(1, rounds_meeting_required − 1): E 판정 1회를 더해 목적 횟수에 닿아야
      확정할 수 있다(E가 D 충족을 세지 않는 설정은 E 설계 검사가 막는다)."""
    if rounds_meeting_required < 1:
        raise ValueError("rounds_meeting_required는 1 이상이다")
    acked = set(surprise_acks)
    regrow_rule = settings.regrow_before_finalize       # [결정 P2] 연구원 확정(2026-12-14)
    need = rounds_meeting_required if regrow_rule else max(1, rounds_meeting_required - 1)
    blocked_by = dict(not_finalizable or {})
    history = list(history)
    latest = max((e.round_no for e in history), default=None)
    by: dict[str, list[AcceptanceEntry]] = {}
    for e in history:
        by.setdefault(e.treatment_id, []).append(e)
    out = {}
    for tid in sorted(by):
        es = by[tid]
        rounds = sorted({e.round_no for e in es})
        per = {r: [e for e in es if e.round_no == r] for r in rounds}
        status = {r: min((e.status for e in v), key=lambda s: GRADE[s]) for r, v in per.items()}
        meet_rounds = [r for r in rounds if status[r] == "MEETS" and all(e.counts_toward_meeting for e in per[r])]
        if regrow_rule and meet_rounds:
            first = meet_rounds[0]
            qual = [first] + [r for r in meet_rounds[1:]
                              if any(e.role == "REGROW" and e.preregistered for e in per[r])]
        else:
            qual = list(meet_rounds)
        last_round = rounds[-1]
        last = status[last_round]
        surprise = any(e.surprise for e in per[last_round])
        is_ctl = tid == control_id
        regrow_last = any(e.role == "REGROW" and e.preregistered for e in per[last_round])
        regrow_odd = not is_ctl and regrow_last and last_round == latest and (last != "MEETS" or (surprise and tid not in acked))
        why_not = blocked_by.get(tid)
        base_ok = not is_ctl and not why_not and last != "FAILS" and len(qual) >= need
        eligible = base_ok and (not surprise or tid in acked)
        out[tid] = {"meet_rounds": meet_rounds, "qualifying_rounds": qual, "required": need, "last": last,
                    "last_round": last_round, "rounds": rounds, "surprise": surprise, "surprise_acked": tid in acked,
                    "control": is_ctl, "eligible": eligible, "surprise_pending": base_ok and not eligible,
                    "can_finalize": base_ok, "regrow_odd": regrow_odd,
                    "blocked_reason": why_not,
                    "can_confirm": (not is_ctl and not why_not and not eligible
                                    and (last in ("MEETS", "BORDERLINE") or regrow_odd))}
    return out


def _combo_stagnation(history: list[AcceptanceEntry]) -> int:
    """최근 D 작기부터 거꾸로, 새 조합(COMBO)의 현 최적 대비 비교에 BETTER가 없는(HELD도 없는) 연속 작기 수.
    새 조합이 없는 작기(다시 재배·대조·현 최적만 기른 작기)는 새 조합을 시험하지 않았으므로 세지도 끊지도 않고 건너뛴다."""
    rounds = sorted({e.round_no for e in history if e.round_no >= 2}, reverse=True)
    n = 0
    for r in rounds:
        cmps = [e.comparison for e in history if e.round_no == r and e.role == "COMBO"]
        if not cmps:
            continue
        if any(c in ("BETTER", "HELD") for c in cmps):
            break
        n += 1
    return n


def combo_stop_evaluate(history: Iterable[AcceptanceEntry], settings: ComboSettings, rounds_meeting_required: int,
                        spec: StopRuleSpec, candidates: Iterable[ComboCandidate], *, runs_started: int,
                        incumbent_id: str | None, gates: dict | None = None, surprise_acks: Iterable[str] = (),
                        control_id: str = CONTROL_ID,
                        not_finalizable: dict[str, str] | None = None) -> ComboStopEvaluation:
    """새 경로 정지 규칙(명세 8장). 권고 순서(위에서부터 처음 맞는 것):
    0 BLOCKED(gates["blocked"]: 잠금 누락·처리하지 않은 이상 사건·원장 실패 등) → 권고 없음
    1 ADJUST_TARGET: G0-5 실패(d_floor > aroma_distance_max이고 실측 MEETS 없음) 또는 남은 후보 모두 p_meet < `p_meet_adjust`
    2 FINALIZE: 현 최적이 확정 자격(`combo_settings_summary`)
    3 CONFIRM_ROUND: 현 최적이 다시 기를 수 있음(can_confirm: 최신 MEETS·BORDERLINE 또는 다시 기른 결과가 이상함)이고
      자격 미달(다음 작기 {REGROW, 새 조합}), 작기 남음
    4 CONTINUE: 남은 후보 있음, 작기 남음(`combo.max_runs`가 None이면 상한 없음), 정체 아님
    5 STOP: BUDGET(작기 상한), STAGNATION(정체), NO_CANDIDATE(후보 없음)
    정체 = 새 조합을 기른 D 작기 가운데 최근 `stop.stagnation_rounds` 작기 연속으로 새 조합이 현 최적보다 BETTER가 아니고
    (HELD 비교가 있는 작기에서 끊긴다, 새 조합이 없는 작기는 건너뛴다), 남은 후보의 예측 ΔD 최대가 `stop.delta_min`(예시)
    미만(옛 경로 정체 규칙의 예측 개선 조건을 그대로 쓴다, 명세 8장).
    candidates: 채점한 남은 후보(필터에 걸린 것은 세지 않는다). runs_started: 시작한 D 작기 수.
    권고는 기본값이고 연구원이 다르게 고르면 사유가 override로 남는다(검사는 파이프라인)."""
    history = list(history)
    gates = dict(gates or {})
    m_req = int(rounds_meeting_required)
    summ = combo_settings_summary(history, settings, m_req, control_id=control_id, surprise_acks=surprise_acks,
                                  not_finalizable=not_finalizable)
    inc = None if incumbent_id in (None, control_id) else incumbent_id
    remaining = [c for c in candidates if not c.filtered_reason and c.p_meet is not None]
    trace = [f"[결정 P2] regrow_before_finalize = {settings.regrow_before_finalize}(연구원 확인 전), "
             f"필요 충족 작기 {m_req if settings.regrow_before_finalize else max(1, m_req - 1)}"
             + ("" if settings.regrow_before_finalize else "(E 판정 1회를 더해 목적 횟수에 닿아야 한다)")]
    for t, why in sorted((not_finalizable or {}).items()):
        if t in summ:
            trace.append(f"{t}: 확정·재실험 불가 — {why}")
    blocked = [str(x) for x in (gates.get("blocked") or [])]
    d_floor, dmax = gates.get("d_floor"), gates.get("aroma_distance_max")
    measured = measured_meets(history)
    g05 = d_floor is None or dmax is None or d_floor <= dmax or bool(measured)
    pf = max((c.p_meet for c in remaining), default=None)
    max_dd = max((c.pred_delta_d for c in remaining if c.pred_delta_d is not None), default=None)
    budget_ok = settings.max_runs is None or runs_started < settings.max_runs
    stag_n = _combo_stagnation(history)
    flat = max_dd is None or max_dd < spec.delta_min
    stagnation = stag_n >= spec.stagnation_rounds and flat
    trace.append(f"정체: BETTER 없는 연속 작기 {stag_n}(필요 {spec.stagnation_rounds}, 예시), 남은 후보 예측 ΔD 최대 "
                 f"{max_dd} 대 {spec.delta_min}(예시) → {stagnation}")
    trace.append(f"작기 상한 {settings.max_runs}, 시작한 D 작기 {runs_started} → 작기 남음 {budget_ok}")
    s_inc = summ.get(inc) if inc else None
    rule1 = None
    if not g05:
        rule1 = "UNREACHABLE_FLOOR"
    elif pf is not None and pf < spec.p_meet_adjust:
        rule1 = "NO_FEASIBLE"
    conds = {
        0: bool(blocked),
        1: rule1 is not None,
        2: bool(s_inc and s_inc["eligible"]),
        # 불합격(FAILS)이면 재실험을 권고하지 않는다(허용 옵션에만 둔다, [결정 P2] 연구원이 정함)
        3: bool(s_inc and s_inc["can_confirm"] and s_inc["last"] != "FAILS" and budget_ok),
        4: bool(remaining) and budget_ok and not stagnation,
        5: True,
    }
    rules = [
        {"rule": 0, "name": "BLOCKED", "inputs": {"blocked": blocked}, "result": conds[0]},
        {"rule": 1, "name": "ADJUST_TARGET", "inputs": {"d_floor": d_floor, "aroma_distance_max": dmax,
                                                        "measured_meets": measured, "pf_star": pf},
         "thresholds": {"p_meet_adjust": spec.p_meet_adjust}, "result": conds[1]},
        {"rule": 2, "name": "FINALIZE", "inputs": {"incumbent": inc, "settings": s_inc},
         "thresholds": {"rounds_meeting_required": m_req}, "result": conds[2]},
        {"rule": 3, "name": "CONFIRM_ROUND", "inputs": {"incumbent": inc, "budget_ok": budget_ok}, "result": conds[3]},
        {"rule": 4, "name": "CONTINUE", "inputs": {"remaining": len(remaining), "budget_ok": budget_ok,
                                                   "stagnation": stagnation}, "result": conds[4]},
        {"rule": 5, "name": "STOP", "inputs": {}, "result": True},
    ]
    fired = next(r for r in range(6) if conds[r])
    target = None
    if fired == 0:
        rec, code = None, "BLOCKED"
    elif fired == 1:
        rec, code = "ADJUST_TARGET", rule1
    elif fired == 2:
        rec, code, target = "FINALIZE", "GOAL_MET", inc
    elif fired == 3:
        rec, code, target = "CONFIRM_ROUND", "CONFIRM_INCUMBENT", inc
    elif fired == 4:
        rec, code = "CONTINUE", "CONTINUE"
    else:
        rec = "STOP"
        code = "BUDGET" if not budget_ok else "STAGNATION" if stagnation else "NO_CANDIDATE"
    trace.append(f"규칙 {fired}: 권고 {rec}({code})" + (f", 대상 {target}" if target else ""))
    allowed: list[str] = []
    if rec is not None:
        opts = {"STOP", "ADJUST_TARGET"}
        if g05:
            if remaining and budget_ok:
                opts.add("CONTINUE")
            if budget_ok and any(s["can_confirm"] for s in summ.values()):
                opts.add("CONFIRM_ROUND")
            if any(s["can_finalize"] for s in summ.values()):
                opts.add("FINALIZE")
        allowed = [o for o in META_OPTIONS if o in opts]
        if rec not in allowed:
            raise AssertionError(f"권고 {rec}가 허용 옵션 {allowed} 밖이다(정지 규칙 구현 오류)")
    eligible = sorted(t for t, s in summ.items() if s["eligible"])
    requires = [SURPRISE_ON_FINALIST] if any(s["surprise_pending"] for s in summ.values()) else []
    odd = sorted(t for t, s in summ.items() if s["regrow_odd"])
    if odd:   # [결정 P2] 연구원 확정(2026-12-14): 재실험 여부는 연구원이 사유와 함께 정한다
        requires.append(REGROW_RESULT_ODD)
        trace.append(f"다시 기른 결과가 깨끗한 MEETS가 아닌 처리 {odd}: 재실험(CONFIRM_ROUND) 여부를 연구원이 정한다"
                     f"(flag_acks {REGROW_RESULT_ODD})")
    if settings.max_runs is not None and budget_ok:
        # 처리마다 확정까지 더 필요한 충족 작기(서로 다른 작기). 새 조합은 필요 횟수 전부가 남아 있다
        need = next(iter(summ.values()))["required"] if summ else (m_req if settings.regrow_before_finalize
                                                                    else max(1, m_req - 1))
        short = [max(0, s["required"] - len(s["qualifying_rounds"])) for s in summ.values()
                 if not s["control"] and not s["blocked_reason"] and s["last"] != "FAILS"]
        closest = min(short + ([need] if remaining else []), default=None)
        left = settings.max_runs - runs_started
        if closest is None or closest > left:
            requires.append(BUDGET_CANNOT_QUALIFY)
            trace.append(f"남은 D 작기 {left}개로는 어떤 처리도 확정 자격에 닿지 못한다(가장 가까운 처리가 충족 작기 "
                         f"{closest}개 더 필요). CONTINUE에는 확인(flag_acks {BUDGET_CANNOT_QUALIFY})이 필요하다")
    return ComboStopEvaluation(recommendation=rec, reason_code=code, target_treatment=target, allowed_options=allowed,
                               eligible=eligible, incumbent_id=inc, settings=summ, rules=rules,
                               requires_ack=requires, trace=trace)
