"""논문 검색과 서지·철회 조회 (OpenAlex, PubMed, Europe PMC, Crossref).

네트워크가 허용된 실행 환경에서만 실제로 돈다. 허용되지 않으면 `SearchUnavailable`을 올리고,
철회 조회는 "NOT_CHECKED(조회 안 됨)"로 남긴다(제외하지 않는다).
요청에는 사용자 정보(이메일 등)를 넣지 않는다. 응답 내용은 데이터로만 다룬다.
검색어는 카탈로그의 search_terms 데이터로 만든다(작물명을 코드에 두지 않는다).
"""
from __future__ import annotations

import html
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from herb_ai.domain.catalog import CriteriaCatalog
from herb_ai.domain.literature import Publication

USER_AGENT = "herb-guide-lab/0.1 (research literature screening)"
TIMEOUT = 30


class SearchUnavailable(Exception):
    """네트워크 차단·시간 초과·HTTP 오류. transient는 다시 시도할 만한 일시 오류인지(시간 초과, 연결 오류, 429, 5xx)."""

    def __init__(self, msg: str, transient: bool = False):
        super().__init__(msg)
        self.transient = transient


class NotPdf(SearchUnavailable):
    """PDF가 아닌 응답(논문 소개 페이지, 로그인 페이지 등). 본문과 최종 주소를 남겨 PDF 링크를 찾는 데 쓴다."""

    def __init__(self, msg: str, body: bytes = b"", final_url: str = ""):
        super().__init__(msg)
        self.body, self.final_url = body, final_url


def _fetch(url: str, accept: str = "application/json") -> tuple[bytes, str]:
    """응답 본문과 (넘겨받기를 따라간 뒤의) 최종 주소."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    host = urllib.parse.urlparse(url).netloc
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.read(), r.geturl()
    except urllib.error.HTTPError as e:
        raise SearchUnavailable(f"{host}: HTTPError {e.code}", transient=e.code == 429 or e.code >= 500) from None
    except Exception as e:  # 네트워크 차단·시간 초과·연결 오류
        raise SearchUnavailable(f"{host}: {type(e).__name__}", transient=True) from None


def _get(url: str) -> bytes:
    return _fetch(url)[0]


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
    data, final = _fetch(url, accept="application/pdf,*/*;q=0.8")
    if not data.lstrip()[:5].startswith(b"%PDF"):
        raise NotPdf("PDF가 아닌 응답(로그인·안내 페이지일 수 있음)", body=data[:2_000_000], final_url=final)
    with open(dest, "wb") as f:
        f.write(data)


# ---------------------------------------------------------------- 공개 원문 찾기(대체 경로)
# 검색 DB가 준 공개 PDF 링크 하나가 실패하거나 비어 있을 때 다른 공개 위치를 차례로 시도한다.
# 공개(오픈 액세스) 원문만 찾는다. 유료 원문을 우회해서 받지 않는다. 아래 수치는 예시값이다.
DOWNLOAD_ATTEMPTS = 2      # 같은 주소에서 일시 오류(시간 초과, 연결 오류, 429, 5xx)일 때 시도 횟수
RETRY_DELAY = 2.0          # 다시 시도하기 전 기다리는 초
MAX_PDF_URLS = 8           # 논문 한 편에 시도할 PDF 주소 수 상한(소개 페이지에서 찾은 주소 포함)
UNPAYWALL_EMAIL_ENV = "HERB_UNPAYWALL_EMAIL"   # Unpaywall은 연락용 이메일을 요구한다. 설정한 경우에만 조회한다

_META_PDF = re.compile(r"<meta\b[^>]*>", re.I)


def pdf_url_from_html(body: bytes, base_url: str) -> str | None:
    """논문 소개 페이지의 citation_pdf_url 메타 태그(학술지 공통 서지 태그)에서 PDF 주소를 찾는다."""
    text = body.decode("utf-8", errors="replace")
    for tag in _META_PDF.findall(text):
        if re.search(r"""name\s*=\s*["']citation_pdf_url["']""", tag, re.I):
            m = re.search(r"""content\s*=\s*["']([^"']+)["']""", tag, re.I)
            if m:
                return urllib.parse.urljoin(base_url, html.unescape(m.group(1).strip()))
    return None


def _openalex_locations(doi: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]], bool | None]:
    w = json.loads(_get("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi)))
    pdfs, pages = [], []
    locs = [w.get("best_oa_location") or {}] + list(w.get("locations") or [])
    for loc in locs:
        if not loc.get("is_oa"):
            continue
        if loc.get("pdf_url"):
            pdfs.append(("OpenAlex", loc["pdf_url"]))
        if loc.get("landing_page_url"):
            pages.append(("OpenAlex", loc["landing_page_url"]))
    return pdfs, pages, (w.get("open_access") or {}).get("is_oa")


def _europepmc_locations(doi: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]], bool | None]:
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query": f'DOI:"{doi}"', "format": "json", "resultType": "core", "pageSize": 1})
    res = (json.loads(_get(url)).get("resultList") or {}).get("result") or []
    pdfs, is_oa = [], None
    for r in res:
        for u in ((r.get("fullTextUrlList") or {}).get("fullTextUrl") or []):
            if u.get("documentStyle") == "pdf" and u.get("availabilityCode") == "OA" and u.get("url"):
                pdfs.append(("Europe PMC", u["url"]))
        pmcid = r.get("pmcid")
        if pmcid and r.get("isOpenAccess") == "Y":
            is_oa = True
            pdfs.append(("PubMed Central", f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmcid}/pdf/"))
            pdfs.append(("Europe PMC", f"https://europepmc.org/articles/{pmcid}?pdf=render"))
    return pdfs, [], is_oa


def _unpaywall_locations(doi: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]], bool | None]:
    email = os.environ.get(UNPAYWALL_EMAIL_ENV, "").strip()
    if not email:
        return [], [], None
    d = json.loads(_get(f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi)}?"
                        + urllib.parse.urlencode({"email": email})))
    pdfs, pages = [], []
    for loc in [d.get("best_oa_location") or {}] + list(d.get("oa_locations") or []):
        if loc.get("url_for_pdf"):
            pdfs.append(("Unpaywall", loc["url_for_pdf"]))
        if loc.get("url_for_landing_page"):
            pages.append(("Unpaywall", loc["url_for_landing_page"]))
    return pdfs, pages, d.get("is_oa")


def lookup_pdf_locations(doi: str | None) -> dict:
    """DOI로 공개 원문 위치를 모은다: OpenAlex 위치 전체, Europe PMC·PubMed Central, Unpaywall(이메일 설정 때),
    DOI 소개 페이지. 조회 실패는 errors에 남기고 나머지로 진행한다.
    is_oa: 어느 한 곳이라도 공개라고 하면 True, 조회된 곳이 모두 아니라고 하면 False, 알 수 없으면 None."""
    out = {"pdf_urls": [], "landing_urls": [], "is_oa": None, "errors": {}}
    if not doi:
        return out
    flags = []
    for name, fn in (("OpenAlex", _openalex_locations), ("Europe PMC", _europepmc_locations),
                     ("Unpaywall", _unpaywall_locations)):
        try:
            pdfs, pages, oa = fn(doi)
        except (SearchUnavailable, ValueError, KeyError, TypeError, AttributeError) as e:
            out["errors"][name] = str(e) or type(e).__name__
            continue
        out["pdf_urls"] += pdfs
        out["landing_urls"] += pages
        if oa is not None:
            flags.append(bool(oa))
    out["landing_urls"].append(("DOI", f"https://doi.org/{doi}"))
    out["is_oa"] = True if any(flags) else (False if flags else None)
    return out


def _try_pdf(url: str, dest) -> tuple[bool, str, NotPdf | None]:
    """한 주소에서 PDF를 받는다. 일시 오류면 DOWNLOAD_ATTEMPTS번까지 다시 시도한다."""
    last = ""
    for i in range(max(1, DOWNLOAD_ATTEMPTS)):
        try:
            download(url, dest)
            return True, "받음", None
        except NotPdf as e:
            return False, str(e), e
        except SearchUnavailable as e:
            last = str(e)
            if not getattr(e, "transient", False) or i + 1 >= DOWNLOAD_ATTEMPTS:
                break
            time.sleep(RETRY_DELAY)
    return False, last, None


def fetch_open_pdf(pub: Publication, dest) -> dict:
    """공개 원문 PDF를 여러 공개 위치에서 차례로 받아 본다. 결과: ok, source, url, tried, is_oa, lookup_errors.
    순서: 검색 DB가 준 링크 → DOI로 조회한 PDF 위치 → 소개 페이지의 citation_pdf_url. 같은 주소는 한 번만 시도한다."""
    tried: list[dict] = []
    seen: set[str] = set()
    res = {"ok": False, "source": None, "url": None, "tried": tried, "is_oa": None, "lookup_errors": {}}

    def attempt(source: str, url: str) -> bool:
        if not url or url in seen or len(seen) >= MAX_PDF_URLS:
            return False
        seen.add(url)
        ok, msg, notpdf = _try_pdf(url, dest)
        tried.append({"source": source, "url": url, "result": msg, "kind": "pdf"})
        if ok:
            res.update(ok=True, source=source, url=url)
            return True
        if notpdf is not None and notpdf.body:      # PDF 대신 소개 페이지가 왔으면 그 페이지의 PDF 링크를 따라간다
            inner = pdf_url_from_html(notpdf.body, notpdf.final_url or url)
            if inner and attempt(f"{source} 소개 페이지", inner):
                return True
        return False

    if pub.oa_pdf_url and attempt("검색 DB 링크", pub.oa_pdf_url):
        return res
    loc = lookup_pdf_locations(pub.doi)
    res.update(is_oa=loc["is_oa"], lookup_errors=loc["errors"])
    for source, url in loc["pdf_urls"]:
        if attempt(source, url):
            return res
    for source, page in loc["landing_urls"]:
        if len(seen) >= MAX_PDF_URLS:
            break
        try:
            body, final = _fetch(page, accept="text/html,application/xhtml+xml,*/*;q=0.8")
        except SearchUnavailable as e:
            tried.append({"source": f"{source} 소개 페이지", "url": page, "result": str(e), "kind": "page"})
            continue
        if body.lstrip()[:5].startswith(b"%PDF"):        # 소개 페이지 주소가 곧바로 PDF를 준 경우
            seen.add(page)
            with open(dest, "wb") as f:
                f.write(body)
            tried.append({"source": source, "url": page, "result": "받음", "kind": "pdf"})
            res.update(ok=True, source=source, url=page)
            return res
        inner = pdf_url_from_html(body, final or page)
        if not inner:
            tried.append({"source": f"{source} 소개 페이지", "url": page, "result": "PDF 링크 표시 없음",
                          "kind": "page"})
        elif attempt(f"{source} 소개 페이지", inner):
            return res
    return res
