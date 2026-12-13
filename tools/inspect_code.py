"""코드 구성 자동 점검 도구(정적 분석). 사람이 전체 코드 구성을 되풀이해 점검할 때 쓴다.

사용(저장소 루트):
  python tools/inspect_code.py                                  # 표준 출력에 한국어 마크다운 보고서
  python tools/inspect_code.py --out 보고서.md --json 보고서.json  # 파일로 저장(표준 출력에는 요약만)
  python tools/inspect_code.py --strict                         # 경계 위반·순환·허용 목록 밖 위험 호출이 있으면 종료 코드 1

점검 대상 코드는 import하거나 실행하지 않는다. 파일을 읽어 ast(구문 트리)와 tokenize(주석·문자열 토큰)로만 본다.
표준 라이브러리만 쓴다(argparse, ast, io, json, re, sys, tokenize, pathlib).

보고서 절: 1) 패키지·모듈 목록 2) 저장소 안 import 그래프와 순환 3) 경계 규칙 4) LLM·에이전트 호출 위치
5) 위험 호출 6) 작물명·성분명 하드코딩 후보 7) 예시값 표시(휴리스틱) 8) 시험 대응 9) 할 일 표시 목록 10) 요약.

경계 규칙은 tests/test_architecture.py를 구문 트리로 읽어 가져온다(그 시험 파일도 실행하지 않는다). 읽지 못한 값은
이 파일의 기본 표(RULE_TABLE, 출처 주석 포함)를 쓰고, 보고서에 어느 쪽을 썼는지 적는다.
휴리스틱의 길이·줄 수 기준은 모두 예시값이다. 이 도구의 결과는 점검 보조 자료이며 연구원 검토를 대신하지 않는다.
"""
from __future__ import annotations

import argparse
import ast
import io
import json
import re
import sys
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- 점검 범위와 휴리스틱 기준(수치는 모두 예시값)

SCAN_DIRS = ("herb_ai", "virtual_farm", "tools", "tests")   # 점검하는 최상위 폴더
SKIP_PARTS = frozenset({"__pycache__", ".git", ".venv", "venv", "node_modules", ".pytest_cache"})
PRODUCT_DIRS = ("herb_ai", "virtual_farm")                    # 시험 대응(8절)을 따지는 제품 코드
CALL_SCAN_DIRS = ("herb_ai", "virtual_farm", "tools")         # 4절 호출 위치를 나열하는 범위(시험은 수만 센다)
EXAMPLE_SCAN_DIRS = ("herb_ai", "virtual_farm", "tools")      # 7절 예시값 표시 점검 범위(시험 파일 제외)
DATA_SUBDIRS = ("herb_ai/knowledge/crops/", "herb_ai/knowledge/criteria/", "herb_ai/knowledge/templates/")
ARCH_TEST = "tests/test_architecture.py"

MIN_LATIN_TERM = 4            # 예시값: 이보다 짧은 라틴 문자 이름은 대조하지 않는다(우연 일치 방지)
MIN_HANGUL_TERM = 2           # 예시값: 한글 이름의 최소 길이
MIN_HANGUL_HEAD_SOURCE = 3    # 예시값: 작물 표시 이름의 한글 낱말이 이 길이 이상이면 뒷부분(머리 명사 후보)도 대조한다
GENERIC_TERMS = {             # 데이터에 있지만 일반 명사라 대조하지 않는 낱말과 이유
    "정유": "일반 명사(essential oil). tests/test_architecture.py도 같은 이유로 뺀다",
}
MARK_WORDS = ("예시", "가정값")  # 예시값 표시로 인정하는 낱말(virtual_farm은 '가정값'으로 적는다)
MARK_LOOKBACK_LINES = 3       # 예시값: 상수·함수 정의 위 몇 줄의 주석까지 볼지
TRIVIAL_NUMBERS = (0, 1, -1)  # 예시값: 계수로 보지 않는 숫자(표시 점검에서 뺀다)
MARKDOWN_ROW_LIMIT = 400      # 예시값: 마크다운 표 하나에 보이는 최대 행 수(전체는 JSON에 있다)
TASK_MARK_RE = re.compile(r"\b(TODO|FIXME|XXX)\b")
CONSTANT_NAME_RE = re.compile(r"^_?[A-Z][A-Z0-9_]*$")

SECTION_TITLES = (
    "1. 패키지·모듈 목록",
    "2. 저장소 안 import 그래프",
    "3. 경계 규칙 점검",
    "4. LLM·에이전트 호출 위치",
    "5. 위험 호출",
    "6. 작물명·성분명 하드코딩 후보",
    "7. 예시값 표시 점검(휴리스틱)",
    "8. 시험 대응",
    "9. TODO·FIXME·XXX 목록",
    "10. 요약",
)

# ---------------------------------------------------------------- 경계 규칙 기본 표
# 출처: tests/test_architecture.py(커밋 a193511 기준). 보고서를 만들 때마다 그 파일을 구문 트리로 다시 읽고,
# 읽지 못한 값만 아래 기본값을 쓴다. 키 → (그 파일 안 위치 설명, 추출 방식, 함수·상수 이름, 순번, 기본값)

_ARCH_CORE = "test_deterministic_modules_do_not_import_llm"
_ARCH_D_TRANSITIVE = "test_stage_d_deterministic_modules_do_not_import_llm_transitively"
_ARCH_D_SLOTS = "test_only_slots_imports_agents_in_stage_d"
_ARCH_BC = "test_herb_ai_does_not_import_virtual_farm_and_b_rules_are_deterministic"
_ARCH_DYNAMIC = "test_no_dynamic_execution"

RULE_TABLE = {
    "agent_prefixes": ("모듈 상수 _AGENT_PREFIXES", "constant", "_AGENT_PREFIXES", 0,
                       ("herb_ai.llm", "herb_ai.agents", "anthropic")),
    "stage_d_deterministic": ("모듈 상수 STAGE_D_DETERMINISTIC", "constant", "STAGE_D_DETERMINISTIC", 0,
                              ("space", "layout", "stats", "acceptance", "surrogate", "acquire", "stop_rule", "ledger",
                               "analysis")),
    "core_files": (f"{_ARCH_CORE}의 파일 목록", "for", _ARCH_CORE, 0,
                   ("herb_ai/knowledge/criteria.py", "herb_ai/knowledge/groups.py", "herb_ai/feasibility/assess.py",
                    "herb_ai/knowledge/citation.py")),
    "core_prefixes": (f"{_ARCH_CORE}의 startswith 인자", "startswith", _ARCH_CORE, 0,
                      ("herb_ai.llm", "herb_ai.agents", "anthropic")),
    "closure_banned_dirs": (f"{_ARCH_D_TRANSITIVE}의 startswith 인자", "startswith", _ARCH_D_TRANSITIVE, 0,
                            ("herb_ai/llm/", "herb_ai/agents/")),
    "closure_banned_files": (f"{_ARCH_D_TRANSITIVE}의 파일 이름 목록", "in", _ARCH_D_TRANSITIVE, 0,
                             ("pipeline.py", "slots.py", "cli.py")),
    "stage_d_importers": (f"{_ARCH_D_SLOTS}의 기대 목록", "eq", _ARCH_D_SLOTS, 0, ("slots.py",)),
    "stage_d_importer_prefixes": (f"{_ARCH_D_SLOTS}의 첫 startswith 인자", "startswith", _ARCH_D_SLOTS, 0,
                                  ("herb_ai.llm", "herb_ai.agents")),
    "stage_d_banned_prefixes": (f"{_ARCH_D_SLOTS}의 둘째 startswith 인자", "startswith", _ARCH_D_SLOTS, 1,
                                ("anthropic",)),
    "herb_ai_forbidden": (f"{_ARCH_BC}의 첫 startswith 인자", "startswith", _ARCH_BC, 0, ("virtual_farm",)),
    "bc_files": (f"{_ARCH_BC}의 파일 목록", "for", _ARCH_BC, 0,
                 ("herb_ai/stage_b/design.py", "herb_ai/stage_b/monitor.py", "herb_ai/stage_b/analysis.py",
                  "herb_ai/stage_c/select.py", "herb_ai/stage_c/analysis.py", "herb_ai/stage_c/evidence_update.py")),
    "bc_prefixes": (f"{_ARCH_BC}의 둘째 startswith 인자", "startswith", _ARCH_BC, 1,
                    ("herb_ai.llm", "herb_ai.agents", "anthropic")),
    "dynamic_pattern": (f"{_ARCH_DYNAMIC}의 re.compile 인자", "regex", _ARCH_DYNAMIC, 0,
                        r"\b(eval|exec)\(|subprocess|os\.system|pickle\.loads"),
}

# 명세에만 있고 시험이 강제하지 않는 규칙(정보 표시, 종료 코드에 넣지 않는다). 출처는 docs/ARCHITECTURE.md 8.3절.
SPEC_VIRTUAL_FARM_ALLOWED = ("herb_ai.core", "herb_ai.domain", "herb_ai.ports")      # D5
SPEC_AGENTS_ALLOWED = ("herb_ai.llm", "herb_ai.knowledge", "herb_ai.domain", "herb_ai.core", "herb_ai.agents")  # D3
SPEC_TEMPLATE_ENGINES = ("jinja2", "string.Template")                                  # D6 확장(0.3.8)
SPEC_FORMAT_BANNED_DIRS = ("herb_ai/llm/", "herb_ai/agents/", "herb_ai/reporting/")    # D6 확장(0.3.8)
SPEC_FORMAT_BANNED_NAMES = ("slots.py",)   # 명세의 orchestrator/llm_slots.py에 해당하는 단계별 슬롯 파일(설계 E 5절)

# ---------------------------------------------------------------- 위험 호출과 허용 목록

DANGEROUS_BUILTINS = {
    "eval": "문자열을 Python 식으로 실행",
    "exec": "문자열을 Python 코드로 실행",
    "compile": "문자열을 코드 객체로 바꿈",
    "__import__": "이름 문자열로 모듈을 불러옴",
}
DANGEROUS_QUALIFIED = {   # 모듈 경로 접두 → 이유(별칭 import도 풀어서 본다)
    "os.system": "셸 명령 실행",
    "os.popen": "셸 명령 실행",
    "subprocess": "외부 프로세스 실행",
    "pickle.loads": "pickle 역직렬화(임의 코드 실행 가능)",
    "pickle.load": "pickle 역직렬화(임의 코드 실행 가능)",
    "marshal.loads": "marshal 역직렬화",
    "importlib": "이름·경로로 모듈을 불러옴",
    "runpy": "모듈·경로를 실행",
}
DANGEROUS_ATTRS = {"exec_module": "로더로 모듈 코드를 실행", "load_module": "로더로 모듈 코드를 실행"}
DANGEROUS_IMPORTS = ("subprocess", "pickle", "marshal", "importlib", "runpy")
MODULE_LEVEL = "<모듈 수준>"

# (파일, 이름 접두, 허용하는 둘러싼 함수들(None이면 파일 안 어디서나), 이유)
ALLOWED_DANGEROUS = (
    ("tools/oc_stage_d.py", "subprocess", (MODULE_LEVEL, "_git"),
     "재현 정보(git 커밋·작업 트리 상태)를 기록하는 `_git`에서만 쓴다. 인자는 고정 목록(['git', ...]), 셸 없이 30초 "
     "제한이며 AI 문자열이 들어가지 않는다. 기본 pytest 밖 독립 스크립트다."),
    ("tools/oc_stage_d.py", "importlib", (MODULE_LEVEL, "_load_fixture"),
     "가짜 논문 픽스처(tests/fixtures/stage_a/papers.py, 데이터만 있는 모듈)를 저장소 안 고정 경로로 읽는다. tests "
     "패키지를 import하지 않으려는 설계이며 사용자·AI가 준 경로가 아니다."),
    ("tools/oc_stage_d.py", "<객체>.exec_module", ("_load_fixture",),
     "위 픽스처 읽기의 일부(고정 경로의 데이터 모듈만 실행)."),
)

# ---------------------------------------------------------------- 파일 읽기


def _import_nodes(tree: ast.AST) -> list[tuple[ast.AST, str]]:
    """import 문과 위치(모듈 수준·함수 안·형 검사 전용)."""
    out: list[tuple[ast.AST, str]] = []

    def visit(nodes, where: str) -> None:
        for child in nodes:
            if isinstance(child, (ast.Import, ast.ImportFrom)):
                out.append((child, where))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                visit(ast.iter_child_nodes(child), "함수 안")
            elif isinstance(child, ast.If) and _is_type_checking(child.test):
                visit(child.body, "형 검사 전용" if where == "모듈 수준" else where)
                visit(child.orelse, where)
            else:
                visit(ast.iter_child_nodes(child), where)

    visit(getattr(tree, "body", []), "모듈 수준")
    return out


def _is_type_checking(test: ast.AST) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING")


def _docstring_ranges(tree: ast.AST) -> list[tuple[int, int]]:
    out = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                out.append((body[0].lineno, body[0].end_lineno or body[0].lineno))
    return out


def _tokens(source: str):
    """주석(줄 → 글), 문자열 토큰(시작 줄, 글), 이름 토큰(줄, 글)."""
    comments: dict[int, str] = {}
    strings: list[tuple[int, str]] = []
    names: list[tuple[int, str]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            kind = tokenize.tok_name.get(tok.type, "")
            if tok.type == tokenize.COMMENT:
                comments[tok.start[0]] = tok.string
            elif tok.type == tokenize.STRING or kind in ("FSTRING_MIDDLE", "TSTRING_MIDDLE"):
                strings.append((tok.start[0], tok.string))
            elif tok.type == tokenize.NAME:
                names.append((tok.start[0], tok.string))
    except (tokenize.TokenError, SyntaxError):
        pass
    return comments, strings, names


class ModuleInfo:
    """파일 하나의 정적 분석 결과. 파일을 읽기만 하고 실행하지 않는다."""

    def __init__(self, root: Path, path: Path):
        rel_path = path.relative_to(root)
        self.rel = rel_path.as_posix()
        parts = list(rel_path.with_suffix("").parts)
        self.is_package = parts[-1] == "__init__"
        if self.is_package:
            parts = parts[:-1]
        self.name = ".".join(parts)
        self.package = rel_path.parts[0] if len(rel_path.parts) <= 2 else ".".join(rel_path.parts[:2])
        self.source = path.read_text(encoding="utf-8")
        self.source_lines = self.source.splitlines()
        self.lines = len(self.source_lines)
        self.error = None
        try:
            self.tree = ast.parse(self.source, filename=self.rel)
        except SyntaxError as exc:
            self.tree = ast.Module(body=[], type_ignores=[])
            self.error = f"구문 오류 {exc.lineno}줄: {exc.msg}"
        defs = (ast.FunctionDef, ast.AsyncFunctionDef)
        self.top_functions = {n.name: n.lineno for n in self.tree.body if isinstance(n, defs)}
        self.public_functions = [n for n in self.top_functions if not n.startswith("_")]
        self.public_classes = [n.name for n in self.tree.body
                               if isinstance(n, ast.ClassDef) and not n.name.startswith("_")]
        self.docstrings = _docstring_ranges(self.tree)
        self.comments, self.strings, self.names = _tokens(self.source)
        self.imports: list[dict] = []
        self.aliases: dict[str, str] = {}
        self._calls: list[tuple[ast.Call, str]] | None = None

    @property
    def is_empty(self) -> bool:
        """문장이 없거나 docstring 하나뿐인 모듈."""
        body = self.tree.body
        return not body or (len(body) == 1 and isinstance(body[0], ast.Expr)
                            and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str))

    @property
    def calls(self) -> list[tuple[ast.Call, str]]:
        """(호출 노드, 둘러싼 함수 이름) 목록. 한 번만 계산한다."""
        if self._calls is None:
            self._calls = _calls(self.tree)
        return self._calls

    def in_docstring(self, line: int) -> bool:
        return any(a <= line <= b for a, b in self.docstrings)

    def line_text(self, line: int) -> str:
        return self.source_lines[line - 1].strip() if 0 < line <= len(self.source_lines) else ""

    def full_imports(self) -> list[str]:
        out: list[str] = []
        for imp in self.imports:
            out.extend(imp["full"])
        return out


class Repository:
    """점검 범위의 모든 Python 파일과 import 관계."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.modules: dict[str, ModuleInfo] = {}
        self.by_rel: dict[str, ModuleInfo] = {}
        self.top_names = {top for top in SCAN_DIRS if (self.root / top).is_dir()}
        for top in SCAN_DIRS:
            base = self.root / top
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*.py")):
                if SKIP_PARTS & set(path.relative_to(self.root).parts):
                    continue
                info = ModuleInfo(self.root, path)
                self.modules[info.name] = info
                self.by_rel[info.rel] = info
        for info in self.modules.values():
            self._resolve_imports(info)

    def resolve(self, name: str) -> str | None:
        """점 경로에서 저장소 모듈인 가장 긴 앞부분."""
        parts = name.split(".")
        for i in range(len(parts), 0, -1):
            cand = ".".join(parts[:i])
            if cand in self.modules:
                return cand
        return None

    def _external(self, name: str) -> list[str]:
        top = name.split(".")[0]
        return [] if not top or top in self.top_names else [top]

    def _resolve_imports(self, info: ModuleInfo) -> None:
        pkg = info.name.split(".") if info.is_package else info.name.split(".")[:-1]
        for node, where in _import_nodes(info.tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    target = self.resolve(alias.name)
                    info.imports.append({"line": node.lineno, "where": where, "module": alias.name,
                                         "names": [], "full": [alias.name], "targets": [target] if target else [],
                                         "external": [] if target else self._external(alias.name)})
                    if alias.asname:
                        info.aliases[alias.asname] = alias.name
                    else:
                        info.aliases[alias.name.split(".")[0]] = alias.name.split(".")[0]
                continue
            cut = len(pkg) - node.level + 1
            base = (pkg[:cut] if cut >= 0 else []) if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            full, targets = ([module] if module else []), set()
            for alias in node.names:
                if alias.name == "*":
                    target = self.resolve(module) if module else None
                else:
                    cand = f"{module}.{alias.name}" if module else alias.name
                    full.append(cand)
                    target = cand if cand in self.modules else (self.resolve(module) if module else None)
                    info.aliases[alias.asname or alias.name] = cand
                if target:
                    targets.add(target)
            info.imports.append({"line": node.lineno, "where": where, "module": module or "." * node.level,
                                 "names": [a.name for a in node.names], "full": full, "targets": sorted(targets),
                                 "external": [] if targets or node.level else self._external(module)})
        for name in info.top_functions:
            info.aliases.setdefault(name, f"{info.name}.{name}")

    def graph(self, include_deferred: bool = True) -> dict[str, dict[str, list[int]]]:
        """모듈 → {import하는 저장소 모듈: [줄]}. include_deferred=False이면 함수 안·형 검사 전용 import를 뺀다."""
        out: dict[str, dict[str, list[int]]] = {name: {} for name in self.modules}
        for info in self.modules.values():
            for imp in info.imports:
                if not include_deferred and imp["where"] != "모듈 수준":
                    continue
                for target in imp["targets"]:
                    if target != info.name:
                        out[info.name].setdefault(target, []).append(imp["line"])
        return out

    def in_dirs(self, dirs) -> list[ModuleInfo]:
        return [m for m in self.modules.values() if m.rel.split("/")[0] in dirs]


# ---------------------------------------------------------------- 1절: 모듈 목록


def section_modules(repo: Repository) -> dict:
    packages: dict[str, dict] = {}
    modules = []
    for info in sorted(repo.modules.values(), key=lambda m: m.rel):
        row = {"module": info.name, "file": info.rel, "package": info.package, "lines": info.lines,
               "public_functions": len(info.public_functions), "public_classes": len(info.public_classes),
               "syntax_error": info.error}
        modules.append(row)
        pkg = packages.setdefault(info.package, {"package": info.package, "modules": 0, "lines": 0,
                                                 "public_functions": 0, "public_classes": 0})
        pkg["modules"] += 1
        pkg["lines"] += info.lines
        pkg["public_functions"] += row["public_functions"]
        pkg["public_classes"] += row["public_classes"]
    return {"packages": [packages[k] for k in sorted(packages)], "modules": modules}


# ---------------------------------------------------------------- 2절: import 그래프와 순환


def strongly_connected(graph: dict[str, dict]) -> list[list[str]]:
    """Tarjan 방식 강연결 요소."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    out: list[list[str]] = []
    counter = [0]

    def visit(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(graph.get(v, {})):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == v:
                    break
            out.append(sorted(comp))

    for v in sorted(graph):
        if v not in index:
            visit(v)
    return out


def _example_cycle(comp: list[str], graph: dict[str, dict]) -> list[str]:
    start, members = comp[0], set(comp)
    prev: dict[str, str | None] = {start: None}
    queue = [start]
    while queue:
        v = queue.pop(0)
        for w in sorted(graph.get(v, {})):
            if w == start:
                path = [v]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                return list(reversed(path)) + [start]
            if w in members and w not in prev:
                prev[w] = v
                queue.append(w)
    return comp


def _cycles(graph: dict[str, dict]) -> list[dict]:
    out = []
    for comp in strongly_connected(graph):
        if len(comp) > 1:
            out.append({"members": comp, "example": _example_cycle(comp, graph)})
    return out


def section_imports(repo: Repository) -> dict:
    full = repo.graph(include_deferred=True)
    eager = repo.graph(include_deferred=False)
    pkg_of = {name: info.package for name, info in repo.modules.items()}
    matrix: dict[str, dict[str, int]] = {}
    pkg_graph: dict[str, dict[str, list[int]]] = {}
    for src, targets in full.items():
        for dst in targets:
            a, b = pkg_of[src], pkg_of[dst]
            matrix.setdefault(a, {}).setdefault(b, 0)
            matrix[a][b] += 1
            pkg_graph.setdefault(a, {})
            pkg_graph.setdefault(b, {})
            if a != b:
                pkg_graph[a].setdefault(b, []).append(0)
    module_rows = []
    for info in sorted(repo.in_dirs(("herb_ai", "virtual_farm", "tools")), key=lambda m: m.rel):
        deps: dict[str, set[str]] = {}
        for imp in info.imports:
            for t in imp["targets"]:
                if t != info.name:
                    deps.setdefault(t, set()).add(imp["where"])
        module_rows.append({"module": info.name, "imports": [
            {"module": t, "where": sorted(w)} for t, w in sorted(deps.items())]})
    external: dict[str, set[str]] = {}
    for info in repo.modules.values():
        for imp in info.imports:
            for top in imp["external"]:
                external.setdefault(info.package, set()).add(top)
    return {
        "package_matrix": matrix,
        "packages": sorted(set(pkg_of.values())),
        "modules": module_rows,
        "external_by_package": {k: sorted(v) for k, v in sorted(external.items())},
        "cycles": _cycles(full),
        "import_time_cycles": _cycles(eager),
        "package_cycles": _cycles(pkg_graph),
        "edges": sum(len(v) for v in full.values()),
    }


# ---------------------------------------------------------------- 3절: 경계 규칙


def _strings(node: ast.AST | None):
    """문자열 상수만 담은 튜플·목록이면 그 값들(문자열 하나면 1개짜리 튜플), 아니면 None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return (node.value,)
    if isinstance(node, (ast.Tuple, ast.List)) and node.elts and all(
            isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
        return tuple(e.value for e in node.elts)
    return None


def _in_order(node: ast.AST) -> list[ast.AST]:
    return sorted((n for n in ast.walk(node) if hasattr(n, "lineno")),
                  key=lambda n: (n.lineno, n.col_offset))


def _extract(tree: ast.Module, kind: str, name: str, nth: int):
    if kind == "constant":
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
                value = _strings(node.value)
                return value if value and not isinstance(node.value, ast.Constant) else None
        return None
    func = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
    if func is None:
        return None
    found = []
    for node in _in_order(func):
        if kind == "for" and isinstance(node, ast.For):
            value = _strings(node.iter)
            if value and not isinstance(node.iter, ast.Constant):
                found.append(value)
        elif kind == "startswith" and isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "startswith" and node.args:
            value = _strings(node.args[0])
            if value:
                found.append(value)
        elif kind in ("in", "eq") and isinstance(node, ast.Compare) and len(node.ops) == 1:
            op_ok = isinstance(node.ops[0], ast.In) if kind == "in" else isinstance(node.ops[0], ast.Eq)
            value = _strings(node.comparators[0])
            if op_ok and value and not isinstance(node.comparators[0], ast.Constant):
                found.append(value)
        elif kind == "regex" and isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "compile" and node.args and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str):
            found.append(node.args[0].value)
    return found[nth] if len(found) > nth else None


def read_architecture_rules(root: Path) -> tuple[dict, dict]:
    """tests/test_architecture.py에서 규칙 값을 읽는다(실행하지 않는다). 못 읽은 값은 RULE_TABLE 기본값."""
    path = Path(root) / ARCH_TEST
    tree = None
    if path.is_file():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            tree = None
    rules, sources = {}, {}
    for key, (where, kind, name, nth, default) in RULE_TABLE.items():
        value = _extract(tree, kind, name, nth) if tree is not None else None
        if value is None:
            rules[key] = default
            sources[key] = f"도구 안 기본 표(출처: {ARCH_TEST}의 {where}. 파일에서 읽지 못함)"
        else:
            rules[key] = value
            sources[key] = f"{ARCH_TEST}의 {where}에서 읽음"
    return rules, sources


def _direct_violations(repo: Repository, files, prefixes) -> tuple[list[dict], str]:
    prefixes = tuple(prefixes)
    present = [rel for rel in files if rel in repo.by_rel]
    if not present:
        return [], "대상 없음"
    out = []
    for rel in files:
        info = repo.by_rel.get(rel)
        if info is None:
            out.append({"file": rel, "line": 0, "detail": "파일 없음(시험은 이 파일을 읽는다)"})
            continue
        for imp in info.imports:
            bad = sorted({m for m in imp["full"] if m.startswith(prefixes)})
            if bad:
                out.append({"file": rel, "line": imp["line"], "detail": f"{', '.join(bad)} import({imp['where']})"})
    return out, "점검함"


def import_closure(repo: Repository, rel: str, agent_prefixes) -> tuple[dict[str, str | None], dict[str, str]]:
    """한 파일이 import로 닿는 저장소 모듈(부모 패키지 __init__ 포함, 모듈 → 앞 모듈)과 바깥 모듈(이름 → 앞 모듈).

    tests/test_architecture.py의 `_import_closure`와 같은 방식이다. 함수 안 import도 센다.
    """
    agent_prefixes = tuple(agent_prefixes)
    start = repo.by_rel[rel].name
    prev: dict[str, str | None] = {start: None}
    outside: dict[str, str] = {}
    queue = [start]
    while queue:
        name = queue.pop(0)
        info = repo.modules[name]
        parts = info.name.split(".")
        parents = [".".join(parts[:i]) for i in range(1, len(parts))]
        for m in info.full_imports() + parents:
            if m in repo.modules:
                if m not in prev:
                    prev[m] = name
                    queue.append(m)
            elif m.split(".")[0] not in repo.top_names or m.startswith(agent_prefixes):
                outside.setdefault(m, name)
    return prev, outside


def _chain(prev: dict[str, str | None], end: str) -> str:
    path = [end]
    while prev.get(path[-1]) is not None:
        path.append(prev[path[-1]])
    return " → ".join(reversed(path))


def _closure_violations(repo: Repository, files, agent_prefixes, banned_dirs, banned_files) -> tuple[list[dict], str]:
    present = [rel for rel in files if rel in repo.by_rel]
    if not present:
        return [], "대상 없음"
    out = []
    for rel in files:
        if rel not in repo.by_rel:
            out.append({"file": rel, "line": 0, "detail": "파일 없음(시험은 이 파일을 읽는다)"})
            continue
        prev, outside = import_closure(repo, rel, agent_prefixes)
        banned: dict[str, str] = {}
        for name in prev:
            target = repo.modules[name]
            if target.rel.startswith(tuple(banned_dirs)):
                banned[name] = "LLM·에이전트 모듈"
            elif Path(target.rel).name in banned_files:
                banned[name] = f"금지 파일 {Path(target.rel).name}"
        # 경계를 넘는 첫 지점만 적는다(앞 모듈이 이미 금지 모듈이면 그 뒤는 같은 경계 넘음의 결과다)
        crossings = [(n, prev[n]) for n in sorted(banned) if prev[n] not in banned]
        crossings += [(n, via) for n, via in sorted(outside.items())
                      if n.startswith(tuple(agent_prefixes)) and via not in banned]
        grouped: dict[str, list[str]] = {}   # 경계를 넘는 곳(파일:줄) → 그 import로 닿는 금지 모듈
        for name, via in crossings:
            where = f"{repo.modules[via].rel}:{_import_line(repo.modules[via], name)}" if via else rel
            grouped.setdefault(where, []).append(name)
        for where, names in grouped.items():
            name = names[0]
            kinds = "·".join(sorted({banned.get(n, "바깥 모듈") for n in names}))
            chain = _chain(prev, name) if name in prev else f"{_chain(prev, outside[name])} → {name}"
            also = f", 같은 import로 닿는 모듈 {', '.join(names[1:])}" if names[1:] else ""
            out.append({"file": rel, "line": 0, "at": where,
                        "detail": f"{kinds}에 닿음: {chain} (경계를 넘는 곳 {where}{also}; 이 파일에서 닿는 금지 모듈 "
                                  f"모두 {len(banned)}개)"})
    return out, "점검함"


def _import_line(info: ModuleInfo, target: str) -> int:
    """info가 target을 import하는 첫 줄(부모 패키지로 암묵적으로 닿으면 0)."""
    for imp in info.imports:
        if target in imp["full"] or target in imp["targets"]:
            return imp["line"]
    return 0


def _rule(rule_id, title, test_name, source, targets, result, enforced=True) -> dict:
    violations, status = result
    return {"id": rule_id, "title": title, "test": test_name, "source": source, "targets": list(targets),
            "status": status, "enforced": enforced, "violations": violations}


def section_boundaries(repo: Repository) -> dict:
    rules, sources = read_architecture_rules(repo.root)
    agent = rules["agent_prefixes"]
    d_files = [f"herb_ai/stage_d/{n}.py" for n in rules["stage_d_deterministic"]]
    results = []

    def src(*keys):
        return "; ".join(f"{k}: {sources[k]}" for k in keys)

    results.append(_rule(
        "B1", "공용 결정론 모듈(지식·실현 가능성)은 LLM·에이전트·anthropic을 직접 import하지 않는다",
        f"{ARCH_TEST}::{_ARCH_CORE}", src("core_files", "core_prefixes"), rules["core_files"],
        _direct_violations(repo, rules["core_files"], rules["core_prefixes"])))
    results.append(_rule(
        "B2", "D 단계 결정론 모듈은 LLM·에이전트·anthropic을 직접 import하지 않는다",
        f"{ARCH_TEST}::test_stage_d_deterministic_modules_do_not_import_llm",
        src("stage_d_deterministic", "agent_prefixes"), d_files, _direct_violations(repo, d_files, agent)))
    results.append(_rule(
        "B3", "D 단계 결정론 모듈은 다른 모듈을 거쳐서도(전이) LLM·에이전트·anthropic과 pipeline·slots·cli에 닿지 않는다",
        f"{ARCH_TEST}::{_ARCH_D_TRANSITIVE}",
        src("stage_d_deterministic", "agent_prefixes", "closure_banned_dirs", "closure_banned_files"), d_files,
        _closure_violations(repo, d_files, agent, rules["closure_banned_dirs"], rules["closure_banned_files"])))

    # B4: stage_d 안에서 에이전트·LLM을 직접 import하는 파일은 허용 목록과 같아야 한다
    stage_d = sorted((m for m in repo.modules.values() if m.rel.startswith("herb_ai/stage_d/")), key=lambda m: m.rel)
    b4: list[dict] = []
    if stage_d:
        allowed = tuple(rules["stage_d_importers"])
        importers = {}
        for info in stage_d:
            lines = [imp["line"] for imp in info.imports
                     if any(m.startswith(tuple(rules["stage_d_importer_prefixes"])) for m in imp["full"])]
            if lines:
                importers[Path(info.rel).name] = (info.rel, lines)
            for imp in info.imports:
                bad = [m for m in imp["full"] if m.startswith(tuple(rules["stage_d_banned_prefixes"]))]
                if bad:
                    b4.append({"file": info.rel, "line": imp["line"],
                               "detail": f"{', '.join(sorted(set(bad)))} import"})
        for name, (rel, lines) in sorted(importers.items()):
            if name not in allowed:
                b4.append({"file": rel, "line": lines[0],
                           "detail": f"허용 목록 {list(allowed)} 밖에서 LLM·에이전트 import(줄 {lines})"})
        for name in allowed:
            if name not in importers:
                b4.append({"file": f"herb_ai/stage_d/{name}", "line": 0,
                           "detail": "허용된 파일이 LLM·에이전트를 import하지 않음(시험은 목록이 정확히 같기를 요구)"})
    results.append(_rule(
        "B4", "herb_ai/stage_d 안에서 LLM·에이전트를 직접 import하는 파일은 slots.py뿐이고 anthropic은 import하지 않는다",
        f"{ARCH_TEST}::{_ARCH_D_SLOTS}",
        src("stage_d_importers", "stage_d_importer_prefixes", "stage_d_banned_prefixes"), ["herb_ai/stage_d/*.py"],
        (b4, "점검함" if stage_d else "대상 없음")))

    # B5: herb_ai는 virtual_farm을 import하지 않는다(명세 D1)
    herb = sorted((m for m in repo.modules.values() if m.rel.startswith("herb_ai/")), key=lambda m: m.rel)
    b5 = [{"file": info.rel, "line": imp["line"], "detail": f"{', '.join(sorted(set(bad)))} import"}
          for info in herb for imp in info.imports
          for bad in [[m for m in imp["full"] if m.startswith(tuple(rules["herb_ai_forbidden"]))]] if bad]
    results.append(_rule(
        "B5", "herb_ai는 virtual_farm을 import하지 않는다(명세 D1)", f"{ARCH_TEST}::{_ARCH_BC}",
        src("herb_ai_forbidden"), ["herb_ai/**/*.py"], (b5, "점검함" if herb else "대상 없음")))
    results.append(_rule(
        "B6", "B·C 단계 결정론 모듈은 LLM·에이전트·anthropic을 직접 import하지 않는다",
        f"{ARCH_TEST}::{_ARCH_BC}", src("bc_files", "bc_prefixes"), rules["bc_files"],
        _direct_violations(repo, rules["bc_files"], rules["bc_prefixes"])))

    # B7: herb_ai 전체 동적 실행 문자 검사(시험과 같은 정규식으로 원문을 본다)
    try:
        pattern = re.compile(rules["dynamic_pattern"])
    except re.error:
        pattern = re.compile(RULE_TABLE["dynamic_pattern"][4])
    b7 = [{"file": info.rel, "line": i, "detail": f"'{m.group(0)}' | {line.strip()[:80]}"}
          for info in herb for i, line in enumerate(info.source_lines, 1) for m in [pattern.search(line)] if m]
    results.append(_rule(
        "B7", "herb_ai 원문에 동적 실행 문자열(eval(·exec(·subprocess·os.system·pickle.loads)이 없다",
        f"{ARCH_TEST}::{_ARCH_DYNAMIC}", src("dynamic_pattern"), ["herb_ai/**/*.py"],
        (b7, "점검함" if herb else "대상 없음")))

    # ---- 정보: 시험이 강제하지 않는 확장 점검(종료 코드에 넣지 않는다)
    abc_files = list(rules["core_files"]) + list(rules["bc_files"])
    results.append(_rule(
        "X1", "A·B·C 결정론 모듈의 전이 import(시험은 직접 import만 본다. 설계 E 5절은 직접·전이 모두 금지)",
        "없음(확장 점검)", "B1·B6 파일 목록에 B3과 같은 전이 닫힘 검사를 적용", abc_files,
        _closure_violations(repo, abc_files, agent, rules["closure_banned_dirs"], rules["closure_banned_files"]),
        enforced=False))
    vf = sorted((m for m in repo.modules.values() if m.rel.startswith("virtual_farm/")), key=lambda m: m.rel)
    x2 = [{"file": info.rel, "line": imp["line"], "detail": f"{t} import({imp['where']})"}
          for info in vf for imp in info.imports for t in imp["full"]
          if t.startswith("herb_ai") and not t.startswith(SPEC_VIRTUAL_FARM_ALLOWED)
          and t == imp["module"]]
    results.append(_rule(
        "X2", "virtual_farm은 herb_ai.core·herb_ai.domain·herb_ai.ports만 import한다(명세 D5, 시험 없음)",
        "없음(docs/ARCHITECTURE.md 8.3절 D5)", "도구 안 표(출처: docs/ARCHITECTURE.md 8.3절 D5)",
        ["virtual_farm/**/*.py"], (x2, "점검함" if vf else "대상 없음"), enforced=False))
    agents = sorted((m for m in repo.modules.values() if m.rel.startswith("herb_ai/agents/")), key=lambda m: m.rel)
    x3 = [{"file": info.rel, "line": imp["line"], "detail": f"{imp['module']} import({imp['where']})"}
          for info in agents for imp in info.imports
          if imp["module"].startswith("herb_ai") and not imp["module"].startswith(SPEC_AGENTS_ALLOWED)]
    results.append(_rule(
        "X3", "agents는 llm·knowledge·domain·core(와 자기 패키지)만 import한다(명세 D3 일부, 시험 없음)",
        "없음(docs/ARCHITECTURE.md 8.3절 D3)", "도구 안 표(출처: docs/ARCHITECTURE.md 8.3절 D3)",
        ["herb_ai/agents/**/*.py"], (x3, "점검함" if agents else "대상 없음"), enforced=False))
    x4 = []
    for info in herb:
        for imp in info.imports:
            for m in imp["full"]:
                if m == "jinja2" or m.startswith("jinja2.") or m == "string.Template":
                    x4.append({"file": info.rel, "line": imp["line"], "detail": f"{m} import"})
        format_scope = info.rel.startswith(SPEC_FORMAT_BANNED_DIRS) or Path(info.rel).name in SPEC_FORMAT_BANNED_NAMES
        for node in ast.walk(info.tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "Template" and _qualname(node.func, info.aliases) == "string.Template":
                    x4.append({"file": info.rel, "line": node.lineno, "detail": "string.Template 호출"})
                elif format_scope and node.func.attr in ("format", "format_map"):
                    x4.append({"file": info.rel, "line": node.lineno, "detail": f".{node.func.attr}( 호출"})
    results.append(_rule(
        "X4", "템플릿 엔진 금지: jinja2·string.Template(herb_ai 전체), .format(·format_map((llm·agents·reporting·"
        "slots.py)(명세 D6 확장 0.3.8, 시험 없음)", "없음(docs/ARCHITECTURE.md 0.3.8절·8.3절 D6)",
        "도구 안 표(출처: docs/ARCHITECTURE.md 0.3.8절·8.3절 D6)", ["herb_ai/**/*.py"],
        (x4, "점검함" if herb else "대상 없음"), enforced=False))
    enforced = sum(len(r["violations"]) for r in results if r["enforced"])
    informational = sum(len(r["violations"]) for r in results if not r["enforced"])
    return {"rules": results, "rule_values": {k: list(v) if isinstance(v, tuple) else v for k, v in rules.items()},
            "rule_sources": sources, "violations": enforced, "informational": informational}


# ---------------------------------------------------------------- 4절·5절: 호출 위치


def _qualname(func: ast.AST, aliases: dict[str, str]) -> str | None:
    """호출 대상 식을 import 별칭으로 풀어 점 경로로. 풀 수 없으면 None."""
    attrs = []
    node = func
    while isinstance(node, ast.Attribute):
        attrs.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name) and node.id in aliases:
        return ".".join([aliases[node.id], *reversed(attrs)])
    return None


def _calls(tree: ast.AST):
    """(호출 노드, 둘러싼 함수 이름) 목록."""
    out = []

    def visit(node: ast.AST, func: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = func
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = child.name if func == MODULE_LEVEL else f"{func}.{child.name}"
            if isinstance(child, ast.Call):
                out.append((child, func))
            visit(child, name)

    visit(tree, MODULE_LEVEL)
    return out


def section_llm(repo: Repository) -> dict:
    importers = []
    for info in sorted(repo.in_dirs(CALL_SCAN_DIRS), key=lambda m: m.rel):
        rows = [{"module": imp["module"], "line": imp["line"], "where": imp["where"]} for imp in info.imports
                if any(m.startswith(("herb_ai.llm", "herb_ai.agents")) for m in imp["full"])
                and not info.name.startswith(("herb_ai.llm", "herb_ai.agents"))]
        if rows:
            importers.append({"file": info.rel, "imports": rows})
    inside = sorted(info.rel for info in repo.modules.values()
                    if info.name.startswith(("herb_ai.llm", "herb_ai.agents")))
    agent_funcs = {}
    for info in repo.modules.values():
        if info.name.startswith("herb_ai.agents."):
            for name in info.public_functions:
                agent_funcs[f"{info.name}.{name}"] = f"{info.rel}:{info.top_functions[name]}"
    calls, structured, test_calls = [], [], 0
    for info in sorted(repo.modules.values(), key=lambda m: m.rel):
        is_test = info.rel.startswith("tests/")
        for node, func in info.calls:
            q = _qualname(node.func, info.aliases)
            if q in agent_funcs:
                if is_test:
                    test_calls += 1
                elif info.rel.split("/")[0] in CALL_SCAN_DIRS:
                    calls.append({"file": info.rel, "line": node.lineno, "function": func, "calls": q})
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "structured" and not is_test \
                    and info.rel.split("/")[0] in CALL_SCAN_DIRS:
                structured.append({"file": info.rel, "line": node.lineno, "function": func,
                                   "expr": ast.unparse(node.func)[:60]})
    return {"importers": importers, "llm_agent_package_files": inside,
            "agent_functions": [{"name": k, "defined": v} for k, v in sorted(agent_funcs.items())],
            "agent_calls": calls, "structured_calls": structured, "agent_calls_in_tests": test_calls}


def _dangerous_name(node: ast.Call, info: ModuleInfo) -> tuple[str, str] | None:
    func = node.func
    if isinstance(func, ast.Name) and func.id in DANGEROUS_BUILTINS and func.id not in info.aliases:
        return func.id, DANGEROUS_BUILTINS[func.id]
    q = _qualname(func, info.aliases)
    if q:
        if q.startswith(("os.exec", "os.spawn")):
            return q, "현재 프로세스를 다른 프로그램으로 바꾸거나 새로 실행"
        for prefix, reason in DANGEROUS_QUALIFIED.items():
            if q == prefix or q.startswith(prefix + "."):
                return q, reason
        if q in ("builtins.eval", "builtins.exec", "builtins.compile", "builtins.__import__"):
            return q, DANGEROUS_BUILTINS[q.split(".")[1]]
    if isinstance(func, ast.Attribute) and func.attr in DANGEROUS_ATTRS:
        return f"<객체>.{func.attr}", DANGEROUS_ATTRS[func.attr]
    return None


def _allowed(rel: str, name: str, func: str) -> str | None:
    for file, prefix, funcs, reason in ALLOWED_DANGEROUS:
        if rel == file and (name == prefix or name.startswith(prefix + ".")) and (funcs is None or func in funcs):
            return reason
    return None


def section_dangerous(repo: Repository) -> dict:
    rows = []
    for info in sorted(repo.modules.values(), key=lambda m: m.rel):
        for imp in info.imports:
            for m in imp["full"]:
                if m in DANGEROUS_IMPORTS or (m.split(".")[0] in DANGEROUS_IMPORTS and m == imp["module"]):
                    func = MODULE_LEVEL if imp["where"] == "모듈 수준" else "함수 안"
                    rows.append({"file": info.rel, "line": imp["line"], "kind": "import", "name": m,
                                 "function": func, "reason": "위험 호출을 담는 모듈 import",
                                 "allowed_reason": _allowed(info.rel, m, func)})
        for node, func in info.calls:
            hit = _dangerous_name(node, info)
            if hit:
                name, reason = hit
                rows.append({"file": info.rel, "line": node.lineno, "kind": "호출", "name": name, "function": func,
                             "reason": reason, "allowed_reason": _allowed(info.rel, name, func)})
    return {"rows": rows, "total": len(rows), "unallowed": sum(1 for r in rows if not r["allowed_reason"]),
            "allowlist": [{"file": f, "name": n, "functions": list(fs) if fs else None, "reason": r}
                          for f, n, fs, r in ALLOWED_DANGEROUS]}


# ---------------------------------------------------------------- 6절: 작물명·성분명 하드코딩 후보

TERM_KEYS = {   # JSON 키 → 이름 종류
    "species": "학명", "reference_species": "학명", "other_species": "학명", "genus": "속명",
    "display_name": "작물 표시 이름", "cultivar": "품종", "cultivars": "품종", "candidate_cultivars": "품종",
    "crop_profile_id": "작물 프로파일 ID", "compound_id": "성분 ID", "ko_name": "성분 이름(한국어)",
    "exception_chemotypes": "화학형 이름", "target_compounds": "성분 ID",
}
NAME_DICT_KEYS = ("known_cultivar_chemotypes",)   # 키와 값이 모두 이름인 사전


def _json_strings(value, path=()):
    if isinstance(value, dict):
        for k, v in value.items():
            if any(p in NAME_DICT_KEYS for p in path):
                yield path + (k,), k
            yield from _json_strings(v, path + (k,))
    elif isinstance(value, list):
        for v in value:
            yield from _json_strings(v, path)
    elif isinstance(value, str):
        yield path, value


def _term_kind(path: tuple) -> str | None:
    if not path:
        return None
    if any(p in NAME_DICT_KEYS for p in path):
        return "품종·화학형"
    if tuple(path[-2:]) == ("search_terms", "crop"):
        return "작물 검색어"
    if path[-1] in ("id", "names") and len(path) >= 2 and "compound" in str(path[-2]):
        return "성분 ID" if path[-1] == "id" else "성분 이름"
    return TERM_KEYS.get(path[-1])


def _has_hangul(text: str) -> bool:
    return bool(re.search(r"[가-힣]", text))


def _term_ok(term: str) -> bool:
    if term in GENERIC_TERMS:
        return False
    if _has_hangul(term):
        return len(term) >= MIN_HANGUL_TERM
    return len(re.sub(r"[^A-Za-z]", "", term)) >= MIN_LATIN_TERM


def collect_terms(root: Path) -> dict[str, dict]:
    """herb_ai/knowledge/crops·criteria·templates JSON에서 작물 학명·품종·성분 이름을 모은다."""
    terms: dict[str, dict] = {}

    def add(term: str, kind: str, source: str) -> None:
        term = term.strip()
        if not term or not _term_ok(term):
            return
        entry = terms.setdefault(term.lower(), {"term": term, "kinds": set(), "sources": set()})
        entry["kinds"].add(kind)
        entry["sources"].add(source)

    for sub in DATA_SUBDIRS:
        for path in sorted((Path(root) / sub).glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            rel = path.relative_to(root).as_posix()
            for key_path, value in _json_strings(data):
                kind = _term_kind(key_path)
                if not kind:
                    continue
                source = f"{rel}:{'.'.join(str(k) for k in key_path)}"
                add(value, kind, source)
                if kind == "학명":
                    for word in value.split():
                        if re.fullmatch(r"[A-Za-z][A-Za-z\-]+", word):
                            add(word, "학명 일부", source)
                elif kind == "작물 표시 이름":
                    for word in re.findall(r"[A-Za-z][A-Za-z\-']+|[가-힣]+", value):
                        if not _has_hangul(word):
                            add(word, "작물 표시 이름 일부", source)
                        elif len(word) >= MIN_HANGUL_HEAD_SOURCE:
                            add(word, "작물 표시 이름 일부", source)
                            for i in range(1, len(word) - MIN_HANGUL_TERM + 1):
                                add(word[i:], "작물 표시 이름 뒷부분(머리 명사 후보)", source)
    return terms


def _term_pattern(terms: dict[str, dict]) -> re.Pattern | None:
    pieces = []
    for entry in sorted(terms.values(), key=lambda e: len(e["term"]), reverse=True):
        t = entry["term"]
        left = "(?<![A-Za-z])" if re.match(r"[A-Za-z]", t) else ""
        right = "(?![A-Za-z])" if re.search(r"[A-Za-z]$", t) else ""
        pieces.append(f"{left}{re.escape(t)}{right}")
    return re.compile("|".join(pieces), re.IGNORECASE) if pieces else None


def section_hardcoding(repo: Repository) -> dict:
    terms = collect_terms(repo.root)
    pattern = _term_pattern(terms)
    hits: list[dict] = []
    seen = set()

    def record(info: ModuleInfo, line: int, category: str, text: str) -> None:
        for m in pattern.finditer(text):
            entry = terms[m.group(0).lower()]
            at = line + text[:m.start()].count("\n")
            key = (info.rel, at, category, entry["term"])
            if key in seen:
                continue
            seen.add(key)
            hits.append({"file": info.rel, "line": at, "category": category, "term": m.group(0),
                         "kinds": sorted(entry["kinds"]), "excerpt": info.line_text(at)[:100]})

    files = [m for m in repo.modules.values() if m.rel.startswith("herb_ai/") and not m.rel.startswith(DATA_SUBDIRS)]
    if pattern is not None:
        for info in sorted(files, key=lambda m: m.rel):
            for line, text in sorted(info.comments.items()):
                record(info, line, "주석", text)
            for line, text in info.strings:
                record(info, line, "docstring" if info.in_docstring(line) else "문자열 상수", text)
            for line, text in info.names:
                record(info, line, "식별자", text)
    hits.sort(key=lambda h: (h["file"], h["line"], h["category"]))
    return {
        "terms": [{"term": e["term"], "kinds": sorted(e["kinds"]), "sources": sorted(e["sources"])}
                  for e in sorted(terms.values(), key=lambda e: e["term"].lower())],
        "excluded_generic": GENERIC_TERMS,
        "scanned_files": len(files),
        "candidates": [h for h in hits if h["category"] != "docstring"],
        "docstring_hits": [h for h in hits if h["category"] == "docstring"],
    }


# ---------------------------------------------------------------- 7절: 예시값 표시(휴리스틱)


def _number(node: ast.AST):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _number(node.operand)
        if v is not None:
            return -v if isinstance(node.op, ast.USub) else v
    return None


def _numbers(node: ast.AST) -> list | None:
    if isinstance(node, (ast.Tuple, ast.List)) and node.elts:
        values = [_number(e) for e in node.elts]
        return values if all(v is not None for v in values) else None
    v = _number(node)
    return None if v is None else [v]


def _marked(info: ModuleInfo, first: int, last: int) -> bool:
    return any(w in info.comments.get(i, "") for i in range(max(first, 1), last + 1) for w in MARK_WORDS)


def section_examples(repo: Repository) -> dict:
    rows = []
    for info in sorted(repo.in_dirs(EXAMPLE_SCAN_DIRS), key=lambda m: m.rel):
        module_doc = ast.get_docstring(info.tree) or ""
        module_mark = any(w in module_doc for w in MARK_WORDS)
        for node in info.tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                name, value = node.targets[0].id, node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
                name, value = node.target.id, node.value
            else:
                continue
            values = _numbers(value)
            if not CONSTANT_NAME_RE.match(name) or values is None or all(v in TRIVIAL_NUMBERS for v in values):
                continue
            if not _marked(info, node.lineno - MARK_LOOKBACK_LINES, node.end_lineno or node.lineno):
                rows.append({"file": info.rel, "line": node.lineno, "kind": "모듈 상수", "name": name,
                             "value": ast.unparse(value)[:60], "module_docstring_mark": module_mark})
        for node in ast.walk(info.tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            doc = ast.get_docstring(node) or ""
            if any(w in doc for w in MARK_WORDS):
                continue
            args = node.args
            positional = args.posonlyargs + args.args
            pairs = list(zip(positional[len(positional) - len(args.defaults):], args.defaults))
            pairs += [(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is not None]
            for arg, default in pairs:
                values = _numbers(default)
                if values is None or all(v in TRIVIAL_NUMBERS for v in values):
                    continue
                if not _marked(info, node.lineno - MARK_LOOKBACK_LINES, default.end_lineno or default.lineno):
                    rows.append({"file": info.rel, "line": default.lineno, "kind": "함수 기본값",
                                 "name": f"{node.name}({arg.arg})", "value": ast.unparse(default)[:60],
                                 "module_docstring_mark": module_mark})
    return {"rows": rows, "count": len(rows), "mark_words": list(MARK_WORDS)}


# ---------------------------------------------------------------- 8절: 시험 대응


def section_tests(repo: Repository) -> dict:
    product = {name for name, info in repo.modules.items() if info.rel.split("/")[0] in PRODUCT_DIRS}
    test_files = sorted((m for m in repo.modules.values()
                         if m.rel.startswith("tests/") and Path(m.rel).name.startswith("test_")), key=lambda m: m.rel)
    graph = repo.graph(include_deferred=True)
    rows, direct = [], set()
    for info in test_files:
        targets = sorted({t for imp in info.imports for t in imp["targets"] if t in product})
        others = sorted({t for imp in info.imports for t in imp["targets"] if t not in product and t != info.name})
        direct |= set(targets)
        rows.append({"file": info.rel, "imports": targets, "other_repo_imports": others})
    reached: set[str] = set()
    queue = [m.name for m in repo.modules.values() if m.rel.startswith("tests/")]
    while queue:
        name = queue.pop()
        if name in reached:
            continue
        reached.add(name)
        parts = name.split(".")
        queue.extend(".".join(parts[:i]) for i in range(1, len(parts)) if ".".join(parts[:i]) in repo.modules)
        queue.extend(graph.get(name, {}))
    nonempty = sorted(n for n in product if not repo.modules[n].is_empty)
    return {
        "test_files": rows,
        "not_directly_imported": [{"module": n, "file": repo.modules[n].rel, "lines": repo.modules[n].lines}
                                  for n in nonempty if n not in direct],
        "not_reached": [{"module": n, "file": repo.modules[n].rel, "lines": repo.modules[n].lines}
                        for n in nonempty if n not in reached],
        "empty_modules_skipped": sorted(n for n in product if repo.modules[n].is_empty),
    }


# ---------------------------------------------------------------- 9절: 할 일 표시


def section_tasks(repo: Repository) -> dict:
    rows = []
    for info in sorted(repo.modules.values(), key=lambda m: m.rel):
        found = [(line, "주석", text) for line, text in info.comments.items()]
        found += [(line, "docstring", text) for line, text in info.strings if info.in_docstring(line)]
        for line, where, text in sorted(found):
            for m in TASK_MARK_RE.finditer(text):
                at = line + text[:m.start()].count("\n")
                rows.append({"file": info.rel, "line": at, "mark": m.group(1), "where": where,
                             "text": info.line_text(at)[:100]})
    return {"rows": rows, "count": len(rows)}


# ---------------------------------------------------------------- 보고서


def _cell(value) -> str:
    text = str(value) if value is not None else ""
    return text.replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list], limit: int = MARKDOWN_ROW_LIMIT) -> list[str]:
    if not rows:
        return ["(없음)", ""]
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows[:limit]]
    if len(rows) > limit:
        out.append(f"\n… 외 {len(rows) - limit}행(전체는 --json 출력에 있다. 표 행 수 상한 {limit}은 예시값)")
    return out + [""]


def _git_head(root: Path) -> str:
    """.git 파일을 읽어 브랜치와 커밋을 구한다(git 명령은 실행하지 않는다)."""
    git = Path(root) / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return "알 수 없음"
    if not head.startswith("ref: "):
        return f"분리된 HEAD {head[:7]}"
    ref = head[5:]
    commit = None
    try:
        commit = (git / ref).read_text(encoding="utf-8").strip()
    except OSError:
        try:
            for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
                if line.endswith(" " + ref):
                    commit = line.split()[0]
        except OSError:
            pass
    branch = ref.removeprefix("refs/heads/")
    return f"브랜치 {branch}, 커밋 {commit[:7] if commit else '알 수 없음'}. 보고서는 작업 트리의 현재 파일을 읽으므로 커밋하지 않은 변경도 들어간다"


def build_report(root: Path | str = ROOT) -> tuple[str, dict]:
    """보고서(마크다운)와 같은 내용의 자료(JSON으로 쓸 사전)를 만든다. 점검 대상은 읽기만 한다."""
    repo = Repository(Path(root))
    data = {
        "root": str(repo.root),
        "head": _git_head(repo.root),
        "modules": section_modules(repo),
        "imports": section_imports(repo),
        "boundaries": section_boundaries(repo),
        "llm_agents": section_llm(repo),
        "dangerous": section_dangerous(repo),
        "hardcoding": section_hardcoding(repo),
        "examples": section_examples(repo),
        "tests": section_tests(repo),
        "tasks": section_tasks(repo),
    }
    imports, bounds = data["imports"], data["boundaries"]
    data["summary"] = {
        "modules": len(repo.modules),
        "lines": sum(m.lines for m in repo.modules.values()),
        "syntax_errors": sum(1 for m in repo.modules.values() if m.error),
        "boundary_violations": bounds["violations"],
        "boundary_informational": bounds["informational"],
        "cycles": len(imports["cycles"]),
        "import_time_cycles": len(imports["import_time_cycles"]),
        "package_cycles": len(imports["package_cycles"]),
        "dangerous_total": data["dangerous"]["total"],
        "dangerous_unallowed": data["dangerous"]["unallowed"],
        "hardcoding_candidates": len(data["hardcoding"]["candidates"]),
        "hardcoding_docstring": len(data["hardcoding"]["docstring_hits"]),
        "example_unmarked": data["examples"]["count"],
        "not_directly_tested": len(data["tests"]["not_directly_imported"]),
        "not_reached_by_tests": len(data["tests"]["not_reached"]),
        "task_marks": data["tasks"]["count"],
    }
    s = data["summary"]
    data["summary"]["strict_failures"] = s["boundary_violations"] + s["cycles"] + s["dangerous_unallowed"] \
        + s["syntax_errors"]
    return render_markdown(data), data


def render_markdown(data: dict) -> str:
    t = SECTION_TITLES
    out = ["# 코드 구성 점검 보고서", "",
           f"- 저장소: `{data['root']}` ({data['head']})",
           "- 만든 도구: `tools/inspect_code.py`(정적 분석. 점검 대상 코드를 import하거나 실행하지 않는다)",
           "- 휴리스틱 기준(길이·줄 수·표 행 수)은 예시값이다. 결과는 점검 보조 자료이며 연구원 검토를 대신하지 않는다.", ""]

    # 1
    mods = data["modules"]
    out += [f"## {t[0]}", "", "공개 함수·클래스는 모듈 최상위에서 이름이 밑줄로 시작하지 않는 것만 센다.", "",
            "### 패키지", ""]
    out += _table(["패키지", "모듈 수", "줄 수", "공개 함수", "공개 클래스"],
                  [[p["package"], p["modules"], p["lines"], p["public_functions"], p["public_classes"]]
                   for p in mods["packages"]])
    out += ["### 모듈", ""]
    out += _table(["모듈", "파일", "줄 수", "공개 함수", "공개 클래스", "비고"],
                  [[m["module"], m["file"], m["lines"], m["public_functions"], m["public_classes"],
                    m["syntax_error"] or ""] for m in mods["modules"]])

    # 2
    imp = data["imports"]
    pkgs = imp["packages"]
    cols = [p for p in pkgs if any(imp["package_matrix"].get(r, {}).get(p) for r in pkgs)]
    out += [f"## {t[1]}", "",
            f"저장소 안 모듈 사이 import 간선 {imp['edges']}개(함수 안 지연 import 포함). 아래 표는 행 패키지가 열 패키지의 "
            "모듈을 import하는 (모듈, 모듈) 쌍의 수다. 대각선은 같은 패키지 안 import다.", "", "### 패키지 단위 의존 표(행 → 열)", ""]
    out += _table(["행 → 열"] + cols,
                  [[r] + [imp["package_matrix"].get(r, {}).get(c, "") or "·" for c in cols] for r in pkgs])
    out += ["### 모듈 단위 목록(herb_ai·virtual_farm·tools)", "",
            "시험 모듈의 import는 8절에 있다. '(함수 안)'은 함수 안 지연 import, '(형 검사 전용)'은 TYPE_CHECKING 블록이다.", ""]
    rows = []
    for m in imp["modules"]:
        deps = []
        for d in m["imports"]:
            mark = "" if d["where"] == ["모듈 수준"] else "(" + "·".join(w for w in d["where"] if w != "모듈 수준") + ")"
            deps.append(d["module"] + mark)
        rows.append([m["module"], len(deps), ", ".join(deps)])
    out += _table(["모듈", "수", "import하는 저장소 모듈"], rows)
    out += ["### 바깥 패키지 import(패키지별 최상위 이름)", ""]
    out += _table(["패키지", "바깥 모듈"], [[k, ", ".join(v)] for k, v in imp["external_by_package"].items()])
    out += ["### 순환 import", ""]
    for label, key in (("모듈 순환(함수 안 import 포함)", "cycles"), ("import 시점 순환(모듈 수준 import만)", "import_time_cycles"),
                       ("패키지 순환(정보)", "package_cycles")):
        cyc = imp[key]
        out.append(f"- {label}: {len(cyc)}개")
        out += [f"  - {' → '.join(c['example'])} (구성원 {len(c['members'])}개: {', '.join(c['members'])})" for c in cyc]
    out.append("")

    # 3
    b = data["boundaries"]
    out += [f"## {t[2]}", "",
            f"규칙 값은 `{ARCH_TEST}`를 구문 트리로 읽어 가져온다(시험 파일을 실행하지 않는다). 읽지 못한 값은 도구 안 기본 표를 "
            "쓰고 아래 '값 출처'에 적는다. B 규칙은 시험이 강제하는 규칙(종료 코드에 넣는다), X 규칙은 명세에만 있거나 "
            "시험 범위를 넓힌 확장 점검(정보, 종료 코드에 넣지 않는다)이다. 이 도구는 `from X import y`와 상대 import를 "
            "X.y로도 세므로 시험보다 넓게 잡을 수 있다.", ""]
    out += _table(["규칙", "내용", "시험", "상태", "위반"],
                  [[r["id"], r["title"], r["test"], r["status"], len(r["violations"])] for r in b["rules"]])
    for r in b["rules"]:
        out += [f"### {r['id']} {r['title']}", "", f"- 값 출처: {r['source']}",
                f"- 대상: {', '.join(r['targets'])}", f"- 상태: {r['status']}, 위반 {len(r['violations'])}건"
                + ("" if r["enforced"] else "(정보)"), ""]
        if r["violations"]:
            out += _table(["파일", "줄", "내용"], [[v["file"], v["line"] or "", v["detail"]] for v in r["violations"]])

    # 4
    llm = data["llm_agents"]
    out += [f"## {t[3]}", "",
            "범위: herb_ai·virtual_farm·tools(시험 파일은 수만 센다). herb_ai/llm·herb_ai/agents 패키지 안 파일은 "
            "'LLM·에이전트 패키지 파일'로 따로 적는다.", "", "### herb_ai.llm·herb_ai.agents를 import하는 모듈(두 패키지 밖)", ""]
    out += _table(["파일", "import(줄, 위치)"],
                  [[r["file"], "; ".join(f"{i['module']}({i['line']}줄, {i['where']})" for i in r["imports"])]
                   for r in llm["importers"]])
    out += [f"- LLM·에이전트 패키지 파일: {', '.join(llm['llm_agent_package_files']) or '없음'}", "",
            "### 에이전트 함수(herb_ai/agents의 공개 최상위 함수)", ""]
    out += _table(["함수", "정의 위치"], [[f["name"], f["defined"]] for f in llm["agent_functions"]])
    out += ["### 에이전트 함수를 부르는 곳", ""]
    out += _table(["위치", "둘러싼 함수", "부르는 함수"],
                  [[f"{c['file']}:{c['line']}", c["function"], c["calls"]] for c in llm["agent_calls"]])
    out += [f"- 시험 파일 안 에이전트 함수 호출: {llm['agent_calls_in_tests']}곳", "",
            "### LLM 클라이언트 `.structured(` 호출", ""]
    out += _table(["위치", "둘러싼 함수", "식"],
                  [[f"{c['file']}:{c['line']}", c["function"], c["expr"]] for c in llm["structured_calls"]])

    # 5
    dang = data["dangerous"]
    out += [f"## {t[4]}", "",
            "범위: herb_ai·virtual_farm·tools·tests. eval·exec·compile·__import__(내장 함수 호출), os.system·os.popen·"
            "os.exec*·subprocess·pickle.loads/load·marshal.loads·importlib·runpy(별칭을 풀어 본다), 로더 exec_module, "
            "그리고 그런 모듈의 import. 메서드 이름만 같은 호출(예: obj.eval)은 세지 않는다.", ""]
    out += _table(["위치", "종류", "이름", "둘러싼 함수", "이유", "허용"],
                  [[f"{r['file']}:{r['line']}", r["kind"], r["name"], r["function"], r["reason"],
                    "허용 목록" if r["allowed_reason"] else "**허용 목록 밖**"] for r in dang["rows"]])
    out += ["### 허용 목록(도구 안 표)", ""]
    out += _table(["파일", "이름", "허용 위치", "이유"],
                  [[a["file"], a["name"], ", ".join(a["functions"]) if a["functions"] else "파일 전체", a["reason"]]
                   for a in dang["allowlist"]])

    # 6
    hc = data["hardcoding"]
    out += [f"## {t[5]}", "",
            f"herb_ai/knowledge/crops·criteria·templates의 JSON에서 이름 {len(hc['terms'])}개를 모아 herb_ai/**/*.py "
            f"{hc['scanned_files']}개 파일의 주석·문자열 상수·식별자와 대조했다(데이터 폴더는 제외). 라틴 문자 이름은 앞뒤가 "
            f"영문자가 아닐 때만, 한글 이름은 부분 일치로 찾는다. 최소 길이(라틴 {MIN_LATIN_TERM}자, 한글 "
            f"{MIN_HANGUL_TERM}자)와 표시 이름 뒷부분 규칙은 예시값 휴리스틱이다. 일반 명사로 뺀 낱말: "
            + ", ".join(f"{k}({v})" for k, v in hc["excluded_generic"].items()) + ".", "",
            "### 하드코딩 후보(주석·문자열 상수·식별자)", ""]
    out += _table(["위치", "분류", "일치", "이름 종류", "줄"],
                  [[f"{h['file']}:{h['line']}", h["category"], h["term"], ", ".join(h["kinds"]), h["excerpt"]]
                   for h in hc["candidates"]])
    out += ["### docstring 안 일치(예시 설명일 수 있어 따로 표시, 후보 수에 넣지 않음)", ""]
    out += _table(["위치", "일치", "이름 종류", "줄"],
                  [[f"{h['file']}:{h['line']}", h["term"], ", ".join(h["kinds"]), h["excerpt"]]
                   for h in hc["docstring_hits"]])
    out += ["### 대조한 이름", ""]
    out += _table(["이름", "종류", "출처(파일:키)"],
                  [[x["term"], ", ".join(x["kinds"]), "; ".join(x["sources"][:3])
                    + (f" 외 {len(x['sources']) - 3}곳" if len(x["sources"]) > 3 else "")] for x in hc["terms"]])

    # 7
    ex = data["examples"]
    out += [f"## {t[6]}", "",
            "정보 표시이며 실패가 아니다. 모듈 수준 대문자 숫자 상수와 함수 기본값 숫자 가운데, 같은 줄이나 위 "
            f"{MARK_LOOKBACK_LINES}줄의 주석(함수 기본값은 함수 docstring도)에 "
            + "·".join(f"'{w}'" for w in MARK_WORDS)
            + f"가 없는 것을 적는다. {', '.join(str(v) for v in TRIVIAL_NUMBERS)}만으로 된 값은 뺀다. 줄 수·제외 숫자는 "
            "예시값이다. '모듈 docstring 표시'는 모듈 docstring이 수치 전체를 예시값이라고 적었는지다.", ""]
    out += _table(["위치", "종류", "이름", "값", "모듈 docstring 표시"],
                  [[f"{r['file']}:{r['line']}", r["kind"], r["name"], r["value"],
                    "있음" if r["module_docstring_mark"] else "없음"] for r in ex["rows"]])

    # 8
    tst = data["tests"]
    out += [f"## {t[7]}", "", "### 시험 파일이 import하는 herb_ai·virtual_farm 모듈", ""]
    out += _table(["시험 파일", "수", "모듈", "다른 저장소 모듈"],
                  [[r["file"], len(r["imports"]), ", ".join(r["imports"]), ", ".join(r["other_repo_imports"])]
                   for r in tst["test_files"]])
    out += ["### 시험 파일이 하나도 직접 import하지 않는 모듈", "",
            "빈 __init__ 모듈은 뺐다: " + (", ".join(tst["empty_modules_skipped"]) or "없음") + ".", ""]
    out += _table(["모듈", "파일", "줄 수"], [[r["module"], r["file"], r["lines"]] for r in tst["not_directly_imported"]])
    out += ["### 시험에서 import 사슬로도 닿지 않는 모듈(전이 닫힘 밖)", ""]
    out += _table(["모듈", "파일", "줄 수"], [[r["module"], r["file"], r["lines"]] for r in tst["not_reached"]])

    # 9
    tasks = data["tasks"]
    out += [f"## {t[8]}", "", "범위: 점검한 모든 Python 파일의 주석과 docstring(문자열 상수는 보지 않는다).", ""]
    out += _table(["위치", "표시", "자리", "줄"],
                  [[f"{r['file']}:{r['line']}", r["mark"], r["where"], r["text"]] for r in tasks["rows"]])

    # 10
    s = data["summary"]
    out += [f"## {t[9]}", ""]
    out += _table(["항목", "수", "--strict 실패 조건"], [
        ["점검한 모듈(파일)", s["modules"], ""],
        ["전체 줄 수", s["lines"], ""],
        ["구문 오류 파일", s["syntax_errors"], "예"],
        ["경계 위반(B 규칙, 시험이 강제)", s["boundary_violations"], "예"],
        ["확장 점검 지적(X 규칙, 정보)", s["boundary_informational"], "아니오"],
        ["순환 import(모듈, 함수 안 import 포함)", s["cycles"], "예"],
        ["import 시점 순환(모듈 수준만)", s["import_time_cycles"], "아니오(위 항목에 포함)"],
        ["패키지 순환(정보)", s["package_cycles"], "아니오"],
        ["위험 호출·import 전체", s["dangerous_total"], ""],
        ["위험 호출·import(허용 목록 밖)", s["dangerous_unallowed"], "예"],
        ["작물명·성분명 하드코딩 후보", s["hardcoding_candidates"], "아니오"],
        ["docstring 안 일치(따로 표시)", s["hardcoding_docstring"], "아니오"],
        ["예시값 표시 없는 숫자(정보)", s["example_unmarked"], "아니오"],
        ["시험이 직접 import하지 않는 모듈", s["not_directly_tested"], "아니오"],
        ["시험에서 닿지 않는 모듈", s["not_reached_by_tests"], "아니오"],
        ["TODO·FIXME·XXX", s["task_marks"], "아니오"],
    ])
    out.append(f"--strict 판정: {'실패(종료 코드 1)' if s['strict_failures'] else '통과(종료 코드 0)'}")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="코드 구성 자동 점검(정적 분석, 점검 대상을 실행하지 않는다)")
    parser.add_argument("--out", help="마크다운 보고서를 쓸 파일(없으면 표준 출력)")
    parser.add_argument("--json", help="같은 내용을 JSON으로 쓸 파일")
    parser.add_argument("--strict", action="store_true",
                        help="경계 위반·순환·허용 목록 밖 위험 호출·구문 오류가 있으면 종료 코드 1")
    parser.add_argument("--root", default=str(ROOT), help="점검할 저장소 루트(기본: 이 도구가 든 저장소)")
    args = parser.parse_args(argv)
    markdown, data = build_report(Path(args.root))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(markdown, encoding="utf-8")
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(data, ensure_ascii=False, indent=1, default=sorted), encoding="utf-8")
    if args.out:
        s = data["summary"]
        print(f"보고서: {args.out}" + (f", JSON: {args.json}" if args.json else ""))
        print(f"경계 위반 {s['boundary_violations']}건, 순환 {s['cycles']}개, 위험 호출 {s['dangerous_total']}건"
              f"(허용 목록 밖 {s['dangerous_unallowed']}건), 하드코딩 후보 {s['hardcoding_candidates']}건")
    else:
        sys.stdout.write(markdown)
    return 1 if args.strict and data["summary"]["strict_failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
