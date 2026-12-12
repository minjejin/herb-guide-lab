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

from pydantic import BaseModel

from herb_ai.agents.agent1_research import extract_publication, screen_publication
from herb_ai.core.audit import AuditLog, utcnow
from herb_ai.core.hashing import content_hash
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.literature import (
    AnswerItem, CriterionAnswer, ExperimentRecord, Publication, QuoteStatus, ScreeningDecision,
    ScreeningResult,
)
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.review import ReviewRecord
from herb_ai.feasibility.assess import assess_stage1, assess_stage2, build_cultivar_baseline
from herb_ai.knowledge.catalogs import load_catalog, load_crop_profile
from herb_ai.knowledge.citation import verify_quote
from herb_ai.knowledge.corpus import Corpus
from herb_ai.knowledge.criteria import EvidenceTable, build_evidence_table, screen_decision
from herb_ai.knowledge.groups import assign_groups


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
                return r if r.decision in ("APPROVED", "APPROVED_WITH_EDITS") else None
        return None

    def _require(self, kind: str, version: int | None = None) -> None:
        if self.approved(kind, version) is None:
            v = f" v{version}" if version else ""
            raise StageError(f"{kind}{v} 승인이 없다. 앞 단계 검수를 먼저 마친다")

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
        self.corpus.add_text(key, pages, origin)
        self.audit.append("SOURCE_ADDED", self.actor, publication_key=key, origin=origin)

    def add_source_pdf(self, key: str, pdf: Path) -> None:
        st = self.corpus.add_pdf(key, pdf)
        self.audit.append("SOURCE_ADDED", self.actor, publication_key=key, origin=st.origin,
                          source_hash=st.source_hash, pages=len(st.pages))

    def run_chemotype(self) -> Path:
        self._require("REQUIREMENTS")
        cat = self.catalog
        roles = self._read("roles.json", {})
        keys = sorted(k for k, r in roles.items() if "CHEMOTYPE" in r)
        if not keys:
            raise StageError("화학형 문헌이 없다(add-publication --role CHEMOTYPE)")
        records, answers = [], []
        for k in keys:
            src = self.corpus.get(k)
            if src is None:
                raise StageError(f"{k}: 원문이 없다")
            recs, ans, provs = extract_publication(k, src.pages, cat, self.client, phase="CHEMOTYPE",
                                                   rule_version=cat.rules.rule_version)
            records += recs; answers += ans
            self._log_prov(provs)
            self._source_meta(k, src)
        self._write("chemotype.json", {"records": records, "answers": answers})
        self.audit.append("CHEMOTYPE_EXTRACTED", "AGENT1", n_answers=len(answers),
                          n_invalid=sum(not a.valid for a in answers))
        return self.feasibility_stage1()

    def _chemotype_data(self):
        d = self._read("chemotype.json", {"records": [], "answers": []})
        return ([ExperimentRecord.model_validate(r) for r in d["records"]],
                [CriterionAnswer.model_validate(a) for a in d["answers"]])

    def feasibility_stage1(self) -> Path:
        form, cat = self.form, self.catalog
        recs, ans = self._chemotype_data()
        results = []
        for i, cv in enumerate(form.candidate_cultivars):
            base = build_cultivar_baseline(cv, recs, ans, cat, self.crop)
            results.append(assess_stage1(f"FEA1-{i + 1:03d}", form, base, cat))
        self._write("feasibility_1.json", results)
        self.audit.append("FEASIBILITY_1", "DETERMINISTIC", verdicts={r.cultivar: r.verdict for r in results})
        artifact = {"purpose_form": form, "feasibility_1": results}
        return self._sheet("TARGET", 1, artifact, {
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
        return self._sheet("SCREENING", 1, results, {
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
            url = pubs[k].oa_pdf_url
            if not url:
                out[k] = "오픈 액세스 PDF 링크 없음 → 연구원이 add-source로 넣는다"
                continue
            d = self.corpus.dir_for(k); d.mkdir(parents=True, exist_ok=True)
            try:
                S.download(url, d / "download.pdf")
                self.add_source_pdf(k, d / "download.pdf")
                (d / "download.pdf").unlink(missing_ok=True)
                out[k] = "받음"
            except S.SearchUnavailable as e:
                out[k] = f"받지 못함: {e}"
        return out

    def check_retractions(self) -> dict:
        from herb_ai.knowledge import search as S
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
        records, answers = [], []
        for k in self.included():
            src = self.corpus.get(k)
            recs, ans, provs = extract_publication(k, src.pages, cat, self.client, phase="EXTRACT",
                                                   rule_version=cat.rules.rule_version)
            records += recs; answers += ans
            self._log_prov(provs)
            self._source_meta(k, src)
        self._write("extraction.json", {"records": records, "answers": answers, "group_merges": [],
                                        "duplicates": {}})
        self.audit.append("EXTRACTED", "AGENT1", n_experiments=len(records), n_answers=len(answers),
                          n_invalid=sum(not a.valid for a in answers))
        return self.rebuild_evidence_table()

    def _extraction(self):
        d = self._read("extraction.json")
        if d is None:
            raise StageError("추출 결과가 없다")
        return d

    def rebuild_evidence_table(self) -> Path:
        d = self._extraction()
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
            "retraction_status": {k: pubs[k].retraction_status for k in self.included()},
            "answers": self._answer_view(answers, pubs)}
        return self._sheet("EVIDENCE_TABLE", 1, {"table": table_to_json(table), "records": recs}, summary,
                           edits_template={
                               "answer_edits": [{"experiment_id": "", "question_id": "", "item": None,
                                                 "answer": None, "value": None, "unit": None, "quote": "",
                                                 "location": "", "reason": ""}],
                               "duplicates": [{"experiment_id": "", "duplicate_of": "", "reason": ""}],
                               "group_merges": [{"publications": ["", ""], "reason": ""}]})

    def save_evidence_db(self) -> Path:
        self._require("EVIDENCE_TABLE")
        d = self._extraction()
        table = self._read("evidence_table.json")
        pubs = self.publications()
        used = sorted({r["publication_key"] for r in d["records"]})
        sources = self._read("sources.json", {})
        db = {"saved_at": utcnow(), "catalog_version": table["catalog_version"],
              "rule_version": table["rule_version"],
              "approval": _dump(self.approved("EVIDENCE_TABLE")),
              "publications": {k: {"title": pubs[k].title, "link": pubs[k].url, "doi": pubs[k].doi,
                                   "year": pubs[k].year, "authors": pubs[k].authors,
                                   "retraction_status": pubs[k].retraction_status,
                                   "source_hash": sources.get(k, {}).get("source_hash"),
                                   "pages": sources.get(k, {}).get("pages")} for k in used},
              "records": d["records"], "answers": d["answers"], "evidence_table": table}
        self._write("evidence_db.json", db)
        self.audit.append("EVIDENCE_DB_SAVED", "DETERMINISTIC", hash=content_hash(db))
        return self._p("evidence_db.json")

    def feasibility_stage2(self) -> Path:
        self._require("EVIDENCE_TABLE")
        if not self._p("evidence_db.json").exists():
            raise StageError("근거 DB가 없다(save-evidence-db)")
        form, cat = self.form, self.catalog
        table = table_from_json(self._read("evidence_db.json")["evidence_table"])
        recs, ans = self._chemotype_data()
        results = []
        for i, cv in enumerate(form.candidate_cultivars):
            base = build_cultivar_baseline(cv, recs, ans, cat, self.crop)
            results.append(assess_stage2(f"FEA2-{i + 1:03d}", form, base, table, cat))
        self._write("feasibility_2.json", results)
        self.audit.append("FEASIBILITY_2", "DETERMINISTIC", verdicts={r.cultivar: r.verdict for r in results})
        return self._sheet("TARGET", 2, {"purpose_form": form, "feasibility_2": results}, {
            "purpose_form": _dump(form), "feasibility_1": self._read("feasibility_1.json"),
            "feasibility_2": _dump(results)})

    def purge_sources(self) -> list[str]:
        """원문 삭제(사용자 결정). 근거 DB 저장 뒤에만 한다. 링크·해시·인용은 근거 DB에 남는다."""
        if not self._p("evidence_db.json").exists():
            raise StageError("근거 DB 저장 전에는 원문을 지우지 않는다")
        roles = self._read("roles.json", {})
        gone = [k for k in sorted(roles) if self.corpus.purge(k)]
        self.audit.append("SOURCES_PURGED", self.actor, publications=gone)
        return gone

    # ------------------------------------------------------------ 검수
    def _source_meta(self, key, src) -> None:
        s = self._read("sources.json", {})
        s[key] = {"source_hash": src.source_hash, "pages": len(src.pages), "origin": src.origin,
                  "kind": src.kind}
        self._write("sources.json", s)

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

    def _sheet(self, kind: str, version: int, artifact, summary: dict, edits_template: dict | None = None) -> Path:
        sheet = {"kind": kind, "version": version, "artifact_hash": content_hash(_dump(artifact)),
                 "created_at": utcnow(),
                 "how_to": "decision에 APPROVED / APPROVED_WITH_EDITS / REJECTED, reviewer에 이름, "
                           "reason에 사유(거부·수정·판정 강행 때 필수)를 쓰고 `review-apply`를 실행한다",
                 "decision": None, "reviewer": None, "reason": None, "override_feasibility": False,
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
        if kind == "REQUIREMENTS":
            return content_hash(_dump(self.form))
        if kind == "TARGET":
            name = f"feasibility_{version}.json"
            key = f"feasibility_{version}"
            return content_hash(_dump({"purpose_form": self.form, key: self._read(name)}))
        if kind == "SCREENING":
            return content_hash(_dump(self._screening()[1]))
        if kind == "EVIDENCE_TABLE":
            d = self._extraction()
            return content_hash(_dump({"table": self._read("evidence_table.json"), "records": d["records"]}))
        raise StageError(kind)

    def apply_review(self, kind: str, version: int) -> ReviewRecord:
        p = self.sheet_path(kind, version)
        if not p.exists():
            raise StageError(f"검수지가 없다: {p}")
        sheet = json.loads(p.read_text(encoding="utf-8"))
        decision, reviewer, reason = sheet.get("decision"), sheet.get("reviewer"), sheet.get("reason")
        if decision not in ("APPROVED", "APPROVED_WITH_EDITS", "REJECTED"):
            raise StageError("decision이 비었거나 잘못되었다")
        if not reviewer:
            raise StageError("reviewer가 비었다")
        if sheet["artifact_hash"] != self._current_artifact_hash(kind, version):
            raise StageError("검수지를 만든 뒤 산출물이 바뀌었다. 검수지를 다시 만든다")
        edits = sheet.get("edits") or {}
        has_edits = any(edits.get(k) for k in edits)
        if decision == "REJECTED" and not reason:
            raise StageError("거부에는 사유가 필요하다")
        if has_edits and decision != "APPROVED_WITH_EDITS":
            raise StageError("수정 내용이 있으면 decision은 APPROVED_WITH_EDITS다")
        if decision == "APPROVED_WITH_EDITS" and not (has_edits and reason):
            raise StageError("APPROVED_WITH_EDITS에는 수정 내용과 사유가 필요하다")
        override = bool(sheet.get("override_feasibility"))
        cultivar_decision = sheet.get("cultivar_decision")
        self._check_sheet(kind, version, sheet)
        if kind == "TARGET" and decision != "REJECTED" and cultivar_decision not in ("ADJUST_TARGET", "STOP"):
            res = [FeasibilityAssessment.model_validate(x) for x in self._read(f"feasibility_{version}.json")]
            blocked = [r.cultivar for r in res if r.verdict in ("DIFFICULT", "INSUFFICIENT_EVIDENCE")
                       and not r.provisional]
            if blocked and not (override and reason):
                raise StageError(f"판정이 어려움·근거 부족인 품종 {blocked}: 진행하려면 override_feasibility와 사유가 필요하다")
        artifact_hash = sheet["artifact_hash"]
        if decision == "APPROVED_WITH_EDITS":
            artifact_hash = self._apply_edits(kind, edits, reviewer)
        rec = ReviewRecord(review_id=f"APR-{len(self.reviews()) + 1:06d}", project_id=self.form.project_id,
                           kind=kind, version=version, decision=decision, reviewer=reviewer, reason=reason,
                           artifact_hash=artifact_hash, edits=[{k: v} for k, v in edits.items() if v],
                           override_feasibility=override, cultivar_decision=cultivar_decision,
                           decided_at=utcnow(), actor=self.actor)
        self._write("reviews.json", self.reviews() + [rec])
        self.audit.append("REVIEW_DECIDED", reviewer, kind=kind, version=version, decision=decision,
                          artifact_hash=artifact_hash, review_id=rec.review_id)
        return rec

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        """B 단계가 덮어써 추가 검사를 한다."""

    def _apply_edits(self, kind: str, edits: dict, reviewer: str) -> str:
        if kind == "SCREENING":
            ans, results = self._screening()
            for o in edits.get("decision_overrides", []):
                k = o["publication_key"]
                if k not in results or not o.get("reason"):
                    raise StageError(f"선별 수정이 잘못되었다: {o}")
                results[k] = results[k].model_copy(update={
                    "decision": ScreeningDecision(o["decision"]),
                    "reasons": results[k].reasons + [f"연구원 수정({reviewer}): {o['reason']}"]})
            self._write("screening.json", {"answers": ans, "results": results})
            return content_hash(_dump(results))
        if kind == "EVIDENCE_TABLE":
            d = self._extraction()
            answers = [CriterionAnswer.model_validate(a) for a in d["answers"]]
            cat = self.catalog
            for e in edits.get("answer_edits", []):
                if not e.get("reason"):
                    raise StageError(f"답 수정에는 사유가 필요하다: {e}")
                item = AnswerItem(**e["item"]) if e.get("item") else None
                src = self.corpus.get(e["experiment_id"].split("#")[0])
                status, found = verify_quote(e.get("quote"), src.pages if src else None)
                if status == QuoteStatus.NOT_FOUND:
                    raise StageError(f"연구원 수정 답의 인용문이 원문에 없다: {e['question_id']}")
                new = CriterionAnswer(experiment_id=e["experiment_id"], question_id=e["question_id"],
                                      answer=e.get("answer"), value=e.get("value"), unit=e.get("unit"),
                                      quote=e.get("quote"), location=e.get("location"),
                                      catalog_version=cat.version, item=item, quote_status=status,
                                      found_pages=found, edited_by_researcher=True)
                kk = (new.experiment_id, new.question_id, item.key() if item else None)
                answers = [a for a in answers if (a.experiment_id, a.question_id,
                                                  a.item.key() if a.item else None) != kk] + [new]
            d["answers"] = answers
            for x in edits.get("duplicates", []):
                d.setdefault("duplicates", {})[x["experiment_id"]] = x["duplicate_of"]
            for m in edits.get("group_merges", []):
                d.setdefault("group_merges", []).append(m["publications"])
            self._write("extraction.json", d)
            self.rebuild_evidence_table()
            return self._current_artifact_hash("EVIDENCE_TABLE", 1)
        raise StageError(f"{kind}에는 수정 항목이 없다. 내용을 고치려면 양식을 다시 제출한다")

    def status(self) -> dict:
        def have(n): return self._p(n).exists()
        return {
            "1_purpose_form": have("purpose_form.json"),
            "REQUIREMENTS": bool(self.approved("REQUIREMENTS")) if have("reviews.json") else False,
            "2_feasibility_1": have("feasibility_1.json"),
            "TARGET_v1": bool(self.approved("TARGET", 1)) if have("reviews.json") else False,
            "3_screening": have("screening.json"),
            "SCREENING": bool(self.approved("SCREENING")) if have("reviews.json") else False,
            "4_evidence_table": have("evidence_table.json"),
            "EVIDENCE_TABLE": bool(self.approved("EVIDENCE_TABLE")) if have("reviews.json") else False,
            "evidence_db": have("evidence_db.json"),
            "feasibility_2": have("feasibility_2.json"),
            "TARGET_v2": bool(self.approved("TARGET", 2)) if have("reviews.json") else False,
        }


def _count(results: dict[str, ScreeningResult]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in results.values():
        out[r.decision.value] = out.get(r.decision.value, 0) + 1
    return out


def fill_sheet(path: Path, decision: str, reviewer: str, reason: str | None = None, *,
               edits: dict | None = None, override_feasibility: bool = False,
               cultivar_decision: str | None = None) -> None:
    """검수지 채우기(테스트·모의 연구원용). 실제 연구원은 JSON을 직접 고친다."""
    s = json.loads(Path(path).read_text(encoding="utf-8"))
    s.update({"decision": decision, "reviewer": reviewer, "reason": reason,
              "override_feasibility": override_feasibility})
    if cultivar_decision is not None:
        s["cultivar_decision"] = cultivar_decision
    if edits:
        s["edits"].update(edits)
    Path(path).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
