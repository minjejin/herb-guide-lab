"""골든 장치의 고정 시계(간결화 계획 4.1, SP-00).

필드를 정규화하지 않고 시계를 고정해 산출 파일 바이트를 그대로 비교한다.

- 공유 계수기: 초 단위 시각 함수(`utcnow`, `now`, 뒤의 `clock.now_s`)와 마이크로초 함수(`_now_us`, 뒤의
  `clock.now_us`)는 불릴 때마다 같은 계수기를 1초 진행하고, 그 시각을 지금 코드의 형식 식 그대로
  (`isoformat(timespec="seconds")`, `isoformat(timespec="microseconds")`) 돌려준다. 그래서 시각 호출의 개수·순서·
  위치가 바뀌면 바이트가 바뀐다. 두 형식이 같은 계수기를 쓰므로 실제 시계처럼 단조 증가한다(G-LEDGER: 등록 < 시작).
- 날짜(`today`)는 기준 날짜 2026-01-01로 고정한다. 계수기가 86,400에 닿으면 시각이 2026-01-02T00:00:00이 되어
  날짜와 어긋나므로 장치가 실패한다(가장 늦은 시각은 23:59:59).
- 모의 클라이언트를 `ticking_client`로 감싸 `structured` 호출마다 계수기를 한 칸 진행한다. 그래서 provenance의
  시각 호출을 LLM 호출 앞뒤로 옮기는 변화도 잡힌다.
- 대역 지점은 옛 지점 9곳과 새 지점 3곳(`herb_ai.core.clock`, SP-02에서 생긴다)의 합집합이다. 없는 **속성**은
  건너뛴다. **모듈**은 `herb_ai.core.clock`만 선택 import이고, 나머지 8개 모듈은 이 파일 머리에서 바로 import한다.
  그래서 같은 골든 코드로 기준 커밋에서도, SP-02 뒤에도 같은 기대값을 만든다. 뒤 조각이 그 8개 모듈을 없애거나
  이름을 바꾸면 골든 장치 import가 실패한다(조용히 새지 않고 큰 소리로 실패한다. 간결화 계획에는 그런 조각이 없다).
- 키 환경 변수 두 개를 지워 AUTO 모드가 모의(MOCK)가 되게 한다(실제 Claude API를 부르지 않는다).
- 시나리오를 시작할 때 `load_catalog`·`load_crop_profile`의 lru_cache를 비운다.

pytest의 monkeypatch 대신 직접 바꾸고 되돌리는 컨텍스트 관리자다(명령줄 `python -m tests.golden`에서도 쓴다).
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import os
from collections.abc import Iterator

import herb_ai.agents.agent1_research as _agent1
import herb_ai.agents.agent3_analysis as _agent3
import herb_ai.agents.common as _agents_common
import herb_ai.core.audit as _audit
import herb_ai.llm.client as _llm_client
import herb_ai.stage_a.pipeline as _stage_a
import herb_ai.stage_c.pipeline as _stage_c
import herb_ai.stage_d.pipeline as _stage_d
from herb_ai.knowledge import catalogs as _catalogs

try:                                   # SP-02에서 생기는 시계 모듈. 기준 커밋에는 없다
    from herb_ai.core import clock as _core_clock
except ImportError:                    # pragma: no cover - 기준 커밋
    _core_clock = None

BASE_TIME = _dt.datetime(2026, 1, 1, tzinfo=_dt.timezone.utc)   # 실제 날짜보다 과거(2026-01-01T00:00:00Z)
BASE_DATE = BASE_TIME.date()
STEP_SECONDS = 1
MAX_TICKS = 86_400                     # 하루. 계수기가 여기에 닿으면 시각이 다음 날이 되어 날짜(BASE_DATE)와 어긋난다
KEY_ENV_VARS = ("SMARTFARM_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY")

# 옛 지점 9곳(기준 커밋 58d9997): (모듈 점 경로, 속성 이름, 종류)
OLD_SITES = (
    ("herb_ai.core.audit", "utcnow", "seconds"),
    ("herb_ai.stage_a.pipeline", "utcnow", "seconds"),
    ("herb_ai.stage_c.pipeline", "utcnow", "seconds"),
    ("herb_ai.llm.client", "now", "seconds"),
    ("herb_ai.agents.common", "now", "seconds"),
    ("herb_ai.agents.agent1_research", "now", "seconds"),
    ("herb_ai.agents.agent3_analysis", "now", "seconds"),
    ("herb_ai.stage_d.pipeline", "_now_us", "microseconds"),
    ("herb_ai.stage_d.pipeline", "date", "date_class"),
)
# 새 지점 3곳(SP-02 뒤 herb_ai.core.clock)
NEW_SITES = (
    ("herb_ai.core.clock", "now_s", "seconds"),
    ("herb_ai.core.clock", "now_us", "microseconds"),
    ("herb_ai.core.clock", "today", "today"),
)

_MODULES = {
    "herb_ai.core.audit": _audit,
    "herb_ai.stage_a.pipeline": _stage_a,
    "herb_ai.stage_c.pipeline": _stage_c,
    "herb_ai.llm.client": _llm_client,
    "herb_ai.agents.common": _agents_common,
    "herb_ai.agents.agent1_research": _agent1,
    "herb_ai.agents.agent3_analysis": _agent3,
    "herb_ai.stage_d.pipeline": _stage_d,
    "herb_ai.core.clock": _core_clock,
}


class GoldenClockError(RuntimeError):
    """고정 시계 장치 오류(계수기 상한 초과, 중첩 사용)."""


class FrozenClock:
    """공유 1초 계수기. 초·마이크로초 함수와 모의 클라이언트가 같은 계수기를 진행한다."""

    def __init__(self) -> None:
        self.ticks = 0

    def tick(self) -> _dt.datetime:
        self.ticks += 1
        if self.ticks >= MAX_TICKS:
            raise GoldenClockError(f"고정 시계 계수기가 {MAX_TICKS}에 닿았다(시각이 다음 날로 넘어가 날짜와 어긋난다)")
        return BASE_TIME + _dt.timedelta(seconds=self.ticks * STEP_SECONDS)

    def now_s(self) -> str:
        return self.tick().isoformat(timespec="seconds")

    def now_us(self) -> str:
        return self.tick().isoformat(timespec="microseconds")

    @staticmethod
    def today() -> _dt.date:
        return _dt.date(BASE_DATE.year, BASE_DATE.month, BASE_DATE.day)

    def describe(self) -> dict:
        return {"base_time": BASE_TIME.isoformat(timespec="seconds"), "step_seconds": STEP_SECONDS,
                "max_ticks": MAX_TICKS, "today": BASE_DATE.isoformat()}


class _FixedDate(_dt.date):
    """`stage_d.pipeline.date` 대역. `today()`만 고정 날짜를 돌려주고 나머지는 `datetime.date` 그대로다."""

    @classmethod
    def today(cls):
        return cls(BASE_DATE.year, BASE_DATE.month, BASE_DATE.day)


_ACTIVE: list[FrozenClock] = []


def active_clock() -> FrozenClock | None:
    """지금 켜져 있는 고정 시계(없으면 None)."""
    return _ACTIVE[-1] if _ACTIVE else None


def _replacement(kind: str, clock: FrozenClock):
    if kind == "seconds":
        return clock.now_s
    if kind == "microseconds":
        return clock.now_us
    if kind == "today":
        return clock.today
    if kind == "date_class":
        return _FixedDate
    raise ValueError(kind)


def clear_caches() -> None:
    """카탈로그·작물 프로파일 lru_cache를 비운다(시나리오마다 처음 읽기부터 같게)."""
    _catalogs.load_catalog.cache_clear()
    _catalogs.load_crop_profile.cache_clear()


@contextlib.contextmanager
def frozen_clock() -> Iterator[FrozenClock]:
    """시각 지점 12곳(있는 것만)을 공유 계수기로 바꾸고, 키 환경 변수를 지우고, 캐시를 비운다. 나갈 때 되돌린다."""
    if _ACTIVE:
        raise GoldenClockError("고정 시계를 겹쳐 켤 수 없다")
    clock = FrozenClock()
    saved_attrs: list[tuple[object, str, object]] = []
    saved_env: dict[str, str] = {}
    try:
        for name in KEY_ENV_VARS:
            if name in os.environ:
                saved_env[name] = os.environ.pop(name)
        for module_name, attr, kind in OLD_SITES + NEW_SITES:
            module = _MODULES.get(module_name)
            if module is None or not hasattr(module, attr):
                continue                               # 없는 모듈·속성은 건너뛴다(기준 커밋과 SP-02 뒤 모두 지원)
            saved_attrs.append((module, attr, getattr(module, attr)))
            setattr(module, attr, _replacement(kind, clock))
        clear_caches()
        _ACTIVE.append(clock)
        yield clock
    finally:
        if _ACTIVE and _ACTIVE[-1] is clock:
            _ACTIVE.pop()
        for module, attr, value in reversed(saved_attrs):
            setattr(module, attr, value)
        os.environ.update(saved_env)
        clear_caches()


def patched_sites() -> list[str]:
    """지금 코드에서 실제로 바꿔 끼우는 지점(점 경로). 기준 커밋에서는 옛 지점 9곳이다
    (`tests/test_clock_sources.py::test_frozen_clock_patches_expected_sites`가 기대 목록과 비교한다)."""
    return [f"{m}.{a}" for m, a, _ in OLD_SITES + NEW_SITES
            if _MODULES.get(m) is not None and hasattr(_MODULES[m], a)]


class ticking_client:   # 함수처럼 쓰는 감싸개(계획 4.1의 이름이라 소문자로 둔다)
    """모의 클라이언트 감싸개. `structured` 호출마다 고정 시계 계수기를 한 칸 진행한 뒤 원래 클라이언트를 부른다.
    그 밖의 속성(`mode`, `register`, `registry`, `calls`)은 원래 클라이언트로 넘긴다."""

    def __init__(self, client) -> None:
        self._inner = client

    def structured(self, **kwargs):
        clock = active_clock()
        if clock is None:
            raise GoldenClockError("ticking_client는 frozen_clock() 안에서만 쓴다")
        clock.tick()
        return self._inner.structured(**kwargs)

    def __getattr__(self, name: str):
        return getattr(self._inner, name)
