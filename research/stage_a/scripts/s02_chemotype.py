"""2번: 화학형 정리(V3 계산)와 표준 목표 초안(예시), 실현 가능성 1차 판정(R-F1만).

입력: 에이전트1의 조성 추출(저장소 밖 작업 파일, 인자), 캐시의 원문 텍스트(인용 대조용).
출력: 02_chemotype_answers.jsonl  (CriterionAnswer: V1, V2, O2, O3 — 인용 대조 결과 포함)
      02_chemotype_samples.jsonl  (시료별 성분값과 규칙표가 계산한 V3)
      01_target_draft.json        (표준 목표 초안: 핵심 성분 비율, 예시)
      02_rf1.json                 (품종별 R-F1 판정)

표준 목표 규칙(예시, 연구원 검수 대상 Q-T1~Q-T3):
- 핵심 성분: linalool, eugenol, 1,8-cineole, methyl_eugenol(주의 성분, 낮게 유지). 가중치 1, 1, 0.5, 0.5(예시).
- 목표 비율: 제노베제 바질 DOP의 기원으로 서술된 리구리아 재래 계통(W4407413901의 CV1~CV9, SL; 비교 대상으로
  제시된 SP는 제외)의 핵심 성분 함량을 핵심 성분 합 기준 비율(%)로 바꾼 뒤 성분별 중앙값을 다시 닫힘(합 100) 처리.
  이 자료는 헤드스페이스(SPME) 방출 향의 절대 함량이라, 수증기 증류 상대 함량(%)과 측정 정의가 다르다(한계).
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalog import CHEMOTYPE_COMPOUNDS  # noqa: E402
from common import CACHE, STAGE_DIR, criterion_answer, norm_text, read_jsonl, verify_quote, write_jsonl  # noqa: E402
from rules import EX, RULE_VERSION, chemotype_from_v2, feasibility  # noqa: E402

KEY = ["linalool", "eugenol", "1,8-cineole", "methyl_eugenol"]
WEIGHTS = {"linalool": 1.0, "eugenol": 1.0, "1,8-cineole": 0.5, "methyl_eugenol": 0.5}  # 예시
TARGET_SOURCE = ("W4407413901", {"CV1", "CV2", "CV3", "CV4", "CV5", "CV6", "CV7", "CV8", "CV9", "SL"})
NAME = dict(CHEMOTYPE_COMPOUNDS, methyl_eugenol="메틸유제놀형", **{"1,8-cineole": "1,8-시네올형"},
            trans_alpha_bergamotene="α-베르가모텐형")


def main(path: str) -> None:
    rows = read_jsonl(Path(path))
    texts: dict[str, str] = {}
    answers, invalid = [], 0
    samples = {(r["pub_id"], r["sample_id"]): r for r in rows if r["kind"] == "sample"}
    comps = defaultdict(list)
    for r in rows:
        pid = r["pub_id"]
        t = texts.setdefault(pid, norm_text((CACHE / "fulltext" / f"{pid}.txt").read_text(encoding="utf-8")))
        eid = f"{pid}#{r['sample_id']}"
        if r["kind"] == "sample":
            for q, val, qk, lk in [("V1", r["cultivar"], "cultivar_quote", "cultivar_location"),
                                   ("O2", r["O2_method"], "O2_quote", "O2_location"),
                                   ("O3", r["O3_quant"], "O3_quote", "O3_location")]:
                a = criterion_answer(eid, q, answer=None if q == "V1" else val, value=val if q == "V1" else None,
                                     quote=r.get(qk), location=r.get(lk))
                a["validation"] = "OK" if verify_quote(r.get(qk) or "", "", t) else "INVALID_QUOTE"
                invalid += a["validation"] != "OK"
                answers.append(a)
        else:
            ok = verify_quote(r["quote"], "", t) and (r.get("value_as_written") is None or
                                                       norm_text(r["value_as_written"]) in norm_text(r["quote"]))
            invalid += not ok
            a = criterion_answer(eid, "V2", value={"compound": r["compound"], "as_written": r["compound_as_written"],
                                                  "value": r["value"], "below_detection": r.get("below_detection")},
                                 unit=r.get("unit"), quote=r["quote"], location=r["location"])
            a["validation"] = "OK" if ok else "INVALID_QUOTE"
            answers.append(a)
            if ok:
                comps[(pid, r["sample_id"])].append(r)
    write_jsonl(STAGE_DIR / "02_chemotype_answers.jsonl", answers)

    out = []
    for k, s in samples.items():
        cs = comps.get(k, [])
        vals: dict[str, float] = {}
        below: set[str] = set()
        for c in cs:
            if c["value"] is None or c.get("below_detection"):
                below.add(c["compound"])
                continue
            vals[c["compound"]] = max(vals.get(c["compound"], 0.0), float(c["value"]))  # 같은 성분 두 행이면 큰 값(예시)
        below -= set(vals)
        top = sorted(vals.items(), key=lambda x: -x[1])[:3]
        keyed = [(c.replace("other:", ""), v) for c, v in top]
        v3 = chemotype_from_v2(keyed, NAME)
        ksum = sum(vals.get(c, 0.0) for c in KEY)
        key_share = {c: (100 * vals[c] / ksum if c in vals and ksum else 0.0) for c in KEY}
        out.append({"pub_id": k[0], "sample_id": k[1], "cultivar": s["cultivar"], "genovese_label": s["genovese_label"],
                    "condition": s["condition"], "O2": s["O2_method"], "O3": s["O3_quant"], "values": vals,
                    "below_detection": sorted(below), "top3": top, "V3": v3, "key_share_pct": key_share,
                    "rule_version": RULE_VERSION})
    write_jsonl(STAGE_DIR / "02_chemotype_samples.jsonl", out)

    # 표준 목표 초안(예시)
    tset = [o for o in out if o["pub_id"] == TARGET_SOURCE[0] and o["sample_id"] in TARGET_SOURCE[1]]
    med = {c: statistics.median(o["key_share_pct"][c] for o in tset) for c in KEY}
    tot = sum(med.values())
    target = {c: round(100 * med[c] / tot, 2) for c in KEY}
    tdoc = {"status": "초안(예시값). 연구원 첫 검수 때 확정", "basis": "LITERATURE(ESTIMATED)",
            "evidence_ids": [f"{TARGET_SOURCE[0]}#{s}" for s in sorted(TARGET_SOURCE[1])],
            "key_compounds": KEY, "weights": WEIGHTS, "target_share_pct_of_key_sum": target,
            "range_across_samples": {c: [round(min(o["key_share_pct"][c] for o in tset), 2),
                                         round(max(o["key_share_pct"][c] for o in tset), 2)] for c in KEY},
            "measurement": "헤드스페이스 SPME 절대 함량(mg/kg)을 핵심 성분 합 기준 비율로 환산",
            "rule_version": RULE_VERSION}
    (STAGE_DIR / "01_target_draft.json").write_text(json.dumps(tdoc, ensure_ascii=False, indent=1), encoding="utf-8")

    # 1차 판정: 품종(문헌·시료군)별 R-F1. 같은 논문·같은 품종의 시료(재배 조건·시기 반복)는 중앙값.
    groups = defaultdict(list)
    for o in out:
        groups[(o["pub_id"], o["cultivar"])].append(o)
    rf1 = []
    for (pid, cv), os_ in sorted(groups.items()):
        base = {c: statistics.median(o["key_share_pct"][c] for o in os_) for c in KEY}
        det = {c: sum(c in o["values"] for o in os_) for c in KEY}
        # 시료 과반에서 미검출이면 기준 향에서 LOD 미만으로 본다(예시 규칙)
        base_l = {c: (base[c] if det[c] * 2 > len(os_) else 0.0) for c in KEY}
        f = feasibility(target, base_l, WEIGHTS, None, induction_evidence=set(), rules=("R-F1",))
        rf1.append({"pub_id": pid, "cultivar": cv, "n_samples": len(os_), "samples": [o["sample_id"] for o in os_],
                    "genovese_label": os_[0]["genovese_label"], "V3": sorted({o["V3"] for o in os_}),
                    "baseline_share_pct": {c: round(v, 2) for c, v in base_l.items()},
                    "detected_in": det, "verdict": f["verdict_ko"], "rule_trace": f["rule_trace"],
                    "induction_evidence": "없음(1차 판정 시점에는 근거 표가 없다)"})
    (STAGE_DIR / "02_rf1.json").write_text(json.dumps({"rule_version": RULE_VERSION, "lod_rel_percent": EX["lod_rel_percent"],
                                                       "target": target, "results": rf1}, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
    print("invalid quotes", invalid, "samples", len(out))
    print("target", target)
    for r in rf1:
        print(r["pub_id"], r["cultivar"], r["V3"], r["baseline_share_pct"], r["verdict"])


if __name__ == "__main__":
    main(sys.argv[1])
