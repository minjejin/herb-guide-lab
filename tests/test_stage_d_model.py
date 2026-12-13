"""D 단계 조각 시험: 대리 모델(surrogate)과 후보 채점·선택(acquire).

설계 docs/decisions/stage_d_design.md 12.7절 5번(베이지안 선형), 6번(desirability_array), 7번(결합 p_meet·cEI),
8번의 채점 부분(후보가 늘 허용 범위 ∩ 신뢰 영역 ∩ 간격 격자 안, 보수 모드). 모의·결정론(난수는 고정 시드).
합성 자료의 정답·계수·잡음은 모두 시험용 가정값이다.
"""
import ast
import math
from pathlib import Path

import numpy as np
import pytest

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import Setpoints
from herb_ai.domain.round1 import SelectedCondition
from herb_ai.domain.round_d import (
    FRESH_WEIGHT, INTENSITY, StageDInput, SurrogatePriorSpec, TrustRegionSpec, UnitSummary, VariancePriorSpec,
)
from herb_ai.stage_c.analysis import _aitchison, desirability
from herb_ai.stage_d import acquire as aq
from herb_ai.stage_d import space as sp
from herb_ai.stage_d import surrogate as sg
from herb_ai.stage_d.stats import contrast, fit_ols, pooled_variance, round_fit
from tests.fixtures.stage_a import papers as F
from tests.test_stage_b import INPUT

ROOT = Path(__file__).resolve().parents[1]
BASE = Setpoints.model_validate(INPUT["setpoints"]).model_dump()          # 원적색 0, EC 1.6, PPFD 250, …
STEPS = {"ppfd_umol_m2_s": 10, "far_red_ratio": 0.01, "ec_ms_cm": 0.1, "ph": 0.1, "photoperiod_h": 0.5}   # 예시
TIPBURN = {"rule_id": "SE-TIPBURN", "conditions": [{"key": "ec_ms_cm", "op": ">=", "value": 2.4},
                                                   {"key": "ppfd_umol_m2_s", "op": ">=", "value": 350}]}   # 예시
# 도달 가능한 시험 목적 양식(가정값): 미량 성분의 목표를 대체값 근처로 두고 합격 기준을 조인다
FORM = PurposeForm.model_validate({
    **F.FORM,
    "target_aroma": {"target_type": "COMPONENT_SPEC", "basis": "RELATIVE", "compounds": [
        {"compound_id": "linalool", "target_pct": 55.0}, {"compound_id": "eugenol", "target_pct": 14.0},
        {"compound_id": "eucalyptol", "target_pct": 7.0}, {"compound_id": "estragole", "target_pct": 0.06}]},
    "acceptance": {"aroma_distance_max": 0.3, "intensity_min_ratio": 0.8, "yield_min_g_per_plant": 58.0}})
COMP0 = {"linalool": 50.0, "eugenol": 15.0, "eucalyptol": 8.0, "estragole": 0.6}   # 대조군 조성(가정값)
LOD = ["estragole"]
LOD_SUB = 0.05                                                                    # 대체값(예시)
OUTS = ["eucalyptol", "eugenol", "linalool", FRESH_WEIGHT, INTENSITY]
PROTO = "sha256:protocol"


def _d_input(**kw):
    return StageDInput.model_validate({"factor_steps": STEPS, "safety_rules": [TIPBURN], **kw})


DI = _d_input()


def _cond(cid, factor, key, unit, treat, levels):
    return SelectedCondition(condition_id=cid, factor_code=factor, setpoint_key=key, unit=unit,
                             control_value=BASE[key], treatment_value=treat, source_levels=levels, bundle_ids=["B1"],
                             group_count=2, rank_score=0.1, trace=[])


C_FR = _cond("C1", "LIGHT_QUALITY", "far_red_ratio", "ratio", 0.12, [0.1, 0.14])
C_EC = _cond("C2", "EC_NUTRIENT_CONC", "ec_ms_cm", "mS_per_cm", 2.0, [1.9, 2.1])
C_PP = _cond("C3", "LIGHT_INTENSITY", "ppfd_umol_m2_s", "umol_m2_s", 300.0, [280.0, 320.0])


def _truth(o, x):
    """시험용 정답(log 척도, 가정값): 원적색에 내부 최적이 있는 생체중, 원적색으로 오르는 주 성분."""
    z1 = (x["far_red_ratio"] - BASE["far_red_ratio"]) / 0.3
    z2 = (x["ec_ms_cm"] - BASE["ec_ms_cm"]) / 1.5
    if o == FRESH_WEIGHT:
        return math.log(55) + 0.8 * z1 - 1.0 * z1 ** 2 + 0.3 * z2
    if o == INTENSITY:
        return math.log(2000) + 0.2 * z1
    if o == "linalool":
        return math.log(COMP0[o]) + 0.3 * z1
    return math.log(COMP0[o]) - 0.1 * z2


def _world(conds=(C_FR, C_EC), extra=(), seed=1, noise=0.05, outlier=None):
    """C 2조건 교차 + D 2차수 유든 합성 자료 → 탐색 공간·등록부·단위·분산·칸·기준값·스냅숏."""
    space = sp.build_search_space(list(conds), FORM, STEPS, 0.1, BASE)
    keys = [d.setpoint_key for d in space.dimensions]
    kw = dict(steps=STEPS, duration_days=36, protocol_hash=PROTO, d_keys=keys)
    reg = []
    _, reg = sp.register(reg, BASE, round_no=1, source="CONTROL", **kw)
    _, reg = sp.register(reg, {**BASE, "far_red_ratio": 0.12}, round_no=1, source="C_CONDITION", c_condition_id="C1",
                         **kw)
    _, reg = sp.register(reg, {**BASE, "ec_ms_cm": 2.0}, round_no=1, source="C_CONDITION", c_condition_id="C2", **kw)
    _, reg = sp.register(reg, {**BASE, "far_red_ratio": 0.12, "ec_ms_cm": 2.0}, round_no=2, source="D_CANDIDATE",
                         **kw)
    for pt in extra:
        _, reg = sp.register(reg, {**BASE, **pt}, round_no=2, source="D_CANDIDATE", **kw)
    layout = [(1, 1, "TRT002", "TRT001"), (2, 1, "TRT001", "TRT002"), (3, 1, "TRT003", "TRT001"),
              (4, 1, "TRT001", "TRT003"), (5, 2, "TRT001", "TRT002"), (6, 2, "TRT002", "TRT004"),
              (7, 2, "TRT004", "TRT001")]
    run = 8
    for i in range(len(extra)):
        tid = f"TRT{5 + i:03d}"
        layout += [(run, 3, "TRT001", tid), (run + 1, 3, tid, "TRT001")]
        run += 2
    rng = np.random.default_rng(seed)
    recs = {r.treatment_id: r for r in reg}
    units = []
    for run_no, rnd, s1, s2 in layout:
        a = rng.normal(0, 0.05)
        for sh, tid in (("S1", s1), ("S2", s2)):
            y = {o: _truth(o, recs[tid].setpoints) + a + (0.02 if sh == "S2" else 0.0) + rng.normal(0, noise)
                 for o in OUTS}
            if outlier and tid == outlier[0]:
                y[outlier[1]] += outlier[2]
            units.append(UnitSummary(run_no=run_no, round_no=rnd, shelf_id=sh, treatment_id=tid, n_fw=12, n_gcms=6,
                                     n_gcms_planned=6, y=y, within_var={o: 0.01 for o in OUTS},
                                     n_obs={o: (12 if o == FRESH_WEIGHT else 6) for o in OUTS}))
    var = pooled_variance(units, VariancePriorSpec())
    cells, dropped = sg.build_cells(units, reg, space)
    targets = [c.compound_id for c in FORM.target_aroma.compounds]
    base = sg.pooled_control_baseline(units, var, targets, LOD, LOD_SUB)
    snap = sg.fit_surrogate(cells, space, var, SurrogatePriorSpec(), LOD, base, ["APR-LOCK-1", "APR-LOCK-2"], 2,
                            seed=DI.seed, dropped=dropped)
    return {"space": space, "reg": reg, "units": units, "var": var, "cells": cells, "dropped": dropped,
            "base": base, "snap": snap, "measured": [r.setpoints for r in reg]}


@pytest.fixture(scope="module")
def world():
    return _world()


# ------------------------------------------------------------------ 기저·칸

def test_basis_names_and_phi_shapes():
    assert sg.basis_names(["a"]) == ["L:a", "Q:a"]
    assert sg.basis_names(["a", "b"]) == ["L:a", "L:b", "Q:a", "Q:b", "I:a*b"]
    assert len(sg.basis_names(["a", "b", "c"])) == 9
    Z = np.array([[0.5, -0.2, 0.1], [0.0, 0.0, 0.0]])
    P = sg.phi(Z, 3)
    assert P.shape == (2, 9)
    assert P[0] == pytest.approx([0.5, -0.2, 0.1, 0.25, 0.04, 0.01, -0.1, 0.05, -0.02])
    assert np.all(P[1] == 0)                                       # 대조군에서 φ = 0(상수항 없음)
    assert sg.phi(np.array([0.3]), 1) == pytest.approx(np.array([[0.3, 0.09]]))
    with pytest.raises(ValueError):
        sg.phi(Z, 2)
    with pytest.raises(ValueError):
        sg.basis_names(["a", "a"])


def test_build_cells_drops_off_space_held_and_single_cell_runs(world):
    space1 = sp.build_search_space([C_FR], FORM, STEPS, 0.1, BASE)     # 원적색만 탐색 → EC 처리는 공간 밖
    cells, dropped = sg.build_cells(world["units"], world["reg"], space1, exclude={(5, "S1"): "HELD: 시료 부족"})
    codes = {(d["cell_id"], d["code"]) for d in dropped}
    assert ("3:S1", "OFF_SPACE_FACTOR") in codes and ("4:S2", "OFF_SPACE_FACTOR") in codes   # TRT003(EC 2.0)
    assert ("6:S2", "OFF_SPACE_FACTOR") in codes and ("7:S1", "OFF_SPACE_FACTOR") in codes   # TRT004(EC 2.0)
    assert ("5:S1", "HELD") in codes
    assert {("3:S2", "RUN_LT2"), ("4:S1", "RUN_LT2"), ("5:S2", "RUN_LT2"), ("6:S1", "RUN_LT2"),
            ("7:S2", "RUN_LT2")} <= codes                                       # 남은 칸이 1개인 작기
    assert all(d["reason"] for d in dropped)
    assert {c["cell_id"] for c in cells} == {"1:S1", "1:S2", "2:S1", "2:S2"}
    c = cells[0]
    assert set(c) >= {"cell_id", "run_no", "round_no", "shelf_id", "treatment_id", "point", "z", "y", "m"}
    assert c["m"][FRESH_WEIGHT] == 12 and c["m"]["linalool"] == 6
    full, _ = sg.build_cells(world["units"], world["reg"], world["space"])
    assert len(full) == 14
    with pytest.raises(ValueError, match="등록부"):
        sg.build_cells(world["units"], world["reg"][:2], world["space"])


# ------------------------------------------------------------------ 12.7 #5 베이지안 선형

def _grid_cells(seed=3, v=0.004):
    """2요인 3×3 수준을 작기마다 2칸씩 짝지은 자료(평평한 사전에서 기저 5개를 식별할 수 있다)."""
    rng = np.random.default_rng(seed)
    levels = [(a, b) for a in (0.0, 0.2, 0.4) for b in (0.0, 0.25, 0.5)]
    beta = np.array([0.5, -0.3, -1.2, 0.4, 0.8])
    rows = []
    for run in range(14):
        i, j = rng.choice(len(levels), 2, replace=False)
        alpha = rng.normal(0, 0.1)
        for shelf, (za, zb) in ((0, levels[i]), (1, levels[j])):
            ph = sg.phi(np.array([[za, zb]]), 2)[0]
            rows.append({"run": run, "shelf": shelf, "z": [za, zb],
                         "y": alpha + 0.03 * shelf + ph @ beta + rng.normal(0, math.sqrt(v)), "v": v * (1 + shelf)})
    return rows, beta


def test_flat_prior_equals_projected_weighted_least_squares():
    rows, _ = _grid_cells()
    y = np.array([r["y"] for r in rows])
    Phi = sg.phi(np.array([r["z"] for r in rows]), 2)
    run_idx = np.array([r["run"] for r in rows])
    shelf = np.array([r["shelf"] for r in rows])
    v = np.array([r["v"] for r in rows])
    basis = sg.basis_names(["a", "b"])
    post = sg.fit_outcome(y, Phi, run_idx, shelf, v, [0.0] * 5, [1e6] * 5, outcome="o", basis=basis)
    ols_rows = []
    for r, ph in zip(rows, Phi):
        row = {"y": r["y"], f"R{r['run']}": 1.0, **{b: float(x) for b, x in zip(basis, ph)}}
        if r["shelf"] == 1:
            row["S2"] = 1.0
        ols_rows.append(row)
    cols = [f"R{i}" for i in range(14)] + ["S2"] + basis
    fit = fit_ols(ols_rows, cols, weights=1.0 / v)
    assert fit is not None
    assert post.post_mean == pytest.approx([fit.coef[b] for b in basis], rel=1e-6, abs=1e-8)
    k = len(cols) - 5
    assert np.array(post.post_cov) == pytest.approx(fit.xtwx_inv[k:, k:], rel=1e-5, abs=1e-12)
    # 사전이 있으면 계수가 0 쪽으로 줄고 공분산이 작아진다
    tight = sg.fit_outcome(y, Phi, run_idx, shelf, v, [0.0] * 5, [1.0, 1.0, 0.5, 0.5, 0.5])
    assert np.trace(np.array(tight.post_cov)) < np.trace(np.array(post.post_cov))
    with pytest.raises(ValueError):
        sg.fit_outcome(y, Phi, run_idx, shelf, v, [0.0] * 4, [1.0] * 5)


def test_tested_point_sd_smaller_than_extrapolated_and_curvature_formula():
    # 요인 1개, 수준 0과 z₁ = 0.4만 아주 정밀하게 시험하면 곡률에서 오는 예측 sd = |z(z − z₁)|·0.5(설계 5.3절)
    z1 = 0.4
    y, zs, run_idx, shelf = [], [], [], []
    for run in range(4):
        for sh, z in ((0, 0.0 if run % 2 == 0 else z1), (1, z1 if run % 2 == 0 else 0.0)):
            y.append(0.1 * run + 0.25 * z)
            zs.append([z])
            run_idx.append(run)
            shelf.append(sh)
    Phi = sg.phi(np.array(zs), 1)
    # 1차 계수 사전은 평평하게(sd 1e4) 두어 곡률 사전 sd 0.5만 남긴다
    post = sg.fit_outcome(np.array(y), Phi, np.array(run_idx), np.array(shelf), np.full(8, 1e-8),
                          [0.0, 0.0], [1e4, 0.5])
    cov = np.array(post.post_cov)

    def sd(z):
        p = sg.phi(np.array([[z]]), 1)[0]
        return math.sqrt(p @ cov @ p)

    assert sd(z1) < 1e-3 and sd(0.2) < sd(0.8) and sd(z1) < sd(-0.3)
    for z in (0.8, -0.3, 0.2, 1.0):
        assert sd(z) == pytest.approx(abs(z * (z - z1)) * 0.5, rel=1e-3, abs=1e-4)
    assert post.post_mean[0] * z1 + post.post_mean[1] * z1 ** 2 == pytest.approx(0.25 * z1, abs=1e-6)
    # 기본 사전(1차 sd 1.0)이면 1차 사전이 곡률을 조금 묶어 약간 작다
    prior = sg.fit_outcome(np.array(y), Phi, np.array(run_idx), np.array(shelf), np.full(8, 1e-8),
                           [0.0, 0.0], [1.0, 0.5])
    p8 = sg.phi(np.array([[0.8]]), 1)[0]
    assert 0.9 * 0.16 < math.sqrt(p8 @ np.array(prior.post_cov) @ p8) < 0.16


def test_tested_settings_have_smaller_posterior_sd_in_snapshot(world):
    snap, space = world["snap"], world["space"]
    pts = [{"far_red_ratio": 0.12, "ec_ms_cm": 2.0}, {"far_red_ratio": 0.17, "ec_ms_cm": 1.45}]
    scores = aq.score_points(snap, pts, {}, space, FORM, DI)
    assert scores[0].max_sd < scores[1].max_sd                       # 측정 설정 < 시험하지 않은 모서리


def test_same_seed_same_samples_and_model_version(world):
    snap = world["snap"]
    assert snap.seed == int(snap.model_version.split(":")[1][:16], 16)
    Z = np.array([[0.1, 0.2], [0.3, -0.1]])
    a = sg.sample_outcomes(snap, Z, sg.sample_seed_rng(snap), 8, 4)
    b = sg.sample_outcomes(snap, Z, sg.sample_seed_rng(snap), 8, 4)
    assert set(a) == set(OUTS) and a[FRESH_WEIGHT].shape == (32, 2)
    assert all(np.array_equal(a[o], b[o]) for o in a)
    again = _world()["snap"]
    assert again.model_version == snap.model_version and again.seed == snap.seed
    assert again.model_dump() == snap.model_dump()
    other = sg.fit_surrogate(world["cells"], world["space"], world["var"], SurrogatePriorSpec(), LOD, world["base"],
                             ["APR-LOCK-9"], 2, seed=DI.seed)
    assert other.model_version != snap.model_version and other.seed != snap.seed
    s1 = aq.score_points(snap, [{"far_red_ratio": 0.05, "ec_ms_cm": 1.8}], {}, world["space"], FORM, DI)
    s2 = aq.score_points(again, [{"far_red_ratio": 0.05, "ec_ms_cm": 1.8}], {}, world["space"], FORM, DI)
    assert s1 == s2


def test_cholesky_failure_gives_model_failed(world, monkeypatch):
    rows, _ = _grid_cells()
    y = np.array([r["y"] for r in rows])
    Phi = sg.phi(np.array([r["z"] for r in rows]), 2)
    args = (y, Phi, np.array([r["run"] for r in rows]), np.array([r["shelf"] for r in rows]))
    assert sg.fit_outcome(*args, np.full(len(y), 0.004), [0.0] * 5, [1e-200] * 5) is None   # 정밀도 무한대
    assert sg.fit_outcome(*args, np.full(len(y), np.nan), [0.0] * 5, [1.0] * 5) is None

    def boom(cov):
        raise np.linalg.LinAlgError("jitter 1e-4까지 실패")

    monkeypatch.setattr(sg, "cholesky_jitter", boom)
    assert sg.fit_outcome(*args, np.full(len(y), 0.004), [0.0] * 5, [1.0] * 5) is None
    snap = sg.fit_surrogate(world["cells"], world["space"], world["var"], SurrogatePriorSpec(), LOD, world["base"],
                            ["APR-LOCK-1"], 2, seed=DI.seed)
    assert snap.status == "MODEL_FAILED" and snap.diagnostics["failed"] and snap.outcomes == {}
    with pytest.raises(ValueError):
        sg.draw_coefficients(snap, np.random.default_rng(0), 2, 2)
    res = aq.propose_candidates(snap, world["space"], FORM, DI, tested={"far_red_ratio": [0.0, 0.12]}, radius=0.25,
                                incumbent_point={}, incumbent_status="CONTROL", measured=world["measured"],
                                tank_per_shelf=True)
    assert res["status"] == "MODEL_FAILED" and res["reason_code"] == "MODEL_FAILED" and res["chosen"] == []


def test_model_failed_without_data_or_baseline(world):
    no_fw = world["base"].model_copy(update={"fresh_weight_g": None})
    snap = sg.fit_surrogate(world["cells"], world["space"], world["var"], SurrogatePriorSpec(), LOD, no_fw, [], 2)
    assert snap.status == "MODEL_FAILED"
    var = {k: v for k, v in world["var"].items() if k != INTENSITY}
    snap = sg.fit_surrogate(world["cells"], world["space"], var, SurrogatePriorSpec(), LOD, world["base"], [], 2)
    assert snap.status == "MODEL_FAILED" and INTENSITY in snap.diagnostics["failed"]


def test_loso_status_insufficient_and_warning(world):
    snap = world["snap"]
    assert snap.status == "INSUFFICIENT"                             # 비대조군 설정 3개 < 4(예시)
    assert snap.diagnostics["loso_settings"] == 3 and snap.diagnostics["loso_max_abs_z"] < 2.5
    rows = snap.diagnostics["loso"]
    assert {r["treatment_id"] for r in rows} == {"TRT002", "TRT003", "TRT004"}
    assert all(r["z"] is not None and r["predicted_var"] > 0 for r in rows)
    # 한 설정의 관측을 크게 비틀면 그 설정이 LOSO에서 튀어 MODEL_WARNING(보수 모드)
    bad = _world(outlier=("TRT004", FRESH_WEIGHT, 1.5))["snap"]
    assert bad.status == "MODEL_WARNING" and bad.diagnostics["loso_max_abs_z"] > 2.5
    # 설정 4개 이상이고 튀는 것이 없으면 OK
    ok = _world(extra=[{"far_red_ratio": 0.06}, {"ec_ms_cm": 1.8}])["snap"]
    assert ok.diagnostics["loso_settings"] == 5 and ok.status == "OK"


def test_condition_on_shrinks_uncertainty_at_point_only(world):
    snap = world["snap"]
    pt = {"far_red_ratio": 0.16, "ec_ms_cm": 1.5}
    snap2 = sg.condition_on(snap, pt, 2)
    assert snap2.model_version != snap.model_version and snap2.cells_used[-1]["pseudo"]
    z = sg.point_z(snap, pt)
    p = sg.phi(z.reshape(1, -1), 2)[0]
    for o in OUTS:
        a, b = snap.outcomes[o], snap2.outcomes[o]
        assert p @ np.array(a.post_mean) == pytest.approx(p @ np.array(b.post_mean), abs=1e-9)   # 평균 그대로
        assert p @ np.array(b.post_cov) @ p < p @ np.array(a.post_cov) @ p                    # 그 점 sd 감소
    s_before = aq.score_points(snap, [pt], {}, world["space"], FORM, DI)[0]
    s_after = aq.score_points(snap2, [pt], {}, world["space"], FORM, DI)[0]
    assert s_after.max_sd < s_before.max_sd


def test_pooled_control_baseline_and_literature_prior(world):
    units, var = world["units"], world["var"]
    base = world["base"]
    fit = round_fit(units, var, {u.treatment_id: u.treatment_id for u in units}, control_arm="TRT001")
    assert base.composition["linalool"] == pytest.approx(math.exp(fit.outcomes["linalool"].ls_mean["TRT001"]))
    assert base.composition["estragole"] == LOD_SUB                     # LOD_BOUND는 대체값
    assert base.fresh_weight_g == pytest.approx(math.exp(fit.outcomes[FRESH_WEIGHT].ls_mean["TRT001"]))
    spec = SurrogatePriorSpec()
    lit = sg.literature_prior([
        {"setpoint_key": "far_red_ratio", "outcome": FRESH_WEIGHT, "pooled_lnrr": 0.2, "transfer_weight": 0.5,
         "c_level": 0.12},
        {"setpoint_key": "far_red_ratio", "outcome": "linalool", "pooled_lnrr": 0.01, "transfer_weight": 1.0,
         "c_level": 0.12},
        {"setpoint_key": "unknown_key", "outcome": FRESH_WEIGHT, "pooled_lnrr": 0.2, "c_level": 1.0}],
        world["space"], spec)
    m0 = 0.2 * 0.5 / (0.12 / 0.3) * 0.5
    assert lit[FRESH_WEIGHT]["far_red_ratio"] == pytest.approx([m0, max(m0, 0.3)])
    assert lit["linalool"]["far_red_ratio"][1] == pytest.approx(0.3)    # sd 하한(예시)
    snap_lit = sg.fit_surrogate(world["cells"], world["space"], var, spec.model_copy(update={
        "source": "LAB_PLUS_LITERATURE"}), LOD, base, ["APR-LOCK-1"], 2, seed=DI.seed, literature=lit)
    assert snap_lit.outcomes[FRESH_WEIGHT].prior_mean[0] == pytest.approx(m0)
    assert snap_lit.model_version != world["snap"].model_version


# ------------------------------------------------------------------ 12.7 #6 desirability_array

def test_desirability_array_matches_c_desirability():
    rng = np.random.default_rng(2026)
    n_checked = 0
    for _ in range(50):
        floor = float(rng.uniform(0, 80))
        wa = float(rng.choice([0.0, 1.0, rng.uniform(0, 1)]))
        form = PurposeForm.model_validate({**F.FORM, "yield_floor_g_per_plant": floor,
                                           "objective_weights": {"aroma_proximity": wa, "yield": 1 - wa}})
        k, r = float(rng.uniform(0.5, 3)), float(rng.uniform(0.5, 2))
        inp = _d_input(desirability={"aroma_ref_multiple": k, "yield_ref_ratio": r})
        d = rng.uniform(0, 5, 100)
        d_ctrl = rng.uniform(0, 3, 100)
        d_ctrl[:3] = 0.0                                             # 대조군 거리 0 → C는 None
        y = rng.uniform(0, 120, 100)
        y_ctrl = rng.uniform(1, 100, 100)
        got = sg.desirability_array(d, d_ctrl, y, y_ctrl, floor, k, r, wa, 1 - wa)
        for i in range(100):
            want = desirability(d[i], d_ctrl[i], y[i], y_ctrl[i], form, inp)
            if want is None:
                assert math.isnan(got[i])
            else:
                assert got[i] == pytest.approx(want, rel=1e-12, abs=1e-15)
            n_checked += 1
    assert n_checked == 5000
    assert float(sg.desirability_array(1.0, 2.0, 60.0, 50.0, 40.0, 2.0, 1.2, 0.6, 0.4)) == pytest.approx(
        desirability(1.0, 2.0, 60.0, 50.0, PurposeForm.model_validate(F.FORM), DI))


def test_predict_metrics_matches_aitchison_and_desirability(world):
    snap = world["snap"]
    rng = np.random.default_rng(5)
    samples = {o: rng.normal(0, 0.2, size=(7, 3)) for o in snap.outcomes}
    met = sg.predict_metrics(snap, samples, FORM, DI)
    comp0 = snap.control_baseline.composition
    targets = {c.compound_id: c.target_pct for c in FORM.target_aroma.compounds}
    for s in range(7):
        for j in range(3):
            comp = {k: (comp0[k] * math.exp(samples[k][s, j]) if k in samples else comp0[k]) for k in comp0}
            assert met["d"][s, j] == pytest.approx(_aitchison(comp, targets), rel=1e-9)
            y = snap.control_baseline.fresh_weight_g * math.exp(samples[FRESH_WEIGHT][s, j])
            assert met["y"][s, j] == pytest.approx(y)
            want = desirability(met["d"][s, j], met["d_ctrl"], y, met["y_ctrl"], FORM, DI)
            assert met["D"][s, j] == pytest.approx(want, rel=1e-12)
    assert met["d_ctrl"] == pytest.approx(_aitchison(comp0, targets))
    # LOD_BOUND 성분을 거리에서 빼면 거리가 달라진다(6.7절 민감도 3)
    met2 = sg.predict_metrics(snap, samples, FORM, DI, exclude_lod_from_distance=True)
    no_lod = {k: v for k, v in comp0.items() if k not in LOD}
    assert met2["d_ctrl"] == pytest.approx(_aitchison(no_lod, {k: targets[k] for k in no_lod}))


# ------------------------------------------------------------------ 12.7 #7 결합 p_meet·cEI

def test_joint_p_meet_differs_from_independent_product(world):
    snap = world["snap"]
    S = 400
    half = np.arange(S)[:, None] < S // 2
    samples = {o: np.zeros((S, 1)) for o in snap.outcomes}
    samples[FRESH_WEIGHT] = np.where(half, 0.3, -0.3)                # 앞 절반: 생체중 충족
    samples["linalool"] = np.where(half, 2.0, 0.0)                   # 앞 절반: 향 거리 위반(음의 상관)
    met = sg.predict_metrics(snap, samples, FORM, DI)
    acc = FORM.acceptance
    p_d = float((met["d"] <= acc.aroma_distance_max).mean())
    p_y = float((met["y"] >= acc.yield_min_g_per_plant).mean())
    p_i = float((met["I"] >= acc.intensity_min_ratio).mean())
    summ = aq.summarize_samples(met, np.full((S, 1), met["D_ctrl"]), 0.02)
    assert p_d == pytest.approx(0.5) and p_y == pytest.approx(0.5) and p_i == 1.0
    assert summ["p_meet"][0] == 0.0 and abs(summ["p_meet"][0] - p_d * p_y * p_i) > 0.2
    # 양의 상관이면 결합 확률이 곱보다 크다
    samples["linalool"] = np.where(half, 0.0, 2.0)
    met = sg.predict_metrics(snap, samples, FORM, DI)
    assert aq.summarize_samples(met, np.zeros((S, 1)), 0.02)["p_meet"][0] == pytest.approx(0.5)


def test_cei_nonnegative_zero_at_incumbent_and_bounded_by_ei(world):
    snap, space = world["snap"], world["space"]
    inc = {"far_red_ratio": 0.12, "ec_ms_cm": 1.6}
    box = sp.trust_box(space, {d.setpoint_key: [d.lo, d.hi] for d in space.dimensions}, 0.4)
    pts = sp.grid(space, box, 20000)
    assert inc in pts
    coefs = sg.draw_coefficients(snap, sg.sample_seed_rng(snap), DI.mc_variance_draws, DI.mc_coef_draws)
    scores = aq.score_points(snap, pts, inc, space, FORM, DI, coefs=coefs)
    assert len(scores) == len(pts) and all(s.cei >= 0 for s in scores)
    own = scores[pts.index(inc)]
    assert own.cei == 0.0 and own.mean_improvement == pytest.approx(0.0, abs=1e-12)
    assert own.prob_improve_delta == 0.0
    # cEI ≤ E[max(0, Δ)]: 같은 표본에서 다시 계산
    Z = np.array([sg.point_z(snap, p) for p in pts])
    P = sg.phi(Z, 2)
    met = sg.predict_metrics(snap, {o: c @ P.T for o, c in coefs.items()}, FORM, DI)
    Pi = sg.phi(sg.point_z(snap, inc).reshape(1, -1), 2)
    met_inc = sg.predict_metrics(snap, {o: c @ Pi.T for o, c in coefs.items()}, FORM, DI)
    summ = aq.summarize_samples(met, met_inc["D"], 0.02)
    for i, s in enumerate(scores):
        assert s.cei == pytest.approx(summ["cei"][i], abs=1e-12) and s.cei <= summ["ei"][i] + 1e-15
        assert s.p_meet == pytest.approx(summ["p_meet"][i])
    assert any(s.cei > 0 for s in scores) and max(summ["ei"] - summ["cei"]) > 0


# ------------------------------------------------------------------ 6.4 선택 규칙

def _score(point, p, cei, e=0.1, changed=1, max_sd=0.1, blocked=()):
    from herb_ai.domain.round_d import CandidateScore
    return CandidateScore(point=point, z=[0.0], p_meet=None if blocked else p, cei=None if blocked else cei,
                          extrapolation=e, changed_factors=changed, max_sd=max_sd, blocked_by=list(blocked),
                          rationale_template="t")


def test_choose_rules_ties_and_thresholds():
    spec = DI.stop
    a = _score({"k": 1.0}, 0.5, 0.010)
    b = _score({"k": 2.0}, 0.9, 0.005)
    c = _score({"k": 3.0}, 0.2, 0.050)                                 # cEI 최대지만 p_meet < 0.3
    blocked = _score({"k": 4.0}, 1.0, 1.0, blocked=["SAFETY"])
    assert aq.choose([a, b, c, blocked], "EXPLOIT", spec).point == {"k": 1.0}
    assert aq.choose([c], "EXPLOIT", spec) is None                      # NO_CANDIDATE
    assert aq.choose([a, b, c, blocked], "FEASIBILITY_SEEK", spec).point == {"k": 2.0}
    # FEASIBILITY_SEEK: p_meet 차이 0.01 안이면 cEI 큰 쪽
    b2 = _score({"k": 5.0}, 0.895, 0.02)
    assert aq.choose([a, b, b2], "FEASIBILITY_SEEK", spec).point == {"k": 5.0}
    # 동률(1e-6 안): e(x) → 바뀐 요인 수 → 설정값 사전순
    t1 = _score({"k": 6.0}, 0.9, 0.02, e=0.2)
    t2 = _score({"k": 7.0}, 0.9, 0.02 - 5e-7, e=0.1)
    assert aq.choose([t1, t2], "EXPLOIT", spec).point == {"k": 7.0}
    t3 = _score({"k": 8.0}, 0.9, 0.02, e=0.1, changed=2)
    t4 = _score({"k": 9.0}, 0.9, 0.02, e=0.1, changed=1)
    assert aq.choose([t3, t4], "EXPLOIT", spec).point == {"k": 9.0}
    t5 = _score({"k": 2.5}, 0.9, 0.02, e=0.1, changed=1)
    assert aq.choose([t4, t5], "EXPLOIT", spec).point == {"k": 2.5}
    assert "EXPLOIT 규칙" in aq.choose([t4, t5], "EXPLOIT", spec).rationale_template
    # 실현 가능성이 거의 없으면 고르지 않는다(pf* < 0.05, 예시)
    assert aq.choose([_score({"k": 1.0}, 0.04, 0.0)], "FEASIBILITY_SEEK", spec) is None
    # 보수 모드: 최대 log 사후 sd > 0.30인 점을 버린다
    wide = _score({"k": 1.0}, 0.95, 0.5, max_sd=0.35)
    narrow = _score({"k": 2.0}, 0.6, 0.01, max_sd=0.2)
    assert aq.choose([wide, narrow], "EXPLOIT", spec).point == {"k": 1.0}
    assert aq.choose([wide, narrow], "EXPLOIT", spec, conservative=True, sd_max=0.30).point == {"k": 2.0}
    with pytest.raises(ValueError):
        aq.choose([a], "RANDOM", spec)
    top = aq.ranking([a, b, c, blocked], "FEASIBILITY_SEEK", spec, chosen=[b], top_n=2)
    assert [s.point for s in top] == [{"k": 2.0}, {"k": 1.0}]


def test_update_radius_wrapper():
    spec = TrustRegionSpec()
    assert aq.update_radius(0.25, "BETTER", False, spec) == pytest.approx(0.375)
    assert aq.update_radius(0.25, "WORSE", False, spec) == pytest.approx(0.125)
    assert aq.update_radius(0.12, "UNDETERMINED", True, spec) == pytest.approx(0.1)
    assert aq.update_radius(0.25, "UNDETERMINED", False, spec) == 0.25


# ------------------------------------------------------------------ 12.7 #8 채점 부분: 후보는 늘 허용 범위 ∩ 신뢰 영역 ∩ 간격 격자

def _assert_inside(c, space, box, world, d_input=DI):
    by = {d.setpoint_key: d for d in space.dimensions}
    for k, v in c.point.items():
        d, (lo, hi) = by[k], box.bounds[k]
        assert d.lo - 1e-9 <= v <= d.hi + 1e-9 and lo - 1e-9 <= v <= hi + 1e-9
        assert sp.on_step(v, d.step, d.control_value)
    assert not c.blocked_by
    assert sp.point_blocks(c.point, space, box, world["measured"], d_input, aq.base_setpoints(space), FORM,
                           tank_per_shelf=True) == []


@pytest.mark.parametrize("status,radius", [("CONFIRMABLE", 0.25), ("PROVISIONAL", 0.1), ("CONTROL", 0.4)])
def test_candidates_inside_range_trust_and_step_grid(world, status, radius):
    space = world["space"]
    tested = sp.levels_for_trust(world["reg"], {"TRT001", "TRT002", "TRT003", "TRT004"}, space)
    inc = {} if status == "CONTROL" else {"far_red_ratio": 0.12, "ec_ms_cm": 1.6}
    res = aq.propose_candidates(world["snap"], space, FORM, DI, tested=tested, radius=radius, incumbent_point=inc,
                                incumbent_status=status, measured=world["measured"], tank_per_shelf=True,
                                lod_rel_pct=0.1, mde=0.1, run_sensitivity=(status == "PROVISIONAL"))
    box = res["trust_box"]
    assert res["selection_mode"] == ("EXPLOIT" if status == "CONFIRMABLE" else "FEASIBILITY_SEEK")
    assert res["n_points"] == res["grid"]["points"] > 0 and res["blocked_summary"].get("DUPLICATE", 0) >= 1
    assert res["status"] == "OK" and res["chosen"]
    assert res["max_mean_improvement"] >= max(s.mean_improvement for s in res["ranking"])
    assert res["pf_star"] >= max(s.p_meet for s in res["ranking"])
    for c in res["chosen"] + res["ranking"]:
        _assert_inside(c, space, box, world)
    assert res["ranking"][0].point == res["chosen"][0].point and len(res["ranking"]) <= 10
    if status == "CONTROL":
        can, can2 = res["chosen"]
        assert can.point != can2.point and "CAN2" in can2.rationale_template
        dz = np.linalg.norm(sg.point_z(world["snap"], can.point) - sg.point_z(world["snap"], can2.point))
        assert dz >= DI.min_new_distance - 1e-9
    else:
        assert len(res["chosen"]) == 1
    if status == "PROVISIONAL":
        assert {c["check"] for c in res["sensitivity"]["checks"]} == {
            "PRIOR_SD_x0.5", "PRIOR_SD_x2", "LAB_PLUS_LITERATURE", "LOD_EXCLUDED"}
    pareto = res["pareto"]
    assert pareto and all(pareto[i]["aroma_distance_mean"] <= pareto[i + 1]["aroma_distance_mean"]
                          for i in range(len(pareto) - 1))
    assert all(pareto[i]["fresh_weight_mean"] < pareto[i + 1]["fresh_weight_mean"] for i in range(len(pareto) - 1))
    # 같은 입력이면 같은 결과(결정론)
    again = aq.propose_candidates(world["snap"], space, FORM, DI, tested=tested, radius=radius, incumbent_point=inc,
                                  incumbent_status=status, measured=world["measured"], tank_per_shelf=True,
                                  lod_rel_pct=0.1, mde=0.1, run_sensitivity=False)
    assert [c.point for c in again["chosen"]] == [c.point for c in res["chosen"]]


def test_conservative_mode_halves_radius_and_drops_uncertain_points(world):
    space = world["space"]
    tested = sp.levels_for_trust(world["reg"], {"TRT001", "TRT002", "TRT003", "TRT004"}, space)
    kw = dict(tested=tested, radius=0.1, incumbent_point={"far_red_ratio": 0.12, "ec_ms_cm": 1.6},
              incumbent_status="PROVISIONAL", measured=world["measured"], tank_per_shelf=True, run_sensitivity=False)
    di = _d_input(posterior_sd_flag=0.05)                   # 시험용으로 문턱을 낮춰 보수 모드 제외가 일어나게 한다
    normal = aq.propose_candidates(world["snap"], space, FORM, di, **kw)
    warn = world["snap"].model_copy(update={"status": "MODEL_WARNING"})
    cons = aq.propose_candidates(warn, space, FORM, di, **kw)
    over = aq.propose_candidates(world["snap"], space, FORM, di, ledger_overconfident=True, **kw)
    assert not normal["conservative"] and cons["conservative"] and over["conservative"]
    assert normal["trust_box"].mode == "NORMAL" and cons["trust_box"].mode == "CONSERVATIVE"
    assert cons["trust_box"].radius == normal["trust_box"].radius == 0.1              # ρ는 이어지고 경계만 반
    for k, (lo, hi) in cons["trust_box"].bounds.items():
        nlo, nhi = normal["trust_box"].bounds[k]
        assert nlo - 1e-12 <= lo and hi <= nhi + 1e-12
    assert cons["n_points"] < normal["n_points"]
    box = normal["trust_box"]
    pts = sp.grid(space, box, 20000)
    blocked = [sp.point_blocks(p, space, box, world["measured"], di, aq.base_setpoints(space), FORM,
                               tank_per_shelf=True) for p in pts]
    full = aq.score_points(world["snap"], pts, kw["incumbent_point"], space, FORM, di, measured=world["measured"],
                           blocked=blocked)
    wide = [s for s in full if not s.blocked_by and s.max_sd > 0.05]
    assert wide and all("CR-UNCERTAIN" in s.flags for s in wide)        # 보통 모드: 표시만
    for c in cons["chosen"] + cons["ranking"]:
        assert c.max_sd <= 0.05 and "CR-UNCERTAIN" not in c.flags      # 보수 모드: 버린다
        _assert_inside(c, space, cons["trust_box"], world, d_input=di)


def test_point_flags_and_rationale(world):
    snap, space = world["snap"], world["space"]
    pts = [{"far_red_ratio": 0.0, "ec_ms_cm": 2.2}, {"far_red_ratio": 0.05, "ec_ms_cm": 1.8}]
    s_far, s_mid = aq.score_points(snap, pts, {}, space, FORM, DI, lod_rel_pct=20.0, mde=1.0)
    s_far = aq.score_points(snap, pts[:1], {}, space, FORM, DI, measured=[BASE])[0]   # 대조군만 측정했다고 보면
    assert 0.3 < s_far.extrapolation <= 0.5 and "CR-EXTRAP" in s_far.flags
    assert "CR-BOUNDARY" in s_far.flags                                # EC 상한 2.25의 5% 안
    assert "CR-MEAS" in s_mid.flags                                    # 예측 상대 조성 < 20% × 3
    assert "POWER" in s_mid.flags                                      # 개선 평균 < MDE
    assert "CR-EXTRAP" not in s_mid.flags and s_mid.changed_factors == 2
    assert "p_meet" in s_mid.rationale_template and "Python" in s_mid.rationale_template
    assert set(s_mid.pred) >= {"AROMA_DISTANCE", "FRESH_WEIGHT", "INTENSITY", "DESIRABILITY", "LOG_SD", "linalool"}
    p = s_mid.pred
    assert p["DESIRABILITY"]["lo80"] <= p["DESIRABILITY"]["mean"] <= p["DESIRABILITY"]["hi80"]
    assert s_mid.max_sd == pytest.approx(max(p["LOG_SD"].values()))
    blocked = aq.score_points(snap, pts, {}, space, FORM, DI, blocked=[["SAFETY"], []])
    assert blocked[0].blocked_by == ["SAFETY"] and blocked[0].p_meet is None and blocked[1].p_meet is not None
    with pytest.raises(ValueError, match="탐색 공간"):
        aq.score_points(snap, pts, {}, sp.build_search_space([C_FR], FORM, STEPS, 0.1, BASE), FORM, DI)


def test_aroma_score_insensitive_and_feasibility_flags(world):
    space = world["space"]
    tested = sp.levels_for_trust(world["reg"], {"TRT001", "TRT002"}, space)
    res = aq.propose_candidates(world["snap"], space, FORM, DI, tested=tested, radius=0.1,
                                incumbent_point={"far_red_ratio": 0.12}, incumbent_status="PROVISIONAL",
                                measured=world["measured"], tank_per_shelf=True, run_sensitivity=False)
    assert res["ranking"] and "AROMA_SCORE_INSENSITIVE" in res["flags"]   # 좁은 영역에서 향 점수는 거의 그대로
    assert all("AROMA_SCORE_INSENSITIVE" in c.flags for c in res["chosen"])
    # 합격 기준을 조여 pf*를 낮추면 후보 없음(NO_FEASIBLE)
    hard = PurposeForm.model_validate({**FORM.model_dump(by_alias=True), "acceptance": {
        "aroma_distance_max": 0.3, "intensity_min_ratio": 0.8, "yield_min_g_per_plant": 90.0}})
    res2 = aq.propose_candidates(world["snap"], space, hard, DI, tested=tested, radius=0.25, incumbent_point={},
                                 incumbent_status="CONTROL", measured=world["measured"], tank_per_shelf=True)
    assert res2["status"] == "NO_CANDIDATE" and res2["reason_code"] == "NO_FEASIBLE" and res2["pf_star"] < 0.05


# ------------------------------------------------------------------ 6.6·6.7 검출 가능 차이·민감도·원장 예측 재료

def test_mde_desirability_scales_with_design_multiplier(world):
    snap, var = world["snap"], world["var"]
    rep = aq.mde_report(var, 4 / 3, snap, DI, form=FORM)
    one = aq.mde_desirability(var, 1.0, snap, DI, form=FORM)
    assert rep["mde"] > 0 and rep["mde"] == aq.mde_desirability(var, 4 / 3, snap, DI, form=FORM)   # 결정론
    assert rep["mde"] / one == pytest.approx(math.sqrt(4 / 3), rel=0.1)
    assert rep["df"] == min(v.unit_var_df for o, v in var.items() if o in snap.outcomes)
    assert aq.mde_desirability(var, 4 / 3, snap, DI, df=30, form=FORM) < rep["mde"]   # 자유도가 크면 작아진다
    with pytest.raises(ValueError):
        aq.mde_report(var, 0.0, snap, DI, form=FORM)


def test_sensitivity_with_literature_prior(world):
    snap, space = world["snap"], world["space"]
    box = sp.trust_box(space, sp.levels_for_trust(world["reg"], {"TRT001", "TRT002"}, space), 0.25)
    pts = sp.grid(space, box, 20000)
    blocked = [sp.point_blocks(p, space, box, world["measured"], DI, aq.base_setpoints(space), FORM,
                               tank_per_shelf=True) for p in pts]
    scores = aq.score_points(snap, pts, {}, space, FORM, DI, measured=world["measured"], blocked=blocked)
    chosen = aq.choose(scores, "FEASIBILITY_SEEK", DI.stop)
    lit = {FRESH_WEIGHT: {"far_red_ratio": [-3.0, 0.3]}}              # 문헌이 강하게 반대 방향이면 바뀔 수 있다
    out = aq.sensitivity(snap, pts, chosen, {}, space, FORM, DI, "FEASIBILITY_SEEK", measured=world["measured"],
                         blocked=blocked, literature=lit)
    by = {c["check"]: c for c in out["checks"]}
    assert by["LAB_PLUS_LITERATURE"]["status"] in ("SAME", "CHANGED")
    assert by["PRIOR_SD_x2"]["status"] in ("SAME", "CHANGED")
    assert out["flag"] == ("SENSITIVE_CHOICE" if out["sensitive"] else None)
    assert out["sensitive"] == any(c["status"] != "SAME" and c["status"] != "NOT_AVAILABLE" for c in out["checks"])
    same = aq.sensitivity(snap, pts, chosen, {}, space, FORM, DI, "FEASIBILITY_SEEK", measured=world["measured"],
                          blocked=blocked, literature={})
    assert {c["check"]: c["status"] for c in same["checks"]}["LAB_PLUS_LITERATURE"] == "NOT_AVAILABLE"
    assert aq.sensitivity(snap, pts, None, {}, space, FORM, DI, "FEASIBILITY_SEEK")["checks"] == []


def test_predict_point_for_ledger_adds_design_noise(world):
    snap = world["snap"]
    pt = {"far_red_ratio": 0.08, "ec_ms_cm": 1.8}
    a = sg.predict_point(snap, pt, FORM, DI)
    b = sg.predict_point(snap, pt, FORM, DI, noise_multiplier=4 / 3)
    assert set(a) == set(OUTS) | {"AROMA_DISTANCE", "DESIRABILITY"}
    assert a["DESIRABILITY"]["scale"] == "LINEAR" and a[FRESH_WEIGHT]["scale"] == "LOG"
    for k in a:
        assert a[k]["lo80"] <= a[k]["hi80"] and b[k]["sd"] >= a[k]["sd"] * 0.99
    assert b[FRESH_WEIGHT]["sd"] > a[FRESH_WEIGHT]["sd"]
    assert sg.predict_point(snap, pt, FORM, DI, noise_multiplier=4 / 3) == b       # 결정론
    zero = sg.predict_point(snap, {}, FORM, DI)                                     # 대조군 = 대비 0
    assert zero[FRESH_WEIGHT]["mean"] == 0.0 and zero["AROMA_DISTANCE"]["mean"] == pytest.approx(0.0, abs=1e-12)


def test_observed_contrast_used_by_loso_matches_ols(world):
    # LOSO의 관측 대비는 작기 + 선반 + 설정 고정효과 가중 최소제곱이다(stats.fit_ols와 같다)
    snap = world["snap"]
    row = next(r for r in snap.diagnostics["loso"] if r["treatment_id"] == "TRT002" and r["outcome"] == FRESH_WEIGHT)
    cells = world["cells"]
    ve = world["var"][FRESH_WEIGHT]
    rows = []
    for c in cells:
        r = {"y": c["y"][FRESH_WEIGHT], f"R:{c['run_no']}": 1.0}
        if c["shelf_id"] == "S2":
            r["SH:S2"] = 1.0
        if c["treatment_id"] != "TRT001":
            r[f"T:{c['treatment_id']}"] = 1.0
        rows.append(r)
    cols = [f"R:{i}" for i in range(1, 8)] + ["SH:S2", "T:TRT002", "T:TRT003", "T:TRT004"]
    fit = fit_ols(rows, cols, weights=[1 / ve.unit_variance(12)] * len(rows))
    est, se = contrast(fit, {"T:TRT002": 1.0})
    assert row["observed"] == pytest.approx(est) and row["observed_var"] == pytest.approx(se * se)


# ------------------------------------------------------------------ 구조

def test_model_modules_do_not_import_llm_or_agents():
    for rel in ("herb_ai/stage_d/surrogate.py", "herb_ai/stage_d/acquire.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        mods = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods += [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom) and n.module:
                mods.append(n.module)
        assert not [m for m in mods if m.startswith(("herb_ai.llm", "herb_ai.agents", "anthropic"))], rel
