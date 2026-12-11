"""LLM 클라이언트 공통: 모드 결정, 키 해석, provenance (명세 7.4·7.7).

키 값은 로그·예외·provenance에 남기지 않는다.
CLAUDE 모드에서 호출이 실패하면 `LLMFailure`를 올리며, 모의 클라이언트로 몰래 바꾸지 않는다.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

LLMMode = Literal["AUTO", "MOCK", "CLAUDE"]
MODEL_ID = "claude-opus-5-5"
EFFORT_BY_TASK = {"screen": "low", "extract": "medium"}  # 예시값 (명세 0.3 AG13)


class LLMFailure(Exception):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__(f"{kind}: {detail}")
        self.kind = kind


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    llm_mode: Literal["CLAUDE", "MOCK"]
    model: str | None = None
    served_model: str | None = None
    fallback_used: bool = False
    task: str
    slot_id: str | None = None
    prompt_version: str
    prompt_hash: str
    input_hash: str
    output_hash: str | None = None
    schema_name: str
    effort: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int | None = None
    started_at: str


class LLMClient(Protocol):
    mode: str

    def structured(self, *, task: str, system: str, user: str, schema: type[BaseModel], effort: str,
                   source_key: str) -> tuple[BaseModel, dict]: ...


def resolve_api_key() -> str | None:
    return os.environ.get("SMARTFARM_ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or None


def anthropic_available() -> bool:
    try:
        import anthropic  # noqa: F401
        return True
    except ImportError:
        return False


def select_mode(requested: LLMMode = "AUTO") -> Literal["CLAUDE", "MOCK"]:
    if requested == "MOCK":
        return "MOCK"
    ok = resolve_api_key() is not None and anthropic_available()
    if requested == "CLAUDE" and not ok:
        raise LLMFailure("CONFIG", "CLAUDE 모드를 요청했지만 키 또는 anthropic 패키지가 없다")
    return "CLAUDE" if ok else "MOCK"


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
