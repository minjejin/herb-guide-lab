"""B 단계 8번 에이전트3 해석문 초안의 실제 Claude API 시험. `HERB_LIVE_API=1`이고 키가 있을 때만 돈다.

A·B 단계는 모의 모드와 가상 재배 시설로 돌리고, 해석문 초안만 실제 API로 부른다(호출 1회).
결과 요약은 runs/live_stage_b.json에 남긴다(커밋하지 않는다).
"""
import json
import os
from pathlib import Path

import pytest

from herb_ai.agents.agent3_analysis import draft_baseline_interpretation
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.round0 import BaselineReport
from herb_ai.llm.client import anthropic_available, resolve_api_key
from herb_ai.stage_a.pipeline import fill_sheet
from tests.test_stage_b import CROP, INPUT, _version, stage_b  # noqa: F401  (픽스처)
from virtual_farm.lab import VirtualLab

pytestmark = [pytest.mark.live_api, pytest.mark.skipif(
    os.environ.get("HERB_LIVE_API") != "1" or not resolve_api_key() or not anthropic_available(),
    reason="HERB_LIVE_API=1과 API 키가 있을 때만")]


def test_agent3_interpretation_live(stage_b):  # noqa: F811
    from herb_ai.llm.claude_client import ClaudeClient
    st = stage_b
    fill_sheet(st.submit_round0(INPUT), "APPROVED", "sim"); st.apply_review("DESIGN", 1)
    lab = VirtualLab(CROP, 7, [{"kind": "HVAC_FAILURE", "start_day": 10, "delta": 4.0}], st.dir / "vf.json")
    st.start_cultivation(lab)
    r = st.run_days(lab)
    fill_sheet(r["sheet"], "APPROVED", "sim"); st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
    st.run_days(lab); st.harvest(lab)
    fill_sheet(st.lock_data(), "APPROVED", "sim"); st.apply_review("DATA_LOCK", 1)
    st.analyze()
    rep = BaselineReport.model_validate_json((st.dir / "baseline_report.json").read_text(encoding="utf-8"))
    feas = FeasibilityAssessment.model_validate(json.loads((st.dir / "feasibility_3.json").read_text())[0])

    draft, check, prov = draft_baseline_interpretation(rep, feas, ClaudeClient())
    summary = {"validation": check, "served_model": prov.served_model if prov else None,
               "fallback_used": prov.fallback_used if prov else None,
               "tokens": [prov.input_tokens, prov.output_tokens] if prov else None,
               "latency_ms": prov.latency_ms if prov else None,
               "draft": draft.model_dump() if draft else None}
    out = Path("runs"); out.mkdir(exist_ok=True)
    (out / "live_stage_b.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    assert prov is not None and prov.served_model
    assert check["passed"], check
