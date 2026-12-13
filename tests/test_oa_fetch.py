"""공개 원문 PDF 대체 경로 시험(fetch-oa, pick-chemotype). 네트워크 없이 내려받기와 조회 응답을 바꿔 끼운다.

검색 DB가 준 링크 하나가 실패하거나 비었을 때:
- 일시 오류(시간 초과, 5xx)는 같은 주소를 다시 시도한다
- DOI로 다른 공개 위치(OpenAlex 위치 전체, Europe PMC·PubMed Central, Unpaywall)를 찾아 차례로 시도한다
- PDF 대신 소개 페이지가 오면 그 페이지의 citation_pdf_url을 따라간다
- 실패하면 원인을 나눠 알린다(공개 원문 없음 / 공개 위치는 있으나 자동으로 못 받음 / 위치를 찾지 못함)
수치(시도 횟수, 대기, 주소 상한)는 예시값이다.
"""
import json

import pytest

from herb_ai.domain.literature import Publication
from herb_ai.knowledge import search as S
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_a.pipeline import StageA, fill_sheet
from tests.fixtures.stage_a import papers as F
from tests.test_chemotype_search import tiny_pdf

PDF = tiny_pdf("basil essential oil linalool")
LANDING = (b'<html><head><meta name="citation_title" content="x">'
           b'<meta content="/article/pdf/1.pdf?a=1&amp;b=2" name="citation_pdf_url"></head></html>')


def pub(oa=None, doi="10.1/x"):
    return Publication(publication_key=f"doi:{doi}", title="t", doi=doi, oa_pdf_url=oa,
                       url=f"https://doi.org/{doi}", source_db=["OpenAlex"])


class Net:
    """주소별 응답 표. 값: bytes(그 내용 반환) 또는 예외 목록(호출마다 하나씩 꺼내 쓰고, 다 쓰면 마지막 것을 반복)."""

    def __init__(self, table):
        self.table, self.calls = table, []

    def fetch(self, url, accept="application/json"):
        self.calls.append(url)
        v = self.table.get(url)
        if v is None:
            raise S.SearchUnavailable(f"{url}: HTTPError 404")
        if isinstance(v, list):
            item = v.pop(0) if len(v) > 1 else v[0]
            if isinstance(item, Exception):
                raise item
            v = item
        return v, url


@pytest.fixture
def net(monkeypatch):
    def install(table, lookup=None):
        n = Net(table)
        monkeypatch.setattr(S, "_fetch", n.fetch)
        monkeypatch.setattr(S, "RETRY_DELAY", 0)
        if lookup is not None:
            monkeypatch.setattr(S, "lookup_pdf_locations", lambda doi: lookup)
        return n
    return install


def LK(pdfs=(), pages=(), is_oa=None, errors=None):
    return {"pdf_urls": list(pdfs), "landing_urls": list(pages), "is_oa": is_oa, "errors": errors or {}}


def test_html_meta_pdf_link_any_attribute_order_and_relative():
    assert S.pdf_url_from_html(LANDING, "https://pub.example/a/1") == "https://pub.example/article/pdf/1.pdf?a=1&b=2"
    assert S.pdf_url_from_html(b"<meta name='citation_pdf_url' content='https://x/y.pdf'>", "https://a") == \
        "https://x/y.pdf"
    assert S.pdf_url_from_html(b"<html>no meta</html>", "https://a") is None


def test_stored_link_works_without_lookup(net, tmp_path, monkeypatch):
    n = net({"https://oa/a.pdf": PDF})
    monkeypatch.setattr(S, "lookup_pdf_locations", lambda doi: pytest.fail("조회하지 않아야 한다"))
    r = S.fetch_open_pdf(pub("https://oa/a.pdf"), tmp_path / "d.pdf")
    assert r["ok"] and r["source"] == "검색 DB 링크" and (tmp_path / "d.pdf").read_bytes() == PDF
    assert n.calls == ["https://oa/a.pdf"]


def test_transient_error_is_retried_but_permanent_is_not(net, tmp_path):
    n = net({"https://oa/a.pdf": [S.SearchUnavailable("europepmc.org: HTTPError 503", transient=True), PDF]},
            lookup=LK())
    assert S.fetch_open_pdf(pub("https://oa/a.pdf"), tmp_path / "d.pdf")["ok"]
    assert n.calls == ["https://oa/a.pdf"] * 2
    n = net({"https://oa/b.pdf": [S.SearchUnavailable("x: HTTPError 403")]}, lookup=LK())
    r = S.fetch_open_pdf(pub("https://oa/b.pdf"), tmp_path / "d.pdf")
    assert not r["ok"] and n.calls == ["https://oa/b.pdf"]           # 403은 다시 시도하지 않는다


def test_falls_back_to_other_open_locations(net, tmp_path):
    lk = LK(pdfs=[("OpenAlex", "https://repo/a.pdf"), ("PubMed Central", "https://pmc/a/pdf/")], is_oa=True)
    n = net({"https://pmc/a/pdf/": PDF}, lookup=lk)
    r = S.fetch_open_pdf(pub("https://europepmc.org/render"), tmp_path / "d.pdf")
    assert r["ok"] and r["source"] == "PubMed Central"
    assert n.calls == ["https://europepmc.org/render", "https://repo/a.pdf", "https://pmc/a/pdf/"]
    assert [t["kind"] for t in r["tried"]] == ["pdf", "pdf", "pdf"]


def test_landing_page_instead_of_pdf_follows_citation_pdf_url(net, tmp_path):
    """검색 DB 링크가 PDF가 아니라 소개 페이지를 돌려준 경우(예: 'PDF가 아닌 응답')."""
    n = net({"https://pub.example/a/1": LANDING, "https://pub.example/article/pdf/1.pdf?a=1&b=2": PDF}, lookup=LK())
    r = S.fetch_open_pdf(pub("https://pub.example/a/1"), tmp_path / "d.pdf")
    assert r["ok"] and r["source"] == "검색 DB 링크 소개 페이지"
    assert n.calls == ["https://pub.example/a/1", "https://pub.example/article/pdf/1.pdf?a=1&b=2"]


def test_no_link_uses_doi_landing_page(net, tmp_path):
    n = net({"https://doi.org/10.1/x": LANDING, "https://doi.org/article/pdf/1.pdf?a=1&b=2": PDF},
            lookup=LK(pages=[("DOI", "https://doi.org/10.1/x")]))
    r = S.fetch_open_pdf(pub(None), tmp_path / "d.pdf")
    assert r["ok"] and r["source"] == "DOI 소개 페이지" and n.calls[0] == "https://doi.org/10.1/x"


def test_url_limit_and_no_duplicate_attempts(net, tmp_path, monkeypatch):
    monkeypatch.setattr(S, "MAX_PDF_URLS", 3)
    lk = LK(pdfs=[("OpenAlex", "https://a/1.pdf"), ("OpenAlex", "https://a/1.pdf")]
            + [("OpenAlex", f"https://a/{i}.pdf") for i in range(2, 9)])
    n = net({}, lookup=lk)
    assert not S.fetch_open_pdf(pub("https://a/0.pdf"), tmp_path / "d.pdf")["ok"]
    assert n.calls == ["https://a/0.pdf", "https://a/1.pdf", "https://a/2.pdf"]


def test_lookup_collects_openalex_europepmc_and_unpaywall_only_with_email(monkeypatch):
    oa = {"open_access": {"is_oa": True},
          "best_oa_location": {"is_oa": True, "pdf_url": "https://repo/best.pdf", "landing_page_url": "https://repo/l"},
          "locations": [{"is_oa": False, "pdf_url": "https://paywall/x.pdf"},
                        {"is_oa": True, "pdf_url": "https://mirror/b.pdf"}]}
    epmc = {"resultList": {"result": [{"pmcid": "PMC123", "isOpenAccess": "Y", "fullTextUrlList": {"fullTextUrl": []}}]}}
    upw = {"is_oa": True, "best_oa_location": {"url_for_pdf": "https://upw/c.pdf"}, "oa_locations": []}
    seen = []

    def get(url):
        seen.append(url)
        if "openalex" in url:
            return json.dumps(oa).encode()
        if "europepmc" in url:
            return json.dumps(epmc).encode()
        if "unpaywall" in url:
            return json.dumps(upw).encode()
        raise AssertionError(url)

    monkeypatch.setattr(S, "_get", get)
    monkeypatch.delenv(S.UNPAYWALL_EMAIL_ENV, raising=False)
    r = S.lookup_pdf_locations("10.1/x")
    urls = [u for _, u in r["pdf_urls"]]
    assert urls[:2] == ["https://repo/best.pdf", "https://mirror/b.pdf"] and "https://paywall/x.pdf" not in urls
    assert "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC123/pdf/" in urls
    assert r["landing_urls"][-1] == ("DOI", "https://doi.org/10.1/x") and r["is_oa"] is True
    assert not any("unpaywall" in u for u in seen)                     # 이메일을 설정하지 않으면 조회하지 않는다
    monkeypatch.setenv(S.UNPAYWALL_EMAIL_ENV, "lab@example.org")
    assert ("Unpaywall", "https://upw/c.pdf") in S.lookup_pdf_locations("10.1/x")["pdf_urls"]


def test_lookup_failure_is_recorded_not_raised(monkeypatch):
    monkeypatch.setattr(S, "_get", lambda url: (_ for _ in ()).throw(S.SearchUnavailable("h: URLError", True)))
    r = S.lookup_pdf_locations("10.1/x")
    assert set(r["errors"]) == {"OpenAlex", "Europe PMC"} and r["is_oa"] is None
    assert r["landing_urls"] == [("DOI", "https://doi.org/10.1/x")]
    assert S.lookup_pdf_locations(None)["landing_urls"] == []


@pytest.fixture
def stage(tmp_path):
    st = StageA(tmp_path / "p", tmp_path / "c", MockLLMClient(F.registry()), actor="SIMULATED")
    fill_sheet(st.submit_form(F.FORM), "APPROVED", "sim")
    st.apply_review("REQUIREMENTS", 1)
    return st


def test_stage_messages_classify_failure_and_audit(stage, net):
    net({}, lookup=LK(is_oa=False))
    assert stage._fetch_oa_one("doi:10.1/x", pub(None)).startswith("공개 원문 없음")
    net({}, lookup=LK(pdfs=[("OpenAlex", "https://a/1.pdf")], is_oa=True))
    m = stage._fetch_oa_one("doi:10.1/x", pub(None))
    assert m.startswith("받지 못함: 공개 PDF 주소 1곳") and "브라우저로 받아 add-source" in m
    net({}, lookup=LK())
    assert "공개 원문 위치를 찾지 못함" in stage._fetch_oa_one("doi:10.1/x", pub(None))
    net({}, lookup=LK(errors={"OpenAlex": "api.openalex.org: URLError"}))
    assert "공개 원문 조회 실패: OpenAlex" in stage._fetch_oa_one("doi:10.1/x", pub(None))
    net({"https://a/1.pdf": PDF}, lookup=LK(pdfs=[("OpenAlex", "https://a/1.pdf")], is_oa=True))
    assert stage._fetch_oa_one("doi:10.1/x", pub(None)) == "받음(OpenAlex)"
    assert stage.corpus.get("doi:10.1/x") is not None
    assert not list(stage.corpus.root.rglob("download.pdf"))           # 임시 파일은 지운다
    events = [json.loads(line) for line in (stage.dir / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    fetch = [e for e in events if e.get("event") == "SOURCE_FETCH"]
    assert len(fetch) == 5 and fetch[-1]["result"] == "받음(OpenAlex)"
    assert fetch[-1]["tried"][0]["url"] == "https://a/1.pdf"
