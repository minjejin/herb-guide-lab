"""C 단계(1차수: 대표 논문 조건 재현) 시험. 모의 모드 + 가상 재배 시설."""
import json
import math

import numpy as np
import pytest

from herb_ai.domain.literature import Certainty, DataLayer, EvidenceBundle, EvidenceCell, ExperimentAssessment, QuoteStatus
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import Setpoints
from herb_ai.domain.round1 import FactorCandidate, Round1Input
from herb_ai.knowledge.catalogs import DATA_DIR, load_catalog
from herb_ai.knowledge.criteria import EvidenceTable
from herb_ai.llm.grounding import check_agent2, check_judgments
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.llm.schemas import Agent2Draft, JudgmentDraft, complete_draft
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_c.analysis import desirability, fit_treatment, t_quantile
from herb_ai.stage_c.pipeline import StageC
from herb_ai.stage_c.select import crossover_runs, select_conditions
from tests.fixtures.stage_a import papers as F
from tests.test_stage_a_e2e import run_to_evidence
from tests.test_stage_b import CROP, INPUT, _version
from virtual_farm.lab import VirtualLab

CAT = load_catalog("basil-screening-2.2")
R1 = json.loads((DATA_DIR / "templates" / f"round1.{CROP}.json").read_text(encoding="utf-8"))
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
         "feedback_to_agent2": "REVERT", "statement": "반대 근거 없음."},
        {"condition_id": "C1", "judgment": "POSITIVE", "evidence": ["EFF:C1:linalool"], "counter_evidence": [],
         "feedback_to_agent2": "KEEP", "statement": "효과가 12.5%였다. 반대 근거 없음."}]})
    kept, removed = check_judgments(j, {"C1": "POSITIVE"}, {"EFF:C1:linalool"}, {"N:x": 11.9})
    assert not kept and dict(removed)["C1"] in ("JUDGMENT_MISMATCH", "NUMBER_NOT_IN_TABLE")
    assert [r for _, r in removed] == ["JUDGMENT_MISMATCH", "NUMBER_NOT_IN_TABLE"]


# ------------------------------------------------------------------ 종단 시험

def _cultivate(st, seed):
    lab = VirtualLab(CROP, seed, [], st._p(st._r("vf.json")), facility_seed=7, anchor_setpoints=dict(INPUT["setpoints"]))
    st.start_cultivation(lab)
    r = st.run_days(lab)
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", "sim"); st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
        r = st.run_days(lab)
    st.harvest(lab)
    fill_sheet(st.lock_data(), "APPROVED", "sim")
    st.apply_review("DATA_LOCK", st.lock_version())


@pytest.fixture
def stage_c(tmp_path):
    reg = F.registry()
    st = StageC(tmp_path / "p", tmp_path / "c", MockLLMClient(reg), actor="SIMULATED")
    sh = run_to_evidence(st)
    fill_sheet(sh, "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    fill_sheet(st.feasibility_stage2(), "APPROVED", "sim", "미룸", override_feasibility=True)
    st.apply_review("TARGET", 2)
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim"); st.apply_review("DESIGN", 1)
    _cultivate(st, 7)
    return st


def test_stage_c_full_flow(stage_c):
    st = stage_c
    sheet3 = st.analyze()
    fill_sheet(sheet3, "APPROVED", "sim", "목표 조정", cultivar_decision="ADJUST_TARGET")
    st.apply_review("TARGET", 3)
    with pytest.raises(StageError, match="ADJUST_TARGET"):
        st.propose_round1(R1)                         # 품종 확정이 아니면 1차수 안 함
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)

    sheet = st.propose_round1(R1)
    d = st.design
    assert [c.factor_code for c in d.conditions] == ["LIGHT_QUALITY"]       # UV는 설정값 없음, 1개만 통과
    assert len(d.runs) == 2 and d.runs[0].treatment_shelf == d.runs[1].control_shelf
    assert {e.source for e in d.expected} == {"DETERMINISTIC", "AGENT2"}
    with pytest.raises(StageError):
        st.use_run(1)                                  # DESIGN v2 승인 전
    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("DESIGN", 2)
    for run in d.runs:
        st.use_run(run.run_no)
        plan = st.plan
        assert plan.shelf_setpoints == {run.treatment_shelf: {"far_red_ratio": d.conditions[0].treatment_value}}
        _cultivate(st, 100 + run.run_no)
    st.run = ""

    sheet = st.analyze_round1()
    rep = json.loads(st._p("round1_report.json").read_text(encoding="utf-8"))
    res = rep["results"][0]
    eff = {e["outcome"]: e for e in res["effects"]}
    assert eff["linalool"]["reproduction"] == "REPRODUCED" and eff["FRESH_WEIGHT"]["reproduction"] == "REPRODUCED"
    assert eff["estragole"]["lnrr"] is None                               # 전부 미검출 → 추정 안 함
    assert res["judgment"] == "POSITIVE"
    assert all(s["result"] == "DIRECTION_HIT" for s in res["expected_scoring"])
    j = json.loads(st._p("round1_judgments.json").read_text(encoding="utf-8"))
    assert j["status"] == "VALIDATED" and j["records"][0]["judgment"] == "POSITIVE"

    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("INTERPRETATION", 1)
    sheet = st.update_evidence()
    layer = json.loads(sheet.read_text(encoding="utf-8"))["summary"]["lab_layer"]
    assert {x["reproduction"] for x in layer} == {"REPRODUCED"}
    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 2)
    db2 = json.loads(st.save_evidence_db_v2().read_text(encoding="utf-8"))
    assert db2["version"] == 2 and db2["lab_layer"]
    assert json.loads(st._p("evidence_db.json").read_text(encoding="utf-8")).get("version") is None   # v1 보존


def test_agent2_modification_needs_researcher_choice(stage_c):
    st = stage_c
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    st.client.register("propose_modification", "round1:agent2", {
        "modifications": [{"condition_id": "C1", "value": 0.2, "unit": "ratio", "evidence_ids": ["BND-0002"],
                           "rationale": "문헌 상단 수준에 가깝게"}], "expected": []})
    sheet = st.propose_round1(R1)
    d = st.design
    assert len(d.modifications) == 1 and d.conditions[0].treatment_value != 0.2      # 기본은 미채택
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "수정안 채택",
               edits={"accept_modifications": [{"modification_id": "MOD-001", "reason": "효과 크기 확인"}]})
    st.apply_review("DESIGN", 2)
    d = st.design
    assert d.conditions[0].treatment_value == 0.2 and d.accepted_modifications == ["MOD-001"]
    st.use_run(1)
    assert st.plan.shelf_setpoints[d.runs[0].treatment_shelf]["far_red_ratio"] == 0.2
