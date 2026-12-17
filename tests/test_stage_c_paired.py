"""C 단계 짝 배치(PAIRED_SCREEN, 사용자 방식 2026-12-13) 시험. 모의 모드 + 가상 재배 시설.

사용자 가정(2026-12-13): 작기 사이 통제하지 못하는 변동과 두 트레이의 공간 차이는 고려하지 않는다.
그래서 보정이나 경고가 붙지 않는지도 본다. 모든 계수·임계값은 예시값이다.
"""
import json
import math

import pytest

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import Reading, Round0Input, Round0Plan
from herb_ai.domain.round1 import CONTROL_ARM, CrossoverRun, EffectEstimate, Round1Design, Round1Input, SelectedCondition
from herb_ai.knowledge.catalogs import DATA_DIR
from herb_ai.knowledge.criteria import EvidenceTable
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_b.design import make_plan
from herb_ai.stage_b.monitor import Monitor
from herb_ai.stage_c.analysis import analyze_paired_condition, fit_two_group, judge, t_quantile
from herb_ai.stage_c.select import paired_run_count, paired_screen_runs, run_cap, select_conditions
from tests.fixtures.stage_a import papers as F
from tests.test_stage_b import CROP, INPUT
from tests.test_stage_c import CAT, R1, SP, _cands, _cultivate, _table, confirmed, stage_c  # noqa: F401 (픽스처)
from virtual_farm.lab import VirtualLab

PAIRED = Round1Input.model_validate({**R1, "layout": "PAIRED_SCREEN", "max_runs": None})
TEMPLATE_FORM = PurposeForm.model_validate(json.loads(
    (DATA_DIR / "templates" / f"purpose_form.{CROP}.json").read_text(encoding="utf-8")))   # 공기 온도 조절 범위 포함
TWO_ROOMS = [{"shelf_id": "S1", "room_id": "R1", "layer": 1}, {"shelf_id": "S2", "room_id": "R2", "layer": 2}]
SPLIT = {"S1": "R1", "S2": "R2"}
SAME = {"S1": "R1", "S2": "R1"}


def _conds(n):
    """조건 N개(배치 시험용: 근거 표 없이 목록만 필요하다)."""
    return [SelectedCondition(condition_id=f"C{i}", factor_code=f"F{i}", setpoint_key="ppfd_umol_m2_s", unit="u",
                              control_value=1.0, treatment_value=2.0, source_levels=[2.0], bundle_ids=[],
                              group_count=2, rank_score=0.0, trace=[]) for i in range(1, n + 1)]


def _reason(rejected, factor):
    return next((r["reason"] for r in rejected if r.get("factor") == factor), None)


# ------------------------------------------------------------------ 배치 구조

@pytest.mark.parametrize("n, runs", [(0, 0), (1, 1), (2, 2), (3, 2), (4, 3), (5, 3), (6, 4), (7, 4)])
def test_run_count_formula(n, runs):
    assert paired_run_count(n) == runs


@pytest.mark.parametrize("n", [1, 2, 3, 4, 6, 7])
def test_paired_layout_treats_every_condition_once(n):
    runs = paired_screen_runs(_conds(n), ["S2", "S1"], PAIRED)
    assert len(runs) == paired_run_count(n)
    assert [r.run_no for r in runs] == list(range(1, len(runs) + 1))
    assert all(set(r.shelf_arms) == {"S1", "S2"} for r in runs)           # 두 트레이 모두 배정
    assert runs[0].shelf_arms == {"S1": CONTROL_ARM, "S2": "C1"}           # 작기 1 = {대조, 조건 1}, 정렬된 선반 순서
    assert [a for r in runs for a in r.conditions()] == [f"C{i}" for i in range(1, n + 1)]
    assert all(r.run_dir == f"c/run{r.run_no}/" for r in runs)


@pytest.mark.parametrize("n", [1, 2, 3, 4, 6, 7])
def test_control_tray_only_in_first_run_and_an_odd_leftover(n):
    runs = paired_screen_runs(_conds(n), ["S1", "S2"], PAIRED)
    leftover = (n - 1) % 2 == 1                  # 첫 작기 뒤 조건이 홀수면 마지막 작기에 대조 트레이가 붙는다
    for r in runs[1:-1]:
        assert r.control_shelves() == [] and len(r.conditions()) == 2
    if len(runs) > 1:
        last = runs[-1]
        if leftover:
            assert last.control_shelves() == ["S1"] and len(last.conditions()) == 1
        else:
            assert last.control_shelves() == [] and len(last.conditions()) == 2
    assert runs[0].control_shelves() == ["S1"]


def test_paired_requires_two_distinct_shelves():
    with pytest.raises(ValueError):
        paired_screen_runs(_conds(2), ["S1"], PAIRED)


def test_run_cap_per_layout():
    assert run_cap(PAIRED) is None                                        # 상한 없음(None)
    four = Round1Input.model_validate({**PAIRED.model_dump(), "max_runs": 4})
    assert run_cap(four) == 7                                             # 짝 배치: 2 × 4 − 1 = 7개 요인
    cross = Round1Input.model_validate({**PAIRED.model_dump(), "layout": "CROSSOVER", "max_runs": 4})
    assert run_cap(cross) == 2                                            # 옛 교차: 상한 // 조건당 작기 = 4 // 2
    with pytest.raises(ValueError):
        Round1Input.model_validate({**PAIRED.model_dump(), "layout": "CROSSOVER", "max_runs": None})


def test_old_run_records_are_read_as_crossover_arms():
    old = CrossoverRun(run_no=2, condition_id="C1", treatment_shelf="S2", control_shelf="S1", run_dir="c/run2/")
    assert old.shelf_arms == {"S2": "C1", "S1": CONTROL_ARM}
    assert old.conditions() == ["C1"] and old.control_shelves() == ["S1"]
    with pytest.raises(ValueError):
        CrossoverRun(run_no=3, run_dir="c/run3/")                         # 배정도 옛 필드도 없다


# ------------------------------------------------------------------ 요인 선택: 독립 공간(방)과 상한

def test_room_factor_passes_only_when_trays_are_in_different_rooms():
    split = select_conditions(_cands(), _table(), CAT, TEMPLATE_FORM, SP, None, PAIRED, shelf_rooms=SPLIT)
    same = select_conditions(_cands(), _table(), CAT, TEMPLATE_FORM, SP, None, PAIRED, shelf_rooms=SAME)
    none = select_conditions(_cands(), _table(), CAT, TEMPLATE_FORM, SP, None, PAIRED)
    assert "TEMPERATURE" in [c.factor_code for c in split[0]]
    assert "같은 방" in _reason(same[1], "TEMPERATURE")
    assert "방 정보가 없어" in _reason(none[1], "TEMPERATURE")
    temp = next(c for c in split[0] if c.factor_code == "TEMPERATURE")
    assert any("서로 다른 방" in t for t in temp.trace)


def test_light_levels_in_another_unit_are_not_read_as_ppfd():
    """누락·늦은 발견 점검(2026-12-18): 단위 힌트(umol m-2 s-1)와 다른 단위(DLI)의 문헌 수준은 쓰지 않는다."""
    t = _table()
    dli = EvidenceTable(assessments=t.assessments, bundles=t.bundles, cells=[
        c.model_copy(update={"level_unit": "mol m-2 d-1"}) if c.factor == "LIGHT_INTENSITY" else c for c in t.cells])
    ok, _ = select_conditions(_cands(), t, CAT, TEMPLATE_FORM, SP, None, PAIRED, shelf_rooms=SPLIT)
    conds, rejected = select_conditions(_cands(), dli, CAT, TEMPLATE_FORM, SP, None, PAIRED, shelf_rooms=SPLIT)
    assert "LIGHT_INTENSITY" in [c.factor_code for c in ok]
    assert "LIGHT_INTENSITY" not in [c.factor_code for c in conds]
    assert "단위 힌트와 다른 단위" in _reason(rejected, "LIGHT_INTENSITY")


def test_co2_and_humidity_have_no_lab_range_yet():
    """목적 양식 템플릿에는 공기 온도 범위만 있다. 이산화탄소·습도의 연구실 조절 범위는 연구원이 정해 줄 값이라
    추측하지 않는다. 그래서 두 요인은 범위가 없다는 이유로 거부된다(보고서에 남긴다)."""
    from herb_ai.stage_c.select import lab_range
    assert lab_range(TEMPLATE_FORM, "air_temp_day_c") is not None
    assert lab_range(TEMPLATE_FORM, "co2_ppm") is None
    assert lab_range(TEMPLATE_FORM, "rh_pct") is None


def test_cap_keeps_the_top_ranked_and_records_the_rest():
    everything, _ = select_conditions(_cands(), _table(), CAT, TEMPLATE_FORM, SP, None, PAIRED, shelf_rooms=SPLIT)
    limited = Round1Input.model_validate({**PAIRED.model_dump(), "max_runs": 2})   # 상한 2작기 = 요인 3개
    conds, rejected = select_conditions(_cands(), _table(), CAT, TEMPLATE_FORM, SP, None, limited,
                                        shelf_rooms=SPLIT)
    assert len(conds) == min(len(everything), 3)
    assert [c.factor_code for c in conds] == [c.factor_code for c in everything[:3]]
    assert [c.condition_id for c in conds] == ["C1", "C2", "C3"][:len(conds)]
    over = [r for r in rejected if "작기 상한 초과" in r.get("reason", "")]
    assert len(over) == max(0, len(everything) - 3)


# ------------------------------------------------------------------ 두 집단 효과와 판정

def test_two_group_effect_matches_hand_calculation():
    yt, yc = [1.0, 2.0, 3.0], [0.0, 1.0, 2.0]
    d, ci, nt, nc, df = fit_two_group(yt, yc)
    # 평균 2와 1, 차이 1. 제곱합 2 + 2 = 4, 자유도 4, s² = 1, se = √(1/3 + 1/3)
    se = math.sqrt(2 / 3)
    t = t_quantile(0.975, 4)
    assert (nt, nc, df) == (3, 3, 4) and d == pytest.approx(1.0)
    assert ci == pytest.approx((1.0 - t * se, 1.0 + t * se))
    # 기존 t 분위수는 근사식이다(df 4에서 정확값 2.776445와 0.3% 차이). 근사 오차를 기록해 둔다
    assert t == pytest.approx(2.776445, rel=5e-3)


def test_two_group_refuses_small_or_constant_samples():
    assert fit_two_group([1.0], [1.0, 2.0])[:2] == (None, None)
    assert fit_two_group([2.0, 2.0], [2.0, 2.0])[:2] == (None, None)


def _eff(o, ci):
    return EffectEstimate(effect_id=f"EFF:C1:{o}", condition_id="C1", outcome=o, lnrr=0.0, ci95=ci, n=6, df=4,
                          reproduction="UNDETERMINED", literature_direction=None, literature_bundles=[])


def test_judgment_rules_unchanged():
    sig, flat = [_eff("linalool", (0.1, 0.5))], [_eff("linalool", (-0.2, 0.3))]
    assert judge(None, sig, 0.8, 0.5)[0] == "POSITIVE"
    assert judge(None, sig, 0.4, 0.5)[0] == "NEGATIVE"
    assert judge(None, flat, 0.8, 0.5)[0] == "UNDETERMINED"
    assert judge("시료 부족", sig, 0.8, 0.5)[0] == "UNDETERMINED"
    # 누락·늦은 발견 점검(2026-12-18): 바람직도를 못 냈으면 NEGATIVE가 아니라 UNDETERMINED다
    assert judge(None, sig, None, 0.5)[0] == "UNDETERMINED"


def test_unit_key_matches_spellings_of_the_same_unit_only():
    from herb_ai.stage_c.select import unit_key
    assert unit_key("µmol m⁻² s⁻¹") == unit_key("umol/m2/s") == unit_key("μmol·m-2·s-1 (PPFD)") == "umolm-2s-1"
    assert unit_key("mol m-2 d-1") == unit_key("mol/m2/day") != unit_key("umol m-2 s-1")
    assert unit_key(None) is None and unit_key("") is None


def _plant(pid, run, shelf, arm, fw):
    return {"run": run, "plant_id": pid, "shelf": shelf, "arm": arm, "T": 0, "S": 0, "R": 0, "fw": fw,
            "rel": {}, "detected": []}


def test_pooled_control_composition_is_reported_and_used():
    """처리 3식물을 합친 기준 11식물(0차수 8 + 작기 1의 대조 3)과 비교한다. 자유도는 3 + 11 − 2 = 12다."""
    ctl = [_plant(f"A{i}", 0, "S1", CONTROL_ARM, 10.0) for i in range(4)] + \
          [_plant(f"B{i}", 0, "S2", CONTROL_ARM, 10.0) for i in range(4)] + \
          [_plant(f"D{i}", 1, "S1", CONTROL_ARM, 10.0) for i in range(3)]
    treat = [_plant(f"T{i}", 1, "S2", "C1", 12.0 + i) for i in range(3)]
    design = Round1Design.model_validate({
        "design_id": "D", "project_id": "P", "round1_input": PAIRED.model_dump(),
        "conditions": [c.model_dump() for c in _conds(1)], "runs": [], "not_tested": [], "candidates": [],
        "modifications": [], "expected": [], "trace": [], "seed": 1})
    sources = ["0차수 S1 대조 식물 4개", "0차수 S2 대조 식물 4개", "작기 1 S1 대조 식물 3개"]
    res = analyze_paired_condition("C1", treat, ctl, sources, design,
                                   EvidenceTable(assessments={}, cells=[], bundles=[]),
                                   PurposeForm.model_validate(F.FORM), PAIRED, planned_samples=0, lod_sub=0.0)
    fw = next(e for e in res.effects if e.outcome == "FRESH_WEIGHT")
    assert (fw.n, fw.df) == (3 + 11, 3 + 11 - 2)
    assert res.fresh_weight_control == pytest.approx(10.0)
    assert res.fresh_weight_treatment == pytest.approx((12 * 13 * 14) ** (1 / 3))
    assert res.control_sources == sources
    assert not any("보정" in t or "경고" in t for t in res.judgment_trace)
    # 처리 트레이 GC-MS 시료가 다 빠지면 합친 기준 자료가 많아도 보류한다(2026-12-18 점검)
    held = analyze_paired_condition("C1", treat, ctl, sources, design,
                                    EvidenceTable(assessments={}, cells=[], bundles=[]),
                                    PurposeForm.model_validate(F.FORM), PAIRED, planned_samples=0, lod_sub=0.0,
                                    planned_treat=3)
    assert held.judgment == "UNDETERMINED" and any("처리 트레이 GC-MS 시료 0/3" in t for t in held.judgment_trace)


# ------------------------------------------------------------------ 두 방(독립 공간)과 감시

def _two_room_plan(shelf_sp=None):
    layout = {**INPUT["layout"], "shelves": TWO_ROOMS}
    p = make_plan("P", TEMPLATE_FORM, Round0Input.model_validate({**INPUT, "layout": layout}))
    return Round0Plan.model_validate({**p.model_dump(), "shelf_setpoints": shelf_sp or {}})


def _mean_room(lab, days, var, room):
    vals = []
    for _ in range(days):
        vals += [r.value for r in lab.step_day() if r.room_id == room and r.variable == var]
    return sum(vals) / len(vals)


def test_two_rooms_follow_their_own_setpoints():
    plan = _two_room_plan({"S2": {"air_temp_day_c": 28.0}})
    lab = VirtualLab(CROP, 7, [])
    lab.start(plan)
    base = float(INPUT["setpoints"]["air_temp_day_c"])
    assert abs(_mean_room(lab, 10, "air_temp_day_c", "R1") - base) < 0.5
    assert abs(_mean_room(lab, 10, "air_temp_day_c", "R2") - 28.0) < 0.5


def test_room_fault_hits_only_its_room():
    plan = _two_room_plan()
    lab = VirtualLab(CROP, 7, [dict(kind="HVAC_FAILURE", start_day=1, delta=4.0, room_id="R2")])
    lab.start(plan)
    base = float(INPUT["setpoints"]["air_temp_day_c"])
    assert abs(_mean_room(lab, 5, "air_temp_day_c", "R1") - base) < 0.5
    assert abs(_mean_room(lab, 5, "air_temp_day_c", "R2") - (base + 4.0)) < 0.5


def test_room_fault_with_unknown_room_is_refused():
    lab = VirtualLab(CROP, 7, [dict(kind="HVAC_FAILURE", start_day=1, delta=4.0, room_id="R9")])
    lab.start(_two_room_plan())
    with pytest.raises(ValueError, match="방 'R9'"):
        lab.step_day()


def test_monitor_uses_the_room_setpoint_for_room_readings():
    mon = Monitor(_two_room_plan({"S2": {"air_temp_day_c": 28.0}}))
    ids = iter(f"ANO-{i}" for i in range(1, 10))
    out = []
    for day in range(1, 4):
        out += mon.check([Reading(day=day, room_id="R1", variable="air_temp_day_c", value=24.0, sensor_id="x"),
                          Reading(day=day, room_id="R2", variable="air_temp_day_c", value=28.0, sensor_id="y")],
                         lambda: next(ids))
    assert out == []                    # R2를 대조 설정값 24로 보지 않는다


def test_monitor_flags_a_room_away_from_its_own_setpoint():
    mon = Monitor(_two_room_plan({"S2": {"air_temp_day_c": 28.0}}))
    ids = iter(f"ANO-{i}" for i in range(1, 10))
    out = []
    for day in range(1, 4):
        out += mon.check([Reading(day=day, room_id="R2", variable="air_temp_day_c", value=24.0, sensor_id="y")],
                         lambda: next(ids))
    assert [a.scope for a in out] == ["R2"] and out[0].setpoint == 28.0


# ------------------------------------------------------------------ 전체 흐름과 D 거부

@pytest.fixture
def paired_c(confirmed):
    fill_sheet(confirmed.propose_round1(PAIRED), "APPROVED", "sim")
    confirmed.apply_review("DESIGN", 2)
    return confirmed


def test_paired_design_writes_runs_and_setpoints(paired_c):
    design = paired_c.design
    n = len(design.conditions)
    assert design.round1_input.layout == "PAIRED_SCREEN" and n >= 1
    assert len(design.runs) == paired_run_count(n)
    assert any(t.startswith("짝 설계(PAIRED_SCREEN)") for t in design.trace)
    for run in design.runs:
        plan = paired_c.run_plan(run.run_no)
        treated = {s for s, a in run.shelf_arms.items() if a != CONTROL_ARM}
        assert set(plan.shelf_setpoints) == treated
        assert plan.run_label.startswith(f"1차수 작기 {run.run_no}: ")


def test_paired_cultivate_analyze_uses_pooled_control(paired_c):
    st = paired_c
    for run in st.design.runs:
        _cultivate(st, st.run_scope(run.run_no), 100 + run.run_no)
    fill_sheet(st.analyze_round1(), "APPROVED", "sim")
    rep = json.loads(st._p("round1_report.json").read_text(encoding="utf-8"))
    assert rep["method_trace"][0].startswith("효과: 식물 단위 log, 처리 트레이 대 합친 기준 자료")
    assert not any("보정" in w or "경고" in w for w in rep["warnings"])
    for res in rep["results"]:
        assert res["control_sources"][0] == "0차수 S1 대조 식물 12개"
        assert res["control_sources"][1] == "0차수 S2 대조 식물 12개"
        assert any(s.startswith("작기 1 ") for s in res["control_sources"])
    st.apply_review("INTERPRETATION", 1)
    assert st.approved("INTERPRETATION", 1)


def test_next_round_enters_the_new_path_for_a_paired_design(paired_c):
    """C 짝 배치면 D는 새 경로(PAIRED_COMBO)로 들어간다(예전의 거부 대신). 여기서는 C 작기 전이라 새 경로 게이트가
    멈추게 하는 것을 본다: D 입력 없음 → 새 경로의 입력 요구, D 입력 있음 → 새 경로 G0-1(INTERPRETATION v1 필요)."""
    from herb_ai.stage_d.pipeline import StageD
    from tests.test_stage_d import DIN, _client
    d = StageD(paired_c.dir, paired_c.dir.parent / "c", _client(), actor="SIMULATED")
    assert d._paired()
    with pytest.raises(StageError, match="NEXT_ROUND v2에는 D 입력"):
        d.next_round()
    with pytest.raises(StageError, match="INTERPRETATION"):
        d.next_round(DIN)
    with pytest.raises(StageError, match="REFERENCE_SAMPLE"):
        d.next_round({**DIN, "intensity_reference": "REFERENCE_SAMPLE"})
    assert not d._p("d/round2/next_round.json").exists()
