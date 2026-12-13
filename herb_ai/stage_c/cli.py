"""C 단계 명령줄 도구. 저장소 루트에서 `python -m herb_ai.stage_c.cli <명령> --project <ID>`.

작기 실행은 가상 재배 시설 명령 `python -m virtual_farm.run --project <ID> --run <K>`가 한다.
실제 재배를 했으면 `import-measurements --run <K> --harvest … --gcms …`로 수확·GC-MS CSV를 넣는다.
작기 단위 명령(export-config·import-measurements·lock-data)에는 `--run`이 필요하다.
검수 반영(review-apply)은 이상 사건 번호(작기 k는 k×100+n)와 잠금 버전으로 작기를 찾는다.
D 입력 이후 작기 명령은 python -m herb_ai.stage_d.cli로 한다. C 재잠금으로 무효가 된 분석·근거 표는
D 첫 작기 시작 전이고 종료 산출물이 없을 때만 다시 만들 수 있다.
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
RUN_COMMANDS = ("export-config", "import-measurements", "lock-data")
REBUILD_COMMANDS = ("propose", "analyze", "update-evidence")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="herb_ai.stage_c.cli")
    ap.add_argument("command", choices=["round1-template", "propose", *RUN_COMMANDS, "analyze", "update-evidence",
                                        "save-evidence-v2", "review-apply", "status"])
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--mode", default="AUTO", choices=["AUTO", "MOCK", "CLAUDE"])
    ap.add_argument("--crop")
    ap.add_argument("--file")
    ap.add_argument("--run", type=int, help="1차수 작기 번호(export-config·import-measurements·lock-data)")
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
        if a.command in REBUILD_COMMANDS and (pdir / "d" / "d_input.json").exists():
            from herb_ai.stage_d.pipeline import StageD
            # D의 상위 단계 보호 검사를 그대로 거친다. 유효한 산출물은 다시 만들지 않는다.
            st = StageD(pdir, Path(a.corpus_dir) / a.project, client)
            recover = {"analyze": ("INTERPRETATION", 1), "update-evidence": ("EVIDENCE_TABLE", 2)}
            if (a.command not in recover or st._later_activity(1) or st.approved(*recover[a.command])
                    or not st._ever_approved(*recover[a.command])):
                raise StageError("D 단계를 시작한 프로젝트다. D 첫 작기 및 종료 전에 무효가 된 C 분석·근거 표만 "
                                 "복구할 수 있다(D 명령은 python -m herb_ai.stage_d.cli)")
        if a.command in RUN_COMMANDS:
            if not a.run:
                raise StageError("--run으로 작기 번호를 지정한다")
            if (pdir / "d" / "d_input.json").exists():
                # D 단계를 시작한 프로젝트의 C 작기 재잠금·재등록은 D 재잠금 정책(force·사유·감사)을 거쳐야 한다
                raise StageError("D 단계를 시작한 프로젝트다. 작기 명령은 python -m herb_ai.stage_d.cli로 한다"
                                 "(재잠금 정책을 거친다)")
            scope = st.run_scope(a.run)
            if a.command == "export-config":
                print(scope.export_config())
            elif a.command == "import-measurements":
                if not a.harvest or not a.gcms:
                    raise StageError("--harvest와 --gcms에 측정 자료를 지정한다")
                print(scope.import_measurements(a.harvest, a.gcms))
            else:
                print(scope.lock_data())
        elif a.command == "propose":
            if not a.file:
                raise StageError("--file로 1차수 입력 파일을 지정한다")
            print(st.propose_round1(json.loads(Path(a.file).read_text(encoding="utf-8"))))
        elif a.command == "analyze":
            print(st.analyze_round1())
        elif a.command == "update-evidence":
            print(st.update_evidence())
        elif a.command == "save-evidence-v2":
            print(st.save_evidence_db_v2())
        elif a.command == "review-apply":
            if not a.kind:
                raise StageError("--kind로 검수 종류를 지정한다")
            print(st.apply_review(a.kind, a.version).model_dump_json(indent=1))
        elif a.command == "status":
            print(json.dumps(st.status(), ensure_ascii=False, indent=1))
    except (StageError, ValueError, OSError) as e:
        print(f"중단: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
