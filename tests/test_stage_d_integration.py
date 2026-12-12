"""D 단계 통합 점검 시험(설계 docs/decisions/stage_d_design.md 12.7절).

- 12.7 시험 목록 1~25번과 시험 함수 대응표. 대응한 시험 함수가 이름 바뀜·삭제로 사라지면 이 시험이 실패한다
  (26 운영 특성과 27 실제 API는 기본 시험 밖이라 넣지 않는다).
- 19번의 "정체 → 확정 처리가 있으면 FINALIZE" 종단 경로(V3). "없으면 STOP" 경로는 tests/test_stage_d_more.py에 있다.
- 명령줄 보강: 없는 프로젝트에 빈 폴더를 만들지 않는다. 가상 시설 명령은 작기 시작이 거부되면 작기 설정을 남기지 않는다.
모의 LLM, SIMULATED 연구원, 가상 재배 시설(정답 변형 V3, 가정값). 시드는 모두 고정이라 경로가 결정론이다.
"""
import ast
import json
import shutil
from pathlib import Path

import pytest

import virtual_farm.run as vrun
from herb_ai.domain.round1 import Round1Report
from herb_ai.domain.round_d import HandoffE, NextRoundProposal, RoundReport
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_d import cli as d_cli
from tests.fixtures.stage_d_forms import REACHABLE_ACCEPTANCE, REACHABLE_FORM
from tests.test_stage_a_e2e import _setup_sources
from tests.test_stage_b import INPUT
from tests.test_stage_d import DIN
from tests.test_stage_d_more import (
    C_SEEDS, _approve_next, _cultivate, _design_and_run, _design_c, _finish_c, _interpret, _open, _run_c, _sheet,
)
from tests.test_virtual_farm_variants import _FakeStage

TESTS = Path(__file__).resolve().parent

# ------------------------------------------------------------------ 12.7 대응표

COVERAGE = {
    1: ["test_stage_d_stats.py::test_t_quantile_exact_matches_table_and_c_approximation"],
    2: ["test_stage_d_stats.py::test_fit_ols_matches_c_fit_treatment",
        "test_stage_d_stats.py::test_fit_ols_recovers_youden_truth_and_rank",
        "test_stage_d_stats.py::test_cell_multiplier_youden_and_crossover"],
    3: ["test_stage_d_space.py::test_youden_balance_over_1000_seeds",
        "test_stage_d_space.py::test_all_72_randomizations_are_balanced",
        "test_stage_d_space.py::test_confirm_runs_crossover",
        "test_stage_d.py::test_design_v3_youden_ledger_and_runs"],
    4: ["test_stage_d_stats.py::test_pooled_variance_degrees_of_freedom_accounting",
        "test_stage_d_stats.py::test_pooled_variance_prior_combination_formula",
        "test_stage_d_stats.py::test_unit_interval_coverage_and_plant_level_pseudo_replication"],
    5: ["test_stage_d_model.py::test_flat_prior_equals_projected_weighted_least_squares",
        "test_stage_d_model.py::test_tested_point_sd_smaller_than_extrapolated_and_curvature_formula",
        "test_stage_d_model.py::test_tested_settings_have_smaller_posterior_sd_in_snapshot",
        "test_stage_d_model.py::test_same_seed_same_samples_and_model_version",
        "test_stage_d_model.py::test_cholesky_failure_gives_model_failed"],
    6: ["test_stage_d_model.py::test_desirability_array_matches_c_desirability"],
    7: ["test_stage_d_model.py::test_joint_p_meet_differs_from_independent_product",
        "test_stage_d_model.py::test_cei_nonnegative_zero_at_incumbent_and_bounded_by_ei"],
    8: ["test_stage_d_space.py::test_trust_box_bounds_conservative_mode_and_radius_update",
        "test_stage_d_space.py::test_grid_is_full_step_grid_inside_trust_box_and_coarsens",
        "test_stage_d_space.py::test_point_blocks_each_filter",
        "test_stage_d_space.py::test_candidates_always_inside_range_trust_and_step_grid",
        "test_stage_d_model.py::test_candidates_inside_range_trust_and_step_grid",
        "test_stage_d_model.py::test_conservative_mode_halves_radius_and_drops_uncertain_points",
        "test_stage_d_model.py::test_update_radius_wrapper"],
    9: ["test_stage_d_stats.py::test_acceptance_status_boundaries",
        "test_stage_d_stats.py::test_hold_reason_cases",
        "test_stage_d_stats.py::test_d_floor_on_example_purpose_form"],
    10: ["test_stage_d_rules.py::test_rule0_blocked",
         "test_stage_d_rules.py::test_rule1_adjust_target_codes_and_priority",
         "test_stage_d_rules.py::test_rule2_goal_met_counts_distinct_rounds",
         "test_stage_d_rules.py::test_c_retro_counts_only_when_g0_4_passes",
         "test_stage_d_rules.py::test_preregistered_reproduction_required",
         "test_stage_d_rules.py::test_surprise_requires_acknowledgement",
         "test_stage_d_rules.py::test_rule3_continue_records_provisional_finalist",
         "test_stage_d_rules.py::test_rule4_confirm_incumbent_when_budget_is_two",
         "test_stage_d_rules.py::test_rule5_finalize_eligible_at_cap_stagnation_or_no_candidate",
         "test_stage_d_rules.py::test_rule6_stop_codes",
         "test_stage_d_rules.py::test_stagnation_definition",
         "test_stage_d_rules.py::test_deadline_limits_rounds",
         "test_stage_d_rules.py::test_researcher_choice_rejections",
         "test_stage_d_rules.py::test_evaluate_rejects_bad_inputs"],
    11: ["test_stage_d_space.py::test_registry_same_setting_same_id_and_modifications_get_new_id"],
    12: ["test_stage_d_space.py::test_ledger_chain_idempotent_and_tamper_detection",
         "test_stage_d_space.py::test_ledger_gate_and_registration_after_run_start",
         "test_stage_d_space.py::test_ledger_scoring_grades_and_calibration"],
    13: ["test_stage_d_agents.py::test_filter_names_map_to_agent2_reason_codes",
         "test_stage_d_agents.py::test_agent2_check_reason_codes_each",
         "test_stage_d_agents.py::test_agent2_cannot_touch_locked_arms_even_with_valid_values",
         "test_stage_d_agents.py::test_expectation_registration_needs_exact_premise"],
    14: ["test_stage_d_agents.py::test_judgment_check_reason_codes_each"],
    15: ["test_architecture.py::test_stage_d_deterministic_modules_do_not_import_llm",
         "test_architecture.py::test_stage_d_deterministic_modules_do_not_import_llm_transitively",
         "test_architecture.py::test_only_slots_imports_agents_in_stage_d",
         "test_architecture.py::test_llm_schemas_have_no_forbidden_fields",
         "test_architecture.py::test_llm_schema_rejects_extra_keys",
         "test_architecture.py::test_no_crop_or_compound_names_in_code",
         "test_architecture.py::test_no_dynamic_execution"],
    16: ["test_stage_d.py::test_example_form_recommends_adjust_target_and_stop_report"],
    17: ["test_stage_d.py::test_next_round_v2_retro_and_provisional_incumbent",
         "test_stage_d.py::test_design_v3_youden_ledger_and_runs",
         "test_stage_d.py::test_interpretation_v2_and_ledger_scoring",
         "test_stage_d.py::test_confirm_round_then_finalize_and_handoff",
         "test_stage_d.py::test_chain_ledger_and_upstream_files_unchanged"],
    18: ["test_stage_d_more.py::test_two_factor_combination_interaction_and_composition_variance"],
    19: ["test_stage_d_more.py::test_v3_stagnation_without_finalist_stops",
         "test_stage_d_integration.py::test_v3_stagnation_with_eligible_incumbent_finalizes",
         "test_stage_d_rules.py::test_rule5_finalize_eligible_at_cap_stagnation_or_no_candidate"],
    20: ["test_stage_d_more.py::test_confirm_round_with_two_runs_left"],
    21: ["test_stage_d.py::test_no_positive_factor_recommends_stop",
         "test_stage_d.py::test_next_round_v2_retro_and_provisional_incumbent"],
    22: ["test_stage_d.py::test_next_round_edits_rescore_or_keep_previous",
         "test_stage_d.py::test_direct_candidate_value_is_marked_researcher",
         "test_stage_d_more.py::test_next_round_edit_refusals_keep_previous_and_direct_edit_is_marked"],
    23: ["test_stage_d.py::test_tampered_report_or_ledger_invalidates_downstream",
         "test_stage_d.py::test_design_change_or_rerun_blocks",
         "test_stage_d.py::test_relock_after_interpretation_needs_force",
         "test_stage_d_more.py::test_tampered_round_report_invalidates_chain_and_blocks_next_round",
         "test_stage_d_more.py::test_tampered_next_round_or_c_report_stops_runs",
         "test_stage_d_more.py::test_ledger_tamper_and_next_action_fields_elsewhere",
         "test_stage_d_stats.py::test_next_round_fields_only_on_next_round_v2_or_later"],
    24: ["test_virtual_farm_variants.py::test_no_variant_output_is_byte_identical",
         "test_stage_c.py::test_stage_c_full_flow",
         "test_stage_d_stats.py::test_plant_conc_split_keeps_plant_rows",
         "test_stage_d_more.py::test_virtual_farm_command_output_unchanged_with_stage_d"],
    25: ["test_stage_d_more.py::test_status_time_after_round2_is_recorded",
         "test_stage_d.py::test_chain_ledger_and_upstream_files_unchanged"],
}


def _test_names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}


def test_design_test_list_items_1_to_25_are_mapped_to_existing_tests():
    assert sorted(COVERAGE) == list(range(1, 26))
    names: dict[str, set[str]] = {}
    for item, refs in COVERAGE.items():
        assert refs, item
        for ref in refs:
            fname, func = ref.split("::")
            if fname not in names:
                names[fname] = _test_names(TESTS / fname)
            assert func in names[fname], (item, ref)


# ------------------------------------------------------------------ 12.7 #19 정체 + 확정 처리 → FINALIZE

# 합격 기준만 넓힌 시험용 양식(가정값). 조성 목표·바람직도·정답 V3·시드는 tests/test_stage_d_more.py의 STOP 경로와 같다.
# 같은 측정값에서 현 최적(C 원적색 조건)의 소급 판정과 2차수 판정이 모두 MEETS가 되도록 강도비 하한과 생체중 하한만 낮췄다
LOOSE_ACCEPTANCE = {**REACHABLE_ACCEPTANCE, "intensity_min_ratio": 0.65, "yield_min_g_per_plant": 43.0}
LOOSE_FORM = {**REACHABLE_FORM, "acceptance": LOOSE_ACCEPTANCE,
              "notes": "D 단계 종단 시험용 변형(가정값): 도달 가능 양식에서 강도비·생체중 하한만 낮췄다"}


def _build_c(root, form, variant, seeds):
    """A·B 단계, 0차수, C 설계·작기·해석(근거 DB v2)까지."""
    st = _open(root)
    fill_sheet(st.submit_form(form), "APPROVED", "sim"); st.apply_review("REQUIREMENTS", 1)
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
    _design_c(st)
    _run_c(st, variant, seeds)
    _finish_c(st)
    return st


def test_v3_stagnation_with_eligible_incumbent_finalizes(tmp_path):
    """V3(정점이 C 수준 근처): 2차수 후보 비교가 정체(UNDETERMINED)이고 현 최적이 서로 다른 2개 차수(C 소급 + 2차수
    사전 등록)에서 MEETS라 Eligible → FINALIZE(GOAL_MET, 규칙 2). 같은 측정값에서 합격 기준이 좁으면 Eligible이 없어
    STOP(STAGNATION)이다(tests/test_stage_d_more.py). 현 최적이 아닌 처리만 Eligible인 정체 경로(규칙 5
    CONFIRMED_AT_STAGNATION)는 차수 상한 2에서는 종단으로 나오지 않아 정지 규칙 진리표가 확인한다."""
    st = _build_c(tmp_path / "v3", LOOSE_FORM, "V3", C_SEEDS)
    rep1 = Round1Report.model_validate(st._read("round1_report.json"))
    assert rep1.results[0].judgment == "POSITIVE"
    # 결정론: 같은 프로젝트 사본에서 NEXT_ROUND v2 산출물(대리 모델·후보·소급 판정·등록부)이 바이트 단위로 같다
    shutil.copytree(tmp_path / "v3", tmp_path / "v3b")
    _open(tmp_path / "v3b").next_round(DIN)
    s2 = _sheet(st.next_round(DIN))
    for name in ("d/round2/next_round.json", "d/round2/surrogate.json", "d/round2/retro.json", "d/treatments.json"):
        assert st._p(name).read_bytes() == (tmp_path / "v3b" / "p" / name).read_bytes(), name
    p2 = NextRoundProposal.model_validate(s2["summary"]["proposal"])
    retro = {e.treatment_id: e for e in p2.acceptance_history}
    assert retro["TRT002"].status == "MEETS" and retro["TRT002"].counts_toward_meeting
    assert (p2.incumbent["treatment_id"], p2.incumbent["status"]) == ("TRT002", "CONFIRMABLE")
    assert p2.selection_mode == "EXPLOIT" and s2["recommendation"] == "CONTINUE"
    assert p2.stop_eval.eligible == []                                # 사전 등록 재현(P)이 아직 없다
    _approve_next(st, 2)
    _design_and_run(st, 2, "V3")
    rep = RoundReport.model_validate(_interpret(st, 2)["summary"]["report"])
    arms = {a.role: a for a in rep.arms}
    assert arms["INCUMBENT"].treatment_id == "TRT002" and arms["INCUMBENT"].acceptance == "MEETS"
    can = arms["CANDIDATE"].treatment_id
    assert [c.result for c in rep.comparison if c.a_treatment == can] == ["UNDETERMINED"]
    p3 = st.next_round()
    s3 = _sheet(p3)
    ev = NextRoundProposal.model_validate(s3["summary"]["proposal"]).stop_eval
    assert ev.stagnation is True and ev.eligible == ["TRT002"]
    assert (ev.recommendation, ev.reason_code, ev.target_treatment) == ("FINALIZE", "GOAL_MET", "TRT002")
    assert next(r for r in ev.rules if r.rule == 2).result
    assert next(r for r in ev.rules if r.rule == 3).inputs["stagnation"] is True
    assert ev.settings["TRT002"]["meet_rounds"] == [1, 2] and ev.settings["TRT002"]["P"]
    assert "FINALIZE" in s3["allowed_options"] and s3["recommended_target"] == "TRT002"
    # 다른 처리(Eligible 아님)를 확정하려 하면 거부, 권고대로 승인하면 E로 넘긴다
    fill_sheet(p3, "APPROVED", "sim", "후보를 확정해 본다", meta_option="FINALIZE", meta_target=can)
    with pytest.raises(StageError, match="FINALIZE"):
        st.apply_review("NEXT_ROUND", 3)
    raw = _sheet(p3)
    raw["meta_target"] = None
    p3.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert _approve_next(st, 3).meta_option == "FINALIZE"
    h = HandoffE.model_validate(json.loads(st.handoff().read_text(encoding="utf-8")))
    assert h.finalist_id == "TRT002" and h.validity_inputs["rounds_meeting"] == 2
    assert len(h.interpretation_chain) == 2                          # C 해석 + 2차수 해석
    with pytest.raises(StageError, match="FINALIZE"):
        st.stop_report()


# ------------------------------------------------------------------ 명령줄 보강

def test_cli_refuses_missing_project_without_creating_folder(tmp_path, capsys):
    for cmd in (["status"], ["ledger-verify"], ["d-template", "--crop", "X"], ["next-round", "--mode", "MOCK"]):
        code = d_cli.main(cmd + ["--project", "NOPE", "--projects-dir", str(tmp_path / "projects"),
                                 "--corpus-dir", str(tmp_path / "corpus")])
        assert code == 1 and "프로젝트 폴더가 없다" in capsys.readouterr().err, cmd
    assert not (tmp_path / "projects").exists() and not (tmp_path / "corpus").exists()


class _RefusingStage(_FakeStage):
    """작기 시작을 거부하는 가짜 프로젝트(원장 게이트 G-LEDGER 거부를 흉내 낸다)."""

    def run_scope(self, k):
        scope = super().run_scope(k)

        def refuse(lab):
            raise StageError("G-LEDGER: 시험용 거부")
        scope.start_cultivation = refuse
        return scope


def test_virtual_farm_command_keeps_no_run_config_when_start_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(vrun, "make_client", lambda mode: None)
    monkeypatch.setattr(_FakeStage, "started", [])
    base = ["--project", "P", "--projects-dir", str(tmp_path)]
    pdir = tmp_path / "P"
    monkeypatch.setattr(vrun, "StageD", _RefusingStage)
    assert vrun.main(base + ["--run", "3", "--truth-variant", "V1", "--seed", "11"]) == 1
    assert "G-LEDGER" in capsys.readouterr().err
    assert not (pdir / "c/run3" / vrun.CONFIG_FILE).exists() and not (pdir / vrun.VARIANT_FILE).exists()
    # 거부가 풀리면 그때의 인자로 시작하고 설정을 남긴다
    monkeypatch.setattr(vrun, "StageD", _FakeStage)
    assert vrun.main(base + ["--run", "3", "--truth-variant", "V1"]) == 0
    cfg = json.loads((pdir / "c/run3" / vrun.CONFIG_FILE).read_text(encoding="utf-8"))
    assert cfg == {"seed": 7 + 3 * 101, "faults": [], "facility_seed": 7, "truth_variant": "V1"}
    assert _FakeStage.started == [("c/run3/", "V1", 7)]
