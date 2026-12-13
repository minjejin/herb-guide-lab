"""골든 장치 명령줄(간결화 계획 4.1).

    python -m tests.golden write (--update-expected | --out 폴더) [--all] [--scenario X] [--work 폴더] [--force]
    python -m tests.golden check [--all] [--scenario X] [--keep 폴더] [--expected 폴더]

- write: 시나리오를 돌려 기대 manifest를 쓴다. `tests/golden/expected`에 쓰려면 `--update-expected`를 명시하고, 다른
  폴더면 `--out`을 준다(둘 다 없으면 인자 오류). 기대값은 **SP-01 커밋 worktree에서만** 다시 만든다(계획 4.1 갱신 규칙).
  제품 코드(herb_ai, virtual_farm, tools)가 기준 커밋(58d9997, `baseline_product.json`)과 다르면 거부한다(종료 코드 4).
  `--update-expected`일 때 이미 있는 기대값의 환경(python·numpy·pydantic·pydantic_core 버전, OpenBLAS 실행 커널)이
  지금과 다르면 기준 환경이 조용히 바뀌지 않게 거부한다(종료 코드 4). 두 거부 모두 `--force`로 강행한다(제품 코드
  차이는 manifest의 `product_code.matches_baseline`이 false로 남고, 환경은 manifest의 `environment`에 남는다). 조각 작업
  중 산출물을 보려면 write가 아니라 `check --keep`을 쓴다(실제 manifest도 남는다). git 명령·subprocess는 부르지 않는다
  (E-23).
- check: 시나리오를 돌려 기대값과 비교한다. 종료 코드 0 같음, 1 다름·실행 실패, 3 환경 버전이나 OpenBLAS 실행 커널이
  기대값과 달라 건너뜀(조각 확인에서는 3도 실패로 본다), 2 인자 오류(`--keep` 폴더 안 시나리오 폴더가 비어 있지 않은
  것 포함).
- 기본은 시나리오 4개(b_only, c_only, d_finalize, d_stop_example), --all은 edits까지. --scenario는 여러 번 줄 수 있다.
- 작업 폴더는 저장소 밖 임시 폴더다. --keep을 주면 그 폴더에 시나리오 산출물(<시나리오>/)과 실제 manifest
  (<시나리오>.json)를 남긴다(`diff -r`로 본다). 시나리오 폴더는 비어 있거나 없어야 한다.
- check의 차이는 시나리오마다 앞 200줄만 보이고, 더 있으면 남은 줄 수를 적는다(전체는 --keep으로 본다).
- 인자 오류·거부·주의 문구는 표준 오류에, 시나리오별 결과는 표준 출력에 쓴다.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

from tests.golden.manifest import (
    EXPECTED_DIR, compare, dumps, env_mismatch, expected_path, load_expected, product_state, run_scenario,
)
from tests.golden.scenarios import DEFAULT_SCENARIOS, SCENARIOS

EXIT_OK, EXIT_DIFF, EXIT_USAGE, EXIT_ENV, EXIT_REFUSED = 0, 1, 2, 3, 4
SHOWN_DIFF_LINES = 200


def _err(message: str) -> None:
    print(message, file=sys.stderr)


def _names(args) -> list[str]:
    if args.scenario:
        return list(dict.fromkeys(args.scenario))
    return list(SCENARIOS) if args.all else list(DEFAULT_SCENARIOS)


def _summary(m: dict) -> str:
    return (f"파일 {len(m['files'])}개, 승인 기록 {len(m['approvals'])}건, 거부 {len(m['refusals'])}건, "
            f"계수기 {m['clock']['ticks_after_scenario']}(시각 호출 + LLM 호출)")


def cmd_write(args) -> int:
    if bool(args.out) == bool(args.update_expected) or (
            args.out and Path(args.out).resolve() == EXPECTED_DIR.resolve()):
        _err("write: 기대값 폴더에 쓰려면 --update-expected를, 다른 폴더에 쓰려면 --out을 하나만 준다")
        return EXIT_USAGE
    state = product_state()
    if not state["matches_baseline"]:
        shown = ", ".join(state["changed"][:20]) + (" ..." if len(state["changed"]) > 20 else "")
        if not args.force:
            _err(f"write 거부: 제품 코드가 기준 커밋과 다르다({len(state['changed'])}개: {shown}). 기대값은 SP-01 커밋 "
                 "worktree에서만 만든다. 산출물을 보려면 check --keep을 쓴다(강행은 --force)")
            return EXIT_REFUSED
        _err(f"주의: 제품 코드가 기준 커밋과 다른 채로 쓴다(--force, {len(state['changed'])}개: {shown})")
    if args.update_expected:
        # 기대값의 기준 환경이 조용히 바뀌지 않게 한다(기대값에 기록된 키만 비교)
        env = {name: env_mismatch(load_expected(name), only_recorded=True) for name in _names(args)
               if expected_path(name).exists()}
        env = {name: diff for name, diff in env.items() if diff}
        if env:
            shown = "; ".join(f"{name}: {', '.join(diff)}" for name, diff in env.items())
            if not args.force:
                _err(f"write 거부: 기존 기대값과 환경(버전·OpenBLAS 실행 커널)이 다르다({shown}). "
                     "tests/golden/constraints.txt의 환경에서 다시 만든다(강행은 --force)")
                return EXIT_REFUSED
            _err(f"주의: 기존 기대값과 환경이 다른 채로 쓴다(--force, {shown})")
    out = EXPECTED_DIR if args.update_expected else Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="golden_write_") as tmp:
        work = Path(args.work) if args.work else Path(tmp)
        for name in _names(args):
            t0 = time.perf_counter()
            m = run_scenario(name, work / name)
            expected_path(name, out).write_text(dumps(m), encoding="utf-8")
            print(f"{name}: 기록함({_summary(m)}, {time.perf_counter() - t0:.1f}초)")
    return EXIT_OK


def cmd_check(args) -> int:
    exp_dir = Path(args.expected) if args.expected else EXPECTED_DIR
    if args.keep:
        dirs = {name: Path(args.keep) / name for name in _names(args)}
        busy = [name for name, d in dirs.items() if d.exists() and (not d.is_dir() or any(d.iterdir()))]
        if busy:
            _err(f"check: --keep 폴더 안의 시나리오 폴더가 비어 있지 않다({', '.join(busy)}). 새 폴더를 주거나 "
                 "그 시나리오 폴더를 지운다")
            return EXIT_USAGE
    failed, skipped = [], []
    with tempfile.TemporaryDirectory(prefix="golden_check_") as tmp:
        work = Path(args.keep) if args.keep else Path(tmp)
        for name in _names(args):
            path = expected_path(name, exp_dir)
            if not path.exists():
                print(f"{name}: 실패(기대값 파일이 없다)")
                failed.append(name)
                continue
            expected = load_expected(name, exp_dir)
            env = env_mismatch(expected)
            if env:
                print(f"{name}: 건너뜀(환경 버전이나 OpenBLAS 실행 커널이 기대값과 다르다: {'; '.join(env)})")
                skipped.append(name)
                continue
            t0 = time.perf_counter()
            try:
                actual = run_scenario(name, work / name)
            except Exception as e:  # noqa: BLE001 - 시나리오 실패도 비교 실패로 보고한다
                print(f"{name}: 실패(실행 중 {type(e).__name__}: {e})")
                failed.append(name)
                continue
            if args.keep:
                (work / f"{name}.json").write_text(dumps(actual), encoding="utf-8")
            diff = compare(expected, actual)
            if diff:
                print(f"{name}: 다름({len(diff)}줄)")
                for line in diff[:SHOWN_DIFF_LINES]:
                    print("  " + line)
                if len(diff) > SHOWN_DIFF_LINES:
                    print(f"  ... ({len(diff) - SHOWN_DIFF_LINES}줄 더. 전체는 --keep으로 남겨 본다)")
                failed.append(name)
            else:
                print(f"{name}: 같음({_summary(actual)}, {time.perf_counter() - t0:.1f}초)")
    if failed:
        print(f"골든 비교 실패: {', '.join(failed)}")
        return EXIT_DIFF
    if skipped:
        print(f"골든 비교 건너뜀(환경 버전·실행 커널 차이, 조각 확인에서는 실패로 본다): {', '.join(skipped)}")
        return EXIT_ENV
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tests.golden", description="골든 출력 비교 장치(간결화 계획 4.1)")
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("write", "check"):
        p = sub.add_parser(cmd)
        p.add_argument("--all", action="store_true", help="edits 시나리오까지 모두")
        p.add_argument("--scenario", action="append", choices=list(SCENARIOS), help="이 시나리오만(여러 번 줄 수 있다)")
        if cmd == "write":
            p.add_argument("--work", help="시나리오를 돌릴 폴더(기본: 임시 폴더)")
            p.add_argument("--out", help="manifest를 쓸 폴더(tests/golden/expected가 아닌 곳)")
            p.add_argument("--update-expected", action="store_true",
                           help="tests/golden/expected를 덮어쓴다(SP-01 커밋 worktree에서만)")
            p.add_argument("--force", action="store_true", help="제품 코드가 기준 커밋과 달라도 쓴다(기록에 남는다)")
        else:
            p.add_argument("--keep", help="산출물과 실제 manifest를 남길 폴더")
            p.add_argument("--expected", help="기대 manifest 폴더(기본: tests/golden/expected)")
    args = parser.parse_args(argv)
    return cmd_write(args) if args.command == "write" else cmd_check(args)


if __name__ == "__main__":
    sys.exit(main())
