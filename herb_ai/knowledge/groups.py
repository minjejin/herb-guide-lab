"""연구 그룹 자동 판정 (명세 0.5 AG31, 잠정 규칙).

규칙(예시, 시범 운영 뒤 조정):
1. 마지막 저자가 같으면 같은 그룹이다.
2. 저자 2명 이상이 겹치면 같은 그룹이다.
3. 소속 기관 문자열이 같은데 위 규칙으로 묶이지 않으면 "애매"로 연구원에게 병합 후보로 보인다.
연구원 병합(`merges`)은 자동 판정보다 우선한다.
"""
from __future__ import annotations

import re
import unicodedata

from herb_ai.domain.literature import Publication


def author_key(name: str) -> str:
    """성 + 이름 첫 글자. "Kim, Min-Jung" / "Min-Jung Kim" / "M. J. Kim" → "kim m"."""
    n = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    if not n.isascii():
        return "".join(c for c in unicodedata.normalize("NFC", n).casefold() if c.isalnum())
    n = n.strip()
    if "," in n:
        last, first = [p.strip() for p in n.split(",", 1)]
    else:
        parts = n.split()
        last, first = (parts[-1], " ".join(parts[:-1])) if len(parts) > 1 else (n, "")
    first_initial = re.sub(r"[^a-z]", "", first.lower())[:1]
    return f"{re.sub(r'[^a-z]', '', last.lower())} {first_initial}".strip()


class _UF:
    def __init__(self, items):
        self.p = {i: i for i in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def assign_groups(pubs: list[Publication], merges: list[list[str]] | None = None
                  ) -> tuple[dict[str, str], list[dict]]:
    """출판물 키 → 연구 그룹 ID, 그리고 애매한 병합 후보 목록."""
    keys = sorted(p.publication_key for p in pubs)
    by_key = {p.publication_key: p for p in pubs}
    uf = _UF(keys)
    authors = {k: [key for a in by_key[k].authors if (key := author_key(a))] for k in keys}
    trace: dict[tuple[str, str], str] = {}
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            aa, bb = authors[a], authors[b]
            if aa and bb and aa[-1] == bb[-1]:
                uf.union(a, b); trace[(a, b)] = "LAST_AUTHOR"
            elif len(set(aa) & set(bb)) >= 2:
                uf.union(a, b); trace[(a, b)] = "SHARED_AUTHORS"
    for m in merges or []:
        for other in m[1:]:
            if m[0] in uf.p and other in uf.p:
                uf.union(m[0], other)
    ambiguous = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if uf.find(a) == uf.find(b):
                continue
            shared = set(x.strip().casefold() for x in by_key[a].affiliations) & \
                set(x.strip().casefold() for x in by_key[b].affiliations)
            if shared:
                ambiguous.append({"publications": [a, b], "reason": "같은 소속 기관, 겹치는 저자 규칙 미충족",
                                  "shared_affiliations": sorted(shared)})
    roots = sorted({uf.find(k) for k in keys})
    gid = {r: f"GRP-{i + 1:03d}" for i, r in enumerate(roots)}
    return {k: gid[uf.find(k)] for k in keys}, ambiguous
