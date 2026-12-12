# 구현 계획서: 허브 생장 가이드 연구실 자동화 8단계 의사결정 AI (herb-guide-lab)

## 0. 문서 정보

| 항목 | 내용 |
|---|---|
| 기준 문서 | `docs/ARCHITECTURE.md` v1.4 (이하 [명세]). v1.1 변경의 단일 기준은 [명세 0.1](컨셉 전환)과 [명세 0.2](보완 결정 B1~B21)이다. v1.2 변경의 기준은 [명세 0.3](에이전트 구성 결정 AG1~AG18)이다. v1.3 변경의 기준은 [명세 0.4](에이전트 3개 구성과 실제 LED 작동, AG19~AG27)이다. v1.4 변경의 기준은 [명세 0.5](에이전트1 문헌 선별 기준, AG28~AG35)이고, 사람이 읽는 질문표 원본은 `docs/criteria/basil_screening_v2.md`(v2.1)다. 이 계획서와 0.2~0.5가 다르면 0.2~0.5를 따른다. 에이전트 구성·LLM 호출 위치·승인 묶음 구성·비평·근거 영향 검사·요인 제안·결과 문서 수치는 0.3이 0.1(C10 포함)보다 우선한다. 에이전트 이름과 수, 에이전트2의 판단과 수치 결정, 실제 장비 작동 범위, 논문 검수, 에이전트3 판단 형식은 0.4가 0.3과 명세 본문보다 우선한다. 에이전트1의 문헌 판단 방식, 근거 셀 계약, 출처를 세는 단위, 묶음과 확실성, 근거 거리는 0.5가 0.3·0.4와 명세 본문보다 우선한다. 원천 문서는 `docs/source/` 4개(01~03과 `04_컨셉_전환.md`·그림. 04가 01의 위탁 연구 전제보다 우선한다) |
| 계획서 버전 | **v0.6** (2026-12-10). 명세 v1.4의 에이전트1 문헌 선별 기준([명세 0.5]: 에이전트1은 질문표에 답만 하고 결정론 규칙표 `knowledge/criteria.py`가 포함·제외·데이터 층·실험 위험·묶음·확실성·근거 거리를 계산, M0 고정 계약 `CriterionAnswer`·`ExperimentRecord`·`CropProfile.criteria_catalog_id`, 독립 실험·연구 그룹 단위로 세기, 예시값 키 `evidence.factor_min_groups`·`evidence.gap_min_groups`, 확실성에 따른 결정 연결, `CR-CAUTION`과 표시 3종, 질문표 시범 운영 측정)을 반영했다. v0.5(2026-12-10)는 명세 v1.3의 에이전트 3개 구성과 실제 LED 작동([명세 0.4]: 에이전트1·에이전트2·에이전트3, 새 작업 `decide_environment`(슬롯 S18), LLM 작업 14개·슬롯 18개, 에이전트3 판단 형식 `JudgmentRecord`, 연구실 LED ON/OFF 실제 작동과 범위 검사)을 반영했다. 이전 Agent 2는 에이전트3이다. v0.4(2026-12-10)는 명세 v1.2의 에이전트 구성 결정([명세 0.3]: 혼합안, LLM 작업 13개·슬롯 17개, 결정론 전이표, 결정론 비평 `CR-*`, 근거 영향 검사, 승인 세션, 결과 문서 슬롯 참조)을 반영했다. v0.3(2026-12-10)은 v1.1 컨셉 전환(허브 생장 가이드 연구실 자동화, [명세 0.1])을 반영했다. v0.2(2026-12-09)는 v0.1 초안을 독립 검토자 2명(명세 대비 누락 / 실행 가능성)이 검토했고, 지적 33건(겹치는 것을 합쳐 30항목)을 반영했다(부록 C) |
| 상태 | **계획(구현 전).** 이 문서의 어떤 기능도 아직 구현되지 않았다 |
| 범위 | 저장소 `herb-guide-lab` 전체(이 프로젝트만 담는다) |
| 상태 표기 | `NOT_STARTED` → `IMPLEMENTED`(코드만 있음) → `MOCK_TESTED`(모의 모드 테스트 통과) → `REAL_TESTED`(실제 Claude API 검증). 코드를 썼다는 이유만으로 완료라고 하지 않는다 |

---

## 1. 무엇을, 어디까지 만드는가

### 1.1 최종 산출물

| 산출물 | 내용 | 위치 |
|---|---|---|
| 의사결정 AI | 8단계 사이클을 L1(연구실 시험 시설 작기 내 운영)·L3(연구실 자율 실험 차수)·L4(농장 현장 검증) 루프로 구현한 Python 패키지. 결과물은 생장 가이드(`GrowthGuide`: 목적별 변형·적용 범위·농장주용 점검 규칙·현장 검증 절차)와 농장별 맞춤판(`FarmAdaptation`), 농장 제어기용 설정 파일이다 [명세 0.1 C7] | `herb_ai/` |
| 가상 재배 시설 | 연구실 시험 시설(LAB)과 농장 프리셋(FARM)의 기후·양액·작물·향·센서·실험실·고장을 흉내 내는 시뮬레이터. 숨은 정답 V0~V3(스위트바질)과 일반성 검사용 합성 작물 `HERB-X` | `virtual_farm/` |
| 데모 실행기·평가기 | 시나리오를 한 명령으로 돌리고, 시뮬레이터 정답(`sim_truth`)과 대조해 합격 여부를 판정 | `demo/` |
| 화면 데이터 | 관제 UI 12화면 각각에 들어갈 데이터 묶음(JSON). 화면 자체는 만들지 않는다 | `runs/<run_id>/screens/<화면번호>.json` |
| 테스트 | 단위·아키텍처·통합·처리 동결 속성·시나리오·실제 API | `tests/` |
| 문서 | README(실행법), STATUS(구현·검증 상태), 실행별 감사 로그·보고서 | `README.md`, `docs/STATUS.md`, `runs/<run_id>/` |

### 1.2 완료 정의 (v0.1)

1. `python -m pytest -q`가 통과한다(기본: 모의 모드, 고정 시드, `slow`·`live_api` 제외).
2. 시나리오 A~F와 I가 모의 모드에서 [명세 10장] 합격 기준을 **번호별로 모두** 자동 판정으로 통과한다(4.9절 배정표). [명세 0.3.10]의 추가 합격 기준(질문 2-가, 공백 조사, 근거 영향 검사, 세션)도 같다.
3. 처리 동결 속성 테스트: 기본 50개 일정에서 불변식 위반 0건. `slow` 500개는 1회 실행해 결과를 STATUS에 적는다.
4. 아키텍처 정적 검사(D1~D12)와 작물 일반성 테스트(`HERB-X`, 4.4)가 통과한다.
5. 실제 Claude API(`claude-opus-5-5`)로 LLM 작업 14개(에이전트1 8개, 에이전트2 1개, 에이전트3 5개, [명세 0.3.2·0.4.1])를 각 1회 호출한다. 판정 기준은 (a) 스키마 통과, (b) 검증 파이프라인 실행 결과(유지·제거 문장, 통과 여부) 기록, (c) 검증 실패 시 H10 경로 동작이다. 대체 모델 없이 `claude-opus-5-5`가 답한 작업만 `REAL_TESTED(claude-opus-5-5)`로 적는다. "추출 → 결정" 종단 시험([명세 0.3 AG15])은 게이트가 아니라 측정이다. 원문이 있으면 1회 돌려 추출 정밀도·재현율과 결정 변화를 기록하고, 원문이 없으면 `NOT_RUN(원문 없음)`으로 적는다. 질문표 시범 운영([명세 0.5.3], 30편, 결정에 쓰이는 질문의 이중 추출 일치율·카파)도 게이트가 아니라 같은 방식의 측정이다(4.6).
6. 효과 3 벤치마크(검증할 가설)를 실행하고, 유리·불리한 결과를 모두 STATUS에 적는다. 기본은 시드 5개, `slow`는 [명세 11.6]의 시드 20개다.
7. 잡음에 따라 결과가 달라지는 합격 기준(B, C(2), D, E-2, F-1, F-2)은 다중 시드 통과율을 재서 STATUS에 적는다.
8. `docs/STATUS.md`에 구성 요소별 상태, 모의/실제 검증 구분, 알려진 한계가 적혀 있다.
9. 연구실 LED 실행 경로([명세 0.4.5])의 범위 검사·드라이런 기본·수동 우선과 비상 정지·실패 시 안전 상태 테스트가 가상 어댑터로 통과한다. 실제 LED 작동 확인은 장비 구성(드라이버·통신 방식)이 정해진 뒤 따로 기록하고, 그 전에는 STATUS에 `NOT_RUN(장비 미정)`으로 적는다.

선택(v0.1 이후로 미뤄도 되는 것): 시나리오 G·H, 관제 UI 화면 구현.

---

## 2. 구현 전략

| # | 방침 | 이유 |
|---|---|---|
| 1 | **계약 먼저, 단 두 등급으로.** `core`·`ports`·L1 경로 `domain`은 M0에서 **고정**한다. L3·L4 전용 `domain` 모델은 **잠정**으로 두고 M3·M5에서 알고리즘과 함께 다듬는다 | 약 100개 파일의 병렬 작업이 서로 깨지지 않게 하되, 알고리즘보다 먼저 모든 모델을 굳혀 잦은 계약 변경이 생기는 일은 피한다 |
| 2 | **포트 추적 후 고정.** M0에서 ports를 고정하기 전에 시나리오 A~F·I의 데이터 흐름을 포트 호출 단위로 한 번 따라가 빠진 경로(수동 측정, INSPECT 회신, 생육 측정, 0차 기준 시료·품종 기준 프로파일·QC 이력)를 채운다 | 뒤 마일스톤에서 포트가 모자라면 계약 변경과 전체 재시험이 필요하다 |
| 3 | **재현성 설계를 M0에서 고정.** 정규 JSON 해시 함수는 `core`에 하나만 둔다. 난수는 `numpy.random.SeedSequence.spawn`으로 용도별(센서 잡음·작물 변이·실험실·고장·BO·부트스트랩·모의 LLM) 독립 스트림을 쓰고, 시뮬레이터는 구획·센서별 하위 스트림을 쓴다. ID는 접두별 카운터로 만든다. 결정 해시는 ID·시각을 뺀 내용으로 정의한다 | 구성 요소 하나를 더하거나 빼도 다른 난수열·ID가 밀리지 않아야 시나리오 G(결정 해시 동일)와 "같은 증상, 다른 원인" 비교가 성립한다 |
| 4 | **마일스톤마다 돌아가는 수직 슬라이스.** 각 마일스톤 끝에는 실제로 돌릴 수 있는 시나리오가 하나 이상 있다. 그 시나리오가 의존하는 기능은 같은 마일스톤이나 그 앞에 배정한다 | 계층만 쌓으면 마지막에야 통합 문제가 드러난다 |
| 5 | **판정 가능성을 먼저 확인.** M1 끝에 "판정 가능성 스파이크"로 시나리오 D·E·F의 합격 조건이 시뮬레이터와 예시 임계값에서 실제로 달성 가능한지 계산한다(4.3) | 명세 기본값(반복 3, t 분위수 df=2, 식물 변이 10%)으로는 확정(FINALIZE)이 거의 나오지 않을 수 있다. 이 사실을 M3 끝이 아니라 M1 끝에 알아야 한다 |
| 6 | **결정론 먼저, Claude는 나중에.** 14개 LLM 작업은 M3에서 모의 클라이언트와 전체 검증 파이프라인으로 먼저 동작시키고, Claude 클라이언트는 M4에서 같은 인터페이스로 붙인다 | LLM은 슬롯 표(`LLM_SLOTS`, 18개 슬롯)에서만 호출되고 판정·실행에 관여하지 않는다. 승인되지 않은 서술 슬롯 출력은 결정론 산출물의 `content_hash`·`plan_hash`·원장 예측을 바꾸지 않고(승인된 가설은 `CR-MECH` 플래그 표시에만 쓰인다), 승인 묶음에 들지 않은 제안 출력은 결정에 영향이 0이다(AG3 불변식, M3a 속성 테스트). 다만 LLM은 승인된 제안 슬롯 출력(S01 선별, S02 추출 수치. 둘 다 질문표 답이며 결정론 규칙표를 거친다 [명세 0.5], S03·S13 요인 제안, S04 핵심 성분, S08 성분명 매핑, S18 환경 조절 판단)을 거쳐 결정에 영향을 준다. S18의 운영 조절 수치는 승인되면 그대로 실행 후보가 되고, 처리 조건 수정안은 결정론 결과와의 차이를 보인 뒤 연구원이 고른다 [명세 0.4 AG22]. 그래서 모의와 실제 API의 결정이 같다고 가정하지 않고, M4의 "추출 → 결정" 종단 시험으로 그 영향을 잰다 [명세 P8, 0.3 AG3·AG15] |
| 7 | **시뮬레이터 격리.** `virtual_farm`은 별도 패키지이고 `herb_ai`가 import하면 테스트가 실패한다. 정답 기록(`sim_truth`)은 `demo/evaluate.py`만 읽는다 | 정답이 AI 쪽으로 새면 검증이 무의미해진다 [명세 P12] |
| 8 | **예시값과 계수는 한곳에, 바꾸면 기록.** 임계값은 `ExampleConfig`, 시뮬레이터 계수는 `virtual_farm/params.py`에만 둔다. 계수는 (a) 공용 물리·센서 계수와 (b) 작물 프로파일·정답 변형별 작물·향 반응 계수로 나누고, 시나리오는 (b)만 바꾼다. 바꿀 때마다 부록 B에 이유와 영향 시나리오를 적는다 | 확정되지 않은 값이 코드 곳곳에 숨거나, 시나리오를 통과시키려고 계수를 몰래 맞추는 일을 막는다 [명세 12장] |
| 9 | **실패의 기본값은 MAINTAIN.** 모든 단계 끝에서 보류 규칙(H01~H14)을 평가하고, 예외 경로는 현 프로토콜 유지로 수렴시킨다 | [명세 5.4~5.5] |
| 10 | **마일스톤 게이트.** 구현 → 통합 → 적대적 검토(명세 일치·버그) → 수정 → **지금까지의 모든 시나리오 재실행** → STATUS 갱신 → 커밋·푸시 | 다음 마일스톤이 결함 위에 쌓이지 않고, 계수·계약 변경이 앞 시나리오를 깨뜨리면 바로 드러난다 |
| 11 | **작물은 데이터로.** 작물은 `CropProfile`(`knowledge/crops/<crop_id>.json`)로 받고, `herb_ai/`에 작물명·성분명 상수를 두지 않는다. 문헌 질문 카탈로그(질문·선택지·종·화학형 목록·목표·주의 성분·규칙표 값)도 작물 프로파일 데이터다([명세 0.5 AG30]). 정적 검사 D11은 M0 첫 커밋부터, 합성 작물 `HERB-X`로 L3를 돌리는 작물 일반성 테스트는 M3a부터 게이트에 넣는다 | 첫 대상(스위트바질) 전용 가정이 코드에 숨으면 다른 허브로 넓힐 때 전체를 다시 고쳐야 한다. 문자열 검사만으로는 성분 개수·단계 이름·작기 일수 같은 가정을 잡지 못하므로 실행 검사를 같이 둔다 [명세 0.1 C6] |
| 12 | **가이드 생성·농장 맞춤은 L3와 분리된 결정론 모듈.** `guide/variants.py`(`build_guide`)와 `guide/adapt.py`(`adapt_guide`)는 승인된 산출물(확정 결과·처리 성적표·대리 모델)과 시설 정의만 입력으로 받는다. 같은 작물 프로파일·목표 버전의 승인된 가이드가 있으면 새 농장 요청은 L3 차수 없이 `adapt_guide`만 실행한다(가이드 재사용 경로, 새 작기 0건) | 한 번의 연구실 실험 결과를 여러 농장에 재사용하는 것이 연구실 자동화의 핵심 가치다. 맞춤이 L3 루프에 묶이면 농장마다 실험을 다시 돌려야 한다 [명세 0.1 C11] |
| 13 | **판단은 에이전트2, 실행은 Python, 실제 작동은 LED ON/OFF만.** 에이전트2의 수치는 검증 파이프라인(7.6) → 범위 검사(`control/led_guard.py`) → 연구원 승인을 모두 통과해야 `control/led_adapter.py`가 실행한다. 명령은 Python이 enum(`ON`·`OFF`)과 검사된 시각으로만 만든다. 기본은 `led.dry_run=True`(가상 어댑터)다 | 에이전트 출력이 장비 명령이 되는 경로를 없애고, 실제 작동 범위를 사용자 결정([명세 0.4 AG23·AG27])으로 한정한다 |

---

## 3. 8단계가 코드 어디서 어떻게 돌아가는가

### 3.1 단계 × 루프 지도

사용자가 정한 8단계는 `herb_ai/stages/s01_goal.py` ~ `s08_reevaluate.py` 8개 파일이다. 같은 단계가 루프마다 다른 함수로 구현되고, 오케스트레이터(`orchestrator/`)가 루프별로 단계를 연결한다. 단계 모듈끼리는 서로 import하지 않고, 공유 로직은 `stages/common.py`에 둔다.

| 단계 | L1 연구실 시험 시설 작기 내 운영 (사건이 생길 때) | L3 연구실 자율 실험 (차수 경계) | 판단 방법 | LLM 역할 (초안만) | 확정 주체 | 검증 시나리오 |
|---|---|---|---|---|---|---|
| **01 목표 확인** | `operation_reference`: 승인된 실험 계획의 구획별 설정값·대역·안전 한계 로드 | `build_target`·`build_objective`·`assess_feasibility`·`compute_round_budget`: 목표 향(핵심 성분·허용 범위), 단일 목적 + 확률 제약, 케모타입 실현 가능성, 차수 상한. n차는 목표 버전 확인·조정 | 규칙 R-F1~R-F3, 탐색 공간 = LAB 범위 ∩ 근거 범위(± 여유) ∩ 가이드 대상 농장 범위 | 에이전트1: 핵심 성분 후보(S04, H10이면 결정론 대체 RF-KC1), 0차 새 요인·수확 전 처리 제안(S03, 수치 필드 없음, 결정론 필터와 연구원 채택을 거쳐야 반영), 실현 가능성 서술(S05), n차 목표 조정 서술(S09) | 연구원(TARGET) | D, E |
| **02 현재 상태 인식** | `ingest_tick`·`operation_snapshot`: 이중 센서·수동 측정·적용/승인 설정값·이벤트 | 0차: 문헌 선별·추출 → 근거 표, `baseline_snapshot`(기준 시료 GC-MS·품종 기준 프로파일). n차: `round_snapshot`(잠금된 수확·GC-MS·전력·관능 + L1 품질 표시) | 결정론 수집·단위·품질 검사, 성분명 사전 정규화, 인용 대조, 문헌 규칙표(포함·제외·층·위험·묶음·확실성·근거 거리, [명세 0.5]) | 에이전트1: 선별(S01)·추출(S02) = 질문표 답만(답마다 인용문·위치), 0차 공백 조사 1회 포함 / 에이전트3: 미등록 성분명 매핑(S08: 0차 기준 시료, n차 잠금 전, F4 재잠금) | 연구원(SCREENING·EVIDENCE_TABLE = 사람 검수 단계 [명세 0.4 AG24]·DATA_LOCK) | A, B, D, E |
| **03 상태 평가** | `OperationAssessor.update`: 대역+지속+히스테리시스 → 이탈, 잔차 EWMA/CUSUM → 악화, 이중 센서 불일치 → 센서 의심 | 0차: `assess_gap`(기준 프로파일 ↔ 목표). n차: `score_treatments`·`assess_progress`(실측 판정 + 모델 제약 확률) | SPC, CLR/Aitchison 거리, GP 제약 확률 | – | 결정론 | A, B, C, D |
| **04 원인 추론** | `diagnose_incident`: 진단 트리(설정 드리프트 / 1차·2차 센서 고장 / 장비 고장 / 양액 드리프트 / 공용 설비 / 미상) | 0차: `attribute_gap`. n차: `check_measurement_artifacts`(6종) → 분석 단위 규칙(EC는 탱크 그룹 split-plot, 방 요인은 식별 불가 판정) → 블록 OLS·정확 순열검정(Holm/BH) → 성분 기여 → 문헌 대조 | 결정 트리, 통계 검정 | 에이전트3: 기전 가설(S10)·해석문(S11)(인과 표현은 실험 근거가 있을 때만. 판단마다 `JudgmentRecord`, 에이전트2의 예상 결과 대조 포함 [명세 0.4.4]) / 에이전트1: 가설·해석문 문장 비평(S12 `critique_evidence`, `SCOPE_OVERREACH`·`EVIDENCE_CONFLICT` 플래그만) | 연구원(INTERPRETATION) | B, C, D, F, H |
| **05 대응 방안 생성** | `operation_candidates`: 닫힌 플레이북 11종(MAINTAIN 항상 포함). 처리 변경은 메뉴에 없음 | 0차: maximin LHS + 앵커. n차: GP 3개 → 결합 실현 확률 × 제약 EI → kriging believer, 슬롯(앵커·현 최적 재현·이용·탐색) + 메타 옵션(확정·목표 조정 등) | 플레이북 규칙, 베이지안 최적화 | 에이전트1: n차 ADD_FACTOR 요인 제안(S13, 수치 필드 없음, 연구원 채택을 거쳐야 반영). 후보 설명은 결정론 템플릿(`created_by=DETERMINISTIC`) | 결정론 | B, C, D |
| **06 비교·검증** | 가드레일(G-SAFE·G-PROT·G-COMP 등) → 위험 등급 R0~R4 → 보류 규칙. 모든 후보 차단 시 1회 재생성 후 H11 | 가드레일·예측·제약 확률·비용·부작용·설계 타당성(반복·교락·검정력) → 사전식 순위 | 결정론 규칙(비평 규칙 `CR-*` 포함), 몬테카를로 검정력 | 에이전트1: 처리 단위 근거 비평(S06 `critique_evidence`, `EVIDENCE_CONFLICT`만. 순위·차단 권한 없음) | 결정론 | C, D, H |
| **07 결정·실행** | `decide_operation`: R0 기록 / R1 자동 복구(조건 7개) / R2 연구원 승인 후 실행. 실행 전 원장에 예측 등록 | `decide_round_conditions`·`compile_plan`·`register_round_predictions`: 다음 차수 처리 → 실험 계획(배치·스케줄·해시) → 예측 등록 → 적용. 확정이면 `finalize_recipe` → `build_guide`(목적별 변형) → GUIDE_RELEASE → `adapt_guide`(농장 맞춤) → FARM_ADAPTATION → 내보내기 → FIELD_PLAN → L4 | `Executor`가 승인·해시·원장·어댑터를 확인한 뒤에만 `ControlAdapter` 호출. 가이드 생성·농장 맞춤은 결정론 규칙 [명세 0.1] | 에이전트2: 환경 조절 판단(S18 `decide_environment`, 07 NEXT_ROUND 직전 매 차수 1회(잠정, AG26). 운영 조절 수치는 최종 판단, 처리 조건은 수정안만, 실행하지 않음 [명세 0.4.3]) / 에이전트1: 계획서 근거 문장(S07, NEXT_ROUND 승인 뒤, DESIGN 묶음) / 에이전트3: 연구 보고서(S14)·가이드 설명문(S15)·맞춤판 설명문(S16, `READY_FOR_FIELD_VALIDATION`만) 초안. 양·판정·성분명은 슬롯 참조로만 쓰고 `render_document`가 값을 붙인다 | 연구원(OPERATION_EVENT·NEXT_ROUND·DESIGN·GUIDE_RELEASE·FARM_ADAPTATION) | A-2, B, D, I |
| **08 결과 관찰·재평가** | `reevaluate_operation`: `check_at`에 복귀 확인, 실패 시 03 재진입, 3회 실패 시 자동 복구 잠금 | `reevaluate_round`·`stop_rule`: 원장 예측 채점(z, 포함률), VOC 일치도 → SURPRISE면 04 재추론, 측정 문제면 02 보정, 실현 불가면 01 목표 조정, 충족이면 확정 | 원장 기반 채점, 정지 규칙 | – | 결정론 + 연구원 | A-2, B, D, E, F |

**"실행"의 해석** [명세 13.9 #17]: (a) L1에서 제어기의 적용 설정값이 승인값과 달라졌을 때의 복구, (b) 차수 경계에서 승인된 실험 계획(제어 대상·조절량·시점 = 변수·수준·생육 단계 스케줄)을 적용, (c) 승인된 농장 맞춤판(`FarmAdaptation`)을 농장 제어기용 설정 파일로 내보내고 농장 시뮬레이터 프리셋(`FARM-A`, `FARM-B`)으로 현장 검증, (d) 승인된 운영 조절 중 연구실 LED ON/OFF(켜는 시각·끄는 시각, 켜는 시간)를 범위 검사(`control/led_guard.py`) 뒤 `control/led_adapter.py`로 실행. 실제로 작동하는 장비는 연구실 LED ON/OFF뿐이다. 그 밖의 연구실 장비는 가상 재배 시설 어댑터와 설정 파일 내보내기만 쓰고, 농장 장비는 작동하지 않는다(`RealEquipmentAdapter`는 LED 밖 명령을 항상 거부한다). 기본은 `led.dry_run=True`(가상 어댑터)이고, 장비 드라이버·통신 방식은 이번 범위 밖이다(미정) [명세 0.4 AG23, 0.4.5].

### 3.2 L3 루프의 실제 호출 순서 (고정)

08은 이번 차수 데이터(02·03의 산출물)를 채점해야 하고, 그 결과가 다음 차수의 01·05에 들어간다. 그래서 L3의 호출 순서는 단계 번호와 다르다. 대리 모델 적합은 오케스트레이터가 한 번 호출하고 결과를 여러 단계에 넘긴다(D9: 단계끼리 import 금지). 단, INTERPRETATION에서 정한 제외 집합이 적합 때와 다르면 05 전에 다시 적합한다.

다음 단계는 `orchestrator/stage_graph.py`의 전이표 `STAGE_GRAPH`가 정한다. LLM은 `orchestrator/llm_slots.py`의 슬롯 S01~S18에서만 부르고, 슬롯 상태(정상·H10)로만 전이에 영향을 준다. 예외는 결정론 `evidence_gaps`가 미승인 추출 결과에서 공백 조사 대상을 정하는 경우 하나이고, 그 결과도 SCREENING 보충판 승인을 거친다. 승인 요청은 단계가 열지 않는다. 단계는 `StageResult.approval_needed`만 돌려주고, 슬롯 호출·근거 영향 검사(EI-1~EI-4)·검토 요약지가 끝나면 오케스트레이터가 요청을 연다. 같은 진입점 안에서 이어지는 요청은 승인 세션(`ReviewSession`) 하나로 묶인다 [명세 0.3 AG2·AG3·AG14]. 아래 표의 [ ]는 승인 요청, ⟨ ⟩는 연구원 입력이다. 순서의 기준은 [명세 0.3.3]이고, S18의 위치는 [명세 0.4 AG26]의 잠정 기본값(매 차수 한 번, 07 NEXT_ROUND 직전)이다.

| 진입점 | 호출 순서 | 단계 사이에 넘기는 객체 |
|---|---|---|
| `RoundLoop.run_round0()` (REQUIREMENTS 승인 후) | **02 문헌:** S01 → `verify_quote` → 규칙표(포함·제외) → [SCREENING] → S02 → `verify_quote` → 규칙표(실험·연구 그룹·층·위험·묶음·확실성·거리) → `evidence_gaps` →(공백이 있으면 S01 공백 조사 → [SCREENING 보충판] → S02 공백 조사 → `verify_quote` → 규칙표. 최대 1회) → EI-1 → [EVIDENCE_TABLE] → **02 기준 시료:** GC-MS 적재 →(미등록 성분명이 있으면 S08 → ⟨성분명 매핑 확인⟩, 확인 기록은 TARGET 묶음) → `BaselineSnapshot` → **01:** S04(H10이면 RF-KC1) → S03 → AG9 필터 → ⟨`FactorAdoption`⟩ → `build_search_space` → `build_target`·`build_objective` → S04 누락 검사 → `assess_feasibility` → `compute_round_budget` → EI-2 → S05 → [TARGET] → **03** `assess_gap` → **04** `attribute_gap`(둘 다 승인된 TargetSpec이 필요하므로 TARGET 뒤. 0차 진단 정보이며 실현 가능성 판정과 초기 설계에는 들어가지 않는다) → **05** `initial_design`(LHS + 앵커, 문헌 사전 모델 예측) → **06** 비교(`CR-*`, `CR-MECH` 제외) → S06 → **07** `decide_round_conditions` → EI-3 → S18(`decide_environment`. 0차는 에이전트3 판단 없이 검수된 근거만 받는다) → [NEXT_ROUND] → `compile_plan` → S07 → [DESIGN] → `prior_only` 예측 등록 → 1차 작기 시작 | `CriterionAnswer`·`ExperimentRecord`, `EvidenceCell` 목록, `EvidenceBundle`(잠정), `EvidenceGapReport`, `EvidenceInfluenceReport`, `BaselineSnapshot`, `FactorCandidate`, `FactorAdoption`, `SearchSpace`, `GoalPackage`, `GapAssessment`, `CandidateSet`, `ComparisonReport`, `EnvironmentDecisionDraft` |
| `RoundLoop.on_data_lock(lock_id)` (DATA_LOCK 승인 후) | 02(`round_snapshot`) → [오케스트레이터: `fit_surrogates` + 후보 풀] → 03(`score_treatments`) → 08(원장 채점·VOC 일치도·`stop_rule`) → [`FeedbackRouter.route`: 처리 순서대로 정렬한 경로 목록, F4 → (F3·F5) → F2] → **F4가 있으면 먼저:** 02 보정안 → [DATA_LOCK 재승인](S08 포함) → 재채점 → 08 재평가(F4는 (원인, 잠금 버전)마다 1회. 보정안이 거부되면 "측정 보정 미적용" 표시를 달고 계속) → **F3·F5를 함께:** 01(목표 버전 확인. F5의 ADJUST_TARGET이면 `propose_target_adjustment` → S09 → [TARGET 재승인]. F5의 FINALIZE 권고는 현 최적 처리나 그 근거 처리에 F3(SURPRISE)이 걸려 있으면 낼 수 없다) → 04(효과·해석, F3 재추론 포함 → S10·S11 → S12 → [INTERPRETATION]. 04 도중 F4가 생기면 진행 중인 초안은 SUPERSEDED) → [오케스트레이터: 제외 집합이 바뀌었으면 대리 모델 재적합] → 05 → 06(`CR-*` 전체) → S06 → 07 →(EI-3: `prior_only` 예측이나 문헌 사전 평균을 쓸 때만) → S18(승인된 `JudgmentRecord`의 `feedback_to_agent2` 포함) → [NEXT_ROUND] → `compile_plan` → S07 → [DESIGN]. **ADD_FACTOR**(08 선행 조건 충족 또는 연구원이 NEXT_ROUND에서 요청): S13 → AG9 필터 → ⟨`FactorAdoption`⟩ → 새 `SearchSpace` 버전 → EI-4 → 05·06 재실행. 연구원 요청이면 진행 중인 NEXT_ROUND 요청은 SUPERSEDED가 되고, TARGET은 다시 승인받지 않는다. F2는 다른 경로가 없을 때만 쓴다 | `RoundSnapshot`, `SurrogateBundle`, 후보 풀(점별 평균·분산), `TreatmentScorecard`, `Reevaluation`(`routes`), `FeedbackRoute`, `Diagnosis`, `Hypothesis`(승인된 가설, `CR-MECH` 입력), `CandidateSet`, `ComparisonReport`, `SearchSpace`, `FactorCandidate`·`FactorAdoption`(ADD_FACTOR), `EvidenceInfluenceReport`(EI-3·EI-4), `JudgmentRecord`(승인된 판단), `EnvironmentDecisionDraft` |
| `RoundLoop.resume(approval_id)` | 승인 결정이 난 지점의 다음 단계부터 재개 | 승인된 `Artifact` |
| 확정 이후 (NEXT_ROUND에서 FINALIZE 승인 후 `resume`) | 07(`finalize_recipe`: 확정 처리의 단계별 설정값) → [`guide.build_guide`: 목적별 변형(주 목적 = 확정 결과)·적용 범위·`FarmerRule`·현장 검증 절차] → S14 `draft_report`(연구 보고서)·S15 `draft_guide_text`(농장주용 설명문). 둘 다 양·판정·성분명을 슬롯 참조(`{{q:}}`·`{{v:}}`·`{{c:}}`)로만 쓴다 → [`reporting.render_document`: 정규식 치환으로 값·단위·값 구분 표시를 붙임] → [GUIDE_RELEASE] → [`guide.adapt_guide`: 대상 농장마다 맞춤판, H14 판정] → S16 `draft_guide_text`(`READY_FOR_FIELD_VALIDATION` 맞춤판만, 같은 방식으로 렌더링) → [FARM_ADAPTATION] → 내보내기(`ExportOnlyAdapter`, 농장 제어기용 설정 파일) → [FIELD_PLAN] → L4. `READY_FOR_FIELD_VALIDATION` 맞춤판만 FIELD_PLAN으로 가고, `NEEDS_LAB_CONFIRMATION`·`HELD`(H14)는 연구실 확인 차수 제안으로 간다. **STOP(B11)** 이면 `FINALIZING(report_only)` → S14만(S15는 부르지 않음) → [GUIDE_RELEASE, 보고서만] → `STOPPED`. S14~S16은 REQUIRED 슬롯이라 H10이면 연구원이 직접 쓸 때까지 그 승인만 기다린다(`self_authored`) | `GrowthGuide`(`GuideVariant`, `ValidityDomain`), 보고서 묶음, `SlotDocument`, `FarmAdaptation`, 내보내기 파일 |
| 가이드 재사용 경로 (`run_reuse`. REQUIREMENTS 승인 시 같은 작물 프로파일·목표 버전의 승인된 가이드가 있을 때) | [`guide.adapt_guide`] → S16 `draft_guide_text`(`READY_FOR_FIELD_VALIDATION` 맞춤판만) → FARM_ADAPTATION 승인 → 내보내기 → FIELD_PLAN 승인 → L4. L3 차수를 돌리지 않는다(새 작기 0건) [명세 0.1 C11] | 승인된 `GrowthGuide`, `FarmAdaptation`, `SlotDocument` |

진입점은 여섯 가지다: `run_round0`, `on_data_lock`, `resume`, `run_reuse`, `confirm_from_adaptation`(B6 연구실 확인 차수), `field_bias_round`(F8) [명세 0.3.3]. L4 종료 뒤의 S17(`draft_report`, 현장 검증 보고서)은 승인 종류가 없는 초안이다. 연구원 읽음 확인(`draft_reviewed`)만 기록하고, 전달·내보내기·F9·다른 슬롯 입력에 쓰지 않는다.

**에이전트2 결과의 처리** [명세 0.4.5]. S18의 처리 조건 수정안(`TREATMENT_MODIFICATION`)은 NEXT_ROUND 묶음 안에서 결정론 결과와 나란히 보이고 연구원이 고른다. 수정안은 무작위·블록 설계와 처리 동결을 깨지 못한다. 운영 조절(`OPERATION`)은 처리에 속하지 않는 설정(예: 생육 단계 전환 시 공통 일장)만 바꾸고, 기존 OPERATION_EVENT(R2) 승인을 거친다. 승인 12종은 늘리지 않는다. 실행 순서는 7.6 검증 → `led_guard` 범위 검사 → 승인 → `led_adapter` 실행 → 결과 확인 → 감사다. `expected_outcome`은 실행 전에 예측 원장에 등록하고, 다음 차수 04에서 에이전트3이 대조한다.

---

## 4. 마일스톤

규모는 테스트를 포함한 대략적인 추정이다.

| 마일스톤 | 핵심 결과 | 돌릴 수 있게 되는 것 | 규모(추정) |
|---|---|---|---|
| M0 기반 계약 | core·ports·domain(작물 프로파일·가이드 계약, [명세 0.3.12] M0 고정 계약 포함)·store·governance, STATUS·README 골격 | 단위 테스트, 아키텍처 검사(D1~D12) | 파일 ~34, ~4k줄 |
| M1 가상 재배 시설 | virtual_farm 전체(LAB·농장 프리셋, 바질 V0~V3·`HERB-X` 정답) + 어댑터 + `sim_truth` + 판정 가능성 스파이크 | 50일 작기 시뮬레이션, D·E·F 달성 가능성 수치 | 파일 ~14, ~2.8k줄 |
| M2 L1 운영 루프 | 연구실 시험 시설 작기 내 8단계 + Executor + 차수 부트스트랩 + L1 평가기 | **시나리오 A·B·C-L1**, 처리 동결 속성 테스트 | 파일 ~18, ~3.5k줄 |
| M3a L3 사이클 (0차 → 2차) | 통계·향 거리·GP/BO·설계 + 전이표·슬롯 표 + 모의 LLM 14작업(에이전트2 S18·에이전트3 `JudgmentRecord` 포함) + 검증 파이프라인 + 문헌 파이프라인(공백 조사, 규칙표 엔진·묶음·확실성·근거 거리 포함, [명세 0.5]) + 근거 영향 검사·승인 세션·`CR-*`(`CR-CAUTION` 포함) | **0차 → 1차 → 2차 사이클**, **C-L3**, 작물 일반성 테스트(`HERB-X`), 질문 2-가·공백 조사·근거 영향 검사·세션·문헌 선별 기준 합격 기준 | 파일 ~36, ~6.9k줄(v1.4 규칙표 포함 재추정, 잠정) |
| M3b L3 완주 | 정지 규칙·확정·생장 가이드(목적별 변형)·농장 맞춤·결과 문서 렌더러(`reporting/render.py`)·보고서·내보내기 | **시나리오 D**(0차 → 4차 → 확정 → GUIDE_RELEASE), **시나리오 I**(가이드 생성·농장 맞춤·재사용) | 파일 ~9, ~2k줄 |
| M4 Claude 연결 | Claude 클라이언트·결함 주입(새 결함 포함)·주입 대응·실제 API 검증·"추출 → 결정" 종단 시험·AG18 수집기 | **시나리오 E-1**, 실제 API 14작업 | 파일 ~6, ~1.5k줄 |
| M5 되먹임·현장 검증 | 잠금 개정·STALE·재추론·목표 조정·L4(`FarmAdaptation` 기반)·지식 저장소·연구실 LED 범위 검사와 어댑터(`control/led_guard.py`·`control/led_adapter.py`) | **시나리오 E-2·F**, D의 현장 검증 완주, LED 실행 경로(가상 어댑터) | 파일 ~10, ~2.4k줄 |
| M6 벤치마크·마무리 | 효과 3 벤치마크·다중 시드 통과율·선택 시나리오·문서 | 벤치마크 보고, G·H(선택), 최종 STATUS | 파일 ~8, ~1.5k줄 |

### 4.1 M0. 기반 계약

- **범위:** `pyproject.toml`, `.gitignore`(`runs/`, `.env`, `__pycache__/`), `herb_ai/core/*`(values, units, ids, evidence, artifacts, contracts, config, errors), `herb_ai/ports.py`, `herb_ai/domain/*`(15개 파일 + [명세 0.1] 신규 자료구조. 파일 배치는 [명세 8.1]을 따른다), `knowledge/crops/<crop_id>.json`(작물 프로파일 데이터: 스위트바질)과 질문 카탈로그 `knowledge/crops/criteria/basil-screening-2.1.json`(잠정 경로, [명세 0.5 AG30]), `tests/fixtures/crops/`(합성 작물 `HERB-X`와 그 질문 카탈로그, 지식 저장소에 넣지 않는다), 로더(M2 차수 부트스트랩이 생육 단계를 쓴다), `herb_ai/store/*`(repository, ledger, datalock), `herb_ai/governance/*`(audit, approvals, hold, risk, guardrails), `tests/test_architecture.py`, `docs/STATUS.md` 골격([명세 11.5] 형식), `README.md` 최소판(테스트 명령, 현재 상태).
- **핵심 내용:**
  - `Quantity` 7종 값 구분과 `derive()`의 최약 근거 승계 규칙, 근거 ID 필수, VOC 측정 조건 필수 [명세 6.1].
  - 재현성 계약: 정규 JSON 해시(`core`에 하나), 용도별 난수 스트림 팩토리, 접두별 ID 카운터, 결정 해시 정의(2장 #3).
  - 포트 추적 결과 반영: `FacilityDataSource.manual_readings`, `growth_measurements`, `LabService`의 기준 시료·품종 기준 프로파일·QC 이력 제공, `CultivationOps`의 INSPECT 작업 → 수동 측정 회신 규칙(2장 #2).
  - `Artifact[T]` 상태 기계와 내용 해시(승인 후 내용이 바뀌면 승인 무효) [명세 5.2, 6.7]. 승인 만료(EXPIRED → MAINTAIN).
  - 예측 원장(재등록·수정 시 `LedgerImmutable`, `overdue`), 데이터 잠금(개정 시 의존 산출물 STALE), 감사 로그(append-only JSONL) [명세 6.8, 8.2].
  - 가드레일 16종, 위험 등급 R0~R4(R1 조건 7개), 보류 H01~H14(H14 가이드 외삽), 승인 12종(`GUIDE_RELEASE`, `FARM_ADAPTATION` 포함. `FIELD_PLAN`의 선행 조건은 `FARM_ADAPTATION`), 승인 서비스와 모의 연구원 [명세 5장, 0.1 C9·C12].
  - v1.1 계약 [명세 0.1]: `FacilitySpec.role ∈ {LAB, FARM}`(LAB 1개 필수, FARM 0개 이상, 대표 농장 사양 프리셋은 `is_class_preset=True`), `CropProfile`·`StageDef`, `AnchorSpec{source: FARM_CURRENT | STANDARD_PRACTICE}`, `GuideScope`, `EquipmentRequirement`(`ConstructionSuggestion` 대체), `SearchDimension.lab_range`·`farm_range`, `GrowthGuide`·`GuideVariant`·`ValidityDomain`·`FarmerRule`·`FieldValidationProtocol`, `AdaptationChange`·`FarmAdaptation`. `REQUIREMENTS` 승인 묶음은 가이드 요청 등록(작물 프로파일, 요청 유형, LAB·FARM 시설, 앵커, 데이터 권리)이다.
  - 아키텍처 검사 D11: `herb_ai/` 코드에 작물 고유 문자열(작물명·성분명 상수)이 없다 [명세 0.1 C6].
  - 아키텍처 검사 D12: `stages/*`, `guide/*`, `reporting/*`, `orchestrator/evidence_audit.py`는 `agents`·`llm`을 import하지 않고, `LLMClient.structured` 호출은 `orchestrator/llm_slots.py`에만 있다. D6 확장: `jinja2`·`string.Template`은 `herb_ai/` 전체에서, `.format(`·`format_map(`은 `reporting/`·`llm/`·`agents/`·`orchestrator/llm_slots.py`에서 금지한다 [명세 0.3 AG3·AG6, 0.3.8].
  - **v1.2 M0 고정 계약** [명세 0.3.12]. 0.3을 반영한 뒤 M0를 시작한다. 아래 항목은 L3 `domain`에 속하더라도 고정으로 다룬다.
    - `core/contracts.StageResult`: `approval_request_ids`를 `approval_needed: tuple[str, ...]`(값은 `ApprovalKind` 값 문자열)로 바꾼다. core는 domain을 import하지 않으므로 오케스트레이터가 `ApprovalKind`로 검증한다. 승인 요청은 단계가 아니라 오케스트레이터가 연다. 기존 `hold: HoldDecision`처럼 core가 domain 타입을 가리키는 곳을 같은 방식으로 정리할지도 M0에서 정한다.
    - `ApprovalRecord`: `session_id`, `bundle_hash`, `summary_hash`, `flag_acks`, `source_acks`, `self_authored`. SCREENING 보충판 요청은 `supplement_of`를 가진다(0.3.9).
    - `AuditEvent`: 기존 `stage`는 LLM 호출일 때 슬롯 표의 소속 단계로 채우고, `slot_id`, `session_id`, `graph_hash`, `trace_hash`를 추가한다. 감사 동작 `draft_reviewed`, `factor_adoption`, `stage_graph_changed`.
    - H01 규칙: 조건에 "그 묶음의 `decision_critical` 출처 미확인"을 더하고, 적용 단계는 01·02·04·05·06·07이다. 확인 대기 중에는 요청을 PENDING으로 두고 승인 결정 제출만 막는다(0.3.5).
    - `SearchDimension.origin`(BASE | AGENT1_PROPOSAL | RESEARCHER)·`added_in_round`·`category_origins`(범주 차원의 수준별 출처, 수확 전 처리 제안용), 버전 산출물 `SearchSpace{version, dimensions, cap_trace}`.
    - (v1.4에서 대체) v1.2의 `EvidenceCell` 확장(`record_id`, `study_key`, `medium`, `analysis_method`)은 아래 v1.4 M0 고정 계약으로 대체한다. `EvidenceCell`은 M3a 규칙표 출력이 된다.
    - `DataRights.allow_external_llm`(기본 거짓, 데모 프리셋만 참).
    - `DraftLink`, `StageTrace`, `ReviewSession`. payload의 LLM 산출물 ID 필드 6개(0.3.9)는 만들지 않고 `DraftLink`로 잇는다.
    - `FORBIDDEN_FIELD_NAMES` 확장(`origin`, `rule_id`, `flag_id`, `study_key`, `ack`, `acknowledged`, `acknowledged_by`, `adopted`).
    - `CritiqueFlag` 저장 타입(`origin: RULE | AGENT1 | HUMAN`, 확인 필드 없음)과 LLM 출력 스키마를 분리한다.
    - `core/config.LlmConfig.effort_by_task`(= `ExampleConfig.llm.effort_by_task`)와 core provenance의 `slot_id`. core는 M0 고정 계약이므로 여기서 정한다.
    - 변경 없음 확인: `ApprovalKind` 12종, `Artifact.created_by`·`AuditEvent.actor` 값. `CropProfile`은 v1.2 기준 변경 없음이었으나 v1.4에서 `criteria_catalog_id`가 더해진다(아래).
  - **v1.4 M0 고정 계약** [명세 0.5.4]. 0.5를 반영한 뒤 M0를 시작한다.
    - `CriterionAnswer{experiment_id, question_id, answer, value, unit, quote, location, unclear_kind, catalog_version}`(범용 답 레코드. 질문표가 바뀌어도 이 계약은 바뀌지 않는다).
    - `ExperimentRecord{experiment_id, publication_key(=study_key), group_id, duplicate_of, catalog_version, rule_version}`.
    - `CropProfile.criteria_catalog_id`와 질문 카탈로그 모델 `CriteriaCatalog`(질문·선택지·용어 목록·종·화학형 목록·목표·주의 성분과 예외 화학형·규칙표 값·버전). 카탈로그 내용은 데이터다(D11).
    - `ExampleConfig` 예시값 키 `evidence.factor_min_groups`(2), `evidence.gap_min_groups`(2), `evidence.reference_chemotype`(기본 없음). 규칙표 값은 `ExampleConfig`가 아니라 카탈로그 데이터에 둔다.
    - (잠정, M0에서 확정) `SourceAck`의 키를 실험·연구 그룹 단위로(`SourceAck{unit: EXPERIMENT | GROUP, unit_id, decision, reason, cells_hash}`), `CritiqueFlag.flag`에 `CAUTION_COMPOUND` 추가, 답 레코드 LLM 스키마용 금지 필드 추가 여부([명세 0.3.5·0.3.7·7.2]).
  - **v1.3 M0 반영** [명세 0.4.6]: `ExampleConfig`에 예시값 키 `led.photoperiod_h`(허용 범위, 예시 12~18 h), `led.max_step_h`(한 번에 바꿀 수 있는 폭, 예시 2 h), `led.max_switches_per_day`(하루 전환 횟수 상한, 예시 4회), `led.dry_run`(기본 `True`), `review.min_replicates`(판단 보류 기준 반복 수, 예시 3)를 더한다. core는 M0 고정 계약이므로 키는 여기서 정하고, 사용은 M3a(`review.min_replicates`)와 M5(`led.*`)다. `ApprovalKind` 12종은 그대로다.
  - L1 경로 domain(facility, experiment, observations, state의 L1 부분, assessment·diagnosis·options·decision의 L1 부분, governance)과 `CropProfile`·`StageDef`(L1 스케줄이 생육 단계를 쓴다)는 고정, 나머지(앵커·가이드·맞춤판 모델 포함)는 잠정(2장 #1).
- **완료 기준:** 값·단위·해시·난수 스트림 독립성·원장·잠금·승인 상태 기계(수정 승인 재검증·만료·해시 변경 시 무효)·보류 코드별 발동·가드레일 규칙별 통과/차단 단위 테스트 통과. 작물 프로파일 JSON 2개(스위트바질, `HERB-X`)와 각자의 질문 카탈로그가 `CropProfile`·`CriteriaCatalog` 검증을 통과(`criteria_catalog_id`가 해결됨). `CriterionAnswer`·`ExperimentRecord` 직렬화 왕복 테스트 통과. AST 검사(D1~D12)가 M0 첫 커밋부터 통과. M0 고정 계약 단위 테스트(H01 확인 대기 시 PENDING 유지·결정 제출 차단·거부 허용, `flag_acks`의 초안 해시가 바뀌면 무효, `DraftLink` 교체 시 대기 중 요청 무효) 통과. STATUS에 M0 구성 요소 행 기록.

### 4.2 M1. 가상 재배 시설 (연구실 시험 시설·농장 프리셋)

- **범위:** `virtual_farm/`(params, truth, facility_presets, climate, nutrient, controller, crop, sensors, lab, energy, faults, farm, adapter), `sim_truth` 기록 형식, `demo/spikes/feasibility_spike.py`.
- **선행 작업(메인 세션):** `farm.py`의 상태 배열 계약(방·선반·탱크·식물 배열의 이름·단위·갱신 순서)과 `params.py`의 구획(공용 물리·센서 / 작물 프로파일·정답 변형별 작물·향)을 먼저 커밋한 뒤 구현 에이전트를 시작한다.
- **핵심 내용:** 방 단위 기후(공조 PI), 탱크 그룹 양액(증발 농축·자동 도징 유무), 기존 제어기(적용 설정값 보관), 작물 생장, 향 성분 8종(정답 V0~V3, 원적색 시트랄·스트레스 정유↑ 생장↓ 방향), 센서 잡음·드리프트·고장, 수동 측정(주 1회 + INSPECT 회신), GC-MS 실험실, 관능 패널, 에너지 계량, 고장 주입 [명세 9장]. 모든 계수는 `Coef(값, 단위, 출처 또는 ASSUMED)`.
  - **작물 프로파일별 정답:** 작물·향 반응 정답 계수는 시나리오가 지정한 작물 프로파일 ID로 고른다. 스위트바질은 V0~V3, 합성 작물 `HERB-X`는 모델 구조는 같고 계수만 다른 가상 허브 정답 1개(ASSUMED)다 [명세 0.1 C6]. `HERB-X` 작물 프로파일은 성분 후보 풀 일부·단계 일수·작기 일수를 바질과 다르게 둔다(예시. 일반성 테스트가 이 차이를 잡아야 한다). 질문 2-가 합격 기준([명세 0.3.10])을 위해 `HERB-X` 정답은 수확 전 처리 하나(EC 상승)에 반응하고, `HERB-X` 프로파일의 `pre_harvest_options`에는 그 처리를 넣지 않는다.
  - **시설 프리셋:** `LAB`(연구실 시험 시설), `FARM-A`·`FARM-B`(농장 시뮬레이터 프리셋), `FARM-CLASS-CONTAINER`(대표 농장 사양 프리셋, `is_class_preset=True`). 모두 예시값이다. 프리셋은 M1 게이트에서 고정하고, 이후 바꾸면 부록 B에 이유와 영향 시나리오를 적는다(8장).
  - **실험실 배치 규칙:** 배치 크기와 도착 순 분할을 설정할 수 있게 해, F-1에서 "한 처리의 시료가 몰린 배치"를 고장 주입으로 만들 수 있게 한다.
  - **`sim_truth`:** 구획·단위별 실제 이탈 구간, 실제 EC·온도 시계열, 고장 영향 단위, 정답 제약 최적점을 `demo` 쪽으로만 내보낸다.
- **판정 가능성 스파이크:** V0 정답의 제약 최적점과 앵커를 반복 3으로 N회(예: 200회) 모의한다. 그 결과로 (1) 처리 1회 MEETS 확률, (2) 서로 다른 2개 차수 연속 MEETS 확률, (3) 관능 통과 확률, (4) V2에서 실현 확률 상한, (5) F-1 배치 편향이 SURPRISE(|z| > 2.5)를 만드는지, (6) V3에서 F-2 SURPRISE가 나오는지, (7) V0 정답 제약 최적점을 `FARM-A`·`FARM-B` 범위로 잘랐을 때 변수별 이동량과 지원하지 않는 변수(시나리오 I의 맞춤 판정 분기가 프리셋 조작 없이 생기는지)를 계산한다. 결과는 STATUS에 적고, 달성 불가로 나온 기준은 M3 착수 전에 10장 결정 #5의 기본값(예시 임계값 조정)으로 처리하고 부록 B에 기록한다.
- **완료 기준:**
  - 탱크 물·양분 수지, 제어기 추종, 센서 잡음 통계, 정답 변형별 성질(V2 도달 불가, V3 반대 방향) 테스트.
  - GC-MS 동의어·미등록 이름 출력, 회신 지연·배치 편향 주입, 농장 프리셋(`FARM-A`) 추종 편차(점등 직후 +0.8 °C, PPFD 92%), BME688 습도 교차 감도, 관능 패널 숨은 가중 ≠ 목표 가중, INSPECT → 수동 측정 회신 테스트.
  - `HERB-X` 정답으로 작기가 돈다. 시설 프리셋 4개가 `FacilitySpec` 규칙(LAB 1개 필수, FARM 0개 이상)을 만족한다.
  - 50일 작기 1회 소요 시간을 측정해 STATUS에 적는다(목표: 시뮬레이터만 5초 이내).
  - 판정 가능성 스파이크 결과가 STATUS에 있다. `herb_ai`가 `virtual_farm`을 import하지 않는다(D1).

### 4.3 M2. L1 운영 루프 (연구실 시험 시설 작기 내 8단계)

- **범위:** `analytics/basic.py`, `analytics/spc.py`, `analytics/nutrient_expectation.py`(신규: 증발·흡수 기대 범위, NUTRIENT_DRIFT 판정용), `analytics/voc.py`의 `voc_gate`, `analytics/calibration.py`의 `score_prediction`, `stages/common.py`, `stages/*`의 L1 함수, `stages/s07_decide.py`의 `build_schedule`·최소 `compile_plan`, `control/*`(executor, export_adapter, real_adapter. LED 범위 검사·어댑터는 M5, 4.7), `orchestrator/operation_loop.py`, `demo/scenarios.py`·`demo/run_demo.py`·`demo/evaluate.py`의 L1 판정부.
- **핵심 내용:**
  - L1은 연구실 시험 시설(`LAB`)에서 돈다. 판단 내용은 v1.0과 같다 [명세 0.1 C11].
  - **차수 부트스트랩:** 처리 → 생육 단계별 설정값(단계는 작물 프로파일의 `StageDef`) → 구획별 스케줄 변환[명세 6.4]과 최소 `compile_plan`(고정 처리 6개, 층 블록 무작위 배정, 비상 설정, 사전 등록 조기 중단 규칙, 계획 해시)을 실제 코드로 만든다. 모의 연구원의 DESIGN 승인 → `prior_only` 예측 등록 → `Executor.execute_schedule`로 작기를 시작한다. M3는 이 함수를 확장한다(픽스처로 따로 만들지 않는다).
  - 03: 대역+지속+히스테리시스, 잔차 EWMA/CUSUM, stuck·spike·이중 센서 불일치 마스크.
  - 04: 진단 트리(같은 증상 → 다른 원인 구분). 수동 측정 48시간 조건과 INSPECT 회신 활용.
  - 05~07: 닫힌 플레이북 11종, R1 자동 복구는 SETPOINT_DRIFT일 때만, 실행 전 원장 예측 등록, readback 불일치 시 원자적 롤백, 모든 후보 차단 시 1회 재생성 후 H11, OPERATION_EVENT 4시간 마감 만료.
  - L1-D 일일 점검: 처리 충실도, 같은 차수 앵커 대비 생육 비율, 탱크 EC 드리프트율, 챔버 VOC 게이트 통과율, 완결성 → 경보·품질 표시·R2 요청 후보(추가 샘플링, 단위 제외, 사전 등록 조기 중단).
  - 화면 데이터 묶음 형식(`screens/<번호>.json`) 정의와 화면 1·6·12 출력.
- **완료 기준:**
  - 시나리오 A 합격 기준 (1)~(4), B (1)~(4), C-L1 = C (1)·(2)·(4) [명세 10장].
  - 통합 테스트 "같은 증상, 다른 원인"(방 온도 +3 °C를 설정 드리프트·센서 고착·공조 고장으로 각각 주입 → 조치가 서로 다름).
  - 처리 동결 속성 테스트(고장 일정 50개, 불변식 5개) 위반 0건. 고장 구간 앞뒤만 도는 짧은 지평으로 실행한다.
  - 기본 테스트 총 소요 시간을 재서 STATUS에 적는다.

### 4.4 M3a. L3 사이클 (0차 → 1차 → 2차, 결정론 + 모의 LLM)

- **범위:** `analytics/`(aroma, stats, design, gp, surrogate, acquisition, calibration 나머지, energy, voc의 `voc_agreement`), `stages/common.py` 확장(round_adjust, 학습 데이터 구성, 후보 풀), `guide/space.py`(encode_points·decode_point·constraint_specs, [명세 0.2 B15]), `knowledge/`(literature_seed, compounds, citation, `criteria.py` 규칙표 엔진, `retractions.py` Crossref 철회·정정 조회(잠정)), `llm/`(client, mock_client, schemas 14개, prompts, grounding(결과 문서용 `resolve_slots`·렌더러 표시 보존을 뺀 7.6 전체, 플래그 검사 포함)), `agents/`(14개 작업, `agent1_research.py`·`agent2_decision.py`·`agent3_analysis.py`, 모의 클라이언트로 동작. `draft_report`·`draft_guide_text`는 스키마·프롬프트만 여기서 고정하고 호출은 M3b(S14~S16)와 M5(S17)), `stages/*`의 L3 함수(0차 + n차 01~08 중 확정 제외), `orchestrator/`(round_loop, feedback, project, stage_graph, llm_slots, evidence_audit), `governance/sessions.py`, `tests/eval/<task>/`, `demo/evaluate.py`의 L3 판정부.
- **핵심 내용:**
  - **오프라인 문헌 파이프라인:** `literature_seed`(시드에 질문 답 레코드 포함) → 모의 `screen`(S01)·`extract`(S02) → `verify_quote`·`CitationVerifier`(답 단위) → 규칙표(`knowledge/criteria.py`) → `evidence_gaps` → 공백 조사 최대 1회(S01 → SCREENING 보충판 → S02, "공백 조사로 추가" 표시) → EI-1 → PRISMA 건수 → SCREENING·EVIDENCE_TABLE 승인(TARGET의 선행 조건). 합성 근거(`LIT-SYNTH`)는 항상 SYNTHETIC으로 표시. 세는 단위는 [명세 0.3.4·0.5 AG32]다: 확실성은 중복 제거 뒤 독립 실험 수, 공백 조사·요인 필터 (b)의 "출처 k"는 근거 거리 0인 실험의 서로 다른 연구 그룹 수(`evidence.gap_min_groups`·`evidence.factor_min_groups`), `study_key`는 출판물 키로만 남는다. 공백 전용 문헌(`gap_only` 표시)과 질문 2-가용 셀(서로 다른 합성 연구 그룹 2곳의 LIT-SYNTH 셀)은 실제 `literature_seed`가 아니라 HERB-X 테스트 픽스처 문헌 시드(`tests/fixtures/`)에 둔다. 질문 2-가는 `evidence.synthetic_counts_as_source=True`로 돌린다. 실제 문헌 시드(`knowledge/data/`)와 시나리오 D의 근거 표는 바꾸지 않는다([명세 0.3.10]).
  - **흐름과 슬롯** [명세 0.3.2·0.3.3]: `stage_graph.py`의 `STAGE_GRAPH`(코드 상수 전이표)와 `llm_slots.py`의 `LLM_SLOTS`(18개 슬롯: 작업, 서술/제안, 소속 단계, 허용 입력 종류 6가지, 결과가 들어가는 승인, 등급). 검증을 통과한 LLM 결과는 `llm_slots.py`가 domain 타입(`FactorCandidate`, `Hypothesis`)으로 바꿔 넘기고, 단계 결과와 초안은 `DraftLink`로 잇는다. 슬롯 H10은 등급대로 처리한다(REQUIRED는 그 승인만 대기, S04는 RF-KC1, OPTIONAL은 "초안 없음"으로 진행). 진입점마다 전이표 해시를 감사 로그에 남긴다. 작업별 effort는 `ExampleConfig.llm.effort_by_task`에서 읽는다.
  - **문헌 선별 기준** [명세 0.5, AG28~AG35]: `knowledge/criteria.py`(결정론, `agents`·`llm` import 금지, D12)가 답 레코드만 입력으로 받아 포함·참고 태그·제외, 실험 분할·중복 연결·연구 그룹 ID, 데이터 층, V3 화학형, 표준 단위 환산(DLI 등), 실험 위험(R1~R8 최악, R1 완화 조건), 묶음(축 5개, 처리 실험만), 확실성(4단계, 낮춤·올림), 근거 거리(0·1·2, `evidence.reference_chemotype`), 표시 3종(`DILUTION`·`AROMA_GROWTH_TRADEOFF`·`OTHER_SIDE_UNMEASURED`)을 계산하고 `EvidenceCell`·`EvidenceBundle`(잠정)을 만든다. 규칙표 값·성분명·화학형은 카탈로그 데이터에서 읽는다. 결정 연결: 확실성 높음·중간 묶음만 `evidence_range`(명세 4.1 2번)와 이동 구간에 쓰고, 낮음·매우 낮음은 빼고 사전 예측 sd를 키운다. 06에 `CR-CAUTION`(주의 성분 증가, 묶음 화학형으로 예외 판정)을 더한다. E4는 `retractions.py`가 Crossref를 조회하고, 네트워크가 없으면 "조회 안 됨"으로 표시한다(잠정, 제외하지 않음). 연구원이 EVIDENCE_TABLE에서 답·중복·연구 그룹 병합을 고치면 규칙표를 다시 돌린다.
  - **근거 영향 검사** [명세 0.3.5]: `evidence_audit.py`가 EI-1~EI-4에서 근거 셀을 실험 하나씩, 연구 그룹 하나씩 빼고(확실성도 다시 계산) 단계 함수를 시험 호출해 결정 변화를 비교한다. 시험 호출은 본 실행의 난수 스트림·ID·산출물·감사 이벤트·원장 기록을 건드리지 않는다. `decision_critical` 실험·연구 그룹은 연구원이 `source_acks`로 확인하거나 제외해야 승인 결정을 낼 수 있다(H01).
  - **승인 세션** [명세 0.3.9]: `sessions.py`가 같은 진입점 실행 안의 요청을 `ReviewSession`으로 묶고, 묶음마다 결정론 검토 요약지 `ReviewSummary`를 붙인다. 승인 기록은 종류별로 따로 남고, 세션 안에서도 G-SEQ를 지키며, 일괄 결정 API는 없다. 승인 묶음마다 `StageTrace`를 `runs/<run_id>/traces/`에 쓴다(해시 범위 밖).
  - **LLM 계약 고정:** 14개 작업 스키마(`draft_guide_text` 포함. `ScreeningDraft`·`ExtractionDraft`는 v1.4 답 레코드 목록이며 포함·제외·등급 필드가 없다 [명세 0.5.2]. `RationaleDraft`·`CritiqueDraft`는 없고, `Agent1FlagDraft`와 수치 필드 없는 `FactorProposal`을 둔다. 에이전트2의 `EnvironmentDecisionDraft`·`ControlAdjustment`와 에이전트3의 `JudgmentRecord`는 M3a 잠정이다), `FORBIDDEN_FIELD_NAMES` 검사, `SYSTEM_PROMPTS`·`render_input`, `validate_draft`의 M3a 범위(스키마 → 근거 ID → 인용 대조(S01·S02는 답마다, 불일치 답 무효·재추출, 카탈로그 밖 질문 ID·선택지 밖 답은 버림) → 수치 접지 → 인과 등급 → 해석문 표시 확인(`check_caveats`, `MISSING_CAVEAT`) → `critique_evidence` 플래그 검사(근거 ID·대상 존재·`FLAG_FLOOD`) → 필수 절·제거율. 결과 문서용 `resolve_slots`·렌더러 표시 보존은 M3b)를 모의 출력에도 똑같이 적용한다.
  - 01: 목표 향·단일 목적(기본 = 향 근접·수량 바람직도 최대(가중치 0.6·0.4) + 강도 확률 제약 1개, [명세 0.2 B21]. 바람직도는 향 거리 GP와 수량 GP에서 계산하는 파생 목적. 전력·수량·이익은 추가 변형)·실현 가능성(R-F1~R-F3, H07)·차수 상한. 0차 예측용 **문헌 사전 모델**(소유: `stages/s05_generate.py`).
  - 01 v1.1 [명세 0.1 C4·C5·C8]: 0차 탐색 공간 = LAB 범위(`lab_range`) ∩ 근거 범위(± 여유) ∩ 가이드 대상 농장 범위(`farm_range`. 맞춤 가이드는 그 농장, 표준 가이드는 대표 농장 사양 프리셋). LAB만 조절할 수 있는 변수(원적색 등)는 탐색하되 `EquipmentRequirement`를 만든다. 앵커는 `AnchorSpec`(맞춤: 농장 현행 설정값 USER_INPUT, 표준: 관행 기준 조건 LITERATURE/ASSUMED·근거 ID 필수·H01 대상). 주 목적 기본값 `AROMA_DISTANCE` 최소([명세 0.2 B21])와 추가 변형 템플릿 3종(`KWH_PER_KG`·`YIELD_FW_PER_PLANT`·`PROFIT_PER_PLANT`)과 이익 목적 검증기(판매 단가·전기 요금이 USER_INPUT일 때만 허용, ASSUMED면 목적 거부·참고값 표시. 7장 #10).
  - 01 v1.2 [명세 0.3.6, 질문 2-가]: S03(0차 `propose_factors`) → AG9 결정론 필터 (a)~(e)(사유 표시) → `FactorAdoption`(USER_INPUT, 기본 미채택) → `build_search_space`(`SearchSpace` 버전). 기본 요인은 LAB 선반·탱크 그룹 조절 변수 중 6.4 기본 처리가 "탐색"인 것 + `CropProfile.pre_harvest_options`이고, 제안은 기본 요인을 밀어내지 않는다. S04 누락 검사(빠뜨려야만 판정이 좋아지면 H07)와 결정론 대체 RF-KC1. n차 ADD_FACTOR(S13)도 같은 필터와 채택을 거친다.
  - 02~04: GC-MS 적재·성분명 정규화·QC 보정, L1 품질 표시 → `RoundSnapshot`(F6), 처리별 성적표, `check_measurement_artifacts` 6종(QC_BATCH_CONFOUND, SAMPLE_SWAP, IS_RECOVERY, POSITION_EFFECT, EVENT_OVERLAP, LOD_SENSITIVITY), 분석 단위 규칙(EC = 탱크 그룹 split-plot, 방 요인 NOT_IDENTIFIABLE + H06), 블록 OLS·정확 순열검정·Holm/BH, 성분 기여, 문헌 대조, INTERPRETATION 승인에서 제외 확정. 04의 LLM은 S10·S11 뒤 S12(에이전트1 `critique_evidence`, 검증 통과본만 입력)다. `AGENT1` 플래그는 연구원이 하나씩 처리해야 결정을 낼 수 있다(`flag_acks`).
  - 05~06: 0차 maximin LHS + 앵커, n차 GP 3개(수량·log 향 거리·log 강도). 후보 풀(4,096 + 국소 512)의 실현 확률·cEI는 **점별 사후 평균·분산**에서 계산하고, 결합 표본은 같은 점의 지표 사이에서만 뽑는다(4,608×4,608 공분산 분해를 피한다). kriging believer 배치, 슬롯 배분, 설계 타당성(반복·블록·교락·검정력 MC), 모든 후보 차단 시 재생성 1회 후 H11. 후보 설명은 결정론 템플릿(`created_by=DETERMINISTIC`)이다. 06에는 결정론 비평 규칙 `CR-*`(0차는 `CR-MECH` 제외, v1.4 `CR-CAUTION` 포함, [명세 0.3.7])를 두고, 처리를 뒷받침하는 묶음의 표시 3종을 비교 보고서와 NEXT_ROUND 요약지에 옮기며, S06은 처리 단위 `EVIDENCE_CONFLICT`만 단다.
  - 07~08: `compile_plan` 확장(배치 무작위화·측정·시료 계획·사전 등록·비용), 예측 원장 등록·채점, VOC 일치도(매 차수), 관능 불일치 → 지표 재검토 플래그. S07은 NEXT_ROUND 승인 뒤 승인된 처리에만 부르고 DESIGN 묶음에 넣는다. 08 `stop_rule` 표에 ADD_FACTOR 선행 조건을 더한다. `FeedbackRouter.route`는 처리 순서대로 정렬한 `list[FeedbackRoute]`(`status: PROCESSED | SUPERSEDED | DEFERRED`)를 돌려준다. 이 반환형과 순서는 여기서 고정하고, F3·F4·F5 경로의 처리 자체는 M5에서 만든다.
  - **에이전트2 `decide_environment`(S18, 모의)** [명세 0.4.3, AG21·AG22·AG26]: 슬롯 S18은 07 소속 제안 슬롯이고, 매 차수 한 번 NEXT_ROUND 직전에 부른다(잠정 AG26. 생육 단계 전환·이상 상황 호출은 다음 단계). 입력은 승인된 TARGET, 사람 검수를 통과한 근거 셀, 결정론 `GapAssessment`, 연구원이 승인한 `JudgmentRecord`뿐이다. 출력 `EnvironmentDecisionDraft`는 사고 단계 9개를 필드로 강제한다. `ControlAdjustment.value`는 숫자 필드로만 내고 `reference_value`(결정론 참고 계산)를 같이 단다. 근거 ID가 없는 조절안은 검증기가 거부하고(`UNGROUNDED_SETPOINT`), 근거가 약하면 기본 `MAINTAIN`·`HOLD`다. `TREATMENT_MODIFICATION`은 결정론 처리 조건과의 차이·이유를 보이는 수정안이며 무작위·블록 설계와 처리 동결을 깨면 거부한다. `expected_outcome`은 예측 원장에 등록한다. 모의 출력은 결정론 참고값을 그대로 쓰고 `MAINTAIN`을 기본으로 한다. 스키마·프롬프트·모의는 여기서, 실제 API 확인은 M4, 실제 LED 실행은 M5다.
  - **에이전트3 판단 형식** [명세 0.4.4, AG25]: S11 `InterpretationDraft`와 S10 `HypothesisDraft`는 판단마다 `JudgmentRecord`(`verdict`, `target`, `comparison_basis`, `evidence`, `value_kind`, `confidence`·`confidence_reason`, `counter_evidence`, `feedback_to_agent2`)를 담는다. 검증기 규칙: `verdict`가 POSITIVE·NEGATIVE면 `evidence`에 결정론 효과 ID가 하나 이상 있어야 한다. 반복 수가 `review.min_replicates`(예시 3) 미만이면 UNDETERMINED로 강제한다. `counter_evidence`가 비면 "없음" 명시를 요구한다. 수치는 결정론 분석 결과에서만 인용한다. `feedback_to_agent2`는 INTERPRETATION 승인 뒤에만 S18 입력에 들어간다. 에이전트2의 `expected_outcome` 대조는 08 결정론 채점을 인용한다.
  - **모의 14작업** [명세 0.3.10 모의 규칙]: S03은 기본 요인이 아닌 변수·수확 전 처리를 근거 셀 수 순으로 모두 제안한다(필터를 흉내 내지 않아 탈락 경로가 돈다). `critique_evidence`는 데이터 파일의 표현 사전으로 플래그를 단다. 모의 연구원 기본 정책은 `factor_adoption=NONE`, `AGENT1` 플래그 `DISMISSED(reason_code=SIMULATED)`, `decision_critical` 출처 `CONFIRMED`, REQUIRED 슬롯 H10은 `manual_draft`다. 작업별 고정 입력 평가 세트 `tests/eval/<task>/`를 둔다.
  - **GC-MS 지연 정책 1~4 전부:** 회신 전 승인 불가 예비 초안, 21일 초과 시 선택지 (a) 대기 (b) 엇갈림 일정 (c) 향 미반영 착수, (c)는 사유 필수·향 지표 예측 미등록(`prior_only`), 관측 기한 초과 예측의 overdue 경보.
  - GC-MS 대기 기간은 작물 없이 시간을 건너뛰는 fast-forward로 처리한다.
- **완료 기준:**
  - 0차 → 1차 → 2차 사이클이 모의 모드로 돌고, 매 차수 앵커 포함·실행 전 원장 예측 존재·VOC 미사용(D (1)~(3) 중 2차까지 해당 부분).
  - C-L3 = C (3): 1차 잠금 후 방 2 EVENT_OVERLAP → 사전 등록 제외 규칙 판정 → 포함/제외 민감도 → 해석문에 견고성 문구.
  - 통합 테스트: "EC 효과의 자유도 = 탱크 그룹 수 기준", GCMS_DELAY 25일 → 선택지 생성·사유 없는 (c) 승인 거부·overdue 경보 1건, 모든 후보 차단 → 재생성 → H11.
  - GP·획득·통계·설계 단위 테스트(무잡음 보간, 결합 확률 ≤ 개별 최소, `condition_on` = 재적합, 정확 순열 p 손계산 대조, maximin 최소 거리, 검정력 MC ↔ 해석적 근사).
  - 모의 출력이 검증 파이프라인을 통과하고, 금지 필드 스키마 검사가 import 시점에 통과.
  - 전이표 테스트(0차·n차 경로가 [명세 0.3.3]과 같음)와 `LLM_SLOTS` 허용 입력 계보 검사 통과.
  - AG3 속성 테스트: 승인되지 않은 서술 슬롯 출력을 바꾸거나 H10으로 만들어도 `content_hash`·`plan_hash`·원장 예측이 같고(승인된 가설이 바뀌면 `CR-MECH` 플래그만 달라지고 순위·차단은 같다), 승인 묶음에 들지 않은 제안 출력의 영향이 0이며, 전이 경로는 슬롯 내용이 아니라 슬롯 상태로만 갈린다.
  - 합격 기준 질문 2-가 (1)~(3)·(5), 공백 조사, 근거 영향 검사, 세션([명세 0.3.10], 4.9), 문헌 선별 기준([명세 10 추가 합격 기준]).
  - 규칙표 단위 테스트 [명세 11.2]: 포함·제외(불명확은 제외 사유 아님), 중복 연결과 독립 실험 수, 연구 그룹 부여·병합, 데이터 층, V3 2배 규칙·혼합형·"추정", 실험 위험과 R1 완화, 묶음 축(참고 태그 문헌은 묶지 않음), 확실성 낮춤·올림, 근거 거리와 생육 결과 예외, 같은 그룹 실험 여러 개는 1곳으로 셈, 표시 3종, `CR-CAUTION` 화학형 예외, 확실성 낮음 묶음이 `evidence_range`에서 빠지고 사전 sd가 커짐, 같은 입력·카탈로그 버전이면 같은 결과, 규칙표 모듈의 `agents`·`llm` import 0건(D12).
  - 에이전트2·에이전트3 단위 테스트 [명세 0.4.3·0.4.4]: 근거 ID 없는 `ControlAdjustment` 거부, 처리 동결·무작위 배정을 깨는 `TREATMENT_MODIFICATION` 거부, 문장 속 숫자의 수치 접지 대조, `expected_outcome` 원장 등록, 결정론 효과 ID 없는 POSITIVE·NEGATIVE 거부, 반복 수 < `review.min_replicates`이면 UNDETERMINED 강제, INTERPRETATION 승인 전 `feedback_to_agent2`가 S18 입력에 없음, 0차·n차 전이표에 S18 위치 포함.
  - 탐색 공간·앵커·목적 단위 테스트: 표준/맞춤 요청별 탐색 공간 교집합, LAB 전용 변수 → `EquipmentRequirement`, 근거 ID 없는 `STANDARD_PRACTICE` 앵커 → H01, 단가·요금이 ASSUMED인 `PROFIT_PER_PLANT` 목적 → 거부.
  - **작물 일반성 테스트(`HERB-X`):** 같은 코드로 `HERB-X` 작물 프로파일과 시뮬레이터 정답을 써서 0차 → 1차 → 2차를 모의 모드로 돌린다. 성분 후보 풀·생육 단계·작기 일수가 프로파일에서 오고, 바질 전용 분기 없이 같은 계약을 통과해야 한다. **M3a에 두는 이유:** 작물 고유 가정이 가장 많이 들어가는 곳(성분 사전·향 거리·문헌 근거·단계 스케줄·GP 입력)이 M3a에서 처음 다 이어지고, 여기서 잡지 않으면 M3b~M5가 그 가정 위에 쌓인다. M5의 지식 저장소는 작물 프로파일 키 검색만 더하므로 이 테스트를 다시 돌리는 것으로 충분하다(게이트 재실행).

### 4.5 M3b. L3 완주 (확정·생장 가이드·농장 맞춤)

- **범위:** `stages/s08_reevaluate.py`의 `stop_rule`, `stages/s07_decide.py`의 `finalize_recipe`, `guide/`(`variants.py`의 `build_guide`, `adapt.py`의 `adapt_guide`), `reporting/render.py`(`render_document`)와 검증 단계 `resolve_slots`, 보고서·`draft_guide_text` 모의 호출(S14~S16)·내보내기(`ExportOnlyAdapter`, 농장 제어기용 설정 파일), GUIDE_RELEASE·FARM_ADAPTATION 승인, STOP(B11) 보고서만 경로, H14, 가이드 재사용 경로, 화면 8·9·10 데이터.
- **핵심 내용:** 정지 규칙(확정 = 현 최적이 서로 다른 2개 차수에서 MEETS + 모델 p_feasible ≥ 0.8 + 최대 cEI < 현 최적 2% + 관능 확인. 예시값), 주 목적 변형(`MEASURED_CONFIRMED`)의 단계별 설정값(`stage_recipe`)은 실측 확인된 처리의 설정값 그대로, 기대 범위(GP 80% 구간 ESTIMATED + 실측 반복 범위 DERIVED), 보고서의 합성 근거 목록 필수 절, 농장 제어기용 JSON·CSV 내보내기.
  - **가이드 생성(`build_guide`, 결정론)** [명세 0.1 가이드 생성 규칙]: 다른 목적 변형은 같은 목표 버전의 실측 처리 중 그 목적이 가장 좋고 실측·모델 제약을 모두 충족한 처리를 고른다(`MEASURED_TREATMENT`). 신뢰 영역 안 모델 최적점이 δ(예시 5%) 이상 좋을 때만 `MODEL_ESTIMATED` 변형을 붙이고 "연구실 확인 권장"을 표시한다. 신뢰 영역 밖 점은 만들지 않는다. 이익 목적 변형은 단가·요금 USER_INPUT일 때만 만든다. `ValidityDomain`(실측 탐색 범위·연구실 고정 조건·목표 버전·측정 기준·잠금 ID·모델 버전), `FarmerRule`(L1 진단 트리·플레이북에서 템플릿, LLM 미사용), `FieldValidationProtocol`을 채운다.
  - **농장 맞춤(`adapt_guide`, 결정론)** [명세 0.1 농장 맞춤 규칙]: 농장 `VariableSpec` 범위 자르기·해상도 반올림, 조절 불가 변수 → 농장 기본값 + `EquipmentRequirement`, 연구실 고정 조건 불일치 기록, 같은 대리 모델로 재예측, 판정 3분기(`READY_FOR_FIELD_VALIDATION` / `NEEDS_LAB_CONFIRMATION` / `HELD`=H14).
  - **결과 문서(S14~S16, 모의)** [명세 0.3.8]: `draft_report`·`draft_guide_text`는 양·판정·성분명을 슬롯 참조 `{{q:ID}}`·`{{v:ID}}`·`{{c:ID}}`로만 쓴다(슬롯 정의 `QuantitySlot`·`VerdictSlot`, 문서 타입 `SlotDocument`). `reporting/render.py`의 `render_document`가 정규식 치환만으로 값·단위·값 구분 표시("예시"·"추정"·"현장 검증 필요")와 표를 붙인다(템플릿 엔진 금지, D6 확장). `resolve_slots`는 미해결 슬롯, 절별 허용 목록 밖 슬롯, 양을 나타내는 숫자 리터럴, `{{v:}}` 없는 판정 어휘가 든 문장을 버린다. `check_caveats`는 렌더러가 붙인 표시가 보존되는지 확인하고, 표시를 부정하는 문장을 버린다. 모의 템플릿은 잘리는 문장이 0개여야 한다. `reporting/`은 `core`·`domain`·`analytics`만 import한다. S16은 `READY_FOR_FIELD_VALIDATION` 맞춤판에만 부르고, STOP이면 S14만 부른다. 연구원이 직접 쓴 문서는 `self_authored`이고, 작성자와 승인자가 같으면 두 번째 승인자나 사유가 필요하다. M3b의 `draft_report`는 S14 연구 보고서만 쓴다. S17 현장 검증 보고서 초안은 M5에서 만든다.
- **완료 기준:** 시나리오 D 합격 기준 (1)~(5)가 0차 → 4차 → 확정(또는 10장 결정 #5에 따른 경로) → GUIDE_RELEASE까지 통과. 시나리오 I 합격 기준 (1)~(7) 통과(4.9). `resolve_slots`의 숫자 탐지 오탐·미탐 회귀 말뭉치 테스트 통과. 판정 가능성 스파이크의 예측과 실제 루프 결과를 비교해 STATUS에 적는다.

### 4.6 M4. Claude 연결과 결함 주입

- **범위:** `llm/claude_client.py`, `llm/mock_client.py`의 `FaultyMockClient`, `llm/grounding.py`의 한국어 수치 표현 보강·`INJECTION_SUSPECT` 감사 기록, `tests/live_api/`, "추출 → 결정" 종단 시험, AG18 측정 수집기.
- **핵심 내용:**
  - 호출: `client.beta.messages.parse(model="claude-opus-5-5", ..., output_format=<스키마>, output_config={"effort": ...}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")`. effort는 `ExampleConfig.llm.effort_by_task`에서 작업별로 읽는다. `output_format` 인자 이름은 설치 SDK 기준으로 다시 확인한다([명세 0.3.12]). 응답 모델·대체 실행 여부를 provenance에 기록하고, 대체 모델이 답한 초안은 화면 데이터에 표시한다(7장 #1).
  - Claude 호출 실패·검증 실패 시 모의로 몰래 바꾸지 않고 H10(슬롯 등급대로 처리, [명세 0.3 AG11]).
  - 결함 22종([명세 7.5] 목록: 기존 10종 + [명세 0.3.10] 새 결함 10종 `LITERAL_NUMBER`, `KOREAN_NUMERAL`, `UNKNOWN_SLOT`, `OUT_OF_SECTION_SLOT`, `VERDICT_CLAIM`, `TEMPLATE_INJECTION`, `UNSUPPORTED_FACTOR`, `ORIGIN_SPOOF`, `FLAG_FLOOD`, `KEY_COMPOUND_OMISSION` + [명세 0.4.6] 새 결함 2종 `UNGROUNDED_SETPOINT`, `OUT_OF_RANGE_SETPOINT`)이 모두 검증기, 결정론 검사(AG9 필터·S04 누락 검사·LED 범위 검사) 또는 H10으로 잡힘. `UNGROUNDED_SETPOINT`는 검증기로 M4에서 판정한다. `OUT_OF_RANGE_SETPOINT`는 범위 검사(`control/led_guard.py`)가 차단하므로 M4에서는 결함 주입만 만들고 판정은 M5에서 한다. `DROPPED_CAVEAT`는 "렌더러 표시를 부정하는 문장"으로 다시 정의하고, `INJECTION_ECHO`에는 S10·S11에서 S12로 전파되는 2단계 시험을 넣는다.
  - **"추출 → 결정" 종단 시험** [명세 0.3 AG15]: 원문은 커밋하지 않고 사용자가 `KnowledgeStore`에 넣은 원문만 쓴다(예시 5편). 연구원(HUMAN)이 표시한 정답 셀로 추출 정밀도·재현율과 결정 변화(탐색 범위, 실현 가능성 판정, 사전 모델 최선 처리)를 잰다. 게이트가 아니라 측정이며, 원문이 없으면 `NOT_RUN(원문 없음)`으로 적는다.
  - **질문표 시범 운영** [명세 0.5.3, 7.8]: 종단 시험과 같은 측정 항목이다(게이트 아님). 논문 30편(광, 양액, 엘리시터·스트레스 실험을 고르게)을 실제 API S01·S02로 답하게 하고, 결정에 쓰이는 질문(V2, V9·V10, V13, S5·S7, O1~O4·O6, E1~E8, R1~R8·R6b)을 연구원이 독립적으로 이중 추출해 질문별 일치율과 카파를 잰다. 일치율 80% 또는 카파 0.6 미만인 질문은 문구 수정 대상으로 적고, 카탈로그 버전을 올려 고친다(부록 B). 위험 "높음" 비율(80% 이상이면 R1 완화 조건 재검토), 확실성 분포, "불명확"이 몰리는 질문, 논문 1편당 검수 시간도 적는다. 원문이 없으면 `NOT_RUN(원문 없음)`으로 적는다. 원문은 커밋하지 않는다.
  - **AG18 수집기와 AG17 판정 기록:** AG18 측정 항목을 `docs/STATUS.md`와 `RunSummary`에 남긴다. 실제 연구원(HUMAN) 실행만 집계하고 모의 실행은 "측정 불가"로 적는다. [명세 0.3.11] 재검토 조건의 충족 여부를 STATUS에 적는다(LLM 도구·LLM 플래너는 이번 범위에서 만들지 않는다).
- **완료 기준:**
  - 시나리오 E-1 = E (1)·(3): 케모타입 DIFFICULT → 설계 승인 차단·작기 실행 0건, 날조 인용이 어떤 승인 산출물에도 없음.
  - 4.9에서 M4에 배정한 새 기준: 시나리오 E의 `KEY_COMPOUND_OMISSION` 변형에서 H07, 질문 2-가 (4)(S03 REFUSAL → H10, 기본 요인만으로 같은 0차 진행).
  - `ClaudeClient` 가짜 응답 단위 테스트: refusal, max_tokens, 스키마 오류 1회 재요청, 대체 블록·`usage.iterations` 처리.
  - 실제 API 14작업(S18 `decide_environment` 포함): 1.2 #5 기준. 재시도는 작업당 최대 2회. 검증기 규칙을 바꾸면 부록 B에 기록한다.
  - 종단 시험 결과(또는 `NOT_RUN(원문 없음)`), 질문표 시범 운영 결과(또는 `NOT_RUN(원문 없음)`), AG17 판정 기록이 STATUS에 있다.

### 4.7 M5. 되먹임 경로, 현장 검증, 지식 저장소

- **범위:** `stages/s04_diagnose.py`·`s08_reevaluate.py`의 재추론·되먹임, `store/datalock.py` 개정 흐름, `orchestrator/feedback.py`, `orchestrator/field_loop.py`(승인된 `FarmAdaptation`으로 농장 1작기), `stages/*`의 L4 함수, `propose_target_adjustment`, `knowledge/store.py`(F9 쓰기·작물 프로파일 키·데이터 출처 필터·유사 프로젝트 검색. 결정론 검색만 하고 LLM 요약은 없다 [명세 0.3 AG16]), `control/led_guard.py`(결정론 범위 검사)·`control/led_adapter.py`(가상 어댑터 기본, 실제 드라이버는 `led.dry_run=False`일 때만)와 타입 `LedCommand`·`LedGuardResult`(M5 잠정) [명세 0.4.5·0.4.6].
- **핵심 내용:**
  - SURPRISE 재추론 고정 순서(데이터 품질 → 사건 → 모델 → 문헌), QC 보정 → 잠금 개정(v2) → STALE 전파 → 02부터 재실행 → 재채점.
  - 되먹임 처리 순서 [명세 0.3.3]: F4를 먼저 처리하고((원인, 잠금 버전)마다 1회, VOC 지표 강등은 F4가 아니라 H13), F3·F5는 같은 차수에서 함께 처리한다. 04 도중 F4가 생기면 진행 중인 04 초안은 SUPERSEDED가 된다. 처리 상태는 `Reevaluation.routes`에 모두 남긴다.
  - 목표 버전 변경 시 과거 차수 성적 재계산·"비교 단절" 표시, 실현 불가 2차수 연속 → 목표 조정 권고.
  - L4: 승인된 `FarmAdaptation`으로 농장 프리셋(`FARM-A`) 1작기. 현장 검증 수용 기준(`FieldValidationProtocol.acceptance`, 농장주와 합의한 USER_INPUT)과 맞춤판 기대 범위를 기준으로 체계적 편향 탐지, 오프셋 보정 후 재확인, 오프셋으로 보정되지 않는 편향 → 보정 실험 제안(F8).
  - L4 종료 뒤 S17(`draft_report`, 현장 검증 보고서 초안)은 승인 종류가 없는 초안으로만 남긴다. 연구원 읽음 확인(`draft_reviewed`)만 기록하고, 전달·내보내기·F9·다른 슬롯 입력에 쓰지 않는다.
  - DELIVERED 전이 시 검증된 추출값·결과·보정 이력을 작물 프로파일 키로 지식 저장소에 저장(F9). 결정론 결과와 승인된 산출물만 저장하고, 승인되지 않은 LLM 초안(S17 포함)은 저장하지 않는다. 데이터 출처 필터: 연구실 실험 데이터는 프로젝트 간 재사용 기본 허용(ASM), 농장주 제공 데이터(기준 시료·시설 정보·현장 검증 데이터)는 동의 범위 안에서만 쓴다(ASM) [명세 0.1 C11].
  - **연구실 LED 실행** [명세 0.4 AG23·AG27, 0.4.5]: 승인된 운영 조절(OPERATION_EVENT, R2)만 받는다. `led_guard`는 켜는 시간 `led.photoperiod_h`(예시 12~18 h), 한 번 변경 폭 `led.max_step_h`(예시 2 h), 하루 전환 횟수 `led.max_switches_per_day`(예시 4회), 작물 프로파일의 생육 단계별 한계를 검사하고, 넘으면 실행하지 않고 차단 사유를 보인다(H10이 아니다). 실험 구획의 LED 설정은 처리 조건이므로 운영 조절로 바꾸지 못한다(처리 동결). `led_adapter`는 Python이 enum(`ON`·`OFF`)과 검사된 시각으로만 `LedCommand`를 만들고, 에이전트 출력 문자열은 명령에 들어가지 않는다. 연구원 수동 조작과 비상 정지가 언제나 우선하고, 수동 조작이 감지되면 자동 실행을 멈추고 감사에 남긴다. 통신 실패·확인 불일치면 마지막 승인 상태를 유지하고 알린다(재시도 1회, 예시). 기본은 `led.dry_run=True`이고 데모·테스트는 가상 어댑터로 돈다. 실제 드라이버는 연구원이 프로젝트 설정에서 `led.dry_run=False`로 켤 때만 쓰는 자리로 두고, 장비 드라이버·통신 방식은 이번 범위 밖이다(미정). 광량(PPFD)은 실제로 작동하지 않고 설정 파일 내보내기만 한다(미결, 10장 #14).
  - **시나리오 트리거 설계:** E-2(실현 확률 최댓값을 외삽 거리 ≤ 0.3인 후보로 한정할지 결정, 3차 작기 포함), F-1(배치 크기·도착 순 분할로 처리 편중 배치 생성, 모의 연구원의 "첫 잠금 QC 보정 미적용" 정책), F-2(문헌 사전 평균 사용, 1차 설계의 광주기 축 범위). 결정은 판정 가능성 스파이크 결과를 근거로 하고 7장·부록 B에 기록한다.
- **완료 기준:** 시나리오 E-2 = E (2)·(4), F-1·F-2 = F (1)~(5), D (6). 통합 테스트: 농장주 제공 데이터의 동의 허용/불허 프로젝트 2개 + 연구실 실험 데이터 → 유사 프로젝트·재사용 셀 검색이 연구실 데이터와 동의 허용분만 반환하고 0차 01 입력에도 그것만 들어감. 다른 작물 프로파일 키의 셀은 반환하지 않음. 통합 테스트: F3·F4·F5가 함께 생기면 F4 → (F3·F5) 순서로 처리되고 각 경로의 `status`가 남음. S17 초안이 지식 저장소·내보내기에 들어가지 않음. LED 테스트: 범위 검사 한계별 차단(허용 범위 밖, 변경 폭 초과, 하루 전환 횟수 초과, 생육 단계 한계, 실험 구획 처리 설정 변경 시도) → 실행 0건과 차단 사유 기록, 결함 `OUT_OF_RANGE_SETPOINT` 차단, 기본 설정에서 실제 드라이버 호출 0건(드라이런), 수동 조작·비상 정지가 자동 명령보다 우선하고 감사에 남음, 통신 실패·확인 불일치 시 마지막 승인 상태 유지와 알림, 승인 없는 명령 0건, `control/led_*`가 `agents`·`llm`을 import하지 않음(아키텍처 검사에 추가).
- **작업 순서:** ① s04·s08·datalock·feedback(재추론·개정) → ② field_loop과 s01·s02·s03·s05·s06·s07의 L4 함수 → ③ s04·s08의 L4 함수(①이 끝난 뒤) → ④ 지식 저장소 → ⑤ LED 범위 검사·어댑터(`control/led_guard.py`·`control/led_adapter.py`, ①~④와 파일이 겹치지 않아 병렬 가능). 같은 파일을 동시에 고치지 않는다.

### 4.8 M6. 벤치마크와 마무리

- **범위:** `demo/baselines.py`(literature_grid, ofat), 효과 3 벤치마크, 다중 시드 통과율 측정, `slow` 속성 테스트 500개, 시나리오 G·H(선택), `README.md`·`docs/STATUS.md` 최종본, 최종 적대적 검토.
- **완료 기준:**
  - 효과 3 벤치마크: 정답 V0~V3 × 시드 5(기본) / 20(`slow`) × 방법 3(BO, 격자, OFAT). 첫 도달 차수·후회·도달률을 변형별 중앙값·사분위 범위·승률로 STATUS에 적는다. 기준선보다 나쁜 변형도 그대로 적는다.
  - 다중 시드 통과율(B, C(2), D, E-2, F-1, F-2)을 STATUS에 적는다.
  - 선택: G(VOC를 넣든 빼든 결정 해시 동일 + 화면 8 일치도 추이에 PoC 기각 보고), H(온도 효과가 실험 근거로 보고되지 않음).

### 4.9 시나리오 합격 기준 배정표

| 시나리오 | 기준 [명세 10장] | 판정 마일스톤 |
|---|---|---|
| A | (1) 기본에서 제어 명령·R2·사건 0건, (2) A-2 자동 실행은 RESTORE 1건·명령값 = 승인값·원장 선등록, (3) 이탈 구간 품질 표시, (4) 처리 요인 변경 0건 | M2 |
| B | (1) 두 경우 진단·조치가 다름, (2) B-2 양액 조성·목표 EC 변경 0건, (3) B-2 품질 표시 범위 = 1차 센서 시계열 + 실제 EC 이탈 구간(TG-3 선반), (4) 승인 전 실행 0건 | M2 |
| C | (1) 처리 요인·다른 구획 변경 0건(R4 시도 2건 차단·기록), (2) 품질 표시 단위 = 정답 영향 단위, (4) NOTIFY가 안전 한계 근접보다 늦지 않음 | M2 (C-L1) |
| C | (3) 해석문에 민감도 결과·견고성 문구 | M3a (C-L3) |
| D | (1) 매 차수 앵커·현 최적 재현, (2) 실행 전 원장 예측, (3) VOC 미사용, (4) 연구원 수정 diff·재검증 기록, (5) 생장 가이드 형식(주 목적 변형의 단계별 설정값·기대 범위 80%·적용 범위)·합성 근거 목록 | M3b |
| D | (6) 현장 편향 탐지·오프셋 후 재확인 | M5 |
| D | (7) 효과 3은 벤치마크에서 별도 보고 | M6 |
| E | (1) E-1 작기 실행 0건, (3) 날조 인용이 승인 산출물에 없음 | M4 |
| E | (5) E-3 `KEY_COMPOUND_OMISSION` 변형에서 "핵심 성분 누락" 플래그와 H07, 요청자 동의 전 DESIGN 승인 요청 0건 [명세 0.3.10] | M4 |
| E | (2) E-2 강행 사유 감사·3차수 이내 목표 조정 권고, (4) 이전 예측 구버전 목표로 채점·비교 단절 표시 | M5 |
| F | (1) F-1 측정 보정이 모델 변경보다 먼저·STALE·재채점, (2) F-2 해석문 인과 동사 검증, (3) F-2 다음 배치 광주기 정답 방향, (4) 보정 상태 화면 데이터 표시·구간 비자동 확대, (5) F-1에서 `Reevaluation.routes`에 F4 선처리 순서와 경로별 처리 상태가 남고 진행 중이던 04 초안은 SUPERSEDED, 같은 (원인, 잠금 버전)의 F4는 1건 | M5 |
| I | (1)~(7) 전부((7) S16 호출은 `READY_FOR_FIELD_VALIDATION` 맞춤판에만). 기준 문장은 [명세 10장 시나리오 I]를 따른다(가이드 변형 규칙·신뢰 영역 밖 변형 0건, 농장 맞춤 변경 기록·`EquipmentRequirement`, 맞춤판 판정과 H14, FARM_ADAPTATION 전 FIELD_PLAN 0건, 가이드 재사용 시 새 작기 0건, 결과 문서의 양 표현 100% 슬롯 렌더링(숫자 리터럴 0건, 슬롯 전부 해결·허용 목록 안, 렌더러 표시 보존). (5)는 [명세 0.3.10]의 새 문구를 따른다) | M3b |
| 질문 2-가 (`HERB-X`) | [명세 0.3.10] (1) S03이 일부러 뺀 수확 전 처리를 제안하고 필터를 통과, (2) 연구 그룹이 한 곳뿐인 제안과 LAB에 없는 변수 제안이 사유와 함께 탈락, (3) `factor_adoption=ALL_PASSED`로 채택하면 `origin=AGENT1_PROPOSAL`로 0차 설계에 들어감, (5) 시나리오 D의 0차 탐색 공간 불변 | M3a |
| 질문 2-가 (`HERB-X`) | (4) S03을 `FaultyMockClient(REFUSAL)`로 돌리면 H10이 되고 기본 요인만으로 같은 0차가 진행됨 | M4 |
| 공백 조사 | [명세 0.3.10] 연구 그룹이 k곳 미만인 기본 요인 1개가 공백으로 잡힘, SCREENING 기록 2건, "공백 조사로 추가" 셀, 공백 조사 최대 1회 | M3a |
| 근거 영향 검사 | [명세 0.3.10] EI를 켠 실행과 끈 실행의 본 결정 해시 동일, 오프라인 데모에서 "검증된 근거 0건" 배너, 실험 또는 연구 그룹 하나를 `EXCLUDED`로 두는 정책에서 근거 표 새 버전과 STALE 재승인이 같은 세션에서 일어남 | M3a |
| 문헌 선별 기준 (v1.4) | [명세 10 추가 합격 기준] 모의 답 레코드로 규칙표 결과가 기대값과 같음, 확실성 낮음·매우 낮음 묶음만 있는 요인은 `evidence_range=None`, 주의 성분 증가 묶음 근거 처리에 `CR-CAUTION`, 예외 화학형 묶음에는 없음 | M3a |
| 세션 | [명세 0.3.10] 0차 모의 실행에서 승인 기록의 종류·건수가 세션이 없을 때와 같음, 세션 수 ≤ 승인 수, 세션 안 G-SEQ 위반 0건 | M3a |
| G (선택) | 결정 해시 동일, 화면 8 일치도 추이에 PoC 기각 | M6 |
| H (선택) | 온도 효과가 EXPERIMENTAL로 보고되지 않음 | M6 |

---

## 5. 실행 방식 (작업 분할)

각 마일스톤은 워크플로 하나로 돌린다. 한 번에 에이전트 2개가 동시에 일하고, 마일스톤당 에이전트는 6~8개 안팎이다.

```text
[선행] 메인 세션이 그 마일스톤의 공유 계약(상태 배열, common.py 시그니처 등)을 먼저 커밋
   ↓
[구현] 파일 묶음별 구현 에이전트 (서로 다른 파일만 수정, 선행 인터페이스가 있는 것만 병렬)
   ↓
[통합] 메인 세션이 import·테스트 연결, 계약 불일치 수정
   ↓
[검토] 명세 일치 검토 + 버그·테스트 누락 검토 (서로 독립, 반박 시도)
   ↓
[게이트] 결함 수정 → 지금까지의 모든 시나리오·테스트 재실행 → STATUS 갱신 → 커밋·푸시 → 짧은 진행 보고
```

| 마일스톤 | 구현 에이전트 분할 (→ 순차, ∥ 병렬) |
|---|---|
| M0 | ① core(해시·난수·ID·`StageResult.approval_needed` 포함) → ② 아키텍처 테스트 골격(D1~D12, D6 확장) → ③ domain(작물 프로파일·가이드·맞춤판 계약, [명세 0.3.12] M0 고정 계약 포함) + ports(포트 추적 반영) + 작물 프로파일 데이터(스위트바질·`HERB-X`) → ④ store ∥ ⑤ governance → ⑥ STATUS·README 골격 |
| M1 | [메인: 상태 배열·params 구획 커밋] → ① params(작물·향, 작물 프로파일별)·truth(바질 V0~V3·`HERB-X`)·crop ∥ ② params(물리·센서)·climate·nutrient·controller·sensors·faults → ③ lab·energy·farm·adapter·프리셋(`LAB`·`FARM-A`·`FARM-B`·`FARM-CLASS-CONTAINER`)·sim_truth → ④ 판정 가능성 스파이크 |
| M2 | ① analytics(basic·spc·nutrient_expectation·voc_gate·score_prediction) + common.py + s01·s02·s03 L1 ∥ ② s07 build_schedule·최소 compile_plan → ③ s04·s05·s06 L1 + 플레이북 → ④ control + s07·s08 L1 + operation_loop → ⑤ demo(scenarios·run_demo·evaluate L1)·시나리오 A·B·C-L1·속성 테스트 |
| M3a | ① analytics(aroma·stats·design·calibration·energy·voc_agreement) ∥ ② analytics(gp·surrogate·acquisition) + common.py 확장 + `guide/space.py`(탐색 공간 변환) → ③ knowledge(규칙표 `criteria.py`·`retractions.py` 포함) + llm(schemas 14개·prompts·mock·grounding, 답 레코드 검사·`JudgmentRecord` 검증 규칙 포함) → ④ agents(14작업, 에이전트2 S18 포함) + `llm_slots`·`tests/eval/` + 문헌 파이프라인(`evidence_gaps`·공백 조사) ∥ ⑤ stages L3 01~04(탐색 공간·앵커·목적 템플릿, AG9 필터·S04 누락 검사·RF-KC1 포함) → ⑥ stages L3 05~08(확정 제외, `CR-*` 포함) → ⑦ stage_graph·evidence_audit·sessions·round_loop·feedback·project·evaluate L3·C-L3 → ⑧ 작물 일반성 테스트(`HERB-X`)·질문 2-가·AG3 속성 테스트 |
| M3b | ① stop_rule·finalize_recipe ∥ ② guide/(`variants.py`: `build_guide`·`FarmerRule` 템플릿, `adapt.py`: `adapt_guide`·H14 판정) → ③ `reporting/render.py`·`resolve_slots`·보고서·`draft_guide_text` 모의(S14~S16)·내보내기·GUIDE_RELEASE·FARM_ADAPTATION·가이드 재사용 경로 → ④ 시나리오 D 완주 ∥ 시나리오 I |
| M4 | ① claude_client(스키마·프롬프트는 M3a에서 고정됨) ∥ ② FaultyMock(새 결함 포함)·주입 대응 → ③ 시나리오 E-1·E `KEY_COMPOUND_OMISSION` → ④ live_api(14작업)·종단 시험 → ⑤ AG18 수집기·AG17 판정 기록 |
| M5 | ① s04·s08·datalock·feedback → ② field_loop(`FarmAdaptation` 기반) + L4 함수(s01~s03, s05~s07) → ③ s04·s08 L4 함수 → ④ 지식 저장소(작물 프로파일 키·데이터 출처 필터) ∥ ⑤ LED 범위 검사·어댑터(`led_guard`·`led_adapter`) → ⑥ 시나리오 E-2·F·D(6)·LED 테스트 |
| M6 | ① baselines·벤치마크 ∥ ② 다중 시드 측정 → ③ 선택 시나리오 G·H → ④ 문서·최종 검토 |

**계약 변경 규칙.** M0 이후 고정 계약(`core`·`ports`·L1 경로 `domain`)을 바꾸면 부록 A에 이유와 영향 파일을 적고, 영향받는 테스트를 모두 다시 돌린다. 잠정 계약(L3·L4 `domain`)의 변경도 부록 A에 한 줄로 남긴다.

---

## 6. 테스트·검증 전략

| 계층 | 방법 | 기본 실행 |
|---|---|---|
| 단위 | 순수 함수·모델 규칙. 통계·GP는 손계산·해석해·합성 데이터와 대조 | 예 |
| 아키텍처 | AST로 import 방향·금지 호출·실행 경로·작물 고유 문자열·LLM 호출 위치(`llm_slots.py`만)·템플릿 엔진 금지(D1~D12) 검사 | 예 |
| 통합 | 단계 연결, 승인 재개, 원장, 잠금 개정, Executor 거부 경로, LLM 실패 → H10(슬롯 등급별 경로), `STAGE_GRAPH` 0차·n차 경로, `LLM_SLOTS` 허용 입력 계보, 세션 안 G-SEQ, EI를 켠 실행과 끈 실행의 결정 해시 동일, LED 실행 경로(범위 검사 차단·드라이런 기본·수동 우선과 비상 정지·실패 시 마지막 승인 상태 유지, 가상 어댑터) | 예 |
| 속성 | 무작위 고장 일정(numpy 시드)으로 처리 동결 불변식 5개 검사 | 50개 예 / 500개 `slow` |
| 속성(AG3) | 승인되지 않은 서술 슬롯 출력을 무작위로 바꾸거나 H10으로 만들어도 `content_hash`·`plan_hash`·원장 예측이 같고, 승인 묶음 밖 제안 출력의 영향이 0이며, 전이 경로가 슬롯 상태로만 갈린다 [명세 0.3 AG3] | 예 |
| 시나리오 | 4.9 배정표의 기준을 코드로 판정(`demo/evaluate.py`가 `sim_truth`·화면 데이터와 대조) | 예 |
| 벤치마크 | 효과 3 가설 | 시드 5 예 / 시드 20 `slow` |
| 평가 세트 | 작업별 고정 입력 `tests/eval/<task>/`. 모의에서는 검증 통과, 실제 API에서는 작업별 결과 기록 | 모의 예 / 실제 `-m live_api` |
| 실제 API | 14작업 1회씩, 키 있을 때만. "추출 → 결정" 종단 시험과 질문표 시범 운영(30편 이중 추출)은 원문이 있을 때만 돌리는 측정이다(없으면 `NOT_RUN(원문 없음)`) | `-m live_api` |

- **재현성:** 용도별 난수 스트림, 접두별 ID 카운터, ID·시각을 뺀 결정 해시(2장 #3).
- **확률적 기준:** 고정 시드에서 판정하고, 잡음에 따라 달라지는 기준(B, C(2), D, E-2, F-1, F-2)은 `slow` 다중 시드 통과율을 STATUS에 적는다(1.2 #7).
- **시간 예산과 대응:**
  - 시뮬레이터: 배열 연산, 사건이 열린 구획에서만 pydantic 객체 생성 [명세 9.13].
  - 속성 테스트: 고장 구간 앞뒤만 도는 짧은 지평.
  - 시나리오: pytest session 범위 픽스처로 한 번 실행하고 그 결과로 여러 기준을 확인한다.
  - GC-MS 대기: 작물 없이 시간 건너뛰기.
  - GP: 후보 풀은 점별 사후 분포로 계산(4.4).
  - 목표: 시나리오 1개(0차 + 4차수 + 현장 검증) 모의 모드 60초 이내. M1에서 시뮬레이터 시간, M2·M3a 끝에서 기본 테스트 총시간을 실측해 STATUS에 적고, 넘으면 다음 마일스톤 전에 줄인다.
- **정직한 기록:** 모의 모드에서만 통과한 것은 `MOCK_TESTED`, 실제 API로 확인한 것만 `REAL_TESTED`로 STATUS에 적는다. STATUS는 M0에서 만들고 매 마일스톤 게이트에서 갱신한다.

---

## 7. 명세에서 구현 시 조정하는 사항

| # | 명세 내용 | 구현 결정 | 이유 |
|---|---|---|---|
| 1 | 서버 측 대체 모델 기본 꺼짐 [명세 v1.0 7.4] | **기본 켬**(`beta.messages.parse` + `fallbacks="default"`). 명세를 v1.0.1로 같이 고쳤다(7.4·12.3·13.2 #21). 응답 모델·대체 여부를 provenance와 화면 데이터에 남기고, 대체 없이 `claude-opus-5-5`가 답한 작업만 `REAL_TESTED(claude-opus-5-5)`로 적는다. refusal·대체 처리는 가짜 응답으로 단위 테스트한다 | Anthropic 권장 기본값이다. 2026-12-09에 설치 SDK 2.16.0으로 `beta.messages.parse`가 구조화 출력·대체 설정과 함께 실제로 동작함을 확인했다. 설정(`server_fallback=False`)으로 끌 수 있다 |
| 2 | 효과 3 벤치마크 [명세 11.6] | **빠른 모드** = `herb_ai`의 L1 감시만 생략하고 `virtual_farm` 물리(기후·양액·전력)는 그대로 둔다. 정답 최적점도 같은 모드로 계산한다. 기본은 시드 5, `slow`는 시드 20(총 240회 = 변형 4 × 시드 20 × 방법 3) | 고장 없는 작기에서 L1 감시는 결과를 바꾸지 않는다. 물리를 바꾸면 목적 지표(kWh/kg)가 달라져 다른 문제가 된다. 소요 시간은 M3에서 잰 차수당 시간으로 다시 추정한다 |
| 3 | 후보 풀 사후 표본 [명세 4.5 4~6] | 실현 확률·cEI는 점별 사후 평균·분산으로 계산하고, 결합 표본은 같은 점의 지표 사이로 한정 | 점별 기댓값이라 결과가 같고, 4,608×4,608 공분산 분해(GP당 약 1초 측정)를 피한다 |
| 4 | 실험실 배치 [명세 9.9] | 배치 크기·도착 순 분할을 설정값으로 둔다 | 한 차수 시료 19개가 한 배치(20)에 다 들어가면 F-1의 처리 편중 배치가 생기지 않는다 |
| 5 | 포트 [명세 8.2] | `FacilityDataSource.manual_readings`·`growth_measurements`, `LabService`의 기준 시료·품종 기준 프로파일·QC 이력, INSPECT → 수동 측정 회신 추가 | 시나리오 B-2(수동 측정 48시간), L1-D 생육 비율, 0차 목표·R-F1이 이 데이터에 기댄다 |
| 6 | analytics 모듈 [명세 8.1] | `analytics/nutrient_expectation.py` 추가(증발·흡수 기대 범위) | NUTRIENT_DRIFT 판정(B-1)에 필요하지만 D1 때문에 시뮬레이터 모델을 쓸 수 없다 |
| 7 | 관제 UI 12화면 [03] | 화면은 만들지 않는다. 화면별 데이터 묶음 `runs/<run_id>/screens/<번호>.json`을 정의하고, F (4)·G 같은 "화면 데이터" 기준은 이 파일로 판정한다. AG18 (9)의 "추가 조사·분석 판단"에 쓴 연구원 시간은 화면이 생기기 전까지 CLI로 `runs/<run_id>/effort_log.jsonl`에 기록한다 [명세 0.3 AG18] | 사용자 요청의 중심은 AI 아키텍처다. 화면은 다음 단계 후보다 |
| 8 | pandas | 쓰지 않는다(설치돼 있어도, AST 검사) | 명세 D10 |
| 9 | 설치 | `pip install` 없이 저장소 루트에서 `python -m demo.run_demo`, `python -m pytest`로 실행. `pyproject.toml`은 선택 설치용 | 현재 환경에 numpy·pydantic·anthropic·pytest가 있다 |
| 10 | 이익 목적 `PROFIT_PER_PLANT` [명세 0.1 C8] | 새 GP를 추가하지 않는다. `KWH_PER_KG`처럼 수량 GP 예측과 결정론 전력 모델(`analytics/energy.py`)에서 파생해 계산한다. 판매 단가·전기 요금이 USER_INPUT일 때만 목적으로 허용하고, ASSUMED면 각 변형에 참고값(ASSUMED 표시)으로만 붙인다 | GP 3개 구조[명세 4.5]와 대리 모델 계약을 바꾸지 않는다. 가격 근거가 약한 값이 최적화 방향을 정하지 않게 한다 |
| 11 | 내보내기 시점 [명세 0.2 B1] | GUIDE_RELEASE 묶음은 가이드 JSON + 연구 보고서 + 가이드 설명문이고, 농장 제어기용 설정 파일은 FARM_ADAPTATION 승인 후 맞춤판(`adapted_recipe`)으로만 쓴다 | 농장 제어기가 읽는 파일은 그 농장의 범위·해상도에 맞춰야 하고, 맞춤판 승인 전에 농장용 파일이 나가면 안 된다. 명세 0.2 B1로 확정 |
| 12 | 실제 장비 작동 범위 [명세 0.4 AG23] | 연구실 LED ON/OFF만 `control/led_adapter.py`로 실제 작동하고, 기본은 `led.dry_run=True`(가상 어댑터)다. 실제 드라이버는 인터페이스 자리만 두고 구현하지 않는다. 그 밖의 연구실 장비는 가상 재배 시설 어댑터, 농장은 설정 파일 내보내기만 쓴다 | 장비 드라이버·통신 방식이 정해지지 않았다(명세 0.4.6 미결). 테스트·데모가 실제 장비 없이 돌아야 한다 |
| 14 | 철회·정정 조회 E4 [명세 0.5.2] | `knowledge/retractions.py`가 Crossref API(`api.crossref.org`)를 결정론으로 조회한다. **실행 환경 주의:** 클라우드 세션에서 실제 조회를 하려면 환경의 네트워크 허용 주소에 Crossref 호스트를 더해야 한다. 데모·테스트는 네트워크 없이 픽스처로 돌고, 조회할 수 없으면 제외하지 않고 "조회 안 됨"으로 표시한다(잠정) | Crossref가 Retraction Watch 데이터를 함께 제공하는 것으로 알려져 있어 허용 주소를 하나로 둘 수 있다(확인 전, 10장 #15) |
| 13 | LED 모듈 소유 마일스톤 | `control/`의 기본(executor, export_adapter, real_adapter)은 M2, `control/led_guard.py`·`control/led_adapter.py`와 `LedCommand`·`LedGuardResult`는 M5다. `ExampleConfig`의 `led.*` 키는 M0에서 정한다 | 명세 0.4.6이 LED 타입을 M5 잠정으로 두었고, 실행 입력인 에이전트2 판단(S18)이 M3a에서야 생긴다 |

---

## 8. 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 시나리오 D가 4차수 안에 확정에 이르지 못함(유지율 95% CI 반폭 약 21% 추정) | D 합격 불가, 계수 억지 맞춤 | M1 판정 가능성 스파이크로 먼저 확인 → 10장 결정 #5. 바꾼 예시값은 부록 B에 기록 |
| E-2·F-1·F-2 트리거가 자연스럽게 생기지 않음 | 시나리오가 의도한 경로를 타지 않음 | M5 트리거 설계(4.7), 스파이크로 사전 확인 |
| 명세 규모가 크다(약 100개 파일, LLM 작업 14개, 시나리오 9개) | 일정 지연, 마지막에 통합 실패 | 마일스톤별 수직 슬라이스와 게이트, M3를 a·b로 분할, 선택 범위 분리 |
| 계수 조정이 앞 시나리오를 깨뜨림 | 회귀 | 계수 두 구획 분리, 부록 B 기록, 게이트마다 전체 시나리오 재실행 |
| 성능 | 테스트가 수십 분 | 6장 대응, 마일스톤마다 실측 |
| 한국어 문장 수치 접지 오탐 | 정상 초안이 VALIDATION_FAILED | M3a에서 한국어 단위·범위 표현 테스트 모음, M4에서 실제 출력으로 보강. 결과 문서는 숫자를 슬롯으로만 쓰고 `resolve_slots`의 오탐·미탐 회귀 말뭉치로 검사한다(M3b). 실제 API 완료 기준은 "통과"가 아니라 "실행·기록·H10 동작"(1.2 #5) |
| 계약 변경 파급 | 병렬 작업 충돌 | 고정/잠정 두 등급, 부록 A 기록, 선행 계약 커밋 후 병렬 시작 |
| 실제 API 비용·실패 | 비용, 네트워크 오류 | 실제 호출은 `live_api`(13회 + 재시도)와 선택적 Claude 모드 시나리오 실행으로 한정. 추정 비용 수 달러 이내 |
| 가이드 변형의 `MODEL_ESTIMATED` 남용(실측되지 않은 모델 최적점이 가이드 설정값으로 나감) | 농장주가 검증되지 않은 조건을 실측 결과로 오인 | 신뢰 영역 밖 점은 변형으로 만들지 않고(가이드 생성 규칙 2), `MODEL_ESTIMATED`에는 "연구실 확인 권장" 필수, 맞춤판은 신뢰 영역 밖이면 H14. 단위 테스트로 신뢰 영역 밖 변형 0건, 렌더러가 붙인 표시의 보존, 표시를 부정하는 문장의 제거를 확인(4.5) |
| 농장 프리셋이 시나리오 I에 맞춰 조작됨 | I 합격이 설계가 아니라 프리셋 덕분 | 프리셋(`LAB`·`FARM-A`·`FARM-B`·`FARM-CLASS-CONTAINER`)은 M1 게이트에서 고정하고, 맞춤 판정 분기는 M1 스파이크 (7)로 미리 확인. 이후 변경은 부록 B에 이유·영향 시나리오를 적고 게이트마다 전체 시나리오 재실행 |
| 첫 작물(스위트바질) 전용 가정이 코드에 숨음(성분 수·단계 이름·작기 일수) | 다른 허브로 넓힐 때 전면 수정 | D11 정적 검사(M0부터) + `HERB-X` 작물 일반성 테스트(M3a부터) + 게이트 재실행(2장 #11) |
| 가이드 재사용 경로가 다른 목표·작물의 가이드를 재사용 | 근거 없는 맞춤판이 농장주에게 감 | 재사용 조건을 작물 프로파일 ID·목표 ID·목표 버전 일치로 결정론 검사하고, 불일치면 L3 새 프로젝트로 보낸다. 맞춤판은 원 가이드의 `ValidityDomain`으로 H14를 판정한다 |
| 플래그 피로(`AGENT1` 플래그를 하나씩 처리해야 승인할 수 있음) | 검토 시간 증가, 형식적 기각 | 호출당 상한 `llm.max_agent1_flags`(8, 예시)를 넘으면 H10 `FLAG_FLOOD`. S06은 `EVIDENCE_CONFLICT`만 단다. AG18 (6)으로 플래그 수와 기각 비율을 잰다 [명세 0.3.7] |
| EI 확인 피로(`decision_critical` 출처를 출처마다 확인) | 검토 시간 증가, 형식적 확인 | 이미 확인한 출처는 셀 내용 해시가 같으면 다시 묻지 않는다. 출처가 `evidence.ei_critical_max_sources`(8, 예시)를 넘으면 "근거가 얇음" 배너. AG18 (6)으로 확인·제외 수를 잰다 [명세 0.3.5] |
| 템플릿 주입(LLM 초안의 문자열이 템플릿 엔진을 거쳐 해석됨) | 결과 문서에 의도하지 않은 값이 들어가거나 내부 객체 속성이 드러남 | 슬롯은 정규식으로만 찾아 치환하고 `jinja2`·`string.Template`·`.format(`·`format_map(`을 금지한다(D6 확장, AST). 결함 `TEMPLATE_INJECTION`으로 시험한다 [명세 0.3.8] |
| EI 계산량(출처마다 빼고 단계 함수를 다시 부름) | 시나리오·테스트 시간 증가 | 시험 호출은 결정론 단계 함수만 부르고 LLM을 부르지 않는다. M3a 끝에서 기본 테스트 총시간을 실측해 STATUS에 적고, 넘으면 6장 시간 예산 대응을 따른다 |
| 실제 LED 오작동(잘못된 일장, 잦은 전환, 통신 실패) | 작물 피해, 실험 처리 오염 | 범위 검사(`led_guard`, 예시 한계), 연구원 승인, 기본 드라이런, 수동 우선·비상 정지, 실패 시 마지막 승인 상태 유지, 실험 구획 처리 설정 변경 금지. M5 LED 테스트로 확인한다 [명세 0.4.5] |
| 에이전트2 수치가 결정론 실험 설계를 대신함 | 무작위·블록 설계와 처리 동결이 깨짐 | 처리 조건은 수정안만 내고 연구원이 고르며, 설계·동결을 깨는 수정안은 검증기가 거부한다. 근거 ID 없는 수치는 `UNGROUNDED_SETPOINT`로 거부한다 [명세 0.4 AG22] |
| 규칙표 제안값이 실제 문헌에 맞지 않음(위험 "높음" 과다, 확실성 쏠림, "불명확" 몰림) | 근거 범위가 지나치게 좁거나 넓어짐, 검수 시간 증가 | 질문표 시범 운영(30편, M4 측정)으로 점검하고, 값은 카탈로그 데이터라 코드 변경 없이 버전을 올려 고친다(부록 B). 위험 "높음" 80% 이상이면 R1 완화 조건 재검토 [명세 0.5.3] |
| 연구 그룹 판정 오류(같은 그룹을 둘로 셈) | "출처 2곳" 필터가 한 곳의 결과로 통과 | 저자·기관·시설 규칙 + 애매하면 연구원 병합(EVIDENCE_TABLE). 같은 그룹 실험 여러 개를 1곳으로 세는 단위 테스트 [명세 0.5 AG31·AG32] |
| 전이표 유지(`STAGE_GRAPH` 키가 크고 행이 많음) | 행 누락·중복, 명세 흐름과 어긋남 | 전이표 테스트로 0차·n차 전체 경로를 [명세 0.3.3]과 대조한다. 진입점마다 전이표 해시를 감사 로그에 남기고, 바뀌면 `stage_graph_changed`. 차수 간 비교는 해시가 같은 구간만 "같은 규칙"으로 표시한다 |

---

## 9. 진행과 보고

- 작업 브랜치: 마일스톤마다 `claude/<마일스톤>-<주제>` 브랜치에서 작업하고 `main`으로 병합한다(`main` 직접 push 금지). 마일스톤 게이트마다 커밋·푸시한다.
- 마일스톤이 끝날 때마다 짧은 진행 보고를 남긴다: 완료 기준 충족 여부(4.9 배정표 기준 번호별), 상태 표기, 실패하거나 미룬 항목, 계약·계수 변경.
- 순서: M0 → M1 → M2 → M3a → M3b → M4 → M5 → M6. M1(시뮬레이터)과 M0 후반(store·governance)은 서로 독립이라 겹쳐 진행할 수 있다.

---

## 10. 사용자 확인이 필요한 결정

| # | 결정 | 기본값(확인 전까지 이 값으로 진행) |
|---|---|---|
| 1 | v0.1 범위 | A~F·I + 작물 일반성 테스트(`HERB-X`) + 효과 3 벤치마크(시드 5) 필수. G·H는 시간이 되면 진행 |
| 2 | 서버 측 대체 모델(7장 #1) | 켬 |
| 3 | 관제 UI를 이번 범위에 넣을지 | 넣지 않음(화면 데이터 JSON만) |
| 4 | [명세 12.6] 미결 질문(농장 시설 사양, GC-MS 단가·회신 기간, 관능 패널 등. 아래 #6~#10은 따로 적는다) | 모두 예시값(`ExampleConfig`, `ASM:`)으로 진행하고 "예시 기준"으로 표시 |
| 5 | 판정 가능성 스파이크에서 D의 확정이 사실상 불가능하다고 나올 때 | (a) 예시 임계값(허용 범위 tolerance, 관능 합격 기준, 반복 수 등)을 스파이크 근거로 조정하고 부록 B에 기록. (a)로도 안 되면 (b) D 합격 기준을 "확정 또는 사유가 기록된 STOP 경로 + 보고서"로 바꾸는 안을 보고하고 확인을 받는다 |
| 6 | 첫 대상 작물 [명세 0.1 기본 해석] | 스위트바질(문헌 근거가 가장 많다). 다른 허브는 작물 프로파일을 추가해 넓힌다 |
| 7 | 생장 가이드의 형태 [명세 0.1 기본 해석] | 문서(`GrowthGuide` JSON + 농장주용 설명문) + 농장 제어기용 설정 파일. 농장에서 도는 AI 제어기 제공은 다음 단계 |
| 8 | 연구실 장비 제어 [명세 0.4 AG23] | 사용자 결정(2026-12-10)으로 바뀌었다. 연구실 LED ON/OFF만 실제로 작동하고 기본은 드라이런(`led.dry_run=True`)이다. 그 밖의 연구실 장비는 가상 재배 시설 어댑터와 설정 파일 내보내기만 쓰고, 농장 장비는 작동하지 않는다 |
| 9 | 가이드 프로젝트 동시 수 [명세 0.1 기본 해석] | 데모는 연구실 구획을 한 가이드 프로젝트가 쓴다. 여러 프로젝트의 구획 동시 배정은 다음 단계(구획 소유 검사는 유지) |
| 10 | 이익 최대 목적의 허용 조건 [명세 0.1 C8] | 판매 단가·전기 요금이 농장주 입력(USER_INPUT)일 때만 목적으로 허용. ASSUMED 단가면 각 변형에 참고값으로만 표시(7장 #10) |
| 11 | [명세 0.3.12]의 새 미결 질문 | 농장주 데이터를 외부 LLM에 넣는 동의: 거부(데모 프리셋만 허용, `DataRights.allow_external_llm`). 현장 검증 보고서(S17)를 농장주에게 전하는 경로: 전달하지 않음. 종단 시험용 원문: 사용자가 `KnowledgeStore`에 넣은 원문만 쓰고 커밋하지 않음. 기본 요인 정의: 6.4 표와 `pre_harvest_options`(기본 요인을 위한 `CropProfile` 필드는 만들지 않음. v1.4의 `criteria_catalog_id`는 질문 카탈로그 참조로 별개). 제안과 기본 요인의 상한 경쟁: 밀어내지 않음. 출처 정의: SYNTHETIC·UNVERIFIED는 세지 않음(v1.4부터 세는 단위는 근거 거리 0인 실험의 연구 그룹) |
| 12 | 에이전트2 호출 시점 [명세 0.4 AG26] | 매 차수 한 번(07 NEXT_ROUND 직전, S18). 생육 단계 전환마다·이상 상황 때 호출은 다음 단계 |
| 13 | LED 장비 구성(드라이버, 통신 방식) [명세 0.4.6] | 이번 범위 밖. 실제 드라이버는 인터페이스 자리만 두고, 데모·테스트는 가상 어댑터(드라이런)로 돈다 |
| 14 | 운영 조절에 광량(PPFD) 조절을 실제 작동으로 넣을지 [명세 0.4.6] | 넣지 않음. ON/OFF만 실제 작동하고 광량은 설정 파일 내보내기만 |
| 15 | Crossref 하나로 철회·정정 정보를 모두 받을 수 있는지 [명세 0.5.4, 12.6 #29] | Crossref만 조회. 확인되면 허용 주소를 Crossref 하나로 둔다. 조회할 수 없으면 제외하지 않고 "조회 안 됨" 표시(7장 #14) |
| 16 | 연구 그룹 자동 판정 규칙의 세부 [명세 0.5.4, 12.6 #30] | 저자·소속 기관·시설로 판정하고 애매하면 연구원이 EVIDENCE_TABLE에서 병합 |
| 17 | 질문표 시범 운영 30편의 선정 [명세 0.5.4, 12.6 #31] | 광, 양액, 엘리시터·스트레스 실험을 고르게. 사용자가 `KnowledgeStore`에 넣은 원문만 쓰고 커밋하지 않음. 원문이 없으면 `NOT_RUN(원문 없음)` |
| 18 | 질문표 답이 없는 SOURCE_DOC_CITED·SYNTHETIC 셀의 연구 그룹·근거 거리·확실성 [명세 0.3.4, 12.6 #32] | (잠정) 원 참고문헌 서지 또는 합성 그룹 ID로 그룹을 정하고, 화학형을 모르면 향 결과는 거리 1, 답 없는 확실성 요소는 "불명확" |

**사용자가 확인한 결정 (2026-12-10).** 에이전트 구성 3가지 방안을 비교한 뒤(`docs/decisions/agent_composition_options.md`) 사용자가 아래를 정했다. 세부 규칙의 기준은 [명세 0.3](AG1~AG18)이다.

| 주제 | 결정 |
|---|---|
| 에이전트 구성 | **혼합안.** A 보강판(도구 없는 LLM 2개 + 결정론 오케스트레이터·엔진)을 뼈대로 하고, B에서는 도구를 뺀 단계 표시·추적(B-lite)만, C에서는 결정론 부품만 가져온다 |
| 질문 1 = (가) | 승인 12종 구조는 그대로 둔다. 검토 시간은 승인 세션 묶음과 검토 요약지로만 줄인다 |
| 질문 2 = (가) | 0차부터 에이전트1이 문헌에서 새 요인과 수확 전 처리 후보를 제안한다. 결정론 필터와 연구원 채택(기본 미채택)을 통과한 것만 반영한다 |
| 에이전트 3개 ([명세 0.4], 2026-12-10) | 에이전트1은 논문을 고르고 읽어 근거를 만들고 사람이 검수한다. 에이전트2(새로 둠)는 검수된 근거와 에이전트3의 승인된 판단으로 환경 조절을 판단하고 구체 수치까지 정하지만 실행하지 않는다. 에이전트3은 이전 Agent 2(작업 5개 그대로)이고 판단마다 `JudgmentRecord`를 채운다 |
| 실제 장비 작동 ([명세 0.4], 2026-12-10) | 연구실 LED ON/OFF만 실제로 작동한다. Python 범위 검사와 연구원 승인을 모두 통과해야 하고 기본은 드라이런이다 |
| 문헌 선별 기준 ([명세 0.5], 2026-12-10) | 바질 논문 선별 질문표 v2.1(`docs/criteria/basil_screening_v2.md`)을 에이전트1의 판단 기준으로 쓴다. 에이전트1은 질문에 답만 하고, 포함·제외와 등급은 결정론 규칙표가 계산하며, 연구원이 검수한다. "출처 2곳"은 서로 다른 연구 그룹 2곳으로 센다 |
| 질문 3 = 동의 | LLM 권한 확장(B의 LLM 도구, C의 LLM 플래너·직무 에이전트)은 M4 실제 API 측정 뒤로 미룬다. 재검토 조건([명세 0.3.11])과 측정 항목(AG18)은 지금 정하고 처음부터 기록한다 |

---

## 부록 A. 계약 변경 기록

| 날짜 | 변경 | 등급(고정/잠정) | 이유 | 영향 파일 |
|---|---|---|---|---|
| 2026-12-10 | 명세 0.2 보완 결정 B1~B20 반영: 내보내기는 FARM_ADAPTATION 묶음, `allow_lab_only_variables`·`reuse_guide_id`·`requested_objectives` 필드, `draft_guide_text` 2회 호출, `GuideVariant.observed`·`sensory_confirmed`, `FacilitySpec.cultivation_method`, 공간 변환은 `guide/space.py`, 포트 `FacilityDataSource` → `FacilityDataSource`, `Decision.kind=ADAPT`, 가이드 색인 `runs/_knowledge/guides/` | 잠정 | [명세 0.2] | `domain/*`, `guide/space.py`, `guide/*`, `ports.py`, `stages/s01_goal.py`, `stages/s07_decide.py` |
| 2026-12-10 | 패키지 이름 `basil_ai` → `herb_ai` (구현 전 변경, 이하 같음) | 고정 | [명세 0.1 C6] 허브류 일반 | 전체 import 경로, `tests/test_architecture.py` |
| 2026-12-10 | `FacilitySpec.role` {CUSTOMER, TEST} → {LAB, FARM}, `is_class_preset` 추가 | 고정 | [명세 0.1 C3] | `domain/facility.py`, `virtual_farm/facility_presets.py` |
| 2026-12-10 | `CropProfile`·`StageDef` 신설, 작물 고유 문자열 하드코딩 금지(D11) | 고정 | [명세 0.1 C6] | `domain/*`, `knowledge/crops/`, `tests/test_architecture.py` |
| 2026-12-10 | 앵커 = 고객 현행 설정값 → `AnchorSpec{source: FARM_CURRENT \| STANDARD_PRACTICE}`, `GuideScope` 신설 | 잠정 | [명세 0.1 C2·C4] | `domain/*`, `stages/s01_goal.py`, `stages/s05_generate.py` |
| 2026-12-10 | `SearchDimension.customer_range`/`test_range` → `farm_range`/`lab_range`, `ConstructionSuggestion` → `EquipmentRequirement` | 잠정 | [명세 0.1 C5] | `domain/target.py`, `stages/s01_goal.py` |
| 2026-12-10 | 목적 템플릿에 `PROFIT_PER_PLANT` 추가(USER_INPUT 단가·요금일 때만) | 잠정 | [명세 0.1 C8], 7장 #10 | `domain/target.py`, `stages/s01_goal.py`, `analytics/energy.py` |
| 2026-12-10 | 결과물 `Recipe` → `GrowthGuide`·`GuideVariant`(`stage_recipe`)·`ValidityDomain`·`FarmerRule`·`FieldValidationProtocol`, 맞춤판 `FarmAdaptation`·`AdaptationChange` 신설 | 잠정 | [명세 0.1 C7] | `domain/*`, `guide/`, `stages/s07_decide.py`, `control/export_adapter.py` |
| 2026-12-10 | 승인 11종 → 12종: `REPORT` → `GUIDE_RELEASE`, `FARM_ADAPTATION` 신설, `FIELD_PLAN` 선행 = `FARM_ADAPTATION`, `REQUIREMENTS` 내용 = 가이드 요청 등록 | 고정 | [명세 0.1 C9] | `domain/governance.py`, `governance/approvals.py` |
| 2026-12-10 | 보류 H14(가이드 외삽) 추가 | 고정 | [명세 0.1 C12] | `core/contracts.py`, `governance/hold.py` |
| 2026-12-10 | LLM 작업 13개 → 14개(`draft_guide_text` 신설) | M3a에서 고정 | [명세 0.1 C10] | `llm/schemas.py`, `llm/prompts.py`, `agents/agent2_analysis.py`(현 `agents/agent3_analysis.py`) |
| v1.2(2026-12-10) | M0 고정 계약 변경: `StageResult.approval_request_ids` → `approval_needed: tuple[str, ...]`(`ApprovalKind` 값 문자열, 승인 요청은 오케스트레이터가 연다). `ApprovalRecord`에 `session_id`·`bundle_hash`·`summary_hash`·`flag_acks`·`source_acks`·`self_authored`(SCREENING 보충판 요청은 `supplement_of`). `AuditEvent`에 `stage`·`slot_id`·`session_id`·`graph_hash`·`trace_hash`와 동작 `draft_reviewed`·`factor_adoption`·`stage_graph_changed`. H01 조건(`decision_critical` 출처 미확인)·적용 단계(01·02·04·05·06·07)·동작(PENDING 유지, 결정 제출만 차단). `SearchDimension.origin`(BASE \| AGENT1_PROPOSAL \| RESEARCHER)·`added_in_round`·`category_origins`와 버전 산출물 `SearchSpace`. `LlmConfig.effort_by_task`와 provenance `slot_id`. `EvidenceCell`에 `record_id`·`study_key`·`medium`·`analysis_method`. `DataRights.allow_external_llm`(기본 거짓). `DraftLink`·`StageTrace`·`ReviewSession`. `FORBIDDEN_FIELD_NAMES` 확장. `CritiqueFlag` 저장 타입(`origin: RULE \| AGENT1 \| HUMAN`, 확인 필드 없음)과 LLM 스키마 분리. 아키텍처 검사 D12와 D6 확장. 변경 없음: `CropProfile`, `ApprovalKind` 12종, `Artifact.created_by`·`AuditEvent.actor` 값 | 고정 | [명세 0.3.12] | `core/contracts.py`, `domain/governance.py`, `domain/target.py`, `domain/literature.py`, `domain/project.py`, `domain/decision.py`, `governance/approvals.py`, `governance/hold.py`, `governance/audit.py`, `core/config.py`, `core/artifacts.py`, `llm/schemas.py`, `tests/test_architecture.py` |
| v1.2(2026-12-10) | payload에서 v1.1 필드 6개 삭제(`FeasibilityAssessment.narrative_artifact_id`, `TargetAdjustmentProposal.narrative_artifact_id`, `Diagnosis.hypotheses_artifact_id`, `Diagnosis.interpretation_artifact_id`, `TreatmentProposal.rationale_artifact_id`, `ComparisonReport.critique_artifact_id`). 단계 결과와 초안은 `DraftLink`로 잇는다 | 잠정 | [명세 0.3 AG3, 0.3.9] | `domain/target.py`, `domain/diagnosis.py`, `domain/options.py`, `domain/decision.py` |
| v1.2(2026-12-10) | LLM 작업 14개 → 13개: Agent 2(현 에이전트3) `critique`·`draft_rationales` 폐지(`CritiqueDraft`·`RationaleDraft` 삭제), 에이전트1 `critique_evidence` 신설(출력 스키마 `Agent1FlagDraft`). `propose_factors`는 0차(S03)·n차(S13) 공통 `FactorProposal`(수치 필드 없음). 호출은 `LLM_SLOTS`의 17개 슬롯에서만 | M3a에서 고정 | [명세 0.3 AG1·AG3·AG4·AG5·AG9] | `llm/schemas.py`, `llm/prompts.py`, `agents/agent1_research.py`, `agents/agent2_analysis.py`(현 `agents/agent3_analysis.py`), `orchestrator/llm_slots.py` |
| v1.2(2026-12-10) | 새 필드 `TreatmentProposal.rationale_template`(AG5 결정론 설명)·`ComparisonReport.report_flags`(M3a). 새 domain 타입 `FactorCandidate`·`FactorAdoption`·`EvidenceGapReport`·`EvidenceInfluenceReport`·`ReviewSummary`·`Hypothesis`(M3a), `SlotDocument`·`QuantitySlot`·`VerdictSlot`(M3b). `FeedbackRouter.route(reevaluation) -> list[FeedbackRoute]`(처리 순서 정렬, `FeedbackRoute.status: PROCESSED \| SUPERSEDED \| DEFERRED`). `LLMClient.structured(effort=...)`(`effort_by_task`·`Provenance.slot_id`는 M0 고정 행으로 옮김) | 잠정 | [명세 0.3.12 M3a·M3b 잠정 계약] | `domain/*`, `domain/prediction.py`, `orchestrator/feedback.py`, `llm/client.py` |
| v1.3(2026-12-10) | 에이전트 이름 변경: Agent 2(현 에이전트3) → 에이전트3(작업 5개 그대로), Agent 1 → 에이전트1. 모듈 `agents/agent2_analysis.py` → `agents/agent3_analysis.py` | M3a에서 고정 | [명세 0.4 AG19] | `agents/agent3_analysis.py`, `orchestrator/llm_slots.py`, `tests/eval/` |
| v1.3(2026-12-10) | LLM 작업 13개 → 14개: 에이전트2 `decide_environment` 신설(슬롯 S18, 07 NEXT_ROUND 직전, 잠정 AG26), 출력 스키마 `EnvironmentDecisionDraft`·`ControlAdjustment`. 슬롯 17개 → 18개. 결함 20종 → 22종(`UNGROUNDED_SETPOINT`, `OUT_OF_RANGE_SETPOINT`) | 잠정(M3a) | [명세 0.4 AG21·AG22·AG26, 0.4.3, 0.4.6] | `llm/schemas.py`, `llm/prompts.py`, `llm/grounding.py`, `llm/mock_client.py`, `agents/agent2_decision.py`, `orchestrator/llm_slots.py`, `orchestrator/stage_graph.py`, `orchestrator/round_loop.py` |
| v1.3(2026-12-10) | 에이전트3 판단 형식 `JudgmentRecord` 신설(`InterpretationDraft`·`HypothesisDraft`에 들어감). 검증 규칙: POSITIVE·NEGATIVE는 결정론 효과 ID 필수, 반복 수 < `review.min_replicates`면 UNDETERMINED 강제 | 잠정(M3a) | [명세 0.4 AG25, 0.4.4] | `llm/schemas.py`, `llm/grounding.py`, `agents/agent3_analysis.py` |
| v1.3(2026-12-10) | `ExampleConfig` 새 예시값 키 `led.photoperiod_h`, `led.max_step_h`, `led.max_switches_per_day`, `led.dry_run`(기본 `True`), `review.min_replicates` | 고정 | [명세 0.4.6] | `core/config.py` |
| v1.3(2026-12-10) | 실제 작동 범위 변경: 연구실 LED ON/OFF만 실제 작동. 새 모듈 `control/led_guard.py`·`control/led_adapter.py`, 새 타입 `LedCommand`·`LedGuardResult`. `RealEquipmentAdapter`는 LED 밖 명령을 계속 거부. 승인 12종은 그대로(운영 조절은 OPERATION_EVENT, 처리 조건 수정안은 NEXT_ROUND 묶음) | 잠정(M5) | [명세 0.4 AG23·AG27, 0.4.5] | `control/led_guard.py`, `control/led_adapter.py`, `control/real_adapter.py`, `domain/decision.py`, `tests/test_architecture.py` |
| v1.4(2026-12-10) | M0 고정 계약 추가: 범용 답 레코드 `CriterionAnswer`, `ExperimentRecord`, `CropProfile.criteria_catalog_id`와 `CriteriaCatalog` 모델. v1.2의 `EvidenceCell` 확장(`record_id`·`study_key`·`medium`·`analysis_method`)을 대체한다. `study_key`는 `ExperimentRecord.publication_key`로 남는다. `ExampleConfig` 예시값 키 `evidence.factor_min_groups`·`evidence.gap_min_groups`(v1.2 출처 수 키의 새 이름, 세는 단위가 연구 그룹으로 바뀜)·`evidence.reference_chemotype` | 고정 | [명세 0.5 AG29~AG32, 0.5.4] | `domain/literature.py`, `domain/crop.py`, `core/config.py`, `knowledge/crops/`, `tests/fixtures/crops/` |
| v1.4(2026-12-10) | `SourceAck` 키를 실험·연구 그룹 단위로(`unit`, `unit_id`), `CritiqueFlag.flag`에 `CAUTION_COMPOUND` 추가 | 고정(잠정, M0에서 확정) | [명세 0.3.5·0.3.7, 0.5 AG32·AG35] | `domain/governance.py`, `domain/options.py` |
| v1.4(2026-12-10) | `ScreeningDraft`·`ExtractionDraft`를 답 레코드 목록으로 변경(포함·제외·등급 필드 없음). `EvidenceCell`은 규칙표 출력(실험 ID, 데이터 층, lnRR·분산, 방향), 새 타입 `EvidenceBundle`(잠정). 규칙표 엔진 `knowledge/criteria.py`(D12 대상), `knowledge/retractions.py`(Crossref), 결정론 비평 `CR-CAUTION`, 표시 3종 | 잠정(M3a) | [명세 0.5 AG28·AG33~AG35, 0.5.2] | `llm/schemas.py`, `llm/grounding.py`, `llm/mock_client.py`, `agents/agent1_research.py`, `knowledge/criteria.py`, `knowledge/retractions.py`, `stages/s01_goal.py`, `stages/s02_perceive.py`, `stages/s05_generate.py`, `stages/s06_compare.py`, `orchestrator/evidence_audit.py`, `tests/test_architecture.py` |

## 부록 B. 계수·설정·검증기 변경 기록

| 날짜 | 대상(`Coef`/`ExampleConfig`/검증기) | 이전 → 이후 | 이유(근거) | 영향 시나리오 |
|---|---|---|---|---|
| – | – | – | – | – |

## 부록 C. 계획서 v0.1 검토 반영 내역

| # | 검토 지적 (요약) | 반영 위치 |
|---|---|---|
| 1 | M3의 D가 문헌 파이프라인·SCREENING/EVIDENCE_TABLE 승인·모의 LLM 11작업에 의존하는데 M4에 배정됨 (차단) | 4.4 M3a(문헌 파이프라인, LLM 작업 전체 모의, 검증 파이프라인 전체), 4.6 M4 축소 |
| 2 | M2의 L1 시나리오가 승인된 실험 계획을 전제하는데 생성 기능이 M3에 있음 (차단) | 4.3 차수 부트스트랩(build_schedule·최소 compile_plan을 M2 실제 코드로) |
| 3 | D의 확정을 4차수 안에 달성하기 어려움 (차단) | 2장 #5, 4.2 판정 가능성 스파이크, 10장 #5, 8장 |
| 4 | C (3)은 L3 경로가 필요 | 4.9 C-L1(M2)/C-L3(M3a) 분할 |
| 5 | `demo/evaluate.py`·`sim_truth`가 M3에 있어 M2 판정 불가 | 4.2 sim_truth, 4.3 evaluate L1 판정부 |
| 6 | 측정 인공물 점검 6종·분석 단위 규칙·문헌 대조 미배정 | 4.4 M3a 02~04 |
| 7 | 스키마·프롬프트 소유가 M3·M4에 겹치고 "검증 기본"이 미정의 | 4.4 LLM 계약 고정(M3a), 4.6 M4는 Claude·결함·주입·한국어 보강만 |
| 8 | 시나리오 기준이 번호로 지정되지 않음 | 4.9 배정표, 각 마일스톤 완료 기준 |
| 9 | STATUS·README가 M6에 생성 | 4.1 M0 골격, 6장 매 게이트 갱신 |
| 10 | 효과 3 벤치마크를 선택으로 낮춤 | 1.2 #6 필수(시드 5), 4.8 |
| 11 | 지식 저장소·데이터 권리(F9) 미배정 | 4.7 M5 |
| 12 | GC-MS 지연 정책 3·4번 미배정 | 4.4 M3a |
| 13 | voc_gate·score_prediction이 M2에 필요 | 4.3 M2 |
| 14 | stages/common.py 미배정, M5 동시 수정 충돌 | 4.3·4.4·5장, 4.7 작업 순서 |
| 15 | M1 완료 기준에 뒤 시나리오가 기대는 시뮬레이터 성질이 없음 | 4.2 완료 기준 |
| 16 | ClaudeClient 응답 처리 테스트·대체 모델과 REAL_TESTED 판정 | 4.6, 1.2 #5, 7장 #1 |
| 17 | H11 재생성·F8·관능 불일치·EXPIRED·INJECTION_SUSPECT·VOC 일치도 미배정 | 4.3(H11·EXPIRED), 4.4(H11·관능·VOC 일치도), 4.6(주입), 4.7(F8) |
| 18 | `.gitignore`에 `.env`·`__pycache__/` 누락 | 4.1 |
| 19 | on_data_lock 호출 순서 미정, 대리 모델·후보 풀 공유 로직 소유 미정 | 3.2, 4.4, 5장 M3a ② |
| 20 | 포트에 수동 측정·생육 측정·기준 시료 경로 없음, NUTRIENT_DRIFT 기대 모델 없음 | 2장 #2, 4.1, 7장 #5·#6 |
| 21 | 성능 예산 비현실적(작기 약 70회, 후보 풀 결합 표본) | 6장 시간 예산, 7장 #3 |
| 22 | E-2·F-1·F-2 트리거가 자연스럽게 생기지 않을 수 있음, 다중 시드 범위 | 4.7 트리거 설계, 7장 #4, 1.2 #7 |
| 23 | 계수 조정 시점과 범위 | 2장 #8, 부록 B, 게이트 재실행 |
| 24 | 병렬 분할의 파일·인터페이스 충돌(M0·M1·M2·M4·M5) | 5장 분할표 재작성, 선행 계약 커밋 |
| 25 | 서버 측 대체 기본 켬이 명세와 충돌 | 명세 v1.0.1 수정, 7장 #1 |
| 26 | 난수·ID 설계를 M0에서 고정해야 G 기준이 성립 | 2장 #3, 4.1 |
| 27 | 실제 API 완료 기준이 검증기 완화 압력을 만듦 | 1.2 #5, 4.6 |
| 28 | 벤치마크 빠른 모드 정의·회수 계산 오류 | 7장 #2 |
| 29 | "화면 데이터" 판정 대상 미정의 | 1.1, 7장 #7 |
| 30 | M0에서 모든 모델을 고정하면 변경이 잦음, M3 과대 | 2장 #1(고정/잠정), M3a·M3b 분할 |
