"""에이전트1: 질문표 답만 만든다 (명세 0.5 AG28, 슬롯 S01 `screen`·S02 `extract`).

화학형 문헌 정리(준비 2번)는 새 작업을 만들지 않고 `extract`를 CHEMOTYPE 질문(V1·V2·V2N 등)으로 부른다.
실험 ID와 출판물 키는 코드가 붙인다. 인용 대조에 걸린 답은 한 번 다시 추출한다(명세 7.6 3번).
"""
from __future__ import annotations

import math

from herb_ai.core.hashing import content_hash
from herb_ai.domain.catalog import CriteriaCatalog
from herb_ai.domain.literature import CriterionAnswer, ExperimentRecord, Publication
from herb_ai.knowledge.criteria import (
    CELL_COMPANIONS, CELL_QUESTIONS, missing_cell_answers, publication_experiment_id,
    treatment_or_unclear,
)
from herb_ai.llm.client import EFFORT_BY_TASK, Provenance, now
from herb_ai.llm.grounding import check_answer
from herb_ai.llm.prompts import (
    PROMPT_VERSION, SYSTEM_PROMPTS, catalog_payload, prompt_hash, render_input, render_pages,
)
from herb_ai.llm.schemas import ExtractionDraft, ScreeningDraft

RETRY_REASONS = {"QUOTE_NOT_FOUND", "NUMBER_NOT_IN_QUOTE", "NUMBER_NOT_NUMERIC", "ITEM_MISSING",
                 "FACTOR_OUT_OF_LIST", "CHOICE_OUT_OF_RANGE", "TERM_OUT_OF_LIST", "LEVEL_MISMATCH"}


def _retryable(reason: str | None) -> bool:
    return bool(reason) and (reason in RETRY_REASONS or reason.startswith("ITEM_KEY_MISSING"))


def _prov(client, task, slot, user, out, meta, effort) -> Provenance:
    return Provenance(llm_mode=client.mode, model=meta.get("model"), served_model=meta.get("served_model"),
                      fallback_used=bool(meta.get("fallback_used")), task=task, slot_id=slot,
                      prompt_version=PROMPT_VERSION, prompt_hash=prompt_hash(task), input_hash=content_hash(user),
                      output_hash=content_hash(out), schema_name=type(out).__name__, effort=effort,
                      input_tokens=meta.get("input_tokens"), output_tokens=meta.get("output_tokens"),
                      latency_ms=meta.get("latency_ms"), started_at=now())


def screen_publication(pub: Publication, catalog: CriteriaCatalog, client
                       ) -> tuple[list[CriterionAnswer], Provenance]:
    payload = catalog_payload(catalog, "SCREEN")
    # 선별 입력은 후보 논문 검색어(crop·factors·outcomes)만 준다. 화학형 검색어(chemotype)는 화학형 논문 검색 전용이다
    payload["search_terms"] = {k: v for k, v in catalog.search_terms.items() if k != "chemotype"}
    payload["source"] = {"title": pub.title, "abstract": pub.abstract or ""}
    user = render_input("screen", payload)
    effort = EFFORT_BY_TASK["screen"]
    draft, meta = client.structured(task="screen", system=SYSTEM_PROMPTS["screen"], user=user,
                                    schema=ScreeningDraft, effort=effort, source_key=pub.publication_key)
    pages = [f"{pub.title}\n{pub.abstract or ''}"]
    eid = publication_experiment_id(pub.publication_key)
    answers = [check_answer(a, experiment_id=eid, phase="SCREEN", catalog=catalog, pages=pages)
               for a in draft.answers]
    return answers, _prov(client, "screen", "S01", user, draft, meta, effort)


def extract_publication(pub_key: str, pages: list[str], catalog: CriteriaCatalog, client, *,
                        phase: str = "EXTRACT", rule_version: str = "",
                        ) -> tuple[list[ExperimentRecord], list[CriterionAnswer], list[Provenance]]:
    payload = catalog_payload(catalog, phase)
    payload["source"] = {"publication_key": pub_key, "text": render_pages(pages)}
    user = render_input("extract", payload)
    effort = EFFORT_BY_TASK["extract"]
    draft, meta = client.structured(task="extract", system=SYSTEM_PROMPTS["extract"], user=user,
                                    schema=ExtractionDraft, effort=effort, source_key=pub_key)
    provs = [_prov(client, "extract", "S02", user, draft, meta, effort)]
    records, answers = _check_draft(draft, pub_key, pages, catalog, phase, rule_version)

    failed = [a for a in answers if not a.valid and _retryable(a.invalid_reason)]
    # 빠진 답(2026-12-18 실제 운영 누락 사례): 처리 실험 논문인데 실험이 없거나, 실험에 근거 칸 질문(처리 수준, 결과)의
    # 유효한 답이 없으면 그 질문만 한 번 다시 묻는다. 무효 답으로 이미 다시 묻는 질문은 빼고 묻는다.
    check_cells = phase == "EXTRACT" and treatment_or_unclear(answers, pub_key)
    no_experiments = check_cells and not records
    failed_keys = {(a.experiment_id, a.question_id) for a in failed}
    missing = {}
    if check_cells:
        for eid, qids in missing_cell_answers(records, answers).items():
            with_companions = [x for q in qids for x in (q, *CELL_COMPANIONS.get(q, ()))]
            ask = [q for q in with_companions if (eid, q) not in failed_keys]
            if ask:
                missing[eid] = list(dict.fromkeys(ask))
    if failed or missing or no_experiments:
        listing = [{"experiment_id": a.experiment_id, "question_id": a.question_id,
                    "item": a.item.model_dump() if a.item else None, "reason": a.invalid_reason,
                    "previous_quote": a.quote} for a in failed]
        label = {r.experiment_id: r.label for r in records}
        payload2 = dict(payload)
        payload2["retry"] = {"note": "아래 답은 검증에서 무효가 되었다(reason 참고: 인용문 불일치, 값이 인용문에 없음, "
                                     "item 키 누락, 목록 밖 코드, 실험 단위 질문을 논문 단위로 답함 등). 이 답만 원문에서 "
                                     "다시 찾아 규칙대로 답한다. 실험 label은 앞과 같게 쓴다.",
                             "experiments": [{"label": r.label} for r in records], "failed": listing}
        if missing:
            payload2["retry"]["missing"] = {
                "note": "아래 실험은 처리 수준(V9)이나 결과(Y1 평균 또는 Y4 방향) 답이 없어 근거로 쓸 수 없다. 원문(표·본문)에서 "
                        "찾아 실험 답으로 낸다. 원문에 정말 없으면 내지 않는다(지어내지 않는다).",
                "experiments": [{"label": label[e], "question_ids": q} for e, q in missing.items()]}
        if no_experiments:
            payload2["retry"]["no_experiments"] = ("처리 실험 논문인데 experiments가 비었다. 독립 실험을 나누어 실험마다 "
                                                   "질문에 답한다.")
        user2 = render_input("extract", payload2)
        draft2, meta2 = client.structured(task="extract", system=SYSTEM_PROMPTS["extract"], user=user2,
                                          schema=ExtractionDraft, effort=effort, source_key=pub_key)
        provs.append(_prov(client, "extract", "S02", user2, draft2, meta2, effort))
        records2, retry_answers = _check_draft(draft2, pub_key, pages, catalog, phase, rule_version, records)
        if no_experiments:
            records, answers = records2, answers + [a for a in retry_answers
                                                    if a.experiment_id != publication_experiment_id(pub_key)]
        else:
            known = {r.experiment_id for r in records} | {publication_experiment_id(pub_key)}
            retry_answers = [a for a in retry_answers if a.experiment_id in known]   # 새 label의 답은 버린다
            answers = _merge_retry(answers, retry_answers)
            want = {(e, q) for e, qs in missing.items() for q in qs}
            answers += [a for a in retry_answers if a.valid and (a.experiment_id, a.question_id) in want]
    return records, answers, provs


def _check_draft(draft: ExtractionDraft, pub_key, pages, catalog, phase, rule_version,
                 known: list[ExperimentRecord] | None = None):
    records = list(known or [])
    by_label = {r.label: r for r in records}
    answers = []
    peid = publication_experiment_id(pub_key)
    deferred = []
    for a in draft.publication_answers:
        if a.question_id in CELL_QUESTIONS:    # 근거 칸 질문은 실험 단위다(논문 단위 답은 build_cells가 읽지 않는다)
            deferred.append(a)
            continue
        answers.append(check_answer(a, experiment_id=peid, phase=phase, catalog=catalog, pages=pages))
    for exp in draft.experiments:
        rec = by_label.get(exp.label)
        if rec is None:
            rec = ExperimentRecord(experiment_id=f"{pub_key}#E{len(records) + 1}", publication_key=pub_key,
                                   label=exp.label, catalog_version=catalog.version, rule_version=rule_version)
            records.append(rec)
            by_label[exp.label] = rec
        for a in exp.answers:
            answers.append(check_answer(a, experiment_id=rec.experiment_id, phase=phase, catalog=catalog,
                                        pages=pages))
    for a in deferred:
        if len(records) == 1:                  # 실험이 하나면 그 실험의 답으로 옮긴다
            answers.append(check_answer(a, experiment_id=records[0].experiment_id, phase=phase, catalog=catalog,
                                        pages=pages))
        else:                                  # 어느 실험인지 모르면 무효(다시 묻는다)
            got = check_answer(a, experiment_id=peid, phase=phase, catalog=catalog, pages=pages)
            answers.append(got.model_copy(update={"valid": False, "invalid_reason": "LEVEL_MISMATCH"}))
    return records, answers


def _key(a: CriterionAnswer):
    return (a.experiment_id, a.question_id, a.item.key() if a.item else None)


def _merge_retry(first: list[CriterionAnswer], retry: list[CriterionAnswer]) -> list[CriterionAnswer]:
    """같은 항목의 무효 답만 교체한다. 키를 고쳤다면 일대일로 대응될 때만 바꾼다."""
    out = list(first)
    valid_keys = {_key(a) for a in first if a.valid}
    good = {_key(a): a for a in retry if a.valid and _key(a) not in valid_keys}
    unmatched = {}
    for i, a in enumerate(first):
        if a.valid or not _retryable(a.invalid_reason):
            continue
        if _key(a) in good:
            out[i] = good.pop(_key(a))
        elif a.invalid_reason.startswith(("ITEM_", "FACTOR_OUT_OF_LIST")):
            unmatched.setdefault(_key(a)[:2], []).append(i)
    for q, indices in unmatched.items():
        candidates = [a for k, a in good.items() if k[:2] == q]
        if len(indices) == len(candidates) == 1:
            out[indices[0]] = candidates[0]
    return out


def propose_factor_candidates(table, feas, client):
    """C 단계 9번: 근거 표에서 요인 후보(수치 없음). 검증을 통과한 후보만 돌려준다."""
    from herb_ai.agents.common import call
    from herb_ai.domain.round1 import FactorCandidate
    from herb_ai.llm.grounding import check_factor_proposals
    bundles = [{"bundle_id": b.bundle_id, "factor": b.factor, "outcome": b.outcome, "chemotype": b.chemotype,
                "certainty": b.certainty.value, "direction": b.direction, "pooled_lnrr": b.pooled_lnrr,
                "group_ids": b.group_ids, "flags": b.flags} for b in table.bundles]
    # 목표 간극 방향: 성분별 ln(목표 % / 실측 %). 양수면 늘려야 한다(stage_c/select.py와 같은 정의)
    gaps = {c.compound_id: round(math.log(c.target.value / c.baseline.value), 4)
            for c in (feas.per_compound if feas else [])
            if c.baseline is not None and c.baseline.value > 0 and c.target.value > 0 and not c.below_lod_baseline}
    draft, prov, err = call(client, "propose_factors", "S03", {"bundles": bundles, "target_gaps": gaps},
                            "round1:factors")
    if draft is None:
        return [], {"error": err, "removed": []}, prov
    kept, removed = check_factor_proposals(draft, {b.factor for b in table.bundles},
                                           {b.bundle_id for b in table.bundles})
    cands = [FactorCandidate(candidate_id=f"FC-{i + 1:03d}", factor_code=p.factor_code, direction=p.direction,
                             bundle_ids=p.bundle_ids, rationale=p.rationale) for i, p in enumerate(kept)]
    return cands, {"error": None, "removed": removed}, prov
