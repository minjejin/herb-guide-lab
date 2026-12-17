"""D 단계 에이전트2(propose_round_modification, 슬롯 S18)·에이전트3(draft_round_judgment, 슬롯 S11)의 실제 Claude API 시험
(설계 docs/decisions/stage_d_design.md 12.7절 #27).

`HERB_LIVE_API=1`이고 API 키가 있을 때만 돈다(실제 호출 2회 안팎). A·B·C 단계와 D 작기 재배는 모의 모드·가상 재배 시설
(정답 변형 V1, 가정값)이고 연구원은 SIMULATED다. 흐름은 도달 가능 시험 양식(tests/fixtures/stage_d_forms.py)으로
NEXT_ROUND v2(에이전트2 실제 호출) → DESIGN v3 → 작기 3·4·5 → INTERPRETATION v2(에이전트3 실제 호출)다.
에이전트2 수정안은 채택하지 않는다(채택은 연구원 결정이고, 실제 API 수정안의 채택 경로는 이 시험 범위 밖이다).

확인·출력: 검증 통과율과 제거 사유(에이전트2 수정안·예상 결과, 에이전트3 판정 기록), 남은 기록의 판정·합격·비교 값이
Python 값과 같은지, 숫자 인용(인용한 숫자 ID가 숫자 표에 있고 문장의 숫자가 그 값과만 같은지), 출처 기록(모델,
응답 모델, 토큰, 지연, 서버 대체 없음). 결과 요약은 runs/live_stage_d.json에 남긴다(커밋하지 않는다). 키 값은 출력하지 않는다.
"""
import json
import os
from pathlib import Path

import pytest

from herb_ai.domain.round1 import Round1Report
from herb_ai.domain.round_d import NextRoundProposal, RoundDesign, RoundReport
from herb_ai.knowledge.citation import numbers_in
from herb_ai.llm.client import MODEL_ID, anthropic_available, resolve_api_key
from herb_ai.llm.grounding import _strip_ids
from herb_ai.stage_a.pipeline import fill_sheet
from herb_ai.stage_d import analysis as an
from herb_ai.stage_d import slots
from tests.test_stage_d import DIN, _acks, _copy, _run_round, _sheet, reach_c, reach_locked  # noqa: F401  (픽스처)

pytestmark = [pytest.mark.live_api, pytest.mark.skipif(
    os.environ.get("HERB_LIVE_API") != "1" or not resolve_api_key() or not anthropic_available(),
    reason="HERB_LIVE_API=1과 API 키가 있을 때만")]

LIVE_TASKS = {"propose_round_modification": "S18", "draft_round_judgment": "S11"}


def _rate(kept: int, total: int):
    return None if not total else round(kept / total, 3)


def test_stage_d_agents_live(reach_c, tmp_path):  # noqa: F811
    from herb_ai.llm.claude_client import ClaudeClient
    st = _copy(reach_c, tmp_path / "live")          # C 끝(모의)까지 만든 프로젝트 사본
    st.client = ClaudeClient()                       # 이 뒤의 에이전트 호출만 실제 API
    prov_path = st._p("provenance.jsonl")
    n_before = len(prov_path.read_text(encoding="utf-8").splitlines()) if prov_path.exists() else 0

    # ---- NEXT_ROUND v2: 에이전트2(S18) 실제 호출. 권고·후보는 Python 값이고 AI 초안은 채택하지 않는다
    p2 = st.next_round(DIN)
    s2 = _sheet(p2)
    prop = NextRoundProposal.model_validate(s2["summary"]["proposal"])
    assert s2["recommendation"] == "CONTINUE", s2["recommendation"]          # 결정론 시드(시험 고정)의 권고
    fill_sheet(p2, "APPROVED", "sim", meta_option="CONTINUE", flag_acks=_acks(s2))
    st.apply_review("NEXT_ROUND", 2)
    a2 = prop.agent2_check
    space = prop.search_space
    dims = {d.factor_code: d for d in space.dimensions}
    mods = [m.model_dump(mode="json") for m in prop.modifications]
    # 근거 문장 숫자 검사에서 뺄 알려진 ID(파이프라인 `check_round_agent2`와 같은 범위): 처리·요인·설정값 키·결과·허용 근거
    _, allowed2 = st._evidence_by_factor(space, st.approved_db_v2(), 2)
    known2 = ({a.arm_id for a in prop.final_arms} | {a.treatment_id for a in prop.final_arms} | set(dims)
              | {d.setpoint_key for d in space.dimensions} | set(allowed2)
              | set(st._snapshot_d(2).outcomes))
    known2.discard(None)
    mod_checks = []
    for m in prop.modifications:
        d = dims[m.factor_code]
        on_grid = abs((m.proposed_value - d.control_value) / d.step - round((m.proposed_value - d.control_value)
                                                                             / d.step)) < 1e-6
        mod_checks.append({"modification_id": m.modification_id, "arm_id": m.arm_id, "valid": m.valid,
                           "in_range": d.lo <= m.proposed_value <= d.hi, "on_grid": on_grid,
                           "rationale_numbers": numbers_in(_strip_ids(m.rationale, known2)),
                           "scored": m.model_score is not None})

    # ---- DESIGN v3 → 작기 3·4·5(가상 시설, 모의) → INTERPRETATION v2: 에이전트3(S11) 실제 호출
    s3d = _sheet(st.propose_design())
    design = RoundDesign.model_validate(s3d["summary"]["design"])
    fill_sheet(st.sheet_path("DESIGN", 3), "APPROVED", "sim")
    st.apply_review("DESIGN", 3)
    _run_round(st, 2)
    p = st.analyze_round()
    si2 = _sheet(p)
    fill_sheet(p, "APPROVED", "sim")
    st.apply_review("INTERPRETATION", 2)
    report = RoundReport.model_validate(si2["summary"]["report"])
    j = si2["summary"]["judgments"]
    numbers = si2["summary"]["numbers"]

    # 에이전트3 검증 입력을 파이프라인과 같은 방식으로 다시 만들어 남은 기록을 다시 대조한다
    c_report = Round1Report.model_validate(st._read("round1_report.json"))
    python, allowed = slots.judgment_inputs(
        report, bundle_ids={b for c in st.design.conditions for b in c.bundle_ids},
        c_effect_ids={e.effect_id for r in c_report.results for e in r.effects}, combination=set())
    known = set(allowed) | set(numbers) | set(python) | {v["treatment_id"] for v in python.values()}
    rec_checks = []
    for r in j["records"]:
        py = python[r["arm_id"]]
        cited = {i: numbers.get(i) for i in r["cited_numbers"]}
        in_statement = numbers_in(_strip_ids(r["statement"], known))
        rec_checks.append({
            "arm_id": r["arm_id"], "treatment_id": r["treatment_id"],
            "python_match": (r["judgment"], r["acceptance_status"], r["comparison"]) == (
                py["judgment"], py["acceptance_status"], py.get("comparison")),
            "evidence_own": all(x in py["evidence_ids"] for x in r["evidence"] + r["counter_evidence"]),
            "cited": cited, "cited_known": all(v is not None for v in cited.values()),
            "statement_numbers": in_statement,
            "statement_numbers_match": all(n in set(cited.values()) for n in in_statement)})

    # ---- 출처 기록(이번 시험의 실제 호출만)
    provs = [json.loads(x) for x in prov_path.read_text(encoding="utf-8").splitlines()[n_before:]]
    live = [x for x in provs if x["llm_mode"] == "CLAUDE"]
    calls = [{k: x.get(k) for k in ("task", "slot_id", "model", "served_model", "fallback_used", "effort",
                                     "input_tokens", "output_tokens", "latency_ms", "prompt_version")} for x in live]

    total2 = (a2.get("n_modifications") or 0) + (a2.get("n_expected") or 0)
    summary = {
        "agent2": {"check": a2, "pass_rate": _rate(len(prop.modifications) + len(prop.expected), total2),
                   "removed": a2.get("removed"), "rejected": a2.get("rejected"), "modifications": mods,
                   "modification_checks": mod_checks,
                   "expected": [e.model_dump(mode="json") for e in prop.expected],
                   "expected_status_in_design": {e.expectation_id: e.status for e in design.expected},
                   "accepted_modifications": prop.accepted_modifications,
                   "candidate": prop.chosen[0].point if prop.chosen else None,
                   "final_arms": [(a.arm_id, a.treatment_id, a.setpoints) for a in prop.final_arms]},
        "agent3": {"status": j["status"], "validation": j["validation"],
                   "pass_rate": _rate(len(j["records"]), j["validation"].get("n_records") or 0),
                   "records": j["records"], "record_checks": rec_checks,
                   "python": {a: {k: v for k, v in py.items() if k != "evidence_ids"} for a, py in python.items()},
                   "numbers": numbers},
        "acceptance": {a.arm_id: a.acceptance for a in report.arms},
        "calls": calls}
    out = Path("runs")
    out.mkdir(exist_ok=True)
    (out / "live_stage_d.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str),
                                           encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))

    # 출처: 실제 호출은 에이전트2·에이전트3 각 1회, 응답 모델·토큰이 있고 서버 대체가 없다
    assert sorted(c["task"] for c in calls) == sorted(LIVE_TASKS), calls
    for c in calls:
        assert c["slot_id"] == LIVE_TASKS[c["task"]] and c["model"] == MODEL_ID, c
        assert c["served_model"] and c["fallback_used"] is False, c
        assert (c["input_tokens"] or 0) > 0 and (c["output_tokens"] or 0) > 0, c
    # 에이전트2: 호출 자체는 성공했고(H10 아님), 남은 수정안은 허용 범위·간격 격자 안이며 문장에 숫자가 없다.
    # AI 초안은 채택하지 않았으므로 후보 처리는 Python 선택 그대로다
    assert a2["slot_id"] == "S18" and a2["source_key"] == "round2:agent2" and a2.get("error") is None, a2
    assert a2["status"] in ("VALIDATED", "PARTIAL", "NO_DRAFT"), a2
    assert all(x["valid"] and x["in_range"] and x["on_grid"] and x["scored"] and not x["rationale_numbers"]
               for x in mod_checks), mod_checks
    assert all("-CAN" in m.arm_id for m in prop.modifications)          # 대조군·현 최적은 고칠 수 없다
    assert prop.accepted_modifications == []
    can = next(a for a in prop.final_arms if a.role == "CANDIDATE")
    assert {k: can.setpoints[k] for k in prop.chosen[0].point} == prop.chosen[0].point
    # 에이전트3: 기록이 남았고(C 실제 시험과 같은 기준), 남은 기록은 Python 값·자기 근거·숫자 표와 맞는다
    assert j["status"] == "VALIDATED" and j["validation"]["slot_id"] == "S11", j["validation"]
    assert j["records"] and all(x["python_match"] and x["evidence_own"] and x["cited_known"]
                                and x["statement_numbers_match"] for x in rec_checks), rec_checks
    assert numbers == an.number_table(report)
