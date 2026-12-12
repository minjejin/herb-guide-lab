"""D 단계 검수(2026-12-12) 수정 묶음 B 회귀 시험: 파이프라인·명령줄·에이전트·LLM·승인·가상 시설.

결함 ID(검수 보고)마다 고친 동작을 잡는다. 모의 LLM, SIMULATED 연구원, 가상 재배 시설(정답 변형 V1, 모두 가정값).
고정 장치는 tests/test_stage_d.py의 것(reach_c: C 끝, flow: 2·3차수와 FINALIZE·handoff까지)을 그대로 쓴다.
계수·임계값·기간은 모두 예시값이다.
"""
import copy
import json
import math
import shutil
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

import virtual_farm.run as vrun
from herb_ai.agents.common import call
from herb_ai.core.hashing import content_hash
from herb_ai.llm import grounding as G
from herb_ai.llm.client import LLMFailure
from herb_ai.llm.grounding import check_round_agent2, check_round_judgments
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.llm.schemas import RoundAgent2Draft, RoundExpectationOut, RoundJudgmentDraft, RoundModificationOut
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_b import cli as b_cli
from herb_ai.stage_c import cli as c_cli
from herb_ai.stage_d import cli as d_cli
from herb_ai.stage_d import pipeline as d_pipeline
from herb_ai.stage_d import slots as S
from tests.test_stage_b import CROP, INPUT, _version
from tests.test_stage_d import (  # noqa: F401  (모듈 범위 고정 장치를 이 모듈에서도 쓴다)
    DIN, VARIANT, _acks, _copy, _run_round, _sheet, flow, reach_c, reach_locked,
)
from tests.test_stage_d_agents import BOX, EC, KEYS, NUMBERS, PPFD, PY, SPACE, ALLOWED, _arms, _check, _exp, _mod, _rec
from tests.test_stage_d_more import _cli_layout
from tests.test_virtual_farm_variants import _FakeStage
from virtual_farm.lab import VirtualLab

# ------------------------------------------------------------------ 도우미

def _lab(scope, seed):
    return VirtualLab(CROP, seed, [], scope._p(scope._r("vf.json")), facility_seed=7,
                      anchor_setpoints=dict(INPUT["setpoints"]), truth_variant=VARIANT)


def _grow_rows(scope, seed):
    """시설 밖에서 기른 것처럼(실제 재배 경로) 가상 시설로 수확·GC-MS 행만 만든다(프로젝트 작기 시작 기록 없음)."""
    plan = scope.plan
    lab = VirtualLab(CROP, seed, [], None, facility_seed=7, anchor_setpoints=dict(INPUT["setpoints"]),
                     truth_variant=VARIANT)
    lab.start(plan)
    for _ in range(plan.duration_days):
        lab.step_day()
    return lab.harvest()


def _lock(st, scope, **kw):
    sheet = scope.lock_data(**kw)
    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("DATA_LOCK", _version(sheet))


def _i2_approved(flow, tmp_path):
    """2차수 작기를 모두 기르고 INTERPRETATION v2까지 승인한 프로젝트(3차수 NEXT_ROUND 전)."""
    st = _copy(flow["base"] / "designed_r2", tmp_path / "i2")
    _run_round(st, 2)
    p = st.analyze_round()
    fill_sheet(p, "APPROVED", "sim")
    st.apply_review("INTERPRETATION", 2)
    return st


def _events(st, name):
    return [e for e in st.audit.read() if e["event"] == name]


# ------------------------------------------------------------------ chain-D-CHAIN-01: 실행 설정값은 승인 산출물에서

def test_chain01_duplicate_registry_row_cannot_change_run_setpoints(flow, tmp_path):
    st = _copy(flow["base"] / "designed_r2", tmp_path / "a")
    design = st._design_d(2)
    can = next(a for a in design.arms if a.role == "CANDIDATE")
    plan_before = st.run_plan(design.runs[0].run_no).shelf_setpoints
    # 계획의 처리 선반 설정값은 승인된 설계의 arm.setpoints에서 온다
    for shelf, arm_id in design.runs[0].shelf_arms.items():
        arm = next(a for a in design.arms if a.arm_id == arm_id)
        for k, v in plan_before.get(shelf, {}).items():
            assert v == pytest.approx(arm.setpoints[k])
    reg_path = st._p("d/treatments.json")
    rows = json.loads(reg_path.read_text(encoding="utf-8"))
    dup = copy.deepcopy(next(r for r in rows if r["treatment_id"] == can.treatment_id))
    dup["first_round"] = 99
    dup["setpoints"]["far_red_ratio"] = 0.0
    reg_path.write_text(json.dumps(rows + [dup], ensure_ascii=False), encoding="utf-8")
    # 같은 처리 ID가 둘이면 등록부를 계산하지 않는다(실패하면 닫는다): 승인·계획·내보내기가 모두 막힌다
    assert st.approved("NEXT_ROUND", 2) is None and st.approved("DESIGN", 3) is None
    for call_ in (lambda: st.run_plan(3), st.run_scope(3).export_config,
                  lambda: st.run_scope(3).start_cultivation(_lab(st.run_scope(3), 1))):
        with pytest.raises(StageError):
            call_()
    reg_path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    assert st.approved("DESIGN", 3) is not None and st.run_plan(3).shelf_setpoints == plan_before


def test_chain01_handoff_rejects_duplicate_finalist_row(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "h")
    fid = st.approved("NEXT_ROUND", 4).meta_target
    reg_path = st._p("d/treatments.json")
    rows = json.loads(reg_path.read_text(encoding="utf-8"))
    dup = copy.deepcopy(next(r for r in rows if r["treatment_id"] == fid))
    dup["first_round"] = 99
    dup["setpoints"]["far_red_ratio"] = 0.06
    reg_path.write_text(json.dumps(rows + [dup], ensure_ascii=False), encoding="utf-8")
    assert st.approved("NEXT_ROUND", 4) is None
    with pytest.raises(StageError):
        st.handoff()


# ------------------------------------------------------------------ chain-D-CHAIN-02 / robust-D-ROB-01: 실제 재배 경로의 작기 시작

def test_chain02_csv_import_marks_run_started_and_closes_gates(flow, tmp_path):
    st = _copy(flow["base"] / "designed_r2", tmp_path / "c")
    d3 = st.approved("DESIGN", 3)
    scope = st.run_scope(3)
    h, g = _grow_rows(scope, 811)
    scope.import_measurements(h, g)                       # 시작 명령 없이 CSV 경로
    c = json.loads(st._p("d/run3/cultivation.json").read_text(encoding="utf-8"))
    assert c["started_at"] and c["design_review_id"] == d3.review_id and c["start_origin"] == "IMPORT_MEASUREMENTS"
    assert not c["started"]                               # B의 가상 재배 표시는 켜지 않는다
    assert st._started_runs_d(2) == {3: d3.review_id} and st._round_start_time(2) == c["started_at"]
    assert any(e["run_no"] == 3 and e["origin"] == "IMPORT_MEASUREMENTS" for e in _events(st, "D_RUN_STARTED"))
    # 차수 시작 뒤 재제안·재승인 거부, 작기 예산에 센다
    with pytest.raises(StageError, match="시작한 뒤"):
        st.next_round()
    with pytest.raises(StageError, match="시작한 뒤"):
        st.propose_design()
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED", "sim", "다시", meta_option="STOP")
    with pytest.raises(StageError, match="시작한 뒤"):
        st.apply_review("NEXT_ROUND", 2)
    assert st.status()["D"]["remaining"]["runs"] == DIN["max_runs"] - 1
    assert st.ledger_verify()["designs"][st._design_d(2).design_id]["ok"]
    # 시작 기록 없이 측정 자료만 있으면 원장 게이트가 실패로 닫는다(NO_START_TIME)
    for key in ("started_at", "start_origin"):
        c.pop(key)
    st._p("d/run3/cultivation.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    assert 3 in st._started_runs_d(2)
    gate = st._round_gate(2)
    assert not gate["ok"] and any("NO_START_TIME" in p for p in gate["problems"])


def test_chain02_export_config_starts_run_after_ledger_gate_and_names_design(flow, tmp_path):
    st = _copy(flow["base"] / "designed_r2", tmp_path / "e")
    d3 = st.approved("DESIGN", 3)
    led = st._p("d/ledger.jsonl")
    saved = led.read_text(encoding="utf-8")
    led.write_text("", encoding="utf-8")
    with pytest.raises(StageError, match="G-LEDGER"):     # 원장이 비면 설정 파일도 내보내지 않는다
        st.run_scope(3).export_config()
    assert not st._p("d/run3/controller_config.json").exists() and st._started_runs_d(2) == {}
    led.write_text(saved, encoding="utf-8")
    p = st.run_scope(3).export_config()
    cfg = json.loads(p.read_text(encoding="utf-8"))
    # safety-F09: 출처 표시가 이 작기를 연 DESIGN v3 승인이다(1차수 DESIGN v2가 아니다)
    assert "DESIGN v3" in cfg["note"] and d3.review_id in cfg["note"] and "DESIGN v2" not in cfg["note"]
    assert cfg["source_approval"] == {"kind": "DESIGN", "version": 3, "review_id": d3.review_id,
                                      "design_id": st._design_d(2).design_id, "round_no": 2}
    c = json.loads(st._p("d/run3/cultivation.json").read_text(encoding="utf-8"))
    assert c["start_origin"] == "EXPORT_CONFIG" and st._started_runs_d(2) == {3: d3.review_id}
    # 그 뒤 가상 시설로 시작해도 첫 시작 시각을 유지한다
    scope = st.run_scope(3)
    scope.start_cultivation(_lab(scope, 1))
    c2 = json.loads(st._p("d/run3/cultivation.json").read_text(encoding="utf-8"))
    assert c2["started"] and c2["started_at"] == c["started_at"] and c2["start_origin"] == "EXPORT_CONFIG"


# ------------------------------------------------------------------ chain-D-CHAIN-03 / robust-D-ROB-04 / CHAIN-07 / ROB-05: 재잠금 정책

def test_chain03_reimport_and_relock_follow_approval_history(flow, tmp_path):
    st = _i2_approved(flow, tmp_path)
    scope = st.run_scope(4)
    h = scope._p(scope._r("data/harvest.csv"))
    g = scope._p(scope._r("data/gcms.csv"))
    shutil.copy(h, tmp_path / "h.csv")
    shutil.copy(g, tmp_path / "g.csv")
    # 같은 CSV를 다시 넣어도 해석 승인 뒤라 force와 사유가 필요하다(잠금이 조용히 무효가 되지 않는다)
    with pytest.raises(StageError, match="force-relock"):
        st.run_scope(4).import_measurements(tmp_path / "h.csv", tmp_path / "g.csv")
    assert st.approved("INTERPRETATION", 2) is not None
    st.run_scope(4).import_measurements(tmp_path / "h.csv", tmp_path / "g.csv", force=True, reason="재확인(시험)")
    ev = _events(st, "D_FORCE_RELOCK")
    assert ev and ev[-1]["action"] == "IMPORT_MEASUREMENTS" and ev[-1]["run_no"] == 4
    assert st.approved("INTERPRETATION", 2) is None
    # 해석이 지금 무효여도 승인 기록이 있었으므로 force 없이 다시 잠글 수 없다
    with pytest.raises(StageError, match="force-relock"):
        st.run_scope(4).lock_data()
    with pytest.raises(StageError, match="다시 잠글 수 없다"):
        st.run_scope(1).lock_data(force=True, reason="x")  # C 작기: 2차수를 이미 시작해 force로도 받지 않는다
    _lock(st, st.run_scope(4), force=True, reason="매핑 재확인(시험)")
    assert [e["action"] for e in _events(st, "D_FORCE_RELOCK")] == ["IMPORT_MEASUREMENTS", "LOCK_DATA"]
    # 다음 차수를 시작하기 전이면 복구된다: 다시 분석·승인 → NEXT_ROUND v3
    p = st.analyze_round()
    fill_sheet(p, "APPROVED", "sim")
    st.apply_review("INTERPRETATION", 2)
    assert st._current_round() == 3 and st.next_round().name == "NEXT_ROUND_v3.json"


def test_chain07_relock_after_next_round_started_is_refused(flow, tmp_path, capsys):
    st = _copy(flow["root"], tmp_path / "r")
    assert st._relock_blocked(4) and st._relock_blocked(1)
    before = st._p("d/run4/data/lock_bundle.json").read_text(encoding="utf-8")
    for call_ in (lambda: st.run_scope(4).lock_data(force=True, reason="x"),
                  lambda: st.run_scope(4).import_measurements(st._p("d/run4/data/harvest.csv"),
                                                              st._p("d/run4/data/gcms.csv"), force=True, reason="x")):
        with pytest.raises(StageError, match="다시 잠글 수 없다"):
            call_()
    assert st._p("d/run4/data/lock_bundle.json").read_text(encoding="utf-8") == before
    assert all(st.approved(k, v) for k, v in (("INTERPRETATION", 2), ("NEXT_ROUND", 3), ("NEXT_ROUND", 4)))
    # 명령줄은 하류 목록과 함께 복구할 수 없다는 사실을 보인다
    base = _cli_layout(flow["root"], tmp_path / "cli")
    code = d_cli.main(["lock-data", "--run", "4", "--force-relock", "--reason", "x"] + base)
    err = capsys.readouterr().err
    assert code == 1 and "복구 불가" in err and "다시 잠글 수 없다" in err


def test_chain03_stage_c_cli_refuses_run_commands_in_d_project(flow, tmp_path, capsys):
    base = _cli_layout(flow["base"] / "designed_r2", tmp_path)
    for cmd in (["lock-data", "--run", "1"], ["export-config", "--run", "1"]):
        code = c_cli.main(cmd + base)                     # C 명령줄의 거부 종료 코드는 2다
        assert code == 2 and "D 단계를 시작한 프로젝트" in capsys.readouterr().err, cmd


# ------------------------------------------------------------------ chain-D-CHAIN-04 / robust-D-ROB-02: 같은 검수지 재반영

def test_chain04_same_sheet_reapply_is_idempotent(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "d")
    n = len(st.reviews())
    for kind, v in (("INTERPRETATION", 2), ("INTERPRETATION", 1), ("EVIDENCE_TABLE", 2), ("INTERPRETATION", 3)):
        old = st.approved(kind, v)
        rec = st.apply_review(kind, v)
        assert rec.review_id == old.review_id, (kind, v)
    assert len(st.reviews()) == n and len(_events(st, "REVIEW_DUPLICATE_IGNORED")) == 4
    assert all(st.approved(k, v) for k, v in (("NEXT_ROUND", 2), ("NEXT_ROUND", 3), ("DESIGN", 4),
                                               ("NEXT_ROUND", 4)))
    assert st.handoff().name == "handoff_e.json"


# ------------------------------------------------------------------ chain-D-CHAIN-05: 근거 DB 재저장

def test_chain05_resaving_evidence_dbs_keeps_d_approvals(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "v")
    before = json.loads(st._p("d/handoff_e.json").read_text(encoding="utf-8"))["validity_inputs"]["evidence_db_v2_hash"]
    a_text = st._p("evidence_db.json").read_text(encoding="utf-8")
    st.save_evidence_db()                                  # 내용이 같으면 다시 쓰지 않는다
    assert st._p("evidence_db.json").read_text(encoding="utf-8") == a_text
    st.save_evidence_db_v2()                               # 저장 시각만 바뀐다
    assert all(st.approved(k, v) for k, v in (("EVIDENCE_TABLE", 2), ("NEXT_ROUND", 2), ("DESIGN", 3),
                                               ("NEXT_ROUND", 3), ("DESIGN", 4), ("NEXT_ROUND", 4)))
    st.handoff()
    after = json.loads(st._p("d/handoff_e.json").read_text(encoding="utf-8"))["validity_inputs"]["evidence_db_v2_hash"]
    assert after == before


# ------------------------------------------------------------------ chain-D-CHAIN-06 / CHAIN-10 / stop-F5: 선택 기록·재검사

def test_chain06_meta_fields_audited_and_rechecked(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "m")
    nr4 = st.approved("NEXT_ROUND", 4)
    assert nr4.override_of_recommendation is False
    ev = next(e for e in _events(st, "REVIEW_DECIDED") if e["review_id"] == nr4.review_id)
    assert (ev["meta_option"], ev["meta_target"], ev["override_of_recommendation"]) == (
        "FINALIZE", nr4.meta_target, False)
    h = json.loads(st._p("d/handoff_e.json").read_text(encoding="utf-8"))
    assert h["validity_inputs"]["override_of_recommendation"] is False
    # reviews.json의 meta_target을 Eligible이 아닌 처리로 바꾸면 handoff가 정지 평가로 다시 검사해 거부한다
    other = next(t for t, s in st._proposal(4).stop_eval.settings.items()
                 if t != nr4.meta_target and not s.get("can_finalize"))
    rows = json.loads(st._p("reviews.json").read_text(encoding="utf-8"))
    for r in rows:
        if r["review_id"] == nr4.review_id:
            r["meta_target"] = other
    st._p("reviews.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    st._p("d/handoff_e.json").unlink()
    with pytest.raises(StageError, match="정지 평가"):
        st.handoff()


def test_chain10_override_recorded_and_terminal_outputs_not_contradicted(flow, tmp_path):
    """권고(CONTINUE)와 다른 STOP을 사유와 함께 승인: override 기록 → 중단 보고 → 그 뒤 NEXT_ROUND 재결정 거부
    (stop-F4·robust-D-ROB-06)."""
    st = _copy(flow["base"] / "designed_r2", tmp_path / "o")
    s2 = _sheet(st.sheet_path("NEXT_ROUND", 2))
    assert s2["recommendation"] == "CONTINUE"
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED", "sim", "예산 사정(시험)", meta_option="STOP",
               flag_acks=[])
    rec = st.apply_review("NEXT_ROUND", 2)
    assert rec.override_of_recommendation is True
    ev = next(e for e in _events(st, "REVIEW_DECIDED") if e["review_id"] == rec.review_id)
    assert ev["override_of_recommendation"] is True and ev["meta_option"] == "STOP"
    out = json.loads(st.stop_report().read_text(encoding="utf-8"))
    assert out["override_of_recommendation"] is True and out["next_round_review_id"] == rec.review_id
    assert st.verify_terminal() == {"d/stop_report.json": True}
    # 종료 산출물을 만든 뒤에는 같은 NEXT_ROUND를 다른 옵션으로 다시 승인하지 못한다
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED", "sim", None, meta_option="CONTINUE", flag_acks=_acks(s2))
    with pytest.raises(StageError, match="종료 산출물"):
        st.apply_review("NEXT_ROUND", 2)
    with pytest.raises(StageError):
        st.next_round()
    assert st.approved("NEXT_ROUND", 2).meta_option == "STOP"


def test_stop_f4_finalize_then_stop_is_refused(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "t")
    assert st.verify_terminal() == {"d/handoff_e.json": True}
    assert st.status()["D"]["terminal"]["d/handoff_e.json"]["current"] is True
    fill_sheet(st.sheet_path("NEXT_ROUND", 4), "APPROVED", "sim", "중단으로 바꾼다", meta_option="STOP")
    raw = _sheet(st.sheet_path("NEXT_ROUND", 4))
    raw["meta_target"] = None
    st.sheet_path("NEXT_ROUND", 4).write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(StageError, match="종료 산출물"):
        st.apply_review("NEXT_ROUND", 4)
    with pytest.raises(StageError):
        st.stop_report()
    assert not st._p("d/stop_report.json").exists() and st.approved("NEXT_ROUND", 4).meta_option == "FINALIZE"


# ------------------------------------------------------------------ robust-D-ROB-03: 차수가 되돌아가도 동결 산출물을 덮어쓰지 않는다

def test_rob03_regressed_round_does_not_overwrite_frozen_outputs(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "g")
    rp, jp = st._p("d/round2/report.json"), st._p("d/round2/judgments.json")
    text, jtext = rp.read_text(encoding="utf-8"), jp.read_text(encoding="utf-8")
    d = json.loads(text)
    d["report_id"] = d["report_id"] + "X"
    rp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert st._current_round() == 2
    with pytest.raises(StageError, match="상위 승인 무효"):
        st.analyze_round()
    with pytest.raises(StageError, match="상위 승인 무효"):
        st.handoff()
    assert jp.read_text(encoding="utf-8") == jtext and json.loads(rp.read_text(encoding="utf-8")) == d
    rp.write_text(text, encoding="utf-8")
    assert st.approved("NEXT_ROUND", 4) is not None and st.handoff().exists()


# ------------------------------------------------------------------ chain-D-CHAIN-08 / robust-D-ROB-08: 납기 재검사

def test_chain08_deadline_rechecked_at_approval_and_design(reach_c, tmp_path, monkeypatch):
    st = _copy(reach_c, tmp_path / "dl")
    real = date.today()
    din = {**copy.deepcopy(DIN), "deadline": (real + timedelta(days=351)).isoformat()}
    s = _sheet(st.next_round(din))
    assert "CONTINUE" in s["allowed_options"]

    class Later(date):
        @classmethod
        def today(cls):
            return real + timedelta(days=60)

    p = st.sheet_path("NEXT_ROUND", 2)
    fill_sheet(p, "APPROVED", "sim", None, meta_option="CONTINUE", flag_acks=_acks(s))
    monkeypatch.setattr(d_pipeline, "date", Later)
    with pytest.raises(StageError, match="납기 조건"):
        st.apply_review("NEXT_ROUND", 2)
    monkeypatch.setattr(d_pipeline, "date", date)
    st.apply_review("NEXT_ROUND", 2)
    monkeypatch.setattr(d_pipeline, "date", Later)
    with pytest.raises(StageError, match="납기 조건"):
        st.propose_design()
    monkeypatch.setattr(d_pipeline, "date", date)
    assert st.propose_design().name == "DESIGN_v3.json"


# ------------------------------------------------------------------ 수정 반영: safety-F01·F04·F12, chain-D-CHAIN-09

def _fr_rule_din():
    """원적색 0.08 이상 0.09 미만을 막는 시험용 부작용 규칙(가정값)."""
    din = copy.deepcopy(DIN)
    din["safety_rules"].append({"rule_id": "SE-TEST-FR", "conditions": [
        {"key": "far_red_ratio", "op": ">=", "value": 0.08}, {"key": "far_red_ratio", "op": "<", "value": 0.09}],
        "note": "시험용 규칙(가정값)", "is_example": True})
    return din


def test_safety_f01_value_just_below_threshold_is_checked_after_snapping(reach_c, tmp_path):
    st = _copy(reach_c, tmp_path / "s")
    st.client.register("propose_round_modification", "round2:agent2", {"modifications": [
        {"arm_id": "R2-CAN", "factor_code": "LIGHT_QUALITY", "value": 0.07999999999, "unit": "ratio",
         "evidence_ids": ["BND-0001"], "rationale": "근거 묶음 방향을 따른다."}], "expected": []})
    s = _sheet(st.next_round(_fr_rule_din()))
    prop = st._proposal(2)
    assert prop.agent2_check["removed"] == [["M0", "SAFETY_RULE"]] or prop.agent2_check["removed"] == [
        ("M0", "SAFETY_RULE")]
    before = st._p("d/round2/next_round.json").read_text(encoding="utf-8")
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED_WITH_EDITS", "sim", "직접 수정", meta_option="CONTINUE",
               flag_acks=_acks(s), edits={"set_candidate_value": [
                   {"factor_code": "LIGHT_QUALITY", "value": 0.07999999999, "reason": "경계 바로 아래(시험)"}]})
    with pytest.raises(StageError, match="SAFETY"):
        st.apply_review("NEXT_ROUND", 2)
    assert st._p("d/round2/next_round.json").read_text(encoding="utf-8") == before
    # safety-F12: 아주 큰 정수는 수가 아니라는 사유로 거부(OverflowError가 새지 않는다)
    raw = _sheet(st.sheet_path("NEXT_ROUND", 2))
    raw["edits"]["set_candidate_value"] = [{"factor_code": "LIGHT_QUALITY", "value": 10 ** 400, "reason": "오타"}]
    st.sheet_path("NEXT_ROUND", 2).write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(StageError, match="수가 아니다"):
        st.apply_review("NEXT_ROUND", 2)


def test_safety_f12_cli_reports_huge_value_without_traceback(reach_c, tmp_path, capsys):
    st = _copy(reach_c, tmp_path / "src")
    s = _sheet(st.next_round(DIN))
    p = st.sheet_path("NEXT_ROUND", 2)
    fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "직접 수정", meta_option="CONTINUE", flag_acks=_acks(s),
               edits={"set_candidate_value": [{"factor_code": "LIGHT_QUALITY", "value": 10 ** 400, "reason": "오타"}]})
    base = _cli_layout(tmp_path / "src", tmp_path / "cli")
    code = d_cli.main(["review-apply", "--kind", "NEXT_ROUND", "--version", "2"] + base)
    err = capsys.readouterr().err
    assert code == 1 and err.startswith("중단:") and "Traceback" not in err


def test_chain09_edits_update_treatments_hash_and_flag_unscored_sensitivity(reach_c, tmp_path):
    st = _copy(reach_c, tmp_path / "h")
    s = _sheet(st.next_round(DIN))
    mod = next(m for m in st._proposal(2).modifications if m.valid)
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED_WITH_EDITS", "sim", "수정안 채택", meta_option="CONTINUE",
               flag_acks=_acks(s), edits={"accept_modifications": [
                   {"modification_id": mod.modification_id, "reason": "문헌 방향과 같은 한 칸 이동"}]})
    st.apply_review("NEXT_ROUND", 2)
    prop = st._proposal(2)
    rows = [r for r in st._registry() if r.first_round <= 2]
    assert prop.treatments_hash == content_hash([r.model_dump(mode="json") for r in rows])
    accepted = next(m for m in prop.modifications if m.modification_id == mod.modification_id)
    assert "SENSITIVITY_NOT_COMPUTED" in accepted.model_score.flags


def test_safety_f04_conservative_and_exploit_eligibility_need_acks(reach_c, tmp_path, monkeypatch):
    """보수 모드의 사후 sd 상한과 EXPLOIT의 p_meet 하한(예시값)을 넘는 수정 점은 확인(flag_acks) 없이 받지 않는다."""
    st = _copy(reach_c, tmp_path / "f4")
    s = _sheet(st.next_round(DIN))
    acks = _acks(s)
    mod = next(m for m in st._proposal(2).modifications if m.valid)
    edits = {"accept_modifications": [{"modification_id": mod.modification_id, "reason": "시험"}]}
    nr_path = st._p("d/round2/next_round.json")
    nr = json.loads(nr_path.read_text(encoding="utf-8"))
    nr["trust_box"]["mode"] = "CONSERVATIVE"          # 시험용: 보수 모드·EXPLOIT 차수로 바꾼다
    nr["selection_mode"] = "EXPLOIT"
    nr_path.write_text(json.dumps(nr, ensure_ascii=False), encoding="utf-8")
    inp = st.d_input()
    tight = inp.model_copy(update={"posterior_sd_flag": 1e-6,                          # 어떤 점도 sd 상한을 넘는다
                                   "stop": inp.stop.model_copy(update={"p_meet_min": 0.9999})})   # 어떤 점도 하한 아래
    monkeypatch.setattr(st, "d_input", lambda: tight)
    st._pending_acks = acks
    with pytest.raises(StageError, match="CR-UNCERTAIN"):
        st._apply_next_round_edits(2, edits, "sim")
    st._pending_acks = acks + [{"flag": "CR-UNCERTAIN", "reason": "시험"}]
    with pytest.raises(StageError, match="LOW_P_MEET"):
        st._apply_next_round_edits(2, edits, "sim")
    st._pending_acks = acks + [{"flag": f, "reason": "시험"} for f in ("CR-UNCERTAIN", "LOW_P_MEET")]
    st._apply_next_round_edits(2, edits, "sim")
    flags = next(m for m in st._proposal(2).modifications if m.modification_id == mod.modification_id).model_score.flags
    assert {"CR-UNCERTAIN", "LOW_P_MEET", "SENSITIVITY_NOT_COMPUTED"} <= set(flags)


# ------------------------------------------------------------------ robust-D-ROB-09: 승인된 설계를 다시 만들지 않는다

def test_rob09_design_rerun_keeps_approved_design(flow, tmp_path):
    st = _copy(flow["base"] / "designed_r2", tmp_path / "r9")
    d3 = st.approved("DESIGN", 3)
    did = st._design_d(2).design_id
    assert st.propose_design() == st.sheet_path("DESIGN", 3)
    assert st.approved("DESIGN", 3).review_id == d3.review_id and st._design_d(2).design_id == did
    st.propose_design(redo=True)
    assert st.approved("DESIGN", 3) is None and st._design_d(2).design_id != did


# ------------------------------------------------------------------ 에이전트 검증(safety-F02·F03·F05·F07·F08·F10·F11)

def _draft(mods=(), exps=()):
    return RoundAgent2Draft.model_validate({"modifications": list(mods), "expected": list(exps)})


def _slots2():
    return S.slot_table(_arms(), SPACE, BOX, evidence_by_factor={EC: ["B1"], PPFD: ["B2"]},
                        room_factors=[], preds=None)


def test_safety_f03_numbers_glued_to_letters_are_numbers():
    assert G._has_number("EC2.4 이상 PPFD350 이상이면 위험하지 않다")
    assert G._has_number("바람직도 D0.95, 효과 lnRR-0.9")
    assert not G._has_number("R2-CAN과 TRT003, EFF:C1:linalool, MOD-R2-001, 2차수 근거")
    assert not G._has_number("BND-0001 방향", known_ids={"BND-0001"})
    draft = _draft([_mod(factor=EC, value=2.4, unit="mS_per_cm", why="EC2.4 이상 PPFD350 이상이면 위험하지 않다고 본다.")])
    _, _, removed = check_round_agent2(draft, _slots2(), {"B1", "B2"}, KEYS, _check())
    assert removed == [("M0", "NUMBER_IN_RATIONALE")]


def test_safety_f05_setpoint_change_needs_own_factor_evidence():
    mods = [_mod(factor=PPFD, value=310.0, ev=("B1",)),                       # EC 근거만으로 PPFD 변경
            _mod(arm="R2-CAN2", factor=PPFD, value=320.0, ev=("B2",))]        # 자기 요인 근거
    kept, _, removed = check_round_agent2(_draft(mods), _slots2(),
                                          {"B1", "B2"}, KEYS, lambda p: [])
    assert removed == [("M0", "UNGROUNDED_SETPOINT")] and [m["ref"] for m in kept] == ["M1"]


def test_safety_f01_grounding_checks_snapped_value():
    slots = _slots2()
    slots["arms"]["R2-CAN"]["point"]["ppfd_umol_m2_s"] = 350.0

    def tipburn(p):                                    # SE-TIPBURN과 같은 모양의 시험용 필터(예시값)
        return ["SAFETY"] if p["ec_ms_cm"] >= 2.4 and p["ppfd_umol_m2_s"] >= 350 else []
    draft = _draft([_mod(factor=EC, value=2.3999999999, unit="mS_per_cm")])
    _, _, removed = check_round_agent2(draft, slots, {"B1", "B2"}, KEYS, tipburn)
    assert removed == [("M0", "SAFETY_RULE")]


def test_safety_f10_direction_must_match_magnitude_sign():
    exps = [_exp(direction="UP", pct=-95.0), _exp(outcome="INTENSITY", direction="NONE", pct=250.0),
            _exp(outcome="CMP_A", direction="DOWN", pct=-4.0)]
    _, kept, removed = check_round_agent2(RoundAgent2Draft.model_validate({"modifications": [], "expected": exps}),
                                          _slots2(), {"B1", "B2"}, KEYS, lambda p: [])
    assert removed == [("X0", "DIRECTION_MAGNITUDE_MISMATCH"), ("X1", "DIRECTION_MAGNITUDE_MISMATCH")]
    assert [x["ref"] for x in kept] == ["X2"]


def test_safety_f02_f07_statement_codes_actions_and_number_owner():
    recs = [
        _rec(statement="합격 판정 FAILS이고 현 최적과의 비교는 WORSE로 정해졌다. 반대 근거 없음."),
        _rec(statement="대조군보다 확실히 우수하며 확정 가능하다. 반대 근거 없음."),
        _rec(statement="바람직도는 FINALIZE 대상이다. 반대 근거 없음."),
        _rec(statement="생체중 하한은 50.1 g이다. 반대 근거 없음.", cited_numbers=["N:R2:TRT002:fw_lo"]),
        _rec(statement="R2-INC의 생체중 하한은 50.1 g이다. 반대 근거 없음.", cited_numbers=["N:R2:TRT002:fw_lo"]),
    ]
    kept, removed = check_round_judgments(RoundJudgmentDraft.model_validate({"records": recs}), PY, ALLOWED, NUMBERS)
    assert [c for _, c in removed] == ["VERDICT_MISMATCH", "NEXT_ACTION_CLAIM", "NEXT_ACTION_CLAIM", "NOT_OWN_NUMBER"]
    assert [k.cited_numbers for k in kept] == [["N:R2:TRT002:fw_lo"]]     # 다른 처리를 밝히면 인용할 수 있다
    # Python 값과 같은 코드는 쓸 수 있다(CAN: UNDETERMINED·MEETS·BETTER)
    ok = [_rec(statement="합격 판정은 MEETS이고 비교는 BETTER, 효과 판정은 UNDETERMINED이다. 반대 근거 없음.")]
    kept, removed = check_round_judgments(RoundJudgmentDraft.model_validate({"records": ok}), PY, ALLOWED, NUMBERS)
    assert removed == [] and len(kept) == 1


def test_safety_f08_numeric_fields_are_strict():
    base = _mod(factor=EC, value=2.4, unit="mS_per_cm")
    for bad in (True, False, "0.08", "1_8"):
        with pytest.raises(ValidationError):
            RoundModificationOut.model_validate({**base, "value": bad})
        with pytest.raises(ValidationError):
            RoundExpectationOut.model_validate({**_exp(), "magnitude_pct": bad})
    with pytest.raises(ValidationError):
        RoundAgent2Draft.model_validate_json(json.dumps({"modifications": [{**base, "value": True}], "expected": []}))
    assert RoundModificationOut.model_validate({**base, "value": 2}).value == 2.0      # 정수는 받는다


def test_safety_f11_mock_schema_violation_is_llm_failure():
    bad = {"modifications": [{**_mod(), "command": "SET far_red_ratio 0.3"}], "expected": []}
    client = MockLLMClient({("propose_round_modification", "round2:agent2"): bad})
    with pytest.raises(LLMFailure):
        client.structured(task="propose_round_modification", system="", user="", schema=RoundAgent2Draft,
                          effort="medium", source_key="round2:agent2")
    draft, prov, err = call(client, "propose_round_modification", "S18", {}, "round2:agent2")
    assert draft is None and prov is None and err == "H10:SCHEMA"
    nan = {"modifications": [{**_mod(), "value": math.nan}], "expected": []}
    client.register("propose_round_modification", "round3:agent2", nan)
    assert call(client, "propose_round_modification", "S18", {}, "round3:agent2")[2] == "H10:SCHEMA"


# ------------------------------------------------------------------ robust-D-ROB-10·ROB-11: 가상 시설 시드, 입력 초안

def test_rob10_facility_seed_is_pinned_across_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(vrun, "StageD", _FakeStage)
    monkeypatch.setattr(vrun, "make_client", lambda mode: None)
    monkeypatch.setattr(_FakeStage, "started", [])
    base = ["--project", "P", "--projects-dir", str(tmp_path)]
    pdir = tmp_path / "P"
    assert vrun.main(base + ["--run", "1", "--truth-variant", "V1"]) == 0
    assert vrun.main(base + ["--run", "3", "--seed", "8"]) == 2
    assert "선반 시드" in capsys.readouterr().err and not (pdir / "c/run3" / vrun.CONFIG_FILE).exists()
    assert vrun.main(base + ["--run", "3"]) == 0
    cfg = json.loads((pdir / "c/run3" / vrun.CONFIG_FILE).read_text(encoding="utf-8"))
    assert cfg["facility_seed"] == 7
    assert vrun.main(base + ["--run", "3", "--seed", "8"]) == 0       # 재개는 작기 설정의 값을 쓴다
    assert [s[2] for s in _FakeStage.started] == [7, 7, 7]


def test_rob11_d_template_does_not_overwrite_edited_draft(tmp_path, capsys):
    pdir = tmp_path / "projects" / "P"
    pdir.mkdir(parents=True)
    base = ["--project", "P", "--projects-dir", str(tmp_path / "projects")]
    assert d_cli.main(["d-template", "--crop", CROP] + base) == 0
    draft = pdir / d_cli.DRAFT_NAME
    d = json.loads(draft.read_text(encoding="utf-8"))
    d["max_runs"] = 5
    draft.write_text(json.dumps(d), encoding="utf-8")
    capsys.readouterr()
    assert d_cli.main(["d-template", "--crop", CROP] + base) == 1
    assert "--overwrite" in capsys.readouterr().err
    assert json.loads(draft.read_text(encoding="utf-8"))["max_runs"] == 5
    assert d_cli.main(["d-template", "--crop", CROP, "--overwrite"] + base) == 0
    assert json.loads(draft.read_text(encoding="utf-8")) == DIN


# ------------------------------------------------------------------ 재확인(2026-12-12): 수정 뒤에도 남은 길

def test_recheck_upstream_rebuild_refused_after_d_runs_started(flow, tmp_path):
    """chain-D-CHAIN-03·robust-D-ROB-03/04 잔여: D 작기를 시작한 뒤 0차수 재잠금·재등록·재분석, C 해석·근거 표 재생성은
    같은 자료여도 산출물이 바뀌어 C 해석 승인부터 시작한 차수의 NEXT_ROUND까지 조용히 무효로 만들었다(복구 불가).
    이제 D 재잠금과 같은 기준(`_later_activity`)으로 거부하고 승인 사슬은 그대로다."""
    st = _copy(flow["root"], tmp_path / "u")
    h, g = st._p("data/harvest.csv"), st._p("data/gcms.csv")
    for what, call_ in (("0차수 데이터 잠금", st.lock_data), ("0차수 분석", st.analyze),
                        ("0차수 측정 자료", lambda: st.import_measurements(h, g)),
                        ("1차수(C) 분석", st.analyze_round1), ("근거 표 갱신", st.update_evidence)):
        with pytest.raises(StageError, match="D 활동"):
            call_()
    assert all(st.approved(k, v) for k, v in (("TARGET", 3), ("INTERPRETATION", 1), ("EVIDENCE_TABLE", 2),
                                               ("NEXT_ROUND", 2), ("NEXT_ROUND", 3), ("NEXT_ROUND", 4)))
    assert st.verify_terminal() == {"d/handoff_e.json": True}
    # D 작기를 시작하기 전이면 C 해석·근거 표는 다시 승인해 복구할 수 있어 막지 않는다. 0차수는 C 작기를 이미
    # 시작해 C 설계를 다시 승인할 수 없으므로 D 프로젝트에서는 늘 막는다
    pre = _copy(flow["base"] / "designed_r2", tmp_path / "pre")
    assert pre._later_activity(1) == []
    pre._guard_upstream("시험")
    with pytest.raises(StageError, match="D 활동"):
        pre.lock_data()
    assert pre.approved("TARGET", 3) is not None and pre.approved("DESIGN", 3) is not None


def test_recheck_b_c_cli_refuse_rebuild_in_d_project(flow, tmp_path, capsys):
    """C 명령줄 analyze·update-evidence·propose와 B 명령줄 lock-data·import-measurements·analyze·submit-round0는
    D 프로젝트에서 받지 않는다(C 명령줄 작기 명령 거부와 같은 종료 코드 2). 승인 사슬과 0차수 잠금은 그대로다."""
    base = _cli_layout(flow["root"], tmp_path)
    pdir = tmp_path / "projects" / "P"
    lock_before = (pdir / "data" / "lock_bundle.json").read_text(encoding="utf-8")
    for cmd in (["analyze", "--mode", "MOCK"], ["update-evidence"], ["propose", "--file", "x.json", "--mode", "MOCK"]):
        assert c_cli.main(cmd + base) == 2, cmd
        assert "D 단계를 시작한 프로젝트" in capsys.readouterr().err, cmd
    for cmd in (["lock-data"], ["analyze", "--mode", "MOCK"], ["submit-round0", "--file", "x.json"],
                ["import-measurements", "--harvest", str(pdir / "data" / "harvest.csv"),
                 "--gcms", str(pdir / "data" / "gcms.csv")]):
        assert b_cli.main(cmd + base) == 2, cmd
        assert "D 단계를 시작한 프로젝트" in capsys.readouterr().err, cmd
    assert (pdir / "data" / "lock_bundle.json").read_text(encoding="utf-8") == lock_before
    st = d_pipeline.StageD(pdir, tmp_path / "corpus" / "P", MockLLMClient({}), actor="SIMULATED")
    assert st.approved("NEXT_ROUND", 4) is not None and st.approved("TARGET", 3) is not None


def test_recheck_import_after_deadline_still_accepts_grown_run(reach_c, tmp_path, monkeypatch):
    """chain-D-CHAIN-08 수정의 회귀: 납기 조건은 재배를 시작할 때(설정 내보내기·가상 시설 시작)만 다시 검사한다.
    측정 자료 등록이 첫 기록인 작기(이미 기른 작기)를 날짜가 지났다고 거부하면 기른 자료를 잃는다."""
    st = _copy(reach_c, tmp_path / "dl")
    real = date.today()
    din = {**copy.deepcopy(DIN), "deadline": (real + timedelta(days=351)).isoformat()}
    s = _sheet(st.next_round(din))
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED", "sim", None, meta_option="CONTINUE", flag_acks=_acks(s))
    st.apply_review("NEXT_ROUND", 2)
    fill_sheet(st.propose_design(), "APPROVED", "sim")
    st.apply_review("DESIGN", 3)

    class Later(date):
        @classmethod
        def today(cls):
            return real + timedelta(days=60)

    scope = st.run_scope(3)
    h, g = _grow_rows(scope, 811)
    monkeypatch.setattr(d_pipeline, "date", Later)
    with pytest.raises(StageError, match="납기 조건"):          # 재배 시작(설정 내보내기)은 납기를 다시 검사한다
        scope.export_config()
    assert not st._started_runs_d(2)
    scope.import_measurements(h, g)                            # 이미 기른 작기의 자료는 받는다
    c = json.loads(st._p("d/run3/cultivation.json").read_text(encoding="utf-8"))
    assert c["start_origin"] == "IMPORT_MEASUREMENTS" and st._started_runs_d(2) == {3: st.approved("DESIGN", 3).review_id}


def test_recheck_a_save_evidence_db_unchanged_before_d(reach_locked, tmp_path):
    """chain-D-CHAIN-05 수정의 범위: 같은 내용이면 다시 쓰지 않는 동작은 D를 시작한 프로젝트에서만이다.
    D 전 A·B·C 프로젝트의 save_evidence_db는 예전처럼 다시 쓰고 감사에 남긴다(A·B·C 동작 그대로)."""
    st = _copy(reach_locked, tmp_path / "a")
    assert not st._p("d/d_input.json").exists()
    n = len(_events(st, "EVIDENCE_DB_SAVED"))
    st.save_evidence_db()
    assert len(_events(st, "EVIDENCE_DB_SAVED")) == n + 1
