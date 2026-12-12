"""B 단계 명령줄 도구. 저장소 루트에서 `python -m herb_ai.stage_b.cli <명령> --project <ID>`.

재배 실행(6번)은 가상 재배 시설 명령 `python -m virtual_farm.run --project <ID>`가 한다.
실제 재배를 했으면 `import-measurements`로 수확·GC-MS CSV를 넣는다.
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
from herb_ai.stage_b.pipeline import StageB

KINDS = ["REQUIREMENTS", "TARGET", "SCREENING", "EVIDENCE_TABLE", "DESIGN", "OPERATION_EVENT", "DATA_LOCK"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="herb_ai.stage_b.cli")
    ap.add_argument("command", choices=["round0-template", "submit-round0", "export-config", "import-measurements",
                                        "lock-data", "analyze", "review-apply", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--mode", default="AUTO", choices=["AUTO", "MOCK", "CLAUDE"])
    ap.add_argument("--crop")
    ap.add_argument("--file")
    ap.add_argument("--harvest")
    ap.add_argument("--gcms")
    ap.add_argument("--kind", choices=KINDS)
    ap.add_argument("--version", type=int, default=1)
    a = ap.parse_args(argv)
    pdir = Path(a.projects_dir) / a.project
    if a.command == "round0-template":
        if not a.crop:
            print("--crop이 필요하다. 사용 가능: " + ", ".join(list_crop_profiles()), file=sys.stderr)
            return 2
        pdir.mkdir(parents=True, exist_ok=True)
        dest = pdir / "round0_input.draft.json"
        shutil.copyfile(DATA_DIR / "templates" / f"round0.{a.crop}.json", dest)
        print(f"0차수 입력 초안: {dest}  (고친 뒤 submit-round0 --file {dest})")
        return 0
    client = make_client(a.mode) if a.command == "analyze" else None
    st = StageB(pdir, Path(a.corpus_dir) / a.project, client)
    try:
        if client is not None:
            print(f"LLM 모드: {client.mode}")
        if a.command == "submit-round0":
            if not a.file:
                raise StageError("--file로 0차수 입력 파일을 지정한다")
            print(st.submit_round0(json.loads(Path(a.file).read_text(encoding="utf-8"))))
        elif a.command == "export-config":
            print(st.export_config())
        elif a.command == "import-measurements":
            if not a.harvest or not a.gcms:
                raise StageError("--harvest와 --gcms에 측정 자료를 지정한다")
            print(st.import_measurements(a.harvest, a.gcms))
        elif a.command == "lock-data":
            print(st.lock_data())
        elif a.command == "analyze":
            print(st.analyze())
        elif a.command == "review-apply":
            print(st.apply_review(a.kind, a.version).model_dump_json(indent=1))
        elif a.command == "status":
            print(json.dumps(st.status(), ensure_ascii=False, indent=1))
    except (StageError, ValueError, OSError) as e:
        print(f"중단: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
