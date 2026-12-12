"""모의(규칙 기반) 클라이언트 (명세 7.5). 키 없이 돈다.

- 등록된 초안(픽스처)이 있으면 그것을 돌려준다(테스트용 정답 답 레코드).
- 선별(screen)에 등록된 초안이 없으면 카탈로그의 검색어로 만든 키워드 규칙 답을 낸다.
  인용문은 입력 글자에서 그대로 잘라 오므로 인용 대조를 통과한다.
- 추출(extract)에 등록된 초안이 없으면 실험과 답을 빈 목록으로 돌려준다.
출력은 Claude 출력과 같은 검증 파이프라인을 거친다.
"""
from __future__ import annotations

import json
import re

from pydantic import BaseModel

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
            return schema.model_validate(complete_draft(draft)), {"model": None}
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
