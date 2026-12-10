# 구현 계획서: 허브 생장 가이드 연구실 자동화 8단계 의사결정 AI (herb-guide-lab)

## 0. 문서 정보

| 항목 | 내용 |
|---|---|
| 기준 문서 | `docs/ARCHITECTURE.md` v1.1 (이하 [명세]). v1.1 변경의 단일 기준은 [명세 0.1](컨셉 전환)과 [명세 0.2](보완 결정 B1~B21)이다. 이 계획서와 0.2가 다르면 0.2를 따른다. 원천 문서는 `docs/source/` 4개(01~03과 `04_컨셉_전환.md`·그림. 04가 01의 위탁 연구 전제보다 우선한다) |
| 계획서 버전 | **v0.3** (2026-12-10). v1.1 컨셉 전환(허브 생장 가이드 연구실 자동화, [명세 0.1])을 반영했다. v0.2(2026-12-09)는 v0.1 초안을 독립 검토자 2명(명세 대비 누락 / 실행 가능성)이 검토했고, 지적 33건(겹치는 것을 합쳐 30항목)을 반영했다(부록 C) |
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
2. 시나리오 A~F와 I가 모의 모드에서 [명세 10장] 합격 기준을 **번호별로 모두** 자동 판정으로 통과한다(4.9절 배정표).
3. 처리 동결 속성 테스트: 기본 50개 일정에서 불변식 위반 0건. `slow` 500개는 1회 실행해 결과를 STATUS에 적는다.
4. 아키텍처 정적 검사(D1~D11)와 작물 일반성 테스트(`HERB-X`, 4.4)가 통과한다.
5. 실제 Claude API(`claude-opus-5-5`)로 LLM 작업 14개(`draft_guide_text` 포함)를 각 1회 호출한다. 판정 기준은 (a) 스키마 통과, (b) 검증 파이프라인 실행 결과(유지·제거 문장, 통과 여부) 기록, (c) 검증 실패 시 H10 경로 동작이다. 대체 모델 없이 `claude-opus-5-5`가 답한 작업만 `REAL_TESTED(claude-opus-5-5)`로 적는다.
6. 효과 3 벤치마크(검증할 가설)를 실행하고, 유리·불리한 결과를 모두 STATUS에 적는다. 기본은 시드 5개, `slow`는 [명세 11.6]의 시드 20개다.
7. 잡음에 따라 결과가 달라지는 합격 기준(B, C(2), D, E-2, F-1, F-2)은 다중 시드 통과율을 재서 STATUS에 적는다.
8. `docs/STATUS.md`에 구성 요소별 상태, 모의/실제 검증 구분, 알려진 한계가 적혀 있다.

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
| 6 | **결정론 먼저, Claude는 나중에.** 14개 LLM 작업은 M3에서 모의 클라이언트와 전체 검증 파이프라인으로 먼저 동작시키고, Claude 클라이언트는 M4에서 같은 인터페이스로 붙인다 | LLM은 근거 달린 초안만 만들고 판정·실행에 관여하지 않으므로, 클라이언트를 바꿔도 결정 경로는 그대로다 [명세 P8] |
| 7 | **시뮬레이터 격리.** `virtual_farm`은 별도 패키지이고 `herb_ai`가 import하면 테스트가 실패한다. 정답 기록(`sim_truth`)은 `demo/evaluate.py`만 읽는다 | 정답이 AI 쪽으로 새면 검증이 무의미해진다 [명세 P12] |
| 8 | **예시값과 계수는 한곳에, 바꾸면 기록.** 임계값은 `ExampleConfig`, 시뮬레이터 계수는 `virtual_farm/params.py`에만 둔다. 계수는 (a) 공용 물리·센서 계수와 (b) 작물 프로파일·정답 변형별 작물·향 반응 계수로 나누고, 시나리오는 (b)만 바꾼다. 바꿀 때마다 부록 B에 이유와 영향 시나리오를 적는다 | 확정되지 않은 값이 코드 곳곳에 숨거나, 시나리오를 통과시키려고 계수를 몰래 맞추는 일을 막는다 [명세 12장] |
| 9 | **실패의 기본값은 MAINTAIN.** 모든 단계 끝에서 보류 규칙(H01~H14)을 평가하고, 예외 경로는 현 프로토콜 유지로 수렴시킨다 | [명세 5.4~5.5] |
| 10 | **마일스톤 게이트.** 구현 → 통합 → 적대적 검토(명세 일치·버그) → 수정 → **지금까지의 모든 시나리오 재실행** → STATUS 갱신 → 커밋·푸시 | 다음 마일스톤이 결함 위에 쌓이지 않고, 계수·계약 변경이 앞 시나리오를 깨뜨리면 바로 드러난다 |
| 11 | **작물은 데이터로.** 작물은 `CropProfile`(`knowledge/crops/<crop_id>.json`)로 받고, `herb_ai/`에 작물명·성분명 상수를 두지 않는다. 정적 검사 D11은 M0 첫 커밋부터, 합성 작물 `HERB-X`로 L3를 돌리는 작물 일반성 테스트는 M3a부터 게이트에 넣는다 | 첫 대상(스위트바질) 전용 가정이 코드에 숨으면 다른 허브로 넓힐 때 전체를 다시 고쳐야 한다. 문자열 검사만으로는 성분 개수·단계 이름·작기 일수 같은 가정을 잡지 못하므로 실행 검사를 같이 둔다 [명세 0.1 C6] |
| 12 | **가이드 생성·농장 맞춤은 L3와 분리된 결정론 모듈.** `guide/variants.py`(`build_guide`)와 `guide/adapt.py`(`adapt_guide`)는 승인된 산출물(확정 결과·처리 성적표·대리 모델)과 시설 정의만 입력으로 받는다. 같은 작물 프로파일·목표 버전의 승인된 가이드가 있으면 새 농장 요청은 L3 차수 없이 `adapt_guide`만 실행한다(가이드 재사용 경로, 새 작기 0건) | 한 번의 연구실 실험 결과를 여러 농장에 재사용하는 것이 연구실 자동화의 핵심 가치다. 맞춤이 L3 루프에 묶이면 농장마다 실험을 다시 돌려야 한다 [명세 0.1 C11] |

---

## 3. 8단계가 코드 어디서 어떻게 돌아가는가

### 3.1 단계 × 루프 지도

사용자가 정한 8단계는 `herb_ai/stages/s01_goal.py` ~ `s08_reevaluate.py` 8개 파일이다. 같은 단계가 루프마다 다른 함수로 구현되고, 오케스트레이터(`orchestrator/`)가 루프별로 단계를 연결한다. 단계 모듈끼리는 서로 import하지 않고, 공유 로직은 `stages/common.py`에 둔다.

| 단계 | L1 연구실 시험 시설 작기 내 운영 (사건이 생길 때) | L3 연구실 자율 실험 (차수 경계) | 판단 방법 | LLM 역할 (초안만) | 확정 주체 | 검증 시나리오 |
|---|---|---|---|---|---|---|
| **01 목표 확인** | `operation_reference`: 승인된 실험 계획의 구획별 설정값·대역·안전 한계 로드 | `build_target`·`build_objective`·`assess_feasibility`·`compute_round_budget`: 목표 향(핵심 성분·허용 범위), 단일 목적 + 확률 제약, 케모타입 실현 가능성, 차수 상한. n차는 목표 버전 확인·조정 | 규칙 R-F1~R-F3, 탐색 공간 = LAB 범위 ∩ 근거 범위(± 여유) ∩ 가이드 대상 농장 범위 | Agent 1: 핵심 성분 후보, 실현 가능성 서술, 목표 조정안 | 연구원(TARGET) | D, E |
| **02 현재 상태 인식** | `ingest_tick`·`operation_snapshot`: 이중 센서·수동 측정·적용/승인 설정값·이벤트 | 0차: 문헌 선별·추출 → 근거 표, `baseline_snapshot`(기준 시료 GC-MS·품종 기준 프로파일). n차: `round_snapshot`(잠금된 수확·GC-MS·전력·관능 + L1 품질 표시) | 결정론 수집·단위·품질 검사, 성분명 사전 정규화, 인용 대조 | Agent 1: 선별·추출 / Agent 2: 미등록 성분명 매핑 | 연구원(SCREENING·EVIDENCE_TABLE·DATA_LOCK) | A, B, D, E |
| **03 상태 평가** | `OperationAssessor.update`: 대역+지속+히스테리시스 → 이탈, 잔차 EWMA/CUSUM → 악화, 이중 센서 불일치 → 센서 의심 | 0차: `assess_gap`(기준 프로파일 ↔ 목표). n차: `score_treatments`·`assess_progress`(실측 판정 + 모델 제약 확률) | SPC, CLR/Aitchison 거리, GP 제약 확률 | – | 결정론 | A, B, C, D |
| **04 원인 추론** | `diagnose_incident`: 진단 트리(설정 드리프트 / 1차·2차 센서 고장 / 장비 고장 / 양액 드리프트 / 공용 설비 / 미상) | 0차: `attribute_gap`. n차: `check_measurement_artifacts`(6종) → 분석 단위 규칙(EC는 탱크 그룹 split-plot, 방 요인은 식별 불가 판정) → 블록 OLS·정확 순열검정(Holm/BH) → 성분 기여 → 문헌 대조 | 결정 트리, 통계 검정 | Agent 2: 기전 가설·해석문(인과 표현은 실험 근거가 있을 때만) | 연구원(INTERPRETATION) | B, C, D, F, H |
| **05 대응 방안 생성** | `operation_candidates`: 닫힌 플레이북 11종(MAINTAIN 항상 포함). 처리 변경은 메뉴에 없음 | 0차: maximin LHS + 앵커. n차: GP 3개 → 결합 실현 확률 × 제약 EI → kriging believer, 슬롯(앵커·현 최적 재현·이용·탐색) + 메타 옵션(확정·목표 조정 등) | 플레이북 규칙, 베이지안 최적화 | Agent 1: 새 요인 제안 / Agent 2: 후보별 근거 설명 | 결정론 | B, C, D |
| **06 비교·검증** | 가드레일(G-SAFE·G-PROT·G-COMP 등) → 위험 등급 R0~R4 → 보류 규칙. 모든 후보 차단 시 1회 재생성 후 H11 | 가드레일·예측·제약 확률·비용·부작용·설계 타당성(반복·교락·검정력) → 사전식 순위 | 결정론 규칙, 몬테카를로 검정력 | Agent 2: 비평 플래그(순위 변경 불가) | 결정론 | C, D, H |
| **07 결정·실행** | `decide_operation`: R0 기록 / R1 자동 복구(조건 7개) / R2 연구원 승인 후 실행. 실행 전 원장에 예측 등록 | `decide_round_conditions`·`compile_plan`·`register_round_predictions`: 다음 차수 처리 → 실험 계획(배치·스케줄·해시) → 예측 등록 → 적용. 확정이면 `finalize_recipe` → `build_guide`(목적별 변형) → GUIDE_RELEASE → `adapt_guide`(농장 맞춤) → FARM_ADAPTATION → 내보내기 → FIELD_PLAN → L4 | `Executor`가 승인·해시·원장·어댑터를 확인한 뒤에만 `ControlAdapter` 호출. 가이드 생성·농장 맞춤은 결정론 규칙 [명세 0.1] | Agent 1: 계획서 근거 문장 / Agent 2: 보고서 초안·농장주용 가이드 설명문 초안 | 연구원(OPERATION_EVENT·NEXT_ROUND·DESIGN·GUIDE_RELEASE·FARM_ADAPTATION) | A-2, B, D, I |
| **08 결과 관찰·재평가** | `reevaluate_operation`: `check_at`에 복귀 확인, 실패 시 03 재진입, 3회 실패 시 자동 복구 잠금 | `reevaluate_round`·`stop_rule`: 원장 예측 채점(z, 포함률), VOC 일치도 → SURPRISE면 04 재추론, 측정 문제면 02 보정, 실현 불가면 01 목표 조정, 충족이면 확정 | 원장 기반 채점, 정지 규칙 | – | 결정론 + 연구원 | A-2, B, D, E, F |

**"실행"의 해석** [명세 13.9 #17]: (a) L1에서 제어기의 적용 설정값이 승인값과 달라졌을 때의 복구, (b) 차수 경계에서 승인된 실험 계획(제어 대상·조절량·시점 = 변수·수준·생육 단계 스케줄)을 적용, (c) 승인된 농장 맞춤판(`FarmAdaptation`)을 농장 제어기용 설정 파일로 내보내고 농장 시뮬레이터 프리셋(`FARM-A`, `FARM-B`)으로 현장 검증. 실제 장비로 가는 경로는 없다(연구실 재배 챔버·농장 모두. `RealEquipmentAdapter`는 항상 거부).

### 3.2 L3 루프의 실제 호출 순서 (고정)

08은 이번 차수 데이터(02·03의 산출물)를 채점해야 하고, 그 결과가 다음 차수의 01·05에 들어간다. 그래서 L3의 호출 순서는 단계 번호와 다르다. 대리 모델 적합은 오케스트레이터가 한 번 호출하고 결과를 여러 단계에 넘긴다(D9: 단계끼리 import 금지).

| 진입점 | 호출 순서 | 단계 사이에 넘기는 객체 |
|---|---|---|
| `RoundLoop.run_round0()` (REQUIREMENTS 승인 후) | 02(문헌 선별·추출 → SCREENING·EVIDENCE_TABLE 승인, 기준 시료) → 03(`assess_gap`) → 04(`attribute_gap`) → 01(목표·목적·실현 가능성 → TARGET 승인) → 05(LHS + 앵커, 문헌 사전 모델 예측) → 06 → 07(NEXT_ROUND·DESIGN 승인 → `prior_only` 예측 등록 → 1차 작기 시작) | `EvidenceCell` 목록, `BaselineSnapshot`, `GapAssessment`, `GoalPackage`, `CandidateSet`, `ComparisonReport` |
| `RoundLoop.on_data_lock(lock_id)` (DATA_LOCK 승인 후) | 02(`round_snapshot`) → [오케스트레이터: `fit_surrogates` + 후보 풀] → 03(`score_treatments`) → 08(원장 채점·VOC 일치도·`stop_rule`) → [되먹임 분기: F3 → 04 재추론, F4 → 02 보정·잠금 개정, F5 → 01 목표 조정 또는 07 확정] → 01(목표 버전 확인) → 04(효과·해석) → 05 → 06 → 07 | `RoundSnapshot`, `SurrogateBundle`, 후보 풀(점별 평균·분산), `TreatmentScorecard`, `Reevaluation`, `Diagnosis`, `CandidateSet`, `ComparisonReport` |
| `RoundLoop.resume(approval_id)` | 승인 결정이 난 지점의 다음 단계부터 재개 | 승인된 `Artifact` |
| 확정 이후 (NEXT_ROUND에서 FINALIZE 승인 후 `resume`) | 07(`finalize_recipe`: 확정 처리의 단계별 설정값) → [`guide.build_guide`: 목적별 변형(주 목적 = 확정 결과)·적용 범위·`FarmerRule`·현장 검증 절차] → Agent 2 `draft_report`(연구 보고서)·`draft_guide_text`(농장주용 설명문) → GUIDE_RELEASE 승인 → [`guide.adapt_guide`: 대상 농장마다 맞춤판, H14 판정] → FARM_ADAPTATION 승인 → 내보내기(`ExportOnlyAdapter`, 농장 제어기용 설정 파일) → FIELD_PLAN 승인 → L4. `READY_FOR_FIELD_VALIDATION` 맞춤판만 FIELD_PLAN으로 가고, `NEEDS_LAB_CONFIRMATION`·`HELD`(H14)는 연구실 확인 차수 제안으로 간다 | `GrowthGuide`(`GuideVariant`, `ValidityDomain`), 보고서 묶음, `FarmAdaptation`, 내보내기 파일 |
| 가이드 재사용 경로 (REQUIREMENTS 승인 시 같은 작물 프로파일·목표 버전의 승인된 가이드가 있을 때) | [`guide.adapt_guide`] → FARM_ADAPTATION 승인 → 내보내기 → FIELD_PLAN 승인 → L4. L3 차수를 돌리지 않는다(새 작기 0건) [명세 0.1 C11] | 승인된 `GrowthGuide`, `FarmAdaptation` |

---

## 4. 마일스톤

규모는 테스트를 포함한 대략적인 추정이다.

| 마일스톤 | 핵심 결과 | 돌릴 수 있게 되는 것 | 규모(추정) |
|---|---|---|---|
| M0 기반 계약 | core·ports·domain(작물 프로파일·가이드 계약 포함)·store·governance, STATUS·README 골격 | 단위 테스트, 아키텍처 검사(D1~D11) | 파일 ~34, ~4k줄 |
| M1 가상 재배 시설 | virtual_farm 전체(LAB·농장 프리셋, 바질 V0~V3·`HERB-X` 정답) + 어댑터 + `sim_truth` + 판정 가능성 스파이크 | 50일 작기 시뮬레이션, D·E·F 달성 가능성 수치 | 파일 ~14, ~2.8k줄 |
| M2 L1 운영 루프 | 연구실 시험 시설 작기 내 8단계 + Executor + 차수 부트스트랩 + L1 평가기 | **시나리오 A·B·C-L1**, 처리 동결 속성 테스트 | 파일 ~18, ~3.5k줄 |
| M3a L3 사이클 (0차 → 2차) | 통계·향 거리·GP/BO·설계 + 모의 LLM 14작업 + 검증 파이프라인 + 문헌 파이프라인 | **0차 → 1차 → 2차 사이클**, **C-L3**, 작물 일반성 테스트(`HERB-X`) | 파일 ~26, ~5k줄 |
| M3b L3 완주 | 정지 규칙·확정·생장 가이드(목적별 변형)·농장 맞춤·보고서·내보내기 | **시나리오 D**(0차 → 4차 → 확정 → GUIDE_RELEASE), **시나리오 I**(가이드 생성·농장 맞춤·재사용) | 파일 ~9, ~2k줄 |
| M4 Claude 연결 | Claude 클라이언트·결함 주입·주입 대응·실제 API 검증 | **시나리오 E-1**, 실제 API 14작업 | 파일 ~6, ~1.5k줄 |
| M5 되먹임·현장 검증 | 잠금 개정·STALE·재추론·목표 조정·L4(`FarmAdaptation` 기반)·지식 저장소 | **시나리오 E-2·F**, D의 현장 검증 완주 | 파일 ~8, ~2k줄 |
| M6 벤치마크·마무리 | 효과 3 벤치마크·다중 시드 통과율·선택 시나리오·문서 | 벤치마크 보고, G·H(선택), 최종 STATUS | 파일 ~8, ~1.5k줄 |

### 4.1 M0. 기반 계약

- **범위:** `pyproject.toml`, `.gitignore`(`runs/`, `.env`, `__pycache__/`), `herb_ai/core/*`(values, units, ids, evidence, artifacts, contracts, config, errors), `herb_ai/ports.py`, `herb_ai/domain/*`(15개 파일 + [명세 0.1] 신규 자료구조. 파일 배치는 [명세 8.1]을 따른다), `knowledge/crops/<crop_id>.json`(작물 프로파일 데이터: 스위트바질, `HERB-X`)과 로더(M2 차수 부트스트랩이 생육 단계를 쓴다), `herb_ai/store/*`(repository, ledger, datalock), `herb_ai/governance/*`(audit, approvals, hold, risk, guardrails), `tests/test_architecture.py`, `docs/STATUS.md` 골격([명세 11.5] 형식), `README.md` 최소판(테스트 명령, 현재 상태).
- **핵심 내용:**
  - `Quantity` 7종 값 구분과 `derive()`의 최약 근거 승계 규칙, 근거 ID 필수, VOC 측정 조건 필수 [명세 6.1].
  - 재현성 계약: 정규 JSON 해시(`core`에 하나), 용도별 난수 스트림 팩토리, 접두별 ID 카운터, 결정 해시 정의(2장 #3).
  - 포트 추적 결과 반영: `FacilityDataSource.manual_readings`, `growth_measurements`, `LabService`의 기준 시료·품종 기준 프로파일·QC 이력 제공, `CultivationOps`의 INSPECT 작업 → 수동 측정 회신 규칙(2장 #2).
  - `Artifact[T]` 상태 기계와 내용 해시(승인 후 내용이 바뀌면 승인 무효) [명세 5.2, 6.7]. 승인 만료(EXPIRED → MAINTAIN).
  - 예측 원장(재등록·수정 시 `LedgerImmutable`, `overdue`), 데이터 잠금(개정 시 의존 산출물 STALE), 감사 로그(append-only JSONL) [명세 6.8, 8.2].
  - 가드레일 16종, 위험 등급 R0~R4(R1 조건 7개), 보류 H01~H14(H14 가이드 외삽), 승인 12종(`GUIDE_RELEASE`, `FARM_ADAPTATION` 포함. `FIELD_PLAN`의 선행 조건은 `FARM_ADAPTATION`), 승인 서비스와 모의 연구원 [명세 5장, 0.1 C9·C12].
  - v1.1 계약 [명세 0.1]: `FacilitySpec.role ∈ {LAB, FARM}`(LAB 1개 필수, FARM 0개 이상, 대표 농장 사양 프리셋은 `is_class_preset=True`), `CropProfile`·`StageDef`, `AnchorSpec{source: FARM_CURRENT | STANDARD_PRACTICE}`, `GuideScope`, `EquipmentRequirement`(`ConstructionSuggestion` 대체), `SearchDimension.lab_range`·`farm_range`, `GrowthGuide`·`GuideVariant`·`ValidityDomain`·`FarmerRule`·`FieldValidationProtocol`, `AdaptationChange`·`FarmAdaptation`. `REQUIREMENTS` 승인 묶음은 가이드 요청 등록(작물 프로파일, 요청 유형, LAB·FARM 시설, 앵커, 데이터 권리)이다.
  - 아키텍처 검사 D11: `herb_ai/` 코드에 작물 고유 문자열(작물명·성분명 상수)이 없다 [명세 0.1 C6].
  - L1 경로 domain(facility, experiment, observations, state의 L1 부분, assessment·diagnosis·options·decision의 L1 부분, governance)과 `CropProfile`·`StageDef`(L1 스케줄이 생육 단계를 쓴다)는 고정, 나머지(앵커·가이드·맞춤판 모델 포함)는 잠정(2장 #1).
- **완료 기준:** 값·단위·해시·난수 스트림 독립성·원장·잠금·승인 상태 기계(수정 승인 재검증·만료·해시 변경 시 무효)·보류 코드별 발동·가드레일 규칙별 통과/차단 단위 테스트 통과. 작물 프로파일 JSON 2개(스위트바질, `HERB-X`)가 `CropProfile` 검증을 통과. AST 검사(D1~D11)가 M0 첫 커밋부터 통과. STATUS에 M0 구성 요소 행 기록.

### 4.2 M1. 가상 재배 시설 (연구실 시험 시설·농장 프리셋)

- **범위:** `virtual_farm/`(params, truth, facility_presets, climate, nutrient, controller, crop, sensors, lab, energy, faults, farm, adapter), `sim_truth` 기록 형식, `demo/spikes/feasibility_spike.py`.
- **선행 작업(메인 세션):** `farm.py`의 상태 배열 계약(방·선반·탱크·식물 배열의 이름·단위·갱신 순서)과 `params.py`의 구획(공용 물리·센서 / 작물 프로파일·정답 변형별 작물·향)을 먼저 커밋한 뒤 구현 에이전트를 시작한다.
- **핵심 내용:** 방 단위 기후(공조 PI), 탱크 그룹 양액(증발 농축·자동 도징 유무), 기존 제어기(적용 설정값 보관), 작물 생장, 향 성분 8종(정답 V0~V3, 원적색 시트랄·스트레스 정유↑ 생장↓ 방향), 센서 잡음·드리프트·고장, 수동 측정(주 1회 + INSPECT 회신), GC-MS 실험실, 관능 패널, 에너지 계량, 고장 주입 [명세 9장]. 모든 계수는 `Coef(값, 단위, 출처 또는 ASSUMED)`.
  - **작물 프로파일별 정답:** 작물·향 반응 정답 계수는 시나리오가 지정한 작물 프로파일 ID로 고른다. 스위트바질은 V0~V3, 합성 작물 `HERB-X`는 모델 구조는 같고 계수만 다른 가상 허브 정답 1개(ASSUMED)다 [명세 0.1 C6]. `HERB-X` 작물 프로파일은 성분 후보 풀 일부·단계 일수·작기 일수를 바질과 다르게 둔다(예시. 일반성 테스트가 이 차이를 잡아야 한다).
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

- **범위:** `analytics/basic.py`, `analytics/spc.py`, `analytics/nutrient_expectation.py`(신규: 증발·흡수 기대 범위, NUTRIENT_DRIFT 판정용), `analytics/voc.py`의 `voc_gate`, `analytics/calibration.py`의 `score_prediction`, `stages/common.py`, `stages/*`의 L1 함수, `stages/s07_decide.py`의 `build_schedule`·최소 `compile_plan`, `control/*`(executor, export_adapter, real_adapter), `orchestrator/operation_loop.py`, `demo/scenarios.py`·`demo/run_demo.py`·`demo/evaluate.py`의 L1 판정부.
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

- **범위:** `analytics/`(aroma, stats, design, gp, surrogate, acquisition, calibration 나머지, energy, voc의 `voc_agreement`), `stages/common.py` 확장(encode/decode, constraint_specs, round_adjust, 학습 데이터 구성, 후보 풀), `knowledge/`(literature_seed, compounds, citation), `llm/`(client, mock_client, schemas 14개, prompts, grounding 6단계 전체), `agents/`(14개 작업, 모의 클라이언트로 동작. `draft_guide_text`는 스키마·프롬프트만 여기서 고정하고 호출은 M3b), `stages/*`의 L3 함수(0차 + n차 01~08 중 확정 제외), `orchestrator/`(round_loop, feedback, project), `demo/evaluate.py`의 L3 판정부.
- **핵심 내용:**
  - **오프라인 문헌 파이프라인:** `literature_seed` → 모의 `screen`·`extract` → `verify_quote`·`CitationVerifier` → PRISMA 건수 → SCREENING·EVIDENCE_TABLE 승인(TARGET의 선행 조건). 합성 근거(`LIT-SYNTH`)는 항상 SYNTHETIC으로 표시.
  - **LLM 계약 고정:** 14개 작업 스키마(`draft_guide_text` 포함), `FORBIDDEN_FIELD_NAMES` 검사, `SYSTEM_PROMPTS`·`render_input`, `validate_draft` 6단계(스키마 → 근거 ID → 인용 대조 → 수치 접지 → 인과 등급 → 필수 절·제거율)를 모의 출력에도 똑같이 적용한다.
  - 01: 목표 향·단일 목적(기본 = 목표 향 근접 min 향 거리 + 확률 제약 2개, [명세 0.2 B21]. 전력·수량·이익은 추가 변형)·실현 가능성(R-F1~R-F3, H07)·차수 상한. 0차 예측용 **문헌 사전 모델**(소유: `stages/s05_generate.py`).
  - 01 v1.1 [명세 0.1 C4·C5·C8]: 0차 탐색 공간 = LAB 범위(`lab_range`) ∩ 근거 범위(± 여유) ∩ 가이드 대상 농장 범위(`farm_range`. 맞춤 가이드는 그 농장, 표준 가이드는 대표 농장 사양 프리셋). LAB만 조절할 수 있는 변수(원적색 등)는 탐색하되 `EquipmentRequirement`를 만든다. 앵커는 `AnchorSpec`(맞춤: 농장 현행 설정값 USER_INPUT, 표준: 관행 기준 조건 LITERATURE/ASSUMED·근거 ID 필수·H01 대상). 주 목적 기본값 `AROMA_DISTANCE` 최소([명세 0.2 B21])와 추가 변형 템플릿 3종(`KWH_PER_KG`·`YIELD_FW_PER_PLANT`·`PROFIT_PER_PLANT`)과 이익 목적 검증기(판매 단가·전기 요금이 USER_INPUT일 때만 허용, ASSUMED면 목적 거부·참고값 표시. 7장 #10).
  - 02~04: GC-MS 적재·성분명 정규화·QC 보정, L1 품질 표시 → `RoundSnapshot`(F6), 처리별 성적표, `check_measurement_artifacts` 6종(QC_BATCH_CONFOUND, SAMPLE_SWAP, IS_RECOVERY, POSITION_EFFECT, EVENT_OVERLAP, LOD_SENSITIVITY), 분석 단위 규칙(EC = 탱크 그룹 split-plot, 방 요인 NOT_IDENTIFIABLE + H06), 블록 OLS·정확 순열검정·Holm/BH, 성분 기여, 문헌 대조, INTERPRETATION 승인에서 제외 확정.
  - 05~06: 0차 maximin LHS + 앵커, n차 GP 3개(수량·log 향 거리·log 강도). 후보 풀(4,096 + 국소 512)의 실현 확률·cEI는 **점별 사후 평균·분산**에서 계산하고, 결합 표본은 같은 점의 지표 사이에서만 뽑는다(4,608×4,608 공분산 분해를 피한다). kriging believer 배치, 슬롯 배분, 설계 타당성(반복·블록·교락·검정력 MC), 모든 후보 차단 시 재생성 1회 후 H11.
  - 07~08: `compile_plan` 확장(배치 무작위화·측정·시료 계획·사전 등록·비용), 예측 원장 등록·채점, VOC 일치도(매 차수), 관능 불일치 → 지표 재검토 플래그.
  - **GC-MS 지연 정책 1~4 전부:** 회신 전 승인 불가 예비 초안, 21일 초과 시 선택지 (a) 대기 (b) 엇갈림 일정 (c) 향 미반영 착수, (c)는 사유 필수·향 지표 예측 미등록(`prior_only`), 관측 기한 초과 예측의 overdue 경보.
  - GC-MS 대기 기간은 작물 없이 시간을 건너뛰는 fast-forward로 처리한다.
- **완료 기준:**
  - 0차 → 1차 → 2차 사이클이 모의 모드로 돌고, 매 차수 앵커 포함·실행 전 원장 예측 존재·VOC 미사용(D (1)~(3) 중 2차까지 해당 부분).
  - C-L3 = C (3): 1차 잠금 후 방 2 EVENT_OVERLAP → 사전 등록 제외 규칙 판정 → 포함/제외 민감도 → 해석문에 견고성 문구.
  - 통합 테스트: "EC 효과의 자유도 = 탱크 그룹 수 기준", GCMS_DELAY 25일 → 선택지 생성·사유 없는 (c) 승인 거부·overdue 경보 1건, 모든 후보 차단 → 재생성 → H11.
  - GP·획득·통계·설계 단위 테스트(무잡음 보간, 결합 확률 ≤ 개별 최소, `condition_on` = 재적합, 정확 순열 p 손계산 대조, maximin 최소 거리, 검정력 MC ↔ 해석적 근사).
  - 모의 출력이 검증 파이프라인을 통과하고, 금지 필드 스키마 검사가 import 시점에 통과.
  - 탐색 공간·앵커·목적 단위 테스트: 표준/맞춤 요청별 탐색 공간 교집합, LAB 전용 변수 → `EquipmentRequirement`, 근거 ID 없는 `STANDARD_PRACTICE` 앵커 → H01, 단가·요금이 ASSUMED인 `PROFIT_PER_PLANT` 목적 → 거부.
  - **작물 일반성 테스트(`HERB-X`):** 같은 코드로 `HERB-X` 작물 프로파일과 시뮬레이터 정답을 써서 0차 → 1차 → 2차를 모의 모드로 돌린다. 성분 후보 풀·생육 단계·작기 일수가 프로파일에서 오고, 바질 전용 분기 없이 같은 계약을 통과해야 한다. **M3a에 두는 이유:** 작물 고유 가정이 가장 많이 들어가는 곳(성분 사전·향 거리·문헌 근거·단계 스케줄·GP 입력)이 M3a에서 처음 다 이어지고, 여기서 잡지 않으면 M3b~M5가 그 가정 위에 쌓인다. M5의 지식 저장소는 작물 프로파일 키 검색만 더하므로 이 테스트를 다시 돌리는 것으로 충분하다(게이트 재실행).

### 4.5 M3b. L3 완주 (확정·생장 가이드·농장 맞춤)

- **범위:** `stages/s08_reevaluate.py`의 `stop_rule`, `stages/s07_decide.py`의 `finalize_recipe`, `guide/`(`variants.py`의 `build_guide`, `adapt.py`의 `adapt_guide`), 보고서·`draft_guide_text` 모의 호출·내보내기(`ExportOnlyAdapter`, 농장 제어기용 설정 파일), GUIDE_RELEASE·FARM_ADAPTATION 승인, H14, 가이드 재사용 경로, 화면 8·9·10 데이터.
- **핵심 내용:** 정지 규칙(확정 = 현 최적이 서로 다른 2개 차수에서 MEETS + 모델 p_feasible ≥ 0.8 + 최대 cEI < 현 최적 2% + 관능 확인. 예시값), 주 목적 변형(`MEASURED_CONFIRMED`)의 단계별 설정값(`stage_recipe`)은 실측 확인된 처리의 설정값 그대로, 기대 범위(GP 80% 구간 ESTIMATED + 실측 반복 범위 DERIVED), 보고서의 합성 근거 목록 필수 절, 농장 제어기용 JSON·CSV 내보내기.
  - **가이드 생성(`build_guide`, 결정론)** [명세 0.1 가이드 생성 규칙]: 다른 목적 변형은 같은 목표 버전의 실측 처리 중 그 목적이 가장 좋고 실측·모델 제약을 모두 충족한 처리를 고른다(`MEASURED_TREATMENT`). 신뢰 영역 안 모델 최적점이 δ(예시 5%) 이상 좋을 때만 `MODEL_ESTIMATED` 변형을 붙이고 "연구실 확인 권장"을 표시한다. 신뢰 영역 밖 점은 만들지 않는다. 이익 목적 변형은 단가·요금 USER_INPUT일 때만 만든다. `ValidityDomain`(실측 탐색 범위·연구실 고정 조건·목표 버전·측정 기준·잠금 ID·모델 버전), `FarmerRule`(L1 진단 트리·플레이북에서 템플릿, LLM 미사용), `FieldValidationProtocol`을 채운다.
  - **농장 맞춤(`adapt_guide`, 결정론)** [명세 0.1 농장 맞춤 규칙]: 농장 `VariableSpec` 범위 자르기·해상도 반올림, 조절 불가 변수 → 농장 기본값 + `EquipmentRequirement`, 연구실 고정 조건 불일치 기록, 같은 대리 모델로 재예측, 판정 3분기(`READY_FOR_FIELD_VALIDATION` / `NEEDS_LAB_CONFIRMATION` / `HELD`=H14).
  - **`draft_guide_text`(모의):** 모든 수치를 `GrowthGuide`/`FarmAdaptation` 페이로드에 접지하고, "예시·추정·현장 검증 필요" 표시가 빠지면 검증 실패(H10). `draft_report`는 연구 보고서만 쓴다.
- **완료 기준:** 시나리오 D 합격 기준 (1)~(5)가 0차 → 4차 → 확정(또는 10장 결정 #5에 따른 경로) → GUIDE_RELEASE까지 통과. 시나리오 I 합격 기준 (1)~(6) 통과(4.9). 판정 가능성 스파이크의 예측과 실제 루프 결과를 비교해 STATUS에 적는다.

### 4.6 M4. Claude 연결과 결함 주입

- **범위:** `llm/claude_client.py`, `llm/mock_client.py`의 `FaultyMockClient`, `llm/grounding.py`의 한국어 수치 표현 보강·`INJECTION_SUSPECT` 감사 기록, `tests/live_api/`.
- **핵심 내용:**
  - 호출: `client.beta.messages.parse(model="claude-opus-5-5", ..., output_format=<스키마>, output_config={"effort": ...}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")`. 응답 모델·대체 실행 여부를 provenance에 기록하고, 대체 모델이 답한 초안은 화면 데이터에 표시한다(7장 #1).
  - Claude 호출 실패·검증 실패 시 모의로 몰래 바꾸지 않고 H10(초안 없이 결정론 결과만 제시).
  - 결함 9종(날조 근거 ID, 틀린 인용, 수치 불일치, 인과 과장, 금지 필드, 스키마 파손, refusal, 타임아웃, 주입 지시 반영)이 모두 검증기 또는 H10으로 잡힘.
- **완료 기준:**
  - 시나리오 E-1 = E (1)·(3): 케모타입 DIFFICULT → 설계 승인 차단·작기 실행 0건, 날조 인용이 어떤 승인 산출물에도 없음.
  - `ClaudeClient` 가짜 응답 단위 테스트: refusal, max_tokens, 스키마 오류 1회 재요청, 대체 블록·`usage.iterations` 처리.
  - 실제 API 14작업(`draft_guide_text` 포함): 1.2 #5 기준. 재시도는 작업당 최대 2회. 검증기 규칙을 바꾸면 부록 B에 기록한다.

### 4.7 M5. 되먹임 경로, 현장 검증, 지식 저장소

- **범위:** `stages/s04_diagnose.py`·`s08_reevaluate.py`의 재추론·되먹임, `store/datalock.py` 개정 흐름, `orchestrator/feedback.py`, `orchestrator/field_loop.py`(승인된 `FarmAdaptation`으로 농장 1작기), `stages/*`의 L4 함수, `propose_target_adjustment`, `knowledge/store.py`(F9 쓰기·작물 프로파일 키·데이터 출처 필터·유사 프로젝트 검색).
- **핵심 내용:**
  - SURPRISE 재추론 고정 순서(데이터 품질 → 사건 → 모델 → 문헌), QC 보정 → 잠금 개정(v2) → STALE 전파 → 02부터 재실행 → 재채점.
  - 목표 버전 변경 시 과거 차수 성적 재계산·"비교 단절" 표시, 실현 불가 2차수 연속 → 목표 조정 권고.
  - L4: 승인된 `FarmAdaptation`으로 농장 프리셋(`FARM-A`) 1작기. 현장 검증 수용 기준(`FieldValidationProtocol.acceptance`, 농장주와 합의한 USER_INPUT)과 맞춤판 기대 범위를 기준으로 체계적 편향 탐지, 오프셋 보정 후 재확인, 오프셋으로 보정되지 않는 편향 → 보정 실험 제안(F8).
  - DELIVERED 전이 시 검증된 추출값·결과·보정 이력을 작물 프로파일 키로 지식 저장소에 저장(F9). 데이터 출처 필터: 연구실 실험 데이터는 프로젝트 간 재사용 기본 허용(ASM), 농장주 제공 데이터(기준 시료·시설 정보·현장 검증 데이터)는 동의 범위 안에서만 쓴다(ASM) [명세 0.1 C11].
  - **시나리오 트리거 설계:** E-2(실현 확률 최댓값을 외삽 거리 ≤ 0.3인 후보로 한정할지 결정, 3차 작기 포함), F-1(배치 크기·도착 순 분할로 처리 편중 배치 생성, 모의 연구원의 "첫 잠금 QC 보정 미적용" 정책), F-2(문헌 사전 평균 사용, 1차 설계의 광주기 축 범위). 결정은 판정 가능성 스파이크 결과를 근거로 하고 7장·부록 B에 기록한다.
- **완료 기준:** 시나리오 E-2 = E (2)·(4), F-1·F-2 = F (1)~(4), D (6). 통합 테스트: 농장주 제공 데이터의 동의 허용/불허 프로젝트 2개 + 연구실 실험 데이터 → 유사 프로젝트·재사용 셀 검색이 연구실 데이터와 동의 허용분만 반환하고 0차 01 입력에도 그것만 들어감. 다른 작물 프로파일 키의 셀은 반환하지 않음.
- **작업 순서:** ① s04·s08·datalock·feedback(재추론·개정) → ② field_loop과 s01·s02·s03·s05·s06·s07의 L4 함수 → ③ s04·s08의 L4 함수(①이 끝난 뒤) → ④ 지식 저장소. 같은 파일을 동시에 고치지 않는다.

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
| E | (2) E-2 강행 사유 감사·3차수 이내 목표 조정 권고, (4) 이전 예측 구버전 목표로 채점·비교 단절 표시 | M5 |
| F | (1) F-1 측정 보정이 모델 변경보다 먼저·STALE·재채점, (2) F-2 해석문 인과 동사 검증, (3) F-2 다음 배치 광주기 정답 방향, (4) 보정 상태 화면 데이터 표시·구간 비자동 확대 | M5 |
| I | (1)~(6) 전부. 기준 문장은 [명세 10장 시나리오 I]를 따른다(가이드 변형 규칙·신뢰 영역 밖 변형 0건, 농장 맞춤 변경 기록·`EquipmentRequirement`, 맞춤판 판정과 H14, FARM_ADAPTATION 전 FIELD_PLAN 0건, 가이드 재사용 시 새 작기 0건, 농장주용 설명문 수치 접지·표시) | M3b |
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
| M0 | ① core(해시·난수·ID 포함) → ② 아키텍처 테스트 골격(D1~D11) → ③ domain(작물 프로파일·가이드·맞춤판 계약 포함) + ports(포트 추적 반영) + 작물 프로파일 데이터(스위트바질·`HERB-X`) → ④ store ∥ ⑤ governance → ⑥ STATUS·README 골격 |
| M1 | [메인: 상태 배열·params 구획 커밋] → ① params(작물·향, 작물 프로파일별)·truth(바질 V0~V3·`HERB-X`)·crop ∥ ② params(물리·센서)·climate·nutrient·controller·sensors·faults → ③ lab·energy·farm·adapter·프리셋(`LAB`·`FARM-A`·`FARM-B`·`FARM-CLASS-CONTAINER`)·sim_truth → ④ 판정 가능성 스파이크 |
| M2 | ① analytics(basic·spc·nutrient_expectation·voc_gate·score_prediction) + common.py + s01·s02·s03 L1 ∥ ② s07 build_schedule·최소 compile_plan → ③ s04·s05·s06 L1 + 플레이북 → ④ control + s07·s08 L1 + operation_loop → ⑤ demo(scenarios·run_demo·evaluate L1)·시나리오 A·B·C-L1·속성 테스트 |
| M3a | ① analytics(aroma·stats·design·calibration·energy·voc_agreement) ∥ ② analytics(gp·surrogate·acquisition) + common.py 확장 → ③ knowledge + llm(schemas·prompts·mock·grounding) → ④ agents(14작업) + 문헌 파이프라인 ∥ ⑤ stages L3 01~04(탐색 공간·앵커·목적 템플릿 포함) → ⑥ stages L3 05~08(확정 제외) → ⑦ round_loop·feedback·project·evaluate L3·C-L3 → ⑧ 작물 일반성 테스트(`HERB-X`) |
| M3b | ① stop_rule·finalize_recipe ∥ ② guide/(`variants.py`: `build_guide`·`FarmerRule` 템플릿, `adapt.py`: `adapt_guide`·H14 판정) → ③ 보고서·`draft_guide_text` 모의·내보내기·GUIDE_RELEASE·FARM_ADAPTATION·가이드 재사용 경로 → ④ 시나리오 D 완주 ∥ 시나리오 I |
| M4 | ① claude_client(스키마·프롬프트는 M3a에서 고정됨) ∥ ② FaultyMock·주입 대응 → ③ 시나리오 E-1 → ④ live_api |
| M5 | ① s04·s08·datalock·feedback → ② field_loop(`FarmAdaptation` 기반) + L4 함수(s01~s03, s05~s07) → ③ s04·s08 L4 함수 → ④ 지식 저장소(작물 프로파일 키·데이터 출처 필터) → ⑤ 시나리오 E-2·F·D(6) |
| M6 | ① baselines·벤치마크 ∥ ② 다중 시드 측정 → ③ 선택 시나리오 G·H → ④ 문서·최종 검토 |

**계약 변경 규칙.** M0 이후 고정 계약(`core`·`ports`·L1 경로 `domain`)을 바꾸면 부록 A에 이유와 영향 파일을 적고, 영향받는 테스트를 모두 다시 돌린다. 잠정 계약(L3·L4 `domain`)의 변경도 부록 A에 한 줄로 남긴다.

---

## 6. 테스트·검증 전략

| 계층 | 방법 | 기본 실행 |
|---|---|---|
| 단위 | 순수 함수·모델 규칙. 통계·GP는 손계산·해석해·합성 데이터와 대조 | 예 |
| 아키텍처 | AST로 import 방향·금지 호출·실행 경로·작물 고유 문자열(D1~D11) 검사 | 예 |
| 통합 | 단계 연결, 승인 재개, 원장, 잠금 개정, Executor 거부 경로, LLM 실패 → H10 | 예 |
| 속성 | 무작위 고장 일정(numpy 시드)으로 처리 동결 불변식 5개 검사 | 50개 예 / 500개 `slow` |
| 시나리오 | 4.9 배정표의 기준을 코드로 판정(`demo/evaluate.py`가 `sim_truth`·화면 데이터와 대조) | 예 |
| 벤치마크 | 효과 3 가설 | 시드 5 예 / 시드 20 `slow` |
| 실제 API | 14작업 1회씩, 키 있을 때만 | `-m live_api` |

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
| 7 | 관제 UI 12화면 [03] | 화면은 만들지 않는다. 화면별 데이터 묶음 `runs/<run_id>/screens/<번호>.json`을 정의하고, F (4)·G 같은 "화면 데이터" 기준은 이 파일로 판정한다 | 사용자 요청의 중심은 AI 아키텍처다. 화면은 다음 단계 후보다 |
| 8 | pandas | 쓰지 않는다(설치돼 있어도, AST 검사) | 명세 D10 |
| 9 | 설치 | `pip install` 없이 저장소 루트에서 `python -m demo.run_demo`, `python -m pytest`로 실행. `pyproject.toml`은 선택 설치용 | 현재 환경에 numpy·pydantic·anthropic·pytest가 있다 |
| 10 | 이익 목적 `PROFIT_PER_PLANT` [명세 0.1 C8] | 새 GP를 추가하지 않는다. `KWH_PER_KG`처럼 수량 GP 예측과 결정론 전력 모델(`analytics/energy.py`)에서 파생해 계산한다. 판매 단가·전기 요금이 USER_INPUT일 때만 목적으로 허용하고, ASSUMED면 각 변형에 참고값(ASSUMED 표시)으로만 붙인다 | GP 3개 구조[명세 4.5]와 대리 모델 계약을 바꾸지 않는다. 가격 근거가 약한 값이 최적화 방향을 정하지 않게 한다 |
| 11 | 내보내기 시점 [명세 0.2 B1] | GUIDE_RELEASE 묶음은 가이드 JSON + 연구 보고서 + 가이드 설명문이고, 농장 제어기용 설정 파일은 FARM_ADAPTATION 승인 후 맞춤판(`adapted_recipe`)으로만 쓴다 | 농장 제어기가 읽는 파일은 그 농장의 범위·해상도에 맞춰야 하고, 맞춤판 승인 전에 농장용 파일이 나가면 안 된다. 명세 0.2 B1로 확정 |

---

## 8. 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 시나리오 D가 4차수 안에 확정에 이르지 못함(유지율 95% CI 반폭 약 21% 추정) | D 합격 불가, 계수 억지 맞춤 | M1 판정 가능성 스파이크로 먼저 확인 → 10장 결정 #5. 바꾼 예시값은 부록 B에 기록 |
| E-2·F-1·F-2 트리거가 자연스럽게 생기지 않음 | 시나리오가 의도한 경로를 타지 않음 | M5 트리거 설계(4.7), 스파이크로 사전 확인 |
| 명세 규모가 크다(약 100개 파일, LLM 작업 14개, 시나리오 9개) | 일정 지연, 마지막에 통합 실패 | 마일스톤별 수직 슬라이스와 게이트, M3를 a·b로 분할, 선택 범위 분리 |
| 계수 조정이 앞 시나리오를 깨뜨림 | 회귀 | 계수 두 구획 분리, 부록 B 기록, 게이트마다 전체 시나리오 재실행 |
| 성능 | 테스트가 수십 분 | 6장 대응, 마일스톤마다 실측 |
| 한국어 문장 수치 접지 오탐 | 정상 초안이 VALIDATION_FAILED | M3a에서 한국어 단위·범위 표현 테스트 모음, M4에서 실제 출력으로 보강. 실제 API 완료 기준은 "통과"가 아니라 "실행·기록·H10 동작"(1.2 #5) |
| 계약 변경 파급 | 병렬 작업 충돌 | 고정/잠정 두 등급, 부록 A 기록, 선행 계약 커밋 후 병렬 시작 |
| 실제 API 비용·실패 | 비용, 네트워크 오류 | 실제 호출은 `live_api`(14회 + 재시도)와 선택적 Claude 모드 시나리오 실행으로 한정. 추정 비용 수 달러 이내 |
| 가이드 변형의 `MODEL_ESTIMATED` 남용(실측되지 않은 모델 최적점이 가이드 설정값으로 나감) | 농장주가 검증되지 않은 조건을 실측 결과로 오인 | 신뢰 영역 밖 점은 변형으로 만들지 않고(가이드 생성 규칙 2), `MODEL_ESTIMATED`에는 "연구실 확인 권장" 필수, 맞춤판은 신뢰 영역 밖이면 H14. 단위 테스트로 신뢰 영역 밖 변형 0건과 표시 누락 시 `draft_guide_text` 검증 실패를 확인(4.5) |
| 농장 프리셋이 시나리오 I에 맞춰 조작됨 | I 합격이 설계가 아니라 프리셋 덕분 | 프리셋(`LAB`·`FARM-A`·`FARM-B`·`FARM-CLASS-CONTAINER`)은 M1 게이트에서 고정하고, 맞춤 판정 분기는 M1 스파이크 (7)로 미리 확인. 이후 변경은 부록 B에 이유·영향 시나리오를 적고 게이트마다 전체 시나리오 재실행 |
| 첫 작물(스위트바질) 전용 가정이 코드에 숨음(성분 수·단계 이름·작기 일수) | 다른 허브로 넓힐 때 전면 수정 | D11 정적 검사(M0부터) + `HERB-X` 작물 일반성 테스트(M3a부터) + 게이트 재실행(2장 #11) |
| 가이드 재사용 경로가 다른 목표·작물의 가이드를 재사용 | 근거 없는 맞춤판이 농장주에게 감 | 재사용 조건을 작물 프로파일 ID·목표 ID·목표 버전 일치로 결정론 검사하고, 불일치면 L3 새 프로젝트로 보낸다. 맞춤판은 원 가이드의 `ValidityDomain`으로 H14를 판정한다 |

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
| 8 | 연구실 장비 제어 [명세 0.1 기본 해석] | 연구실 실제 장비(재배 챔버)도 제어하지 않는다. 데모의 실행 대상은 가상 연구실 시설뿐 |
| 9 | 가이드 프로젝트 동시 수 [명세 0.1 기본 해석] | 데모는 연구실 구획을 한 가이드 프로젝트가 쓴다. 여러 프로젝트의 구획 동시 배정은 다음 단계(구획 소유 검사는 유지) |
| 10 | 이익 최대 목적의 허용 조건 [명세 0.1 C8] | 판매 단가·전기 요금이 농장주 입력(USER_INPUT)일 때만 목적으로 허용. ASSUMED 단가면 각 변형에 참고값으로만 표시(7장 #10) |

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
| 2026-12-10 | LLM 작업 13개 → 14개(`draft_guide_text` 신설) | M3a에서 고정 | [명세 0.1 C10] | `llm/schemas.py`, `llm/prompts.py`, `agents/agent2_analysis.py` |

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
