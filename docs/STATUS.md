# 구현·검증 상태

상태 단계: NOT_STARTED → IMPLEMENTED → MOCK_TESTED → REAL_TESTED. 코드를 썼다는 것만으로 완료라고 하지 않는다.
기준 문서: 단계안 `docs/decisions/lab_workflow_stages.md` 3장 A(준비 1~4번)와 5장(실현 가능성 1·2차), 명세와 다른 점은 그 문서 8.1.

마지막 갱신: 2026-12-12 (브랜치 `claude/stage-a-preparation`)

## 범위

지금 구현한 것은 **A 단계(준비), B 단계(0차수 기준 재배), C 단계(1차수 대표 논문 조건 재현)의 세로 조각**이다. 명세 M0~M6의 나머지(오케스트레이터·전이표·슬롯 18개, 근거 영향 검사 EI, 공백 조사, 승인 12종 상태 기계, 탐색 공간, 명세 9장 전체 시뮬레이터, D~E 단계)는 NOT_STARTED다.

## A 단계 구성 요소

| 구성 요소 | 위치 | 상태 | 비고 |
|---|---|---|---|
| 1 목적 양식 `PurposeForm`(합격 기준, 주 목적 가중치 0.6/0.4) | `herb_ai/domain/purpose.py`, 양식 틀 `herb_ai/knowledge/templates/` | MOCK_TESTED | 가중치는 저장만 하고 계산에 쓰지 않는다(합치는 방법 미결, 8.1 #11) |
| 질문 카탈로그 `basil-screening-2.2`·작물 프로파일 | `herb_ai/knowledge/criteria/`, `crops/` | MOCK_TESTED | 데이터. 규칙표 수치는 모두 예시값 |
| 답 레코드 `CriterionAnswer`·`ExperimentRecord` | `herb_ai/domain/literature.py` | MOCK_TESTED | `item` 등 확장(8.1 #13) |
| 2 에이전트1 화학형 답 → 품종 기준 향 → 1차 판정(R-F1, 잠정) | `agents/agent1_research.py`, `feasibility/assess.py` | REAL_TESTED(가짜 논문) | |
| 3 검색(OpenAlex·Europe PMC·PubMed)·병합 | `knowledge/search.py` | MOCK_TESTED(응답 해석만) | **실제 검색은 NOT_RUN**: 이 세션의 네트워크가 막혀 있다 |
| 3 에이전트1 선별 답(S1~S9) → 규칙표 포함·제외 | `agents/`, `knowledge/criteria.py` | REAL_TESTED(가짜 논문) | |
| 4 오픈 액세스 원문 받기, Crossref 철회 조회 | `knowledge/search.py`, `stage_a/pipeline.py` | IMPLEMENTED | 네트워크 차단으로 실행 못 함. 조회 실패는 `NOT_CHECKED` |
| 4 PDF → 쪽별 글자 | `knowledge/corpus.py` | IMPLEMENTED | 실제 PDF로 시험하지 않았다(가짜 논문은 글자로 넣음) |
| 4 에이전트1 원문 추출(E·V·O·R·Y 답) → 인용 대조 → 1회 다시 추출 | `agents/`, `llm/grounding.py`, `knowledge/citation.py` | REAL_TESTED(가짜 논문) | |
| 4 연구 그룹·실험 위험·화학형(V3)·데이터 층·효과(lnRR)·묶음·확실성·근거 거리·표시 3종 | `knowledge/criteria.py`, `knowledge/groups.py` | MOCK_TESTED | 결정론. 실제 API 실행에서도 같은 결과(아래) |
| 4 연구원 검수(검수지 JSON + `review-apply`, 산출물 해시, 수정 재계산) | `stage_a/pipeline.py`, `stage_a/cli.py` | MOCK_TESTED | 모의 연구원(SIMULATED)만. 실제 연구원 검수는 아직 없음 |
| 4 근거 DB 저장, 원문 삭제 | `stage_a/pipeline.py` | MOCK_TESTED | |
| 4 2차 판정(R-F1~R-F3) | `feasibility/assess.py` | MOCK_TESTED | REACHABLE·PARTIAL·DIFFICULT·근거 부족 단위 시험 |
| Claude 클라이언트(`beta.messages.parse`, 서버 측 대체 켬) | `llm/claude_client.py` | REAL_TESTED | 응답 모델 기록. refusal·시간 초과 경로는 시험하지 않음 |
| 모의 클라이언트 | `llm/mock_client.py` | MOCK_TESTED | |

## B 단계 구성 요소 (0차수: 기준 재배, 단계안 5~8번)

| 구성 요소 | 위치 | 상태 | 비고 |
|---|---|---|---|
| 5 0차수 입력(설정값, 시설 배치, 측정 절차서, 감시 허용 폭)과 계획서(범위 검사, 층화 무작위 시료, 무작위 수확·분석 순서) | `herb_ai/domain/round0.py`, `stage_b/design.py`, 양식 틀 `knowledge/templates/round0.*.json` | MOCK_TESTED | 시설: 방 1개·선반 2개·선반당 12주, 품종 1개(사용자 결정) |
| 5 제어기 설정 파일 내보내기 | `stage_b/design.py` | MOCK_TESTED | 내보내기 전용. 실제 장비에 적용하지 않는다 |
| 6 이상 감시와 보정안(설정값 복귀만) → OPERATION_EVENT | `stage_b/monitor.py`, `stage_b/pipeline.py` | MOCK_TESTED | 가상 재배 시설의 냉방 고장 주입으로 시험 |
| 6 가상 재배 시설(하루 단위, 계수 ASSUMED) | `virtual_farm/` | MOCK_TESTED | 명세 9장의 축소판. 검증된 작물 모델이 아니다. herb_ai는 import하지 않는다 |
| 7 수확·GC-MS CSV 입력, 완결성 검사, 성분명 매핑(미등록 이름 격리), 제외 → DATA_LOCK | `stage_b/analysis.py`, `stage_b/pipeline.py` | MOCK_TESTED | 실제 GC-MS 파일로는 시험하지 않았다 |
| 7 기준 데이터: 상대 조성, 화학형, 분산 성분(선반·식물), 선반·가장자리 효과, 필요 반복 수 | `stage_b/analysis.py` | MOCK_TESTED | 선반 2개라 선반 분산은 자유도 1(경고 표시) |
| 8 3차 판정(실측 기준 향, MEASURED) | `feasibility/assess.py` | MOCK_TESTED | A 단계 근거 DB 필요 |
| 8 에이전트3 해석문 초안 + 숫자·판정·인과 표현 검증 | `agents/agent3_analysis.py`, `llm/grounding.py` | REAL_TESTED(가상 시설 데이터) | |
| 8 TARGET v3 검수(CONFIRM / ADJUST_TARGET / STOP) | `stage_b/pipeline.py`, `stage_b/cli.py` | MOCK_TESTED | 모의 연구원만 |

## C 단계 구성 요소 (1차수: 대표 논문 조건 재현, 단계안 9~12번, 설계 `docs/decisions/stage_c_design.md`)

| 구성 요소 | 위치 | 상태 | 비고 |
|---|---|---|---|
| 9 에이전트1 요인 후보(수치 없음) | `agents/agent1_research.py` | REAL_TESTED(가상 시설·가짜 논문 근거) | 검증: 요인 코드·묶음 ID·숫자 없음 |
| 9 대표 조건 선택(기본 후보 + 에이전트1 후보, 필터·순위·처리 수준·작기 상한) | `stage_c/select.py` | MOCK_TESTED | 상한 4작기 = 요인 2개 |
| 9 교차 설계(요인마다 2작기, 선반 교대) | `stage_c/select.py` | MOCK_TESTED | |
| 9 에이전트2 수정안·예상 결과(근거 ID·단위·범위 검사, 연구원이 고를 때만 반영) → DESIGN v2 | `agents/agent2_decision.py`, `stage_c/pipeline.py` | REAL_TESTED(가상 시설·가짜 논문 근거) | 수정안 채택 경로는 모의로 시험 |
| 10 작기별 실행(선반별 처리 설정값, 감시·보정·잠금 재사용) | `stage_c/pipeline.py`, `virtual_farm/` | MOCK_TESTED | 가상 재배 시설만 |
| 11 효과(처리+선반+작기 최소제곱, 95% 신뢰구간), 재현 판정, 바람직도, 예상 결과 채점, Python 판정 | `stage_c/analysis.py` | MOCK_TESTED | 선반×작기 상호작용 없음 가정 |
| 11 에이전트3 판정 기록 초안(판정 값 일치·ID·숫자·인과 표현 검증) → INTERPRETATION | `agents/agent3_analysis.py` | REAL_TESTED(가상 시설 데이터) | |
| 12 근거 비중 갱신(별도 층) → EVIDENCE_TABLE v2 → 근거 DB v2 | `stage_c/evidence_update.py` | MOCK_TESTED | |

## 실제 Claude API 검증 기록

- **REAL_TESTED(2026-12-11, claude-opus-5-5, 작업: screen·extract)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api`.
  - 입력: **가짜 논문 5편**(`tests/fixtures/stage_a/papers.py`, 지어낸 글). 실제 논문이 아니다. 연구원 검수는 모의(SIMULATED).
  - 호출 11회, 모두 `claude-opus-5-5`가 답함(서버 측 대체 사용 0회). 선별 호출 약 5.4천/0.8천 토큰, 추출 호출 약 10.5천/8~9천 토큰, 추출 1편에 약 50초.
  - 선별: 4편 중 수확 후 처리 논문 1편을 S3로 제외, 3편 포함(정답과 같음).
  - 화학형 답 8/8 유효. 추출 답 178/178 유효(세 편 모두 첫 응답에 무효 답이 있어 한 번씩 다시 추출함).
  - 묶음 4개와 확실성이 모의 모드 정답과 같다: 원적색광 → 리날룰 HIGH, 원적색광 → 생체중 HIGH, UV → 유제놀 VERY_LOW(향-생육 상충 표시), UV → 생체중 VERY_LOW.
  - 1차 판정 NOT_ASSESSED(R-F1 해당 없음, 리날룰형), 2차 판정 INSUFFICIENT_EVIDENCE(근거 없는 성분이 가중 75%).
  - 첫 실행에서는 모델이 `item.outcome`을 빼먹어(19건 무효) 효과 셀이 0개였다. 스키마 키를 "필수, null 허용"으로 바꾼 뒤 통과했다(8.1 #15).

- **REAL_TESTED(2026-12-12, claude-opus-5-5, 작업: B 단계 8번 에이전트3 해석문)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api/test_stage_b_live.py`.
  - 입력: 가상 재배 시설 데이터(냉방 고장 1회, 보정 승인)와 가짜 논문 근거 DB로 만든 기준 데이터·3차 판정. A·B 단계의 나머지는 모의 모드.
  - 호출 1회, `claude-opus-5-5`가 답함(대체 0회), 약 2.6천/1.1천 토큰, 약 10초.
  - 문장 9개(본문 5, 한계 4) 모두 검증 통과: 숫자는 모두 숫자 표의 값, 판정 표현은 "근거 부족"으로 결정론 판정과 같음, 인과 표현 없음.

- **REAL_TESTED(2026-12-12, claude-opus-5-5, 작업: C 단계 propose_factors·propose_modification·draft_judgment)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api/test_stage_c_live.py`.
  - 입력: 가짜 논문 근거 DB, 가상 재배 시설 0차수·1차수 2작기 데이터. 나머지는 모의 모드.
  - 호출 3회, 모두 `claude-opus-5-5`가 답함(대체 0회). 약 1.9천/0.5천, 2.4천/1.0천, 2.2천/0.7천 토큰, 각각 약 6·10·7초.
  - 에이전트1: 원적색광(LIGHT_QUALITY)과 UV를 후보로 냈다. UV는 연구실 설정값이 없어 빠졌다. 에이전트2: 수정안 없음, 예상 결과 5개 모두 검증 통과. 에이전트3: 판정 기록 1개, 판정 POSITIVE(Python 판정과 같음), 숫자·ID 검증 통과.
  - 첫 실행에서는 에이전트1이 UV만 냈다. 그때 목표 간극 방향은 clr 기준이라 미검출 성분 대체값에 끌려 뒤집혀 있었다. 그래서 시험 조건이 0개였다. 고친 것: 근거 표의 요인을 Python이 늘 기본 후보로 넣고, 간극 방향은 성분별 log 비로 계산한다(설계안 9장 #1·#2).

## "추출 → 결정" 종단 시험 (실제 논문)

NOT_RUN(원문 없음). 이 세션은 네트워크 정책 때문에 검색·원문 받기를 할 수 없다. 아래 "다음 할 일" 참고.

## 질문표 시범 운영 (30편 이중 추출)

NOT_RUN(원문 없음).

## 모의 모드로만 검증한 것

- 기본 시험: `python -m pytest -q` → 41개 통과, 3개 건너뜀(실제 API 시험). 약 2초.
- C 단계 종단(가상 재배 시설): 0차수 결정이 목표 조정이면 1차수 거부 → 확정 뒤 설계(원적색광 1개, UV는 설정값 없음으로 탈락, 2작기 교차) → DESIGN v2 → 작기 2번 실행·잠금 → 효과(리날룰·생체중 REPRODUCED, 전부 미검출인 성분은 추정 안 함) → POSITIVE → 예상 결과 방향 모두 맞음 → INTERPRETATION → 근거 비중 갱신 → 근거 DB v2(v1 보존). 에이전트2 수정안은 연구원이 고를 때만 처리 수준이 바뀐다.
- B 단계 종단(가상 재배 시설): 0차수 입력 → DESIGN → 설정 파일 내보내기 → 36일 재배(10일차 냉방 고장 → 이상 → 보정안 → OPERATION_EVENT 승인 전에는 진행 거부 → 승인 뒤 보정 적용) → 수확 → DATA_LOCK(미등록 성분명 격리, 개체 1주 제외) → 기준 데이터 → 3차 판정 → 해석문 초안 → TARGET v3(품종 결정 필수, 근거 부족인데 CONFIRM이면 강행 사유 필수).
- 설계 재현성(같은 시드 → 같은 계획), 범위 밖 설정값 거부, 가상 시설 재현성, 해석문 검증(표에 없는 숫자·판정 불일치·인과 표현·없는 ID 문장 제거).
- A 단계 1~4번 종단(가짜 논문 5편): 목적 양식 → REQUIREMENTS → 화학형 → 1차 판정 → TARGET v1 → 선별 → SCREENING → 추출·인용 대조 → 근거 표 → EVIDENCE_TABLE → 근거 DB → 2차 판정 → TARGET v2(근거 부족이라 강행 사유 필요) → 원문 삭제.
- 순서 검사(앞 승인 없이 다음 단계 거부), 낡은 검수지 거부, 연구원 그룹 병합 뒤 확실성 재계산(HIGH → MODERATE), 인용문이 원문에 없는 연구원 수정 거부.
- 구조 검사: `herb_ai/` 코드에 작물·성분명 없음, 결정론 모듈의 LLM import 없음, `eval`·`exec`·`subprocess` 없음, 출력 스키마 금지 필드 없음, API 키 마스킹.
- 옛 개념 검사: `python tools/check_concept_terms.py` → 0건.

## 알려진 한계와 미확정 사항

- 모든 규칙표 수치(V3 2배, R-F1 10배, 0.1%, 상한 4배, 할인 가중치, 확실성 기준)는 **예시값**이다.
- clr 간극은 미검출 성분을 검출 한계×0.5로 바꿔 넣으면 그 성분의 비율에 크게 끌린다(예: 목표 0.5% vs 대체값 0.05%). 미량 성분을 목표에 넣을 때 판정 해석에 주의한다. 시범 운영 뒤 처리 방법을 정한다.
- 처리 범위 겹침은 원문 단위 그대로 비교한다(DLI 등 표준 단위 환산은 아직 없음). V5의 lux는 "환산 불확실" 표시만 한다.
- 같은 실험의 여러 처리 수준을 통합 효과에서 독립으로 센다.
- 연구 그룹 자동 판정은 잠정 규칙이다. 애매한 쌍은 검수지에 병합 후보로 보인다.
- 주 목적 가중치(0.6/0.4)를 합치는 방법은 미결이다(B 단계).
- 원문을 지운 뒤에는 인용을 다시 대조할 수 없다(사용자 결정).
- E1(독립 실험 수)은 에이전트1이 나눈 실험 수를 그대로 쓴다. 중복 출판(E3 "예")은 검수지에 표시만 하고, `duplicate_of`는 연구원이 정한다.

- B 단계: 필요 반복 수는 선반 2개로 추정한 선반 분산에 크게 좌우된다(가상 시설 실행에서 핵심 성분 기준 처리당 9선반 = 대략값). 실제 값은 실측과 작기 반복으로 다시 계산한다.
- B 단계: 가상 재배 시설의 생육·향 반응 계수는 모두 가정값이다. 가상 시설 결과를 실제 품종 특성으로 읽으면 안 된다.
- B 단계: 가장자리 = 선반 양 끝 열로 정했다. 실제 선반 배치(조명·통풍)를 보고 바꿀 수 있다.

- C 단계: 교차 2작기는 선반×작기 상호작용이 없다고 가정한다. 이 가정이 틀리면 신뢰구간이 실제보다 좁다.
- C 단계: 연구실 결과는 상대 조성(%) 기준이고 문헌 묶음은 함량(건물중당 등) 기준일 수 있어, 재현 판정은 방향만 비교한다.
- C 단계: 요인 코드 LIGHT_QUALITY를 원적색 비율 하나에 대응시켰다(factor_map 데이터). 청색광 비율 같은 다른 광질 처리는 따로 정의해야 한다.
- 원적색 광량(µmol)을 비율로 바꿀 때 연구실 PPFD를 기준으로 근사한다(문헌의 PPFD는 쓰지 않음).
- 가상 시설의 처리 반응 계수는 가정값이다. 가상 실행에서 "재현"이 나온 것은 계수를 그렇게 넣었기 때문이다.

## 다음 할 일

1. **네트워크가 허용된 `herb-guide-lab` 환경에서 새 세션을 연다.** 그 환경은 OpenAlex, PubMed, Europe PMC, Crossref, doi.org, PubMed Central, MDPI, Frontiers 주소를 이미 허용한다. 이 세션은 다른 세션이 만든 세션이라 그 환경으로 옮길 수 없었다. 그 환경에 `SMARTFARM_ANTHROPIC_API_KEY`가 있는지 확인한다.
2. 실제 논문 5편으로 A 단계를 끝까지 돌린다(화학형 문헌 1편 + 처리 실험 4편 정도). 결과를 이 문서의 "추출 → 결정" 절에 적는다.
3. 실제 연구원이 검수지(JSON)로 검수해 보고, 검수 시간과 불편한 점을 적는다.
4. B 단계를 실제 재배로 하려면: 0차수 입력의 설정값·측정 절차서를 연구실 실제 값으로 고치고, 재배 뒤 수확·GC-MS 결과를 `import-measurements`로 넣는다(`docs/stage_b_guide.md`).
5. D 단계(조합 최적화) 설계: 선반 2개로 조합 후보를 어떻게 시험할지, 정지 규칙(차수 상한, 목표 달성 기준)을 정한다.
