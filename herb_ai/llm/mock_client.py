"""모의(규칙 기반) 클라이언트 (명세 7.5). 키 없이 돈다.

- 등록된 초안(픽스처)이 있으면 그것을 돌려준다(테스트용 정답 답 레코드).
- 선별(screen)에 등록된 초안이 없으면 카탈로그의 검색어로 만든 키워드 규칙 답을 낸다.
  인용문은 입력 글자에서 그대로 잘라 오므로 인용 대조를 통과한다.
- 추출(extract)에 등록된 초안이 없으면 모든 질문을 UNCLEAR(NOT_STATED)로 답한다.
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
    text = f"{src.get('title', '')}. {src.get('abstract') or ''}"
    sents = _sentences(text)
    cc = payload.get("crop_context", {})
    kw = payload.get("search_terms", {})
    ans = []

    def out(**kw_):
        return AnswerOut.model_validate(complete_draft({"answers": [kw_]})["answers"][0])

    def add(q, a, quote):
        if quote:
            ans.append(out(question_id=q, answer=a, quote=quote, location="abstract"))
        else:
            ans.append(out(question_id=q, answer="UNCLEAR", unclear_kind="NOT_STATED"))

    crop_words = [cc.get("genus", "")] + kw.get("crop", [])
    s1 = _find(sents, [w for w in crop_words if w])
    add("S1", "YES", s1)
    add("S2", "YES", _find(sents, kw.get("outcomes", [])))
    ans.append(out(question_id="S3", answer="UNCLEAR", unclear_kind="NOT_STATED"))
    sp = _find(sents, [cc.get("reference_species", "")] + cc.get("other_species", []))
    if sp:
        ans.append(out(question_id="S4", answer=None, value=sp, quote=sp, location="abstract"))
    tr = _find(sents, ["treat", "effect of", "influence of", "were grown under", "처리"])
    add("S5", "TREATMENT", tr)
    return ScreeningDraft(answers=ans)
