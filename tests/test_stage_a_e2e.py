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
