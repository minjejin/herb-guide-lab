"""D 재검수: 보수 모드 두 번째 후보, LOD 민감도, 간격 판정의 경계."""
import pytest

from herb_ai.stage_d import acquire as aq, space as sp
from tests.test_stage_d_model import BASE, DI, FORM, _d_input, _world


@pytest.fixture(scope="module")
def world():
    return _world()


def _propose(w, form=FORM, di=DI, **kw):
    tested = sp.levels_for_trust(w["reg"], {r.treatment_id for r in w["reg"]}, w["space"])
    return aq.propose_candidates(w["snap"], w["space"], form, di, tested=tested, radius=0.1,
                                 incumbent_point={}, incumbent_status="CONTROL", measured=w["measured"],
                                 tank_per_shelf=True, **kw)


def test_conservative_can2_must_pass_original_uncertainty_limit(world):
    di = _d_input(posterior_sd_flag=0.031)
    out = _propose(world, di=di, ledger_overconfident=True, run_sensitivity=False)
    assert out["conservative"] and len(out["chosen"]) == 2
    assert all(c.max_sd <= di.posterior_sd_flag for c in out["chosen"] + out["ranking"])


@pytest.mark.parametrize("zero_distance", [False, True])
def test_optional_lod_exclusion_preserves_candidates_when_distance_undefined(world, zero_distance):
    form = FORM.model_copy(deep=True)
    if zero_distance:
        # LOD를 제외한 대조군이 목표와 정확히 일치한다.
        for c in form.target_aroma.compounds:
            if c.compound_id not in world["snap"].lod_bound:
                c.target_pct = world["snap"].control_baseline.composition[c.compound_id]
    else:
        form.target_aroma.compounds = [c for c in form.target_aroma.compounds
                                       if c.compound_id in ("linalool", "estragole")]
    base = _propose(world, form=form, run_sensitivity=False)
    assert base["status"] == "OK" and len(base["chosen"]) == 2
    checked = _propose(world, form=form)
    assert [c.point for c in checked["chosen"]] == [c.point for c in base["chosen"]]
    checks = {c["check"]: c for c in checked["sensitivity"]["checks"]}
    assert checks["LOD_EXCLUDED"]["status"] == "NOT_AVAILABLE"
    assert ("거리가 0" if zero_distance else "2개 미만") in checks["LOD_EXCLUDED"]["reason"]
    assert checks["PRIOR_SD_x0.5"]["status"] != "NOT_AVAILABLE"


def test_extreme_finite_value_blocked_even_when_step_ratio_overflows(world):
    blocks = sp.point_blocks({"ec_ms_cm": 1e308}, world["space"], None, world["measured"], DI, BASE, FORM,
                             tank_per_shelf=True)
    assert {"RANGE", "GRANULARITY"} <= set(blocks)
