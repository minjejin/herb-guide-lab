"""화학형 논문 자동 검색(search-chemotype)과 등록(pick-chemotype) 시험. 네트워크 없이 검색·내려받기를 바꿔 끼운다.

검색은 Python(OpenAlex·Europe PMC·PubMed), 순위는 Python 규칙(예시값)이다. 등록 뒤 적합성은 에이전트1(chemotype)과
TARGET v1 연구원 검수가 정한다. 여기서는 모의 LLM과 SIMULATED 연구원을 쓴다.
"""
import json

import pytest

from herb_ai.domain.literature import Publication
from herb_ai.knowledge import search as S
from herb_ai.knowledge.catalogs import load_catalog
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_a import cli as a_cli
from herb_ai.stage_a.pipeline import StageA, StageError, fill_sheet
from tests.fixtures.stage_a import papers as F

CAT = load_catalog("basil-screening-2.2")
CV = F.FORM["candidate_cultivars"]
TERMS = CAT.search_terms["chemotype"]


def tiny_pdf(text: str) -> bytes:
    """pdfplumber가 글자를 뽑을 수 있는 한 쪽짜리 PDF(시험용)."""
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    return bytes(out)


def P(key, title, abstract=None, year=2020, oa=None):
    return Publication(publication_key=key, title=title, abstract=abstract, year=year, doi=key.removeprefix("doi:"),
                       oa_pdf_url=oa, url=f"https://doi.org/{key.removeprefix('doi:')}", source_db=["OpenAlex"])


cv = CV[0]
HITS = [
    P("doi:10.1/a", f"Essential oil composition of basil cv. {cv}", f"GC-MS of {cv} leaves.", 2019,
      "https://oa.example/a.pdf"),                                                    # 2 + 2 + 1 = 5
    P("doi:10.1/b", f"Chemotype of {cv} basil", "Volatile composition by GC-MS.", 2021),   # 2 + 2 = 4
    P("doi:10.1/c", "Basil yield under LED", "Fresh weight increased.", 2022, "https://oa.example/c.pdf"),  # 1
    P("doi:10.1/d", f"{cv} basil chemical composition", None, 2018, "https://oa.example/broken.pdf"),  # 2+1+1-1=3
    P("doi:10.1/e", f"Essential oil composition of {cv}", "GC-MS chemotype data.", 2023,
      "https://oa.example/e.pdf"),                                                    # 2 + 2 + 1 = 5, 더 최근
]


@pytest.fixture
def net(monkeypatch):
    """검색은 OpenAlex만 결과를 내고 Europe PMC는 실패, PubMed는 0건. 내려받기는 broken.pdf만 PDF가 아니다."""
    calls = {"query": [], "download": []}

    def openalex(q, n):
        calls["query"].append(q)
        return HITS[:n]

    def europepmc(q, n):
        raise S.SearchUnavailable("www.ebi.ac.uk: URLError")

    def download(url, dest):
        calls["download"].append(url)
        if "broken" in url:
            raise S.SearchUnavailable("PDF가 아닌 응답(로그인·안내 페이지일 수 있음)")
        with open(dest, "wb") as f:
            f.write(tiny_pdf(f"{cv} essential oil linalool"))

    monkeypatch.setattr(S, "search_openalex", openalex)
    monkeypatch.setattr(S, "search_europepmc", europepmc)
    monkeypatch.setattr(S, "search_pubmed", lambda q, n: [])
    monkeypatch.setattr(S, "download", download)
    # 대체 경로 조회(DOI로 공개 위치 찾기)는 네트워크에 나가지 않게 빈 결과로 바꾼다. 대체 경로 시험은 test_oa_fetch.py
    monkeypatch.setattr(S, "lookup_pdf_locations",
                        lambda doi: {"pdf_urls": [], "landing_urls": [], "is_oa": None, "errors": {}})
    monkeypatch.setattr(S, "RETRY_DELAY", 0)
    return calls


@pytest.fixture
def stage(tmp_path):
    st = StageA(tmp_path / "p", tmp_path / "c", MockLLMClient(F.registry()), actor="SIMULATED")
    fill_sheet(st.submit_form(F.FORM), "APPROVED", "sim")
    st.apply_review("REQUIREMENTS", 1)
    return st


def test_query_has_crop_cultivar_and_chemotype_terms():
    q = S.build_chemotype_query(CAT, CV)
    assert all(t in q for t in CAT.search_terms["crop"]) and cv in q
    assert '"essential oil composition"' in q and "chemotype" in q
    assert q.count(" AND ") == 2


def test_screening_payload_does_not_include_chemotype_terms():
    """선별(에이전트1) 입력은 기존 검색어 그대로다. 화학형 검색어는 화학형 검색 전용이다."""
    import herb_ai.agents.agent1_research as A1
    seen = {}

    class Spy(MockLLMClient):
        def structured(self, **kw):
            seen["user"] = kw["user"]
            return super().structured(**kw)

    A1.screen_publication(HITS[0], CAT, Spy())
    assert "chemotype" not in json.loads(seen["user"].split("<data>\n")[1].split("\n</data>")[0])["search_terms"]


def test_rank_scores_ties_and_reasons():
    rows = S.rank_chemotype_candidates(HITS, CV, TERMS)
    assert [r["publication_key"] for r in rows] == ["doi:10.1/e", "doi:10.1/a", "doi:10.1/b", "doi:10.1/d",
                                                    "doi:10.1/c"]
    assert [r["score"] for r in rows] == [5, 5, 4, 3, 1]
    assert [r["rank"] for r in rows] == [1, 2, 3, 4, 5]
    d = next(r for r in rows if r["publication_key"] == "doi:10.1/d")
    assert any("초록 없음" in x for x in d["reasons"]) and any("품종명" in x for x in d["reasons"])
    assert rows == S.rank_chemotype_candidates(list(reversed(HITS)), CV, TERMS)   # 입력 순서와 무관


def test_requires_requirements_approval(tmp_path, net):
    st = StageA(tmp_path / "p", tmp_path / "c", MockLLMClient(), actor="SIMULATED")
    st.submit_form(F.FORM)
    with pytest.raises(StageError):
        st.search_chemotype()
    with pytest.raises(StageError):
        st.pick_chemotype()


def test_search_records_errors_and_does_not_register(stage, net):
    r = stage.search_chemotype(n=5)
    assert r["n"] == 5 and r["counts"] == {"openalex": 5, "pubmed": 0} and set(r["errors"]) == {"europepmc"}
    assert r["top"][0]["publication_key"] == "doi:10.1/e"
    assert stage.publications() == {}                                   # 검색만 하고 등록은 하지 않는다
    saved = json.loads((stage.dir / "chemotype_search.json").read_text(encoding="utf-8"))
    assert saved["query"] == net["query"][0] and len(saved["candidates"]) == 5
    assert (stage.dir / "reviews" / "CHEMOTYPE_candidates.csv").exists()


def test_pick_top_registers_only_downloaded_then_chemotype_runs(stage, net):
    stage.search_chemotype(n=5)
    r = stage.pick_chemotype(top=3)
    # 순위: e(받음) a(받음) b(공개 PDF 없음, 건너뜀) d(PDF 아님, 건너뜀) c(받음) → 3편 채우고 멈춤
    assert r["picked"] == ["doi:10.1/e", "doi:10.1/a", "doi:10.1/c"]
    assert r["result"]["doi:10.1/b"].startswith("건너뜀") and r["result"]["doi:10.1/d"].startswith("건너뜀")
    roles = json.loads((stage.dir / "roles.json").read_text(encoding="utf-8"))
    assert set(roles) == set(r["picked"]) and all(v == ["CHEMOTYPE"] for v in roles.values())
    assert all(stage.corpus.get(k) is not None for k in r["picked"])
    assert not list(stage.corpus.root.rglob("download.pdf"))           # 임시 파일은 지운다
    # 이어서 기존 흐름: 에이전트1 화학형 답(모의) → 1차 판정 → TARGET v1 검수지
    sheet = stage.run_chemotype()
    assert sheet.name == "TARGET_v1.json"


def test_pick_keys_registers_and_guides_add_source(stage, net):
    stage.search_chemotype(n=5)
    r = stage.pick_chemotype(keys=["doi:10.1/b", "doi:10.1/a"])
    assert r["mode"] == "KEYS" and set(r["picked"]) == {"doi:10.1/a", "doi:10.1/b"}
    assert "add-source --key doi:10.1/b" in r["result"]["doi:10.1/b"]
    assert stage.corpus.get("doi:10.1/a") is not None and stage.corpus.get("doi:10.1/b") is None
    with pytest.raises(StageError, match="원문이 없다"):                  # 원문을 넣기 전에는 chemotype이 멈춘다
        stage.run_chemotype()
    with pytest.raises(StageError, match="검색 결과에 없는"):
        stage.pick_chemotype(keys=["doi:10.9/none"])


def test_pick_without_search_and_nothing_downloadable(stage, net, monkeypatch):
    with pytest.raises(StageError, match="search-chemotype"):
        stage.pick_chemotype()
    stage.search_chemotype(n=5)
    monkeypatch.setattr(S, "download", lambda url, dest: (_ for _ in ()).throw(S.SearchUnavailable("x: Timeout")))
    r = stage.pick_chemotype(top=2)
    assert r["picked"] == [] and "pick-chemotype --keys" in r["result"]["안내"]


def test_cli_search_and_pick(tmp_path, net, capsys):
    st = StageA(tmp_path / "projects" / "X", tmp_path / "corpus" / "X", MockLLMClient(), actor="SIMULATED")
    fill_sheet(st.submit_form({**F.FORM, "project_id": "X"}), "APPROVED", "sim")
    st.apply_review("REQUIREMENTS", 1)
    base = ["--project", "X", "--projects-dir", str(tmp_path / "projects"), "--corpus-dir", str(tmp_path / "corpus")]
    assert a_cli.main(["search-chemotype", "-n", "5"] + base) == 0
    out = capsys.readouterr().out
    assert "CHEMOTYPE_candidates.csv" in out and "doi:10.1/e" in out
    assert a_cli.main(["pick-chemotype", "--keys", "doi:10.1/a, doi:10.1/e"] + base) == 0
    assert set(json.loads(capsys.readouterr().out)["picked"]) == {"doi:10.1/a", "doi:10.1/e"}
    assert a_cli.main(["pick-chemotype", "--top", "0"] + base) == 2
