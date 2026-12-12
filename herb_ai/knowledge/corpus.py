"""원문 저장소. 원문(PDF)과 뽑은 글자는 git이 무시하는 `corpus/` 아래에만 둔다.

사용자 결정(2026-12-11): 필요한 답과 인용을 다 뽑은 뒤 원문은 지운다. 지운 뒤에도 남는 것은
논문 링크, 원문 해시, 답과 인용문, 인용 대조 결과다. 원문을 지운 뒤에는 인용을 다시 대조할 수 없고,
다시 하려면 링크로 원문을 다시 받아야 한다.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from herb_ai.core.hashing import file_sha256, content_hash


class SourceText(BaseModel):
    model_config = ConfigDict(extra="forbid")
    publication_key: str
    kind: str                      # PDF / TEXT / ABSTRACT
    pages: list[str]
    source_hash: str               # 원문 파일(또는 글자) 해시
    origin: str                    # 파일 이름 또는 URL


class Corpus:
    def __init__(self, root: Path):
        self.root = Path(root)

    def dir_for(self, key: str) -> Path:
        if not key or not key.strip() or key in (".", ".."):
            raise ValueError("원문 키가 비었거나 잘못되었다")
        # 이전 형식은 '/'와 '_'를 구분하지 못했다. 일치하는 기존 원문만 재사용한다.
        legacy = self.root / "".join(c if c.isalnum() or c in "._-" else "_" for c in key)
        path = self.root / ("key=" + content_hash(key).split(":")[1])
        if not path.exists() and len(legacy.name.encode()) <= 255 and (legacy / "pages.json").is_file():
            if json.loads((legacy / "pages.json").read_text(encoding="utf-8"))["publication_key"] == key:
                return legacy
        return path

    def add_pdf(self, key: str, pdf_path: Path) -> SourceText:
        import pdfplumber  # 지연 import: PDF가 없을 때는 필요 없다

        pdf_path = Path(pdf_path)
        d = self.dir_for(key)
        d.mkdir(parents=True, exist_ok=True)
        dest = d / "original.pdf"
        with pdfplumber.open(pdf_path) as pdf:
            pages = [(p.extract_text() or "") for p in pdf.pages]
        if pdf_path.resolve() != dest.resolve():
            shutil.copyfile(pdf_path, dest)
        st = SourceText(publication_key=key, kind="PDF", pages=pages,
                        source_hash=file_sha256(dest), origin=pdf_path.name)
        self._save(st)
        return st

    def add_text(self, key: str, pages: list[str], origin: str, kind: str = "TEXT") -> SourceText:
        st = SourceText(publication_key=key, kind=kind, pages=pages,
                        source_hash=content_hash(pages), origin=origin)
        self.dir_for(key).mkdir(parents=True, exist_ok=True)
        self._save(st)
        return st

    def _save(self, st: SourceText) -> None:
        (self.dir_for(st.publication_key) / "pages.json").write_text(
            st.model_dump_json(indent=1), encoding="utf-8")

    def get(self, key: str) -> SourceText | None:
        p = self.dir_for(key) / "pages.json"
        if not p.exists():
            return None
        src = SourceText.model_validate_json(p.read_text(encoding="utf-8"))
        return src if src.publication_key == key else None

    def purge(self, key: str, expected_hash: str) -> bool:
        d = self.dir_for(key)
        src = self.get(key)
        if not src or src.source_hash != expected_hash or d.is_symlink():
            return False
        if src.kind == "PDF":
            pdf = d / "original.pdf"
            if not pdf.is_file() or file_sha256(pdf) != expected_hash:
                return False
            pdf.unlink()
        elif content_hash(src.pages) != expected_hash:
            return False
        (d / "pages.json").unlink()
        if not any(d.iterdir()):
            d.rmdir()
        return True
