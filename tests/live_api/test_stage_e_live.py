"""E 단계 에이전트3(draft_e_report, 슬롯 S14 / draft_guide_text, 슬롯 S15)의 실제 Claude API 시험.

`HERB_LIVE_API=1`이고 API 키가 있을 때만 돈다(실제 호출 2회 안팎). D 새 경로를 FINALIZE까지 돌리는 부분, E 확인 재배,
가상 관능 패널은 모의 모드·가상 재배 시설(정답 변형 V4, 가정값)이고 연구원은 SIMULATED다. 흐름: E 설계 → DESIGN 승인 →
E 작기 → 잠금 승인 → 가상 관능 점수 → analyze(에이전트3 S14 실제 호출) → INTERPRETATION 승인 → guide-build(합격이면
에이전트3 S15 실제 호출).

확인·출력: 문서 초안 상태(DRAFTED/NO_DRAFT), 스키마·슬롯 검사 결과(통과 여부, 문제, 버린 절), 렌더링한 문서에 시험용 표시가
있는지, 출처 기록(모델, 응답 모델, 토큰, 서버 대체 없음). 결과 요약은 runs/live_stage_e.json에 남긴다(커밋하지 않는다).
키 값은 출력하지 않는다.
"""
import json
import os
from pathlib import Path

import pytest

from herb_ai.llm.client import MODEL_ID, anthropic_available, resolve_api_key
from herb_ai.stage_a.pipeline import fill_sheet
from herb_ai.stage_e.pipeline import StageE, load_template
from tests.test_stage_d_combo_flow import D_SEED_BASE, _client, cultivate, sheet_of
from tests.test_stage_e_pipeline import _finalize
from virtual_farm.sensory import write_panel_csv

pytestmark = [pytest.mark.live_api, pytest.mark.skipif(
    os.environ.get("HERB_LIVE_API") != "1" or not resolve_api_key() or not anthropic_available(),
    reason="HERB_LIVE_API=1과 API 키가 있을 때만")]

LIVE_TASKS = {"draft_e_report": "S14", "draft_guide_text": "S15"}


def test_stage_e_agent3_documents_live(tmp_path):
    from herb_ai.llm.claude_client import ClaudeClient
    _finalize(tmp_path / "live")                         # D FINALIZE까지는 모의
    st = StageE(tmp_path / "live" / "p", tmp_path / "live" / "c", _client(), actor="SIMULATED")
    tpl = load_template(st.form.crop_profile_id)
    path = st.e_design({**tpl, "project_id": st.form.project_id, "cultivation_method": "수경(시험)"})
    k = st.e_round()
    fill_sheet(path, "APPROVED", "sim")
    st.apply_review("DESIGN", k + 1)
    run = st._e_run()
    cultivate(st, st.run_scope(run.run_no), D_SEED_BASE + 101 * run.run_no)
    st.sensory_sheet()
    st.import_sensory(write_panel_csv(st.dir, st.dir / "e" / "virtual_sensory.csv", 11))

    st.client = ClaudeClient()                           # 이 뒤의 에이전트 호출만 실제 API
    prov_path = st._p("provenance.jsonl")
    n_before = len(prov_path.read_text(encoding="utf-8").splitlines()) if prov_path.exists() else 0
    si = sheet_of(st.analyze())
    verdict = si["summary"]["verdict"]
    s14 = {"draft": si["summary"]["s14_draft"], "check": st._read("e/docs/S14_check.json")}
    fill_sheet(st.sheet_path("INTERPRETATION", k), "APPROVED", "sim")
    st.apply_review("INTERPRETATION", k)
    sg = sheet_of(st.guide_build())
    s15 = {"check": st._read("e/docs/S15_check.json")} if verdict["outcome"] == "E_CONFIRMED" else None
    docs = {}
    for slot in ("S14", "S15"):
        md = st._p(f"e/docs/{slot}.md")
        docs[slot] = md.read_text(encoding="utf-8") if md.exists() else None

    provs = [json.loads(x) for x in prov_path.read_text(encoding="utf-8").splitlines()[n_before:]]
    calls = [{k2: x.get(k2) for k2 in ("task", "slot_id", "model", "served_model", "fallback_used", "input_tokens",
                                       "output_tokens", "latency_ms", "prompt_version")}
             for x in provs if x["llm_mode"] == "CLAUDE"]
    summary = {"verdict": {key: verdict[key] for key in ("outcome", "e_acceptance", "sensory_status", "conditions")},
               "s14": s14, "s15": s15, "bundle_documents": sg["summary"]["bundle"]["documents"],
               "documents": docs, "calls": calls}
    out = Path("runs")
    out.mkdir(exist_ok=True)
    (out / "live_stage_e.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str),
                                           encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))

    expected = ["draft_e_report"] + (["draft_guide_text"] if s15 is not None else [])
    assert sorted(c["task"] for c in calls) == sorted(expected), calls
    for c in calls:
        assert c["slot_id"] == LIVE_TASKS[c["task"]] and c["model"] == MODEL_ID, c
        assert c["served_model"] and c["fallback_used"] is False, c
        assert (c["input_tokens"] or 0) > 0 and (c["output_tokens"] or 0) > 0, c
    # 스키마 검증과 슬롯 검사를 통과한 초안이 남았고, 렌더링한 문서는 시험용 표시로 시작한다
    assert s14["draft"]["status"] == "DRAFTED" and s14["check"]["ok"] is True, s14
    assert docs["S14"] and docs["S14"].startswith("> 농장 제공 불가(완성본 아님, TEST_ONLY)")
    if s15 is not None:
        assert s15["check"]["ok"] is True, s15
        assert docs["S15"] and docs["S15"].startswith("> 농장 제공 불가(완성본 아님, TEST_ONLY)")
