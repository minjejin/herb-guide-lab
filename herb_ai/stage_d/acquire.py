"""D 단계 후보 채점·선택(결정론). 설계 docs/decisions/stage_d_design.md 6장.

- 채점(6.3): 격자 점마다 같은 사후 표본(스냅숏 시드)으로 지표를 계산한다.
      F_s(x) = 1[d_s ≤ 상한]·1[y_s ≥ 하한]·1[I_s ≥ 비율],  p_meet = mean_s F_s(x)    (결합 확률, 독립 곱이 아니다)
      Δ_s(x) = D_s(x) − D_s(x_INC)                                                  (같은 표본의 현 최적과 짝지음)
      cEI = mean_s[max(0, Δ_s)·F_s],  개선 평균 = mean_s Δ_s,  P(Δ > 0.02)
  D 평균·10%·90% 분위, 지표별 평균과 80% 구간, 최대 log 사후 sd, e(x), 바뀐 요인 수, 플래그를 남긴다.
  격자는 4,096점 단위로 나눠 numpy로 계산한다.
- 선택(6.4): 현 최적이 CONFIRMABLE이면 EXPLOIT(p_meet ≥ 0.3 가운데 cEI 최대), 아니면 FEASIBILITY_SEEK(p_meet 최대,
  0.01 안이면 cEI 큰 쪽). 동률(1e-6)은 e(x) 작은 점 → 바뀐 요인 수 적은 점 → 설정값 사전순. 보수 모드에서는
  최대 log 사후 sd > 0.30인 점을 버리고 신뢰 영역 반경을 이번 선택에 한해 절반으로 줄인다.
- 플래그(6.5)는 순위와 판정을 바꾸지 않는다. CR-EXTRAP·SENSITIVE_CHOICE는 CONTINUE 때 연구원 확인이 필요하다.
- 후보 설명(`rationale_template`)은 Python이 만든 결정론 문장이다. LLM은 수준·획득값·범위·칸 배분을 만들지 않는다.
수치 기준(0.3, 0.01, 1e-6, 0.30, 0.05, 0.25, 검출 한계 × 3 등)은 모두 예시값이고, 입력 `StageDInput`에서 받는 것은
거기서 읽는다. `herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Iterable

import numpy as np

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round_d import (
    CandidateScore, SearchSpace, StageDInput, StopRuleSpec, SurrogateSnapshot, TrustRegionSpec, VarianceEstimate,
)
from herb_ai.stage_d import space as sp
from herb_ai.stage_d.stats import t_quantile_exact
from herb_ai.stage_d.surrogate import (
    BELIEVER_UNITS, UndefinedAromaScore, condition_on, draw_coefficients, metrics_from, phi, point_z, predict_metrics, refit,
    sample_seed_rng, typical_m,
)

CHUNK = 4096                      # 격자 벡터 계산 단위(점 수)
TIE = 1e-6                        # 예시: 동률 허용 오차
NEAR_P = 0.01                     # 예시: FEASIBILITY_SEEK에서 p_meet 차이가 이 안이면 cEI로 고른다
MEAS_LOD_MULTIPLE = 3.0           # 예시: CR-MEAS = 목표 성분 예측 상대 조성 < 검출 한계 × 3
BOUNDARY_FRAC = 0.05              # 예시: CR-BOUNDARY = 허용 범위 경계 5% 안
AROMA_INSENSITIVE_RATIO = 0.25    # 예시: 향 점수 평균의 폭 < 0.25 × 수량 점수 평균의 폭이면 AROMA_SCORE_INSENSITIVE
FLAGS_REQUIRE_ACK = ("CR-EXTRAP", "SENSITIVE_CHOICE")   # CONTINUE 때 연구원 확인(flag_acks)이 필요한 플래그
MODES = ("EXPLOIT", "FEASIBILITY_SEEK")
_DELTA_EPS = 1e-12                # 바람직도 차이의 부동소수 잡음 문턱


# ---------------------------------------------------------------- 공통

def base_setpoints(space: SearchSpace) -> dict[str, float]:
    """0차수 설정값 전체(고정 설정값 + 탐색 차원의 대조군 값)."""
    return {**{k: float(v) for k, v in space.fixed_setpoints.items()},
            **{d.setpoint_key: float(d.control_value) for d in space.dimensions}}


def _check_space(snap: SurrogateSnapshot, space: SearchSpace) -> None:
    dims = snap.diagnostics.get("dims", [])
    got = [(d.setpoint_key, d.control_value, d.width) for d in space.dimensions]
    want = [(d["key"], d["control_value"], d["width"]) for d in dims]
    if len(got) != len(want) or any(a[0] != b[0] or not math.isclose(a[1], b[1], abs_tol=1e-12)
                                     or not math.isclose(a[2], b[2], rel_tol=1e-12) for a, b in zip(got, want)):
        raise ValueError("탐색 공간이 스냅숏을 만든 탐색 공간과 다르다")


def _full_point(point: dict[str, float], space: SearchSpace) -> dict[str, float]:
    return {d.setpoint_key: float(point.get(d.setpoint_key, d.control_value)) for d in space.dimensions}


def _measured_default(snap: SurrogateSnapshot) -> list[dict]:
    seen, out = set(), []
    for c in snap.cells_used:
        if c.get("pseudo"):
            continue
        key = tuple(sorted(c["point"].items()))
        if key not in seen:
            seen.add(key)
            out.append(dict(c["point"]))
    return out


def _tie_key(s: CandidateScore):
    return (s.extrapolation if s.extrapolation is not None else math.inf, s.changed_factors,
            tuple(v for _, v in sorted(s.point.items())))


def _same_point(a: dict, b: dict, space: SearchSpace, steps: float = 1.0) -> tuple[bool, float]:
    """두 점이 모든 차원에서 간격 steps칸 이내인가, 그리고 최대 차이(간격 단위)."""
    diffs = [abs(float(a[d.setpoint_key]) - float(b[d.setpoint_key])) / d.step for d in space.dimensions]
    mx = max(diffs) if diffs else 0.0
    return mx <= steps + 1e-9, mx


# ---------------------------------------------------------------- 6.3 채점

def summarize_samples(metrics: dict, D_inc, delta_min: float) -> dict[str, np.ndarray]:
    """지표 표본(predict_metrics 반환, 모양 (표본, 점))과 현 최적 바람직도 표본 D_inc (표본, 1)로 점별 요약(6.3절).
    같은 표본 색인끼리 짝짓는다. 반환: p_meet, cei, ei(= E[max(0, Δ)], 실현 가능성 조건 없음), mean_improvement,
    prob_improve_delta, mean_D, D_q10, D_q90."""
    F = np.asarray(metrics["F"], dtype=bool)
    D = np.asarray(metrics["D"], dtype=float)
    delta = D - np.asarray(D_inc, dtype=float)
    delta[np.abs(delta) < _DELTA_EPS] = 0.0          # 행렬 곱 모양 차이에서 오는 부동소수 잡음(현 최적 자신은 Δ = 0)
    pos = np.maximum(delta, 0.0)
    q10, q90 = np.quantile(D, [0.1, 0.9], axis=0)
    return {"p_meet": F.mean(axis=0), "cei": (pos * F).mean(axis=0), "ei": pos.mean(axis=0),
            "mean_improvement": delta.mean(axis=0), "prob_improve_delta": (delta > delta_min).mean(axis=0),
            "mean_D": D.mean(axis=0), "D_q10": q10, "D_q90": q90}


def _rationale(point, s: dict, e: float, changed: int, flags: list[str]) -> str:
    pt = ", ".join(f"{k} {v:g}" for k, v in point.items())
    return (f"설정({pt}): 합격 기준 결합 충족 확률 p_meet {s['p_meet']:.3f}, 조건부 기대 개선 cEI {s['cei']:.4f}, "
            f"현 최적 대비 바람직도 개선 평균 {s['mean_improvement']:+.4f}, 바람직도 평균 {s['mean_D']:.3f}"
            f"(10~90% {s['D_q10']:.3f}~{s['D_q90']:.3f}), 측정 설정까지 정규화 거리 e(x) {e:.3f}, "
            f"현 최적 대비 바뀐 요인 {changed}개"
            + (f", 플래그 {flags}" if flags else "") + ". Python 결정론 계산이며 기준값은 예시다.")


def score_points(snap: SurrogateSnapshot, points: list[dict[str, float]], incumbent_point: dict[str, float],
                 space: SearchSpace, form: PurposeForm, d_input: StageDInput, *, measured: list[dict] | None = None,
                 blocked: list[list[str]] | None = None, mde: float | None = None, lod_rel_pct: float | None = None,
                 mode: str = "NORMAL", exclude_lod_from_distance: bool = False, coefs: dict | None = None,
                 chunk: int = CHUNK) -> list[CandidateScore]:
    """격자 점 채점(6.3절). points와 같은 순서의 CandidateScore 목록을 돌려준다.

    - blocked: points와 같은 길이의 필터 목록(space.point_blocks 결과). 걸린 점은 blocked_by·e(x)·바뀐 요인 수만 채운다.
    - incumbent_point: 현 최적 설정(빠진 차원은 대조군 값). 현 최적이 대조군이면 대조군 점을 넘긴다.
    - measured: e(x) 기준 측정 설정(없으면 스냅숏 칸의 설정). point_blocks에 넘긴 것과 같아야 한다.
    - 계수 표본은 스냅숏 시드(model_version 해시)로 한 번 뽑아 모든 점과 현 최적에 같이 쓴다(coefs로 넘길 수도 있다).
    - 점별 플래그: CR-EXTRAP(0.3 < e ≤ 0.5), CR-BOUNDARY(허용 범위 경계 5% 안), CR-MEAS(모형화한 목표 성분 예측 상대
      조성 < lod_rel_pct × 3, lod_rel_pct가 있을 때), CR-UNCERTAIN(보통 모드에서 최대 log 사후 sd > 0.30),
      POWER(mde가 있고 개선 평균 < mde). 수치는 예시다.
    - pred: {AROMA_DISTANCE, FRESH_WEIGHT(g), INTENSITY(비율), DESIRABILITY: {mean, lo80, hi80}, AROMA_SCORE·YIELD_SCORE:
      {mean}, 모형화한 목표 성분: {mean}(상대 조성 %), LOG_SD: {결과: 사후 sd}}.
    """
    if snap.status == "MODEL_FAILED":
        raise ValueError("MODEL_FAILED 스냅숏으로는 채점하지 않는다")
    if mode not in ("NORMAL", "CONSERVATIVE"):
        raise ValueError(f"알 수 없는 채점 모드: {mode}")
    _check_space(snap, space)
    dims = space.dimensions
    n_dims = len(dims)
    if blocked is None:
        blocked = [[] for _ in points]
    if len(blocked) != len(points):
        raise ValueError("blocked와 points의 길이가 다르다")
    if coefs is None:
        coefs = draw_coefficients(snap, sample_seed_rng(snap), d_input.mc_variance_draws, d_input.mc_coef_draws)
    S = next(iter(coefs.values())).shape[0]
    delta_min = d_input.stop.delta_min
    inc = _full_point(incumbent_point, space)
    z_inc = point_z(snap, inc)
    P_inc = phi(z_inc.reshape(1, -1), n_dims)
    f_inc = {o: c @ P_inc.T for o, c in coefs.items()}
    m_inc = metrics_from(lambda o: np.array(f_inc[o]), (S, 1), snap, form, d_input, exclude_lod_from_distance)
    D_inc = m_inc["D"]
    meas = measured if measured is not None else _measured_default(snap)
    Zm = np.array([point_z(snap, _full_point(m, space)) for m in meas], dtype=float) if meas \
        else np.zeros((1, n_dims))
    widths = np.array([d.width for d in dims])
    ctrl = np.array([d.control_value for d in dims])
    steps = np.array([d.step for d in dims])
    points = [_full_point(p, space) for p in points]        # 빠진 차원은 대조군 값, 탐색 차원 밖 키는 쓰지 않는다
    X = np.array([[p[d.setpoint_key] for d in dims] for p in points], dtype=float).reshape(len(points), n_dims)
    Z = (X - ctrl) / widths
    e_all = np.min(np.linalg.norm(Z[:, None, :] - Zm[None, :, :], axis=2), axis=1) if len(points) else np.zeros(0)
    inc_x = np.array([inc[d.setpoint_key] for d in dims])
    changed_all = (np.abs(X - inc_x) > 0.5 * steps).sum(axis=1) if len(points) else np.zeros(0, dtype=int)
    comp = snap.control_baseline.composition
    modeled = [o for o in snap.outcomes if o in comp]
    out: list[CandidateScore | None] = [None] * len(points)
    for i, b in enumerate(blocked):
        if b:
            out[i] = CandidateScore(point=dict(points[i]), z=[float(x) for x in Z[i]], blocked_by=list(b),
                                    extrapolation=float(e_all[i]), changed_factors=int(changed_all[i]))
    idx = [i for i, b in enumerate(blocked) if not b]
    for start in range(0, len(idx), max(int(chunk), 1)):
        sel = idx[start:start + chunk]
        P = phi(Z[sel], n_dims)
        sds: dict[str, np.ndarray] = {}
        comp_mean: dict[str, np.ndarray] = {}

        def get_f(o, P=P, sds=sds, comp_mean=comp_mean):
            f = coefs[o] @ P.T
            sds[o] = f.std(axis=0, ddof=1) if S > 1 else np.zeros(f.shape[1])
            if o in comp:
                comp_mean[o] = comp[o] * np.exp(f).mean(axis=0)
            return f

        met = metrics_from(get_f, (S, len(sel)), snap, form, d_input, exclude_lod_from_distance)
        for o in snap.outcomes:          # 거리에 들어가지 않은 결과도 사후 sd를 센다
            if o not in sds:
                get_f(o)
        summ = summarize_samples(met, D_inc, delta_min)
        qs = {k: np.quantile(met[k], [0.1, 0.9], axis=0) for k in ("d", "y", "I")}
        means = {k: met[k].mean(axis=0) for k in ("d", "y", "I", "A", "Q")}
        max_sd = np.max(np.vstack([sds[o] for o in sorted(sds)]), axis=0)
        for j, i in enumerate(sel):
            p = dict(points[i])
            s = {k: float(v[j]) for k, v in summ.items()}
            e = float(e_all[i])
            changed = int(changed_all[i])
            flags = []
            if d_input.extrapolation_flag < e <= d_input.extrapolation_max + 1e-9:
                flags.append("CR-EXTRAP")
            if sp.near_boundary(p, space, BOUNDARY_FRAC):
                flags.append("CR-BOUNDARY")
            if lod_rel_pct is not None and any(comp_mean[o][j] < MEAS_LOD_MULTIPLE * lod_rel_pct
                                               for o in modeled if o in comp_mean):
                flags.append("CR-MEAS")
            if mode == "NORMAL" and max_sd[j] > d_input.posterior_sd_flag:
                flags.append("CR-UNCERTAIN")
            if mde is not None and s["mean_improvement"] < mde:
                flags.append("POWER")
            pred = {
                "AROMA_DISTANCE": {"mean": float(means["d"][j]), "lo80": float(qs["d"][0][j]),
                                   "hi80": float(qs["d"][1][j])},
                "FRESH_WEIGHT": {"mean": float(means["y"][j]), "lo80": float(qs["y"][0][j]),
                                 "hi80": float(qs["y"][1][j]), "unit": "g_per_plant"},
                "INTENSITY": {"mean": float(means["I"][j]), "lo80": float(qs["I"][0][j]),
                              "hi80": float(qs["I"][1][j]), "unit": "ratio_vs_same_round_control"},
                "DESIRABILITY": {"mean": s["mean_D"], "lo80": s["D_q10"], "hi80": s["D_q90"]},
                "AROMA_SCORE": {"mean": float(means["A"][j])},
                "YIELD_SCORE": {"mean": float(means["Q"][j])},
                "LOG_SD": {o: float(sds[o][j]) for o in sorted(sds)},
                **{o: {"mean": float(comp_mean[o][j]), "unit": "relative_pct"} for o in sorted(comp_mean)},
            }
            out[i] = CandidateScore(
                point=p, z=[float(x) for x in Z[i]], p_meet=min(max(s["p_meet"], 0.0), 1.0), cei=s["cei"],
                mean_improvement=s["mean_improvement"],
                prob_improve_delta=min(max(s["prob_improve_delta"], 0.0), 1.0), mean_D=s["mean_D"],
                D_q10=s["D_q10"], D_q90=s["D_q90"], pred=pred, max_sd=float(max_sd[j]), extrapolation=e,
                changed_factors=changed, blocked_by=[], flags=flags,
                rationale_template=_rationale(p, s, e, changed, flags))
    return [s for s in out if s is not None]


# ---------------------------------------------------------------- 6.4 선택

def _pool(scores: Iterable[CandidateScore], conservative: bool, sd_max: float) -> list[CandidateScore]:
    pool = [s for s in scores if not s.blocked_by and s.p_meet is not None]
    if conservative:
        pool = [s for s in pool if s.max_sd is not None and s.max_sd <= sd_max]
    return pool


def choose(scores: list[CandidateScore], mode: str, spec: StopRuleSpec, *, conservative: bool = False,
           sd_max: float = 0.30, tie: float = TIE, near: float = NEAR_P) -> CandidateScore | None:
    """후보 하나 고르기(6.4절, 결정론). 막힌 점은 고르지 않는다. 자격 있는 점이 없으면 None(NO_CANDIDATE).

    - EXPLOIT: p_meet ≥ spec.p_meet_min(예시 0.3) 가운데 cEI 최대.
    - FEASIBILITY_SEEK: p_meet 최대(pf*). pf*와 near(예시 0.01) 안의 점 가운데 cEI 최대.
      pf* < spec.p_meet_adjust(예시 0.05)이면 None이다. p_meet가 거의 0인 상태에서 후보를 임의로 고르지 않는다
      (정지 규칙 1이 목표 조정을 권고한다).
    - 동률(tie 안): e(x) 작은 점 → 현 최적 대비 바뀐 요인 수가 적은 점 → 설정값 사전순.
    - conservative: 최대 log 사후 sd > sd_max(d_input.posterior_sd_flag, 예시 0.30)인 점을 버린다.
    """
    if mode not in MODES:
        raise ValueError(f"알 수 없는 선택 모드: {mode}")
    pool = _pool(scores, conservative, sd_max)
    if not pool:
        return None
    if mode == "EXPLOIT":
        pool = [s for s in pool if s.p_meet >= spec.p_meet_min]
        if not pool:
            return None
        best = max(s.cei for s in pool)
        cands = [s for s in pool if s.cei >= best - tie]
        why = (f"EXPLOIT 규칙: p_meet ≥ {spec.p_meet_min}(예시)인 점 {len(pool)}개 가운데 cEI 최대 "
               f"{best:.4f}(동률 {tie:g} 안 {len(cands)}개)")
    else:
        pf = max(s.p_meet for s in pool)
        if pf < spec.p_meet_adjust:
            return None
        near_set = [s for s in pool if s.p_meet >= pf - near]
        best = max(s.cei for s in near_set)
        cands = [s for s in near_set if s.cei >= best - tie]
        why = (f"FEASIBILITY_SEEK 규칙: p_meet 최대 {pf:.3f}에서 {near}(예시) 안의 점 {len(near_set)}개 가운데 "
               f"cEI 최대 {best:.4f}(동률 {tie:g} 안 {len(cands)}개)")
    chosen = sorted(cands, key=_tie_key)[0]
    if len(cands) > 1:
        why += ", 동률은 e(x) → 바뀐 요인 수 → 설정값 사전순으로 정함"
    return chosen.model_copy(update={"rationale_template": f"{why}. {chosen.rationale_template}"})


def ranking(scores: list[CandidateScore], mode: str, spec: StopRuleSpec, *, chosen: list[CandidateScore] = (),
            conservative: bool = False, sd_max: float = 0.30, top_n: int = 10) -> list[CandidateScore]:
    """후보 상위 표(6.8절). 고른 후보를 맨 앞에 두고, 나머지는 모드 순서(EXPLOIT: p_meet 자격 → cEI,
    FEASIBILITY_SEEK: p_meet → cEI, 그다음 동률 규칙)로 늘어놓는다."""
    pool = _pool(scores, conservative, sd_max)
    if mode == "EXPLOIT":
        key = lambda s: (0 if s.p_meet >= spec.p_meet_min else 1, -s.cei, _tie_key(s))   # noqa: E731
    else:
        key = lambda s: (-s.p_meet, -s.cei, _tie_key(s))   # noqa: E731
    first = [c for c in chosen if c is not None]
    taken = {tuple(sorted(c.point.items())) for c in first}
    rest = [s for s in sorted(pool, key=key) if tuple(sorted(s.point.items())) not in taken]
    return (first + rest)[:top_n]


def second_candidate(snap: SurrogateSnapshot, first: CandidateScore, points: list[dict[str, float]],
                     space: SearchSpace, form: PurposeForm, d_input: StageDInput, mode: str, *,
                     incumbent_point: dict[str, float], measured: list[dict] | None = None,
                     blocked: list[list[str]] | None = None, conservative: bool = False, mde: float | None = None,
                     lod_rel_pct: float | None = None, original_scores: list[CandidateScore] | None = None
                     ) -> CandidateScore | None:
    """현 최적이 대조군일 때 두 번째 후보 CAN2(6.4절). 첫 후보에 사후 평균을 단위 2개 잡음으로 가상 관측해 넣고
    (kriging believer, `surrogate.condition_on`) 같은 규칙으로 다시 고른다. 첫 후보와 정규화 거리가
    min_new_distance(예시 0.05) 미만인 점은 DUPLICATE로 막는다. 돌려주는 점수는 원래 스냅숏으로 다시 채점한 값이다
    (원장 예측과 같은 모형). 보수 모드에서는 가상 관측 전후 모두 사후 sd 기준을 통과해야 한다."""
    if first is None:
        return None
    snap2 = condition_on(snap, first.point, BELIEVER_UNITS)
    zf = point_z(snap, _full_point(first.point, space))
    blocked = [list(b) for b in (blocked or [[] for _ in points])]
    for i, p in enumerate(points):
        if np.linalg.norm(point_z(snap, _full_point(p, space)) - zf) < d_input.min_new_distance - 1e-9:
            if "DUPLICATE" not in blocked[i]:
                blocked[i] = [f for f in sp.FILTERS if f in set(blocked[i]) | {"DUPLICATE"}]
    scores2 = score_points(snap2, points, incumbent_point, space, form, d_input, measured=measured, blocked=blocked,
                           mde=mde, lod_rel_pct=lod_rel_pct, mode="CONSERVATIVE" if conservative else "NORMAL")
    if conservative:
        # 첫 후보의 가상 관측으로만 불확실성이 줄어든 점은 실제로는 아직 부적격이다.
        if original_scores is None:
            original_scores = score_points(snap, points, incumbent_point, space, form, d_input, measured=measured,
                                           blocked=blocked, mode="CONSERVATIVE")
        allowed = {tuple(sorted(s.point.items())) for s in _pool(original_scores, True, d_input.posterior_sd_flag)}
        scores2 = [s for s in scores2 if tuple(sorted(s.point.items())) in allowed]
    pick = choose(scores2, mode, d_input.stop, conservative=conservative, sd_max=d_input.posterior_sd_flag)
    if pick is None:
        return None
    again = score_points(snap, [pick.point], incumbent_point, space, form, d_input, measured=measured, mde=mde,
                         lod_rel_pct=lod_rel_pct, mode="CONSERVATIVE" if conservative else "NORMAL")[0]
    return again.model_copy(update={"rationale_template": (
        f"두 번째 후보(CAN2): 첫 후보에 사후 평균을 단위 {BELIEVER_UNITS}개 잡음으로 가상 관측(kriging believer, 예시)한 "
        f"모형에서 같은 규칙으로 골랐다. {pick.rationale_template.split('. ', 1)[0]}. "
        f"아래 수치는 원래 모형의 값이다. {again.rationale_template}")})


# ---------------------------------------------------------------- 6.7 민감도

def sensitivity(snap: SurrogateSnapshot, points: list[dict[str, float]], chosen: CandidateScore | None,
                incumbent_point: dict[str, float], space: SearchSpace, form: PurposeForm, d_input: StageDInput,
                mode: str, *, measured: list[dict] | None = None, blocked: list[list[str]] | None = None,
                conservative: bool = False, literature: dict | None = None) -> dict:
    """민감도 검사(6.7절, 표시만). 같은 격자·필터·모드에서 다음으로 바꿔 다시 고르고, 고른 점이 간격 1칸 넘게
    바뀌면 SENSITIVE_CHOICE다.
    1. 곡률·상호작용 사전 sd ×0.5, ×2   2. LAB_PLUS_LITERATURE(문헌 사전이 있을 때)
    3. LOD_BOUND 성분을 거리 계산에서 뺌(LOD_BOUND가 있을 때)
    반환: {checks: [{check, status(SAME|CHANGED|NOT_AVAILABLE|MODEL_FAILED|NO_CANDIDATE), point, max_step_diff}],
    sensitive, flag, is_example}. 다른 사전에서 적합이 실패하거나 후보가 없어지면 안정성을 확인하지 못한 것으로 보고
    sensitive로 센다."""
    out = {"checks": [], "sensitive": False, "flag": None, "is_example": True}
    if chosen is None:
        out["note"] = "고른 후보가 없어 민감도 검사를 하지 않았다"
        return out
    kw = dict(measured=measured, blocked=blocked, mode="CONSERVATIVE" if conservative else "NORMAL")

    def _pick(s, **extra):
        scores = score_points(s, points, incumbent_point, space, form, d_input, **kw, **extra)
        return choose(scores, mode, d_input.stop, conservative=conservative, sd_max=d_input.posterior_sd_flag)

    def _record(name, alt, status=None):
        if status is None:
            if alt is None:
                status, mx, pt = "NO_CANDIDATE", None, None
            else:
                same, mx = _same_point(alt.point, chosen.point, space)
                status, pt = ("SAME" if same else "CHANGED"), alt.point
        else:
            mx, pt = None, None
        out["checks"].append({"check": name, "status": status, "point": pt, "max_step_diff": mx})

    base_prior = snap.prior
    for name, factor in (("PRIOR_SD_x0.5", 0.5), ("PRIOR_SD_x2", 2.0)):
        alt_prior = base_prior.model_copy(update={"quadratic_sd": base_prior.quadratic_sd * factor,
                                                  "interaction_sd": base_prior.interaction_sd * factor})
        s2 = refit(snap, space, prior=alt_prior)
        if s2.status == "MODEL_FAILED":
            _record(name, None, "MODEL_FAILED")
        else:
            _record(name, _pick(s2))
    lit = literature if literature is not None else snap.diagnostics.get("literature")
    if lit:
        s2 = refit(snap, space, prior=base_prior.model_copy(update={"source": "LAB_PLUS_LITERATURE"}), literature=lit)
        if s2.status == "MODEL_FAILED":
            _record("LAB_PLUS_LITERATURE", None, "MODEL_FAILED")
        else:
            _record("LAB_PLUS_LITERATURE", _pick(s2))
    else:
        _record("LAB_PLUS_LITERATURE", None, "NOT_AVAILABLE")
    if snap.lod_bound:
        try:
            _record("LOD_EXCLUDED", _pick(snap, exclude_lod_from_distance=True))
        except UndefinedAromaScore as exc:
            # 표시용 검사만 정의되지 않은 경우 본 채점과 다른 민감도 결과를 보존한다.
            _record("LOD_EXCLUDED", None, "NOT_AVAILABLE")
            out["checks"][-1]["reason"] = str(exc)
    else:
        _record("LOD_EXCLUDED", None, "NOT_AVAILABLE")
    out["sensitive"] = any(c["status"] in ("CHANGED", "MODEL_FAILED", "NO_CANDIDATE") for c in out["checks"])
    out["flag"] = "SENSITIVE_CHOICE" if out["sensitive"] else None
    return out


# ---------------------------------------------------------------- 6.6 검출 가능 차이

def mde_report(variance: dict[str, VarianceEstimate], multiplier: float, snap: SurrogateSnapshot,
               d_input: StageDInput, df: int | None = None, *, form: PurposeForm, m: dict[str, int] | None = None
               ) -> dict:
    """한 차수 검출 가능 바람직도 차이(6.6절). 귀무(대비 평균 0)에서 결과마다 대비 ~ N(0, 배수·(ω̂² + ψ̂²/m))를
    d_input.acceptance_draws번(시드 = 스냅숏 시드에서 고정) 뽑아 대조군 기준 ΔD = D − D(대조군)의 sd를 구한다.
    MDE_D = (t₀.₉₇₅(ν) + t₀.₈(ν)) × sd(ΔD). 배수는 유든 대비 4/3, 교차 1(예시 설계). ν가 없으면 결과별 ν_ω의 최솟값."""
    if not multiplier > 0:
        raise ValueError("대비 분산 배수는 0보다 커야 한다")
    rng = np.random.default_rng([snap.seed, 6, 6])
    n = d_input.acceptance_draws
    mm = typical_m(snap) | dict(m or {})
    samples, used = {}, {}
    for o in sorted(snap.outcomes):
        ve = variance.get(o, snap.variance[o])
        v = ve.unit_variance(max(int(mm.get(o, 1)), 1))
        samples[o] = rng.normal(0.0, math.sqrt(multiplier * v), size=(n, 1))
        used[o] = {"unit_variance": v, "m": int(mm.get(o, 1)), "df": ve.unit_var_df}
    met = predict_metrics(snap, samples, form, d_input)
    dD = met["D"][:, 0] - met["D_ctrl"]
    sd = float(np.std(dD, ddof=1))
    if df is None:
        df = min(int(u["df"]) for u in used.values())
    t1, t2 = t_quantile_exact(0.975, df), t_quantile_exact(0.8, df)
    return {"mde": (t1 + t2) * sd, "sd_delta_D": sd, "df": int(df), "t975": t1, "t80": t2,
            "multiplier": float(multiplier), "draws": int(n), "outcomes": used, "is_example": True}


def mde_desirability(variance: dict[str, VarianceEstimate], multiplier: float, snap: SurrogateSnapshot,
                     d_input: StageDInput, df: int | None = None, *, form: PurposeForm,
                     m: dict[str, int] | None = None) -> float:
    """`mde_report`의 MDE_D 값만 돌려준다(POWER 플래그와 정체 기준에 쓴다)."""
    return mde_report(variance, multiplier, snap, d_input, df, form=form, m=m)["mde"]


# ---------------------------------------------------------------- 6.1 반경 갱신

def update_radius(radius: float, outcome: str | None, surprise: bool, spec: TrustRegionSpec) -> float:
    """신뢰 영역 반경 갱신(6.1절). `space.update_radius`와 같은 규칙이며 새 반경만 돌려준다
    (BETTER ×1.5, WORSE·SURPRISE ×0.5, [0.1, 0.4], 모두 예시값). 이력 문장은 space.update_radius가 준다."""
    return sp.update_radius(radius, outcome, surprise, spec)[0]


# ---------------------------------------------------------------- 묶음 실행(파이프라인용)

def _pareto(scores: list[CandidateScore], limit: int = 20) -> list[dict]:
    pts = [s for s in scores if not s.blocked_by and s.pred]
    rows = sorted(((s.pred["AROMA_DISTANCE"]["mean"], -s.pred["FRESH_WEIGHT"]["mean"], s) for s in pts),
                  key=lambda r: (r[0], r[1], _tie_key(r[2])))
    front, best_y = [], -math.inf
    for d, neg_y, s in rows:
        if -neg_y > best_y + 1e-12:
            front.append({"point": s.point, "aroma_distance_mean": d, "fresh_weight_mean": -neg_y,
                          "p_meet": s.p_meet, "mean_D": s.mean_D})
            best_y = -neg_y
    return front[:limit]


def propose_candidates(snap: SurrogateSnapshot, space: SearchSpace, form: PurposeForm, d_input: StageDInput, *,
                       tested: dict[str, list[float]], radius: float, incumbent_point: dict[str, float],
                       incumbent_status: str, measured: list[dict], tank_per_shelf: bool,
                       ledger_overconfident: bool = False, mde: float | None = None,
                       lod_rel_pct: float | None = None, literature: dict | None = None,
                       run_sensitivity: bool = True, top_n: int = 10) -> dict:
    """신뢰 영역 → 격자 → 하드 필터 → 채점 → 선택 → (CONTROL이면) 두 번째 후보 → 플래그 → 민감도(6장 전체).

    - incumbent_status: CONFIRMABLE이면 EXPLOIT, PROVISIONAL·CONTROL이면 FEASIBILITY_SEEK(CONTROL이면 CAN2도 고른다).
    - 보수 모드: 스냅숏 MODEL_WARNING 또는 ledger_overconfident(원장 n ≥ 10이고 OVERCONFIDENT, 호출하는 쪽이 판단).
      신뢰 영역을 CONSERVATIVE(이번 선택만 ρ × 0.5)로 만들고 최대 log 사후 sd > 0.30인 점을 버린다.
    - tested: 신뢰 영역 시험 수준(space.levels_for_trust), radius: 차수 사이에 이어지는 ρ, measured: 측정 설정.
    반환 dict: status(OK|NO_CANDIDATE|MODEL_FAILED), reason_code(None|NO_CANDIDATE|NO_FEASIBLE|MODEL_FAILED),
    selection_mode, conservative, trust_box(TrustBox), grid{fine_points, multiplier, points, axes},
    n_points, n_blocked, blocked_summary{필터: 점 수}, pf_star(필터를 통과한 격자 점의 최대 p_meet, 정지 규칙 pf*),
    max_mean_improvement(같은 점들의 개선 평균 최대, 정지 규칙 정체 판단), chosen[CandidateScore](CAN, CAN2),
    ranking[상위 top_n],
    pareto[...], sensitivity, flags(격자 단위), requires_ack(CONTINUE 때 확인이 필요한 플래그), trace.
    """
    if incumbent_status not in ("CONFIRMABLE", "PROVISIONAL", "CONTROL"):
        raise ValueError(f"알 수 없는 현 최적 상태: {incumbent_status}")
    mode = "EXPLOIT" if incumbent_status == "CONFIRMABLE" else "FEASIBILITY_SEEK"
    conservative = snap.status == "MODEL_WARNING" or bool(ledger_overconfident)
    trace = [f"선택 모드 {mode}(현 최적 {incumbent_status})"]
    if conservative:
        trace.append("보수 모드: " + ("LOSO MODEL_WARNING" if snap.status == "MODEL_WARNING" else "원장 OVERCONFIDENT")
                     + f" → 이번 선택 반경 × {d_input.trust.conservative_factor}, 최대 log 사후 sd > "
                       f"{d_input.posterior_sd_flag}(예시) 점 제외")
    box = sp.trust_box(space, tested, radius, "CONSERVATIVE" if conservative else "NORMAL", spec=d_input.trust)
    res = {"status": "OK", "reason_code": None, "selection_mode": mode, "conservative": conservative,
           "trust_box": box, "grid": {}, "n_points": 0, "n_blocked": 0, "blocked_summary": {}, "pf_star": None,
           "max_mean_improvement": None, "chosen": [], "ranking": [], "pareto": [], "sensitivity": {}, "flags": [],
           "requires_ack": [],
           "model_status": snap.status, "trace": trace, "is_example": True}
    if snap.status == "MODEL_FAILED":
        res.update(status="MODEL_FAILED", reason_code="MODEL_FAILED")
        trace.append("대리 모델 MODEL_FAILED: 후보를 내지 않는다(정지 규칙에서 후보 없음)")
        return res
    info: dict = {}
    points = sp.grid(space, box, d_input.grid_max_points, info=info)
    base = base_setpoints(space)
    blocked = [sp.point_blocks(p, space, box, measured, d_input, base, form, tank_per_shelf=tank_per_shelf)
               for p in points]
    counts = Counter(f for b in blocked for f in b)
    res.update(grid=info, n_points=len(points), n_blocked=sum(1 for b in blocked if b),
               blocked_summary={f: counts[f] for f in sp.FILTERS if counts[f]})
    trace.append(f"격자 {len(points)}점(성기게 한 배수 {info.get('multiplier')}), 필터에 막힌 점 {res['n_blocked']}개")
    try:
        coefs = draw_coefficients(snap, sample_seed_rng(snap), d_input.mc_variance_draws, d_input.mc_coef_draws)
        scores = score_points(snap, points, incumbent_point, space, form, d_input, measured=measured,
                              blocked=blocked, mde=mde, lod_rel_pct=lod_rel_pct,
                              mode="CONSERVATIVE" if conservative else "NORMAL", coefs=coefs)
    except np.linalg.LinAlgError as e:
        res.update(status="MODEL_FAILED", reason_code="MODEL_FAILED")
        trace.append(f"표본 계산 실패: {e}")
        return res
    open_scores = [s for s in scores if not s.blocked_by]
    pf = max((s.p_meet for s in open_scores), default=None)
    res["pf_star"] = pf
    res["max_mean_improvement"] = max((s.mean_improvement for s in open_scores), default=None)
    grid_flags = []
    st = d_input.stop
    if pf is not None and st.p_meet_adjust <= pf < st.p_meet_low:
        grid_flags.append("FEASIBILITY_LOW")
    if len(open_scores) >= 2:
        a = [s.pred["AROMA_SCORE"]["mean"] for s in open_scores]
        q = [s.pred["YIELD_SCORE"]["mean"] for s in open_scores]
        wa, wq = max(a) - min(a), max(q) - min(q)
        if wq > 0 and wa < AROMA_INSENSITIVE_RATIO * wq:
            grid_flags.append("AROMA_SCORE_INSENSITIVE")
            trace.append(f"향 점수 평균의 폭 {wa:.4g} < {AROMA_INSENSITIVE_RATIO} × 수량 점수 평균의 폭 {wq:.4g}(예시)")
    first = choose(scores, mode, st, conservative=conservative, sd_max=d_input.posterior_sd_flag)
    chosen = []
    if first is None:
        res.update(status="NO_CANDIDATE",
                   reason_code="NO_FEASIBLE" if (mode == "FEASIBILITY_SEEK" and pf is not None
                                                 and pf < st.p_meet_adjust) else "NO_CANDIDATE")
        trace.append(f"자격 있는 점이 없다: {res['reason_code']}(pf* {pf})")
    else:
        chosen.append(first)
        if incumbent_status == "CONTROL":
            second = second_candidate(snap, first, points, space, form, d_input, mode,
                                      incumbent_point=incumbent_point, measured=measured, blocked=blocked,
                                      conservative=conservative, mde=mde, lod_rel_pct=lod_rel_pct,
                                      original_scores=scores)
            if second is None:
                trace.append("두 번째 후보(CAN2)를 고르지 못했다")
            else:
                chosen.append(second)
    sens = {}
    if run_sensitivity and chosen:
        sens = sensitivity(snap, points, chosen[0], incumbent_point, space, form, d_input, mode, measured=measured,
                           blocked=blocked, conservative=conservative, literature=literature)
        if sens.get("flag"):
            grid_flags.append(sens["flag"])
    chosen = [c.model_copy(update={"flags": c.flags + [f for f in grid_flags if f not in c.flags]}) for c in chosen]
    res.update(chosen=chosen, sensitivity=sens, flags=grid_flags,
               ranking=ranking(scores, mode, st, chosen=chosen, conservative=conservative,
                               sd_max=d_input.posterior_sd_flag, top_n=top_n),
               pareto=_pareto(scores),
               requires_ack=sorted({f for c in chosen for f in c.flags if f in FLAGS_REQUIRE_ACK}))
    return res
