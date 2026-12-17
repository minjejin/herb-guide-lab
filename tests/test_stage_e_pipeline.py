"""E 단계 끝까지 흐름 시험(모의 모드 + 가상 재배 시설, 정답 변형 V4, 가상 관능 패널).

D 새 경로(PAIRED_COMBO)를 실제로 FINALIZE까지 돌린 프로젝트(tests/test_stage_d_combo_e2e.py와 같은 흐름)를 모듈마다
한 번 만들고 시험마다 복사한다. 가짜 인계 파일을 쓰지 않는다. 모든 계수·임계값·설정값·점수는 예시값(가정값)이고
결과는 실제 연구 결과가 아니다.
"""
from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import pytest

from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_e import cli as e_cli
from herb_ai.stage_e.pipeline import StageE, load_template
from tests.test_stage_b import CROP, INPUT, _version
from tests.test_stage_d_combo_e2e import CASE, _discussion, _run_round
from tests.test_stage_d_combo_flow import (
    CASES, D_SEED_BASE, DIN, EDIT, VARIANT, _client, approve_next_round, build_paired_c, cultivate, open_project, sheet_of,
    write_discussion,
)
from virtual_farm import run as vf_run
from virtual_farm.lab import VirtualLab
from virtual_farm.sensory import write_panel_csv

B6_WORDS = ("CONTROL_DRIFT", "VARIANCE_", "REFERENCE_SENSITIVE", "D_E_INCONSISTENT", "HOLD_ONE_SHELF", "HOLD_UNITS",
            "무작위", "교대", "선반 보정", "작기 보정")


def _finalize(root: Path) -> None:
    """D 새 경로를 FINALIZE까지 실제로 돌리고 인계 파일을 만든다."""
    build_paired_c(root, CASES[CASE][0])
    st = open_project(root)
    k = 2
    st.next_round(DIN)
    write_discussion(st, 2, _discussion())
    path = st.next_round(revise=True)
    s = sheet_of(path)
    target = s["recommended_target"]
    tray = s["summary"]["agent2_pairs"][0]["trays"][0]["tray_id"]
    approve_next_round(st, 2, path, "CONFIRM_ROUND", target,
                       edits={EDIT: [{"source": "REGROW", "ref": target, "reason": "확인 재배"},
                                     {"source": "AGENT2", "ref": tray, "reason": "에이전트2 쌍 초안의 트레이"}]})
    for _ in range(6):
        _run_round(st, k)
        k += 1
        path = st.next_round()
        s = sheet_of(path)
        if s["recommendation"] not in ("CONTINUE", "CONFIRM_ROUND"):
            break
        approve_next_round(st, k, path)
    assert s["recommendation"] == "FINALIZE"
    approve_next_round(st, k, path, "FINALIZE", s["recommended_target"])
    st.handoff()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("stage_e")
    _finalize(root)
    return root


@pytest.fixture
def st(built, tmp_path):
    shutil.copytree(built, tmp_path / "proj")
    return StageE(tmp_path / "proj" / "p", tmp_path / "proj" / "c", _client(), actor="SIMULATED")


def e_input(st, **prov) -> dict:
    tpl = load_template(st.form.crop_profile_id)
    return {**tpl, "project_id": st.form.project_id, "cultivation_method": "수경(시험)",
            "provisional": {**tpl["provisional"], **prov}}


def design(st, **prov) -> int:
    path = st.e_design(e_input(st, **prov))
    k = st.e_round()
    fill_sheet(path, "APPROVED", "sim")
    st.apply_review("DESIGN", k + 1)
    return k


def grow(st, *, halve_cfm: bool = False) -> int:
    """E 작기를 가상 시설로 기르고 잠금을 승인한다. halve_cfm이면 잠그기 전에 확정 조합 생체중을 반으로 바꿔 다시 넣는다."""
    run = st._e_run()
    scope = st.run_scope(run.run_no)
    if not halve_cfm:
        cultivate(st, scope, D_SEED_BASE + 101 * run.run_no)
        return run.run_no
    lab = VirtualLab(CROP, D_SEED_BASE + 101 * run.run_no, [], scope._p(scope._r("vf.json")), facility_seed=7,
                     anchor_setpoints=dict(INPUT["setpoints"]), truth_variant=VARIANT)
    scope.start_cultivation(lab)
    r = scope.run_days(lab)
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", "sim")
        st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
        r = scope.run_days(lab)
    scope.harvest(lab)
    cfm_shelf = next(s for s, a in run.shelf_arms.items() if a.endswith("CFM"))
    data = scope._p(scope._r("data"))
    with (data / "harvest.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        if row["shelf_id"] == cfm_shelf:
            row["fresh_weight_g"] = str(float(row["fresh_weight_g"]) / 2)
    h2 = data.parent / "harvest_edit.csv"
    with h2.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    shutil.copyfile(data / "gcms.csv", data.parent / "gcms_copy.csv")
    scope.import_measurements(h2, data.parent / "gcms_copy.csv", origin="VIRTUAL_FARM")
    sheet = scope.lock_data()
    fill_sheet(sheet, "APPROVED", "sim")
    st.apply_review("DATA_LOCK", _version(sheet))
    return run.run_no


def sensory(st, seed=11, **kw) -> Path:
    st.sensory_sheet()
    out = write_panel_csv(st.dir, st.dir / "e" / f"vs_{seed}.csv", seed, **kw)
    st.import_sensory(out)
    return out


def interpret(st) -> dict:
    k = st.e_round()
    p = st.analyze()
    s = sheet_of(p)
    fill_sheet(p, "APPROVED", "sim")
    st.apply_review("INTERPRETATION", k)
    return s


def release(st, option=None, reason=None, acks=True):
    s = sheet_of(st.guide_build())
    option = option or s["allowed_options"][0]
    fill_sheet(st.sheet_path("GUIDE_RELEASE", 1), "APPROVED", "sim", reason, meta_option=option,
               flag_acks=[{"flag": f, "reason": "시험 확인"} for f in s["requires_ack"]] if acks else None)
    return s, st.apply_review("GUIDE_RELEASE", 1)


def _e_text(st) -> str:
    out = []
    for p in sorted(st._p("e").rglob("*")):
        if p.is_file() and p.suffix in (".json", ".md", ".csv"):
            out.append(p.read_text(encoding="utf-8"))
    out.append(st._p(f"d/round{st.e_round()}/design.json").read_text(encoding="utf-8"))
    return "\n".join(out)


def test_meets_then_test_only_guide_release_and_knowledge_db(st):
    k = design(st)
    d = st._design_d(k)
    assert d.kind == "CONFIRM" and len(d.runs) == 1 and len(d.runs[0].shelf_arms) == 2
    assert {a.role for a in d.arms} == {"CONFIRM_TARGET", "CONTROL"}
    assert d.predictions and st._ledger().for_design(d.design_id)          # DESIGN 승인 때 원장 예측 등록
    grow(st)
    sensory(st)
    s = interpret(st)
    v = s["summary"]["verdict"]
    assert v["outcome"] == "E_CONFIRMED" and all(v["conditions"].values())
    assert s["summary"]["ledger_scoring"] and s["summary"]["s14_draft"]["status"] == "DRAFTED"
    sheet, rec = release(st)
    assert sheet["requires_ack"] == ["TEST_ONLY"] and sheet["summary"]["bundle"]["delivery_status"] == "TEST_ONLY"
    assert rec.meta_option == "RELEASE"
    guide = st._read("e/guide/guide.json")
    assert guide["delivery_status"] == "TEST_ONLY" and guide["variants"][0]["supporting_treatment_ids"] == [
        st.handoff_data().finalist_id]
    assert st._p("e/guide/guide.md").read_text(encoding="utf-8").startswith("> 농장 제공 불가(완성본 아님, TEST_ONLY)")
    for slot in ("S14", "S15"):
        assert st._p(f"e/docs/{slot}.md").read_text(encoding="utf-8").startswith("> 농장 제공 불가(완성본 아님, TEST_ONLY)")
    # 연구원 메모 누적: D 토의 기록(회차 메모·에이전트2 답변·차수별 승인 결정)이 인계 파일을 거쳐 S14 부록에 붙는다
    log = st.handoff_data().validity_inputs["discussion_log"]
    assert [r["round_no"] for r in log] == list(range(2, len(log) + 2)) and log[-1]["decision"]["meta_option"] == "FINALIZE"
    assert log[0]["decision"]["meta_option"] == "CONFIRM_ROUND" and len(log[0]["revisions"]) == 2
    s14 = st._p("e/docs/S14.md").read_text(encoding="utf-8")
    assert "## 부록: D 단계 토의 기록" in s14 and log[0]["revisions"][1]["notes"] in s14
    assert "부록: D 단계" not in st._p("e/docs/S15.md").read_text(encoding="utf-8")
    final = st._read("e/final.json")
    assert final["option"] == "RELEASE" and final["test_only"] is True
    v = st.knowledge_verify()
    assert v["ok"] and v["n"] == 3
    rows = [json.loads(x) for x in (st.dir.parent / "_knowledge" / "manifest.jsonl").read_text().splitlines()]
    assert [r["kind"] for r in rows] == ["EXPERIMENT", "VERDICT", "GUIDE"] and all(r["test_only"] for r in rows)
    text = _e_text(st)
    for word in B6_WORDS:
        assert word not in text, word
    e = st.status()["E"]
    assert e["GUIDE_RELEASE"] and e["verdict"] == "E_CONFIRMED"
    with pytest.raises(StageError, match="끝났다"):
        st.analyze()


def test_release_requires_test_only_ack_and_downgrade_needs_reason(st):
    design(st)
    grow(st)
    sensory(st)
    interpret(st)
    s = sheet_of(st.guide_build())
    path = st.sheet_path("GUIDE_RELEASE", 1)
    fill_sheet(path, "APPROVED", "sim", meta_option="RELEASE")
    with pytest.raises(StageError, match="TEST_ONLY"):
        st.apply_review("GUIDE_RELEASE", 1)
    fill_sheet(path, "APPROVED", "sim", meta_option="REPORT_ONLY")
    with pytest.raises(StageError, match="사유"):
        st.apply_review("GUIDE_RELEASE", 1)
    fill_sheet(path, "APPROVED", "sim", "연구원 판단으로 보고서만", meta_option="REPORT_ONLY")
    rec = st.apply_review("GUIDE_RELEASE", 1)
    assert rec.meta_option == "REPORT_ONLY" and s["allowed_options"] == ["RELEASE", "REPORT_ONLY"]
    assert st._read("e/guide/report_only.json")["source"] == "RESEARCHER_CHOICE"
    kinds = [json.loads(x)["kind"] for x in (st.dir.parent / "_knowledge" / "manifest.jsonl").read_text().splitlines()]
    assert kinds == ["EXPERIMENT", "VERDICT", "REPORT"]


def test_fails_gives_report_only_and_upgrade_is_refused(st):
    design(st)
    grow(st, halve_cfm=True)
    sensory(st)
    s = interpret(st)
    v = s["summary"]["verdict"]
    assert v["outcome"] == "REPORT_ONLY" and v["e_acceptance"] == "FAILS" and not v["conditions"]["E_RUN_MEETS"]
    sheet = sheet_of(st.guide_build())
    assert sheet["allowed_options"] == ["REPORT_ONLY"] and sheet["summary"]["bundle"]["mode"] == "REPORT_ONLY"
    assert not st._p("e/guide/guide.json").exists()
    fill_sheet(st.sheet_path("GUIDE_RELEASE", 1), "APPROVED", "sim", meta_option="RELEASE")
    with pytest.raises(StageError, match="낮추기만"):
        st.apply_review("GUIDE_RELEASE", 1)
    fill_sheet(st.sheet_path("GUIDE_RELEASE", 1), "APPROVED", "sim", meta_option="REPORT_ONLY")
    assert st.apply_review("GUIDE_RELEASE", 1).meta_option == "REPORT_ONLY"
    assert st._read("e/guide/report_only.json")["source"] == "E_NOT_CONFIRMED"
    s14 = st._p("e/docs/S14.md").read_text(encoding="utf-8")
    assert "보고서만 발행한다" in s14
    for word in ("권장", "추천"):
        assert word not in s14


def test_sensory_reimport_makes_interpretation_stale(st):
    k = design(st)
    grow(st)
    sensory(st, seed=11)
    interpret(st)
    assert st.approved("INTERPRETATION", k) is not None
    other = write_panel_csv(st.dir, st.dir / "e" / "vs_other.csv", 99, quality_shift=-0.5)
    with pytest.raises(StageError, match="--force"):
        st.import_sensory(other)
    st.import_sensory(other, force=True, reason="패널 기록 정정(시험)")
    assert st.approved("INTERPRETATION", k) is None                      # STALE
    with pytest.raises(StageError):
        st.guide_build()
    interpret(st)                                                        # 다시 분석해 다시 승인한다
    assert st.approved("INTERPRETATION", k) is not None


def test_config_hash_mismatch_gives_report_only(st):
    design(st)
    run_no = grow(st)
    sensory(st)
    p = st._p(f"d/run{run_no}/controller_config.json")
    cfg = json.loads(p.read_text(encoding="utf-8"))
    extra = st._e_design()
    cfm_shelf = next(s for s, a in extra.shelf_arms.items() if a == extra.cfm_arm)
    cfg.setdefault("shelf_setpoints", {}).setdefault(cfm_shelf, {})["ppfd_umol_m2_s"] = 999.0
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    v = sheet_of(st.analyze())["summary"]["verdict"]
    assert v["outcome"] == "REPORT_ONLY" and not v["conditions"]["SETPOINT_HASH"]
    assert v["e_acceptance"] == "MEETS"                                   # 계측 판정은 충족이어도 확정하지 않는다


def test_sensory_gate_missing_blocks_confirmation(st):
    design(st, sensory_role="GATE")
    grow(st)
    v = interpret(st)["summary"]["verdict"]
    assert v["outcome"] == "REPORT_ONLY" and v["sensory_status"] == "MISSING" and not v["conditions"]["SENSORY_GATE"]


def test_design_requires_cultivation_method_and_rejects_unimplemented_choices(st):
    bad = {**e_input(st), "cultivation_method": ""}
    with pytest.raises(StageError, match="cultivation_method"):
        st.e_design(bad)
    with pytest.raises(StageError, match="CROSSOVER_2"):
        st.e_design(e_input(st, e_run_layout="CROSSOVER_2"))
    with pytest.raises(StageError, match="CUMULATIVE"):
        st.e_design(e_input(st, final_rule="CUMULATIVE"))


def test_e_input_change_after_approval_makes_design_stale(st):
    k = design(st)
    assert st.approved("DESIGN", k + 1) is not None
    st.e_design(e_input(st, sensory_min_panelists=6))                     # 작기 시작 전 E 입력을 고친다
    assert st.approved("DESIGN", k + 1) is None


def test_two_tray_layout(st):
    k = design(st, e_run_layout="CFM_TWO_TRAYS")
    run = st._design_d(k).runs[0]
    assert len(set(run.shelf_arms.values())) == 1
    grow(st)
    v = interpret(st)["summary"]["verdict"]
    assert v["sensory_status"] == "MISSING"                               # 같은 작기 대조 시료가 없다(정보 역할)
    assert v["outcome"] == "E_CONFIRMED"


def _vf(pdir: Path, cdir: Path, args: list, n: int) -> None:
    """가상 시설 명령을 작기가 끝날 때까지 돌린다(이상 사건은 승인한다)."""
    for _ in range(20):
        assert vf_run.main(["--run", str(n)] + args) == 0
        c = StageE(pdir, cdir, None).run_scope(n)._cult()
        if c.get("harvested"):
            return
        if c.get("pending"):
            v = c["pending"]["version"]
            fill_sheet(pdir / "reviews" / f"OPERATION_EVENT_v{v}.json", "APPROVED", "sim")
            assert e_cli.main(["review-apply", "--kind", "OPERATION_EVENT", "--version", str(v)] + args) == 0
    pytest.fail("가상 작기가 끝나지 않았다")


def test_cli_path(built, tmp_path, capsys):
    """연구원 명령 순서 그대로(모의 모드): e-template → design → 승인 → 가상 재배 → 잠금 → 관능 → analyze →
    직접 작성 문서 제출 → guide-build → GUIDE_RELEASE → knowledge-verify → status."""
    pdir, cdir = tmp_path / "projects" / "P", tmp_path / "corpus" / "P"
    shutil.copytree(built / "p", pdir)
    shutil.copytree(built / "c", cdir)
    args = ["--project", "P", "--projects-dir", str(pdir.parent), "--corpus-dir", str(cdir.parent)]
    crop = StageE(pdir, cdir, None).form.crop_profile_id
    assert e_cli.main(["e-template", "--crop", crop] + args) == 0
    draft = pdir / "e_input.draft.json"
    d = json.loads(draft.read_text(encoding="utf-8"))
    assert d["project_id"] == StageE(pdir, cdir, None).form.project_id and d["provisional"]["is_example"] is True
    capsys.readouterr()
    assert e_cli.main(["design", "--file", str(draft)] + args) == 1          # 재배 방식이 비었다
    assert "cultivation_method" in capsys.readouterr().err
    d["cultivation_method"] = "수경(시험)"
    draft.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert e_cli.main(["design", "--file", str(draft)] + args) == 0
    k = StageE(pdir, cdir, None).e_round()
    fill_sheet(pdir / "reviews" / f"DESIGN_v{k + 1}.json", "APPROVED", "sim")
    assert e_cli.main(["review-apply", "--kind", "DESIGN", "--version", str(k + 1)] + args) == 0
    n = StageE(pdir, cdir, None)._e_run().run_no
    assert e_cli.main(["export-config", "--run", str(n)] + args) == 0
    _vf(pdir, cdir, args, n)
    assert e_cli.main(["lock-data", "--run", str(n)] + args) == 0
    lock_v = StageE(pdir, cdir, None).run_scope(n).lock_version()
    fill_sheet(pdir / "reviews" / f"DATA_LOCK_v{lock_v}.json", "APPROVED", "sim")
    assert e_cli.main(["review-apply", "--kind", "DATA_LOCK", "--version", str(lock_v)] + args) == 0
    assert e_cli.main(["sensory-sheet"] + args) == 0
    assert vf_run.main(["--sensory"] + args) == 0
    assert e_cli.main(["analyze", "--mode", "MOCK"] + args) == 0
    fill_sheet(pdir / "reviews" / f"INTERPRETATION_v{k}.json", "APPROVED", "sim")
    assert e_cli.main(["review-apply", "--kind", "INTERPRETATION", "--version", str(k)] + args) == 0
    # 연구원 직접 작성 경로: S14를 직접 써서 바꾼다. 숫자를 글자로 쓰면 거부한다
    capsys.readouterr()
    assert e_cli.main(["doc-template", "--slot", "S14"] + args) == 0
    tpl_path = Path(capsys.readouterr().out.strip().splitlines()[-1])
    tpl = json.loads(tpl_path.read_text(encoding="utf-8"))
    tpl["author"] = "연구원(시험)"
    for sec in tpl["sections"]:
        sec["body"] = "종합 판정은 {{v:outcome}}이고 E 작기 판정은 {{v:e_acceptance}}이다."
    bad = json.loads(json.dumps(tpl))
    bad["sections"][0]["body"] = "생체중은 60 g이다."
    (pdir / "bad.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    assert e_cli.main(["doc-submit", "--slot", "S14", "--file", str(pdir / "bad.json")] + args) == 1
    capsys.readouterr()
    tpl_path.write_text(json.dumps(tpl, ensure_ascii=False), encoding="utf-8")
    assert e_cli.main(["doc-submit", "--slot", "S14", "--file", str(tpl_path)] + args) == 0
    assert e_cli.main(["guide-build", "--mode", "MOCK"] + args) == 0
    sheet_path = pdir / "reviews" / "GUIDE_RELEASE_v1.json"
    s = sheet_of(sheet_path)
    assert s["summary"]["bundle"]["documents"]["S14"]["self_authored"] is True
    fill_sheet(sheet_path, "APPROVED", "sim", meta_option="RELEASE",
               flag_acks=[{"flag": "TEST_ONLY", "reason": "시험 확인"}])
    assert e_cli.main(["review-apply", "--kind", "GUIDE_RELEASE", "--version", "1"] + args) == 0
    capsys.readouterr()
    assert e_cli.main(["knowledge-verify"] + args) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert e_cli.main(["status"] + args) == 0
    e = json.loads(capsys.readouterr().out)["E"]
    assert e["final"]["option"] == "RELEASE"


def test_design_refuses_settings_that_can_only_end_report_only(st):
    """누락·늦은 발견 점검(2026-12-18): 기른 뒤에야 REPORT_ONLY로 끝날 설정은 E 설계에서 거부한다."""
    with pytest.raises(StageError, match="관행 대조 트레이가 없어"):
        st.e_design(e_input(st, sensory_role="GATE", e_run_layout="CFM_TWO_TRAYS"))
    with pytest.raises(StageError, match="sensory_min_panelists"):
        st.e_design(e_input(st, sensory_role="GATE", sensory_min_panelists=999))
    if st.form.acceptance.rounds_meeting_required >= 2:
        with pytest.raises(StageError, match="count_d_runs_toward_required False"):
            st.e_design(e_input(st, count_d_runs_toward_required=False))
    st.e_design(e_input(st, sensory_role="INFO", e_run_layout="CFM_TWO_TRAYS"))   # 정보 역할이면 받는다
