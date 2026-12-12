"""B 단계(0차수 기준 재배) 시험: 설계·감시·잠금·분석·3차 판정·해석문 검증(모의 모드, 가상 재배 시설)."""
import json
from pathlib import Path

import pytest

from herb_ai.domain.round0 import Round0Input
from herb_ai.knowledge.catalogs import DATA_DIR, load_catalog
from herb_ai.llm.grounding import check_interpretation
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.llm.schemas import InterpretationDraft
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_b.analysis import _anova, shelves_needed
from herb_ai.stage_b.design import DesignError, make_plan
from herb_ai.stage_b.pipeline import StageB
from herb_ai.domain.purpose import PurposeForm
from tests.fixtures.stage_a import papers as F
from tests.test_stage_a_e2e import run_to_evidence
from virtual_farm.lab import VirtualLab

CROP = "OCIMUM_BASILICUM__GENOVESE"
INPUT = json.loads((DATA_DIR / "templates" / f"round0.{CROP}.json").read_text(encoding="utf-8"))


def _version(sheet) -> int:
    return int(Path(sheet).stem.split("_v")[-1])


@pytest.fixture
def stage_b(tmp_path):
    st = StageB(tmp_path / "p", tmp_path / "c", MockLLMClient(F.registry()), actor="SIMULATED")
    sh = run_to_evidence(st)
    fill_sheet(sh, "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    fill_sheet(st.feasibility_stage2(), "APPROVED", "sim", "0차수 실측까지 미룸", override_feasibility=True)
    st.apply_review("TARGET", 2)
    return st


def test_design_is_deterministic_and_checks_ranges():
    form = PurposeForm.model_validate({**F.FORM, "lab_control_ranges": [
        {"variable": "ppfd", "lo": 150, "hi": 400, "unit": "umol_m2_s", "granularity": "shelf"}]})
    inp = Round0Input.model_validate(INPUT)
    p1, p2 = make_plan("P", form, inp), make_plan("P", form, inp)
    assert p1 == p2
    assert len(p1.plants) == 24 and len(p1.gcms_samples) == 12
    for sh in ("S1", "S2"):
        picked = [p for p in p1.plants if p.plant_id in p1.gcms_samples and p.shelf_id == sh]
        assert len(picked) == 6 and any(p.edge for p in picked) and any(not p.edge for p in picked)
    bad = Round0Input.model_validate({**INPUT, "setpoints": {**INPUT["setpoints"], "ppfd_umol_m2_s": 600}})
    with pytest.raises(DesignError, match="조절 범위"):
        make_plan("P", form, bad)
    with pytest.raises(DesignError, match="후보 품종"):
        make_plan("P", form, Round0Input.model_validate({**INPUT, "cultivar": "Other"}))


def test_variance_and_replicates():
    vp, vs, eff = _anova({"A": [0.0, 0.2, -0.2, 0.1], "B": [1.0, 1.2, 0.8, 1.1]})
    assert vp == pytest.approx(0.175 / 6, abs=1e-6) and vs > 0.4 and eff["B"] > 0
    n_small = shelves_needed(0.01, 0.0, 6, {"detect_ratio": 1.2, "alpha": 0.05, "power": 0.8})
    n_big = shelves_needed(0.05, 0.02, 6, {"detect_ratio": 1.2, "alpha": 0.05, "power": 0.8})
    assert n_small == 2 and n_big > n_small


def test_stage_b_full_flow(stage_b):
    st = stage_b
    with pytest.raises(StageError):
        st.export_config()                         # DESIGN 승인 전
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim")
    st.apply_review("DESIGN", 1)
    lab = VirtualLab(CROP, 7, [{"kind": "HVAC_FAILURE", "start_day": 10, "delta": 4.0}], st.dir / "vf.json")
    st.start_cultivation(lab)
    cfg = json.loads((st.dir / "controller_config.json").read_text(encoding="utf-8"))
    assert cfg["export_only"] is True

    r = st.run_days(lab)
    assert r["status"] == "ANOMALY" and r["day"] == 10
    sheet = json.loads(Path(r["sheet"]).read_text(encoding="utf-8"))
    prop = sheet["summary"]["proposal"]
    assert prop["variable"] == "air_temp_day_c" and prop["restore_to"] == 24.0   # 설정값 복귀만
    assert st.run_days(lab)["status"] == "WAITING_REVIEW"                       # 검수 전에는 진행 안 함
    with pytest.raises(StageError):
        st.harvest(lab)
    fill_sheet(r["sheet"], "APPROVED", "sim")
    st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
    r = st.run_days(lab)
    assert r == {"status": "DONE", "day": 36}
    assert st._cult()["events"][0]["applied_day"] == 10

    st.harvest(lab)
    sheet = st.lock_data()
    s = json.loads(sheet.read_text(encoding="utf-8"))["summary"]
    assert s["completeness"]["missing_harvest"] == [] and s["completeness"]["planned_gcms"] == 12
    assert s["unmapped_names"] == ["alpha-Humulene"]          # 미등록 이름은 격리
    with pytest.raises(StageError):
        st.analyze()                                          # 잠금 전
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "이상 개체 제외",
               edits={"exclusions": [{"id": "S1-r1c1", "reason": "줄기 손상"}]})
    st.apply_review("DATA_LOCK", 1)

    sheet3 = st.analyze()
    rep = json.loads((st.dir / "baseline_report.json").read_text(encoding="utf-8"))
    assert rep["chemotype"] == "리날룰형"
    comp = {c["compound_id"]: c for c in rep["compounds"]}
    assert comp["estragole"]["detected_share"] == 0 and comp["estragole"]["shelves_needed"] is None
    assert comp["linalool"]["shelves_needed"] >= 2
    assert any("자유도가 1" in w for w in rep["warnings"])
    assert rep["fresh_weight"]["n"] == 23                      # 제외 1주
    f3 = json.loads((st.dir / "feasibility_3.json").read_text(encoding="utf-8"))[0]
    assert f3["stage"] == 3 and f3["per_compound"][0]["baseline"]["kind"] == "measured"
    interp = json.loads((st.dir / "interpretation.json").read_text(encoding="utf-8"))
    assert interp["status"] == "VALIDATED" and interp["validation"]["removed"] == []

    fill_sheet(sheet3, "APPROVED", "sim")
    with pytest.raises(StageError, match="cultivar_decision"):
        st.apply_review("TARGET", 3)
    fill_sheet(sheet3, "APPROVED", "sim", cultivar_decision="CONFIRM")
    with pytest.raises(StageError, match="override"):          # 근거 부족인데 확정
        st.apply_review("TARGET", 3)
    fill_sheet(sheet3, "APPROVED", "sim", "기준 재배 결과가 목표 조성에 가깝다", override_feasibility=True,
               cultivar_decision="CONFIRM")
    rec = st.apply_review("TARGET", 3)
    assert rec.cultivar_decision == "CONFIRM"
    assert st.status()["TARGET_v3"]


def test_interpretation_validation_removes_bad_sentences():
    from herb_ai.llm.schemas import InterpretationSentence as S
    nums = {"N:a": 53.84, "N:b": 9.0, "N:n": 2.0}
    d = InterpretationDraft(sentences=[
        S(sentence_id="S1", text="a는 53.84%이다.", cited_ids=["N:a"]),
        S(sentence_id="S2", text="a는 60%이다.", cited_ids=["N:a"]),                 # 표에 없는 숫자
        S(sentence_id="S3", text="판정은 REACHABLE이다.", cited_ids=[]),            # 판정 불일치
        S(sentence_id="S4", text="온도 때문에 a가 늘었다.", cited_ids=[]),           # 인과 표현
        S(sentence_id="S5", text="b는 9개다.", cited_ids=["N:zz"])],                # 없는 ID
        limitations=[S(sentence_id="L1", text="선반 2개뿐이다.", cited_ids=["N:n"])])
    r = check_interpretation(d, nums, "INSUFFICIENT_EVIDENCE")
    assert dict(r["removed"]) == {"S2": "NUMBER_NOT_IN_TABLE", "S3": "VERDICT_MISMATCH",
                                  "S4": "CAUSAL_CLAIM", "S5": "UNKNOWN_ID:N:zz"}
    assert r["passed"] is False                                  # 4/6 > 30%


def test_virtual_lab_is_reproducible(stage_b, tmp_path):
    st = stage_b
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim"); st.apply_review("DESIGN", 1)
    outs = []
    for i in range(2):
        lab = VirtualLab(CROP, 3, [], tmp_path / f"s{i}.json")
        lab.start(st.plan)
        for _ in range(st.plan.duration_days):
            lab.step_day()
        outs.append(lab.harvest())
    assert outs[0] == outs[1]
