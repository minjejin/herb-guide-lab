"""2번 화학형 문헌: 검색 기록과 원천 메타데이터.

검색원: OpenAlex, 실행일은 출력에 기록. 두 검색식(아래 CHEMO_QUERIES)으로 오픈 액세스 논문을 찾고,
에이전트1이 제목으로 "제노베제형·스위트바질 품종의 정유 조성을 보고했을 가능성이 있는 논문"을 골라 PICKED에 적었다.
고른 근거와 뺀 이유는 02_chemotype.md에 적는다(연구원 검수 대상).
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import STAGE_DIR, doi_key, http_json, write_jsonl  # noqa: E402

CHEMO_QUERIES = [
    'Genovese AND ("essential oil" OR volatile) AND (linalool OR eugenol OR estragole)',
    '(chemotype OR chemotypes) AND ("Ocimum basilicum" OR "sweet basil") AND ("essential oil") AND '
    '(cultivars OR accessions OR genotypes)',
]
PICKED = ["W2737192869", "W4407413901", "W2889714869", "W4296365560", "W7163127323", "W4220728452",
          "W3157600179", "W3133695592"]


def main() -> None:
    today = dt.date.today().isoformat()
    log = []
    for q in CHEMO_QUERIES:
        flt = "title_and_abstract.search:" + q + ",type:article,is_oa:true"
        c, js = http_json("https://api.openalex.org/works", {"filter": flt, "per-page": 1}, refresh=True)
        log.append({"source": "OpenAlex", "filter": flt, "count": js["meta"]["count"] if js else None, "date": today})
    rows = []
    for wid in PICKED:
        c, w = http_json(f"https://api.openalex.org/works/{wid}")
        ids = w.get("ids") or {}
        best = w.get("best_oa_location") or {}
        rows.append({"pub_id": wid, "doi": doi_key(w.get("doi")), "pmcid": (ids.get("pmcid") or "").rsplit("/", 1)[-1] or None,
                     "title": w.get("title"), "year": w.get("publication_year"),
                     "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
                     "oa_url": (w.get("open_access") or {}).get("oa_url"), "pdf_url": best.get("pdf_url"),
                     "authors": [(a.get("author") or {}).get("display_name") for a in (w.get("authorships") or [])[:8]]})
    write_jsonl(STAGE_DIR / "02_chemotype_sources.jsonl", rows)
    (STAGE_DIR / "02_chemotype_search.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(log, ensure_ascii=False))


if __name__ == "__main__":
    main()
