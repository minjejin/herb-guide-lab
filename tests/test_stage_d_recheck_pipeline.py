"""D 재검수. V1 가상 시설, 모의 LLM과 SIMULATED 승인만 사용한다."""
import shutil

import pytest

from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_b.analysis import map_compounds
from herb_ai.stage_c import cli as c_cli
from herb_ai.stage_d.ledger import Ledger
from herb_ai.stage_d.pipeline import StageD
from tests.test_stage_b import INPUT
from tests.test_stage_d import (  # noqa: F401
    DIN, R1, REACHABLE_FORM, _acks, _build_c, _finish_c, _client, _copy, _sheet, flow, reach_c, reach_locked,
)
from tests.test_stage_d_more import _cli_layout
from tests.test_stage_d_review_fixes_b import _grow_rows, _lock
from tests.test_stage_d_space import T0, T1, _batch


def _designed(flow, tmp_path):
    return _copy(flow["base"] / "designed_r2", tmp_path / "p")


@pytest.mark.parametrize("cap", [0, 35, 36])
def test_gcms_cap_from_approved_protocol(reach_c, tmp_path, cap):
    st = _copy(reach_c, tmp_path / "p")
    st.next_round(dict(DIN, gcms_samples_max=cap))
    ev = st._proposal(2).stop_eval
    assert ("CONTINUE" in ev.allowed_options) == (cap >= 36)
    assert ev.budget["gcms_samples_explore"] == 36
    assert st.status()["D"]["remaining"]["gcms_samples"] == cap
    if cap < 36:
        assert "GC-MS" in st._deadline_problem(2, "CONTINUE")


def test_ledger_partial_registration_retry_before_start(reach_c, tmp_path, monkeypatch):
    st = _copy(reach_c, tmp_path / "p")
    sheet = st.next_round(DIN)
    fill_sheet(sheet, "APPROVED", "sim", meta_option="CONTINUE", flag_acks=_acks(_sheet(sheet)))
    st.apply_review("NEXT_ROUND", 2)
    fill_sheet(st.propose_design(), "APPROVED", "sim")
    append = Ledger.append

    def interrupted(self, preds, *args, **kwargs):
        append(self, preds[:1], *args, **kwargs)
        raise OSError("등록 중단")

    with monkeypatch.context() as m:
        m.setattr(Ledger, "append", interrupted)
        with pytest.raises(OSError, match="등록 중단"):
            st.apply_review("DESIGN", 3)
    rid = st.approved("DESIGN", 3).review_id
    assert st._ledger().verify()["n"] == 1 and not st._round_gate(2)["ok"]
    for _ in range(2):
        assert st.apply_review("DESIGN", 3).review_id == rid
        assert st._round_gate(2)["ok"]
    assert sum(e["event"] == "D_LEDGER_REGISTERED" for e in st.audit.read()) == 1
    assert st._ledger().verify()["n"] == len(st._design_d(2).predictions)
    # 등록 완료 뒤 일부를 지운 원장은 자동 복구하면 안 된다.
    path = st._ledger().path
    path.write_bytes(path.read_bytes().splitlines(keepends=True)[0])
    st.apply_review("DESIGN", 3)
    assert not st._round_gate(2)["ok"] and st._ledger().verify()["n"] == 1


def test_ledger_valid_last_row_without_newline(tmp_path):
    ledger = Ledger(tmp_path / "d" / "ledger.jsonl")
    ledger.append(_batch()[:1], T0)
    ledger.path.write_bytes(ledger.path.read_bytes().rstrip(b"\n"))
    assert ledger.verify()["ok"]
    head = ledger.append(_batch(), T1)
    assert ledger.verify() == {"ok": True, "n": len(_batch()), "head": head, "problems": []}


def test_missing_start_not_restamped_on_export(flow, tmp_path):
    st = _designed(flow, tmp_path)
    scope = st.run_scope(3)
    scope.import_measurements(*_grow_rows(scope, 803))
    state = scope._cult()
    del state["started_at"]
    scope._write(scope._r("cultivation.json"), state)
    assert not st._round_gate(2)["ok"]
    with pytest.raises(StageError, match="NO_START_TIME"):
        scope.export_config()
    assert not st._round_gate(2)["ok"]


def test_d_lock_is_bound_to_its_run(tmp_path, monkeypatch):
    # 전수 채취이면 작기마다 선반별 식물 ID와 시료 명단이 모두 같다.
    monkeypatch.setitem(R1, "protocol", dict(INPUT["protocol"], gcms_plants_per_shelf=12))
    st = _build_c(tmp_path, REACHABLE_FORM)
    _finish_c(st)
    sheet = st.next_round(DIN)
    fill_sheet(sheet, "APPROVED", "sim", meta_option="CONTINUE", flag_acks=_acks(_sheet(sheet)))
    st.apply_review("NEXT_ROUND", 2)
    fill_sheet(st.propose_design(), "APPROVED", "sim")
    st.apply_review("DESIGN", 3)
    a, b = st.run_scope(3), st.run_scope(4)
    h, g = _grow_rows(a, 803)
    assert len(a.plan.gcms_samples) == len(b.plan.gcms_samples) == 24
    a.import_measurements(h, g)
    _lock(st, a)
    b.export_config()
    shutil.copytree(a._p(a._r("data")), b._p(b._r("data")), dirs_exist_ok=True)
    assert a._has_lock()
    assert not b._has_lock()


def test_recorded_nd_and_omitted_target_are_distinct(flow, tmp_path):
    st = _designed(flow, tmp_path)
    scope = st.run_scope(3)
    h, g = _grow_rows(scope, 803)
    mapping, _ = map_compounds(g, st.catalog, {})
    target = next(iter(st._targets()))
    subset = [r for r in g if mapping.get(r.compound_raw) == target]
    assert len(subset) == 12
    omitted, zero, nd = subset[:3]
    zero.conc, zero.lod = 0, None
    nd.conc, nd.lod = None, 0.01
    for row in subset[3:]:
        row.conc, row.lod = 1, 0.01
    scope.import_measurements(h, [r for r in g if r is not omitted])
    _lock(st, scope)
    rows = {r["plant_id"]: r for r in st._unit_rows(3)}
    assert rows[omitted.plant_id]["abs_total"] is None
    assert rows[zero.plant_id]["abs_total"] is None
    assert rows[nd.plant_id]["abs_total"] > 0
    assert st._detect_share([3])[target] == pytest.approx(9 / 11)


def test_noncomparable_concentration_units(flow, tmp_path):
    st = _designed(flow, tmp_path)
    scope = st.run_scope(3)
    h, g = _grow_rows(scope, 803)
    for x in g:
        x.unit = "other_unit"
    scope.import_measurements(h, g)
    _lock(st, scope)
    with pytest.raises(StageError, match="단위"):
        st._units_for_runs([1, 2, 3])


def test_terminal_must_match_saved_content_and_decision(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "p")
    name = "d/handoff_e.json"
    assert st.verify_terminal() == {name: True}
    h = st._read(name)
    h["finalist_setpoints"] = {}
    st._write(name, h)
    assert not st.verify_terminal()[name]
    assert not st.status()["D"]["terminal"][name]["current"]
    st.handoff()
    assert st.verify_terminal()[name]
    st._write("d/stop_report.json", st._read(name))
    assert not st.verify_terminal()["d/stop_report.json"]


def test_c_relock_recovery_before_first_d_run(flow, tmp_path):
    args = _cli_layout(flow["base"] / "designed_r2", tmp_path)
    st = StageD(tmp_path / "projects/P", tmp_path / "corpus/P", _client(), actor="SIMULATED")
    _lock(st, st.run_scope(1), force=True, reason="가상 재잠금")
    assert not st.approved("INTERPRETATION", 1)
    for command, kind, v in [("analyze", "INTERPRETATION", 1), ("update-evidence", "EVIDENCE_TABLE", 2)]:
        assert c_cli.main([command, "--mode", "MOCK"] + args) == 0
        fill_sheet(st.sheet_path(kind, v), "APPROVED", "sim")
        st.apply_review(kind, v)
        assert st.approved(kind, v)
    st.save_evidence_db_v2()
    assert st.next_round().exists()


def test_export_only_start_cannot_disappear_from_budget(flow, tmp_path):
    st = _designed(flow, tmp_path)
    scope = st.run_scope(3)
    scope.export_config()
    before = st.status()["D"]["remaining"]
    scope._write(scope._r("cultivation.json"), {"started": False, "day": 0, "events": []})
    assert st.status()["D"]["remaining"] == before
    assert not st._round_gate(2)["ok"]
    with pytest.raises(StageError, match="NO_START_TIME"):
        scope.export_config()


def test_saved_finalist_matches_approval_target(flow, tmp_path):
    st = _copy(flow["root"], tmp_path / "p")
    records = st._read("reviews.json")
    for rec in records:
        if rec["kind"] == "NEXT_ROUND" and rec["version"] == 4:
            rec["meta_target"] = "TRT999"
    st._write("reviews.json", records)
    assert st.verify_terminal() == {"d/handoff_e.json": False}


@pytest.mark.parametrize("option,name", [("STOP", "d/stop_report.json"), ("ADJUST_TARGET", "d/adjust_target.json")])
def test_stop_outputs_reject_content_change(flow, tmp_path, option, name):
    st = _designed(flow, tmp_path)
    fill_sheet(st.sheet_path("NEXT_ROUND", 2), "APPROVED", "sim", "시험 사유", meta_option=option, flag_acks=[])
    st.apply_review("NEXT_ROUND", 2)
    st.stop_report()
    assert st.verify_terminal()[name]
    st._write(name, {**st._read(name), "reason": "변경"})
    assert not st.verify_terminal()[name]
    st._p(name).write_text("{", encoding="utf-8")
    assert not st.verify_terminal()[name]
