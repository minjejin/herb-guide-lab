"""B 단계 검수. 기준 재배 계획, 감시, 잠금 버전, 실측 해석의 경계 조건."""
from copy import deepcopy

import pytest

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import Reading, Round0Input
from herb_ai.llm.grounding import check_interpretation
from herb_ai.llm.schemas import InterpretationDraft, InterpretationSentence
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_b.analysis import shelves_needed
from herb_ai.stage_b.design import DesignError, make_plan
from herb_ai.stage_b.monitor import Monitor
from tests.test_stage_b import CROP, INPUT, F, _version, stage_b  # noqa: F401
from virtual_farm.lab import VirtualLab


@pytest.fixture
def designed(stage_b):
    fill_sheet(stage_b.submit_round0(INPUT), "APPROVED", "sim")
    stage_b.apply_review("DESIGN", 1)
    return stage_b


def _data(st):
    lab = VirtualLab(CROP, 7)
    lab.start(st.plan)
    return lab.harvest()


def _approve_lock(st, reason=None):
    sheet = st.lock_data()
    fill_sheet(sheet, "APPROVED", "sim", reason)
    return st.apply_review("DATA_LOCK", _version(sheet))


def test_plan_range_covers_night_temperature():
    form = PurposeForm.model_validate(dict(F.FORM, lab_control_ranges=[
        dict(variable="air_temp", lo=18, hi=28, unit="degC", granularity="room")]))
    for value in [4, 18]:
        inp = Round0Input.model_validate(dict(INPUT, setpoints=dict(INPUT["setpoints"], air_temp_night_c=value)))
        if value == 18:
            assert make_plan("x", form, inp).setpoints.air_temp_night_c == 18
        else:
            with pytest.raises(DesignError, match="air_temp_night_c"):
                make_plan("x", form, inp)


@pytest.mark.parametrize("case", ["shelf_id", "band", "tolerance", "period", "ratio", "power", "nan"])
def test_bad_plan_rejected_before_review(case):
    d = deepcopy(INPUT)
    if case == "shelf_id":
        d["layout"]["shelves"][1]["shelf_id"] = "S1"
    if case == "band":
        d["bands"][0]["variable"] = "unknown"
    if case == "tolerance":
        d["bands"][0]["abs_tol"] = -1
    if case == "period":
        d["bands"][0]["persist_days"] = 0
    if case == "ratio":
        d["replicate_target"]["detect_ratio"] = 1
    if case == "power":
        d["replicate_target"]["power"] = 1
    if case == "nan":
        d["setpoints"]["ph"] = float("nan")
    with pytest.raises(ValueError):
        make_plan("x", PurposeForm.model_validate(F.FORM), Round0Input.model_validate(d))


def test_changed_plan_or_changed_target_blocks_export(designed):
    st = designed
    sheet = st.submit_round0(dict(INPUT, duration_days=30))
    with pytest.raises(StageError):
        st.export_config()
    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("DESIGN", 1)
    assert st.export_config().is_file()
    st.submit_form(dict(F.FORM, yield_floor_g_per_plant=55))
    assert not st.status()["DESIGN"]
    with pytest.raises(StageError):
        st.export_config()


def test_cultivation_cannot_switch_plan_or_continue_after_target_change(designed):
    st = designed
    lab = VirtualLab(CROP, 7)
    st.start_cultivation(lab)
    st.run_days(lab, 1)
    with pytest.raises(StageError):
        st.submit_round0(dict(INPUT, duration_days=30))
    st.submit_form(dict(F.FORM, yield_floor_g_per_plant=55))
    with pytest.raises(StageError):
        st.run_days(lab, 1)
    assert lab.state["day"] == 1


def test_daily_monitor_counts_only_consecutive_days(designed):
    def readings(day):
        return [Reading(day=day, variable="rh_pct", room_id="R1", sensor_id="RH", value=80)]
    mon = Monitor(designed.plan)
    assert not mon.check(readings(1), lambda: "a")
    mon = Monitor(designed.plan, mon.state())
    assert not mon.check(readings(3), lambda: "a")
    assert len(mon.check(readings(4), lambda: "a")) == 1


def test_each_same_day_anomaly_gets_review_and_later_fault_stays_active(designed):
    st = designed
    faults = [dict(kind="HVAC_FAILURE", start_day=1, delta=4.0), dict(kind="EC_DRIFT", start_day=1, delta=2),
              dict(kind="HVAC_FAILURE", start_day=4, delta=5.0)]
    for version, day in [(1, 1), (2, 1), (3, 4)]:
        lab = VirtualLab(CROP, 7, faults, st.dir / "vf.json")
        st.start_cultivation(lab)
        result = st.run_days(lab)
        assert (result["status"], result["day"]) == ("ANOMALY", day)
        assert st._cult()["pending"]["anomaly"]["anomaly_id"] == f"ANO-{version:04d}"
        assert st.run_days(lab)["status"] == "WAITING_REVIEW"
        fill_sheet(result["sheet"], "APPROVED", "sim")
        st.apply_review("OPERATION_EVENT", version)
    assert st.run_days(lab)["status"] == "DONE"
    assert [ev["applied_day"] for ev in st._cult()["events"]] == [1, 1, 4]
    # 방 2개(R1·R2) × 방 측정 6종 + 선반 2개 × 광량 1 = 14개/일 (2026-12-13 독립 공간: 방마다 측정값을 낸다)
    assert len(st._p("readings.jsonl").read_text().splitlines()) == 36 * 14


def test_modified_approved_correction_never_reaches_adapter(designed):
    st = designed
    lab = VirtualLab(CROP, 7, [dict(kind="HVAC_FAILURE", start_day=1, delta=4)])
    st.start_cultivation(lab)
    event = st.run_days(lab)
    fill_sheet(event["sheet"], "APPROVED", "sim")
    st.apply_review("OPERATION_EVENT", 1)
    state = st._cult()
    state["pending"]["proposal"]["restore_to"] = 36
    st._write("cultivation.json", state)
    with pytest.raises(StageError):
        st.run_days(lab)
    assert not lab.state["resolved"] and lab.state["day"] == 1


def test_reimport_and_relock_require_new_approval(designed):
    st = designed
    h, g = _data(st)
    st.import_measurements(h, g)
    _approve_lock(st)
    fill_sheet(st.analyze(), "APPROVED", "sim", "중단", cultivar_decision="STOP")
    st.apply_review("TARGET", 3)
    h[0].fresh_weight_g = 9999
    st.import_measurements(h, g)
    sheet2 = st.lock_data()
    assert _version(sheet2) == 2
    with pytest.raises(StageError):
        st.analyze()
    assert not st.status()["DATA_LOCK"] and not st.status()["TARGET_v3"]
    with pytest.raises(StageError):
        st.apply_review("DATA_LOCK", 1)
    fill_sheet(sheet2, "APPROVED", "sim")
    st.apply_review("DATA_LOCK", 2)
    assert st.analyze().is_file()
    assert st._read("baseline_report.json")["data_lock_id"] == "LOCK-000002@v2"
    assert not st.approved("TARGET", 3)


@pytest.mark.parametrize("change", ["csv", "edits", "bundle", "evidence"])
def test_analysis_rechecks_lock_inputs(designed, change):
    st = designed
    st.import_measurements(*_data(st))
    _approve_lock(st)
    if change == "csv":
        p = st._p("data/harvest.csv")
        p.write_text(p.read_text().replace("S1-r1c1,S1,", "S1-r1c1,S1,1", 1))
    elif change == "evidence":
        db = st._read("evidence_db.json")
        db["evidence_table"]["bundles"] = []
        st._write("evidence_db.json", db)
    else:
        file = f"data/lock_{change}.json"
        data = st._read(file)
        data["exclusions"]["S1-r1c1"] = "수정"
        st._write(file, data)
    with pytest.raises(StageError):
        st.analyze()
    assert not st.approved("DATA_LOCK")
    assert not st._p("baseline_report.json").exists()


def test_measurements_changed_while_lock_sheet_open(designed):
    st = designed
    h, g = _data(st)
    st.import_measurements(h, g)
    sheet = st.lock_data()
    fill_sheet(sheet, "APPROVED", "sim")
    h[0].fresh_weight_g += 1
    st.import_measurements(h, g)
    with pytest.raises(StageError):
        st.apply_review("DATA_LOCK", 1)


@pytest.mark.parametrize("case", ["empty", "duplicate_h", "duplicate_g", "unit", "shelf", "sample", "foreign"])
def test_invalid_measurements_do_not_enter_analysis(designed, case):
    st = designed
    h, g = _data(st)
    if case == "empty":
        h, g = [], []
    if case == "duplicate_h":
        h.append(h[0])
    if case == "duplicate_g":
        g.append(g[0])
    if case == "unit":
        g[1].unit = "mg_per_g_dw"
    if case == "shelf":
        h[0].shelf_id = "S2"
    if case == "sample":
        g[-1].sample_id = g[0].sample_id
    if case == "foreign":
        g[0].plant_id = "unknown"
    with pytest.raises(StageError):
        st.import_measurements(h, g)
        _approve_lock(st)
    assert not st.approved("DATA_LOCK")


@pytest.mark.parametrize("edits", [
    {"exclusions": [{"id": "nonexistent", "reason": "시험"}]},
    {"exclusions": [{"id": "S1-r1c1", "reason": " "}]},
    {"compound_mappings": [{"raw": "nonexistent", "compound_id": "linalool", "reason": "시험"}]},
    {"typo": [{"id": "S1-r1c1", "reason": "시험"}]},
])
def test_rejects_invalid_lock_edits_without_changing_files(designed, edits):
    st = designed
    st.import_measurements(*_data(st))
    sheet = st.lock_data()
    before = st._read("data/lock_edits.json")
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "시험", edits=edits)
    with pytest.raises(StageError):
        st.apply_review("DATA_LOCK", 1)
    assert st._read("data/lock_edits.json") == before


def test_missing_compound_is_not_measured_nondetection(designed):
    st = designed
    h, g = _data(st)
    st.import_measurements(h, [r for r in g if r.compound_raw != "Eugenol"])
    with pytest.raises(StageError, match="목표 성분 행이 하나도 없는 선반"):   # 2026-12-17 점검: 사유 없이 승인 불가
        _approve_lock(st)
    _approve_lock(st, "유제놀 행이 없음을 확인했다(시험)")
    st.analyze()
    result = st._read("feasibility_3.json")[0]
    per = {c["compound_id"]: c for c in result["per_compound"]}
    assert per["eugenol"]["baseline"] is None and per["eugenol"]["below_lod_baseline"] is None
    assert per["estragole"]["below_lod_baseline"] is True
    assert result["verdict"] == "INSUFFICIENT_EVIDENCE"


def test_unknown_shelf_variance_is_not_zero():
    assert shelves_needed(.01, None, 6, INPUT["replicate_target"]) is None
    assert shelves_needed(.01, 0., 6, INPUT["replicate_target"]) == 2


@pytest.mark.parametrize("text,ids", [("관측값 53.84%", []), ("관측값 2%", ["N:a"]),
                                      ("관측값 5384%", ["N:a"]), ("관측값 53.84%", ["N:n"])])
def test_draft_checks_only_cited_numbers(text, ids):
    draft = InterpretationDraft(sentences=[InterpretationSentence(sentence_id="S", text=text, cited_ids=ids)],
                                limitations=[InterpretationSentence(sentence_id="L", text="선반 2개", cited_ids=["N:n"])])
    result = check_interpretation(draft, {"N:a": 53.84, "N:n": 2.}, "PARTIAL")
    assert not result["passed"] and "S" not in result["kept"]


def test_tampered_snapshot_blocks_target_approval(designed):
    st = designed
    st.import_measurements(*_data(st))
    _approve_lock(st)
    sheet = st.analyze()
    snapshot = st._read("data/locks/v1.json")
    snapshot["rows"]["g"][0]["conc"] = 9999
    st._write("data/locks/v1.json", snapshot)
    fill_sheet(sheet, "APPROVED", "sim", "중단", cultivar_decision="STOP")
    with pytest.raises(StageError):
        st.apply_review("TARGET", 3)
    assert not st.status()["DATA_LOCK"]


def test_unmapped_or_fully_excluded_data_cannot_be_approved(designed):
    st = designed
    h, g = _data(st)
    st.import_measurements(h, g)
    sheet = st.lock_data()
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "오염",
               edits={"exclusions": [{"id": p, "reason": "오염"} for p in st.plan.gcms_samples]})
    with pytest.raises(StageError):
        st.apply_review("DATA_LOCK", 1)
    assert not st._read("data/lock_edits.json")["exclusions"]
    st.import_measurements(h, [r for r in g if r.compound_raw == "alpha-Humulene"])
    sheet = st.lock_data()
    fill_sheet(sheet, "APPROVED", "sim")
    with pytest.raises(StageError):
        st.apply_review("DATA_LOCK", _version(sheet))


@pytest.mark.parametrize("shelves", [1, 2])
def test_count_gcms_shelves_even_without_fresh_weights(designed, shelves):
    st = designed
    h, g = _data(st)
    for row in h:
        row.fresh_weight_g = None
    if shelves == 1:
        g = [row for row in g if row.plant_id.startswith("S1-")]
    st.import_measurements(h, g)
    _approve_lock(st)
    st.analyze()
    report = st._read("baseline_report.json")
    assert report["fresh_weight"] is None
    draft = st._read("interpretation.json")["draft"]
    assert f"선반 {shelves}개" in draft["limitations"][0]["text"]
    if shelves == 1:
        assert report["shelves_needed_max"] is None
        assert "추정할 수 없다" in draft["limitations"][0]["text"]


def test_duplicate_header_does_not_overwrite_saved_measurements(designed):
    st = designed
    st.import_measurements(*_data(st))
    source = st._p("data/harvest.csv")
    old = source.read_text()
    bad = st._p("duplicate.csv")
    bad.write_text("\n".join(line + (",fresh_weight_g" if i == 0 else ",9999")
                             for i, line in enumerate(old.splitlines())))
    with pytest.raises(StageError):
        st.import_measurements(bad, st._p("data/gcms.csv"))
    assert source.read_text() == old


def test_duplicate_sentence_ids_cannot_restore_rejected_text():
    a = InterpretationSentence(sentence_id="one", text="선반 2개", cited_ids=["N:n"])
    b = InterpretationSentence(sentence_id="one", text="선반 999개", cited_ids=["N:n"])
    draft = InterpretationDraft(sentences=[a, b], limitations=[a, a])
    result = check_interpretation(draft, {"N:n": 2.}, "PARTIAL")
    assert not result["passed"] and result["kept"] == []


def test_rejected_correction_is_recorded_without_changing_setting(designed):
    st = designed
    lab = VirtualLab(CROP, 7, [dict(kind="HVAC_FAILURE", start_day=1, delta=4)])
    st.start_cultivation(lab)
    event = st.run_days(lab)
    fill_sheet(event["sheet"], "REJECTED", "sim", "재측정")
    st.apply_review("OPERATION_EVENT", 1)
    assert st.run_days(lab, 1) == {"status": "RUNNING", "day": 2}
    assert st._cult()["events"][0]["decision"] == "REJECTED"
    assert lab.state["resolved"] == [] and st.plan.setpoints.air_temp_day_c == 24


def test_csv_roundtrip_preserves_missing_values_and_prior_lock(designed):
    st = designed
    h, g = _data(st)
    st.import_measurements(h, g)
    _approve_lock(st)
    first = st._read("data/locks/v1.json")
    st.import_measurements(st._p("data/harvest.csv"), st._p("data/gcms.csv"))
    _approve_lock(st)
    second = st._read("data/locks/v2.json")
    assert first == st._read("data/locks/v1.json")
    assert first["rows"] == second["rows"]
    assert any(r["conc"] is None for r in second["rows"]["g"])
    assert first["bundle"]["version"] == 1 and second["bundle"]["version"] == 2


def test_light_correction_stays_on_approved_shelf(designed):
    st = designed
    lab = VirtualLab(CROP, 7, [dict(kind="LIGHT_DIM", start_day=1, delta=-.6)])
    st.start_cultivation(lab)
    r = st.run_days(lab)
    for shelf, decision in [("S1", "APPROVED"), ("S2", "REJECTED")]:
        assert st._cult()["pending"]["proposal"]["scope"] == shelf
        fill_sheet(r["sheet"], decision, "sim", "선반별 검수")
        st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
        r = st.run_days(lab, 1)
    readings = [Reading.model_validate_json(line) for line in st._p("readings.jsonl").read_text().splitlines()]
    light = {r.shelf_id: r.value for r in readings if r.day == 2 and r.variable == "ppfd_umol_m2_s"}
    assert 225 <= light["S1"] <= 275 and light["S2"] < 225
