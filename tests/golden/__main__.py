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

보조 기록기(SP-01, 계획 4.1 보조 기록기 1~3):

    python -m tests.golden tamper (--check | --write) [--quick] [--shard K/N] [--out 파일] [--work 폴더] [--force]
    python -m tests.golden sheets (--check | --write) [--out 파일] [--work 폴더] [--force]
    python -m tests.golden cli (--check | --write) [--out 파일] [--work 폴더] [--force]

- tamper: 변조 행렬(`tamper.py`), sheets: 검수지 변조 행렬(`sheets.py`), cli: 명령줄 행렬(`cli_matrix.py`).
  기대값은 `tests/golden/expected/{tamper,sheets,cli}.json`이다.
- --check: 기록기를 돌려 기대값과 비교한다(종료 코드는 check와 같다: 0 같음, 1 다름·실행 실패, 3 환경 차이로 건너뜀,
  2 인자 오류). `--out`을 주면 실제 결과도 그 파일에 남긴다.
- --write: 기대값을 쓴다(write와 같은 제품 코드·환경 거부, 종료 코드 4, 강행은 --force). `--out`을 주면 기대값 대신 그
  파일에 쓴다(두 번 돌려 바이트를 비교하는 결정성 확인용).
- tamper의 기대값은 전체 모드로만 만든다. `--quick`(빠른 모드)과 `--shard K/N`(사례 번호 % N == K인 사례만)은 기대값의
  그 부분집합과 비교한다. 사례는 서로 독립이라 셸에서 `--shard 0/4` … `--shard 3/4`를 따로 띄워 나눠 돌릴 수 있다
  (이 장치는 프로세스를 만들지 않는다). `--write`에 `--quick`·`--shard`를 쓰려면 `--out`이 필요하다.
  전체 기대값도 나눠 만들 수 있다: `tamper --write --shard K/N --out <조각 K>`를 K = 0..N-1로 따로 돌린 뒤
  `tamper --write --merge <조각 0> … <조각 N-1>`로 합친다(합친 결과는 한 번에 돈 결과와 바이트가 같다. 머리 필드·출발
  상태·기준 관찰이 다르거나 빠진 조각이 있으면 거부한다).
- --work: 작업 폴더(비어 있거나 없는 폴더. 실행 뒤에도 남는다). 없으면 임시 폴더를 쓰고 지운다. 진행 상황은
  표준 오류에 쓴다.

해석 지도(SP-01b, 계획 4.1-7, `resolve.py`):

    python -m tests.golden resolve [--out 파일] [--module 모듈 ...] [--compare 앞 커밋 출력]

- 단계 클래스 7개의 이름마다 MRO로 찾은 정의와 그 AST 해시, 지정한 모듈(기본: herb_ai, virtual_farm 전부)의 함수별
  AST 해시와 값 정의(모듈 수준·클래스 본문의 대입문, `=이름` 키)의 해시를 쓴다(`--out`이 없으면 표준 출력).
  기대값 파일은 없다. 옮기기만 하는 조각에서 앞 커밋 worktree의 출력과 이 조각의 출력을 `--compare`로 비교한다
  (종료 코드 0 같음, 1 다름. 차이는 표준 출력에 쓴다).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from tests.golden.manifest import (
    EXPECTED_DIR, compare, compare_recorder, dumps, env_mismatch, expected_path, load_expected, product_state,
    run_scenario,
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


RECORDERS = ("tamper", "sheets", "cli")


def cmd_resolve(args) -> int:
    from tests.golden.resolve import compare_maps, dumps_map, resolve_map
    try:
        doc = resolve_map(args.module)
    except ValueError as e:
        _err(f"resolve: {e}")
        return EXIT_USAGE
    text = dumps_map(doc)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    elif not args.compare:
        sys.stdout.write(text)
    if not args.compare:
        return EXIT_OK
    try:
        old = json.loads(Path(args.compare).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        _err(f"resolve: 비교할 출력을 읽을 수 없다({e})")
        return EXIT_USAGE
    lines = compare_maps(old, doc)
    for line in lines:
        print(line)
    print(f"해석 지도: {'다름(' + str(len(lines)) + '줄)' if lines else '같음'}")
    return EXIT_DIFF if lines else EXIT_OK


def _parse_shard(text: str | None) -> tuple[int, int] | None:
    if text is None:
        return (0, 1)
    try:
        k, n = (int(x) for x in text.split("/"))
    except ValueError:
        return None
    return (k, n) if n >= 1 and 0 <= k < n else None


def _run_recorder(name: str, work: Path, quick: bool, shard: tuple[int, int]) -> dict:
    progress = lambda line: print(line, file=sys.stderr, flush=True)   # noqa: E731
    if name == "tamper":
        from tests.golden.tamper import run_tamper
        return run_tamper(work, quick=quick, shard=shard, progress=progress)
    if name == "sheets":
        from tests.golden.sheets import run_sheet_matrix
        return run_sheet_matrix(work, progress=progress)
    from tests.golden.cli_matrix import run_cli_matrix
    return run_cli_matrix(work, progress=progress)


def _recorder_summary(name: str, result: dict) -> str:
    if name == "tamper":
        n = sum(len(m) for s in result["scenarios"].values() for m in s["cases"].values())
        return f"{result['mode']} 모드{', 조각 ' + result['shard'] if result['shard'] else ''}, 사례 {n}개"
    return f"행 {len(result['rows'])}개"


def _keyed_rows(name: str, result: dict) -> dict:
    """차이 표시용: 행 목록을 {행 이름: 행}으로 바꾼 사본(sheets는 "대상 / 변조", cli는 "묶음 / 단계")."""
    label = (lambda r: f"{r[0]} / {r[1]}") if name == "sheets" else (lambda r: f"{r['group']} / {r['step']}")
    return {**result, "rows": {label(r): r for r in result["rows"]}}


def _expanded_cases(result: dict) -> dict:
    """차이 표시용: 변조 행렬 사례의 관찰(기준과 다른 값만)을 기준 관찰에 덮은 전체 값으로 바꾼 사본(기준 관찰이
    기대값과 같을 때만 쓴다. 다르면 기준 관찰의 차이를 먼저 본다)."""
    out = {**result, "scenarios": {}}
    for name, s in result["scenarios"].items():
        base = s["baseline"]
        cases = {rel: {m: ({**base, **o} if isinstance(o, dict) and "open" not in o else o) for m, o in by.items()}
                 for rel, by in s["cases"].items()}
        out["scenarios"][name] = {**s, "cases": cases}
    return out


def cmd_recorder(args) -> int:
    name = args.command
    quick = bool(getattr(args, "quick", False))
    shard = _parse_shard(getattr(args, "shard", None))
    if shard is None:
        _err(f"{name}: --shard는 K/N(0 ≤ K < N) 꼴이다")
        return EXIT_USAGE
    partial = quick or shard != (0, 1)
    merge = getattr(args, "merge", None)
    if merge and (not args.write or partial):
        _err("tamper: --merge는 --write와 함께, --quick·--shard 없이 쓴다")
        return EXIT_USAGE
    if args.write and partial and not args.out:
        _err(f"{name}: 기대값은 전체 모드로만 만든다(--quick·--shard로 쓰려면 --out을 준다)")
        return EXIT_USAGE
    if args.out and Path(args.out).resolve() == expected_path(name).resolve():
        _err(f"{name}: 기대값 파일에 쓰려면 --out 없이 --write를 쓴다")
        return EXIT_USAGE
    if args.work and Path(args.work).exists() and any(Path(args.work).iterdir()):
        _err(f"{name}: --work 폴더가 비어 있지 않다")
        return EXIT_USAGE
    expected = None
    if args.write:
        state = product_state()
        if not state["matches_baseline"]:
            shown = ", ".join(state["changed"][:20]) + (" ..." if len(state["changed"]) > 20 else "")
            if not args.force:
                _err(f"{name} 거부: 제품 코드가 기준 커밋과 다르다({len(state['changed'])}개: {shown}). 기대값은 SP-01 "
                     "커밋 worktree에서만 만든다(강행은 --force)")
                return EXIT_REFUSED
            _err(f"주의: 제품 코드가 기준 커밋과 다른 채로 쓴다(--force, {len(state['changed'])}개: {shown})")
        if not args.out and expected_path(name).exists():
            env = env_mismatch(load_expected(name), only_recorded=True)
            if env:
                if not args.force:
                    _err(f"{name} 거부: 기존 기대값과 환경(버전·OpenBLAS 실행 커널)이 다르다({'; '.join(env)}). "
                         "tests/golden/constraints.txt의 환경에서 다시 만든다(강행은 --force)")
                    return EXIT_REFUSED
                _err(f"주의: 기존 기대값과 환경이 다른 채로 쓴다(--force, {'; '.join(env)})")
    else:
        if not expected_path(name).exists():
            print(f"{name}: 실패(기대값 파일이 없다)")
            return EXIT_DIFF
        expected = load_expected(name)
        if expected.get("mode", "full") != "full" or expected.get("shard"):
            print(f"{name}: 실패(기대값이 전체 모드 결과가 아니다)")
            return EXIT_DIFF
        env = env_mismatch(expected)
        if env:
            print(f"{name}: 건너뜀(환경 버전이나 OpenBLAS 실행 커널이 기대값과 다르다: {'; '.join(env)})")
            return EXIT_ENV
        if name == "tamper" and partial:
            from tests.golden.tamper import subset
            expected = subset(expected, quick=quick, shard=shard)
    t0 = time.perf_counter()
    if merge:
        from tests.golden.tamper import merge_shards
        try:
            actual = merge_shards([json.loads(Path(f).read_text(encoding="utf-8")) for f in merge])
        except (OSError, ValueError) as e:
            _err(f"tamper: 조각 결과를 합칠 수 없다({e})")
            return EXIT_USAGE
    else:
        with tempfile.TemporaryDirectory(prefix=f"golden_{name}_") as tmp:
            work = Path(args.work) if args.work else Path(tmp) / "work"
            try:
                actual = _run_recorder(name, work, quick, shard)
            except Exception as e:  # noqa: BLE001 - 기록기 실패도 비교 실패로 보고한다
                print(f"{name}: 실패(실행 중 {type(e).__name__}: {e})")
                return EXIT_DIFF
    took = f"{time.perf_counter() - t0:.1f}초"
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(dumps(actual), encoding="utf-8")
    if args.write:
        if not args.out:
            EXPECTED_DIR.mkdir(parents=True, exist_ok=True)
            expected_path(name).write_text(dumps(actual), encoding="utf-8")
        print(f"{name}: 기록함({_recorder_summary(name, actual)}, {took}, {args.out or expected_path(name)})")
        return EXIT_OK
    diff = compare_recorder(expected, actual)
    if diff and name in ("sheets", "cli"):
        # 행 목록은 행 이름(대상·변조, 묶음·단계)으로 묶어 다시 비교해 어느 행이 다른지 보인다
        diff = compare_recorder(_keyed_rows(name, expected), _keyed_rows(name, actual)) or ["rows: 행 순서가 다르다"]
    elif diff and name == "tamper" and all(expected["scenarios"].get(n, {}).get("baseline") == sc["baseline"]
                                           for n, sc in actual["scenarios"].items()):
        # 기준 관찰이 같으면 사례마다 기준 관찰에 차이를 덮은 전체 값으로 비교해 "기대 X / 실제 Y"로 보인다
        diff = compare_recorder(_expanded_cases(expected), _expanded_cases(actual)) or diff
    if diff:
        print(f"{name}: 다름({len(diff)}줄{', 앞 400줄만' if len(diff) >= 400 else ''})")
        for line in diff[:SHOWN_DIFF_LINES]:
            print("  " + line)
        if len(diff) > SHOWN_DIFF_LINES:
            print(f"  ... ({len(diff) - SHOWN_DIFF_LINES}줄 더. 전체는 --out으로 남겨 본다)")
        return EXIT_DIFF
    print(f"{name}: 같음({_recorder_summary(name, actual)}, {took})")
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
    for cmd, title in (("tamper", "변조 행렬"), ("sheets", "검수지 변조 행렬"), ("cli", "명령줄 행렬")):
        p = sub.add_parser(cmd, help=f"보조 기록기: {title}")
        how = p.add_mutually_exclusive_group(required=True)
        how.add_argument("--check", action="store_true", help="기대값과 비교한다")
        how.add_argument("--write", action="store_true", help="기대값을 쓴다(--out이면 그 파일에)")
        if cmd == "tamper":
            p.add_argument("--quick", action="store_true", help="빠른 모드(문법 손상과 원형 방식)")
            p.add_argument("--shard", help="K/N: 사례 번호 %% N == K인 사례만(셸에서 나눠 돌릴 때)")
            p.add_argument("--merge", nargs="+", metavar="파일",
                           help="--write: 돌리지 않고 전체 모드 조각 결과(--write --shard K/N --out)들을 합쳐 쓴다")
        p.add_argument("--out", help="실제 결과를 쓸 파일(--write면 기대값 대신)")
        p.add_argument("--work", help="작업 폴더(비어 있거나 없는 폴더, 실행 뒤에도 남는다)")
        p.add_argument("--force", action="store_true", help="제품 코드·환경이 기준과 달라도 쓴다(--write)")
    p = sub.add_parser("resolve", help="해석 지도: 단계 클래스 이름별 정의와 모듈 함수·값 정의별 AST 해시")
    p.add_argument("--out", help="출력 파일(없으면 표준 출력)")
    p.add_argument("--module", action="append",
                   help="이 모듈의 함수만(여러 번 줄 수 있다. 기본: herb_ai, virtual_farm 전부)")
    p.add_argument("--compare", metavar="파일", help="앞 커밋의 resolve 출력과 비교한다")
    args = parser.parse_args(argv)
    if args.command == "resolve":
        return cmd_resolve(args)
    if args.command in RECORDERS:
        return cmd_recorder(args)
    return cmd_write(args) if args.command == "write" else cmd_check(args)


if __name__ == "__main__":
    sys.exit(main())
