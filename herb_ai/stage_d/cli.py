"""D 단계(2차수~: 조합 최적화) 명령줄 도구. 저장소 루트에서 `python -m herb_ai.stage_d.cli <명령> --project <ID>`.

설계 docs/decisions/stage_d_design.md 12.6절, 연구원 안내 docs/stage_d_guide.md.
- 차수 k의 순서: `next-round`(NEXT_ROUND v(k) 검수지) → 검수 → `design`(DESIGN v(k+1) 검수지) → 검수(원장 예측 등록)
  → 작기마다 재배·측정·`lock-data` → 검수 → `analyze`(INTERPRETATION v(k) 검수지) → 검수 → 다음 `next-round`.
- 2차수 `next-round`에는 D 입력이 필요하다(`d-template`로 초안을 만들어 고친 뒤 `--file`로 넣는다).
- C 설계가 짝 배치(PAIRED_SCREEN)면 새 경로(PAIRED_COMBO, 차수 하나 = 작기 하나)다. 토의 회차는
  `d/round<k>/discussion/input.json`(notes·include_factors·fix_factors·add_interaction)을 쓰고 `next-round --revise`로
  다시 계산한다(회차 수 상한 없음). 트레이 배정은 검수지 edits.tray_assignment에 쓴다. 옛 경로는 --revise를 받지 않는다.
- 다음 행동(meta_option·meta_target·flag_acks)과 수정 항목(edits)은 명령 인자가 아니라 검수지 파일
  (`reviews/NEXT_ROUND_v<k>.json`)에 쓴다. `review-apply --kind NEXT_ROUND --version <k>`가 그것을 읽어 기록한다.
- 작기 단위 명령(export-config·import-measurements·lock-data)은 `--run n`으로 C·D 작기를 모두 찾는다.
  설정 파일은 내보내기만 한다(실제 장비는 작동시키지 않는다). 가상 재배는 `python -m virtual_farm.run --run n`이다.
- 검수 반영(review-apply)은 이상 사건 번호(작기 n은 n×100+i)와 잠금 버전으로 작기를 찾는다.
- 해석이 승인된 적이 있는 차수(또는 C)의 작기를 다시 잠그거나 측정 자료를 다시 넣으려면
  `lock-data`·`import-measurements`에 `--force-relock --reason <사유>`가 필요하다. 하류 승인은 STALE이 된다.
  다음 차수 작기를 시작했거나 D 종료 산출물이 있으면 다시 잠글 수 없다(복구 절차는 설계 결정이 필요하다).
- D 작기는 `export-config`(실제 재배 경로), 가상 시설 시작, `import-measurements` 가운데 처음 것이 작기 시작이다.
  그 뒤에는 그 차수의 NEXT_ROUND·DESIGN을 다시 만들거나 승인할 수 없다.
- `design`은 이미 승인된 DESIGN이 지금 NEXT_ROUND 승인과 맞으면 다시 만들지 않는다(다시 만들려면 `--redo`).
- `d-template`은 초안 파일이 이미 있으면 덮어쓰지 않는다(덮어쓰려면 `--overwrite`).
종료 코드: 0 정상, 1 거부·오류(한국어 사유를 표준 오류에 쓴다), 2 사용법 오류.
판정·수준·배치·정지 판단은 모두 Python이 하고, AI 출력은 초안이다. 계수·임계값·횟수는 모두 예시값이다.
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
from herb_ai.stage_d.pipeline import StageD

KINDS = ["REQUIREMENTS", "TARGET", "SCREENING", "EVIDENCE_TABLE", "DESIGN", "OPERATION_EVENT", "DATA_LOCK",
         "INTERPRETATION", "NEXT_ROUND"]
RUN_COMMANDS = ("export-config", "import-measurements", "lock-data")
LLM_COMMANDS = ("next-round", "analyze")           # 에이전트2(next-round)·에이전트3(analyze) 초안을 부르는 명령
COMMANDS = ("d-template", "next-round", "design", *RUN_COMMANDS, "analyze", "review-apply", "handoff", "stop-report",
            "ledger-verify", "status")
DRAFT_NAME = "d_input.draft.json"
NEXT_STEP = {        # NEXT_ROUND 승인 뒤 다음 명령(안내)
    "CONTINUE": "design(DESIGN 검수지)",
    "CONFIRM_ROUND": "design(확인 차수 DESIGN 검수지)",
    "FINALIZE": "handoff(E 단계 인계 파일)",
    "STOP": "stop-report(중단 보고)",
    "ADJUST_TARGET": "stop-report(목표 조정 권고 파일). 목적 양식 변경은 A 단계 절차다",
}


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="herb_ai.stage_d.cli", description="D 단계(2차수~: 조합 최적화) 명령")
    ap.add_argument("command", choices=COMMANDS)
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--mode", default="AUTO", choices=["AUTO", "MOCK", "CLAUDE"])
    ap.add_argument("--crop", help="작물 프로파일 ID(d-template에 필요)")
    ap.add_argument("--file", help="D 입력 JSON(2차수 next-round)")
    ap.add_argument("--run", type=int, help="작기 번호(C·D 작기 모두, export-config·import-measurements·lock-data)")
    ap.add_argument("--harvest", help="수확 CSV(import-measurements)")
    ap.add_argument("--gcms", help="GC-MS CSV(import-measurements)")
    ap.add_argument("--force-relock", action="store_true",
                    help="해석 승인 뒤 재잠금(lock-data)·측정 자료 재등록(import-measurements). 사유(--reason)가 "
                         "필요하고 하류 승인은 STALE이 된다")
    ap.add_argument("--reason", help="--force-relock의 사유")
    ap.add_argument("--revise", action="store_true",
                    help="새 경로 토의 회차(next-round): d/round<k>/discussion/input.json을 읽어 다시 계산한다")
    ap.add_argument("--redo", action="store_true", help="승인된 DESIGN을 다시 만든다(design). 승인이 무효가 된다")
    ap.add_argument("--overwrite", action="store_true", help="이미 있는 D 입력 초안을 덮어쓴다(d-template)")
    ap.add_argument("--kind", choices=KINDS, help="검수 종류(review-apply)")
    ap.add_argument("--version", type=int, help="검수지 버전(review-apply, reviews/<종류>_v<버전>.json)")
    return ap


def _template(pdir: Path, crop: str | None, overwrite: bool = False) -> int:
    """D 입력 양식(예시값)을 프로젝트 폴더의 초안으로 복사한다. 초안이 이미 있으면(연구원이 고쳤을 수 있다)
    overwrite가 아니면 덮어쓰지 않는다."""
    if not crop:
        print("--crop이 필요하다. 사용 가능: " + ", ".join(list_crop_profiles()), file=sys.stderr)
        return 2
    src = DATA_DIR / "templates" / f"stage_d.{crop}.json"
    if not src.exists():
        raise StageError(f"이 작물 프로파일의 D 입력 양식이 없다: {src.name}")
    pdir.mkdir(parents=True, exist_ok=True)
    dest = pdir / DRAFT_NAME
    if dest.exists() and not overwrite:
        raise StageError(f"D 입력 초안이 이미 있다: {dest}. 고친 내용을 지우지 않으려고 덮어쓰지 않는다"
                         "(예시값으로 다시 만들려면 --overwrite)")
    shutil.copyfile(src, dest)
    print(f"D 입력 초안(예시값): {dest}  (작기·차수 상한, 설정 간격, 부작용 규칙을 고친 뒤 next-round --file {dest})")
    return 0


def _run_command(st: StageD, a: argparse.Namespace) -> None:
    if not a.run:
        raise StageError("--run으로 작기 번호를 지정한다")
    scope = st.run_scope(a.run)                    # C 작기면 C 범위, D 작기면 D 범위(없으면 StageError)
    if a.command == "export-config":
        if a.force_relock or a.reason:
            raise StageError("--force-relock·--reason은 lock-data·import-measurements에만 쓴다")
        print(scope.export_config())
        return
    if a.force_relock:
        if not a.reason or not a.reason.strip():
            raise StageError("--force-relock에는 --reason(사유)이 필요하다")
        stale = st._relock_downstream(a.run)
        blocked = st._relock_blocked(a.run) if stale else None
        print("STALE이 될 하류 승인: " + (", ".join(stale) if stale else "없음")
              + (f" (복구 불가: {blocked})" if blocked else ""), file=sys.stderr)
    elif a.reason:
        raise StageError("--reason은 --force-relock과 함께 쓴다")
    if a.command == "import-measurements":
        if not a.harvest or not a.gcms:
            raise StageError("--harvest와 --gcms에 측정 자료를 지정한다")
        print(json.dumps(scope.import_measurements(a.harvest, a.gcms, force=a.force_relock, reason=a.reason),
                         ensure_ascii=False, indent=1, default=str))
    else:
        print(scope.lock_data(force=a.force_relock, reason=a.reason))


def _review(st: StageD, a: argparse.Namespace) -> None:
    if not a.kind:
        raise StageError("--kind로 검수 종류를 지정한다")
    if a.version is None:
        raise StageError("--version으로 검수지 버전을 지정한다(검수지 파일 이름 reviews/<종류>_v<버전>.json)")
    rec = st.apply_review(a.kind, a.version)
    print(rec.model_dump_json(indent=1))
    if a.kind == "NEXT_ROUND" and rec.decision != "REJECTED" and rec.meta_option:
        print(f"다음: {NEXT_STEP[rec.meta_option]}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    a = _parser().parse_args(argv)
    pdir = Path(a.projects_dir) / a.project
    try:
        if not pdir.is_dir():
            # D는 A·B·C를 거친 프로젝트에서만 쓴다. 없는 프로젝트에 빈 폴더를 만들지 않는다(StageA 생성자는 폴더를 만든다)
            raise StageError(f"프로젝트 폴더가 없다: {pdir}(D 단계는 C 단계를 마친 프로젝트에서 쓴다)")
        if a.revise and a.command != "next-round":
            raise StageError("--revise는 next-round에만 쓴다")
        if a.command == "d-template":
            return _template(pdir, a.crop, a.overwrite)
        client = make_client(a.mode) if a.command in LLM_COMMANDS else None
        st = StageD(pdir, Path(a.corpus_dir) / a.project, client)
        if client is not None:
            print(f"LLM 모드: {client.mode}")
        if a.command in RUN_COMMANDS:
            _run_command(st, a)
        elif a.command == "next-round":
            inp = json.loads(Path(a.file).read_text(encoding="utf-8")) if a.file else None
            print(st.next_round(inp, revise=a.revise))
        elif a.command == "design":
            print(st.propose_design(redo=a.redo))
        elif a.command == "analyze":
            print(st.analyze_round())
        elif a.command == "review-apply":
            _review(st, a)
        elif a.command == "handoff":
            print(st.handoff())
        elif a.command == "stop-report":
            print(st.stop_report())
        elif a.command == "ledger-verify":
            v = st.ledger_verify()
            print(json.dumps(v, ensure_ascii=False, indent=1, default=str))
            bad = sorted(d for d, g in v["designs"].items() if not g["ok"])
            if bad:
                print(f"주의: 원장 게이트를 채우지 않는 설계 {bad}(승인 전 설계는 아직 등록되지 않았다. 승인된 설계면 "
                      "작기 시작·분석이 막힌다)", file=sys.stderr)
            if not v["ok"]:
                print("중단: 원장 사슬 검증 실패(LEDGER_TAMPERED). 작기 시작·분석이 막힌다", file=sys.stderr)
                return 1
        elif a.command == "status":
            print(json.dumps(st.status(), ensure_ascii=False, indent=1, default=str))
    except (StageError, ValueError, OSError, ArithmeticError) as e:     # ArithmeticError: 아주 큰 수 등
        print(f"중단: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
