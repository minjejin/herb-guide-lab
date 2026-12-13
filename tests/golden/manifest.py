"""골든 manifest(간결화 계획 4.1, SP-00): 시나리오를 고정 시계에서 돌리고 끝 상태를 기록·비교한다.

manifest 필드
- `scenario`, `baseline_commit`(기대값의 기준 제품 코드), `product_code`(정보용: 실행할 때의 HEAD 커밋, 제품 코드가
  기준 커밋과 같았는가, 다른 파일), `environment`(비교: python·numpy·pydantic·pydantic_core 버전과 OpenBLAS 실행 커널
  `blas_core`. 정보용: BLAS 이름·버전·빌드 설정, `platform.machine()`, CPU 이름), `clock`(기준 시각, 시나리오 끝과 관찰
  끝의 계수기 값. 계수기는 시각 호출과 LLM `structured` 호출마다 한 칸 진행하므로 그 개수가 바뀌면 달라진다)
- `files`: {시나리오 폴더 기준 상대 경로: sha256}. `dirs`: 빈 폴더 목록
- `approvals`: [review_id, kind, version, decision, artifact_hash, 소유 범위에서 지금 유효한가]
- `status`: 그 단계 명령줄의 `status`와 같은 식의 문자열(키 순서까지). D 명령줄은
  `json.dumps(st.status(), ensure_ascii=False, indent=1, default=str)`이고, A·B·C 명령줄은 `default` 없이 덤프한다
  (직렬화할 수 없는 값이 생기면 명령줄처럼 실패한다)
- `checks`: D 프로젝트만. `ledger_verify` 결과의 D 명령줄과 같은 식 문자열과 `verify_terminal`
- `refusals`: 시나리오 안에서 기대한 거부의 (예외 형, 문구)

절대 경로는 manifest에 넣지 않는다(문자열 안의 시나리오 폴더 경로는 `<ROOT>`로 바꾸고, 남아 있으면 실패한다).
정보 필드(`INFO_KEYS`)는 비교하지 않는다. 환경 버전과 실행 커널(`ENV_KEYS`)은 `env_mismatch`가 따로 비교한다.

OpenBLAS 실행 커널: 같은 버전이라도 CPU에 따라 OpenBLAS가 고르는 커널(SkylakeX, Haswell 등)이 다르면 대리 모델 계산의
마지막 비트가 달라 골든 바이트가 달라진다(SP-00 검증: Haswell·Zen 커널에서 d_finalize·d_stop_example·edits가 다름).
그래서 실행 커널을 기록해 버전처럼 비교한다(다르면 pytest는 건너뛰고 `check`는 종료 코드 3). 빌드 설정 문자열
(`blas_config`)에는 빌드 기본 커널이 적히므로 실행 커널과 다를 수 있다. 커널은 `OPENBLAS_CORETYPE` 환경 변수로 numpy를
불러오기 전에만 바꿀 수 있다(그 CPU가 지원하는 커널만).
"""
from __future__ import annotations

import ctypes
import difflib
import hashlib
import json
import platform
import re
from pathlib import Path

import numpy
import pydantic.version

from herb_ai.stage_d.pipeline import StageD
from tests.golden.clock import frozen_clock
from tests.golden.scenarios import SCENARIOS, Hook, open_project

BASELINE_COMMIT = "58d9997"
GOLDEN_DIR = Path(__file__).resolve().parent
REPO_ROOT = GOLDEN_DIR.parents[1]
EXPECTED_DIR = GOLDEN_DIR / "expected"
BASELINE_PRODUCT = GOLDEN_DIR / "baseline_product.json"   # 기준 커밋 제품 코드의 파일별 sha256
ENV_KEYS = ("python", "numpy", "pydantic", "pydantic_core", "blas_core")   # 다르면 비교하지 않고 건너뛴다
INFO_KEYS = ("baseline_commit", "product_code", "environment")   # 비교하지 않는 정보 필드(환경 버전은 따로 비교한다)
# OpenBLAS 실행 커널 이름을 돌려주는 함수(numpy 휠의 scipy-openblas는 접두사·접미사가 붙는다)
_CORENAME_SYMBOLS = ("scipy_openblas_get_corename64_", "scipy_openblas_get_corename", "openblas_get_corename64_",
                     "openblas_get_corename")


class GoldenError(RuntimeError):
    """manifest를 만들 수 없다(절대 경로가 남음 등)."""


def _openblas_libraries() -> list[Path]:
    """numpy가 불러온 OpenBLAS 공유 라이브러리 후보. 리눅스면 지금 프로세스에 올라온 라이브러리 목록
    (`/proc/self/maps`)을 먼저 보고, 그다음 휠에 묶인 것(`numpy.libs`, `numpy/.dylibs`)을 본다."""
    found: list[Path] = []
    try:
        for line in Path("/proc/self/maps").read_text(encoding="utf-8").splitlines():
            path = line.split()[-1] if line.split() else ""
            if "openblas" in path.lower() and path.startswith("/") and Path(path) not in found:
                found.append(Path(path))
    except OSError:
        pass
    pkg = Path(numpy.__file__).resolve().parent
    found += [p for d in (pkg.parent / "numpy.libs", pkg / ".dylibs") if d.is_dir()
              for p in sorted(d.iterdir()) if "openblas" in p.name.lower() and p not in found]
    return found


def blas_core() -> str:
    """OpenBLAS가 지금 프로세스에서 쓰는 실행 커널 이름(예: SkylakeX, Haswell). 못 읽으면 "unknown".
    같은 라이브러리를 다시 여는 것이라 numpy가 이미 고른 커널을 그대로 돌려준다."""
    for path in _openblas_libraries():
        try:
            lib = ctypes.CDLL(str(path))
        except OSError:
            continue
        for symbol in _CORENAME_SYMBOLS:
            fn = getattr(lib, symbol, None)
            if fn is None:
                continue
            fn.restype, fn.argtypes = ctypes.c_char_p, []
            name = fn()
            if name:
                return name.decode("ascii", "replace").strip()
    return "unknown"


def _blas() -> dict:
    """numpy가 쓰는 BLAS. 실행 커널(`blas_core`)은 비교하고, 이름·버전·빌드 설정은 정보용이다(다른 CPU에서 마지막
    비트가 달라 실패하면 원인을 보려고 남긴다)."""
    try:
        cfg = numpy.show_config(mode="dicts")["Build Dependencies"]["blas"]
        info = {"blas": f"{cfg.get('name', '?')} {cfg.get('version', '?')}",
                "blas_config": str(cfg.get("openblas configuration", "")).strip()}
    except Exception:  # noqa: BLE001 - 정보용이라 못 읽으면 비워 둔다
        info = {"blas": "unknown", "blas_config": "unknown"}
    return {"blas_core": blas_core(), **info}


def _cpu() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def environment() -> dict:
    """비교하는 버전·실행 커널(`ENV_KEYS`)과 정보용 필드(BLAS 이름·버전·빌드 설정, 기계, CPU)."""
    return {"python": platform.python_version(), "numpy": numpy.__version__,
            "pydantic": pydantic.version.VERSION, "pydantic_core": pydantic.version.__pydantic_core_version__,
            **_blas(), "machine": platform.machine(), "cpu": _cpu()}


def _sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def head_commit() -> str:
    """저장소 HEAD 커밋(정보용). git 명령을 부르지 않고 `.git`을 읽는다(골든에 subprocess를 쓰지 않는다, E-23)."""
    try:
        git = REPO_ROOT / ".git"
        if git.is_file():                                   # worktree: "gitdir: <경로>"
            git = (REPO_ROOT / git.read_text(encoding="utf-8").split(":", 1)[1].strip()).resolve()
        common = git
        if (git / "commondir").is_file():
            common = (git / (git / "commondir").read_text(encoding="utf-8").strip()).resolve()
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref:"):
            return head
        ref = head.split(":", 1)[1].strip()
        for base in (git, common):
            if (base / ref).is_file():
                return (base / ref).read_text(encoding="utf-8").strip()
        for line in (common / "packed-refs").read_text(encoding="utf-8").splitlines():
            if line.endswith(" " + ref):
                return line.split()[0]
    except OSError:
        pass
    return "unknown"


def product_state() -> dict:
    """지금 작업 트리의 제품 코드(herb_ai, virtual_farm, tools. `__pycache__`·.pyc 제외)가 기준 커밋과 같은가.
    기준은 `baseline_product.json`(기준 커밋의 파일별 sha256)이다. `changed`는 다른 파일(없어짐·새로 생김·바뀜)."""
    base = json.loads(BASELINE_PRODUCT.read_text(encoding="utf-8"))
    cur = {}
    for scope in base["scopes"]:
        for p in sorted((REPO_ROOT / scope).rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo"):
                cur[p.relative_to(REPO_ROOT).as_posix()] = _sha256(p)
    exp = base["files"]
    changed = sorted(k for k in set(exp) | set(cur) if exp.get(k) != cur.get(k))
    return {"head": head_commit(), "matches_baseline": not changed, "changed": changed}


def env_mismatch(expected: dict, *, only_recorded: bool = False) -> list[str]:
    """기대값을 만든 환경과 지금 환경의 버전·실행 커널 차이(없으면 빈 목록). only_recorded면 기대값에 기록된 키만
    본다(`write --update-expected`가 새로 더한 키 때문에 거부하지 않게)."""
    cur, exp = environment(), expected.get("environment", {})
    return [f"{k}: 기대 {exp.get(k)} / 지금 {cur[k]}" for k in ENV_KEYS
            if (k in exp or not only_recorded) and exp.get(k) != cur[k]]


def tree(root: Path) -> tuple[dict[str, str], list[str]]:
    """파일별 sha256과 빈 폴더(상대 경로, 정렬)."""
    files, dirs = {}, []
    for p in sorted(Path(root).rglob("*"), key=lambda x: x.relative_to(root).as_posix()):
        rel = p.relative_to(root).as_posix()
        if p.is_file():
            files[rel] = _sha256(p)
        elif p.is_dir() and not any(p.iterdir()):
            dirs.append(rel)
    return files, dirs


def _cli_json(value, st) -> str:
    """그 프로젝트를 여는 단계 명령줄과 같은 식의 JSON 문자열. D 명령줄(`stage_d/cli.py`의 status·ledger-verify)은
    `default=str`을 쓰고, A·B·C 명령줄(`stage_{a,b,c}/cli.py`의 status)은 쓰지 않는다."""
    return json.dumps(value, ensure_ascii=False, indent=1, default=str if isinstance(st, StageD) else None)


def _owner(st, kind: str, version: int):
    return st.review_owner(kind, version) if hasattr(st, "review_owner") else st


def _valid(st, rec) -> bool | str:
    """그 승인 기록이 소유 범위(작기 단위 검수는 작기 범위 객체)에서 지금 유효한가. 예외는 형 이름으로 남긴다."""
    try:
        cur = _owner(st, rec.kind, rec.version).approved(rec.kind, rec.version)
    except Exception as e:  # noqa: BLE001 - 관찰값으로 기록한다
        return f"EXC:{type(e).__name__}"
    return cur is not None and cur.review_id == rec.review_id


def observe(st) -> dict:
    """끝 상태 관찰(파일을 바꾸지 않는 공개 조회만)."""
    approvals = [[r.review_id, r.kind, r.version, r.decision, r.artifact_hash, _valid(st, r)] for r in st.reviews()]
    out = {"approvals": approvals, "status": _cli_json(st.status(), st), "checks": {}}
    if hasattr(st, "ledger_verify"):
        out["checks"] = {"ledger_verify": _cli_json(st.ledger_verify(), st), "verify_terminal": st.verify_terminal()}
    return out


def snapshot(root: Path, st) -> dict:
    """끝 상태 한 벌(계획 6장의 `snapshot`): 관찰(`observe`) 뒤의 파일 해시·빈 폴더(`tree`). 경로 치환은 하지 않는다."""
    obs = observe(st)
    files, dirs = tree(root)
    return {"files": files, "dirs": dirs, **obs}


def run_scenario(name: str, root: Path, hook: Hook | None = None) -> dict:
    """시나리오를 고정 시계에서 root(비어 있거나 없는 폴더)에 돌리고 manifest를 돌려준다."""
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise GoldenError(f"시나리오 폴더가 비어 있지 않다: {root}")
    root.mkdir(parents=True, exist_ok=True)
    with frozen_clock() as clock:
        refusals = SCENARIOS[name](root, hook or Hook())
        ticks_scenario = clock.ticks
        before = tree(root)
        snap = snapshot(root, open_project(name, root))     # 관찰 뒤의 tree를 담는다
        ticks_observed = clock.ticks
    if (snap["files"], snap["dirs"]) != before:
        raise GoldenError(f"{name}: 끝 상태 관찰이 프로젝트 파일을 바꿨다")

    def scrub(text: str) -> str:
        return text.replace(str(root), "<ROOT>")

    checks = snap["checks"]
    if checks:
        checks = {"ledger_verify": scrub(checks["ledger_verify"]), "verify_terminal": checks["verify_terminal"]}
    manifest = {
        "scenario": name,
        "baseline_commit": BASELINE_COMMIT,
        "product_code": product_state(),
        "environment": environment(),
        "clock": {**clock.describe(), "ticks_after_scenario": ticks_scenario, "ticks_after_observe": ticks_observed},
        "files": snap["files"],
        "dirs": snap["dirs"],
        "approvals": snap["approvals"],
        "status": scrub(snap["status"]),
        "checks": checks,
        "refusals": refusals,
    }
    text = dumps(manifest)
    for needle in {str(root), str(root.resolve()), root.as_posix()}:
        if needle in text:
            raise GoldenError(f"{name}: manifest에 절대 경로가 남았다")
    return json.loads(text)        # JSON을 한 번 거친 값(파일에서 읽은 기대값과 같은 형으로 비교한다)


def dumps(manifest: dict) -> str:
    return json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"


def expected_path(name: str, directory: Path | None = None) -> Path:
    return Path(directory or EXPECTED_DIR) / f"{name}.json"


def load_expected(name: str, directory: Path | None = None) -> dict:
    return json.loads(expected_path(name, directory).read_text(encoding="utf-8"))


def _text_diff(label: str, a: str, b: str, limit: int = 30) -> list[str]:
    lines = list(difflib.unified_diff(a.splitlines(), b.splitlines(), f"기대 {label}", f"실제 {label}", lineterm="",
                                      n=1))
    return lines[:limit] + ([f"... ({len(lines) - limit}줄 더)"] if len(lines) > limit else [])


def compare(expected: dict, actual: dict) -> list[str]:
    """기대 manifest와 실제 manifest의 차이(정보 필드 제외). 같으면 빈 목록."""
    out: list[str] = []
    keys = [k for k in dict.fromkeys(list(expected) + list(actual)) if k not in INFO_KEYS]
    for key in keys:
        a, b = expected.get(key), actual.get(key)
        if a == b:
            continue
        if key == "files":
            a, b = a or {}, b or {}
            out += [f"files: 없어짐 {k}" for k in sorted(set(a) - set(b))]
            out += [f"files: 새로 생김 {k}" for k in sorted(set(b) - set(a))]
            out += [f"files: 바뀜 {k}" for k in sorted(set(a) & set(b)) if a[k] != b[k]]
        elif isinstance(a, str) and isinstance(b, str):
            out += [f"{key}: 문자열이 다르다"] + _text_diff(key, a, b)
        else:
            out += [f"{key}: 값이 다르다"] + _text_diff(key, json.dumps(a, ensure_ascii=False, indent=1),
                                                    json.dumps(b, ensure_ascii=False, indent=1))
    return out


# ------------------------------------------------------------------ 보조 기록기 공통(간결화 계획 4.1, SP-01)
# 변조 행렬(`tamper.py`), 검수지 변조 행렬(`sheets.py`), 명령줄 행렬(`cli_matrix.py`)이 함께 쓴다. 기록 결과에는 시각·절대
# 경로·객체 주소 같은 환경 값이 남지 않아야 한다(두 번 돌린 결과가 바이트로 같아야 한다).

_ADDRESS = re.compile(r"0x[0-9a-fA-F]{6,}")        # 객체 기본 repr의 메모리 주소


def exc_label(e: BaseException) -> str:
    """잡히지 않고 올라온 예외를 관찰값으로 남기는 꼴(형 이름만)."""
    return f"EXC:{type(e).__name__}"


def scrub(text: str, root: Path) -> str:
    """문자열 안의 작업 폴더 절대 경로를 `<ROOT>`로, 객체 주소를 `0x?`로 바꾼다."""
    root = Path(root)
    for needle in sorted({str(root.resolve()), str(root), root.as_posix()}, key=len, reverse=True):
        text = text.replace(needle, "<ROOT>")
    return _ADDRESS.sub("0x?", text)


def assert_no_root(value, root: Path, label: str) -> None:
    """기록 결과(JSON으로 덤프한 문자열)에 작업 폴더 절대 경로가 남았으면 실패한다."""
    text = json.dumps(value, ensure_ascii=False)
    root = Path(root)
    for needle in {str(root), str(root.resolve()), root.as_posix()}:
        if needle in text:
            raise GoldenError(f"{label}: 기록에 절대 경로가 남았다")


def build_end_state(name: str, root: Path, hook: Hook | None = None) -> list[list[str]]:
    """시나리오를 고정 시계에서 root(비어 있거나 없는 폴더)에 돌려 끝 상태만 만든다(manifest 관찰은 하지 않는다).
    돌려주는 값은 시나리오가 기대한 거부 목록이다."""
    root = Path(root)
    if root.exists() and any(root.iterdir()):
        raise GoldenError(f"시나리오 폴더가 비어 있지 않다: {root}")
    root.mkdir(parents=True, exist_ok=True)
    with frozen_clock():
        return SCENARIOS[name](root, hook or Hook())


def tree_digest(root: Path) -> str:
    """폴더 전체(파일 해시와 빈 폴더)의 요약 해시. 보조 기록기가 출발 상태가 골든 끝 상태와 같은지 남기는 데 쓴다."""
    files, dirs = tree(root)
    return "sha256:" + hashlib.sha256(json.dumps([files, dirs], sort_keys=True).encode("utf-8")).hexdigest()


def tree_changes(before: tuple[dict[str, str], list[str]], after: tuple[dict[str, str], list[str]]) -> dict[str, str]:
    """`tree()` 두 결과의 차이: {상대 경로: 새 해시 | "삭제됨" | "빈 폴더 생김" | "빈 폴더 없어짐"}(경로 순)."""
    (fa, da), (fb, db) = before, after
    out = {k: fb.get(k, "삭제됨") for k in set(fa) | set(fb) if fa.get(k) != fb.get(k)}
    out.update({d: "빈 폴더 생김" for d in set(db) - set(da)})
    out.update({d: "빈 폴더 없어짐" for d in set(da) - set(db)})
    return dict(sorted(out.items()))


def recorder_header(recorder: str) -> dict:
    """보조 기록기 결과의 머리. 비교하지 않는 정보 필드(`INFO_KEYS`)와 환경 버전(`ENV_KEYS`, 따로 비교)."""
    return {"recorder": recorder, "baseline_commit": BASELINE_COMMIT, "product_code": product_state(),
            "environment": environment()}


def diff_values(expected, actual, path: str = "$", out: list[str] | None = None, limit: int = 400) -> list[str]:
    """두 JSON 값의 차이를 경로별 한 줄로(앞 limit줄). dict는 키별, 같은 길이 list는 원소별로 내려간다."""
    out = [] if out is None else out
    if len(out) >= limit or expected == actual:
        return out
    if isinstance(expected, dict) and isinstance(actual, dict):
        for k in dict.fromkeys(list(expected) + list(actual)):
            if k not in actual:
                out.append(f"{path}.{k}: 없어짐")
            elif k not in expected:
                out.append(f"{path}.{k}: 새로 생김 {json.dumps(actual[k], ensure_ascii=False)[:200]}")
            else:
                diff_values(expected[k], actual[k], f"{path}.{k}", out, limit)
            if len(out) >= limit:
                break
        return out
    if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        for i, (a, b) in enumerate(zip(expected, actual)):
            diff_values(a, b, f"{path}[{i}]", out, limit)
            if len(out) >= limit:
                break
        return out
    out.append(f"{path}: 기대 {json.dumps(expected, ensure_ascii=False)[:300]} / 실제 "
               f"{json.dumps(actual, ensure_ascii=False)[:300]}")
    return out


def compare_recorder(expected: dict, actual: dict) -> list[str]:
    """보조 기록기 결과 비교(정보 필드 제외). 같으면 빈 목록."""
    strip = lambda d: {k: v for k, v in d.items() if k not in INFO_KEYS}   # noqa: E731
    return diff_values(strip(expected), strip(actual))
