"""D 단계 종단 시험(설계 docs/decisions/stage_d_design.md 12.7절 16·17·21번과 23번 일부).

모의 LLM, SIMULATED 연구원, 가상 재배 시설(정답 변형 V1, 모두 가정값). 시드는 모두 고정이라 경로가 결정론이다.
- 16: 예시 목적 양식 그대로 → G0-5 실패 → NEXT_ROUND v2 권고 ADJUST_TARGET, CONTINUE·FINALIZE 거부, STOP 승인 → 중단 보고
- 17: 도달 가능 시험 양식(tests/fixtures/stage_d_forms.py) + V1 → 소급 판정(PROVISIONAL) → DESIGN v3 → 작기 3·4·5
      → INTERPRETATION v2 → NEXT_ROUND v3(CONFIRM_ROUND) → DESIGN v4 → 작기 6·7 → INTERPRETATION v3
      → NEXT_ROUND v4(FINALIZE) → handoff
- 21: C 판정에 POSITIVE가 없으면 NEXT_ROUND v2 권고 STOP(NO_CONFIRMED_FACTOR), 허용 옵션은 STOP·ADJUST_TARGET뿐
프로젝트는 모듈 범위 고정 장치로 한 번 만들고 시험마다 복사해 쓴다(시간 절약).
"""
import json
import shutil
import time

import pytest

from herb_ai.core.hashing import content_hash
from herb_ai.domain.round1 import ConditionResult
from herb_ai.domain.round_d import (
    AROMA_DISTANCE, DESIRABILITY, FRESH_WEIGHT, INTENSITY, HandoffE, NextRoundProposal, RoundDesign, RoundReport,
    StageDInput, SurrogateSnapshot, TreatmentRecord,
)
from herb_ai.knowledge.catalogs import DATA_DIR
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_c import pipeline as c_pipeline
from herb_ai.stage_d.pipeline import CRunScope, DRunScope, StageD
from tests.fixtures.stage_a import papers as F
from tests.fixtures.stage_d_forms import REACHABLE_FORM
from tests.test_stage_a_e2e import _setup_sources
from tests.test_stage_b import CROP, INPUT, _version
from virtual_farm.lab import VirtualLab

R1 = json.loads((DATA_DIR / "templates" / f"round1.{CROP}.json").read_text(encoding="utf-8"))
R1 = {**R1, "layout": "CROSSOVER", "max_runs": 4}   # 옛 교차 설계 시험(새 기본은 PAIRED_SCREEN)
D_TEMPLATE = DATA_DIR / "templates" / f"stage_d.{CROP}.json"
DIN = json.loads(D_TEMPLATE.read_text(encoding="utf-8"))
VARIANT = "V1"                 # 가상 시설 정답 변형(가정값). C와 D 작기가 같은 정답을 쓴다
C_SEEDS = (601, 602)           # C 작기 가상 시설 시드(시험 고정)
D_SEED_BASE = 500              # D 작기 n의 가상 시설 시드 = 500 + 101·n(시험 고정)
LIGHT_FAULT = [dict(kind="LIGHT_DIM", start_day=3, delta=-0.3)]   # 감시 이상만 만들고 수확 자료는 바꾸지 않는다
ROUND0_FILES = ["cultivation.json", "readings.jsonl", "data/harvest.csv", "data/gcms.csv", "data/lock_bundle.json",
                "round0_plan.json", "controller_config.json"]
C_FILES = ["round1_design.json", "round1_report.json", "round1_judgments.json", "evidence_table.v2.json",
           "evidence_db.v2.json"] + [f"c/run{n}/{x}" for n in (1, 2) for x in (
               "cultivation.json", "data/harvest.csv", "data/gcms.csv", "data/lock_bundle.json", "round0_plan.json")]
ABC_APPROVALS = [("REQUIREMENTS", 1), ("TARGET", 1), ("SCREENING", 1), ("EVIDENCE_TABLE", 1), ("TARGET", 2),
                 ("DESIGN", 1), ("DATA_LOCK", 1), ("TARGET", 3), ("DESIGN", 2), ("INTERPRETATION", 1),
                 ("EVIDENCE_TABLE", 2)]


# ------------------------------------------------------------------ 도우미

def _client():
    return MockLLMClient(F.registry())


def _open(root) -> StageD:
    return StageD(root / "p", root / "c", _client(), actor="SIMULATED")


def _copy(src, dst) -> StageD:
    shutil.copytree(src, dst)
    return _open(dst)


def _cultivate(st, scope, seed, faults=()):
    """한 작기를 끝까지 돌리고 잠근다. 검수 반영은 프로젝트(st)에서 해 작기 찾기(review_owner)도 함께 시험한다."""
    run = scope is not st
    lab = VirtualLab(CROP, seed, list(faults), scope._p(scope._r("vf.json")), facility_seed=7 if run else None,
                     anchor_setpoints=dict(INPUT["setpoints"]) if run else None, truth_variant=VARIANT)
    scope.start_cultivation(lab)
    r = scope.run_days(lab)
    events = []
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", "sim")
        events.append(_version(r["sheet"]))
        st.apply_review("OPERATION_EVENT", events[-1])
        r = scope.run_days(lab)
    scope.harvest(lab)
    sheet = scope.lock_data()
    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("DATA_LOCK", _version(sheet))
    return events


def _build_c(root, form) -> StageD:
    """A·B 단계와 C 작기 잠금까지(C 해석 전)."""
    st = _open(root)
    fill_sheet(st.submit_form(form), "APPROVED", "sim"); st.apply_review("REQUIREMENTS", 1)
    _setup_sources(st)
    fill_sheet(st.run_chemotype(), "APPROVED", "sim"); st.apply_review("TARGET", 1)
    fill_sheet(st.screen(), "APPROVED", "sim"); st.apply_review("SCREENING", 1)
    fill_sheet(st.extract(), "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    fill_sheet(st.feasibility_stage2(), "APPROVED", "sim", "미룸", override_feasibility=True)
    st.apply_review("TARGET", 2)
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim"); st.apply_review("DESIGN", 1)
    _cultivate(st, st, 7, [dict(kind="HVAC_FAILURE", start_day=5, delta=4.0)])
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    fill_sheet(st.propose_round1(R1), "APPROVED", "sim"); st.apply_review("DESIGN", 2)
    for run, seed in zip(st.design.runs, C_SEEDS):
        _cultivate(st, st.run_scope(run.run_no), seed)
    return st


def _finish_c(st) -> None:
    fill_sheet(st.analyze_round1(), "APPROVED", "sim"); st.apply_review("INTERPRETATION", 1)
    fill_sheet(st.update_evidence(), "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 2)
    st.save_evidence_db_v2()


def _sheet(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _files(st, names):
    return {n: content_hash(st._p(n).read_text(encoding="utf-8")) for n in names}


def _acks(sheet: dict) -> list[dict]:
    return [{"flag": f, "reason": "SIMULATED 연구원 확인(시험)"} for f in sheet["requires_ack"]]


def _run_round(st, k, faults_first=()):
    events = {}
    d = st._design_d(k)
    for i, r in enumerate(d.runs):
        events[r.run_no] = _cultivate(st, st.run_scope(r.run_no), D_SEED_BASE + 101 * r.run_no,
                                      faults_first if i == 0 else ())
    return d, events


# ------------------------------------------------------------------ 고정 장치

@pytest.fixture(scope="module")
def reach_locked(tmp_path_factory):
    """도달 가능 시험 양식 프로젝트: C 작기 잠금까지."""
    root = tmp_path_factory.mktemp("reach_locked")
    _build_c(root, REACHABLE_FORM)
    return root


@pytest.fixture(scope="module")
def reach_c(reach_locked, tmp_path_factory):
    """도달 가능 시험 양식 프로젝트: C 끝(INTERPRETATION v1, EVIDENCE_TABLE v2, 근거 DB v2)."""
    root = tmp_path_factory.mktemp("reach_c") / "x"
    st = _copy(reach_locked, root)
    _finish_c(st)
    return root


@pytest.fixture(scope="module")
def flow(reach_c, tmp_path_factory):
    """12.7 #17 전체 흐름을 한 번 돌리고 단계마다 관찰값과 프로젝트 사본을 남긴다."""
    base = tmp_path_factory.mktemp("flow")
    root = base / "main"
    st = _copy(reach_c, root)
    obs = {"before_round0": _files(st, ROUND0_FILES), "before_c": _files(st, C_FILES),
           "abc_reviews": {(r.kind, r.version): r.review_id for r in st.reviews()}}

    # NEXT_ROUND v2
    p2 = st.next_round(DIN)
    obs["s2"] = _sheet(p2)
    with pytest.raises(StageError, match="PLANT_LEVEL_DEPENDENT"):       # 확인 없이 CONTINUE는 거부
        fill_sheet(p2, "APPROVED", "sim", meta_option="CONTINUE")
        st.apply_review("NEXT_ROUND", 2)
    with pytest.raises(StageError, match="FINALIZE"):                     # Eligible이 아니면 확정 거부
        fill_sheet(p2, "APPROVED", "sim", "확정해 본다", meta_option="FINALIZE", meta_target="TRT002")
        st.apply_review("NEXT_ROUND", 2)
    with pytest.raises(StageError, match="대상"):                         # CONTINUE에 대상을 주면 거부
        fill_sheet(p2, "APPROVED", "sim", meta_option="CONTINUE", meta_target="TRT002", flag_acks=_acks(obs["s2"]))
        st.apply_review("NEXT_ROUND", 2)
    raw = _sheet(p2)
    raw["meta_target"] = None
    p2.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    fill_sheet(p2, "APPROVED", "sim", meta_option="CONTINUE", flag_acks=_acks(obs["s2"]))
    obs["nr2"] = st.apply_review("NEXT_ROUND", 2)

    # DESIGN v3 → 작기 3·4·5
    obs["s3d"] = _sheet(st.propose_design())
    fill_sheet(st.sheet_path("DESIGN", 3), "APPROVED", "sim")
    obs["d3"] = st.apply_review("DESIGN", 3)
    obs["ledger_after_d3"] = st.ledger_verify()
    shutil.copytree(root, base / "designed_r2")
    d2, ev2 = _run_round(st, 2, LIGHT_FAULT)
    obs["events_r2"] = ev2
    obs["locks_r2"] = {r.run_no: st.run_scope(r.run_no).data_lock().version for r in d2.runs}
    p = st.analyze_round()
    obs["si2"] = _sheet(p)
    fill_sheet(p, "APPROVED", "sim")
    obs["i2"] = st.apply_review("INTERPRETATION", 2)

    # NEXT_ROUND v3 → 확인 차수(DESIGN v4, 작기 6·7)
    p3 = st.next_round()
    obs["s3"] = _sheet(p3)
    rec, tgt = obs["s3"]["recommendation"], obs["s3"]["recommended_target"]
    fill_sheet(p3, "APPROVED", "sim", meta_option=rec, meta_target=tgt,
               flag_acks=_acks(obs["s3"]) if rec == "CONTINUE" else None)
    obs["nr3"] = st.apply_review("NEXT_ROUND", 3)
    obs["s4d"] = _sheet(st.propose_design())
    fill_sheet(st.sheet_path("DESIGN", 4), "APPROVED", "sim")
    st.apply_review("DESIGN", 4)
    d3, _ = _run_round(st, 3)
    p = st.analyze_round()
    obs["si3"] = _sheet(p)
    fill_sheet(p, "APPROVED", "sim")
    st.apply_review("INTERPRETATION", 3)

    # NEXT_ROUND v4 → FINALIZE → handoff
    p4 = st.next_round()
    obs["s4"] = _sheet(p4)
    with pytest.raises(StageError, match="CONTINUE"):                     # 상한에서 계속은 거부
        fill_sheet(p4, "APPROVED", "sim", "더 본다", meta_option="CONTINUE")
        st.apply_review("NEXT_ROUND", 4)
    fill_sheet(p4, "APPROVED", "sim", None, meta_option=obs["s4"]["recommendation"],
               meta_target=obs["s4"]["recommended_target"])
    obs["nr4"] = st.apply_review("NEXT_ROUND", 4)
    obs["handoff"] = st.handoff()
    t0 = time.perf_counter()
    obs["status"] = st.status()
    obs["status_seconds"] = time.perf_counter() - t0          # 12.7 #25: 승인 확인 시간(기록용)
    return {"st": st, "root": root, "base": base, "obs": obs}


# ------------------------------------------------------------------ 입력 양식

def test_stage_d_input_template_is_valid_example():
    inp = StageDInput.model_validate(DIN)
    assert inp.is_example and inp.max_runs == 6 and inp.max_rounds == 2
    assert [r.rule_id for r in inp.safety_rules] == ["SE-TIPBURN"]
    assert inp.safety_rules[0].blocks({**INPUT["setpoints"], "ec_ms_cm": 2.4, "ppfd_umol_m2_s": 350})
    assert not inp.safety_rules[0].blocks(INPUT["setpoints"])
    assert set(inp.factor_steps) >= {"far_red_ratio", "ppfd_umol_m2_s", "ec_ms_cm"}


# ------------------------------------------------------------------ 12.7 #17 도달 가능 양식 + V1

def test_next_round_v2_retro_and_provisional_incumbent(flow):
    obs = flow["obs"]
    s = obs["s2"]
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    assert (s["kind"], s["version"]) == ("NEXT_ROUND", 2)
    assert s["recommendation"] == "CONTINUE" and s["recommended_target"] is None
    assert s["allowed_options"] == ["CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET"]
    # C 유의 효과가 단위 분석에서 0을 포함(PLANT_LEVEL_DEPENDENT), 민감도 검사에서 후보가 바뀜(SENSITIVE_CHOICE)
    assert s["requires_ack"] == ["PLANT_LEVEL_DEPENDENT", "SENSITIVE_CHOICE"]
    assert "SENSITIVE_CHOICE" in s["summary"]["proposal"]["chosen"][0]["flags"]
    assert {k: s[k] for k in ("meta_option", "meta_target", "flag_acks")} == {
        "meta_option": None, "meta_target": None, "flag_acks": []}
    # 소급 판정(C 1차수, G0-4 통과라 충족 차수로 센다)과 현 최적
    retro = {e.treatment_id: e for e in prop.acceptance_history}
    assert set(retro) == {"TRT001", "TRT002"} and all(e.round_no == 1 for e in retro.values())
    assert retro["TRT001"].role == "CONTROL" and retro["TRT002"].role == "C_CONDITION"
    assert retro["TRT002"].status == "BORDERLINE" and retro["TRT002"].counts_toward_meeting
    assert prop.incumbent["treatment_id"] == "TRT002" and prop.incumbent["status"] == "PROVISIONAL"
    assert prop.selection_mode == "FEASIBILITY_SEEK"
    ev = prop.stop_eval
    assert ev.gates["G0-5"] and ev.gates["d_floor"] == 0.0 and ev.gates["lod_bound"] == []
    assert ev.gates["g0_4"] is True and ev.gates["plant_level_dependent"] == ["LIGHT_QUALITY"]
    assert ev.budget["B_rem"] == 6 and ev.budget["R_rem"] == 2
    # 탐색 공간(요인 1개 → 상호작용 기저 없음, 12.7 #21 일부)과 대리 모델
    sp_ = prop.search_space
    assert [d.setpoint_key for d in sp_.dimensions] == ["far_red_ratio"]
    assert sp_.dimensions[0].tested_levels == [0.0, 0.12]           # C 처리 0.1225 → 간격 0.01 격자 0.12
    st = flow["st"]
    snap = SurrogateSnapshot.model_validate(st._read("d/round2/surrogate.json"))
    assert snap.model_version == prop.surrogate_version and snap.after_round == 1
    assert all(p.basis == ["L:far_red_ratio", "Q:far_red_ratio"] for p in snap.outcomes.values())
    assert not any(b.startswith("I:") for p in snap.outcomes.values() for b in p.basis)
    # CONTINUE 차수 처리: {CTL, INC, CAN}, 후보는 D_CANDIDATE로 등록. 후보는 허용 범위·신뢰 영역·간격 격자 안
    arms = {a.arm_id: a for a in prop.final_arms}
    assert list(arms) == ["R2-CTL", "R2-INC", "R2-CAN"]
    assert (arms["R2-CTL"].treatment_id, arms["R2-INC"].treatment_id, arms["R2-CAN"].treatment_id) == (
        "TRT001", "TRT002", "TRT003")
    can = prop.chosen[0].point["far_red_ratio"]
    lo, hi = prop.trust_box.bounds["far_red_ratio"]
    assert lo <= can <= hi and sp_.dimensions[0].lo <= can <= sp_.dimensions[0].hi
    assert abs(can / 0.01 - round(can / 0.01)) < 1e-6 and not prop.chosen[0].blocked_by
    reg = [TreatmentRecord.model_validate(x) for x in st._read("d/treatments.json")]
    assert [(r.treatment_id, r.source, r.first_round) for r in reg[:3]] == [
        ("TRT001", "CONTROL", 1), ("TRT002", "C_CONDITION", 1), ("TRT003", "D_CANDIDATE", 2)]
    assert all(r.first_round >= 3 for r in reg[3:])                 # 뒤 차수에 등록한 후보(NEXT_ROUND v3)
    assert prop.treatments_hash == content_hash([r.model_dump(mode="json") for r in reg[:3]])
    assert reg[1].c_condition_id == "C1" and reg[1].setpoints["far_red_ratio"] == 0.12
    # 에이전트2(모의)는 검증을 거쳐 남고, 채택하지 않으면 반영되지 않는다
    assert prop.agent2_check["slot_id"] == "S18" and prop.agent2_check["source_key"] == "round2:agent2"
    assert prop.accepted_modifications == []
    assert obs["nr2"].meta_option == "CONTINUE" and obs["nr2"].flag_acks[0]["flag"] == "PLANT_LEVEL_DEPENDENT"


def test_design_v3_youden_ledger_and_runs(flow):
    obs, st = flow["obs"], flow["st"]
    design = RoundDesign.model_validate(obs["s3d"]["summary"]["design"])
    assert design.design_id == "DSN-R2-001" and design.kind == "EXPLORE"
    assert [r.run_no for r in design.runs] == [3, 4, 5]              # C 최대 작기 2 다음부터
    assert all(r.run_dir == f"d/run{r.run_no}/" for r in design.runs)
    for arm in ("R2-CTL", "R2-INC", "R2-CAN"):                       # 유든: 처리마다 선반별 1회
        assert sorted(s for r in design.runs for s, a in r.shelf_arms.items() if a == arm) == ["S1", "S2"]
    assert design.randomization["design"] == "YOUDEN_3RUN"
    assert design.sample_plan["total_gcms"] == 36
    metrics = {p.metric for p in design.predictions}
    assert {AROMA_DISTANCE, DESIRABILITY, FRESH_WEIGHT, INTENSITY} <= metrics
    assert {p.treatment_id for p in design.predictions} == {"TRT002", "TRT003"}   # 대조군은 예측하지 않는다
    assert design.next_round_review_id == obs["nr2"].review_id
    # 승인 반영 직후 원장 등록(멱등), 사슬 유효
    assert obs["ledger_after_d3"]["ok"] and obs["ledger_after_d3"]["n"] == len(design.predictions)
    assert obs["ledger_after_d3"]["designs"]["DSN-R2-001"]["ok"]
    assert any(e["event"] == "D_LEDGER_REGISTERED" for e in st.audit.read())
    # 작기 3의 이상 사건은 301부터, 잠금 버전은 프로젝트 전역 순번
    assert obs["events_r2"][3][:1] == [301] and obs["events_r2"][4] == [] and obs["events_r2"][5] == []
    assert obs["locks_r2"] == {3: 4, 4: 5, 5: 6}
    assert isinstance(st.review_owner("OPERATION_EVENT", 301), DRunScope)
    assert isinstance(st.review_owner("OPERATION_EVENT", 101), CRunScope)
    assert st.review_owner("DATA_LOCK", 5).d_run.run_no == 4
    assert st.review_owner("DATA_LOCK", 2).crossover.run_no == 1 and st.review_owner("DATA_LOCK", 1) is st
    plan = st.run_scope(3).plan
    assert plan.plan_id == "PLAN-R2-RUN3" and plan.layout.tank_per_shelf is True
    ctl_shelf = next(s for s, a in design.runs[0].shelf_arms.items() if a == "R2-CTL")
    assert ctl_shelf not in plan.shelf_setpoints                     # 대조군 선반은 항목이 없다
    assert all(set(v) == {"far_red_ratio"} for v in plan.shelf_setpoints.values())


def test_interpretation_v2_and_ledger_scoring(flow):
    obs = flow["obs"]
    rep = RoundReport.model_validate(obs["si2"]["summary"]["report"])
    arms = {a.arm_id: a for a in rep.arms}
    assert rep.report_id == "RPT-R2-001" and rep.design_id == "DSN-R2-001"
    assert arms["R2-INC"].acceptance == "MEETS" and arms["R2-CTL"].acceptance == "BORDERLINE"
    assert rep.data_lock_ids == ["LOCK-000004@v4", "LOCK-000005@v5", "LOCK-000006@v6"]
    assert rep.ledger_check["ok"] is True
    assert {s["grade"] for s in rep.ledger_scoring} <= {"HIT", "MISS", "SURPRISE"}
    assert len(rep.ledger_scoring) == len(RoundDesign.model_validate(obs["s3d"]["summary"]["design"]).predictions)
    assert [c.comparison_id for c in rep.comparison] == ["CMP-D:R2:TRT003:TRT002", "CMP-D:R2:TRT002:TRT001"]
    j = obs["si2"]["summary"]["judgments"]
    assert j["status"] in ("VALIDATED", "PARTIAL", "NO_DRAFT") and j["validation"]["slot_id"] == "S11"
    for r in j["records"]:                                           # 에이전트3 초안은 Python 값을 그대로 옮긴다
        assert r["acceptance_status"] == next(a.acceptance for a in rep.arms if a.arm_id == r["arm_id"])
    assert obs["si2"]["summary"]["numbers"]


def test_confirm_round_then_finalize_and_handoff(flow):
    obs, st = flow["obs"], flow["st"]
    s3 = obs["s3"]
    p3 = NextRoundProposal.model_validate(s3["summary"]["proposal"])
    assert p3.incumbent["treatment_id"] == "TRT002" and p3.incumbent["status"] == "CONFIRMABLE"
    assert (s3["recommendation"], s3["recommended_target"]) == ("CONFIRM_ROUND", "TRT002")
    assert p3.stop_eval.budget["B_rem"] == 3 and p3.stop_eval.budget["R_rem"] == 1
    hist = [(e.treatment_id, e.round_no, e.role, e.status, e.preregistered) for e in p3.acceptance_history]
    assert ("TRT002", 2, "INCUMBENT", "MEETS", True) in hist
    assert all(e.frozen_in_review_id for e in p3.acceptance_history)   # 동결 승인 ID(소급은 NEXT_ROUND v2)
    d4 = RoundDesign.model_validate(obs["s4d"]["summary"]["design"])
    assert d4.kind == "CONFIRM" and [r.run_no for r in d4.runs] == [6, 7]
    assert [a.arm_id for a in d4.arms] == ["R3-CTL", "R3-CFM"] and d4.arms[1].treatment_id == "TRT002"
    rep3 = RoundReport.model_validate(obs["si3"]["summary"]["report"])
    assert {a.treatment_id: a.acceptance for a in rep3.arms}["TRT002"] == "MEETS"
    s4 = obs["s4"]
    assert (s4["recommendation"], s4["recommended_target"]) == ("FINALIZE", "TRT002")
    p4 = NextRoundProposal.model_validate(s4["summary"]["proposal"])
    assert p4.stop_eval.reason_code == "GOAL_MET" and p4.stop_eval.eligible == ["TRT002"]
    assert p4.stop_eval.settings["TRT002"]["M"] == 2 and p4.stop_eval.settings["TRT002"]["P"]
    assert "CONTINUE" not in s4["allowed_options"] and p4.stop_eval.budget["B_rem"] == 1
    assert obs["nr4"].meta_option == "FINALIZE" and obs["nr4"].meta_target == "TRT002"
    h = HandoffE.model_validate(json.loads(obs["handoff"].read_text(encoding="utf-8")))
    assert h.finalist_id == "TRT002" and h.finalist_setpoints["far_red_ratio"] == 0.12
    assert h.control_setpoints["far_red_ratio"] == 0.0
    assert [r.treatment_id for r in h.measured_treatments] == ["TRT001", "TRT002", "TRT003"]
    assert len(h.interpretation_chain) == 3 and h.validity_inputs["rounds_meeting"] == 2
    assert h.stop_eval_hash == content_hash(p4.stop_eval) and h.predictions_draft
    with pytest.raises(StageError, match="FINALIZE"):
        st.stop_report()                                             # 확정이면 중단 보고는 없다
    with pytest.raises(StageError, match="D가 끝났다"):
        st.next_round()


def test_chain_ledger_and_upstream_files_unchanged(flow):
    obs, st = flow["obs"], flow["st"]
    assert _files(st, ROUND0_FILES) == obs["before_round0"]
    assert _files(st, C_FILES) == obs["before_c"]
    for kind, version in ABC_APPROVALS:                              # A·B·C 승인은 D 뒤에도 그대로 유효
        rec = st.approved(kind, version)
        assert rec is not None and rec.review_id == obs["abc_reviews"][(kind, version)], (kind, version)
    for kind, version in [("NEXT_ROUND", 2), ("DESIGN", 3), ("INTERPRETATION", 2), ("NEXT_ROUND", 3),
                          ("DESIGN", 4), ("INTERPRETATION", 3), ("NEXT_ROUND", 4)]:
        assert st.approved(kind, version) is not None, (kind, version)
    assert [r.run_no for r in st.d_runs()] == [3, 4, 5, 6, 7] and st.d_input() == StageDInput.model_validate(DIN)
    assert st._started_runs_d(3) == {6: st.approved("DESIGN", 4).review_id, 7: st.approved("DESIGN", 4).review_id}
    v = st.ledger_verify()
    assert v["ok"] and set(v["designs"]) == {"DSN-R2-001", "DSN-R3-001"} and all(
        g["ok"] for g in v["designs"].values())
    s = obs["status"]["D"]
    assert s["rounds"][4]["meta_option"] == "FINALIZE" and s["remaining"] == {"runs": 1, "rounds": 0}
    assert all(r["locked"] for k in (2, 3) for r in s["rounds"][k]["runs"].values())
    assert obs["status_seconds"] < 20                                # 기록용(12.7 #25), 넉넉한 상한
    names = [e["event"] for e in st.audit.read()]
    for ev in ("D_NEXT_ROUND_PROPOSED", "D_SURROGATE_FIT", "D_DESIGN_PROPOSED", "D_LEDGER_REGISTERED",
               "D_ROUND_REPORT", "D_HANDOFF_SAVED"):
        assert ev in names


# ------------------------------------------------------------------ 12.7 #23 일부(승인 사슬·변조·재잠금)

def test_tampered_report_or_ledger_invalidates_downstream(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "t")
    path = st._p("d/round2/report.json")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"MEETS"', '"FAILS"', 1), encoding="utf-8")
    assert st.approved("INTERPRETATION", 2) is None
    assert st.approved("NEXT_ROUND", 3) is None and st.approved("NEXT_ROUND", 4) is None
    with pytest.raises(StageError):
        st.handoff()
    path.write_text(text, encoding="utf-8")
    assert st.approved("NEXT_ROUND", 4) is not None
    # 원장 한 줄을 바꾸면 사슬 검증이 실패하고 해석 승인도 무효가 된다
    led = st._p("d/ledger.jsonl")
    lines = led.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["prediction"]["mean"] += 0.5
    led.write_text("\n".join([json.dumps(first)] + lines[1:]) + "\n", encoding="utf-8")
    assert not st.ledger_verify()["ok"]
    assert st.approved("INTERPRETATION", 2) is None


def test_design_change_or_rerun_blocks(flow, tmp_path):
    st = _copy(flow["base"] / "designed_r2", tmp_path / "d")
    assert st.approved("DESIGN", 3) is not None
    # 설계 파일을 바꾸면 승인이 무효가 되고 작기를 시작할 수 없다
    path = st._p("d/round2/design.json")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"YOUDEN_3RUN"', '"YOUDEN_X"'), encoding="utf-8")
    assert st.approved("DESIGN", 3) is None
    with pytest.raises(StageError):
        st.run_scope(3).start_cultivation(VirtualLab(CROP, 1, truth_variant=VARIANT))
    path.write_text(text, encoding="utf-8")
    # 원장 예측이 빠지면 G-LEDGER가 작기 시작을 막는다
    led = st._p("d/ledger.jsonl")
    saved = led.read_text(encoding="utf-8")
    led.write_text("", encoding="utf-8")
    with pytest.raises(StageError, match="G-LEDGER"):
        st.run_scope(3).start_cultivation(VirtualLab(CROP, 1, truth_variant=VARIANT))
    led.write_text(saved, encoding="utf-8")
    # 작기를 시작하면 NEXT_ROUND v2·DESIGN v3를 다시 만들거나 승인할 수 없다
    scope = st.run_scope(3)
    lab = VirtualLab(CROP, 1, [], scope._p(scope._r("vf.json")), facility_seed=7,
                     anchor_setpoints=dict(INPUT["setpoints"]), truth_variant=VARIANT)
    scope.start_cultivation(lab)
    scope.run_days(lab, 1)
    assert st._started_runs_d(2) == {3: st.approved("DESIGN", 3).review_id}
    with pytest.raises(StageError, match="시작한 뒤"):
        st.next_round()
    with pytest.raises(StageError, match="시작한 뒤"):
        st.propose_design()
    fill_sheet(st.sheet_path("DESIGN", 3), "APPROVED", "sim")
    with pytest.raises(StageError, match="시작한 뒤"):
        st.apply_review("DESIGN", 3)
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED", "sim", meta_option="STOP", reason="다시")
    with pytest.raises(StageError, match="시작한 뒤"):
        st.apply_review("NEXT_ROUND", 2)
    # D 단계에서는 EVIDENCE_TABLE v3·TARGET v4 검수를 받지 않는다
    for kind, v in (("EVIDENCE_TABLE", 3), ("TARGET", 4)):
        st.sheet_path(kind, v).write_text(json.dumps({"kind": kind, "version": v, "artifact_hash": "x",
                                                      "decision": "APPROVED", "reviewer": "sim", "edits": {}}),
                                          encoding="utf-8")
        with pytest.raises(StageError):
            st.apply_review(kind, v)


def test_relock_after_interpretation_needs_force(flow, tmp_path):
    """3차수 작기를 시작했고 종료 산출물(handoff)이 있는 프로젝트: 2차수·C 작기는 force로도 다시 잠글 수 없다
    (다시 잠그면 NEXT_ROUND v3을 다시 만들 수 없어 D가 멈춘다, D 검수 2026-12-12). force·사유·감사 경로와 하류 STALE은
    다음 차수 시작 전 상태에서 tests/test_stage_d_review_fixes_b.py와 명령줄 시험(test_stage_d_more.py)이 본다."""
    st = _copy(flow["root"], tmp_path / "r")
    for run in (4, 1):                                               # C 작기도 같은 정책
        with pytest.raises(StageError, match="다시 잠글 수 없다"):
            st.run_scope(run).lock_data()
        with pytest.raises(StageError, match="다시 잠글 수 없다"):
            st.run_scope(run).lock_data(force=True, reason="성분명 매핑 재확인(시험)")
    assert not any(e["event"] == "D_FORCE_RELOCK" for e in st.audit.read())
    assert st.approved("INTERPRETATION", 2) is not None and st.approved("NEXT_ROUND", 4) is not None


# ------------------------------------------------------------------ 12.7 #16 예시 양식 그대로

def test_example_form_recommends_adjust_target_and_stop_report(tmp_path):
    st = _build_c(tmp_path / "e", F.FORM)
    _finish_c(st)
    p = st.next_round(DIN)
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    ev = prop.stop_eval
    assert s["recommendation"] == "ADJUST_TARGET" and ev.reason_code == "UNREACHABLE_FLOOR"
    assert s["allowed_options"] == ["STOP", "ADJUST_TARGET"]
    assert ev.gates["G0-5"] is False and ev.gates["lod_bound"] == ["estragole"]
    assert ev.gates["d_floor"] == pytest.approx(1.99, abs=0.01)     # ln 10 × √(3/4)
    assert prop.surrogate_version is None and prop.chosen == []      # G0-5 실패면 후보를 계산하지 않는다
    for option, target in (("CONTINUE", None), ("FINALIZE", "TRT002"), ("CONFIRM_ROUND", "TRT002")):
        fill_sheet(p, "APPROVED", "sim", "시험", meta_option=option, meta_target=target)
        with pytest.raises(StageError, match="G0-5"):
            st.apply_review("NEXT_ROUND", 2)
        raw = _sheet(p)
        raw["meta_target"] = None
        p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    fill_sheet(p, "APPROVED", "sim", None, meta_option="STOP")
    with pytest.raises(StageError, match="사유"):                     # 권고와 다르면 사유가 필요하다
        st.apply_review("NEXT_ROUND", 2)
    fill_sheet(p, "APPROVED", "sim", "목표 조정 대신 중단 보고(시험)", meta_option="STOP")
    rec = st.apply_review("NEXT_ROUND", 2)
    assert rec.meta_option == "STOP" and st.approved("NEXT_ROUND", 2) is not None
    with pytest.raises(StageError):
        st.propose_design()
    out = json.loads(st.stop_report().read_text(encoding="utf-8"))
    assert out["decision"] == "STOP" and out["recommendation"] == "ADJUST_TARGET"
    assert out["override_of_recommendation"] is True and out["guide"] is None
    assert any(e["event"] == "D_STOP_SAVED" for e in st.audit.read())


# ------------------------------------------------------------------ 12.7 #21 POSITIVE 0개

def test_no_positive_factor_recommends_stop(reach_locked, tmp_path, monkeypatch):
    st = _copy(reach_locked, tmp_path / "n")
    real = c_pipeline.analyze_condition

    def not_positive(*args, **kwargs):
        res = real(*args, **kwargs)
        return ConditionResult.model_validate({**res.model_dump(), "judgment": "UNDETERMINED"})

    monkeypatch.setattr(c_pipeline, "analyze_condition", not_positive)   # C Python 판정에 POSITIVE가 없는 경우
    _finish_c(st)
    p = st.next_round(DIN)
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    assert s["recommendation"] == "STOP" and prop.stop_eval.reason_code == "NO_CONFIRMED_FACTOR"
    assert s["allowed_options"] == ["STOP", "ADJUST_TARGET"]
    assert prop.search_space is None and prop.surrogate_version is None and prop.final_arms == []
    assert prop.incumbent["status"] == "CONTROL"
    assert prop.agent2_check["status"] == "NOT_CALLED"
    assert not st._p("d/round2/surrogate.json").exists()
    fill_sheet(p, "APPROVED", "sim", "확인해 본다", meta_option="CONTINUE")
    with pytest.raises(StageError, match="NO_CONFIRMED_FACTOR"):
        st.apply_review("NEXT_ROUND", 2)
    fill_sheet(p, "APPROVED", "sim", None, meta_option="STOP")
    st.apply_review("NEXT_ROUND", 2)
    out = json.loads(st.stop_report().read_text(encoding="utf-8"))
    assert out["decision"] == "STOP" and out["reason_code"] == "NO_CONFIRMED_FACTOR"
    assert out["override_of_recommendation"] is False


# ------------------------------------------------------------------ 수정안 채택·직접 수정(12.7 #22 일부, _apply_edits)

def test_next_round_edits_rescore_or_keep_previous(reach_c, tmp_path):
    st = _copy(reach_c, tmp_path / "m")
    p = st.next_round(DIN)
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    mod = next(m for m in prop.modifications if m.valid)
    assert mod.modification_id == "MOD-R2-001" and mod.arm_id == "R2-CAN" and mod.model_score is not None
    before = st._p("d/round2/next_round.json").read_text(encoding="utf-8")
    reg_before = st._p("d/treatments.json").read_text(encoding="utf-8")
    acks = _acks(s)
    bad = [({"accept_modifications": [{"modification_id": mod.modification_id, "reason": ""}]}, "사유"),
           ({"accept_modifications": [{"modification_id": "MOD-R2-999", "reason": "x"}]}, "없는 ID"),
           ({"set_candidate_value": [{"factor_code": "LIGHT_QUALITY", "value": 0.29, "reason": "x"}]}, "하드 필터"),
           ({"set_candidate_value": [{"factor_code": "TEMPERATURE", "value": 25, "reason": "x"}]}, "탐색 공간 밖")]
    for edits, msg in bad:
        raw = _sheet(p)
        raw["edits"] = {"accept_modifications": [], "set_candidate_value": []}
        p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "수정 시험", edits=edits, meta_option="CONTINUE", flag_acks=acks)
        with pytest.raises(StageError, match=msg):
            st.apply_review("NEXT_ROUND", 2)
        assert st._p("d/round2/next_round.json").read_text(encoding="utf-8") == before   # 직전 결과 유지
        assert st._p("d/treatments.json").read_text(encoding="utf-8") == reg_before
    assert st.approved("NEXT_ROUND", 2) is None
    # 수정 항목은 CONTINUE일 때만 받는다
    raw = _sheet(p)
    raw["edits"] = {"accept_modifications": [], "set_candidate_value": []}
    p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "중단하며 채택", meta_option="STOP", edits={
        "accept_modifications": [{"modification_id": mod.modification_id, "reason": "효과 크기 확인"}]})
    with pytest.raises(StageError, match="CONTINUE"):
        st.apply_review("NEXT_ROUND", 2)
    # 사유가 있는 채택: 같은 스냅숏으로 다시 채점하고 새 처리(D_MODIFIED)로 등록한다
    raw = _sheet(p)
    raw["meta_option"] = None
    p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "수정안 채택", meta_option="CONTINUE", flag_acks=acks, edits={
        "accept_modifications": [{"modification_id": mod.modification_id, "reason": "문헌 방향과 같은 한 칸 이동"}]})
    rec = st.apply_review("NEXT_ROUND", 2)
    assert rec.decision == "APPROVED_WITH_EDITS" and st.approved("NEXT_ROUND", 2) is not None
    new = st._proposal(2)
    can = next(a for a in new.final_arms if a.arm_id == "R2-CAN")
    assert can.setpoints["far_red_ratio"] == mod.proposed_value and new.accepted_modifications == [mod.modification_id]
    regm = st._reg_map()
    assert regm[can.treatment_id].source == "D_MODIFIED" and regm[can.treatment_id].modified_by == [mod.modification_id]
    assert next(m for m in new.modifications if m.modification_id == mod.modification_id).model_score.p_meet is not None
    design = RoundDesign.model_validate(_sheet(st.propose_design())["summary"]["design"])
    status = {e.expectation_id: e.status for e in design.expected}
    assert status["EXP-A-R2-CAN-FRESH_WEIGHT-M001"] == "REGISTERED"       # 채택 집합과 전제가 같다
    assert status["EXP-A-R2-CAN-FRESH_WEIGHT"] == "NOT_SCORED_CONDITION_MISMATCH"
    assert status["EXP-A-R2-INC-FRESH_WEIGHT"] == "REGISTERED"
    assert {p_.treatment_id for p_ in design.predictions} == {"TRT002", can.treatment_id}


def test_direct_candidate_value_is_marked_researcher(reach_c, tmp_path):
    st = _copy(reach_c, tmp_path / "r")
    p = st.next_round(DIN)
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    lo, _ = prop.trust_box.bounds["far_red_ratio"]
    value = round(lo + 0.08, 2)
    fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "연구원 직접 수정", meta_option="CONTINUE", flag_acks=_acks(s), edits={
        "set_candidate_value": [{"factor_code": "LIGHT_QUALITY", "value": value, "reason": "현장 조건에 맞춘 값"}]})
    st.apply_review("NEXT_ROUND", 2)
    new = st._proposal(2)
    res = [m for m in new.modifications if m.modification_id.startswith("RES-")]
    assert len(res) == 1 and "AI 검증 전" in res[0].rationale and res[0].model_score is not None
    can = next(a for a in new.final_arms if a.arm_id == "R2-CAN")
    assert st._reg_map()[can.treatment_id].source == "RESEARCHER" and can.setpoints["far_red_ratio"] == value
    design = RoundDesign.model_validate(_sheet(st.propose_design())["summary"]["design"])
    assert all(e.status == "NOT_SCORED_CONDITION_MISMATCH" for e in design.expected if e.arm_id == "R2-CAN")
