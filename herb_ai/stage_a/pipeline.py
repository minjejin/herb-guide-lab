"""A 단계(준비) 흐름. 단계안(docs/decisions/lab_workflow_stages.md) 3장 A 1~4번.

1. 연구원 목적 입력 → [REQUIREMENTS]
2. 에이전트1 화학형 문헌 답(V1·V2·V2N) → Python 1차 판정(R-F1) → [TARGET v1]
3. 검색 → 에이전트1 선별 답(S1~S9) → Python 규칙표 포함·제외 → [SCREENING]
4. 에이전트1 원문 추출 → 인용 대조 → 실험·연구 그룹·묶음·확실성·근거 거리 → [EVIDENCE_TABLE] → 근거 DB
   → Python 2차 판정(R-F1~R-F3) → [TARGET v2]
앞 승인이 없으면 다음 단계를 돌리지 않는다. 산출물은 `projects/<id>/`, 원문은 `corpus/<id>/`(커밋 안 함).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from pydantic import BaseModel, ValidationError

from herb_ai.agents.agent1_research import extract_publication, screen_publication
from herb_ai.core.audit import AuditLog, utcnow
from herb_ai.core.hashing import content_hash
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.literature import (
    CriterionAnswer, ExperimentRecord, Publication, ScreeningDecision,
    ScreeningResult,
)
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.review import GUIDE_RELEASE_OPTIONS, META_OPTIONS, ReviewRecord
from herb_ai.feasibility.assess import assess_stage1, assess_stage2, build_cultivar_baseline
from herb_ai.knowledge.catalogs import DATA_DIR, load_catalog, load_crop_profile
from herb_ai.knowledge.corpus import Corpus
from herb_ai.knowledge.criteria import EvidenceTable, build_evidence_table, cell_gaps, screen_decision
from herb_ai.knowledge.groups import assign_groups
from herb_ai.llm.grounding import check_answer
from herb_ai.llm.schemas import AnswerOut, complete_draft


_PREVIOUS = {
    ("TARGET", 1): ("REQUIREMENTS", 1),
    ("SCREENING", 1): ("TARGET", 1),
    ("EVIDENCE_TABLE", 1): ("SCREENING", 1),
    ("TARGET", 2): ("EVIDENCE_TABLE", 1),
}
_EDIT_KEYS = {
    "SCREENING": {"decision_overrides"},
    "EVIDENCE_TABLE": {"answer_edits", "duplicates", "group_merges"},
}
# D 단계를 시작한 프로젝트 표시(D 입력 파일). 이 파일이 있으면 같은 검수지 재반영을 멱등으로 처리한다(apply_review)
_D_STARTED_MARK = "d/d_input.json"


class StageError(Exception):
    """앞 단계 승인이 없거나 검수지가 잘못되었을 때."""


def _dump(obj) -> object:
    if isinstance(obj, BaseModel):
        return obj.model_dump(mode="json")
    if isinstance(obj, list):
        return [_dump(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _dump(v) for k, v in obj.items()}
    return obj


def table_to_json(t: EvidenceTable) -> dict:
    return {"rule_version": t.rule_version, "catalog_version": t.catalog_version,
            "assessments": _dump(t.assessments), "cells": _dump(t.cells), "bundles": _dump(t.bundles),
            "excluded_experiments": t.excluded_experiments}


def table_from_json(d: dict) -> EvidenceTable:
    from herb_ai.domain.literature import EvidenceBundle, EvidenceCell, ExperimentAssessment
    return EvidenceTable(
        assessments={k: ExperimentAssessment.model_validate(v) for k, v in d["assessments"].items()},
        cells=[EvidenceCell.model_validate(c) for c in d["cells"]],
        bundles=[EvidenceBundle.model_validate(b) for b in d["bundles"]],
        excluded_experiments=d.get("excluded_experiments", {}), rule_version=d["rule_version"],
        catalog_version=d["catalog_version"])


class StageA:
    def __init__(self, project_dir: Path, corpus_dir: Path, client, *, actor: str = "HUMAN"):
        self.dir = Path(project_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "reviews").mkdir(exist_ok=True)
        self.corpus = Corpus(Path(corpus_dir))
        self.client = client
        self.audit = AuditLog(self.dir / "audit.jsonl")
        self.actor = actor

    # ------------------------------------------------------------ 저장
    def _p(self, name: str) -> Path:
        return self.dir / name

    def _read(self, name: str, default=None):
        p = self._p(name)
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default

    def _write(self, name: str, data) -> None:
        self._p(name).write_text(json.dumps(_dump(data), ensure_ascii=False, indent=1), encoding="utf-8")

    def _log_prov(self, provs) -> None:
        with self._p("provenance.jsonl").open("a", encoding="utf-8") as f:
            for p in provs:
                f.write(p.model_dump_json() + "\n")

    @property
    def form(self) -> PurposeForm:
        d = self._read("purpose_form.json")
        if d is None:
            raise StageError("purpose_form.json이 없다. 1번 목적 입력부터 한다")
        return PurposeForm.model_validate(d)

    @property
    def catalog(self):
        return load_catalog(load_crop_profile(self.form.crop_profile_id).criteria_catalog_id)

    @property
    def crop(self):
        return load_crop_profile(self.form.crop_profile_id)

    def publications(self) -> dict[str, Publication]:
        return {k: Publication.model_validate(v) for k, v in self._read("publications.json", {}).items()}

    def _save_pubs(self, pubs: dict[str, Publication]) -> None:
        self._write("publications.json", {k: pubs[k] for k in sorted(pubs)})

    def reviews(self) -> list[ReviewRecord]:
        return [ReviewRecord.model_validate(r) for r in self._read("reviews.json", [])]

    def approved(self, kind: str, version: int | None = None) -> ReviewRecord | None:
        for r in reversed(self.reviews()):
            if r.kind == kind and (version is None or r.version == version):
                if r.decision not in ("APPROVED", "APPROVED_WITH_EDITS"):
                    return None
                if kind == "REQUIREMENTS" or (kind, r.version) in _PREVIOUS:
                    try:
                        if r.artifact_hash != self._current_artifact_hash(kind, r.version):
                            return None
                    except (StageError, ValidationError):
                        return None
                return r
        return None

    def _require(self, kind: str, version: int | None = None) -> ReviewRecord:
        rec = self.approved(kind, version)
        if rec is None:
            v = f" v{version}" if version else ""
            raise StageError(f"{kind}{v} 승인이 없거나 검수 뒤 내용이 바뀌었다. 앞 단계 검수를 먼저 마친다")
        return rec

    # ------------------------------------------------------------ 1. 목적 입력
    def submit_form(self, form: PurposeForm | dict) -> Path:
        form = PurposeForm.model_validate(_dump(form))
        cat = load_catalog(load_crop_profile(form.crop_profile_id).criteria_catalog_id)
        unknown = [c.compound_id for c in form.target_aroma.compounds
                   if c.compound_id not in {x.id for x in cat.compounds}]
        if unknown:
            raise StageError(f"성분 사전에 없는 목표 성분: {unknown}")
        self._write("purpose_form.json", form)
        self.audit.append("PURPOSE_FORM_SUBMITTED", self.actor, hash=content_hash(form))
        return self._sheet("REQUIREMENTS", 1, form, {"purpose_form": _dump(form)})

    # ------------------------------------------------------------ 2. 화학형 → 1차 판정
    def add_publication(self, pub: Publication, *, role: str) -> None:
        if role not in ("CHEMOTYPE", "CANDIDATE"):
            raise StageError("문헌의 역할은 CHEMOTYPE 또는 CANDIDATE로 지정한다")
        pubs = self.publications()
        if pub.publication_key in pubs:
            pub = pubs[pub.publication_key].model_copy(update={"source_db": sorted(
                set(pubs[pub.publication_key].source_db) | set(pub.source_db))})
        pubs[pub.publication_key] = pub
        self._save_pubs(pubs)
        roles = self._read("roles.json", {})
        roles.setdefault(pub.publication_key, [])
        if role not in roles[pub.publication_key]:
            roles[pub.publication_key].append(role)
        self._write("roles.json", roles)

    def add_source_text(self, key: str, pages: list[str], origin: str) -> None:
        src = self.corpus.add_text(key, pages, origin)
        self._source_meta(key, src)
        self.audit.append("SOURCE_ADDED", self.actor, publication_key=key, origin=origin)

    def add_source_pdf(self, key: str, pdf: Path) -> None:
        st = self.corpus.add_pdf(key, pdf)
        self._source_meta(key, st)
        self.audit.append("SOURCE_ADDED", self.actor, publication_key=key, origin=st.origin,
                          source_hash=st.source_hash, pages=len(st.pages))

    def run_chemotype(self) -> Path:
        self._require("REQUIREMENTS")
        cat = self.catalog
        roles = self._read("roles.json", {})
        keys = sorted(k for k, r in roles.items() if "CHEMOTYPE" in r)
        if not keys:
            raise StageError("화학형 문헌이 없다(add-publication --role CHEMOTYPE)")
        records, answers, hashes = [], [], {}
        for k in keys:
            src = self.corpus.get(k)
            if src is None:
                raise StageError(f"{k}: 원문이 없다")
            recs, ans, provs = extract_publication(k, src.pages, cat, self.client, phase="CHEMOTYPE",
                                                   rule_version=cat.rules.rule_version)
            records += recs; answers += ans
            self._log_prov(provs)
            self._source_meta(k, src)
            hashes[k] = src.source_hash
        self._write("chemotype.json", {"records": records, "answers": answers, "source_hashes": hashes})
        self.audit.append("CHEMOTYPE_EXTRACTED", "AGENT1", n_answers=len(answers),
                          n_invalid=sum(not a.valid for a in answers))
        return self.feasibility_stage1()

    def search_chemotype(self, n: int = 10, dbs=("openalex", "europepmc", "pubmed")) -> dict:
        """화학형 논문 후보를 검색하고 Python 규칙으로 순위를 매긴다. 문헌은 등록하지 않는다(pick_chemotype이 한다)."""
        from herb_ai.knowledge import search as S
        self._require("REQUIREMENTS", 1)
        cat, cultivars = self.catalog, self.form.candidate_cultivars
        try:
            q = S.build_chemotype_query(cat, cultivars)
        except ValueError as e:
            raise StageError(str(e)) from None
        results, errors, counts = [], {}, {}
        for db, fn in (("openalex", S.search_openalex), ("europepmc", S.search_europepmc),
                       ("pubmed", S.search_pubmed)):
            if db not in dbs:
                continue
            try:
                found = fn(q, n)
                results.append(found)
                counts[db] = len(found)
            except S.SearchUnavailable as e:
                errors[db] = str(e)
        merged = S.merge_results(*results)
        ranked = S.rank_chemotype_candidates(merged, cultivars, cat.search_terms["chemotype"])
        self._write("chemotype_search.json", {
            "searched_at": utcnow(), "query": q, "cultivars": cultivars, "n_per_db": n, "counts": counts,
            "errors": errors, "rank_rule": "예시값: 품종명 +2, 화학형 검색어 +1(최대 2), 공개 PDF +1, 초록 없음 -1",
            "candidates": ranked})
        self._write_csv("reviews/CHEMOTYPE_candidates.csv", [
            {k: r[k] for k in ("rank", "score", "publication_key", "title", "year", "open_access_pdf", "link",
                               "reasons")} for r in ranked])
        self.audit.append("CHEMOTYPE_SEARCH", "DETERMINISTIC", query=q, n=len(ranked), errors=errors)
        return {"query": q, "n": len(ranked), "counts": counts, "errors": errors,
                "top": [{k: r[k] for k in ("rank", "score", "publication_key", "title", "year", "open_access_pdf")}
                        for r in ranked[:10]]}

    def pick_chemotype(self, top: int | None = 3, keys: list[str] | None = None) -> dict:
        """검색 결과에서 화학형 문헌을 등록한다.
        - keys: 지정한 문헌을 모두 등록하고 공개 PDF를 받아 본다(못 받으면 add-source 안내).
        - top: 순위대로 공개 PDF를 받아 본다. 받은 문헌만 등록하고 top편을 채우면 멈춘다."""
        self._require("REQUIREMENTS", 1)
        d = self._read("chemotype_search.json")
        if d is None:
            raise StageError("화학형 검색 결과가 없다(search-chemotype부터)")
        cands = {r["publication_key"]: r for r in d["candidates"]}
        out: dict[str, str] = {}
        if keys:
            unknown = [k for k in keys if k not in cands]
            if unknown:
                raise StageError(f"검색 결과에 없는 문헌 키: {unknown}")
            for k in keys:
                pub = Publication.model_validate(cands[k]["publication"])
                self.add_publication(pub, role="CHEMOTYPE")
                if self.corpus.get(k) is not None:
                    out[k] = "등록함(원문 이미 있음)"
                    continue
                r = self._fetch_oa_one(k, pub)
                out[k] = "등록함, 원문 받음" if r == "받음" else f"등록함, {r} → add-source --key {k} --pdf <파일>"
            mode = "KEYS"
        else:
            if not top or top < 1:
                raise StageError("--top은 1 이상이어야 한다")
            got = 0
            for r in d["candidates"]:
                if got >= top:
                    break
                k = r["publication_key"]
                pub = Publication.model_validate(r["publication"])
                res = "받음" if self.corpus.get(k) is not None else self._fetch_oa_one(k, pub)
                if res == "받음":
                    self.add_publication(pub, role="CHEMOTYPE")
                    out[k] = "등록함, 원문 받음"
                    got += 1
                else:
                    out[k] = f"건너뜀: {res}"
            mode = f"TOP{top}"
        picked = [k for k, v in out.items() if v.startswith("등록함")]
        self.audit.append("CHEMOTYPE_PICKED", self.actor, mode=mode, picked=picked, result=out)
        if not picked:
            out["안내"] = ("원문을 받은 화학형 문헌이 없다. 검색 결과 목록(reviews/CHEMOTYPE_candidates.csv)에서 골라 "
                         "pick-chemotype --keys로 등록하고 add-source로 PDF를 넣는다")
        return {"mode": mode, "picked": picked, "result": out}

    def _chemotype_data(self):
        d = self._read("chemotype.json", {"records": [], "answers": []})
        return ([ExperimentRecord.model_validate(r) for r in d["records"]],
                [CriterionAnswer.model_validate(a) for a in d["answers"]])

    def feasibility_stage1(self) -> Path:
        self._require("REQUIREMENTS", 1)
        self._check_sources(self._read("chemotype.json", {}), "CHEMOTYPE")
        form, cat = self.form, self.catalog
        recs, ans = self._chemotype_data()
        results = []
        for i, cv in enumerate(form.candidate_cultivars):
            base = build_cultivar_baseline(cv, recs, ans, cat, self.crop)
            results.append(assess_stage1(f"FEA1-{i + 1:03d}", form, base, cat))
        self._write("feasibility_1.json", results)
        self.audit.append("FEASIBILITY_1", "DETERMINISTIC", verdicts={r.cultivar: r.verdict for r in results})
        return self._sheet("TARGET", 1, None, {
            "purpose_form": _dump(form), "feasibility_1": _dump(results),
            "chemotype_answers": self._answer_view(ans, self.publications())})

    # ------------------------------------------------------------ 3. 검색 → 선별
    def search(self, n: int = 25, dbs=("openalex", "europepmc", "pubmed")) -> dict:
        from herb_ai.knowledge import search as S
        self._require("TARGET", 1)
        q = S.build_query(self.catalog)
        results, errors = [], {}
        for db, fn in (("openalex", S.search_openalex), ("europepmc", S.search_europepmc),
                       ("pubmed", S.search_pubmed)):
            if db not in dbs:
                continue
            try:
                results.append(fn(q, n))
            except S.SearchUnavailable as e:
                errors[db] = str(e)
        merged = S.merge_results(*results)
        for p in merged:
            self.add_publication(p, role="CANDIDATE")
        self.audit.append("SEARCH", "DETERMINISTIC", query=q, n=len(merged), errors=errors)
        return {"query": q, "n": len(merged), "errors": errors}

    def screen(self) -> Path:
        self._require("TARGET", 1)
        cat = self.catalog
        roles = self._read("roles.json", {})
        pubs = self.publications()
        keys = sorted(k for k, r in roles.items() if "CANDIDATE" in r)
        if not keys:
            raise StageError("선별할 후보 논문이 없다")
        answers, results = [], {}
        for k in keys:
            ans, prov = screen_publication(pubs[k], cat, self.client)
            self._log_prov([prov])
            answers += ans
            results[k] = screen_decision(k, ans, cat)
        self._write("screening.json", {"answers": answers, "results": results})
        self.audit.append("SCREENED", "AGENT1+RULES", counts=_count(results))
        return self._screening_sheet()

    def _screening(self):
        d = self._read("screening.json")
        if d is None:
            raise StageError("선별 결과가 없다")
        return ([CriterionAnswer.model_validate(a) for a in d["answers"]],
                {k: ScreeningResult.model_validate(v) for k, v in d["results"].items()})

    def _screening_sheet(self) -> Path:
        ans, results = self._screening()
        pubs = self.publications()
        rows = []
        for k, r in sorted(results.items()):
            p = pubs[k]
            rows.append({"publication_key": k, "title": p.title, "link": p.url, "year": p.year,
                         "decision": r.decision.value, "reasons": r.reasons, "tags": r.tags})
        self._write_csv("reviews/SCREENING_list.csv", rows)
        return self._sheet("SCREENING", 1, None, {
            "counts": _count(results), "publications": rows,
            "answers": self._answer_view(ans, pubs)},
            edits_template={"decision_overrides": [
                {"publication_key": "", "decision": "INCLUDE|TAG_REFERENCE|TAG_CITATION_TRACE|EXCLUDE",
                 "reason": ""}]})

    # ------------------------------------------------------------ 4. 추출 → 근거 표
    def included(self) -> list[str]:
        _, results = self._screening()
        return sorted(k for k, r in results.items() if r.decision == ScreeningDecision.INCLUDE)

    def missing_sources(self) -> list[str]:
        return [k for k in self.included() if self.corpus.get(k) is None]

    def fetch_open_access(self) -> dict:
        from herb_ai.knowledge import search as S
        self._require("SCREENING")
        pubs, out = self.publications(), {}
        for k in self.missing_sources():
            out[k] = self._fetch_oa_one(k, pubs[k])
        return out

    def _fetch_oa_one(self, key: str, pub: Publication) -> str:
        """공개 원문 PDF 한 편을 받아 원문으로 등록한다. 결과 문구를 돌려준다("받음"이면 성공)."""
        from herb_ai.knowledge import search as S
        if not pub.oa_pdf_url:
            return "오픈 액세스 PDF 링크 없음 → 연구원이 add-source로 넣는다"
        d = self.corpus.dir_for(key); d.mkdir(parents=True, exist_ok=True)
        try:
            S.download(pub.oa_pdf_url, d / "download.pdf")
            self.add_source_pdf(key, d / "download.pdf")
            return "받음"
        except S.SearchUnavailable as e:
            return f"받지 못함: {e}"
        except Exception as e:   # 깨진 PDF 등: 원문 등록만 실패로 남기고 흐름은 계속
            return f"받지 못함: PDF를 읽지 못함({type(e).__name__})"
        finally:
            (d / "download.pdf").unlink(missing_ok=True)

    def check_retractions(self) -> dict:
        from herb_ai.knowledge import search as S
        self._require("SCREENING", 1)
        pubs, out = self.publications(), {}
        for k in self.included():
            p = pubs[k]
            status = S.crossref_status(p.doi) if p.doi else "NOT_CHECKED"
            pubs[k] = p.model_copy(update={"retraction_status": status})
            out[k] = status
        self._save_pubs(pubs)
        self.audit.append("RETRACTION_CHECK", "DETERMINISTIC", result=out)
        return out

    def extract(self) -> Path:
        self._require("SCREENING")
        cat = self.catalog
        missing = self.missing_sources()
        if missing:
            raise StageError(f"원문이 없는 포함 논문: {missing}")
        records, answers, hashes = [], [], {}
        for k in self.included():
            src = self.corpus.get(k)
            recs, ans, provs = extract_publication(k, src.pages, cat, self.client, phase="EXTRACT",
                                                   rule_version=cat.rules.rule_version)
            records += recs; answers += ans
            self._log_prov(provs)
            self._source_meta(k, src)
            hashes[k] = src.source_hash
        self._write("extraction.json", {"records": records, "answers": answers, "group_merges": [],
                                        "duplicates": {}, "source_hashes": hashes})
        self.audit.append("EXTRACTED", "AGENT1", n_experiments=len(records), n_answers=len(answers),
                          n_invalid=sum(not a.valid for a in answers))
        return self.rebuild_evidence_table()

    def _extraction(self):
        d = self._read("extraction.json")
        if d is None:
            raise StageError("추출 결과가 없다")
        return d

    def rebuild_evidence_table(self) -> Path:
        self._require("SCREENING", 1)
        d = self._extraction()
        self._check_sources(d, "CANDIDATE")
        cat = self.catalog
        pubs = self.publications()
        recs = [ExperimentRecord.model_validate(r) for r in d["records"]]
        answers = [CriterionAnswer.model_validate(a) for a in d["answers"]]
        group_of, ambiguous = assign_groups([pubs[k] for k in sorted({r.publication_key for r in recs})],
                                            d.get("group_merges", []))
        dups = d.get("duplicates", {})
        recs = [r.model_copy(update={"group_id": group_of.get(r.publication_key), "duplicate_of": dups.get(
            r.experiment_id)}) for r in recs]
        _, screening = self._screening()
        for k, p in pubs.items():   # 철회 논문은 제외(E4)
            if k in screening and p.retraction_status == "RETRACTED":
                screening[k] = screening[k].model_copy(update={"decision": ScreeningDecision.EXCLUDE,
                                                               "reasons": ["E4: 철회"]})
        ref = self.form.target_aroma.target_chemotype
        table = build_evidence_table(recs, answers + self._screening()[0], screening, cat, self.crop, ref)
        d["records"] = recs
        self._write("extraction.json", d)
        self._write("evidence_table.json", table_to_json(table))
        e3 = sorted({a.experiment_id.split("#")[0] for a in answers if a.question_id == "E3" and a.answer == "YES"})
        summary = {
            "experiments": [{"experiment_id": r.experiment_id, "label": r.label, "group_id": r.group_id,
                             "duplicate_of": r.duplicate_of, "link": pubs[r.publication_key].url,
                             "assessment": _dump(table.assessments.get(r.experiment_id))} for r in recs],
            "excluded_experiments": table.excluded_experiments,
            "bundles": _dump(table.bundles), "cells": _dump(table.cells),
            "group_merge_candidates": ambiguous, "duplicate_suspects_E3": e3,
            # 포함 논문인데 근거 칸이 없는 곳(빠진 답 등). 있으면 answer_edits로 보완하거나 사유를 남기고 승인한다
            "cell_gaps": cell_gaps(recs, answers + self._screening()[0], table, self.included(), cat),
            "retraction_status": {k: pubs[k].retraction_status for k in self.included()},
            "answers": self._answer_view(answers, pubs)}
        return self._sheet("EVIDENCE_TABLE", 1, None, summary,
                           edits_template={
                               "answer_edits": [{"experiment_id": "", "question_id": "", "item": None,
                                                 "answer": None, "value": None, "unit": None, "quote": "",
                                                 "location": "", "unclear_kind": None, "reason": ""}],
                               "duplicates": [{"experiment_id": "", "duplicate_of": "", "reason": ""}],
                               "group_merges": [{"publications": ["", ""], "reason": ""}]})

    def save_evidence_db(self) -> Path:
        approval = self._require("EVIDENCE_TABLE", 1)
        d = self._extraction()
        table = self._read("evidence_table.json")
        pubs = self.publications()
        chemotype = self._read("chemotype.json")
        screening = self._read("screening.json")
        used = sorted(set(chemotype["source_hashes"]) | set(screening["results"]))
        sources = self._read("sources.json", {})
        db = {"saved_at": utcnow(), "catalog_version": table["catalog_version"],
              "rule_version": table["rule_version"],
              "approval": _dump(approval), "chemotype": chemotype, "screening": screening,
              "publications": {k: {"title": pubs[k].title, "link": pubs[k].url, "doi": pubs[k].doi,
                                   "year": pubs[k].year, "authors": pubs[k].authors,
                                   "retraction_status": pubs[k].retraction_status,
                                   "source_hash": sources.get(k, {}).get("source_hash"),
                                   "pages": sources.get(k, {}).get("pages")} for k in used},
              "records": d["records"], "answers": d["answers"], "evidence_table": table}
        old = self._read("evidence_db.json")
        saved = next((e for e in reversed(self.audit.read()) if e["event"] == "EVIDENCE_DB_SAVED"), None)
        if (self._p(_D_STARTED_MARK).exists() and old and saved and content_hash(old) == saved["hash"]
                and content_hash({k: v for k, v in old.items() if k != "saved_at"})
                == content_hash(_dump({k: v for k, v in db.items() if k != "saved_at"}))):
            # D 단계를 시작한 프로젝트에서는 내용이 같으면 다시 쓰지 않는다. 저장 시각만 바뀌어도 이 파일의 해시를 담은
            # 근거 DB v2와 그 아래 승인(C·D)이 무효가 되기 때문이다(D 검수 2026-12-12). D 전 A·B·C 동작은 그대로 둔다
            # (`_same_decision`과 같은 기준, 재확인 2026-12-12)
            return self._p("evidence_db.json")
        self._write("evidence_db.json", db)
        self.audit.append("EVIDENCE_DB_SAVED", "DETERMINISTIC", hash=content_hash(db))
        return self._p("evidence_db.json")

    def _approved_db(self) -> dict:
        approval = self._require("EVIDENCE_TABLE", 1)
        db = self._read("evidence_db.json")
        saved = next((e for e in reversed(self.audit.read()) if e["event"] == "EVIDENCE_DB_SAVED"), None)
        if not db or not saved or content_hash(db) != saved["hash"] or db["approval"] != _dump(approval):
            raise StageError("현재 승인에 맞는 근거 DB가 없다(save-evidence-db)")
        return db

    def feasibility_stage2(self) -> Path:
        db = self._approved_db()
        form, cat = self.form, self.catalog
        table = table_from_json(db["evidence_table"])
        recs, ans = self._chemotype_data()
        lab = self._lab_testable(table)
        results = []
        for i, cv in enumerate(form.candidate_cultivars):
            base = build_cultivar_baseline(cv, recs, ans, cat, self.crop)
            results.append(assess_stage2(f"FEA2-{i + 1:03d}", form, base, table, cat,
                                         lab_factors=set(lab["testable"]) if lab["checked"] else None))
        self._write("feasibility_2.json", results)
        self.audit.append("FEASIBILITY_2", "DETERMINISTIC", verdicts={r.cultivar: r.verdict for r in results},
                          lab_testable=lab["testable"])
        return self._sheet("TARGET", 2, None, {
            "purpose_form": _dump(form), "feasibility_1": self._read("feasibility_1.json"),
            "feasibility_2": _dump(results), "lab_testable_factors": lab})

    def _lab_testable(self, table: EvidenceTable, r0=None) -> dict:
        """1차수에 시험할 수 있는 요인 미리 보기(C 9번 필터). r0(0차수 입력)가 없으면 0차수·1차수 템플릿 기준."""
        from herb_ai.domain.round0 import Round0Input
        from herb_ai.stage_c.select import round1_template, testable_factors
        crop = self.form.crop_profile_id
        basis = "1차수 입력 템플릿"
        if r0 is None:
            tpl = DATA_DIR / "templates" / f"round0.{crop}.json"
            if not tpl.exists():
                return {"basis": "없음", "checked": False, "testable": [], "not_testable": [],
                        "note": "0차수 입력 템플릿이 없어 미리 보지 못했다"}
            r0 = Round0Input.model_validate(json.loads(tpl.read_text(encoding="utf-8")))
            basis += "·0차수 입력 템플릿"
        else:
            basis += "·제출한 0차수 입력"
        rooms = {s.shelf_id: s.room_id for s in r0.layout.shelves}
        return testable_factors(table, self.catalog, self.form, r0.setpoints, round1_template(crop), rooms, basis)

    def purge_sources(self) -> list[str]:
        """원문 삭제(사용자 결정). 근거 DB 저장 뒤에만 한다. 링크·해시·인용은 근거 DB에 남는다."""
        db = self._approved_db()
        # 모의 모드나 추출 실패로 답이 비었으면 승인 후에도 그 원문은 보존한다.
        def verified(answers):
            return {a["experiment_id"].rsplit("#", 1)[0] for a in answers
                    if a["valid"] and a["quote_status"] == "VERIFIED"}

        keep = set(db["chemotype"]["source_hashes"]) - verified(db["chemotype"]["answers"])
        included = set(self.included())
        keep.update(included - verified(db["answers"]))
        keep.update(set(db["screening"]["results"]) - included - verified(db["screening"]["answers"]))
        gone = [k for k, p in db["publications"].items()
                if k not in keep and p["source_hash"] and self.corpus.purge(k, p["source_hash"])]
        self.audit.append("SOURCES_PURGED", self.actor, publications=gone)
        return gone

    # ------------------------------------------------------------ 검수
    def _source_meta(self, key, src) -> None:
        s = self._read("sources.json", {})
        s[key] = {"source_hash": src.source_hash, "pages": len(src.pages), "origin": src.origin,
                  "kind": src.kind}
        self._write("sources.json", s)

    def _check_sources(self, data: dict, role: str) -> None:
        roles = self._read("roles.json", {})
        keys = self.included() if role == "CANDIDATE" else [k for k, r in roles.items() if role in r]
        meta = self._read("sources.json", {})
        if data.get("source_hashes") != {k: meta.get(k, {}).get("source_hash") for k in keys}:
            raise StageError("추출 대상이나 원문이 바뀌었다. 원문에서 다시 추출한다")

    def _answer_view(self, answers: list[CriterionAnswer], pubs) -> list[dict]:
        out = []
        for a in answers:
            pk = a.experiment_id.split("#")[0]
            from herb_ai.knowledge.citation import parse_page
            page = parse_page(a.location)
            out.append({"experiment_id": a.experiment_id, "question_id": a.question_id, "answer": a.answer,
                        "value": a.value, "unit": a.unit, "item": a.item.model_dump(exclude_none=True) if a.item else None,
                        "quote": a.quote, "location": a.location, "found_pages": a.found_pages,
                        "location_mismatch": bool(page and a.found_pages and page not in a.found_pages),
                        "quote_status": a.quote_status.value, "valid": a.valid,
                        "invalid_reason": a.invalid_reason, "link": pubs[pk].url if pk in pubs else None})
        return out

    def _write_csv(self, name: str, rows: list[dict]) -> None:
        if not rows:
            return
        with self._p(name).open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            for r in rows:
                w.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                            for k, v in r.items()})

    def sheet_path(self, kind: str, version: int) -> Path:
        return self._p(f"reviews/{kind}_v{version}.json")

    def _sheet(self, kind: str, version: int, artifact, summary: dict, edits_template: dict | None = None,
               extra_fields: dict | None = None) -> Path:
        """검수지를 만든다. `extra_fields`는 연구원이 채우는 별도 필드(예: D 단계 NEXT_ROUND의 `meta_option`)를
        edits·summary 앞에 더한다. 없으면 검수지 모양은 그대로다."""
        digest = self._current_artifact_hash(kind, version) if artifact is None else content_hash(_dump(artifact))
        base = {"kind": kind, "version": version, "artifact_hash": digest,
                "created_at": utcnow(),
                "how_to": "decision에 APPROVED / APPROVED_WITH_EDITS / REJECTED, reviewer에 이름, "
                          "reason에 사유(거부·수정·판정 강행 때 필수)를 쓰고 `review-apply`를 실행한다",
                "decision": None, "reviewer": None, "reason": None, "override_feasibility": False}
        extra = _dump(extra_fields or {})
        clash = set(extra) & (set(base) | {"edits", "edits_example", "summary"})
        if clash:
            raise StageError(f"검수지 기본 필드와 겹치는 별도 필드: {sorted(clash)}")
        sheet = {**base, **extra,
                 "edits": {k: [] for k in (edits_template or {})}, "edits_example": edits_template or {},
                 "summary": summary}
        p = self.sheet_path(kind, version)
        p.write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding="utf-8")
        self.audit.append("REVIEW_REQUESTED", "DETERMINISTIC", kind=kind, version=version,
                          artifact_hash=sheet["artifact_hash"])
        return p

    def _artifact(self, kind: str, version: int):
        """B 단계가 덮어써 자기 승인 종류의 산출물을 돌려준다. 없으면 None."""
        return None

    def _current_artifact_hash(self, kind: str, version: int) -> str:
        extra = self._artifact(kind, version)
        if extra is not None:
            return content_hash(_dump(extra))
        if (kind, version) == ("REQUIREMENTS", 1):
            return content_hash(_dump(self.form))
        previous = _PREVIOUS.get((kind, version))
        if not previous:
            raise StageError(f"지원하지 않는 검수 종류·버전: {kind} v{version}")
        if (kind, version) == ("TARGET", 2):
            db = self._approved_db()
            return content_hash([db["approval"]["review_id"], db["evidence_table"], self._read("feasibility_2.json")])
        parent = self._require(*previous)
        # 같은 판정이라도 검수한 답·서지·앞 승인 중 하나가 바뀌면 다시 검수한다.
        roles = self._read("roles.json", {})
        pubs = self._read("publications.json", {})
        if kind == "EVIDENCE_TABLE":
            d = self._extraction()
            self._check_sources(d, "CANDIDATE")
            statuses = {k: pubs.get(k, {}).get("retraction_status") for k in d["source_hashes"]}
            return content_hash([parent.review_id, d, self._read("evidence_table.json"), statuses])
        if kind == "SCREENING":
            candidates = {k: pubs.get(k, {}) for k, r in roles.items() if "CANDIDATE" in r}
            for p in candidates.values():
                p.pop("retraction_status", None)  # 철회 조회는 선별 승인 다음에 한다.
            return content_hash([parent.review_id, candidates, self._read("screening.json")])
        chem = self._read("chemotype.json", {})
        self._check_sources(chem, "CHEMOTYPE")
        return content_hash([parent.review_id, self.catalog.rules.rule_version, chem, self._read("feasibility_1.json"),
                             {k: pubs.get(k, {}).get("url") for k in chem["source_hashes"]}])

    def apply_review(self, kind: str, version: int) -> ReviewRecord:
        p = self.sheet_path(kind, version)
        if not p.exists():
            raise StageError(f"검수지가 없다: {p}")
        sheet = json.loads(p.read_text(encoding="utf-8"))
        decision, reviewer, reason = sheet.get("decision"), sheet.get("reviewer"), sheet.get("reason")
        if decision not in ("APPROVED", "APPROVED_WITH_EDITS", "REJECTED"):
            raise StageError("decision이 비었거나 잘못되었다")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise StageError("reviewer가 비었다")
        if reason is not None and (not isinstance(reason, str) or not reason.strip()):
            reason = None
            sheet["reason"] = None
        if (sheet.get("kind"), sheet.get("version")) != (kind, version):
            raise StageError("검수지의 종류와 버전이 맞지 않는다")
        if sheet.get("artifact_hash") != self._current_artifact_hash(kind, version):
            raise StageError("검수지를 만든 뒤 산출물이 바뀌었다. 검수지를 다시 만든다")
        edits = sheet.get("edits") or {}
        if not isinstance(edits, dict):
            raise StageError("edits 형식이 잘못되었다")
        if kind in _EDIT_KEYS:
            if set(edits) - _EDIT_KEYS[kind]:
                raise StageError("검수지에 허용되지 않은 수정 항목이 있다")
            for rows in edits.values():
                if not isinstance(rows, list):
                    raise StageError("수정 항목은 목록으로 쓴다")
                for row in rows:
                    why = row.get("reason") if isinstance(row, dict) else None
                    if not isinstance(why, str) or not why.strip():
                        raise StageError("수정 항목마다 사유가 필요하다")
        has_edits = any(edits.get(k) for k in edits)
        if decision == "REJECTED" and not reason:
            raise StageError("거부에는 사유가 필요하다")
        if has_edits and decision != "APPROVED_WITH_EDITS":
            raise StageError("수정 내용이 있으면 decision은 APPROVED_WITH_EDITS다")
        if decision == "APPROVED_WITH_EDITS" and not (has_edits and reason):
            raise StageError("APPROVED_WITH_EDITS에는 수정 내용과 사유가 필요하다")
        override = sheet.get("override_feasibility", False)
        if not isinstance(override, bool):
            raise StageError("override_feasibility는 true 또는 false로 쓴다")
        cultivar_decision = sheet.get("cultivar_decision")
        if cultivar_decision is not None and (kind, version) != ("TARGET", 3):
            raise StageError("품종 결정은 TARGET v3에서만 한다")
        meta_option, meta_target, flag_acks = _next_round_fields(kind, version, sheet)
        self._check_sheet(kind, version, sheet)
        if kind == "TARGET" and decision != "REJECTED" and cultivar_decision not in ("ADJUST_TARGET", "STOP"):
            res = [FeasibilityAssessment.model_validate(x) for x in self._read(f"feasibility_{version}.json")]
            blocked = [r.cultivar for r in res if r.verdict in ("DIFFICULT", "INSUFFICIENT_EVIDENCE")
                       and not r.provisional]
            if blocked and not (override and reason):
                raise StageError(f"판정이 어려움·근거 부족인 품종 {blocked}: 진행하려면 override_feasibility와 사유가 필요하다")
        extra = self._review_extra(kind, version, sheet)
        same = self._same_decision(kind, version, decision, sheet["artifact_hash"], has_edits, override,
                                   cultivar_decision, meta_option, meta_target, flag_acks)
        if same is not None:
            # 같은 검수지를 다시 반영(review-apply 두 번 등)하면 새 기록을 만들지 않는다. 새 review_id가 생기면
            # 그 ID를 담은 하류 승인이 이유 없이 무효가 되기 때문이다(D 검수 2026-12-12)
            self.audit.append("REVIEW_DUPLICATE_IGNORED", reviewer, kind=kind, version=version, decision=decision,
                              review_id=same.review_id)
            return same
        artifact_hash = sheet["artifact_hash"]
        if decision == "APPROVED_WITH_EDITS":
            artifact_hash = self._apply_edits(kind, edits, reviewer)
        rec = ReviewRecord(review_id=f"APR-{len(self.reviews()) + 1:06d}", project_id=self.form.project_id,
                           kind=kind, version=version, decision=decision, reviewer=reviewer, reason=reason,
                           artifact_hash=artifact_hash, edits=[{k: v} for k, v in edits.items() if v],
                           override_feasibility=override, cultivar_decision=cultivar_decision,
                           decided_at=utcnow(), actor=self.actor, meta_option=meta_option,
                           meta_target=meta_target, flag_acks=flag_acks, **extra)
        self._write("reviews.json", self.reviews() + [rec])
        # D 단계 다음 행동 필드는 값이 있을 때만 감사에 남긴다(A·B·C 감사 형식은 그대로)
        meta = {k: v for k, v in (("meta_option", meta_option), ("meta_target", meta_target),
                                  ("flag_acks", flag_acks), *extra.items()) if v not in (None, [])}
        self.audit.append("REVIEW_DECIDED", reviewer, kind=kind, version=version, decision=decision,
                          artifact_hash=artifact_hash, review_id=rec.review_id, **meta)
        return rec

    def _review_extra(self, kind: str, version: int, sheet: dict) -> dict:
        """검수 훅이 계산해 승인 기록에 더하는 필드(D 단계 NEXT_ROUND의 override_of_recommendation). 기본은 없음."""
        return {}

    def _same_decision(self, kind, version, decision, artifact_hash, has_edits, override, cultivar_decision,
                       meta_option, meta_target, flag_acks) -> ReviewRecord | None:
        """그 (종류, 버전)의 마지막 기록이 같은 결정·같은 산출물 해시·같은 별도 필드이고 지금도 그 기록이 유효하면
        그 기록. 수정 항목이 있는 검수지(APPROVED_WITH_EDITS)는 해당하지 않는다(산출물이 바뀐다).
        D 단계를 시작한 프로젝트(d/d_input.json이 있다)에서만 쓴다. 그 전에는 A·B·C 검수 동작(재승인하면 새 기록,
        하류 검수지 무효)을 그대로 둔다. D가 시작된 뒤에는 새 기록 하나가 시작한 차수의 NEXT_ROUND까지 무효로 만들어
        되돌릴 수 없으므로, 어느 단계 명령줄로 반영하든 같은 검수지 재반영은 새 기록을 만들지 않는다."""
        if has_edits or decision == "APPROVED_WITH_EDITS" or not self._p(_D_STARTED_MARK).exists():
            return None
        last = next((r for r in reversed(self.reviews()) if r.kind == kind and r.version == version), None)
        if last is None or (last.decision, last.artifact_hash, last.override_feasibility, last.cultivar_decision,
                            last.meta_option, last.meta_target, last.flag_acks) != (
                decision, artifact_hash, override, cultivar_decision, meta_option, meta_target, flag_acks):
            return None
        if decision == "REJECTED":
            return last
        current = self.approved(kind, version)
        return last if current is not None and current.review_id == last.review_id else None

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        """B 단계가 덮어써 추가 검사를 한다."""

    def _apply_edits(self, kind: str, edits: dict, reviewer: str) -> str:
        if kind == "SCREENING":
            ans, results = self._screening()
            for o in edits.get("decision_overrides", []):
                k = o.get("publication_key")
                if k not in results or o.get("decision") not in {d.value for d in ScreeningDecision}:
                    raise StageError(f"선별 수정이 잘못되었다: {o}")
                results[k] = results[k].model_copy(update={
                    "decision": ScreeningDecision(o["decision"]),
                    "reasons": results[k].reasons + [f"연구원 수정({reviewer}): {o['reason']}"]})
            self._write("screening.json", {"answers": ans, "results": results})
            return self._current_artifact_hash("SCREENING", 1)
        if kind == "EVIDENCE_TABLE":
            d = self._extraction()
            answers = [CriterionAnswer.model_validate(a) for a in d["answers"]]
            cat = self.catalog
            experiments = {r["experiment_id"] for r in d["records"]}
            publications = {r["publication_key"] for r in d["records"]}
            valid_ids = experiments | {f"{k}#P" for k in d["source_hashes"]}
            for e in edits.get("answer_edits", []):
                eid = e.get("experiment_id")
                if eid not in valid_ids:
                    raise StageError(f"추출에 없는 실험: {eid}")
                key = eid.rsplit("#", 1)[0]
                src = self.corpus.get(key)
                if not src or src.source_hash != d["source_hashes"][key]:
                    raise StageError("답 수정을 검증할 원문이 없다")
                raw = {k: v for k, v in e.items() if k not in ("experiment_id", "reason")}
                try:
                    out = AnswerOut.model_validate(complete_draft({"answers": [raw]})["answers"][0])
                except ValidationError as exc:
                    raise StageError(f"수정 답의 형식이 잘못되었다: {exc}") from exc
                new = check_answer(out, experiment_id=eid, phase="EXTRACT", catalog=cat, pages=src.pages)
                if not new.valid:
                    raise StageError(f"수정 답·인용문 검증 실패: {new.question_id} {new.invalid_reason}")
                new.edited_by_researcher = True
                kk = (eid, new.question_id, new.item.key() if new.item else None)
                answers = [a for a in answers if (a.experiment_id, a.question_id,
                                                  a.item.key() if a.item else None) != kk] + [new]
            d["answers"] = answers
            for x in edits.get("duplicates", []):
                eid, original = x.get("experiment_id"), x.get("duplicate_of")
                if eid not in experiments or original not in experiments or eid == original:
                    raise StageError("중복 실험과 원 실험은 서로 다른 기존 실험이어야 한다")
                d["duplicates"][eid] = original
            if set(d["duplicates"]) & set(d["duplicates"].values()):
                raise StageError("중복으로 제외한 실험은 원 실험으로 지정할 수 없다")
            for m in edits.get("group_merges", []):
                keys = m.get("publications")
                if not isinstance(keys, list) or len(set(keys)) < 2 or not set(keys) <= publications:
                    raise StageError("병합할 문헌은 추출한 실험이 있는 서로 다른 두 편 이상이어야 한다")
                d["group_merges"].append(keys)
            self._write("extraction.json", d)
            self.rebuild_evidence_table()
            return self._current_artifact_hash("EVIDENCE_TABLE", 1)
        raise StageError(f"{kind}에는 수정 항목이 없다. 내용을 고치려면 양식을 다시 제출한다")

    def status(self) -> dict:
        def have(n): return self._p(n).exists()
        try:
            db_current = bool(self._approved_db())
        except StageError:
            db_current = False
        return {
            "1_purpose_form": have("purpose_form.json"),
            "REQUIREMENTS": bool(self.approved("REQUIREMENTS")) if have("reviews.json") else False,
            "2_feasibility_1": have("feasibility_1.json"),
            "TARGET_v1": bool(self.approved("TARGET", 1)) if have("reviews.json") else False,
            "3_screening": have("screening.json"),
            "SCREENING": bool(self.approved("SCREENING")) if have("reviews.json") else False,
            "4_evidence_table": have("evidence_table.json"),
            # C 단계가 EVIDENCE_TABLE v2를 승인해도 A 단계 상태는 v1을 본다(C 이식 2026-12-12)
            "EVIDENCE_TABLE": bool(self.approved("EVIDENCE_TABLE", 1)) if have("reviews.json") else False,
            "evidence_db": db_current,
            "feasibility_2": have("feasibility_2.json"),
            "TARGET_v2": bool(self.approved("TARGET", 2)) if have("reviews.json") else False,
        }


def _count(results: dict[str, ScreeningResult]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in results.values():
        out[r.decision.value] = out.get(r.decision.value, 0) + 1
    return out


def _next_round_fields(kind: str, version: int, sheet: dict) -> tuple[str | None, str | None, list[dict]]:
    """검수지의 D 단계 다음 행동 필드(`meta_option`·`meta_target`·`flag_acks`)를 읽는다.

    (NEXT_ROUND, v ≥ 2) 밖에서 값이 있으면 거부한다(TARGET v3의 `cultivar_decision`과 같은 방식).
    여기서는 형식만 본다. 허용 옵션·대상·확인 사유 같은 의미 검사는 D 단계 검수 훅(`_check_sheet`)이 한다."""
    meta_option = sheet.get("meta_option")
    meta_target = sheet.get("meta_target")
    flag_acks = sheet.get("flag_acks")
    present = meta_option is not None or meta_target is not None or flag_acks not in (None, [])
    if kind == "GUIDE_RELEASE":
        # E 단계 발행 선택(RELEASE / REPORT_ONLY / REGROW)과 플래그 확인. 대상 처리는 받지 않는다. 의미 검사(REGROW
        # 허용 조건 포함)는 E 검수 훅이 한다
        if meta_option is not None and meta_option not in GUIDE_RELEASE_OPTIONS:
            raise StageError(f"GUIDE_RELEASE의 meta_option은 {' / '.join(GUIDE_RELEASE_OPTIONS)} 가운데 하나다")
        if meta_target is not None:
            raise StageError("GUIDE_RELEASE에는 meta_target을 쓰지 않는다")
        if flag_acks is None:
            flag_acks = []
        if not isinstance(flag_acks, list) or not all(isinstance(a, dict) for a in flag_acks):
            raise StageError("flag_acks는 {flag, reason} 항목의 목록으로 쓴다")
        return meta_option, None, flag_acks
    if present and not (kind == "NEXT_ROUND" and isinstance(version, int) and version >= 2):
        raise StageError("다음 행동 필드(meta_option·meta_target·flag_acks)는 NEXT_ROUND v2 이상에서만 쓴다")
    if meta_option is not None and meta_option not in META_OPTIONS:
        raise StageError(f"meta_option은 {' / '.join(META_OPTIONS)} 가운데 하나다")
    if meta_target is not None and (not isinstance(meta_target, str) or not meta_target.strip()):
        raise StageError("meta_target은 처리 ID 문자열로 쓴다")
    if flag_acks is None:
        flag_acks = []
    if not isinstance(flag_acks, list) or not all(isinstance(a, dict) for a in flag_acks):
        raise StageError("flag_acks는 {flag, reason} 항목의 목록으로 쓴다")
    return meta_option, meta_target, flag_acks


def fill_sheet(path: Path, decision: str, reviewer: str, reason: str | None = None, *,
               edits: dict | None = None, override_feasibility: bool = False,
               cultivar_decision: str | None = None, meta_option: str | None = None,
               meta_target: str | None = None, flag_acks: list[dict] | None = None) -> None:
    """검수지 채우기(테스트·모의 연구원용). 실제 연구원은 JSON을 직접 고친다."""
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    s.update({"decision": decision, "reviewer": reviewer, "reason": reason,
              "override_feasibility": override_feasibility})
    if cultivar_decision is not None:
        s["cultivar_decision"] = cultivar_decision
    if meta_option is not None:
        s["meta_option"] = meta_option
    if meta_target is not None:
        s["meta_target"] = meta_target
    if flag_acks is not None:
        s["flag_acks"] = flag_acks
    if edits:
        s["edits"].update(edits)
    Path(path).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
