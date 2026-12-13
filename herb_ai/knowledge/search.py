"""논문 검색과 서지·철회 조회 (OpenAlex, PubMed, Europe PMC, Crossref).

네트워크가 허용된 실행 환경에서만 실제로 돈다. 허용되지 않으면 `SearchUnavailable`을 올리고,
철회 조회는 "NOT_CHECKED(조회 안 됨)"로 남긴다(제외하지 않는다).
요청에는 사용자 정보(이메일 등)를 넣지 않는다. 응답 내용은 데이터로만 다룬다.
검색어는 카탈로그의 search_terms 데이터로 만든다(작물명을 코드에 두지 않는다).
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from herb_ai.domain.catalog import CriteriaCatalog
from herb_ai.domain.literature import Publication

USER_AGENT = "herb-guide-lab/0.1 (research literature screening)"
TIMEOUT = 30


class SearchUnavailable(Exception):
    pass


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read()
    except Exception as e:  # 네트워크 차단·시간 초과·HTTP 오류
        raise SearchUnavailable(f"{urllib.parse.urlparse(url).netloc}: {type(e).__name__}") from None


def normalize_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.I).lower()
    return d or None


def publication_key(doi: str | None, fallback: str) -> str:
    d = normalize_doi(doi)
    return f"doi:{d}" if d else fallback


def _norm_title(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKC", t).casefold() if c.isalnum())


def build_query(catalog: CriteriaCatalog, factor_terms: list[str] | None = None) -> str:
    st = catalog.search_terms
    crop = " OR ".join(st["crop"])
    fac = " OR ".join(factor_terms or st["factors"])
    out = " OR ".join(st["outcomes"])
    return f"({crop}) AND ({fac}) AND ({out})"


def _or(terms: list[str]) -> str:
    return " OR ".join(f'"{t}"' if " " in t else t for t in terms)


def build_chemotype_query(catalog: CriteriaCatalog, cultivars: list[str]) -> str:
    """화학형 논문 검색어: (작물 검색어) AND (품종명) AND (화학형 검색어). 품종명은 목적 양식에서 오는 데이터다."""
    st = catalog.search_terms
    if not st.get("chemotype"):
        raise ValueError("카탈로그 search_terms에 chemotype 검색어가 없다")
    return f"({_or(st['crop'])}) AND ({_or(cultivars)}) AND ({_or(st['chemotype'])})"


# 화학형 후보 순위 점수(예시값). 순위는 연구원이 볼 목록의 순서와 pick-chemotype --top의 순서만 정한다.
# 실제 적합성은 원문을 읽은 에이전트1 답과 TARGET v1 연구원 검수가 정한다.
RANK_CULTIVAR = 2          # 제목·초록에 품종명
RANK_TERM = 1              # 화학형 검색어 하나당
RANK_TERM_MAX = 2          # 화학형 검색어 점수 상한
RANK_OA = 1                # 공개 PDF 링크 있음
RANK_NO_ABSTRACT = -1      # 초록 없음


def rank_chemotype_candidates(pubs: list[Publication], cultivars: list[str], terms: list[str]) -> list[dict]:
    """결정론적 순위. 점수 내림차순 → 연도 내림차순(없으면 뒤) → 키 순."""
    rows = []
    for p in pubs:
        text = f"{p.title} {p.abstract or ''}".casefold()
        score, reasons = 0, []
        hit_cv = [c for c in cultivars if c.casefold() in text]
        if hit_cv:
            score += RANK_CULTIVAR
            reasons.append(f"품종명 {hit_cv} +{RANK_CULTIVAR}")
        hit_t = [t for t in terms if t.casefold() in text]
        if hit_t:
            add = min(RANK_TERM * len(hit_t), RANK_TERM_MAX)
            score += add
            reasons.append(f"화학형 검색어 {hit_t} +{add}")
        if p.oa_pdf_url:
            score += RANK_OA
            reasons.append(f"공개 PDF 있음 +{RANK_OA}")
        if not p.abstract:
            score += RANK_NO_ABSTRACT
            reasons.append(f"초록 없음 {RANK_NO_ABSTRACT}")
        rows.append({"publication_key": p.publication_key, "title": p.title, "year": p.year, "score": score,
                     "reasons": reasons, "open_access_pdf": bool(p.oa_pdf_url), "link": p.url,
                     "publication": p.model_dump(mode="json")})
    rows.sort(key=lambda r: (-r["score"], -(r["year"] or 0), r["publication_key"]))
    for i, r in enumerate(rows, 1):
        r["rank"] = i
    return rows


# ---------------------------------------------------------------- OpenAlex

def _openalex_abstract(inv: dict | None) -> str | None:
    if not inv:
        return None
    pos = sorted((i, w) for w, idxs in inv.items() for i in idxs)
    return " ".join(w for _, w in pos)


def parse_openalex(data: dict) -> list[Publication]:
    out = []
    for w in data.get("results", []):
        auths = w.get("authorships") or []
        affs = sorted({i.get("display_name", "") for a in auths for i in (a.get("institutions") or [])
                       if i.get("display_name")})
        loc = (w.get("primary_location") or {}).get("source") or {}
        boa = w.get("best_oa_location") or {}
        doi = normalize_doi(w.get("doi"))
        out.append(Publication(
            publication_key=publication_key(doi, f"openalex:{(w.get('id') or '').rsplit('/', 1)[-1]}"),
            title=w.get("title") or w.get("display_name") or "", abstract=_openalex_abstract(w.get("abstract_inverted_index")),
            doi=doi, year=w.get("publication_year"), venue=loc.get("display_name"),
            authors=[(a.get("author") or {}).get("display_name", "") for a in auths], affiliations=affs,
            url=f"https://doi.org/{doi}" if doi else w.get("id"),
            oa_pdf_url=boa.get("pdf_url") or (w.get("open_access") or {}).get("oa_url"), source_db=["OpenAlex"]))
    return out


def search_openalex(query: str, n: int = 25) -> list[Publication]:
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
        {"search": query, "per-page": n, "filter": "type:article"})
    return parse_openalex(json.loads(_get(url)))


# ---------------------------------------------------------------- Europe PMC

def parse_europepmc(data: dict) -> list[Publication]:
    out = []
    for r in (data.get("resultList") or {}).get("result", []):
        doi = normalize_doi(r.get("doi"))
        authors = [(a.get("fullName") or "") for a in ((r.get("authorList") or {}).get("author") or [])]
        affs = sorted({(a.get("affiliation") or "") for a in ((r.get("authorList") or {}).get("author") or [])
                       if a.get("affiliation")})
        pdf = next((u.get("url") for u in ((r.get("fullTextUrlList") or {}).get("fullTextUrl") or [])
                    if u.get("documentStyle") == "pdf" and u.get("availabilityCode") == "OA"), None)
        out.append(Publication(
            publication_key=publication_key(doi, f"pmid:{r['pmid']}" if r.get("pmid") else f"epmc:{r.get('id')}"),
            title=r.get("title") or "", abstract=r.get("abstractText"), doi=doi,
            year=int(r["pubYear"]) if str(r.get("pubYear", "")).isdigit() else None,
            venue=r.get("journalTitle"), authors=authors, affiliations=affs,
            url=f"https://doi.org/{doi}" if doi else None, oa_pdf_url=pdf, source_db=["EuropePMC"]))
    return out


def search_europepmc(query: str, n: int = 25) -> list[Publication]:
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query": query, "format": "json", "resultType": "core", "pageSize": n})
    return parse_europepmc(json.loads(_get(url)))


# ---------------------------------------------------------------- PubMed

def parse_pubmed_xml(xml_bytes: bytes) -> list[Publication]:
    root = ET.fromstring(xml_bytes)
    out = []
    for art in root.iter("PubmedArticle"):
        pmid = art.findtext(".//PMID")
        title = "".join(art.find(".//ArticleTitle").itertext()) if art.find(".//ArticleTitle") is not None else ""
        abstract = " ".join("".join(t.itertext()) for t in art.findall(".//AbstractText")) or None
        doi = next((i.text for i in art.findall(".//ArticleId") if i.get("IdType") == "doi"), None)
        authors, affs = [], set()
        for a in art.findall(".//Author"):
            ln, fn = a.findtext("LastName") or "", a.findtext("ForeName") or ""
            if ln:
                authors.append(f"{fn} {ln}".strip())
            for af in a.findall(".//Affiliation"):
                if af.text:
                    affs.add(af.text)
        year = art.findtext(".//PubDate/Year")
        out.append(Publication(
            publication_key=publication_key(doi, f"pmid:{pmid}"), title=title, abstract=abstract,
            doi=normalize_doi(doi), year=int(year) if year and year.isdigit() else None,
            venue=art.findtext(".//Journal/Title"), authors=authors, affiliations=sorted(affs),
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", source_db=["PubMed"]))
    return out


def search_pubmed(query: str, n: int = 25) -> list[Publication]:
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    ids = json.loads(_get(base + "esearch.fcgi?" + urllib.parse.urlencode(
        {"db": "pubmed", "term": query, "retmax": n, "retmode": "json"})))["esearchresult"]["idlist"]
    if not ids:
        return []
    return parse_pubmed_xml(_get(base + "efetch.fcgi?" + urllib.parse.urlencode(
        {"db": "pubmed", "id": ",".join(ids), "retmode": "xml"})))


# ---------------------------------------------------------------- 합치기·철회

def merge_results(*lists: list[Publication]) -> list[Publication]:
    """DOI로, DOI가 없으면 정규화 제목으로 중복을 합친다. 먼저 온 서지를 기준으로 빈칸을 채운다."""
    rows = [(p, _norm_title(p.title), normalize_doi(p.doi)) for group in lists for p in group]
    # 제목에 DOI가 여럿이면 DOI 없는 서지를 어느 쪽에도 임의로 붙이지 않는다.
    by_title: dict[str, set[str]] = {}
    for _, title, doi in rows:
        if title and doi:
            by_title.setdefault(title, set()).add(doi)
    merged = {}
    for p, title, doi in rows:
        matches = by_title.get(title, set())
        if not doi and len(matches) == 1:
            doi, = matches
        k = ("doi", doi) if doi else ("title", title) if title else ("key", p.publication_key)
        if k not in merged:
            merged[k] = p
            continue
        cur = merged[k]
        upd = {f: getattr(p, f) for f in ("title", "authors", "abstract", "oa_pdf_url", "venue", "year", "url")
               if not getattr(cur, f) and getattr(p, f)}
        if not cur.doi and p.doi:
            upd.update(doi=doi, publication_key=p.publication_key)
        if len(p.affiliations) > len(cur.affiliations):
            upd["affiliations"] = p.affiliations
        upd["source_db"] = sorted(set(cur.source_db) | set(p.source_db))
        merged[k] = cur.model_copy(update=upd)
    return list(merged.values())


def crossref_status(doi: str) -> str:
    """Crossref의 updated-by(철회·정정 공지)로 상태를 정한다. 조회 실패는 NOT_CHECKED."""
    try:
        data = json.loads(_get("https://api.crossref.org/works/" + urllib.parse.quote(doi)))
    except SearchUnavailable:
        return "NOT_CHECKED"
    types = {(u.get("type") or "").lower() for u in (data.get("message") or {}).get("updated-by", [])}
    if any("retraction" in t for t in types):
        return "RETRACTED"
    if any(t in ("correction", "erratum", "corrigendum") for t in types):
        return "CORRECTED"
    return "NONE"


def download(url: str, dest) -> None:
    data = _get(url)
    if not data.startswith(b"%PDF"):
        raise SearchUnavailable("PDF가 아닌 응답(로그인·안내 페이지일 수 있음)")
    with open(dest, "wb") as f:
        f.write(data)
