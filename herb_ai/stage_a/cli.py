"""A 단계 명령줄 도구. 저장소 루트에서 `python -m herb_ai.stage_a.cli <명령> --project <ID>`.

연구원 검수는 `projects/<ID>/reviews/<종류>_v<버전>.json`을 고친 뒤 `review-apply`로 기록한다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from herb_ai.domain.literature import Publication
from herb_ai.knowledge.catalogs import DATA_DIR, list_crop_profiles
from herb_ai.llm.client import select_mode
from herb_ai.stage_a.pipeline import StageA, StageError


def make_client(mode: str):
    m = select_mode(mode)
    if m == "CLAUDE":
        from herb_ai.llm.claude_client import ClaudeClient
        return ClaudeClient()
    from herb_ai.llm.mock_client import MockLLMClient
    return MockLLMClient()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="herb_ai.stage_a.cli")
    ap.add_argument("command", choices=[
        "form-template", "submit-form", "add-publication", "add-source", "chemotype", "search", "screen",
        "fetch-oa", "retractions", "extract", "review-apply", "save-evidence-db", "feasibility2",
        "purge-sources", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--mode", default="AUTO", choices=["AUTO", "MOCK", "CLAUDE"])
    ap.add_argument("--file")
    ap.add_argument("--crop", help="작물 프로파일 ID (form-template에 필요)")
    ap.add_argument("--role", choices=["CHEMOTYPE", "CANDIDATE"])
    ap.add_argument("--key")
    ap.add_argument("--pdf")
    ap.add_argument("--kind", choices=["REQUIREMENTS", "TARGET", "SCREENING", "EVIDENCE_TABLE"])
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("-n", type=int, default=25)
    a = ap.parse_args(argv)

    pdir = Path(a.projects_dir) / a.project
    if a.command == "form-template":
        if not a.crop:
            print("--crop이 필요하다. 사용 가능: " + ", ".join(list_crop_profiles()), file=sys.stderr)
            return 2
        src = DATA_DIR / "templates" / f"purpose_form.{a.crop}.json"
        pdir.mkdir(parents=True, exist_ok=True)
        dest = pdir / "purpose_form.draft.json"
        shutil.copyfile(src, dest)
        d = json.loads(dest.read_text(encoding="utf-8")); d["project_id"] = a.project
        dest.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"양식 초안: {dest}  (고친 뒤 submit-form --file {dest})")
        return 0

    client = make_client(a.mode) if a.command in ("chemotype", "screen", "extract") else None
    st = StageA(pdir, Path(a.corpus_dir) / a.project, client)
    try:
        if client is not None:
            print(f"LLM 모드: {client.mode}")
        if a.command == "submit-form":
            print(st.submit_form(json.loads(Path(a.file).read_text(encoding="utf-8"))))
        elif a.command == "add-publication":
            d = json.loads(Path(a.file).read_text(encoding="utf-8"))
            for p in (d if isinstance(d, list) else [d]):
                st.add_publication(Publication.model_validate(p), role=a.role)
            print("추가함")
        elif a.command == "add-source":
            st.add_source_pdf(a.key, Path(a.pdf)); print("원문 추가함(corpus, 커밋 안 함)")
        elif a.command == "chemotype":
            print(st.run_chemotype())
        elif a.command == "search":
            print(json.dumps(st.search(a.n), ensure_ascii=False, indent=1))
        elif a.command == "screen":
            print(st.screen())
        elif a.command == "fetch-oa":
            print(json.dumps(st.fetch_open_access(), ensure_ascii=False, indent=1))
        elif a.command == "retractions":
            print(json.dumps(st.check_retractions(), ensure_ascii=False, indent=1))
        elif a.command == "extract":
            print(st.extract())
        elif a.command == "review-apply":
            print(st.apply_review(a.kind, a.version).model_dump_json(indent=1))
        elif a.command == "save-evidence-db":
            print(st.save_evidence_db())
        elif a.command == "feasibility2":
            print(st.feasibility_stage2())
        elif a.command == "purge-sources":
            print(st.purge_sources())
        elif a.command == "status":
            print(json.dumps(st.status(), ensure_ascii=False, indent=1))
    except (StageError, ValueError) as e:
        print(f"중단: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
