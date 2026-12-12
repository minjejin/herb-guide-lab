"""실제 Claude API 클라이언트 (명세 7.4).

`client.beta.messages.parse` + Pydantic 구조화 출력 + 서버 측 대체 모델(기본 켬).
도구(tool)는 주지 않는다. thinking·temperature는 보내지 않는다.
"""
from __future__ import annotations

import time

from pydantic import BaseModel, ValidationError

from herb_ai.llm.client import MODEL_ID, LLMFailure, resolve_api_key


class ClaudeClient:
    mode = "CLAUDE"

    def __init__(self, server_fallback: bool = True, max_tokens: int = 32000):
        import anthropic

        key = resolve_api_key()
        if key is None:
            raise LLMFailure("CONFIG", "API 키 없음")
        self._client = anthropic.Anthropic(api_key=key, max_retries=2, timeout=600)
        self._anthropic = anthropic
        self.server_fallback = server_fallback
        self.max_tokens = max_tokens

    def __repr__(self) -> str:  # 키 마스킹
        return f"ClaudeClient(model={MODEL_ID}, key=***)"

    def _call(self, system: str, user: str, schema: type[BaseModel], effort: str):
        kwargs = dict(model=MODEL_ID, max_tokens=self.max_tokens, system=system,
                      messages=[{"role": "user", "content": user}], output_format=schema,
                      output_config={"effort": effort})
        if self.server_fallback:
            return self._client.beta.messages.parse(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        return self._client.beta.messages.parse(**kwargs)

    def structured(self, *, task: str, system: str, user: str, schema: type[BaseModel], effort: str,
                   source_key: str) -> tuple[BaseModel, dict]:
        t0 = time.monotonic()
        attempt_user = user
        last_err = ""
        for attempt in range(2):
            try:
                resp = self._call(system, attempt_user, schema, effort)
            except self._anthropic.APITimeoutError as e:
                raise LLMFailure("TIMEOUT", type(e).__name__) from None
            except self._anthropic.APIError as e:
                raise LLMFailure("API_ERROR", f"{type(e).__name__}: {getattr(e, 'status_code', '')}") from None
            stop = getattr(resp, "stop_reason", None)
            if stop == "refusal":
                raise LLMFailure("REFUSAL")
            if stop == "max_tokens":
                raise LLMFailure("TRUNCATED")
            parsed = getattr(resp, "parsed_output", None)
            if parsed is None:
                text = next((b.text for b in resp.content if getattr(b, "type", "") == "text"), "")
                try:
                    parsed = schema.model_validate_json(text)
                except ValidationError as e:
                    last_err = str(e)[:2000]
                    attempt_user = user + f"\n\n앞 응답이 스키마 검증에 실패했다. 오류 요약:\n{last_err}"
                    continue
            usage = getattr(resp, "usage", None)
            fallback_used = any(getattr(b, "type", "") == "fallback" for b in resp.content)
            meta = {"model": MODEL_ID, "served_model": getattr(resp, "model", None),
                    "fallback_used": fallback_used,
                    "input_tokens": getattr(usage, "input_tokens", None),
                    "output_tokens": getattr(usage, "output_tokens", None),
                    "latency_ms": int((time.monotonic() - t0) * 1000)}
            return parsed, meta
        raise LLMFailure("SCHEMA", last_err[:300])
