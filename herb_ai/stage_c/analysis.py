"""C 단계 11번: 대조군 대비 효과, 논문 방향 재현, 바람직도, 예상 결과 채점(결정론).

- 결과값: 핵심 성분은 식물별 상대 조성(%)의 log, 생체중은 log.
- 모형: 조건마다 두 작기의 식물 자료로 y = b0 + b_처리·T + b_선반·S + b_작기·R (최소제곱).
  교차 설계라 선반 효과와 작기 효과를 빼고 처리 효과를 추정한다. 선반×작기 상호작용은 없다고 가정한다.
- 재현 판정: 95% 신뢰구간이 0을 포함하지 않고 문헌 방향과 같으면 REPRODUCED, 반대면 CONTRADICTED, 그 밖 UNDETERMINED.
- 바람직도(사용자 결정, 예시 기준점): 향 점수 = 1 − d/(k·d_대조군), 수량 점수 = (y − 하한)/(r·y_대조군 − 하한),
  둘 다 0~1로 자르고 종합 = 향^w_향 × 수량^w_수량.
- Python 판정: 유의한 핵심 효과가 없으면 UNDETERMINED, 있으면 바람직도가 대조군보다 높으면 POSITIVE, 아니면 NEGATIVE.
  계획보다 시료가 75%(예시) 미만이면 판단 보류(UNDETERMINED).
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

from herb_ai.core.composition import substituted_rel
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round1 import ConditionResult, EffectEstimate, ExpectedOutcome, Round1Design, Round1Input
from herb_ai.knowledge.criteria import EvidenceTable

MIN_SAMPLE_SHARE = 0.75   # 예시


def t_quantile(p: float, df: int) -> float:
    """t 분포 분위수 근사(Cornish-Fisher 전개). df ≥ 3에서 오차가 작다."""
    z = NormalDist().inv_cdf(p)
    g1 = (z ** 3 + z) / 4
    g2 = (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96
    g3 = (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / 384
    return z + g1 / df + g2 / df ** 2 + g3 / df ** 3


def fit_treatment(rows: list[dict]) -> tuple[float | None, tuple[float, float] | None, int, int | None]:
    """rows: {"y", "T", "S", "R"}. 처리 계수, 95% 신뢰구간, n, 자유도."""
    n = len(rows)
    if n < 6 or max(r["y"] for r in rows) - min(r["y"] for r in rows) < 1e-12:
        return None, None, n, None     # 자료가 적거나 모두 같은 값(예: 전부 미검출)이면 추정하지 않는다
    X = np.array([[1.0, r["T"], r["S"], r["R"]] for r in rows])
    y = np.array([r["y"] for r in rows])
    if np.linalg.matrix_rank(X) < 4:
        return None, None, n, None
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    df = n - 4
    resid = y - X @ beta
    s2 = float(resid @ resid) / df
    cov = s2 * np.linalg.inv(X.T @ X)
    se = math.sqrt(cov[1, 1])
    t = t_quantile(0.975, df)
    b = float(beta[1])
    return b, (b - t * se, b + t * se), n, df


def _aitchison(a: dict[str, float], b: dict[str, float]) -> float | None:
    keys = [k for k in a if k in b and a[k] > 0 and b[k] > 0]
    if len(keys) < 2:
        return None
    la = [math.log(a[k]) for k in keys]
    lb = [math.log(b[k]) for k in keys]
    ma, mb = sum(la) / len(la), sum(lb) / len(lb)
    return math.sqrt(sum(((x - ma) - (y - mb)) ** 2 for x, y in zip(la, lb)))


def _geo(xs: list[float]) -> float | None:
    xs = [x for x in xs if x and x > 0]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else None


def desirability(d: float | None, d_ctrl: float | None, y: float | None, y_ctrl: float | None,
                 form: PurposeForm, inp: Round1Input) -> float | None:
    if None in (d, d_ctrl, y, y_ctrl) or d_ctrl == 0:
        return None
    k, r = inp.desirability["aroma_ref_multiple"], inp.desirability["yield_ref_ratio"]
    floor = form.yield_floor_g_per_plant
    a = min(1.0, max(0.0, 1 - d / (k * d_ctrl)))
    denom = r * y_ctrl - floor
    q = min(1.0, max(0.0, (y - floor) / denom)) if denom > 0 else (1.0 if y >= floor else 0.0)
    w = form.objective_weights
    return (a ** w.aroma_proximity) * (q ** w.yield_)


def analyze_condition(cond_id: str, plant_rows: list[dict], design: Round1Design, table: EvidenceTable,
                      form: PurposeForm, inp: Round1Input, planned_samples: int, lod_sub: float
                      ) -> ConditionResult:
    """plant_rows: {"run", "plant_id", "shelf", "T", "S", "R", "fw", "rel": {성분: %}, "detected": [성분](선택)}.
    미검출 대체는 `herb_ai.core.composition.substituted_rel`(검출값은 그대로, 미검출은 고정 대체값 lod_sub,
    detected가 없는 구형 행은 max(측정값, lod_sub))이다."""
    cond = next(c for c in design.conditions if c.condition_id == cond_id)
    targets = {c.compound_id: c.target_pct for c in form.target_aroma.compounds}
    bundles = {b.bundle_id: b for b in table.bundles}
    outcomes = list(targets) + ["FRESH_WEIGHT"]
    effects, trace = [], []
    sampled = [r for r in plant_rows if r["rel"]]
    hold = None
    if len(sampled) < MIN_SAMPLE_SHARE * planned_samples:
        hold = f"GC-MS 시료 {len(sampled)}/{planned_samples}(< {int(MIN_SAMPLE_SHARE * 100)}%, 예시) → 판단 보류"
    for o in outcomes:
        if o == "FRESH_WEIGHT":
            rows = [{"y": math.log(r["fw"]), **{k: r[k] for k in "TSR"}} for r in plant_rows if r["fw"]]
        else:
            rows = [{"y": math.log(substituted_rel(r["rel"], o, r.get("detected"), lod_sub)),
                     **{k: r[k] for k in "TSR"}} for r in sampled]
        b, ci, n, df = fit_treatment(rows)
        lit = [bundles[i] for i in cond.bundle_ids if bundles[i].outcome.split("@")[0] == o]
        lit_dir = None
        if lit:
            ups = sum(1 for x in lit if x.direction == "UP")
            downs = sum(1 for x in lit if x.direction == "DOWN")
            lit_dir = "UP" if ups > downs else "DOWN" if downs > ups else "NONE"
        if ci is None:
            rep = "UNDETERMINED" if lit else "NO_LITERATURE"
        elif ci[0] > 0 or ci[1] < 0:
            obs = "UP" if ci[0] > 0 else "DOWN"
            rep = "NO_LITERATURE" if not lit else ("REPRODUCED" if obs == lit_dir else "CONTRADICTED")
        else:
            rep = "UNDETERMINED" if lit else "NO_LITERATURE"
        effects.append(EffectEstimate(effect_id=f"EFF:{cond_id}:{o}", condition_id=cond_id, outcome=o,
                                      lnrr=None if b is None else round(b, 5),
                                      ci95=None if ci is None else (round(ci[0], 5), round(ci[1], 5)),
                                      n=n, df=df, reproduction=rep, literature_direction=lit_dir,
                                      literature_bundles=[x.bundle_id for x in lit]))
    # 바람직도: 처리·대조군 각각 상대 조성 기하평균과 생체중 기하평균
    arm = {}
    for T in (0, 1):
        rs = [r for r in plant_rows if r["T"] == T]
        comp = {k: _geo([substituted_rel(r["rel"], k, r.get("detected"), lod_sub) for r in rs if r["rel"]])
                for k in targets}
        comp = {k: v for k, v in comp.items() if v}
        arm[T] = (_aitchison(comp, targets), _geo([r["fw"] for r in rs if r["fw"]]))
    (dc, yc), (dt, yt) = arm[0], arm[1]
    Dc, Dt = desirability(dc, dc, yc, yc, form, inp), desirability(dt, dc, yt, yc, form, inp)
    sig = [e for e in effects if e.ci95 and (e.ci95[0] > 0 or e.ci95[1] < 0)]
    if hold:
        judgment = "UNDETERMINED"; trace.append(hold)
    elif not sig:
        judgment = "UNDETERMINED"; trace.append("신뢰구간이 0을 포함하지 않는 핵심 효과가 없음")
    elif Dt is not None and Dc is not None and Dt > Dc:
        judgment = "POSITIVE"; trace.append(f"유의한 효과 {[e.outcome for e in sig]}, 바람직도 {Dt:.3f} > 대조군 {Dc:.3f}")
    else:
        judgment = "NEGATIVE"; trace.append(f"유의한 효과 {[e.outcome for e in sig]}, 바람직도가 대조군보다 높지 않음")
    scoring = score_expectations([e for e in design.expected if e.condition_id == cond_id], effects)
    return ConditionResult(condition_id=cond_id, effects=effects, desirability_control=Dc,
                           desirability_treatment=Dt, aroma_distance_control=dc, aroma_distance_treatment=dt,
                           fresh_weight_control=yc, fresh_weight_treatment=yt, judgment=judgment,
                           judgment_trace=trace, expected_scoring=scoring, hold_reason=hold)


def score_expectations(expected: list[ExpectedOutcome], effects: list[EffectEstimate]) -> list[dict]:
    by = {e.outcome: e for e in effects}
    out = []
    for x in expected:
        e = by.get(x.outcome)
        if e is None or e.lnrr is None:
            out.append({"expectation_id": x.expectation_id, "source": x.source, "result": "NOT_MEASURED"})
            continue
        sig = e.ci95 and (e.ci95[0] > 0 or e.ci95[1] < 0)
        obs_dir = ("UP" if e.lnrr > 0 else "DOWN") if sig else "NONE"
        res = "DIRECTION_HIT" if obs_dir == x.direction and sig else (
            "UNDETERMINED" if not sig else "DIRECTION_MISS")
        obs_pct = round((math.exp(e.lnrr) - 1) * 100, 1)
        out.append({"expectation_id": x.expectation_id, "source": x.source, "outcome": x.outcome,
                    "expected_direction": x.direction, "expected_pct": x.magnitude_pct,
                    "observed_pct": obs_pct, "result": res,
                    "abs_error_pct": None if x.magnitude_pct is None else round(abs(obs_pct - x.magnitude_pct), 1)})
    return out
