"""C 단계 짝 배치(PAIRED_SCREEN)의 실제 Claude API 시험: 에이전트1(요인 후보)·에이전트2(수정안·예상 결과)·
에이전트3(판정 기록). `HERB_LIVE_API=1`이고 키가 있을 때만 돈다(호출 3회 안팎). A·B 단계와 작기 재배는 모의 모드·
가상 재배 시설(가정값)이고 연구원은 SIMULATED다. 결과 요약은 runs/live_stage_c_paired.json에 남긴다(커밋하지 않는다).
키 값은 출력하지 않는다.
"""
import json
import os
from pathlib import Path

import pytest

from herb_ai.llm.client import MODEL_ID, anthropic_available, resolve_api_key
from herb_ai.stage_a.pipeline import fill_sheet
from herb_ai.stage_c.select import paired_run_count
from tests.test_stage_c import R1, _cultivate, stage_c  # noqa: F401  (픽스처)

pytestmark = [pytest.mark.live_api, pytest.mark.skipif(
    os.environ.get("HERB_LIVE_API") != "1" or not resolve_api_key() or not anthropic_available(),
    reason="HERB_LIVE_API=1과 API 키가 있을 때만")]

PAIRED = {**R1, "layout": "PAIRED_SCREEN", "max_runs": None}


def test_stage_c_paired_agents_live(stage_c):  # noqa: F811
    from herb_ai.llm.claude_client import ClaudeClient
    st = stage_c
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    prov_path = st._p("provenance.jsonl")
    n_before = len(prov_path.read_text(encoding="utf-8").splitlines()) if prov_path.exists() else 0
    st.client = ClaudeClient()                       # 이 뒤의 에이전트 호출만 실제 API
    sheet = st.propose_round1(PAIRED)
    d = st.design
    s = json.loads(sheet.read_text(encoding="utf-8"))["summary"]
    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("DESIGN", 2)
    for run in d.runs:
        _cultivate(st, st.run_scope(run.run_no), 100 + run.run_no)
    st.analyze_round1()
    rep = json.loads(st._p("round1_report.json").read_text(encoding="utf-8"))
    j = json.loads(st._p("round1_judgments.json").read_text(encoding="utf-8"))
    provs = [json.loads(x) for x in prov_path.read_text(encoding="utf-8").splitlines()[n_before:]]
    live = [p for p in provs if p["llm_mode"] == "CLAUDE"]
    summary = {
        "layout": d.round1_input.layout,
        "conditions": [(c.condition_id, c.factor_code, c.treatment_value) for c in d.conditions],
        "runs": [r.shelf_arms for r in d.runs], "not_tested": d.not_tested,
        "modifications": [m.model_dump() for m in d.modifications], "agent2_check": s["agent2_check"],
        "expected_agent2": [e.model_dump() for e in d.expected if e.source == "AGENT2"],
        "results": [(r["condition_id"], r["judgment"], r.get("hold_reason")) for r in rep["results"]],
        "warnings": rep["warnings"], "judgments": j,
        "calls": [{k: p.get(k) for k in ("task", "slot_id", "model", "served_model", "fallback_used",
                                         "input_tokens", "output_tokens", "latency_ms")} for p in live]}
    out = Path("runs"); out.mkdir(exist_ok=True)
    (out / "live_stage_c_paired.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str),
                                                  encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    assert d.round1_input.layout == "PAIRED_SCREEN" and d.conditions
    assert len(d.runs) == paired_run_count(len(d.conditions))
    assert live and all(p["served_model"] and p["fallback_used"] is False and p["model"] == MODEL_ID for p in live)
    assert (rep["method_trace"][0]).startswith("효과: 식물 단위 log, 처리 트레이 대 합친 기준 자료")
    assert not any("보정" in w for w in rep["warnings"])                 # 사용자 가정 B6: 보정·경고 없음
    assert j["status"] == "VALIDATED"
