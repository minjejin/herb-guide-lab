"""오픈 액세스 원문 수집과 텍스트 변환. 원문은 저장소 밖 캐시(CACHE/fulltext)에만 둔다.

순서: PMC(JATS XML, NCBI efetch) → 출판사 HTML(MDPI·Frontiers 등, 허용 주소일 때) → OA PDF(pdftotext, 쪽 표시).
텍스트에는 위치 표시를 넣는다: PDF는 `[[p. N]]`, XML·HTML은 `[[sec: 제목]]`, `[[Table N]]`, `[[Figure N]]`.
에이전트1의 `location`은 이 표시를 따른다(XML·HTML 원문에는 쪽 번호가 없으므로 절·표 번호로 적는다).

실행: python fulltext.py <pub_id> ...   (03_candidates.jsonl의 pub_id)
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, STAGE_DIR, http_get, http_json, read_jsonl  # noqa: E402

FT = CACHE / "fulltext"
FT.mkdir(exist_ok=True)
BROWSER_UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) herb-guide-lab-literature-script/0.1"}


def _itertext(el) -> str:
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def jats_to_text(xml: str) -> str:
    root = ET.fromstring(xml)
    art = root.find(".//article") if root.tag != "article" else root
    if art is None:
        art = root
    out = []
    t = art.find(".//article-meta/title-group/article-title")
    if t is not None:
        out.append("[[sec: title]] " + _itertext(t))
    ab = art.find(".//article-meta/abstract")
    if ab is not None:
        out.append("[[sec: Abstract]] " + _itertext(ab))
    body = art.find(".//body")
    if body is None:
        return "\n".join(out)

    def walk(el, path):
        for ch in el:
            tag = ch.tag
            if tag == "sec":
                ti = ch.find("title")
                lab = ch.find("label")
                name = ((lab.text + " ") if lab is not None and lab.text else "") + (_itertext(ti) if ti is not None else "")
                out.append(f"[[sec: {name}]]")
                walk(ch, path + [name])
            elif tag == "p":
                out.append(_itertext(ch))
            elif tag in ("table-wrap", "fig"):
                lab = ch.find("label")
                labt = _itertext(lab) if lab is not None else tag
                cap = ch.find("caption")
                out.append(f"[[{labt}]] " + (_itertext(cap) if cap is not None else ""))
                for tr in ch.iter("tr"):
                    cells = [_itertext(c) for c in tr if c.tag in ("td", "th")]
                    out.append(" | ".join(cells))
                for fn in ch.iter("table-wrap-foot"):
                    out.append(_itertext(fn))
            elif tag in ("list",):
                out.append(_itertext(ch))
            else:
                walk(ch, path)
    walk(body, [])
    # 본문 밖에 떠 있는 표(floats-group)
    for fl in art.iter("floats-group"):
        walk(fl, [])
    return "\n".join(x for x in out if x)


def html_to_text(h: str) -> str:
    """출판사 HTML → 텍스트. 표는 행 단위로 남기고 제목(h2~h4)·표 번호를 위치 표시로 넣는다."""
    h = re.sub(r"(?is)<(script|style|noscript|svg|nav|header|footer)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?is)<h[1-4][^>]*>(.*?)</h[1-4]>", lambda m: "\n[[sec: " + re.sub("<[^>]+>", "", m.group(1)).strip() + "]]\n", h)
    h = re.sub(r"(?is)<caption[^>]*>(.*?)</caption>", lambda m: "\n[[" + re.sub("<[^>]+>", "", m.group(1)).strip()[:300] + "]]\n", h)
    h = re.sub(r"(?is)</t[dh]>", " | ", h)
    h = re.sub(r"(?is)</(p|tr|div|li|table)>", "\n", h)
    h = re.sub(r"(?is)<br\s*/?>", "\n", h)
    h = re.sub(r"(?s)<[^>]+>", " ", h)
    h = html.unescape(h)
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in h.splitlines()]
    return "\n".join(l for l in lines if l)


def pdf_to_text(data: bytes) -> str:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "a.pdf"
        p.write_bytes(data)
        info = subprocess.run(["pdfinfo", str(p)], capture_output=True, text=True).stdout
        m = re.search(r"Pages:\s+(\d+)", info)
        n = int(m.group(1)) if m else 0
        pages = []
        for i in range(1, n + 1):
            t = subprocess.run(["pdftotext", "-layout", "-f", str(i), "-l", str(i), str(p), "-"],
                               capture_output=True, text=True).stdout
            pages.append(f"[[p. {i}]]\n{t}")
        return "\n".join(pages)


def _pmc_xml(pmcid: str) -> str | None:
    code, body = http_get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
                          {"db": "pmc", "id": pmcid.replace("PMC", ""), "retmode": "xml"}, suffix=".xml")
    if code == 200 and "<body" in body:
        return body
    return None


def _pmcid_from_doi(doi: str) -> str | None:
    code, js = http_json("https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/", {"ids": doi, "format": "json"})
    if js:
        for r in js.get("records", []):
            if r.get("pmcid"):
                return r["pmcid"]
    return None


def get_fulltext(rec: dict) -> dict:
    """반환 {pub_id, status: OK|NO_FULLTEXT, source, url, chars}. 텍스트는 FT/<pub_id>.txt."""
    pid = rec["pub_id"]
    outp = FT / f"{pid}.txt"
    metap = FT / f"{pid}.meta.json"
    if outp.exists() and metap.exists():
        return json.loads(metap.read_text())
    tried = []
    text, src, url = None, None, None
    pmcid = rec.get("pmcid") or (_pmcid_from_doi(rec["doi"]) if rec.get("doi") else None)
    if pmcid and not str(pmcid).upper().startswith("PMC"):
        pmcid = "PMC" + str(pmcid)
    if pmcid:
        xml = _pmc_xml(pmcid)
        tried.append(f"PMC {pmcid}: {'ok' if xml else 'no body'}")
        if xml:
            try:
                text, src, url = jats_to_text(xml), "PMC JATS XML", f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
            except ET.ParseError as e:
                tried.append(f"PMC parse error {e}")
    doi = rec.get("doi") or ""
    if not text and doi.startswith("10.3390/"):          # MDPI
        code, body = http_get(f"https://www.mdpi.com/resolve?doi={doi}", None, suffix=".html")
        land = None
        if code == 200:
            m = re.search(r'<link rel="canonical" href="([^"]+)"', body)
            land = m.group(1) if m else None
        if land:
            code, body = http_get(land + "/htm", None, suffix=".html", headers=BROWSER_UA, tries=2, timeout=30)
            tried.append(f"MDPI htm {code}")
            if code == 200 and len(body) > 20000:
                text, src, url = html_to_text(body), "MDPI HTML", land + "/htm"
    if not text and doi.startswith("10.3389/"):          # Frontiers
        code, body = http_get(f"https://www.frontiersin.org/articles/{doi}/full", None, suffix=".html", headers=BROWSER_UA, tries=2, timeout=30)
        tried.append(f"Frontiers {code}")
        if code == 200 and len(body) > 20000:
            text, src, url = html_to_text(body), "Frontiers HTML", f"https://www.frontiersin.org/articles/{doi}/full"
    if not text:
        for u in [rec.get("pdf_url"), rec.get("oa_url")]:
            if not u:
                continue
            code, data = http_get(u, None, suffix=".bin", binary=True, headers=BROWSER_UA, tries=2, timeout=30)
            tried.append(f"{u[:60]} {code}")
            if code == 200 and data[:5] == b"%PDF-":
                text, src, url = pdf_to_text(data), "OA PDF", u
                break
    meta = {"pub_id": pid, "status": "OK" if text and len(text) > 5000 else "NO_FULLTEXT", "source": src, "url": url,
            "chars": len(text or ""), "tried": tried}
    if meta["status"] == "OK":
        outp.write_text(text, encoding="utf-8")
    metap.write_text(json.dumps(meta, ensure_ascii=False))
    return meta


def load_text(pub_id: str) -> str:
    p = FT / f"{pub_id}.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""


if __name__ == "__main__":
    cands = {r["pub_id"]: r for r in read_jsonl(STAGE_DIR / "03_candidates.jsonl")}
    extra = {r["pub_id"]: r for r in read_jsonl(STAGE_DIR / "02_chemotype_sources.jsonl")}
    for pid in sys.argv[1:]:
        rec = cands.get(pid) or extra.get(pid)
        print(json.dumps(get_fulltext(rec), ensure_ascii=False))
