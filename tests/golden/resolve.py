"""해석 지도(간결화 계획 4.1-7, SP-01b): 옮기기만 하는 조각에서 앞 커밋과 이 조각의 출력을 비교한다.

    python -m tests.golden resolve --out <파일> [--module 모듈 ...] [--compare <앞 커밋 출력>]

- `classes`: StageA·StageB·StageC·StageD·RunScope·CRunScope·DRunScope에서 공개·비공개 이름(`dir(클래스)`)마다 MRO로
  찾은 정의 위치(`owner`, 정의한 클래스의 "모듈.클래스")와 그 정의의 AST 해시. 함수는 docstring을 뺀 `ast.dump`
  (줄 번호 없음)의 sha256, 클래스 본문의 값 정의(대입)는 그 문장의 `ast.dump`다. `object`에서 온 이름과 파이썬이
  클래스마다 만드는 이름(`__module__`, `__dict__`, `__firstlineno__` 등)은 뺀다. 소스에서 정의를 찾지 못한 이름은
  `"kind": "dynamic"`이다.
- `modules`: 지정한 모듈(기본: herb_ai, virtual_farm의 모든 .py)의 함수별 AST 해시. 모듈 수준 함수는 이름으로,
  클래스 안 함수는 `클래스.함수`로 적는다. 모듈 수준과 클래스 본문의 값 정의(대입문)도 `=이름`(`클래스.=이름`)
  키로 값 식의 AST 해시를 적는다(SP-01b 검증 지적 반영: 옮기기 조각에서 상수 값이 바뀌는 것, 예: `NONE_MAX_PCT`,
  SP-29의 격자 허용 오차). 파일을 읽어 파싱만 하고 import하지 않는다.
- 출력에는 시각·경로·커밋이 없어 같은 코드면 바이트가 같다(키 정렬).
- `--compare`: 앞 커밋 출력과 비교해 바뀐 이름, 없어진 이름, 새 이름을 보이고, 없어진 함수·값과 해시·이름이 같은
  새 것은 "옮김"으로, 이름은 다르고 값 해시가 같은 새 값 정의는 "옮김(이름 바뀜, 값 같음)"으로 묶는다. 같으면 종료
  코드 0, 다르면 1이다(옮긴 이름 외의 차이가 0인지는 사람이 본다).
- 보지 않는 것: 모듈 수준 `if`·`try` 안의 문장, import 문(가리키는 대상이 바뀌어도 같음), 실행 시점에 만들어지는 값.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import sys
from pathlib import Path

from herb_ai.stage_a.pipeline import StageA
from herb_ai.stage_b.pipeline import StageB
from herb_ai.stage_c.pipeline import RunScope, StageC
from herb_ai.stage_d.pipeline import CRunScope, DRunScope, StageD
from tests.golden.manifest import REPO_ROOT

CLASSES = {"StageA": StageA, "StageB": StageB, "StageC": StageC, "StageD": StageD, "RunScope": RunScope,
           "CRunScope": CRunScope, "DRunScope": DRunScope}
DEFAULT_SCOPES = ("herb_ai", "virtual_farm")
# 파이썬이 클래스를 만들 때 스스로 넣는 이름(소스에 정의가 없다. __firstlineno__는 줄 번호라 뺀다)
IMPLICIT = {"__module__", "__qualname__", "__doc__", "__dict__", "__weakref__", "__firstlineno__",
            "__static_attributes__", "__annotations__", "__annotate__", "__orig_bases__", "__parameters__",
            "__abstractmethods__", "_abc_impl", "__type_params__"}


def _strip_doc(node: ast.AST) -> ast.AST:
    """함수·클래스 정의의 docstring을 뺀 사본(안쪽 정의도. 읽어 둔 파일의 AST는 바꾸지 않는다)."""
    node = copy.deepcopy(node)
    for sub in ast.walk(node):
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and sub.body:
            first = sub.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value,
                                                                                                    str):
                sub.body = sub.body[1:] or [ast.Pass()]
    return node


def ast_hash(node: ast.AST) -> str:
    return "sha256:" + hashlib.sha256(ast.dump(_strip_doc(node)).encode("utf-8")).hexdigest()


_TREES: dict[Path, ast.Module] = {}


def _tree(path: Path) -> ast.Module:
    if path not in _TREES:
        _TREES[path] = ast.parse(path.read_text(encoding="utf-8"))
    return _TREES[path]


def _class_node(cls: type) -> ast.ClassDef | None:
    module = sys.modules.get(cls.__module__)
    path = Path(getattr(module, "__file__", "") or "")
    if not path.is_file():
        return None
    body = _tree(path).body
    node = None
    for part in cls.__qualname__.split("."):
        node = next((n for n in reversed(body) if isinstance(n, ast.ClassDef) and n.name == part), None)
        if node is None:
            return None
        body = node.body
    return node


def _binds(stmt: ast.stmt, name: str) -> bool:
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return stmt.name == name
    if isinstance(stmt, ast.Assign):
        return any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets)
    if isinstance(stmt, ast.AnnAssign):
        return isinstance(stmt.target, ast.Name) and stmt.target.id == name
    return False


def resolve_class(cls: type) -> dict:
    out = {}
    for name in sorted(dir(cls)):
        owner = next((k for k in cls.__mro__ if name in vars(k)), None)
        if owner is None or owner is object or name in IMPLICIT:
            continue
        entry = {"owner": f"{owner.__module__}.{owner.__qualname__}"}
        node = _class_node(owner)
        stmt = next((s for s in reversed(node.body) if _binds(s, name)), None) if node is not None else None
        if stmt is None:
            entry["kind"] = "dynamic"
        else:
            entry["kind"] = "function" if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) else \
                "class" if isinstance(stmt, ast.ClassDef) else "value"
            entry["hash"] = ast_hash(stmt)
        out[name] = entry
    return out


def _module_files(modules: list[str] | None) -> dict[str, Path]:
    files = {}
    for scope in DEFAULT_SCOPES:
        for path in sorted((REPO_ROOT / scope).rglob("*.py")):
            parts = list(path.relative_to(REPO_ROOT).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts = parts[:-1]
            files[".".join(parts)] = path
    if modules:
        missing = [m for m in modules if m not in files]
        if missing:
            raise ValueError(f"모듈 파일이 없다: {', '.join(missing)}")
        files = {m: files[m] for m in modules}
    return files


def _assigned_names(node: ast.stmt) -> list[str]:
    """대입문이 묶는 이름(튜플 대입은 이름마다, 첨자·속성 대입은 그 식의 글자 그대로)."""
    def names(t: ast.expr) -> list[str]:
        if isinstance(t, ast.Name):
            return [t.id]
        if isinstance(t, (ast.Tuple, ast.List)):
            return [n for e in t.elts for n in names(e)]
        if isinstance(t, ast.Starred):
            return names(t.value)
        return [ast.unparse(t)]
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [n for t in targets for n in names(t)]


def value_hash(node: ast.Assign | ast.AnnAssign | ast.AugAssign) -> str:
    """대입문의 값 해시(대상 이름은 빼고 주석·연산자·값 식만. 이름을 바꿔 옮긴 상수도 해시가 같다)."""
    parts = [getattr(node, "annotation", None), getattr(node, "op", None), node.value]
    text = "\n".join(ast.dump(p) for p in parts if p is not None)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def resolve_module(path: Path) -> dict[str, str]:
    """모듈 파일의 함수별 AST 해시(모듈 수준 함수와 클래스 안 함수, 안쪽 클래스까지)와 값 정의의 해시.
    값 정의는 모듈 수준과 클래스 본문의 대입문(`=`, 주석 대입, 증분 대입)이고 키는 `=이름`(클래스 안은
    `클래스.=이름`)이다. 같은 이름을 여러 번 대입하면 차례로 묶은 해시다. 모듈 수준 `if`·`try` 안의 문장은
    보지 않는다."""
    out = {}

    def walk(body, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[prefix + node.name] = ast_hash(node)
            elif isinstance(node, ast.ClassDef):
                walk(node.body, f"{prefix}{node.name}.")
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                h = value_hash(node)
                for name in _assigned_names(node):
                    key = f"{prefix}={name}"
                    out[key] = h if key not in out else \
                        "sha256:" + hashlib.sha256(f"{out[key]}|{h}".encode("utf-8")).hexdigest()
    walk(_tree(path).body, "")
    return dict(sorted(out.items()))


def resolve_map(modules: list[str] | None = None) -> dict:
    return {"recorder": "resolve",
            "classes": {name: resolve_class(cls) for name, cls in sorted(CLASSES.items())},
            "modules": {name: resolve_module(path) for name, path in sorted(_module_files(modules).items())}}


def dumps_map(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def compare_maps(old: dict, new: dict) -> list[str]:
    """두 해석 지도의 차이. 없어진 함수와 해시·함수 이름이 같은 새 함수는 "옮김"으로 묶는다."""
    lines = []
    for name in sorted(set(old["classes"]) | set(new["classes"])):
        a, b = old["classes"].get(name, {}), new["classes"].get(name, {})
        for attr in sorted(set(a) | set(b)):
            if a.get(attr) != b.get(attr):
                lines.append(f"클래스 {name}.{attr}: {a.get(attr)} → {b.get(attr)}")
    flat_old = {f"{m}:{f}": h for m, fs in old["modules"].items() for f, h in fs.items()}
    flat_new = {f"{m}:{f}": h for m, fs in new["modules"].items() for f, h in fs.items()}
    gone = {k: h for k, h in flat_old.items() if k not in flat_new}
    added = {k: h for k, h in flat_new.items() if k not in flat_old}
    for k in sorted(set(flat_old) & set(flat_new)):
        if flat_old[k] != flat_new[k]:
            lines.append(f"바뀜 {k}")
    def short(key: str) -> str:
        name = key.split(":", 1)[1]
        return name[name.index("="):] if "=" in name else name.split(".")[-1]

    renamed: set[str] = set()
    for k, h in sorted(gone.items()):
        moved = [n for n, h2 in added.items() if h2 == h and short(n) == short(k)]
        same_value = [n for n, h2 in added.items() if h2 == h and short(k).startswith("=")
                      and short(n).startswith("=")]
        if moved:
            lines.append(f"옮김 {k} → {', '.join(sorted(moved))}")
            for n in moved:
                added.pop(n)
        elif same_value:
            # 값이 같은 새 이름(예: 두 모듈의 허용 오차 상수를 한 곳의 새 이름으로). 이름이 바뀌었으니 차이로 센다
            lines.append(f"옮김(이름 바뀜, 값 같음) {k} → {', '.join(sorted(same_value))}")
            renamed.update(same_value)
        else:
            lines.append(f"없어짐 {k}")
    lines += [f"새로 생김 {k}" for k in sorted(added) if k not in renamed]
    return lines
