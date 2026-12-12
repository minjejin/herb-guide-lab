"""C 단계 에이전트1(요인 후보)·에이전트2(수정안·예상 결과)·에이전트3(판정 기록)의 실제 Claude API 시험.
`HERB_LIVE_API=1`이고 키가 있을 때만 돈다(호출 3회 안팎). A·B 단계와 작기 재배는 모의 모드·가상 재배 시설이다.
결과 요약은 runs/live_stage_c.json에 남긴다(커밋하지 않는다).
"""
import json
import os
from pathlib import Path

import pytest

from herb_ai.llm.client import anthropic_available, resolve_api_key
from herb_ai.stage_a.pipeline import fill_sheet
from tests.test_stage_c import R1, _cultivate, stage_c  # noqa: F401  (픽스처)

pytestmark = [pytest.mark.live_api, pytest.mark.skipif(
    os.environ.get("HERB_LIVE_API") != "1" or not resolve_api_key() or not anthropic_available(),
    reason="HERB_LIVE_API=1과 API 키가 있을 때만")]


def test_stage_c_agents_live(stage_c):  # noqa: F811
    from herb_ai.llm.claude_client import ClaudeClient
    st = stage_c
    fill_sheet(st.analyze(), "APPROVED", "sim", "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    st.client = ClaudeClient()
    sheet = st.propose_round1(R1)
    d = st.design
    s = json.loads(sheet.read_text(encoding="utf-8"))["summary"]
    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("DESIGN", 2)
    for run in d.runs:
        _cultivate(st, st.run_scope(run.run_no), 100 + run.run_no)
    st.analyze_round1()
    j = json.loads(st._p("round1_judgments.json").read_text(encoding="utf-8"))
    provs = [json.loads(l) for l in st._p("provenance.jsonl").read_text().splitlines()]
    live = [p for p in provs if p["llm_mode"] == "CLAUDE"]
    summary = {
        "candidates": [c.model_dump() for c in d.candidates],
        "conditions": [(c.condition_id, c.factor_code, c.treatment_value) for c in d.conditions],
        "not_tested": d.not_tested,
        "modifications": [m.model_dump() for m in d.modifications], "agent2_check": s["agent2_check"],
        "expected_agent2": [e.model_dump() for e in d.expected if e.source == "AGENT2"],
        "judgments": j,
        "judgment_records": len(j["records"]), "judgment_removed": j["validation"]["removed"],
        "calls": [(p["task"], p["served_model"], p["fallback_used"], p["input_tokens"], p["output_tokens"],
                   p["latency_ms"]) for p in live]}
    out = Path("runs"); out.mkdir(exist_ok=True)
    (out / "live_stage_c.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    assert len(live) == 3 and all(p["served_model"] for p in live)
    assert d.conditions and any(e.source == "AGENT2" for e in d.expected)
    assert j["status"] == "VALIDATED"
