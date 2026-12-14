"""LLM 검증기·입력 렌더링 특성 사례 수집과 재생(간결화 계획 4.1-4, SP-01b).

수집(기준 제품 코드에서 한 번만): 이 모듈을 pytest 플러그인으로 불러 전체 시험을 한 번 돌린다.

    python -m pytest -q -p tests.golden.harvest_llm

시험이 도는 동안 `herb_ai.llm.grounding`의 공개 검증 함수(`check_`로 시작하는 함수 전부)와
`register_round_expectations`, `herb_ai.llm.prompts.render_input`의 입력(인자를 이름별 JSON으로)과 출력을 모은다.
함수마다 입력 해시로 중복을 빼고, 출력 모양(사유 코드 집합 등)이 다른 것 → 고정 사례 → 출력이 다른 것 → 나머지
순서로 고르되 같은 무리 안에서는 작은 사례를 먼저 골라 최대 `MAX_CASES`건을 `llm_cases.json`에 쓴다. 출력 모양마다
하나와 고정 사례는 늘 담고, 그 밖의 사례는 함수마다 크기 상한(`SIZE_BUDGET`) 안에서만 더한다(파일을 수백 KB 아래로
둔다). 쓰기 전에 고른 사례를 JSON으로 왕복시킨 뒤 원래 함수로 다시 불러 출력이 같은지 확인한다(다르면 쓰지 않는다).

- 고정 사례: 모듈 전역 `HARVEST_PIN = True`인 시험 파일(`tests/test_llm_validator_branches.py`)의 시험이 부른 입력은
  출력 모양이 이미 담긴 것이어도 늘 담는다(갈래·우선순위·경계 입력. 다른 시험이 먼저 부른 같은 입력도 고정이 된다).
  늘 담을 사례(출력 모양 대표와 고정 사례)가 `MAX_CASES`를 넘거나 재생이 다르면 쓰지 않는다.
- 환경 변수 `GOLDEN_LLM_OUT`: 쓸 파일(기본: 이 폴더의 `llm_cases.json`). 기본 파일에 쓰는 것은 제품 코드가 기준
  커밋(58d9997, `baseline_product.json`)과 같을 때만이다(다르면 쓰지 않는다. 강행은 `GOLDEN_LLM_FORCE=1`).
  시험이 하나라도 실패하면 쓰지 않는다. 시험 일부만 도는 실행(경로·노드 인자가 `testpaths`와 다름, `-k`·`-m`,
  `--collect-only`, `--ignore`, 특성 시험 밖의 시험을 뺌(`--deselect`, `--lf` 등))도 기본 파일에 쓰지 않는다(강행
  없음). 일부만 돈 수집은 사례가 조용히 줄어들기 때문이다. 그런 실행의 사례는 `GOLDEN_LLM_OUT`으로 다른 파일에 쓴다.
- 실제 Claude API는 부르지 않는다. 플러그인을 불러올 때 키 환경 변수 두 개와 `HERB_LIVE_API`를 지워(값은 읽지
  않는다) 모의 모드로 돈다.
- 네트워크에 나가지 않는다. 플러그인을 불러올 때 문헌 검색의 네트워크 함수(`herb_ai.knowledge.search._get`)를
  `SearchUnavailable`을 올리는 함수로 바꿔 끼운다(네트워크가 열린 환경에서 다시 모아도 결과가 같게. 기준 커밋의
  시험은 이 함수를 바꿔 끼우지 않고 부르는 일이 없다. 시험이 스스로 바꿔 끼우면 그 값이 먼저다).
- 사례 파일을 읽는 시험(모듈 전역 `HARVEST_SKIP = True`, 특성 시험)은 수집 실행에서 뺀다. 재생(`replay`) 중의 호출도
  모으지 않는다.
- 작업 폴더를 만들지 않는다. 저장소에 남는 것은 `GOLDEN_LLM_OUT` 파일뿐이다(`-p no:cacheprovider`를 함께 주면
  `.pytest_cache`도 남지 않는다).

재생(특성 시험): `replay(fn, case, models, blobs)`는 사례의 인자를 되살려 `fn(**인자)`를 부르고 출력을 부호화한 값을
돌려준다. 인자 안의 pydantic 모델은 인자 이름별 모델 표(`model_closure(모델 클래스)`)로 되살린다(`model_construct`,
검증 없이 필드 값을 그대로 둔다. 시험이 `model_construct`로 만든 NaN 초안도 그대로 재생된다). 호출 객체 인자
(`point_check`)는 수집 때 기록한 (인자 → 결과) 표로 되살리고, 기록에 없는 인자로 불리면 `UnrecordedCall`을 올린다.

부호화 규칙(`encode`): None·bool·int·str·유한 float는 그대로, 리스트는 리스트, 문자열 키(`$`로 시작하지 않음)
dict는 객체(순서 유지). 그 밖은 꼬리표 객체다: `$float`(NaN·무한대), `$tuple`, `$set`·`$frozenset`(원소를 정규 JSON
순서로 정렬), `$dict`(그 밖의 키), `$model`(클래스 이름, `fields`, 필요하면 `extra`·`fields_set`), `$enum`, `$numpy`,
`$calls`(호출 객체 기록), `$raise`(출력 자리의 예외 형과 문구), `$blob`(큰 입력 하위 값을 `blobs`로 뺀 참조),
`$sha256`(긴 출력 문자열의 해시와 길이).
"""
from __future__ import annotations

import enum
import functools
import hashlib
import inspect
import json
import math
import os
import sys
import typing
import urllib.parse
from pathlib import Path

import numpy
from pydantic import BaseModel

from herb_ai.knowledge import search
from herb_ai.llm import grounding, prompts
from tests.golden.manifest import GOLDEN_DIR, product_state, recorder_header

CASES_PATH = GOLDEN_DIR / "llm_cases.json"
MAX_CASES = 30          # 함수마다 남기는 최대 사례 수
INTERN_MIN = 600        # 정규 JSON 길이가 이 이상인 입력 하위 값은 blobs로 뺀다(같은 카탈로그·원문을 한 번만 담는다)
DIGEST_MIN = 1000       # 길이가 이 이상인 출력 문자열은 sha256과 길이만 남긴다(render_input 출력은 입력에서 정해진다)
SIZE_BUDGET = 20_000    # 출력 모양마다 하나씩 담은 뒤 함수마다 더 담는 사례가 파일에 더하는 크기(정규 JSON 글자 수,
#                         앞 사례와 같은 blob은 다시 세지 않는다)의 상한
_KEY_VARS = ("SMARTFARM_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY", "HERB_LIVE_API")
PIN_FLAG = "HARVEST_PIN"  # 이 모듈 전역이 참인 시험 파일의 입력은 늘 담는다(고정 사례)


class Unencodable(TypeError):
    """JSON으로 되살릴 수 없는 값(그 호출은 사례에서 뺀다)."""


class UnrecordedCall(AssertionError):
    """재생 중 호출 객체 인자가 수집 때 기록하지 않은 인자로 불렸다(검증 함수의 동작이 바뀌었다)."""


def canon(value) -> str:
    """부호화한 값의 정규 JSON(키 순서 유지, 공백 없음). 해시와 크기에 쓴다."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- 부호화·복원

def encode(x, models: dict[str, type] | None = None):
    """값을 꼬리표 JSON으로 바꾼다. models를 주면 만난 pydantic 모델·Enum 클래스를 이름으로 모은다(자체 확인용)."""
    models = {} if models is None else models
    t = type(x)
    if x is None or t is bool or t is int or t is str:
        return x
    if t is float:
        return x if math.isfinite(x) else {"$float": repr(x)}
    if t is list:
        return [encode(v, models) for v in x]
    if t is tuple:
        return {"$tuple": [encode(v, models) for v in x]}
    if t is set or t is frozenset:
        return {"$set" if t is set else "$frozenset": sorted((encode(v, models) for v in x), key=canon)}
    if t is dict:
        if all(type(k) is str and not k.startswith("$") for k in x):
            return {k: encode(v, models) for k, v in x.items()}
        return {"$dict": [[encode(k, models), encode(v, models)] for k, v in x.items()]}
    if isinstance(x, BaseModel):
        cls = type(x)
        _remember(models, cls)
        if x.__pydantic_private__:
            raise Unencodable(f"{cls.__name__}: 비공개 속성")
        out = {"$model": cls.__name__, "fields": {k: encode(v, models) for k, v in x.__dict__.items()}}
        if x.__pydantic_extra__:
            out["extra"] = {k: encode(v, models) for k, v in x.__pydantic_extra__.items()}
        if set(x.model_fields_set) != set(x.__dict__) | set(x.__pydantic_extra__ or {}):
            out["fields_set"] = sorted(x.model_fields_set)
        return out
    if isinstance(x, enum.Enum):
        _remember(models, type(x))
        return {"$enum": type(x).__name__, "value": encode(x.value, models)}
    if isinstance(x, numpy.generic) and x.dtype.kind in "biuf":
        return {"$numpy": x.dtype.name, "value": encode(x.item(), models)}
    raise Unencodable(t.__qualname__)


def _remember(models: dict[str, type], cls: type) -> None:
    if models.setdefault(cls.__name__, cls) is not cls:
        raise Unencodable(f"이름이 같은 다른 클래스: {cls.__name__}")


def decode(v, models: dict[str, type], blobs: dict):
    """`encode`의 반대. 모델은 `model_construct`로(검증 없이) 되살린다."""
    if isinstance(v, list):
        return [decode(x, models, blobs) for x in v]
    if not isinstance(v, dict):
        return v
    tag = next((k for k in v if k.startswith("$")), None)
    if tag is None:
        return {k: decode(x, models, blobs) for k, x in v.items()}
    body = v[tag]
    if tag == "$blob":
        return decode(blobs[body], models, blobs)
    if tag == "$float":
        return float(body)
    if tag == "$tuple":
        return tuple(decode(x, models, blobs) for x in body)
    if tag in ("$set", "$frozenset"):
        return (set if tag == "$set" else frozenset)(decode(x, models, blobs) for x in body)
    if tag == "$dict":
        return {decode(k, models, blobs): decode(x, models, blobs) for k, x in body}
    if tag == "$model":
        cls = _class(models, body)
        values = {k: decode(x, models, blobs) for k, x in v["fields"].items()}
        values.update({k: decode(x, models, blobs) for k, x in v.get("extra", {}).items()})
        if "fields_set" in v:
            return cls.model_construct(set(v["fields_set"]), **values)
        return cls.model_construct(**values)
    if tag == "$enum":
        return _class(models, body)(decode(v["value"], models, blobs))
    if tag == "$numpy":
        return numpy.dtype(body).type(decode(v["value"], models, blobs))
    if tag == "$calls":
        return CallTable(body, blobs)
    raise ValueError(f"되살릴 수 없는 꼬리표: {tag}")


def expand(v, blobs: dict):
    """blob 참조를 펼친 부호화 값(입력 해시는 펼친 인자의 정규 JSON으로 만든다)."""
    if isinstance(v, list):
        return [expand(x, blobs) for x in v]
    if isinstance(v, dict):
        if "$blob" in v:
            return expand(blobs[v["$blob"]], blobs)
        return {k: expand(x, blobs) for k, x in v.items()}
    return v


def _class(models: dict[str, type], name: str) -> type:
    if name not in models:
        raise KeyError(f"모델 표에 없는 클래스: {name}(호출 대상 표의 인자 모델을 확인한다)")
    return models[name]


def model_closure(*classes: type) -> dict[str, type]:
    """모델 클래스와 그 필드 주석에서 닿는 pydantic 모델·Enum 클래스 전부(이름 → 클래스)."""
    out: dict[str, type] = {}
    todo = list(classes)
    while todo:
        cls = todo.pop()
        if not isinstance(cls, type) or out.get(cls.__name__) is cls:
            continue
        if not issubclass(cls, (BaseModel, enum.Enum)):
            continue
        if out.setdefault(cls.__name__, cls) is not cls:
            raise ValueError(f"이름이 같은 다른 클래스: {cls.__name__}")
        if issubclass(cls, BaseModel):
            for f in cls.model_fields.values():
                todo += _types_in(f.annotation)
    return out


def _types_in(ann) -> list:
    out = [ann] if isinstance(ann, type) else []
    for a in typing.get_args(ann):
        out += _types_in(a)
    return out


def digest_long(v):
    """출력 값의 긴 문자열을 {"$sha256", "len"}으로 바꾼다."""
    if isinstance(v, str) and len(v) >= DIGEST_MIN:
        return {"$sha256": sha(v), "len": len(v)}
    if isinstance(v, list):
        return [digest_long(x) for x in v]
    if isinstance(v, dict):
        return {k: digest_long(x) for k, x in v.items()}
    return v


def encode_output(out) -> object:
    return digest_long(encode(out))


def encode_raise(e: BaseException) -> dict:
    return {"$raise": [type(e).__name__, str(e)]}


# ---------------------------------------------------------------- 호출 객체 인자(point_check)

class CallRecorder:
    """수집 때 호출 객체 인자를 감싸 (인자 → 결과)를 기록한다."""

    def __init__(self, fn):
        self.fn, self.calls, self.failed = fn, [], None

    def __call__(self, *args, **kwargs):
        try:
            res = self.fn(*args, **kwargs)
        except BaseException as e:
            self.failed = f"호출 객체가 예외를 올렸다: {type(e).__name__}"
            raise
        try:
            self.calls.append([encode({"args": args, "kwargs": kwargs}), encode(res)])
        except Unencodable as e:
            self.failed = f"호출 객체 인자·결과: {e}"
        return res

    def encoded(self) -> dict:
        table = {}
        for key, res in self.calls:
            if table.setdefault(canon(key), [key, res])[1] != res:
                raise Unencodable("같은 인자에 다른 결과를 낸 호출 객체")
        return {"$calls": list(table.values())}


class CallTable:
    """재생 때 호출 객체 인자: 기록한 (인자 → 결과) 표로 답한다."""

    def __init__(self, calls: list, blobs: dict):
        self._table = {canon(key): res for key, res in calls}
        self._blobs = blobs

    def __call__(self, *args, **kwargs):
        key = canon(encode({"args": args, "kwargs": kwargs}))
        if key not in self._table:
            raise UnrecordedCall(f"수집 때 기록하지 않은 인자로 호출 객체를 불렀다: {key[:300]}")
        return decode(self._table[key], {}, self._blobs)


# ---------------------------------------------------------------- 재생

_STATE = {"replaying": 0, "pinned": False}


def replay(fn, case: dict, models: dict[str, dict[str, type]], blobs: dict):
    """사례 하나를 재생해 부호화한 출력(예외면 `$raise`)을 돌려준다. models: 인자 이름 → 모델 표."""
    kwargs = {name: decode(value, models.get(name, {}), blobs) for name, value in case["args"]}
    _STATE["replaying"] += 1
    try:
        out = fn(**kwargs)
    except UnrecordedCall:
        raise
    except Exception as e:  # noqa: BLE001 - 출력 자리의 예외도 동작으로 비교한다
        return encode_raise(e)
    finally:
        _STATE["replaying"] -= 1
    return encode_output(out)


def load_cases(path: Path = CASES_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- 수집

def targets() -> dict[str, tuple]:
    """수집 대상: 논리 이름 → (모듈, 속성 이름). grounding에 정의된 `check_` 함수 전부와 예상 등록, 입력 렌더링."""
    out = {name: (grounding, name) for name, fn in vars(grounding).items()
           if name.startswith("check_") and inspect.isfunction(fn) and fn.__module__ == grounding.__name__}
    out["register_round_expectations"] = (grounding, "register_round_expectations")
    out["render_input"] = (prompts, "render_input")
    return dict(sorted(out.items()))


class _Harvest:
    def __init__(self):
        self.originals: dict[str, object] = {}
        self.wrappers: dict[str, object] = {}
        self.records: dict[str, list] = {}
        self.seen: dict[str, dict] = {}         # 함수 → 입력 해시 → 사례
        self.stats: dict[str, dict] = {}
        self.models: dict[str, dict[str, type]] = {}
        self.blobs: dict = {}
        self.pinned_nodes: set[str] = set()     # 고정 사례를 내는 시험(모듈 전역 HARVEST_PIN)
        self.problems: list[str] = []           # 늘 담을 사례를 담지 못한 것(있으면 쓰지 않는다)

    def install(self) -> None:
        for name, (module, attr) in targets().items():
            fn = getattr(module, attr)
            self.originals[name] = fn
            self.wrappers[name] = self._wrap(name, fn)
            self.records[name], self.seen[name], self.models[name] = [], {}, {}
            self.stats[name] = {"calls": 0, "unencodable": 0}
            setattr(module, attr, self.wrappers[name])
        self.rebind()

    def rebind(self) -> None:
        """이미 불러온 모듈이 원래 함수를 이름으로 가져갔으면 감싼 함수로 바꾼다."""
        by_id = {id(fn): name for name, fn in self.originals.items()}
        for module in list(sys.modules.values()):
            names = getattr(module, "__dict__", None)
            if not isinstance(names, dict) or not str(getattr(module, "__name__", "")).startswith(
                    ("herb_ai", "tests", "virtual_farm")):
                continue
            for attr, value in list(names.items()):
                name = by_id.get(id(value))
                if name is not None and self.originals[name] is value:
                    names[attr] = self.wrappers[name]

    def _wrap(self, name: str, fn):
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            if _STATE["replaying"]:
                return fn(*args, **kwargs)
            self.stats[name]["calls"] += 1
            bound = sig.bind(*args, **kwargs)
            recorders = {}
            for arg, value in bound.arguments.items():
                if callable(value) and not isinstance(value, type):
                    recorders[arg] = bound.arguments[arg] = CallRecorder(value)
            models: dict[str, type] = {}
            try:
                enc = [[arg, None if arg in recorders else encode(value, models)]
                       for arg, value in bound.arguments.items()]
            except Unencodable:
                enc = None
            try:
                out = fn(*bound.args, **bound.kwargs)
            except Exception as e:
                self._record(name, enc, recorders, models, encode_raise(e))
                raise
            try:
                encoded = encode_output(out)
            except Unencodable:
                encoded = None
            self._record(name, enc, recorders, models, encoded)
            return out
        return wrapper

    def _record(self, name, enc, recorders, models, out) -> None:
        if enc is None or out is None or any(r.failed for r in recorders.values()):
            self.stats[name]["unencodable"] += 1
            return
        try:
            args = [[arg, recorders[arg].encoded() if arg in recorders else value] for arg, value in enc]
            for cls in models.values():
                _remember(self.models[name], cls)
        except Unencodable:
            self.stats[name]["unencodable"] += 1
            return
        text = canon(args)
        key = sha(text)
        if key in self.seen[name]:
            self.seen[name][key]["pinned"] |= _STATE["pinned"]
            return
        rec = {"args": [[arg, intern(value, self.blobs)] for arg, value in args],
               "output": out, "input_hash": key, "output_hash": sha(canon(out)),
               "size": len(text) + len(canon(out)), "shape": shape(name, args, out),
               "index": len(self.records[name]), "pinned": _STATE["pinned"]}
        self.seen[name][key] = rec
        self.records[name].append(rec)

    # ---------------------------------------------------------------- 고르기
    def select(self, name: str) -> tuple[list[dict], dict]:
        """출력 모양이 다른 것 → 고정 사례 → 출력이 다른 것 → 나머지 순서. 같은 무리 안에서는 작은 사례를 먼저
        고른다. 출력 모양 대표와 고정 사례는 늘 담는다(담지 못하면 `problems`에 적는다)."""
        cases = self.records[name]
        order, chosen = [], set()
        for key in ("shape", "pinned", "output_hash", None):
            if key == "pinned":
                reps = [c for c in cases if c["pinned"]]
            else:
                groups: dict = {}
                for c in cases:
                    groups.setdefault(c[key] if key else c["index"], []).append(c)
                reps = [min(g, key=lambda c: (c["size"], c["index"])) for g in groups.values()]
                if key != "shape":
                    reps.sort(key=lambda c: (c["size"], c["index"]))
            for c in reps:
                if c["index"] not in chosen:
                    chosen.add(c["index"])
                    order.append((key in ("shape", "pinned"), c))
        picked, bad, total, over, held = [], 0, 0, 0, {}
        for must, c in order:
            if len(picked) >= MAX_CASES:
                if must:
                    self.problems.append(f"{name}: 늘 담을 사례가 {MAX_CASES}건을 넘는다({c['input_hash']})")
                continue
            new_blobs: dict = {}
            _collect_blobs(c["args"], self.blobs, new_blobs, held)
            cost = len(canon(c["args"])) + len(canon(c["output"])) + sum(len(canon(v)) for v in new_blobs.values())
            if not must and total + cost > SIZE_BUDGET:
                over += 1          # 모양이 이미 담긴 사례는 상한 안에서만 더한다(같은 blob은 다시 세지 않는다)
                continue
            if self._replays(name, c):
                picked.append(c)
                held.update(new_blobs)
                total += 0 if must else cost
            else:
                bad += 1
                if must:
                    self.problems.append(f"{name}: 늘 담을 사례의 재생이 다르다({c['input_hash']})")
        picked.sort(key=lambda c: c["index"])
        info = {"calls": self.stats[name]["calls"], "unencodable": self.stats[name]["unencodable"],
                "unique_inputs": len(cases), "distinct_outputs": len({c["output_hash"] for c in cases}),
                "distinct_shapes": len({c["shape"] for c in cases}), "pinned": sum(c["pinned"] for c in cases),
                "not_replayable": bad, "over_budget": over, "kept": len(picked)}
        return picked, info

    def _replays(self, name: str, case: dict) -> bool:
        """JSON 왕복 뒤 원래 함수로 재생해 출력이 같은가."""
        args = json.loads(canon(case["args"]))
        models = {arg: self.models[name] for arg, _ in args}
        try:
            got = replay(self.originals[name], {"args": args}, models, self.blobs)
        except (UnrecordedCall, KeyError, ValueError, TypeError):
            return False
        return canon(got) == canon(case["output"])

    def build(self) -> dict:
        doc = {**recorder_header("llm_cases"), "max_cases": MAX_CASES, "intern_min": INTERN_MIN,
               "digest_min": DIGEST_MIN, "functions": {}, "blobs": {}}
        used: dict = {}
        for name in self.records:
            picked, info = self.select(name)
            cases = [{"input_hash": c["input_hash"], "shape": c["shape"], "args": c["args"], "output": c["output"]}
                     for c in picked]
            for c in cases:
                _collect_blobs(c["args"], self.blobs, used)
            doc["functions"][name] = {**info, "cases": cases}
        doc["blobs"] = dict(sorted(used.items()))
        return doc

    def verify(self, doc: dict) -> list[str]:
        """써 둔 문서를 JSON 왕복한 뒤 원래 함수와 수집 때의 모델 표로 모두 재생한다."""
        doc = json.loads(dumps_cases(doc))
        bad = []
        for name, entry in doc["functions"].items():
            for case in entry["cases"]:
                models = {arg: self.models[name] for arg, _ in case["args"]}
                got = replay(self.originals[name], case, models, doc["blobs"])
                if canon(got) != canon(case["output"]):
                    bad.append(f"{name} {case['input_hash']}")
        return bad


def _collect_blobs(v, blobs: dict, used: dict, skip: dict | None = None) -> None:
    """값이 (안쪽까지) 참조하는 blob을 used에 모은다. skip에 있는 blob은 건너뛴다."""
    if isinstance(v, list):
        for x in v:
            _collect_blobs(x, blobs, used, skip)
    elif isinstance(v, dict):
        if "$blob" in v:
            key = v["$blob"]
            if key not in used and (skip is None or key not in skip):
                used[key] = blobs[key]
                _collect_blobs(blobs[key], blobs, used, skip)
            return
        for x in v.values():
            _collect_blobs(x, blobs, used, skip)


def shape(name: str, args: list, out) -> str:
    """출력 모양: 사유 코드·판정 값의 집합(같은 모양 안에서는 작은 사례를 먼저 고른다). render_input은 작업 이름."""
    if name == "render_input":
        return "task=" + str(dict(args).get("task"))
    if isinstance(out, dict) and "$raise" in out:
        return "raise=" + out["$raise"][0]
    marks: set[str] = set()

    def walk(v):
        if isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            if "$tuple" in v and len(v["$tuple"]) == 2 and isinstance(v["$tuple"][1], str):
                marks.add(v["$tuple"][1])
            fields = v.get("fields") if "$model" in v else (v if not any(k.startswith("$") for k in v) else {})
            for key in ("passed", "reason", "valid", "invalid_reason", "status", "quote_status"):
                if isinstance(fields, dict) and key in fields:
                    val = fields[key]
                    marks.add(f"{key}={val.get('value') if isinstance(val, dict) else val}")
            for x in v.values():
                walk(x)
    walk(out)
    top = out.get("$tuple") if isinstance(out, dict) else None
    sizes = ",".join("1" if x else "0" for x in top) if top is not None else ""
    return f"[{sizes}] " + " ".join(sorted(marks))


def intern(v, blobs: dict):
    """입력 값의 큰 하위 값을 blobs로 뺀다(아래에서부터. 같은 값은 한 번만 담는다)."""
    if isinstance(v, list):
        v = [intern(x, blobs) for x in v]
    elif isinstance(v, dict):
        tag = next((k for k in v if k.startswith("$")), None)
        if tag is None:
            v = {k: intern(x, blobs) for k, x in v.items()}
        elif tag in ("$tuple", "$set", "$frozenset", "$dict"):
            v = {tag: [intern(x, blobs) for x in v[tag]]}
        elif tag == "$calls":
            pass                    # 호출 표의 키는 펼친 값으로 찾으므로 안쪽은 빼지 않는다(통째로는 뺀다)
        elif tag == "$model":
            v = {**v, "fields": {k: intern(x, blobs) for k, x in v["fields"].items()}}
            if "extra" in v:
                v["extra"] = {k: intern(x, blobs) for k, x in v["extra"].items()}
        else:
            return v
    else:
        return v
    text = canon(v)
    if len(text) < INTERN_MIN:
        return v
    key = sha(text)[:27]
    blobs.setdefault(key, v)
    return {"$blob": key}


def dumps_cases(doc: dict) -> str:
    """사람이 읽을 만한 꼴: 머리는 들여 쓰고 사례·blob은 한 줄에 하나씩."""
    head = {k: v for k, v in doc.items() if k not in ("functions", "blobs")}
    lines = ["{"]
    for k, v in head.items():
        lines.append(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False, sort_keys=True)},")
    lines.append(' "functions": {')
    names = list(doc["functions"])
    for i, name in enumerate(names):
        entry = doc["functions"][name]
        info = {k: v for k, v in entry.items() if k != "cases"}
        lines.append(f"  {json.dumps(name)}: {{")
        for k, v in info.items():
            lines.append(f"   {json.dumps(k)}: {json.dumps(v)},")
        lines.append('   "cases": [')
        cases = entry["cases"]
        for j, c in enumerate(cases):
            lines.append("    " + canon(c) + ("," if j < len(cases) - 1 else ""))
        lines.append("   ]")
        lines.append("  }" + ("," if i < len(names) - 1 else ""))
    lines.append(" },")
    lines.append(' "blobs": {')
    keys = list(doc["blobs"])
    for i, k in enumerate(keys):
        lines.append(f"  {json.dumps(k)}: {canon(doc['blobs'][k])}" + ("," if i < len(keys) - 1 else ""))
    lines.append(" }")
    lines.append("}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- pytest 플러그인 고리(이 모듈을 -p로 불렀을 때만)

_HARVEST: _Harvest | None = None
_OTHER_DESELECTED: list[str] = []   # 이 플러그인 밖에서 뺀 시험(-k, -m, --deselect, --lf 등)


def _no_network(url: str) -> bytes:
    """수집 중 문헌 검색의 네트워크 함수 대신 쓴다(실제 `_get`이 차단될 때와 같은 예외 형)."""
    raise search.SearchUnavailable(f"{urllib.parse.urlparse(url).netloc}: 수집 중 네트워크 차단")


def pytest_configure(config):
    global _HARVEST
    if _HARVEST is None:
        for var in _KEY_VARS:       # 실제 API를 부르지 않는다(값은 읽지 않고 지우기만 한다)
            os.environ.pop(var, None)
        search._get = _no_network   # 네트워크에 나가지 않는다(모듈 docstring)
        _HARVEST = _Harvest()
        _HARVEST.install()


def pytest_collection_modifyitems(session, config, items):
    """사례 파일을 읽는 시험(모듈 전역 `HARVEST_SKIP = True`)은 수집 실행에서 뺀다(첫 수집에는 파일이 없다).
    모듈 전역 `HARVEST_PIN = True`인 시험은 고정 사례를 내는 시험으로 적어 둔다."""
    if _HARVEST is None:
        return
    skip = [item for item in items if getattr(getattr(item, "module", None), "HARVEST_SKIP", False)]
    if skip:
        items[:] = [item for item in items if item not in skip]
        config.hook.pytest_deselected(items=skip)
    _HARVEST.pinned_nodes = {item.nodeid for item in items
                             if getattr(getattr(item, "module", None), PIN_FLAG, False)}


def pytest_deselected(items):
    """이 플러그인 밖에서 뺀 시험을 적는다(사례 파일을 읽는 특성 시험 `HARVEST_SKIP`을 빼는 것은 세지 않는다)."""
    if _HARVEST is not None:
        _OTHER_DESELECTED.extend(item.nodeid for item in items
                                 if not getattr(getattr(item, "module", None), "HARVEST_SKIP", False))


def _partial_run(config) -> list[str]:
    """시험 일부만 도는 실행이면 그 이유 목록(빈 목록이면 `testpaths` 전체를 거르지 않고 돈 실행이다)."""
    why = []
    if config.args_source != config.ArgsSource.TESTPATHS:
        base = Path(config.invocation_params.dir)
        got = {(base / a).resolve() for a in config.args}
        want = {(config.rootpath / p).resolve() for p in config.getini("testpaths")}
        if any("::" in a for a in config.args) or got != want:
            why.append(f"시험 인자 {list(config.args)}")
    for opt, flag in (("keyword", "-k"), ("markexpr", "-m")):
        if getattr(config.option, opt, None):
            why.append(f"{flag} {getattr(config.option, opt)!r}")
    if getattr(config.option, "collectonly", False):
        why.append("--collect-only")
    if getattr(config.option, "ignore", None) or getattr(config.option, "ignore_glob", None):
        why.append("--ignore")
    if _OTHER_DESELECTED:
        why.append(f"뺀 시험 {len(_OTHER_DESELECTED)}개")
    return why


def pytest_runtest_logstart(nodeid, location):
    """시험 하나의 준비·실행·정리 앞(이 시험이 부른 입력을 고정 사례로 적을지 정한다)."""
    _STATE["pinned"] = _HARVEST is not None and nodeid in _HARVEST.pinned_nodes


def pytest_runtest_logfinish(nodeid, location):
    _STATE["pinned"] = False


def pytest_collection_finish(session):
    if _HARVEST is not None:
        _HARVEST.rebind()


def pytest_sessionfinish(session, exitstatus):
    if _HARVEST is None:
        return
    out = Path(os.environ.get("GOLDEN_LLM_OUT") or CASES_PATH)
    say = functools.partial(print, file=sys.__stderr__, flush=True)
    partial = _partial_run(session.config) if out.resolve() == CASES_PATH.resolve() else []
    if partial:
        say(f"LLM 특성 사례: 시험 일부만 돈 실행이라 기본 파일에 쓰지 않는다({'; '.join(partial)}). "
            "일부 실행의 사례는 GOLDEN_LLM_OUT으로 다른 파일에 쓴다")
        return
    if out.resolve() == CASES_PATH.resolve() and not product_state()["matches_baseline"] \
            and os.environ.get("GOLDEN_LLM_FORCE") != "1":
        say("LLM 특성 사례: 제품 코드가 기준 커밋과 달라 쓰지 않는다(강행은 GOLDEN_LLM_FORCE=1)")
        return
    if exitstatus != 0:
        say(f"LLM 특성 사례: 시험이 실패해(종료 {exitstatus}) 쓰지 않는다")
        return
    doc = _HARVEST.build()
    if _HARVEST.problems:
        say(f"LLM 특성 사례: 늘 담을 사례를 담지 못해 쓰지 않는다: {_HARVEST.problems[:10]}")
        session.exitstatus = 1
        return
    bad = _HARVEST.verify(doc)
    if bad:
        say(f"LLM 특성 사례: 재생이 다른 사례가 있어 쓰지 않는다: {bad[:10]}")
        session.exitstatus = 1
        return
    text = dumps_cases(doc)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    for name, entry in doc["functions"].items():
        info = {k: v for k, v in entry.items() if k != "cases"}
        say(f"LLM 특성 사례 {name}: {info}")
    say(f"LLM 특성 사례: {out.name}에 씀({len(text.encode('utf-8'))}바이트, blob {len(doc['blobs'])}개)")
