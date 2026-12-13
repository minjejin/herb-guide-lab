"""변조 행렬(간결화 계획 4.1 보조 기록기 1, SP-01). 출발점은 분석 원형 `mch/tamper.py`다.

골든 시나리오 `d_finalize`(StageD)와 `c_only`(StageC)의 끝 상태에서 파일마다 사본을 만들어 한 가지 방식으로 바꾸고,
바뀐 사본을 새로 연 프로젝트에서 승인 유효성·잠금·status 같은 관찰값을 모은다. 기록은 변조하지 않은 사본의 관찰값
(`baseline`)과, 사례마다 그 값과 **달라진 관찰값만**(`cases`)이다.

- 변조 방식(`METHODS`): JSON은 문법 손상(끝 5바이트 자르기), 파일 삭제, 첫·끝 최상위 키(목록이면 원소) 삭제,
  dict↔list 형 바꾸기, 원형의 `_tamper` 키 추가(목록이면 원형처럼 끝 원소를 뺀다). JSONL은 중간 줄 손상(끝 5글자
  자르기), 한 줄의 `event` 키 삭제(중간 줄부터 찾는다), 끝 줄 자르기, 파일 삭제. 그 밖(CSV)은 끝에 `x` 줄 덧붙이기와
  삭제.
  해당하지 않는 사례(빈 dict의 키 삭제, `event` 키가 없는 JSONL 등)는 `"해당 없음"`으로 남는다.
- 빠른 모드(`quick`)는 `QUICK_METHODS`(문법 손상과 원형 방식: JSON 끝 5바이트 자르기·`_tamper` 키, JSONL 중간 줄
  손상·끝 줄 자르기, CSV `x` 줄)만 돈다. 기대값(`expected/tamper.json`)은 전체 모드로 만들고, 빠른 모드는 그
  부분집합과 비교한다.
- 관찰(`observe`): 17개 (종류, 버전)과 끝 상태의 작기 단위 승인(이상 사건·데이터 잠금)마다 [`approved`,
  `review_owner(...).approved(...)`](각각 승인 ID 또는 null), 작기 0~7의 잠금 버전(`data_lock().version`), status 문자열의
  sha256, 관찰이 파일을 바꿨는가(`writes`). D 시나리오는 더해서 `verify_terminal`, `ledger_verify` 문자열의 sha256,
  `_invalid_chain()`, `_later_activity(1)`. 문자열은 단계 명령줄과 같은 식(`manifest._cli_json`)으로 덤프하고 작업 폴더
  경로를 `<ROOT>`로 바꾼 뒤 해시한다. 잡히지 않고 올라온 예외는 `EXC:<형 이름>`으로 남긴다(문구는 남기지 않는다).
  프로젝트를 여는 것부터 실패하면 그 사례는 `{"open": "EXC:<형>"}`이다.
- `reviews/` 폴더의 검수지는 건너뛴다(검수 반영 때만 읽는다. 검수지 변조 행렬 `sheets.py`가 맡는다). 원문 저장소(`c/`)는
  변조한다(원문 해시가 승인 해시에 들어간다).
- 사례마다 새 사본, 새 프로젝트 객체, 새 고정 시계(계수기 0부터)라서 사례끼리 독립이다. 그래서 `shard=(K, N)`으로 사례를
  N개로 나눠 프로세스 N개에서 따로 돌릴 수 있다(사례 번호 % N == K. 명령줄 `tamper --check --shard K/N`을 셸에서
  여러 개 띄운다. 이 패키지 안에서는 프로세스를 만들지 않는다). 전체 모드 조각 결과는 `merge_shards`로 한 번에 돈 결과와
  같은 바이트로 합친다(`tamper --write --merge`).
- 시간(4코어 기계 실측): 전체 사례 966개는 조각 4개를 함께 돌리면 약 10분(한 프로세스로는 약 35~40분 추정). 빠른 모드
  사례 340개는 한 프로세스로 약 12분, 조각 4개로 약 4분.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tests.golden.clock import GoldenClockError, frozen_clock
from tests.golden.manifest import (
    _cli_json, assert_no_root, build_end_state, exc_label, recorder_header, scrub, tree, tree_digest,
)
from tests.golden.scenarios import open_project

TAMPER_SCENARIOS = ("d_finalize", "c_only")
D_SCENARIOS = ("d_finalize",)                       # D 전용 관찰(종료 산출물·원장·사슬)을 더하는 시나리오
SKIP_PREFIX = "p/reviews/"                          # 검수지는 검수지 변조 행렬이 맡는다
KINDS = (("REQUIREMENTS", 1), ("TARGET", 1), ("SCREENING", 1), ("EVIDENCE_TABLE", 1), ("TARGET", 2), ("DESIGN", 1),
         ("TARGET", 3), ("DESIGN", 2), ("INTERPRETATION", 1), ("EVIDENCE_TABLE", 2), ("NEXT_ROUND", 2), ("DESIGN", 3),
         ("INTERPRETATION", 2), ("NEXT_ROUND", 3), ("DESIGN", 4), ("INTERPRETATION", 3), ("NEXT_ROUND", 4))
RUN_KINDS = ("OPERATION_EVENT", "DATA_LOCK")         # 작기 단위 검수(끝 상태의 승인 기록에서 버전을 가져온다)
RUN_NOS = tuple(range(8))                            # 0차수(0)와 C·D 작기 1~7
NOT_APPLICABLE = "해당 없음"
JSON_INDENT = 1                                      # 제품이 JSON을 쓰는 식(json.dumps(..., ensure_ascii=False, indent=1))


class NotApplicable(Exception):
    """이 파일에는 이 변조 방식이 해당하지 않는다."""


# ------------------------------------------------------------------ 변조 방식

def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _dump_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=JSON_INDENT), encoding="utf-8")


def _truncate5(path: Path) -> None:
    data = path.read_bytes()
    if len(data) <= 5:
        raise NotApplicable
    path.write_bytes(data[:-5])


def _delete(path: Path) -> None:
    path.unlink()


def _drop_key(path: Path, index: int) -> None:
    d = _load_json(path)
    if isinstance(d, dict) and d:
        del d[list(d)[index]]
    elif isinstance(d, list) and d:
        del d[index]
    else:
        raise NotApplicable
    _dump_json(path, d)


def _swap_type(path: Path) -> None:
    d = _load_json(path)
    if isinstance(d, dict):
        d = list(d.values())
    elif isinstance(d, list):
        d = {str(i): v for i, v in enumerate(d)}
    else:
        raise NotApplicable
    _dump_json(path, d)


def _tamper_key(path: Path) -> None:
    """원형(`mch/tamper.py`)의 방식 그대로: dict는 `_tamper` 키 추가, 목록은 끝 원소 빼기(빈 목록이면 [1])."""
    d = _load_json(path)
    if isinstance(d, dict):
        d["_tamper"] = 1
    elif isinstance(d, list):
        d = d[:-1] if d else [1]
    else:
        raise NotApplicable
    _dump_json(path, d)


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines(keepends=True)


def _corrupt_middle_line(path: Path) -> None:
    lines = _lines(path)
    if not lines:
        raise NotApplicable
    i = len(lines) // 2
    body = lines[i].rstrip("\n")
    lines[i] = body[:-5] + ("\n" if lines[i].endswith("\n") else "")
    path.write_text("".join(lines), encoding="utf-8")


def _drop_event_key(path: Path) -> None:
    """중간 줄부터 뒤로, 그다음 앞쪽으로 `event` 키가 있는 첫 줄에서 그 키를 뺀다(감사 기록 꼴로 다시 쓴다)."""
    lines = _lines(path)
    mid = len(lines) // 2
    for i in list(range(mid, len(lines))) + list(range(mid - 1, -1, -1)):
        try:
            rec = json.loads(lines[i])
        except ValueError:
            continue
        if isinstance(rec, dict) and "event" in rec:
            del rec["event"]
            lines[i] = json.dumps(rec, ensure_ascii=False, default=str) + ("\n" if lines[i].endswith("\n") else "")
            path.write_text("".join(lines), encoding="utf-8")
            return
    raise NotApplicable


def _drop_last_line(path: Path) -> None:
    """원형의 JSONL 방식 그대로: 끝 줄을 뺀다."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise NotApplicable
    path.write_text("\n".join(lines[:-1]) + ("\n" if len(lines) > 1 else ""), encoding="utf-8")


def _append_x(path: Path) -> None:
    """끝에 `x` 줄을 덧붙인다(바이트로 덧붙여 BOM 등 앞부분은 그대로 둔다)."""
    data = path.read_bytes()
    path.write_bytes(data + (b"" if data.endswith(b"\n") or not data else b"\n") + b"x\n")


@dataclass(frozen=True)
class Method:
    apply: Callable[[Path], None]
    description: str


METHODS: dict[str, Method] = {
    "truncate5": Method(_truncate5, "JSON 문법 손상(끝 5바이트 자르기)"),
    "delete": Method(_delete, "파일 삭제"),
    "drop_first_key": Method(lambda p: _drop_key(p, 0), "JSON 첫 최상위 키(목록이면 첫 원소) 삭제"),
    "drop_last_key": Method(lambda p: _drop_key(p, -1), "JSON 끝 최상위 키(목록이면 끝 원소) 삭제"),
    "swap_type": Method(_swap_type, "JSON dict→값 목록, list→{번호: 원소}"),
    "tamper_key": Method(_tamper_key, "원형 방식: dict에 _tamper 키 추가, 목록은 끝 원소 빼기"),
    "corrupt_middle_line": Method(_corrupt_middle_line, "JSONL 중간 줄 손상(끝 5글자 자르기)"),
    "drop_event_key": Method(_drop_event_key, "JSONL 한 줄(중간 줄부터 찾음)의 event 키 삭제"),
    "drop_last_line": Method(_drop_last_line, "원형 방식: JSONL 끝 줄 자르기"),
    "append_x": Method(_append_x, "CSV 등: 끝에 x 줄 덧붙이기"),
}
METHODS_BY_SUFFIX = {
    ".json": ("truncate5", "delete", "drop_first_key", "drop_last_key", "swap_type", "tamper_key"),
    ".jsonl": ("corrupt_middle_line", "drop_event_key", "drop_last_line", "delete"),
}
OTHER_METHODS = ("append_x", "delete")              # CSV와 그 밖의 파일
QUICK_METHODS = frozenset({"truncate5", "tamper_key", "corrupt_middle_line", "drop_last_line", "append_x"})


def methods_for(rel: str, quick: bool) -> tuple[str, ...]:
    names = METHODS_BY_SUFFIX.get(Path(rel).suffix, OTHER_METHODS)
    return tuple(m for m in names if not quick or m in QUICK_METHODS)


def case_list(files: dict[str, list[str]], *, quick: bool,
              shard: tuple[int, int] = (0, 1)) -> list[tuple[str, str, str]]:
    """(시나리오, 상대 경로, 방식) 사례 목록. files는 {시나리오: 변조할 상대 경로 목록}. 순서는 시나리오 순, 경로 순,
    방식 순이고, 그 순서의 번호 % N == K인 사례만 고른다(shard=(K, N))."""
    k, n = shard
    out = [(name, rel, m) for name in TAMPER_SCENARIOS if name in files for rel in sorted(files[name])
           for m in methods_for(rel, quick)]
    return [c for i, c in enumerate(out) if i % n == k]


def target_files(base: Path) -> list[str]:
    """변조할 파일(시나리오 폴더 기준 상대 경로). 검수지(`p/reviews/`)는 뺀다."""
    files, _ = tree(base)
    return [rel for rel in files if not rel.startswith(SKIP_PREFIX)]


# ------------------------------------------------------------------ 관찰

def _string_hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def run_unit_reviews(name: str, base: Path) -> list[tuple[str, int]]:
    """끝 상태의 작기 단위 승인 기록(이상 사건·데이터 잠금)의 (종류, 버전). 관찰 키를 사례마다 같게 고정한다."""
    recs = _load_json(base / "p" / "reviews.json")
    return sorted({(r["kind"], r["version"]) for r in recs if r["kind"] in RUN_KINDS})


def _review_id(rec) -> str | None:
    return None if rec is None else rec.review_id


def _guarded(fn: Callable):
    """fn()의 값. 잡히지 않고 올라온 예외는 `EXC:<형 이름>`(고정 시계 장치 오류는 그대로 올린다)."""
    try:
        return fn()
    except GoldenClockError:
        raise
    except Exception as e:  # noqa: BLE001 - 관찰값으로 기록한다
        return exc_label(e)


def _approved_pair(st, kind: str, version: int) -> list:
    """[`st.approved(k, v)`, `st.review_owner(k, v).approved(k, v)`]의 승인 ID(또는 null·`EXC:<형>`). 소유 범위가 프로젝트
    자신이면 같은 객체·같은 파일에서 같은 호출이므로 첫 값을 다시 쓴다(관찰이 파일을 쓰지 않음은 `writes`가 본다).
    관찰 시간의 대부분이 승인 사슬 재계산이라 이렇게 줄인다."""
    first = _guarded(lambda: _review_id(st.approved(kind, version)))
    try:
        owner = st.review_owner(kind, version)
    except GoldenClockError:
        raise
    except Exception as e:  # noqa: BLE001 - 관찰값으로 기록한다
        return [first, exc_label(e)]
    if owner is st:
        return [first, first]
    return [first, _guarded(lambda: _review_id(owner.approved(kind, version)))]


def _observe_items(name: str, st, root: Path, run_reviews: list[tuple[str, int]]) -> list[tuple[str, Callable]]:
    items: list[tuple[str, Callable]] = []
    for kind, version in list(KINDS) + list(run_reviews):
        items.append((f"{kind} v{version}", lambda k=kind, v=version: _approved_pair(st, k, v)))
    for n in RUN_NOS:
        items.append((f"lock run{n}", lambda n=n: (st if n == 0 else st.run_scope(n)).data_lock().version))
    items.append(("status", lambda: _string_hash(scrub(_cli_json(st.status(), st), root))))
    if name in D_SCENARIOS:
        items += [("verify_terminal", st.verify_terminal),
                  ("ledger_verify", lambda: _string_hash(scrub(_cli_json(st.ledger_verify(), st), root))),
                  ("invalid_chain", st._invalid_chain),
                  ("later_activity(1)", lambda: st._later_activity(1))]
    return items


def observe(name: str, root: Path, run_reviews: list[tuple[str, int]]) -> dict:
    """root(시나리오 폴더 사본)를 새 고정 시계 안에서 새로 열어 관찰값을 모은다."""
    before = tree(root)
    out: dict = {}
    with frozen_clock():
        try:
            st = open_project(name, root)
        except GoldenClockError:
            raise
        except Exception as e:  # noqa: BLE001 - 관찰값으로 기록한다
            return {"open": exc_label(e)}
        for key, fn in _observe_items(name, st, root, run_reviews):
            out[key] = json.loads(json.dumps(_guarded(fn), ensure_ascii=False))
    after = tree(root)
    out["writes"] = sorted({k for k in set(before[0]) | set(after[0]) if before[0].get(k) != after[0].get(k)}
                           | (set(before[1]) ^ set(after[1])))
    return out


# ------------------------------------------------------------------ 실행

def _fresh_copy(base: Path, work: Path) -> Path:
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(base, work)
    return work


def run_tamper(root: Path, *, quick: bool, shard: tuple[int, int] = (0, 1),
               progress: Callable[[str], None] | None = None) -> dict:
    """root(비어 있거나 없는 작업 폴더)에 시나리오 끝 상태를 만들고 변조 행렬을 돌린다."""
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"작업 폴더가 비어 있지 않다: {root}")
    k, n = shard
    if not (n >= 1 and 0 <= k < n):
        raise ValueError(f"shard는 0 ≤ K < N이어야 한다: {shard}")
    result = {**recorder_header("tamper"), "mode": "quick" if quick else "full",
              "shard": None if n == 1 else f"{k}/{n}", "methods": {m: METHODS[m].description for m in METHODS},
              "quick_methods": sorted(QUICK_METHODS), "scenarios": {}}
    bases, files, run_reviews = {}, {}, {}
    for name in TAMPER_SCENARIOS:
        base = root / "base" / name
        build_end_state(name, base)
        bases[name], files[name], run_reviews[name] = base, target_files(base), run_unit_reviews(name, base)
        work = _fresh_copy(base, root / "work")
        baseline = observe(name, work, run_reviews[name])
        if baseline.get("writes"):
            raise ValueError(f"{name}: 변조하지 않은 사본의 관찰이 파일을 바꿨다 {baseline['writes']}")
        result["scenarios"][name] = {"base_tree": tree_digest(base), "files": len(files[name]),
                                     "run_unit_reviews": [f"{kd} v{v}" for kd, v in run_reviews[name]],
                                     "baseline": baseline, "cases": {}}
    cases = case_list(files, quick=quick, shard=shard)
    for i, (name, rel, method) in enumerate(cases, 1):
        work = _fresh_copy(bases[name], root / "work")
        try:
            METHODS[method].apply(work / rel)
        except NotApplicable:
            obs = NOT_APPLICABLE
        else:
            full = observe(name, work, run_reviews[name])
            base_obs = result["scenarios"][name]["baseline"]
            obs = full if "open" in full else {key: v for key, v in full.items() if base_obs.get(key) != v}
        result["scenarios"][name]["cases"].setdefault(rel, {})[method] = obs
        if progress and (i % 50 == 0 or i == len(cases)):
            progress(f"tamper: {i}/{len(cases)}")
    shutil.rmtree(root / "work", ignore_errors=True)
    result = json.loads(json.dumps(result, ensure_ascii=False))
    assert_no_root(result, root, "tamper")
    return result


def subset(expected: dict, *, quick: bool, shard: tuple[int, int] = (0, 1)) -> dict:
    """전체 모드 기대값에서 빠른 모드·조각(shard)에 해당하는 사례만 남긴 사본(머리 필드는 비교용으로 맞춘다)."""
    k, n = shard
    files = {name: list(s["cases"]) for name, s in expected["scenarios"].items()}
    keep = set(case_list(files, quick=quick, shard=shard))
    out = {**expected, "mode": "quick" if quick else "full", "shard": None if n == 1 else f"{k}/{n}",
           "scenarios": {}}
    for name, s in expected["scenarios"].items():
        cases: dict = {}
        for rel, by_method in s["cases"].items():
            for method, obs in by_method.items():
                if (name, rel, method) in keep:
                    cases.setdefault(rel, {})[method] = obs
        out["scenarios"][name] = {**s, "cases": cases}
    return out


def merge_shards(parts: list[dict]) -> dict:
    """`--shard K/N`으로 나눠 돈 **전체 모드** 결과 N개(K = 0..N-1이 한 번씩)를 한 번에 돈 결과와 같은 꼴로 합친다.
    머리 필드와 시나리오별 출발 상태·기준 관찰이 모두 같아야 하고, 합친 사례가 모든 파일의 모든 방식을 덮어야 한다.
    사례 순서는 `case_list` 순서다(한 번에 돈 결과와 바이트가 같다)."""
    if not parts:
        raise ValueError("합칠 조각 결과가 없다")
    shards = []
    for p in parts:
        if p.get("recorder") != "tamper" or p.get("mode") != "full" or not p.get("shard"):
            raise ValueError("전체 모드로 나눠 돈 변조 행렬 결과(--shard K/N)만 합친다")
        k, n = (int(x) for x in p["shard"].split("/"))
        shards.append((k, n))
    ns = {n for _, n in shards}
    if len(ns) != 1 or sorted(k for k, _ in shards) != list(range(next(iter(ns)))):
        raise ValueError(f"조각 K = 0..N-1이 한 번씩 있어야 한다: {sorted(shards)}")
    head = {k: v for k, v in parts[0].items() if k not in ("shard", "scenarios")}
    for p in parts[1:]:
        if {k: v for k, v in p.items() if k not in ("shard", "scenarios")} != head:
            raise ValueError("조각 결과의 머리 필드(제품 코드·환경·방식)가 다르다")
    merged: dict = {}
    for name in parts[0]["scenarios"]:
        fixed = {k: v for k, v in parts[0]["scenarios"][name].items() if k != "cases"}
        found: dict[tuple[str, str], object] = {}
        for p in parts:
            s = p["scenarios"][name]
            if {k: v for k, v in s.items() if k != "cases"} != fixed:
                raise ValueError(f"{name}: 조각 결과의 출발 상태나 기준 관찰이 다르다")
            for rel, by_method in s["cases"].items():
                for method, obs in by_method.items():
                    if (rel, method) in found:
                        raise ValueError(f"{name}: 사례가 두 조각에 있다 {rel} {method}")
                    found[(rel, method)] = obs
        rels = sorted({rel for rel, _ in found})
        expected = [(rel, m) for _, rel, m in case_list({name: rels}, quick=False)]
        if len(rels) != fixed["files"] or sorted(found) != sorted(expected):
            raise ValueError(f"{name}: 합친 사례가 전체 사례와 다르다(빠진 조각이 있다)")
        cases: dict = {}
        for rel, method in expected:
            cases.setdefault(rel, {})[method] = found[(rel, method)]
        merged[name] = {**fixed, "cases": cases}
    out = {}
    for key, value in parts[0].items():          # 한 번에 돈 결과와 같은 키 순서
        out[key] = None if key == "shard" else merged if key == "scenarios" else value
    return out
