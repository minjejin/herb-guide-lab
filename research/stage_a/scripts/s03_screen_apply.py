"""3번 선별: 에이전트1 답(S1~S9) 검증 → 규칙표로 포함·참고·제외 계산.

입력: 에이전트1 답 JSONL(저장소 밖 작업 폴더, 인자로 경로들), 03_candidates.jsonl, 캐시의 제목·초록.
출력: 03_screening.jsonl (검증된 CriterionAnswer + 검증 결과), 03_screening_result.jsonl (논문별 판정),
      03_screening_summary.json (건수)

검증(명세 7.6 2~3단계, 0.5.2): 질문 ID가 카탈로그에 있는지, 선택지 안의 값인지, 인용문이 제목·초록에 글자 그대로
있는지. 인용문이 맞지 않으면 그 답을 무효(INVALID_QUOTE)로 표시하고 재추출 목록에 넣는다.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import QUESTIONS  # noqa: E402
from common import CACHE, STAGE_DIR, norm_text, read_jsonl, verify_quote, write_jsonl  # noqa: E402
from rules import RULE_VERSION, screening_decision  # noqa: E402

SQ = [f"S{i}" for i in range(1, 10)]


def validate(a: dict, src_norm: str) -> str:
    q = QUESTIONS.get(a.get("question_id"))
    if not q:
        return "UNKNOWN_QUESTION"
    if q["type"] == "choice" and a.get("answer") not in q["options"]:
        return "OPTION_OUT_OF_RANGE"
    if q["type"] == "list":
        vals = a.get("value") or []
        if not isinstance(vals, list):
            return "LIST_EXPECTED"
        for v in vals:
            if v not in q["options"] and not str(v).startswith("other:"):
                return "OPTION_OUT_OF_RANGE"
    if a.get("quote"):
        return "OK" if verify_quote(a["quote"], "", src_norm) else "INVALID_QUOTE"
    if a.get("answer") not in (None, "unclear") and q["type"] == "choice" and a.get("unclear_kind") is None:
        return "MISSING_QUOTE"
    return "OK"


def main(paths: list[str]) -> None:
    cands = {r["pub_id"]: r for r in read_jsonl(STAGE_DIR / "03_candidates.jsonl")}
    answers = []
    for p in paths:
        answers.extend(read_jsonl(Path(p)))
    by_pub: dict[str, dict[str, dict]] = {}
    stats = Counter()
    out = []
    for a in answers:
        pid = a["experiment_id"]
        ab = json.loads((CACHE / "abstracts" / f"{pid}.json").read_text(encoding="utf-8"))
        src = norm_text(ab["title"] + " " + ab["abstract"])
        v = validate(a, src)
        stats[v] += 1
        rec = dict(a)
        rec["validation"] = v
        out.append(rec)
        if v == "OK":
            by_pub.setdefault(pid, {})[a["question_id"]] = a
    write_jsonl(STAGE_DIR / "03_screening.jsonl", out)

    results = []
    for pid, c in cands.items():
        ans = by_pub.get(pid, {})
        missing = [q for q in SQ if q not in ans]
        d = screening_decision(ans)
        if missing:
            d["tags"].append("답 무효·누락: " + ",".join(missing))
        g = lambda q: (ans.get(q) or {})  # noqa: E731
        results.append({
            "pub_id": pid, "doi": c["doi"], "year": c["year"], "title": c["title"], "decision": d["decision"],
            "tags": d["tags"], "reasons": d["reasons"], "rule_trace": d["rule_trace"], "rule_version": RULE_VERSION,
            "S4": g("S4").get("value"), "S5": g("S5").get("answer"), "S6": g("S6").get("value"),
            "S7": g("S7").get("answer"), "S8": g("S8").get("answer"), "S9": g("S9").get("answer"),
            "is_oa": c["is_oa"], "has_abstract": c["has_abstract"], "queries": c["queries"],
            "review_status": "연구원 검수 대기(미검수 초안)",
        })
    write_jsonl(STAGE_DIR / "03_screening_result.jsonl", results)
    summ = {
        "candidates": len(cands), "answers": len(answers), "validation": dict(stats),
        "decision": dict(Counter(r["decision"] for r in results)),
        "included_oa": sum(r["decision"] == "포함" and bool(r["is_oa"]) for r in results),
        "S5": dict(Counter(str(r["S5"]) for r in results)),
        "S9_included": dict(Counter(str(r["S9"]) for r in results if r["decision"] == "포함")),
        "S8_included": dict(Counter(str(r["S8"]) for r in results if r["decision"] == "포함")),
        "factor_included": dict(Counter(f for r in results if r["decision"] == "포함" for f in (r["S6"] or []))),
        "tags": dict(Counter(t.split(":")[0] for r in results for t in r["tags"])),
        "rule_version": RULE_VERSION,
    }
    (STAGE_DIR / "03_screening_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
