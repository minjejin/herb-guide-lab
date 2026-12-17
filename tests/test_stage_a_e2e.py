"""A 단계 1~4번 종단 시험(모의 모드, 가짜 논문 5편)."""
import json

import pytest

from herb_ai.domain.literature import Publication
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_a.pipeline import StageA, StageError, fill_sheet
from tests.fixtures.stage_a import papers as F


@pytest.fixture
def stage(tmp_path):
    st = StageA(tmp_path / "p", tmp_path / "c", MockLLMClient(F.registry()), actor="SIMULATED")
    return st


def _load(st, name):
    return json.loads((st.dir / name).read_text(encoding="utf-8"))


def _setup_sources(st):
    for k, p in F.PUBLICATIONS.items():
        st.add_publication(Publication.model_validate(p), role=F.ROLES[k])
        st.add_source_text(k, F.SOURCES[k], "fixture")


def run_to_evidence(st):
    fill_sheet(st.submit_form(F.FORM), "APPROVED", "sim")
    st.apply_review("REQUIREMENTS", 1)
    _setup_sources(st)
    fill_sheet(st.run_chemotype(), "APPROVED", "sim")
    st.apply_review("TARGET", 1)
    fill_sheet(st.screen(), "APPROVED", "sim")
    st.apply_review("SCREENING", 1)
    return st.extract()


def test_full_stage_a_flow(stage):
    st = stage
    sheet = run_to_evidence(st)

    f1 = _load(st, "feasibility_1.json")[0]
    assert f1["stage"] == 1 and f1["provisional"] is True
    assert f1["cultivar_chemotype"] == "리날룰형"
    assert f1["verdict"] == "NOT_ASSESSED"

    scr = _load(st, "screening.json")["results"]
    assert {k: v["decision"] for k, v in scr.items()} == {
        "fx:p1": "INCLUDE", "fx:p2": "INCLUDE", "fx:p3": "INCLUDE", "fx:p4": "EXCLUDE"}
    assert any("S3" in r for r in scr["fx:p4"]["reasons"])

    ext = _load(st, "extraction.json")
    assert all(a["valid"] for a in ext["answers"])
    assert all(a["quote_status"] in ("VERIFIED", "NOT_REQUIRED") for a in ext["answers"])
    groups = {r["publication_key"]: r["group_id"] for r in ext["records"]}
    assert groups["fx:p1"] == groups["fx:p3"] != groups["fx:p2"]   # 마지막 저자 같음

    table = _load(st, "evidence_table.json")
    by = {(b["factor"], b["outcome"]): b for b in table["bundles"]}
    lin = by[("LIGHT_QUALITY", "linalool@DW")]
    assert lin["certainty"] == "HIGH"           # 2개 → 낮춤, 서로 다른 그룹 2곳 → 되돌림
    assert lin["direction"] == "UP"
    eug = by[("UV", "eugenol@DW")]
    assert eug["certainty"] == "VERY_LOW"       # 1개 + 높음 위험만
    assert "AROMA_GROWTH_TRADEOFF" in eug["flags"]
    assert table["assessments"]["fx:p1#E1"]["risk"] == "CONCERN"   # R1 완화(재현·교대)
    assert table["assessments"]["fx:p3#E1"]["risk"] == "HIGH"
    assert table["assessments"]["fx:p3#E1"]["pre_harvest_short"] is True

    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("EVIDENCE_TABLE", 1)
    db_path = st.save_evidence_db()
    db = json.loads(db_path.read_text(encoding="utf-8"))
    assert db["publications"]["fx:p1"]["link"] == "https://example.org/fx:p1"
    assert db["publications"]["fx:p1"]["source_hash"].startswith("sha256:")
    # 원문 전체 글자는 근거 DB에 없다(인용하지 않은 문장)
    assert "with a 16 h photoperiod" not in db_path.read_text(encoding="utf-8")

    sheet2 = st.feasibility_stage2()
    f2 = _load(st, "feasibility_2.json")[0]
    assert f2["stage"] == 2 and f2["provisional"] is False
    assert f2["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert any(t.startswith("R-F2") for t in f2["rule_trace"])

    # 근거 부족 판정은 강행 사유 없이 승인할 수 없다
    fill_sheet(sheet2, "APPROVED", "sim")
    with pytest.raises(StageError):
        st.apply_review("TARGET", 2)
    fill_sheet(sheet2, "APPROVED", "sim", "0차수 실측(3차 판정)까지 판단을 미룬다", override_feasibility=True)
    rec = st.apply_review("TARGET", 2)
    assert rec.override_feasibility and rec.actor == "SIMULATED"

    gone = st.purge_sources()
    assert set(gone) == set(F.PUBLICATIONS)
    assert st.corpus.get("fx:p1") is None
    assert all(st.status().values())


def test_gates_block_out_of_order(stage):
    st = stage
    fill_sheet(st.submit_form(F.FORM), "APPROVED", "sim")
    st.apply_review("REQUIREMENTS", 1)
    _setup_sources(st)
    with pytest.raises(StageError):
        st.screen()                      # TARGET v1 승인 전
    st.run_chemotype()
    with pytest.raises(StageError):
        st.purge_sources()               # 근거 DB 전에는 원문을 지우지 않는다


def test_stale_sheet_rejected(stage):
    st = stage
    sheet = st.submit_form(F.FORM)
    form2 = dict(F.FORM, yield_floor_g_per_plant=55.0)
    st.submit_form(form2)                # 산출물이 바뀜, 앞 검수지는 낡음
    s = json.loads(sheet.read_text(encoding="utf-8"))
    s["artifact_hash"] = "sha256:old"
    sheet.write_text(json.dumps(s), encoding="utf-8")
    fill_sheet(sheet, "APPROVED", "sim")
    with pytest.raises(StageError, match="바뀌었다"):
        st.apply_review("REQUIREMENTS", 1)


def test_researcher_edits_rerun_rules(stage):
    st = stage
    sheet = run_to_evidence(st)
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "p2와 p1은 같은 공동연구 그룹", edits={
        "group_merges": [{"publications": ["fx:p1", "fx:p2"], "reason": "공동연구"}]})
    st.apply_review("EVIDENCE_TABLE", 1)
    table = _load(st, "evidence_table.json")
    lin = next(b for b in table["bundles"] if b["outcome"] == "linalool@DW")
    assert len(lin["group_ids"]) == 1
    assert lin["certainty"] == "MODERATE"   # 그룹이 하나가 되어 재현성 올림이 사라짐


def test_edit_with_bad_quote_is_refused(stage):
    st = stage
    sheet = run_to_evidence(st)
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "R1 정정", edits={"answer_edits": [{
        "experiment_id": "fx:p2#E1", "question_id": "R1", "answer": "MISMATCH",
        "quote": "this sentence is not in the paper", "location": "p.1", "reason": "정정"}]})
    with pytest.raises(StageError, match="인용문"):
        st.apply_review("EVIDENCE_TABLE", 1)


def _approved_db(st):
    fill_sheet(run_to_evidence(st), "APPROVED", "sim")
    st.apply_review("EVIDENCE_TABLE", 1)
    return st.save_evidence_db()


def test_changed_form_invalidates_completed_approvals(stage):
    _approved_db(stage)
    fill_sheet(stage.feasibility_stage2(), "APPROVED", "sim", "실측 예정", override_feasibility=True)
    stage.apply_review("TARGET", 2)
    assert all(stage.status().values())
    form = stage.submit_form(dict(F.FORM, yield_floor_g_per_plant=55))
    state = stage.status()
    assert not any(state[k] for k in ("REQUIREMENTS", "TARGET_v1", "SCREENING", "EVIDENCE_TABLE",
                                      "evidence_db", "TARGET_v2"))
    with pytest.raises(StageError):
        stage.save_evidence_db()
    fill_sheet(form, "APPROVED", "sim")
    stage.apply_review("REQUIREMENTS", 1)
    with pytest.raises(StageError):
        stage.apply_review("SCREENING", 1)
    assert len(stage.reviews()) == 6


def test_changed_answers_and_reapproval_invalidate_old_sheet(stage):
    sheet = run_to_evidence(stage)
    fill_sheet(sheet, "APPROVED", "sim")
    stage.apply_review("SCREENING", 1)
    with pytest.raises(StageError):
        stage.apply_review("EVIDENCE_TABLE", 1)
    fill_sheet(stage.extract(), "APPROVED", "sim")
    data = _load(stage, "extraction.json")
    data["answers"][0]["quote"] = "바뀐 인용문"
    stage._write("extraction.json", data)
    with pytest.raises(StageError):
        stage.apply_review("EVIDENCE_TABLE", 1)


@pytest.mark.parametrize("override,decision,reason", [
    (False, "STOP", "중단"), ("false", None, "보류"), (True, None, "  ")])
def test_stage2_override_requires_boolean_and_reason(stage, override, decision, reason):
    _approved_db(stage)
    fill_sheet(stage.feasibility_stage2(), "APPROVED", "sim", reason,
               override_feasibility=override, cultivar_decision=decision)
    with pytest.raises(StageError):
        stage.apply_review("TARGET", 2)


def test_researcher_values_must_match_quote(stage):
    sheet = run_to_evidence(stage)
    data = _load(stage, "extraction.json")
    a = next(a for a in data["answers"] if a["question_id"] == "Y1")
    edit = {k: a[k] for k in ("experiment_id", "question_id", "item", "quote", "location", "unit")}
    edit.update(value=9999, reason="수치 확인")
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "수치 확인", edits={"answer_edits": [edit]})
    with pytest.raises(StageError, match="NUMBER_NOT_IN_QUOTE"):
        stage.apply_review("EVIDENCE_TABLE", 1)
    assert _load(stage, "extraction.json") == data
    edit.update(value=a["value"])
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "수치 확인", edits={"answer_edits": [edit]})
    stage.apply_review("EVIDENCE_TABLE", 1)
    assert stage.approved("EVIDENCE_TABLE")
    assert any(a["edited_by_researcher"] for a in _load(stage, "extraction.json")["answers"])


def test_db_change_blocks_assessment_and_purge(stage):
    _approved_db(stage)
    db = _load(stage, "evidence_db.json")
    db["evidence_table"]["bundles"] = []
    stage._write("evidence_db.json", db)
    with pytest.raises(StageError):
        stage.feasibility_stage2()
    with pytest.raises(StageError):
        stage.purge_sources()
    assert stage.corpus.get("fx:p1")


def test_replacement_source_is_neither_approved_nor_purged(stage):
    _approved_db(stage)
    stage.add_source_text("fx:p1", ["새 원문"], "new")
    assert stage.approved("SCREENING")
    assert not stage.approved("EVIDENCE_TABLE")
    with pytest.raises(StageError):
        stage.purge_sources()
    with pytest.raises(StageError):
        stage.rebuild_evidence_table()
    assert stage.corpus.get("fx:p1").pages == ["새 원문"]


def test_purge_leaves_unreviewed_files_and_retains_citations(stage):
    _approved_db(stage)
    stage.add_source_text("fx:p4", ["교체된 제외 문헌"], "new")
    assert "fx:p4" not in stage.purge_sources()
    db = _load(stage, "evidence_db.json")
    assert db["chemotype"]["answers"] and db["screening"]["answers"]
    assert all(db["publications"][k]["source_hash"] for k in F.PUBLICATIONS)
    assert stage.feasibility_stage2().exists()


def test_source_paths_do_not_collide(stage):
    for k in ("", ".", "..", "  "):
        with pytest.raises(ValueError):
            stage.corpus.dir_for(k)
    a, b = "doi:10/a_b", "doi:10/a/b"
    stage.add_source_text(a, ["first"], "a")
    stage.add_source_text(b, ["second"], "b")
    assert stage.corpus.get(a).pages == ["first"]
    assert stage.corpus.get(b).pages == ["second"]



def test_unresolved_study_type_waits_for_full_text(stage):
    stage.client.register("screen", "fx:p1", {"answers": []})
    sheet = run_to_evidence(stage)
    assert "fx:p1" in stage.included()
    table = _load(stage, "evidence_table.json")
    assert "fx:p1#E1" in table["excluded_experiments"]
    assert all(c["experiment_id"] != "fx:p1#E1" for c in table["cells"])
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "원문 확인", edits={"answer_edits": [{
        "experiment_id": "fx:p1#P", "question_id": "S5", "answer": "TREATMENT",
        "quote": F.SOURCES["fx:p1"][0], "location": "p.1", "reason": "처리 실험 확인"}]})
    stage.apply_review("EVIDENCE_TABLE", 1)
    assert any(c["experiment_id"] == "fx:p1#E1" for c in _load(stage, "evidence_table.json")["cells"])


def test_missing_dispersion_keeps_numeric_effect(stage):
    from copy import deepcopy
    draft = deepcopy(F.EXTRACT_DRAFTS["fx:p1"])
    sd = next(a for a in draft["experiments"][0]["answers"] if a["question_id"] == "Y2")
    sd.update(value=None, answer="UNCLEAR", unclear_kind="NOT_STATED", quote=None)
    stage.client.register("extract", "fx:p1", draft)
    run_to_evidence(stage)
    cell = next(c for c in _load(stage, "evidence_table.json")["cells"]
                if c["experiment_id"] == "fx:p1#E1" and c["outcome"] == "linalool@DW")
    assert cell["lnrr"] > 0 and cell["var"] is None and cell["layer"] == "NUMERIC"
    assert cell["quote_status"] == "VERIFIED"


def test_cell_gaps_show_on_the_evidence_sheet(stage):
    """2026-12-17 실제 운영 누락 사례: 포함 논문의 근거 칸 답(V9·Y1·Y4)이 빠지면 다시 물은 뒤에도 검수지에 드러난다."""
    s = json.loads(run_to_evidence(stage).read_text(encoding="utf-8"))
    assert s["summary"]["cell_gaps"] == []                              # 가짜 논문은 답이 다 있다
    reg = F.registry()
    key = stage.included()[0]
    import copy
    d = copy.deepcopy(reg[("extract", key)])
    for e in d["experiments"]:
        e["answers"] = [a for a in e["answers"] if a["question_id"] not in ("V9", "Y1", "Y2", "Y3", "Y4")]
    reg[("extract", key)] = d
    stage.client = MockLLMClient(reg)
    s = json.loads(stage.extract().read_text(encoding="utf-8"))
    assert stage.client.calls.count(("extract", key)) == 2             # 빠진 답을 한 번 다시 물었다
    gaps = [g for g in s["summary"]["cell_gaps"] if g["publication_key"] == key]
    kinds = {g["kind"] for g in gaps}
    assert "NO_CELLS" in kinds and all("V9" in g["reason"] for g in gaps if g["kind"] == "NO_CELLS")
    # 선별(S6)에서 조작 요인으로 답한 요인에 근거 칸이 없으면 따로 드러난다(모의 선별은 S6을 내지 않아 직접 만든다)
    from herb_ai.domain.literature import CriterionAnswer, ExperimentRecord
    from herb_ai.knowledge.criteria import cell_gaps
    from herb_ai.stage_a.pipeline import table_from_json
    ext = _load(stage, "extraction.json")
    s6 = CriterionAnswer(experiment_id=f"{key}#P", question_id="S6", answer="PHOTOPERIOD", quote="q",
                         catalog_version=stage.catalog.version)
    got = cell_gaps([ExperimentRecord.model_validate(r) for r in ext["records"]],
                    [CriterionAnswer.model_validate(a) for a in ext["answers"]] + [s6],
                    table_from_json(_load(stage, "evidence_table.json")), stage.included(), stage.catalog)
    assert {"publication_key": key, "experiment_id": None, "factor": "PHOTOPERIOD",
            "kind": "SCREENED_FACTOR_WITHOUT_CELLS",
            "reason": "선별(S6)에서 조작 요인 PHOTOPERIOD로 답했는데 이 논문에 그 요인 근거 칸이 없다"} in got


def test_empty_extraction_never_authorizes_deletion(stage):
    stage.client = MockLLMClient()
    _approved_db(stage)
    assert not _load(stage, "evidence_db.json")["answers"]
    gaps = json.loads(stage.sheet_path("EVIDENCE_TABLE", 1).read_text(encoding="utf-8"))["summary"]["cell_gaps"]
    assert {g["publication_key"] for g in gaps if g["kind"] == "NO_EXPERIMENTS"} == set(stage.included())
    assert stage.purge_sources() == []
    assert all(stage.corpus.get(k) for k in F.PUBLICATIONS)


def test_retraction_change_invalidates_only_evidence(stage, monkeypatch):
    from herb_ai.knowledge import search
    stage.add_publication(Publication(**dict(F.PUBLICATIONS["fx:p1"], doi="10/p1")), role="CANDIDATE")
    _approved_db(stage)
    monkeypatch.setattr(search, "crossref_status", lambda doi: "RETRACTED")
    assert stage.check_retractions()["fx:p1"] == "RETRACTED"
    assert stage.approved("SCREENING") and not stage.approved("EVIDENCE_TABLE")
    fill_sheet(stage.rebuild_evidence_table(), "APPROVED", "sim")
    stage.apply_review("EVIDENCE_TABLE", 1)
    assert "fx:p1#E1" in _load(stage, "evidence_table.json")["excluded_experiments"]
    with pytest.raises(StageError):
        stage.feasibility_stage2()
    stage.save_evidence_db()
    assert stage.feasibility_stage2().exists()


def test_unknown_edit_or_invalid_duplicate_cannot_change_evidence(stage):
    sheet = run_to_evidence(stage)
    original = _load(stage, "extraction.json")
    for edits in [{"unknown": [{"reason": "확인"}]},
                  {"duplicates": [{"experiment_id": "fx:p1#E1", "duplicate_of": "fx:p1#E1", "reason": "오류"}]},
                  {"duplicates": [{"experiment_id": "fx:p1#E1", "duplicate_of": "missing", "reason": "오류"}]},
                  {"group_merges": [{"publications": ["fx:p1", "fx:p2"], "reason": " "}]},
                  {"group_merges": [{"publications": ["fx:p1", "unknown"], "reason": "오류"}]}]:
        data = _load(stage, "reviews/EVIDENCE_TABLE_v1.json")
        data["edits"] = edits
        stage._write("reviews/EVIDENCE_TABLE_v1.json", data)
        fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "검수")
        with pytest.raises(StageError):
            stage.apply_review("EVIDENCE_TABLE", 1)
        assert not stage.approved("EVIDENCE_TABLE")
        assert _load(stage, "extraction.json") == original
