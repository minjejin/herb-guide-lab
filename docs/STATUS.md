# 구현·검증 상태

상태 단계: NOT_STARTED → IMPLEMENTED → MOCK_TESTED → REAL_TESTED. 코드를 썼다는 것만으로 완료라고 하지 않는다.
기준 문서: 단계안 `docs/decisions/lab_workflow_stages.md` 3장 A(준비 1~4번)와 5장(실현 가능성 1·2차), 명세와 다른 점은 그 문서 8.1.

마지막 갱신: 2026-12-17 (브랜치 `claude/pipeline-gap-audit`, 누락·늦은 발견 점검과 수정: 모의 모드만)

## 범위

지금 구현한 것은 **A 단계(준비), B 단계(0차수 기준 재배), C 단계(1차수 대표 논문 조건 재현), D 단계(2차수~ 조합 최적화), E 단계(확인 재배·합격 판정과 생장 가이드·보고서·지식 DB, D 새 경로 뒤)의 세로 조각**이다. 명세 M0~M6의 나머지(오케스트레이터·전이표·슬롯 18개 가운데 S14·S15 밖, 근거 영향 검사 EI, 공백 조사, 승인 12종 상태 기계, 명세 9장 전체 시뮬레이터, 농장 맞춤판)는 NOT_STARTED다. D 단계의 잠정 결정(설계 11장)은 사용자가 아직 확인하지 않았다.

## A 단계 구성 요소

| 구성 요소 | 위치 | 상태 | 비고 |
|---|---|---|---|
| 1 목적 양식 `PurposeForm`(합격 기준, 주 목적 가중치 0.6/0.4) | `herb_ai/domain/purpose.py`, 양식 틀 `herb_ai/knowledge/templates/` | MOCK_TESTED | 가중치는 저장만 하고 계산에 쓰지 않는다(합치는 방법 미결, 8.1 #11) |
| 질문 카탈로그 `basil-screening-2.2`·작물 프로파일 | `herb_ai/knowledge/criteria/`, `crops/` | MOCK_TESTED | 데이터. 규칙표 수치는 모두 예시값 |
| 답 레코드 `CriterionAnswer`·`ExperimentRecord` | `herb_ai/domain/literature.py` | MOCK_TESTED | `item` 등 확장(8.1 #13) |
| 2 화학형 문헌 자동 검색·순위(`search-chemotype`)와 등록·공개 원문 받기(`pick-chemotype`) | `knowledge/search.py`, `stage_a/pipeline.py`, `stage_a/cli.py` | MOCK_TESTED | 검색·내려받기를 바꿔 끼운 시험만. 실제 검색은 이 클라우드 환경에서 호스트 차단으로 미실행. 순위 점수는 예시값. [기록](reviews/2026-12-13-chemotype-search.md) |
| 2 에이전트1 화학형 답 → 품종 기준 향 → 1차 판정(R-F1, 잠정) | `agents/agent1_research.py`, `feasibility/assess.py` | REAL_TESTED(가짜 논문) | |
| 3 검색(OpenAlex·Europe PMC·PubMed)·병합 | `knowledge/search.py` | MOCK_TESTED | 요청·응답 표본과 기존 서지 386건으로 병합을 확인했다. 이번 점검에서 실제 검색은 실행하지 않았다 |
| 3 에이전트1 선별 답(S1~S9) → 규칙표 포함·제외 | `agents/`, `knowledge/criteria.py` | REAL_TESTED(가짜 논문) | |
| 4 오픈 액세스 원문 받기, Crossref 철회 조회 | `knowledge/search.py`, `stage_a/pipeline.py` | IMPLEMENTED | 네트워크 차단으로 실행 못 함. 조회 실패는 `NOT_CHECKED` |
| 4 PDF → 쪽별 글자 | `knowledge/corpus.py` | MOCK_TESTED | 모의 논문 5편을 PDF 12쪽으로 만들어 등록·쪽별 추출·인용 대조·삭제를 확인했다 |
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
| 5 0차수 입력(설정값, 시설 배치, 측정 절차서, 감시 허용 폭)과 계획서(범위 검사, 층화 무작위 시료, 무작위 수확·분석 순서) | `herb_ai/domain/round0.py`, `stage_b/design.py`, 양식 틀 `knowledge/templates/round0.*.json` | MOCK_TESTED | 시설: 트레이(선반) 2개, 선반당 12주. 두 트레이는 독립 공간(템플릿 S1→방 R1, S2→방 R2, 2026-12-13). 품종 1개(사용자 결정) |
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
| 9 대표 조건 선택(기본 후보 + 에이전트1 후보, 필터·순위·처리 수준·작기 상한) | `stage_c/select.py` | MOCK_TESTED | 짝 배치: 상한 없음(None) 기본. 교차 설계: 상한 4작기 = 요인 2개. 방 단위 요인은 두 트레이가 다른 방일 때만 통과(2026-12-13) |
| 9 짝 배치 PAIRED_SCREEN(사용자 방식 2026-12-13: 작기 1 {대조, 조건 1}, 이후 두 트레이에 조건 두 개씩, 작기 수 = 1 + ⌈(N−1)/2⌉) | `stage_c/select.py`, `domain/round1.py` | MOCK_TESTED | 가상 재배 시설과 가짜 논문만. 실제 API 미실행. [기록](reviews/2026-12-13-c-paired-screen.md) |
| 9 교차 설계(요인마다 2작기, 선반 교대). 옛 방식으로 남김(D 단계가 받음) | `stage_c/select.py` | MOCK_TESTED | |
| 9 에이전트2 수정안·예상 결과(근거 ID·단위·범위 검사, 연구원이 고를 때만 반영) → DESIGN v2 | `agents/agent2_decision.py`, `stage_c/pipeline.py` | REAL_TESTED(가상 시설·가짜 논문 근거) | 수정안 채택 경로는 모의로 시험 |
| 10 작기별 실행 범위 `RunScope`(파일은 `c/run<k>/`, 선반별 처리 설정값·선반별 양액 탱크, 검수된 B 단계 감시·보정·잠금 재사용) | `stage_c/pipeline.py`, `virtual_farm/` | MOCK_TESTED | 가상 재배 시설만. 이상 사건 번호는 작기 k에서 k×100+n, 잠금 버전은 프로젝트 전체에서 하나씩 늘어난다 |
| 11 효과: 짝 배치는 처리 트레이 대 합친 기준 자료의 두 집단 log 비교(작기·공간 차이 보정·경고 없음, 사용자 가정 2026-12-13). 교차 설계(옛 경로)는 처리+선반+작기 최소제곱(95% 신뢰구간). 재현 판정, 바람직도, 예상 결과 채점, Python 판정 | `stage_c/analysis.py` | MOCK_TESTED | 교차 설계: 선반×작기 상호작용 없음 가정 |
| 11 에이전트3 판정 기록 초안(판정 값 일치·ID·숫자·인과 표현 검증) → INTERPRETATION | `agents/agent3_analysis.py` | REAL_TESTED(가상 시설 데이터) | |
| 12 근거 비중 갱신(별도 층) → EVIDENCE_TABLE v2 → 근거 DB v2 | `stage_c/evidence_update.py` | MOCK_TESTED | |
| 9~12 승인 사슬(DESIGN v2 ← TARGET v3 CONFIRM, INTERPRETATION ← DESIGN v2 + 작기별 잠금 승인, EVIDENCE_TABLE v2 ← INTERPRETATION + 근거 DB v1 승인) | `stage_c/pipeline.py` | MOCK_TESTED | 검수된 A·B 단계와 같은 방식: 승인 뒤 내용·앞 승인이 바뀌면 무효. 작기를 시작하면 설계 재승인 불가 |

[C 단계 이식 기록](reviews/2026-12-12-stage-c.md): 검수된 A·B 단계(main `e31c4f4`) 위로 C 단계 구현(`bbcd728`)을 옮기며 바꾼 점, 회귀 시험 16건, 실제 API 재시험 결과를 적었다.

## D 단계 구성 요소 (2차수~: 조합 최적화, 단계안 13~15번, 설계 `docs/decisions/stage_d_design.md`)

모든 수치(사전, 문턱, 상한, 가중치)는 예시값이다. 연구원은 모의(SIMULATED)이고 재배는 가상 재배 시설(정답 변형은 가정값)이다.

| 구성 요소 | 위치 | 상태 | 비고 |
|---|---|---|---|
| 13 D 입력 `StageDInput`(작기·차수 상한, 설정 간격, 부작용 규칙, 사전), 작물 프로파일 양식 | `herb_ai/domain/round_d.py`, `knowledge/templates/stage_d.*.json` | MOCK_TESTED | 부작용 규칙이 비었거나 양식보다 약하면 `SAFETY_RULES_MISSING` 확인 필요 |
| 13 탐색 공간·처리 등록부·하드 필터(범위, 신뢰 영역, 외삽, 부작용, 중복, 격자) | `stage_d/space.py` | MOCK_TESTED | C 조건을 격자로 반올림하는 처리 동일성은 보류 결함(robust-D-ROB-07) |
| 13 대리 모델(성분·생체중·강도별 베이지안 선형, 작기·선반 효과 제거, 몬테카를로) | `stage_d/surrogate.py` | MOCK_TESTED | 결과 사이 사후 상관 0 근사. 운영 특성에서 후보가 C 수준을 넘지 못함(검토 필요) |
| 13 후보 채점·선택(`p_meet`, 현 최적과 짝지은 cEI, EXPLOIT·FEASIBILITY_SEEK, 플래그) | `stage_d/acquire.py` | MOCK_TESTED | |
| 13 차수 배치(탐색 유든 3작기, 확인 교차 2작기) | `stage_d/layout.py` | MOCK_TESTED | |
| 13 에이전트2 후보 수정안·예상 결과(S18) → Python 검증(사유 코드, 반올림 뒤 재검사, 요인별 근거) → NEXT_ROUND 채택 | `agents/agent2_decision.py`, `llm/grounding.py`, `stage_d/slots.py` | REAL_TESTED(가상 시설·가짜 논문 근거) | 실제 API 4회 모두 수정안 0개라 수정안 검증·채택 경로는 모의로만 시험 |
| 13 예측 원장(해시 사슬, 작기 시작·해석 게이트) | `stage_d/ledger.py` | MOCK_TESTED | |
| 14 차수 판정(작기·선반 단위, ω² 합동 사전, 정확한 t 구간, 합격·비교·숫자 표, 원장 채점) | `stage_d/stats.py`, `analysis.py`, `acceptance.py` | MOCK_TESTED | 2차수 구간 자유도가 대부분 2라 보수적(포함률 1.00) |
| 14 에이전트3 판정 기록(S11) → Python 검증(판정 일치, 자기 근거, 인용 숫자, 판정·다음 행동 표현) → INTERPRETATION v(k) | `agents/agent3_analysis.py`, `llm/grounding.py` | REAL_TESTED(가상 시설 데이터) | 프롬프트 수정 뒤 2회 통과(수정 전 2회 실패). 아래 실제 API 기록 |
| 15 정지 규칙(BLOCKED, ADJUST_TARGET, FINALIZE, CONTINUE, CONFIRM_ROUND, STOP)과 NEXT_ROUND 승인(`meta_option`·`meta_target`·`flag_acks`·`override_of_recommendation`) | `stage_d/stop_rule.py`, `domain/review.py` | MOCK_TESTED | 운영 특성에서 거짓 STOP이 높음(아래) |
| 13~15 승인 사슬·재잠금 정책·작기 시작 기록·E 인계(`handoff`)·중단 보고 | `stage_d/pipeline.py` | MOCK_TESTED | 막다른 길의 복구 절차는 미정 |
| 명령줄 | `stage_d/cli.py`, `docs/stage_d_guide.md` | MOCK_TESTED | |
| 가상 재배 시설 정답 변형 V0~V3, 성분별 잡음, 시설 시드 고정 | `virtual_farm/` | MOCK_TESTED | 가정값. 변형을 고르지 않으면 C 출력은 그대로 |
| 운영 특성 시뮬레이션 도구 | `tools/oc_stage_d.py` | MOCK_TESTED | 결과는 검토 기록 5.2절 |
| 단계 시작점 만들기(시연용 B·C·D 시작 프로젝트) | `tools/make_stage_start.py`, `docs/windows_anaconda_guide.md` | MOCK_TESTED | 가짜 논문·모의 연구원·가상 시설. `--until D` 기본은 C 짝 배치 → D 새 경로, `--d-layout crossover`는 옛 경로. Windows에서는 미실행. [기록](reviews/2026-12-13-windows-guide.md) |
| 4~17 누락·늦은 발견 점검(2026-12-17): 추출 빠진 칸 다시 묻기·근거 표 `cell_gaps`, 0차수 전 1차수 시험 가능 요인 미리 보기와 거부, 목표 성분 행 누락 잠금 검사, C 처리 시료 보류·단위 확인, D 확정 불가 처리·시료 부족·작기 부족 확인, E 보고서 전용 설정 사전 거부, 에이전트 초안 PARTIAL | `knowledge/criteria.py`, `agents/agent1_research.py`, `stage_a`·`stage_b`·`stage_c`·`stage_d`·`stage_e` 파이프라인, `feasibility/assess.py` | MOCK_TESTED | 실제 API로 다시 묻기가 빈 답을 채우는지 미시험. 팀원 프로젝트에서 미실행. 기록만 한 낮은 지적은 기록 2절. [기록](reviews/2026-12-17-누락-늦은발견-점검.md) |
| 13~15 연구원 메모 누적(2026-12-17): 에이전트2가 이번 차수 앞 회차 전부와 지난 차수 회차·승인 결정을 받고, 인계 파일 `discussion_log` → E S14 부록 | `stage_d/combo_flow.py`, `llm/prompts.py`(규칙 8-1), `stage_e/pipeline.py` | MOCK_TESTED | 모의 에이전트2만. 늘어난 입력으로 실제 Claude API는 시험하지 않았다. 메모 길이 상한 없음. [기록](reviews/2026-12-17-연구원-메모-누적.md) |
| 13~15 새 경로 PAIRED_COMBO(C 짝 배치일 때): NEXT_ROUND 토의 회차(`next-round --revise`)·트레이 배정(`edits.tray_assignment`)·고정 배치 DESIGN·M_P 판정·M_A 예측·인계 | `stage_d/combo_flow.py`, `stage_d/combo.py`, `stage_d/pipeline.py`, `stage_d/cli.py` | MOCK_TESTED | 가상 시설 정답 변형 V4·가짜 논문만. [결정 P1~P4] 연구원 확정(2026-12-14). [기록](reviews/2026-12-13-d-paired-combo-flow.md), [반박 검수 수정 기록](reviews/2026-12-14-d-paired-combo-fix.md) |
| 13 새 경로 에이전트2 조합 쌍 초안·메모 답(S18 `propose_combo_pairs`) → Python 검증 | `agents/agent2_decision.py`, `llm/grounding.py`, `stage_d/slots.py` | REAL_TESTED(가상 시설 데이터) | 실제 API 2026-12-14 2회: 1회째 쌍 1개가 "현 최적 다시 재배"를 설정값으로 적어 DUPLICATE로 걸림(설계 빈틈, [수정 기록](reviews/2026-12-14-d-paired-combo-fix.md)) → 수정 뒤 재시험 통과(쓸 수 있는 쌍 2/2), 에이전트3 판정 기록 VALIDATED |

## E 단계 (확인 재배, 합격 판정과 생장 가이드·보고서, 지식 DB, 단계안 16~18번)

구현 결정 `docs/decisions/stage_e_paired.md`(부록 B6 아래 개정, 2026-12-13 설계 초안 `stage_e_design.md`보다 우선), 연구원 안내
`docs/stage_e_guide.md`, [E 단계 구현 기록](reviews/2026-12-14-stage-e.md). D 새 경로(PAIRED_COMBO) 인계 파일만 받는다.
운영 결정 E1~E5는 2026-12-14 연구원 확정이고 E4-a(가이드 상태 규칙)도 확정했다(TEST_ONLY 표시 이름은 "농장 제공 불가(완성본 아님)"). E1-b(보류 뒤 연구원 선택으로 다시 기르기, E 작기 합쳐 판정)는 구현해 모의 모드로 시험했다(MOCK_TESTED, [기록](reviews/2026-12-14-e1b-보류-뒤-다시-기르기.md)). 최대 E 작기 수(E1-b-cap, 예시 3)는 임시 결정이다(`reviews/2026-12-14-의사결정-필요.md`). 모든 수치는 예시값이고, 연구원은 SIMULATED,
재배는 가상 재배 시설(정답 변형 V4)·가상 관능 패널(가정값)이다. 에이전트3 S14·S15는 2026-12-14 실제 Claude API로 시험해 통과했다(아래 실제 API 절).
지금 만드는 생장 가이드는 모두 TEST_ONLY다(가상 시설 자료·예시값).

| 구성 요소 | 위치 | 상태 | 비고 |
|---|---|---|---|
| 16 E 입력·임시 결정(`StageEInput`, `EProvisional`), 템플릿 | `domain/round_e.py`, `knowledge/templates/stage_e.*.json` | MOCK_TESTED | 재배 방식 필수, 미구현 선택지(CROSSOVER_2·CUMULATIVE)는 거부. `regrow_on_hold`는 `NONE`·`RESEARCHER_CHOICE`(기본, 결정 E1-b), `regrow_max_e_runs`는 임시 결정 E1-b-cap(예시 3) |
| 16~18 보류 뒤 다시 기르기(E1-b): GUIDE_RELEASE `REGROW` 선택(사유 필수) → `regrow-design` → 같은 조성 E 작기 → 합친 판정(확정 조합·E 대조 트레이 합쳐 동결 기준 자료와 비교, 관능은 패널원별 작기 평균 짝 차이) | `stage_e/pipeline.py`, `stage_e/verdict.py`, `stage_e/judge.py`, `stage_e/sensory.py`, `stage_e/cli.py` | MOCK_TESTED | E 작기 판정 HELD일 때만. 다시 기르기 경로는 실제 Claude API로 시험하지 않았다(모의 에이전트3만). 기록 `reviews/2026-12-14-e1b-보류-뒤-다시-기르기.md` |
| 16 E 설계(작기 1회 {확정 조합, 관행 대조}, 고정 배정, 맹검 부호, 원장 예측)·DESIGN v(K+1) | `stage_e/pipeline.py` | MOCK_TESTED | E 차수 = D FINALIZE 차수 K |
| 16 관능 시료 표·점수 CSV 등록·짝 차이 비열등 분석 | `stage_e/sensory.py`, `stage_e/pipeline.py` | MOCK_TESTED | 해석 승인 뒤 재등록은 `--force`+사유, 해석 승인 STALE |
| 17 E 작기 판정(M_P, 합친 기준 자료, `combo.judge_run`) | `stage_e/judge.py` | MOCK_TESTED | 작기·선반 차이 보정·경고 없음(B6) |
| 17 종합 판정(조건 모두 참일 때만 E_CONFIRMED)·낮추기만 | `stage_e/verdict.py` | MOCK_TESTED | 조건 진리표 단위 시험 |
| 17 생장 가이드 조립(JSON + Markdown)·보고서만 요약·TEST_ONLY 규칙 | `stage_e/guide.py`, `domain/guide.py` | MOCK_TESTED | 변형 1개, 단계 WHOLE_CYCLE 1개 |
| 17 결과 문서 S14·S15(슬롯 값 표, `re.sub` 채우기, 검사 8규칙, 연구원 직접 작성) | `reporting/`, `stage_e/slot_table.py` | MOCK_TESTED | |
| 17 에이전트3 S14 보고서(`draft_e_report`)·S15 설명문(`draft_guide_text`) | `agents/agent3_analysis.py`, `llm/schemas.py`, `llm/prompts.py`, `stage_e/slots.py` | REAL_TESTED(가상 시설 데이터) | 실제 API 2026-12-14 2회: S14는 1회째부터 통과, S15는 1회째 설정값 절이 변수 키·단위 속 숫자로 버려짐 → 변수 이름 슬롯(`v:setpoint_<키>_label`)과 프롬프트 규칙 추가 뒤 재시험 S14·S15 모두 통과(E_CONFIRMED, TEST_ONLY) |
| 17 GUIDE_RELEASE v1(낮추기만, TEST_ONLY 확인, 문서 필수) | `stage_e/pipeline.py`, `domain/review.py`, `stage_a/pipeline.py` | MOCK_TESTED | 승인자 1명 |
| 18 지식 DB(해시 사슬, EXPERIMENT·VERDICT·GUIDE/REPORT, TEST_ONLY 표시) | `knowledge/store.py` | MOCK_TESTED | 동시 쓰기 잠금 없음 |
| 명령줄 | `stage_e/cli.py`, `docs/stage_e_guide.md` | MOCK_TESTED | |
| 가상 관능 패널(`--sensory`) | `virtual_farm/sensory.py`, `virtual_farm/run.py` | MOCK_TESTED | 가정값 |

시험(모의): `tests/test_stage_e_judge.py`, `test_stage_e_sensory.py`, `test_stage_e_verdict.py`, `test_stage_e_guide.py`,
`test_stage_e_reporting.py`, `test_knowledge_store.py`, `test_stage_e_pipeline.py`(D 새 경로를 실제로 FINALIZE까지 돌린 뒤 E 종단:
MEETS → TEST_ONLY 가이드·지식 DB, FAILS → 보고서만·올리기 거부, 관능 CSV 재등록 → 해석 STALE, 설정 파일 해시 어긋남 → 보고서만,
관능 관문인데 자료 없음 → 보고서만, 산출물에 B6 금지 키·문구 없음, 명령줄 한 경로), `test_architecture.py` E 구조 규칙.

[ponytail 점검 기록(2026-12-14)](reviews/2026-12-14-ponytail-점검.md): D 새 경로·E 단계 새 코드의 비효율 15건을 동작 그대로 줄이고(반복 파일 읽기, 중복 계산, 쓰이지 않는 함수·상수), 임시 결정·B6 문구에 닿거나 동작이 바뀔 수 있는 17건은 목록에만 적었다(MOCK_TESTED).

[D 단계 설계·구현·검토 기록](reviews/2026-12-12-stage-d.md): 결함 후보 49개의 반박 검증과 수정(45건 수정, 1건 보류), 회귀 시험 52개, 되돌림 확인 32개, 운영 특성 결과, 실제 API 시험 4회를 적었다.

## D 단계 재검수 (2026-12-13)

[D 단계 재검수와 수정 근거](reviews/2026-12-13-stage-d-recheck.md)에 PR #8 원본과 수정본의 재현 시험, C 연동, 시료 예산, 후보 선정, 통계·근거 검증, 원장·승인·인계 검사와 가상 시설 반복 결과를 기록했다. 이번 검수는 모의 환경에서 진행했다. 실제 시설 적용과 합격 기준 조정은 검증 범위에 들지 않는다.

- 원본에서 신규 시험 45건이 실패했다. 수정 후 전체 364건이 통과했고 실시간 API 시험 4건을 제외했다. 시료와 납기 경계 380개 조합에서 권고와 승인 조건이 일치했다.
- 가상 시설 V0~V3에서 각 5회씩 시뮬레이션했다. 20회 중 5회 확정, 15회 중단이었다. 중단한 15회 모두 가상 참값에서 충족한 비대조군이 있었다. 이 중 11회는 확인 차수를 더 열 수 있었다. 검수 통과와 별개로 정지 규칙의 운영 특성을 더 평가해야 한다.

## D 재검수 병합과 미검출 대체 규칙 통일 (2026-12-13)

[D 재검수 병합과 미검출 대체 규칙 통일 기록](reviews/2026-12-13-stage-d-nondetect.md): 재검수 커밋을 반박 검토했다(주장 26개 중 25개 재현, 새 결함 major 3건). 그 가운데 미검출 대체 회귀 2건(RNM-01·RNM-02)을 "검출된 성분은 측정값 그대로, 미검출은 고정 대체값" 규칙 하나(`herb_ai/core/composition.py`)로 고쳤다. C 분석, D 판정, d_floor, 대리 모델, 운영 특성 도구가 같은 규칙을 쓴다. 새 회귀 시험 5개를 더해 전체 369개 통과, 4개 건너뜀이다(MOCK_TESTED). 남은 결함 RRG-01(측정 등록 중단 뒤 막다른 길, major)과 minor 4건은 그 기록 4절에 있다.

## B 단계 재점검 (2026-12-12)

[B 단계 1차 검수 및 수정 기록](reviews/2026-12-12-stage-b.md)에 수정 전후 입력값, 원인, 관련 코드와 시험 결과를 연결했다. 기존 5건과 새 45건을 합쳐 B 단계 시험 50건이 통과했다. 새 시험 중 44건은 수정 전 코드에서 실패했다.

- 동일 일자의 이상 두 건과 이후 재발 한 건을 별도로 검수했다. 가상 재배 36일 후 수확 24행과 GC-MS 132행을 잠그고 분석했다.
- 재등록한 자료에 이전 승인을 쓰는 경로를 차단했다. 승인된 잠금 버전마다 측정 행과 검수 내용을 별도로 보관한다.
- 성분 기록 누락과 미검출을 구분한다. 선반 분산을 추정할 수 없으면 반복 수를 제시하지 않는다. 해석문은 문장별로 인용한 수치와 대조한다.
- 이번 변경은 가상 시설·모의 연구원·모의 해석문으로 확인했다. 수정한 해석문 검증기의 실제 API 시험은 뒤에 따로 실행했다(아래 "검수된 main, A·B 단계 재확인").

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

- **REAL_TESTED(2026-12-12, 이식 전 `bbcd728`, claude-opus-5-5, 작업: C 단계 propose_factors·propose_modification·draft_judgment)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api/test_stage_c_live.py`.
  - 입력: 가짜 논문 근거 DB, 가상 재배 시설 0차수·1차수 2작기 데이터. 나머지는 모의 모드.
  - 호출 3회, 모두 `claude-opus-5-5`가 답함(대체 0회). 약 1.9천/0.5천, 2.4천/1.0천, 2.2천/0.7천 토큰, 각각 약 6·10·7초.
  - 에이전트1: 원적색광(LIGHT_QUALITY)과 UV를 후보로 냈다. UV는 연구실 설정값이 없어 빠졌다. 에이전트2: 수정안 없음, 예상 결과 5개 모두 검증 통과. 에이전트3: 판정 기록 1개, 판정 POSITIVE(Python 판정과 같음), 숫자·ID 검증 통과.
  - 첫 실행에서는 에이전트1이 UV만 냈다. 그때 목표 간극 방향은 clr 기준이라 미검출 성분 대체값에 끌려 뒤집혀 있었다. 그래서 시험 조건이 0개였다. 고친 것: 근거 표의 요인을 Python이 늘 기본 후보로 넣고, 간극 방향은 성분별 log 비로 계산한다(설계안 9장 #1·#2).

- **REAL_TESTED(2026-12-12, 이식 뒤, claude-opus-5-5, 작업: C 단계 3종)** — 같은 명령. [C 단계 이식 기록](reviews/2026-12-12-stage-c.md).
  - 호출 3회, 모두 `claude-opus-5-5`(대체 0회). 약 1.9천/0.5천, 2.4천/1.0천, 2.4천/0.8천 토큰, 각각 약 5·9·9초.
  - 조건 1개(원적색광, 처리 비율 0.1225), 에이전트2 수정안 0개·예상 결과 5개, 에이전트3 판정 기록 1개(POSITIVE) 유지·제거 0개.
  - 판정 기록이 인용한 숫자 ID 6개(`cited_numbers`)와 문장의 숫자가 모두 맞았다(B 단계 검수의 "인용한 숫자만 대조" 규칙을 C 단계에도 적용한 뒤 첫 실제 실행).

- **REAL_TESTED(2026-12-12, claude-opus-5-5, 작업: D 단계 propose_round_modification·draft_round_judgment)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api/test_stage_d_live.py`. [D 단계 기록](reviews/2026-12-12-stage-d.md) 5.3절.
  - 입력: C까지 모의 모드로 만든 프로젝트(가짜 논문 근거, 가상 시설), 도달 가능 시험 양식, D 작기 3·4·5는 가상 시설 V1. 연구원은 SIMULATED.
  - 4회 실행, 호출 8회 모두 `claude-opus-5-5`(대체 0회). 에이전트2 약 7.2천/1.6~1.8천 토큰, 13~15초. 에이전트3 약 15.4~15.5천/1.5~2.1천 토큰, 14~18초.
  - 에이전트2: 4회 모두 수정안 0개, 예상 결과 10개 모두 검증 통과·등록.
  - 에이전트3: 1회차는 기록 2개 모두 `COUNTER_EVIDENCE_NOT_STATED`로 버림, 2회차는 모두 `NUMBER_NOT_IN_TABLE`("구간이 0을 포함"의 0)로 버림. 프롬프트 규칙 3·5를 고친 뒤(검증기는 그대로) 3·4회차는 2/2 통과. 판정 값, 자기 근거, 인용 숫자가 모두 Python 값·숫자 표와 같았다.

- **REAL_TESTED(2026-12-12, 검수된 main `e31c4f4`, A·B 단계 재확인)** — [A·B 검수 재확인 기록](reviews/2026-12-12-stage-ab-recheck.md).
  - A 단계: 추출 답 181/181 유효, 묶음 4개 기존과 같음, 1차 NOT_ASSESSED·2차 INSUFFICIENT_EVIDENCE.
  - B 단계: 수정한 해석문 검증기로 문장 12개 중 2개(S7, L2)를 `NUMBER_NOT_IN_TABLE`로 버리고 통과.
  - 호출 12회 모두 `claude-opus-5-5`, 대체 0회.

- **REAL_TESTED(2026-12-14, claude-opus-5-5, A~D 기존 경로 실제 API 시험 4개 통과, 5분 15초)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api`.
  - 처음에는 anthropic 패키지가 설치되지 않아 모두 건너뛰어졌고, 설치 뒤 다시 돌렸다.
  - C 시험(`tests/live_api/test_stage_c_live.py`)은 `tests/test_stage_c.py`의 `R1`(`layout: CROSSOVER`, `max_runs: 4`)을 쓴다. 짝 배치 기본값 변경(2026-12-13) 뒤 처음 돈 실제 확인이지만, 시험한 것은 옛 교차 설계 경로다. 짝 배치(PAIRED_SCREEN) 경로는 실제 API로 아직 시험하지 않았다(MOCK_TESTED).
- **REAL_TESTED(2026-12-14, claude-opus-5-5, 새 경로: C 짝 배치·D 조합·E 문서)** — `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api/test_stage_c_paired_live.py tests/live_api/test_stage_d_combo_live.py tests/live_api/test_stage_e_live.py`.
  - C 짝 배치(PAIRED_SCREEN): 에이전트2·에이전트3 호출 모두 검증 통과(`runs/live_stage_c_paired.json`).
  - D 새 경로: 1회째 실패(에이전트2가 현 최적 다시 재배를 설정값으로 적어 Python이 DUPLICATE로 막음; 모의 시험에서 보이지 않던 설계 빈틈) → 수정(커밋 694b2a8) 뒤 통과. 쓸 수 있는 쌍 2/2, 에이전트3 VALIDATED.
  - E: 1회째 S15 실패(설정값 절의 변수 키·단위 속 숫자) → 변수 이름 슬롯 추가 뒤 통과. S14·S15 모두 슬롯 검사 통과, 서버 대체 모델 사용 없음.
  - 연구원 검수는 모의(SIMULATED), 측정 자료는 가상 재배 시설(정답 변형 V4)이다.
  - E1-b 구현 뒤(2026-12-14) `tests/live_api/test_stage_e_live.py`를 다시 실행해 통과했다(1 passed, E 작기 1회 경로, S14·S15 슬롯 검사 통과, 서버 대체 모델 없음). 다시 기르기 경로는 실제 API로 시험하지 않았다.

## A 단계 재점검 (2026-12-12)

[A 단계 1차 검수 및 수정 기록](reviews/2026-12-12-stage-a.md)에 항목별 재현 조건, 원인, 변경 파일과 테스트를 정리했다. 추가한 회귀 테스트 22건은 수정 전 코드에서 모두 실패했고 수정 후 모두 통과했다.

기준 코드는 `7e15eb3`이다. 이 점검에서는 Claude API를 호출하지 않았다. 위의 실제 API 기록은 기존 버전에서 얻은 결과다.

| 점검한 입력 | 수정 전 | 수정 후 |
|---|---|---|
| 목적 양식의 수량 하한을 40에서 55로 변경 | 2차 판정 승인과 근거 DB를 계속 사용 | 목적 승인부터 무효로 표시하고 이전 DB로 판정·삭제 차단 |
| 원문 인용은 0.80, 연구원 수정값은 9999 | 인용문만 확인하고 승인 | `NUMBER_NOT_IN_QUOTE`로 거부하고 원래 답 유지 |
| 제목이 같고 DOI가 다른 두 편 | 한 편으로 병합 | 두 편 유지. 같은 제목에 DOI가 여러 개면 DOI 없는 서지를 임의로 연결하지 않음 |
| 연구 유형 미확인, 표준편차 미기재 | 처리 실험으로 묶이거나 분산 계산 중단 | 원문으로 처리 실험을 확인한 뒤 묶음에 반영. 표준편차가 없으면 평균의 로그 반응비만 사용 |
| 기준 향과 목표 향이 같고 두 성분의 양의 이동 상한이 0.60과 0.01 | 시작 거리 0, 최선 거리 0.1425, 부분 가능 | 두 거리 모두 0, 가능 |
| 기본 모의 모드에서 추출 답 0건으로 검수 후 원문 삭제 요청 | PDF 5편 삭제 | 5편 모두 보존 |

- `claude/stage-a-literature`의 `5441168`에 저장된 후보 386건을 병합해 386건을 보존했다. 제목만 넣은 모의 선별 답 1,701개에서 인용 불일치가 702건에서 0건으로 줄었다. 이 수치는 인용문 대조 결과다.
- 같은 기록에서 검증을 통과한 S1·S2·S3·S5 답을 현재 코드로 다시 판정했다. 포함 343편, 참고 19편, 제외 24편으로 기존 초안과 386건 모두 일치했다. 원문 검토와 연구원 승인은 별도로 필요하다.
- 모의 논문 PDF 5편과 등록된 시험용 답으로 명령줄 흐름을 확인했다. 화학형 8건, 선별 20건, 추출 129건의 인용이 일치했고 추출 답 3건은 인용 불필요였다. 근거 묶음 4개를 저장한 뒤 원문 사본을 지워도 승인과 근거 DB가 유효했다.
- 규칙표 `basil-rules-2.2.1`에서 연구 유형(S5)을 원문으로도 확인할 수 있다. 2차 판정은 각 성분의 이동 구간을 벗어난 거리 제곱합이 최소가 되도록 공통 평균 log 이동을 구한다. 모든 성분의 이동 근거가 있는 난수 사례 5,000개(시드 27)에서 최선 거리가 시작 거리보다 커지지 않았다. 가법 가정과 규칙표 임계값은 그대로다.

## "추출 → 결정" 종단 시험 (실제 논문)

NOT_RUN(원문 없음). 이 세션은 네트워크 정책 때문에 검색·원문 받기를 할 수 없다. 아래 "다음 할 일" 참고.

## 질문표 시범 운영 (30편 이중 추출)

NOT_RUN(원문 없음).

## 모의 모드로만 검증한 것

- 2026-12-12 PR #8 원본의 기본 시험은 `python -m pytest -q`로 319개 통과, 실시간 API 시험 4개 건너뜀이다. C 이식 때 116개에 D 단계 시험(설계 12.7 대응, 검토 회귀 시험 52개 포함)을 더했다.
- D 단계 종단(가상 재배 시설, 모의 연구원): NEXT_ROUND v2(C 소급 판정, 처리 등록부, 대리 모델, 후보, 정지 권고) → DESIGN v3(유든 3작기, 원장 등록) → 작기 3개 → 잠금 → INTERPRETATION v2 → NEXT_ROUND v3 → 확인 차수 또는 FINALIZE·STOP·ADJUST_TARGET → E 인계·중단 보고. 실제 재배 경로(설정 파일 내보내기 → CSV 등록 → 잠금)도 시험한다.
- D 단계 운영 특성(`tools/oc_stage_d.py`, 변형마다 20회): 거짓 FINALIZE 0(이 정답으로는 평가 불가), 거짓 STOP V0·V1 0.55, V2 0.75, V3 0.95. 예시 양식은 5/5 ADJUST_TARGET.
- C 단계 종단(가상 재배 시설): 0차수 결정이 목표 조정이면 1차수 거부 → 확정 뒤 설계(원적색광 1개, UV는 설정값 없음으로 탈락, 2작기 교차) → DESIGN v2 → 작기 2번 실행·잠금(0차수 파일·B 단계 승인은 그대로) → 효과(리날룰·생체중 REPRODUCED, 전부 미검출인 성분은 추정 안 함) → POSITIVE → 예상 결과 방향 모두 맞음 → INTERPRETATION → 근거 비중 갱신 → 근거 DB v2(v1 보존). 에이전트2 수정안은 연구원이 고를 때만 처리 수준이 바뀐다.
- C 단계 회귀(이식 뒤 추가): 설계 파일을 바꾸면 작기 시작 거부, 목적 양식이 바뀌면 DESIGN v2 무효, 작기 시작 뒤 설계 재제안·재승인 거부, 작기별 이상 사건 번호(1·101·201)와 잠금 버전 분리, 보고서 변조나 작기 재잠금 뒤 INTERPRETATION 무효, 근거 DB v2 변조 감지와 v1 확인 유지, 선반별 양액 탱크의 EC 이상·보정(처리 선반은 그 선반 설정값으로 복귀), 인용하지 않은 숫자를 쓴 판정 기록 제거, 양액 탱크를 함께 쓰면 EC 요인 제외.
- B 단계 종단(가상 재배 시설): 0차수 입력 → DESIGN → 설정 파일 내보내기 → 36일 재배(10일차 냉방 고장 → 이상 → 보정안 → OPERATION_EVENT 승인 전에는 진행 거부 → 승인 뒤 보정 적용) → 수확 → DATA_LOCK(미등록 성분명 격리, 개체 1주 제외) → 기준 데이터 → 3차 판정 → 해석문 초안 → TARGET v3(품종 결정 필수, 근거 부족인데 CONFIRM이면 강행 사유 필수).
- 설계 재현성(같은 시드 → 같은 계획), 범위 밖 설정값 거부, 가상 시설 재현성, 해석문 검증(표에 없는 숫자·판정 불일치·인과 표현·없는 ID 문장 제거).
- A 단계 1~4번 종단(가짜 논문 5편): 목적 양식 → REQUIREMENTS → 화학형 → 1차 판정 → TARGET v1 → 선별 → SCREENING → 추출·인용 대조 → 근거 표 → EVIDENCE_TABLE → 근거 DB → 2차 판정 → TARGET v2(근거 부족이라 강행 사유 필요) → 원문 삭제.
- 순서 검사(앞 승인 없이 다음 단계 거부), 낡은 검수지 거부, 연구원 그룹 병합 뒤 확실성 재계산(HIGH → MODERATE), 인용문이 원문에 없는 연구원 수정 거부.
- 구조 검사: `herb_ai/` 코드에 작물·성분명 없음, 결정론 모듈의 LLM import 없음, `eval`·`exec`·`subprocess` 없음, 출력 스키마 금지 필드 없음, API 키 마스킹.
- 옛 개념 검사: `python tools/check_concept_terms.py` → 0건.

## 알려진 한계와 미확정 사항

- 모든 규칙표 수치(V3 2배, R-F1 10배, 0.1%, 상한 4배, 할인 가중치, 확실성 기준)는 **예시값**이다.
- clr 간극은 미검출 성분을 대체값(상대 조성 0.05%, 예시)으로 바꿔 넣으면 그 성분의 비율에 크게 끌린다(예: 목표 0.5% vs 대체값 0.05%). C·D 판정의 미검출 대체 규칙은 2026-12-13에 하나로 통일했다(검출값 그대로, 미검출만 고정값). 미량 성분을 목표에 넣을 때 판정 해석에 주의한다. 시범 운영 뒤 처리 방법을 정한다.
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
- C 단계: 0차수는 검수된 대로 방 단위 EC·pH 측정값 1개(양액 탱크 공유)로 둔다. 1차수는 사용자 확인대로 선반마다 탱크가 따로다. 실제 시설이 다르면 입력(`tank_per_shelf`)을 고친다.
- C 단계: 가상 재배 시설의 선반 고유 효과는 0차수(검수된 계산 순서)와 1차수 작기(작기마다 같은 시설 시드)가 서로 다르다. 가상 시설의 한계이며 분석에는 쓰지 않는다.
- C 단계: 한 작기의 이상 사건은 99건까지다(검수지 번호가 작기끼리 겹치지 않게). 넘으면 재배를 멈춘다.

- D 단계: 설계 11장의 잠정 결정 28개는 사용자가 아직 확인하지 않았다. 특히 #1(예시 목표는 `d_floor` ≈ 1.99 > 0.5라 첫 결정부터 목표 조정 권고), #2(D 작기 6·차수 2 상한), #3(C 브랜치 병합 선행).
- D 단계: 운영 특성에서 후보가 C 수준(원적색 0.12)을 넘지 못했고 거짓 STOP이 높다. 대리 모델 예측의 불확실성 불이익(거리 기대값의 상향 치우침, 바람직도 잘림)이 주원인으로 보인다. 아직 고치지 않았다.
- D 단계: 2차수 판정 구간 자유도가 대부분 2라 BORDERLINE이 많다(포함률 1.00, 보수적).
- D 단계: 재잠금으로 하류가 STALE이 된 뒤의 복구 절차가 없다. 그 길로 들어가는 재잠금은 미리 거부한다.
- D 단계: POSITIVE가 아닌 C 조건도 D 간격 격자로 반올림해 등록한다. 대조군과 간격 절반 이내인 C 조건이 있으면 D를 시작할 수 없다(robust-D-ROB-07, 보류).
- D 단계: 에이전트3 문장 검사는 숫자·코드·인과 표현만 본다. 숫자 없는 서술(예: "효과 구간이 모두 변화 없음 쪽을 포함")의 참거짓은 확인하지 않는다.
- D 단계: 근사로 둔 것은 결과 사이 사후 상관 0, 비교에서 작기 분산 제외, ω² 무가중 적률 추정, 대조군 기준값 고정이다.

## 다음 할 일

1. **네트워크가 허용된 `herb-guide-lab` 환경에서 새 세션을 연다.** 그 환경은 OpenAlex, PubMed, Europe PMC, Crossref, doi.org, PubMed Central, MDPI, Frontiers 주소를 이미 허용한다. 이 세션은 다른 세션이 만든 세션이라 그 환경으로 옮길 수 없었다. 그 환경에 `SMARTFARM_ANTHROPIC_API_KEY`가 있는지 확인한다.
2. 실제 논문 5편으로 A 단계를 끝까지 돌린다(화학형 문헌 1편 + 처리 실험 4편 정도). 결과를 이 문서의 "추출 → 결정" 절에 적는다.
3. 실제 연구원이 검수지(JSON)로 검수해 보고, 검수 시간과 불편한 점을 적는다.
4. B 단계를 실제 재배로 하려면: 0차수 입력의 설정값·측정 절차서를 연구실 실제 값으로 고치고, 재배 뒤 수확·GC-MS 결과를 `import-measurements`로 넣는다(`docs/stage_b_guide.md`).
5. C 단계 이식 브랜치(`claude/stage-a-preparation`)를 연구원이 검토해 main에 병합할지 정한다. D 단계도 같은 브랜치에 있다.
6. D 단계 잠정 결정(설계 11장 #1~#3, 검토 기록 3절의 설계 변경, robust-D-ROB-07)을 사용자가 확인한다.
7. D 단계 대리 모델·획득 방식의 치우침을 검토하고, `tools/oc_stage_d.py`로 거짓 STOP이 줄어드는지 잰다.
8. E 단계: 연구원이 E1-b-cap(다시 기를 때 최대 E 작기 수)을 확인한다. 다시 기르기 경로(합친 판정 S14·S15)를 실제 Claude API로 시험하는 실제 API 시험을 더한다(지금 `tests/live_api/test_stage_e_live.py`는 E 작기 1회 경로만 본다, `docs/reviews/2026-12-14-의사결정-필요.md`). 미룬 것(교차 2작기, 검출력 표, 슬롯 검사 나머지 규칙, PDF, 장비 되읽기, 농장 맞춤판)은 `docs/decisions/stage_e_paired.md` 12장.
