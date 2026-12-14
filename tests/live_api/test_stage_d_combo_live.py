"""D 단계 새 경로(PAIRED_COMBO) 에이전트2(propose_combo_pairs, 슬롯 S18)·에이전트3(draft_round_judgment, 슬롯 S11)의
실제 Claude API 시험.

`HERB_LIVE_API=1`이고 API 키가 있을 때만 돈다(실제 호출 3회 안팎). 0차수·C(짝 배치)·D 작기 재배는 모의 모드·가상 재배
시설(정답 변형 V4, 가정값)이고 연구원은 SIMULATED다. 흐름: NEXT_ROUND v2(에이전트2 실제 호출) → 토의 회차 한 번
(`--revise`, 연구원 메모 포함, 에이전트2 실제 호출) → 권고대로 승인(Python 기본 쌍) → DESIGN v3 → 작기 하나 →
INTERPRETATION v2(에이전트3 실제 호출). 에이전트2 쌍 초안은 채택하지 않는다(채택은 연구원 결정이다).

확인·출력: 에이전트2 검증 상태와 제거 사유, 남은 쌍의 트레이가 Python 해석(하드 필터·방 규칙)을 통과했는지, 메모 답변이
있는지, 에이전트3 남은 기록의 판정·합격 값이 Python 값과 같은지, 출처 기록(모델, 응답 모델, 토큰, 서버 대체 없음).
결과 요약은 runs/live_stage_d_combo.json에 남긴다(커밋하지 않는다). 키 값은 출력하지 않는다.
"""
import json
import os
from pathlib import Path

import pytest

from herb_ai.llm.client import MODEL_ID, anthropic_available, resolve_api_key
from herb_ai.stage_a.pipeline import StageError, fill_sheet
from herb_ai.stage_d import slots
from tests.test_stage_d_combo_flow import (
    CASES, D_SEED_BASE, DIN, acks, build_paired_c, cultivate, proposal, sheet_of, write_discussion,
)

pytestmark = [pytest.mark.live_api, pytest.mark.skipif(
    os.environ.get("HERB_LIVE_API") != "1" or not resolve_api_key() or not anthropic_available(),
    reason="HERB_LIVE_API=1과 API 키가 있을 때만")]

CASE = "factors3"              # 요인 3개(토의 입력으로 C 미결정 요인을 더한다): 후보가 여럿이라 쌍 초안을 낼 수 있다
LIVE_TASKS = {"propose_combo_pairs": "S18", "draft_round_judgment": "S11"}


def test_stage_d_combo_agents_live(tmp_path):
    from herb_ai.llm.claude_client import ClaudeClient
    extras, include = CASES[CASE]
    st = build_paired_c(tmp_path / "live", extras)      # C 끝까지는 모의
    st.client = ClaudeClient()                           # 이 뒤의 에이전트 호출만 실제 API
    prov_path = st._p("provenance.jsonl")
    n_before = len(prov_path.read_text(encoding="utf-8").splitlines()) if prov_path.exists() else 0

    # ---- NEXT_ROUND v2: 회차 1(메모 없음) → 회차 2(연구원 메모 + 요인 더하기)
    st.next_round(DIN)
    first = proposal(st, 2)
    write_discussion(st, 2, {"notes": "순위표 위쪽 후보와 다른 요인 조합도 한 번 보고 싶다(시험 메모)",
                             "include_factors": [{"factor_code": f, "reason": "시험"} for f in include]})
    path = st.next_round(revise=True)
    s = sheet_of(path)
    prop = proposal(st, 2)
    checks = [first["agent2_check"], prop["agent2_check"]]
    cand = {c["candidate_id"]: c for c in prop["candidates"]}
    pair_checks = []
    for pair in prop["agent2_pairs"]:
        # 남은 쌍은 Python 해석(하드 필터·방 규칙·이미 잰 조합)을 다시 통과해야 한다(등록부는 쓰지 않는 미리 보기)
        rows = [{"source": "AGENT2", "ref": t["tray_id"], "reason": "검사"} for t in pair["trays"]]
        reg = st._registry()
        try:
            st._combo_resolve(2, rows, st._combo_ctx(2, st._proposal(2), reg), reg, "CONTINUE", None)
            resolvable = True
        except StageError as e:
            resolvable = str(e)
        trays = [{"tray_id": t["tray_id"], "candidate_id": t.get("candidate_id"),
                  "candidate_known": t.get("candidate_id") is None or t["candidate_id"] in cand,
                  "setpoints_match": t.get("candidate_id") not in cand
                  or cand[t["candidate_id"]]["setpoints"] == t.get("setpoints")} for t in pair["trays"]]
        pair_checks.append({"pair_id": pair["pair_id"], "resolvable": resolvable, "trays": trays})

    # ---- 권고대로 승인(에이전트2 쌍은 채택하지 않는다) → DESIGN v3 → 작기 → INTERPRETATION v2(에이전트3)
    rec, tgt = s["recommendation"], s["recommended_target"]
    assert rec in ("CONTINUE", "CONFIRM_ROUND"), rec
    fill_sheet(path, "APPROVED", "sim", meta_option=rec, meta_target=tgt, flag_acks=acks(s))
    st.apply_review("NEXT_ROUND", 2)
    design = sheet_of(st.propose_design())["summary"]["design"]
    fill_sheet(st.sheet_path("DESIGN", 3), "APPROVED", "sim")
    st.apply_review("DESIGN", 3)
    for run in st._design_d(2).runs:
        cultivate(st, st.run_scope(run.run_no), D_SEED_BASE + 101 * run.run_no)
    si = sheet_of(st.analyze_round())
    report, j = si["summary"]["report"], si["summary"]["judgments"]
    c_report = st._read("round1_report.json")
    python, _ = slots.judgment_inputs(
        report, bundle_ids={b for c in st.design.conditions for b in c.bundle_ids},
        c_effect_ids={e["effect_id"] for r in c_report["results"] for e in r["effects"]}, combination=set())
    rec_checks = [{"arm_id": r["arm_id"],
                   "python_match": (r["judgment"], r["acceptance_status"]) == (
                       python[r["arm_id"]]["judgment"], python[r["arm_id"]]["acceptance_status"])}
                  for r in j["records"]]

    provs = [json.loads(x) for x in prov_path.read_text(encoding="utf-8").splitlines()[n_before:]]
    calls = [{k: x.get(k) for k in ("task", "slot_id", "model", "served_model", "fallback_used", "input_tokens",
                                     "output_tokens", "latency_ms", "prompt_version")}
             for x in provs if x["llm_mode"] == "CLAUDE"]
    summary = {
        "agent2": {"checks": checks, "pairs": prop["agent2_pairs"], "pair_checks": pair_checks,
                   "note_reply": prop["agent2_note_reply"],
                   "expected": prop["expected"],
                   "expected_status_in_design": {e["expectation_id"]: e["status"] for e in design["expected"]}},
        "agent3": {"status": j["status"], "validation": j["validation"], "records": j["records"],
                   "record_checks": rec_checks},
        "recommendation": [rec, tgt], "acceptance": {a["arm_id"]: a["acceptance"] for a in report["arms"]},
        "calls": calls}
    out = Path("runs")
    out.mkdir(exist_ok=True)
    (out / "live_stage_d_combo.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str),
                                                 encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1, default=str))

    # 출처: 에이전트2 2회(토의 회차마다), 에이전트3 1회. 응답 모델·토큰이 있고 서버 대체가 없다
    assert sorted(c["task"] for c in calls) == sorted(["propose_combo_pairs"] * 2 + ["draft_round_judgment"]), calls
    for c in calls:
        assert c["slot_id"] == LIVE_TASKS[c["task"]] and c["model"] == MODEL_ID, c
        assert c["served_model"] and c["fallback_used"] is False, c
        assert (c["input_tokens"] or 0) > 0 and (c["output_tokens"] or 0) > 0, c
    # 에이전트2: 호출은 성공했고(H10 아님), 남은 쌍의 트레이는 Python 해석을 통과한 것만 남았다. 메모가 있으면 답한다
    for ch in checks:
        assert ch["slot_id"] == "S18" and ch.get("error") is None and ch["status"] in ("VALIDATED", "NO_DRAFT"), ch
    assert prop["agent2_check"]["source_key"] == "round2:agent2:r02"
    assert all(x["resolvable"] is True and all(t["candidate_known"] and t["setpoints_match"] for t in x["trays"])
               for x in pair_checks), pair_checks
    assert prop["agent2_note_reply"], "연구원 메모에 대한 답변이 없다"
    assert prop.get("approved_arms") in (None, [])                       # 에이전트2 쌍은 채택하지 않았다
    # 에이전트3: 기록이 남았고 판정·합격 값이 Python 값과 같다
    assert j["status"] == "VALIDATED" and j["validation"]["slot_id"] == "S11", j["validation"]
    assert j["records"] and all(x["python_match"] for x in rec_checks), rec_checks
