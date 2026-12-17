"""누락·늦은 발견 점검(2026-12-17) B·C 단계 회귀 시험.

검수 기록: docs/reviews/2026-12-17-누락-늦은발견-점검.md. 모의 LLM, SIMULATED 연구원, 가상 재배 시설만 쓴다.
모든 계수·임계값·설정값은 예시값(가정값)이다.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from herb_ai.knowledge.criteria import EvidenceTable
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_b.analysis import map_compounds, target_row_gaps
from herb_ai.stage_c import select as csel
from tests.test_stage_b import CROP, INPUT, stage_b  # noqa: F401 (픽스처)
from tests.test_stage_c_paired import CAT, PAIRED, SP, SPLIT, TEMPLATE_FORM, _table
from virtual_farm.lab import VirtualLab


def test_testable_factors_preview_uses_the_c_filters():
    got = csel.testable_factors(_table(), CAT, TEMPLATE_FORM, SP, PAIRED, SPLIT, "시험")
    assert got["checked"] and "LIGHT_INTENSITY" in got["testable"]
    empty = csel.testable_factors(EvidenceTable(assessments={}, cells=[], bundles=[]), CAT, TEMPLATE_FORM, SP, PAIRED,
                             SPLIT, "시험")
    assert empty["checked"] and empty["testable"] == [] and "막힌다" in empty["note"]
    assert not csel.testable_factors(_table(), CAT, TEMPLATE_FORM, SP, None, SPLIT, "시험")["checked"]


def test_target_row_gaps_lists_shelves_without_any_row_of_a_target():
    plan = SimpleNamespace(plants=[SimpleNamespace(plant_id=p, shelf_id=s)
                                   for p, s in (("a1", "S1"), ("a2", "S1"), ("b1", "S2"))])
    row = lambda p, c: SimpleNamespace(plant_id=p, sample_id=f"G-{p}", compound_raw=c)  # noqa: E731
    gcms = [row("a1", "Linalool"), row("a2", "Linalool"), row("a1", "Eugenol"), row("b1", "Linalool")]
    mapping = {"Linalool": "linalool", "Eugenol": "eugenol"}
    gaps = target_row_gaps(plan, gcms, mapping, set(), ["linalool", "eugenol"])
    assert gaps == [{"compound_id": "eugenol", "shelf_id": "S2", "plants_with_gcms": 1}]
    assert target_row_gaps(plan, gcms, mapping, {"b1"}, ["linalool", "eugenol"]) == []


def test_round0_plan_shows_testable_factors_and_refuses_when_none(stage_b, monkeypatch):
    st = stage_b
    s = json.loads(st.submit_round0(INPUT).read_text(encoding="utf-8"))["summary"]
    assert s["lab_testable_factors"]["checked"] and s["lab_testable_factors"]["testable"]
    st._p("round0_plan.json").unlink()
    monkeypatch.setattr(type(st), "_lab_testable", lambda self, table, r0=None: {
        "checked": True, "testable": [], "not_testable": [{"factor": "UV", "reason": "factor_map 없음"}], "note": "n"})
    with pytest.raises(StageError, match="0차수 계획을 만들지 않는다"):
        st.submit_round0(INPUT)
    assert not st._p("round0_plan.json").exists()


def test_lock_with_target_row_gaps_needs_reason_or_edits(stage_b):
    st = stage_b
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim")
    st.apply_review("DESIGN", 1)
    lab = VirtualLab(CROP, 7, [], st.dir / "vf.json")
    st.start_cultivation(lab)
    assert st.run_days(lab)["status"] == "DONE"
    st.harvest(lab)
    # 목표 성분 하나의 행을 모두 지운다(성분명 매핑 누락이나 내보내기 누락과 같은 상황)
    target = st.form.target_aroma.compounds[0].compound_id
    path = st._p(st._r("data/gcms.csv"))
    _, g, edits = st._measurements()
    mapping, _ = map_compounds(g, st.catalog, edits["compound_mappings"])
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    col = lines[0].rstrip("\r\n").split(",").index("compound_raw")
    path.write_text("".join([lines[0]] + [ln for ln in lines[1:]
                                          if mapping.get(ln.rstrip("\r\n").split(",")[col]) != target]),
                    encoding="utf-8")
    sheet = st.lock_data()
    gaps = json.loads(sheet.read_text(encoding="utf-8"))["summary"]["target_row_gaps"]
    assert {x["compound_id"] for x in gaps} == {target}
    fill_sheet(sheet, "APPROVED", "sim")
    with pytest.raises(StageError, match="목표 성분 행이 하나도 없는 선반"):
        st.apply_review("DATA_LOCK", 1)
    fill_sheet(sheet, "APPROVED", "sim", "실제 미검출(가상 재배 시설 정답에 없는 성분)")
    st.apply_review("DATA_LOCK", 1)
