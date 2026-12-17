"""[결정 E1-b] 보류 뒤 다시 기르기 시험(연구원 확정 2026-12-14).

- 단위: GUIDE_RELEASE 선택 REGROW의 허용 조건(HELD + RESEARCHER_CHOICE + 끝나지 않음 + 작기 상한), 합친 E 판정(두 E 작기의
  확정 조합 트레이를 한 집단으로), 패널원별로 합친 관능 짝 차이.
- 끝까지 흐름(모의 모드 + 가상 재배 시설): 첫 E 작기의 확정 조합 GC-MS 시료를 잠금에서 빼 판정 보류(HELD)를 만들고,
  REGROW를 사유와 함께 승인하고, 두 번째 E 작기를 길러 합친 판정으로 마친다. 보류에서 보고서만(REPORT_ONLY)도 지금처럼 끝난다.
모든 계수·임계값·설정값·점수는 예시값(가정값)이고 결과는 실제 연구 결과가 아니다.
"""
from __future__ import annotations

import csv
import json
import shutil

import pytest

from herb_ai.domain.round_e import EGateResult, EProvisional, EVerdict, SensoryKey, SensoryScoreRow
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_d import combo as cb
from herb_ai.stage_e import cli as e_cli
from herb_ai.stage_e import judge as jd
from herb_ai.stage_e import sensory as sn
from herb_ai.stage_e import verdict as vd
from herb_ai.stage_e.pipeline import StageE
from tests.fixtures.stage_e import D_INPUT, FINALIST, FORM, REF_KEYS, composition, tray
from tests.test_stage_b import _version
from tests.test_stage_d_combo_flow import D_SEED_BASE, _client, cultivate, sheet_of
from tests.test_stage_e_pipeline import B6_WORDS, _finalize, _vf, design, sensory
from virtual_farm import run as vf_run
from virtual_farm.sensory import write_panel_csv

# ---------------------------------------------------------------- 단위: 선택 허용 조건


def _verdict(acc="HELD", outcome="REPORT_ONLY"):
    return EVerdict(outcome=outcome, conditions={"E_RUN_MEETS": acc == "MEETS"}, reasons=[], e_acceptance=acc,
                    sensory_status="PASS", d_meets_count=2, rounds_meeting_required=2, final_rule="E_RUN_ONLY")


def test_regrow_option_only_when_held_and_researcher_choice():
    p = EProvisional()
    assert p.regrow_on_hold == "RESEARCHER_CHOICE" and p.regrow_max_e_runs == 3          # [결정 E1-b], [임시 결정 E1-b-cap]
    ok, _ = vd.regrow_allowed(_verdict(), p, n_e_runs=1, final=False)
    assert ok and vd.allowed_options(_verdict(), regrow=ok) == ["REPORT_ONLY", "REGROW"]
    assert vd.downgrade_only(_verdict(), "REGROW", regrow=True) == "REGROW"
    # NONE이면 늘 보고서만
    no, why = vd.regrow_allowed(_verdict(), EProvisional(regrow_on_hold="NONE"), n_e_runs=1, final=False)
    assert not no and "NONE" in why
    # 보류가 아니면(FAILS·BORDERLINE·MEETS) 보고서만
    for acc, out in (("FAILS", "REPORT_ONLY"), ("BORDERLINE", "REPORT_ONLY"), ("MEETS", "REPORT_ONLY"),
                     ("MEETS", "E_CONFIRMED")):
        assert not vd.regrow_allowed(_verdict(acc, out), p, n_e_runs=1, final=False)[0]
    # E 단계가 끝났거나 작기 상한에 이르면 거부
    assert not vd.regrow_allowed(_verdict(), p, n_e_runs=1, final=True)[0]
    assert vd.regrow_allowed(_verdict(), p, n_e_runs=2, final=False)[0]
    assert not vd.regrow_allowed(_verdict(), p, n_e_runs=3, final=False)[0]
    with pytest.raises(vd.VerdictError, match="REGROW"):
        vd.downgrade_only(_verdict(), "REGROW", regrow=False)
    assert vd.allowed_options(_verdict("MEETS", "E_CONFIRMED"), regrow=False) == ["RELEASE", "REPORT_ONLY"]


def test_old_input_without_new_fields_still_validates():
    """옛 E 입력(regrow_on_hold NONE, 상한 필드 없음)도 그대로 읽힌다."""
    p = EProvisional.model_validate({"regrow_on_hold": "NONE"})
    assert p.regrow_on_hold == "NONE" and p.regrow_max_e_runs == 3
    with pytest.raises(ValueError):
        EProvisional.model_validate({"regrow_on_hold": "REGROW"})                    # 구현하지 않은 옛 값은 없앴다


# ---------------------------------------------------------------- 단위: 합친 E 판정

RUN_A, RUN_B = 5, 6


def _two_run_trays(gcms_a: int = 3):
    out = [tray(r, s, "TRT001") for r, s in REF_KEYS]
    out += [tray(RUN_A, "S1", FINALIST, fw=60.0, inten=110.0, n_gcms=gcms_a), tray(RUN_A, "S2", "TRT001"),
            tray(RUN_B, "S1", FINALIST, fw=61.0, inten=111.0), tray(RUN_B, "S2", "TRT001")]
    return out


def _judge(ts, more=()):
    comp = composition([t for t in ts if (t.run_no, t.shelf_id) in set(REF_KEYS)])
    planned = {(t.run_no, t.shelf_id): 6 for t in ts}
    run = RUN_B if more else RUN_A
    return jd.judge_e(ts, e_run_no=run, round_no=4, cfm_shelves=["S1"], ctl_shelves=["S2"], cfm_id=FINALIST,
                      ctl_id="TRT001", composition=comp, form=FORM, d_input=D_INPUT, provisional=EProvisional(),
                      planned=planned, more_runs=more)


def test_first_run_with_missing_gcms_is_held_and_pooled_runs_are_judged():
    ts = _two_run_trays(gcms_a=3)
    first = _judge([t for t in ts if t.run_no != RUN_B])
    assert first.cfm["acceptance"] == "HELD" and "HOLD_GCMS" in first.cfm["hold_reason"]
    assert first.e_runs == [RUN_A]
    pooled = _judge(ts, more=[(RUN_A, ["S1"], ["S2"])])
    assert pooled.e_runs == [RUN_A, RUN_B] and pooled.run_no == RUN_B
    assert pooled.cfm["acceptance"] == "MEETS" and pooled.cfm["hold_reason"] is None     # 9/12 ≥ 75%, 9 ≥ 6(예시)
    assert any("합친 E 판정" in x for x in pooled.method_trace)
    # 같은 M_P를 직접 맞춘 결과와 같다: 두 E 작기 확정 조합 → CFM 한 집단, 대조 → E_CTL 한 집단
    gf = jd.group_of_e(e_run_no=RUN_B, cfm_shelves=["S1"], ctl_shelves=["S2"], ref_keys=REF_KEYS, include_e_ctl=False,
                       more_runs=[(RUN_A, ["S1"], ["S2"])])
    assert gf(tray(RUN_A, "S1", FINALIST)) == jd.E_CFM == gf(tray(RUN_B, "S1", FINALIST))
    assert gf(tray(RUN_A, "S2", "TRT001")) == jd.E_CTL == gf(tray(RUN_B, "S2", "TRT001"))
    sel = [t for t in ts if gf(t) is not None]
    per = cb.judge_groups(sel, FORM, D_INPUT, group_of=gf, roles={jd.E_CFM: "CONFIRM_TARGET", jd.E_CTL: "CONTROL"},
                          treatment_of={jd.E_CFM: FINALIST, jd.E_CTL: "TRT001"},
                          planned={(t.run_no, t.shelf_id): 6 for t in ts}, seed_key=RUN_B)
    assert per["results"][jd.E_CFM].model_dump(mode="json") == pooled.cfm
    m = per["model"].outcomes
    o = next(iter(m))
    assert m[o].n_trays[jd.E_CFM] == 2                                                     # 두 트레이를 한 집단으로


def test_e_control_still_out_of_reference_when_pooled():
    """[결정 E1-a] 거짓이면 합친 판정에서도 E 대조 트레이는 기준 자료에 들어가지 않는다(따로 E_CTL)."""
    pooled = _judge(_two_run_trays(), more=[(RUN_A, ["S1"], ["S2"])])
    assert pooled.e_control is not None and pooled.reference_ok


# ---------------------------------------------------------------- 단위: 합친 관능

def _rows(scores: dict[str, tuple[float, float]], key: dict[str, str]) -> list[SensoryScoreRow]:
    """scores: 패널원 → (확정 조합 품질, 대조 품질). 이취는 2로 같다."""
    cfm_code = next(c for c, a in key.items() if a.endswith("CFM"))
    ctl_code = next(c for c, a in key.items() if a.endswith("CTL"))
    out = []
    for pid, (q1, q2) in scores.items():
        out += [SensoryScoreRow(panelist_id=pid, sample_code=cfm_code, quality_score=q1, offflavor_score=2.0,
                                session_date="2026-12-14"),
                SensoryScoreRow(panelist_id=pid, sample_code=ctl_code, quality_score=q2, offflavor_score=2.0,
                                session_date="2026-12-14")]
    return out


def test_pooled_sensory_is_one_paired_difference_per_panelist():
    k1 = {"AAAA": "R4-CFM", "BBBB": "R4-CTL"}
    k2 = {"CCCC": "R5-CFM", "DDDD": "R5-CTL"}
    r1 = _rows({"P01": (6, 5), "P02": (7, 6), "P03": (6, 6)}, k1)
    r2 = _rows({"P01": (8, 5), "P02": (6, 6), "P04": (7, 6)}, k2)
    runs = [sn.SensoryRun(rows=r1, key=SensoryKey(codes=k1), cfm_arm="R4-CFM", ctl_arm="R4-CTL", run_no=4),
            sn.SensoryRun(rows=r2, key=SensoryKey(codes=k2), cfm_arm="R5-CFM", ctl_arm="R5-CTL", run_no=5)]
    res = sn.analyze_runs(runs, protocol=SensoryProtocol_(), provisional=EProvisional(sensory_min_panelists=2),
                          gate=True)
    per = {x["panelist_id"]: x for x in res.per_panelist}
    assert res.n_panelists == 4                                                  # 패널원 하나에 짝 차이 하나
    assert per["P01"]["quality_diff"] == pytest.approx(2.0) and per["P01"]["runs"] == [4, 5]   # (1 + 3) / 2
    assert per["P02"]["quality_diff"] == pytest.approx(0.5)
    assert per["P03"]["runs"] == [4] and per["P04"]["runs"] == [5]
    assert "MEAS:SENS:4:P01" in res.evidence_ids and "MEAS:SENS:5:P01" in res.evidence_ids
    # 작기 하나면 지금까지와 같은 결과
    one = sn.analyze(r1, SensoryKey(codes=k1), cfm_arm="R4-CFM", ctl_arm="R4-CTL", protocol=SensoryProtocol_(),
                     provisional=EProvisional(sensory_min_panelists=2), gate=True, run_no=4)
    assert "runs" not in one.per_panelist[0] and one.n_panelists == 3
    # 한 작기에 자료가 없으면 다른 작기 짝 차이만 쓴다
    part = sn.analyze_runs([runs[0], sn.SensoryRun(rows=None, key=SensoryKey(codes=k2), cfm_arm="R5-CFM",
                                                   ctl_arm="R5-CTL", run_no=5)],
                           protocol=SensoryProtocol_(), provisional=EProvisional(sensory_min_panelists=2), gate=True)
    assert part.n_panelists == 3 and any("작기 5: 관능 점수 자료가 없다" in x for x in part.reasons)


def SensoryProtocol_():
    from herb_ai.domain.round_e import SensoryProtocol
    return SensoryProtocol()


# ---------------------------------------------------------------- 끝까지 흐름

@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("stage_e_regrow")
    _finalize(root)
    return root


@pytest.fixture
def st(built, tmp_path):
    shutil.copytree(built, tmp_path / "proj")
    return StageE(tmp_path / "proj" / "p", tmp_path / "proj" / "c", _client(), actor="SIMULATED")


def _drop_cfm_gcms(st, run, keep: int = 3) -> list[str]:
    """확정 조합 선반 GC-MS 시료를 keep개만 남기고 잠금 제외 항목(사유 포함)으로 뺄 시료 ID 목록."""
    extra = st._e_design()
    cfm_shelf = next(s for s, a in run.shelf_arms.items() if a == extra.cfm_arm)
    scope = st.run_scope(run.run_no)
    shelf_of = {p.plant_id: p.shelf_id for p in scope.plan.plants}
    with st._p(f"{run.run_dir}data/gcms.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    samples = sorted({r["sample_id"] for r in rows if shelf_of.get(r["plant_id"]) == cfm_shelf})
    return samples[keep:]


def grow_held(st) -> int:
    """E 작기를 가상 시설로 기르고, 확정 조합 GC-MS 시료 일부를 잠금에서 빼서(사유 포함) 판정 보류를 만든다."""
    run = st._e_run()
    scope = st.run_scope(run.run_no)
    from tests.test_stage_d_combo_flow import CROP, INPUT, VARIANT
    from virtual_farm.lab import VirtualLab
    lab = VirtualLab(CROP, D_SEED_BASE + 101 * run.run_no, [], scope._p(scope._r("vf.json")), facility_seed=7,
                     anchor_setpoints=dict(INPUT["setpoints"]), truth_variant=VARIANT)
    scope.start_cultivation(lab)
    r = scope.run_days(lab)
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", "sim")
        st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
        r = scope.run_days(lab)
    scope.harvest(lab)
    sheet = scope.lock_data()
    drop = _drop_cfm_gcms(st, run)
    fill_sheet(sheet, "APPROVED_WITH_EDITS", "sim", "시료 손상(시험)",
               edits={"exclusions": [{"id": s, "reason": "시료 손상(시험)"} for s in drop]})
    st.apply_review("DATA_LOCK", _version(sheet))
    return run.run_no


def interpret(st) -> dict:
    """지금 E 작기의 INTERPRETATION v(K+i−1)을 만들어 승인한다."""
    j = st.e_round() + st._attempt() - 1
    p = st.analyze()
    s = sheet_of(p)
    fill_sheet(p, "APPROVED", "sim")
    st.apply_review("INTERPRETATION", j)
    return s


def _guide_sheet(st):
    return sheet_of(st.guide_build())


def _all_e_text(st) -> str:
    out = []
    for p in sorted(st._p("e").rglob("*")):
        if p.is_file() and p.suffix in (".json", ".md", ".csv"):
            out.append(p.read_text(encoding="utf-8"))
    for j in st._e_rounds():
        out.append(st._p(f"d/round{j}/design.json").read_text(encoding="utf-8"))
    return "\n".join(out)


def test_held_then_regrow_then_pooled_verdict_and_report(st):
    k = design(st)
    run1 = grow_held(st)
    sensory(st, seed=11)
    s1 = interpret(st)
    v1 = s1["summary"]["verdict"]
    assert v1["outcome"] == "REPORT_ONLY" and v1["e_acceptance"] == "HELD"
    assert "HOLD_GCMS" in s1["summary"]["gate"]["cfm"]["hold_reason"]
    assert s1["summary"]["regrow"]["allowed_next"] is True
    g = _guide_sheet(st)
    assert g["allowed_options"] == ["REPORT_ONLY", "REGROW"] and g["summary"]["regrow"]["allowed"]
    path = st.sheet_path("GUIDE_RELEASE", 1)
    # 사유 없는 REGROW는 거부
    fill_sheet(path, "APPROVED", "sim", meta_option="REGROW")
    with pytest.raises(StageError, match="사유"):
        st.apply_review("GUIDE_RELEASE", 1)
    # 다시 기르기 전에는 regrow-design이 없다
    with pytest.raises(StageError, match="REGROW"):
        st.regrow_design()
    fill_sheet(path, "APPROVED", "sim", "시료 손상으로 보류. 다시 기를 가치가 있다(시험)", meta_option="REGROW")
    rec = st.apply_review("GUIDE_RELEASE", 1)
    assert rec.meta_option == "REGROW"
    # REGROW는 e/final.json·지식 DB를 쓰지 않고 다시 기르기 기록만 남긴다
    assert not st._p("e/final.json").exists() and not (st.dir.parent / "_knowledge" / "manifest.jsonl").exists()
    rg = st._read("e/regrows.json")
    assert rg[0]["attempt"] == 1 and rg[0]["e_acceptance"] == "HELD" and rg[0]["run_no"] == run1
    assert st.status()["E"]["next"] == "regrow-design"
    with pytest.raises(StageError, match="regrow-design"):
        st.analyze()                                                    # 첫 E 작기는 닫혔다
    with pytest.raises(StageError, match="다시 잠글 수 없다|REGROW"):
        st.run_scope(run1).lock_data(force=True, reason="시험")
    # 두 번째 E 작기: 같은 구성, 새 차수 K+1, 새 맹검 부호
    p2 = st.regrow_design()
    s2 = sheet_of(p2)
    assert s2["kind"] == "DESIGN" and s2["version"] == k + 2 and st._attempt() == 2
    d1, d2 = st._design_d(k), st._design_d(k + 1)
    assert d2.kind == "CONFIRM" and d2.round_no == k + 1 and d2.runs[0].run_no == run1 + 1
    assert [(a.role, a.treatment_id, a.setpoints) for a in d1.arms] == [(a.role, a.treatment_id, a.setpoints)
                                                                         for a in d2.arms]
    x1, x2 = st._e_design(1), st._e_design(2)
    assert x2.reference_hash == x1.reference_hash and x2.finalist_setpoints_hash == x1.finalist_setpoints_hash
    assert x2.attempt == 2 and x2.regrow_review_id == rec.review_id and x2.previous_runs == [run1]
    assert set(x2.sensory_codes).isdisjoint(x1.sensory_codes) or x2.sensory_key_hash != x1.sensory_key_hash
    fill_sheet(p2, "APPROVED", "sim")
    st.apply_review("DESIGN", k + 2)
    assert st._ledger().for_design(d2.design_id)                       # 원장 예측 등록
    run2 = st._e_run().run_no
    cultivate(st, st.run_scope(run2), D_SEED_BASE + 101 * run2)       # 설정 파일 내보내기(가상 시설 시작) 포함
    assert str(run2) in st._read("e/export_hashes.json")
    st.sensory_sheet()
    assert st._p("e/attempt2/sensory_codes.csv").exists()
    out = write_panel_csv(st.dir, st.dir / "e" / "attempt2" / "vs.csv", 12, attempt=2)
    st.import_sensory(out)
    s3 = interpret(st)
    v = s3["summary"]["verdict"]
    gate = EGateResult.model_validate(s3["summary"]["gate"])
    assert gate.e_runs == [run1, run2] and gate.round_no == k + 1
    assert v["n_e_runs"] == 2 and v["e_acceptance"] == "MEETS" and v["outcome"] == "E_CONFIRMED"
    assert all(v["conditions"].values())
    sens = s3["summary"]["sensory"]
    assert {r for x in sens["per_panelist"] for r in x["runs"]} == {run1, run2}
    assert len(sens["per_panelist"]) == len({x["panelist_id"] for x in sens["per_panelist"]})
    s14 = st._p("e/attempt2/docs/S14.md").read_text(encoding="utf-8")
    assert "E 확인 재배 작기 2개" in s14 and "판정 보류(HELD" in s14 and "다시 기르기를 골랐다" in s14
    assert f"작기 {run1}, {run2}" in s14 and "E 작기 1회의 결과" not in s14
    vals = st._read("e/attempt2/slots_S14.json")["values"]
    assert vals["q:e_runs_n"] == "2" and vals["v:regrow1_e_acceptance"] == "HELD"
    g2 = _guide_sheet(st)
    assert g2["version"] == 2 and g2["allowed_options"] == ["RELEASE", "REPORT_ONLY"]
    guide = st._read("e/attempt2/guide/guide.json")
    assert any("E 확인 재배 작기 2개" in x for x in guide["limitations"])
    assert len(guide["validity"]["data_lock_ids"]) == 2
    fill_sheet(st.sheet_path("GUIDE_RELEASE", 2), "APPROVED", "sim", meta_option="RELEASE",
               flag_acks=[{"flag": f, "reason": "시험 확인"} for f in g2["requires_ack"]])
    st.apply_review("GUIDE_RELEASE", 2)
    final = st._read("e/final.json")
    assert final["option"] == "RELEASE" and final["attempt"] == 2 and final["e_runs"] == [run1, run2]
    assert final["regrow_review_ids"] == [rec.review_id]
    kv = st.knowledge_verify()
    assert kv["ok"] and kv["n"] == 3
    rows = [json.loads(x) for x in (st.dir.parent / "_knowledge" / "manifest.jsonl").read_text().splitlines()]
    assert [r["kind"] for r in rows] == ["EXPERIMENT", "VERDICT", "GUIDE"]
    # 앞 작기 승인 사슬은 지금도 유효하다
    for kind, ver in (("DESIGN", k + 1), ("INTERPRETATION", k), ("GUIDE_RELEASE", 1), ("DESIGN", k + 2),
                      ("INTERPRETATION", k + 1), ("GUIDE_RELEASE", 2)):
        assert st.approved(kind, ver) is not None, (kind, ver)
    text = _all_e_text(st)
    for word in B6_WORDS:
        assert word not in text, word
    e = st.status()["E"]
    assert e["attempt"] == 2 and [a["GUIDE_RELEASE"] for a in e["attempts"]] == ["REGROW", "RELEASE"]
    with pytest.raises(StageError, match="끝났다"):
        st.regrow_design()


def test_held_report_only_finalizes_as_before(st):
    design(st)
    grow_held(st)
    sensory(st)
    interpret(st)
    g = _guide_sheet(st)
    assert "REGROW" in g["allowed_options"]
    fill_sheet(st.sheet_path("GUIDE_RELEASE", 1), "APPROVED", "sim", meta_option="REPORT_ONLY")
    assert st.apply_review("GUIDE_RELEASE", 1).meta_option == "REPORT_ONLY"
    assert st._read("e/final.json")["option"] == "REPORT_ONLY" and "attempt" not in st._read("e/final.json")
    kinds = [json.loads(x)["kind"] for x in (st.dir.parent / "_knowledge" / "manifest.jsonl").read_text().splitlines()]
    assert kinds == ["EXPERIMENT", "VERDICT", "REPORT"]
    assert "E 확인 재배 작기 1회의 결과다" in st._p("e/docs/S14.md").read_text(encoding="utf-8")
    with pytest.raises(StageError, match="끝났다"):
        st.regrow_design()


def test_regrow_refused_with_none_and_when_not_held(st):
    design(st, regrow_on_hold="NONE")
    grow_held(st)
    sensory(st)
    interpret(st)
    g = _guide_sheet(st)
    assert g["allowed_options"] == ["REPORT_ONLY"] and not g["summary"]["regrow"]["allowed"]
    fill_sheet(st.sheet_path("GUIDE_RELEASE", 1), "APPROVED", "sim", "다시 기른다(시험)", meta_option="REGROW")
    with pytest.raises(StageError, match="REGROW"):
        st.apply_review("GUIDE_RELEASE", 1)


def test_regrow_refused_when_fails(st):
    from tests.test_stage_e_pipeline import grow
    design(st)
    grow(st, halve_cfm=True)
    sensory(st)
    v = interpret(st)["summary"]["verdict"]
    assert v["e_acceptance"] == "FAILS"
    g = _guide_sheet(st)
    assert g["allowed_options"] == ["REPORT_ONLY"]
    fill_sheet(st.sheet_path("GUIDE_RELEASE", 1), "APPROVED", "sim", "다시 기른다(시험)", meta_option="REGROW")
    with pytest.raises(StageError, match="FAILS"):
        st.apply_review("GUIDE_RELEASE", 1)


def test_cli_and_virtual_farm_regrow_path(built, tmp_path, capsys):
    """명령줄과 가상 시설로 다시 기르기 경로를 돈다: … → GUIDE_RELEASE v1 REGROW → regrow-design → 가상 재배 →
    sensory-sheet → 가상 관능(--sensory) → analyze → INTERPRETATION → guide-build → GUIDE_RELEASE v2 보고서만."""
    pdir, cdir = tmp_path / "projects" / "P", tmp_path / "corpus" / "P"
    shutil.copytree(built / "p", pdir)
    shutil.copytree(built / "c", cdir)
    args = ["--project", "P", "--projects-dir", str(pdir.parent), "--corpus-dir", str(cdir.parent)]
    st = StageE(pdir, cdir, _client(), actor="SIMULATED")
    k = design(st)
    grow_held(st)
    sensory(st)
    interpret(st)
    _guide_sheet(st)
    fill_sheet(pdir / "reviews" / "GUIDE_RELEASE_v1.json", "APPROVED", "sim", "다시 기를 가치가 있다(시험)",
               meta_option="REGROW")
    assert e_cli.main(["review-apply", "--kind", "GUIDE_RELEASE", "--version", "1"] + args) == 0
    capsys.readouterr()
    assert e_cli.main(["status"] + args) == 0
    assert json.loads(capsys.readouterr().out)["E"]["next"] == "regrow-design"
    assert e_cli.main(["regrow-design"] + args) == 0
    fill_sheet(pdir / "reviews" / f"DESIGN_v{k + 2}.json", "APPROVED", "sim")
    assert e_cli.main(["review-apply", "--kind", "DESIGN", "--version", str(k + 2)] + args) == 0
    n = StageE(pdir, cdir, None)._e_run().run_no
    assert e_cli.main(["export-config", "--run", str(n)] + args) == 0
    _vf(pdir, cdir, args, n)
    assert e_cli.main(["lock-data", "--run", str(n)] + args) == 0
    lock_v = StageE(pdir, cdir, None).run_scope(n).lock_version()
    fill_sheet(pdir / "reviews" / f"DATA_LOCK_v{lock_v}.json", "APPROVED", "sim")
    assert e_cli.main(["review-apply", "--kind", "DATA_LOCK", "--version", str(lock_v)] + args) == 0
    assert e_cli.main(["sensory-sheet"] + args) == 0
    assert vf_run.main(["--sensory"] + args) == 0
    assert (pdir / "e" / "attempt2" / "sensory" / "scores.csv").exists()
    assert e_cli.main(["analyze", "--mode", "MOCK"] + args) == 0
    v = json.loads((pdir / "e" / "attempt2" / "verdict.json").read_text(encoding="utf-8"))
    assert v["n_e_runs"] == 2
    fill_sheet(pdir / "reviews" / f"INTERPRETATION_v{k + 1}.json", "APPROVED", "sim")
    assert e_cli.main(["review-apply", "--kind", "INTERPRETATION", "--version", str(k + 1)] + args) == 0
    assert e_cli.main(["guide-build", "--mode", "MOCK"] + args) == 0
    fill_sheet(pdir / "reviews" / "GUIDE_RELEASE_v2.json", "APPROVED", "sim", "보고서만(시험)", meta_option="REPORT_ONLY")
    assert e_cli.main(["review-apply", "--kind", "GUIDE_RELEASE", "--version", "2"] + args) == 0
    capsys.readouterr()
    assert e_cli.main(["status"] + args) == 0
    e = json.loads(capsys.readouterr().out)["E"]
    assert e["final"]["option"] == "REPORT_ONLY" and e["final"]["attempt"] == 2 and e["next"] is None
    assert e_cli.main(["knowledge-verify"] + args) == 0
