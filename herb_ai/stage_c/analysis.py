"""C 단계 11번: 대조군 대비 효과, 논문 방향 재현, 바람직도, 예상 결과 채점(결정론).

- 결과값: 핵심 성분은 식물별 상대 조성(%)의 log, 생체중은 log.
- 모형(CROSSOVER, 옛 교차 설계): 조건마다 두 작기의 식물 자료로 y = b0 + b_처리·T + b_선반·S + b_작기·R (최소제곱).
  교차 설계라 선반 효과와 작기 효과를 빼고 처리 효과를 추정한다. 선반×작기 상호작용은 없다고 가정한다.
- 모형(PAIRED_SCREEN, 사용자 방식 2026-12-13): 처리 트레이 식물 자료 대 합친 기준 자료(0차수 두 트레이와 C의 모든
  대조 트레이)의 두 집단 비교. y는 log, 차이는 lnRR, 공통 분산 t 근사 95% 구간. 작기 사이 차이는 보정하지 않는다
  (사용자 가정: 작기 사이 통제하지 못하는 변동과 공간 차이는 이 프로젝트에서 고려하지 않는다).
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


def fit_two_group(yt: list[float], yc: list[float]) -> tuple[float | None, tuple[float, float] | None, int, int, int | None]:
    """두 집단(처리, 합친 기준) 평균 차이와 95% 구간. 공통 분산 t 근사, 자유도 n_처리 + n_기준 − 2.
    y는 log 값. 각 집단 2개 미만이거나 모두 같은 값이면 추정하지 않는다(None)."""
    nt, nc = len(yt), len(yc)
    if nt < 2 or nc < 2 or max(yt + yc) - min(yt + yc) < 1e-12:
        return None, None, nt, nc, None
    mt, mc = sum(yt) / nt, sum(yc) / nc
    ss = sum((y - mt) ** 2 for y in yt) + sum((y - mc) ** 2 for y in yc)
    df = nt + nc - 2
    se = math.sqrt(ss / df * (1 / nt + 1 / nc))
    t = t_quantile(0.975, df)
    d = mt - mc
    return d, (d - t * se, d + t * se), nt, nc, df


def outcome_values(plant_rows: list[dict], outcome: str, lod_sub: float) -> list[float]:
    """결과별 log 값. 생체중은 생체중이 있는 식물, 성분은 상대 조성을 잰 식물만 쓴다(미검출은 대체값)."""
    if outcome == "FRESH_WEIGHT":
        return [math.log(r["fw"]) for r in plant_rows if r["fw"]]
    return [math.log(substituted_rel(r["rel"], outcome, r.get("detected"), lod_sub)) for r in plant_rows if r["rel"]]


def arm_summary(rows: list[dict], targets: dict, lod_sub: float):
    """한 처리(또는 기준) 집단의 (향 거리, 생체중 기하평균)."""
    comp = {k: _geo([substituted_rel(r["rel"], k, r.get("detected"), lod_sub) for r in rows if r["rel"]])
            for k in targets}
    comp = {k: v for k, v in comp.items() if v}
    return _aitchison(comp, targets), _geo([r["fw"] for r in rows if r["fw"]])


def reproduce(outcome: str, ci, lit: list) -> tuple[str, str | None]:
    """문헌 방향 재현 판정. lit: 같은 결과의 근거 묶음 목록."""
    lit_dir = None
    if lit:
        ups = sum(1 for x in lit if x.direction == "UP")
        downs = sum(1 for x in lit if x.direction == "DOWN")
        lit_dir = "UP" if ups > downs else "DOWN" if downs > ups else "NONE"
    if ci is None:
        return ("UNDETERMINED" if lit else "NO_LITERATURE"), lit_dir
    if ci[0] > 0 or ci[1] < 0:
        obs = "UP" if ci[0] > 0 else "DOWN"
        return ("NO_LITERATURE" if not lit else ("REPRODUCED" if obs == lit_dir else "CONTRADICTED")), lit_dir
    return ("UNDETERMINED" if lit else "NO_LITERATURE"), lit_dir


def judge(hold: str | None, effects: list[EffectEstimate], Dt, Dc) -> tuple[str, list[str]]:
    trace = []
    sig = [e for e in effects if e.ci95 and (e.ci95[0] > 0 or e.ci95[1] < 0)]
    if hold:
        judgment = "UNDETERMINED"; trace.append(hold)
    elif not sig:
        judgment = "UNDETERMINED"; trace.append("신뢰구간이 0을 포함하지 않는 핵심 효과가 없음")
    elif Dt is None or Dc is None:           # 바람직도를 못 냈으면(예: 처리 시료 없음) 판정하지 않는다(2026-12-17 점검)
        judgment = "UNDETERMINED"; trace.append(f"유의한 효과 {[e.outcome for e in sig]}, 바람직도를 계산할 수 없음")
    elif Dt > Dc:
        judgment = "POSITIVE"; trace.append(f"유의한 효과 {[e.outcome for e in sig]}, 바람직도 {Dt:.3f} > 대조군 {Dc:.3f}")
    else:
        judgment = "NEGATIVE"; trace.append(f"유의한 효과 {[e.outcome for e in sig]}, 바람직도가 대조군보다 높지 않음")
    return judgment, trace


def analyze_paired_condition(cond_id: str, treat_rows: list[dict], control_rows: list[dict],
                             control_sources: list[str], design: Round1Design, table: EvidenceTable,
                             form: PurposeForm, inp: Round1Input, planned_samples: int, lod_sub: float,
                             planned_treat: int | None = None) -> ConditionResult:
    """PAIRED_SCREEN: 조건의 처리 트레이 식물 대 합친 기준 자료(control_rows)의 두 집단 비교.
    treat_rows·control_rows: {"fw", "rel", "detected", ...}. 기준 자료 출처는 control_sources에 남긴다."""
    cond = next(c for c in design.conditions if c.condition_id == cond_id)
    targets = {c.compound_id: c.target_pct for c in form.target_aroma.compounds}
    bundles = {b.bundle_id: b for b in table.bundles}
    effects = []
    sampled_n = sum(1 for r in treat_rows if r["rel"]) + sum(1 for r in control_rows if r["rel"])
    hold = None
    if sampled_n < MIN_SAMPLE_SHARE * planned_samples:
        hold = f"GC-MS 시료 {sampled_n}/{planned_samples}(< {int(MIN_SAMPLE_SHARE * 100)}%, 예시) → 판단 보류"
    treat_n = sum(1 for r in treat_rows if r["rel"])
    if hold is None and planned_treat and treat_n < MIN_SAMPLE_SHARE * planned_treat:
        # 합친 기준 자료가 많으면 처리 트레이 시료가 다 빠져도 합계 비율로는 걸리지 않는다(2026-12-17 점검)
        hold = (f"처리 트레이 GC-MS 시료 {treat_n}/{planned_treat}(< {int(MIN_SAMPLE_SHARE * 100)}%, 예시) "
                "→ 판단 보류")
    for o in list(targets) + ["FRESH_WEIGHT"]:
        d, ci, nt, nc, df = fit_two_group(outcome_values(treat_rows, o, lod_sub),
                                          outcome_values(control_rows, o, lod_sub))
        lit = [bundles[i] for i in cond.bundle_ids if bundles[i].outcome.split("@")[0] == o]
        rep, lit_dir = reproduce(o, ci, lit)
        effects.append(EffectEstimate(effect_id=f"EFF:{cond_id}:{o}", condition_id=cond_id, outcome=o,
                                      lnrr=None if d is None else round(d, 5),
                                      ci95=None if ci is None else (round(ci[0], 5), round(ci[1], 5)),
                                      n=nt + nc, df=df, reproduction=rep, literature_direction=lit_dir,
                                      literature_bundles=[x.bundle_id for x in lit]))
    dc, yc = arm_summary(control_rows, targets, lod_sub)
    dt, yt = arm_summary(treat_rows, targets, lod_sub)
    Dc = desirability(dc, dc, yc, yc, form, inp)
    Dt = desirability(dt, dc, yt, yc, form, inp)
    judgment, trace = judge(hold, effects, Dt, Dc)
    scoring = score_expectations([e for e in design.expected if e.condition_id == cond_id], effects)
    return ConditionResult(condition_id=cond_id, effects=effects, desirability_control=Dc,
                           desirability_treatment=Dt, aroma_distance_control=dc, aroma_distance_treatment=dt,
                           fresh_weight_control=yc, fresh_weight_treatment=yt, judgment=judgment,
                           judgment_trace=trace + [f"기준 자료: {'; '.join(control_sources)}"],
                           expected_scoring=scoring, hold_reason=hold, control_sources=list(control_sources))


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
        rep, lit_dir = reproduce(o, ci, lit)
        effects.append(EffectEstimate(effect_id=f"EFF:{cond_id}:{o}", condition_id=cond_id, outcome=o,
                                      lnrr=None if b is None else round(b, 5),
                                      ci95=None if ci is None else (round(ci[0], 5), round(ci[1], 5)),
                                      n=n, df=df, reproduction=rep, literature_direction=lit_dir,
                                      literature_bundles=[x.bundle_id for x in lit]))
    # 바람직도: 처리·대조군 각각 상대 조성 기하평균과 생체중 기하평균
    (dc, yc) = arm_summary([r for r in plant_rows if r["T"] == 0], targets, lod_sub)
    (dt, yt) = arm_summary([r for r in plant_rows if r["T"] == 1], targets, lod_sub)
    Dc, Dt = desirability(dc, dc, yc, yc, form, inp), desirability(dt, dc, yt, yc, form, inp)
    judgment, judge_trace = judge(hold, effects, Dt, Dc)
    trace += judge_trace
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
