"""단계안 A(준비) 문헌 작업의 공통 도구.

- HTTP 조회는 저장소 밖 캐시(`STAGE_A_CACHE`, 기본: 이 세션의 임시 폴더)에 저장한다.
  원문 PDF·전문 텍스트·초록은 캐시에만 두고 저장소에 커밋하지 않는다.
- 답 레코드는 명세 0.5 AG29의 `CriterionAnswer` 형식을 따른다.
- 이 모듈의 수치·규칙은 없다. 규칙표는 `rules.py`에 있다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any, Iterable

import requests

STAGE_DIR = Path(__file__).resolve().parents[1]          # research/stage_a
CACHE = Path(os.environ.get("STAGE_A_CACHE", "/tmp/claude-0/s/660153162624/scratchpad/stage_a_cache"))
CACHE.mkdir(parents=True, exist_ok=True)

CATALOG_VERSION = "basil-screening-2.1"
UA = "herb-guide-lab-literature-script/0.1 (research use)"

_session = requests.Session()
_session.headers["User-Agent"] = UA


def _cache_path(url: str, params: dict | None, suffix: str) -> Path:
    key = url + "?" + json.dumps(params or {}, sort_keys=True)
    h = hashlib.sha256(key.encode()).hexdigest()[:24]
    d = CACHE / "http"
    d.mkdir(exist_ok=True)
    return d / f"{h}{suffix}"


def http_get(url: str, params: dict | None = None, *, suffix: str = ".txt", refresh: bool = False,
             tries: int = 5, headers: dict | None = None, binary: bool = False,
             timeout: float = 90) -> tuple[int, Any]:
    """캐시를 쓰는 GET. 반환: (상태 코드, 본문 text 또는 bytes). 실패는 캐시하지 않는다."""
    p = _cache_path(url, params, suffix)
    meta = p.with_suffix(p.suffix + ".status")
    if p.exists() and not refresh:
        return int(meta.read_text() if meta.exists() else 200), (p.read_bytes() if binary else p.read_text(encoding="utf-8", errors="replace"))
    last = None
    for i in range(tries):
        try:
            r = _session.get(url, params=params, timeout=timeout, headers=headers or {}, allow_redirects=True)
        except requests.RequestException as e:  # 네트워크 오류는 재시도
            last = e
            time.sleep(2 ** i)
            continue
        if r.status_code in (429, 500, 502, 503, 504):
            last = r.status_code
            time.sleep(2 ** i + 1)
            continue
        if r.status_code == 200:
            if binary:
                p.write_bytes(r.content)
            else:
                p.write_text(r.text, encoding="utf-8")
            meta.write_text("200")
            return 200, (r.content if binary else r.text)
        return r.status_code, (r.content if binary else r.text)
    return (last if isinstance(last, int) else -1), b"" if binary else ""


def http_json(url: str, params: dict | None = None, **kw) -> tuple[int, Any]:
    code, body = http_get(url, params, suffix=".json", **kw)
    if code != 200:
        return code, None
    try:
        return code, json.loads(body)
    except json.JSONDecodeError:
        return -2, None


# ---------------------------------------------------------------- 텍스트 정규화와 인용 대조
_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−­"), "-")
_QUOTES = {ord("‘"): "'", ord("’"): "'", ord("“"): '"', ord("”"): '"', ord("′"): "'"}


def norm_text(s: str) -> str:
    """인용 대조용 정규화: 유니코드 NFKC, 대시·따옴표 통일, 공백 하나로, 소문자.

    글자를 바꾸는 정규화는 하지 않는다(표기 차이만 흡수). 이 규칙은 시범 운영 기준이다.
    """
    s = unicodedata.normalize("NFKC", s)
    s = s.translate(_DASHES).translate(_QUOTES)
    s = s.replace(" ", " ").replace(" ", " ").replace(" ", " ")
    s = re.sub(r"\s+", " ", s)
    return s.strip().lower()


def verify_quote(quote: str, source_text: str, normed_source: str | None = None) -> bool:
    """인용문이 원문에 글자 그대로(정규화 뒤) 있는지. 생략 기호(...)로 나눈 조각은 순서대로 모두 있어야 한다."""
    if not quote or not quote.strip():
        return False
    src = normed_source if normed_source is not None else norm_text(source_text)
    parts = [norm_text(x) for x in re.split(r"\s*(?:\.\.\.|…|\[\.\.\.\])\s*", quote) if x.strip()]
    pos = 0
    for part in parts:
        if len(part) < 8 and len(parts) > 1:
            # 너무 짧은 조각은 우연히 맞을 수 있다 → 있는지만 본다
            pass
        i = src.find(part, pos)
        if i < 0:
            return False
        pos = i + len(part)
    return True


# ---------------------------------------------------------------- 레코드 입출력
ANSWER_FIELDS = ("experiment_id", "question_id", "answer", "value", "unit", "quote", "location",
                 "unclear_kind", "catalog_version")


def criterion_answer(experiment_id: str, question_id: str, answer: str | None = None, value: Any = None,
                     unit: str | None = None, quote: str | None = None, location: str | None = None,
                     unclear_kind: str | None = None) -> dict:
    """명세 0.5 AG29 CriterionAnswer. unclear_kind: NOT_REPORTED(원문에 서술 없음) | AMBIGUOUS(서술이 모호함)."""
    return {"experiment_id": experiment_id, "question_id": question_id, "answer": answer, "value": value,
            "unit": unit, "quote": quote, "location": location, "unclear_kind": unclear_kind,
            "catalog_version": CATALOG_VERSION}


def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(p: Path, rows: Iterable[dict]) -> int:
    n = 0
    with p.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def abstract_from_inverted(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = []
    for w, idxs in inv.items():
        for i in idxs:
            pos.append((i, w))
    return " ".join(w for _, w in sorted(pos))


def doi_key(doi: str | None) -> str | None:
    if not doi:
        return None
    return doi.lower().replace("https://doi.org/", "").strip()
