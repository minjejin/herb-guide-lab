# 구현·검증 상태

상태 단계: NOT_STARTED → IMPLEMENTED → MOCK_TESTED → REAL_TESTED. 코드를 썼다는 것만으로 완료라고 하지 않는다.
기준 문서: 단계안 `docs/decisions/lab_workflow_stages.md` 3장 A(준비 1~4번)와 5장(실현 가능성 1·2차), 명세와 다른 점은 그 문서 8.1.

마지막 갱신: 2026-12-11 (브랜치 `claude/stage-a-preparation`)

## 범위

지금 구현한 것은 **A 단계(준비, 재배 없음)의 세로 조각**뿐이다. 명세 M0~M6의 나머지(오케스트레이터·전이표·슬롯 18개, 근거 영향 검사 EI, 공백 조사, 승인 12종 상태 기계, 탐색 공간, 가상 재배 시설, B~E 단계)는 NOT_STARTED다.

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

## 실제 Claude API 검증 기록

- **REAL_TESTED(2026-12-11, claude-opus-5-5, 작업: screen·extract)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api`.
  - 입력: **가짜 논문 5편**(`tests/fixtures/stage_a/papers.py`, 지어낸 글). 실제 논문이 아니다. 연구원 검수는 모의(SIMULATED).
  - 호출 11회, 모두 `claude-opus-5-5`가 답함(서버 측 대체 사용 0회). 선별 호출 약 5.4천/0.8천 토큰, 추출 호출 약 10.5천/8~9천 토큰, 추출 1편에 약 50초.
  - 선별: 4편 중 수확 후 처리 논문 1편을 S3로 제외, 3편 포함(정답과 같음).
  - 화학형 답 8/8 유효. 추출 답 178/178 유효(세 편 모두 첫 응답에 무효 답이 있어 한 번씩 다시 추출함).
  - 묶음 4개와 확실성이 모의 모드 정답과 같다: 원적색광 → 리날룰 HIGH, 원적색광 → 생체중 HIGH, UV → 유제놀 VERY_LOW(향-생육 상충 표시), UV → 생체중 VERY_LOW.
  - 1차 판정 NOT_ASSESSED(R-F1 해당 없음, 리날룰형), 2차 판정 INSUFFICIENT_EVIDENCE(근거 없는 성분이 가중 75%).
  - 첫 실행에서는 모델이 `item.outcome`을 빼먹어(19건 무효) 효과 셀이 0개였다. 스키마 키를 "필수, null 허용"으로 바꾼 뒤 통과했다(8.1 #15).

## "추출 → 결정" 종단 시험 (실제 논문)

NOT_RUN(원문 없음). 이 세션은 네트워크 정책 때문에 검색·원문 받기를 할 수 없다. 아래 "다음 할 일" 참고.

## 질문표 시범 운영 (30편 이중 추출)

NOT_RUN(원문 없음).

## 모의 모드로만 검증한 것

- 기본 시험: `python -m pytest -q` → 27개 통과, 1개 건너뜀(실제 API 시험). 약 2초.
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

## 다음 할 일

1. **네트워크가 허용된 `herb-guide-lab` 환경에서 새 세션을 연다.** 그 환경은 OpenAlex, PubMed, Europe PMC, Crossref, doi.org, PubMed Central, MDPI, Frontiers 주소를 이미 허용한다. 이 세션은 다른 세션이 만든 세션이라 그 환경으로 옮길 수 없었다. 그 환경에 `SMARTFARM_ANTHROPIC_API_KEY`가 있는지 확인한다.
2. 실제 논문 5편으로 A 단계를 끝까지 돌린다(화학형 문헌 1편 + 처리 실험 4편 정도). 결과를 이 문서의 "추출 → 결정" 절에 적는다.
3. 실제 연구원이 검수지(JSON)로 검수해 보고, 검수 시간과 불편한 점을 적는다.
