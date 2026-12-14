"""지식 DB(knowledge.store) 단위 시험: 내용 주소 객체, 해시 사슬, 중복 무시, 변조 탐지, TEST_ONLY 제외."""
from __future__ import annotations

import json

import pytest

from herb_ai.knowledge.store import KnowledgeError, KnowledgeStore


def guide(gid, cultivar="CV-A", target="TGT-1"):
    return {"guide_id": gid, "target_id": target, "validity": {"cultivar": cultivar}}


def test_put_dedupe_and_verify(tmp_path):
    s = KnowledgeStore(tmp_path / "_knowledge")
    a = s.put("EXPERIMENT", "P1", {"x": 1}, test_only=True)
    b = s.put("EXPERIMENT", "P1", {"x": 1}, test_only=True)
    assert a == b and len(s.entries()) == 1
    s.put("GUIDE", "P1", guide("G1"), test_only=False)
    v = s.verify()
    assert v["ok"] and v["n"] == 2 and v["head"] == s.entries()[-1]["entry_hash"]
    with pytest.raises(KnowledgeError):
        s.put("SECRET", "P1", {}, test_only=False)


def test_tamper_is_detected(tmp_path):
    s = KnowledgeStore(tmp_path)
    r = s.put("VERDICT", "P1", {"outcome": "E_CONFIRMED"}, test_only=True)
    p = s._obj(r["object_hash"])
    p.write_text(json.dumps({"outcome": "REPORT_ONLY"}), encoding="utf-8")
    assert not s.verify()["ok"]
    s2 = KnowledgeStore(tmp_path / "b")
    s2.put("VERDICT", "P1", {"n": 1}, test_only=True)
    s2.put("VERDICT", "P1", {"n": 2}, test_only=True)
    lines = s2.manifest.read_text(encoding="utf-8").splitlines()
    s2.manifest.write_text("\n".join(lines[1:]) + "\n", encoding="utf-8")       # 앞 줄 삭제
    assert not s2.verify()["ok"]


def test_find_guide_skips_test_only_by_default(tmp_path):
    s = KnowledgeStore(tmp_path)
    s.put("GUIDE", "P1", guide("G1"), test_only=True)
    s.put("GUIDE", "P2", guide("G2"), test_only=False)
    s.put("GUIDE", "P3", guide("G3", cultivar="CV-B"), test_only=False)
    assert [g["guide_id"] for g in s.find_guide("CV-A", "TGT-1")] == ["G2"]
    assert [g["guide_id"] for g in s.find_guide("CV-A", "TGT-1", include_test=True)] == ["G2", "G1"]
