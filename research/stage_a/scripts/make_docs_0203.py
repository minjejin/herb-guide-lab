"""02_chemotype.md, 03_search_log.md 생성(데이터 파일에서 표를 만든다). 실행: python make_docs_0203.py"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import STAGE_DIR as D, read_jsonl  # noqa: E402

BANNER = "> **연구원 검수 대기(미검수 초안).** 에이전트1 역할(Claude)이 답하고 Python 규칙표가 계산한 결과다. 수치·임계값은 모두 예시값이며, 연구원 검수로 결과가 바뀔 수 있다.\n"
KO_S5 = {"treatment_experiment": "처리 실험", "observational": "관측", "review_meta": "종설·메타분석",
         "method_mechanism": "분석법·기전", "other": "기타", "unclear": "불명확", "None": "답 없음"}
KO_S9 = {"plant_factory_growth_chamber": "식물공장·생장상", "greenhouse": "온실", "field": "노지", "unclear": "불명확"}


def doc03() -> str:
    runs = json.loads((D / "03_search_runs.json").read_text())
    summ = json.loads((D / "03_screening_summary.json").read_text())
    res = read_jsonl(D / "03_screening_result.jsonl")
    L = ["# 3번 검색과 1차 선별 기록", "", BANNER,
         f"- 실행일: {runs['run_date']} · 질문 카탈로그 `{runs['catalog_version']}` · 규칙표 `{summ['rule_version']}`",
         "- 재현: `python research/stage_a/scripts/s01_search.py` → 에이전트1 답(S1~S9) → `s03_screen_apply.py <답 파일>`",
         "", "## 1. 검색", "",
         "검색 범위(기본안, 검수 질문 Q-S1): 제목에 *Ocimum* 또는 basil이 있고, 제목·초록에 (요인 용어) AND (결과 용어) AND "
         "(실내·시설 재배 용어)가 있는 학술 논문. 질문표 ⑦의 기본 검색 범위(Web of Science·Scopus 등, 시설 제한 없음)보다 좁다. "
         "이 세션에서 쓸 수 있는 검색원이 OpenAlex·PubMed·Europe PMC뿐이고, 연구실 시험 시설과 가까운 문헌을 먼저 보려는 시범 범위다.", "",
         "| 검색원 | 검색식 ID | 건수 | 비고 |", "|---|---|---|---|"]
    for s in runs["sources"]:
        L.append(f"| {s['source']} | {s['query_id']} | {s['count'] if s['count'] is not None else '실패'} | {s.get('note', '')} |")
    L += ["", f"중복 제거 뒤 후보 **{runs['deduplicated_total']}편**(초록 있음 {runs['with_abstract']}편). " + " ".join(runs["notes"]), "",
          "검색식 원문(OpenAlex filter, PubMed term)은 `03_search_runs.json`에 그대로 있다.", "",
          "## 2. 1차 선별(제목·초록)", "",
          "에이전트1이 논문마다 S1~S9에 답하고 답마다 제목·초록 인용문을 붙였다. Python이 인용문을 제목·초록과 자동 대조했다.", "",
          f"- 답 {summ['answers']}개 중 검증 통과 {summ['validation'].get('OK', 0)}개. 인용 불일치 {summ['validation'].get('INVALID_QUOTE', 0)}개, "
          f"인용 누락 {summ['validation'].get('MISSING_QUOTE', 0)}개는 무효로 표시하고 다시 추출했다(재추출 2개 모두 통과, 무효 기록도 `03_screening.jsonl`에 남김).",
          "", "### 규칙표(예시, 질문표 ①)", "",
          "| 순서 | 조건 | 판정 |", "|---|---|---|",
          "| 1 | S1 = 아니오 | 제외 |", "| 2 | S2 = 아니오 | 제외 |", "| 3 | S3 = 예 | 제외 |",
          "| 4 | S5 = 처리 실험 | 포함(본 근거) |", "| 5 | S5 = 종설·메타분석 | 참고(인용 추적 태그) |",
          "| 6 | S5 = 관측, 분석법·기전 | 참고(참고 태그) |", "| 7 | S5 = 기타 | 참고(연구원 확인 태그, 예시 규칙) |",
          "| 8 | S5 = 불명확, 또는 S1·S2 불명확 | 포함 + 원문 확인 태그(불명확은 제외 사유가 아니다) |",
          "| 9 | S7 = 마이크로그린 | 마이크로그린 범위 태그 |", "",
          "### 결과", "", "| 판정 | 편수 |", "|---|---|"]
    for k in ("포함", "참고", "제외"):
        L.append(f"| {k} | {summ['decision'].get(k, 0)} |")
    L += ["", f"포함 가운데 오픈 액세스 {summ['included_oa']}편.", "",
          "| S5 연구 유형 | 편수 |", "|---|---|"] + [f"| {KO_S5.get(k, k)} | {v} |" for k, v in summ["S5"].items()]
    L += ["", "| 포함 논문의 S9 시설 | 편수 |", "|---|---|"] + [f"| {KO_S9.get(k, k)} | {v} |" for k, v in summ["S9_included"].items()]
    fac = Counter()
    for k, v in summ["factor_included"].items():
        fac["기타" if k.startswith("other:") else k] += v
    L += ["", "| 포함 논문의 S6 요인(중복 계산) | 편수 |", "|---|---|"] + [f"| {k} | {v} |" for k, v in fac.most_common()]
    L += ["", "태그: " + ", ".join(f"{k} {v}" for k, v in summ["tags"].items()), "",
          "### 제외·참고 논문", "", "| 판정 | 사유·태그 | 연도 | 제목 | DOI |", "|---|---|---|---|---|"]
    for r in sorted(res, key=lambda r: (r["decision"], r["title"] or "")):
        if r["decision"] != "포함":
            L.append(f"| {r['decision']} | {'; '.join(r['reasons'] or r['tags'])} | {r['year']} | {(r['title'] or '')[:90].replace('|', '/')} | {r['doi'] or r['pub_id']} |")
    L += ["", "포함 논문 전체 목록과 답은 `03_screening_result.jsonl`, `03_screening.jsonl`에 있다.", ""]
    return "\n".join(L)


def doc02() -> str:
    rf1 = json.loads((D / "02_rf1.json").read_text())
    tgt = json.loads((D / "01_target_draft.json").read_text())
    srcs = read_jsonl(D / "02_chemotype_sources.jsonl")
    searches = json.loads((D / "02_chemotype_search.json").read_text())
    meta = {}
    cache = Path("/tmp/claude-0/s/660153162624/scratchpad/stage_a_cache/fulltext")
    for s in srcs:
        p = cache / f"{s['pub_id']}.meta.json"
        meta[s["pub_id"]] = json.loads(p.read_text()) if p.exists() else {"status": "미조회"}
    samples = read_jsonl(D / "02_chemotype_samples.jsonl")
    L = ["# 2번 화학형 정리와 실현 가능성 1차 판정(R-F1)", "", BANNER,
         "재현: `s02_chemotype_sources.py` → 에이전트1 조성 추출 → `s02_chemotype.py <추출 파일>`", "",
         "## 1. 문헌 검색", "", "| 검색원 | 검색식(filter) | 건수 | 날짜 |", "|---|---|---|---|"]
    for s in searches:
        L.append(f"| {s['source']} | `{s['filter']}` | {s['count']} | {s['date']} |")
    L += ["", "에이전트1이 제목으로 \"스위트바질 품종의 정유 조성을 보고했을 가능성\"이 있는 오픈 액세스 논문 8편을 골랐다(선정은 연구원 검수 대상 Q-C1).", "",
          "| 근거 ID | 연도 | 학술지 | 제목 | 원문 |", "|---|---|---|---|---|"]
    for s in srcs:
        m = meta[s["pub_id"]]
        st = f"{m.get('source')}" if m.get("status") == "OK" else "원문 없음(허용되지 않은 주소 또는 응답 없음)"
        if s["pub_id"] in ("W7163127323", "W3133695592") and m.get("status") == "OK":
            st += " — 품종별 조성 수치가 보충 자료·그림에만 있어 추출 없음"
        L.append(f"| {s['pub_id']} (doi:{s['doi']}) | {s['year']} | {s['venue']} | {(s['title'] or '')[:80]} | {st} |")
    L += ["", "## 2. 시료별 조성과 화학형(V3, 규칙표 계산)", "",
          "V3 규칙(예시): 대조구 주성분 1위가 2위의 2배 이상이면 1위 성분형, 아니면 1위·2위 두 성분 혼합형. "
          "값은 원문 표의 수치이고 인용문·위치는 `02_chemotype_answers.jsonl`에 있다(Python 인용 대조 불일치 0건).", "",
          "| 근거 ID#시료 | 품종(원문) | 원문이 제노베제로 부름 | 추출·정량 | 재배 | 상위 성분(%) | V3 |", "|---|---|---|---|---|---|---|"]
    for o in samples:
        top = ", ".join(f"{c.replace('other:', '')} {v:g}" for c, v in o["top3"])
        L.append(f"| {o['pub_id']}#{o['sample_id']} | {o['cultivar']} | {o['genovese_label']} | {o['O2']}·{o['O3']} | {o['condition'][:40]} | {top} | {o['V3']} |")
    L += ["", "**관찰(에이전트1 서술, 판정 아님).** 원문이 \"Genovese\"라고 부른 시료의 화학형이 논문마다 다르다: "
          "Mammolo Genovese(체코 온실 화분)는 메틸유제놀·유제놀 중심, Genovese(W4220728452, 노지)는 메틸신나메이트 중심, "
          "var. genovese(W4296365560, 노지)는 리날룰 중심, 리구리아 재래 계통과 Genovese Superbo(SL)는 유제놀·리날룰 중심이다. "
          "품종 이름만으로 목표 향을 보장할 수 없으므로 0차수 품종 점검(단계안 5~8번)에서 실측해야 한다.", "",
          "## 3. 표준 목표 초안(예시)", "",
          f"핵심 성분과 가중치(예시): {', '.join(f'{k} {v}' for k, v in tgt['weights'].items())}. "
          f"목표 비율은 {tgt['measurement']}한 값의 중앙값이다. 근거 ID: {', '.join(tgt['evidence_ids'])}.", "",
          "| 성분 | 목표(핵심 성분 합 기준 %) | 근거 시료 범위 |", "|---|---|---|"]
    for c, v in tgt["target_share_pct_of_key_sum"].items():
        r = tgt["range_across_samples"][c]
        L.append(f"| {c} | {v} | {r[0]}~{r[1]} |")
    L += ["", "## 4. 실현 가능성 1차 판정(R-F1만)", "",
          f"규칙(예시): 품종 기준 향에서 검출 한계(상대 함량 {rf1['lod_rel_percent']}% 가정) 미만인 핵심 성분을 목표가 검출 한계의 10배 이상 요구하고, "
          "그 성분을 유도한 근거가 없으면 \"어려움\". 같은 논문·같은 품종 시료가 여럿이면 성분별 중앙값이고, 시료 과반에서 미검출인 성분은 검출 한계 미만으로 본다(예시). "
          "1차 판정 시점에는 근거 표가 없으므로 유도 근거는 \"없음\"이다. 2차 판정은 `05_feasibility.md`.", "",
          "| 근거 ID | 품종 | 시료 수 | V3 | 기준 향(핵심 성분 합 기준 %) | 판정 |", "|---|---|---|---|---|---|"]
    for r in rf1["results"]:
        b = ", ".join(f"{k} {v:g}" for k, v in r["baseline_share_pct"].items())
        L.append(f"| {r['pub_id']} | {r['cultivar']} | {r['n_samples']} | {', '.join(r['V3'])} | {b} | **{r['verdict']}** |")
    L += ["", "\"어려움\"인 품종은 품종 변경 후보로 표시한다(단계안 5장). 이 표의 기준 향은 노지·온실 문헌값이며 연구실 시험 시설 값이 아니다. "
          "3차 판정(0차수 실측)에서 다시 판정한다.", "",
          "## 5. 한계", "",
          "- 목표(헤드스페이스 방출 향, 절대 함량)와 대부분의 기준 향(수증기 증류 정유, 상대 함량)의 측정 정의가 다르다. 핵심 성분 합 기준 비율로 맞췄지만 같은 척도가 아니다.",
          "- 리구리아 논문의 베르가모텐은 cis 이성질체로 적혀 있어 핵심 성분에서 뺐다.",
          "- 에스트라골은 목표 근거 논문 표 3(주요 성분만)에 없어 핵심 성분에서 뺐다. 주의 성분 경고는 별도로 본다.",
          "- 원문 없음 2편(W2889714869, W3157600179)과 보충 자료에만 수치가 있는 2편은 추출하지 못했다.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    (D / "03_search_log.md").write_text(doc03(), encoding="utf-8")
    (D / "02_chemotype.md").write_text(doc02(), encoding="utf-8")
    print("ok")
