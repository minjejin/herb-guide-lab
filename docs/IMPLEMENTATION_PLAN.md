# 구현 계획서: 8단계 의사결정 AI (basil-decision-ai v0.1)

## 0. 문서 정보

| 항목 | 내용 |
|---|---|
| 기준 문서 | `docs/ARCHITECTURE.md` v1.0 (이하 [명세]). 원천 문서는 `docs/source/` 3개 |
| 작성 기준일 | 2026-12-09 |
| 상태 | **계획(구현 전).** 이 문서의 어떤 기능도 아직 구현되지 않았다 |
| 범위 | `basil-decision-ai/` 아래 새 코드만 다룬다. 저장소의 이전 프로젝트는 참고하지 않는다 |
| 상태 표기 | `NOT_STARTED` → `IMPLEMENTED`(코드만 있음) → `MOCK_TESTED`(모의 모드 테스트 통과) → `REAL_TESTED`(실제 Claude API 검증). 코드를 썼다는 이유만으로 완료라고 하지 않는다 |

---

## 1. 무엇을, 어디까지 만드는가

### 1.1 최종 산출물

| 산출물 | 내용 | 위치 |
|---|---|---|
| 의사결정 AI | 8단계 사이클을 L1(작기 내 운영)·L3(차수 연구)·L4(현장 검증) 루프로 구현한 Python 패키지 | `basil_ai/` |
| 가상 수직농장 | 기후·양액·작물·향·센서·실험실·고장을 흉내 내는 시뮬레이터. 숨은 정답 V0~V3 | `virtual_farm/` |
| 데모 실행기 | 시나리오 A~F(필수)·G·H(선택)를 한 명령으로 돌리고 결과를 `runs/`에 남김 | `demo/` |
| 테스트 | 단위·아키텍처·통합·처리 동결 속성·시나리오·실제 API | `tests/` |
| 문서 | README(실행법), STATUS(구현·검증 상태), 실행별 보고서·감사 로그 | `README.md`, `docs/STATUS.md`, `runs/<run_id>/` |

### 1.2 완료 정의 (v0.1)

1. `python -m pytest -q`가 통과한다(기본: 모의 모드, 고정 시드, `slow`·`live_api` 제외).
2. 시나리오 A~F가 모의 모드에서 [명세 10장]의 합격 기준을 자동 판정으로 통과한다.
3. 처리 동결 속성 테스트(무작위 고장 일정 50개)에서 불변식 위반이 0건이다.
4. 아키텍처 정적 검사(D1~D10: import 금지, 실행 경로 제한, `eval`·`exec` 금지)가 통과한다.
5. LLM 작업 13개가 실제 Claude API(`claude-opus-5-5`)로 각 1회 스키마·검증 파이프라인을 통과한다(`REAL_TESTED`).
6. `docs/STATUS.md`에 구성 요소별 상태와 모의/실제 검증 구분, 알려진 한계가 적혀 있다.

선택(v0.1 이후로 미뤄도 되는 것): 시나리오 G·H, 효과 3 벤치마크, 대규모(500개) 속성 테스트, 관제 UI 화면.

---

## 2. 구현 전략

| # | 방침 | 이유 |
|---|---|---|
| 1 | **계약 먼저.** `core`(값·단위·ID·근거·산출물·단계 계약·설정·오류), `domain`(pydantic 모델), `ports`(Protocol)를 M0에서 고정한 뒤 나머지를 병렬로 만든다 | [명세 8장]이 약 100개 파일이다. 계약이 흔들리면 병렬 작업이 서로 깨진다 |
| 2 | **마일스톤마다 돌아가는 수직 슬라이스.** [명세 13.6]의 계층 순서를 따르되, 각 마일스톤 끝에 실제로 돌릴 수 있는 시나리오가 하나 이상 생기게 자른다 | 계층만 쌓으면 마지막에야 통합 문제가 드러난다 |
| 3 | **결정론 먼저, LLM은 나중에 끼운다.** 모든 단계는 `MockLLMClient`로 끝까지 돌게 만들고, Claude 클라이언트는 M4에서 같은 인터페이스로 붙인다 | LLM은 근거 달린 초안만 만들고 판정·실행에 관여하지 않으므로, 클라이언트를 바꿔도 결정 경로는 그대로다 [명세 P8] |
| 4 | **시뮬레이터 격리.** `virtual_farm`은 별도 패키지이고 `basil_ai`가 import하면 테스트가 실패한다 | 정답이 AI 쪽으로 새면 검증이 무의미해진다 [명세 P12] |
| 5 | **예시값은 한곳에.** 모든 임계값·계수는 `ExampleConfig`와 `virtual_farm/params.py`의 `Coef`에만 두고 `is_example`/`ASSUMED`를 붙인다 | 확정되지 않은 값이 코드 곳곳에 숨지 않게 한다 [명세 12장] |
| 6 | **실패의 기본값은 MAINTAIN.** 모든 단계 끝에서 보류 규칙(H01~H13)을 평가하고, 예외 경로는 현 프로토콜 유지로 수렴시킨다 | [명세 5.4~5.5] |
| 7 | **마일스톤마다 검토 후 커밋.** 구현 → 통합 → 적대적 검토(명세 일치·버그) → 수정 → 테스트 → 커밋·푸시 | 다음 마일스톤이 결함 위에 쌓이지 않게 한다 |

---

## 3. 8단계가 코드 어디서 어떻게 돌아가는가

사용자가 정한 8단계는 `basil_ai/stages/s01_goal.py` ~ `s08_reevaluate.py` 8개 파일이다. 같은 단계가 루프마다 다른 함수로 구현되고, 오케스트레이터(`orchestrator/`)가 루프별로 단계를 연결한다.

| 단계 | L1 작기 내 운영 (사건이 생길 때) | L3 차수 연구 (차수 경계) | 판단 방법 | LLM 역할 (초안만) | 확정 주체 | 검증 시나리오 |
|---|---|---|---|---|---|---|
| **01 목표 확인** | `operation_reference`: 승인된 실험 계획의 구획별 설정값·대역·안전 한계 로드 | `build_target`·`build_objective`·`assess_feasibility`·`compute_round_budget`: 목표 향(핵심 성분·허용 범위)·단일 목적 + 확률 제약·케모타입 실현 가능성·차수 상한 | 규칙 R-F1~R-F3, 탐색 공간 = 고객 범위 ∩ 시험 범위 ∩ 근거 범위 | Agent 1: 핵심 성분 후보, 실현 가능성 서술, 목표 조정안 서술 | 연구원(TARGET 승인) | D, E |
| **02 현재 상태 인식** | `ingest_tick`·`operation_snapshot`: 이중 센서·적용/승인 설정값·이벤트 스냅샷 | `round_snapshot`: 잠금된 수확·GC-MS(QC 보정)·전력·관능 데이터 | 결정론 수집·단위 확인·품질 검사, 성분명 사전 정규화 | Agent 2: 미등록 성분명 매핑 제안 | 연구원(DATA_LOCK 승인) | A, B, D |
| **03 상태 평가** | `OperationAssessor.update`: 대역+지속+히스테리시스 → 이탈, 잔차 EWMA/CUSUM → 악화, 이중 센서 불일치 → 센서 의심 | `score_treatments`·`assess_progress`: 처리별 성적표(향 거리·수량 유지율·kWh/kg, 실측 판정 + 모델 제약 확률) | SPC, CLR/Aitchison 거리, GP 제약 확률 | – | 결정론 | A, B, C, D |
| **04 원인 추론** | `diagnose_incident`: 진단 트리(설정 드리프트/센서 고장/장비 고장/양액 드리프트/공용 설비/미상) | `estimate_effects`·`compound_drivers`·`rediagnose_surprise`: 측정 인공물 우선 점검 → 블록 OLS·정확 순열검정(Holm/BH) → 성분 기여 | 결정 트리, 통계 검정 | Agent 2: 기전 가설·해석문(인과 표현은 실험 근거가 있을 때만) | 연구원(INTERPRETATION 승인) | B, C, F |
| **05 대응 방안 생성** | `operation_candidates`: 닫힌 플레이북 11종(MAINTAIN 항상 포함). 처리 변경은 메뉴에 없음 | `initial_design`(0차 maximin LHS + 앵커)·`round_candidates`(GP 3개 + 제약 EI + kriging believer, 앵커·현 최적 재현 슬롯) + 메타 옵션(확정·목표 조정 등) | 플레이북 규칙, 베이지안 최적화 | Agent 1: 새 요인 제안 / Agent 2: 후보별 근거 설명 | 결정론 | B, C, D |
| **06 비교·검증** | 가드레일(G-SAFE·G-PROT·G-COMP 등) → 위험 등급 R0~R4 → 보류 규칙 | `evaluate_candidate`·`validate_design`: 가드레일·예측·제약 확률·비용·부작용·설계 타당성(반복·교락·검정력) → 사전식 순위 | 결정론 규칙, 몬테카를로 검정력 | Agent 2: 비평 플래그(순위 변경 불가) | 결정론 | C, D, H |
| **07 결정·실행** | `decide_operation`: R0 기록 / R1 자동 복구(조건 7개) / R2 연구원 승인 후 실행. 실행 전 예측을 원장에 등록 | `decide_round_conditions`·`compile_plan`·`register_round_predictions`: 다음 차수 처리 → 실험 계획(배치·스케줄) → 예측 등록 → 적용. 확정이면 `finalize_recipe` → 내보내기 | `Executor`가 승인·해시·원장·어댑터를 확인한 뒤에만 `ControlAdapter` 호출 | Agent 1: 계획서 근거 문장 / Agent 2: 보고서 초안 | 연구원(OPERATION_EVENT·NEXT_ROUND·DESIGN·REPORT 승인) | A-2, B, D |
| **08 결과 관찰·재평가** | `reevaluate_operation`: `check_at`에 복귀 확인, 실패 시 03 재진입, 3회 실패 시 자동 복구 잠금 | `reevaluate_round`·`stop_rule`: 원장 예측 채점(z, 포함률) → SURPRISE면 04 재추론, 측정 문제면 02 보정, 실현 불가면 01 목표 조정, 충족이면 확정 | 원장 기반 채점, 정지 규칙 | – | 결정론 + 연구원 | A-2, B, E, F |

**"실행"의 해석** [명세 13.9 #17]: (a) L1에서 제어기의 적용 설정값이 승인값과 달라졌을 때의 복구, (b) 차수 경계에서 승인된 실험 계획(제어 대상·조절량·시점 = 변수·수준·생육 단계 스케줄)을 적용, (c) 확정 레시피를 고객 제어기용 파일로 내보내고 고객 시설 시뮬레이터로 현장 검증. 실제 장비로 가는 경로는 없다(`RealEquipmentAdapter`는 항상 거부).

---

## 4. 마일스톤

규모는 테스트를 포함한 대략적인 추정이다.

| 마일스톤 | 핵심 결과 | 돌릴 수 있게 되는 것 | 규모(추정) |
|---|---|---|---|
| M0 기반 계약 | core·domain·ports·store·governance | 단위 테스트, 아키텍처 검사 | 파일 ~30, ~3.5k줄 |
| M1 가상 수직농장 | virtual_farm 전체 + 어댑터 | 50일 작기 시뮬레이션 | 파일 ~13, ~2.5k줄 |
| M2 L1 운영 루프 | 작기 내 8단계(사건 구동) + Executor | **시나리오 A·B·C**, 처리 동결 속성 테스트 | 파일 ~15, ~3k줄 |
| M3 L3 차수 루프 | 통계·향 거리·GP/BO·설계·원장 채점 + 모의 에이전트 | **시나리오 D**(0차 → 4차 → 확정 → 보고서) | 파일 ~25, ~4.5k줄 |
| M4 LLM 에이전트 | Claude 클라이언트·검증 파이프라인·결함 주입·문헌 파이프라인 | **시나리오 E-1**, 실제 API 13개 작업 | 파일 ~12, ~2.5k줄 |
| M5 되먹임·현장 검증 | 데이터 잠금 개정·STALE·재추론·목표 조정·L4 | **시나리오 E-2·F**, D의 현장 검증까지 완주 | 파일 ~8, ~2k줄 |
| M6 마무리 | 선택 시나리오·벤치마크·문서·최종 검토 | G·H, 효과 3 벤치마크(선택), STATUS | 파일 ~8, ~1.5k줄 |

### M0. 기반 계약

- **범위:** `pyproject.toml`, `.gitignore`(`runs/`), `basil_ai/core/*`(values, units, ids, evidence, artifacts, contracts, config, errors), `basil_ai/domain/*`(15개 모델 파일), `basil_ai/ports.py`, `basil_ai/store/*`(repository, ledger, datalock), `basil_ai/governance/*`(audit, approvals, hold, risk, guardrails), `tests/test_architecture.py`.
- **핵심 내용:**
  - `Quantity` 7종 값 구분과 `derive()`의 최약 근거 승계 규칙, 근거 ID 필수, VOC 측정 조건 필수 [명세 6.1].
  - `Artifact[T]` 상태 기계와 내용 해시(승인 후 내용이 바뀌면 승인 무효) [명세 5.2, 6.7].
  - 예측 원장(재등록·수정 시 `LedgerImmutable`), 데이터 잠금(개정 시 의존 산출물 STALE), 감사 로그(append-only JSONL) [명세 6.8, 8.2].
  - 가드레일 G-* 16종, 위험 등급 R0~R4(R1 조건 7개), 보류 H01~H13, 승인 서비스와 모의 연구원 [명세 5장].
- **완료 기준:** 값·단위·원장·잠금·승인 상태 기계·보류 코드별 발동·가드레일 규칙별 통과/차단 단위 테스트 통과. AST 검사(D1~D10)가 빈 패키지 상태부터 통과.

### M1. 가상 수직농장

- **범위:** `virtual_farm/`(params, truth, facility_presets, climate, nutrient, controller, crop, sensors, lab, energy, faults, farm, adapter).
- **핵심 내용:** 방 단위 기후(공조 PI), 탱크 그룹 양액(증발 농축·자동 도징 유무), 기존 제어기(적용 설정값 보관), 작물 생장, 향 성분 8종(정답 V0~V3, 원적색 시트랄·스트레스 정유↑ 생장↓ 방향 반영), 센서 잡음·드리프트·고장, GC-MS 실험실(회신 지연·배치 편향·동의어·미등록 이름), 관능 패널, 에너지 계량, 고장 주입 [명세 9장]. 모든 계수는 `Coef(값, 단위, 출처 또는 ASSUMED)`.
- **완료 기준:** 탱크 물·양분 수지, 제어기 추종, 센서 잡음 통계, 정답 변형별 성질(V2 도달 불가, V3 반대 방향) 테스트 통과. 50일 작기(7,200 step)가 수 초 안에 끝남. `basil_ai`가 `virtual_farm`을 import하지 않음(D1).

### M2. L1 운영 루프 (작기 내 8단계)

- **범위:** `analytics/basic.py`, `analytics/spc.py`, `stages/*`의 L1 함수, `control/*`(executor, export_adapter, real_adapter), `orchestrator/operation_loop.py`, `demo/scenarios.py`·`demo/run_demo.py`의 L1 부분.
- **핵심 내용:**
  - 03: 대역+지속+히스테리시스, 잔차 EWMA/CUSUM, stuck·spike·이중 센서 불일치 마스크.
  - 04: 진단 트리(같은 증상 → 다른 원인 구분).
  - 05~07: 닫힌 플레이북 11종, R1 자동 복구는 SETPOINT_DRIFT일 때만, 실행 전 원장 예측 등록, readback 불일치 시 원자적 롤백.
  - L1-D 일일 점검(경보·품질 표시만).
- **완료 기준:**
  - 시나리오 A(정상 유지 + A-2 설정 드리프트 자동 복구), B(EC 증발 농축 vs 1차 센서 드리프트 구분), C(공조 고장 + 주입된 보상·처리 변경 명령 R4 차단) 합격.
  - 통합 테스트 "같은 증상, 다른 원인"(방 온도 +3 °C를 설정 드리프트·센서 고착·공조 고장으로 각각 주입 → 조치가 서로 다름).
  - 처리 동결 속성 테스트(고장 일정 50개, 불변식 5개) 위반 0건.

### M3. L3 차수 루프 (결정론 + 모의 에이전트)

- **범위:** `analytics/`(aroma, stats, design, gp, surrogate, acquisition, calibration, energy, voc), `knowledge/`(literature_seed, compounds, citation, store), `stages/*`의 L3 함수, `llm/`(client, mock_client, schemas, prompts, grounding 기본), `agents/`(모의 클라이언트로 동작), `orchestrator/`(round_loop, feedback, project), `demo/evaluate.py`.
- **핵심 내용:**
  - 01: 목표 향(TargetSpec)·단일 목적(ObjectiveSpec, 기본 min kWh/kg + 확률 제약 3개)·실현 가능성 판정·차수 상한.
  - 02~04: GC-MS 적재·성분명 정규화·QC 보정, 처리별 성적표, 블록 OLS·정확 순열검정·Holm/BH, 성분 기여.
  - 05~06: 0차 maximin LHS + 앵커, n차 GP 3개(수량·log 향 거리·log 강도) → 결합 실현 확률 × 제약 EI → kriging believer 배치, 슬롯(앵커·현 최적 재현·이용·탐색), 설계 타당성(반복·블록·교락·검정력 MC).
  - 07~08: 실험 계획 컴파일(배치 무작위화·생육 단계 스케줄·해시), 예측 원장 등록·채점, 정지 규칙(확정은 서로 다른 2개 차수 실측 충족 + 관능 확인), 레시피·보고서·내보내기 파일.
  - GC-MS 지연 정책(회신 전에는 승인 불가 예비 초안만).
- **완료 기준:** 시나리오 D가 0차 → 1~4차 → FINALIZE → REPORT까지 모의 모드로 완주하고 합격 기준 (1)~(5) 통과. GP·획득·통계 단위 테스트(무잡음 보간, 결합 확률 ≤ 개별 최소, 정확 순열 p 손계산 대조 등) 통과.

### M4. LLM 에이전트와 검증 파이프라인

- **범위:** `llm/claude_client.py`, `llm/grounding.py`(전체), `llm/mock_client.py`의 `FaultyMockClient`, `agents/agent1_research.py`·`agent2_analysis.py`의 13개 작업 전체, 문헌 파이프라인(선별·추출·PRISMA·인용 대조), `tests/live_api/`.
- **핵심 내용:**
  - 출력 검증 순서: 스키마(금지 필드 `extra="forbid"`) → 근거 ID 실재 → 인용 원문 대조 → 문장 속 수치 접지 → 인과 표현 등급 [명세 7.6].
  - 결함 9종(날조 근거 ID, 틀린 인용, 수치 불일치, 인과 과장, 금지 필드, 스키마 파손, refusal, 타임아웃, 주입 지시 반영)이 모두 검증기 또는 H10으로 잡힘.
  - Claude 호출 실패 시 모의로 몰래 바꾸지 않고 H10(초안 없이 결정론 결과만 제시).
- **완료 기준:** 시나리오 E-1(케모타입 DIFFICULT → 설계 승인 차단, 날조 인용 제거) 합격. 결함 주입 테스트 통과. 실제 API로 13개 작업 각 1회 통과 → `REAL_TESTED` 기록.

### M5. 되먹임 경로와 현장 검증

- **범위:** `stages/s08_reevaluate.py`·`s04_diagnose.py`의 재추론·되먹임, `store/datalock.py`의 개정 흐름, `orchestrator/field_loop.py`, `stages/*`의 L4 함수, 목표 조정(`propose_target_adjustment`).
- **핵심 내용:** SURPRISE 재추론 고정 순서(데이터 품질 → 사건 → 모델 → 문헌), GC-MS 배치 편향 보정 → 잠금 개정(v2) → STALE 전파 → 02부터 재실행 → 재채점, 실현 불가 2차수 연속 → 목표 조정 권고, 고객 시설 1작기 현장 검증과 오프셋 보정.
- **완료 기준:** 시나리오 F-1(측정 보정이 모델 변경보다 먼저), F-2(문헌과 반대 반응 → 다음 배치 방향 전환), E-2(강행 → 목표 조정 권고 3차수 이내), D 합격 기준 (6)(현장 편향 탐지·오프셋 후 재확인) 통과.

### M6. 선택 범위와 마무리

- **범위:** 시나리오 G(BME688 오도)·H(방 단위 요인 교락), `demo/baselines.py`·효과 3 벤치마크(`slow`), 대규모 속성 테스트(`slow`), `README.md`, `docs/STATUS.md`, 최종 적대적 검토.
- **완료 기준:** G: VOC를 넣든 빼든 결정 해시 동일. H: 온도 효과가 실험 근거로 보고되지 않음. 벤치마크 결과는 기준선보다 나쁜 변형도 그대로 보고.

---

## 5. 실행 방식 (작업 분할)

각 마일스톤은 워크플로 하나로 돌린다. 한 번에 에이전트 2개가 동시에 일하고, 마일스톤당 에이전트는 6~8개 안팎이다.

```text
[구현] 파일 묶음별 구현 에이전트 (서로 다른 파일만 수정)
   ↓
[통합] 메인 세션이 import·테스트 연결, 계약 불일치 수정
   ↓
[검토] 명세 일치 검토 + 버그·테스트 누락 검토 (서로 독립, 반박 시도)
   ↓
[수정·검증] 확인된 결함 수정 → pytest → 마일스톤 커밋·푸시 → 짧은 진행 보고
```

| 마일스톤 | 구현 에이전트 분할 (파일 소유) |
|---|---|
| M0 | ① core 전체 → ② domain + ports (①에 의존) ∥ ③ store → ④ governance (②에 의존) → ⑤ 아키텍처 테스트 |
| M1 | ① params·truth·crop·향 반응 ∥ ② climate·nutrient·controller·sensors·faults → ③ lab·energy·farm·adapter·프리셋 |
| M2 | ① analytics(basic·spc) + s02·s03 L1 ∥ ② s04·s05·s06 L1 + playbook → ③ control + s07·s08 L1 + operation_loop → ④ 시나리오 A·B·C·속성 테스트 |
| M3 | ① analytics(aroma·stats·design·calibration·energy·voc) ∥ ② analytics(gp·surrogate·acquisition) → ③ knowledge + llm(mock·schemas) + agents → ④ stages L3 01~04 ∥ ⑤ stages L3 05~08 → ⑥ round_loop·project·시나리오 D |
| M4 | ① claude_client + grounding ∥ ② FaultyMock + 13개 작업 프롬프트·스키마 → ③ 문헌 파이프라인 + 시나리오 E-1 → ④ live_api |
| M5 | ① 재추론·데이터 잠금 개정·STALE ∥ ② field_loop·L4·목표 조정 → ③ 시나리오 E-2·F·D(현장) |
| M6 | ① 시나리오 G·H ∥ ② 벤치마크 → ③ 문서·최종 검토 |

**계약 변경 규칙.** M0 이후 `core`·`domain`·`ports`를 바꾸면 이 문서 부록 A의 "계약 변경 기록"에 이유와 영향 파일을 적고, 영향받는 테스트를 모두 다시 돌린다.

---

## 6. 테스트·검증 전략

| 계층 | 방법 | 기본 실행 |
|---|---|---|
| 단위 | 순수 함수·모델 규칙. 통계·GP는 손계산·해석해·합성 데이터와 대조 | 예 |
| 아키텍처 | AST로 import 방향·금지 호출·실행 경로(D1~D10) 검사 | 예 |
| 통합 | 단계 연결, 승인 재개, 원장, 잠금 개정, Executor 거부 경로, LLM 실패 → H10 | 예 |
| 속성 | 무작위 고장 일정(numpy 시드)으로 처리 동결 불변식 5개 검사 | 50개 예 / 500개 `slow` |
| 시나리오 | A~F 합격 기준을 코드로 판정(`demo/evaluate.py`가 `sim_truth`와 대조) | 예 |
| 실제 API | 13개 작업 1회씩, 키 있을 때만 | `-m live_api` |

- **재현성:** 모든 무작위성은 시나리오 시드에서 파생한 `numpy.random.Generator`로만 만든다. ID 카운터도 실행별로 고정한다.
- **확률적 합격 기준:** "다음 배치의 광주기가 정답 방향으로 이동"(F-2)처럼 확률적인 기준은 고정 시드에서 판정하고, 추가로 시드 5개 중 4개 이상 통과를 `slow` 테스트로 확인한다.
- **시간 예산(목표):** 기본 테스트 전체 수 분 이내, 시나리오 1개(0차 + 4차수 + 현장 검증) 모의 모드 60초 이내.
- **정직한 기록:** 모의 모드에서만 통과한 것은 `MOCK_TESTED`, 실제 API로 확인한 것만 `REAL_TESTED`로 `docs/STATUS.md`에 적는다.

---

## 7. 명세에서 구현 시 조정하는 사항

| # | 명세 내용 | 구현 결정 | 이유 |
|---|---|---|---|
| 1 | Claude 호출은 `messages.parse`, 서버 측 대체 모델은 기본 꺼짐 [명세 7.4] | `client.beta.messages.parse(..., betas=["server-side-fallback-2026-07-01"], fallbacks="default", output_format=<pydantic 스키마>, output_config={"effort": ...})`를 기본으로 쓰고, 설정으로 끌 수 있게 한다. 실제 응답 모델과 대체 실행 여부를 provenance에 남긴다 | Anthropic 권장 기본값이다(안전 분류기가 거절하면 대체 모델이 이어 답함). 2026-12-09에 설치된 SDK 2.16.0으로 실제 호출이 구조화 출력과 함께 동작하는 것을 확인했다 |
| 2 | 효과 3 벤치마크: 정답 4종 × 시드 20 × 방법 3종 | 벤치마크 전용 빠른 모드: 고장 없는 작기는 L1 10분 감시를 건너뛰고 작물·향만 적분한다 | 전체 시뮬레이션으로 240회 × 3방법을 돌리면 수 시간이 걸린다. 차이는 STATUS에 한계로 적는다 |
| 3 | pandas 사용 안 함 | 그대로 따른다(설치돼 있어도 쓰지 않음, AST 검사) | 의존성 최소화 |
| 4 | 설치 방식 | `pip install` 없이 `basil-decision-ai/`에서 `python -m demo.run_demo`, `python -m pytest`로 실행. `pyproject.toml`은 선택 설치용 | 현재 환경에 numpy·pydantic·anthropic·pytest가 이미 있다 |
| 5 | 관제 UI 12화면 [03] | 이번 범위에서는 화면을 만들지 않는다. 대신 각 산출물에 화면 번호를 달고, 실행 결과를 `runs/<run_id>/`(감사 로그·보고서·지표)로 남긴다 | 사용자 요청의 중심은 AI 아키텍처다. UI는 다음 단계 후보로 둔다(10장) |

---

## 8. 위험과 대응

| 위험 | 영향 | 대응 |
|---|---|---|
| 명세 규모가 크다(약 100개 파일, LLM 작업 13개, 시나리오 8개) | 일정 지연, 마지막에 통합 실패 | 마일스톤마다 돌아가는 시나리오를 만들고 검토 후 다음으로 간다. 선택 범위(G·H·벤치마크)를 분리해 두었다 |
| 시나리오 합격이 시뮬레이터 계수에 민감 | 테스트가 불안정하거나 계수를 억지로 맞춤 | 계수 조정은 M1·M2에서 시나리오 근거와 함께 `Coef`에 기록한다. 합격 기준은 `sim_truth` 대조로 판정한다 |
| 통계·BO 판정의 확률성 | 시드에 따라 결과가 흔들림 | 고정 시드 판정 + `slow` 다중 시드 확인(6장) |
| 성능(7,200 step × 감시·탐지) | 시나리오 1개가 수 분 | 배열 연산으로만 탐지하고, 사건이 열린 구획에서만 pydantic 객체를 만든다 [명세 9.13] |
| 한국어 문장 수치 접지 오탐 | 정상 초안이 VALIDATION_FAILED | 한국어 단위·범위 표현 테스트 문장 모음으로 검증기를 먼저 시험하고, 실제 API 출력으로 다시 확인한다 |
| 계약 변경 파급 | 병렬 작업 충돌 | M0에서 계약을 고정하고, 변경은 부록 A에 기록한 뒤 전체 테스트 |
| 실제 API 비용·실패 | 비용, 네트워크 오류 | 실제 호출은 `live_api` 테스트(13회)와 선택적 Claude 모드 시나리오 실행에 한정한다. 추정 비용은 수 달러 이내(claude-opus-5-5 기준) |

---

## 9. 진행과 보고

- 작업 브랜치: `claude/basil-decision-ai`. 마일스톤마다 커밋·푸시한다.
- 마일스톤이 끝날 때마다 짧은 진행 보고를 남긴다: 완료 기준 충족 여부, 상태 표기(`IMPLEMENTED`/`MOCK_TESTED`/`REAL_TESTED`), 실패하거나 미룬 항목.
- 순서: M0 → M1 → M2 → M3 → M4 → M5 → M6. M1(시뮬레이터)과 M0 후반(governance)은 서로 독립이라 겹쳐서 진행할 수 있다.

---

## 10. 사용자 확인이 필요한 결정

| # | 결정 | 기본값(확인 전까지 이 값으로 진행) |
|---|---|---|
| 1 | v0.1 범위: 필수(A~F)만인가, 선택(G·H·벤치마크)까지인가 | A~F 필수 + M6 선택 범위는 시간이 되면 진행 |
| 2 | 서버 측 대체 모델(7장 #1)을 기본으로 켤지 | 켬 |
| 3 | 관제 UI를 이번 범위에 넣을지 | 넣지 않음(다음 단계) |
| 4 | [명세 12.6] 미결 질문 12개(고객 시설 사양, GC-MS 단가·회신 기간, 관능 패널 등) | 모두 예시값(`ExampleConfig`, `ASM:`)으로 진행하고 화면·보고서에 "예시 기준"으로 표시 |

---

## 부록 A. 계약 변경 기록

| 날짜 | 변경 | 이유 | 영향 파일 |
|---|---|---|---|
| – | – | – | – |
