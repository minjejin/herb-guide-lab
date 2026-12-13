"""D 단계 통계 도구(결정론). 설계 docs/decisions/stage_d_design.md 8.1·8.2절.

- t 분포: `t_cdf`는 정칙화 불완전 베타 함수(연분수, `math.lgamma`)로, `t_quantile_exact`는 그 누적확률을
  이분법으로 풀어 구한다. 자유도 5 미만에서도 정확하다. C의 Cornish-Fisher 근사(`stage_c.analysis.t_quantile`)는
  C 결과가 바뀌지 않게 그대로 둔다.
- 최소제곱: `fit_ols`는 C `fit_treatment`(열 [1, T, S, R] 고정)를 열 이름과 가중치로 일반화한 것이다.
- 측정 모형 M1(판정 전용): 실험 단위 = 선반×작기. 식물은 반복으로 세지 않는다(가반복 방지).
  ȳ_u = α_작기 + s·1[선반] + θ_설정 + e,  Var(e) = ω² + ψ²/m_u.
- 분산 사전(ν₀, ω₀², 작기 간 분산 사전)은 `VariancePriorSpec`의 예시값이다.
- 난수는 호출하는 쪽이 넘긴 numpy Generator(고정 시드)만 쓴다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from herb_ai.core.composition import substituted_rel
from herb_ai.domain.round_d import FRESH_WEIGHT, INTENSITY, UnitSummary, VarianceEstimate, VariancePriorSpec

INTERCEPT = "1"   # fit_ols 열 이름 "1"은 상수항이다(C 행 ["1", "T", "S", "R"]과 같다)


# ---------------------------------------------------------------- t 분포

def _betacf(a: float, b: float, x: float) -> float:
    """정칙화 불완전 베타 함수의 연분수(수정 Lentz 방법)."""
    tiny, eps = 1e-300, 1e-15
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1001):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            return h
    raise ArithmeticError("불완전 베타 함수의 연분수가 수렴하지 않았다")


def betainc_regularized(a: float, b: float, x: float) -> float:
    """I_x(a, b). a, b > 0, 0 ≤ x ≤ 1."""
    if a <= 0 or b <= 0:
        raise ValueError("베타 함수 모수는 0보다 커야 한다")
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_cdf(t: float, df: int) -> float:
    """t 분포 누적확률 P(T ≤ t), 자유도 df > 0."""
    if df is None or not df > 0:
        raise ValueError("t 분포 자유도는 0보다 커야 한다")
    if math.isnan(t):
        raise ValueError("t 값이 NaN이다")
    if math.isinf(t):
        return 1.0 if t > 0 else 0.0
    if t == 0:
        return 0.5
    x = df / (df + t * t)
    tail = 0.5 * betainc_regularized(df / 2.0, 0.5, x)
    return 1.0 - tail if t > 0 else tail


def t_quantile_exact(p: float, df: int) -> float:
    """t 분포 분위수. t_cdf를 이분법으로 푼다(자유도 1에서도 정확)."""
    if not 0.0 < p < 1.0:
        raise ValueError("확률은 0과 1 사이여야 한다")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_quantile_exact(1.0 - p, df)
    hi = 1.0
    while t_cdf(hi, df) < p:
        hi *= 2.0
        if hi > 1e15:
            raise ArithmeticError("t 분위수를 찾지 못했다")
    lo = 0.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-13 * max(1.0, hi):
            break
    return 0.5 * (lo + hi)


def t_interval(est: float, se: float, df: int, level: float = 0.95) -> tuple[float, float]:
    """양측 t 구간 est ± t_(1+level)/2(df)·se."""
    q = t_quantile_exact(0.5 + level / 2.0, df)
    return est - q * se, est + q * se


# ---------------------------------------------------------------- 최소제곱

@dataclass(frozen=True)
class OlsFit:
    """(가중) 최소제곱 결과. `xtwx_inv` = (XᵀWX)⁻¹, `rss` = Σ w·잔차². 가중치를 1/분산으로 주면
    계수 공분산은 `xtwx_inv` 그대로이고(var_scale=1), 가중치가 없으면 σ̂² = rss/df_resid를 곱한다."""
    columns: tuple[str, ...]
    coef: dict[str, float]
    xtwx_inv: np.ndarray
    rank: int
    n: int
    df_resid: int
    rss: float
    weighted: bool

    @property
    def sigma2(self) -> float | None:
        return self.rss / self.df_resid if self.df_resid > 0 else None


def design_matrix(rows: list[dict], columns: list[str]) -> np.ndarray:
    """행 dict → 설계 행렬. 열 "1"은 상수항, 행에 없는 열은 0(더미 부호화)."""
    X = np.zeros((len(rows), len(columns)))
    for i, r in enumerate(rows):
        for j, c in enumerate(columns):
            v = 1.0 if c == INTERCEPT else r.get(c, 0.0)
            if v is None or not math.isfinite(float(v)):
                raise ValueError(f"설계 행렬 값이 수가 아니다: {c}")
            X[i, j] = float(v)
    return X


def fit_ols(rows: list[dict], columns: list[str], *, y_key: str = "y", weights=None) -> OlsFit | None:
    """y = Xβ + e의 (가중) 최소제곱. 계수 행렬의 순위가 열 수보다 작으면(식별 불가) None."""
    columns = list(columns)
    if not rows or not columns or len(set(columns)) != len(columns):
        return None
    X = design_matrix(rows, columns)
    y = np.array([r[y_key] for r in rows], dtype=float)
    if not np.all(np.isfinite(y)):
        raise ValueError("결과값에 NaN·무한대가 있다")
    if weights is None:
        w = np.ones(len(rows))
    else:
        w = np.asarray(weights, dtype=float)
        if w.shape != (len(rows),) or not np.all(np.isfinite(w)) or np.any(w <= 0):
            raise ValueError("가중치는 행마다 0보다 큰 수여야 한다")
    sw = np.sqrt(w)
    Xw = X * sw[:, None]
    rank = int(np.linalg.matrix_rank(Xw))
    if rank < len(columns):
        return None
    beta, *_ = np.linalg.lstsq(Xw, y * sw, rcond=None)
    inv = np.linalg.inv(Xw.T @ Xw)
    resid = y - X @ beta
    return OlsFit(columns=tuple(columns), coef={c: float(b) for c, b in zip(columns, beta)}, xtwx_inv=inv,
                  rank=rank, n=len(rows), df_resid=len(rows) - len(columns), rss=float(np.sum(w * resid ** 2)),
                  weighted=weights is not None)


def _cvec(columns, c: dict[str, float]) -> np.ndarray:
    unknown = set(c) - set(columns)
    if unknown:
        raise ValueError(f"모형에 없는 열: {sorted(unknown)}")
    return np.array([float(c.get(k, 0.0)) for k in columns])


def contrast(fit: OlsFit, c: dict[str, float], var_scale: float = 1.0) -> tuple[float, float]:
    """대비 Σ c_j β_j의 (추정값, 표준오차). 분산 = var_scale · cᵀ(XᵀWX)⁻¹c."""
    v = _cvec(fit.columns, c)
    est = float(sum(v[i] * fit.coef[k] for i, k in enumerate(fit.columns)))
    var = float(var_scale * v @ fit.xtwx_inv @ v)
    return est, math.sqrt(max(var, 0.0))


def cell_multiplier(design_rows: list[dict], columns: list[str], c: dict[str, float]) -> float:
    """단위 분산 v가 같을 때 대비 분산의 배수 cᵀ(XᵀX)⁻¹c(예: 유든 3작기 처리 대비 4/3, C 교차 1)."""
    X = design_matrix(design_rows, list(columns))
    if np.linalg.matrix_rank(X) < len(columns):
        raise ValueError("설계로 식별할 수 없는 모형이다")
    v = _cvec(list(columns), c)
    return float(v @ np.linalg.inv(X.T @ X) @ v)


# ---------------------------------------------------------------- 실험 단위 요약

def unit_summaries(plant_rows: list[dict], outcomes: list[str], lod_sub_rel: float, *,
                   planned: dict[tuple[int, str], int]) -> list[UnitSummary]:
    """식물 행 → 선반×작기 단위 요약(설계 8.1절 단위 평균).

    식물 행 형식(파이프라인이 승인 잠금 사본에서 만든다. 잠금에서 제외한 식물은 행을 만들지 않는다):
      {"run_no": int, "round_no": int, "shelf_id": str, "treatment_id": str, "plant_id": str,
       "fw": float | None,            # 주당 생체중(g). None·0 이하는 생체중 결과에서 뺀다
       "rel": dict[str, float],       # GC-MS 식물의 성분 상대 조성(%)(C `_plant_rows`와 같은 정의: 매핑된 성분
                                      #   전체 합 대비). GC-MS 결과가 없는 식물은 {}
       "measured": list[str],         # 잠금에서 측정한 목표 성분(미검출 포함). 구형 요약 입력은 생략 가능
       "detected": list[str],         # 검출된 목표 성분(`core.composition.is_detected`). 구형 요약 입력은 생략 가능
       "abs_total": float | None}     # GC-MS 식물의 목표 성분 절대 함량 합(잠금 단위 그대로, 미검출은
                                      #   검출 한계 × 대체 계수. `StageC._plant_conc`로 계산). 없으면 None
    결과: FRESH_WEIGHT = log 생체중, INTENSITY = log(abs_total), 그 밖 이름 = 그 성분의 log 상대 조성.
    상대 조성은 `herb_ai.core.composition.substituted_rel` 규칙을 따른다: "detected"에 있는 성분은 측정값 그대로,
    미검출 성분은 총함량과 무관한 고정 대체값 lod_sub_rel, "detected" 키가 없는 구형 행은 max(측정값, lod_sub_rel).
    잠금에서 목표 성분을 측정하지 않았거나 대체 후에도 양수 조성이 없으면 GC-MS에서만 제외한다.
    planned: {(run_no, shelf_id): 계획한 GC-MS 시료 수}(계획서 기준, 제외 전). 행이 없는 단위는 만들지 않는다.
    단위 안의 처리 ID·차수가 서로 다르면 ValueError.
    """
    if not lod_sub_rel > 0:
        raise ValueError("미검출 대체값은 0보다 커야 한다")
    targets = set(outcomes) - {FRESH_WEIGHT, INTENSITY}

    def complete_profile(row: dict) -> bool:
        rel = row.get("rel")
        if not rel:
            return False
        if "measured" not in row and "detected" not in row:
            return True  # 기존 요약 입력은 미측정과 미검출을 구별할 수 없다.
        return targets.issubset(row.get("measured", rel)) and all(rel.get(k, 0) > 0 for k in targets)

    groups: dict[tuple[int, str], list[dict]] = {}
    for r in plant_rows:
        groups.setdefault((int(r["run_no"]), str(r["shelf_id"])), []).append(r)
    out = []
    for (run_no, shelf), rows in groups.items():
        tids = {r["treatment_id"] for r in rows}
        rounds = {int(r["round_no"]) for r in rows}
        if len(tids) != 1 or len(rounds) != 1:
            raise ValueError(f"작기 {run_no} 선반 {shelf}: 한 단위에 처리나 차수가 둘 이상이다")
        fw = [math.log(r["fw"]) for r in rows if r.get("fw") is not None and r["fw"] > 0]
        gc = [r for r in rows if complete_profile(r)]
        y, within, n_obs = {}, {}, {}
        for o in outcomes:
            if o == FRESH_WEIGHT:
                vals = fw
            elif o == INTENSITY:
                vals = [math.log(r["abs_total"]) for r in gc if r.get("abs_total") is not None and r["abs_total"] > 0]
            else:
                vals = [math.log(substituted_rel(r["rel"], o, r.get("detected"), lod_sub_rel)) for r in gc]
            n_obs[o] = len(vals)
            y[o] = float(np.mean(vals)) if vals else None
            within[o] = float(np.var(vals, ddof=1)) if len(vals) >= 2 else None
        out.append(UnitSummary(run_no=run_no, round_no=rounds.pop(), shelf_id=shelf, treatment_id=tids.pop(),
                               n_fw=len(fw), n_gcms=len(gc), n_gcms_planned=int(planned.get((run_no, shelf), 0)),
                               y=y, within_var=within, n_obs=n_obs))
    return sorted(out, key=lambda u: (u.round_no, u.run_no, u.shelf_id))


# ---------------------------------------------------------------- 합동 분산

def _unit_design(units: list[UnitSummary], outcome: str, effect_of, ref_effect: str
                 ) -> tuple[list[dict], list[str], list[int], list[str]]:
    """측정 모형 M1의 단위 행: 작기 더미(상수항 대신), 기준이 아닌 선반 더미, 기준이 아닌 처리 더미."""
    runs = sorted({u.run_no for u in units})
    shelves = sorted({u.shelf_id for u in units})
    effects = sorted({effect_of(u) for u in units} - {ref_effect})
    cols = [f"R:{r}" for r in runs] + [f"SH:{s}" for s in shelves[1:]] + [f"T:{e}" for e in effects]
    rows = []
    for u in units:
        row = {"y": u.y[outcome], f"R:{u.run_no}": 1.0}
        if u.shelf_id != shelves[0]:
            row[f"SH:{u.shelf_id}"] = 1.0
        if effect_of(u) != ref_effect:
            row[f"T:{effect_of(u)}"] = 1.0
        rows.append(row)
    return rows, cols, runs, shelves


def pooled_variance(units: list[UnitSummary], prior: VariancePriorSpec) -> dict[str, VarianceEstimate]:
    """C·D 모든 단위로 결과마다 ψ², ω², 작기 간 분산을 합동 추정하고 사전과 합친다(설계 8.1절).

    - ψ²: 단위 안 식물 분산의 합동값, 자유도 Σ(m_u − 1).
    - ω²: 단위 평균에 M1(작기 + 선반 + 설정, 설정마다 θ 하나)을 최소제곱으로 맞춘 잔차의 적률법.
      E[RSS] = ω²·ν_res + ψ²·Σ(1 − h_uu)/m_u 이므로 ω_res² = max(0, (RSS − ψ²·Σ(1 − h_uu)/m_u)/ν_res)
      (m이 모두 같으면 설계의 "RSS/ν_res − 평균 ψ²/m"과 같다). ν_res = 단위 수 − 계수 행렬 순위.
      ω̂² = (ν₀·ω₀² + ν_res·ω_res²)/(ν₀ + ν_res), 자유도 ν = ν₀ + ν_res.
    - 작기 간 분산(절대 수준 판정용, 근사): 작기 효과 추정값 J개의 표본 분산에서 추정 오차의 기대 기여
      (tr V − 1ᵀV1/J)/(J − 1)를 빼고(0 아래면 0, 자유도 J − 1) 사전과 같은 방식으로 합친다.
      모형을 식별할 수 없거나 J < 2면 사전값만 쓴다.
    처리(설정) 고정효과는 처리 ID로 둔다. 0차수 단위는 호출하는 쪽이 넣지 않는다.
    """
    outcomes: list[str] = []
    for u in units:
        for o in u.y:
            if o not in outcomes:
                outcomes.append(o)
    out = {}
    for o in outcomes:
        us = [u for u in units if u.y.get(o) is not None]
        w0, r0 = prior.prior_for(o)
        nu0 = prior.nu0
        trace = []
        num, plant_df = 0.0, 0
        for u in us:
            m = u.m(o)
            if m >= 2 and u.within_var.get(o) is not None:
                num += (m - 1) * u.within_var[o]
                plant_df += m - 1
        psi2 = num / plant_df if plant_df > 0 else None
        nu_res, w_res, run_res, J = 0, None, None, 0
        if us:
            ref = sorted({u.treatment_id for u in us})[0]
            rows, cols, runs, _ = _unit_design(us, o, lambda u: u.treatment_id, ref)
            J = len(runs)
            X = design_matrix(rows, cols)
            y = np.array([r["y"] for r in rows])
            m_arr = np.array([max(u.m(o), 1) for u in us], dtype=float)
            rank = int(np.linalg.matrix_rank(X))
            nu_res = len(us) - rank
            pinv = np.linalg.pinv(X)
            beta = pinv @ y
            resid = y - X @ beta
            rss = float(resid @ resid)
            if nu_res > 0:
                h = np.einsum("ij,ji->i", X, pinv)
                expect_plant = (psi2 or 0.0) * float(np.sum((1.0 - h) / m_arr))
                w_res = max(0.0, (rss - expect_plant) / nu_res)
                trace.append(f"잔차 RSS {rss:.6g}, ν_res {nu_res}, 식물 분산 기여 {expect_plant:.6g}")
            unit_var = (nu0 * w0 + nu_res * (w_res or 0.0)) / (nu0 + nu_res)
            if rank == len(cols) and J >= 2:
                XtX_inv = np.linalg.inv(X.T @ X)
                sigma = np.diag(unit_var + (psi2 or 0.0) / m_arr)
                V = (XtX_inv @ X.T @ sigma @ X @ XtX_inv)[:J, :J]
                alpha = beta[:J]
                s2 = float(np.var(alpha, ddof=1))
                noise = float((np.trace(V) - V.sum() / J) / (J - 1))
                run_res = max(0.0, s2 - noise)
                trace.append(f"작기 효과 {J}개 표본 분산 {s2:.6g}, 추정 오차 기여 {noise:.6g}")
            elif J >= 2:
                trace.append("모형을 식별할 수 없어 작기 간 분산은 사전값만 쓴다")
        else:
            unit_var = w0
        run_df_res = J - 1 if run_res is not None else 0
        run_var = (nu0 * r0 + run_df_res * (run_res or 0.0)) / (nu0 + run_df_res)
        trace.append(f"사전(예시) ν₀ {nu0}, ω₀² {w0}, 작기 간 {r0}")
        out[o] = VarianceEstimate(outcome=o, plant_var=psi2, plant_df=plant_df, unit_var=unit_var,
                                  unit_var_resid=w_res, unit_var_resid_df=nu_res, unit_var_df=nu0 + nu_res,
                                  run_var=run_var, run_var_resid=run_res, run_var_df=nu0 + run_df_res,
                                  source="POOLED" if nu_res > 0 else "PRIOR", trace=trace)
    return out


# ---------------------------------------------------------------- 차수 판정 적합(1차 추정)

@dataclass(frozen=True)
class OutcomeRoundFit:
    """결과 하나의 차수 적합. 대비와 최소제곱 평균은 log 척도이고 분산은 (XᵀWX)⁻¹(W = 1/v, v는 고정)에서 온다."""
    outcome: str
    fit: OlsFit
    arms: tuple[str, ...]
    runs: tuple[int, ...]
    shelves: tuple[str, ...]
    ls_mean: dict[str, float]
    ls_var: dict[str, float]                       # 모형 분산(작기 간 분산 제외)
    vs_control: dict[str, tuple[float, float]]     # 처리 → (대조군 대비 대비, 분산). 작기 안 대비라 작기 효과가 상쇄
    df: int                                        # ν_ω(합동 단위 분산 자유도)
    run_var: float
    run_df: int

    def ls_abs(self, arm: str) -> tuple[float, float, int]:
        """절대 수준 판정용 (평균, 분산 = 모형 분산 + σ_run²/J_r, 자유도 min(ν_ω, ν_run))(설계 8.2절)."""
        return self.ls_mean[arm], self.ls_var[arm] + self.run_var / len(self.runs), min(self.df, self.run_df)


@dataclass(frozen=True)
class RoundFit:
    control_arm: str
    arms: tuple[str, ...]
    n_runs: int
    outcomes: dict[str, OutcomeRoundFit]
    failed: dict[str, str] = field(default_factory=dict)   # 적합하지 못한 결과 → 사유
    shelf_prior_used: dict[str, str] = field(default_factory=dict)   # 선반 효과 사전을 더해 맞춘 결과 → 설명

    def contrast(self, outcome: str, a: str, b: str) -> tuple[float, float]:
        """처리 a − b의 (대비, 분산)(log 척도)."""
        f = self.outcomes[outcome]
        c = {}
        if a != self.control_arm:
            c[f"T:{a}"] = c.get(f"T:{a}", 0.0) + 1.0
        if b != self.control_arm:
            c[f"T:{b}"] = c.get(f"T:{b}", 0.0) - 1.0
        if not c:
            return 0.0, 0.0
        est, se = contrast(f.fit, c)
        return est, se * se


SHELF_REF_PREFIX = "REF:"   # shelf_effects의 기준 선반 표시 항목(값 (0, 0)). 선반 효과는 이 선반 대비다


def shelf_effects(fit: "RoundFit") -> dict[str, dict[str, tuple[float, float]]]:
    """적합한 M1의 선반 효과 {결과: {"SH:<선반>": (추정값, 분산), "REF:<기준 선반>": (0.0, 0.0)}}.
    분산은 (XᵀWX)⁻¹의 대각(가중치 = 1/v)이다. 선반 효과는 기준 선반(정렬 첫 선반) 대비라 기준 선반을 함께 적는다.
    `round_fit`의 shelf_prior로 넘겨 다음 차수 적합의 순위 부족을 메우는 데 쓴다(설계 8.2절)."""
    out: dict[str, dict[str, tuple[float, float]]] = {}
    for o, of in fit.outcomes.items():
        d = {c: (float(of.fit.coef[c]), float(of.fit.xtwx_inv[i, i]))
             for i, c in enumerate(of.fit.columns) if c.startswith("SH:")}
        if d:
            d[f"{SHELF_REF_PREFIX}{of.shelves[0]}"] = (0.0, 0.0)
            out[o] = d
    return out


def round_fit(units: list[UnitSummary], variance: dict[str, VarianceEstimate], arm_of: dict[str, str], *,
              control_arm: str, shelf_prior: dict[str, dict[str, tuple[float, float]]] | None = None) -> RoundFit:
    """그 차수 단위만으로 M1을 가중 최소제곱으로 맞춘다(설계 8.2절). 분산은 직전 합동값으로 고정한다.

    arm_of: 처리 ID → 차수 안 역할 ID(R{k}-CTL 등). control_arm: 대조군 역할 ID.
    최소제곱 평균 = 작기 평균 + 선반 평균 + 처리 효과(작기·선반에 균형이면 둘이 상쇄된다).
    차수를 가리지 않으므로, 모든 차수 단위와 항등 대응({처리 ID: 처리 ID}, control_arm="TRT001")을 넘기면
    2차 추정(합동 M1 최소제곱 평균, 설계 8.3절)에도 쓸 수 있다. 결과마다 단위 분산 v = ω̂² + ψ̂²/m_u로 가중한다.
    shelf_prior: {결과: {"SH:<선반>": (추정값, 분산)}}(이전 차수 합동 적합, `shelf_effects`). 계수 행렬의 순위가
    모자랄 때만(예: 유든 차수에서 단위 하나 손실로 선반 효과와 처리 효과가 섞임) 선반 열마다 사전 관측 한 행
    (y = 추정값, 가중치 = 1/분산)을 더해 다시 맞춘다. 사전의 불확실성은 (XᵀWX)⁻¹로 구간에 전파된다(검토 stats-D-STAT-04).
    사전에 기준 선반 표시("REF:<선반>")가 있고 이 적합의 기준 선반과 다르면 사전을 쓰지 않는다.
    """
    unknown = sorted({u.treatment_id for u in units} - set(arm_of))
    if unknown:
        raise ValueError(f"차수 역할이 없는 처리: {unknown}")
    arms_all = sorted({arm_of[u.treatment_id] for u in units})
    if control_arm not in arms_all:
        raise ValueError("차수 단위에 대조군이 없다")
    outs, failed, prior_used = {}, {}, {}
    for o, ve in variance.items():
        us = [u for u in units if u.y.get(o) is not None]
        if not us:
            continue
        rows, cols, runs, shelves = _unit_design(us, o, lambda u: arm_of[u.treatment_id], control_arm)
        arms = tuple(sorted({arm_of[u.treatment_id] for u in us}))
        if control_arm not in arms:
            failed[o] = "대조군 단위가 없음"
            continue
        weights = [1.0 / ve.unit_variance(max(u.m(o), 1)) for u in us]
        fit = fit_ols(rows, cols, weights=weights)
        if fit is None:
            given = (shelf_prior or {}).get(o) or {}
            refs = {c[len(SHELF_REF_PREFIX):] for c in given if c.startswith(SHELF_REF_PREFIX)}
            # 사전의 기준 선반이 이 적합의 기준 선반(정렬 첫 선반)과 다르면 선반 효과의 뜻이 달라 쓰지 않는다
            # (기준 표시가 없는 사전은 같은 기준으로 본다, 재확인 2026-12-12)
            pri = {} if refs and refs != {shelves[0]} else {
                c: mv for c, mv in given.items()
                if c in cols and mv[1] is not None and mv[1] > 0 and math.isfinite(mv[0]) and math.isfinite(mv[1])}
            if pri:
                fit = fit_ols(rows + [{"y": float(m), c: 1.0} for c, (m, _) in sorted(pri.items())], cols,
                              weights=weights + [1.0 / float(v) for _, (_, v) in sorted(pri.items())])
            if fit is None:
                failed[o] = "모형을 식별할 수 없음(계수 행렬 순위 부족)"
                continue
            prior_used[o] = ("계수 행렬 순위가 모자라 선반 효과를 이전 차수 합동 추정값으로 고정해 맞췄다: "
                             + ", ".join(f"{c} {m:.4g}(분산 {v:.3g})" for c, (m, v) in sorted(pri.items())))
        base = {f"R:{r}": 1.0 / len(runs) for r in runs}
        base.update({f"SH:{s}": 1.0 / len(shelves) for s in shelves[1:]})
        ls_mean, ls_var, vs = {}, {}, {}
        for a in arms:
            c = dict(base)
            if a != control_arm:
                c[f"T:{a}"] = 1.0
                est, se = contrast(fit, {f"T:{a}": 1.0})
                vs[a] = (est, se * se)
            est, se = contrast(fit, c)
            ls_mean[a], ls_var[a] = est, se * se
        outs[o] = OutcomeRoundFit(outcome=o, fit=fit, arms=arms, runs=tuple(runs), shelves=tuple(shelves),
                                  ls_mean=ls_mean, ls_var=ls_var, vs_control=vs, df=ve.unit_var_df,
                                  run_var=ve.run_var, run_df=ve.run_var_df)
    return RoundFit(control_arm=control_arm, arms=tuple(arms_all), n_runs=len({u.run_no for u in units}),
                    outcomes=outs, failed=failed, shelf_prior_used=prior_used)


# ---------------------------------------------------------------- 표본

def cholesky_jitter(cov) -> np.ndarray:
    """Cholesky 분해. 실패하면 대각에 1e-10부터 10배씩 1e-4까지 더해 다시 한다(설계 5.4절, 예시값).
    그래도 실패하면 numpy.linalg.LinAlgError(호출하는 쪽이 MODEL_FAILED로 처리)."""
    cov = np.asarray(cov, dtype=float)
    if cov.ndim != 2 or cov.shape[0] != cov.shape[1] or not np.all(np.isfinite(cov)):
        raise np.linalg.LinAlgError("공분산 행렬이 정사각 유한 행렬이 아니다")
    cov = 0.5 * (cov + cov.T)
    try:
        return np.linalg.cholesky(cov)
    except np.linalg.LinAlgError:
        pass
    eye = np.eye(cov.shape[0])
    for k in range(10, 3, -1):
        try:
            return np.linalg.cholesky(cov + 10.0 ** (-k) * eye)
        except np.linalg.LinAlgError:
            continue
    raise np.linalg.LinAlgError("jitter 1e-4까지 더해도 Cholesky 분해에 실패했다")


def draw_mvt(mean, cov, df: int | None, n: int, rng: np.random.Generator) -> np.ndarray:
    """다변량 t 표본 (n, d). 척도 = ν/χ²_ν를 표본마다 모든 성분에 공통으로 곱한다(공통 분산 표본).
    df가 None이면 다변량 정규 표본이다."""
    mean = np.asarray(mean, dtype=float)
    L = cholesky_jitter(cov)
    if L.shape[0] != mean.shape[0]:
        raise ValueError("평균과 공분산의 차원이 다르다")
    x = rng.standard_normal((n, mean.shape[0])) @ L.T
    if df is not None:
        if not df > 0:
            raise ValueError("자유도는 0보다 커야 한다")
        x *= np.sqrt(df / rng.chisquare(df, size=n))[:, None]
    return mean + x
