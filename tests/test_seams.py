"""시험 이음매 시험(간결화 계획 4.1-6, 부록 C, SP-01b).

시험은 제품 모듈의 속성을 바꿔 끼워(`monkeypatch.setattr(모듈, 이름, …)`) 실패 경로를 만든다. 간결화가 이 이름을
옮기거나, 다른 모듈이 그 이름을 따로 붙잡게 바꾸면 바꿔 끼운 값이 제품 경로에 닿지 않아 시험이 조용히 다른 것을
보게 된다. 그래서 다음을 본다.
1. 이음매 이름이 그 모듈(클래스) 속성으로 남아 있다(`hasattr`).
2. 제품 코드(herb_ai, virtual_farm, tools)가 이음매 모듈에서 그 이름을 `from 모듈 import 이름`(또는 `*`)으로 따로
   가져가지 않는다(가져가면 그 모듈은 바꿔 끼우기 전의 값을 쓴다).
3. 제품 코드가 import 시점에 이음매를 붙잡지 않는다(모듈 수준·클래스 본문의 식, 함수의 기본 인자·데코레이터에서
   이음매를 읽는 것. 예: `_get_json = functools.partial(_get, …)`, `_STATUS = search.crossref_status`). 함수 본문 안의
   참조는 부를 때마다 모듈 속성을 다시 읽으므로 허용한다(예: SP-07의 `search._get_json`은 모듈 전역 `_get`을 부른다).
4. (점 없는 이음매) 제품 코드의 함수 본문 어딘가가 이음매를 그 경로로 읽는다. 그 모듈 안에서는 맨 이름으로
   (`make_client(…)`), 다른 모듈에서는 모듈 속성으로(`S.crossref_status(…)`). 읽는 곳이 하나도 없으면 바꿔 끼우기가
   제품 경로에 닿지 않는다(예: `virtual_farm.run`이 `_cli.make_client`로 원래 함수를 바로 부르게 바뀐 경우).
5. (다른 모듈에서 가져온 이음매) 이음매 모듈의 함수 본문이 가져온 원래 대상을 이음매 이름이 아닌 다른 경로
   (`_cli.make_client`, `herb_ai.stage_a.cli.make_client`, 다른 별칭)로 읽지 않는다.
6. (그 모듈에서 정의한 이음매, `DEFINED_HERE`) 정의가 그 모듈에 남아 있다(최상위 `def`·`class`·대입이고 import로
   묶이지 않는다). 정의를 다른 모듈로 옮기고 이음매 모듈은 import로 가져오게 바꾸면, 옮긴 모듈 안의 호출은 이음매를
   거치지 않는다(예: `_get`·`_get_json`을 새 모듈로 옮겨 `search_openalex`가 새 모듈의 `_get_json`을 부르는 경우).
검사하지 못하는 것: `getattr(모듈, "이름")`처럼 문자열로 찾는 것, 자료 구조(dict 값 등)에 넣어 둔 함수 객체를 거치는
것, 읽는 곳 여럿 가운데 일부만 이음매를 거치지 않는 경로로 옮기는 것(4는 하나라도 남으면 통과한다. 다른 모듈로 옮긴
함수가 원래 대상을 직접 import해 부르는 경우. 예: `cholesky_jitter`처럼 원래 대상을 다른 모듈도 정당하게 읽으므로
막을 수 없다), 함수 본문의 지역 변수가 이음매와 이름이 같은 경우(읽는 곳으로 센다). 이런 변화는 그 이음매를 바꿔
끼우는 시험이 실패하거나(실패 경로가 안 돌았다) 골든·전체 시험이 지킨다.
"""
import ast
import sys
from pathlib import Path

import pytest

import herb_ai.knowledge.search
import herb_ai.stage_d.pipeline
import virtual_farm.lab
import virtual_farm.run

REPO = Path(__file__).resolve().parents[1]
PRODUCT = ("herb_ai", "virtual_farm", "tools")
# 이음매 모듈을 불러 둔다(importlib는 inspect_code가 위험 호출로 본다). stage_d.pipeline을 부르면 stage_c.pipeline,
# stage_d.surrogate·ledger도 함께 불린다
LOADED = (herb_ai.knowledge.search, herb_ai.stage_d.pipeline, virtual_farm.lab, virtual_farm.run)
# (이음매 모듈, 속성 경로) → 바꿔 끼우는 시험(부록 C). SP-02 뒤에는 날짜 이음매가
# ("herb_ai.core.clock", "today")로 바뀐다
SEAMS = {
    ("virtual_farm.run", "make_client"): "가상 시설 명령줄 시험",
    ("virtual_farm.run", "StageD"): "가상 시설 명령줄 시험",
    ("herb_ai.stage_d.surrogate", "cholesky_jitter"): "tests/test_stage_d_model.py",
    ("herb_ai.stage_c.pipeline", "analyze_condition"): "tests/test_stage_d.py, tests/test_stage_d_more.py",
    ("herb_ai.stage_c.pipeline", "select_conditions"): "tests/test_stage_d_more.py",
    ("herb_ai.knowledge.search", "_get"): "tests/test_search_parse.py",
    ("herb_ai.knowledge.search", "crossref_status"): "tests/test_stage_a_e2e.py",
    ("herb_ai.stage_d.ledger", "Ledger.append"): "tests/test_stage_d_recheck_pipeline.py",
    ("virtual_farm.lab", "VARIANT_DIR"): "tests/test_virtual_farm_variants.py",
    ("herb_ai.stage_d.pipeline", "date"): "tests/test_stage_d_review_fixes_b.py",
}
SEAM_PATHS = {f"{module}.{attr}" for module, attr in SEAMS}
# 그 모듈에서 정의한 이음매(정의가 그 모듈에 남아야 한다, 6). 나머지 이음매는 그 모듈이 다른 모듈에서 import로
# 가져온 이름이다(5). SP-02 뒤의 ("herb_ai.core.clock", "today")는 여기에 들어간다
DEFINED_HERE = {("herb_ai.knowledge.search", "_get"), ("herb_ai.knowledge.search", "crossref_status"),
                ("herb_ai.stage_d.ledger", "Ledger.append"), ("virtual_farm.lab", "VARIANT_DIR")}


def _product_files() -> list[tuple[str, Path]]:
    out = []
    for scope in PRODUCT:
        for path in sorted((REPO / scope).rglob("*.py")):
            parts = list(path.relative_to(REPO).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            out.append((".".join(parts), path))
    return out


def _from_module(module: str, path: Path, node: ast.ImportFrom) -> str:
    """ImportFrom의 대상 모듈(상대 import는 이 파일의 패키지 기준으로 푼다)."""
    if not node.level:
        return node.module or ""
    package = module.split(".") if path.name == "__init__.py" else module.split(".")[:-1]
    base = package[:len(package) - node.level + 1]
    return ".".join(base + ([node.module] if node.module else []))


def _bindings(module: str, path: Path, tree: ast.AST) -> dict[str, str]:
    """이 파일에서 import로 묶인 이름 → 점 경로."""
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                out[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            src = _from_module(module, path, node)
            for a in node.names:
                if a.name != "*":
                    out[a.asname or a.name] = f"{src}.{a.name}"
    return out


class _ImportTimeLoads(ast.NodeVisitor):
    """import 시점에 평가되는 자리의 이름·속성 읽기(함수 본문과 주석은 빼고 기본 인자·데코레이터는 넣는다)."""

    def __init__(self):
        self.loads: list[ast.expr] = []

    def _defaults(self, args: ast.arguments) -> None:
        for d in list(args.defaults) + [x for x in args.kw_defaults if x is not None]:
            self.visit(d)

    def visit_FunctionDef(self, node):
        for d in node.decorator_list:
            self.visit(d)
        self._defaults(node.args)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self._defaults(node.args)

    def visit_ClassDef(self, node):
        for d in node.decorator_list + node.bases + [k.value for k in node.keywords]:
            self.visit(d)
        for stmt in node.body:
            self.visit(stmt)

    def visit_AnnAssign(self, node):
        if node.value is not None:
            self.visit(node.value)

    def visit_Import(self, node):
        pass

    visit_ImportFrom = visit_Import

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            self.loads.append(node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            self.loads.append(node)
        self.generic_visit(node)


def _paths(node: ast.expr, module: str, binds: dict[str, str]) -> set[str]:
    """이름·속성 사슬이 가리킬 수 있는 점 경로(이 모듈의 전역으로, 그리고 import로 묶인 원래 경로로)."""
    if isinstance(node, ast.Name):
        return {f"{module}.{node.id}"} | ({binds[node.id]} if node.id in binds else set())
    if isinstance(node, ast.Attribute):
        return {f"{p}.{node.attr}" for p in _paths(node.value, module, binds)}
    return set()


@pytest.mark.parametrize("module,attr", sorted(SEAMS))
def test_seam_is_module_attribute(module, attr):
    assert module in sys.modules, f"{module}: 불러 두지 않은 모듈이다(이 시험 머리에서 import한다)"
    obj = sys.modules[module]
    for part in attr.split("."):
        assert hasattr(obj, part), f"{module}.{attr}: 이음매가 없다({SEAMS[(module, attr)]}가 바꿔 끼운다)"
        obj = getattr(obj, part)


def test_seams_not_imported_by_name():
    names = {(module, attr) for module, attr in SEAMS if "." not in attr}
    seam_modules = {module for module, _ in SEAMS}
    bad = []
    for module, path in _product_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom):
                continue
            src = _from_module(module, path, node)
            for a in node.names:
                if (src, a.name) in names or (a.name == "*" and src in seam_modules):
                    bad.append(f"{path.relative_to(REPO)}:{node.lineno}: from {src} import {a.name}")
    assert not bad, bad


def test_seams_not_captured_at_import():
    bad = []
    for module, path in _product_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        binds = _bindings(module, path, tree)
        visitor = _ImportTimeLoads()
        for stmt in tree.body:
            visitor.visit(stmt)
        for node in visitor.loads:
            hit = _paths(node, module, binds) & SEAM_PATHS
            if hit:
                bad.append(f"{path.relative_to(REPO)}:{node.lineno}: {ast.unparse(node)} ({', '.join(sorted(hit))})")
    assert not bad, bad


def _function_body_loads(tree: ast.AST) -> list[ast.expr]:
    """함수·람다 본문 안의 이름·속성 읽기(부를 때 평가되는 자리. 안쪽 함수의 기본 인자·데코레이터도 넣는다)."""
    out, seen = [], set()
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = fn.body
        elif isinstance(fn, ast.Lambda):
            body = [fn.body]
        else:
            continue
        for stmt in body:
            for node in ast.walk(stmt):
                if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Load) \
                        and id(node) not in seen:
                    seen.add(id(node))
                    out.append(node)
    return out


def _parsed() -> dict[str, tuple[Path, ast.Module, dict[str, str]]]:
    out = {}
    for module, path in _product_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        out[module] = (path, tree, _bindings(module, path, tree))
    return out


def test_seams_read_in_function_bodies():
    """점 없는 이음매마다 제품 함수 본문 어딘가가 그 경로로 읽는다(맨 이름 또는 모듈 속성)."""
    readers = {f"{module}.{attr}": [] for module, attr in SEAMS if "." not in attr}
    for module, (path, tree, binds) in _parsed().items():
        for node in _function_body_loads(tree):
            for hit in _paths(node, module, binds) & set(readers):
                readers[hit].append(f"{path.relative_to(REPO)}:{node.lineno}")
    assert not [seam for seam, where in readers.items() if not where], \
        {seam: SEAMS[tuple(seam.rsplit(".", 1))] for seam, where in readers.items() if not where}


def test_imported_seams_not_bypassed_in_their_module():
    """다른 모듈에서 가져온 이음매: 그 모듈의 함수 본문이 원래 대상을 이음매 이름이 아닌 경로로 읽지 않는다."""
    parsed = _parsed()
    bad = []
    for module, attr in sorted(SEAMS):
        if "." in attr or (module, attr) in DEFINED_HERE:
            continue
        path, tree, binds = parsed[module]
        origin = binds.get(attr)
        assert origin and origin != f"{module}.{attr}", \
            f"{module}.{attr}: import로 가져온 이름이 아니다(그 모듈에서 정의했다면 DEFINED_HERE에 넣는다)"
        for node in _function_body_loads(tree):
            paths = _paths(node, module, binds)
            if origin in paths and f"{module}.{attr}" not in paths:
                bad.append(f"{path.relative_to(REPO)}:{node.lineno}: {ast.unparse(node)} ({origin})")
    assert not bad, bad


@pytest.mark.parametrize("module,attr", sorted(DEFINED_HERE))
def test_defined_seams_stay_in_their_module(module, attr):
    """그 모듈에서 정의한 이음매: 최상위 정의(`def`·`class`·대입)가 남아 있고 import로 묶이지 않는다."""
    assert (module, attr) in SEAMS
    path, tree, binds = _parsed()[module]
    first, *rest = attr.split(".")
    assert first not in binds, f"{module}.{first}: import로 가져온다({binds.get(first)}). 정의를 옮기면 옮긴 모듈 " \
                               f"안의 호출이 이음매를 거치지 않는다"
    body: list[ast.stmt] = tree.body
    for part in [first] + rest:
        stmt = next((s for s in reversed(body) if _defines(s, part)), None)
        assert stmt is not None, f"{module}.{attr}: {part}의 정의가 없다"
        body = stmt.body if isinstance(stmt, ast.ClassDef) else []


def _defines(stmt: ast.stmt, name: str) -> bool:
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return stmt.name == name
    if isinstance(stmt, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets)
    if isinstance(stmt, ast.AnnAssign):
        return isinstance(stmt.target, ast.Name) and stmt.target.id == name
    return False
