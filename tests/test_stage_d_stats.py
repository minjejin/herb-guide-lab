"""D 단계 조각 1·2 시험: 출력 불변 리팩터, round_d 스키마, 통계(stats), 합격 판정(acceptance).

설계 docs/decisions/stage_d_design.md 12.7절 1·2·4·9번과 12.4절 리팩터. 모의·결정론(난수는 고정 시드).
"""
import json
import math

import numpy as np
import pytest
from pydantic import ValidationError

from herb_ai.domain.purpose import AcceptanceCriteria, PurposeForm
from herb_ai.domain.review import ReviewRecord
from herb_ai.domain.round0 import GcmsRow, Round0Input
from herb_ai.domain.round1 import CrossoverRun
from herb_ai.domain.round_d import (
    FRESH_WEIGHT, INTENSITY, AcceptanceEntry, DRun, Interval, LedgerPrediction, RoundExpectation, SafetyRule,
    SearchDimension, SearchSpace, StageDInput, StopRuleSpec, TreatmentRecord, TrustRegionSpec, UnitSummary,
    VariancePriorSpec,
)
from herb_ai.knowledge.catalogs import DATA_DIR, load_catalog, load_crop_profile
from herb_ai.stage_a.pipeline import StageA, StageError, _next_round_fields, fill_sheet
from herb_ai.stage_b.analysis import map_compounds
from herb_ai.stage_b.design import make_plan
from herb_ai.stage_c.analysis import fit_treatment, score_expectations, t_quantile
from herb_ai.stage_c.pipeline import StageC
from herb_ai.stage_d.acceptance import (
    acceptance_status, aitchison, control_intensity, d_floor, distance_dominance, hold_reason, lod_bound,
)
from herb_ai.stage_d.stats import (
    cell_multiplier, cholesky_jitter, contrast, draw_mvt, fit_ols, pooled_variance, round_fit, t_cdf, t_interval,
    t_quantile_exact, unit_summaries,
)
from tests.fixtures.stage_a import papers as F
from tests.test_stage_b import CROP, INPUT
from virtual_farm.lab import TRUTH_DIR, VirtualLab

FORM_TEMPLATE = json.loads((DATA_DIR / "templates" / f"purpose_form.{CROP}.json").read_text(encoding="utf-8"))
STEPS = {"ppfd_umol_m2_s": 10, "far_red_ratio": 0.01, "ec_ms_cm": 0.1, "ph": 0.1, "photoperiod_h": 0.5}   # 예시
TIPBURN = {"rule_id": "SE-TIPBURN", "conditions": [{"key": "ec_ms_cm", "op": ">=", "value": 2.4},
                                                   {"key": "ppfd_umol_m2_s", "op": ">=", "value": 350}]}   # 예시


def _d_input(**kw):
    return StageDInput.model_validate({"factor_steps": STEPS, "safety_rules": [TIPBURN], **kw})


# ------------------------------------------------------------------ 1. 출력 불변 리팩터

def _plant_rows_reference(st, plan, h, g, bundle, run, idx):
    """분리 전 `StageC._plant_rows`를 그대로 옮긴 기준 구현(회귀 비교용). 검출 성분 목록(detected)은
    2026-12-13 미검출 대체 규칙 통일 때 더했다."""
    mapping, _ = map_compounds(g, st.catalog, bundle["compound_mapping"])
    excl = set(bundle["exclusions"])
    rep = st.catalog.rules.feasibility.lod_replacement_factor
    conc, detected = {}, {}
    for x in g:
        if x.plant_id in excl or x.sample_id in excl or x.compound_raw not in mapping:
            continue
        lod = x.lod or 0.0
        v = x.conc if (x.conc is not None and x.conc >= lod) else lod * rep
        conc.setdefault(x.plant_id, {}).setdefault(mapping[x.compound_raw], 0.0)
        conc[x.plant_id][mapping[x.compound_raw]] += v
        if x.conc is not None and x.conc > 0 and x.conc >= lod:   # 검출: 양수이고 검출 한계 이상(독립 계산)
            detected.setdefault(x.plant_id, set()).add(mapping[x.compound_raw])
    shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
    first_shelf = plan.layout.shelves[0].shelf_id
    rows = []
    for x in h:
        if x.plant_id in excl:
            continue
        c = conc.get(x.plant_id, {})
        tot = sum(c.values())
        rel = {k: v / tot * 100 for k, v in c.items()} if tot > 0 else {}
        sh = shelf_of[x.plant_id]
        rows.append({"run": run.run_no, "plant_id": x.plant_id, "shelf": sh,
                     "arm": run.shelf_arms.get(sh, "CTL"),       # 2026-12-13 트레이 배정(PAIRED_SCREEN 준비)
                     "T": 1 if sh == run.treatment_shelf else 0, "S": 0 if sh == first_shelf else 1,
                     "R": idx, "fw": x.fresh_weight_g, "rel": rel,
                     "detected": sorted(detected.get(x.plant_id, ()))})   # 2026-12-13 미검출 대체 규칙 통일
    return rows, conc


def test_plant_conc_split_keeps_plant_rows(tmp_path):
    st = StageC(tmp_path / "p", tmp_path / "c", None)
    st._write("purpose_form.json", F.FORM)
    plan = make_plan("P", PurposeForm.model_validate(F.FORM), Round0Input.model_validate(INPUT))
    plan = plan.model_copy(update={"shelf_setpoints": {"S2": {"far_red_ratio": 0.1}}})
    lab = VirtualLab(CROP, 11, facility_seed=7, anchor_setpoints=dict(INPUT["setpoints"]))
    lab.start(plan)
    h, g = lab.harvest()
    g = g + [GcmsRow(sample_id=g[0].sample_id, plant_id=g[0].plant_id, compound_raw="미등록 성분", conc=1.0,
                     unit="ug_per_g_fw", lod=0.05, batch_id=g[0].batch_id)]
    bundle = {"compound_mapping": {}, "exclusions": {h[0].plant_id: "시험", g[-2].sample_id: "시험"}}
    run = CrossoverRun(run_no=2, condition_id="C1", treatment_shelf="S2", control_shelf="S1", run_dir="c/run2/")
    ref_rows, ref_conc = _plant_rows_reference(st, plan, h, g, bundle, run, 1)
    assert st._plant_conc(plan, g, bundle) == ref_conc
    assert st._plant_rows(plan, h, g, bundle, run, 1) == ref_rows
    assert len(ref_rows) == len(h) - 1 and any(r["rel"] for r in ref_rows)


def test_review_record_keeps_old_serialization_and_reads_old_files():
    old = {"review_id": "APR-000001", "project_id": "P", "kind": "TARGET", "version": 3, "decision": "APPROVED",
           "reviewer": "r", "reason": None, "artifact_hash": "h", "edits": [], "override_feasibility": False,
           "cultivar_decision": "CONFIRM", "decided_at": "t", "actor": "HUMAN"}
    rec = ReviewRecord.model_validate(old)                       # 다음 행동 필드가 없는 기존 기록
    assert (rec.meta_option, rec.meta_target, rec.flag_acks) == (None, None, [])
    assert rec.model_dump(mode="json") == old                    # 기본값이면 직렬화가 그대로(근거 DB 승인 사본 보존)
    nxt = ReviewRecord.model_validate({**old, "kind": "NEXT_ROUND", "version": 2, "cultivar_decision": None,
                                       "meta_option": "CONFIRM_ROUND", "meta_target": "TRT002",
                                       "flag_acks": [{"flag": "CR-EXTRAP", "reason": "확인"}]})
    dumped = nxt.model_dump(mode="json")
    assert dumped["meta_option"] == "CONFIRM_ROUND" and dumped["flag_acks"][0]["flag"] == "CR-EXTRAP"
    assert ReviewRecord.model_validate(dumped) == nxt
    with pytest.raises(ValidationError):
        ReviewRecord.model_validate({**old, "meta_option": "MAYBE"})


def test_next_round_fields_only_on_next_round_v2_or_later(tmp_path):
    ok = {"meta_option": "STOP", "meta_target": None, "flag_acks": [{"flag": "X", "reason": "r"}]}
    assert _next_round_fields("NEXT_ROUND", 2, ok) == ("STOP", None, [{"flag": "X", "reason": "r"}])
    assert _next_round_fields("NEXT_ROUND", 3, {"flag_acks": []}) == (None, None, [])
    assert _next_round_fields("DESIGN", 3, {"flag_acks": []}) == (None, None, [])   # 빈 목록은 값이 아니다
    for kind, version, sheet in (("NEXT_ROUND", 1, ok), ("DESIGN", 3, {"meta_option": "STOP"}),
                                 ("TARGET", 3, {"meta_target": "TRT002"}),
                                 ("INTERPRETATION", 2, {"flag_acks": [{"flag": "X", "reason": "r"}]}),
                                 ("NEXT_ROUND", 2, {"meta_option": "GO"}),
                                 ("NEXT_ROUND", 2, {"meta_target": 3}),
                                 ("NEXT_ROUND", 2, {"flag_acks": "CR-EXTRAP"})):
        with pytest.raises(StageError):
            _next_round_fields(kind, version, sheet)
    # A 단계 검수에서도 다음 행동 필드는 거부되고, 거부 뒤 정상 검수는 통과한다
    st = StageA(tmp_path / "p", tmp_path / "c", None, actor="SIMULATED")
    sheet = st.submit_form(F.FORM)
    for extra in ({"meta_option": "STOP"}, {"flag_acks": [{"flag": "X", "reason": "r"}]}):
        fill_sheet(sheet, "APPROVED", "sim", **extra)
        with pytest.raises(StageError, match="NEXT_ROUND"):
            st.apply_review("REQUIREMENTS", 1)
    raw = json.loads(sheet.read_text(encoding="utf-8"))
    for k in ("meta_option", "flag_acks"):
        raw.pop(k)
    sheet.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    fill_sheet(sheet, "APPROVED", "sim")
    rec = st.apply_review("REQUIREMENTS", 1)
    assert rec.meta_option is None and "meta_option" not in st._read("reviews.json")[0]


def test_sheet_extra_fields(tmp_path):
    st = StageA(tmp_path / "p", tmp_path / "c", None, actor="SIMULATED")
    plain = json.loads(st.submit_form(F.FORM).read_text(encoding="utf-8"))
    p = st._sheet("REQUIREMENTS", 1, st.form, {"x": 1}, extra_fields={
        "meta_option": None, "meta_target": None, "flag_acks": [], "recommendation": "STOP",
        "allowed_options": ["STOP", "ADJUST_TARGET"]})
    s = json.loads(p.read_text(encoding="utf-8"))
    assert s["flag_acks"] == [] and s["allowed_options"] == ["STOP", "ADJUST_TARGET"]
    keys = list(s)
    assert keys.index("allowed_options") < keys.index("edits") < keys.index("summary")
    assert set(s) - set(plain) == {"meta_option", "meta_target", "flag_acks", "recommendation", "allowed_options"}
    with pytest.raises(StageError, match="겹치는"):
        st._sheet("REQUIREMENTS", 1, st.form, {}, extra_fields={"decision": "APPROVED"})


def test_rounds_meeting_required_description():
    d = AcceptanceCriteria.model_fields["rounds_meeting_required"].description
    assert "서로 다른" in d and "연속 불요" in d and "연속 충족" not in d


# ------------------------------------------------------------------ 2. round_d 스키마

def test_stage_d_input_defaults_follow_design_table():
    inp = _d_input()
    assert (inp.max_runs, inp.max_rounds, inp.deadline, inp.run_cycle_days, inp.gcms_turnaround_days,
            inp.analysis_days, inp.e_stage_days, inp.report_days, inp.gcms_samples_max) == (
        6, 2, None, 57, 14, 7, 135, 14, None)
    assert (inp.max_factors, inp.evidence_margin, inp.extrapolation_max, inp.extrapolation_flag,
            inp.posterior_sd_flag, inp.min_new_distance, inp.grid_max_points) == (3, 0.1, 0.5, 0.3, 0.30, 0.05, 20000)
    assert (inp.lod_bound_share, inp.mc_variance_draws, inp.mc_coef_draws, inp.acceptance_draws, inp.acceptance_ci,
            inp.min_sample_share, inp.min_gcms_samples, inp.max_modifications) == (0.5, 64, 16, 2000, 0.95, 0.75, 6, 3)
    assert inp.desirability == {"aroma_ref_multiple": 2.0, "yield_ref_ratio": 1.2}
    assert inp.intensity_reference == "SAME_ROUND_CONTROL" and inp.seed == 20261214 and inp.is_example
    t = inp.trust
    assert (t.init, t.min, t.max, t.expand, t.shrink, t.conservative_factor) == (0.25, 0.1, 0.4, 1.5, 0.5, 0.5)
    p = inp.prior
    assert (p.source, p.linear_sd, p.quadratic_sd, p.interaction_sd, p.literature_shrink, p.literature_sd_min) == (
        "LAB_ONLY", 1.0, 0.5, 0.5, 0.5, 0.3)
    v = inp.variance_prior
    assert v.nu0 == 2 and v.unit_var == {"aroma": 0.005, "fresh_weight": 0.0025, "intensity": 0.005}
    assert v.run_var == {"aroma": 0.0025, "fresh_weight": 0.005, "intensity": 0.005}
    assert v.prior_for(FRESH_WEIGHT) == (0.0025, 0.005) and v.prior_for("any_compound") == (0.005, 0.0025)
    s = inp.stop
    assert (s.delta_min, s.mde_fraction, s.stagnation_rounds, s.better_prob, s.worse_prob, s.better_delta,
            s.surprise_z, s.p_meet_adjust, s.p_meet_low, s.p_meet_min) == (
        0.02, 0.5, 1, 0.9, 0.1, 0.02, 2.5, 0.05, 0.2, 0.3)
    assert all(x.is_example for x in (t, p, v, s, inp.safety_rules[0]))


def test_round_d_schemas_reject_extra_keys_and_non_finite():
    good = {"factor_steps": STEPS, "safety_rules": [TIPBURN]}
    bad_inputs = [
        {**good, "unknown": 1},                                        # 모르는 키
        {**good, "evidence_margin": float("nan")},                     # NaN
        {**good, "factor_steps": {"far_red_ratio": float("inf")}},     # 무한대
        {**good, "factor_steps": {"uv_dose": 1.0}},                    # 설정값 이름이 아님
        {**good, "factor_steps": {"ph": 0.0}},                         # 간격 0
        {**good, "factor_steps": {}},
        {"factor_steps": STEPS},                                       # 부작용 규칙은 필수 입력
        {**good, "safety_rules": [TIPBURN, TIPBURN]},                  # 규칙 ID 중복
        {**good, "safety_rules": [{"rule_id": "X", "conditions": [{"key": "ph", "op": "==", "value": 1}]}]},
        {**good, "deadline": "다음 달"},
        {**good, "extrapolation_flag": 0.6},
        {**good, "desirability": {"aroma_ref_multiple": 2.0}},
        {**good, "trust": {"init": 0.5}},
        {**good, "variance_prior": {"unit_var": {"aroma": 0.005}}},
        {**good, "stop": {"worse_prob": 0.95}},
    ]
    for bad in bad_inputs:
        with pytest.raises(ValidationError):
            StageDInput.model_validate(bad)
    assert StageDInput.model_validate({**good, "deadline": "2027-12-31"}).deadline == "2027-12-31"
    unit = {"run_no": 3, "round_no": 2, "shelf_id": "S1", "treatment_id": "TRT001", "n_fw": 12, "n_gcms": 6,
            "n_gcms_planned": 6, "y": {"FRESH_WEIGHT": 4.0}, "within_var": {"FRESH_WEIGHT": 0.01}}
    UnitSummary.model_validate(unit)
    for bad in ({**unit, "y": {"FRESH_WEIGHT": float("nan")}}, {**unit, "extra": 1}, {**unit, "n_fw": -1}):
        with pytest.raises(ValidationError):
            UnitSummary.model_validate(bad)
    with pytest.raises(ValidationError):
        Interval(mean=1.0, lo=2.0, hi=1.0)
    with pytest.raises(ValidationError):
        Interval(mean=float("inf"), lo=0.0, hi=1.0)
    with pytest.raises(ValidationError):
        DRun(run_no=3, round_no=2, shelf_arms={}, run_dir="d/run3/")
    with pytest.raises(ValidationError):
        DRun(run_no=3, round_no=1, shelf_arms={"S1": "R1-CTL"}, run_dir="d/run3/")
    with pytest.raises(ValidationError):
        TreatmentRecord(treatment_id="T1", setting_key="k", setpoints={}, d_values={}, first_round=1, source="CONTROL")
    with pytest.raises(ValidationError):
        TreatmentRecord(treatment_id="TRT002", setting_key="k", setpoints={"ph": 6.0}, d_values={"ec_ms_cm": 2.0},
                        first_round=2, source="D_CANDIDATE")
    dim = dict(factor_code="LIGHT_QUALITY", setpoint_key="far_red_ratio", unit="ratio", lab_lo=0.0, lab_hi=0.3,
               evidence_lo=0.05, evidence_hi=0.15, lo=0.02, hi=0.18, step=0.01, control_value=0.05, added_in_round=2)
    d = SearchDimension(**dim)
    assert d.width == pytest.approx(0.3) and d.origin == "C_POSITIVE"
    for bad in ({**dim, "hi": 0.4}, {**dim, "lab_hi": 0.0}, {**dim, "step": 0}, {**dim, "origin": "LITERATURE"}):
        with pytest.raises(ValidationError):
            SearchDimension(**bad)
    with pytest.raises(ValidationError):
        SearchSpace(dimensions=[d], fixed_setpoints={"far_red_ratio": 0.05})
    with pytest.raises(ValidationError):
        LedgerPrediction(prediction_id="PRD", round_no=2, treatment_id="TRT003", arm_id="R2-CAN", metric="x",
                         scale="LOG", mean=0.1, sd=-0.1, lo80=0.0, hi80=0.2, observe_by="2027-01-01",
                         model_version="m", target_review_id="APR", design_id="DSN", plan_hash="h")
    with pytest.raises(ValidationError):
        AcceptanceEntry(treatment_id="TRT002", setting_key="k", round_no=1, role="C_CONDITION", status="PASS",
                        preregistered=False)
    with pytest.raises(ValidationError):
        TrustRegionSpec(min=0.3, max=0.2, init=0.25)
    with pytest.raises(ValidationError):
        VariancePriorSpec(unit_var={"aroma": 0.0, "fresh_weight": 0.0025, "intensity": 0.005})
    with pytest.raises(ValidationError):
        StopRuleSpec(p_meet_adjust=0.3, p_meet_low=0.2)


def test_safety_rule_and_round_types_work_with_c_scoring():
    rule = SafetyRule.model_validate(TIPBURN)
    assert rule.blocks({"ec_ms_cm": 2.4, "ppfd_umol_m2_s": 350}) is True
    assert rule.blocks({"ec_ms_cm": 2.3, "ppfd_umol_m2_s": 400}) is False
    with pytest.raises(ValueError):
        rule.blocks({"ec_ms_cm": 2.5})                                 # 설정값이 빠지면 막지도 통과시키지도 않는다
    # RoundExpectation·RoundEffect는 C score_expectations에 그대로 들어간다(속성 이름이 같다)
    from herb_ai.domain.round_d import RoundEffect
    exp = RoundExpectation(expectation_id="EXP-A-R2-TRT003-k1", treatment_id="TRT003", arm_id="R2-CAN",
                           outcome="k1", direction="UP", magnitude_pct=10.0, evidence_ids=["BND-1"],
                           for_modifications=["M0"], status="REGISTERED")
    eff = RoundEffect(effect_id="EFF-D:R2:TRT003:k1", treatment_id="TRT003", outcome="k1", lnrr=0.1,
                      ci95=(0.02, 0.18), ci95_plant=(0.05, 0.15), df=4)
    (s,) = score_expectations([exp], [eff])
    assert s["result"] == "DIRECTION_HIT" and s["observed_pct"] == 10.5 and s["source"] == "AGENT2"


# ------------------------------------------------------------------ 3. t 분포(12.7 #1)

def test_t_quantile_exact_matches_table_and_c_approximation():
    table = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 10: 2.228, 30: 2.042}
    for df, q in table.items():
        assert t_quantile_exact(0.975, df) == pytest.approx(q, abs=1e-3)
        if df >= 5:
            assert abs(t_quantile_exact(0.975, df) - t_quantile(0.975, df)) < 0.03
    assert t_quantile_exact(0.8, 4) == pytest.approx(0.941, abs=1e-3)
    assert t_quantile_exact(0.025, 7) == pytest.approx(-t_quantile_exact(0.975, 7))
    assert t_quantile_exact(0.5, 3) == 0.0
    for df in (1, 2, 6):
        for p in (0.6, 0.9, 0.999):
            assert t_cdf(t_quantile_exact(p, df), df) == pytest.approx(p, abs=1e-10)
    assert t_cdf(1.0, 1) == pytest.approx(0.75, abs=1e-12)            # 코시 분포
    assert t_cdf(-2.0, 3) == pytest.approx(1 - t_cdf(2.0, 3), abs=1e-14)
    lo, hi = t_interval(1.0, 0.5, 4)
    assert (lo + hi) / 2 == pytest.approx(1.0) and hi - 1.0 == pytest.approx(0.5 * 2.776, abs=1e-3)
    for bad in ((0.0, 3), (1.0, 3), (0.9, 0)):
        with pytest.raises(ValueError):
            t_quantile_exact(*bad)


# ------------------------------------------------------------------ 4. 최소제곱(12.7 #2)

def _c_rows(seed):
    rng = np.random.default_rng(seed)
    rows = []
    for R in (0, 1):
        for S in (0, 1):
            T = S ^ R
            for _ in range(8):
                rows.append({"y": 0.3 * T + 0.1 * S - 0.05 * R + rng.normal(0, 0.05), "T": T, "S": S, "R": R})
    return rows


def test_fit_ols_matches_c_fit_treatment():
    for seed in (1, 2, 3):
        rows = _c_rows(seed)
        b, ci, n, df = fit_treatment(rows)
        fit = fit_ols(rows, ["1", "T", "S", "R"])
        assert fit.coef["T"] == pytest.approx(b, abs=1e-12) and fit.df_resid == df and fit.n == n
        est, se = contrast(fit, {"T": 1.0}, var_scale=fit.sigma2)
        t = t_quantile(0.975, df)
        assert (est - t * se, est + t * se) == pytest.approx(ci, abs=1e-12)
    assert fit_ols([], ["1"]) is None


def _youden_rows(rng, theta, runs, sd=0.0, start_run=1):
    """유든 3작기 배치를 runs/3번 되풀이한 단위 행(선반 S1·S2, 처리 CTL·INC·CAN)."""
    arms = ["CTL", "INC", "CAN"]
    rows = []
    for j in range(runs):
        run = start_run + j
        alpha = rng.normal(0, 0.1)
        for shelf, arm in (("S1", arms[j % 3]), ("S2", arms[(j + 1) % 3])):
            mu = alpha + (0.04 if shelf == "S2" else 0.0) + theta[arm]
            row = {f"R{run}": 1.0, "y": mu + (rng.normal(0, sd) if sd else 0.0)}
            if shelf == "S2":
                row["S2"] = 1.0
            if arm != "CTL":
                row[arm] = 1.0
            rows.append(row)
    cols = [f"R{start_run + j}" for j in range(runs)] + ["S2", "INC", "CAN"]
    return rows, cols


def test_fit_ols_recovers_youden_truth_and_rank():
    theta = {"CTL": 0.0, "INC": 0.12, "CAN": -0.07}
    rows, cols = _youden_rows(np.random.default_rng(5), theta, 3)
    fit = fit_ols(rows, cols)
    assert fit.df_resid == 0 and fit.sigma2 is None                       # 한 차수 유든은 잔차 자유도 0(설계 3.3절)
    assert fit.coef["INC"] == pytest.approx(0.12, abs=1e-10) and fit.coef["CAN"] == pytest.approx(-0.07, abs=1e-10)
    assert fit.coef["S2"] == pytest.approx(0.04, abs=1e-10)
    rows, cols = _youden_rows(np.random.default_rng(6), theta, 30, sd=0.02)
    w = [1 / 0.02 ** 2] * len(rows)
    fit = fit_ols(rows, cols, weights=w)
    for arm in ("INC", "CAN"):
        est, se = contrast(fit, {arm: 1.0})
        assert abs(est - theta[arm]) < 4 * se and se == pytest.approx(0.02 * math.sqrt(4 / 3 / 10), rel=0.05)
    # 순위가 모자라면 None: 처리가 늘 같은 선반에 있음, 모든 행에 없는 열
    bad = [{"y": 1.0, "R1": 1, "T": 1, "S2": 1}, {"y": 2.0, "R1": 1}, {"y": 1.5, "R2": 1, "T": 1, "S2": 1},
           {"y": 2.5, "R2": 1}]
    assert fit_ols(bad, ["R1", "R2", "S2", "T"]) is None
    assert fit_ols(rows, cols + ["ghost"]) is None
    with pytest.raises(ValueError):
        fit_ols(rows, cols, weights=[1.0] * (len(rows) - 1))
    with pytest.raises(ValueError):
        contrast(fit, {"ghost": 1.0})


def test_cell_multiplier_youden_and_crossover():
    rows, cols = _youden_rows(np.random.default_rng(0), {"CTL": 0, "INC": 0, "CAN": 0}, 3)
    for c in ({"CAN": 1, "INC": -1}, {"CAN": 1}, {"INC": 1}):
        assert cell_multiplier(rows, cols, c) == pytest.approx(4 / 3)
    cross = [{"T": 1, "S": 0, "R": 0}, {"T": 0, "S": 1, "R": 0}, {"T": 0, "S": 0, "R": 1}, {"T": 1, "S": 1, "R": 1}]
    assert cell_multiplier(cross, ["1", "T", "S", "R"], {"T": 1}) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        cell_multiplier(cross[:2], ["1", "T", "S", "R"], {"T": 1})


# ------------------------------------------------------------------ 5. 단위 요약·합동 분산(12.7 #4)

def _plant(run, rnd, shelf, tid, i, y, fw=None, total=None):
    return {"run_no": run, "round_no": rnd, "shelf_id": shelf, "treatment_id": tid, "plant_id": f"P{run}{shelf}{i}",
            "fw": fw, "rel": {"k1": math.exp(y)} if y is not None else {}, "abs_total": total}


def test_unit_summaries_format_and_lod_substitution():
    rows = [_plant(3, 2, "S1", "TRT001", 0, math.log(40), fw=50.0, total=2000.0),
            _plant(3, 2, "S1", "TRT001", 1, math.log(44), fw=55.0, total=2200.0),
            _plant(3, 2, "S1", "TRT001", 2, None, fw=60.0),                     # GC-MS 시료가 아닌 식물
            _plant(3, 2, "S1", "TRT001", 3, None, fw=None),                     # 생체중 없음
            _plant(3, 2, "S2", "TRT002", 0, math.log(30), fw=0.0, total=1000.0)]
    rows[1]["rel"]["k2"] = 0.01                                                 # 대체값(0.05%)보다 작음
    (u1, u2) = unit_summaries(rows, ["k1", "k2", FRESH_WEIGHT, INTENSITY], 0.05,
                              planned={(3, "S1"): 3, (3, "S2"): 6})
    assert (u1.shelf_id, u1.treatment_id, u1.round_no, u1.n_fw, u1.n_gcms, u1.n_gcms_planned) == (
        "S1", "TRT001", 2, 3, 2, 3)
    assert u1.y["k1"] == pytest.approx((math.log(40) + math.log(44)) / 2)
    assert u1.y["k2"] == pytest.approx(math.log(0.05)) and u1.within_var["k2"] == pytest.approx(0.0)
    assert u1.y[FRESH_WEIGHT] == pytest.approx(np.mean(np.log([50, 55, 60])))
    assert u1.within_var[FRESH_WEIGHT] == pytest.approx(np.var(np.log([50, 55, 60]), ddof=1))
    assert u1.y[INTENSITY] == pytest.approx((math.log(2000) + math.log(2200)) / 2)
    assert u1.n_obs == {"k1": 2, "k2": 2, FRESH_WEIGHT: 3, INTENSITY: 2} and u1.m(FRESH_WEIGHT) == 3
    assert u2.y[FRESH_WEIGHT] is None and u2.n_fw == 0 and u2.within_var["k1"] is None and u2.n_gcms_planned == 6
    bad = rows + [_plant(3, 2, "S2", "TRT003", 9, 1.0)]
    with pytest.raises(ValueError):
        unit_summaries(bad, ["k1"], 0.05, planned={})
    with pytest.raises(ValueError):
        unit_summaries(rows, ["k1"], 0.0, planned={})


# 배치: (작기, 차수, S1 처리, S2 처리). C 1요인 교차 2작기 → 2차수 유든 → {CTL, CAN, CAN2} → 확인 교차
C1 = [(1, 1, "TRT002", "TRT001"), (2, 1, "TRT001", "TRT002")]
YOUDEN = [(3, 2, "TRT001", "TRT002"), (4, 2, "TRT002", "TRT003"), (5, 2, "TRT003", "TRT001")]
CTL_ROUND = [(6, 3, "TRT001", "TRT004"), (7, 3, "TRT004", "TRT005"), (8, 3, "TRT005", "TRT001")]
CONFIRM = [(9, 4, "TRT004", "TRT001"), (10, 4, "TRT001", "TRT004")]
C2 = [(1, 1, "TRT002", "TRT001"), (2, 1, "TRT001", "TRT002"), (3, 1, "TRT003", "TRT001"), (4, 1, "TRT001", "TRT003")]
THETA = {"TRT001": 0.0, "TRT002": 0.1, "TRT003": 0.2, "TRT004": 0.15, "TRT005": -0.05}
ARM = {"TRT001": "R2-CTL", "TRT002": "R2-INC", "TRT003": "R2-CAN"}


def _simulate(layout, rng, omega2, psi2=0.0097, m=6, run_sd=0.05, shelf=0.03, fw=False):
    rows = []
    for run, rnd, s1, s2 in layout:
        a = rng.normal(0, run_sd)
        for sh, tid in (("S1", s1), ("S2", s2)):
            mu = math.log(40) + a + (shelf if sh == "S2" else 0.0) + THETA[tid] + rng.normal(0, math.sqrt(omega2))
            for i, e in enumerate(rng.normal(0, math.sqrt(psi2), m)):
                rows.append(_plant(run, rnd, sh, tid, i, mu + e, fw=math.exp(mu + e) if fw else None))
    return rows


def _units(layout, seed=0, omega2=0.005):
    rows = _simulate(layout, np.random.default_rng(seed), omega2)
    return unit_summaries(rows, ["k1"], 0.05, planned={})


def test_pooled_variance_degrees_of_freedom_accounting():
    prior = VariancePriorSpec()
    cases = [(C1, 0), (C1 + YOUDEN, 2), (C1 + YOUDEN + CTL_ROUND, 3), (C1 + YOUDEN + CTL_ROUND + CONFIRM, 5),
             (C2, 1)]
    for layout, nu_res in cases:
        ve = pooled_variance(_units(layout), prior)["k1"]
        assert ve.unit_var_resid_df == nu_res and ve.unit_var_df == prior.nu0 + nu_res
        assert ve.plant_df == len(layout) * 2 * 5                            # Σ(m_u − 1), m = 6
        assert ve.run_var_df == prior.nu0 + len(layout) - 1
    ve = pooled_variance(_units(C1), prior)["k1"]                            # C 뒤: 사전만(ν = 2, t = 4.30)
    assert ve.source == "PRIOR" and ve.unit_var == pytest.approx(0.005) and ve.unit_var_resid is None
    assert t_quantile_exact(0.975, ve.unit_var_df) == pytest.approx(4.303, abs=1e-3)


def test_pooled_variance_prior_combination_formula():
    prior = VariancePriorSpec()
    units = _units(C1 + YOUDEN + CTL_ROUND, seed=3, omega2=0.02)
    ve = pooled_variance(units, prior)["k1"]
    psi2 = sum(5 * u.within_var["k1"] for u in units) / sum(5 for _ in units)
    assert ve.plant_var == pytest.approx(psi2)
    # 독립 계산: 단위 평균의 최소제곱 잔차와 지렛값으로 적률법
    tids = sorted({u.treatment_id for u in units})[1:]
    runs = sorted({u.run_no for u in units})
    rows = [{"y": u.y["k1"], f"R{u.run_no}": 1, **({"S2": 1} if u.shelf_id == "S2" else {}),
             **({u.treatment_id: 1} if u.treatment_id in tids else {})} for u in units]
    cols = [f"R{r}" for r in runs] + ["S2"] + tids
    fit = fit_ols(rows, cols)
    X = np.array([[r.get(c, 0) for c in cols] for r in rows], dtype=float)
    h = np.einsum("ij,jk,ik->i", X, fit.xtwx_inv, X)
    w_res = max(0.0, (fit.rss - psi2 * float(np.sum((1 - h) / 6))) / fit.df_resid)
    assert fit.df_resid == 3 and w_res > 0
    assert ve.unit_var_resid == pytest.approx(w_res)
    assert ve.unit_var == pytest.approx((2 * 0.005 + 3 * w_res) / 5)
    assert ve.source == "POOLED" and ve.is_example
    # 작기 간 분산: 작기 차이가 크면 추정값이 작기 효과의 표본 분산에 가깝다
    big = unit_summaries(_simulate(C1 + YOUDEN, np.random.default_rng(4), 0.001, run_sd=1.0), ["k1"], 0.05,
                         planned={})
    rv = pooled_variance(big, prior)["k1"]
    assert rv.run_var_resid > 0.2 and rv.run_var == pytest.approx((2 * 0.0025 + 4 * rv.run_var_resid) / 6)


def _coverage(seed, reps, *, prior_draw, omega2=0.005):
    """2차수 유든의 CAN − CTL 대비 95% 구간 포함률(단위 기준, 식물 기준)."""
    rng = np.random.default_rng(seed)
    prior = VariancePriorSpec()
    q, hit_unit, hit_plant = {}, 0, 0
    cols_plant = ["R3", "R4", "R5", "S2", "TRT002", "TRT003"]
    for _ in range(reps):
        w2 = prior.nu0 * prior.unit_var["aroma"] / rng.chisquare(prior.nu0) if prior_draw else omega2
        rows = _simulate(C1 + YOUDEN, rng, w2)
        units = unit_summaries(rows, ["k1"], 0.05, planned={})
        var = pooled_variance(units, prior)
        fit = round_fit([u for u in units if u.round_no == 2], var, ARM, control_arm="R2-CTL")
        est, v = fit.outcomes["k1"].vs_control["R2-CAN"]
        df = var["k1"].unit_var_df
        q.setdefault(df, t_quantile_exact(0.975, df))
        hit_unit += abs(est - 0.2) <= q[df] * math.sqrt(v)
        prow = [{"y": math.log(r["rel"]["k1"]), f"R{r['run_no']}": 1, **({"S2": 1} if r["shelf_id"] == "S2" else {}),
                 **({r["treatment_id"]: 1} if r["treatment_id"] != "TRT001" else {})}
                for r in rows if r["round_no"] == 2]
        pf = fit_ols(prow, cols_plant)                                   # 식물을 반복으로 센 C 방식(가반복)
        pe, pse = contrast(pf, {"TRT003": 1.0}, var_scale=pf.sigma2)
        q.setdefault(pf.df_resid, t_quantile_exact(0.975, pf.df_resid))
        hit_plant += abs(pe - 0.2) <= q[pf.df_resid] * pse
    return hit_unit / reps, hit_plant / reps


def test_unit_interval_coverage_and_plant_level_pseudo_replication():
    # ω²를 분산 사전(척도 역카이제곱, ν₀ = 2, ω₀² = 0.005)에서 뽑으면 t(ν) 단위 구간은 95%에 맞는다.
    unit, plant = _coverage(20261214, 2000, prior_draw=True)
    assert 0.93 <= unit <= 0.97
    assert plant < unit - 0.1                                             # 식물 기준 구간은 가반복이라 좁다
    # ω²를 사전값에 고정하면 사전 자유도가 정보로 더해져 단위 구간은 보수적이다(덜 포함하지는 않는다)
    unit_fixed, plant_fixed = _coverage(7, 300, prior_draw=False)
    assert unit_fixed >= 0.95 and plant_fixed < 0.85


def test_round_fit_least_squares_means_and_contrasts():
    prior = VariancePriorSpec()
    rows = _simulate(C1 + YOUDEN, np.random.default_rng(9), 0.0, psi2=1e-16, run_sd=0.2, fw=True)
    units = unit_summaries(rows, ["k1", FRESH_WEIGHT], 0.05, planned={})
    var = pooled_variance(units, prior)
    r2 = [u for u in units if u.round_no == 2]
    fit = round_fit(r2, var, ARM, control_arm="R2-CTL")
    k = fit.outcomes["k1"]
    assert k.vs_control["R2-CAN"][0] == pytest.approx(0.2, abs=1e-6)
    assert k.vs_control["R2-INC"][0] == pytest.approx(0.1, abs=1e-6)
    assert fit.contrast("k1", "R2-CAN", "R2-INC")[0] == pytest.approx(0.1, abs=1e-6)
    assert fit.contrast("k1", "R2-CTL", "R2-CAN")[0] == pytest.approx(-0.2, abs=1e-6)
    v = var["k1"].unit_variance(6)
    assert k.vs_control["R2-CAN"][1] == pytest.approx(4 / 3 * v)          # 유든 대비 분산 4v/3
    assert fit.contrast("k1", "R2-CAN", "R2-INC")[1] == pytest.approx(4 / 3 * v)
    # 최소제곱 평균의 차 = 대비, 절대 수준 분산은 작기 간 분산/J를 더한다
    assert k.ls_mean["R2-CAN"] - k.ls_mean["R2-CTL"] == pytest.approx(0.2, abs=1e-6)
    m, va, df = k.ls_abs("R2-CAN")
    assert va == pytest.approx(k.ls_var["R2-CAN"] + var["k1"].run_var / 3) and df == min(k.df, k.run_df)
    assert fit.n_runs == 3 and set(fit.outcomes) == {"k1", FRESH_WEIGHT} and not fit.failed
    with pytest.raises(ValueError):
        round_fit(r2, var, {"TRT001": "R2-CTL"}, control_arm="R2-CTL")      # 역할이 없는 처리
    with pytest.raises(ValueError):
        round_fit([u for u in r2 if u.treatment_id != "TRT001"], var, ARM, control_arm="R2-CTL")


def test_draw_mvt_is_seeded_and_handles_singular_cov():
    mean, cov = [0.1, -0.2], [[0.04, 0.01], [0.01, 0.09]]
    a = draw_mvt(mean, cov, 4, 2000, np.random.default_rng(1))
    b = draw_mvt(mean, cov, 4, 2000, np.random.default_rng(1))
    assert a.shape == (2000, 2) and np.array_equal(a, b)
    big = draw_mvt(mean, cov, None, 200000, np.random.default_rng(2))
    assert np.allclose(big.mean(axis=0), mean, atol=0.003) and np.allclose(np.cov(big.T), cov, atol=0.002)
    t = draw_mvt([0.0], [[1.0]], 10, 200000, np.random.default_rng(3))
    assert np.var(t) == pytest.approx(10 / 8, rel=0.03)                    # t(10) 분산 = ν/(ν − 2)
    assert np.all(np.isfinite(cholesky_jitter(np.zeros((2, 2)))))       # 특이 행렬은 jitter로
    with pytest.raises(np.linalg.LinAlgError):
        cholesky_jitter([[1.0, 0.0], [0.0, -1.0]])
    with pytest.raises(np.linalg.LinAlgError):
        cholesky_jitter([[1.0, float("nan")], [0.0, 1.0]])


# ------------------------------------------------------------------ 6. 합격 판정(12.7 #9)

CRIT = AcceptanceCriteria(aroma_distance_max=0.5, intensity_min_ratio=0.8, yield_min_g_per_plant=40.0)


def _iv(lo, hi):
    return Interval(mean=(lo + hi) / 2, lo=lo, hi=hi)


def test_acceptance_status_boundaries():
    good = dict(distance=_iv(0.2, 0.5), fresh_weight=_iv(40.0, 60.0), intensity_ratio=_iv(0.8, 1.2))
    assert acceptance_status(**good, criteria=CRIT, hold=None)[0] == "MEETS"            # 경계값은 충족
    cases = {
        "FAILS": [dict(good, distance=_iv(0.5001, 0.9)), dict(good, fresh_weight=_iv(30.0, 39.99)),
                  dict(good, intensity_ratio=_iv(0.5, 0.7999))],
        "BORDERLINE": [dict(good, distance=_iv(0.5, 0.9)), dict(good, fresh_weight=_iv(39.0, 50.0)),
                       dict(good, intensity_ratio=_iv(0.79, 1.1)), dict(good, fresh_weight=_iv(30.0, 40.0))],
    }
    for expected, rows in cases.items():
        for kw in rows:
            status, trace = acceptance_status(**kw, criteria=CRIT, hold=None)
            assert status == expected, (kw, trace)
    # FAILS는 다른 지표가 걸쳐 있어도 FAILS다(구간 전체가 불리한 지표가 하나라도 있으면)
    assert acceptance_status(distance=_iv(0.6, 0.9), fresh_weight=_iv(39.0, 50.0), intensity_ratio=_iv(0.7, 1.0),
                             criteria=CRIT, hold=None)[0] == "FAILS"
    status, trace = acceptance_status(**good, criteria=CRIT, hold="HOLD_UNITS: 유효 단위 1개(< 2)")
    assert status == "HELD" and "HOLD_UNITS" in trace[0]
    assert acceptance_status(**dict(good, distance=None), criteria=CRIT, hold=None)[0] == "HELD"
    assert acceptance_status(**dict(good, distance=Interval(mean=None, lo=None, hi=None)), criteria=CRIT,
                             hold=None)[0] == "HELD"
    # 대조군 강도비는 정의상 1: 강도 하한 0.8은 늘 충족
    ctl = control_intensity()
    assert (ctl.lo, ctl.hi, ctl.mean) == (1.0, 1.0, 1.0)
    assert acceptance_status(distance=_iv(0.1, 0.3), fresh_weight=_iv(45.0, 55.0), intensity_ratio=ctl,
                             criteria=CRIT, hold=None)[0] == "MEETS"


def test_hold_reason_cases():
    assert hold_reason(2, ["S1", "S2"], 12, 12, 0.75, 6) is None
    assert hold_reason(2, 2, 9, 12, 0.75, 6) is None                       # 9/12 = 75%는 보류 아님
    r = hold_reason(1, ["S1"], 5, 12, 0.75, 6, lock_valid=False)
    for code in ("HOLD_UNITS", "HOLD_ONE_SHELF", "HOLD_GCMS_SHARE", "HOLD_GCMS_MIN", "HOLD_LOCK"):
        assert code in r
    assert hold_reason(2, ["S1", "S1"], 12, 12, 0.75, 6).startswith("HOLD_ONE_SHELF")
    assert hold_reason(2, 2, 8, 12, 0.75, 6).startswith("HOLD_GCMS_SHARE")
    assert hold_reason(2, 2, 5, 6, 0.75, 6).startswith("HOLD_GCMS_MIN")


def test_d_floor_on_example_purpose_form():
    """예시 목적 양식에서 d_floor ≈ ln10 × √(3/4) ≈ 1.99 > 상한 0.5(설계 8.5절, G0-5)."""
    form = PurposeForm.model_validate(FORM_TEMPLATE)
    cat = load_catalog(load_crop_profile(form.crop_profile_id).criteria_catalog_id)
    f = cat.rules.feasibility
    sub = f.below_lod_relative_pct * f.lod_replacement_factor                 # C와 같은 대체값 경로
    assert sub == pytest.approx(0.05)
    targets = {c.compound_id: c.target_pct for c in form.target_aroma.compounds}
    # 가상 시설 정답에서 검출 한계보다 낮은 목표 성분이 LOD_BOUND(검출 비율 0)
    truth = json.loads((TRUTH_DIR / f"{CROP}.json").read_text(encoding="utf-8"))
    share = {cat.compound_by_name(n).id: (0.0 if v < truth["lod_ug_per_g"] else 1.0)
             for n, v in truth["compounds_ug_per_g_fw"].items() if cat.compound_by_name(n)}
    bound = lod_bound({k: share[k] for k in targets}, _d_input().lod_bound_share)
    assert len(bound) == 1 and targets[next(iter(bound))] == 0.5
    floor = d_floor(targets, bound, sub)
    assert floor == pytest.approx(math.log(10) * math.sqrt(3 / 4), abs=1e-9)
    assert floor == pytest.approx(1.99, abs=0.01) and floor > form.acceptance.aroma_distance_max
    assert d_floor(targets, set(), sub) == 0.0
    assert d_floor({"a": 50.0}, set(), sub) is None                           # 성분 1개면 거리를 정의하지 않는다
    with pytest.raises(ValueError):
        d_floor(targets, bound, 0.0)


def test_lod_bound_and_distance_dominance():
    assert lod_bound({"a": 0.0, "b": 0.49, "c": 0.5, "d": 1.0}, 0.5) == {"a", "b"}
    target = {"a": 45.0, "b": 15.0, "c": 8.0, "d": 0.5}
    comp = dict(target, d=0.05)                                               # 미량 성분만 어긋남
    assert distance_dominance(comp, target, {"d"}) == pytest.approx(0.75)    # (3/4)² / ((1/4)²·3 + (3/4)²)
    assert distance_dominance(target, target, {"d"}) == 0.0
    assert distance_dominance({"a": 1.0}, target, {"d"}) is None
    both = dict(comp, a=60.0)
    assert 0 < distance_dominance(both, target, {"d"}) < 0.75
    assert aitchison(comp, target) == pytest.approx(math.log(10) * math.sqrt(3 / 4))
