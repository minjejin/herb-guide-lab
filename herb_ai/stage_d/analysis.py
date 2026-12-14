"""차수 판정(결정론, 판정 전용 측정 모형). 설계 docs/decisions/stage_d_design.md 4.3·8.1~8.4절.

- 실험 단위 = 선반×작기. 그 차수 단위만으로 측정 모형 M1(작기 + 선반 + 처리)을 가중 최소제곱으로 맞추고,
  분산(ω̂², ψ̂², σ̂_run²)은 호출하는 쪽이 넘긴 직전 합동값으로 고정한다(`stats.round_fit`). 대리 모델은 쓰지 않는다.
- 판정 구간: 늘 정확한 t(ν)(`stats.t_quantile_exact`)를 쓰고, 단위 구간과 식물 단위 구간(식물을 반복으로 센 C 방식,
  가반복)을 함께 계산해 **둘을 모두 덮는 구간**으로 판정한다. 중심이 같으면(균형 배치) 넓은 쪽 구간과 같다.
  - 강도비 I: 같은 차수 대조군 대비 log 강도 대비(작기 안 대비) → exp. 대조군의 강도비는 정의상 1이다.
  - 생체중 y: 처리 최소제곱 평균, 분산 = 모형 분산 + σ_run²/J_r, t(min(ν_ω, ν_run)).
  - 향 거리 d: 성분별 최소제곱 평균 조성과 목표의 Aitchison 거리. 성분별 평균을 (모형 분산 + σ_run²/J_r)와
    t(min(ν_ω, ν_run)) 척도로 2,000회(예시, 시드 고정) 뽑은 거리 표본의 97.5% 분위 q를 쓴다.
    상한 = max(q, d̂), 하한 = min(d̂, max(0, 2·d̂ − q))(기본 붓스트랩 하한). 거리는 노름이라 표본이 위로 치우치므로
    백분위 하한을 그대로 쓰면 거짓 FAILS가 명목보다 잦다(검토 stats-D-STAT-01).
  - 측정 모형의 계수 행렬 순위가 모자라면(예: 유든 차수에서 단위 하나 손실) 선반 효과를 이전 차수 합동 적합의
    추정값(분산 포함)을 사전 관측으로 더해 다시 맞춘다. 그래도 구간을 낼 수 없는 처리는 HOLD_MODEL로 보류한다.
- 비교: 같은 차수 처리 최소제곱 평균의 다변량 t 표본(척도 ν/χ²_ν를 결과에 공통으로, 결과 사이 상관 0)으로
  바람직도 D(같은 차수 대조군 기준)를 계산한다. P = P(ΔD > 0) + 0.5·P(ΔD = 0)(동률 표본은 반씩 센다. 두 처리
  모두 점수가 0이나 1로 잘린 표본은 어느 쪽도 낫지 않다)이고, P ≥ 0.9이고 E[ΔD] ≥ 0.02면 BETTER, P ≤ 0.1이면 WORSE,
  그 밖은 UNDETERMINED, 한쪽이라도 HELD면 HELD(문턱은 `StopRuleSpec` 예시값).
- 원장 채점은 `ledger.score`, 에이전트2 예상 채점은 C `score_expectations`를 처리별로 걸러 쓴다.
- 숫자 표 ID: `N:R{k}:{처리}:{지표}`, 효과 `EFF-D:R{k}:{처리}:{결과}`, 비교 `CMP-D:R{k}:{a}:{b}`.
- 2차 추정(`pooled_desirability`): 모든 차수 단위를 합친 M1 최소제곱 평균의 바람직도. 현 최적 강등·확정 후보 선택·
  E 인계에만 쓰고 차수 판정에는 쓰지 않는다.
결과 이름은 목적 양식의 목표 성분 ID와 FRESH_WEIGHT·INTENSITY·AROMA_DISTANCE·DESIRABILITY만 쓴다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round1 import Round1Design, Round1Report
from herb_ai.domain.round_d import (
    AROMA_DISTANCE, DESIRABILITY, FRESH_WEIGHT, INTENSITY, AcceptanceEntry, ArmRoundResult, Interval,
    LedgerPrediction, RoundComparison, RoundDesign, RoundEffect, RoundExpectation, RoundReport, StageDInput,
    SurrogateSnapshot, TreatmentRecord, UnitSummary, VarianceEstimate,
)
from herb_ai.stage_c.analysis import desirability, score_expectations
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d.layout import planned_counts
from herb_ai.stage_d.ledger import score as ledger_score
from herb_ai.stage_d.stats import (
    OlsFit, RoundFit, _unit_design, cholesky_jitter, contrast, fit_ols, round_fit, shelf_effects, t_quantile_exact,
)
from herb_ai.stage_d.surrogate import desirability_array, draw_coefficients, phi, point_z, sample_seed_rng

CONTROL_ID = "TRT001"            # 처리 등록부의 대조군 ID(설계 3.1절)
DOMINANCE_WARN = 0.5             # 예시: 대조군 거리에서 LOD_BOUND 성분 비중이 이보다 크면 경고(8.3절)
INTERACTION_Z = 1.959963984540054   # 상호작용 확인 표시 구간(정규 근사 95%, 표시만)
# 숫자 표 표시 자릿수(예시). 에이전트3 문장은 이 자릿수로 반올림한 값만 쓸 수 있다
DISPLAY_DIGITS = {"dist": 3, "fw": 1, "int": 3, "D": 3, "lnrr": 3, "p": 3, "dD": 3, "z": 2, "pct": 1}
PLANT_LEVEL_NOTE = ("식물 단위 구간은 식물을 반복으로 센 참고값이다(가반복). 판정에는 단위 구간과 식물 단위 구간을 "
                    "모두 덮는 구간을 쓴다")
_SAME_TOL = 1e-9
TIE_TOL = 1e-12                  # 바람직도 차이가 이 값 이하면 동률로 본다(부동소수 허용 오차)
TIE_NOTE_SHARE = 0.5             # 예시: 동률 표본 비율이 이보다 크거나 같으면 비교 추적에 경고를 단다


# ---------------------------------------------------------------- 작은 도구

def _targets(form: PurposeForm) -> dict[str, float]:
    """향 거리에 쓰는 목표 성분(목표 상대 조성 > 0, C `_aitchison`과 같은 범위)."""
    return {c.compound_id: float(c.target_pct) for c in form.target_aroma.compounds if c.target_pct > 0}


def _outcomes(form: PurposeForm) -> list[str]:
    return sorted(_targets(form)) + [FRESH_WEIGHT, INTENSITY]


class _Q:
    """t 분위수 캐시(정확한 t, 양측)."""

    def __init__(self, level: float):
        self.level = level
        self._c: dict[int, float] = {}

    def __call__(self, df: int) -> float:
        if df not in self._c:
            self._c[df] = t_quantile_exact(0.5 + self.level / 2.0, df)
        return self._c[df]


def _hull(unit: tuple[float, float] | None, plant: tuple[float, float] | None) -> tuple[float, float] | None:
    """판정 구간: 단위 구간이 있어야 하고, 식물 단위 구간이 있으면 둘을 모두 덮는다(넓은 쪽 이상)."""
    if unit is None:
        return None
    if plant is None:
        return unit
    return min(unit[0], plant[0]), max(unit[1], plant[1])


def _ls_vec(runs, shelves, arm: str, control_arm: str) -> dict[str, float]:
    """최소제곱 평균 대비(`stats.round_fit`과 같은 정의): 작기 평균 + 선반 평균 + 처리 효과."""
    c = {f"R:{r}": 1.0 / len(runs) for r in runs}
    c.update({f"SH:{s}": 1.0 / len(shelves) for s in shelves[1:]})
    if arm != control_arm:
        c[f"T:{arm}"] = 1.0
    return c


def _seed(d_input: StageDInput, *parts: int) -> np.random.Generator:
    return np.random.default_rng([int(d_input.seed), *[int(p) for p in parts]])


def _log_dist(logp: np.ndarray, log_target: np.ndarray) -> np.ndarray:
    """log 조성 표본 (n, K) → Aitchison 거리 (n,). d² = Σa² − (Σa)²/K, a = log p − log 목표."""
    a = logp - log_target
    K = a.shape[1]
    d2 = np.sum(a * a, axis=1) - np.sum(a, axis=1) ** 2 / K
    return np.sqrt(np.maximum(d2, 0.0))


def distance_interval(means, variances, df: int, log_target: np.ndarray, n: int, rng: np.random.Generator,
                      level: float) -> tuple[float, float]:
    """향 거리 판정 구간(설계 8.2절, 검토 stats-D-STAT-01). means·variances: 성분별 log 최소제곱 평균과 그 분산.

    성분별 평균을 다변량 t(df)로 n회 뽑아 거리 표본을 만들고, q = 그 거리의 (1 + level)/2 분위라 할 때
    상한 = max(q, d̂), 하한 = min(d̂, max(0, 2·d̂ − q))(기본 붓스트랩 하한)이다. d̂은 평균 조성의 거리(점추정)다.
    거리는 노름이라 추정값 주변 표본의 거리가 위로 치우친다(점추정 0이어도 표본 거리는 0보다 크다). 백분위 하한을
    그대로 쓰면 하한이 점추정과 참값보다 커져 거짓 FAILS가 명목보다 잦다. 기본 붓스트랩 하한은 그 치우침을 되돌리고
    점추정을 넘지 않는다. 상한은 백분위 그대로라 보수적이다(거짓 MEETS 쪽은 바꾸지 않는다)."""
    mu = np.asarray(means, dtype=float)
    x = _draw(mu, np.diag(np.maximum(np.asarray(variances, dtype=float), 0.0)), df, n, rng)
    d = _log_dist(x, log_target)
    dh = float(_log_dist(mu.reshape(1, -1), log_target)[0])
    hi = max(float(np.quantile(d, 0.5 + level / 2.0)), dh)
    lo = min(dh, max(0.0, 2.0 * dh - hi))
    return lo, hi


# ---------------------------------------------------------------- 식물 단위(가반복) 적합

@dataclass(frozen=True)
class _PlantFit:
    """식물을 반복으로 센 최소제곱(C 방식). 단위 안에서 설계가 같으므로 단위 평균에 가중치 m을 준 최소제곱과
    계수가 같고, 잔차 제곱합 = 단위 안 제곱합 Σ(m−1)s² + 가중 단위 잔차 제곱합, 자유도 = Σm − 모수 수다."""
    fit: OlsFit
    sigma2: float
    df: int
    runs: tuple[int, ...]
    shelves: tuple[str, ...]


def _plant_fit(us: list[UnitSummary], o: str, arm_of: dict[str, str], control_arm: str) -> _PlantFit | None:
    rows, cols, runs, shelves = _unit_design(us, o, lambda u: arm_of[u.treatment_id], control_arm)
    m = [max(u.m(o), 1) for u in us]
    fit = fit_ols(rows, cols, weights=m)
    if fit is None:
        return None
    within = sum((u.m(o) - 1) * u.within_var[o] for u in us if u.m(o) >= 2 and u.within_var.get(o) is not None)
    df = int(sum(m)) - len(cols)
    if df < 1:
        return None
    return _PlantFit(fit=fit, sigma2=(within + fit.rss) / df, df=df, runs=tuple(runs), shelves=tuple(shelves))


# ---------------------------------------------------------------- 블록(한 차수 자료) 판정

@dataclass(frozen=True)
class _Arm:
    arm_id: str
    treatment_id: str
    role: str


@dataclass
class _Block:
    round_no: int
    control_arm: str
    specs: list[_Arm]
    fit: RoundFit | None
    plant: dict[str, _PlantFit]
    results: dict[str, ArmRoundResult]              # arm_id → 결과
    effects: list[RoundEffect]
    draws: dict[str, dict[str, np.ndarray]]         # arm_id → {"logd", "y", "D"} (비교 표본)
    draw_df: int | None
    trace: list[str] = field(default_factory=list)


def _arm_counts(spec: _Arm, used: list[UnitSummary], expected: dict[tuple[int, str], str] | None,
                planned: dict[tuple[int, str], int], invalid_runs: set[int]) -> dict:
    mine = [u for u in used if u.treatment_id == spec.treatment_id]
    valid = [u for u in mine if u.y.get(FRESH_WEIGHT) is not None and u.n_gcms > 0]
    if expected is not None:
        keys = [k for k, a in expected.items() if a == spec.arm_id]
    else:
        keys = [(u.run_no, u.shelf_id) for u in mine]
    n_planned = sum(int(planned.get(k, 0)) for k in keys) if planned else sum(u.n_gcms_planned for u in mine)
    lock_valid = not any(k[0] in invalid_runs for k in keys)
    return {"units": mine, "valid": len(valid), "shelves": sorted({u.shelf_id for u in valid}),
            "n_gcms": sum(u.n_gcms for u in mine), "n_planned": int(n_planned), "lock_valid": lock_valid}


def _block(units: list[UnitSummary], variance: dict[str, VarianceEstimate], specs: list[_Arm], control_arm: str,
           form: PurposeForm, d_input: StageDInput, *, round_no: int, seed_key: int,
           expected: dict[tuple[int, str], str] | None, planned: dict[tuple[int, str], int],
           invalid_runs: Iterable[int] = (), reference_intensity: float | None = None,
           shelf_prior: dict[str, dict[str, tuple[float, float]]] | None = None) -> _Block:
    """한 차수 자료(유든·확인 차수, 또는 C 조건 하나의 교차 쌍)의 처리별 판정.
    shelf_prior: 이전 차수 합동 적합의 선반 효과(`stats.shelf_effects`). 순위가 모자랄 때만 쓴다."""
    invalid = {int(r) for r in invalid_runs}
    arm_of = {s.treatment_id: s.arm_id for s in specs}
    by_arm = {s.arm_id: s for s in specs}
    if control_arm not in by_arm or by_arm[control_arm].role != "CONTROL":
        raise ValueError("대조군 역할이 없다")
    used = [u for u in units if u.treatment_id in arm_of and u.run_no not in invalid]
    targets = _targets(form)
    tkeys = sorted(targets)
    outcomes = _outcomes(form)
    var_used = {o: variance[o] for o in outcomes if o in variance}
    trace = []
    missing_var = [o for o in outcomes if o not in variance]
    if missing_var:
        trace.append(f"합동 분산 추정이 없는 결과 {missing_var}: 그 지표는 판정할 수 없다")
    q = _Q(d_input.acceptance_ci)
    fit = None
    try:
        fit = (round_fit(used, var_used, arm_of, control_arm=control_arm, shelf_prior=shelf_prior)
               if used else None)
    except ValueError as e:
        trace.append(f"측정 모형을 맞추지 못했다: {e}")
    if fit is not None and fit.failed:
        trace.append(f"적합하지 못한 결과: {fit.failed}")
    if fit is not None and fit.shelf_prior_used:
        trace.append(f"선반 효과 사전으로 맞춘 결과(식물 단위 구간 없음): {fit.shelf_prior_used}")
    plant: dict[str, _PlantFit] = {}
    if fit is not None:
        for o in fit.outcomes:
            us = [u for u in used if u.y.get(o) is not None]
            pf = _plant_fit(us, o, arm_of, control_arm)
            if pf is not None:
                plant[o] = pf
    ofs = fit.outcomes if fit is not None else {}

    # ---- 처리별 지표 구간
    def contrast_iv(o, arm):
        """대조군 대비 log 대비: (Interval(판정 구간), 단위 구간, 식물 구간)."""
        of = ofs.get(o)
        if of is None or arm not in of.vs_control:
            return None, None, None
        est, var = of.vs_control[arm]
        se = math.sqrt(max(var, 0.0))
        unit = (est - q(of.df) * se, est + q(of.df) * se)
        pl = None
        pf = plant.get(o)
        if pf is not None and f"T:{arm}" in pf.fit.columns:
            pe, pse = contrast(pf.fit, {f"T:{arm}": 1.0}, var_scale=pf.sigma2)
            pl = (pe - q(pf.df) * pse, pe + q(pf.df) * pse)
        h = _hull(unit, pl)
        return Interval(mean=est, se=se, df=of.df, lo=h[0], hi=h[1]), unit, pl

    def ls_abs(o, arm):
        """절대 수준(log): 단위 (평균, 분산, 자유도)와 식물 (평균, 분산, 자유도)."""
        of = ofs.get(o)
        if of is None or arm not in of.ls_mean:
            return None, None
        u = of.ls_abs(arm)
        pl = None
        pf = plant.get(o)
        if pf is not None and (arm == control_arm or f"T:{arm}" in pf.fit.columns):
            pe, pse = contrast(pf.fit, _ls_vec(pf.runs, pf.shelves, arm, control_arm), var_scale=pf.sigma2)
            pl = (pe, pse * pse, pf.df)
        return u, pl

    def dist_iv(arm, idx):
        means_u, vars_u, dfs_u, means_p, vars_p, dfs_p = [], [], [], [], [], []
        for k in tkeys:
            u, pl = ls_abs(k, arm)
            if u is None:
                return None, None
            means_u.append(u[0]); vars_u.append(u[1]); dfs_u.append(u[2])
            if pl is not None:
                means_p.append(pl[0]); vars_p.append(pl[1]); dfs_p.append(pl[2])
        point = acc.aitchison({k: math.exp(m) for k, m in zip(tkeys, means_u)}, targets)
        if point is None:
            return None, None
        lt = np.log(np.array([targets[k] for k in tkeys]))
        n = d_input.acceptance_draws

        def mc(means, vs, df, part):
            return distance_interval(means, vs, df, lt, n, _seed(d_input, round_no, seed_key, 1, idx, part),
                                     d_input.acceptance_ci)

        unit = mc(means_u, vars_u, min(dfs_u), 0)
        pl = mc(means_p, vars_p, min(dfs_p), 1) if len(means_p) == len(tkeys) else None
        h = _hull(unit, pl)
        return Interval(mean=point, se=None, df=min(dfs_u), lo=h[0], hi=h[1]), pl

    raw: dict[str, dict] = {}
    for idx, s in enumerate(specs):
        cnt = _arm_counts(s, used, expected, planned, invalid)
        r = {"counts": cnt, "ls": {}, "cvc": {}, "plant": {}}
        for o in outcomes:
            u, pl = ls_abs(o, s.arm_id)
            if u is not None:
                se = math.sqrt(max(u[1], 0.0))
                r["ls"][o] = Interval(mean=u[0], se=se, df=u[2], lo=u[0] - q(u[2]) * se, hi=u[0] + q(u[2]) * se)
            if pl is not None:
                pse = math.sqrt(max(pl[1], 0.0))
                r["plant"][f"ls:{o}"] = [pl[0] - q(pl[2]) * pse, pl[0] + q(pl[2]) * pse]
            if s.arm_id != control_arm:
                iv, _, piv = contrast_iv(o, s.arm_id)
                if iv is not None:
                    r["cvc"][o] = iv
                if piv is not None:
                    r["plant"][f"vs_control:{o}"] = list(piv)
        # 생체중(원척도 g)
        u, pl = ls_abs(FRESH_WEIGHT, s.arm_id)
        fw = None
        if u is not None:
            se = math.sqrt(max(u[1], 0.0))
            unit = (u[0] - q(u[2]) * se, u[0] + q(u[2]) * se)
            plv = None
            if pl is not None:
                pse = math.sqrt(max(pl[1], 0.0))
                plv = (pl[0] - q(pl[2]) * pse, pl[0] + q(pl[2]) * pse)
                r["plant"]["fresh_weight_g"] = [math.exp(plv[0]), math.exp(plv[1])]
            h = _hull(unit, plv)
            fw = Interval(mean=math.exp(u[0]), se=se, df=u[2], lo=math.exp(h[0]), hi=math.exp(h[1]))
        r["fw"] = fw
        # 강도비(같은 차수 대조군 기준이면 대조군은 정의상 1)
        if d_input.intensity_reference == "SAME_ROUND_CONTROL" and s.arm_id == control_arm:
            r["int"] = acc.control_intensity()
        elif d_input.intensity_reference == "SAME_ROUND_CONTROL":
            iv = r["cvc"].get(INTENSITY)
            r["int"] = None if iv is None else Interval(mean=math.exp(iv.mean), se=iv.se, df=iv.df,
                                                        lo=math.exp(iv.lo), hi=math.exp(iv.hi))
            if f"vs_control:{INTENSITY}" in r["plant"]:
                lo, hi = r["plant"][f"vs_control:{INTENSITY}"]
                r["plant"]["intensity_ratio"] = [math.exp(lo), math.exp(hi)]
        else:
            if reference_intensity is None or not reference_intensity > 0:
                raise ValueError("강도 기준점이 기준 시료(REFERENCE_SAMPLE)인데 기준 시료 총함량이 없다(G0-6)")
            iv = r["ls"].get(INTENSITY)
            lr = math.log(reference_intensity)
            r["int"] = None
            if iv is not None:
                pl = r["plant"].get(f"ls:{INTENSITY}")
                lo, hi = _hull((iv.lo, iv.hi), pl)
                r["int"] = Interval(mean=math.exp(iv.mean - lr), se=iv.se, df=iv.df,
                                    lo=math.exp(lo - lr), hi=math.exp(hi - lr))
                if pl is not None:
                    r["plant"]["intensity_ratio"] = [math.exp(x - lr) for x in pl]
        r["dist"], dpl = dist_iv(s.arm_id, idx)
        if dpl is not None:
            r["plant"]["aroma_distance"] = list(dpl)
        raw[s.arm_id] = r

    # ---- 보류와 합격 판정
    holds = {}
    for s in specs:
        c = raw[s.arm_id]["counts"]
        holds[s.arm_id] = acc.hold_reason(c["valid"], c["shelves"], c["n_gcms"], c["n_planned"],
                                          d_input.min_sample_share, d_input.min_gcms_samples,
                                          lock_valid=c["lock_valid"])
        if holds[s.arm_id] is None:
            # 자료는 충분한데 측정 모형이 구간을 내지 못한 경우도 사유 코드를 남긴다(검토 stats-D-STAT-04)
            r = raw[s.arm_id]
            gone = [name for name, iv in (("aroma_distance", r["dist"]), ("fresh_weight", r["fw"]),
                                          ("intensity_ratio", r["int"]))
                    if iv is None or iv.lo is None or iv.hi is None]
            if gone:
                why = (f"적합 실패 {dict(sorted(fit.failed.items()))}" if fit is not None and fit.failed
                       else "측정 모형을 맞추지 못함" if fit is None else "합동 분산 또는 대조군 자료 없음")
                holds[s.arm_id] = f"HOLD_MODEL: 측정 모형으로 구간을 낼 수 없는 지표 {gone}({why})"
    if holds[control_arm]:
        for s in specs:
            if s.arm_id != control_arm:
                extra = "HOLD_CONTROL: 같은 차수 대조군이 판정 보류라 대조군 기준 지표를 판정할 수 없음"
                holds[s.arm_id] = f"{holds[s.arm_id]} / {extra}" if holds[s.arm_id] else extra
    status, atrace = {}, {}
    for s in specs:
        r = raw[s.arm_id]
        status[s.arm_id], atrace[s.arm_id] = acc.acceptance_status(r["dist"], r["fw"], r["int"], form.acceptance,
                                                                   holds[s.arm_id])

    # ---- 바람직도(점추정, 같은 차수 대조군 기준, C `desirability`와 같은 식)
    ctl = raw[control_arm]
    d_ctl = ctl["dist"].mean if ctl["dist"] else None
    y_ctl = ctl["fw"].mean if ctl["fw"] else None
    D = {}
    for s in specs:
        r = raw[s.arm_id]
        if status[s.arm_id] == "HELD" or r["dist"] is None or r["fw"] is None:
            D[s.arm_id] = None
        else:
            D[s.arm_id] = desirability(r["dist"].mean, d_ctl, r["fw"].mean, y_ctl, form, d_input)

    # ---- 대조군 대비 효과 판정(C 규칙: 핵심 효과 = 목표 성분 + 생체중)
    key_outcomes = tkeys + [FRESH_WEIGHT]
    results: dict[str, ArmRoundResult] = {}
    effects: list[RoundEffect] = []
    for s in specs:
        r = raw[s.arm_id]
        ej, etrace = None, []
        if s.arm_id != control_arm:
            if status[s.arm_id] == "HELD":
                ej = "UNDETERMINED"
                etrace.append("판정 보류(HELD)라 효과 판정은 UNDETERMINED")
            else:
                sig = [o for o in key_outcomes if o in r["cvc"] and (r["cvc"][o].lo > 0 or r["cvc"][o].hi < 0)]
                Dt, Dc = D[s.arm_id], D[control_arm]
                if not sig:
                    ej = "UNDETERMINED"
                    etrace.append("판정 구간이 0을 포함하지 않는 핵심 효과가 없음")
                elif Dt is None or Dc is None:
                    ej = "UNDETERMINED"
                    etrace.append("처리 또는 대조군의 바람직도를 계산할 수 없어 비교 불가")
                elif Dt > Dc:
                    ej = "POSITIVE"
                    etrace.append(f"유의한 효과 {sig}, 바람직도 {Dt:.3f} > 대조군 {Dc:.3f}")
                else:
                    ej = "NEGATIVE"
                    etrace.append(f"유의한 효과 {sig}, 바람직도가 대조군보다 높지 않음")
            for o in outcomes:
                iv = r["cvc"].get(o)
                held = status[s.arm_id] == "HELD" or iv is None
                pkey = f"vs_control:{o}"
                effects.append(RoundEffect(
                    effect_id=f"EFF-D:R{round_no}:{s.treatment_id}:{o}", treatment_id=s.treatment_id, outcome=o,
                    # 예상 방향 채점에도 쓰이므로 표시용 반올림은 number_table에서만 한다.
                    lnrr=None if held else iv.mean,
                    ci95=None if held else (iv.lo, iv.hi),
                    ci95_plant=(None if held or pkey not in r["plant"]
                                else tuple(r["plant"][pkey])),
                    df=None if held else iv.df))
        c = r["counts"]
        plant_level = dict(r["plant"])
        plant_level["note"] = PLANT_LEVEL_NOTE
        results[s.arm_id] = ArmRoundResult(
            arm_id=s.arm_id, treatment_id=s.treatment_id, role=s.role, units_valid=c["valid"], shelves=c["shelves"],
            n_gcms=c["n_gcms"], n_gcms_planned=c["n_planned"], ls=r["ls"], contrast_vs_control=r["cvc"],
            plant_level=plant_level, aroma_distance=r["dist"], fresh_weight=r["fw"], intensity_ratio=r["int"],
            desirability=D[s.arm_id], acceptance=status[s.arm_id], acceptance_trace=atrace[s.arm_id],
            effect_judgment=ej, effect_trace=etrace, hold_reason=holds[s.arm_id])

    # ---- 비교용 결합 표본(같은 차수 처리 최소제곱 평균, 모형 분산만)
    draws, ddf = {}, None
    if fit is not None and all(o in ofs for o in tkeys + [FRESH_WEIGHT]):
        ok_arms = [s.arm_id for s in specs if all(s.arm_id in ofs[o].ls_mean for o in tkeys + [FRESH_WEIGHT])]
        if control_arm in ok_arms:
            try:
                draws, ddf = _joint_draws(fit, ok_arms, tkeys + [FRESH_WEIGHT], control_arm, d_input.acceptance_draws,
                                          _seed(d_input, round_no, seed_key, 2), targets, form, d_input)
            except np.linalg.LinAlgError as e:
                trace.append(f"비교 표본을 뽑지 못했다(Cholesky 실패): {e}")
    return _Block(round_no=round_no, control_arm=control_arm, specs=specs, fit=fit, plant=plant, results=results,
                  effects=effects, draws=draws, draw_df=ddf, trace=trace)


def _draw(mean: np.ndarray, cov: np.ndarray, df: int, n: int, rng: np.random.Generator) -> np.ndarray:
    """다변량 t 표본(척도 ν/χ²_ν 공통). 특이 공분산은 jitter(`stats.cholesky_jitter`)."""
    L = cholesky_jitter(cov)
    x = rng.standard_normal((n, mean.shape[0])) @ L.T
    x *= np.sqrt(df / rng.chisquare(df, size=n))[:, None]
    return mean + x


def _joint_draws(fit: RoundFit, arms: list[str], outcomes: list[str], control_arm: str, n: int,
                 rng: np.random.Generator, targets: dict[str, float], form: PurposeForm, d_input: StageDInput
                 ) -> tuple[dict[str, dict[str, np.ndarray]], int]:
    """처리 최소제곱 평균의 결합 표본 → 처리별 {logd(log 거리), d, y(g), D}. 결과마다 처리 사이 공분산은
    (XᵀWX)⁻¹에서 오고, 결과 사이 상관은 0, 척도 ν/χ²_ν(ν = 결과별 ν_ω의 최솟값)는 결과에 공통이다(설계 8.3절)."""
    df = min(fit.outcomes[o].df for o in outcomes)
    scale = np.sqrt(df / rng.chisquare(df, size=n))
    per: dict[str, np.ndarray] = {}
    for o in sorted(outcomes):
        of = fit.outcomes[o]
        cols = list(of.fit.columns)
        C = np.array([[_ls_vec(of.runs, of.shelves, a, control_arm).get(c, 0.0) for c in cols] for a in arms])
        beta = np.array([of.fit.coef[c] for c in cols])
        mean = C @ beta
        cov = C @ of.fit.xtwx_inv @ C.T
        L = cholesky_jitter(cov)
        per[o] = mean + (rng.standard_normal((n, len(arms))) @ L.T) * scale[:, None]
    tk = sorted(targets)
    lt = np.log(np.array([targets[k] for k in tk]))
    out: dict[str, dict[str, np.ndarray]] = {}
    for i, a in enumerate(arms):
        logp = np.column_stack([per[k][:, i] for k in tk])
        d = _log_dist(logp, lt)
        out[a] = {"d": d, "y": np.exp(per[FRESH_WEIGHT][:, i])}
    kd, r = d_input.desirability["aroma_ref_multiple"], d_input.desirability["yield_ref_ratio"]
    w = form.objective_weights
    dc, yc = out[control_arm]["d"], out[control_arm]["y"]
    for a in arms:
        out[a]["D"] = desirability_array(out[a]["d"], dc, out[a]["y"], yc, form.yield_floor_g_per_plant, kd, r,
                                         w.aroma_proximity, w.yield_)
        with np.errstate(divide="ignore"):
            out[a]["logd"] = np.log(out[a]["d"]) - np.log(dc)
    return out, int(df)


def _compare(block: _Block, a_arm: str, b_arm: str, d_input: StageDInput, comparison_id: str) -> RoundComparison:
    """처리 a 대 b의 바람직도 비교(설계 8.3절). ΔD = D(a) − D(b), 같은 표본으로 짝짓는다."""
    ra, rb = block.results[a_arm], block.results[b_arm]
    st = d_input.stop
    base = {"comparison_id": comparison_id, "a_treatment": ra.treatment_id, "b_treatment": rb.treatment_id}
    if ra.acceptance == "HELD" or rb.acceptance == "HELD":
        held = [r.treatment_id for r in (ra, rb) if r.acceptance == "HELD"]
        return RoundComparison(**base, prob_a_better=None, mean_delta=None, result="HELD", draws=0,
                               trace=[f"판정 보류 처리 {held}가 있어 비교하지 않는다"])
    if a_arm not in block.draws or b_arm not in block.draws:
        return RoundComparison(**base, prob_a_better=None, mean_delta=None, result="HELD", draws=0,
                               trace=["비교 표본이 없다(측정 모형 적합 실패)"])
    return comparison_from_draws(base, block.draws[a_arm]["D"] - block.draws[b_arm]["D"], st, block.draw_df)


def comparison_from_draws(base: dict, dD: np.ndarray, st, draw_df) -> RoundComparison:
    """바람직도 차이 표본 ΔD = D(a) − D(b)(같은 표본끼리 짝지음)의 비교 규칙(설계 8.3절). `_compare`와 새 경로
    (`combo.compare_arms`)가 같이 쓴다. base: {comparison_id, a_treatment, b_treatment}, st: `StopRuleSpec`(예시 문턱)."""
    dD = np.asarray(dD, dtype=float)
    dD = dD[np.isfinite(dD)]
    if dD.size == 0:
        return RoundComparison(**base, prob_a_better=None, mean_delta=None, result="HELD", draws=0,
                               trace=["바람직도 표본이 정의되지 않는다(대조군 거리 0)"])
    # 동률(ΔD = 0, 두 처리 모두 점수가 0이나 1로 잘린 표본)은 어느 쪽도 낫지 않으므로 반씩 센다(검토 stats-D-STAT-05)
    tie = np.abs(dD) <= TIE_TOL
    p_tie = float(np.mean(tie))
    p = float(np.mean(dD > TIE_TOL)) + 0.5 * p_tie
    e = float(np.mean(dD))
    if p >= st.better_prob and e >= st.better_delta:
        res = "BETTER"
    elif p <= st.worse_prob:
        res = "WORSE"
    else:
        res = "UNDETERMINED"
    trace = [f"P = P(ΔD > 0) + 0.5·P(ΔD = 0) = {p:.4f}(동률 비율 {p_tie:.4f}), E[ΔD] = {e:.4f}; BETTER: P ≥ "
             f"{st.better_prob} 그리고 E ≥ {st.better_delta}, WORSE: P ≤ {st.worse_prob}(예시). 다변량 t(ν = "
             f"{draw_df}) {dD.size}회"]
    if p_tie >= TIE_NOTE_SHARE:
        trace.append(f"표본의 {p_tie:.0%}가 동률(두 처리 모두 바람직도 점수가 잘림)이라 비교 정보가 적다")
    return RoundComparison(**base, prob_a_better=p, mean_delta=e, result=res, draws=int(dD.size), trace=trace)


# ---------------------------------------------------------------- 8.1~8.4 차수 판정

def _arm_specs(design: RoundDesign) -> tuple[list[_Arm], str]:
    specs = []
    for a in design.arms:
        if a.treatment_id is None:
            raise ValueError(f"처리 ID가 없는 역할: {a.arm_id}")
        specs.append(_Arm(a.arm_id, a.treatment_id, a.role))
    ctl = [s for s in specs if s.role == "CONTROL"]
    if len(ctl) != 1:
        raise ValueError("차수 설계에는 대조군이 정확히 하나 있어야 한다")
    if len({s.treatment_id for s in specs}) != len(specs):
        raise ValueError("차수 설계에 같은 처리가 두 역할로 들어 있다")
    return specs, ctl[0].arm_id


def _comparison_pairs(specs: list[_Arm], control_arm: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(주 비교, 정보 비교). 현 최적이 있으면 후보 대 현 최적이 주 비교이고 현 최적 대 대조군은 정보용이다.
    현 최적이 대조군이면 후보 대 대조군이 주 비교다. 확인 차수는 확인 대상 대 대조군이 주 비교다."""
    inc = [s.arm_id for s in specs if s.role == "INCUMBENT"]
    cands = [s.arm_id for s in specs if s.role == "CANDIDATE"]
    cfm = [s.arm_id for s in specs if s.role == "CONFIRM_TARGET"]
    if inc:
        return [(c, inc[0]) for c in cands], [(inc[0], control_arm)]
    if cands:
        return [(c, control_arm) for c in cands], [(t, control_arm) for t in cfm]
    return [(t, control_arm) for t in cfm], []


def _changed_keys(rec: TreatmentRecord, ctl: TreatmentRecord, keys: Iterable[str]) -> list[str]:
    out = []
    for k in keys:
        a, b = rec.setpoints.get(k), ctl.setpoints.get(k)
        if a is None or b is None:
            continue
        if abs(a - b) > _SAME_TOL * max(1.0, abs(b)):
            out.append(k)
    return out


def interaction_check(block_results: dict[str, ArmRoundResult], specs: list[_Arm], registry: dict[str, TreatmentRecord],
                      control_id: str, additive_snap: SurrogateSnapshot | None, d_input: StageDInput) -> dict:
    """여러 요인을 함께 바꾼 첫 처리에서 관측 대비 − 가법 예측(설계 8.3절, 표시만).

    가법 예측 = 이번 차수 이전 자료로 맞춘 스냅숏(additive_snap)에서 상호작용 기저(`I:`)를 0으로 둔 예측이다.
    이전 자료에 여러 요인 조합이 없으면 상호작용 계수가 자료에 들어가지 않으므로 상호작용 항 없이 맞춘 모형의 예측과 같다.
    차이의 구간은 √(예측 sd² + 관측 se²)로 만든 정규 근사 95%이며 판정에 쓰지 않는다(STATUS L4)."""
    if additive_snap is None:
        return {"status": "SKIPPED", "reason": "가법 예측 스냅숏이 없다", "is_example": True}
    if additive_snap.status == "MODEL_FAILED":
        return {"status": "SKIPPED", "reason": "가법 예측 스냅숏이 MODEL_FAILED", "is_example": True}
    keys = [d["key"] for d in additive_snap.diagnostics.get("dims", [])]
    ctl = registry[control_id]
    target = None
    for s in specs:
        if s.role == "CONTROL":
            continue
        changed = _changed_keys(registry[s.treatment_id], ctl, keys)
        if len(changed) >= 2:
            target, changed_keys = s, changed
            break
    if target is None:
        return {"status": "SKIPPED", "reason": "여러 요인을 함께 바꾼 처리가 없다", "is_example": True}
    res = block_results[target.arm_id]
    if res.acceptance == "HELD":
        return {"status": "SKIPPED", "reason": f"{target.treatment_id}가 판정 보류(HELD)", "arm_id": target.arm_id,
                "treatment_id": target.treatment_id, "is_example": True}
    point = {k: registry[target.treatment_id].setpoints[k] for k in keys}
    z = point_z(additive_snap, point)
    try:
        coefs = draw_coefficients(additive_snap, sample_seed_rng(additive_snap), d_input.mc_variance_draws,
                                  d_input.mc_coef_draws)
    except (np.linalg.LinAlgError, ValueError) as e:
        return {"status": "SKIPPED", "reason": f"가법 예측 표본 실패: {e}", "is_example": True}
    rows = []
    for o in sorted(coefs):
        post = additive_snap.outcomes[o]
        P = phi(z.reshape(1, -1), len(z))[0]
        P = np.array([0.0 if b.startswith("I:") else v for b, v in zip(post.basis, P)])
        pred = coefs[o] @ P
        iv = res.contrast_vs_control.get(o)
        if iv is None:
            continue
        m, sd = float(np.mean(pred)), float(np.std(pred, ddof=1)) if pred.size > 1 else 0.0
        diff = iv.mean - m
        sdd = math.sqrt(sd ** 2 + (iv.se or 0.0) ** 2)
        rows.append({"outcome": o, "observed": iv.mean, "observed_se": iv.se, "additive_mean": m, "additive_sd": sd,
                     "difference": diff, "lo": diff - INTERACTION_Z * sdd, "hi": diff + INTERACTION_Z * sdd,
                     "z": diff / sdd if sdd > 0 else None})
    return {"status": "COMPUTED", "arm_id": target.arm_id, "treatment_id": target.treatment_id,
            "changed_keys": changed_keys, "model_version": additive_snap.model_version, "rows": rows,
            "note": "관측 대비 − 상호작용 항 없는 가법 예측(log 척도). 표시만 하고 판정에 쓰지 않는다",
            "is_example": True}


def _prior_shelf_effects(prior_units: list[UnitSummary], variance: dict[str, VarianceEstimate], form: PurposeForm,
                         control_id: str) -> dict[str, dict[str, tuple[float, float]]]:
    """이전 차수(C·이전 D) 단위 전체로 맞춘 합동 M1의 선반 효과(추정값, 분산). 차수 판정 적합의 순위가 모자랄
    때만 쓴다(`stats.round_fit`의 shelf_prior). 이전 단위가 없거나 맞출 수 없으면 빈 dict."""
    if not prior_units or control_id not in {u.treatment_id for u in prior_units}:
        return {}
    var_used = {o: variance[o] for o in _outcomes(form) if o in variance}
    try:
        fit = round_fit(prior_units, var_used, {u.treatment_id: u.treatment_id for u in prior_units},
                        control_arm=control_id)
    except ValueError:
        return {}
    return shelf_effects(fit)


def analyze_round(design: RoundDesign, units: Iterable[UnitSummary], variance: dict[str, VarianceEstimate],
                  registry: Iterable[TreatmentRecord], form: PurposeForm, d_input: StageDInput,
                  predictions: Iterable[LedgerPrediction], expectations: Iterable[RoundExpectation],
                  lod_bound: Iterable[str], additive_snap: SurrogateSnapshot | None, *,
                  data_lock_ids: Iterable[str] = (), ledger_check: dict | None = None,
                  invalid_lock_runs: Iterable[int] = (), current_target_review_id: str | None = None,
                  reference_intensity: float | None = None, control_id: str = CONTROL_ID) -> RoundReport:
    """차수 k 판정 보고서(설계 8.2·8.3절). units는 승인 잠금 사본의 단위 요약(이 차수 것만 쓴다),
    variance는 직전 합동 분산(고정), predictions는 그 DESIGN의 원장 예측, expectations는 등록한 에이전트2 예상이다.
    invalid_lock_runs: 잠금 승인이 유효하지 않은 작기(그 단위는 쓰지 않고 해당 처리는 HELD).
    각 단위의 처리 ID는 DESIGN 배치(작기·선반 → 역할 → 처리)와 같아야 한다(다르면 ValueError)."""
    k = design.round_no
    specs, control_arm = _arm_specs(design)
    reg = {t.treatment_id: t for t in registry}
    missing = sorted({s.treatment_id for s in specs} - set(reg))
    if missing:
        raise ValueError(f"등록부에 없는 처리: {missing}")
    if control_id not in reg or next(s for s in specs if s.arm_id == control_arm).treatment_id != control_id:
        raise ValueError(f"대조군 처리는 {control_id}여야 한다")
    by_arm = {s.arm_id: s for s in specs}
    expected = {}
    for r in design.runs:
        if r.round_no != k:
            raise ValueError(f"작기 {r.run_no}의 차수가 설계와 다르다")
        for shelf, arm in r.shelf_arms.items():
            if arm not in by_arm:
                raise ValueError(f"작기 {r.run_no} 선반 {shelf}: 설계에 없는 역할 {arm}")
            expected[(r.run_no, shelf)] = arm
    planned = planned_counts(design.sample_plan) if design.sample_plan.get("units") else {}
    # 단발 반복자에서도 현재 차수와 이전 차수의 선반 효과 사전을 모두 확보한다.
    units = list(units)
    us = [u for u in units if u.round_no == k and any(u.run_no == r.run_no for r in design.runs)]
    if len({(u.run_no, u.shelf_id) for u in us}) != len(us):
        raise ValueError("작기·선반 실험 단위 중복")
    for u in us:
        arm = expected.get((u.run_no, u.shelf_id))
        if arm is None or by_arm[arm].treatment_id != u.treatment_id:
            raise ValueError(f"작기 {u.run_no} 선반 {u.shelf_id}: 단위 처리 {u.treatment_id}가 설계 배치와 다르다")
    us = sorted(us, key=lambda u: (u.run_no, u.shelf_id))
    shelf_prior = _prior_shelf_effects([u for u in units if 1 <= u.round_no < k], variance, form, control_id)
    block = _block(us, variance, specs, control_arm, form, d_input, round_no=k, seed_key=0, expected=expected,
                   planned=planned, invalid_runs=invalid_lock_runs, reference_intensity=reference_intensity,
                   shelf_prior=shelf_prior)
    res = block.results

    # 비교
    primary, info = _comparison_pairs(specs, control_arm)
    comps = [_compare(block, a, b, d_input, f"CMP-D:R{k}:{by_arm[a].treatment_id}:{by_arm[b].treatment_id}")
             for a, b in primary + info]
    prim_c = comps[:len(primary)]
    improved = any(c.result == "BETTER" and res[a].acceptance not in ("FAILS", "HELD")
                   for c, (a, _) in zip(prim_c, primary) if by_arm[a].role == "CANDIDATE")
    outcome = "IMPROVED" if improved else ("HELD" if any(c.result == "HELD" for c in prim_c) else "NOT_IMPROVED")

    # 원장 채점(같은 차수 대조군 대비 Δlog와 바람직도)
    arm_of_tid = {s.treatment_id: s.arm_id for s in specs}
    ctl_d = res[control_arm].aroma_distance
    metrics_ok = set(_outcomes(form)) | {AROMA_DISTANCE, DESIRABILITY}
    scoring = []
    for p in sorted(predictions, key=lambda p: p.prediction_id):
        if p.design_id != design.design_id:
            raise ValueError(f"예측 {p.prediction_id}는 이 설계({design.design_id})의 것이 아니다")
        arm = arm_of_tid.get(p.treatment_id)
        if arm is None or arm == control_arm:
            raise ValueError(f"예측 {p.prediction_id}의 처리 {p.treatment_id}가 이 차수의 비대조군 처리가 아니다")
        if p.metric not in metrics_ok:
            raise ValueError(f"알 수 없는 예측 지표: {p.metric}")
        r = res[arm]
        obs, se = None, None
        if r.acceptance != "HELD":
            if p.metric == AROMA_DISTANCE:
                if (r.aroma_distance is not None and r.aroma_distance.mean > 0
                        and ctl_d is not None and ctl_d.mean > 0):
                    obs = math.log(r.aroma_distance.mean) - math.log(ctl_d.mean)
                    dr = block.draws.get(arm, {}).get("logd")
                    se = float(np.std(dr[np.isfinite(dr)], ddof=1)) if dr is not None else None
            elif p.metric == DESIRABILITY:
                if r.desirability is not None:
                    obs = r.desirability
                    dr = block.draws.get(arm, {}).get("D")
                    se = float(np.std(dr[np.isfinite(dr)], ddof=1)) if dr is not None else None
            elif p.metric in r.contrast_vs_control:
                iv = r.contrast_vs_control[p.metric]
                obs, se = iv.mean, iv.se
        scoring.append(ledger_score(p, obs, se, d_input.stop.surprise_z,
                                    current_target_review_id=current_target_review_id))

    # 에이전트2 예상 채점(처리별, REGISTERED만, C `score_expectations`)
    exps = list(expectations)
    eff_by_tid: dict[str, list[RoundEffect]] = {}
    for e in block.effects:
        eff_by_tid.setdefault(e.treatment_id, []).append(e)
    exp_rows = []
    for s in specs:
        if s.role == "CONTROL":
            continue
        mine = [e for e in exps if e.treatment_id == s.treatment_id]
        reg_x = [e for e in mine if e.status == "REGISTERED"]
        for row in score_expectations(reg_x, eff_by_tid.get(s.treatment_id, [])):
            exp_rows.append({**row, "treatment_id": s.treatment_id, "arm_id": s.arm_id})
        for e in mine:
            if e.status != "REGISTERED":
                exp_rows.append({"expectation_id": e.expectation_id, "source": e.source, "outcome": e.outcome,
                                 "treatment_id": s.treatment_id, "arm_id": s.arm_id,
                                 "result": e.status or "NOT_REGISTERED"})
    known = {s.treatment_id for s in specs}
    for e in exps:
        if e.treatment_id not in known:
            exp_rows.append({"expectation_id": e.expectation_id, "source": e.source, "outcome": e.outcome,
                             "treatment_id": e.treatment_id, "arm_id": e.arm_id, "result": "NOT_IN_ROUND"})

    inter = interaction_check(res, specs, reg, control_id, additive_snap, d_input)

    # 거리 지배 진단(대조군 조성에서 LOD_BOUND 성분의 clr 제곱차 비중)
    targets = _targets(form)
    ctl_ls = res[control_arm].ls
    dom = None
    if all(k_ in ctl_ls for k_ in targets):
        dom = acc.distance_dominance({k_: math.exp(ctl_ls[k_].mean) for k_ in targets}, targets, set(lod_bound))

    warnings = list(block.trace)
    held = [f"{r.treatment_id}({r.hold_reason})" for r in res.values() if r.acceptance == "HELD"]
    if held:
        warnings.append(f"판정 보류 처리: {held}")
    if dom is not None and dom > DOMINANCE_WARN:
        warnings.append(f"대조군 향 거리의 {dom:.0%}가 검출 한계에 묶인 성분에서 나온다(> {DOMINANCE_WARN:.0%}, 예시)")
    if ledger_check is not None and not ledger_check.get("ok", False):
        warnings.append(f"원장 검증 실패: {ledger_check.get('problems')}")
    if any(c.result == "HELD" for c in comps):
        warnings.append("HELD 비교는 정체로 세지 않는다(정지 규칙 8.6절)")
    warnings.append(PLANT_LEVEL_NOTE)
    st = d_input.stop
    intensity_basis = ("같은 차수 대조군 대비(대조군 1)" if d_input.intensity_reference == "SAME_ROUND_CONTROL"
                       else "기준 시료 대비")
    method = [
        "실험 단위 = 선반×작기. 측정 모형 M1(작기 + 선반 + 처리)을 그 차수 단위만으로 가중 최소제곱(가중치 1/(ω̂² + ψ̂²/m))",
        "분산(ω̂², ψ̂², σ̂_run²)은 직전 합동값으로 고정. t 분위수는 정확한 t(ν)",
        f"판정 구간: 양측 {100 * d_input.acceptance_ci:g}%, 단위 구간과 식물 단위 구간을 모두 덮는 구간",
        f"강도비 = {intensity_basis}, 생체중 = 최소제곱 평균(분산 + σ_run²/J), "
        f"향 거리 = 성분별 최소제곱 평균 조성의 Aitchison 거리(몬테카를로 {d_input.acceptance_draws}회, 예시. "
        f"상한 = max(점추정, 표본 거리 {(1 + d_input.acceptance_ci) * 50:g}% 분위), "
        "하한 = max(0, 2·점추정 − 상한))",
        "계수 행렬 순위가 모자라면 선반 효과를 이전 차수 합동 추정값으로 고정해 다시 맞추고, 그래도 구간이 없으면 "
        "HOLD_MODEL로 보류",
        f"비교: 다변량 t 표본 바람직도, P = P(ΔD > 0) + 0.5·P(ΔD = 0), BETTER = P ≥ {st.better_prob} 그리고 "
        f"E[ΔD] ≥ {st.better_delta}, WORSE = P ≤ {st.worse_prob}(예시)",
        f"바람직도 기준점: 향 점수 0 = 대조군 거리 × {d_input.desirability['aroma_ref_multiple']}, "
        f"수량 점수 1 = 대조군 × {d_input.desirability['yield_ref_ratio']}(예시)",
        "대리 모델은 판정에 쓰지 않는다(원장 채점과 상호작용 확인 표시에만 예측을 쓴다)",
    ]
    return RoundReport(
        report_id=f"RPT-R{k}-001", round_no=k, design_id=design.design_id, units=us, variance=dict(variance),
        arms=[res[s.arm_id] for s in specs], effects=block.effects, comparison=comps, round_outcome=outcome,
        ledger_scoring=scoring, expectation_scoring=exp_rows, interaction_check=inter, distance_dominance=dom,
        data_lock_ids=list(data_lock_ids), ledger_check=dict(ledger_check or {}), warnings=warnings,
        method_trace=method)


def acceptance_entries(report: RoundReport, design: RoundDesign, registry: Iterable[TreatmentRecord], *,
                       frozen_in_review_id: str | None = None,
                       lock_review_ids: Iterable[str] = ()) -> list[AcceptanceEntry]:
    """INTERPRETATION v(k) 승인과 함께 동결할 판정 이력 항목(처리마다 1개).
    comparison은 그 처리가 a인 비교(여럿이면 b가 대조군이 아닌 것), preregistered는 INC·확인 대상(새 경로는
    확정 후보 다시 재배 REGROW도)이면 True다. 새 경로(설계 kind COMBO_RUN)는 그 처리의 원장 예측이 설계에 실제로 있을
    때만 True다(예측 없는 다시 재배를 "미리 등록"으로 세지 않는다).
    surprise는 그 처리의 원장 채점에 SURPRISE가 있으면 True다."""
    reg = {t.treatment_id: t for t in registry}
    ctl = {a.treatment_id for a in report.arms if a.role == "CONTROL"}
    locks = list(lock_review_ids)
    predicted = {p.treatment_id for p in design.predictions}
    out = []
    for a in report.arms:
        if a.treatment_id not in reg:
            raise ValueError(f"등록부에 없는 처리: {a.treatment_id}")
        mine = sorted((c for c in report.comparison if c.a_treatment == a.treatment_id),
                      key=lambda c: (c.b_treatment in ctl, c.comparison_id))
        surprise = any(s.get("grade") == "SURPRISE" for s in report.ledger_scoring
                       if s.get("treatment_id") == a.treatment_id)
        out.append(AcceptanceEntry(
            treatment_id=a.treatment_id, setting_key=reg[a.treatment_id].setting_key, round_no=report.round_no,
            role=a.role, status=a.acceptance, comparison=mine[0].result if mine else None,
            preregistered=a.role in ("INCUMBENT", "CONFIRM_TARGET", "REGROW") and (
                design.kind != "COMBO_RUN" or a.treatment_id in predicted), surprise=surprise,
            counts_toward_meeting=True, lock_review_ids=locks, frozen_in_review_id=frozen_in_review_id))
    return out


# ---------------------------------------------------------------- 4.3 C 1차수 소급 판정

def retro_round1(c_design: Round1Design, c_units: Iterable[UnitSummary], variance: dict[str, VarianceEstimate],
                 registry: Iterable[TreatmentRecord], form: PurposeForm, d_input: StageDInput, *,
                 g0_4_passed: bool, lock_review_ids: dict[int, str] | None = None,
                 planned: dict[tuple[int, str], int] | None = None, c_report: Round1Report | None = None,
                 frozen_in_review_id: str | None = None, invalid_lock_runs: Iterable[int] = (),
                 control_id: str = CONTROL_ID) -> tuple[list[AcceptanceEntry], dict]:
    """C 1차수 소급 판정(설계 4.3절). D와 같은 함수(단위 분석·합격 판정)를 C 잠금 사본에 적용한다.

    - 조건마다 그 교차 쌍(2작기)을 한 차수 자료로 보고 처리 대 대조군을 판정한다(비교 CMP-D:R1:{처리}:{대조군}).
    - 대조군은 C의 모든 작기로 판정한다.
    - counts_toward_meeting = g0_4_passed(측정 절차서·재배 일수·탱크가 C와 D에서 같을 때만 충족 차수로 센다).
    - C INTERPRETATION v1의 결론(식물 단위)은 고치지 않는다. c_report가 있으면 C에서 유의했던 효과의 단위 구간이
      0을 포함하는지 보고 PLANT_LEVEL_DEPENDENT 재료(조건 → 결과 목록)를 돌려준다.
    돌려주는 값: (판정 이력 항목 목록, 상세 {"arms": {처리 ID: ArmRoundResult}, "comparison": [RoundComparison],
    "effects": [RoundEffect], "condition_treatments": {조건: 처리 ID}, "desirability": {처리 ID: D},
    "plant_level_dependent": {조건: [결과]}, "g0_4_passed", "trace"})."""
    reg = {t.treatment_id: t for t in registry}
    if control_id not in reg:
        raise ValueError(f"등록부에 대조군 {control_id}가 없다")
    by_cond = {t.c_condition_id: t.treatment_id for t in reg.values() if t.c_condition_id}
    units = [u for u in c_units if u.round_no == 1]
    locks = dict(lock_review_ids or {})
    entries, arms, comps, effects, Dmap, pld, trace = [], {}, [], [], {}, {}, []
    trace.append("C 1차수 소급 판정: 조건마다 교차 쌍 2작기를 한 차수 자료로, 대조군은 C 모든 작기로 판정(설계 4.3절)")
    if not g0_4_passed:
        trace.append("G0-4 실패: C 판정을 충족 차수로 세지 않는다(표시)")
    cond_tid = {}
    for c in c_design.conditions:
        if c.condition_id not in by_cond:
            raise ValueError(f"등록부에 C 조건 {c.condition_id}의 처리가 없다")
        cond_tid[c.condition_id] = by_cond[c.condition_id]
    expected_all, plan_all = {}, {}
    for r in c_design.runs:
        expected_all[(r.run_no, r.treatment_shelf)] = f"R1-{r.condition_id}"
        expected_all[(r.run_no, r.control_shelf)] = "R1-CTL"
    plan_all = dict(planned) if planned else {(u.run_no, u.shelf_id): u.n_gcms_planned for u in units}
    for u in units:
        arm = expected_all.get((u.run_no, u.shelf_id))
        want = control_id if arm == "R1-CTL" else (cond_tid.get(arm[3:]) if arm else None)
        if want is None or want != u.treatment_id:
            raise ValueError(f"C 작기 {u.run_no} 선반 {u.shelf_id}: 단위 처리 {u.treatment_id}가 C 배치와 다르다")
    invalid = list(invalid_lock_runs)
    # 대조군: C 모든 작기
    specs_all = [_Arm("R1-CTL", control_id, "CONTROL")] + [
        _Arm(f"R1-{cid}", tid, "CANDIDATE") for cid, tid in cond_tid.items()]
    ball = _block(units, variance, specs_all, "R1-CTL", form, d_input, round_no=1, seed_key=0,
                  expected=expected_all, planned=plan_all, invalid_runs=invalid)
    rc = ball.results["R1-CTL"]
    arms[control_id] = rc
    Dmap[control_id] = rc.desirability
    trace += ball.trace
    ctl_runs = sorted({r.run_no for r in c_design.runs})
    entries.append(AcceptanceEntry(
        treatment_id=control_id, setting_key=reg[control_id].setting_key, round_no=1, role="CONTROL",
        status=rc.acceptance, comparison=None, preregistered=False, surprise=False,
        counts_toward_meeting=bool(g0_4_passed), lock_review_ids=[locks[r] for r in ctl_runs if r in locks],
        frozen_in_review_id=frozen_in_review_id))
    c_sig = {}
    if c_report is not None:
        for cr in c_report.results:
            c_sig[cr.condition_id] = [e.outcome for e in cr.effects if e.ci95 and (e.ci95[0] > 0 or e.ci95[1] < 0)]
    q = _Q(d_input.acceptance_ci)
    for i, c in enumerate(c_design.conditions, start=1):
        tid = cond_tid[c.condition_id]
        runs = sorted(r.run_no for r in c_design.runs if r.condition_id == c.condition_id)
        exp_c = {k: a for k, a in expected_all.items() if k[0] in runs}
        arm_id = f"R1-{c.condition_id}"
        specs = [_Arm("R1-CTL", control_id, "CONTROL"), _Arm(arm_id, tid, "CANDIDATE")]
        b = _block([u for u in units if u.run_no in runs], variance, specs, "R1-CTL", form, d_input, round_no=1,
                   seed_key=i, expected=exp_c, planned=plan_all, invalid_runs=invalid)
        r = b.results[arm_id]
        cmp_ = _compare(b, arm_id, "R1-CTL", d_input, f"CMP-D:R1:{tid}:{control_id}")
        arms[tid], Dmap[tid] = r, r.desirability
        comps.append(cmp_)
        effects += b.effects
        trace += [f"{c.condition_id}: {t}" for t in b.trace]
        sig = c_sig.get(c.condition_id, [])
        dep = []
        for o in sig:
            iv = r.contrast_vs_control.get(o)
            if iv is None or iv.se is None or iv.df is None:
                dep.append(o)
                continue
            lo, hi = iv.mean - q(iv.df) * iv.se, iv.mean + q(iv.df) * iv.se
            if lo <= 0 <= hi:
                dep.append(o)
        if dep:
            pld[c.condition_id] = dep
        entries.append(AcceptanceEntry(
            treatment_id=tid, setting_key=reg[tid].setting_key, round_no=1, role="C_CONDITION",
            status=r.acceptance, comparison=cmp_.result, preregistered=False, surprise=False,
            counts_toward_meeting=bool(g0_4_passed), lock_review_ids=[locks[x] for x in runs if x in locks],
            frozen_in_review_id=frozen_in_review_id))
    return entries, {"arms": arms, "comparison": comps, "effects": effects, "condition_treatments": cond_tid,
                     "desirability": Dmap, "plant_level_dependent": pld, "g0_4_passed": bool(g0_4_passed),
                     "trace": trace}


# ---------------------------------------------------------------- 2차 추정

def pooled_desirability(units: Iterable[UnitSummary], variance: dict[str, VarianceEstimate], form: PurposeForm,
                        d_input: StageDInput, *, control_id: str = CONTROL_ID, draws: int = 0) -> dict[str, dict]:
    """2차 추정(설계 8.3절): C·D 모든 차수 단위를 합친 M1 최소제곱 평균으로 처리마다 향 거리·생체중·강도비·바람직도
    (합동 대조군 기준)를 낸다. 현 최적 강등(4.4절), 확정 후보 사이 선택, E 인계에만 쓰고 차수 판정에는 쓰지 않는다.
    draws > 0이면 결합 표본으로 바람직도 95% 구간(D_lo, D_hi)도 낸다(시드 고정).
    돌려주는 값: {처리 ID: {"D", "D_lo", "D_hi", "distance", "fresh_weight_g", "intensity_ratio", "n_units"}}."""
    units = [u for u in units if u.round_no >= 1]
    tids = sorted({u.treatment_id for u in units})
    if control_id not in tids:
        raise ValueError("합동 추정 단위에 대조군이 없다")
    targets = _targets(form)
    tk = sorted(targets)
    outs = _outcomes(form)
    var_used = {o: variance[o] for o in outs if o in variance}
    fit = round_fit(units, var_used, {t: t for t in tids}, control_arm=control_id)
    of = fit.outcomes

    def point(t):
        dist = None
        if all(k in of and t in of[k].ls_mean for k in tk):
            dist = acc.aitchison({k: math.exp(of[k].ls_mean[t]) for k in tk}, targets)
        fw = math.exp(of[FRESH_WEIGHT].ls_mean[t]) if FRESH_WEIGHT in of and t in of[FRESH_WEIGHT].ls_mean else None
        inten = None
        if INTENSITY in of and t in of[INTENSITY].ls_mean:
            inten = math.exp(of[INTENSITY].ls_mean[t] - of[INTENSITY].ls_mean[control_id])
        return dist, fw, inten

    pts = {t: point(t) for t in tids}
    dc, yc, _ = pts[control_id]
    out = {}
    for t in tids:
        d, y, inten = pts[t]
        out[t] = {"D": desirability(d, dc, y, yc, form, d_input), "D_lo": None, "D_hi": None, "distance": d,
                  "fresh_weight_g": y, "intensity_ratio": inten,
                  "n_units": sum(1 for u in units if u.treatment_id == t)}
    if draws > 0 and all(k in of for k in tk + [FRESH_WEIGHT]):
        ok = [t for t in tids if all(t in of[o].ls_mean for o in tk + [FRESH_WEIGHT])]
        if control_id in ok:
            try:
                dr, _ = _joint_draws(fit, ok, tk + [FRESH_WEIGHT], control_id, int(draws),
                                     _seed(d_input, 0, 3), targets, form, d_input)
                for t in ok:
                    x = dr[t]["D"][np.isfinite(dr[t]["D"])]
                    if x.size:
                        lo, hi = np.quantile(x, [0.025, 0.975])
                        out[t]["D_lo"], out[t]["D_hi"] = float(lo), float(hi)
            except np.linalg.LinAlgError:
                pass
    return out


# ---------------------------------------------------------------- 숫자 표

def _display(v: float, digits: int, side: str | None = None) -> float:
    """표시 자릿수로 줄인 값. 점추정은 가장 가깝게 반올림하고, 구간 끝값은 바깥쪽으로 반올림한다
    (하한은 내림, 상한은 올림). 그래서 기준을 넘지 못한 끝값이 표시에서 기준값과 같아 보이지 않는다
    (예: 하한 39.97 g → 39.9, 검토 stats-D-STAT-06). 곱한 값의 부동소수 잡음은 9자리에서 지운다."""
    if side is None:
        return round(v, digits)
    scale = 10 ** digits
    x = round(v * scale, 9)
    return (math.floor(x) if side == "lo" else math.ceil(x)) / scale


def number_table(report: RoundReport | dict) -> dict[str, float]:
    """에이전트3 숫자 표(설계 8.3절): ID `N:R{k}:{처리}:{지표}` → 표시 자릿수(DISPLAY_DIGITS, 예시)로 줄인 값.
    점추정은 가장 가깝게 반올림하고, 구간 끝값(_lo·_hi)은 바깥쪽으로 반올림한다(`_display`).
    지표: dist·dist_lo·dist_hi(향 거리), fw·fw_lo·fw_hi(생체중 g), int·int_lo·int_hi(강도비), D(바람직도),
    lnrr_{결과}·lnrr_{결과}_lo·lnrr_{결과}_hi(효과), p_better_{b}·dD_{b}(비교, a 처리 행), z_{지표}(원장 z),
    expected_pct_{예상 ID}·observed_pct_{예상 ID}·abs_error_pct_{예상 ID}(에이전트2 예상 채점)."""
    r = report if isinstance(report, RoundReport) else RoundReport.model_validate(report)
    k = r.round_no
    out: dict[str, float] = {}

    def put(tid, metric, v, kind, side=None):
        if v is None or not math.isfinite(float(v)):
            return
        out[f"N:R{k}:{tid}:{metric}"] = _display(float(v), DISPLAY_DIGITS[kind], side)

    for a in r.arms:
        for name, iv, kind in (("dist", a.aroma_distance, "dist"), ("fw", a.fresh_weight, "fw"),
                               ("int", a.intensity_ratio, "int")):
            if iv is not None:
                put(a.treatment_id, name, iv.mean, kind)
                put(a.treatment_id, f"{name}_lo", iv.lo, kind, "lo")
                put(a.treatment_id, f"{name}_hi", iv.hi, kind, "hi")
        put(a.treatment_id, "D", a.desirability, "D")
    for e in r.effects:
        put(e.treatment_id, f"lnrr_{e.outcome}", e.lnrr, "lnrr")
        if e.ci95 is not None:
            put(e.treatment_id, f"lnrr_{e.outcome}_lo", e.ci95[0], "lnrr", "lo")
            put(e.treatment_id, f"lnrr_{e.outcome}_hi", e.ci95[1], "lnrr", "hi")
    for c in r.comparison:
        put(c.a_treatment, f"p_better_{c.b_treatment}", c.prob_a_better, "p")
        put(c.a_treatment, f"dD_{c.b_treatment}", c.mean_delta, "dD")
    for s in r.ledger_scoring:
        if s.get("z") is not None:
            put(s["treatment_id"], f"z_{s['metric']}", s["z"], "z")
    for s in r.expectation_scoring:
        for field in ("expected_pct", "observed_pct", "abs_error_pct"):
            if s.get(field) is not None:
                put(s["treatment_id"], f"{field}_{s['expectation_id']}", s[field], "pct")
    return dict(sorted(out.items()))
