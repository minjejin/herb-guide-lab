"""에이전트 공통: 슬롯 호출과 provenance. 호출 실패(H10)는 None으로 돌려 흐름이 "초안 없음"으로 계속되게 한다."""
from __future__ import annotations

from herb_ai.core.hashing import content_hash
from herb_ai.llm.client import LLMFailure, Provenance, now
from herb_ai.llm.prompts import PROMPT_VERSION, SYSTEM_PROMPTS, prompt_hash, render_input
from herb_ai.llm.schemas import SCHEMAS


def call(client, task: str, slot_id: str, payload: dict, source_key: str, effort: str = "medium"):
    user = render_input(task, payload)
    try:
        draft, meta = client.structured(task=task, system=SYSTEM_PROMPTS[task], user=user, schema=SCHEMAS[task],
                                        effort=effort, source_key=source_key)
    except LLMFailure as e:
        return None, None, f"H10:{e.kind}"
    prov = Provenance(llm_mode=client.mode, model=meta.get("model"), served_model=meta.get("served_model"),
                      fallback_used=bool(meta.get("fallback_used")), task=task, slot_id=slot_id,
                      prompt_version=PROMPT_VERSION, prompt_hash=prompt_hash(task), input_hash=content_hash(user),
                      output_hash=content_hash(draft), schema_name=SCHEMAS[task].__name__, effort=effort,
                      input_tokens=meta.get("input_tokens"), output_tokens=meta.get("output_tokens"),
                      latency_ms=meta.get("latency_ms"), started_at=now())
    return draft, prov, None
