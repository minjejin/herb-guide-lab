"""A 단계 실제 Claude API 시험. `HERB_LIVE_API=1`이고 키가 있을 때만 돈다(비용이 든다).

가짜 논문 5편(tests/fixtures/stage_a)으로 1~4번을 끝까지 돌린다. 연구원 검수는 모의(SIMULATED)다.
정답 고정 비교가 아니라 측정이다: 스키마 통과, 답 유효 비율, 인용 대조, 묶음 생성, 판정 계산을 본다.
결과 요약은 runs/live_stage_a.json에 남긴다(커밋하지 않는다).
"""
import json
import os
from collections import Counter
from pathlib import Path

import pytest

from herb_ai.domain.literature import Publication
from herb_ai.llm.client import anthropic_available, resolve_api_key
from herb_ai.stage_a.pipeline import StageA, fill_sheet
from tests.fixtures.stage_a import papers as F

pytestmark = [pytest.mark.live_api, pytest.mark.skipif(
    os.environ.get("HERB_LIVE_API") != "1" or not resolve_api_key() or not anthropic_available(),
    reason="HERB_LIVE_API=1과 API 키가 있을 때만")]


def test_stage_a_live(tmp_path):
    from herb_ai.llm.claude_client import ClaudeClient
    st = StageA(tmp_path / "p", tmp_path / "c", ClaudeClient(), actor="SIMULATED")
    fill_sheet(st.submit_form(F.FORM), "APPROVED", "sim"); st.apply_review("REQUIREMENTS", 1)
    for k, p in F.PUBLICATIONS.items():
        st.add_publication(Publication.model_validate(p), role=F.ROLES[k])
        st.add_source_text(k, F.SOURCES[k], "fixture")
    fill_sheet(st.run_chemotype(), "APPROVED", "sim"); st.apply_review("TARGET", 1)
    fill_sheet(st.screen(), "APPROVED", "sim"); st.apply_review("SCREENING", 1)
    sheet = st.extract()
    fill_sheet(sheet, "APPROVED", "sim"); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    sheet2 = st.feasibility_stage2()

    rd = lambda n: json.loads((st.dir / n).read_text(encoding="utf-8"))
    scr, ext, table = rd("screening.json"), rd("extraction.json"), rd("evidence_table.json")
    chem, f1, f2 = rd("chemotype.json"), rd("feasibility_1.json"), rd("feasibility_2.json")
    provs = [json.loads(l) for l in (st.dir / "provenance.jsonl").read_text().splitlines()]
    summary = {
        "screen_decisions": {k: v["decision"] for k, v in scr["results"].items()},
        "chemotype_valid": f"{sum(a['valid'] for a in chem['answers'])}/{len(chem['answers'])}",
        "extract_valid": f"{sum(a['valid'] for a in ext['answers'])}/{len(ext['answers'])}",
        "invalid_reasons": Counter(a["invalid_reason"] for a in ext["answers"] + chem["answers"] if not a["valid"]),
        "experiments": [r["experiment_id"] for r in ext["records"]],
        "bundles": [(b["factor"], b["outcome"], b["chemotype"], b["certainty"], b["flags"]) for b in table["bundles"]],
        "feasibility_1": [(r["cultivar"], r["verdict"], r["cultivar_chemotype"]) for r in f1],
        "feasibility_2": [(r["cultivar"], r["verdict"], r["reachable_weight_share"]) for r in f2],
        "calls": [(p["task"], p["served_model"], p["fallback_used"], p["input_tokens"], p["output_tokens"],
                   p["latency_ms"]) for p in provs],
    }
    out = Path("runs"); out.mkdir(exist_ok=True)
    (out / "live_stage_a.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))

    assert all(p["served_model"] for p in provs)
    assert summary["screen_decisions"]["fx:p4"] == "EXCLUDE"
    assert sum(a["valid"] for a in ext["answers"]) / len(ext["answers"]) >= 0.8
    assert table["bundles"], "효과 묶음이 하나도 만들어지지 않았다"
    assert f2 and sheet2.exists()
