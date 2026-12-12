"""검색 응답 해석과 병합(네트워크 없이, 손으로 만든 작은 응답 표본)."""
from herb_ai.knowledge.catalogs import load_catalog
from herb_ai.knowledge.groups import assign_groups, author_key
from herb_ai.knowledge.search import (
    build_query, merge_results, normalize_doi, parse_europepmc, parse_openalex, parse_pubmed_xml,
)

OPENALEX = {"results": [{
    "id": "https://openalex.org/W1", "doi": "https://doi.org/10.1/ABC", "title": "Far-red and herb volatiles",
    "publication_year": 2023, "primary_location": {"source": {"display_name": "J. Test"}},
    "authorships": [{"author": {"display_name": "A Kim"}, "institutions": [{"display_name": "Uni X"}]}],
    "abstract_inverted_index": {"Far-red": [0], "raised": [1], "volatiles.": [2]},
    "best_oa_location": {"pdf_url": "https://example.org/a.pdf"}}]}
EPMC = {"resultList": {"result": [{
    "doi": "10.1/abc", "pmid": "99", "title": "Far-red and herb volatiles", "abstractText": "x",
    "authorList": {"author": [{"fullName": "Kim A", "affiliation": "Uni X"}]}, "pubYear": "2023"}]}}
PUBMED = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>77</PMID><Article>
<Journal><Title>J. P</Title></Journal><ArticleTitle>Nutrient EC and growth</ArticleTitle>
<Abstract><AbstractText>EC changed growth.</AbstractText></Abstract>
<AuthorList><Author><LastName>Lee</LastName><ForeName>Min</ForeName></Author></AuthorList></Article>
</MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">10.2/XYZ</ArticleId></ArticleIdList>
</PubmedData></PubmedArticle></PubmedArticleSet>"""


def test_parsers_and_merge():
    oa = parse_openalex(OPENALEX)
    assert oa[0].publication_key == "doi:10.1/abc" and oa[0].abstract == "Far-red raised volatiles."
    assert oa[0].oa_pdf_url == "https://example.org/a.pdf" and oa[0].url == "https://doi.org/10.1/abc"
    ep = parse_europepmc(EPMC)
    pm = parse_pubmed_xml(PUBMED)
    assert pm[0].publication_key == "doi:10.2/xyz" and pm[0].authors == ["Min Lee"]
    merged = merge_results(oa, ep, pm)
    assert len(merged) == 2
    m = next(p for p in merged if p.publication_key == "doi:10.1/abc")
    assert m.source_db == ["EuropePMC", "OpenAlex"]


def test_doi_and_query():
    assert normalize_doi("https://dx.doi.org/10.5/AbC") == "10.5/abc"
    q = build_query(load_catalog("basil-screening-2.2"))
    assert q.count(" AND ") == 2


def test_groups():
    from herb_ai.domain.literature import Publication
    assert author_key("Kim, Min-Jung") == author_key("Min-Jung Kim") == "kim m"
    pubs = [Publication(publication_key=k, title=k, authors=a, affiliations=f) for k, a, f in [
        ("a", ["X One", "Y Park"], ["U1"]), ("b", ["Z Two", "Y Park"], ["U1"]), ("c", ["Q Lee"], ["U1"])]]
    g, amb = assign_groups(pubs)
    assert g["a"] == g["b"] != g["c"]
    assert amb and set(amb[0]["publications"]) <= {"a", "b", "c"}
    g2, _ = assign_groups(pubs, merges=[["a", "c"]])
    assert g2["a"] == g2["c"]


def test_merge_respects_doi_and_non_latin_titles():
    from herb_ai.domain.literature import Publication
    a = Publication(publication_key="doi:10/a", title="같은 제목", authors=["김지수"], doi="10/a")
    b = Publication(publication_key="doi:10/b", title=a.title, authors=["박지민"], doi="10/b")
    x = Publication(publication_key="x", title=a.title, abstract="본문", source_db=["DB"])
    y = Publication(publication_key="y", title="다른 제목")
    assert len(merge_results([a, b])) == 2
    assert len(merge_results([x, b, a])) == 3
    assert len(merge_results([x, y])) == 2
    assert len(merge_results([x.model_copy(update={"title": ""}), y.model_copy(update={"title": ""})])) == 2
    for group in [[x, a], [a, x]]:
        merged, = merge_results(group)
        assert merged.publication_key == a.publication_key and merged.doi == a.doi and merged.abstract == "본문"
    groups, _ = assign_groups([a, b])
    assert len(set(groups.values())) == 2


def test_openalex_preserves_boolean_search(monkeypatch):
    from urllib.parse import parse_qs, urlparse
    from herb_ai.knowledge import search
    urls = []
    monkeypatch.setattr(search, "_get", lambda url: urls.append(url) or b'{"results":[]}')
    q = build_query(load_catalog("basil-screening-2.2"))
    search.search_openalex(q)
    assert parse_qs(urlparse(urls[0]).query)["search"] == [q]
