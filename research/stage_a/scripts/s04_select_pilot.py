"""4번 시범 추출 대상 선정(결정론). 질문표 ⑦ 시범 운영: 광 실험, 양액 실험, 엘리시터·스트레스 실험을 고르게 30편.

규칙(예시, 연구원 검수 대상 Q-P1):
1. 대상: 선별 판정 "포함", OA, 마이크로그린 태그 없음.
2. 분야: S6 요인으로 광(광량·광질·광주기·UV) / 양액(EC·개별 양분) / 엘리시터·스트레스(엘리시터·염·관수·생물자극제·온도).
   한 논문이 여러 분야면 광 → 양액 → 엘리시터·스트레스 순서로 첫 분야에 넣는다.
3. 분야 안 순서: (a) 초록에 향 용어(essential oil, volatile, linalool 등)가 있음, (b) S9 식물공장·생장상,
   (c) S8 수경, (d) pub_id 사전순. 점수 높은 순.
4. 분야마다 원문을 받을 수 있는 논문 10편을 채운다(원문 없음은 건너뛰고 기록).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, STAGE_DIR, read_jsonl, write_jsonl  # noqa: E402
from fulltext import get_fulltext  # noqa: E402

DOMAINS = {
    "광": {"light_intensity", "light_quality", "photoperiod", "UV"},
    "양액": {"EC_nutrient_concentration", "individual_nutrient"},
    "엘리시터·스트레스": {"elicitor", "salinity", "irrigation_drought", "biostimulant", "temperature"},
}
AROMA = re.compile(r"essential oil|volatile|linalool|eugenol|estragole|methyl chavicol|aroma|terpen", re.I)
PER_DOMAIN = 10


def main() -> None:
    res = [r for r in read_jsonl(STAGE_DIR / "03_screening_result.jsonl")
           if r["decision"] == "포함" and r["is_oa"] and "마이크로그린 범위" not in r["tags"]]
    cands = {r["pub_id"]: r for r in read_jsonl(STAGE_DIR / "03_candidates.jsonl")}
    pools = {d: [] for d in DOMAINS}
    for r in res:
        fs = set(r["S6"] or [])
        for d, s in DOMAINS.items():
            if fs & s:
                ab = json.loads((CACHE / "abstracts" / f"{r['pub_id']}.json").read_text())
                score = (bool(AROMA.search(ab["title"] + " " + ab["abstract"])),
                         r["S9"] == "plant_factory_growth_chamber", str(r["S8"]).startswith("hydroponic"))
                pools[d].append((score, r["pub_id"]))
                break
    picked, log = [], []
    for d, pool in pools.items():
        pool.sort(key=lambda x: (tuple(-int(v) for v in x[0]), x[1]))
        n = 0
        for score, pid in pool:
            if n >= PER_DOMAIN:
                break
            m = get_fulltext(cands[pid])
            log.append({"domain": d, "pub_id": pid, "score": score, "fulltext": m["status"], "source": m["source"],
                        "tried": m.get("tried")})
            if m["status"] == "OK":
                picked.append({"pub_id": pid, "domain": d, "doi": cands[pid]["doi"], "title": cands[pid]["title"],
                               "fulltext_source": m["source"], "fulltext_url": m["url"]})
                n += 1
        print(d, "후보", len(pool), "선정", n)
    write_jsonl(STAGE_DIR / "04_pilot_selection.jsonl", picked)
    write_jsonl(STAGE_DIR / "04_pilot_selection_log.jsonl", log)


if __name__ == "__main__":
    main()
