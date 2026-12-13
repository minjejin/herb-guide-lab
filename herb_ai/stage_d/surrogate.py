"""D 단계 대리 모델(후보 선택과 원장 예측 등록 전용, 결정론). 설계 docs/decisions/stage_d_design.md 5장.

판정에는 쓰지 않는다. 판정은 `stats`·`acceptance`의 측정 모형(8장)으로만 한다.

- 결과 o(모형화하는 목표 성분의 log 상대 조성, `FRESH_WEIGHT` = log 주당 g, `INTENSITY` = log 목표 성분 절대 함량 합)마다
  베이지안 선형 회귀를 따로 맞춘다(5.1절). 결과 사이 사후 상관은 0으로 둔다(가정, 13장).
      ȳ_u = α_작기 + s·1[선반] + βᵀφ(z) + e,   e ~ N(0, v_u),   v_u = ω² + ψ²/m_u
      φ(z) = [z_j] ∪ [z_j²] ∪ [z_j·z_l (j<l)]   (요인 1·2·3개에서 기저 2·5·9개, 상수항 없음 → φ(0) = 0)
  작기·선반 효과는 평평한 사전을 둔 방해 모수라 사영 W̃ = W − WN(NᵀWN)⁺NᵀW로 적분해 없앤다.
      Σ_β = (ΦᵀW̃Φ + Σ₀⁻¹)⁻¹,   m_β = Σ_β(ΦᵀW̃ȳ + Σ₀⁻¹m₀)
- 예측(같은 차수 대조군 기준): 조성 p_k(x) = p̄_k·exp(f_k(x)), 검출 한계에 묶인 성분(LOD_BOUND)은 대체값으로 고정.
  거리 d(x) = Aitchison(p(x), 목표)(C `_aitchison`과 같은 정의), 수량 y(x) = ȳ·exp(f_FW(x)), 강도비 I(x) = exp(f_INT(x)),
  바람직도 D(x)는 C `desirability`와 같은 식(`desirability_array`).
- 불확실성: ω²는 척도 역카이제곱(자유도 ν, 8.1절)에서 뽑고, 분산 표본마다 사후를 정확히 다시 계산한다.
  표본 수(64 × 16), 사전 sd(1차 1.0, 2차·상호작용 0.5), LOSO 경고 |z| > 2.5, 설정 4개 미만 INSUFFICIENT는 모두 예시값이다.
- Cholesky가 실패하면 jitter를 1e-10부터 1e-4까지 키우고(`stats.cholesky_jitter`), 그래도 실패하면 MODEL_FAILED다.
- 표본 시드는 `model_version`(SHA-256 정렬 JSON) 해시의 앞 8바이트다. 같은 입력이면 같은 표본이 나온다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import itertools
import math
from typing import Callable, Iterable

import numpy as np

from herb_ai.core.hashing import content_hash
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round_d import (
    FRESH_WEIGHT, INTENSITY, ControlBaseline, OutcomePosterior, SearchSpace, StageDInput, SurrogatePriorSpec,
    SurrogateSnapshot, TreatmentRecord, UnitSummary, VarianceEstimate,
)
from herb_ai.stage_d.space import to_z
from herb_ai.stage_d.stats import cholesky_jitter, contrast, fit_ols, round_fit

LOSO_Z = 2.5                 # 예시: LOSO |z|가 이 값을 넘는 설정이 있으면 MODEL_WARNING(보수 모드)
LOSO_MIN_SETTINGS = 4        # 예시: LOSO로 평가한 비대조군 설정이 이보다 적으면 INSUFFICIENT(표시만)
BELIEVER_UNITS = 2           # 예시: kriging believer 가상 관측 = 단위 2개 잡음(6.4절 두 번째 후보)
CONTROL_ID = "TRT001"        # 처리 등록부의 대조군 ID(설계 3.1절)
_SAME_TOL = 1e-9             # 설정값 비교 허용 오차(상대)


# ---------------------------------------------------------------- 기저

def _dim_keys(dims) -> list[str]:
    keys = [d.setpoint_key if hasattr(d, "setpoint_key") else str(d) for d in dims]
    if len(set(keys)) != len(keys):
        raise ValueError("탐색 차원 키가 중복되었다")
    return keys


def basis_names(dims) -> list[str]:
    """기저 이름(5.1절). dims는 SearchDimension 목록이나 설정값 키 목록이다.
    1차 `L:키`, 2차 `Q:키`, 상호작용 `I:키a*키b`(차원 순서로 j < l) 순서다. 요인 1·2·3개에서 2·5·9개."""
    keys = _dim_keys(dims)
    return ([f"L:{k}" for k in keys] + [f"Q:{k}" for k in keys]
            + [f"I:{a}*{b}" for a, b in itertools.combinations(keys, 2)])


def phi(Z, n_dims: int) -> np.ndarray:
    """정규화 좌표 Z (점 수, 차원 수) → 기저 행렬 (점 수, 기저 수). `basis_names`와 같은 열 순서다."""
    Z = np.asarray(Z, dtype=float)
    if Z.ndim == 1:
        Z = Z.reshape(1, -1) if n_dims > 0 else Z.reshape(-1, 0)
    if Z.ndim != 2 or Z.shape[1] != n_dims:
        raise ValueError(f"정규화 좌표의 차원 수가 {n_dims}가 아니다: {Z.shape}")
    cols = [Z[:, j] for j in range(n_dims)] + [Z[:, j] ** 2 for j in range(n_dims)]
    cols += [Z[:, a] * Z[:, b] for a, b in itertools.combinations(range(n_dims), 2)]
    if not cols:
        return np.zeros((Z.shape[0], 0))
    return np.column_stack(cols)


def _n_dims(basis: list[str]) -> int:
    return sum(1 for b in basis if b.startswith("L:"))


# ---------------------------------------------------------------- 칸(가능도 자료)

def build_cells(units: list[UnitSummary], registry: list[TreatmentRecord], space: SearchSpace, *,
                exclude: dict | None = None) -> tuple[list[dict], list[dict]]:
    """대리 모델 가능도에 쓸 칸(선반×작기 단위)과 뺀 칸(5.2절). 0차수 단위는 호출하는 쪽이 넣지 않는다.

    뺀 칸의 code:
    - HELD: exclude {(작기, 선반): 사유}에 있는 단위(판정 보류 단위 등, 호출하는 쪽이 정한다)
    - OFF_SPACE_FACTOR: D 요인 밖의 설정값이 0차수와 다름(POSITIVE가 아닌 C 조건의 처리 칸). 모형에 없는 요인
      편차가 생기기 때문이다. 이런 칸은 분산 합동 추정(stats.pooled_variance)에는 처리 고정효과로 남는다
    - NO_DATA: 결과값이 하나도 없음
    - RUN_LT2: 쓸 수 있는 칸이 2개 미만인 작기(작기 효과가 그 칸을 모두 흡수한다)
    칸 형식: {"cell_id": "작기:선반", "run_no", "round_no", "shelf_id", "treatment_id", "point": {차원 키: 값},
    "z": [정규화 좌표], "y": {결과: 단위 평균}, "m": {결과: 식물 수}}. 정렬 순서는 (차수, 작기, 선반)이다.
    등록부에 없는 처리 ID는 ValueError(승인 사슬이 깨진 자료로 적합하지 않는다).
    """
    exclude = dict(exclude or {})
    reg = {r.treatment_id: r for r in registry}
    dims = space.dimensions
    kept, dropped = [], []

    def _drop(u, code, reason):
        dropped.append({"cell_id": f"{u.run_no}:{u.shelf_id}", "run_no": u.run_no, "round_no": u.round_no,
                        "shelf_id": u.shelf_id, "treatment_id": u.treatment_id, "code": code, "reason": reason})

    for u in sorted(units, key=lambda x: (x.round_no, x.run_no, x.shelf_id)):
        rec = reg.get(u.treatment_id)
        if rec is None:
            raise ValueError(f"처리 등록부에 없는 처리: {u.treatment_id}")
        if (u.run_no, u.shelf_id) in exclude:
            _drop(u, "HELD", str(exclude[(u.run_no, u.shelf_id)]))
            continue
        off = [k for k, v in space.fixed_setpoints.items()
               if k in rec.setpoints and abs(float(rec.setpoints[k]) - float(v)) > _SAME_TOL * max(1.0, abs(float(v)))]
        if off:
            _drop(u, "OFF_SPACE_FACTOR", f"D 요인 밖 설정값이 0차수와 다름: {sorted(off)}")
            continue
        y = {o: float(v) for o, v in u.y.items() if v is not None}
        if not y:
            _drop(u, "NO_DATA", "결과값이 없음")
            continue
        point = {d.setpoint_key: float(rec.setpoints[d.setpoint_key]) for d in dims}
        kept.append({"cell_id": f"{u.run_no}:{u.shelf_id}", "run_no": u.run_no, "round_no": u.round_no,
                     "shelf_id": u.shelf_id, "treatment_id": u.treatment_id, "point": point,
                     "z": [float(x) for x in to_z(point, space)] if dims else [],
                     "y": y, "m": {o: int(u.m(o)) for o in y}})
    per_run: dict[int, int] = {}
    for c in kept:
        per_run[c["run_no"]] = per_run.get(c["run_no"], 0) + 1
    cells = []
    for c in kept:
        if per_run[c["run_no"]] < 2:
            dropped.append({k: c[k] for k in ("cell_id", "run_no", "round_no", "shelf_id", "treatment_id")}
                           | {"code": "RUN_LT2", "reason": "쓸 수 있는 칸이 2개 미만인 작기"})
        else:
            cells.append(c)
    return cells, dropped


def _arrays(cells: list[dict], outcome: str, n_dims: int):
    """결과 하나의 (y, Φ, 작기 색인, 선반 색인, m, 단위 수). 가상 관측(kriging believer)은 작기·선반 색인 −1."""
    use = [c for c in cells if outcome in c["y"]]
    if not use:
        return None
    runs = sorted({c["run_no"] for c in use if not c.get("pseudo")})
    shelves = sorted({c["shelf_id"] for c in use if not c.get("pseudo")})
    y = np.array([c["y"][outcome] for c in use], dtype=float)
    Z = np.array([c["z"] for c in use], dtype=float).reshape(len(use), n_dims)
    run_idx = np.array([-1 if c.get("pseudo") else runs.index(c["run_no"]) for c in use], dtype=int)
    shelf = np.array([-1 if c.get("pseudo") else shelves.index(c["shelf_id"]) for c in use], dtype=int)
    m = np.array([max(int(c["m"].get(outcome, 1)), 1) for c in use], dtype=float)
    n_units = np.array([float(c.get("n_units", 1)) for c in use], dtype=float)
    return y, phi(Z, n_dims), run_idx, shelf, m, n_units


def _cell_var(omega2: float, psi2: float, m: np.ndarray, n_units: np.ndarray) -> np.ndarray:
    return (omega2 + psi2 / m) / n_units


# ---------------------------------------------------------------- 사후(사영 가중 베이지안 선형)

def _projected_weights(w: np.ndarray, run_idx: np.ndarray, shelf: np.ndarray) -> np.ndarray:
    """W̃ = W − WN(NᵀWN)⁺NᵀW. N = [작기 더미 | 첫 선반이 아닌 선반 더미]. 색인 −1(가상 관측)은 N의 행이 0이다."""
    n = len(w)
    runs = sorted({int(r) for r in run_idx if r >= 0})
    shelves = sorted({int(s) for s in shelf if s > 0})
    N = np.zeros((n, len(runs) + len(shelves)))
    for i in range(n):
        if run_idx[i] >= 0:
            N[i, runs.index(int(run_idx[i]))] = 1.0
        if shelf[i] > 0:
            N[i, len(runs) + shelves.index(int(shelf[i]))] = 1.0
    W = np.diag(w)
    if N.shape[1] == 0:
        return W
    WN = w[:, None] * N
    Wt = W - WN @ np.linalg.pinv(N.T @ WN, hermitian=True) @ WN.T
    return 0.5 * (Wt + Wt.T)


def _posterior(y, Phi, run_idx, shelf, v, prior_mean, prior_sd):
    """(사후 평균, 사후 공분산, L⁻¹) 또는 None(수치 실패). 정밀도 행렬 A = LLᵀ이면 Σ = L⁻ᵀL⁻¹."""
    try:
        y = np.asarray(y, dtype=float)
        v = np.asarray(v, dtype=float)
        m0 = np.asarray(prior_mean, dtype=float)
        sd0 = np.asarray(prior_sd, dtype=float)
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            w = 1.0 / v
            prec = 1.0 / sd0 ** 2
        if not (np.all(np.isfinite(w)) and np.all(w > 0) and np.all(np.isfinite(prec)) and np.all(np.isfinite(y))
                and np.all(np.isfinite(m0))):
            return None
        Wt = _projected_weights(w, run_idx, shelf)
        A = Phi.T @ Wt @ Phi + np.diag(prec)
        b = Phi.T @ Wt @ y + prec * m0
        L = cholesky_jitter(A)
        Linv = np.linalg.solve(L, np.eye(L.shape[0]))
        cov = Linv.T @ Linv
        mean = cov @ b
        if not (np.all(np.isfinite(mean)) and np.all(np.isfinite(cov))):
            return None
        return mean, cov, Linv
    except (np.linalg.LinAlgError, ValueError, FloatingPointError):
        return None


def fit_outcome(y, Phi, run_idx, shelf, v, prior_mean, prior_sd, *, outcome: str = "",
                basis: list[str] | None = None) -> OutcomePosterior | None:
    """결과 하나의 사후(5.1절). y: 단위 평균 (n,), Phi: 기저 행렬 (n, p), run_idx: 작기 색인(−1 = 작기 없음),
    shelf: 선반 색인(0 = 첫 선반, −1 = 선반 없음), v: 단위 분산 (n,). Cholesky가 jitter 1e-4까지 실패하거나
    수가 아닌 값이 나오면 None(호출하는 쪽이 MODEL_FAILED로 처리)."""
    Phi = np.asarray(Phi, dtype=float)
    p = Phi.shape[1]
    if len(prior_mean) != p or len(prior_sd) != p:
        raise ValueError("사전 평균·sd의 길이가 기저 수와 다르다")
    res = _posterior(y, Phi, np.asarray(run_idx, dtype=int), np.asarray(shelf, dtype=int), v, prior_mean, prior_sd)
    if res is None:
        return None
    mean, cov, _ = res
    return OutcomePosterior(outcome=outcome, basis=list(basis) if basis is not None else [f"b{i}" for i in range(p)],
                            prior_mean=[float(x) for x in prior_mean], prior_sd=[float(x) for x in prior_sd],
                            post_mean=[float(x) for x in mean], post_cov=[[float(x) for x in r] for r in cov])


# ---------------------------------------------------------------- 사전

def literature_prior(entries: Iterable[dict], space: SearchSpace, spec: SurrogatePriorSpec
                     ) -> dict[str, dict[str, list[float]]]:
    """`LAB_PLUS_LITERATURE` 1차 계수 사전(5.3절, 민감도 검사 전용). 호출하는 쪽이 확실성 높음·중간 묶음만,
    확실성은 v1 값(`certainty_before`)으로 걸러 넘긴다.

    entries: [{"setpoint_key", "outcome", "pooled_lnrr", "transfer_weight"(평균 할인 가중치), "c_level"(C 처리 수준)}]
    m₀ = pooled_lnrr × 할인 가중치 / z^C × 축소(예시 0.5), sd = max(|m₀|, 예시 0.3). 같은 (결과, 요인)이 여럿이면 m₀를 평균한다.
    반환: {결과: {설정값 키: [m₀, sd]}}."""
    dims = {d.setpoint_key: d for d in space.dimensions}
    acc: dict[tuple[str, str], list[float]] = {}
    for e in entries:
        d = dims.get(e["setpoint_key"])
        if d is None or e.get("pooled_lnrr") is None:
            continue
        zc = (float(e["c_level"]) - d.control_value) / d.width
        if abs(zc) < 1e-12:
            continue
        m0 = float(e["pooled_lnrr"]) * float(e.get("transfer_weight", 1.0)) / zc * spec.literature_shrink
        acc.setdefault((e["outcome"], d.setpoint_key), []).append(m0)
    out: dict[str, dict[str, list[float]]] = {}
    for (o, k), vals in sorted(acc.items()):
        m0 = float(np.mean(vals))
        out.setdefault(o, {})[k] = [m0, max(abs(m0), spec.literature_sd_min)]
    return out


def _prior_vectors(basis: list[str], prior: SurrogatePriorSpec, lit_o: dict | None) -> tuple[list[float], list[float]]:
    m0, sd0 = [], []
    for b in basis:
        kind, key = b.split(":", 1)
        if kind == "L":
            if prior.source == "LAB_PLUS_LITERATURE" and lit_o and key in lit_o:
                m0.append(float(lit_o[key][0]))
                sd0.append(float(lit_o[key][1]))
            else:
                m0.append(0.0)
                sd0.append(prior.linear_sd)
        elif kind == "Q":
            m0.append(0.0)
            sd0.append(prior.quadratic_sd)
        else:
            m0.append(0.0)
            sd0.append(prior.interaction_sd)
    return m0, sd0


# ---------------------------------------------------------------- 대조군 기준값

def pooled_control_baseline(units: list[UnitSummary], variance: dict[str, VarianceEstimate], targets: Iterable[str],
                            lod_bound: Iterable[str], lod_sub_rel: float, *, control_id: str = CONTROL_ID
                            ) -> ControlBaseline:
    """대조군 기준값 p̄^대조, ȳ^대조(5.1절): C·D 모든 단위의 합동 M1 최소제곱 평균(stats.round_fit, 처리 ID 그대로 대응).
    LOD_BOUND 성분은 대체값(`below_lod_relative_pct × lod_replacement_factor`, 예시)으로 둔다. 스냅숏에 고정한다."""
    lod = set(lod_bound)
    fit = round_fit(units, variance, {u.treatment_id: u.treatment_id for u in units}, control_arm=control_id)
    comp = {}
    for k in targets:
        if k in lod:
            comp[k] = float(lod_sub_rel)
        elif k in fit.outcomes:
            comp[k] = math.exp(fit.outcomes[k].ls_mean[control_id])
    fw = math.exp(fit.outcomes[FRESH_WEIGHT].ls_mean[control_id]) if FRESH_WEIGHT in fit.outcomes else None
    return ControlBaseline(composition=comp, fresh_weight_g=fw)


# ---------------------------------------------------------------- 적합

def _model_outcomes(control_baseline: ControlBaseline, lod_bound: Iterable[str]) -> list[str]:
    lod = set(lod_bound)
    return [k for k in sorted(control_baseline.composition) if k not in lod] + [FRESH_WEIGHT, INTENSITY]


def _seed_of(model_version: str) -> int:
    """표본 시드 = model_version 해시의 앞 8바이트(16진 16자리)."""
    return int(model_version.split(":", 1)[1][:16], 16)


def _fit_posteriors(cells, basis, outcomes, variance, prior, literature):
    n_dims = _n_dims(basis)
    posts, failed = {}, {}
    for o in outcomes:
        if o not in variance:
            failed[o] = "합동 분산 추정이 없음"
            continue
        arr = _arrays(cells, o, n_dims)
        if arr is None:
            failed[o] = "결과 자료가 없음"
            continue
        y, Phi, run_idx, shelf, m, n_units = arr
        ve = variance[o]
        m0, sd0 = _prior_vectors(basis, prior, (literature or {}).get(o))
        v = _cell_var(ve.unit_var, ve.plant_var or 0.0, m, n_units)
        post = fit_outcome(y, Phi, run_idx, shelf, v, m0, sd0, outcome=o, basis=basis)
        if post is None:
            failed[o] = "Cholesky 실패(jitter 1e-10~1e-4, 예시) 또는 수가 아닌 값"
            continue
        posts[o] = post
    return posts, failed


def fit_surrogate(cells: list[dict], space: SearchSpace, variance: dict[str, VarianceEstimate],
                  prior: SurrogatePriorSpec, lod_bound: Iterable[str], control_baseline: ControlBaseline,
                  lock_review_ids: Iterable[str], after_round: int, *, seed: int = 0, dropped: Iterable[dict] = (),
                  literature: dict | None = None, run_loso: bool = True, loso_z: float = LOSO_Z,
                  loso_min_settings: int = LOSO_MIN_SETTINGS) -> SurrogateSnapshot:
    """대리 모델 스냅숏(5장).

    - 모형화하는 결과 = control_baseline.composition의 성분 가운데 LOD_BOUND가 아닌 것 + FRESH_WEIGHT + INTENSITY.
      composition에는 LOD_BOUND 성분의 대체값도 넣는다(예측에서 그 값으로 고정한다).
    - status: MODEL_FAILED(탐색 차원 없음, 기준값 없음, 분산·자료 없음, Cholesky 실패) > MODEL_WARNING(LOSO |z| > 2.5)
      > INSUFFICIENT(LOSO 설정 < 4, 표시만) > OK. 임계값은 예시다.
    - model_version = SHA-256(정렬 JSON: 잠금 승인 ID, 탐색 공간 버전·내용, 기저, 사전, 분산 추정, LOD_BOUND, 시드(seed =
      d_input.seed), 칸, 대조군 기준값, 문헌 사전). snap.seed(표본 시드)는 그 해시의 앞 8바이트다.
    - diagnostics: {loso, loso_max_abs_z, loso_settings, failed, n_cells, n_settings, outcomes, dims, base_seed,
      literature, ...}. dims에는 차원별 {key, control_value, width, step}을 남겨 스냅숏만으로 좌표를 바꿀 수 있게 한다.
    """
    dims = space.dimensions
    basis = basis_names(dims) if dims else []
    lod = sorted(set(lod_bound))
    outcomes = _model_outcomes(control_baseline, lod)
    dropped = list(dropped)
    trace = [f"기저 {len(basis)}개: {basis}",
             f"사전({prior.source}, 예시): 1차 sd {prior.linear_sd}, 2차 sd {prior.quadratic_sd}, "
             f"상호작용 sd {prior.interaction_sd}",
             f"칸 {len(cells)}개 사용, {len(dropped)}개 제외"]
    failed: dict[str, str] = {}
    if not dims:
        failed["*"] = "탐색 차원이 없다"
    missing_lod = [k for k in lod if k not in control_baseline.composition]
    if missing_lod:
        failed["*lod"] = f"LOD_BOUND 성분의 대체값이 기준값에 없다: {missing_lod}"
    if control_baseline.fresh_weight_g is None or not control_baseline.fresh_weight_g > 0:
        failed["*baseline"] = "대조군 생체중 기준값이 없다"
    if any(not v > 0 for v in control_baseline.composition.values()):
        failed["*composition"] = "대조군 조성 기준값에 0 이하가 있다"
    posts: dict[str, OutcomePosterior] = {}
    if not failed:
        posts, f2 = _fit_posteriors(cells, basis, outcomes, variance, prior, literature)
        failed.update(f2)
    real =[c for c in cells if not c.get("pseudo")]
    settings = sorted({c["treatment_id"] for c in real})
    diag = {"failed": failed, "n_cells": len(cells), "n_settings": len(settings), "outcomes": outcomes,
            "dims": [{"key": d.setpoint_key, "control_value": d.control_value, "width": d.width, "step": d.step}
                     for d in dims],
            "base_seed": int(seed), "literature": literature, "loso": [], "loso_max_abs_z": None,
            "loso_settings": 0, "loso_z_limit": loso_z, "loso_min_settings": loso_min_settings,
            "is_example": True}
    if failed:
        status = "MODEL_FAILED"
        trace.append(f"MODEL_FAILED: {failed}")
    else:
        status = "OK"
        if run_loso:
            res = loso(cells, space, variance, prior, outcomes=outcomes, literature=literature)
            zs = [abs(r["z"]) for r in res if r["z"] is not None]
            n_set = len({r["treatment_id"] for r in res})
            diag.update(loso=res, loso_max_abs_z=max(zs) if zs else None, loso_settings=n_set)
            if zs and max(zs) > loso_z:
                status = "MODEL_WARNING"
                trace.append(f"LOSO |z| 최대 {max(zs):.3g} > {loso_z}(예시) → MODEL_WARNING(보수 모드)")
            elif n_set < loso_min_settings:
                status = "INSUFFICIENT"
                trace.append(f"LOSO 설정 {n_set}개 < {loso_min_settings}(예시) → INSUFFICIENT(표시만)")
            if n_set < loso_min_settings:
                diag["loso_insufficient"] = True
            trace.append("LOSO 포함률이 낮아도 구간을 자동으로 넓히지 않는다(설계 5.4절)")
    payload = {"lock_review_ids": sorted(set(lock_review_ids)), "space_version": space.version,
               "space": content_hash(space), "basis": basis, "prior": prior.model_dump(mode="json"),
               "variance": {o: variance[o].model_dump(mode="json") for o in sorted(variance)},
               "lod_bound": lod, "seed": int(seed), "cells": cells,
               "control_baseline": control_baseline.model_dump(mode="json"), "literature": literature,
               "after_round": int(after_round)}
    model_version = content_hash(payload)
    return SurrogateSnapshot(
        model_version=model_version, after_round=after_round, lock_review_ids=sorted(set(lock_review_ids)),
        space_version=space.version, prior=prior, variance={o: variance[o] for o in sorted(variance)},
        outcomes=posts, lod_bound=lod, control_baseline=control_baseline, cells_used=list(cells),
        cells_dropped=dropped, diagnostics=diag, status=status, seed=_seed_of(model_version), trace=trace)


def refit(snap: SurrogateSnapshot, space: SearchSpace, *, prior: SurrogatePriorSpec | None = None,
          literature: dict | None = None, run_loso: bool = False) -> SurrogateSnapshot:
    """같은 칸·분산·기준값으로 사전만 바꿔 다시 적합한다(민감도 검사용, 6.7절). literature가 None이면 스냅숏의 것을 쓴다."""
    return fit_surrogate(
        snap.cells_used, space, snap.variance, prior or snap.prior, snap.lod_bound, snap.control_baseline,
        snap.lock_review_ids, snap.after_round, seed=snap.diagnostics.get("base_seed", 0), dropped=snap.cells_dropped,
        literature=literature if literature is not None else snap.diagnostics.get("literature"), run_loso=run_loso)


# ---------------------------------------------------------------- 표본

def draw_coefficients(snap: SurrogateSnapshot, rng: np.random.Generator, n_var: int, n_coef: int
                      ) -> dict[str, np.ndarray]:
    """결과마다 계수 표본 (n_var·n_coef, 기저 수). ω²_s = ν·ω̂²/χ²_ν(척도 역카이제곱)를 n_var개 뽑고, 그때마다
    사후를 정확히 다시 계산해 n_coef개씩 뽑는다. 결과 이름 순서로 rng를 쓴다(결과 사이 상관 0).
    Cholesky가 실패하면 numpy.linalg.LinAlgError(호출하는 쪽이 MODEL_FAILED로 처리)."""
    if snap.status == "MODEL_FAILED":
        raise ValueError("MODEL_FAILED 스냅숏으로는 표본을 뽑지 않는다")
    if n_var < 1 or n_coef < 1:
        raise ValueError("표본 수는 1 이상이어야 한다")
    out = {}
    for o in sorted(snap.outcomes):
        post = snap.outcomes[o]
        n_dims = _n_dims(post.basis)
        arr = _arrays(snap.cells_used, o, n_dims)
        if arr is None:
            raise ValueError(f"{o}: 결과 자료가 없다")
        y, Phi, run_idx, shelf, m, n_units = arr
        ve = snap.variance[o]
        nu = ve.unit_var_df
        omega2 = nu * ve.unit_var / rng.chisquare(nu, size=n_var)
        p = len(post.basis)
        eps = rng.standard_normal((n_var, n_coef, p))
        draws = np.empty((n_var * n_coef, p))
        for s in range(n_var):
            res = _posterior(y, Phi, run_idx, shelf, _cell_var(float(omega2[s]), ve.plant_var or 0.0, m, n_units),
                             post.prior_mean, post.prior_sd)
            if res is None:
                raise np.linalg.LinAlgError(f"{o}: 분산 표본 {s}의 사후 Cholesky 실패")
            mean, _, Linv = res
            draws[s * n_coef:(s + 1) * n_coef] = mean + eps[s] @ Linv
        out[o] = draws
    return out


def sample_seed_rng(snap: SurrogateSnapshot) -> np.random.Generator:
    """스냅숏 표본 난수(시드 = model_version 해시 앞 8바이트)."""
    return np.random.default_rng(snap.seed)


def sample_outcomes(snap: SurrogateSnapshot, Z, rng: np.random.Generator, n_var: int, n_coef: int
                    ) -> dict[str, np.ndarray]:
    """정규화 좌표 Z (점 수, 차원 수)에서 결과별 log 대비(같은 차수 대조군 대비) 표본 (n_var·n_coef, 점 수)."""
    coefs = draw_coefficients(snap, rng, n_var, n_coef)
    n_dims = len(snap.diagnostics.get("dims", [])) or _n_dims(next(iter(snap.outcomes.values())).basis)
    P = phi(Z, n_dims)
    return {o: c @ P.T for o, c in coefs.items()}


# ---------------------------------------------------------------- 예측 지표

def _scores(d, d_ctrl, y, y_ctrl, floor, k, r):
    """(향 점수, 수량 점수). C `desirability`와 같은 식."""
    d, d_ctrl, y, y_ctrl = (np.asarray(x, dtype=float) for x in (d, d_ctrl, y, y_ctrl))
    with np.errstate(divide="ignore", invalid="ignore"):
        a = np.clip(1.0 - d / (k * d_ctrl), 0.0, 1.0)
        denom = r * y_ctrl - floor
        q_lin = np.clip((y - floor) / np.where(denom > 0, denom, 1.0), 0.0, 1.0)
    q = np.where(denom > 0, q_lin, np.where(y >= floor, 1.0, 0.0))
    return a, q


def desirability_array(d, d_ctrl, y, y_ctrl, floor: float, k: float, r: float, w_aroma: float, w_yield: float
                       ) -> np.ndarray:
    """바람직도 D = clip(1 − d/(k·d_ctrl), 0, 1)^w_향 · clip((y − 하한)/(r·y_ctrl − 하한), 0, 1)^w_수량.
    C `stage_c.analysis.desirability`와 같은 값이다(r·y_ctrl ≤ 하한이면 수량 점수는 y ≥ 하한일 때 1, 아니면 0).
    대조군 거리가 0이면 NaN(C는 None). 배열끼리 broadcast한다. k = 2, r = 1.2, 가중치 0.6·0.4는 예시·사용자 결정값."""
    a, q = _scores(d, d_ctrl, y, y_ctrl, floor, k, r)
    D = a ** w_aroma * q ** w_yield
    return np.where(np.asarray(d_ctrl, dtype=float) == 0, np.nan, D)


class UndefinedAromaScore(ValueError):
    """목표 성분 수나 대조군 거리 때문에 향 점수를 정의할 수 없다."""


def metrics_from(get_f: Callable[[str], np.ndarray], shape, snap: SurrogateSnapshot, form: PurposeForm,
                 d_input: StageDInput, exclude_lod_from_distance: bool) -> dict:
    """`predict_metrics`의 본체. get_f(결과)가 그 결과의 log 대비 표본(shape 모양)을 돌려준다. 결과 하나씩 불러
    거리 제곱을 누적하므로(d² = Σa² − (Σa)²/K, a = log p − log 목표) 큰 격자에서도 메모리를 적게 쓴다."""
    targets ={c.compound_id: float(c.target_pct) for c in form.target_aroma.compounds if c.target_pct > 0}
    comp = snap.control_baseline.composition
    lod = set(snap.lod_bound)
    keys = [k for k in sorted(targets) if not (exclude_lod_from_distance and k in lod)]
    missing = [k for k in keys if comp.get(k) is None or not comp[k] > 0]
    if missing:
        raise ValueError(f"대조군 조성 기준값이 없는 목표 성분: {missing}")
    if len(keys) < 2:
        raise UndefinedAromaScore("향 거리를 계산할 목표 성분이 2개 미만이다")
    s1, s2 = np.zeros(shape), np.zeros(shape)
    c1 = c2 = 0.0
    for k in keys:
        a0 = math.log(comp[k]) - math.log(targets[k])
        c1 += a0
        c2 += a0 * a0
        if k in lod:
            s1 += a0
            s2 += a0 * a0
        else:
            a = get_f(k) + a0
            s1 += a
            a *= a
            s2 += a
            del a
    K = len(keys)
    s1 *= s1
    s1 /= K
    s2 -= s1
    del s1
    np.maximum(s2, 0.0, out=s2)
    d = np.sqrt(s2, out=s2)
    d_ctrl = math.sqrt(max(c2 - c1 * c1 / K, 0.0))
    if not d_ctrl > 0:
        raise UndefinedAromaScore("대조군 기준 향 거리가 0이라 바람직도를 정의할 수 없다")
    y_ctrl = float(snap.control_baseline.fresh_weight_g)
    y = np.exp(get_f(FRESH_WEIGHT)) * y_ctrl
    I = np.exp(get_f(INTENSITY))
    kd, r = d_input.desirability["aroma_ref_multiple"], d_input.desirability["yield_ref_ratio"]
    floor = form.yield_floor_g_per_plant
    w = form.objective_weights
    A, Q = _scores(d, d_ctrl, y, y_ctrl, floor, kd, r)
    D = A ** w.aroma_proximity * Q ** w.yield_
    a0, q0 = _scores(d_ctrl, d_ctrl, y_ctrl, y_ctrl, floor, kd, r)
    acc = form.acceptance
    F = (d <= acc.aroma_distance_max) & (y >= acc.yield_min_g_per_plant) & (I >= acc.intensity_min_ratio)
    return {"d": d, "y": y, "I": I, "D": D, "F": F, "A": A, "Q": Q, "d_ctrl": d_ctrl, "y_ctrl": y_ctrl,
            "D_ctrl": float(a0 ** w.aroma_proximity * q0 ** w.yield_), "distance_keys": keys}


def predict_metrics(snap: SurrogateSnapshot, samples: dict[str, np.ndarray], form: PurposeForm, d_input: StageDInput,
                    *, exclude_lod_from_distance: bool = False) -> dict:
    """결과별 log 대비 표본 → 지표 표본(5.1절). 반환 {d, y, I, D, F, A(향 점수), Q(수량 점수)}는 표본과 같은 모양이고,
    d_ctrl·y_ctrl·D_ctrl은 대조군(z = 0) 스칼라다. F = 합격 기준 3개의 결합 충족(표본별, 독립 곱이 아니다).
    LOD_BOUND 성분은 대체값으로 고정하고, exclude_lod_from_distance면 거리 계산에서 뺀다(6.7절 민감도 3)."""
    shape = np.asarray(samples[FRESH_WEIGHT]).shape
    return metrics_from(lambda o: np.array(samples[o], dtype=float), shape, snap, form, d_input,
                         exclude_lod_from_distance)


def predict_point(snap: SurrogateSnapshot, point: dict[str, float], form: PurposeForm, d_input: StageDInput, *,
                  noise_multiplier: float = 0.0, m: dict[str, int] | None = None, coefs: dict | None = None
                  ) -> dict[str, dict]:
    """점 하나의 지표별 {mean, sd, lo80, hi80, scale}(원장 예측 재료, 8.4절). 같은 차수 대조군 대비이며 절대 수준은 내지 않는다.

    - 성분·FRESH_WEIGHT·INTENSITY: Δlog(scale LOG), AROMA_DISTANCE: log(d(x)/d(0))(LOG), DESIRABILITY: D(x)(LINEAR)
    - noise_multiplier: 그 차수 설계의 대비 분산 배수(유든 4/3, 교차 1). 0보다 크면 결과마다
      N(0, 배수·(ω̂² + ψ̂²/m)) 관측 잡음을 표본에 더한다(모형 + 설계 잡음). 대조군 거리의 잡음은 넣지 않는다(근사).
    - m: 결과별 단위 안 식물 수(없으면 스냅숏 칸의 중앙값).
    표본은 스냅숏 시드로 뽑으므로 같은 입력이면 같은 값이다."""
    z = point_z(snap, point)
    if coefs is None:
        coefs = draw_coefficients(snap, sample_seed_rng(snap), d_input.mc_variance_draws, d_input.mc_coef_draws)
    P = phi(z.reshape(1, -1), len(z))
    f = {o: (c @ P.T) for o, c in coefs.items()}          # (S, 1)
    if noise_multiplier > 0:
        rng = np.random.default_rng([snap.seed, 8, 4])
        mm = typical_m(snap) | dict(m or {})
        for o in sorted(f):
            ve = snap.variance[o]
            sd = math.sqrt(noise_multiplier * ve.unit_variance(max(int(mm.get(o, 1)), 1)))
            f[o] = f[o] + rng.normal(0.0, sd, size=f[o].shape)
    met = metrics_from(lambda o: np.array(f[o], dtype=float), f[FRESH_WEIGHT].shape, snap, form, d_input, False)
    out = {}

    def _put(name, arr, scale):
        a = np.asarray(arr, dtype=float).reshape(-1)
        lo, hi = np.quantile(a, [0.1, 0.9])
        out[name] = {"mean": float(a.mean()), "sd": float(a.std(ddof=1)) if a.size > 1 else 0.0,
                     "lo80": float(lo), "hi80": float(hi), "scale": scale}

    for o in sorted(f):
        _put(o, f[o], "LOG")
    _put("AROMA_DISTANCE", np.log(met["d"] / met["d_ctrl"]), "LOG")
    _put("DESIRABILITY", met["D"], "LINEAR")
    return out


def typical_m(snap: SurrogateSnapshot) -> dict[str, int]:
    """결과별 단위 안 식물 수 m의 중앙값(가상 관측·검출 가능 차이·원장 잡음에 쓴다). 자료가 없으면 1."""
    out = {}
    for o in snap.outcomes:
        ms = [int(c["m"][o]) for c in snap.cells_used if not c.get("pseudo") and o in c.get("m", {})]
        out[o] = max(int(np.median(ms)), 1) if ms else 1
    return out


def point_z(snap: SurrogateSnapshot, point) -> np.ndarray:
    """점(dict) 또는 정규화 좌표(배열) → 정규화 좌표. dict면 스냅숏의 차원 정보(diagnostics.dims)로 바꾼다.
    빠진 차원은 대조군 값으로 둔다."""
    dims = snap.diagnostics.get("dims", [])
    if isinstance(point, dict):
        return np.array([(float(point.get(d["key"], d["control_value"])) - d["control_value"]) / d["width"]
                         for d in dims], dtype=float)
    z = np.asarray(point, dtype=float).reshape(-1)
    if z.shape[0] != len(dims):
        raise ValueError("정규화 좌표의 차원 수가 스냅숏과 다르다")
    return z


# ---------------------------------------------------------------- LOSO

def loso(cells: list[dict], space: SearchSpace, variance: dict[str, VarianceEstimate], prior: SurrogatePriorSpec, *,
         outcomes: Iterable[str] | None = None, literature: dict | None = None) -> list[dict]:
    """설정 하나 빼고 예측(5.4절). 대조군(z = 0)이 아닌 설정마다 그 설정의 칸을 빼고 다시 적합해 그 설정의
    대조군 대비 대비를 예측하고, 관측 대비(작기 + 선반 + 설정 고정효과 가중 최소제곱, 가중치 1/v)와 비교한다.
    z = (관측 − 예측)/√(관측 분산 + 예측 분산). 행 {treatment_id, outcome, z_point, observed, observed_var,
    predicted, predicted_var, z}(관측을 추정할 수 없으면 z는 None)."""
    dims = space.dimensions
    basis = basis_names(dims)
    n_dims = len(dims)
    real = [c for c in cells if not c.get("pseudo")]
    ctrl = {c["treatment_id"] for c in real if all(abs(x) < 1e-12 for x in c["z"])}
    settings = sorted({c["treatment_id"] for c in real} - ctrl)
    if not ctrl or not settings:
        return []
    zpt = {c["treatment_id"]: c["z"] for c in real}
    outs = list(outcomes) if outcomes is not None else sorted({o for c in real for o in c["y"]} & set(variance))
    res = []
    for o in outs:
        if o not in variance:
            continue
        ve = variance[o]
        use = [c for c in real if o in c["y"]]
        if not use:
            continue
        shelves = sorted({c["shelf_id"] for c in use})
        rows, w = [], []
        for c in use:
            row = {"y": c["y"][o], f"R:{c['run_no']}": 1.0}
            if c["shelf_id"] != shelves[0]:
                row[f"SH:{c['shelf_id']}"] = 1.0
            if c["treatment_id"] not in ctrl:
                row[f"T:{c['treatment_id']}"] = 1.0
            rows.append(row)
            w.append(1.0 / ve.unit_variance(max(int(c["m"].get(o, 1)), 1)))
        present = sorted({c["treatment_id"] for c in use} - ctrl)
        cols = ([f"R:{r}" for r in sorted({c["run_no"] for c in use})] + [f"SH:{s}" for s in shelves[1:]]
                + [f"T:{t}" for t in present])
        fit = fit_ols(rows, cols, weights=w)
        m0, sd0 = _prior_vectors(basis, prior, (literature or {}).get(o))
        for s in present:
            rest = [c for c in use if c["treatment_id"] != s]
            arr = _arrays(rest, o, n_dims)
            zs = np.array(zpt[s], dtype=float)
            ps = phi(zs.reshape(1, -1), n_dims)[0]
            if arr is None:
                pm, pv = float(ps @ np.array(m0)), float(ps @ np.diag(np.array(sd0) ** 2) @ ps)
            else:
                y, Phi, run_idx, shelf, m, n_units = arr
                post = _posterior(y, Phi, run_idx, shelf, _cell_var(ve.unit_var, ve.plant_var or 0.0, m, n_units),
                                  m0, sd0)
                if post is None:
                    continue
                pm, pv = float(ps @ post[0]), float(ps @ post[1] @ ps)
            if fit is None:
                obs, ov, z = None, None, None
            else:
                obs, se = contrast(fit, {f"T:{s}": 1.0})
                ov = se * se
                z = (obs - pm) / math.sqrt(ov + pv) if ov + pv > 0 else None
            res.append({"treatment_id": s, "outcome": o, "z_point": list(zpt[s]), "observed": obs,
                        "observed_var": ov, "predicted": pm, "predicted_var": pv, "z": z})
    return res


# ---------------------------------------------------------------- kriging believer

def condition_on(snap: SurrogateSnapshot, point, n_units: int = BELIEVER_UNITS) -> SurrogateSnapshot:
    """kriging believer(6.4절 두 번째 후보): point에서 사후 평균값을 단위 n_units개 잡음(v/n_units)으로 관측했다고 보고
    계수 사후를 갱신한 스냅숏. 베이지안 선형에서는 계수 사후의 순위 1 갱신이고, 평균은 바뀌지 않으며 그 점 근처의
    불확실성만 줄어든다. 가상 관측은 작기·선반 효과가 없는 칸(pseudo)으로 cells_used에 들어가 표본 계산에도 반영된다.
    model_version은 원래 버전과 가상 관측으로 새로 만든다(원장 예측에는 원래 스냅숏을 쓴다)."""
    if snap.status == "MODEL_FAILED":
        raise ValueError("MODEL_FAILED 스냅숏은 갱신하지 않는다")
    if n_units < 1:
        raise ValueError("가상 관측 단위 수는 1 이상이어야 한다")
    z = point_z(snap, point)
    P = phi(z.reshape(1, -1), len(z))[0]
    mm = typical_m(snap)
    dims = snap.diagnostics.get("dims", [])
    pseudo = {"cell_id": "BELIEVER", "pseudo": True, "run_no": None, "round_no": None, "shelf_id": None,
              "treatment_id": "BELIEVER", "point": {d["key"]: float(d["control_value"] + zj * d["width"])
                                                    for d, zj in zip(dims, z)},
              "z": [float(x) for x in z], "y": {o: float(P @ np.array(p.post_mean)) for o, p in snap.outcomes.items()},
              "m": {o: mm[o] for o in snap.outcomes}, "n_units": int(n_units)}
    cells = list(snap.cells_used) + [pseudo]
    basis = next(iter(snap.outcomes.values())).basis
    posts = {}
    for o, old in snap.outcomes.items():
        arr = _arrays(cells, o, _n_dims(basis))
        y, Phi, run_idx, shelf, m, nu = arr
        ve = snap.variance[o]
        post = fit_outcome(y, Phi, run_idx, shelf, _cell_var(ve.unit_var, ve.plant_var or 0.0, m, nu),
                           old.prior_mean, old.prior_sd, outcome=o, basis=old.basis)
        if post is None:
            raise np.linalg.LinAlgError(f"{o}: 가상 관측 갱신 Cholesky 실패")
        posts[o] = post
    mv = content_hash({"base_model_version": snap.model_version, "believer": pseudo})
    return snap.model_copy(update={
        "model_version": mv, "outcomes": posts, "cells_used": cells, "seed": _seed_of(mv),
        "trace": list(snap.trace) + [f"kriging believer: {pseudo['point']}에 사후 평균을 단위 {n_units}개 잡음으로 "
                                     f"가상 관측(예시)해 갱신, 원래 버전 {snap.model_version}"]})
