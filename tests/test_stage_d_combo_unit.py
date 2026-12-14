"""D 단계 새 경로(PAIRED_COMBO) 1단계 단위 시험: 도메인 모델, 계산 모듈(herb_ai/stage_d/combo.py), 배치(combo_run).

명세 docs/decisions/stage_d_paired_combo.md. 모의·결정론(난수는 고정 시드). 요인 수는 변수라 여러 값으로 매개변수화한다.
"""
import json
import math

import numpy as np
import pytest

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.review import META_OPTIONS
from herb_ai.domain.round0 import VARIABLES, Setpoints
from herb_ai.domain.round1 import (
    ConditionResult, FactorVariable, Round1Design, Round1Input, Round1Report, SelectedCondition,
)
from herb_ai.domain.round_d import (
    FRESH_WEIGHT, INTENSITY, AcceptanceEntry, ComboCandidate, ComboFactor, ComboSettings, DiscussionInput,
    LedgerPrediction, RoundDesign, StageDInput, StopRuleSpec, TrayAssignment,
)
from herb_ai.knowledge.catalogs import DATA_DIR
from herb_ai.stage_c.analysis import fit_two_group, t_quantile
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d import combo as cb
from herb_ai.stage_d.analysis import _outcomes, _targets
from herb_ai.stage_d.layout import combo_run, sample_plan
from herb_ai.stage_d.stats import fit_ols, t_quantile_exact
from herb_ai.stage_d.stop_rule import CONTINUE_OPTIONS, SURPRISE_ON_FINALIST, TERMINAL_OPTIONS
from tests.fixtures.stage_a import papers as F
from tests.test_stage_b import CROP, INPUT

FORM = PurposeForm.model_validate(F.FORM)
OUT = _outcomes(FORM)
TARGETS = _targets(FORM)
BASE = Setpoints.model_validate(INPUT["setpoints"]).model_dump()
STEPS = {"ppfd_umol_m2_s": 10, "far_red_ratio": 0.01, "ec_ms_cm": 0.1, "ph": 0.1, "photoperiod_h": 0.5}   # 예시
R1 = json.loads((DATA_DIR / "templates" / f"round1.{CROP}.json").read_text(encoding="utf-8"))
FACTOR_COUNTS = (1, 2, 3, 4, 7)          # 요인 수는 변수다(특정 개수를 가정하지 않는다)


def _d_input(**kw):
    return StageDInput.model_validate({"factor_steps": STEPS, "safety_rules": [], **kw})


# 결과별 log 기준 수준(시험용 가정값): 목표 성분은 목표 조성, 생체중 50 g, 강도 1000
LOG_BASE = {**{k: math.log(v) for k, v in TARGETS.items()}, FRESH_WEIGHT: math.log(50.0), INTENSITY: math.log(1000.0)}


def _values(rng, n, shift=None, sd=0.1, n_by=None):
    shift = shift or {}
    out = {}
    for o in OUT:
        m = (n_by or {}).get(o, n)
        out[o] = [float(x) for x in rng.normal(LOG_BASE[o] + shift.get(o, 0.0), sd, m)]
    return out


_RAW: dict[int, dict] = {}        # 트레이 → 식물 값(식물 행 직접 적합과 비교할 때 쓴다)


def _tray(run, shelf, tid, vals, lock=None):
    """식물 log 값 → 트레이 충분 통계(평균, 표본 분산, 식물 수)."""
    y = {o: float(np.mean(v)) if v else None for o, v in vals.items()}
    wv = {o: float(np.var(v, ddof=1)) if len(v) >= 2 else None for o, v in vals.items()}
    n = {o: len(v) for o, v in vals.items()}
    n_gc = len(vals[sorted(TARGETS)[0]])
    t = cb.Tray(run_no=run, shelf_id=shelf, treatment_id=tid, y=y, within_var=wv, n_obs=n,
                n_fw=len(vals[FRESH_WEIGHT]), n_gcms=n_gc, n_gcms_planned=n_gc, lock_id=lock)
    _RAW[id(t)] = vals
    return t


def _values_of(t):
    return _RAW[id(t)]


def _ref_trays(rng, n=8):
    """합친 기준 자료: 0차수 두 트레이 + C 대조 트레이 하나(처리 ID TRT001)."""
    return [_tray(0, "S1", "TRT001", _values(rng, n)), _tray(0, "S2", "TRT001", _values(rng, n)),
            _tray(1, "S1", "TRT001", _values(rng, n))]


# ------------------------------------------------------------------ 도메인 모델

def test_combo_settings_defaults_and_old_input_files():
    tpl = json.loads((DATA_DIR / "templates" / f"stage_d.{CROP}.json").read_text(encoding="utf-8"))
    old = {k: v for k, v in tpl.items() if k != "combo"}
    inp = StageDInput.model_validate(old)                 # combo 키가 없는 옛 입력 파일도 읽힌다
    c = inp.combo
    assert (c.tray_default, c.regrow_before_finalize, c.include_undetermined, c.level_mode) == \
        ("TWO_NEW", True, "RESEARCHER_CHOICE", "C_TESTED")
    assert c.max_factors is None and c.max_runs is None and c.is_example is True
    assert inp.intensity_reference == "SAME_ROUND_CONTROL"
    assert "combo" not in inp.model_dump(mode="json")    # 기본값이면 직렬화에서 빠져 옛 해시가 그대로다
    assert StageDInput.model_validate(tpl).combo == c      # 템플릿의 combo 절도 같은 값
    custom = StageDInput.model_validate({**old, "combo": {"tray_default": "CONTROL_PLUS_NEW", "max_runs": 4},
                                         "intensity_reference": "POOLED_REFERENCE"})
    again = StageDInput.model_validate(custom.model_dump(mode="json"))
    assert again.combo.tray_default == "CONTROL_PLUS_NEW" and again.combo.max_runs == 4
    assert again.intensity_reference == "POOLED_REFERENCE"
    with pytest.raises(ValueError):
        StageDInput.model_validate({**old, "combo": {"level_mode": "OTHER"}})


def test_ledger_reference_basis_keeps_old_serialization():
    base = dict(prediction_id="PRD-R2-TRT002-FRESH_WEIGHT", round_no=2, treatment_id="TRT002", arm_id="R2-CAN",
                metric=FRESH_WEIGHT, scale="LOG", mean=0.1, sd=0.05, lo80=0.03, hi80=0.17, observe_by="2027-01-01",
                model_version="m", target_review_id="r", design_id="d", plan_hash="h")
    p = LedgerPrediction.model_validate(base)
    assert p.reference_basis == "SAME_ROUND_CONTROL" and "reference_basis" not in p.model_dump(mode="json")
    q = LedgerPrediction.model_validate({**base, "reference_basis": "POOLED_REFERENCE"})
    assert q.model_dump(mode="json")["reference_basis"] == "POOLED_REFERENCE" and q.scale == "LOG"
    assert LedgerPrediction.model_validate(q.model_dump(mode="json")) == q


def test_new_literals_and_models():
    TrayAssignment(source="RANK", ref="CMB:A", reason="1위")
    TrayAssignment(source="CTL", reason="대조")
    with pytest.raises(ValueError):
        TrayAssignment(source="RANK", reason="ref 없음")
    with pytest.raises(ValueError):
        TrayAssignment(source="REGROW", ref="TRT002", reason="")
    with pytest.raises(ValueError):
        TrayAssignment(source="CTL", ref="TRT001", reason="대조에 ref")
    d = DiscussionInput.model_validate({"notes": "메모", "include_factors": [{"factor_code": "A", "reason": "r"}],
                                       "fix_factors": [{"factor_code": "B", "on": True, "reason": "r"}],
                                       "add_interaction": [{"factors": ["A", "B"], "reason": "r"}]})
    assert d.fix_factors[0].on is True
    with pytest.raises(ValueError):
        DiscussionInput.model_validate({"add_interaction": [{"factors": ["A", "A"], "reason": "r"}]})
    with pytest.raises(ValueError):
        DiscussionInput.model_validate({"extra": 1})
    AcceptanceEntry(treatment_id="T", setting_key="k", round_no=2, role="REGROW", status="MEETS", preregistered=True)
    AcceptanceEntry(treatment_id="T", setting_key="k", round_no=2, role="COMBO", status="MEETS", preregistered=False)
    assert "COMBO_RUN" in RoundDesign.model_fields["kind"].annotation.__args__


# ------------------------------------------------------------------ 판정 모형 M_P

@pytest.mark.parametrize("seed,n_ref,n_trt", [(1, 8, 8), (2, 6, 12), (3, 10, 1), (4, 3, 5)])
def test_mp_single_treatment_matches_c_two_group(seed, n_ref, n_trt):
    """처리 하나일 때 M_P = C `fit_two_group`(같은 점추정·표준오차·자유도). 구간은 정확한 t와 C 근사의 차이만큼만 다르다."""
    rng = np.random.default_rng(seed)
    refs = [_tray(0, "S1", "TRT001", _values(rng, n_ref)), _tray(0, "S2", "TRT001", _values(rng, n_ref + 1)),
            _tray(1, "S1", "TRT001", _values(rng, 1))]          # 식물 1개 트레이(단위 안 분산 없음)
    shift = {FRESH_WEIGHT: 0.15, sorted(TARGETS)[0]: -0.1}
    trt = _tray(1, "S2", "TRT002", _values(rng, n_trt, shift))
    raw_ref = [_values_of(t) for t in refs]
    model = cb.fit_plant_model(refs + [trt], None, OUT)
    assert not model.failed
    for o in OUT:
        yc = [x for r in raw_ref for x in r[o]]
        yt = _values_of(trt)[o]
        d, ci, nt, nc, df = fit_two_group(yt, yc)
        if d is None:
            continue
        of = model.outcomes[o]
        assert math.isclose(of.theta["TRT002"], d, rel_tol=0, abs_tol=1e-10)
        assert of.df == df == len(yt) + len(yc) - 2
        iv = cb.theta_interval(model, "TRT002", o, 0.95)
        se_c = (ci[1] - ci[0]) / (2 * t_quantile(0.975, df))
        assert math.isclose(iv.se, se_c, rel_tol=1e-9)
        allow = abs(t_quantile_exact(0.975, df) - t_quantile(0.975, df)) * se_c + 1e-12
        assert abs(iv.lo - ci[0]) <= allow and abs(iv.hi - ci[1]) <= allow
        assert math.isclose(of.mu, float(np.mean(yc)), abs_tol=1e-10)


@pytest.mark.parametrize("n_groups", [1, 2, 4, 6])
def test_sufficient_statistics_fit_equals_plant_rows(n_groups):
    """트레이 충분 통계 적합 = 식물 행 직접 적합(계수·ψ̂²·자유도·공분산). 결과마다 식물 수가 달라도 같다."""
    rng = np.random.default_rng(10 + n_groups)
    trays = _ref_trays(rng)
    for g in range(n_groups):
        n_by = {sorted(TARGETS)[0]: 3 + g, FRESH_WEIGHT: 6 + g}
        trays.append(_tray(2 + g // 2, "S1" if g % 2 == 0 else "S2", f"TRT{g + 2:03d}",
                           _values(rng, 5, {FRESH_WEIGHT: 0.05 * g}, n_by=n_by)))
        if g == 0:     # 같은 처리를 다른 작기에서 한 번 더(같은 처리 ID는 한 집단)
            trays.append(_tray(9, "S2", "TRT002", _values(rng, 1)))
    model = cb.fit_plant_model(trays, None, OUT)
    for o in OUT:
        groups = sorted({("REF" if t.treatment_id == "TRT001" else t.treatment_id) for t in trays} - {"REF"})
        cols = ["1"] + [f"G:{g}" for g in groups]
        rows = []
        for t in trays:
            g = "REF" if t.treatment_id == "TRT001" else t.treatment_id
            for v in _values_of(t)[o]:
                rows.append({"y": v, **({f"G:{g}": 1.0} if g != "REF" else {})})
        direct = fit_ols(rows, cols)
        of = model.outcomes[o]
        assert of.df == direct.df_resid
        assert math.isclose(of.psi2, direct.sigma2, rel_tol=1e-9)
        for c in cols:
            assert math.isclose(of.fit.coef[c], direct.coef[c], rel_tol=0, abs_tol=1e-10)
        assert np.allclose(of.cov, direct.sigma2 * direct.xtwx_inv, rtol=1e-8, atol=1e-14)
        assert of.n_plants["TRT002"] == sum(len(_values_of(t)[o]) for t in trays if t.treatment_id == "TRT002")


def test_mp_from_unit_summaries_and_fail_reasons():
    rng = np.random.default_rng(5)
    refs = _ref_trays(rng)
    model = cb.fit_plant_model([refs[0]], None, OUT)          # 기준 하나만: 자유도는 있다
    assert set(model.outcomes) == set(OUT)
    m2 = cb.fit_plant_model([_tray(2, "S1", "TRT002", _values(rng, 4))], None, OUT)
    assert set(m2.failed) == set(OUT) and all("기준" in v for v in m2.failed.values())
    one = cb.fit_plant_model([_tray(0, "S1", "TRT001", _values(rng, 1))], None, OUT)
    assert all("자유도" in v for v in one.failed.values())


# ------------------------------------------------------------------ 판정·비교·가법 대비

def _judge_setup(seed=7, n=8):
    rng = np.random.default_rng(seed)
    refs = _ref_trays(rng, n)
    good = {FRESH_WEIGHT: 0.25}
    t2 = _tray(2, "S1", "TRT002", _values(rng, n, good))
    t3 = _tray(2, "S2", "TRT003", _values(rng, n, {FRESH_WEIGHT: -0.4}))
    t2b = _tray(3, "S1", "TRT002", _values(rng, n, good))             # 다시 재배(REGROW)
    return refs, [t2, t3, t2b]


def test_judge_run_uses_only_that_run_and_pooled_reference():
    refs, trts = _judge_setup()
    d_in = _d_input()
    one = cb.judge_run(refs + trts, 3, FORM, d_in)
    m1 = one["model"]
    assert set(one["results"]) == {"REF", "TRT002"}                    # 그 작기 집단 + 기준
    assert m1.outcomes[FRESH_WEIGHT].n_plants["TRT002"] == trts[2].n_fw   # 앞 작기 자료를 쓰지 않는다
    allr = cb.judge_groups(refs + trts, FORM, d_in, round_no=3)
    assert allr["model"].outcomes[FRESH_WEIGHT].n_plants["TRT002"] == trts[0].n_fw + trts[2].n_fw
    r = allr["results"]["TRT002"]
    assert r.role == "COMBO" and r.plant_level["basis"] == "POOLED_REFERENCE"
    assert r.contrast_vs_control[FRESH_WEIGHT].mean > 0 and r.fresh_weight.mean > 50
    assert allr["results"]["REF"].intensity_ratio.mean == 1.0           # 기준 집단 강도비는 정의상 1
    assert r.hold_reason is None or "HOLD_UNITS" not in r.hold_reason   # 단위 규칙을 쓰지 않는다
    assert r.acceptance in ("MEETS", "BORDERLINE", "FAILS")
    assert {e.effect_id for e in allr["effects"]} >= {f"EFF-D:R3:TRT002:{FRESH_WEIGHT}"}
    with pytest.raises(cb.ComboError):
        cb.judge_run(refs + trts, 8, FORM, d_in)


def test_reference_hold_when_reference_is_short():
    rng = np.random.default_rng(3)
    refs = [_tray(0, "S1", "TRT001", _values(rng, 2))]                  # GC-MS 2개 < 예시 기준 6
    t = _tray(2, "S1", "TRT002", _values(rng, 8))
    res = cb.judge_groups(refs + [t], FORM, _d_input())
    assert res["reference_hold"].startswith("HOLD_REFERENCE")
    assert res["results"]["TRT002"].acceptance == "HELD"
    assert "HOLD_REFERENCE" in res["results"]["TRT002"].hold_reason
    lock = cb.judge_groups(_ref_trays(rng) + [t], FORM, _d_input(), invalid_runs=[2])
    assert "HOLD_LOCK" in lock["results"]["TRT002"].hold_reason


def test_compare_arms_uses_existing_rule():
    refs, trts = _judge_setup(n=12)
    d_in = _d_input()
    res = cb.judge_groups(refs + trts, FORM, d_in)
    m = res["model"]
    c = cb.compare_arms(m, "TRT002", "TRT003", FORM, d_in, results=res["results"])
    assert c.result in ("BETTER", "WORSE", "UNDETERMINED") and c.draws == d_in.acceptance_draws
    assert c.prob_a_better is not None and c.prob_a_better > 0.5 and c.mean_delta > 0
    rev = cb.compare_arms(m, "TRT003", "TRT002", FORM, d_in, results=res["results"])
    assert rev.prob_a_better < 0.5
    held = {**res["results"], "TRT003": res["results"]["TRT003"].model_copy(update={"acceptance": "HELD"})}
    assert cb.compare_arms(m, "TRT002", "TRT003", FORM, d_in, results=held).result == "HELD"
    # 같은 표본이면 같은 결과(결정론)
    again = cb.compare_arms(m, "TRT002", "TRT003", FORM, d_in, results=res["results"])
    assert again == c


@pytest.mark.parametrize("n_on", [2, 3, 4])
def test_additivity_contrast_variance(n_on):
    """L = θ_c − Σθ_f의 분산 = ψ̂²(1/N_c + Σ 1/N_f + (|S| − 1)²/N_기준)(집단 평균이 서로 독립이라 식으로 확인)."""
    rng = np.random.default_rng(20 + n_on)
    refs = _ref_trays(rng)
    trays = list(refs)
    for i in range(n_on):
        trays.append(_tray(1 + i, "S2", f"TRT{i + 2:03d}", _values(rng, 6, {FRESH_WEIGHT: 0.05})))
    combo_tid = f"TRT{n_on + 2:03d}"
    trays.append(_tray(9, "S1", combo_tid, _values(rng, 7, {FRESH_WEIGHT: 0.05 * n_on + 0.6})))   # 큰 상호작용
    m = cb.fit_plant_model(trays, None, OUT)
    fgroups = [f"TRT{i + 2:03d}" for i in range(n_on)]
    add = cb.additivity_contrast(m, combo_tid, fgroups, outcomes=OUT)
    assert not add["skipped"]
    for row in add["rows"]:
        of = m.outcomes[row["outcome"]]
        Ln = of.n_plants
        var = of.psi2 * (1 / Ln[combo_tid] + sum(1 / Ln[g] for g in fgroups) + (n_on - 1) ** 2 / Ln["REF"])
        assert math.isclose(row["se"] ** 2, var, rel_tol=1e-9)
        expect = of.theta[combo_tid] - sum(of.theta[g] for g in fgroups)
        assert math.isclose(row["L"], expect, abs_tol=1e-12)
    assert FRESH_WEIGHT in add["departs"]
    with pytest.raises(cb.ComboError):
        cb.additivity_contrast(m, combo_tid, [], outcomes=OUT)


# ------------------------------------------------------------------ 예측 모형 M_A

@pytest.mark.parametrize("k", FACTOR_COUNTS)
def test_additive_equals_single_factor_thetas_when_only_c(k):
    """C 단일 요인 처리만 있으면 β_f = θ_f(M_P), ψ̂²·자유도·공분산도 같다."""
    rng = np.random.default_rng(30 + k)
    trays = _ref_trays(rng)
    codes = [f"F{i}" for i in range(k)]
    fo = {"REF": frozenset()}
    for i, c in enumerate(codes):
        tid = f"TRT{i + 2:03d}"
        trays.append(_tray(1 + i // 2, "S1" if i % 2 else "S2", tid, _values(rng, 6, {FRESH_WEIGHT: 0.03 * i})))
        fo[tid] = frozenset({c})
    mp = cb.fit_plant_model(trays, None, OUT)
    ma = cb.fit_additive(trays, fo, codes, outcomes=OUT)
    assert not ma.failed and ma.interactions == ()
    for o in OUT:
        of, oa = mp.outcomes[o], ma.outcomes[o]
        for i, c in enumerate(codes):
            j = ma.columns.index(f"F:{c}")
            assert math.isclose(oa.coef[j], of.theta[f"TRT{i + 2:03d}"], abs_tol=1e-10)
        assert math.isclose(oa.coef[0], of.mu, abs_tol=1e-10)
        assert oa.df == of.df and math.isclose(oa.psi2, of.psi2, rel_tol=1e-9)
        assert np.allclose(oa.cov, of.cov, rtol=1e-8, atol=1e-14)
    # 함께 켠 처리를 재기 전에는 상호작용 열을 식별할 수 없어 뺀다
    if k >= 2:
        ma2 = cb.fit_additive(trays, fo, codes, interactions=[(codes[0], codes[1])], outcomes=OUT)
        assert ma2.interactions == () and any("식별할 수 없어" in t for t in ma2.trace)


def test_additive_interaction_after_measuring_combo():
    rng = np.random.default_rng(41)
    trays = _ref_trays(rng)
    trays += [_tray(1, "S2", "TRT002", _values(rng, 6, {FRESH_WEIGHT: 0.1})),
              _tray(2, "S1", "TRT003", _values(rng, 6, {FRESH_WEIGHT: 0.1})),
              _tray(2, "S2", "TRT004", _values(rng, 6, {FRESH_WEIGHT: 0.5}))]
    fo = {"REF": frozenset(), "TRT002": {"A"}, "TRT003": {"B"}, "TRT004": {"A", "B"}}
    ma = cb.fit_additive(trays, fo, ["A", "B"], interactions=[("B", "A")], outcomes=OUT)
    assert ma.interactions == (("A", "B"),) and "I:A*B" in ma.columns
    mean, var = ma.predict({"A", "B"}, FRESH_WEIGHT)
    mp = cb.fit_plant_model(trays, None, OUT)
    assert math.isclose(mean, mp.outcomes[FRESH_WEIGHT].theta["TRT004"], abs_tol=1e-10)   # 포화 모형
    with pytest.raises(cb.ComboError):
        cb.fit_additive(trays, fo, ["A", "B"], interactions=[("A", "Z")], outcomes=OUT)


# ------------------------------------------------------------------ 열거·필터·점수·기본 쌍

def _factors(k):
    keys = [v for v in VARIABLES if v not in ("air_temp_night_c",)][:k]
    return [ComboFactor(factor_code=f"F{i}", condition_id=f"C{i + 1}", setpoint_key=key, unit="u",
                        control_value=float(BASE[key]), tested_value=float(BASE[key]) + 1.0, origin="C_POSITIVE")
            for i, key in enumerate(keys)]


@pytest.mark.parametrize("k", FACTOR_COUNTS)
def test_enumerate_excludes_measured_and_counts(k):
    fs = _factors(k)
    measured = [set()] + [{f.factor_code} for f in fs]
    cands, info = cb.enumerate_combos(fs, BASE, _d_input(), measured=measured)
    sets = [frozenset(c.factors_on) for c in cands]
    assert len(sets) == len(set(sets)) == info["count"] == 2 ** k - 1 - k
    assert not any(s in {frozenset(m) for m in measured} for s in sets)
    for c in cands:
        assert c.candidate_id == "CMB:" + "+".join(c.factors_on)
        changed = {key for key in BASE if abs(c.setpoints[key] - BASE[key]) > 1e-12}
        assert changed == {f.setpoint_key for f in fs if f.factor_code in c.factors_on}


@pytest.mark.parametrize("k", [f for f in FACTOR_COUNTS if f >= 3])
def test_enumerate_fix_factors_and_cap(k):
    fs = _factors(k)
    on, off = fs[0].factor_code, fs[1].factor_code
    fix = [{"factor_code": on, "on": True, "reason": "r"}, {"factor_code": off, "on": False, "reason": "r"}]
    cands, info = cb.enumerate_combos(fs, BASE, _d_input(), measured=[set(), {on}], fix_factors=fix)
    assert all(on in c.factors_on and off not in c.factors_on for c in cands)
    assert len(cands) == info["count"] == 2 ** (k - 2) - 1           # {on} 하나는 이미 잼
    cap = 2 ** k - 1 - k - 1
    with pytest.raises(cb.ComboError, match="fix_factors"):
        cb.enumerate_combos(fs, BASE, _d_input(grid_max_points=cap), measured=[set()] + [{f.factor_code} for f in fs])
    ok, _ = cb.enumerate_combos(fs, BASE, _d_input(grid_max_points=cap), measured=[set()] + [{f.factor_code} for f in fs],
                                fix_factors=fix[:1])
    assert ok
    with pytest.raises(cb.ComboError):
        cb.enumerate_combos(fs, BASE, _d_input(), fix_factors=[{"factor_code": "없음", "on": True, "reason": "r"}])
    with pytest.raises(cb.ComboError, match="아직 구현하지 않음"):
        cb.enumerate_combos(fs, BASE, _d_input(combo={"level_mode": "GRID"}))


def test_enumerate_hard_filter_callback_and_room_pair_rule():
    fs = _factors(3)
    hit = fs[2].setpoint_key

    def hard(sp):
        return ["SAFETY"] if abs(sp[hit] - BASE[hit]) > 1e-9 else []
    cands, info = cb.enumerate_combos(fs, BASE, _d_input(), measured=[set()], hard_filter=hard)
    blocked = [c for c in cands if c.filtered_reason]
    assert blocked and all(fs[2].factor_code in c.factors_on and c.filtered_reason == "SAFETY" for c in blocked)
    assert info["filtered"] == len(blocked)
    a = {**BASE, "air_temp_day_c": 26.0}
    assert cb.pair_room_problem(a, BASE, ["air_temp_day_c"], same_room=True).startswith("ROOM_MISMATCH")
    assert cb.pair_room_problem(a, BASE, ["air_temp_day_c"], same_room=False) is None
    assert cb.pair_room_problem(BASE, dict(BASE), ["air_temp_day_c"], same_room=True) is None


@pytest.mark.parametrize("k", [2, 3, 4])
def test_score_rank_and_default_pair(k):
    rng = np.random.default_rng(50 + k)
    # 기준 조성이 목표와 같으면 대조 거리가 0에 가까워 향 점수가 불안정하다 → 기준 조성을 목표에서 떼어 둔다(시험용 가정값)
    off = {sorted(TARGETS)[0]: -0.6}
    trays = [_tray(0, "S1", "TRT001", _values(rng, 10, off)), _tray(0, "S2", "TRT001", _values(rng, 10, off)),
             _tray(1, "S1", "TRT001", _values(rng, 10, off))]
    fs = _factors(k)
    fo = {"REF": frozenset()}
    for i, f in enumerate(fs):
        tid = f"TRT{i + 2:03d}"
        trays.append(_tray(1 + i, "S2", tid, _values(rng, 10, {**off, FRESH_WEIGHT: 0.08 * (i + 1)})))
        fo[tid] = frozenset({f.factor_code})
    ma = cb.fit_additive(trays, fo, [f.factor_code for f in fs], outcomes=OUT)
    cands, _ = cb.enumerate_combos(fs, BASE, _d_input(), measured=list(fo.values()))
    d_in = _d_input()
    scored = cb.score_combos(ma, cands, frozenset(), FORM, d_in)
    assert all(c.p_meet is not None and 0 <= c.p_better <= 1 and c.pred_sd > 0 for c in scored)
    assert scored == cb.score_combos(ma, cands, frozenset(), FORM, d_in)          # 결정론
    full = next(c for c in scored if len(c.factors_on) == k)
    assert full.pred_delta_d > 0 and full.pred["LOG_DELTA"][FRESH_WEIGHT] > 0
    tables = cb.rank_tables(scored)
    conf = tables["confirm"]
    assert [(-c.p_meet, -c.pred_delta_d) for c in conf] == sorted((-c.p_meet, -c.pred_delta_d) for c in conf)
    assert [c.pred_sd for c in tables["info"]] == sorted((c.pred_sd for c in tables["info"]), reverse=True)
    pair = cb.default_pair(conf, ComboSettings(), ["S2", "S1"])
    assert [t.shelf_id for t in pair] == ["S1", "S2"] and pair[0].ref == conf[0].candidate_id
    if len(conf) >= 2:          # 요인이 둘이면 측정하지 않은 조합이 하나뿐이라 둘째 트레이는 대조
        assert [t.source for t in pair] == ["RANK", "RANK"] and pair[1].ref != pair[0].ref
    else:
        assert [t.source for t in pair] == ["RANK", "CTL"]
    ctl = cb.default_pair(conf, ComboSettings(tray_default="CONTROL_PLUS_NEW"), ["S1", "S2"])
    assert [t.source for t in ctl] == ["CTL", "RANK"]
    inc = cb.default_pair(conf, ComboSettings(tray_default="INCUMBENT_PLUS_NEW"), ["S1", "S2"], incumbent_id="TRT003")
    assert [(t.source, t.ref) for t in inc][0] == ("INCUMBENT", "TRT003")
    reg = cb.default_pair(conf, ComboSettings(), ["S1", "S2"], regrow_target="TRT003")
    assert [t.source for t in reg] == ["REGROW", "RANK"]
    assert [t.source for t in cb.default_pair(conf[:1], ComboSettings(), ["S1", "S2"])] == ["RANK", "CTL"]
    assert cb.default_pair([], ComboSettings(), ["S1", "S2"]) == []
    # 방 규칙 콜백이 2위를 막으면 그다음 순위
    if len(conf) >= 3:
        blocked_id = conf[1].candidate_id
        p2 = cb.default_pair(conf, ComboSettings(), ["S1", "S2"], pair_ok=lambda a, b: b.candidate_id != blocked_id)
        assert p2[1].ref == conf[2].candidate_id
    pred = cb.predict_combo(ma, conf[0].factors_on, FORM, d_in, plants={o: 10 for o in OUT})
    assert pred["DESIRABILITY"]["scale"] == "LINEAR" and pred[FRESH_WEIGHT]["scale"] == "LOG"
    assert all(v["reference_basis"] == "POOLED_REFERENCE" for v in pred.values())
    noiseless = cb.predict_combo(ma, conf[0].factors_on, FORM, d_in)
    assert pred[FRESH_WEIGHT]["sd"] > noiseless[FRESH_WEIGHT]["sd"]                # ψ²/식물 수 잡음


# ------------------------------------------------------------------ 요인 표(SETPOINT_CONFLICT, 방 규칙, [결정 P3])

def _cond(cid, factor, key, treat):
    return SelectedCondition(condition_id=cid, factor_code=factor, setpoint_key=key, unit="u",
                             control_value=BASE[key], treatment_value=treat, source_levels=[treat], bundle_ids=["B1"],
                             group_count=2, rank_score=0.1, trace=[])


def _result(cid, judgment, hold=None, gain=0.1):
    return ConditionResult(condition_id=cid, effects=[], desirability_control=0.5, desirability_treatment=0.5 + gain,
                           aroma_distance_control=2.0, aroma_distance_treatment=1.9, fresh_weight_control=50.0,
                           fresh_weight_treatment=55.0, judgment=judgment, judgment_trace=[], expected_scoring=[],
                           hold_reason=hold)


ROOM_FORM = PurposeForm.model_validate({**F.FORM, "lab_control_ranges": F.FORM["lab_control_ranges"] + [
    {"variable": "air_temp", "lo": 18, "hi": 30, "unit": "C", "granularity": "room"}]})


def _c_inputs(judgments):
    fmap = R1["factor_map"] + [{"factor_code": "FAR_RED_ALT", "setpoint_key": "far_red_ratio", "granularity": "shelf"}]
    conds = [_cond("C1", "LIGHT_QUALITY", "far_red_ratio", 0.1), _cond("C2", "EC_NUTRIENT_CONC", "ec_ms_cm", 2.0),
             _cond("C3", "LIGHT_INTENSITY", "ppfd_umol_m2_s", 320.0), _cond("C4", "TEMPERATURE", "air_temp_day_c", 26.0),
             _cond("C5", "FAR_RED_ALT", "far_red_ratio", 0.2)]
    inp = Round1Input.model_validate({**R1, "factor_map": fmap, "layout": "PAIRED_SCREEN"})
    design = Round1Design(design_id="DSN-R1-001", project_id="P", round1_input=inp, conditions=conds,
                          runs=[{"run_no": 1, "run_dir": "c/run1/", "shelf_arms": {"S1": "CTL", "S2": "C1"}}],
                          not_tested=[], candidates=[], modifications=[], expected=[], trace=[], seed=1)
    report = Round1Report(report_id="RPT", project_id="P", design_id="DSN-R1-001",
                          results=[_result(c.condition_id, judgments.get(c.condition_id, "POSITIVE")) for c in conds],
                          data_lock_ids=[], warnings=[], method_trace=[])
    return design, report


def test_eligible_combo_factors_setpoint_conflict_and_rooms():
    steps = {**STEPS, "air_temp_day_c": 0.5}
    d_in = _d_input(factor_steps=steps)
    design, report = _c_inputs({})
    fs, ex = cb.eligible_combo_factors(report, design, ROOM_FORM, d_in, rooms_split=False)
    codes = {(x["factor_code"], x["code"]) for x in ex}
    assert ("FAR_RED_ALT", "SETPOINT_CONFLICT") in codes                 # 같은 설정값 키의 뒤 요인
    assert ("TEMPERATURE", "NOT_IDENTIFIABLE") in codes                  # 같은 방: 방 단위 요인 제외
    assert [f.factor_code for f in fs] == ["LIGHT_QUALITY", "EC_NUTRIENT_CONC", "LIGHT_INTENSITY"]
    fs2, ex2 = cb.eligible_combo_factors(report, design, ROOM_FORM, d_in, rooms_split=True)
    t = next(f for f in fs2 if f.factor_code == "TEMPERATURE")
    assert t.room_level and t.tested_value == 26.0 and t.origin == "C_POSITIVE"
    assert ("TEMPERATURE", "NOT_IDENTIFIABLE") not in {(x["factor_code"], x["code"]) for x in ex2}
    # 설정 간격이 없으면 방이 나뉘어도 NO_STEP
    _, ex3 = cb.eligible_combo_factors(report, design, ROOM_FORM, _d_input(), rooms_split=True)
    assert ("TEMPERATURE", "NO_STEP") in {(x["factor_code"], x["code"]) for x in ex3}
    # 요인 수 상한 기본 없음, 주면 C 바람직도 차이 순
    capped, ex4 = cb.eligible_combo_factors(report, design, ROOM_FORM, _d_input(factor_steps=steps,
                                            combo={"max_factors": 1}), rooms_split=True)
    assert len(capped) == 1 and any(x["code"] == "OVER_MAX_FACTORS" for x in ex4)
    # 옛 경로 기본 동작: 키워드 없이 부르면 같은 설정값 키 요인 둘을 모두 넘긴다(탐색 공간 생성이 멈추는 지금 동작)
    from herb_ai.stage_d.space import eligible_factors
    old, _ = eligible_factors(design, report, ROOM_FORM, True, steps, 6)
    assert {c.condition_id for c in old} >= {"C1", "C5"} and "C4" not in {c.condition_id for c in old}


@pytest.mark.parametrize("mode,include,expect_in", [
    ("NO", ["EC_NUTRIENT_CONC"], False), ("RESEARCHER_CHOICE", [], False),
    ("RESEARCHER_CHOICE", ["EC_NUTRIENT_CONC"], True), ("ALL_BUT_NEGATIVE", [], True)])
def test_include_undetermined_modes(mode, include, expect_in):
    design, report = _c_inputs({"C2": "UNDETERMINED", "C3": "NEGATIVE"})
    inc = [{"factor_code": c, "reason": "연구원 토의"} for c in include]
    fs, ex = cb.eligible_combo_factors(report, design, FORM, _d_input(combo={"include_undetermined": mode}),
                                       include_factors=inc, rooms_split=False)
    got = {f.factor_code: f for f in fs}
    assert ("EC_NUTRIENT_CONC" in got) is expect_in
    assert "LIGHT_INTENSITY" not in got                                   # NEGATIVE는 어느 설정에서도 넣지 않는다
    if expect_in:
        assert got["EC_NUTRIENT_CONC"].origin == "C_UNDETERMINED" and got["EC_NUTRIENT_CONC"].include_reason
    if mode == "NO" and include:
        assert any(x["code"] == "INCLUDE_IGNORED" for x in ex)
    space = cb.combo_search_space(design, fs, FORM, _d_input(), BASE, excluded=ex)
    assert {d.setpoint_key: d.origin for d in space.dimensions}.get("ec_ms_cm") == \
        ("C_UNDETERMINED" if expect_in else None)


def test_factors_on_and_hard_filter_wrapper():
    design, report = _c_inputs({})
    d_in = _d_input()
    fs, ex = cb.eligible_combo_factors(report, design, FORM, d_in, rooms_split=False)
    space = cb.combo_search_space(design, fs, FORM, d_in, BASE, excluded=ex)
    sp_all = cb.combo_setpoints([f.factor_code for f in fs], fs, BASE)
    assert cb.factors_on(sp_all, fs, BASE) == frozenset(f.factor_code for f in fs)
    assert cb.factors_on({**BASE, "ph": 6.5}, fs, BASE) is None          # 요인 표 밖 설정값
    measured = [dict(BASE)] + [cb.combo_setpoints([f.factor_code], fs, BASE) for f in fs]
    hard = cb.combo_hard_filter(space, FORM, d_in, BASE, measured, tank_per_shelf=True, rooms_split=False)
    assert hard(sp_all) == []
    assert "DUPLICATE" in hard(dict(BASE))
    rule = {"rule_id": "SE-X", "conditions": [{"key": "ec_ms_cm", "op": ">=", "value": 2.0}]}
    hard2 = cb.combo_hard_filter(space, FORM, _d_input(safety_rules=[rule]), BASE, measured, tank_per_shelf=True,
                                 rooms_split=False)
    assert "SAFETY" in hard2(sp_all)


# ------------------------------------------------------------------ 정지 규칙

def _e(tid, r, status, role="COMBO", pre=False, cmp=None, surprise=False):
    return AcceptanceEntry(treatment_id=tid, setting_key=f"k{tid}", round_no=r, role=role, status=status,
                           comparison=cmp, preregistered=pre, surprise=surprise)


def _cand(p=0.5, dd=0.05):
    return ComboCandidate(candidate_id="CMB:A", factors_on=["A"], setpoints={}, p_meet=p, pred_delta_d=dd,
                          p_better=0.7, pred_sd=0.1)


SPEC = StopRuleSpec()
GATES = {"d_floor": 0.1, "aroma_distance_max": 0.5}


def _eval(history, *, regrow=True, m_req=2, cands=(), runs=1, inc=None, max_runs=None, gates=GATES, acks=()):
    s = ComboSettings(regrow_before_finalize=regrow, max_runs=max_runs)
    ev = cb.combo_stop_evaluate(history, s, m_req, SPEC, list(cands), runs_started=runs, incumbent_id=inc,
                                gates=gates, surprise_acks=acks)
    assert set(ev.allowed_options) <= set(CONTINUE_OPTIONS) | set(TERMINAL_OPTIONS)
    assert ev.allowed_options == [o for o in META_OPTIONS if o in ev.allowed_options]
    return ev


def test_stop_blocked_and_adjust_target():
    ev = _eval([], gates={**GATES, "blocked": ["잠그지 않은 작기 3"]})
    assert ev.recommendation is None and ev.reason_code == "BLOCKED" and ev.allowed_options == []
    ev = _eval([_e("TRT002", 2, "BORDERLINE")], gates={"d_floor": 0.9, "aroma_distance_max": 0.5}, cands=[_cand()])
    assert (ev.recommendation, ev.reason_code) == ("ADJUST_TARGET", "UNREACHABLE_FLOOR")
    assert ev.allowed_options == [o for o in META_OPTIONS if o in ("STOP", "ADJUST_TARGET")]
    ev = _eval([_e("TRT002", 2, "MEETS")], gates={"d_floor": 0.9, "aroma_distance_max": 0.5}, inc="TRT002",
               regrow=False)
    assert ev.recommendation == "FINALIZE"                                # 실측 MEETS가 있으면 G0-5 통과
    ev = _eval([], cands=[_cand(p=0.01), _cand(p=0.02)])
    assert (ev.recommendation, ev.reason_code) == ("ADJUST_TARGET", "NO_FEASIBLE")


@pytest.mark.parametrize("m_req", [1, 2, 3])
def test_stop_finalize_needs_preregistered_regrow_when_p2_true(m_req):
    hist = [_e("TRT001", 1, "MEETS", role="C_CONDITION"), _e("TRT005", 2, "MEETS")]
    hist += [_e("TRT005", 2 + i, "MEETS", role="REGROW", pre=True) for i in range(1, m_req)]
    ev = _eval(hist, m_req=m_req, inc="TRT005", cands=[_cand()], runs=m_req)
    assert (ev.recommendation, ev.target_treatment) == ("FINALIZE", "TRT005") and "TRT005" in ev.eligible
    assert "TRT001" not in ev.eligible                                    # 대조군은 확정 대상이 아니다
    if m_req >= 2:
        # 첫 충족 뒤의 충족이 REGROW가 아니면(새 조합 판정, 사전 등록 없음) 세지 않는다 → CONFIRM_ROUND
        bad = [_e("TRT005", 2, "MEETS")] + [_e("TRT005", 2 + i, "MEETS", role="COMBO") for i in range(1, m_req)]
        ev2 = _eval(bad, m_req=m_req, inc="TRT005", cands=[_cand()])
        assert (ev2.recommendation, ev2.target_treatment) == ("CONFIRM_ROUND", "TRT005")
        assert ev2.settings["TRT005"]["qualifying_rounds"] == [2]
        unreg = [_e("TRT005", 2, "MEETS")] + [_e("TRT005", 2 + i, "MEETS", role="REGROW", pre=False)
                                             for i in range(1, m_req)]
        assert _eval(unreg, m_req=m_req, inc="TRT005").recommendation == "CONFIRM_ROUND"


@pytest.mark.parametrize("regrow,expect", [(True, "CONFIRM_ROUND"), (False, "FINALIZE")])
def test_stop_single_meets_depends_on_p2(regrow, expect):
    ev = _eval([_e("TRT004", 2, "MEETS")], regrow=regrow, inc="TRT004", cands=[_cand()])
    assert ev.recommendation == expect and ev.target_treatment == "TRT004"
    assert ("FINALIZE" in ev.allowed_options) is (not regrow)


def test_stop_latest_fails_and_borderline():
    hist = [_e("TRT004", 2, "MEETS"), _e("TRT004", 3, "MEETS", role="REGROW", pre=True),
            _e("TRT004", 4, "FAILS", role="REGROW", pre=True)]
    ev = _eval(hist, inc="TRT004", cands=[_cand()])
    assert ev.recommendation == "CONTINUE" and "TRT004" not in ev.eligible
    # [결정 P2] 다시 기른 결과가 불합격이면 재실험은 권고하지 않지만 연구원이 고를 수 있고, 어떤 선택이든 확인이 필요하다
    assert "CONFIRM_ROUND" in ev.allowed_options and ev.settings["TRT004"]["regrow_odd"]
    assert cb.REGROW_RESULT_ODD in ev.requires_ack
    ev = _eval([_e("TRT004", 2, "BORDERLINE")], inc="TRT004", regrow=False)
    assert ev.recommendation == "CONFIRM_ROUND"


def test_stop_continue_and_stop_reasons():
    ev = _eval([], cands=[_cand()])
    assert (ev.recommendation, ev.reason_code) == ("CONTINUE", "CONTINUE")
    assert ev.allowed_options == [o for o in META_OPTIONS if o in ("CONTINUE", "STOP", "ADJUST_TARGET")]
    ev = _eval([], cands=[])
    assert (ev.recommendation, ev.reason_code) == ("STOP", "NO_CANDIDATE")
    ev = _eval([_e("TRT004", 2, "BORDERLINE")], cands=[_cand()], runs=3, max_runs=3, inc="TRT004")
    assert (ev.recommendation, ev.reason_code) == ("STOP", "BUDGET")
    assert not {"CONTINUE", "CONFIRM_ROUND"} & set(ev.allowed_options)
    stag = [_e("TRT004", 2, "BORDERLINE", cmp="UNDETERMINED")]
    ev = _eval(stag, cands=[_cand(dd=0.001)])
    assert (ev.recommendation, ev.reason_code) == ("STOP", "STAGNATION")
    assert _eval(stag, cands=[_cand(dd=0.1)]).recommendation == "CONTINUE"    # 예측 개선이 남으면 정체 아님
    assert _eval([_e("TRT004", 2, "BORDERLINE", cmp="BETTER")], cands=[_cand(dd=0.001)]).recommendation == "CONTINUE"
    filtered = _cand().model_copy(update={"filtered_reason": "SAFETY"})
    assert _eval([], cands=[filtered]).reason_code == "NO_CANDIDATE"


def test_stop_surprise_needs_ack():
    hist = [_e("TRT006", 2, "MEETS"), _e("TRT006", 3, "MEETS", role="REGROW", pre=True, surprise=True)]
    ev = _eval(hist, inc="TRT006", cands=[_cand()])
    assert ev.recommendation == "CONFIRM_ROUND" and SURPRISE_ON_FINALIST in ev.requires_ack
    assert cb.REGROW_RESULT_ODD in ev.requires_ack          # [결정 P2] 확인하지 않은 SURPRISE는 이상한 결과다
    assert "FINALIZE" in ev.allowed_options and ev.eligible == []
    ok = _eval(hist, inc="TRT006", cands=[_cand()], acks=["TRT006"])
    assert ok.recommendation == "FINALIZE" and ok.requires_ack == []


# ------------------------------------------------------------------ hold_reason 기본 동작

def test_hold_reason_default_unchanged_and_unit_rules_off():
    args = (1, ["S1"], 3, 12, 0.75, 6)
    default = acc.hold_reason(*args)
    assert default == acc.hold_reason(*args, unit_rules=True)
    assert default.split(" / ")[0].startswith("HOLD_UNITS") and "HOLD_ONE_SHELF" in default
    assert default == ("HOLD_UNITS: 유효 단위 1개(< 2) / HOLD_ONE_SHELF: 선반 1개에만 놓임 / "
                       "HOLD_GCMS_SHARE: GC-MS 시료 3/12(< 75%, 예시) / HOLD_GCMS_MIN: GC-MS 시료 3개(< 6, 예시)")
    off = acc.hold_reason(*args, unit_rules=False)
    assert "HOLD_UNITS" not in off and "HOLD_ONE_SHELF" not in off and off.startswith("HOLD_GCMS_SHARE")
    assert acc.hold_reason(1, 1, 12, 12, 0.75, 6, unit_rules=False) is None
    assert acc.hold_reason(1, 1, 12, 12, 0.75, 6, lock_valid=False, unit_rules=False).startswith("HOLD_LOCK")


# ------------------------------------------------------------------ 배치 combo_run

def test_combo_run_fixed_sorted_shelves():
    runs, info = combo_run(["R3-A", "R3-B"], ["S2", "S1"], 5, 3)
    assert len(runs) == 1 and runs[0].shelf_arms == {"S1": "R3-A", "S2": "R3-B"}
    assert runs[0].run_no == 5 and runs[0].round_no == 3 and runs[0].run_dir == "d/run5/"
    assert combo_run(["R3-A", "R3-B"], ["S2", "S1"], 5, 3) == (runs, info)       # 무작위화 없음
    same, info2 = combo_run(["R3-A", "R3-A"], ["S1", "S2"], 6, 4)
    assert same[0].shelf_arms == {"S1": "R3-A", "S2": "R3-A"} and info2["same_treatment_both_trays"]
    assert "seed" not in info and "rng" not in info
    plan = sample_plan(same, 6)
    assert plan["per_arm"]["R3-A"] == {"units": 2, "gcms_planned": 12}
    for bad in (dict(arms=["A"], shelves=["S1", "S2"]), dict(arms=["A", "B"], shelves=["S1", "S1"]),
                dict(arms=["A", "B", "C"], shelves=["S1", "S2"])):
        with pytest.raises(ValueError):
            combo_run(bad["arms"], bad["shelves"], 5, 3)
    with pytest.raises(ValueError):
        combo_run(["A", "B"], ["S1", "S2"], 5, 1)


# ------------------------------------------------------------------ 합친 기준 자료 구성·트레이 요약

def test_reference_composition_hash_and_round0_trays():
    rng = np.random.default_rng(60)
    refs = _ref_trays(rng)
    a = cb.reference_composition(refs, {0: "LOCK-R0", 1: "LOCK-C1"})
    b = cb.reference_composition(list(reversed(refs)), {0: "LOCK-R0", 1: "LOCK-C1"})
    assert a == b and a.entries[0].run_no == 0 and a.entries[0].lock_id == "LOCK-R0"
    assert cb.reference_composition(refs[:2], {0: "LOCK-R0"}).hash != a.hash
    tk = sorted(TARGETS)
    rows = []
    for run, shelf, tid in ((0, "S1", "TRT001"), (0, "S2", "TRT001"), (2, "S1", "TRT002")):
        for i in range(4):
            rel = {k: TARGETS[k] * (1 + 0.01 * i) for k in tk}
            rows.append({"run_no": run, "round_no": 0, "shelf_id": shelf, "treatment_id": tid,
                         "plant_id": f"{run}{shelf}{i}", "fw": 50.0 + i, "rel": rel, "measured": tk, "detected": tk,
                         "abs_total": 1000.0 + i})
    trays = cb.summarize_trays(rows, OUT, 0.01, planned={(0, "S1"): 4, (0, "S2"): 4, (2, "S1"): 4},
                               lock_ids={0: "LOCK-R0"})
    assert [(t.run_no, t.shelf_id) for t in trays] == [(0, "S1"), (0, "S2"), (2, "S1")]
    assert trays[0].lock_id == "LOCK-R0" and trays[0].n_gcms_planned == 4
    assert math.isclose(trays[0].y[FRESH_WEIGHT], float(np.mean(np.log([50, 51, 52, 53]))))


# ------------------------------------------------------------------ 가상 재배 시설 V4

def test_truth_variant_v4_removes_run_and_shelf_effects():
    from virtual_farm.lab import list_variants, load_truth
    assert "V4" in list_variants(CROP)
    t = load_truth(CROP, "V4")
    for key in ("sigma_run_fw", "sigma_run_aroma", "sigma_shelf_x_run", "sigma_shelf_fw", "sigma_shelf_aroma",
                "layer_temp_offset_c"):
        assert t[key] == 0.0, key
    assert t["treatment_response"] == load_truth(CROP)["treatment_response"]


# ------------------------------------------------------------------ [결정 P2] 다시 기른 결과가 이상할 때 연구원 선택
@pytest.mark.parametrize("status,surprise", [("HELD", False), ("FAILS", False), ("BORDERLINE", False), ("MEETS", True)])
def test_odd_regrow_lets_researcher_choose_retest(status, surprise):
    from herb_ai.stage_d.combo_flow import _combo_check_choice
    hist = [_e("TRT004", 2, "MEETS"), _e("TRT004", 3, status, role="REGROW", pre=True, surprise=surprise)]
    ev = _eval(hist, inc="TRT004", cands=[_cand()])
    assert ev.settings["TRT004"]["regrow_odd"] and ev.settings["TRT004"]["can_confirm"]
    assert "CONFIRM_ROUND" in ev.allowed_options and cb.REGROW_RESULT_ODD in ev.requires_ack
    ack = [{"flag": cb.REGROW_RESULT_ODD, "reason": "측정 문제로 보여 한 번 더 기른다"}]
    with pytest.raises(ValueError, match=cb.REGROW_RESULT_ODD):
        _combo_check_choice(ev, "CONFIRM_ROUND", "TRT004", "재실험", [])
    _combo_check_choice(ev, "CONFIRM_ROUND", "TRT004", "재실험", ack)
    with pytest.raises(ValueError, match=cb.REGROW_RESULT_ODD):   # 재실험하지 않는 선택도 연구원이 밝힌다
        _combo_check_choice(ev, "STOP", None, "그만한다", [])


def test_clean_regrow_and_older_odd_regrow_need_no_choice():
    clean = [_e("TRT004", 2, "MEETS"), _e("TRT004", 3, "MEETS", role="REGROW", pre=True)]
    ev = _eval(clean, inc="TRT004", cands=[_cand()])
    assert ev.recommendation == "FINALIZE" and cb.REGROW_RESULT_ODD not in ev.requires_ack
    older = [_e("TRT004", 2, "MEETS"), _e("TRT004", 3, "HELD", role="REGROW", pre=True), _e("TRT009", 4, "BORDERLINE")]
    ev = _eval(older, inc="TRT009", cands=[_cand()])
    assert not ev.settings["TRT004"]["regrow_odd"] and cb.REGROW_RESULT_ODD not in ev.requires_ack
