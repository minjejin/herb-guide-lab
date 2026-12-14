"""E 단계(확인 재배, 합격 판정과 생장 가이드·보고서, 지식 DB) 명령줄 도구.
저장소 루트에서 `python -m herb_ai.stage_e.cli <명령> --project <ID>`. 연구원 안내 docs/stage_e_guide.md.

명령 순서: e-template → (e_input.draft.json을 고친다) → design --file <초안> → 검수(DESIGN v(K+1)) →
export-config --run n(실제 재배) 또는 가상 시설 → import-measurements --run n → lock-data --run n → 검수(DATA_LOCK) →
sensory-sheet → (관능평가) → import-sensory --file <CSV> → analyze → 검수(INTERPRETATION vK) → guide-build →
(초안이 없으면 doc-template --slot S14|S15 → doc-submit --slot … --file …) → 검수(GUIDE_RELEASE v1, meta_option
RELEASE / REPORT_ONLY) → knowledge-verify. status는 언제든 쓴다(E.next에 다음 명령).
- [결정 E1-b] E 판정이 보류(HELD)면 GUIDE_RELEASE vi에서 REGROW(사유 필수)도 고를 수 있다. 그 뒤 regrow-design →
  검수(DESIGN v(K+i+1)) → 다시 기를 작기의 export-config·import-measurements·lock-data(또는 가상 시설) → sensory-sheet →
  import-sensory → analyze(모든 E 작기를 합친 판정) → 검수(INTERPRETATION v(K+i)) → guide-build → 검수(GUIDE_RELEASE v(i+1)).
- 발행 선택(meta_option)과 확인(flag_acks)은 명령 인자가 아니라 검수지 파일(reviews/GUIDE_RELEASE_v1.json)에 쓴다.
- 연구원은 Python 판정을 낮추기만 할 수 있다. 가상 재배 시설 자료나 예시값이 있으면 생장 가이드는 TEST_ONLY다.
- 설정 파일은 내보내기만 한다(실제 장비는 작동시키지 않는다).
종료 코드: 0 정상, 1 거부·오류(한국어 사유를 표준 오류에 쓴다), 2 사용법 오류.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from herb_ai.knowledge.catalogs import list_crop_profiles
from herb_ai.stage_a.cli import make_client
from herb_ai.stage_a.pipeline import StageError
from herb_ai.stage_e.pipeline import StageE, load_template

KINDS = ["DESIGN", "OPERATION_EVENT", "DATA_LOCK", "INTERPRETATION", "GUIDE_RELEASE"]
RUN_COMMANDS = ("export-config", "import-measurements", "lock-data")
LLM_COMMANDS = ("analyze", "guide-build")          # 에이전트3 초안(S14·S15)을 부르는 명령
COMMANDS = ("e-template", "design", "regrow-design", *RUN_COMMANDS, "sensory-sheet", "import-sensory", "analyze", "guide-build",
            "doc-template", "doc-submit", "review-apply", "knowledge-verify", "status")
DRAFT_NAME = "e_input.draft.json"


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="herb_ai.stage_e.cli", description="E 단계(확인 재배와 마무리) 명령")
    ap.add_argument("command", choices=COMMANDS)
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--mode", default="AUTO", choices=["AUTO", "MOCK", "CLAUDE"])
    ap.add_argument("--crop", help="작물 프로파일 ID(e-template)")
    ap.add_argument("--file", help="E 입력 JSON(design), 관능 점수 CSV(import-sensory), 문서 JSON(doc-submit)")
    ap.add_argument("--run", type=int, help="작기 번호(export-config·import-measurements·lock-data)")
    ap.add_argument("--harvest", help="수확 CSV(import-measurements)")
    ap.add_argument("--gcms", help="GC-MS CSV(import-measurements)")
    ap.add_argument("--force", action="store_true",
                    help="해석 승인 뒤 재잠금·측정 자료 재등록·관능 자료 재등록. 사유(--reason)가 필요하고 하류 승인은 "
                         "STALE이 된다")
    ap.add_argument("--reason", help="--force의 사유")
    ap.add_argument("--redo", action="store_true",
                    help="E 설계를 다시 만든다(design·regrow-design, 작기 시작 전). 승인이 무효가 된다")
    ap.add_argument("--overwrite", action="store_true", help="이미 있는 E 입력 초안을 덮어쓴다(e-template)")
    ap.add_argument("--slot", choices=["S14", "S15"], help="문서 슬롯(doc-template·doc-submit)")
    ap.add_argument("--kind", choices=KINDS, help="검수 종류(review-apply)")
    ap.add_argument("--version", type=int, help="검수지 버전(review-apply, reviews/<종류>_v<버전>.json)")
    return ap


def _template(pdir: Path, crop: str | None, overwrite: bool) -> int:
    if not crop:
        print("--crop이 필요하다. 사용 가능: " + ", ".join(list_crop_profiles()), file=sys.stderr)
        return 2
    tpl = load_template(crop)
    form = json.loads((pdir / "purpose_form.json").read_text(encoding="utf-8"))
    tpl["project_id"] = form["project_id"]
    dest = pdir / DRAFT_NAME
    if dest.exists() and not overwrite:
        raise StageError(f"E 입력 초안이 이미 있다: {dest}. 고친 내용을 지우지 않으려고 덮어쓰지 않는다"
                         "(예시값으로 다시 만들려면 --overwrite)")
    dest.write_text(json.dumps(tpl, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"E 입력 초안(예시값): {dest}  (cultivation_method·패널원·운영 결정을 확인한 뒤 design --file {dest})")
    return 0


def _run_command(st: StageE, a: argparse.Namespace) -> None:
    if not a.run:
        raise StageError("--run으로 작기 번호를 지정한다")
    scope = st.run_scope(a.run)
    if a.command == "export-config":
        if a.force or a.reason:
            raise StageError("--force·--reason은 lock-data·import-measurements에만 쓴다")
        print(scope.export_config())
        return
    if a.force and not (a.reason or "").strip():
        raise StageError("--force에는 --reason(사유)이 필요하다")
    if a.reason and not a.force:
        raise StageError("--reason은 --force와 함께 쓴다")
    if a.command == "import-measurements":
        if not a.harvest or not a.gcms:
            raise StageError("--harvest와 --gcms에 측정 자료를 지정한다")
        print(json.dumps(scope.import_measurements(a.harvest, a.gcms, force=a.force, reason=a.reason),
                         ensure_ascii=False, indent=1, default=str))
    else:
        print(scope.lock_data(force=a.force, reason=a.reason))


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    pdir = Path(a.projects_dir) / a.project
    try:
        if not pdir.is_dir():
            raise StageError(f"프로젝트 폴더가 없다: {pdir}(E 단계는 D 단계를 마친 프로젝트에서 쓴다)")
        if a.command == "e-template":
            return _template(pdir, a.crop, a.overwrite)
        client = make_client(a.mode) if a.command in LLM_COMMANDS else None
        st = StageE(pdir, Path(a.corpus_dir) / a.project, client)
        if client is not None:
            print(f"LLM 모드: {client.mode}")
        if a.command in RUN_COMMANDS:
            _run_command(st, a)
        elif a.command == "design":
            inp = json.loads(Path(a.file).read_text(encoding="utf-8")) if a.file else None
            print(st.e_design(inp, redo=a.redo))
        elif a.command == "regrow-design":
            print(st.regrow_design(redo=a.redo))
        elif a.command == "sensory-sheet":
            print(st.sensory_sheet())
        elif a.command == "import-sensory":
            if not a.file:
                raise StageError("--file에 관능 점수 CSV를 지정한다")
            if a.force and not (a.reason or "").strip():
                raise StageError("--force에는 --reason(사유)이 필요하다")
            print(json.dumps(st.import_sensory(a.file, force=a.force, reason=a.reason), ensure_ascii=False, indent=1))
        elif a.command == "analyze":
            print(st.analyze())
        elif a.command == "guide-build":
            print(st.guide_build())
        elif a.command in ("doc-template", "doc-submit"):
            if not a.slot:
                raise StageError("--slot S14 또는 S15를 지정한다")
            if a.command == "doc-template":
                print(st.doc_template(a.slot))
            else:
                if not a.file:
                    raise StageError("--file에 문서 JSON을 지정한다")
                print(st.doc_submit(a.slot, a.file))
        elif a.command == "review-apply":
            if not a.kind or a.version is None:
                raise StageError("--kind와 --version으로 검수지(reviews/<종류>_v<버전>.json)를 지정한다")
            print(st.apply_review(a.kind, a.version).model_dump_json(indent=1))
        elif a.command == "knowledge-verify":
            v = st.knowledge_verify()
            print(json.dumps(v, ensure_ascii=False, indent=1))
            if not v["ok"]:
                print("중단: 지식 DB 사슬 검증 실패", file=sys.stderr)
                return 1
        elif a.command == "status":
            print(json.dumps(st.status(), ensure_ascii=False, indent=1, default=str))
    except (StageError, ValueError, OSError, ArithmeticError) as e:
        print(f"중단: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
