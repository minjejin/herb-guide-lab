"""지식 DB(단계안 18번, 최소형). 구현 결정 docs/decisions/stage_e_paired.md 8장.

- 위치: `<프로젝트 폴더들의 부모>/_knowledge/`. 객체는 `objects/<해시>.json`(내용 주소), 목록은 `manifest.jsonl`
  (줄마다 앞 줄 해시를 담는 해시 사슬). 같은 내용은 다시 넣지 않는다(중복 무시).
- 종류: EXPERIMENT(E 작기 자료 요약), VERDICT(종합 판정), GUIDE(발행한 생장 가이드), REPORT(보고서만 발행).
- 가상 재배 시설 자료가 섞인 항목은 test_only=True로 둔다. `find_guide`는 기본으로 test_only를 돌려주지 않는다.
- 동시 쓰기 잠금은 미룸(한 연구실 한 사용자 가정).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from herb_ai.core.hashing import canonical_json, content_hash
from herb_ai.core.audit import utcnow

Kind = Literal["EXPERIMENT", "VERDICT", "GUIDE", "REPORT"]
KINDS = ("EXPERIMENT", "VERDICT", "GUIDE", "REPORT")
GENESIS = "sha256:" + "0" * 64


class KnowledgeError(ValueError):
    """지식 DB 사슬·객체가 맞지 않는다."""


class KnowledgeStore:
    def __init__(self, root: Path | str):
        self.root = Path(root)

    @property
    def manifest(self) -> Path:
        return self.root / "manifest.jsonl"

    def _obj(self, h: str) -> Path:
        return self.root / "objects" / f"{h.split(':', 1)[-1]}.json"

    def entries(self) -> list[dict]:
        if not self.manifest.exists():
            return []
        return [json.loads(x) for x in self.manifest.read_text(encoding="utf-8").splitlines() if x.strip()]

    def put(self, kind: str, project_id: str, payload, *, test_only: bool, meta: dict | None = None) -> dict:
        """객체를 넣고 목록 줄을 돌려준다. 같은 (종류, 프로젝트, 내용)이 이미 있으면 그 줄을 돌려준다."""
        if kind not in KINDS:
            raise KnowledgeError(f"알 수 없는 지식 DB 종류 {kind}")
        body = json.loads(canonical_json(payload))
        h = content_hash(body)
        rows = self.entries()
        for r in rows:
            if (r["kind"], r["project_id"], r["object_hash"]) == (kind, project_id, h):
                return r
        p = self._obj(h)
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            p.write_text(canonical_json(body), encoding="utf-8")
        prev = rows[-1]["entry_hash"] if rows else GENESIS
        row = {"seq": len(rows) + 1, "kind": kind, "project_id": project_id, "object_hash": h,
               "test_only": bool(test_only), "meta": dict(meta or {}), "saved_at": utcnow(), "prev": prev}
        row["entry_hash"] = content_hash(row)
        with self.manifest.open("a", encoding="utf-8") as f:
            f.write(canonical_json(row) + "\n")
        return row

    def get(self, object_hash: str) -> dict:
        p = self._obj(object_hash)
        if not p.exists():
            raise KnowledgeError(f"객체 {object_hash}가 없다")
        body = json.loads(p.read_text(encoding="utf-8"))
        if content_hash(body) != object_hash:
            raise KnowledgeError(f"객체 {object_hash}의 내용이 해시와 다르다")
        return body

    def verify(self) -> dict:
        """사슬과 객체 해시를 모두 다시 계산한다."""
        problems, prev = [], GENESIS
        rows = self.entries()
        for i, r in enumerate(rows, start=1):
            body = {k: v for k, v in r.items() if k != "entry_hash"}
            if r.get("seq") != i:
                problems.append(f"{i}번째 줄 번호가 {r.get('seq')}다")
            if r.get("prev") != prev:
                problems.append(f"{i}번째 줄의 앞 줄 해시가 다르다")
            if content_hash(body) != r.get("entry_hash"):
                problems.append(f"{i}번째 줄 내용이 해시와 다르다")
            try:
                self.get(r["object_hash"])
            except KnowledgeError as e:
                problems.append(str(e))
            prev = r.get("entry_hash")
        return {"ok": not problems, "n": len(rows), "head": prev, "problems": problems}

    def find_guide(self, cultivar: str, target_id: str, *, include_test: bool = False) -> list[dict]:
        """품종·목표 ID가 같은 발행 생장 가이드(최근 것부터). 기본으로 TEST_ONLY는 빼고 돌려준다."""
        out = []
        for r in reversed(self.entries()):
            if r["kind"] != "GUIDE" or (r["test_only"] and not include_test):
                continue
            g = self.get(r["object_hash"])
            if g.get("validity", {}).get("cultivar") == cultivar and g.get("target_id") == target_id:
                out.append(g)
        return out
