"""C 단계(1차수: 대표 논문 조건 재현) 시험. 모의 모드 + 가상 재배 시설."""
import json
import math

import numpy as np
import pytest
from pydantic import ValidationError

from herb_ai.domain.literature import Certainty, DataLayer, EvidenceBundle, EvidenceCell, ExperimentAssessment, QuoteStatus
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import Round0Input, Round0Plan, Setpoints
from herb_ai.domain.round1 import FactorCandidate, FactorVariable, Round1Input
from herb_ai.knowledge.catalogs import DATA_DIR, load_catalog
from herb_ai.knowledge.criteria import EvidenceTable
from herb_ai.llm.grounding import check_agent2, check_judgments
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.llm.schemas import Agent2Draft, JudgmentDraft, complete_draft
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_c.analysis import desirability, fit_treatment, t_quantile
from herb_ai.core.hashing import content_hash
from herb_ai.stage_b.design import make_plan
from herb_ai.stage_b.monitor import Monitor, propose_correction
from herb_ai.stage_c.pipeline import RunScope, StageC
from herb_ai.stage_c.select import crossover_runs, select_conditions
from tests.fixtures.stage_a import papers as F
from tests.test_stage_a_e2e import run_to_evidence
from tests.test_stage_b import CROP, INPUT, _version
from virtual_farm.lab import VirtualLab

CAT = load_catalog("basil-screening-2.2")
R1 = json.loads((DATA_DIR / "templates" / f"round1.{CROP}.json").read_text(encoding="utf-8"))
R1 = {**R1, "layout": "CROSSOVER", "max_runs": 4}   # 옛 교차 설계 시험(새 기본은 PAIRED_SCREEN)
FORM = PurposeForm.model_validate(F.FORM)
SP = Setpoints.model_validate(INPUT["setpoints"])


# ------------------------------------------------------------------ 단위 시험

def _cell(cid, factor, level, group, dist=0):
    return EvidenceCell(cell_id=cid, experiment_id=f"{group}#E1", group_id=group, factor=factor, outcome="linalool",
                        treatment_level=level, control_level="0", level_range=None, level_unit=None,
                        layer=DataLayer.NUMERIC, lnrr=0.2, var=0.01, direction="UP", distance=dist,
                        quote_status=QuoteStatus.VERIFIED, answer_refs=[])


def _bundle(bid, factor, cells, lnrr=0.2, cert="HIGH"):
    return EvidenceBundle(bundle_id=bid, factor=factor, outcome="linalool@DW", chemotype="리날룰형", outcome_definition="x",
                          stage="s", cell_ids=[c.cell_id for c in cells], experiment_ids=[c.experiment_id for c in cells],
                          group_ids=[c.group_id for c in cells], pooled_lnrr=lnrr, pooled_ci95=(0.1, 0.3),
                          direction="UP", certainty=Certainty(cert), certainty_trace=[], distances={})


def _table():
    cells = [_cell("c1", "LIGHT_QUALITY", "30", "G1"), _cell("c2", "LIGHT_QUALITY", "40", "G2"),
             _cell("c3", "EC_NUTRIENT_CONC", "2.2", "G1"), _cell("c4", "EC_NUTRIENT_CONC", "2.4", "G3"),
             _cell("c5", "LIGHT_INTENSITY", "300", "G1"), _cell("c6", "LIGHT_INTENSITY", "350", "G2"),
             _cell("c7", "TEMPERATURE", "28", "G1"), _cell("c8", "TEMPERATURE", "30", "G2"),
             _cell("c9", "PHOTOPERIOD", "20", "G1"), _cell("c10", "PHOTOPERIOD", "22", "G1")]
    by = {c.cell_id: c for c in cells}
    bundles = [_bundle("B1", "LIGHT_QUALITY", [by["c1"], by["c2"]], 0.25),
               _bundle("B2", "EC_NUTRIENT_CONC", [by["c3"], by["c4"]], 0.15),
               _bundle("B3", "LIGHT_INTENSITY", [by["c5"], by["c6"]], 0.10),
               _bundle("B4", "TEMPERATURE", [by["c7"], by["c8"]], 0.30),
               _bundle("B5", "PHOTOPERIOD", [by["c9"], by["c10"]], 0.30)]
    a = {f"G{i}#E1": ExperimentAssessment(experiment_id=f"G{i}#E1", study_type="TREATMENT",
                                          layer=DataLayer.NUMERIC, chemotype="리날룰형", species_class="REFERENCE",
                                          risk_by_question={}, risk="LOW", risk_trace=[], transfer_weight=1.0,
                                          stage="s") for i in (1, 2, 3)}
    return EvidenceTable(assessments=a, cells=cells, bundles=bundles)


def _cands():
    return [FactorCandidate(candidate_id=f"FC{i}", factor_code=f, direction="INCREASE", bundle_ids=[b],
                            rationale="r") for i, (f, b) in enumerate(
        [("LIGHT_QUALITY", "B1"), ("EC_NUTRIENT_CONC", "B2"), ("LIGHT_INTENSITY", "B3"), ("TEMPERATURE", "B4"),
         ("PHOTOPERIOD", "B5"), ("UV", "B1")])]


def test_select_filters_ranks_and_caps():
    conds, rejected = select_conditions(_cands(), _table(), CAT, FORM, SP, None, Round1Input.model_validate(R1))
    # 목표 간극이 없으면 점수가 같아 확실성 → 연구 그룹 수 → 요인 이름 순
    assert [c.factor_code for c in conds] == ["EC_NUTRIENT_CONC", "LIGHT_INTENSITY"]
    reasons = {r.get("factor"): r["reason"] for r in rejected}
    assert "방 단위" in reasons["TEMPERATURE"]
    assert "연구 그룹 1곳" in reasons["PHOTOPERIOD"]
    assert "factor_map" in reasons["UV"]
    assert any("작기 상한 초과" in r["reason"] for r in rejected)        # 3개 통과, 2개만 시험
    assert [c.condition_id for c in conds] == ["C1", "C2"]
    assert conds[0].treatment_value == pytest.approx(2.3)          # 중앙값, 범위 안


def test_select_clips_to_lab_range():
    inp = Round1Input.model_validate({**R1, "max_runs": 6})
    conds, _ = select_conditions(_cands(), _table(), CAT, FORM, SP, None, inp)
    li = next(c for c in conds if c.factor_code == "LIGHT_INTENSITY")
    assert li.treatment_value == 325.0
    lq = next(c for c in conds if c.factor_code == "LIGHT_QUALITY")
    assert lq.treatment_value == pytest.approx((30 / 280 + 40 / 290) / 2, rel=1e-4)   # µmol → 비율(연구실 PPFD 250) 뒤 중앙값


def test_factor_missed_by_agent1_still_considered():
    only_uv = [FactorCandidate(candidate_id="FC0", factor_code="UV", direction="INCREASE", bundle_ids=["B1"],
                               rationale="r")]
    conds, rejected = select_conditions(only_uv, _table(), CAT, FORM, SP, None, Round1Input.model_validate(R1))
    assert len(conds) == 2 and all("BASE" in c.trace[0] for c in conds)
    assert any(r.get("factor") == "UV" for r in rejected)


def test_crossover_alternates_shelves():
    inp = Round1Input.model_validate(R1)
    conds, _ = select_conditions(_cands(), _table(), CAT, FORM, SP, None, inp)
    runs = crossover_runs(conds, ["S1", "S2"], inp)
    assert len(runs) == 4
    for k in (0, 2):
        assert runs[k].condition_id == runs[k + 1].condition_id
        assert runs[k].treatment_shelf == runs[k + 1].control_shelf


def test_fit_and_stats_helpers():
    assert t_quantile(0.975, 20) == pytest.approx(2.086, abs=0.003)
    assert t_quantile(0.975, 5) == pytest.approx(2.571, abs=0.03)
    rng = np.random.default_rng(1)
    rows = []
    for R in (0, 1):
        for S in (0, 1):
            T = S ^ R
            for _ in range(8):
                rows.append({"y": 0.3 * T + 0.1 * S - 0.05 * R + rng.normal(0, 0.05), "T": T, "S": S, "R": R})
    b, ci, n, df = fit_treatment(rows)
    assert n == 32 and df == 28 and ci[0] < 0.3 < ci[1] and ci[0] > 0
    assert fit_treatment([{"y": 1.0, "T": 0, "S": 0, "R": 0}] * 10)[0] is None     # 모두 같은 값
    inp = Round1Input.model_validate(R1)
    assert desirability(1.0, 1.0, 30.0, 50.0, FORM, inp) == 0.0                     # 수량 하한 미달
    assert 0 < desirability(1.0, 1.0, 55.0, 50.0, FORM, inp) < 1


def test_agent2_and_judgment_validation():
    conds = {"C1": {"unit": "ratio", "lo": 0.0, "hi": 0.3, "treatment_value": 0.12}}
    d = Agent2Draft.model_validate(complete_draft({"modifications": [
        {"condition_id": "C1", "value": 0.5, "unit": "ratio", "evidence_ids": ["B1"], "rationale": "x"},
        {"condition_id": "C1", "value": 0.2, "unit": "ratio", "evidence_ids": [], "rationale": "x"},
        {"condition_id": "C1", "value": 0.2, "unit": "umol", "evidence_ids": ["B1"], "rationale": "x"},
        {"condition_id": "C1", "value": 0.2, "unit": "ratio", "evidence_ids": ["B1"], "rationale": "x"}],
        "expected": [{"condition_id": "C1", "outcome": "linalool", "direction": "UP", "magnitude_pct": 10,
                      "evidence_ids": ["B1"], "rationale": "x"},
                     {"condition_id": "C1", "outcome": "zzz", "direction": "UP", "magnitude_pct": None,
                      "evidence_ids": [], "rationale": "x"}]}))
    mods, exps, removed = check_agent2(d, conds, {"B1"}, {"linalool", "FRESH_WEIGHT"})
    assert len(mods) == 1 and mods[0].value == 0.2 and len(exps) == 1
    assert {r for _, r in removed} == {"OUT_OF_RANGE_SETPOINT", "UNGROUNDED_SETPOINT", "UNIT_MISMATCH",
                                       "UNKNOWN_OUTCOME"}
    j = JudgmentDraft.model_validate({"records": [
        {"condition_id": "C1", "judgment": "NEGATIVE", "evidence": ["EFF:C1:linalool"], "counter_evidence": [],
         "feedback_to_agent2": "REVERT", "statement": "반대 근거 없음.", "cited_numbers": []},
        {"condition_id": "C1", "judgment": "POSITIVE", "evidence": ["EFF:C1:linalool"], "counter_evidence": [],
         "feedback_to_agent2": "KEEP", "statement": "효과가 11.9%였다. 반대 근거 없음.", "cited_numbers": []},
        {"condition_id": "C1", "judgment": "POSITIVE", "evidence": ["EFF:C1:linalool"], "counter_evidence": [],
         "feedback_to_agent2": "KEEP", "statement": "효과가 11.9%였다. 반대 근거 없음.", "cited_numbers": ["N:y"]},
        {"condition_id": "C1", "judgment": "POSITIVE", "evidence": ["EFF:C1:linalool"], "counter_evidence": [],
         "feedback_to_agent2": "KEEP", "statement": "효과가 11.9%였다. 반대 근거 없음.", "cited_numbers": ["N:x"]}]})
    kept, removed = check_judgments(j, {"C1": "POSITIVE"}, {"EFF:C1:linalool"}, {"N:x": 11.9, "N:z": 12.5})
    # 표에 있는 값이라도 인용하지 않은 숫자는 버린다(B 단계 검수와 같은 규칙)
    assert [r for _, r in removed] == ["JUDGMENT_MISMATCH", "NUMBER_NOT_IN_TABLE", "UNKNOWN_NUMBER_ID"]
    assert len(kept) == 1 and kept[0].cited_numbers == ["N:x"]


def test_tank_factor_needs_separate_tanks():
    inp = Round1Input.model_validate({**R1, "tank_per_shelf": False, "max_runs": 8})
    conds, rejected = select_conditions(_cands(), _table(), CAT, FORM, SP, None, inp)
    assert "EC_NUTRIENT_CONC" not in [c.factor_code for c in conds]
    assert any("양액 탱크" in r["reason"] for r in rejected if r.get("factor") == "EC_NUTRIENT_CONC")


def test_factor_map_and_shelf_setpoints_are_checked():
    with pytest.raises(ValidationError):
        FactorVariable(factor_code="UV", setpoint_key="uv_dose", granularity="shelf")
    plan = make_plan("P", FORM, Round0Input.model_validate(INPUT))
    for bad in ({"S9": {"ec_ms_cm": 2.0}}, {"S1": {"uv": 1.0}}, {"S1": {"ph": float("nan")}}, {"S1": {}}):
        with pytest.raises(ValueError):
            Round0Plan.model_validate({**plan.model_dump(), "shelf_setpoints": bad})


def test_tank_per_shelf_monitors_and_corrects_each_shelf():
    inp = Round0Input.model_validate({**INPUT, "layout": {**INPUT["layout"], "tank_per_shelf": True}})
    plan = make_plan("P", FORM, inp)
    plan = Round0Plan.model_validate({**plan.model_dump(), "shelf_setpoints": {"S2": {"ec_ms_cm": 2.0}}})
    lab = VirtualLab(CROP, 7, [dict(kind="EC_DRIFT", start_day=1, delta=1.0)])
    lab.start(plan)
    readings = lab.step_day()
    ec = {r.shelf_id: r.value for r in readings if r.variable == "ec_ms_cm"}
    assert set(ec) == {"S1", "S2"}                                     # 방 단위 EC 측정값은 없다
    assert ec["S2"] == pytest.approx(3.0, abs=0.2) and ec["S1"] == pytest.approx(2.6, abs=0.2)
    anomalies = Monitor(plan).check(readings, iter(["A1", "A2"]).__next__)
    assert {a.scope: a.setpoint for a in anomalies} == {"S1": 1.6, "S2": 2.0}   # 처리 선반은 그 선반 설정값
    s2 = next(a for a in anomalies if a.scope == "S2")
    prop = propose_correction(s2, "COR-0001")
    assert prop.restore_to == 2.0
    lab.apply_correction(prop)
    assert lab.state["resolved"] == ["0@S2"]                           # 처리 선반 탱크만 고친다
    ec = {r.shelf_id: r.value for r in lab.step_day() if r.variable == "ec_ms_cm"}
    assert ec["S2"] == pytest.approx(2.02, abs=0.15) and ec["S1"] > 2.3


# ------------------------------------------------------------------ 종단 시험

def _cultivate(st, scope, seed, faults=()):
    """한 작기를 끝까지 돌리고 잠근다. 검수 반영은 프로젝트(st)에서 해 작기 찾기도 함께 시험한다."""
    c_run = isinstance(scope, RunScope)
    lab = VirtualLab(CROP, seed, list(faults), scope._p(scope._r("vf.json")), facility_seed=7 if c_run else None,
                     anchor_setpoints=dict(INPUT["setpoints"]) if c_run else None)
    scope.start_cultivation(lab)
    r = scope.run_days(lab)
    versions = []
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", "sim")
        versions.append(_version(r["sheet"]))
        st.apply_review("OPERATION_EVENT", versions[-1])
        r = scope.run_days(lab)
    scope.harvest(lab)
    sheet = scope.lock_data()
    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("DATA_LOCK", _version(sheet))
    return versions


def _files(st, names):
    return {n: content_hash(st._p(n).read_text(encoding="utf-8")) for n in names}


ROUND0_FILES = ["cultivation.json", "readings.jsonl", "data/harvest.csv", "data/gcms.csv", "data/lock_bundle.json",
                "round0_plan.json", "controller_config.json"]


@pytest.fixture
def stage_c(tmp_path):
    st = StageC(tmp_path / "p", tmp_path / "c", MockLLMClient(F.registry()), actor="SIMULATED")
    sh = run_to_evidence(st)
    fill_sheet(sh, "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    fill_sheet(st.feasibility_stage2(), "APPROVED", "sim", "미룸", override_feasibility=True)
    st.apply_review("TARGET", 2)
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim"); st.apply_review("DESIGN", 1)
    _cultivate(st, st, 7, [dict(kind="HVAC_FAILURE", start_day=5, delta=4.0)])
    return st


@pytest.fixture
def confirmed(stage_c):
    fill_sheet(stage_c.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    stage_c.apply_review("TARGET", 3)
    return stage_c


@pytest.fixture
def designed_c(confirmed):
    fill_sheet(confirmed.propose_round1(R1), "APPROVED", "sim")
    confirmed.apply_review("DESIGN", 2)
    return confirmed


def test_stage_c_full_flow(stage_c):
    st = stage_c
    fill_sheet(st.analyze(), "APPROVED", "sim", "목표 조정", cultivar_decision="ADJUST_TARGET")
    st.apply_review("TARGET", 3)
    with pytest.raises(StageError, match="ADJUST_TARGET"):
        st.propose_round1(R1)                         # 품종 확정이 아니면 1차수 안 함
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    before = _files(st, ROUND0_FILES)

    sheet = st.propose_round1(R1)
    d = st.design
    assert d.round1_input == Round1Input.model_validate(R1)
    assert [c.factor_code for c in d.conditions] == ["LIGHT_QUALITY"]       # UV는 설정값 없음, 1개만 통과
    assert len(d.runs) == 2 and d.runs[0].treatment_shelf == d.runs[1].control_shelf
    assert {e.source for e in d.expected} == {"DETERMINISTIC", "AGENT2"}
    with pytest.raises(StageError):
        st.run_plan(1)                                 # DESIGN v2 승인 전
    with pytest.raises(StageError):
        st.run_scope(1).start_cultivation(VirtualLab(CROP, 1))
    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("DESIGN", 2)
    for run in d.runs:
        scope = st.run_scope(run.run_no)
        assert scope.plan.shelf_setpoints == {run.treatment_shelf: {"far_red_ratio": d.conditions[0].treatment_value}}
        assert scope.plan.layout.tank_per_shelf is True
        _cultivate(st, scope, 100 + run.run_no)
        cfg = json.loads(st._p(f"{run.run_dir}controller_config.json").read_text(encoding="utf-8"))
        assert cfg["export_only"] is True and cfg["shelf_setpoints"] == scope.plan.shelf_setpoints
        assert st._p(f"{run.run_dir}data/harvest.csv").is_file()

    # 0차수 파일과 B 단계 승인은 1차수 작기 뒤에도 그대로다
    assert _files(st, ROUND0_FILES) == before
    s = st.status()
    assert s["DESIGN"] and s["DATA_LOCK"] and s["TARGET_v3"] and s["DESIGN_v2"]
    assert st.data_lock().version == 1
    assert [st.run_scope(k).data_lock().version for k in (1, 2)] == [2, 3]
    assert all(v["locked"] for v in s["10_runs"].values())

    sheet = st.analyze_round1()
    rep = json.loads(st._p("round1_report.json").read_text(encoding="utf-8"))
    assert rep["data_lock_ids"] == ["LOCK-000002@v2", "LOCK-000003@v3"]
    res = rep["results"][0]
    eff = {e["outcome"]: e for e in res["effects"]}
    assert eff["linalool"]["reproduction"] == "REPRODUCED" and eff["FRESH_WEIGHT"]["reproduction"] == "REPRODUCED"
    assert eff["estragole"]["lnrr"] is None                               # 전부 미검출 → 추정 안 함
    assert res["judgment"] == "POSITIVE"
    assert all(x["result"] == "DIRECTION_HIT" for x in res["expected_scoring"])
    j = json.loads(st._p("round1_judgments.json").read_text(encoding="utf-8"))
    assert j["status"] == "VALIDATED" and j["records"][0]["judgment"] == "POSITIVE"

    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("INTERPRETATION", 1)
    sheet = st.update_evidence()
    layer = json.loads(sheet.read_text(encoding="utf-8"))["summary"]["lab_layer"]
    assert {x["reproduction"] for x in layer} == {"REPRODUCED"}
    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 2)
    db2 = json.loads(st.save_evidence_db_v2().read_text(encoding="utf-8"))
    assert db2["version"] == 2 and db2["lab_layer"] and st.approved_db_v2() == db2
    assert json.loads(st._p("evidence_db.json").read_text(encoding="utf-8")).get("version") is None   # v1 보존
    assert st._approved_db()["approval"]["version"] == 1                  # A 단계 근거 DB 확인은 그대로
    s = st.status()
    assert s["EVIDENCE_TABLE"] and s["evidence_db"] and s["EVIDENCE_TABLE_v2"] and s["evidence_db_v2"]

    db2["lab_layer"] = []
    st._write("evidence_db.v2.json", db2)
    with pytest.raises(StageError):
        st.approved_db_v2()


def test_agent2_modification_needs_researcher_choice(confirmed):
    st = confirmed
    st.client.register("propose_modification", "round1:agent2", {
        "modifications": [{"condition_id": "C1", "value": 0.2, "unit": "ratio", "evidence_ids": ["BND-0002"],
                           "rationale": "문헌 상단 수준에 가깝게"}], "expected": []})
    sheet = st.propose_round1(R1)
    d = st.design
    assert len(d.modifications) == 1 and d.conditions[0].treatment_value != 0.2      # 기본은 미채택
    for bad in ([{"modification_id": "MOD-001", "reason": ""}], [{"modification_id": "MOD-999", "reason": "x"}]):
        fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "수정안 채택", edits={"accept_modifications": bad})
        with pytest.raises(StageError):
            st.apply_review("DESIGN", 2)
    assert st.approved("DESIGN", 2) is None and st.design == d
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "수정안 채택",
               edits={"accept_modifications": [{"modification_id": "MOD-001", "reason": "효과 크기 확인"}]})
    st.apply_review("DESIGN", 2)
    d = st.design
    assert d.conditions[0].treatment_value == 0.2 and d.accepted_modifications == ["MOD-001"]
    assert st.approved("DESIGN", 2) is not None
    assert st.run_scope(1).plan.shelf_setpoints[d.runs[0].treatment_shelf]["far_red_ratio"] == 0.2


def test_changed_design_blocks_runs(designed_c):
    st = designed_c
    raw = json.loads(st._p("round1_design.json").read_text(encoding="utf-8"))
    raw["conditions"][0]["treatment_value"] = 0.29
    st._write("round1_design.json", raw)
    assert st.approved("DESIGN", 2) is None
    with pytest.raises(StageError):
        st.run_scope(1).start_cultivation(VirtualLab(CROP, 1))
    assert not st._p("c/run1/cultivation.json").exists()


def test_changed_target_blocks_round1(designed_c):
    st = designed_c
    st.submit_form(dict(F.FORM, yield_floor_g_per_plant=55))   # 목적이 바뀌면 앞 승인 사슬 전체가 무효
    assert st.approved("DESIGN", 2) is None
    with pytest.raises(StageError):
        st.run_plan(1)


def test_design_frozen_after_run_starts(designed_c):
    st = designed_c
    scope = st.run_scope(1)
    lab = VirtualLab(CROP, 101, [], scope._p(scope._r("vf.json")), facility_seed=7)
    scope.start_cultivation(lab)
    scope.run_days(lab, 1)
    with pytest.raises(StageError, match="작기를 시작한 뒤"):
        st.propose_round1(R1)
    fill_sheet(st.sheet_path("DESIGN", 2), "APPROVED", "sim")
    with pytest.raises(StageError, match="다시 승인할 수 없다"):
        st.apply_review("DESIGN", 2)
    assert st.approved("DESIGN", 2) is not None


def test_event_and_lock_numbers_are_separate_per_run(designed_c):
    st = designed_c
    hvac = [dict(kind="HVAC_FAILURE", start_day=3, delta=4.0)]
    assert _cultivate(st, st.run_scope(1), 101, hvac) == [101]
    assert _cultivate(st, st.run_scope(2), 102, hvac) == [201]
    assert isinstance(st.review_owner("OPERATION_EVENT", 201), RunScope)
    assert st.review_owner("OPERATION_EVENT", 1) is st and st.review_owner("DATA_LOCK", 1) is st
    assert st.review_owner("DATA_LOCK", 3).crossover.run_no == 2
    events = [e["version"] for e in st._cult()["events"]]
    assert events == [1]                                              # 0차수 기록은 그대로
    assert [e["version"] for e in st.run_scope(1)._cult()["events"]] == [101]
    with pytest.raises(StageError, match="이상 사건 번호"):
        st.run_scope(1)._check_sheet("OPERATION_EVENT", 201, {})
    assert st.approved("TARGET", 3) is not None and st.data_lock().version == 1


def test_interpretation_follows_report_and_locks(designed_c):
    st = designed_c
    for run in st.design.runs:
        _cultivate(st, st.run_scope(run.run_no), 100 + run.run_no)
    fill_sheet(st.analyze_round1(), "APPROVED", "sim")
    st.apply_review("INTERPRETATION", 1)
    assert st.approved("INTERPRETATION", 1)
    report = st._p("round1_report.json").read_text(encoding="utf-8")
    st._p("round1_report.json").write_text(report.replace('"POSITIVE"', '"NEGATIVE"', 1), encoding="utf-8")
    assert st.approved("INTERPRETATION", 1) is None
    with pytest.raises(StageError):
        st.update_evidence()
    st._p("round1_report.json").write_text(report, encoding="utf-8")
    assert st.approved("INTERPRETATION", 1)
    # 작기를 다시 잠그면(새 잠금 승인) 해석 승인은 무효가 된다
    scope = st.run_scope(2)
    sheet = scope.lock_data()
    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("DATA_LOCK", _version(sheet))
    assert st.approved("INTERPRETATION", 1) is None
    # 수정 항목이 있는 해석 검수는 받지 않는다
    fill_sheet(st.analyze_round1(), "APPROVED_WITH_EDITS", "sim", "고침", edits={"x": [{"reason": "r"}]})
    with pytest.raises(StageError):
        st.apply_review("INTERPRETATION", 1)
