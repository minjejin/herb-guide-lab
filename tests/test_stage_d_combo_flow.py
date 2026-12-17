"""D 단계 새 경로(PAIRED_COMBO) 흐름 시험: NEXT_ROUND v2·토의 회차(--revise)·트레이 배정·DESIGN.

C를 짝 배치(PAIRED_SCREEN)로 끝까지 돌린 프로젝트(0차수부터 가상 재배, 정답 변형 V4)를 모듈마다 한 번 만들고 시험마다
복사한다. 요인 수는 변수다: C 조건 수를 바꾼 두 경우(요인 2개, 토의 입력으로 3개)를 매개변수로 돌린다.
모의 LLM, SIMULATED 연구원, 가상 재배 시설만 쓴다. 모든 계수·임계값·설정값은 예시값(가정값)이다.
"""
from __future__ import annotations

import json
import shutil

import pytest

from herb_ai.core.hashing import content_hash
from herb_ai.knowledge.catalogs import DATA_DIR
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_c import pipeline as c_pipeline
from herb_ai.stage_d import combo as cb
from herb_ai.stage_d import combo_flow
from herb_ai.stage_d.pipeline import StageD
from tests.fixtures.stage_a import papers as F
from tests.fixtures.stage_d_forms import REACHABLE_FORM
from tests.test_stage_a_e2e import _setup_sources
from tests.test_stage_b import CROP, INPUT, _version
from virtual_farm.lab import VirtualLab

VARIANT = "V4"                 # 가상 시설 정답 변형(가정값): 요인 효과가 더해지는 정답
R1 = json.loads((DATA_DIR / "templates" / f"round1.{CROP}.json").read_text(encoding="utf-8"))
PAIRED_R1 = {**R1, "layout": "PAIRED_SCREEN", "max_runs": None}
DIN = json.loads((DATA_DIR / "templates" / f"stage_d.{CROP}.json").read_text(encoding="utf-8"))
C_SEED_BASE = 600              # C 작기 n의 가상 시설 시드 = 600 + n(시험 고정)
D_SEED_BASE = 500              # D 작기 n의 가상 시설 시드 = 500 + 101·n(시험 고정)
EDIT = "tray_assignment"

# C 조건에 더하는 시험용 조건(요인 코드, 설정 키, 단위, 처리 수준). 처리 수준은 가정값이다.
# 요인 수를 바꾸려고 조건 선택 결과에 더한다(근거 표에 없는 조건이라 trace에 "시험용 조건"으로 남긴다).
EXTRA_INTENSITY = ("LIGHT_INTENSITY", "ppfd_umol_m2_s", "umol/m2/s", 320.0)
EXTRA_EC = ("EC_NUTRIENT_CONC", "ec_ms_cm", "mS/cm", 2.0)
# 경우: (더할 조건, 토의 입력으로 더할 요인). 첫 next-round의 요인 수 + 더할 요인 수 = 토의 뒤 요인 수
CASES = {
    "factors2": ([EXTRA_INTENSITY], []),
    "factors3": ([EXTRA_INTENSITY, EXTRA_EC], [EXTRA_EC[0]]),
}


# ------------------------------------------------------------------ 도우미

def _client():
    return MockLLMClient(F.registry())


def open_project(root) -> StageD:
    return StageD(root / "p", root / "c", _client(), actor="SIMULATED")


def cultivate(st, scope, seed) -> None:
    """한 작기를 가상 시설로 끝까지 돌리고 이상 사건·잠금을 승인한다(정답 변형 V4)."""
    run = scope is not st
    lab = VirtualLab(CROP, seed, [], scope._p(scope._r("vf.json")), facility_seed=7 if run else None,
                     anchor_setpoints=dict(INPUT["setpoints"]) if run else None, truth_variant=VARIANT)
    scope.start_cultivation(lab)
    r = scope.run_days(lab)
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", "sim")
        st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
        r = scope.run_days(lab)
    scope.harvest(lab)
    sheet = scope.lock_data()
    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("DATA_LOCK", _version(sheet))


def build_paired_c(root, extras) -> StageD:
    """0차수부터 C(짝 배치) 근거 DB v2 저장까지. extras는 조건 선택 결과에 더하는 시험용 조건이다."""
    st = open_project(root)
    fill_sheet(st.submit_form(REACHABLE_FORM), "APPROVED", "sim"); st.apply_review("REQUIREMENTS", 1)
    _setup_sources(st)
    fill_sheet(st.run_chemotype(), "APPROVED", "sim"); st.apply_review("TARGET", 1)
    fill_sheet(st.screen(), "APPROVED", "sim"); st.apply_review("SCREENING", 1)
    fill_sheet(st.extract(), "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    fill_sheet(st.feasibility_stage2(), "APPROVED", "sim", "미룸", override_feasibility=True)
    st.apply_review("TARGET", 2)
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim"); st.apply_review("DESIGN", 1)
    cultivate(st, st, 7)
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    real = c_pipeline.select_conditions

    def with_extras(*a, **kw):
        conds, rejected = real(*a, **kw)
        base, out = conds[0], list(conds)
        for i, (code, key, unit, level) in enumerate(extras, start=len(conds) + 1):
            out.append(base.model_copy(update={
                "condition_id": f"C{i}", "factor_code": code, "setpoint_key": key, "unit": unit,
                "control_value": float(INPUT["setpoints"][key]), "treatment_value": float(level),
                "source_levels": [float(level)], "trace": ["시험용 조건(가정값)"]}))
        return out, rejected

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(c_pipeline, "select_conditions", with_extras)
        fill_sheet(st.propose_round1(PAIRED_R1), "APPROVED", "sim")
        st.apply_review("DESIGN", 2)
    for run in st.design.runs:
        cultivate(st, st.run_scope(run.run_no), C_SEED_BASE + run.run_no)
    fill_sheet(st.analyze_round1(), "APPROVED", "sim"); st.apply_review("INTERPRETATION", 1)
    fill_sheet(st.update_evidence(), "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 2)
    st.save_evidence_db_v2()
    return st


def shelves(st) -> list[str]:
    return sorted(x.shelf_id for x in st.plan.layout.shelves)


def sheet_of(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def proposal(st, k) -> dict:
    return json.loads(st._p(f"d/round{k}/next_round.json").read_text(encoding="utf-8"))


def write_discussion(st, k, data) -> None:
    p = st._p(f"d/round{k}/discussion/input.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def acks(sheet) -> list[dict] | None:
    return [{"flag": f, "reason": "시험 확인"} for f in sheet["requires_ack"]] or None


def approve_next_round(st, k, sheet_path, option=None, target=None, edits=None, reason=None):
    """NEXT_ROUND v(k)를 권고(또는 주어진 선택)대로 승인한다. edits가 있으면 APPROVED_WITH_EDITS."""
    s = sheet_of(sheet_path)
    option = option or s["recommendation"]
    target = target if option is not None and target is not None else (
        s["recommended_target"] if option == s["recommendation"] else None)
    decision = "APPROVED_WITH_EDITS" if edits else "APPROVED"
    fill_sheet(sheet_path, decision, "sim", reason or ("트레이 고름" if edits else None), meta_option=option,
               meta_target=target, flag_acks=acks(s), edits=edits)
    return st.apply_review("NEXT_ROUND", k)


def assignment_for(sheet) -> tuple[str, str | None, list[dict]]:
    """권고에 맞는 연구원 트레이 배정(Python 기본 쌍과 다르게 고를 수 있으면 다르게)."""
    s = sheet["summary"]
    rec, tgt = sheet["recommendation"], sheet["recommended_target"]
    ranked = [c["candidate_id"] for c in s["ranking_confirm_top"]]
    if rec == "CONFIRM_ROUND":
        other = ({"source": "RANK", "ref": ranked[-1], "reason": "순위표 마지막 후보(시험)"} if ranked
                 else {"source": "CTL", "reason": "대조(시험)"})
        return rec, tgt, [{"source": "REGROW", "ref": tgt, "reason": "확인 재배(시험)"}, other]
    assert rec == "CONTINUE" and ranked
    second = ({"source": "RANK", "ref": ranked[1], "reason": "순위표 둘째 후보(시험)"} if len(ranked) > 1
              else {"source": "CTL", "reason": "대조(시험)"})
    return rec, None, [{"source": "RANK", "ref": ranked[0], "reason": "순위표 첫 후보(시험)"}, second]


# ------------------------------------------------------------------ 픽스처

@pytest.fixture(scope="module", params=sorted(CASES))
def built(request, tmp_path_factory):
    extras, include = CASES[request.param]
    root = tmp_path_factory.mktemp(f"combo_{request.param}")
    st = build_paired_c(root, extras)
    assert st.design.round1_input.layout == "PAIRED_SCREEN"
    return {"case": request.param, "root": root, "include": include,
            "conditions": {c.factor_code: c.condition_id for c in st.design.conditions}}


@pytest.fixture
def proj(built, tmp_path):
    dst = tmp_path / "proj"
    shutil.copytree(built["root"], dst)
    return built, open_project(dst)


@pytest.fixture
def at_v2(proj):
    """NEXT_ROUND v2 검수지까지(토의 입력이 있는 경우에는 --revise 회차까지)."""
    built, st = proj
    path = st.next_round(DIN)
    if built["include"]:
        write_discussion(st, 2, {"notes": "다음 요인도 넣어 본다(시험 메모)",
                                 "include_factors": [{"factor_code": f, "reason": "시험"} for f in built["include"]]})
        path = st.next_round(revise=True)
    return built, st, path


# ------------------------------------------------------------------ NEXT_ROUND v2

def test_new_path_sheet_has_tray_assignment_and_no_old_path_items(proj):
    built, st = proj
    path = st.next_round(DIN)
    s = sheet_of(path)
    assert s["summary"]["path"] == "PAIRED_COMBO"
    assert s["edits"] == {EDIT: []}
    assert [r["shelf_id"] for r in s["edits_example"][EDIT]] == shelves(st)
    assert s["recommendation"] in s["allowed_options"]
    assert not st._p("d/round2/surrogate.json").exists() and not st._p("d/round2/retro.json").exists()
    # B6: 작기·선반 보정, 교대·무작위 배치와 그 경고 문구가 없다
    text = json.dumps(s["summary"], ensure_ascii=False)
    for word in ("보정", "교대", "무작위", "선반 효과", "작기 효과"):
        assert word not in text, word
    # SAME_ROUND_CONTROL로 들어온 D 입력은 합친 기준 자료(POOLED_REFERENCE)로 바뀌어 저장된다
    assert DIN["intensity_reference"] == "SAME_ROUND_CONTROL"
    assert json.loads(st._p("d/d_input.json").read_text(encoding="utf-8"))["intensity_reference"] == "POOLED_REFERENCE"


def test_factor_table_and_rankings(at_v2):
    built, st, path = at_v2
    s, prop = sheet_of(path), proposal(st, 2)
    expected = 1 + len(CASES[built["case"]][0])                 # C 첫 조건 + 시험용 조건(모두 요인 표에 든다)
    codes = [f["factor_code"] for f in prop["factors"]]
    assert len(codes) == expected and len(set(codes)) == expected and len(codes) >= 2
    # 후보 = 요인 표의 두 수준 조합 가운데 대조(모두 꺼짐)와 이미 잰 단일 요인 처리를 뺀 것
    n_all = 2 ** len(codes) - 1 - len(codes)
    assert len(prop["candidates"]) == n_all
    ids = {c["candidate_id"] for c in prop["candidates"] if c["filtered_reason"] is None}
    for table in ("confirm", "info"):
        assert sorted(prop["ranking"][table]) == sorted(ids)            # 순위표 두 개는 같은 후보의 다른 순서
    shown = [c["candidate_id"] for c in s["summary"]["ranking_confirm_top"]]
    assert shown == prop["ranking"]["confirm"][:len(shown)]
    cand = {c["candidate_id"]: c for c in prop["candidates"]}
    keys = [(-(cand[i]["p_meet"] or 0.0), -(cand[i]["pred_delta_d"] or 0.0)) for i in prop["ranking"]["confirm"]]
    assert keys == sorted(keys)                                          # 확정 쪽: 충족 확률, 다음 예측 바람직도 차이
    for c in prop["candidates"]:
        assert len(c["factors_on"]) >= 2 and set(c["factors_on"]) <= set(codes)


def test_reference_composition_and_hash(at_v2):
    built, st, path = at_v2
    prop = proposal(st, 2)
    c_controls = sum(1 for run in st.design.runs for arm in run.shelf_arms.values() if arm == "CTL")
    entries = prop["reference"]["entries"]
    assert len(entries) == len(st.plan.layout.shelves) + c_controls         # 0차수 두 트레이 + C 대조 트레이
    assert sorted({e["run_no"] for e in entries})[0] == 0
    # 해시는 구성(작기, 선반, 식물 수, 잠금 ID)만으로 다시 계산된다
    assert prop["reference"]["hash"] == content_hash(entries)
    trays, _ = st._combo_trays(st._rounds_runs(2))
    ref = [t for t in trays if t.treatment_id == cb.CONTROL_ID]
    assert cb.reference_composition(ref).model_dump(mode="json") == prop["reference"]
    status = st.status()["D"]["combo"]
    assert status["reference"] == {"trays": len(entries), "plants": sum(e["n_plants"] for e in entries),
                                   "hash": prop["reference"]["hash"]}
    assert status["path"] == "PAIRED_COMBO" and status["factors"] == [f["factor_code"] for f in prop["factors"]]


def test_c_runs_enter_the_history_as_per_run_judgments(at_v2):
    built, st, path = at_v2
    prop = proposal(st, 2)
    hist = prop["acceptance_history"]
    assert {h["role"] for h in hist} == {"C_CONDITION"} and {h["round_no"] for h in hist} == {1}
    assert len(hist) == len(st.design.conditions)
    assert prop["cumulative"]["measured"]                                # 누적 판정(정보용)도 남는다


def test_plain_next_round_reuses_the_last_revision(at_v2):
    built, st, path = at_v2
    prop1 = proposal(st, 2)
    n1 = len(st._combo_revisions(2))
    st.next_round()                                                      # --revise 없이: 마지막 회차 입력 그대로
    prop2 = proposal(st, 2)
    assert len(st._combo_revisions(2)) == n1 + 1                         # 회차 번호는 계속 는다
    assert prop2["discussion"]["input"] == prop1["discussion"]["input"]
    assert [f["factor_code"] for f in prop2["factors"]] == [f["factor_code"] for f in prop1["factors"]]
    assert prop2["reference"] == prop1["reference"]
    names = [n for _, n in st._combo_revisions(2)]
    assert names == [f"r{i:02d}.json" for i in range(1, len(names) + 1)]


def test_revise_requires_a_valid_input_file(proj):
    built, st = proj
    st.next_round(DIN)
    with pytest.raises(StageError, match="토의 입력"):
        st.next_round(revise=True)                                       # 파일이 없다
    write_discussion(st, 2, {"notes": "x", "unknown_key": 1})
    with pytest.raises(StageError, match="토의 입력을 확인"):
        st.next_round(revise=True)
    write_discussion(st, 2, {"fix_factors": [{"factor_code": "NO_SUCH_FACTOR", "on": True, "reason": "시험"}]})
    with pytest.raises(StageError, match="fix_factors"):
        st.next_round(revise=True)
    assert len(st._combo_revisions(2)) == 1                              # 거부된 회차는 남지 않는다


def test_revise_fix_factor_narrows_candidates(at_v2):
    built, st, path = at_v2
    prop = proposal(st, 2)
    code = prop["factors"][0]["factor_code"]
    write_discussion(st, 2, {"notes": "첫 요인을 켠 조합만 본다(시험 메모)",
                             "include_factors": [{"factor_code": f, "reason": "시험"} for f in built["include"]],
                             "fix_factors": [{"factor_code": code, "on": True, "reason": "시험"}]})
    st.next_round(revise=True)
    new = proposal(st, 2)
    assert new["candidates"] and all(code in c["factors_on"] for c in new["candidates"])
    assert len(new["candidates"]) <= len(prop["candidates"])
    assert new["discussion"]["revise"] is True


def test_revise_after_approval_makes_the_approval_stale(at_v2):
    built, st, path = at_v2
    approve_next_round(st, 2, path)
    assert st.approved("NEXT_ROUND", 2) is not None
    write_discussion(st, 2, {"notes": "다시 본다(시험 메모)",
                             "include_factors": [{"factor_code": f, "reason": "시험"} for f in built["include"]]})
    st.next_round(revise=True)
    assert st.approved("NEXT_ROUND", 2) is None                          # 회차를 더하면 승인이 STALE
    with pytest.raises(StageError):
        st.propose_design()


def test_agent2_gets_every_earlier_revision_of_the_round(at_v2, monkeypatch):
    """연구원 메모 누적(2026-12-17): 에이전트2는 직전 회차만이 아니라 이번 차수 앞 회차 전부의 메모·답변을 받는다."""
    built, st, path = at_v2
    seen = []
    real = combo_flow.slots.agent2_combo
    monkeypatch.setattr(combo_flow.slots, "agent2_combo", lambda ctx, *a, **kw: seen.append(ctx) or real(ctx, *a, **kw))
    inc = [{"factor_code": f, "reason": "시험"} for f in built["include"]]
    for note in ("첫째 추가 메모(시험)", "둘째 추가 메모(시험)"):
        write_discussion(st, 2, {"notes": note, "include_factors": inc})
        st.next_round(revise=True)
    n = len(st._combo_revisions(2))
    hist = seen[-1]["discussion_history"]
    assert [h["revision"] for h in hist] == list(range(1, n))             # 이번 회차(n)를 뺀 앞 회차 전부
    assert hist[-1]["notes"] == "첫째 추가 메모(시험)" and seen[-1]["researcher_notes"] == "둘째 추가 메모(시험)"
    assert seen[-1]["previous_rounds_discussion"] == []                   # 2차수에는 지난 D 차수가 없다


def test_tray_assignment_is_resolved_registered_and_used_by_the_design(at_v2):
    built, st, path = at_v2
    s = sheet_of(path)
    option, target, rows = assignment_for(s)
    rec = approve_next_round(st, 2, path, option, target, edits={EDIT: rows})
    assert rec.decision == "APPROVED_WITH_EDITS" and st.approved("NEXT_ROUND", 2) is not None
    prop = proposal(st, 2)
    assert [r["source"] for r in prop["approved_assignment"]] == [r["source"] for r in rows]
    assert sorted(r["shelf_id"] for r in prop["approved_assignment"]) == shelves(st)
    reg = {r["treatment_id"]: r for r in json.loads(st._p("d/treatments.json").read_text(encoding="utf-8"))}
    for arm in prop["approved_arms"]:
        assert arm["treatment_id"] in reg
    if option == "CONFIRM_ROUND":
        assert {"treatment_id": target, "role": "REGROW"}.items() <= next(
            a for a in prop["approved_arms"] if a["role"] == "REGROW").items()
    d = sheet_of(st.propose_design())["summary"]["design"]
    assert d["kind"] == "COMBO_RUN" and len(d["runs"]) == 1
    assert [(a["arm_id"], a["treatment_id"], a["role"]) for a in d["arms"]] == [
        (a["arm_id"], a["treatment_id"], a["role"]) for a in prop["approved_arms"]]


@pytest.mark.parametrize("bad, match", [
    ("no_reason", "사유"),
    ("other_key", "tray_assignment뿐"),
    ("unknown_rank", "순위표에 없는"),
    ("both_control", "두 트레이가 모두 대조"),
    ("one_row", "두 줄"),
])
def test_bad_tray_assignments_are_refused_before_recording(at_v2, bad, match):
    built, st, path = at_v2
    s = sheet_of(path)
    option, target, rows = assignment_for(s)
    if bad == "no_reason":
        rows = [{**rows[0], "reason": ""}, rows[1]]
    elif bad == "other_key":
        rows = None
    elif bad == "unknown_rank":
        rows = [rows[0], {"source": "RANK", "ref": "NO-SUCH-CANDIDATE", "reason": "시험"}]
        if option == "CONFIRM_ROUND":
            rows = [{"source": "REGROW", "ref": target, "reason": "시험"}, rows[1]]
    elif bad == "both_control":
        rows = [{"source": "CTL", "reason": "시험"}, {"source": "CTL", "reason": "시험"}]
        option, target = "CONTINUE", None
        if "CONTINUE" not in s["allowed_options"]:
            option, target = "CONFIRM_ROUND", s["recommended_target"]
            match = "REGROW|두 트레이가 모두 대조"
    elif bad == "one_row":
        rows = rows[:1]
    edits = {"max_modifications": [3]} if bad == "other_key" else {EDIT: rows}
    fill_sheet(path, "APPROVED_WITH_EDITS", "sim", "시험", meta_option=option, meta_target=target,
               flag_acks=acks(s), edits=edits)
    before = len(st.reviews())
    with pytest.raises(StageError, match=match):
        st.apply_review("NEXT_ROUND", 2)
    assert len(st.reviews()) == before and st.approved("NEXT_ROUND", 2) is None
    assert "approved_arms" not in proposal(st, 2) or not proposal(st, 2)["approved_arms"]


def test_tray_assignment_is_refused_for_a_terminal_option(at_v2):
    built, st, path = at_v2
    s = sheet_of(path)
    assert "STOP" in s["allowed_options"]
    fill_sheet(path, "APPROVED_WITH_EDITS", "sim", "시험", meta_option="STOP", meta_target=None, flag_acks=acks(s),
               edits={EDIT: [{"source": "CTL", "reason": "시험"}, {"source": "CTL", "reason": "시험"}]})
    with pytest.raises(StageError, match="CONTINUE·CONFIRM_ROUND일 때만"):
        st.apply_review("NEXT_ROUND", 2)


# ------------------------------------------------------------------ DESIGN v3

def test_design_uses_the_default_pair_and_registers_predictions(at_v2):
    built, st, path = at_v2
    s = sheet_of(path)
    approve_next_round(st, 2, path)
    prop = proposal(st, 2)
    key = s["recommendation"] if s["recommendation"] == "CONTINUE" else f"CONFIRM_ROUND:{s['recommended_target']}"
    design_sheet = sheet_of(st.propose_design())
    d = design_sheet["summary"]["design"]
    assert [a["treatment_id"] for a in d["arms"]] == [a["treatment_id"] for a in prop["pair_arms"][key]]
    run = d["runs"][0]
    assert run["round_no"] == 2 and sorted(run["shelf_arms"]) == shelves(st)
    assert d["randomization"]["design"] == "COMBO_RUN_FIXED"
    pre = d["preregistration"]
    assert pre["kind"] == "COMBO_RUN" and pre["reference_hash"] == prop["reference"]["hash"]
    assert pre["model_version"] == prop["additive"]["model_version"]
    treated = [a for a in d["arms"] if a["role"] != "CONTROL"]
    assert d["predictions"] and {p["arm_id"] for p in d["predictions"]} == {a["arm_id"] for a in treated}
    assert all(p["reference_basis"] == "POOLED_REFERENCE" for p in d["predictions"])
    assert len(d["predictions"]) == len(treated) * len(pre["metrics"])
    assert design_sheet["edits"] == {}
    # 승인하면 원장 예측이 등록되고 작기 계획이 생긴다
    fill_sheet(st.sheet_path("DESIGN", 3), "APPROVED", "sim")
    st.apply_review("DESIGN", 3)
    assert st._round_gate(2)["ok"]
    plan = st.run_plan(run["run_no"])
    assert plan.run_label and set(plan.shelf_setpoints) <= set(run["shelf_arms"])


def test_design_refuses_when_the_pooled_reference_changed(at_v2):
    built, st, path = at_v2
    approve_next_round(st, 2, path)
    prop = proposal(st, 2)
    prop["reference"]["hash"] = "sha256:" + "0" * 64
    st._p("d/round2/next_round.json").write_text(json.dumps(prop, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(StageError):
        st.propose_design()
