"""3번 검색: OpenAlex(주 검색원) + PubMed(보완) + Europe PMC(보완, 가능할 때).

실행: python research/stage_a/scripts/s01_search.py
출력:
  research/stage_a/03_search_runs.json   검색식·검색원·날짜·건수(재현 기록)
  research/stage_a/03_candidates.jsonl   중복 제거 뒤 후보 메타데이터(제목·DOI·연도·OA 여부·저자·기관)
  캐시(저장소 밖): 초록 텍스트

검색 범위(기본안, 연구원 검수 대상): 제목에 Ocimum 또는 basil이 있고, 제목·초록에 (요인 용어) AND (결과 용어)
AND (실내·시설 재배 용어)가 있는 학술 논문(type:article). 실내·시설 재배 용어 제한은 연구실 시험 시설(LAB)과
가까운 문헌을 먼저 보려는 시범 범위이며, 질문표 ⑦의 기본 검색 범위보다 좁다(검수 목록 Q-S1).
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, STAGE_DIR, abstract_from_inverted, doi_key, http_get, http_json, write_jsonl  # noqa: E402

OA = "https://api.openalex.org/works"
PLANT = "(Ocimum OR basil)"
OUTCOME = ('("essential oil" OR volatile OR volatiles OR aroma OR linalool OR eugenol OR estragole OR '
           '"methyl chavicol" OR yield OR biomass OR "fresh weight")')
ENV = ('(hydroponic OR hydroponics OR "growth chamber" OR "plant factory" OR "vertical farm" OR '
       '"vertical farming" OR "controlled environment" OR indoor OR greenhouse OR "climate chamber" OR "growth room")')
FACTORS = {
    "Q-LIGHT": ('(LED OR LEDs OR "light quality" OR "light intensity" OR photoperiod OR "far-red" OR "blue light" OR '
                '"red light" OR "light spectrum" OR "daily light integral" OR "supplemental lighting" OR UV OR '
                'ultraviolet OR PPFD)'),
    "Q-NUTRIENT": ('("nutrient solution" OR "electrical conductivity" OR nitrogen OR nitrate OR ammonium OR '
                   'fertilization OR fertilizer OR potassium OR "nutrient concentration")'),
    "Q-STRESS": ('(elicitor OR elicitation OR jasmonate OR "jasmonic acid" OR "salicylic acid" OR salinity OR NaCl OR '
                 'drought OR "water deficit" OR "water stress" OR chitosan OR biostimulant OR chilling OR temperature)'),
    "Q-OTHER": ('(CO2 OR "carbon dioxide" OR humidity OR "vapor pressure deficit" OR "plant density" OR '
                '"planting density" OR harvest OR pinching OR mycorrhiza OR mycorrhizal OR rhizobacteria OR PGPR)'),
}
SELECT = ("id,doi,title,publication_year,type,language,ids,open_access,best_oa_location,primary_location,"
          "authorships,abstract_inverted_index,is_retracted")


def oa_filter(factor: str, env: bool = True, title_plant: bool = True) -> str:
    parts = [factor, OUTCOME] + ([ENV] if env else [])
    f = "title_and_abstract.search:" + " AND ".join(parts if title_plant else [PLANT] + parts)
    if title_plant:
        f = "title.search:" + PLANT + "," + f
    return f + ",type:article"


def oa_count(flt: str) -> int | None:
    for i in range(5):
        code, js = http_json(OA, {"filter": flt, "per-page": 1}, refresh=True)
        if js and "meta" in js:
            return js["meta"]["count"]
        time.sleep(2 + i)
    return None


def oa_fetch_all(flt: str) -> list[dict]:
    out, cursor = [], "*"
    while cursor:
        code, js = http_json(OA, {"filter": flt, "per-page": 200, "cursor": cursor, "select": SELECT}, refresh=True)
        if not js:
            raise RuntimeError(f"OpenAlex 실패 {code}: {flt[:80]}")
        out.extend(js["results"])
        cursor = js["meta"].get("next_cursor")
        if not js["results"]:
            break
        time.sleep(0.3)
    return out


def pubmed_query() -> str:
    tiab = lambda grp: grp.replace('" OR', '"[tiab] OR').replace(" OR ", " OR ")  # noqa: E731
    fac = " OR ".join(FACTORS.values())
    # PubMed는 단순화한 같은 구조의 검색식을 쓴다(필드 태그만 다름)
    def tag(expr: str) -> str:
        terms = [t.strip() for t in expr.strip("()").split(" OR ")]
        return "(" + " OR ".join(f"{t}[tiab]" for t in terms) + ")"
    factors = "(" + " OR ".join(tag(v) for v in FACTORS.values()) + ")"
    return f"(Ocimum[ti] OR basil[ti]) AND {factors} AND {tag(OUTCOME)} AND {tag(ENV)}"


def main() -> None:
    today = dt.date.today().isoformat()
    runs = {"run_date": today, "catalog_version": "basil-screening-2.1", "sources": [], "notes": []}
    pool: dict[str, dict] = {}

    # 참고 건수: 넓은 검색식(실내·시설 제한 없음, 제목 제한 없음)
    broad = oa_filter("(" + " OR ".join(v.strip("()") for v in FACTORS.values()) + ")", env=False, title_plant=False)
    runs["sources"].append({"source": "OpenAlex", "query_id": "Q-BROAD(참고, 선별 안 함)", "filter": broad,
                            "count": oa_count(broad), "date": today})

    for qid, fac in FACTORS.items():
        flt = oa_filter(fac)
        recs = oa_fetch_all(flt)
        runs["sources"].append({"source": "OpenAlex", "query_id": qid, "filter": flt, "count": len(recs), "date": today})
        for r in recs:
            key = r["id"]
            e = pool.setdefault(key, {"oa": r, "queries": set(), "sources": set()})
            e["queries"].add(qid)
            e["sources"].add("OpenAlex")

    # PubMed 보완
    pq = pubmed_query()
    code, js = http_json("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                         {"db": "pubmed", "term": pq, "retmax": 2000, "retmode": "json"}, refresh=True)
    pmids = js["esearchresult"]["idlist"] if js else []
    runs["sources"].append({"source": "PubMed", "query_id": "Q-PUBMED", "query": pq, "count": len(pmids), "date": today,
                            "status": code})
    by_pmid = {}
    for k, e in pool.items():
        pm = (e["oa"].get("ids") or {}).get("pmid")
        if pm:
            by_pmid[pm.rsplit("/", 1)[-1]] = k
    added_pm = 0
    for pm in pmids:
        if pm in by_pmid:
            pool[by_pmid[pm]]["sources"].add("PubMed")
            continue
        code, w = http_json(f"https://api.openalex.org/works/pmid:{pm}", {"select": SELECT})
        if not w:
            continue
        e = pool.setdefault(w["id"], {"oa": w, "queries": set(), "sources": set()})
        e["queries"].add("Q-PUBMED")
        e["sources"].add("PubMed")
        added_pm += 1
        time.sleep(0.2)
    runs["notes"].append(f"PubMed에서만 찾은 논문 {added_pm}편을 OpenAlex 메타데이터로 보충")

    # Europe PMC 보완(서비스가 응답할 때만)
    eq = pq.replace("[tiab]", "").replace("[ti]", "")
    eq = f"TITLE:(Ocimum OR basil) AND ({eq.split(' AND ', 1)[1]})"
    code, js = http_json("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                         {"query": eq, "format": "json", "pageSize": 1000, "resultType": "lite"}, refresh=True)
    if js and "resultList" in js:
        hits = js["resultList"]["result"]
        runs["sources"].append({"source": "Europe PMC", "query_id": "Q-EPMC", "query": eq, "count": js.get("hitCount"),
                                "date": today})
        dois = {doi_key(e["oa"].get("doi")): k for k, e in pool.items() if e["oa"].get("doi")}
        added = 0
        for h in hits:
            d = doi_key(h.get("doi"))
            if d and d in dois:
                pool[dois[d]]["sources"].add("Europe PMC")
                continue
            if not d:
                continue
            code, w = http_json(f"https://api.openalex.org/works/doi:{d}", {"select": SELECT})
            if not w or w.get("type") != "article":
                continue
            e = pool.setdefault(w["id"], {"oa": w, "queries": set(), "sources": set()})
            e["queries"].add("Q-EPMC")
            e["sources"].add("Europe PMC")
            added += 1
        runs["notes"].append(f"Europe PMC에서만 찾은 논문 {added}편 보충")
    else:
        runs["sources"].append({"source": "Europe PMC", "query_id": "Q-EPMC", "query": eq, "count": None, "date": today,
                                "status": code, "note": "검색 서비스 응답 없음(503 등). 보완 검색 미실시"})

    # 후보 목록과 초록 캐시
    abs_dir = CACHE / "abstracts"
    abs_dir.mkdir(exist_ok=True)
    rows = []
    for k, e in sorted(pool.items(), key=lambda kv: (kv[1]["oa"].get("publication_year") or 0, kv[0])):
        w = e["oa"]
        wid = w["id"].rsplit("/", 1)[-1]
        ab = abstract_from_inverted(w.get("abstract_inverted_index"))
        (abs_dir / f"{wid}.json").write_text(json.dumps({"title": w.get("title") or "", "abstract": ab},
                                                        ensure_ascii=False), encoding="utf-8")
        oa = w.get("open_access") or {}
        best = w.get("best_oa_location") or {}
        prim = (w.get("primary_location") or {}).get("source") or {}
        ids = w.get("ids") or {}
        rows.append({
            "pub_id": wid, "doi": doi_key(w.get("doi")), "pmid": (ids.get("pmid") or "").rsplit("/", 1)[-1] or None,
            "pmcid": (ids.get("pmcid") or "").rsplit("/", 1)[-1] or None,
            "title": w.get("title"), "year": w.get("publication_year"), "venue": prim.get("display_name"),
            "language": w.get("language"), "is_oa": oa.get("is_oa"), "oa_status": oa.get("oa_status"),
            "oa_url": oa.get("oa_url"), "pdf_url": best.get("pdf_url"), "landing_url": best.get("landing_page_url"),
            "license": best.get("license"), "openalex_is_retracted": w.get("is_retracted"),
            "has_abstract": bool(ab),
            "authors": [{"name": (a.get("author") or {}).get("display_name"),
                         "institutions": [i.get("display_name") for i in a.get("institutions") or []]}
                        for a in (w.get("authorships") or [])[:12]],
            "queries": sorted(e["queries"]), "sources": sorted(e["sources"]),
        })
    n = write_jsonl(STAGE_DIR / "03_candidates.jsonl", rows)
    runs["deduplicated_total"] = n
    runs["with_abstract"] = sum(r["has_abstract"] for r in rows)
    (STAGE_DIR / "03_search_runs.json").write_text(json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in runs.items() if k != "sources"}, ensure_ascii=False))
    for s in runs["sources"]:
        print(s["source"], s["query_id"], s["count"])


if __name__ == "__main__":
    main()
