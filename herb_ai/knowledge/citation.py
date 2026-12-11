"""인용문 대조 `verify_quote` (명세 7.6 3번).

정규화(NFC, 하이픈·따옴표·기호 통일, 공백 압축, 대소문자 무시)한 인용문이 원문의 부분 문자열인지 본다.
원문이 쪽 단위로 있으면 인용문이 실제로 있는 쪽 번호를 함께 돌려준다(쪽 경계를 넘는 인용문도 찾는다).
"""
from __future__ import annotations

import re
import unicodedata

from herb_ai.domain.literature import QuoteStatus

_TRANSLATE = str.maketrans({
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
    "‘": "'", "’": "'", "“": '"', "”": '"', " ": " ", "·": "·",
    "ﬁ": "fi", "ﬂ": "fl",
})
_WS = re.compile(r"\s+")
_HYPHEN_BREAK = re.compile(r"(\w)-\s+(\w)")


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "").translate(_TRANSLATE)
    t = _HYPHEN_BREAK.sub(r"\1\2", t)       # 줄끝 하이픈 분철("photo-\nsynthesis")
    t = t.replace("-", "")                  # 하이픈 유무 차이를 무시한다
    return _WS.sub(" ", t).strip().casefold()


_PAGE_NUM = re.compile(r"(?:p\.?|page|쪽)\s*(\d+)", re.IGNORECASE)


def parse_page(location: str | None) -> int | None:
    if not location:
        return None
    m = _PAGE_NUM.search(location)
    return int(m.group(1)) if m else None


def find_pages(quote: str, pages: list[str]) -> list[int]:
    """인용문이 있는 쪽 번호(1부터). 쪽 경계를 넘으면 두 쪽을 모두 돌려준다."""
    nq = normalize(quote)
    if not nq:
        return []
    norm = [normalize(p) for p in pages]
    found = [i + 1 for i, p in enumerate(norm) if nq in p]
    if found:
        return found
    for i in range(len(norm) - 1):
        if nq in norm[i] + " " + norm[i + 1]:
            return [i + 1, i + 2]
    return []


def verify_quote(quote: str | None, pages: list[str] | None) -> tuple[QuoteStatus, list[int]]:
    if pages is None:
        return QuoteStatus.UNVERIFIED, []
    if not quote or not normalize(quote):
        return QuoteStatus.NOT_FOUND, []
    found = find_pages(quote, pages)
    return (QuoteStatus.VERIFIED, found) if found else (QuoteStatus.NOT_FOUND, [])


_NUM = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def numbers_in(text: str) -> list[float]:
    out = []
    for m in _NUM.findall(unicodedata.normalize("NFKC", text or "")):
        try:
            out.append(float(m.replace(",", ".")))
        except ValueError:
            continue
    return out


def value_in_quote(value: float, quote: str, rel_tol: float = 0.01) -> bool:
    """수치 접지: 답의 값이 인용문 안의 숫자와 맞는가(상대오차 1%, 예시)."""
    for n in numbers_in(quote):
        if n == value or (value != 0 and abs(n - value) / abs(value) <= rel_tol):
            return True
        if abs(abs(n) - abs(value)) <= 1e-9:   # "−" 기호 차이
            return True
    return False
