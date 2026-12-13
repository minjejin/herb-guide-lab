"""D 단계 확장 종단·회귀 시험(설계 docs/decisions/stage_d_design.md 12.7절 18·19·20·22·23·24·25번, 12.6절 명령줄).

모의 LLM, SIMULATED 연구원, 가상 재배 시설(정답 변형 V1·V2·V3, 모두 가정값). 시드는 모두 고정이라 경로가 결정론이다.
- 18: V2(원적색 × EC 상호작용, 성분별 선반×작기 잡음) 2요인. 근거 표에 EC 묶음이 없어 C 단계에 EC 조건을 더하고 그 C 판정을
      POSITIVE로 고정한 시험 장치를 쓴다(아래 `v2_c`). 조합 후보, 첫 상호작용 추정, 조성 쪽 ω² 추정을 확인한다.
- 19: V3(정점이 C 수준 근처) → 2차수 비교 정체 → 확정할 처리가 없어 STOP(STAGNATION) → 중단 보고.
- 20: D 작기 상한 5(남은 작기 2) → 현 최적 1회 충족 → CONFIRM_ROUND와 교차 2작기 → FINALIZE.
- 22: 에이전트2 수정안 채택·연구원 직접 수정의 거부 경로(직전 결과 유지)와 표시.
- 23: 변조·무효화 회귀 목록 전체(보고서·NEXT_ROUND·C 보고서·설계·원장 변조, 작기 시작 뒤 재제안·재승인, 다른 종류의
      다음 행동 필드, EVIDENCE_TABLE v3·TARGET v4, 작기 찾기, 강제 재잠금).
- 24: 가상 시설 명령이 StageD로 바뀌어도 C 작기 출력이 바이트 단위로 같다.
- 25: D 2차수 뒤 status 실행 시간(출력만, 느슨한 상한).
- 명령줄: `herb_ai.stage_d.cli.main(argv)`와 `virtual_farm.run.main(argv)`로 한 차수 흐름을 돈다(별도 프로세스 없이 호출).
프로젝트는 모듈 범위 고정 장치로 한 번 만들고 시험마다 복사해 쓴다(시간 절약).
"""
import json
import shutil
import time

import numpy as np
import pytest

import virtual_farm.run as vrun
from herb_ai.domain.round1 import Round1Report, SelectedCondition
from herb_ai.domain.round_d import (
    FRESH_WEIGHT, NextRoundProposal, RoundDesign, RoundReport, StageDInput, SurrogateSnapshot,
)
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_c import pipeline as c_pipeline
from herb_ai.stage_c.pipeline import StageC
from herb_ai.stage_d import cli as d_cli
from herb_ai.stage_d.pipeline import CRunScope, DRunScope, StageD
from tests.fixtures.stage_d_forms import REACHABLE_FORM
from tests.test_stage_a_e2e import _setup_sources
from tests.test_stage_b import CROP, INPUT, _version
from tests.test_stage_d import DIN, R1, _acks, _client, _sheet
from virtual_farm.lab import VirtualLab

FACILITY_SEED = 7               # C·D 작기 가상 시설 선반 고유 효과 시드(C와 D가 같아야 자료를 합칠 수 있다)
C_SEEDS = (601, 602)            # C 작기 가상 시설 시드(시험 고정, tests/test_stage_d.py와 같다)
EC_C_SEEDS = (601, 602, 603, 604)
D_SEED_BASE = 500               # D 작기 n의 가상 시설 시드 = 500 + 101·n(시험 고정)
EC_TREATMENT = 1.3              # 시험 장치의 C EC 처리 수준(mS/cm, 0차수 1.6에서 설정 간격 0.1로 3칸 아래, 가정값)
LIGHT_FAULT = [dict(kind="LIGHT_DIM", start_day=3, delta=-0.3)]
ACK_REASON = "SIMULATED 연구원 확인(시험)"


# ------------------------------------------------------------------ 도우미

def _open(root) -> StageD:
    return StageD(root / "p", root / "c", _client(), actor="SIMULATED")


def _copy(src, dst) -> StageD:
    shutil.copytree(src, dst)
    return _open(dst)


def _cultivate(st, scope, seed, variant, faults=()):
    """한 작기를 끝까지 돌리고 잠근다. 검수 반영은 프로젝트(st)에서 해 작기 찾기(review_owner)도 함께 시험한다."""
    run = scope is not st
    lab = VirtualLab(CROP, seed, list(faults), scope._p(scope._r("vf.json")),
                     facility_seed=FACILITY_SEED if run else None,
                     anchor_setpoints=dict(INPUT["setpoints"]) if run else None, truth_variant=variant)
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


def _build_t3(root) -> StageD:
    """A·B 단계와 0차수 결정(TARGET v3 CONFIRM)까지. 0차수 출력은 정답 변형과 무관하다(변형은 δ = 0에서 같다)."""
    st = _open(root)
    fill_sheet(st.submit_form(REACHABLE_FORM), "APPROVED", "sim"); st.apply_review("REQUIREMENTS", 1)
    _setup_sources(st)
    fill_sheet(st.run_chemotype(), "APPROVED", "sim"); st.apply_review("TARGET", 1)
    fill_sheet(st.screen(), "APPROVED", "sim"); st.apply_review("SCREENING", 1)
    fill_sheet(st.extract(), "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    fill_sheet(st.feasibility_stage2(), "APPROVED", "sim", "미룸", override_feasibility=True)
    st.apply_review("TARGET", 2)
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim"); st.apply_review("DESIGN", 1)
    _cultivate(st, st, 7, None, [dict(kind="HVAC_FAILURE", start_day=5, delta=4.0)])
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    return st


def _design_c(st) -> None:
    fill_sheet(st.propose_round1(R1), "APPROVED", "sim"); st.apply_review("DESIGN", 2)


def _run_c(st, variant, seeds) -> None:
    for run, seed in zip(st.design.runs, seeds):
        _cultivate(st, st.run_scope(run.run_no), seed, variant)


def _finish_c(st) -> None:
    fill_sheet(st.analyze_round1(), "APPROVED", "sim"); st.apply_review("INTERPRETATION", 1)
    fill_sheet(st.update_evidence(), "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 2)
    st.save_evidence_db_v2()


def _run_round(st, k, variant, faults_first=()):
    d = st._design_d(k)
    for i, r in enumerate(d.runs):
        _cultivate(st, st.run_scope(r.run_no), D_SEED_BASE + 101 * r.run_no, variant, faults_first if i == 0 else ())
    return d


def _approve_next(st, k, sheet_path=None, *, option=None, target=None, reason=None, edits=None, extra_acks=()):
    """NEXT_ROUND v(k)를 권고(또는 option)대로 승인한다. CONTINUE면 requires_ack 확인을 채운다."""
    p = sheet_path or st.sheet_path("NEXT_ROUND", k)
    s = _sheet(p)
    option = option or s["recommendation"]
    if target is None and option in ("FINALIZE", "CONFIRM_ROUND"):
        target = s["recommended_target"]
    acks = (_acks(s) + [{"flag": f, "reason": ACK_REASON} for f in extra_acks]) if option == "CONTINUE" else None
    fill_sheet(p, "APPROVED_WITH_EDITS" if edits else "APPROVED", "sim", reason, edits=edits, meta_option=option,
               meta_target=target, flag_acks=acks)
    return st.apply_review("NEXT_ROUND", k)


def _design_and_run(st, k, variant, faults_first=()):
    fill_sheet(st.propose_design(), "APPROVED", "sim")
    st.apply_review("DESIGN", k + 1)
    return _run_round(st, k, variant, faults_first)


def _interpret(st, k) -> dict:
    p = st.analyze_round()
    s = _sheet(p)
    fill_sheet(p, "APPROVED", "sim")
    st.apply_review("INTERPRETATION", k)
    return s


def _post_sd(post, name) -> float:
    i = post.basis.index(name)
    return float(np.sqrt(post.post_cov[i][i]))


def _restore(path, text) -> None:
    path.write_text(text, encoding="utf-8")


# ------------------------------------------------------------------ 고정 장치

@pytest.fixture(scope="module")
def t3(tmp_path_factory):
    root = tmp_path_factory.mktemp("t3") / "x"
    _build_t3(root)
    return root


@pytest.fixture(scope="module")
def c_designed(t3, tmp_path_factory):
    """C 설계(원적색 조건 1개, 2작기) 승인까지. 정답 변형과 무관하다."""
    root = tmp_path_factory.mktemp("c_designed") / "x"
    _design_c(_copy(t3, root))
    return root


@pytest.fixture(scope="module")
def v1_c(c_designed, tmp_path_factory):
    root = tmp_path_factory.mktemp("v1_c") / "x"
    st = _copy(c_designed, root)
    _run_c(st, "V1", C_SEEDS)
    _finish_c(st)
    return root


@pytest.fixture(scope="module")
def v3_c(c_designed, tmp_path_factory):
    root = tmp_path_factory.mktemp("v3_c") / "x"
    st = _copy(c_designed, root)
    _run_c(st, "V3", C_SEEDS)
    _finish_c(st)
    return root


@pytest.fixture(scope="module")
def v2_c(t3, tmp_path_factory):
    """2요인 시험 장치(가정): 근거 표에 EC 묶음이 없으므로 C 조건 선택 결과에 EC 조건(1.6 → 1.3 mS/cm)을 더하고, 그 조건의
    C Python 판정을 POSITIVE로 고정한다(정답 V2에서 이 조건은 UNDETERMINED다). 원적색 조건은 실제 판정(POSITIVE) 그대로다.
    고정은 C 설계 제안과 C 분석 때만 하고, 그 뒤 D는 승인된 파일만 읽는다."""
    root = tmp_path_factory.mktemp("v2_c") / "x"
    st = _copy(t3, root)
    real_select, real_analyze = c_pipeline.select_conditions, c_pipeline.analyze_condition

    def select_with_ec(*args, **kwargs):
        conds, rejected = real_select(*args, **kwargs)
        ec = SelectedCondition(
            condition_id=f"C{len(conds) + 1}", factor_code="EC_NUTRIENT_CONC", setpoint_key="ec_ms_cm",
            unit="mS_per_cm", control_value=float(INPUT["setpoints"]["ec_ms_cm"]), treatment_value=EC_TREATMENT,
            source_levels=[EC_TREATMENT], bundle_ids=[], group_count=2, rank_score=0.0,
            trace=["시험 장치: 근거 표에 없는 EC 조건을 더했다(가정값)"])
        return conds + [ec], rejected

    def analyze_forcing_ec(cond_id, *args, **kwargs):
        res = real_analyze(cond_id, *args, **kwargs)
        return res.model_copy(update={"judgment": "POSITIVE"}) if cond_id == "C2" else res

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(c_pipeline, "select_conditions", select_with_ec)
        _design_c(st)
        _run_c(st, "V2", EC_C_SEEDS)
        mp.setattr(c_pipeline, "analyze_condition", analyze_forcing_ec)
        _finish_c(st)
    st = _open(root)
    assert st.approved("DESIGN", 2) and st.approved("INTERPRETATION", 1) and st.approved("EVIDENCE_TABLE", 2)
    return root


# ------------------------------------------------------------------ 12.7 #18 V2 2요인

def test_two_factor_combination_interaction_and_composition_variance(v2_c, tmp_path):
    st = _copy(v2_c, tmp_path / "v2")
    rep1 = Round1Report.model_validate(st._read("round1_report.json"))
    assert [(r.condition_id, r.judgment) for r in rep1.results] == [("C1", "POSITIVE"), ("C2", "POSITIVE")]
    p2 = st.next_round(DIN)
    s2 = _sheet(p2)
    prop = NextRoundProposal.model_validate(s2["summary"]["proposal"])
    assert [d.setpoint_key for d in prop.search_space.dimensions] == ["far_red_ratio", "ec_ms_cm"]
    snap2 = SurrogateSnapshot.model_validate(st._read("d/round2/surrogate.json"))
    inter = "I:far_red_ratio*ec_ms_cm"
    for post in snap2.outcomes.values():                       # 2요인이면 상호작용 기저가 생긴다
        assert post.basis == ["L:far_red_ratio", "L:ec_ms_cm", "Q:far_red_ratio", "Q:ec_ms_cm", inter]
        i = post.basis.index(inter)                            # C는 한 요인씩만 바꿔 상호작용 정보가 없다(사후 = 사전)
        assert _post_sd(post, inter) == pytest.approx(post.prior_sd[i], rel=1e-9)
    ctl = {d.setpoint_key: d.control_value for d in prop.search_space.dimensions}
    combos = [c for c in prop.ranking if all(abs(c.point[k] - v) > 1e-9 for k, v in ctl.items())]
    assert combos and all(not c.blocked_by for c in combos)    # 두 요인을 함께 바꾼 조합 후보가 순위에 있다
    # 에이전트2(모의) 수정안: 후보의 EC를 한 칸 옮긴다. 사유와 함께 채택하면 조합 처리가 되고 같은 스냅숏으로 다시 채점한다
    mod = next(m for m in prop.modifications if m.valid)
    assert (mod.modification_id, mod.arm_id, mod.setpoint_key) == ("MOD-R2-001", "R2-CAN", "ec_ms_cm")
    rec = _approve_next(st, 2, p2, option="CONTINUE", extra_acks=("CR-EXTRAP",), reason="조합 후보 시험", edits={
        "accept_modifications": [{"modification_id": mod.modification_id, "reason": "EC 한 칸 조합(시험)"}]})
    assert rec.decision == "APPROVED_WITH_EDITS"
    new = st._proposal(2)
    can = next(a for a in new.final_arms if a.arm_id == "R2-CAN")
    assert can.setpoints["ec_ms_cm"] == mod.proposed_value
    assert all(abs(can.setpoints[k] - v) > 1e-9 for k, v in ctl.items())          # 조합 처리
    regm = st._reg_map()
    assert regm[can.treatment_id].source == "D_MODIFIED" and regm[can.treatment_id].modified_by == ["MOD-R2-001"]
    rescored = next(m for m in new.modifications if m.modification_id == "MOD-R2-001").model_score
    assert rescored.point == {k: can.setpoints[k] for k in ctl} and rescored.p_meet is not None
    # 2차수(V2 정답): 조합 처리의 첫 상호작용 추정(관측 대비 − 가법 예측, 표시용)
    _design_and_run(st, 2, "V2")
    si2 = _interpret(st, 2)
    rep = RoundReport.model_validate(si2["summary"]["report"])
    ic = rep.interaction_check
    assert ic["status"] == "COMPUTED" and ic["treatment_id"] == can.treatment_id
    assert sorted(ic["changed_keys"]) == ["ec_ms_cm", "far_red_ratio"] and ic["model_version"] == snap2.model_version
    assert {r["outcome"] for r in ic["rows"]} >= {FRESH_WEIGHT} and all(
        np.isfinite([r["difference"], r["lo"], r["hi"]]).all() and r["lo"] <= r["difference"] <= r["hi"]
        for r in ic["rows"])
    # NEXT_ROUND v3: 조합 칸이 들어가 상호작용 계수의 사후 sd가 사전보다 줄고, 조성 결과의 ω²가 합동 추정된다
    st.next_round()
    snap3 = SurrogateSnapshot.model_validate(st._read("d/round3/surrogate.json"))
    assert can.treatment_id in {c["treatment_id"] for c in snap3.cells_used}
    shrunk = [o for o, post in snap3.outcomes.items() if _post_sd(post, inter) < 0.999 * post.prior_sd[
        post.basis.index(inter)]]
    assert FRESH_WEIGHT in shrunk
    targets = [c.compound_id for c in st.form.target_aroma.compounds if c.target_pct > 0]
    for o in targets:
        v = snap3.variance[o]
        assert v.source == "POOLED" and v.unit_var_resid_df >= 2 and v.unit_var_df == v.unit_var_resid_df + 2
        assert v.unit_var_resid is not None and v.unit_var_resid >= 0 and v.is_example
    assert snap2.variance[targets[0]].unit_var_resid_df < snap3.variance[targets[0]].unit_var_resid_df


# ------------------------------------------------------------------ 12.7 #19 V3 정체

def test_v3_stagnation_without_finalist_stops(v3_c, tmp_path):
    """V3(정점이 C 수준 근처): 2차수 후보 비교가 정체(UNDETERMINED)이고 Eligible 처리가 없어 STOP(STAGNATION).
    정체이면서 확정할 처리가 있는 경우(규칙 2·5의 FINALIZE)는 이 시드에서 나오지 않는다. 그 분기는 정지 규칙 진리표
    (tests/test_stage_d_rules.py의 규칙 5 CONFIRMED_AT_STAGNATION)가 확인한다."""
    st = _copy(v3_c, tmp_path / "v3")
    rep1 = Round1Report.model_validate(st._read("round1_report.json"))
    assert rep1.results[0].judgment == "POSITIVE"                  # V3에서도 C 효과는 POSITIVE(크기는 V1의 절반쯤)
    st.next_round(DIN)
    _approve_next(st, 2)
    _design_and_run(st, 2, "V3")
    rep = RoundReport.model_validate(_interpret(st, 2)["summary"]["report"])
    can = next(a.treatment_id for a in rep.arms if a.role == "CANDIDATE")
    assert [c.result for c in rep.comparison if c.a_treatment == can] == ["UNDETERMINED"]
    assert all(a.acceptance != "MEETS" for a in rep.arms)
    p3 = st.next_round()
    s3 = _sheet(p3)
    ev = NextRoundProposal.model_validate(s3["summary"]["proposal"]).stop_eval
    assert (ev.recommendation, ev.reason_code, ev.stagnation) == ("STOP", "STAGNATION", True)
    assert ev.eligible == [] and ev.finalist_id is None and ev.target_treatment is None
    rule3 = next(r for r in ev.rules if r.rule == 3)
    assert rule3.inputs["stagnation"] is True and rule3.inputs["B_rem"] == 3 and not rule3.result
    assert "FINALIZE" not in s3["allowed_options"] and "STOP" in s3["allowed_options"]
    fill_sheet(p3, "APPROVED", "sim", "확정해 본다", meta_option="FINALIZE", meta_target=ev.incumbent_id)
    with pytest.raises(StageError, match="FINALIZE"):              # 확정할 처리가 없으면 FINALIZE는 거부
        st.apply_review("NEXT_ROUND", 3)
    raw = _sheet(p3)
    raw["meta_target"] = None
    p3.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    fill_sheet(p3, "APPROVED", "sim", None, meta_option="STOP")
    assert st.apply_review("NEXT_ROUND", 3).meta_option == "STOP"
    out = json.loads(st.stop_report().read_text(encoding="utf-8"))
    assert (out["decision"], out["reason_code"], out["guide"]) == ("STOP", "STAGNATION", None)
    assert out["override_of_recommendation"] is False and out["budget"]["B_rem"] == 3
    with pytest.raises(StageError, match="D가 끝났다"):
        st.next_round()
    with pytest.raises(StageError):
        st.handoff()


# ------------------------------------------------------------------ 12.7 #20 남은 작기 2 → 확인 차수

@pytest.fixture(scope="module")
def confirm_flow(v1_c, tmp_path_factory):
    """D 작기 상한 5(예시 양식은 6): 2차수 유든 3작기 뒤 남은 작기가 2라 탐색 차수를 열 수 없다.
    단계마다 프로젝트 사본을 남겨 변조·무효화 회귀(#23)에 쓴다."""
    base = tmp_path_factory.mktemp("confirm")
    root = base / "main"
    st = _copy(v1_c, root)
    obs = {}
    din = {**DIN, "max_runs": 5}
    obs["s2"] = _sheet(st.next_round(din))
    _approve_next(st, 2)
    fill_sheet(st.propose_design(), "APPROVED", "sim")
    st.apply_review("DESIGN", 3)
    shutil.copytree(root, base / "designed_r2")
    _run_round(st, 2, "V1", LIGHT_FAULT)
    shutil.copytree(root, base / "locked_r2")
    obs["si2"] = _interpret(st, 2)
    t0 = time.perf_counter()
    obs["status_r2"] = st.status()
    obs["status_seconds"] = time.perf_counter() - t0        # 12.7 #25: D 2차수 뒤 승인 확인 시간
    p3 = st.next_round()
    obs["s3"] = _sheet(p3)
    with pytest.raises(StageError, match="CONTINUE"):          # 남은 작기 2로는 탐색 차수(3작기)를 열 수 없다
        fill_sheet(p3, "APPROVED", "sim", "더 탐색한다", meta_option="CONTINUE", flag_acks=_acks(obs["s3"]))
        st.apply_review("NEXT_ROUND", 3)
    obs["nr3"] = _approve_next(st, 3)
    obs["s4d"] = _sheet(st.propose_design())
    fill_sheet(st.sheet_path("DESIGN", 4), "APPROVED", "sim")
    st.apply_review("DESIGN", 4)
    _run_round(st, 3, "V1")
    obs["si3"] = _interpret(st, 3)
    obs["s4"] = _sheet(st.next_round())
    obs["nr4"] = _approve_next(st, 4)
    obs["handoff"] = json.loads(st.handoff().read_text(encoding="utf-8"))
    return {"base": base, "root": root, "obs": obs}


def test_confirm_round_with_two_runs_left(confirm_flow):
    obs = confirm_flow["obs"]
    assert StageDInput.model_validate({**DIN, "max_runs": 5}).max_runs == 5
    ev2 = NextRoundProposal.model_validate(obs["s2"]["summary"]["proposal"]).stop_eval
    assert ev2.budget["B_rem"] == 5 and obs["s2"]["recommendation"] == "CONTINUE"
    rep2 = RoundReport.model_validate(obs["si2"]["summary"]["report"])
    inc = next(a for a in rep2.arms if a.role == "INCUMBENT")
    assert inc.acceptance == "MEETS"                              # 현 최적 1회 충족(C 소급은 BORDERLINE)
    s3 = obs["s3"]
    p3 = NextRoundProposal.model_validate(s3["summary"]["proposal"])
    ev3 = p3.stop_eval
    assert ev3.budget["B_rem"] == 2 and ev3.budget["R_rem"] == 1
    assert p3.stop_eval.settings[inc.treatment_id]["M"] == 1 and p3.incumbent["status"] == "CONFIRMABLE"
    assert (s3["recommendation"], s3["recommended_target"], ev3.reason_code) == (
        "CONFIRM_ROUND", inc.treatment_id, "CONFIRM_INCUMBENT")
    assert "CONTINUE" not in s3["allowed_options"] and "CONFIRM_ROUND" in s3["allowed_options"]
    assert obs["nr3"].meta_option == "CONFIRM_ROUND" and obs["nr3"].meta_target == inc.treatment_id
    # 확인 차수: 확정 후보 대 대조군 교차 2작기(처리마다 선반별 1회), 작기 6·7, 원장 예측은 확인 대상만
    d4 = RoundDesign.model_validate(obs["s4d"]["summary"]["design"])
    assert d4.kind == "CONFIRM" and [r.run_no for r in d4.runs] == [6, 7]
    assert [(a.arm_id, a.role) for a in d4.arms] == [("R3-CTL", "CONTROL"), ("R3-CFM", "CONFIRM_TARGET")]
    assert d4.randomization["design"] == "CROSSOVER_2RUN"
    for arm in ("R3-CTL", "R3-CFM"):
        assert sorted(s for r in d4.runs for s, a in r.shelf_arms.items() if a == arm) == ["S1", "S2"]
    assert {p.treatment_id for p in d4.predictions} == {inc.treatment_id}
    assert d4.preregistration["contrast_multiplier"] == 1.0
    rep3 = RoundReport.model_validate(obs["si3"]["summary"]["report"])
    assert [c.comparison_id for c in rep3.comparison] == [f"CMP-D:R3:{inc.treatment_id}:TRT001"]
    # 상한 도달: 남은 작기 0이라 계속·확인은 없고, 서로 다른 2개 차수 충족 + 사전 등록 재현으로 확정
    s4 = obs["s4"]
    ev4 = NextRoundProposal.model_validate(s4["summary"]["proposal"]).stop_eval
    assert ev4.budget["B_rem"] == 0 and "CONTINUE" not in s4["allowed_options"]
    assert "CONFIRM_ROUND" not in s4["allowed_options"]
    assert (s4["recommendation"], s4["recommended_target"]) == ("FINALIZE", inc.treatment_id)
    assert ev4.settings[inc.treatment_id]["M"] == 2 and ev4.settings[inc.treatment_id]["P"]
    assert obs["handoff"]["finalist_id"] == inc.treatment_id and len(obs["handoff"]["interpretation_chain"]) == 3


# ------------------------------------------------------------------ 12.7 #22 수정안 채택·직접 수정

def test_next_round_edit_refusals_keep_previous_and_direct_edit_is_marked(v1_c, tmp_path):
    st = _copy(v1_c, tmp_path / "e")
    p = st.next_round(DIN)
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    mod = next(m for m in prop.modifications if m.valid)
    factor = prop.search_space.dimensions[0].factor_code
    current = prop.final_arms[-1].setpoints[prop.search_space.dimensions[0].setpoint_key]   # 지금 후보 값
    files = ["d/round2/next_round.json", "d/treatments.json"]
    before = {f: st._p(f).read_text(encoding="utf-8") for f in files}
    n_reviews = len(st.reviews())
    bad = [
        ({"set_candidate_value": [{"arm_id": "R2-INC", "factor_code": factor, "value": 0.05, "reason": "x"}]},
         "후보뿐"),                                                  # 현 최적·대조군은 고칠 수 없다
        ({"set_candidate_value": [{"factor_code": factor, "value": "0.05", "reason": "x"}]}, "수가 아니다"),
        ({"set_candidate_value": [{"factor_code": factor, "value": 0.5, "reason": "x"}]}, "RANGE"),   # 허용 범위 밖
        ({"accept_modifications": [{"modification_id": mod.modification_id, "reason": "채택"}],
          "set_candidate_value": [{"factor_code": factor, "value": 0.05, "reason": "x"}]}, "둘 이상"),
        ({"accept_modifications": [{"modification_id": mod.modification_id, "reason": "채택"},
                                   {"modification_id": mod.modification_id, "reason": "다시"}]}, "중복"),
        ({"set_candidate_value": [{"factor_code": factor, "value": 0.05}]}, "사유"),
        ({"set_candidate_value": [{"factor_code": factor, "value": current, "reason": "x"}]}, "바뀌지 않는다"),
    ]
    for edits, msg in bad:
        raw = _sheet(p)
        raw["edits"] = {"accept_modifications": [], "set_candidate_value": []}
        p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "수정 시험", edits=edits, meta_option="CONTINUE",
                   flag_acks=_acks(s))
        with pytest.raises(StageError, match=msg):
            st.apply_review("NEXT_ROUND", 2)
        assert {f: st._p(f).read_text(encoding="utf-8") for f in files} == before, msg   # 직전 결과 유지
        assert len(st.reviews()) == n_reviews and st.approved("NEXT_ROUND", 2) is None
    # 직접 수정: 연구원 표시(RES-, AI 검증 전), 등록부 RESEARCHER, 승인 기록에 수정 항목이 남는다
    key = prop.search_space.dimensions[0].setpoint_key
    value = next(c.point[key] for c in prop.ranking if c.point[key] != prop.chosen[0].point[key])   # 막히지 않은 다른 점
    raw = _sheet(p)
    raw["edits"] = {"accept_modifications": [], "set_candidate_value": []}
    p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    fill_sheet(p, "APPROVED_WITH_EDITS", "sim", "직접 수정", meta_option="CONTINUE", flag_acks=_acks(s), edits={
        "set_candidate_value": [{"factor_code": factor, "value": value, "reason": "현장 조건(시험)"}]})
    rec = st.apply_review("NEXT_ROUND", 2)
    assert rec.edits == [{"set_candidate_value": [{"factor_code": factor, "value": value,
                                                   "reason": "현장 조건(시험)"}]}]
    new = st._proposal(2)
    res = [m for m in new.modifications if m.modification_id.startswith("RES-")]
    assert [m.modification_id for m in res] == ["RES-R2-001"] and res[0].evidence_ids == []
    assert "AI 검증 전" in res[0].rationale and any("[AI 검증 전 연구원 수정]" in t for t in new.trace)
    can = next(a for a in new.final_arms if a.arm_id == "R2-CAN")
    assert can.setpoints[key] == value and can.treatment_id != prop.final_arms[-1].treatment_id
    assert st._reg_map()[can.treatment_id].source == "RESEARCHER" and new.accepted_modifications == ["RES-R2-001"]
    assert st.approved("NEXT_ROUND", 2).review_id == rec.review_id


# ------------------------------------------------------------------ 12.7 #23 변조·무효화 회귀

def test_tampered_round_report_invalidates_chain_and_blocks_next_round(confirm_flow, tmp_path):
    st = _copy(confirm_flow["root"], tmp_path / "t")
    downstream = [("INTERPRETATION", 2), ("NEXT_ROUND", 3), ("DESIGN", 4), ("INTERPRETATION", 3), ("NEXT_ROUND", 4)]
    assert all(st.approved(k, v) for k, v in downstream)
    path = st._p("d/round2/report.json")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"MEETS"', '"FAILS"', 1), encoding="utf-8")
    assert [st.approved(k, v) for k, v in downstream] == [None] * 5
    assert st.approved("NEXT_ROUND", 2) and st.approved("DESIGN", 3)   # 상류는 그대로
    with pytest.raises(StageError, match="시작한 뒤"):                  # 2차수로 돌아가지만 작기를 시작했다
        st.next_round()
    with pytest.raises(StageError):                                     # NEXT_ROUND v3 재승인도 거부
        st.apply_review("NEXT_ROUND", 3)
    with pytest.raises(StageError):
        st.handoff()
    _restore(path, text)
    assert all(st.approved(k, v) for k, v in downstream)


def test_tampered_next_round_or_c_report_stops_runs(confirm_flow, tmp_path):
    st = _copy(confirm_flow["base"] / "designed_r2", tmp_path / "n")
    scope = st.run_scope(3)
    lab = VirtualLab(CROP, 1, [], scope._p(scope._r("vf.json")), facility_seed=FACILITY_SEED,
                     anchor_setpoints=dict(INPUT["setpoints"]), truth_variant="V1")
    # NEXT_ROUND v2 변조 → DESIGN v3 무효 → 작기 시작·설정 내보내기·계획 거부
    nr = st._p("d/round2/next_round.json")
    nr_text = nr.read_text(encoding="utf-8")
    d = json.loads(nr_text)
    d["trace"].append("변조")
    nr.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    assert st.approved("NEXT_ROUND", 2) is None and st.approved("DESIGN", 3) is None
    for call in (lambda: scope.start_cultivation(lab), scope.export_config, lambda: st.run_plan(3)):
        with pytest.raises(StageError):
            call()
    _restore(nr, nr_text)
    # 설계 파일 변조 → 작기 시작 거부
    dp = st._p("d/round2/design.json")
    d_text = dp.read_text(encoding="utf-8")
    dp.write_text(d_text.replace('"YOUDEN_3RUN"', '"YOUDEN_X"'), encoding="utf-8")
    with pytest.raises(StageError):
        st.run_scope(3).start_cultivation(lab)
    _restore(dp, d_text)
    # 작기를 시작한 뒤 NEXT_ROUND v2를 변조하면 진행 중인 작기도 멈춘다
    scope = st.run_scope(3)
    scope.start_cultivation(lab)
    scope.run_days(lab, 1)
    nr.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(StageError):
        scope.run_days(lab, 1)
    _restore(nr, nr_text)
    assert scope.run_days(lab, 1)["status"] in ("RUNNING", "ANOMALY")
    # 작기 시작 뒤에는 NEXT_ROUND·DESIGN을 다시 제안·승인할 수 없다
    for call in (st.next_round, st.propose_design):
        with pytest.raises(StageError, match="시작한 뒤"):
            call()
    fill_sheet(st.sheet_path("DESIGN", 3), "APPROVED", "sim")
    with pytest.raises(StageError, match="시작한 뒤"):
        st.apply_review("DESIGN", 3)
    # C 보고서 변조 → C 해석 무효 → D 전체 멈춤(제안·설계·작기·상태 표시)
    cp = st._p("round1_report.json")
    c_text = cp.read_text(encoding="utf-8")
    cp.write_text(c_text.replace('"POSITIVE"', '"NEGATIVE"', 1), encoding="utf-8")
    assert st.approved("INTERPRETATION", 1) is None and st.approved("EVIDENCE_TABLE", 2) is None
    assert st.approved("NEXT_ROUND", 2) is None and st.approved("DESIGN", 3) is None
    for call in (st.next_round, st.propose_design, st.analyze_round, lambda: st.run_scope(3).run_days(lab, 1)):
        with pytest.raises(StageError):
            call()
    s = st.status()["D"]["rounds"][2]
    assert (s["NEXT_ROUND"], s["DESIGN"]) == (False, False)
    _restore(cp, c_text)
    assert st.approved("DESIGN", 3) is not None


def test_ledger_tamper_and_next_action_fields_elsewhere(confirm_flow, tmp_path):
    st = _copy(confirm_flow["base"] / "locked_r2", tmp_path / "l")
    # 원장 한 줄 변조 → 해석 게이트 LEDGER_TAMPERED, 명령줄 ledger-verify는 종료 코드 1
    led = st._p("d/ledger.jsonl")
    led_text = led.read_text(encoding="utf-8")
    lines = led_text.splitlines()
    first = json.loads(lines[0])
    first["prediction"]["sd"] *= 2
    led.write_text("\n".join([json.dumps(first)] + lines[1:]) + "\n", encoding="utf-8")
    with pytest.raises(StageError, match="LEDGER_TAMPERED"):
        st.analyze_round()
    assert not st.ledger_verify()["ok"]
    _restore(led, led_text)
    assert st.ledger_verify()["ok"]
    # 다음 행동 필드(meta_option·meta_target·flag_acks)는 NEXT_ROUND v ≥ 2 밖에서 받지 않는다
    p = st.analyze_round()
    for field, value in (("meta_option", "STOP"), ("meta_target", "TRT002"),
                         ("flag_acks", [{"flag": "CR-EXTRAP", "reason": "x"}])):
        raw = _sheet(p)
        raw.update({"decision": "APPROVED", "reviewer": "sim", field: value})
        p.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        with pytest.raises(StageError, match="다음 행동 필드"):
            st.apply_review("INTERPRETATION", 2)
    lock = st.sheet_path("DATA_LOCK", st.run_scope(3).lock_version())
    raw = _sheet(lock)
    raw["meta_option"] = "CONTINUE"
    lock.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(StageError, match="다음 행동 필드"):
        st.apply_review("DATA_LOCK", st.run_scope(3).lock_version())
    st.sheet_path("NEXT_ROUND", 1).write_text(json.dumps({
        "kind": "NEXT_ROUND", "version": 1, "artifact_hash": "x", "decision": "APPROVED", "reviewer": "sim",
        "edits": {}, "meta_option": "STOP"}), encoding="utf-8")
    with pytest.raises(StageError):
        st.apply_review("NEXT_ROUND", 1)
    # D 단계에서는 EVIDENCE_TABLE v3·TARGET v4 검수를 받지 않는다. 작기 찾기는 C·D 작기를 모두 찾는다
    for kind, v in (("EVIDENCE_TABLE", 3), ("TARGET", 4)):
        st.sheet_path(kind, v).write_text(json.dumps({"kind": kind, "version": v, "artifact_hash": "x",
                                                      "decision": "APPROVED", "reviewer": "sim", "edits": {}}),
                                          encoding="utf-8")
        with pytest.raises(StageError):
            st.apply_review(kind, v)
    assert isinstance(st.review_owner("OPERATION_EVENT", 301), DRunScope)
    assert isinstance(st.review_owner("OPERATION_EVENT", 201), CRunScope)
    assert st.review_owner("DATA_LOCK", st.run_scope(5).lock_version()).d_run.run_no == 5
    assert st.review_owner("DATA_LOCK", st.run_scope(2).lock_version()).crossover.run_no == 2
    assert st.approved("INTERPRETATION", 2) is None and st.approved("DESIGN", 3) is not None


# ------------------------------------------------------------------ 12.7 #24·#25

def _cli_layout(src, dst):
    """시험 프로젝트(src/p, src/c)를 명령줄 폴더 배치(dst/projects/P, dst/corpus/P)로 복사한다."""
    shutil.copytree(src / "p", dst / "projects" / "P")
    shutil.copytree(src / "c", dst / "corpus" / "P")
    return ["--project", "P", "--projects-dir", str(dst / "projects"), "--corpus-dir", str(dst / "corpus")]


def test_virtual_farm_command_output_unchanged_with_stage_d(c_designed, tmp_path, monkeypatch):
    """가상 시설 명령이 StageD로 C·D 작기를 찾게 바뀌어도 C 작기 출력은 StageC로 돌린 것과 바이트 단위로 같다."""
    outs = {}
    for name, cls in (("D", StageD), ("C", StageC)):
        monkeypatch.setattr(vrun, "StageD", cls)
        args = _cli_layout(c_designed, tmp_path / name)
        assert vrun.main(args + ["--run", "1", "--truth-variant", "V1", "--mode", "MOCK"]) == 0
        run_dir = tmp_path / name / "projects" / "P" / "c" / "run1"
        outs[name] = {p.relative_to(run_dir).as_posix(): p.read_bytes() for p in sorted(run_dir.rglob("*"))
                      if p.is_file()}
    assert set(outs["D"]) >= {"data/harvest.csv", "data/gcms.csv", "readings.jsonl", "virtual_farm_state.json",
                              "virtual_farm_config.json"}
    assert outs["D"] == outs["C"]


def test_status_time_after_round2_is_recorded(confirm_flow):
    obs = confirm_flow["obs"]
    secs = obs["status_seconds"]
    print(f"\n[12.7 #25] D 2차수 해석 승인 뒤 status 실행 시간: {secs:.3f}초(기록용)")
    d = obs["status_r2"]["D"]
    assert d["rounds"][2]["INTERPRETATION"] and all(r["locked"] for r in d["rounds"][2]["runs"].values())
    assert d["remaining"] == {"runs": 2, "rounds": 1}
    assert secs < 60                                             # 느슨한 상한(기록이 목적)


# ------------------------------------------------------------------ 명령줄(12.6절)

def _cli(capsys, args):
    code = d_cli.main(args)
    out = capsys.readouterr()
    return code, out.out, out.err


def _fill(path, **kw):
    fill_sheet(path, kw.pop("decision", "APPROVED"), "sim", kw.pop("reason", None), **kw)


def test_cli_round_flow_with_virtual_farm_command(v1_c, tmp_path, capsys):
    """명령줄로 2차수 하나를 돈다: d-template → next-round → 검수 → design → 검수 → (가상 시설 명령으로 작기 3·4·5,
    lock-data, 검수) → analyze → 검수 → status·ledger-verify → next-round(v3). 오류는 한국어 사유와 종료 코드 1이다."""
    base = _cli_layout(v1_c, tmp_path)
    pdir = tmp_path / "projects" / "P"
    reviews = pdir / "reviews"
    # 입력 초안
    assert _cli(capsys, ["d-template"] + base)[0] == 2                          # --crop 없음(사용법 오류)
    code, out, _ = _cli(capsys, ["d-template", "--crop", CROP] + base)
    draft = pdir / d_cli.DRAFT_NAME
    assert code == 0 and json.loads(draft.read_text(encoding="utf-8")) == DIN
    code, _, err = _cli(capsys, ["d-template", "--crop", "NO_SUCH_PROFILE"] + base)
    assert code == 1 and err.startswith("중단:")
    # 순서가 틀리면 거부(종료 코드 1, 한국어 사유)
    for cmd in (["design"], ["analyze"], ["handoff"], ["stop-report"], ["next-round"]):
        code, _, err = _cli(capsys, cmd + base + ["--mode", "MOCK"])
        assert code == 1 and err.startswith("중단:"), cmd
    # NEXT_ROUND v2
    code, out, _ = _cli(capsys, ["next-round", "--file", str(draft), "--mode", "MOCK"] + base)
    assert code == 0 and "LLM 모드: MOCK" in out and out.strip().endswith("NEXT_ROUND_v2.json")
    code, _, err = _cli(capsys, ["review-apply", "--kind", "NEXT_ROUND"] + base)
    assert code == 1 and "--version" in err
    code, _, err = _cli(capsys, ["review-apply", "--kind", "NEXT_ROUND", "--version", "2"] + base)
    assert code == 1 and err.startswith("중단:")                               # 검수지를 채우지 않았다
    s2 = _sheet(reviews / "NEXT_ROUND_v2.json")
    _fill(reviews / "NEXT_ROUND_v2.json", meta_option=s2["recommendation"], flag_acks=_acks(s2))
    code, out, err = _cli(capsys, ["review-apply", "--kind", "NEXT_ROUND", "--version", "2"] + base)
    assert code == 0 and json.loads(out)["meta_option"] == "CONTINUE" and "다음: design" in err
    # DESIGN v3 → 원장 등록
    code, out, _ = _cli(capsys, ["design"] + base)
    assert code == 0 and out.strip().endswith("DESIGN_v3.json")
    _fill(reviews / "DESIGN_v3.json")
    assert _cli(capsys, ["review-apply", "--kind", "DESIGN", "--version", "3"] + base)[0] == 0
    code, out, _ = _cli(capsys, ["ledger-verify"] + base)
    assert code == 0 and json.loads(out)["designs"]["DSN-R2-001"]["ok"]
    assert _cli(capsys, ["export-config", "--run", "3"] + base)[0] == 0         # 설정 파일 내보내기만
    code, _, err = _cli(capsys, ["export-config", "--run", "99"] + base)
    assert code == 1 and "작기 99" in err
    code, _, err = _cli(capsys, ["import-measurements", "--run", "3"] + base)
    assert code == 1 and "--harvest" in err
    # 작기 3·4·5: 가상 시설 명령(StageD가 D 작기를 찾는다) → 이상 사건 검수 → 잠금 → 검수
    for n in (3, 4, 5):
        assert vrun.main(base + ["--run", str(n), "--truth-variant", "V1"]) == 0
        cult = json.loads((pdir / f"d/run{n}/cultivation.json").read_text(encoding="utf-8"))
        while cult.get("pending"):
            v = cult["pending"]["version"]
            _fill(reviews / f"OPERATION_EVENT_v{v}.json")
            assert _cli(capsys, ["review-apply", "--kind", "OPERATION_EVENT", "--version", str(v)] + base)[0] == 0
            assert vrun.main(base + ["--run", str(n)]) == 0
            cult = json.loads((pdir / f"d/run{n}/cultivation.json").read_text(encoding="utf-8"))
        assert cult["harvested"] and cult.get("started_at")
        cfg = json.loads((pdir / f"d/run{n}" / vrun.CONFIG_FILE).read_text(encoding="utf-8"))
        assert cfg == {"seed": 7 + 101 * n, "faults": [], "facility_seed": 7, "truth_variant": "V1"}
        code, out, _ = _cli(capsys, ["lock-data", "--run", str(n)] + base)
        assert code == 0
        v = _version(out.strip())
        _fill(reviews / f"DATA_LOCK_v{v}.json")
        assert _cli(capsys, ["review-apply", "--kind", "DATA_LOCK", "--version", str(v)] + base)[0] == 0
    assert vrun.main(base + ["--run", "6"]) == 1                                # 설계에 없는 작기
    # INTERPRETATION v2
    code, out, _ = _cli(capsys, ["analyze", "--mode", "MOCK"] + base)
    assert code == 0 and out.strip().endswith("INTERPRETATION_v2.json")
    _fill(reviews / "INTERPRETATION_v2.json")
    assert _cli(capsys, ["review-apply", "--kind", "INTERPRETATION", "--version", "2"] + base)[0] == 0
    code, out, _ = _cli(capsys, ["status"] + base)
    d = json.loads(out)["D"]
    assert code == 0 and d["rounds"]["2"]["INTERPRETATION"] and d["remaining"] == {"runs": 3, "rounds": 1}
    assert all(r["locked"] for r in d["rounds"]["2"]["runs"].values())
    # NEXT_ROUND v3: 권고는 허용 옵션 안. D 입력은 v2에서만 받는다
    code, _, err = _cli(capsys, ["next-round", "--file", str(draft), "--mode", "MOCK"] + base)
    assert code == 1 and "v2에서만" in err
    code, out, _ = _cli(capsys, ["next-round", "--mode", "MOCK"] + base)
    s3 = _sheet(reviews / "NEXT_ROUND_v3.json")
    assert code == 0 and s3["recommendation"] in s3["allowed_options"]
    # 해석 승인 뒤 재잠금: 강제와 사유가 있어야 하고, 하류 승인 목록을 먼저 보인다
    code, _, err = _cli(capsys, ["lock-data", "--run", "4"] + base)
    assert code == 1 and "force-relock" in err
    assert _cli(capsys, ["lock-data", "--run", "4", "--force-relock"] + base)[0] == 1
    assert _cli(capsys, ["lock-data", "--run", "4", "--reason", "x"] + base)[0] == 1
    code, out, err = _cli(capsys, ["lock-data", "--run", "4", "--force-relock", "--reason", "매핑 재확인(시험)"] + base)
    assert code == 0 and "STALE이 될 하류 승인: INTERPRETATION v2" in err and "DATA_LOCK_v" in out
    audit = [json.loads(x) for x in (pdir / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(e["event"] == "D_FORCE_RELOCK" and e["run_no"] == 4 for e in audit)
    # 원장 변조 → ledger-verify 종료 코드 1
    led = pdir / "d" / "ledger.jsonl"
    lines = led.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["prediction"]["mean"] += 1.0
    led.write_text("\n".join([json.dumps(first)] + lines[1:]) + "\n", encoding="utf-8")
    code, _, err = _cli(capsys, ["ledger-verify"] + base)
    assert code == 1 and "LEDGER_TAMPERED" in err
