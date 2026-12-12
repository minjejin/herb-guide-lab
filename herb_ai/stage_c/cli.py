"""C 단계 명령줄 도구. 저장소 루트에서 `python -m herb_ai.stage_c.cli <명령> --project <ID>`.

작기 실행은 `python -m virtual_farm.run --project <ID> --run <K>`(가상 재배 시설) 또는 실제 재배 뒤
`import-measurements --run <K> --harvest … --gcms …`. 작기별 검수(OPERATION_EVENT·DATA_LOCK)는 `--run`을 붙인다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from herb_ai.knowledge.catalogs import DATA_DIR, list_crop_profiles
from herb_ai.stage_a.cli import make_client
from herb_ai.stage_a.pipeline import StageError
from herb_ai.stage_c.pipeline import StageC

KINDS = ["REQUIREMENTS", "TARGET", "SCREENING", "EVIDENCE_TABLE", "DESIGN", "OPERATION_EVENT", "DATA_LOCK",
         "INTERPRETATION"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="herb_ai.stage_c.cli")
    ap.add_argument("command", choices=["round1-template", "propose", "import-measurements", "lock-data",
                                        "analyze", "update-evidence", "save-evidence-v2", "review-apply", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--mode", default="AUTO", choices=["AUTO", "MOCK", "CLAUDE"])
    ap.add_argument("--crop")
    ap.add_argument("--file")
    ap.add_argument("--run", type=int)
    ap.add_argument("--harvest")
    ap.add_argument("--gcms")
    ap.add_argument("--kind", choices=KINDS)
    ap.add_argument("--version", type=int, default=1)
    a = ap.parse_args(argv)
    pdir = Path(a.projects_dir) / a.project
    if a.command == "round1-template":
        if not a.crop:
            print("--crop이 필요하다. 사용 가능: " + ", ".join(list_crop_profiles()), file=sys.stderr)
            return 2
        pdir.mkdir(parents=True, exist_ok=True)
        dest = pdir / "round1_input.draft.json"
        shutil.copyfile(DATA_DIR / "templates" / f"round1.{a.crop}.json", dest)
        print(f"1차수 입력 초안: {dest}  (고친 뒤 propose --file {dest})")
        return 0
    client = make_client(a.mode) if a.command in ("propose", "analyze") else None
    st = StageC(pdir, Path(a.corpus_dir) / a.project, client)
    try:
        if client is not None:
            print(f"LLM 모드: {client.mode}")
        if a.run:
            st.use_run(a.run)
        if a.command == "propose":
            print(st.propose_round1(json.loads(Path(a.file).read_text(encoding="utf-8"))))
        elif a.command == "import-measurements":
            print(st.import_measurements(a.harvest, a.gcms))
        elif a.command == "lock-data":
            print(st.lock_data())
        elif a.command == "analyze":
            st.run = ""
            print(st.analyze_round1())
        elif a.command == "update-evidence":
            print(st.update_evidence())
        elif a.command == "save-evidence-v2":
            print(st.save_evidence_db_v2())
        elif a.command == "review-apply":
            print(st.apply_review(a.kind, a.version).model_dump_json(indent=1))
        elif a.command == "status":
            st.run = ""
            print(json.dumps(st.status(), ensure_ascii=False, indent=1))
    except StageError as e:
        print(f"중단: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
