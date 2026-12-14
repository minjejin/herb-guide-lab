"""모의(규칙 기반) 클라이언트 (명세 7.5). 키 없이 돈다.

- 등록된 초안(픽스처)이 있으면 그것을 돌려준다(테스트용 정답 답 레코드).
- 선별(screen)에 등록된 초안이 없으면 카탈로그의 검색어로 만든 키워드 규칙 답을 낸다.
  인용문은 입력 글자에서 그대로 잘라 오므로 인용 대조를 통과한다.
- 추출(extract)에 등록된 초안이 없으면 실험과 답을 빈 목록으로 돌려준다.
출력은 Claude 출력과 같은 검증 파이프라인을 거친다.
"""
from __future__ import annotations

import json
import math
import re

from pydantic import BaseModel, ValidationError

from herb_ai.llm.client import LLMFailure
from herb_ai.llm.schemas import AnswerOut, ExtractionDraft, ScreeningDraft, complete_draft


class MockLLMClient:
    mode = "MOCK"

    def __init__(self, registry: dict[tuple[str, str], dict | list] | None = None):
        # (task, source_key) → 초안 dict, 또는 호출마다 차례로 돌려줄 초안 목록
        self.registry = dict(registry or {})
        self.calls: list[tuple[str, str]] = []

    def register(self, task: str, source_key: str, draft: dict | list) -> None:
        self.registry[(task, source_key)] = draft

    def structured(self, *, task: str, system: str, user: str, schema: type[BaseModel], effort: str,
                   source_key: str) -> tuple[BaseModel, dict]:
        n_before = sum(1 for c in self.calls if c == (task, source_key))
        self.calls.append((task, source_key))
        draft = self.registry.get((task, source_key))
        if isinstance(draft, list):
            draft = draft[min(n_before, len(draft) - 1)]
        if draft is not None:
            try:
                return schema.model_validate(complete_draft(draft)), {"model": None}
            except ValidationError as e:
                # 실제 클라이언트(claude_client)와 같은 계약: 스키마 위반은 LLMFailure("SCHEMA")이고 흐름은
                # "초안 없음"(H10)으로 계속된다(D 검수 2026-12-12)
                raise LLMFailure("SCHEMA", str(e)[:300]) from None
        payload = _payload(user)
        if task == "screen":
            return _keyword_screen(payload), {"model": None}
        if task == "draft_interpretation":
            return _template_interpretation(payload), {"model": None}
        if task == "propose_factors":
            return _rule_factors(payload), {"model": None}
        if task == "propose_modification":
            return _rule_agent2(payload), {"model": None}
        if task == "draft_judgment":
            return _template_judgment(payload), {"model": None}
        if task == "propose_round_modification":
            return _rule_round_agent2(payload), {"model": None}
        if task == "draft_round_judgment":
            return _template_round_judgment(payload), {"model": None}
        if task == "propose_combo_pairs":
            return _rule_combo_pairs(payload), {"model": None}
        if task in ("draft_e_report", "draft_guide_text"):
            return _template_e_document(payload), {"model": None}
        return ExtractionDraft(publication_answers=[], experiments=[]), {"model": None}


def _payload(user: str) -> dict:
    m = re.search(r"<data>\n(.*)\n</data>", user, re.S)
    return json.loads(m.group(1)) if m else {}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text or "") if s.strip()]


def _find(sentences: list[str], words: list[str]) -> str | None:
    for s in sentences:
        low = s.casefold()
        if any(w.casefold() in low for w in words):
            return s
    return None


def _keyword_screen(payload: dict) -> ScreeningDraft:
    src = payload.get("source", {})
    title = _sentences(src.get("title", ""))
    sents = title + _sentences(src.get("abstract") or "")
    cc = payload.get("crop_context", {})
    kw = payload.get("search_terms", {})
    ans = []

    def out(**kw_):
        return AnswerOut.model_validate(complete_draft({"answers": [kw_]})["answers"][0])

    def add(q, a, quote):
        if quote:
            ans.append(out(question_id=q, answer=a, quote=quote, location="title" if quote in title else "abstract"))
        else:
            ans.append(out(question_id=q, answer="UNCLEAR", unclear_kind="NOT_STATED"))

    crop_words = [cc.get("genus", "")] + kw.get("crop", [])
    s1 = _find(sents, [w for w in crop_words if w])
    add("S1", "YES", s1)
    add("S2", "YES", _find(sents, kw.get("outcomes", [])))
    ans.append(out(question_id="S3", answer="UNCLEAR", unclear_kind="NOT_STATED"))
    sp = _find(sents, [cc.get("reference_species", "")] + cc.get("other_species", []))
    if sp:
        ans.append(out(question_id="S4", answer=None, value=sp, quote=sp,
                       location="title" if sp in title else "abstract"))
    tr = _find(sents, ["treat", "effect of", "influence of", "were grown under", "처리"])
    add("S5", "TREATMENT", tr)
    return ScreeningDraft(answers=ans)


def _template_interpretation(payload: dict):
    """숫자 표만 인용하는 템플릿 해석문(모의)."""
    from herb_ai.llm.schemas import InterpretationDraft, InterpretationSentence as S
    n = payload.get("numbers", {})
    f = payload.get("feasibility", {})
    sents = [S(sentence_id="S1", text=f"0차수 실측 조성으로 본 화학형은 {payload.get('measured_chemotype')}이다.",
               cited_ids=[])]
    i = 2
    for k in payload.get("key_compounds", []):
        rid, tid = f"N:{k}:rel_pct", f"N:{k}:target_pct"
        if rid in n and tid in n:
            sents.append(S(sentence_id=f"S{i}", text=f"{k}의 실측 상대 함량은 {n[rid]:g}%이고 목표는 {n[tid]:g}%이다.",
                           cited_ids=[rid, tid]))
            i += 1
        elif tid in n and f"N:{k}:detected_pct" in n:
            did = f"N:{k}:detected_pct"
            sents.append(S(sentence_id=f"S{i}", text=f"{k}는 시료의 {n[did]:g}%에서만 검출되었고 목표는 {n[tid]:g}%이다.",
                           cited_ids=[did, tid]))
            i += 1
    if "N:fresh_weight_g" in n:
        sents.append(S(sentence_id=f"S{i}", text=f"주당 생체중 기하평균은 {n['N:fresh_weight_g']:g} g이다.",
                       cited_ids=["N:fresh_weight_g"]))
        i += 1
    if "N:shelves_needed_max" in n:
        sents.append(S(sentence_id=f"S{i}", text=f"예시 기준으로 처리당 필요한 선반 수는 {n['N:shelves_needed_max']:g}개다.",
                       cited_ids=["N:shelves_needed_max"]))
        i += 1
    sents.append(S(sentence_id=f"S{i}", text=f"3차 실현 가능성 판정은 '{f.get('verdict_label')}'이다.", cited_ids=[]))
    count = n["N:n_shelves"]
    limit = (f"선반 {count:g}개로는 선반 분산을 추정할 수 없다." if count < 2 else
             f"선반 {count:g}개로 계산한 필요 반복 수는 대략값이다.")
    lim = [S(sentence_id="L1", text=limit, cited_ids=["N:n_shelves"])]
    return InterpretationDraft(sentences=sents, limitations=lim)


def _rule_factors(payload: dict):
    """요인마다 확실성 높음·중간 묶음을 근거로, 목표 간극을 줄이는 방향의 후보를 낸다(필터는 흉내 내지 않는다)."""
    from herb_ai.llm.schemas import FactorProposalDraft, FactorProposalOut
    gaps = payload.get("target_gaps", {})
    by: dict[str, list[dict]] = {}
    for b in payload.get("bundles", []):
        by.setdefault(b["factor"], []).append(b)
    out = []
    for f, bs in by.items():
        good = [b for b in bs if b["certainty"] in ("HIGH", "MODERATE")] or bs
        score = sum((b.get("pooled_lnrr") or 0) * (1 if gaps.get(b["outcome"].split("@")[0], 0) > 0 else -1)
                    for b in good if b["outcome"].split("@")[0] in gaps)
        out.append(FactorProposalOut(factor_code=f, direction="INCREASE" if score >= 0 else "DECREASE",
                                     bundle_ids=[b["bundle_id"] for b in good],
                                     rationale="근거 묶음의 효과 방향이 목표 간극을 줄이는 쪽이다(모의 규칙)."))
    return FactorProposalDraft(proposals=out)


def _rule_agent2(payload: dict):
    """수정안 없음. 예상 결과는 결정론 참고 예상을 그대로 옮긴다(모의 규칙, 명세 7.5의 MAINTAIN에 해당)."""
    from herb_ai.llm.schemas import Agent2Draft, ExpectationOut
    exps = [ExpectationOut(condition_id=x["condition_id"], outcome=x["outcome"], direction=x["direction"],
                           magnitude_pct=x["magnitude_pct"], evidence_ids=x["evidence_ids"],
                           rationale="결정론 참고 예상과 같다(모의).")
            for x in payload.get("reference_expectations", [])]
    return Agent2Draft(modifications=[], expected=exps)


def _template_judgment(payload: dict):
    from herb_ai.llm.schemas import JudgmentDraft, JudgmentOut
    fb = {"POSITIVE": "KEEP", "NEGATIVE": "REVERT", "UNDETERMINED": "CHECK_MORE"}
    recs = []
    for c in payload.get("conditions", []):
        sig = [e["effect_id"] for e in c["effects"] if e["significant"]]
        contra = [e["effect_id"] for e in c["effects"] if e["reproduction"] == "CONTRADICTED"]
        j = c["python_judgment"]
        recs.append(JudgmentOut(
            condition_id=c["condition_id"], judgment=j, evidence=sig if j != "UNDETERMINED" else [],
            counter_evidence=contra, feedback_to_agent2=fb[j], cited_numbers=[],
            statement=f"{c['condition_id']} 조건의 Python 판정은 {j}이다. "
                      + ("반대 근거 없음." if not contra else "문헌과 반대 방향인 효과가 있다.")))
    return JudgmentDraft(records=recs)


# ---------------------------------------------------------------- D 단계(n차수)

_MOCK_DIRECTION_EPS = 0.01   # 예측 Δlog의 절댓값이 이보다 작으면 방향 NONE(모의 규칙의 예시값)


def _grid_round(v: float) -> float:
    v = round(float(v), 10)
    return 0.0 if v == 0 else v


def _rule_round_agent2(payload: dict):
    """n차수 에이전트2 모의(결정론): 근거 ID가 있는 첫 후보 처리의 첫 요인에 설정 간격 1칸 수정안 1개를 내고,
    대조군이 아닌 처리마다 key_outcomes 예상을 낸다. 값은 payload의 후보 값·간격·허용 범위·신뢰 영역에서만 읽는다.
    예상 방향과 크기는 payload의 모형 예측 평균(Δlog, 있으면)을 옮긴 것이고, 없으면 NONE·null이다.
    6.2절 필터는 흉내 내지 않는다(검증은 Python이 한다)."""
    from herb_ai.llm.schemas import RoundAgent2Draft, RoundExpectationOut, RoundModificationOut
    arms = payload.get("arms", {})
    factors = payload.get("factors", {})
    allowed = set(payload.get("allowed_evidence_ids", []))
    keys = sorted(payload.get("key_outcomes", []))

    def ev_of(code: str) -> list[str]:
        return [e for e in factors[code].get("evidence_ids", []) if e in allowed]

    mods, mod_arm = [], None
    for arm_id in sorted(arms):
        a = arms[arm_id]
        if a.get("locked") or a.get("role") != "CANDIDATE":
            continue
        for code in sorted(factors):
            f = factors[code]
            key, step, origin = f["setpoint_key"], float(f["step"]), float(f["origin"])
            cur = a.get("point", {}).get(key)
            if cur is None or not ev_of(code):
                continue
            lo, hi = float(f["lo"]), float(f["hi"])
            if f.get("trust"):
                lo, hi = max(lo, float(f["trust"][0])), min(hi, float(f["trust"][1]))
            for sign in (1, -1):
                v = _grid_round(origin + (round((float(cur) - origin) / step) + sign) * step)
                if lo - 1e-9 * step <= v <= hi + 1e-9 * step:
                    mods.append(RoundModificationOut(
                        arm_id=arm_id, factor_code=code, value=v, unit=f["unit"], evidence_ids=ev_of(code),
                        rationale="후보 값에서 설정 간격 한 칸을 옮겨 본다(모의 규칙)."))
                    mod_arm = arm_id
                    break
            if mods:
                break
        if mods:
            break
    exps = []
    for arm_id in sorted(arms):
        a = arms[arm_id]
        if a.get("role") == "CONTROL":
            continue
        point = a.get("point", {})
        changed = [c for c in sorted(factors)
                   if abs(float(point.get(factors[c]["setpoint_key"], factors[c]["origin"]))
                          - float(factors[c]["origin"])) > 0.5 * float(factors[c]["step"])]
        ev = sorted({e for c in (changed or sorted(factors)) for e in ev_of(c)})
        if not ev:
            continue
        premises = [[]] + ([["M0"]] if arm_id == mod_arm else [])
        for k in keys:
            m = (a.get("pred") or {}).get(k, {}).get("mean")
            if m is None:
                direction, pct = "NONE", None
            else:
                direction = "UP" if m > _MOCK_DIRECTION_EPS else "DOWN" if m < -_MOCK_DIRECTION_EPS else "NONE"
                pct = round((math.exp(m) - 1) * 100, 1)
            for p in premises:
                exps.append(RoundExpectationOut(
                    arm_id=arm_id, outcome=k, direction=direction, magnitude_pct=pct, evidence_ids=ev,
                    rationale="모형 예측 평균의 방향을 옮겼다(모의 규칙).", for_modifications=p))
    return RoundAgent2Draft(modifications=mods, expected=exps)


def _plain(v) -> str:
    """숫자 표 값을 문장에 쓸 글자로(지수 표기 없이, 표의 값과 같은 수로 읽히게)."""
    if isinstance(v, int) or float(v).is_integer():
        return str(int(v))
    return f"{float(v):.10f}".rstrip("0").rstrip(".")


def _template_round_judgment(payload: dict):
    """n차수 에이전트3 모의: Python 판정·합격·비교 값을 그대로 옮기고, 그 처리의 숫자 ID 하나를 인용한다."""
    from herb_ai.llm.schemas import RoundJudgmentDraft, RoundJudgmentOut
    fb = {"POSITIVE": "KEEP", "NEGATIVE": "REVERT", "UNDETERMINED": "CHECK_MORE"}
    numbers = payload.get("numbers", {})
    recs = []
    for r in payload.get("records", []):
        j, acc, cmp_ = r["python_judgment"], r["python_acceptance"], r.get("python_comparison")
        own = set(r.get("evidence_ids", []))
        sig = [e for e in r.get("significant_effect_ids", []) if e in own]
        cited = [i for i in sorted(r.get("number_ids", [])) if i in numbers][:1]
        text = f"{r['arm_id']} 처리의 Python 합격 판정은 {acc}이고 대조군 대비 판정은 {j}이다."
        text += f" 같은 차수 비교 결과는 {cmp_}이다." if cmp_ else " 같은 차수 비교 값은 없음."
        text += "".join(f" 숫자 표의 인용 값은 {_plain(numbers[i])}이다." for i in cited)
        text += " 반대 근거 없음."
        recs.append(RoundJudgmentOut(
            arm_id=r["arm_id"], judgment=j, acceptance_status=acc, comparison=cmp_,
            evidence=sig if j != "UNDETERMINED" else [], counter_evidence=[],
            feedback_to_agent2=fb.get(j, "CHECK_MORE"),
            statement=text, cited_numbers=cited))
    return RoundJudgmentDraft(records=recs)


def _rule_combo_pairs(payload: dict):
    """새 경로 에이전트2 모의(결정론): 정보 쪽 순위표(예측 sd 큰 순) 1위와, 그것과 요인 집합이 다른 확정 쪽 순위표의 첫 후보를
    쌍 하나로 낸다(Python 기본 쌍은 확정 쪽 1·2위라 다른 쌍이 되기 쉽다). 근거 ID는 켠 요인들의 허용 근거이고, 예상은
    payload의 후보 예측 평균(합친 기준 자료 대비 Δlog)을 방향과 % 크기로 옮긴 것이다. 연구원 메모가 있으면 참고 자료로
    읽었다는 답변을 단다. 하드 필터·방 규칙은 흉내 내지 않는다(검증은 Python이 한다)."""
    from herb_ai.llm.schemas import ComboPairOut, ComboTrayOut, RoundAgent2Draft, RoundExpectationOut
    allowed = set(payload.get("allowed_evidence_ids", []))
    factors = payload.get("factors", {})
    keys = sorted(payload.get("key_outcomes", []))
    confirm = list(payload.get("ranking_confirm", []))
    info = list(payload.get("ranking_info", []))
    pairs = []
    first = info[0] if info else (confirm[0] if confirm else None)
    second = None
    if first is not None:
        second = next((c for c in confirm + info if set(c["factors_on"]) != set(first["factors_on"])), None)
    if first is not None and second is not None:
        trays = [first, second]
        ev = sorted({e for c in trays for f in c["factors_on"] for e in factors.get(f, {}).get("evidence_ids", [])
                     if e in allowed})
        exps = []
        for name, c in zip(("T1", "T2"), trays):
            for k in keys:
                m = (c.get("pred_log_delta") or {}).get(k)
                if m is None:
                    direction, pct = "NONE", None
                else:
                    direction = "UP" if m > _MOCK_DIRECTION_EPS else "DOWN" if m < -_MOCK_DIRECTION_EPS else "NONE"
                    pct = round((math.exp(m) - 1) * 100, 1)
                    if direction == "NONE":
                        pct = None
                exps.append(RoundExpectationOut(arm_id=name, outcome=k, direction=direction, magnitude_pct=pct,
                                                evidence_ids=ev, rationale="모형 예측 평균의 방향을 옮겼다(모의 규칙).",
                                                for_modifications=[]))
        pairs.append(ComboPairOut(
            trays=[ComboTrayOut(candidate_id=c["candidate_id"], factors_on=None) for c in trays],
            rationale="정보 쪽 순위 첫 후보와 요인 집합이 다른 확정 쪽 후보를 함께 길러 본다(모의 규칙).",
            evidence_ids=ev, expected=exps))
    notes = (payload.get("researcher_notes") or "").strip()
    reply = ("연구원 메모를 참고 자료로 읽었다. 쌍 초안은 Python 순위표에서만 골랐다(모의 규칙)." if notes else None)
    return RoundAgent2Draft(modifications=[], expected=[], tray_pairs=pairs, note_reply=reply)


# ---------------------------------------------------------------- E 단계 결과 문서(S14·S15) 틀 초안
# 문장 후보마다 쓰는 슬롯 키가 있다. 슬롯 값 표에 키가 모두 있을 때만 그 문장을 쓴다(숫자는 슬롯으로만).
_E_SENTENCES = {
    "summary": [("확정 대상 처리 {{v:finalist_id}}의 E 작기 판정은 {{v:e_acceptance}}이고 종합 판정은 {{v:outcome}}이다.",
                 ("v:finalist_id", "v:e_acceptance", "v:outcome")),
                ("판정 규칙은 {{v:final_rule}}이다.", ("v:final_rule",)),
                ("E 판정은 E 작기 {{q:e_runs_n}}개(작기 {{v:e_runs}})를 합친 결과다. 첫 E 작기의 판정은 "
                 "{{v:regrow1_e_acceptance}}였고 연구원이 다시 기르기를 골랐다({{v:regrow1_review_id}}).",
                 ("q:e_runs_n", "v:e_runs", "v:regrow1_e_acceptance", "v:regrow1_review_id"))],
    "judgment": [("향 거리 구간은 {{q:e_aroma_distance_lo}}~{{q:e_aroma_distance_hi}}이고 기준 상한은 "
                  "{{q:criteria_aroma_distance_max}}이다.",
                  ("q:e_aroma_distance_lo", "q:e_aroma_distance_hi", "q:criteria_aroma_distance_max")),
                 ("주당 생체중 구간은 {{q:e_fresh_weight_g_per_plant_lo}}~{{q:e_fresh_weight_g_per_plant_hi}}이고 기준 하한은 "
                  "{{q:criteria_yield_min}}이다.",
                  ("q:e_fresh_weight_g_per_plant_lo", "q:e_fresh_weight_g_per_plant_hi", "q:criteria_yield_min")),
                 ("강도비 구간은 {{q:e_intensity_ratio_vs_reference_lo}}~{{q:e_intensity_ratio_vs_reference_hi}}이다.",
                  ("q:e_intensity_ratio_vs_reference_lo", "q:e_intensity_ratio_vs_reference_hi"))],
    "sensory": [("관능평가 역할은 {{v:sensory_role}}이고 상태는 {{v:sensory_status}}이다.",
                 ("v:sensory_role", "v:sensory_status")),
                ("품질 점수 차 구간은 {{q:sensory_quality_lo}}~{{q:sensory_quality_hi}}이고 이취 점수 차 구간은 "
                 "{{q:sensory_offflavor_lo}}~{{q:sensory_offflavor_hi}}이다.",
                 ("q:sensory_quality_lo", "q:sensory_quality_hi", "q:sensory_offflavor_lo", "q:sensory_offflavor_hi"))],
    "reference": [("합친 기준 자료 보류 사유는 {{v:reference_hold}}이다.", ("v:reference_hold",)),
                  ("E 대조 트레이와 기준 자료의 생체중 로그 비는 {{q:ctl_vs_ref_FRESH_WEIGHT_mean}}이다.",
                   ("q:ctl_vs_ref_FRESH_WEIGHT_mean",))],
    "conditions": [("E 작기 충족은 {{v:cond_E_RUN_MEETS}}, 기준 자료 조건은 {{v:cond_REFERENCE_OK}}, 관능 관문은 "
                    "{{v:cond_SENSORY_GATE}}이다.", ("v:cond_E_RUN_MEETS", "v:cond_REFERENCE_OK", "v:cond_SENSORY_GATE")),
                   ("승인 사슬은 {{v:cond_CHAIN_VALID}}, 설정값 대조는 {{v:cond_SETPOINT_HASH}}, 충족 작기 수 조건은 "
                    "{{v:cond_MEETS_COUNT}}이다.", ("v:cond_CHAIN_VALID", "v:cond_SETPOINT_HASH", "v:cond_MEETS_COUNT"))],
    "overview": [("생장 가이드 {{v:guide_id}}는 품종 {{v:cultivar}}, 재배 방식 {{v:cultivation_method}}의 연구실 결과다.",
                  ("v:guide_id", "v:cultivar", "v:cultivation_method")),
                 ("제공 상태는 {{v:delivery_status}}이다.", ("v:delivery_status",))],
    "setpoints": [("설정값은 아래 표를 따른다. {{v:setpoint_ppfd_umol_m2_s_label}} 설정은 {{q:setpoint_ppfd_umol_m2_s}}이다.",
                   ("v:setpoint_ppfd_umol_m2_s_label", "q:setpoint_ppfd_umol_m2_s"))],
    "expected": [("다음 작기 주당 생체중 예측 구간은 {{q:expected_fresh_weight_g_per_plant_lo}}~"
                  "{{q:expected_fresh_weight_g_per_plant_hi}}이다. 예측이며 보장이 아니다.",
                  ("q:expected_fresh_weight_g_per_plant_lo", "q:expected_fresh_weight_g_per_plant_hi"))],
    "field": [("농장 시설에서는 현장 확인 작기 {{q:field_cycles}}회를 거치고 GC-MS 시료 {{q:field_gcms_samples}}개를 잰다.",
               ("q:field_cycles", "q:field_gcms_samples"))],
}
_E_FALLBACK = "이 절의 값은 Python 표를 따른다."


def _template_e_document(payload: dict):
    from herb_ai.llm.schemas import EDocumentDraft
    slots = payload.get("slots") or {}
    out = []
    for sec in payload.get("sections") or []:
        sid = sec.get("section_id")
        body = " ".join(t for t, keys in _E_SENTENCES.get(sid, []) if all(k in slots for k in keys)) or _E_FALLBACK
        cited = []
        if sid == "judgment" and "c:locks" in slots:
            cited = [x.strip() for x in slots["c:locks"].split(",") if x.strip()]
        out.append({"section_id": sid, "body": body, "cited_ids": cited})
    return EDocumentDraft(sections=out, open_questions=[])
