"""시각 출처 시험(간결화 계획 docs/decisions/simplification_plan.md 4.1, SP-00).

골든 장치의 고정 시계(`tests/golden/clock.py`)는 시각 함수를 모듈 속성으로 바꿔 끼운다. 시각 원천을 새로 부르거나
시각 함수를 이름으로 import하는 모듈이 생기면 고정이 새고 골든 비교가 실행마다 흔들린다. 그래서 다음을 본다.

- (a) 시각 원천 호출(`datetime.now`, `date.today`, `time.time`, `time.clock_gettime` 등. 호출하지 않고 함수로 넘기는
  참조도 센다)이 허용 목록에만 있다. `datetime`·`date`에서 속성 체인으로 닿는 `now`·`utcnow`·`today`·`fromtimestamp`
  (`datetime.min.now()`, `datetime.fromisoformat(...).now()`)도 센다. 시각에 기반한 간접 원천(`uuid.uuid1`,
  `os.path.getmtime` 등, 파일 시각 속성 `st_mtime`·`st_ctime`·`st_atime`)도 센다. 범위는 herb_ai, virtual_farm이다.
- (b) 시각 함수(`utcnow`, `now`, `_now_us`, `now_s`, `now_us`, `today`)나 대역 지점 이름(`herb_ai.stage_d.pipeline`의
  `date` 대역 클래스 등, 그 지점 모듈에서 가져갈 때)을 이름으로 import하는 모듈 집합이 기대 목록과 같고, 그 이름이 모두
  골든 고정 시계의 대역 지점에 있다. star import(`from datetime import *` 등)는 이름 import를 숨기므로 어느 모듈에서든
  쓰지 않는다. 또 import 시점에 시각 함수나 대역 지점을 붙잡거나 부르는 곳이 없다: 모듈 수준·클래스 본문의 대입·호출
  (`_STAMP = utcnow`, `_S = clock.now_s`, `_snap = audit.utcnow`, `_D = pipeline.date`, `field(default_factory=now)`,
  `X = utcnow()`), 함수의 기본 인자·데코레이터(`def f(clock=utcnow)`). 이런 곳은 대역 전의 원래 함수를 붙잡는다.
  함수 본문 안의 참조는 부를 때마다 모듈 속성을 다시 읽으므로 괜찮다.
- 고정 시계가 실제로 바꿔 끼우는 지점(`tests.golden.clock.patched_sites()`)이 기대 목록과 같고, 나갈 때 되돌린다.
- 형식 계약: 고정 시계는 시각 함수를 통째로 바꿔 끼우므로 제품 쪽 형식 식(`isoformat`의 `timespec`, 시간대)이 바뀌어도
  골든 바이트는 그대로다. 그래서 대역 지점마다 고정 시계 밖에서 원래 함수를 불러, 숫자를 0으로 바꾼 모양이 대역값의
  모양과 같은지 본다(날짜 지점은 형과 `isoformat` 모양). SP-02 뒤에는 같은 시험이 `core.clock` 지점에 적용된다.

범위 밖(잡지 못한다): `getattr(모듈, "utcnow")`처럼 이름을 문자열로 찾는 우회, 시각 원천을 변수에 담은 뒤 부르는 것
(`d = datetime.min` 뒤 `d.now()`), 대역 지점 모듈을 다른 모듈의 속성으로 거쳐 붙잡는 것(`_D = cli.pipeline.date`). 이렇게 새면 실제 시각이 섞여 골든 바이트 비교가 실패하므로 조용히 통과하지는
않지만, 원인을 찾기 어렵다. 형식 계약은 숫자 자리 모양만 보므로 `timespec="microseconds"`를 기본값(마이크로초가 0이면
생략)으로 바꾸는 것처럼 숫자 값에 따라서만 모양이 달라지는 변화는 잡지 못한다.

기대 목록은 기준 커밋(58d9997) 값이다. 시각을 한 곳으로 모으는 SP-02 뒤에는 (a)가 `herb_ai/core/clock.py`(와
`llm/claude_client.py`의 monotonic)만, (b)가 빈 목록, 대역 지점이 새 지점이 된다. 그때 이 파일의 기대 목록만 고친다.
"""
import ast
import re
import sys
from collections import Counter
from pathlib import Path

from tests.golden.clock import NEW_SITES, OLD_SITES, frozen_clock, patched_sites

ROOT = Path(__file__).resolve().parents[1]
SCOPES = ("herb_ai", "virtual_farm")

SOURCE_NAMES = {
    "datetime.datetime.now", "datetime.datetime.utcnow", "datetime.datetime.today", "datetime.date.today",
    "datetime.datetime.fromtimestamp", "datetime.datetime.utcfromtimestamp", "datetime.date.fromtimestamp",
    "time.time", "time.time_ns", "time.monotonic", "time.monotonic_ns", "time.perf_counter", "time.perf_counter_ns",
    "time.process_time", "time.process_time_ns", "time.thread_time", "time.thread_time_ns", "time.clock_gettime",
    "time.clock_gettime_ns", "time.localtime", "time.gmtime", "time.ctime", "time.asctime", "time.strftime",
    # 시각에 기반한 간접 원천(시각을 담은 UUID, 파일 시각)
    "uuid.uuid1", "uuid.uuid6", "uuid.uuid7", "os.path.getmtime", "os.path.getctime", "os.path.getatime",
}
# datetime·date에서 속성 체인으로 닿아도 시각 원천인 속성(`datetime.min.now()`, `datetime.fromisoformat(s).now()`)
CHAIN_SOURCE_ATTRS = {"now", "utcnow", "today", "fromtimestamp", "utcfromtimestamp"}
# 어느 객체에서 읽든 시각 원천인 파일 시각 속성(`Path(p).stat().st_mtime`, `os.stat(p).st_mtime`)
FILE_TIME_ATTRS = {f"st_{t}time{ns}" for t in ("m", "c", "a", "birth") for ns in ("", "_ns")}
# (a) 기준 커밋 허용 목록: (파일, 원천) → 개수
EXPECTED_SOURCES = {
    ("herb_ai/core/audit.py", "datetime.datetime.now"): 1,          # utcnow(초)
    ("herb_ai/llm/client.py", "datetime.datetime.now"): 1,          # now(초)
    ("herb_ai/stage_d/pipeline.py", "datetime.datetime.now"): 1,    # _now_us(마이크로초)
    ("herb_ai/stage_d/pipeline.py", "datetime.date.today"): 3,      # 납기 today, observe_by, 정지 규칙 today
    ("herb_ai/llm/claude_client.py", "time.monotonic"): 2,          # 실제 API 지연 측정. 모의 모드에서는 쓰지 않음
}
TIME_FUNCTIONS = {"utcnow", "now", "_now_us", "now_s", "now_us", "today"}
# (b) 기준 커밋: 시각 함수를 이름으로 import하는 모듈 5개 → 가져온 이름(원래 모듈.이름)
EXPECTED_NAME_IMPORTS = {
    "herb_ai.stage_a.pipeline": {"herb_ai.core.audit.utcnow"},
    "herb_ai.stage_c.pipeline": {"herb_ai.core.audit.utcnow"},
    "herb_ai.agents.common": {"herb_ai.llm.client.now"},
    "herb_ai.agents.agent1_research": {"herb_ai.llm.client.now"},
    "herb_ai.agents.agent3_analysis": {"herb_ai.llm.client.now"},
}
# 고정 시계가 기준 커밋에서 바꿔 끼우는 지점(옛 지점 9곳). SP-02 뒤에는 새 지점으로 바뀐다
EXPECTED_PATCHED_SITES = [f"{m}.{a}" for m, a, _ in OLD_SITES]
# 골든 고정 시계의 대역 지점 전체(옛 지점 + 새 지점): (모듈, 속성)과 점 경로
SITES = {(m, a) for m, a, _ in OLD_SITES + NEW_SITES}
SITE_PATHS = {f"{m}.{a}" for m, a in SITES}


def _files():
    for scope in SCOPES:
        yield from sorted((ROOT / scope).rglob("*.py"))


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _resolve_from(path: Path, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    package = list(path.relative_to(ROOT).with_suffix("").parts[:-1])
    base = package[:len(package) - node.level + 1]
    return ".".join(base + ([node.module] if node.module else []))


def _aliases(path: Path, tree: ast.AST) -> dict[str, str]:
    """모듈 안 이름 → 점 경로(import 문 기준. 범위 가림은 무시한다)."""
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            src = _resolve_from(path, node)
            for a in node.names:
                out[a.asname or a.name] = f"{src}.{a.name}"
    return out


def _dotted(node: ast.AST, aliases: dict[str, str]) -> str | None:
    if isinstance(node, ast.Name):
        return aliases.get(node.id)
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value, aliases)
        return f"{base}.{node.attr}" if base else None
    return None


def _chain_root(node: ast.AST, aliases: dict[str, str]) -> str | None:
    """속성·호출·첨자 체인의 맨 앞 이름을 import 기준 점 경로로(예: `datetime.fromisoformat(s).now`의 `datetime`)."""
    while isinstance(node, (ast.Attribute, ast.Call, ast.Subscript)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return aliases.get(node.id) if isinstance(node, ast.Name) else None


def _time_sources() -> Counter:
    found = Counter()
    for path in _files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        aliases = _aliases(path, tree)
        rel = path.relative_to(ROOT).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(getattr(node, "ctx", None), ast.Load):
                name = _dotted(node, aliases)
                if name in SOURCE_NAMES:
                    found[(rel, name)] += 1
                elif isinstance(node, ast.Attribute) and node.attr in FILE_TIME_ATTRS:
                    found[(rel, f"파일 시각 {ast.unparse(node)}")] += 1
                elif isinstance(node, ast.Attribute) and node.attr in CHAIN_SOURCE_ATTRS:
                    root = _chain_root(node.value, aliases) or ""
                    if root == "datetime" or root.startswith("datetime."):     # datetime 모듈·클래스에서 닿는 체인
                        found[(rel, f"체인 {ast.unparse(node)}")] += 1
    return found


def test_time_sources_only_in_allowlist():
    found = _time_sources()
    assert dict(found) == EXPECTED_SOURCES, (
        "시각 원천 호출이 허용 목록과 다르다. 새 시각은 골든 고정 시계가 바꿔 끼우는 함수를 거쳐야 한다"
        f"(간결화 계획 4.1).\n실제: {dict(sorted(found.items()))}")


def test_time_functions_imported_by_name():
    found: dict[str, set[str]] = {}
    for path in _files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                src = _resolve_from(path, node)
                for a in node.names:
                    # star import는 이름 import를 숨긴다. 대역 지점 이름(`pipeline.date` 등)은 그 모듈에서 가져갈 때 센다
                    if a.name in TIME_FUNCTIONS or a.name == "*" or (src, a.name) in SITES:
                        found.setdefault(_module_name(path), set()).add(f"{src}.{a.name}")
    assert found == EXPECTED_NAME_IMPORTS, (
        "시각 함수나 대역 지점을 이름으로 import하는 모듈이 기대 목록과 다르다. 이름 import는 고정 시계를 새게 한다"
        f"(모듈 속성으로 부른다).\n실제: {found}")
    # 이름으로 가져간 곳과 원래 정의한 곳이 모두 골든 고정 시계의 대역 지점에 있다
    for module, names in found.items():
        for full in names:
            src, name = full.rsplit(".", 1)
            assert (module, name) in SITES and (src, name) in SITES, (module, full)


def _import_time_refs(tree: ast.AST, aliases: dict[str, str]) -> list[tuple[int, str]]:
    """import 시점에 평가되는 곳(모듈 수준, 클래스 본문, 함수의 기본 인자·데코레이터)에서 시각 함수 이름이나
    대역 지점(import 기준 점 경로가 대역 지점인 이름·속성, 예: `pipeline.date`)을 읽는 곳."""
    out: list[tuple[int, str]] = []

    def visit(node: ast.AST, deferred: bool) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = node.args
            for d in [*getattr(node, "decorator_list", []), *args.defaults, *(k for k in args.kw_defaults if k)]:
                visit(d, deferred)
            for stmt in (node.body if isinstance(node.body, list) else [node.body]):
                visit(stmt, True)               # 함수 본문은 부를 때 평가된다
            return
        if not deferred and isinstance(getattr(node, "ctx", None), ast.Load):
            name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
            if name in TIME_FUNCTIONS or (name and _dotted(node, aliases) in SITE_PATHS):
                out.append((node.lineno, ast.unparse(node)))
        for child in ast.iter_child_nodes(node):
            visit(child, deferred)

    visit(tree, False)
    return out


def test_time_functions_not_captured_at_import():
    found = {}
    for path in _files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        refs = _import_time_refs(tree, _aliases(path, tree))
        if refs:
            found[path.relative_to(ROOT).as_posix()] = refs
    assert not found, (
        "import 시점에 시각 함수를 붙잡거나 부르는 곳이 있다(모듈 수준·클래스 본문 대입, 기본 인자, 데코레이터). "
        f"골든 고정 시계가 바꿔 끼우기 전의 함수를 쓰게 된다. 함수 본문 안에서 모듈 속성으로 부른다.\n{found}")


def _site_value(site: str):
    module, attr = site.rsplit(".", 1)
    return getattr(sys.modules[module], attr)     # 골든 고정 시계가 이미 import한 모듈


def test_frozen_clock_patches_expected_sites():
    assert patched_sites() == EXPECTED_PATCHED_SITES
    originals = {site: _site_value(site) for site in EXPECTED_PATCHED_SITES}
    with frozen_clock():
        for site, value in originals.items():
            assert _site_value(site) is not value, site
    for site, value in originals.items():
        assert _site_value(site) is value, site      # 나갈 때 되돌린다


def _call_site(site: str, kind: str):
    """대역 지점의 값을 부른다. `date` 클래스 지점은 `today()`를 부른다."""
    value = _site_value(site)
    return value.today() if kind == "date_class" else value()


def _shape(text: str) -> str:
    return re.sub(r"\d", "0", text)


def test_frozen_clock_matches_product_time_format():
    """형식 계약(SP-00 검증 지적): 대역 지점마다 원래 함수의 값과 고정 시계 대역값이 같은 형·같은 모양이다.
    초·마이크로초 지점은 문자열의 숫자를 0으로 바꾼 모양(`timespec`, 시간대 표기)을, 날짜 지점(`date` 클래스의 `today()`,
    `today`)은 원래 값의 형과 `isoformat()` 모양을 비교한다. 지점 목록은 `patched_sites()`라 SP-02 뒤에도 그대로 쓴다."""
    kinds = {f"{m}.{a}": k for m, a, k in OLD_SITES + NEW_SITES}
    sites = patched_sites()
    assert sites
    real = {site: _call_site(site, kinds[site]) for site in sites}          # 고정 시계 밖: 제품의 원래 식
    with frozen_clock():
        frozen = {site: _call_site(site, kinds[site]) for site in sites}
    bad = []
    for site in sites:
        r, f = real[site], frozen[site]
        if kinds[site] in ("date_class", "today"):
            same = isinstance(f, type(r)) and _shape(r.isoformat()) == _shape(f.isoformat())
        else:
            same = type(r) is type(f) is str and _shape(r) == _shape(f)
        if not same:
            bad.append(f"{site}: 원래 {type(r).__name__} {r!r} / 고정 시계 {type(f).__name__} {f!r}")
    assert not bad, ("제품 시각 함수의 형식과 골든 고정 시계 대역값의 형식이 다르다. 제품 형식을 바꿨다면 동작 변화다"
                     "(고정 시계는 바꾸기 전 형식을 흉내 낸다).\n" + "\n".join(bad))
