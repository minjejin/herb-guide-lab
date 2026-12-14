# D 단계(2차수~: 조합 최적화) 사용법

C 단계가 끝난 프로젝트에서 시작한다. 조건은 세 가지다.
- INTERPRETATION v1이 승인되었다.
- EVIDENCE_TABLE v2가 승인되었다.
- `save-evidence-v2`로 근거 DB v2를 저장했다.

명령은 `python -m herb_ai.stage_d.cli <명령> --project <ID>`이다. 가상 재배는 `python -m virtual_farm.run --project <ID> --run <n>`이다.
설계와 결정은 `docs/decisions/stage_d_design.md`에 있다. 이 안내서는 **초안**이다. 아래의 잠정 결정은 사용자가 아직 확인하지 않았다.

D 단계에서 Python과 에이전트의 몫은 다음과 같다.
- **Python:** 판정·후보 수준·배치·정지 권고를 모두 정한다.
- **에이전트2:** 후보 처리 수정안과 예상 결과 초안만 낸다.
- **에이전트3:** 판정 기록 초안만 쓴다.
- **연구원:** 모든 다음 행동을 검수지로 결정한다.

실제 장비는 작동시키지 않는다. 설정 파일은 내보내기만 하고, 가상 재배 시설로만 재배를 돌린다.

## 순서

차수 k(첫 D 차수는 2)마다 아래를 되풀이한다. 탐색 차수 하나에 연구원 승인은 6건이다. NEXT_ROUND 1건, DESIGN 1건, 잠금 3건, INTERPRETATION 1건이고 이상 사건은 따로 센다.

| 단계안 | 명령 | 검수 |
|---|---|---|
| 13 입력(2차수만) | `d-template --crop <작물 프로파일>` → `d_input.draft.json`을 고친다. 고칠 항목은 작기·차수 상한, 설정 간격 `factor_steps`, 부작용 규칙 `safety_rules`, 납기 `deadline`이다. 초안이 이미 있으면 덮어쓰지 않는다(`--overwrite`) | — |
| 13 다음 행동 | 2차수는 `next-round --file d_input.draft.json`, 그 뒤 차수는 `next-round` | `review-apply --kind NEXT_ROUND --version <k>`. 검수지에 쓰는 것은 아래 "다음 행동 검수지"에 있다 |
| 13 설계 | `design`(이미 승인된 설계가 지금 결정과 맞으면 그 검수지를 그대로 돌려준다. 다시 만들려면 `--redo`) | `review-apply --kind DESIGN --version <k+1>`. 수정 항목은 없다. 고칠 것이 있으면 거부하고 `next-round`를 다시 연다. 승인하면 원장 예측이 등록된다 |
| 14 작기 n | 설정 파일: `export-config --run n`(내보내기 전용). 가상 재배: `python -m virtual_farm.run --project <ID> --run n`. 실제 재배 자료: `import-measurements --run n --harvest … --gcms …`. 이 셋 가운데 처음 것이 작기 시작이다(원장 게이트를 먼저 검사한다). 그 뒤에는 그 차수의 NEXT_ROUND·DESIGN을 다시 만들거나 승인할 수 없다 | 이상 사건: `review-apply --kind OPERATION_EVENT --version <n×100+i>`. 잠금: `lock-data --run n` → `review-apply --kind DATA_LOCK --version <v>`. 검수 반영은 번호로 작기를 찾는다 |
| 14 분석 | `analyze`(그 차수의 모든 잠금이 승인된 뒤) | `review-apply --kind INTERPRETATION --version <k>`. 수정 항목은 없다(고칠 것이 있으면 거부하고 사유를 남긴다) |
| 15 결정 | 다음 `next-round`가 정지 규칙 권고를 검수지 기본값으로 낸다. FINALIZE를 승인하면 `handoff`(그다음은 [E 단계](stage_e_guide.md)), STOP·ADJUST_TARGET을 승인하면 `stop-report` | NEXT_ROUND v(k+1) |

그 밖의 명령은 세 가지다.
- `status`에서 C 상태, 차수별 승인, 작기 진행, 원장 머리 해시와 잔여 작기·차수를 확인한다. 시료 상한이 있으면 `D.remaining.gcms_samples`도 확인한다.
- `ledger-verify`: 원장 해시 사슬과 설계별 원장 게이트를 확인한다. 사슬이 깨졌으면 종료 코드 1이다.
- `lock-data --run n --force-relock --reason <사유>`: 해석이 승인된 적이 있는 차수(또는 C)의 작기를 다시 잠근다. 측정 자료를 다시 넣을 때(`import-measurements`)도 같다. 먼저 STALE이 될 하류 승인 목록을 보이고 감사에 `D_FORCE_RELOCK`을 남긴다. 다음 차수 작기를 시작했거나 D 종료 산출물이 있으면 다시 잠글 수 없다(다시 잠그면 하류를 다시 만들 수 없어 D가 멈춘다. 복구 절차는 아직 정하지 않았다). D를 시작한 프로젝트의 C 작기 명령은 C 명령줄이 아니라 D 명령줄로 한다. D를 시작한 프로젝트에서는 앞 단계 산출물을 다시 만드는 명령(B 명령줄 `submit-round0`·`import-measurements`·`lock-data`·`analyze`, C 명령줄 `propose`·`analyze`·`update-evidence`)도 받지 않는다. 다시 만들면 C 해석 승인부터 D 승인 사슬이 무효가 되기 때문이다.

종료 코드는 0이 정상, 1이 거부·오류(표준 오류에 "중단: 사유"), 2가 사용법 오류다. 가상 시설 명령은 정답 변형을 거부하면 2를 돌려준다.

## 차수와 작기

- **탐색 차수(CONTINUE):** 유든 방진 3작기에 처리 3개를 둔다. 처리는 {대조군 CTL, 현 최적 INC, 후보 CAN}이고, 현 최적이 대조군이면 {CTL, CAN, CAN2}이다. 처리마다 선반별로 1회 기른다.
- **확인 차수(CONFIRM_ROUND):** 교차 2작기에 {CTL, 확인 대상 CFM}을 둔다.
- **작기 번호:** C 설계의 마지막 작기 다음부터 전역으로 이어진다. 파일은 `d/run<n>/`에 있다.
  - 이상 사건 번호는 작기 n × 100 + i다.
  - 잠금 버전은 프로젝트 전역 순번이다.
- **가상 시설:**
  - 처리 반응의 기준점은 0차수 설정값이다.
  - 선반 고유 효과 시드(`--seed`, 기본 7)는 C와 같아야 C와 D 자료를 합칠 수 있다.
  - 정답 변형(`--truth-variant`, 가정값)은 프로젝트 첫 작기의 값으로 고정되고, 다른 변형은 거부한다.
- **G-LEDGER 게이트:** D 작기는 시작 전에 이 게이트를 통과해야 한다. 그 차수 모든 처리 × 지표의 예측이 원장에 있어야 하고, 사슬이 이어지고, 예측 묶음 해시가 설계와 같고, 등록 시각이 작기 시작 전이어야 한다.

### GC-MS 시료 예산과 측정값

`gcms_samples_max`를 비워 두면 시료 수 상한을 두지 않는다. 0을 입력하면 새 작기를 열 수 없다. 상한이 있으면 시작한 D 작기마다 두 선반의 계획량을 차감한다. 결측이나 중도 실패로 시료가 줄어도 자동으로 돌려주지 않는다. 예를 들어 선반당 6주면 탐색은 3작기분 36개, 확인은 2작기분 24개가 필요하다. 기존 자료로 확정할 수 있는 처리는 시료가 남지 않아도 FINALIZE로 인계할 수 있다.

성분 측정 행이 빠진 경우와 명시된 미검출을 구분한다. 상대 조성의 미검출 대체는 검출 여부로 나눈다(2026-12-13 사용자 결정, `herb_ai/core/composition.py`): 검출된 성분은 측정한 상대 조성을 그대로 쓰고, 미검출 성분은 총함량과 무관한 고정 대체값(작물 규칙표 `below_lod_relative_pct × lod_replacement_factor`, 예시 0.05%)을 쓴다. C 분석, D 판정, 목표 도달 기준값(d_floor), 대리 모델 기준값이 모두 같은 값을 쓴다. 농도 단계 대체(검출 한계 × 대체 계수)는 절대 함량(강도) 계산에만 쓴다. 대체값은 가정값이며, 검출된 미량값이 대체값보다 작을 수도 있다. 목표 성분 중 하나라도 양수 조성을 구하지 못한 식물은 GC-MS 집계에서 빼고 생체중 기록은 유지한다. 작기 간 절대 함량 단위가 다르면 분석을 멈춘다. 원본과 단위를 확인해 필요한 작기만 다시 등록하고 검수한다.

## 다음 행동 검수지(NEXT_ROUND v(k))

`reviews/NEXT_ROUND_v<k>.json`의 별도 필드에 쓴다. 명령 인자로는 받지 않는다.

| 필드 | 쓰는 법 |
|---|---|
| `decision` | APPROVED, APPROVED_WITH_EDITS(수정 항목이 있을 때), REJECTED |
| `meta_option` | `allowed_options` 안에서 하나를 고른다. 권고는 `recommendation`이다 |
| `meta_target` | FINALIZE·CONFIRM_ROUND면 처리 ID(권고는 `recommended_target`). 다른 옵션이면 비워 둔다 |
| `reason` | 권고와 다른 옵션이나 대상을 고르면 반드시 쓴다 |
| `flag_acks` | CONTINUE면 `requires_ack`의 플래그마다 `{flag, reason}`을 쓴다. 플래그는 CR-EXTRAP, SENSITIVE_CHOICE, 2차수의 PLANT_LEVEL_DEPENDENT다. 수정안이나 직접 수정으로 바뀐 후보가 보수 모드 sd 상한이나 EXPLOIT `p_meet` 하한을 어기면 CR-UNCERTAIN·LOW_P_MEET도 쓴다. 부작용 규칙이 비었거나 작물 프로파일 양식보다 빠지거나 약해졌으면 CONTINUE·CONFIRM_ROUND에 SAFETY_RULES_MISSING을 쓴다. 확인 대기 SURPRISE가 있는 처리를 FINALIZE하면 SURPRISE_ON_FINALIST도 쓴다 |
| `edits.accept_modifications` | 에이전트2 수정안 채택 `[{modification_id, reason}]`(CONTINUE일 때만, 사유 필수). Python이 하드 필터로 다시 검사하고 같은 대리 모델로 다시 채점한다. 걸리면 거부하고 직전 결과를 그대로 둔다 |
| `edits.set_candidate_value` | 연구원 직접 수정 `[{arm_id(기본 R<k>-CAN), factor_code, value, reason}]`. 후보 처리만 고칠 수 있다. 지금 후보 값과 설정 간격의 절반보다 적게 다른 값(바뀌지 않는 값)은 거부한다. 기록에는 "AI 검증 전 연구원 수정"으로 표시하고, 그 처리에 대한 에이전트2 예상은 채점하지 않는다 |

메타 옵션의 뜻과 허용 조건은 다음과 같다. 문턱은 모두 예시값이다.

| 옵션 | 뜻 | 허용 조건 |
|---|---|---|
| CONTINUE | 탐색 차수를 연다 | 남은 작기 ≥ 3, 남은 차수 ≥ 1(납기 포함), 후보 있음, G0-5 통과 |
| CONFIRM_ROUND | 확인 차수를 연다 | 남은 작기 ≥ 2, 남은 차수 ≥ 1, 대상이 측정한 비대조군이고 FAILS 없음, 최근 판정 MEETS·BORDERLINE |
| FINALIZE | 확정하고 E 단계로 넘긴다 | 대상이 Eligible이어야 한다. Eligible은 서로 다른 2개 차수 충족, 최근 MEETS, FAILS 없음, D 사전 등록 재현 1회를 모두 채운 처리다 |
| STOP | 중단 보고(생장 가이드 없음) | 늘 가능 |
| ADJUST_TARGET | 목표 조정 권고를 남기고 멈춘다 | 늘 가능. 목적 양식 변경은 A 단계 절차이고, 바꾸면 A·B·C·D 승인 사슬이 모두 무효가 된다 |

응답하지 않으면 아무것도 진행하지 않는다. 확인된 D 요인이 없으면(C 판정에 POSITIVE가 없음) STOP·ADJUST_TARGET만 고를 수 있고, 권고는 STOP(NO_CONFIRMED_FACTOR)이다. G0-5가 실패해도 STOP·ADJUST_TARGET만 고를 수 있다. G0-5 실패는 목표 비율 유지 기준 거리 d_floor가 aroma_distance_max보다 크고, G0-4를 통과한 실측 MEETS도 없는 경우다. d_floor는 수학적 하한이 아니며, 참 하한 `d_floor_infimum`을 추적에 함께 보인다.

- 권고와 다른 옵션이나 대상을 고르면 `override_of_recommendation`으로 승인 기록·감사·DESIGN·handoff·stop_report에 남는다.
- 같은 검수지를 다시 반영하면 새 기록을 만들지 않는다.
- FINALIZE·STOP·ADJUST_TARGET을 승인하고 종료 산출물(`handoff`, `stop-report`)을 만든 뒤에는 그 NEXT_ROUND를 다시 결정할 수 없다.

## 승인 사슬과 무효화

승인 사슬(예시 양식: C 2작기)은 다음과 같다.
```
INTERPRETATION v1 + EVIDENCE_TABLE v2 → NEXT_ROUND v2 → DESIGN v3 → 작기 3·4·5(잠금) → INTERPRETATION v2
  → NEXT_ROUND v3 → (CONTINUE·CONFIRM_ROUND) DESIGN v4 → … → NEXT_ROUND v(k)(FINALIZE·STOP·ADJUST_TARGET)
```

- **늘 다시 해시하는 승인:** NEXT_ROUND v ≥ 2와 INTERPRETATION v ≥ 2. 보고서, 제안, 처리 등록부, 대리 모델 스냅숏, 원장 검증 결과가 바뀌면 그 승인과 하류 승인이 모두 무효(STALE)가 된다.
  - 무효가 되면 설정 내보내기, 작기 진행, 분석, 다음 제안이 모두 멈춘다.
  - 원자료는 지우지 않는다.
- **위에서 무효가 되는 경우:** 목적 양식, TARGET v3, 근거 DB v2, C INTERPRETATION v1 가운데 하나가 무효가 되면 D 전체가 멈춘다.
- **작기를 시작한 뒤:** 차수 k의 작기를 하나라도 시작하면 그 차수의 NEXT_ROUND·DESIGN을 다시 제안하거나 다시 승인할 수 없다.
- **D에서 받지 않는 검수:** EVIDENCE_TABLE v3와 TARGET v4 검수는 D 단계에서 받지 않는다. 근거 표 갱신과 요인 추가(ADD_FACTOR)는 D에서 하지 않는다.
- **원장:** 원장(`d/ledger.jsonl`)은 해시 사슬로 잇고, 추가만 한다. 해석 전에 원장 게이트를 다시 검사하고, 실패하면 `LEDGER_TAMPERED`로 분석하지 않는다.

### 승인과 기록이 어긋났을 때

- DESIGN 승인 직후 등록이 중단됐으면 작기 시작 전에 같은 `review-apply --kind DESIGN --version <버전>`을 다시 실행한다. 등록 완료 감사 사건이 없고 원장이 온전할 때 누락된 예측만 이어 쓴다. `ledger-verify`에서 해당 설계의 `ok`도 확인한다. 등록 완료 뒤 삭제된 예측이나 유실된 시작 시각은 자동으로 채우지 않는다.
- D 명령으로 C 측정 자료를 재잠금한 경우, D 작기 시작과 종료 산출물 생성 전에는 무효가 된 C 분석과 근거 표를 복구할 수 있다. C 명령의 `analyze` → INTERPRETATION v1 재검수 → `update-evidence` → EVIDENCE_TABLE v2 재검수 → `save-evidence-v2` 순으로 진행한 뒤 D `next-round`를 다시 실행한다. 유효한 C 승인이나 D 작기 시작 이후의 승인은 이 경로로 덮어쓸 수 없다.
- E 인계·중단 보고·목표 조정 권고를 읽기 전에 `status`의 `D.terminal`에서 해당 파일의 `current`가 참인지 확인한다. 파일 내용, 저장 시 감사 해시, 결정 종류와 승인 상태가 일치해야 한다. 거짓이면 원본과 승인 이력을 먼저 확인한다.

## 결과 읽는 법

| 파일 | 내용 |
|---|---|
| `d/d_input.json` | D 입력. 모든 값이 예시값이다(`is_example`) |
| `d/treatments.json` | 처리 등록부. TRT001은 대조군이다. 그 밖의 출처는 C 조건, D 후보, 채택 수정안(D_MODIFIED), 연구원 직접 수정(RESEARCHER)이다. 설정 간격으로 반올림해 같은 설정이면 같은 ID를 쓴다 |
| `d/round<k>/next_round.json` | 판정 이력(C 소급 판정과 동결된 차수 판정), 현 최적과 상태(CONFIRMABLE / PROVISIONAL / CONTROL), 정지 평가(규칙 0~6, 사유 코드, 허용 옵션), 탐색 공간, 신뢰 영역, 후보 순위, 민감도, 플래그, 검출 가능 바람직도 차이, 에이전트2 수정안·예상과 검증 기록 |
| `d/round<k>/surrogate.json` | 대리 모델 스냅숏: 성분·생체중·강도별 베이지안 선형 모형, 합동 분산, LOSO 진단. 후보 선택과 원장 예측에만 쓰고 판정에는 쓰지 않는다 |
| `d/round2/retro.json` | C 1차수 소급 판정의 상세(처리별 결과, 비교, 소급 바람직도, PLANT_LEVEL_DEPENDENT) |
| `d/round<k>/design.json` | 배치(유든 또는 교차), 무작위화 시드, 측정·시료 계획, 사전 등록, 원장 예측, 등록한 에이전트2 예상 |
| `d/round<k>/report.json` | 차수 판정이다. 처리별로 합격 판정(MEETS / BORDERLINE / FAILS / HELD)과 판정 구간이 있다. 판정 구간은 단위 구간과 식물 단위 구간을 모두 덮는 양측 95%다. 효과(lnRR), 처리 비교(BETTER / WORSE / UNDETERMINED / HELD), 원장 채점(HIT / MISS / SURPRISE / UNOBSERVABLE), 예상 채점, 상호작용 확인(표시만)도 들어 있다 |
| `d/round<k>/judgments.json` | 에이전트3 판정 기록 초안. 판정 값은 Python 판정과 같아야 남는다 |
| `d/handoff_e.json` | FINALIZE 뒤 E 단계 인계: 확정 처리 설정값, 판정 이력, E 예측 초안, 적용 범위(시험한 수준), 한계. 새 경로(PAIRED_COMBO) 인계 파일은 E 단계(`python -m herb_ai.stage_e.cli`, [E 단계 안내](stage_e_guide.md))가 읽는다. 옛 경로(CROSSOVER) 인계 파일은 E 단계가 받지 않는다 |
| `d/stop_report.json`, `d/adjust_target.json` | 중단 보고(생장 가이드 없음), 목표 조정 권고 |

## 잠정 결정과 예시값

다음은 설계 11장의 잠정 결정이다. 모두 사용자 확인 전이며, D 입력(`d_input`)의 값으로 바꿀 수 있다.

| 항목 | 지금 값(예시) | 비고 |
|---|---|---|
| 예시 목표의 도달 가능성 | 예시 목적 양식은 G0-5에 걸려 ADJUST_TARGET을 권고한다 | 미량 목표 성분이 검출 한계 미만이다(d_floor ≈ 1.99 > 0.5). 시험은 도달 가능한 변형 양식으로 한다 |
| D 작기·차수 상한 | `max_runs` 6, `max_rounds` 2 | 납기(`deadline`)를 넣으면 남은 차수를 다시 계산한다 |
| 차수 구조 | 탐색 = 유든 3작기, 확인 = 교차 2작기 | 선반 2개 가정(옛 CROSSOVER 경로) |
| 충족 차수 | 서로 다른 2개 차수(연속 불요), 최근 MEETS, FAILS 없음, D 사전 등록 재현 1회 | C 1차수는 G0-4 통과 때 센다 |
| 분산 사전 | ν₀ = 2, ω₀² 향·강도 0.005, 생체중 0.0025 | 초기 판정을 좌우한다 |
| 판정 구간 | 양측 95%, 정확한 t(ν) | — |
| 신뢰 영역 | ρ 처음 0.25(0.1~0.4), 외삽 0.5 차단, 0.3 초과 확인 필요 | 사후 sd 0.30은 보수 모드에서만 차단한다 |
| 후보 선택 | 현 최적이 CONFIRMABLE이면 EXPLOIT(p_meet ≥ 0.3, cEI 최대), 아니면 FEASIBILITY_SEEK | — |
| 비교·정체 | BETTER = P ≥ 0.9이고 E[ΔD] ≥ 0.02. 정체 = BETTER 없음이고 개선 평균 최대 < max(0.02, 0.5 × MDE) | — |
| 목표 조정 권고 | d_floor 초과 또는 pf* < 0.05면 즉시, pf* < 0.2가 2회 연속이면 권고 | — |
| D 요인 | C에서 POSITIVE이고 보류 없는 선반 단위 요인만, 최대 3 | 방 단위 요인(기온·습도·CO2)은 뺀다(옛 CROSSOVER 경로) |
| 부작용 규칙 | SE-TIPBURN(EC ≥ 2.4이고 PPFD ≥ 350이면 후보에서 뺀다) | 연구원이 데이터로 정한다 |
| 가상 시설 정답 변형 | V0~V3 | 모두 가정값이다 |

## 검증 상태와 한계

- 모의 LLM, SIMULATED 연구원, 가상 재배 시설로만 시험했다(MOCK_TESTED).
  - 에이전트2(S18)·에이전트3(S11) 슬롯만 실제 API로 시험했다(REAL_TESTED, `docs/STATUS.md`). 에이전트3은 프롬프트를 고친 뒤 2회 통과했다. 판정 기록이 모두 버려지면 Python 값만으로 INTERPRETATION을 연다.
  - 실제 연구원 검수, 실제 GC-MS 파일, 실제 장비 경로는 검증하지 않았다.
- 운영 특성 시뮬레이션(`python tools/oc_stage_d.py --reps 20 --variants V0,V1,V2,V3 --form reachable`, 모의)에서 거짓 FINALIZE는 0이었다. 거짓 STOP은 0.55~0.95였고, 후보가 C 수준을 넘지 못했다. 대리 모델·획득 방식은 아직 검토 중이다(`docs/reviews/2026-12-12-stage-d.md` 5.2절).
- 탐색은 시험 범위 주변의 국소 개선과 확인이다. 생장 가이드는 "시험한 것 가운데 최선"이다.
- 검출력에 한계가 있다. 한 차수로 검출할 수 있는 바람직도 차이가 크다(대략 0.07~0.17). 그래서 정체나 BORDERLINE이 자주 나올 수 있다.
- 원적색 비율과 광주기는 가상 시설이 측정값을 내지 않아 감시하지 않는다.
- 2요인 조합 경로(정답 변형 V2)의 종단 시험은 C 판정을 고정한 시험 장치로 했다. 예시 근거 표에는 EC 묶음이 없다.
