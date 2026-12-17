"""규칙표(선별·화학형·위험·거리·확실성)와 실현 가능성 판정 단위 시험."""
import math

from herb_ai.domain.literature import (
    AnswerItem, Certainty, CriterionAnswer, DataLayer, EvidenceBundle, ExperimentAssessment, QuoteStatus,
)
from herb_ai.domain.purpose import PurposeForm
from herb_ai.feasibility.assess import CultivarBaseline, assess_stage1, assess_stage2
from herb_ai.knowledge.catalogs import load_catalog, load_crop_profile
from herb_ai.knowledge.criteria import (
    AnswerIndex, EvidenceTable, classify_species, compute_chemotype, experiment_risk, screen_decision,
)
from tests.fixtures.stage_a.papers import FORM

CAT = load_catalog("basil-screening-2.2")


def ans(eid, q, a=None, value=None, outcome=None, valid=True):
    return CriterionAnswer(experiment_id=eid, question_id=q, answer=a, value=value, catalog_version="2.2",
                           item=AnswerItem(outcome=outcome) if outcome else None,
                           quote_status=QuoteStatus.VERIFIED, valid=valid)


def test_catalog_and_profile_load():
    prof = load_crop_profile("OCIMUM_BASILICUM__GENOVESE")
    assert prof.criteria_catalog_id == CAT.catalog_id
    ids = {q.id for q in CAT.questions}
    expected = {f"S{i}" for i in range(1, 10)} | {f"E{i}" for i in (1, 2, 3, 5, 6, 7, 8)} | \
        {f"V{i}" for i in range(1, 17) if i != 3} | {f"O{i}" for i in range(1, 9)} | \
        {f"R{i}" for i in range(1, 9)} | {"R6b", "V2N", "Y1", "Y2", "Y3", "Y4"}
    assert expected <= ids and "V3" not in ids and "E4" not in ids


def test_screen_rules():
    p = "pub#P"
    r = screen_decision("pub", [ans(p, "S1", "YES"), ans(p, "S2", "NO")], CAT)
    assert r.decision == "EXCLUDE"
    r = screen_decision("pub", [ans(p, "S1", "UNCLEAR"), ans(p, "S5", "REVIEW_META")], CAT)
    assert r.decision == "TAG_CITATION_TRACE" and "S1_UNCLEAR_TO_FULLTEXT" in r.tags
    r = screen_decision("pub", [ans(p, "S5", "OBSERVATIONAL"), ans(p, "S7", "MICROGREEN")], CAT)
    assert r.decision == "TAG_REFERENCE" and "MICROGREEN_SCOPE" in r.tags
    assert screen_decision("pub", [], CAT).decision == "INCLUDE"   # 불명확은 제외 사유가 아니다
    # NOT_FOUND 답은 쓰지 않는다
    bad = ans(p, "S1", "NO", valid=False)
    assert screen_decision("pub", [bad], CAT).decision == "INCLUDE"


def test_v3_chemotype_rule():
    e = "x#E1"
    assert compute_chemotype([ans(e, "V2", value=50, outcome="linalool"),
                              ans(e, "V2", value=20, outcome="eugenol")], CAT)[0] == "리날룰형"
    assert compute_chemotype([ans(e, "V2", value=40, outcome="linalool"),
                              ans(e, "V2", value=30, outcome="eugenol")], CAT)[0] == "리날룰-유제놀형"
    assert compute_chemotype([ans(e, "V2", value=40, outcome="methyl chavicol")], CAT)[0] == "메틸차비콜형"
    assert compute_chemotype([], CAT) == ("UNCLEAR", False)


def test_species_and_risk():
    assert classify_species("Ocimum basilicum cv. Genovese", CAT) == "REFERENCE"
    assert classify_species("O. basilicum 'Dark Opal'", CAT) == "REFERENCE"
    assert classify_species("Ocimum tenuiflorum", CAT) == "OTHER_IN_GENUS"
    assert classify_species("", CAT) == "UNCLEAR"
    e = "x#E1"
    idx = AnswerIndex([ans(e, "R1", "MISMATCH"), ans(e, "R6", "YES"), ans(e, "R6b", "YES"), ans(e, "R3", "STANDARD_OR_RI")])
    per, overall, trace = experiment_risk(idx, e, "x", CAT)
    assert per["R1"] == "CONCERN" and overall == "CONCERN" and trace
    idx = AnswerIndex([ans(e, "R1", "MISMATCH"), ans(e, "R6", "YES"), ans(e, "R6b", "NO")])
    assert experiment_risk(idx, e, "x", CAT)[1] == "HIGH"
    # R4는 절대 함량 층에만 적용
    idx = AnswerIndex([ans(e, "R4", "NO"), ans(e, "O3", "RELATIVE"), ans(e, "R1", "MATCH")])
    assert "R4" not in experiment_risk(idx, e, "x", CAT)[0]


# ------------------------------------------------------------------ 실현 가능성

def _form(**over):
    d = dict(FORM)
    d.update(over)
    return PurposeForm.model_validate(d)


def _base(values, below=None):
    b = CultivarBaseline(cultivar="Genovese", chemotype="리날룰형", chemotype_estimated=False)
    b.values = values
    b.below_lod = below or {k: False for k in values}
    for k in values:
        b.evidence[k] = [f"LIT:chem#E1:V2"]
    return b


def test_rf1_stage1_provisional_difficult():
    form = _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
        {"compound_id": "linalool", "target_pct": 50}, {"compound_id": "methyl_cinnamate", "target_pct": 5}]})
    base = _base({"linalool": 52.0}, {"linalool": False, "methyl_cinnamate": True})
    r = assess_stage1("F1", form, base, CAT)
    assert r.verdict == "DIFFICULT" and r.provisional
    assert any("R-F1" in t for t in r.rule_trace)
    # 목표가 10×LOD(예시 1%) 미만이면 해당 없음
    form2 = _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
        {"compound_id": "linalool", "target_pct": 50}, {"compound_id": "methyl_cinnamate", "target_pct": 0.5}]})
    assert assess_stage1("F1", form2, base, CAT).verdict == "NOT_ASSESSED"


def _bundle(bid, outcome, lnrr, cert="HIGH", factor="LIGHT_QUALITY"):
    return EvidenceBundle(bundle_id=bid, factor=factor, outcome=outcome, chemotype="리날룰형",
                          outcome_definition="x", stage="ADULT_PRE_FLOWERING", cell_ids=[], experiment_ids=["e#E1"],
                          group_ids=["GRP-001"], pooled_lnrr=lnrr, pooled_ci95=(lnrr - .1, lnrr + .1),
                          direction="UP" if lnrr > 0 else "DOWN", certainty=Certainty(cert),
                          certainty_trace=[], distances={"e#E1": 0})


def _table(bundles):
    a = ExperimentAssessment(experiment_id="e#E1", study_type="TREATMENT", layer=DataLayer.NUMERIC_DISPERSION,
                             chemotype="리날룰형", species_class="REFERENCE", risk_by_question={}, risk="LOW",
                             risk_trace=[], transfer_weight=1.0, stage="ADULT_PRE_FLOWERING")
    return EvidenceTable(assessments={"e#E1": a}, cells=[], bundles=bundles)


def test_stage2_reachable_partial_insufficient():
    form = _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
        {"compound_id": "linalool", "target_pct": 60}, {"compound_id": "eugenol", "target_pct": 10}]})
    base = _base({"linalool": 50.0, "eugenol": 12.0})
    gap = (math.log(60) - math.log(10)) / 2 - (math.log(50) - math.log(12)) / 2
    assert gap > 0
    t = _table([_bundle("B1", "linalool@DW", 0.3), _bundle("B2", "eugenol@DW", -0.3)])
    r = assess_stage2("F2", form, base, t, CAT)
    assert r.verdict == "REACHABLE" and all(c.reachable for c in r.per_compound)
    assert r.best_reachable_distance < 1e-9 < r.baseline_distance

    t = _table([_bundle("B1", "linalool@DW", 0.3)])     # 유제놀 근거 없음 → 절반, R-F2는 초과일 때만
    r = assess_stage2("F2", form, base, t, CAT)
    assert r.verdict == "PARTIAL"

    t = _table([_bundle("B1", "linalool@DW", 0.3, cert="LOW")])  # 확실성 낮음은 쓰지 않는다
    r = assess_stage2("F2", form, base, t, CAT)
    assert r.verdict == "INSUFFICIENT_EVIDENCE"


def test_stage2_uses_only_factors_the_lab_can_test():
    """누락·늦은 발견 점검(2026-12-17): lab_factors를 주면 연구실이 1차수로 시험할 수 없는 요인의 묶음은 이동 폭에 넣지 않는다."""
    form = _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
        {"compound_id": "linalool", "target_pct": 60}, {"compound_id": "eugenol", "target_pct": 10}]})
    base = _base({"linalool": 50.0, "eugenol": 12.0})
    t = _table([_bundle("B1", "linalool@DW", 0.3, factor="UV"), _bundle("B2", "eugenol@DW", -0.3, factor="UV")])
    assert assess_stage2("F2", form, base, t, CAT).verdict == "REACHABLE"
    r = assess_stage2("F2", form, base, t, CAT, lab_factors={"LIGHT_INTENSITY"})
    assert r.verdict != "REACHABLE" and any("UV" in x for x in r.rule_trace)


def test_stage2_cap_and_difficult():
    form = _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
        {"compound_id": "linalool", "target_pct": 90}, {"compound_id": "eugenol", "target_pct": 1}]})
    base = _base({"linalool": 20.0, "eugenol": 40.0})
    t = _table([_bundle("B1", "linalool@DW", 5.0), _bundle("B2", "eugenol@DW", -5.0, factor="UV")])
    r = assess_stage2("F2", form, base, t, CAT)
    lin = next(c for c in r.per_compound if c.compound_id == "linalool")
    assert lin.movable_range_clr[1] - lin.movable_range_clr[0] <= 2 * math.log(4) + 1e-9   # 상한 4배(예시)
    assert r.verdict == "DIFFICULT"


def test_target_composition_is_well_defined():
    import pytest
    from pydantic import ValidationError
    for pairs in [[("linalool", 101)], [("linalool", 30), ("linalool", 30)],
                  [("linalool", 60), ("eugenol", 41)]]:
        with pytest.raises(ValidationError):
            _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
                {"compound_id": k, "target_pct": v} for k, v in pairs]})
    _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
        {"compound_id": "linalool", "target_pct": 100}, {"compound_id": "eugenol", "target_pct": 0}]})


def test_asymmetric_shifts_keep_unchanged_composition_reachable():
    form = _form(target_aroma={"target_type": "COMPONENT_SPEC", "compounds": [
        {"compound_id": "linalool", "target_pct": 50}, {"compound_id": "eugenol", "target_pct": 12}]})
    t = _table([_bundle("B1", "linalool@DW", .60), _bundle("B2", "eugenol@DW", .01)])
    base = _base({"linalool": 50., "eugenol": 12.})
    r = assess_stage2("F2", form, base, t, CAT)
    assert r.verdict == "REACHABLE"
    assert r.best_reachable_distance == r.baseline_distance == 0
    # 같은 비율에서 한 성분만 실제 이동 가능 폭의 끝까지 움직이는 경우
    base = _base({"linalool": 50. * math.exp(-.6), "eugenol": 12.})
    r = assess_stage2("F2", form, base, t, CAT)
    assert r.verdict == "REACHABLE" and r.best_reachable_distance < 1e-12
    base = _base({"linalool": 50. * math.exp(-.7), "eugenol": 12.})
    r = assess_stage2("F2", form, base, t, CAT)
    assert r.verdict != "REACHABLE"
    assert math.isclose(r.best_reachable_distance, .1 / math.sqrt(2))
