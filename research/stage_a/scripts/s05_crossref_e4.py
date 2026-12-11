"""E4 철회·정정 자동 조회(Crossref). 에이전트가 판단하지 않는다(명세 0.5.2).

방법: (1) Crossref `works?filter=updates:<DOI>`로 이 DOI를 갱신하는 공지(정정·철회 등)를 찾는다.
     (2) `works/<DOI>`의 `updated-by`·`relation` 필드도 본다(Retraction Watch 연동 정보가 여기에 들어오는 것으로 알려짐).
     (3) 참고로 OpenAlex `is_retracted`도 함께 기록한다.
조회 실패는 "조회 안 됨"으로 남긴다.
실행: python s05_crossref_e4.py <pub_id ...>  (인자 없으면 04_pilot_selection.jsonl 전체)
출력: 04_e4_crossref.jsonl
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import STAGE_DIR, criterion_answer, http_json, read_jsonl, write_jsonl  # noqa: E402

RETRACT = {"retraction", "withdrawal", "removal", "expression_of_concern", "expression-of-concern"}


def check(doi: str) -> dict:
    out = {"doi": doi, "status": "조회 안 됨", "notices": []}
    c1, js1 = http_json("https://api.crossref.org/works", {"filter": f"updates:{doi}", "rows": 20})
    c2, js2 = http_json(f"https://api.crossref.org/works/{doi}")
    if not js1 and not js2:
        out["http"] = [c1, c2]
        return out
    notices = []
    for it in (js1 or {}).get("message", {}).get("items", []):
        for u in it.get("update-to", []):
            if (u.get("DOI") or "").lower() == doi.lower():
                notices.append({"type": u.get("type"), "notice_doi": it.get("DOI"), "date": (u.get("updated") or {}).get("date-parts")})
    for u in (js2 or {}).get("message", {}).get("updated-by", []) or []:
        notices.append({"type": u.get("type"), "notice_doi": u.get("DOI"), "source": u.get("source")})
    out["notices"] = notices
    types = {str(n.get("type")).lower() for n in notices}
    if types & RETRACT:
        out["status"] = "철회"
    elif notices:
        out["status"] = "정정"
    else:
        out["status"] = "없음"
    return out


def main(ids: list[str]) -> None:
    cands = {r["pub_id"]: r for r in read_jsonl(STAGE_DIR / "03_candidates.jsonl")}
    if not ids:
        ids = [r["pub_id"] for r in read_jsonl(STAGE_DIR / "04_pilot_selection.jsonl")]
    rows = []
    for pid in ids:
        c = cands[pid]
        r = check(c["doi"]) if c.get("doi") else {"doi": None, "status": "조회 안 됨(DOI 없음)", "notices": []}
        r["pub_id"] = pid
        r["openalex_is_retracted"] = c.get("openalex_is_retracted")
        ans = {"없음": "no", "정정": "yes", "철회": "yes"}.get(r["status"])
        r["answer"] = criterion_answer(pid, "E4", answer=ans, value=r["status"], location="Crossref API",
                                       unclear_kind=None if ans else "NOT_REPORTED")
        r["answer"]["answered_by"] = "DETERMINISTIC(Crossref)"
        rows.append(r)
        print(pid, r["status"], r["notices"])
    write_jsonl(STAGE_DIR / "04_e4_crossref.jsonl", rows)


if __name__ == "__main__":
    main(sys.argv[1:])
