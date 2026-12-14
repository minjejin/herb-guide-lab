# D 단계(2차수~: 조합 최적화) 설계

| 항목 | 내용 |
|---|---|
| 상태 | **구현 기준 설계. 11장의 잠정 결정은 사용자가 아직 확인하지 않았다.** 명세(`docs/ARCHITECTURE.md`)에는 반영하지 않았다. 이 문서는 C가 교차 설계(CROSSOVER)일 때의 옛 D 경로다. 짝 배치 C의 D 새 경로는 `docs/decisions/stage_d_paired_combo.md` |
| 작성일 | 2026-12-12 |
| 기준 | `docs/decisions/lab_workflow_stages.md` 3장 D(13~15번)·7장, `docs/decisions/stage_c_design.md` 7·9장, 명세 0.1~0.5·4.3~4.8·5.2~5.4, C 구현(브랜치 `claude/stage-a-preparation` 작업 트리) |
| 작성 경위 | 설계안 3개(통계 효율 우선, 최소 구현, 위험·검증 우선)를 심사 2건으로 비교했다. 통계 효율안을 뼈대로 삼았다. 위험 우선안에서는 시작 게이트, 원장, 검증 규칙을 가져왔고, 최소 구현안에서는 재사용 경로를 가져왔다. 심사가 지적한 결함은 모두 고쳤다 |
| 수치 | 계수, 임계값, 횟수, 기간은 모두 **예시**다. 코드와 입력 양식에 `is_example`과 "예시" 주석을 단다. "대략값"은 손으로 계산한 근사다 |

## 1. D 단계가 하는 일 (단계안 13~15번)

| # | 담당 | 내용 | 승인 |
|---|---|---|---|
| 13 | Python → 에이전트2 → 연구원 | Python은 승인한 C·D 잠금 사본으로 측정 모형과 대리 모델을 적합하고, 정지 규칙 권고를 계산한다. 계속(CONTINUE)이 허용되면 신뢰 영역 안에서 새 후보 1개를 고른다. 에이전트2는 후보 처리의 수정안과 예상 결과를 낸다. 연구원이 다음 행동(메타 옵션)과 수정안 채택을 정한다. 그다음 Python이 배치·측정 계획·예측을 만들고, 연구원이 계획서를 승인한다 | NEXT_ROUND v(k), DESIGN v(k+1) |
| 14 | Python → 에이전트3 → 연구원 | 차수의 작기 3개(확인 차수는 2개)를 B 단계의 실행·감시·잠금 코드로 돌린다. Python은 측정 모형으로 합격 판정, 후보와 현 최적의 비교, 예측 채점을 한다. 에이전트3이 판정 기록 초안을 쓴다 | OPERATION_EVENT, DATA_LOCK, INTERPRETATION v(k) |
| 15 | Python → 연구원 | 정지 규칙(결정론)에 따라 다음 중 하나로 간다. 목표 달성이면 E(확인 재배), 상한이나 개선 정체이면 중단 보고, 목표에 도달할 수 없으면 목표 조정 권고, 그 밖이면 13번이다. 권고는 다음 NEXT_ROUND 검수지의 기본값이고, 확정은 연구원이 한다 | NEXT_ROUND v(k+1)의 메타 옵션 |

```
[C 끝: INTERPRETATION v1 + EVIDENCE_TABLE v2 + 근거 DB v2]
  │ next-round: 시작 게이트(G0) → 1차수 소급 판정 → 탐색 공간 v1 → 현 최적 → 대리 모델 → 후보 → 정지 평가 → 에이전트2
  ▼
[NEXT_ROUND v(k)]  메타 옵션 + 수정안 채택
  │ design: 배치(유든 3작기 / 교차 2작기) + 측정 계획 + 사전 등록 + 원장 예측 + 에이전트2 예상
  ▼
[DESIGN v(k+1)] → 원장 등록 → 작기 n, n+1, n+2 (B 실행·감시) → [OPERATION_EVENT n×100+i] → [DATA_LOCK 전역 순번]
  │ analyze: 원장 검증 → 측정 모형 판정·비교·채점 → 에이전트3
  ▼
[INTERPRETATION v(k)] → next-round(k+1): CONTINUE → 13번 / CONFIRM_ROUND / FINALIZE → E / STOP → 중단 보고 / ADJUST_TARGET → D 정지
```

D가 하지 않는 일은 다음과 같다.
- 관능평가, 최종 부합도 판정, 생장 가이드 작성(E 16~17번)
- 근거 표 갱신(EVIDENCE_TABLE v3)
- 요인 추가(ADD_FACTOR)
- 목표 조정의 실행. D는 권고만 하고 멈춘다
- 방 단위 요인 시험
- 운영 조절(AG22)
- 실제 장비 작동

## 2. 제약

| 제약 | D에서의 의미 |
|---|---|
| 방 1개, 선반 2개, 선반당 12주(2행×6열), 품종 1개(사용자 결정) | 한 작기에 선반 단위 처리는 2개뿐이다. 선반이 2개가 아니면 D는 시작을 거부한다 |
| 선반마다 양액 탱크(`tank_per_shelf=True`, C 입력에서 이어받음) | EC·pH도 선반 단위 처리 요인이 될 수 있다. 탱크를 함께 쓰면 EC 요인을 뺀다 |
| 방 단위 요인(기온·습도·CO2) | 작기 효과와 1:1로 교락한다. 그래서 탐색하지 않고 `NOT_IDENTIFIABLE`로 기록한다(명세 H06). 이 값들은 고정 조건이다 |
| C 결정: 교차 설계, 작기 상한 4(요인 2개), 바람직도 기하평균(향 근접 0.6·수량 0.4), 에이전트2는 수정안과 예상 결과만 낸다 | D로 넘어오는 확인된 요인은 최대 2개다. 바람직도는 순위와 최적화에만 쓰고, 합격 여부는 합격 기준이 정한다(C 결정 3) |
| 판단은 에이전트2, 실행은 Python. AI 문자열은 코드나 장비 명령이 되지 않는다 | 수준, 획득값, 범위, 칸 배분, 정지 판정은 모두 Python이 정한다. LLM은 수정안·예상 결과·판정 기록 초안만 쓰고, Python이 검증한다 |
| 실제 장비 작동 대상은 미확정(명세 AG23) | 실행은 가상 재배 시설과 설정 파일 내보내기만 한다. 실제 재배 결과는 같은 CSV 형식으로 넣는다 |
| `herb_ai/` 코드에 작물명과 성분명을 하드코딩하지 않는다 | 결과 이름은 `form.target_aroma`의 성분 ID와 `FRESH_WEIGHT`, `INTENSITY`, `AROMA_DISTANCE`, `DESIRABILITY`만 쓴다 |
| 0차수는 탱크를 함께 썼고, 가상 선반 효과가 C와 다르다(STATUS L12) | 0차수 자료는 D 모형에 넣지 않는다. 0차수 설정값은 대조군과 고정 조건으로만 쓴다 |
| D 작기 수 | 단계안 7장은 D를 2~3작기로 예상한다. 하지만 "매 차수 대조군 + 현 최적 재현 + 후보"를 선반 2개로 채우려면 차수당 최소 3작기가 필요하다. 상한은 **D 작기 6, D 차수 2(예시)**로 둔다(3.5절) |
| C는 아직 검수·병합되지 않았다 | D 승인 사슬은 C 승인에 기댄다. C를 다시 고치면 D 승인이 줄줄이 무효가 된다 |

## 3. 차수 구조와 배치

### 3.1 정의

| 용어 | 정의 |
|---|---|
| 차수 k | DESIGN 승인 하나로 묶인 작기들이다. C가 1차수이고, D 첫 차수가 2차수다 |
| 탐색 차수(EXPLORE) | 3작기 유든 방진(2×3)이다. 처리는 대조군 CTL(0차수 설정값), 현 최적 INC, 새 후보 CAN이다. 현 최적이 대조군이면 처리는 {CTL, CAN, CAN2}다 |
| 확인 차수(CONFIRM) | 2작기 교차다(C 방식). 처리는 {CTL, 확인 대상(기본 INC)}이고 새 후보가 없다. 정지 규칙이 CONFIRM_ROUND를 고를 때만 쓴다 |
| 실험 단위 | 선반×작기 단위다. 식물은 반복으로 세지 않는다. 식물 단위 구간은 참고로만 함께 낸다 |
| 처리 동일성 | 설정값 전체(0차수 기본값에 D 요인 값을 덮은 것, 설정 간격으로 반올림), 재배 일수, 측정 절차서 해시가 모두 같으면 같은 처리다. 처리 ID는 등록 순서대로 `TRT001`(대조군), `TRT002`, …이다 |
| "2개 차수 충족" | 차수 단위로 센다(작기 단위가 아님). 서로 다른 차수이면 되고 연속일 필요는 없다. C 1차수는 G0-4(8.5절)를 통과할 때만 한 차수로 센다 |

### 3.2 탐색 차수 배치(유든 방진)

위치 규칙: 작기 j의 S1에는 p_j를, S2에는 p_(j+1 mod 3)을 둔다. 그러면 각 처리가 두 선반에 한 번씩 놓여 선반이 완전 블록이 된다. 처리 쌍은 모두 한 작기에서 한 번씩 만난다(작기는 λ = 1인 균형 불완비 블록).

무작위화는 PCG64로 하고, 시드는 `d_input.seed + 1000·k`(예시)다. 다음 세 가지를 무작위로 정한다.
1. 처리와 p0·p1·p2의 대응(6가지)
2. 작기 순서(6가지)
3. 선반 S1·S2 뒤집기(2가지)

가능한 배치 72가지가 모두 위 균형을 가진다. 시드와 순열은 계획서에 기록한다.

**작기별 선반 배치 표** (무작위화 전 기준 배치. 예시 양식 C가 조건 2개·4작기라 D는 작기 5부터 시작한다. C 시험 고정 장치는 조건 1개·2작기라 작기 3부터 시작한다)

| 차수 | 종류 | 작기(전역 번호) | S1 | S2 |
|---|---|---|---|---|
| 2 | 탐색 | 5 | CTL | INC |
| 2 | 탐색 | 6 | INC | CAN |
| 2 | 탐색 | 7 | CAN | CTL |
| 3 | 탐색(CONTINUE일 때) | 8 | CTL | INC′ |
| 3 | 탐색 | 9 | INC′ | CAN′ |
| 3 | 탐색 | 10 | CAN′ | CTL |
| 3 | 확인(CONFIRM_ROUND일 때) | 8 | INC′ | CTL |
| 3 | 확인 | 9 | CTL | INC′ |
| (예외) | 현 최적이 대조군일 때 | n, n+1, n+2 | CTL / CAN / CAN2 | CAN / CAN2 / CTL |

INC′은 2차수 판정 뒤의 현 최적이고(4.4절), CAN′은 3차수의 새 후보다.

- 같은 차수의 작기는 GC-MS 회신을 기다리지 않고 이어서 재배한다. 배치는 DESIGN에서 이미 고정했기 때문이다. 분석과 승인은 차수 사이에서만 기다린다. 차수 사이 파이프라이닝은 기본으로 끈다(11장 #26).
- GC-MS 시료는 선반당 6주(예시, 0차수 절차서)다. 한 작기의 시료는 같은 배치에서 분석하고 분석 순서는 무작위로 정한다.
- 차수 안에서는 처리를 고정한다. 바꿀 수 있는 것은 계획서에 적은 단계별 일정과 승인 설정값으로 되돌리는 보정뿐이다.

### 3.3 이 배치를 고른 이유

단위 분산을 v = ω² + ψ²/m이라고 하자(8.1절).

| 설계 | 작기 | 새 후보 | Var(CAN−INC) | Var(CAN−CTL) | 같은 차수 대조군·현 최적 | 단위 잔차 자유도 기여 | 판단 |
|---|---|---|---|---|---|---|---|
| **유든 3작기(채택)** | 3 | 1 | 4v/3 | 4v/3 | 둘 다 | +2 | 단계안 13번과 명세 B21(같은 차수 앵커)을 모두 충족하는 가장 작은 배치 |
| CTL 대 CAN 교차 | 2 | 1 | v + 이전 차수 Var(INC−CTL)(간접) | v | 대조군만 | +1 | 현 최적 재현이 없다 |
| INC 대 CAN 교차 | 2 | 1 | v | 간접 | 현 최적만 | +1 | 같은 차수 대조군이 없어 바람직도 기준점이 없다 |
| 교차 2쌍 | 4 | 1 | 약 2v(간접) | v | 둘 다 | +3 | 작기당 효율이 낮다 |
| 균형 불완비 블록 6작기(처리 4) | 6 | 2 | v | v | 둘 다 | +4 | 적응 탐색이 한 번뿐이다. 반복이 선반에 2:1로 갈린다 |

- 유든 대비 분산은 2·2·v/(1·3) = 4v/3이고 효율 인자는 0.75다. 같은 대비를 C 교차로 재면 분산이 v이므로, 검출 가능 차이가 약 1.15배 커진다(대략값).
- 차수 하나의 유든 모형(처리 + 선반 + 작기)은 단위 6개에 모수 6개라 잔차 자유도가 0이다. 그래서 분산은 반드시 C와 D의 모든 작기를 합쳐 추정한다(8.1절).

### 3.4 검출 가능 차이 (대략값, 검정력 0.8, 양측 0.05)

| 결과(식물 분산 ψ², 단위 시료 m) | ω² | 유든 대비 sd | 자유도 충분(×2.80) | 자유도 4(×3.72) | 참고: C 교차 |
|---|---|---|---|---|---|
| 리날룰 상대 조성(0.0097, 6주) | 0 | 0.046 | 14% | 19% | 12% |
| 같음 | 0.005 | 0.094 | 30% | 42% | 26% |
| 생체중(0.01 가정, 12주) | 0 | 0.033 | 10% | 13% | — |
| 같음 | 0.0025 | 0.067 | 21% | 28% | — |

- 대조군 근처(대조군 생체중 55 g, 하한 40 g, k = 2, r = 1.2, 모두 예시)에서는 ΔD ≈ 0.78·Δlog 생체중 − 0.32·Δlog 향 거리다. 그래서 한 차수로 검출할 수 있는 바람직도 차이는 약 0.07~0.17이다(대략값).
- 명세 B21의 "의미 있는 개선" 0.02는 생체중 약 2.6% 또는 향 거리 약 6% 감소에 해당한다. 한 차수로는 검출할 수 없는 크기다. 이 사실을 정체 기준(8.6절)에 넣는다.
- 실제 값은 NEXT_ROUND마다 그때의 합동 분산으로 다시 계산해 POWER 표시와 정체 기준에 쓴다(6.6절).

### 3.5 작기·차수 상한과 기간 (예시)

| 항목 | 값 |
|---|---|
| 작기 주기 | 작기 약 50일(단계안 7장, 가상 시설 0차수 양식은 36일) + 정리 7일 = 57일 |
| 탐색 차수 | 3 × 57 + GC-MS 회신 14 + 분석·승인 7 ≈ 192일 |
| 확인 차수 | 2 × 57 + 21 ≈ 135일 |
| **D 작기 상한 `max_runs`** | **6** |
| **D 차수 상한 `max_rounds`** | **2** (2·3차수). 마지막 NEXT_ROUND v4는 FINALIZE·STOP·ADJUST_TARGET만 고를 수 있다 |
| 가능한 경로 | 가장 짧은 경로는 탐색 1회(3작기, 약 192일)다. C 소급 MEETS가 있고 2차수에 현 최적이 MEETS이면 이것으로 끝난다. 그 밖의 경로는 탐색 + 확인(5작기, 약 327일)과 탐색 2회(6작기, 약 384일)다 |
| 프로젝트 전체 | B 1 + C 2~4 + D 3~6 + E 2 = 8~13작기, 약 1.5~2.3년이다. 명세 예시 납기 365일(4차수)은 D 전에 이미 넘는다. **납기를 꼭 물어야 한다** |
| 납기가 주어지면 | 다음 차수의 예상 종료일 ≤ 납기 − E 기간(135일) − 보고 기간(14일)이어야 그 차수를 열 수 있다. 계산값은 DERIVED이고 입력의 근거 ID를 남긴다 |
| GC-MS 시료 | 탐색 36개, 확인 24개(예시). `gcms_samples_max`가 있으면 남은 예산으로 검사한다(G-BUDGET) |

## 4. 요인 공간과 현 최적 조건

### 4.1 들어오는 요인

| 조건 | 처리 |
|---|---|
| 승인된 C INTERPRETATION v1에서 Python 판정이 POSITIVE이고 판정 보류가 없는 조건의 요인 + 연구실 범위가 있음 + `granularity == "shelf"`(탱크 키는 `tank_per_shelf`일 때만) + `factor_steps`에 설정 간격이 있음 | `SearchDimension(origin="C_POSITIVE")` |
| NEGATIVE, UNDETERMINED, "작기 상한 초과", 방 단위, 식물 단위, 연구실 설정값 없음 | 넣지 않는다. `SearchSpace.excluded`에 사유와 함께 기록한다 |
| 상한 | `max_factors = 3`(예시). C 작기 상한 4 때문에 실제로는 1~2개다. 넘으면 C 바람직도 차이(처리 − 대조군)가 큰 순서로 고른다 |
| 0개 | NEXT_ROUND v2를 만들되 권고는 STOP(`NO_CONFIRMED_FACTOR`)이고, 허용 옵션은 STOP과 ADJUST_TARGET뿐이다. "상한 초과 요인으로 C 추가 작기"는 D 범위 밖이라 안내문으로만 보인다 |
| 1개 | 수준 최적화다. 기저는 {z, z²}이고 상호작용 항이 없다. 배치와 나머지 장치는 같다 |
| 2~3개 | 조합 최적화다. 쌍별 상호작용 z_j·z_l을 더한다 |

C 판정은 식물 단위 구간으로 낸 것이다. 그래서 1차수 소급 단위 분석(4.3절)에서 C의 유의 효과 구간이 0을 포함하면 그 요인에 `PLANT_LEVEL_DEPENDENT` 플래그를 단다. 이 플래그는 NEXT_ROUND v2에서 CONTINUE를 고를 때 확인(`flag_acks`, 사유)이 필요하다.

### 4.2 범위, 간격, 고정 조건

- 차원마다 허용 범위 [lo, hi]를 다음 식으로 정한다.
  ```
  lo = max(lab.lo, ev.lo − 0.1·w),  hi = min(lab.hi, ev.hi + 0.1·w),  w = lab.hi − lab.lo
  ev = [min, max] of (C SelectedCondition.source_levels ∪ {control_value, treatment_value})
  ```
  - lab은 `lab_range(form, key)`로 찾는다.
  - 문헌 수준은 확실성 높음·중간 묶음의 것만 쓴다(C `select`와 같은 변환).
  - 시험한 값을 ev에 넣어 시험점이 늘 범위 안에 있게 한다.
  - 농장 범위는 없다(`farm_range=None`으로 기록, 명세 C5는 아직 적용하지 않음).
- 설정 간격 `factor_steps`는 입력 데이터다. 예시: PPFD 10 µmol m⁻² s⁻¹, 원적색 비율 0.01, EC 0.1 mS/cm, pH 0.1, 광주기 0.5 h. 격자와 수정안 검사는 이 간격에 맞춘다(G-GRAN).
- 정규화 좌표는 z_j = (x_j − x_j⁰)/w_j다. x⁰은 0차수 설정값이므로 대조군에서 z = 0이다.
- 탐색하지 않는 설정값(방 단위 포함)은 모두 0차수 값이다. `SearchSpace.fixed_setpoints`에 기록하고 E에 넘기는 적용 범위(`ValidityDomain.fixed_conditions`) 재료로 쓴다.
- 원적색은 PPFD에 대한 비율(`fraction_of_ppfd`)이다. PPFD도 차원이면 원적색 절대 광량이 함께 움직인다. 모형은 설정값(비율)을 그대로 변수로 쓰고, 이 결합은 상호작용 항이 흡수한다고 보고서에 경고를 단다.
- `SearchSpace` v1은 NEXT_ROUND v2에서 만들어 승인한다. D 안에서는 바꾸지 않는다(ADD_FACTOR 없음).

### 4.3 처리 등록부와 1차수 소급 판정 (NEXT_ROUND v2)

1. **등록부** `d/treatments.json`을 만든다. `TRT001`은 대조군이다. 그다음은 C 조건이다. C 조건의 `treatment_value`에는 채택한 에이전트2 수정안이 이미 반영되어 있다. POSITIVE가 아닌 C 조건도 등록한다. 대리 모델에서는 빼지만 분산 합동 추정에는 쓴다(5.2절).
2. **소급 판정.** C 잠금 사본으로 8.1~8.3절의 단위 분석과 합격 판정을 C 1차수에 적용한다. 함수는 D와 같은 것을 쓴다.
   - 조건마다 그 교차 쌍(2작기)을 하나의 차수 자료로 본다. 대조군은 C의 모든 작기로 판정한다.
   - 합격 기준은 C 자료를 보기 전에 TARGET v1에서 승인했으므로, 소급 적용이 사후 끼워 맞추기가 아니다.
   - 결과는 NEXT_ROUND v2 산출물의 `acceptance_history`에 넣어 승인과 함께 동결한다.
   - C INTERPRETATION v1의 결론(식물 단위)은 고치지 않는다.
3. C 뒤 자유도는 ν = 2(사전만, t₀.₉₇₅ = 4.30)다. 그래서 소급 MEETS는 드물다.

### 4.4 현 최적 조건

**2차수 첫 현 최적**은 4.1절에서 자격을 얻은 C 조건 가운데 FAILS가 없는 것 중에서 고른다. 순서는 다음과 같다.
1. 소급 판정 등급(MEETS > BORDERLINE)
2. 소급 단위 분석의 바람직도
3. `condition_id`

모두 FAILS이면 현 최적은 대조군이고, 차수는 {CTL, CAN, CAN2}다.

현 최적의 상태는 세 가지다.

| 상태 | 조건 | 의미 |
|---|---|---|
| CONFIRMABLE | MEETS 1회 이상, FAILS 없음 | 후보 선택은 EXPLOIT(6.4절) |
| PROVISIONAL | MEETS 없음, FAILS 없음 | 후보 선택은 FEASIBILITY_SEEK. 비교 기준과 연결 처리 역할만 하고 E로 보낼 수 없다 |
| CONTROL | 비대조군 현 최적 없음 | {CTL, CAN, CAN2} 배치 |

**차수 k 판정 뒤 갱신**(동결된 판정만 쓴다. 위에서부터 처음 맞는 것):
1. INC가 이번 차수에서 FAILS였으면(또는 FAILS 이력이 생겼으면) 강등한다. **탐색 공간 안**(탐색하지 않는 설정값이 모두 0차수 값과 같은) 측정 비대조군 처리 가운데 FAILS 이력이 없고 최근 판정이 MEETS나 BORDERLINE인 것 중에서 합동 바람직도(8.4절 2차 추정)가 가장 큰 처리를 고른다. 없으면 CONTROL이다. POSITIVE가 아닌 요인을 바꾼 C 조건은 소급 판정은 받지만 현 최적·확인·확정 대상이 아니다(검토 stop-F3, `space.in_space_ids`).
2. 비교가 BETTER이고(8.3절), 등급(CAN) ≥ 등급(INC)이고, CAN이 FAILS도 HELD도 아니면 CAN으로 바꾼다.
3. 현 최적이 CONTROL이었으면, 대조군 대비 BETTER이고 FAILS가 아닌 후보 가운데 합동 바람직도가 큰 쪽을 고른다.
4. 그 밖이면 유지한다. 교체 문턱(확률 0.9와 ΔD ≥ 0.02)은 잡음 때문에 현 최적이 오가며 재현이 늦어지는 것을 막는다.

## 5. 대리 모델 (후보 선택과 예측 등록 전용)

판정에는 대리 모델을 쓰지 않는다. 판정은 8장의 측정 모형으로만 한다. 그래서 판정은 대리 모델의 형태 가정에 기대지 않는다.

### 5.1 식

결과 o마다 따로 적합한다. 결과는 다음과 같다.
- 모형화하는 목표 성분 각각의 log 상대 조성(%)
- `FRESH_WEIGHT`(log 주당 g)
- `INTENSITY`(목표 성분 절대 함량 합 µg/g FW의 log)

강도는 성분별 사후 표본을 더해서 만들지 않는다. 결과 사이 공통 변동을 무시한 합은 분산을 과소 추정하기 때문이다.

```
ȳ_{u,o} = α_{run(u),o} + s_o·1[shelf(u)=S2] + β_oᵀ φ(z_{set(u)}) + e_{u,o},   e ~ N(0, v_{u,o})
v_{u,o} = ω_o² + ψ_o² / m_{u,o}                         (8.1절 합동 추정값)
φ(z)   = [z_j] ∪ [z_j²] ∪ [z_j·z_l (j<l)]              (요인 1·2·3개에서 기저 2·5·9개)
```

작기 효과 α와 선반 효과 s는 평평한 사전을 둔 방해 모수다. 사영으로 적분해 없앤다.

```
W = diag(1/v_u),  N = [작기 더미 | 선반 열],  W̃ = W − W N (NᵀWN)⁺ NᵀW
Σ_β = (Φᵀ W̃ Φ + Σ₀⁻¹)⁻¹,   m_β = Σ_β (Φᵀ W̃ ȳ + Σ₀⁻¹ m₀)
```

예측값(대조군 기준값 p̄^대조, ȳ^대조는 대조군 단위의 합동 최소제곱 평균이고 스냅숏에 고정한다):

```
조성   p_k(x) = p̄_k^대조 · exp(f_k(x))              (검출 한계에 묶인 성분은 대체값으로 고정)
거리   d(x)   = Aitchison(p(x), 목표)                (목표 성분 부분조성, C의 _aitchison과 같은 정의)
수량   y(x)   = ȳ^대조 · exp(f_FW(x))
강도비 I(x)   = exp(f_INT(x))                          (같은 차수 대조군 대비)
바람직도 D(x) = clip(1 − d(x)/(k·d(0)), 0, 1)^0.6 · clip((y(x) − y_floor)/(r·ȳ^대조 − y_floor), 0, 1)^0.4
              k = 2, r = 1.2 (예시), y_floor = yield_floor_g_per_plant, 가중치 0.6·0.4 (사용자 결정)
```

향 거리는 성분별 log 이동의 2차식이다. 그래서 성분 반응이 직선이어도 거리에는 내부 최솟값이 생길 수 있다. 명세처럼 log 향 거리 하나를 직접 모형화하지 않는 이유가 이것이고, C와 문헌 효과가 모두 성분 단위라는 점도 이유다.

### 5.2 입력

| 입력 | 쓰는 법 |
|---|---|
| C·D 모든 승인 잠금 사본의 단위 평균 | 가능도로 쓴다. 단, D 요인 밖의 설정값이 0차수와 다른 칸(POSITIVE가 아닌 C 조건의 처리 칸)은 뺀다. 모형에 없는 요인 편차가 생기기 때문이다. 쓸 수 있는 칸이 2개 미만인 작기와 HELD 단위도 뺀다. 뺀 칸과 사유는 스냅숏에 기록한다 |
| 뺀 칸 | 8.1절의 분산 합동 추정에는 그 처리의 고정효과로 남긴다 |
| C 보고서의 lnRR·신뢰구간 | 쓰지 않는다. 같은 식물 자료에서 나온 값이라 이중 계산이 된다. 일치 확인 표에만 쓴다 |
| 근거 DB v2 묶음 | 기본으로 쓰지 않는다(5.3절) |
| 0차수 | 쓰지 않는다 |

강도와 절대 함량은 잠금 사본의 `GcmsRow.conc`에서 다시 계산한다. 검출 한계 미만은 검출 한계 × 0.5(예시)로 둔다.

**검출 한계에 묶인 성분(`LOD_BOUND`):** 승인한 C·D 시료의 50%(예시) 미만에서만 검출된 목표 성분이다. 이런 성분은 모형화하지 않고 대체값(`below_lod_relative_pct × lod_replacement_factor`)으로 고정한다. 그리고 거리 하한 d_floor(8.5절)와 거리 지배 진단에 쓴다.

### 5.3 사전 (모두 예시)

| 모수 | 사전 |
|---|---|
| 1차 β | N(m₀, 1.0²), 기본 m₀ = 0 |
| 2차 β | N(0, 0.5²) |
| 상호작용 β | N(0, 0.5²) |

- 기본값은 `prior_source = "LAB_ONLY"`다. 곡률 사전 때문에 시험한 수준에서는 예측 불확실성이 0에 가깝고, 시험하지 않은 방향으로 갈수록 2차로 커진다. 예를 들어 요인 1개, 수준 0과 z₁뿐이면 곡률에서 오는 예측 sd는 |z(z − z₁)|·0.5다.
- 선택 사항 `LAB_PLUS_LITERATURE`:
  - m₀ = (묶음 `pooled_lnrr` × 평균 할인 가중치) / z^C × 0.5(축소), sd = max(|m₀|, 0.3)이다. z^C는 C 처리 수준의 정규화 좌표다.
  - 확실성 높음·중간 묶음만 쓴다. 확실성은 **v1 값(`certainty_before`)**을 쓴다. v2 확실성은 C 실측으로 이미 올라가 있어 이중 계산이 되기 때문이다.
  - 문헌은 함량 기준일 수 있어 상대 조성과 어긋날 수 있으므로(STATUS L2) 축소한다.
  - 이 선택은 민감도 검사(6.7절)에만 쓴다.

### 5.4 불확실성과 수치 처리

- **분산 불확실성:** ω²는 척도 역카이제곱(자유도 ν, 8.1절)에서 뽑는다. 몬테카를로 표본은 1,024개(분산 표본 64 × 계수 표본 16, 예시)다. 분산 표본마다 사후를 정확히 다시 계산한다(기저 9개 이하라 비용이 작다).
- **결과 사이 상관:** 0으로 둔다. 가정이며 13장에 적는다.
- **대조군 기준값의 불확실성:** p̄^대조, ȳ^대조는 점추정으로 고정한다. 결합 확률 계산에는 들어가지 않는다(13장).
- **원장 예측:** 모형 불확실성에 그 차수 설계에서 생길 관측 잡음을 더한다. 유든 대비라면 4/3·v다.
- **Cholesky:** 실패하면 jitter를 1e-10부터 10배씩 1e-4까지 키운다. 그래도 실패하면 `MODEL_FAILED`로 두고 후보를 내지 않는다(명세 H08 대응). 정지 규칙에서는 후보 없음으로 처리한다.
- **표본 시드:** `model_version` 해시의 앞 8바이트다. 격자는 4,096점 단위로 나눠 벡터 계산한다.
- **설정 하나 빼고 예측(LOSO):** 대조군이 아닌 설정마다 그 설정을 빼고 다시 적합한 뒤 그 설정의 대조군 대비 대비를 예측해 z를 계산한다.
  - |z| > 2.5인 설정이 있으면 `MODEL_WARNING`이고 보수 모드(6.4절)로 들어간다.
  - 설정이 4개 미만이면 `INSUFFICIENT`로 표시만 한다.
  - 포함률이 낮아도 구간을 자동으로 넓히지 않는다.
- **원장 보정 통계**(포함률, Wilson 구간, 평균 z): n ≥ 10일 때만 판단에 쓴다. 이때 OVERCONFIDENT면 보수 모드로 간다. n < 10이면 INSUFFICIENT로 표시만 한다.
- `model_version` = SHA-256(정렬 JSON: 사용한 잠금 승인 ID, `SearchSpace` 버전, 기저, 사전, 분산 추정, `LOD_BOUND` 집합, 시드).

### 5.5 명세 4.5와의 관계

| 명세 4.5 | 이 설계 | 이유 |
|---|---|---|
| GP 3개(`yield_fw`, `log(aroma_distance)`, `log(intensity)`), ARD-RBF, 초모수 격자, 성분별 GP 없음(B21) | 성분별·생체중·강도 베이지안 선형 회귀(유한 기저 다항 커널 GP에 해당). 거리와 바람직도는 파생값 | 서로 다른 설계점이 3~7개라 길이 척도를 추정할 수 없다. 거리는 조성의 2차 함수라 성분별로 모형화해야 곡면이 나온다 |
| `SurrogateBundle.fit/predict/sample/version/diagnostics` | 같은 이름의 함수로 둔다 | 설계점이 10개(예시)를 넘으면 GP로 바꿔 끼울 수 있게 |
| `prior_mean` 훅 | `prior_source`, 기본 끔 | 이중 계산과 측정 기준 차이 |
| 앵커 차수 효과 δ_k | 작기 고정효과(사영) | 유든의 한 작기에는 대조군이 없다 |
| 잡음 = 반복 분산/n + noise_floor | ω² + ψ²/m(단위) | 가반복 방지 |
| LOO 포함률 < 0.6이면 H08, FINALIZE 끔 | LOSO는 표시하고 보수 모드로만 쓴다. 수치 실패면 후보 없음 | 점 3~5개로 LOO 포함률을 쓰면 늘 H08이 난다 |
| 결합 `p_feasible`(강도 제약) | 결합 `p_meet`(합격 기준 3개) | 판정과 같은 기준이어야 한다 |

## 6. 후보 생성·선택

### 6.1 신뢰 영역

- 요인 j마다 시험 수준 집합 L_j를 둔다. 측정했고 HELD도 FAILS도 아닌 처리(대조군 포함)의 수준이다. 신뢰 영역은 다음과 같다.
  ```
  T_j = [min L_j − ρ·w_j, max L_j + ρ·w_j] ∩ [lo_j, hi_j]
  ```
- 현 최적을 중심으로 한 반경 대신 요인별 시험 범위를 쓴다. 그래야 C에서 따로 시험한 수준들의 조합 (a₁, b₁)을 외삽이 아니라 가법 보간으로 고를 수 있다.
- ρ는 처음 0.25이고, 0.1~0.4 사이에서 갱신한다(예시).
  - 직전 후보가 BETTER면 ρ ← min(0.4, 1.5ρ)
  - WORSE이거나 원장 SURPRISE면 ρ ← max(0.1, 0.5ρ)
  - 그 밖이면 그대로다
  - 갱신 이력은 `TrustBox.history`에 남긴다.

### 6.2 격자와 하드 필터

격자는 T_j 안의 설정 간격 전 격자다. 상한 20,000점(예시)을 넘으면 간격의 정수배로 균등하게 성기게 한다. 무작위 풀은 쓰지 않는다. 그래서 실행 가능한 값만 나오고 재현할 수 있다.

하나라도 걸리면 그 점을 버리고 `blocked_by`에 기록한다.

| 필터 | 조건(예시) | 명세 |
|---|---|---|
| RANGE | 허용 범위 밖 | G-RANGE |
| TRUST | 신뢰 영역 밖 | — |
| EXTRAP | 측정 설정까지의 최소 정규화 유클리드 거리 e(x) > 0.5 | 4.5 7번 |
| SAFETY | 부작용 규칙(데이터): SE-TIPBURN = EC ≥ 2.4 mS/cm 그리고 PPFD ≥ 350 | SE-TIPBURN |
| DUPLICATE | 측정 설정과의 정규화 거리 < 0.05 | 4.5 4번 |
| GRANULARITY | 방 단위 키, `tank_per_shelf=False`일 때 탱크 키, 간격 격자 밖 | G-GRAN |
| SETPOINTS | 0차수 설정값에 덮어쓴 전체 설정값이 `Setpoints` 기본 범위·연구실 범위를 벗어남(야간 ≤ 주간 기온 포함) | G-RANGE |

모든 후보가 막혀도 명세 R26처럼 1회 재생성하지 않는다. 바로 `NO_CANDIDATE`로 정지 규칙에 넘긴다(H11).

### 6.3 점마다 계산하는 값 (같은 사후 표본으로 결합 계산)

```
F_s(x)   = 1[d_s ≤ aroma_distance_max] · 1[y_s ≥ yield_min_g_per_plant] · 1[I_s ≥ intensity_min_ratio]
p_meet   = mean_s F_s(x)                                    (결합 확률, 독립 곱 금지)
Δ_s(x)   = D_s(x) − D_s(x_INC)                              (같은 표본의 현 최적과 짝지음)
cEI      = mean_s [ max(0, Δ_s(x)) · F_s(x) ]               (명세 MIN 형태의 MAX판. 추론한 형태)
개선 평균 = mean_s Δ_s(x),  P(Δ > 0.02)
D 평균·10%·90% 분위, 지표별 평균과 80% 구간, 최대 log 사후 sd, e(x), 바뀐 요인 수
```

### 6.4 선택 규칙 (결정론, 사전식)

| 모드 | 조건 | 규칙 |
|---|---|---|
| EXPLOIT | 현 최적이 CONFIRMABLE | `p_meet ≥ 0.3` 가운데 cEI 최대 |
| FEASIBILITY_SEEK | 현 최적이 PROVISIONAL 또는 CONTROL(실측 MEETS 현 최적 없음, 명세 4.5) | `p_meet` 최대. 차이 0.01 안이면 cEI 큰 쪽 |
| 두 번째 후보 | 현 최적이 CONTROL | 첫 후보에 사후 평균을 단위 2개 잡음으로 가상 관측해 넣고(kriging believer, 베이지안 선형에서는 계수 사후의 순위 1 갱신) 같은 규칙으로 다시 고른다 |

- **동률:** 1e-6 안이면 e(x)가 작은 점, 그다음 현 최적 대비 바뀐 요인 수가 적은 점, 그다음 설정값 사전순으로 정한다.
- **보수 모드**(`MODEL_WARNING`, 또는 n ≥ 10이고 원장 OVERCONFIDENT):
  - 이번 선택에 한해 ρ를 절반으로 줄인다.
  - 최대 log 사후 sd > 0.30인 점을 버린다.
- **자격 있는 점이 없을 때:** EXPLOIT에서 `p_meet ≥ 0.3`인 점이 없으면 `NO_CANDIDATE`다.
- **실현 가능성이 낮을 때:** 격자 전체의 `p_meet` 최대(pf*)에 따라 다음처럼 한다(8.6절 규칙 1).
  - pf* < 0.05: 즉시 목표 조정을 권고한다.
  - pf* < 0.2: 후보는 내되 `FEASIBILITY_LOW` 플래그를 단다.
  - 그래서 `p_meet`가 모두 0인 상태에서 후보를 임의로 고르는 일은 없다.

### 6.5 플래그 (순위와 판정을 바꾸지 않는다)

| 플래그 | 기준(예시) | 확인(`flag_acks`) 필요 |
|---|---|---|
| CR-EXTRAP | 0.3 < e(x) ≤ 0.5 | CONTINUE 때 필요 |
| CR-BOUNDARY | 허용 범위 경계 5% 안 | — |
| CR-MEAS | 목표 성분 예측 함량 < 검출 한계 × 3 | — |
| CR-UNCERTAIN | 최대 log 사후 sd > 0.30(보통 모드) | — |
| POWER | 개선 평균 < 한 차수 검출 가능 바람직도 차이(6.6절) | — |
| FEASIBILITY_LOW | 0.05 ≤ pf* < 0.2 | — |
| SENSITIVE_CHOICE | 민감도 검사에서 후보가 간격 1칸 넘게 바뀜(6.7절) | CONTINUE 때 필요 |
| AROMA_SCORE_INSENSITIVE | 신뢰 영역 격자에서 향 점수 평균의 폭 < 0.25 × 수량 점수 평균의 폭 | — |

검토(2026-12-12, safety-F04)에서 더한 플래그. 에이전트2 수정안이나 연구원 직접 수정으로 바뀐 후보 점에만 붙는다.

| 플래그 | 기준(예시) | 확인(`flag_acks`) 필요 |
|---|---|---|
| CR-UNCERTAIN(수정 점) | 보수 모드에서 수정 점의 최대 log 사후 sd > `posterior_sd_flag` | CONTINUE 때 필요 |
| LOW_P_MEET | EXPLOIT 모드에서 수정 점의 `p_meet` < `p_meet_min` | CONTINUE 때 필요 |
| SENSITIVITY_NOT_COMPUTED | 수정 점에는 6.7절 민감도 검사를 다시 하지 않음 | — (표시만) |

### 6.6 한 차수 검출 가능 바람직도 차이

귀무(대비 평균 0) 표본으로 그 차수 설계(유든 4/3 또는 교차 1)의 대비 분산을 쓰고, 몬테카를로로 sd(ΔD)를 구한다. 검출 가능 차이는 다음과 같다.

```
MDE_D = (t₀.₉₇₅(ν) + t₀.₈(ν)) × sd(ΔD)
```

ν는 8.1절의 자유도다. 이 값은 POWER 플래그와 정체 기준에 쓴다.

### 6.7 민감도 검사 (표시. 결과가 다르면 SENSITIVE_CHOICE)

1. 곡률·상호작용 사전 sd를 ×0.5, ×2로 바꿔도 같은 후보(간격 1칸 이내)인가.
2. `LAB_PLUS_LITERATURE`로 바꿔도 같은가.
3. `LOD_BOUND` 성분을 거리 계산에서 빼도 같은가(미량 성분의 거리 지배, STATUS L13).

### 6.8 연구원에게 보이는 것

- 후보 상위 10개 표: 설정값, 지표별 평균과 80% 구간, D 평균과 분위, `p_meet`, cEI, e(x), 플래그, `blocked_by` 집계
- 향 거리 평균 대 생체중 평균 파레토 표
- 신뢰 영역, 민감도, 검출 가능 차이, 모형 진단
- 후보 설명은 결정론 템플릿(`rationale_template`)이다. LLM은 수준, 획득값, 탐색 범위, 칸 배분을 만들지 않는다.

## 7. 에이전트2·에이전트3 역할과 검증

에이전트1은 D에서 쓰지 않는다(단계안 6장). 명세의 S06·S07·S12·S13과 `CR-MECH`는 D에서 돌리지 않는다. 에이전트 호출은 `herb_ai/stage_d/slots.py` 한 곳에서만 한다(명세 D12에 가깝게).

### 7.1 에이전트2 (S18, 단계안 13번, C 결정 5를 D로 넓힘)

- **호출:** 차수마다 1회, NEXT_ROUND 검수지를 만들기 직전에 부른다(명세 AG26 잠정 (a)). CONTINUE가 허용 옵션에 있을 때만 부른다. 운영 조절(OPERATION)은 하지 않는다. 실패하면 "초안 없음"으로 진행한다(H10, 결정론 후보 그대로).
- **입력:**
  - 탐색 공간, 신뢰 영역, 연구실 범위, 설정 간격, 부작용 규칙
  - CTL·INC·CAN 설정값(CTL·INC는 잠금 표시)
  - 후보 상위 5개 표
  - 허용 근거 ID: D 요인의 승인 묶음 ID(근거 DB v2), 그 요인 C 조건의 효과 ID `EFF:C{i}:…`, 승인된 이전 D 차수의 `EFF-D:…`
  - 직전 INTERPRETATION이 **승인된 뒤에만** 넘기는 `feedback_to_agent2`
  - 자기의 지난 예상 채점 결과
- **출력 스키마 `RoundAgent2Draft`**(`extra="forbid"`, `allow_inf_nan=False`, 모든 키 필수·null 허용, 금지 필드 이름 없음):
  ```
  modifications: [{arm_id, factor_code, value, unit, evidence_ids, rationale}]
  expected:      [{arm_id, outcome, direction, magnitude_pct, evidence_ids, rationale, for_modifications}]
  ```
  `for_modifications`는 이 예상이 전제한 수정안의 순번(`M0`, `M1`, …)이다. `outcome`은 모형화하는 목표 성분 ID, `FRESH_WEIGHT`, `INTENSITY` 가운데 하나다.
- **Python 검증 `check_round_agent2`.** 어긴 항목은 버리고 사유 코드를 남긴다. AI 수치를 고쳐 쓰지 않는다.

| 사유 코드 | 조건 |
|---|---|
| ARM_LOCKED | CTL·INC(또는 확인 대상)에 대한 수정 |
| UNKNOWN_ARM / UNKNOWN_FACTOR / ROOM_FACTOR | 없는 처리, 탐색 공간 밖 요인, 방 단위 키 |
| UNIT_MISMATCH | 단위가 다름 |
| NON_FINITE | NaN·무한대(스키마에서 먼저 막음) |
| UNGROUNDED_SETPOINT | 근거 ID가 비었거나 허용 집합 밖 |
| OUT_OF_RANGE / OUT_OF_TRUST_REGION / SAFETY_RULE / EXTRAPOLATION_LIMIT / TOO_CLOSE_TO_MEASURED | 6.2절 필터와 **같은 함수**로 수정된 점을 검사 |
| RESOLUTION | 간격 격자 밖 값. 반올림해 주지 않고 버린다 |
| NO_CHANGE | 결정론 후보와의 차이 < 간격/2(C의 `==` 비교를 고침) |
| DUPLICATE_FACTOR_EDIT | 같은 요인의 수정안이 2개 이상이면 그 요인 것을 모두 버림 |
| TOO_MANY_MODIFICATIONS | 3개(예시) 초과분 |
| NUMBER_IN_RATIONALE | 근거 문장에 숫자가 있음 |
| EXPECTATION_NO_EVIDENCE | 예상의 근거 ID가 빔(C `check_agent2`가 빈 목록을 통과시키던 빈틈) |
| UNKNOWN_EVIDENCE / UNKNOWN_OUTCOME / UNKNOWN_MODIFICATION / DUPLICATE_EXPECTATION | 허용 밖 ID, 알 수 없는 결과, 버려졌거나 없는 수정안 전제, 같은 (처리, 결과, 전제) 중복 |
| MAGNITUDE_OUT_OF_BOUNDS | \|magnitude_pct\| > 300(예시) |
| DIRECTION_MAGNITUDE_MISMATCH | 방향과 크기 부호가 어긋남. UP은 > 0, DOWN은 < 0, NONE은 null 또는 \|크기\| ≤ 5%(예시). 검토 safety-F10에서 더함 |

검토(2026-12-12)에서 바꾼 검사:
- `UNGROUNDED_SETPOINT`는 전체 허용 집합이 아니라 **그 요인 자신의** 근거 ID를 하나 이상 요구한다(safety-F05).
- 6.2절 필터는 제안 값과 간격 격자로 반올림한 값(등록부가 저장하는 값) **둘 다**에 적용한다(safety-F01).
- 근거 문장 숫자 검사는 알려진 ID와 D ID 모양만 지우고 숫자를 센다. `EC2.4`·`PPFD350` 같은 토큰의 숫자도 숫자로 센다(safety-F03).

- **채택(NEXT_ROUND v(k) 수정 항목, 사유 필수):**
  - `accept_modifications[{modification_id, reason}]`: 에이전트2 수정안을 고른다.
  - `set_candidate_value[{factor_code, value, reason}]`: 연구원이 직접 후보 값을 바꾼다. "AI 검증 전 연구원 수정" 표시를 단다.
  - 메타 옵션이 CONTINUE일 때만 받는다.
  - 채택 뒤 Python은 합친 점을 6.2절 필터로 다시 검사하고, **같은 모델 스냅숏으로** 다시 채점한다(cEI, `p_meet`, 순위). 그리고 `next_round.json`과 등록부를 다시 쓴다. 실패하면 직전 결과를 유지하고 승인을 거부한다.
- **예상 결과 등록(DESIGN v(k+1)):**
  - `for_modifications`가 채택한 수정안 집합과 **정확히 같은** 예상만 `REGISTERED`로 등록한다. INC 예상은 전제가 빈 목록이어야 한다.
  - 다르면 `NOT_SCORED_CONDITION_MISMATCH`로 등록만 하고 채점하지 않는다.
  - 연구원이 직접 값을 바꾼 후보의 예상은 모두 미채점이다.
- **채점:** C의 `score_expectations`를 처리별로 걸러 쓴다(그 차수의 대조군 대비 효과와 보수 신뢰구간 기준). 원장 채점(8.4절)과는 다른 층으로 보고서에 둔다.

### 7.2 에이전트3 (S10·S11, 단계안 14번)

- 비대조군 처리마다 기록 1개를 쓴다. 스키마는 `RoundJudgmentDraft.records[]`다.
  ```
  {arm_id, judgment, acceptance_status, comparison, evidence, counter_evidence, feedback_to_agent2, statement, cited_numbers}
  ```
  현 최적 비교를 명시 필드로 둔다. 명세 `comparison_basis`에 INCUMBENT가 없는 문제를 이렇게 푼다.
- **Python 검증 `check_round_judgments`:**
  - C `check_judgments` 규칙을 모두 쓴다: 판정 불일치, 모르는 ID, 근거 없음, 반대 근거 미기재(빈 목록이면 문장에 "없음"), 모르는 숫자 ID, 인용하지 않은 숫자, 인과 표현.
  - 다음 규칙을 더한다.
    - `judgment`·`acceptance_status`·`comparison`이 Python 값과 다르면 `JUDGMENT_MISMATCH`
    - `evidence`에는 그 처리의 `EFF-D:R{k}:{TRT}:…`, `CMP-D:R{k}:…`, `PRD-R{k}-{TRT}-…`, 승인 묶음 ID만 쓸 수 있다. 여러 요인을 함께 바꾼 처리에서 개별 요인의 C 효과 ID를 근거로 쓰면 `ATTRIBUTION_IN_COMBINATION`
    - 숫자 표 값은 표시 자릿수로 반올림한 값이고, 문장은 그 값 그대로만 쓴다
  - 모두 버려지면 "초안 없음"으로 진행한다. Python 값만으로 INTERPRETATION을 연다.
- 에이전트2 예상과 실측의 대조(명세 AG25 5단계)는 Python 채점표의 숫자 ID를 인용해서만 쓴다.
- `feedback_to_agent2`(KEEP·REVERT·CHECK_MORE)는 INTERPRETATION v(k)가 승인된 뒤에만 다음 차수 에이전트2 입력에 넣는다.
- 정지 규칙 권고는 참고 자료로만 보인다. 에이전트3은 판정, 정지, 다음 행동을 정하지 않는다.
- 처리 ID(`TRT003`, `R2-CAN`)는 기존 `_ID_TOKEN` 정규식에 걸려 숫자 대조에서 빠진다(확인함).
- 검토(2026-12-12)에서 더한 사유 코드:
  - `VERDICT_MISMATCH`: 문장에 그 처리의 Python 값과 다른 판정·합격·비교 코드가 있다(safety-F02).
  - `NEXT_ACTION_CLAIM`: 문장에 메타 옵션 코드나 결정 표현(확정 가능, 중단해야 등)이 있다. 다음 행동은 NEXT_ROUND에서 연구원이 정한다(safety-F02).
  - `NOT_OWN_NUMBER`: 다른 기록 대상 처리의 숫자 ID를 그 처리를 밝히지 않고 인용했다. 대조군 숫자는 늘 인용할 수 있다(safety-F07).
  - D 숫자 검사는 기존 `_ID_TOKEN` 대신 알려진 ID와 D ID 모양만 지운다(safety-F03). 위 줄의 처리 ID는 그대로 빠진다.

## 8. 차수 판정과 정지 규칙

### 8.1 측정 모형과 분산 (판정 전용)

**단위 평균**(선반×작기 단위마다, 승인 잠금 사본에서만 계산):
- `FRESH_WEIGHT`: 단위의 모든 식물의 log 생체중 평균
- 목표 성분 k: GC-MS 식물들의 log 상대 조성 평균(미검출 대체는 C와 같은 규칙: 검출된 성분은 측정값 그대로, 미검출 성분은 고정 대체값. 2026-12-13 통일, `herb_ai/core/composition.py`)
- `INTENSITY`: GC-MS 식물별 log(목표 성분 절대 함량 합) 평균

**합동 측정 모형 M1:** C와 지금까지의 D 작기 전부를 쓰고, 0차수는 뺀다. 설정마다 θ를 하나씩 두고 설정 사이에서 정보를 빌리지 않는다.

```
ȳ_{u,o} = α_{run(u),o} + s_o·1[S2] + θ_{set(u),o} + e,   Var(e) = ω_o² + ψ_o²/m_{u,o},   θ_대조군 = 0
```

| 분산 | 추정(모두 예시) |
|---|---|
| ψ_o²(단위 안 식물 분산) | 모든 단위의 식물 편차 합동. 자유도 Σ(m_u − 1) |
| ω_o²(선반×작기 분산) | 가중 최소제곱 잔차에서 적률법으로 ω_res² = max(0, RSS/ν_res − 평균 ψ²/m)를 구하고, 사전과 합친다: ω̂² = (ν₀·ω₀² + ν_res·ω_res²)/(ν₀ + ν_res), ν = ν₀ + ν_res. ν₀ = 2, ω₀²는 향 성분·강도 0.005, 생체중 0.0025 |
| σ_run,o²(작기 간 분산, 절대 수준 판정용) | 작기 효과 추정값 J개의 표본 분산에서 추정 분산 평균을 뺀 값(0 아래면 0, 자유도 J − 1, 근사)을 사전과 같은 방식으로 합친다. ν₀ = 2, 사전은 생체중 0.005, 성분 조성 0.0025(GC-MS 배치×성분 편향 sd 0.05의 제곱, 가상 시설 가정값) |

**자유도 회계**(C 시험 고정 장치 = 요인 1개, 2작기):

| 시점 | 단위 | 모수(작기 + 선반 + 설정) | ν_res | ν | t₀.₉₇₅ |
|---|---|---|---|---|---|
| C 뒤(NEXT_ROUND v2) | 4 | 2 + 1 + 1 | 0 | 2 | 4.30 |
| 2차수 뒤 | 10 | 5 + 1 + 2 | 2 | 4 | 2.78 |
| 3차수(탐색) 뒤 | 16 | 8 + 1 + 3 | 4 | 6 | 2.45 |

C가 2요인 4작기면 ν_res는 1에서 시작한다. 확인 차수는 +2, {CTL, CAN, CAN2} 차수는 +1이다. ν는 늘 정수다.

**t 분위수:** `t_quantile_exact(p, df)`는 정칙화 불완전 베타 함수(연분수, `math.lgamma`)로 t 누적확률을 구하고 이분법으로 푼다. 자유도 5 미만에서도 정확하다. C의 Cornish-Fisher 함수는 C 결과가 바뀌지 않게 그대로 둔다.

### 8.2 차수 판정 추정 (1차 추정, 사전 등록)

그 차수 단위만으로 M1을 맞춘다. 분산(ω̂², ψ̂², σ̂_run²)은 직전 합동값으로 고정하고, 공분산은 (XᵀWX)⁻¹다. 판정에는 늘 넓은 쪽 구간을 쓴다. 식물 단위 구간(C 방식)은 참고로 함께 내고 가반복 경고를 단다.

| 지표 | 추정 | 95% 양측 구간(예시) |
|---|---|---|
| 강도비 I | 같은 차수 대조군 대비 log 강도 대비(작기 안, 작기 효과 상쇄) | exp(대비 ± t(ν_ω)·se) |
| 생체중 y | 처리 최소제곱 평균(균형이라 선반 효과 상쇄) | 분산 = 평균 분산 + σ_run,FW²/J_r(J_r = 그 차수 작기 수), t(min(ν_ω, ν_run)) |
| 향 거리 d | 처리의 성분별 최소제곱 평균 조성과 목표의 Aitchison 거리 | 성분별 평균을 분산(평균 분산 + σ_run,comp²/J_r)과 t(min(ν_ω, ν_run)) 척도로 2,000회(시드 고정) 뽑은 거리의 97.5% 분위 q로 상한 = max(q, d̂), 하한 = min(d̂, max(0, 2d̂ − q))(기본 붓스트랩 하한). 거리는 노름이라 표본이 위로 치우쳐 백분위 하한(2.5% 분위)은 점추정과 참값보다 커질 수 있고 거짓 FAILS가 명목보다 잦다(검토 stats-D-STAT-01). 상한은 백분위 그대로 두어 보수적이다 |
| 효과 `EFF-D` | 각 처리의 대조군 대비 lnRR(성분, 생체중, 강도) | t(ν_ω) 구간 + 식물 단위 구간 |

순환 배치에서는 처리마다 작기가 다르다. 그래서 원자료 기하평균(C 방식)은 작기 효과로 치우친다. D는 늘 최소제곱 평균을 쓴다.

**순위 부족(검토 stats-D-STAT-04).** 유든 차수는 단위 6개에 모수 6개라, 단위 하나만 잃어도 선반 효과와 처리 효과가 섞여 계수 행렬 순위가 모자란다. 이때는 이전 차수(C·이전 D) 단위 전체로 맞춘 합동 M1의 선반 효과 추정값과 그 분산을 사전 관측 한 행(가중치 = 1/분산)으로 더해 다시 맞춘다. 사전의 불확실성은 (XᵀWX)⁻¹로 구간에 전파되고, 그 결과는 식물 단위 구간을 내지 않는다(추적에 남긴다). 선반 효과는 기준 선반(정렬 첫 선반) 대비라, 사전의 기준 선반이 그 차수 적합의 기준 선반과 다르면 사전을 쓰지 않는다(재확인 2026-12-12). 이전 차수가 없거나(C 소급 판정) 그래도 구간을 낼 수 없는 처리는 `HOLD_MODEL` 사유로 HELD다.

### 8.3 Python 차수 판정 값 (`RoundReport`, INTERPRETATION v(k)에서 동결)

| 값 | 정의(예시) |
|---|---|
| `acceptance[처리]` | 순서대로 판정한다. **HELD**: 유효 단위 < 2, 한 선반에만 있음, GC-MS 시료 < 계획의 75%, 시료 < 6개, 잠금 무효 가운데 하나(H02), 같은 차수 대조군 보류(`HOLD_CONTROL`), 측정 모형으로 구간을 낼 수 없음(`HOLD_MODEL`). HELD에는 늘 사유 코드가 있다. **FAILS**: d 하한 > `aroma_distance_max` 또는 y 상한 < `yield_min_g_per_plant` 또는 I 상한 < `intensity_min_ratio`(구간 전체가 불리한 쪽). **MEETS**: d 상한 ≤ 상한값, y 하한 ≥ 하한값, I 하한 ≥ 비율을 모두 충족. 그 밖은 **BORDERLINE**. 대조군의 I는 정의상 1이다 |
| `effect_judgment[처리]`(INC·CAN 대 CTL) | C 규칙과 같다. 보수 구간이 0을 포함하지 않는 핵심 효과가 있고 D_처리 > D_CTL이면 POSITIVE, 유의하지만 높지 않으면 NEGATIVE, 그 밖이나 HELD면 UNDETERMINED |
| `comparison`(CAN 대 INC, 정보용으로 INC 대 CTL) | 같은 차수 처리 평균의 다변량 t 표본(척도 = ν/χ²_ν, 공통 분산 표본, 결과 사이 상관 0)으로 D(같은 차수 대조군 기준)를 계산한다. P = P(ΔD > 0) + 0.5·P(ΔD = 0)(두 처리 모두 점수가 잘린 동률 표본은 반씩 센다, 검토 stats-D-STAT-05)가 0.9 이상이고 E[ΔD] ≥ 0.02면 **BETTER**, P ≤ 0.1이면 **WORSE**, 그 밖은 **UNDETERMINED**, 한쪽이라도 HELD면 **HELD** |
| `round_outcome` | BETTER이고 CAN이 FAILS가 아니면 IMPROVED, 비교가 HELD면 HELD, 그 밖은 NOT_IMPROVED |
| `interaction_check` | 여러 요인을 함께 바꾼 첫 처리에서, 관측 대비 − 상호작용 항 없이 이번 차수 이전 자료로 적합한 가법 예측. 구간과 함께 표시만 한다(STATUS L4) |
| `distance_dominance` | 대조군 거리에서 `LOD_BOUND` 성분의 clr 제곱차 비중. 50%(예시)를 넘으면 경고 |
| `ledger_scoring`, `expectation_scoring` | 8.4절, 7.1절 |
| 숫자 표 | `N:R{k}:{TRT}:{지표}`(예: `N:R2:TRT003:dist_hi`), 효과 `EFF-D:R{k}:{TRT}:{결과}`, 비교 `CMP-D:R{k}:{CAN}:{INC}`. 점추정은 가장 가깝게 반올림하고 구간 끝값은 바깥쪽으로(하한 내림, 상한 올림) 반올림한다. 기준을 넘지 못한 끝값이 기준값과 같게 보이지 않게 하려는 것이다(검토 stats-D-STAT-06) |

**동결:** 각 차수의 `acceptance`와 `comparison`은 INTERPRETATION v(k)와 함께 고정한다. 나중에 합동 분산이 좋아져도 소급해 고치지 않는다. **2차 추정**(모든 차수를 합친 M1 최소제곱 평균의 바람직도)은 현 최적 강등(4.4절), 확정 후보 사이 선택, E 인계에만 쓰고 차수 판정에는 쓰지 않는다.

### 8.4 예측 원장 (명세 P9 층)

- **등록 내용:** 비대조군 처리 × 지표 {성분별 Δlog 상대 조성, Δlog 생체중, Δlog 강도, Δlog 향 거리(모두 같은 차수 대조군 대비), 바람직도 D}마다 다음을 적는다.
  - 평균, sd, 80% 구간(모형 + 설계 잡음)
  - 척도, `model_version`, TARGET 승인 ID, `design_id`, `plan_hash`
  - 관측 기한 = 마지막 작기 수확 + 회신 14 + 7일(예시)

  절대 수준은 예측하지 않는다. 작기 효과를 예측할 수 없기 때문이다.
- **등록 시점:** DESIGN v(k+1)에 예측 묶음과 그 해시를 넣고, 승인 반영 직후 `d/ledger.jsonl`에 추가한다(멱등).
- **원장 형식:** 추가만 할 수 있다. 항목마다 `prev_hash`, `entry_hash` = SHA-256(정렬 JSON, 자기 해시 제외), `registered_at`이 있다.
- **등록 처리 칸의 출처:** DESIGN의 처리 칸(`RoundArm`)에 이 차수 출처(`source`: D_CANDIDATE·D_MODIFIED·RESEARCHER, `modified_by`: MOD-·RES- ID)를 적는다. 처리 등록부의 출처는 처음 등록의 것이고 승인된 등록부 해시를 지키려고 고치지 않는다(검토 safety-F06).
- **채점:**
  - z = (관측 − 평균)/sd. 등록 sd에 그 차수 설계의 관측 잡음이 이미 들어 있으므로 se_관측을 다시 더하지 않는다(더하면 z가 줄어 SURPRISE를 놓친다, 검토 stats-D-STAT-03). se_관측은 기록만 한다
  - in80, 구간 점수(α = 0.2)
  - 등급: HIT(in80), MISS(|z| ≤ 2.5), SURPRISE(|z| > 2.5), UNOBSERVABLE(HELD)
  - 목표 버전이 바뀌면 예측에 기록된 버전으로 채점하고 "비교 단절"을 표시한다.
- **SURPRISE의 결과:** 신뢰 영역을 줄인다(6.1절). 그 처리는 SURPRISE 없는 차수가 하나 더 쌓이거나 연구원이 확인(`SURPRISE_ON_FINALIST`, 사유)할 때까지 확정할 수 없다.
- **에이전트2 예상**(7.1절)은 이 원장과 다른 층이다.

### 8.5 시작 게이트와 목표 도달 가능성 (NEXT_ROUND v2, 일부는 매 차수)

| # | 검사 | 실패하면 |
|---|---|---|
| G0-1 | TARGET v3(CONFIRM), DESIGN v2, C 잠금 전부, INTERPRETATION v1, EVIDENCE_TABLE v2, `approved_db_v2()`가 유효 | 검수지를 만들지 않는다(StageError) |
| G0-2 | C 작기 전부 잠금 승인, 열린 OPERATION_EVENT 없음 | 같음 |
| G0-3 | 선반 2개, C POSITIVE 요인 ≥ 1 | 선반 수는 StageError, 요인 0개는 4.1절 경로 |
| G0-4 | 측정 절차서 해시, 재배 일수, `tank_per_shelf`가 C와 D에서 같음 | C 실측을 MEETS 차수로 세지 않는다(표시) |
| G0-5 | **d_floor ≤ `aroma_distance_max`** (매 차수 다시 계산), 또는 G0-4를 통과한 실측 MEETS 판정이 하나라도 있음 | 권고 ADJUST_TARGET. CONTINUE·CONFIRM_ROUND·FINALIZE는 허용하지 않는다(명세 H07) |
| G0-6 | 강도 기준점이 정해짐(`COMPONENT_SPEC`면 같은 차수 대조군, `REFERENCE_SAMPLE`면 기준 시료 총함량) | StageError |
| G-k | (k ≥ 3) INTERPRETATION v(k−1) 유효, 그 차수 작기 전부 잠금, 원장 검증 통과 | StageError |

d_floor는 `LOD_BOUND` 성분을 대체값에 두고, 나머지 목표 성분이 모두 목표와 같을 때의 Aitchison 거리다. **이 값은 수학적 하한이 아니라 "나머지 목표 성분의 비율을 지킨다"는 가정 아래의 기준 거리다**(검토 stats-D-STAT-02). Aitchison 거리는 목표 성분 사이 비율에만 의존하므로 나머지 목표 성분을 함께 옮기면 거리가 더 작아진다. 참 하한은 sqrt(Σ_{l∈L}(a_l − ā_L)²)(a = log 대체값 − log 목표)이고 LOD_BOUND 성분이 하나면 0이다(`acceptance.d_floor_infimum`, 정지 평가 gates와 추적에 함께 보인다). 하드 게이트를 참 하한으로 바꿀지는 11장 #1·#15와 함께 사용자가 정한다.

**실측 우선(검토 stop-F1).** LOD_BOUND는 C·D 전체 시료의 검출 비율로 정하므로, 한 처리만 그 성분을 검출 한계 위로 올려 MEETS를 받아도 대조군·후보 시료에 희석되어 LOD_BOUND가 될 수 있다. MEETS는 그 차수 향 거리 구간 상한이 `aroma_distance_max` 이하였다는 뜻이므로, G0-4를 통과한(충족 차수로 세는) MEETS 판정이 하나라도 있으면 G0-5를 통과로 둔다. 그래서 Eligible 처리의 FINALIZE와 확인 차수가 d_floor에 막히지 않는다.

**예시 목적 양식에서는 이 게이트가 걸린다.** 목표 4성분 가운데 하나가 0.5%인데, 가상 시설 정답 0.02 µg/g이 검출 한계 0.05 µg/g보다 낮다. 대체값 0.05%를 쓰면 d_floor = ln 10 × √(3/4) ≈ 1.99로, 상한 0.5를 넘는다. 대조군 거리는 약 2.10이다. 또 C의 원적색 처리에서 향 점수는 0.500 → 0.507로 거의 그대로였고, 바람직도 상승(0.529 → 0.607)은 수량 점수(0.577 → 0.795)에서만 나왔다(가상 시설 가정값, 잡음 없는 계산). 따라서 지금 예시로는 D의 향 최적화가 사실상 수량 최적화다. 이 내용을 11장 #1로 올렸다.

### 8.6 정지 규칙 (단계안 15번, Python 결정론, 모두 예시)

**입력**(INTERPRETATION v(k) 승인 뒤, k = 1이면 C 소급 판정. 동결된 판정만 쓴다):

| 기호 | 정의 |
|---|---|
| B_rem | `max_runs`(6) − 시작한 D 작기 수(중도 실패 포함) |
| R_rem | `max_rounds`(2) − DESIGN을 승인한 D 차수 수. 납기가 있으면 다음 차수 종료 예정이 3.5절 조건을 채워야 한다 |
| M(s), F(s), last(s) | 설정 s가 MEETS를 받은 서로 다른 차수 수(C 포함, G0-4 조건), FAILS 이력 여부, 최근 판정 |
| P(s) | s가 INC나 확인 대상으로 **사전 등록된 D 차수**에서 MEETS를 받은 적이 있는가. 처음 뽑힌 차수만으로는 확정하지 않는다(선택 편향 방지) |
| Eligible | {s ≠ 대조군: M(s) ≥ `rounds_meeting_required`(2), last(s) = MEETS, ¬F(s), P(s), 최근 차수 예측에 SURPRISE 없음 또는 확인됨} |
| e* | Eligible 가운데 2차 추정 바람직도 최선 |
| I | 4.4절 갱신 뒤의 현 최적 |
| I_conf | M(I) ≥ 요구 차수 − 1, last(I) = MEETS, ¬F(I), I ∉ Eligible(사전 등록 재현 P가 없거나 SURPRISE 확인 대기인 현 최적 포함. 검토 stop-F7: "M(I) = 요구 차수 − 1"이면 M(I)가 이미 요구 차수인데 P가 없는 현 최적이 확인 차수 대신 STOP(BUDGET)으로 간다) |
| pf* | 갱신 모형의 신뢰 영역 안 최대 `p_meet` |
| 정체 g | k ≥ 2, 이번 차수 비교가 WORSE나 UNDETERMINED(HELD 아님), 갱신 모형의 개선 평균 최대 < max(0.02, 0.5 × MDE_D). k = 1에서는 정체를 판정하지 않는다. `stagnation_rounds` = 1 |
| 후보 있음 | 6.4절 선택이 `NO_CANDIDATE`·`MODEL_FAILED`가 아님 |

**규칙**(위에서부터 처음 맞는 것):

| # | 조건 | 권고 | 사유 코드 |
|---|---|---|---|
| 0 | 승인 사슬 무효, STALE 산출물, 원장 검증 실패, 열린 OPERATION_EVENT, 잠그지 않은 작기 | 권고 없음(검수지를 만들지 않는다) | `BLOCKED` |
| 1 | G0-5 실패(d_floor > `aroma_distance_max`이고 실측 MEETS 없음), 또는 pf* < 0.05, 또는 pf* < 0.2가 연속 2회 평가(C 기반 첫 평가 포함) | **ADJUST_TARGET** | `UNREACHABLE_FLOOR` / `NO_FEASIBLE` / `LOW_FEASIBLE_TWICE` |
| 2 | I ∈ Eligible | **FINALIZE(I)** → E | `GOAL_MET` |
| 3 | B_rem ≥ 3, R_rem ≥ 1, ¬g, 후보 있음 | **CONTINUE** → 탐색 차수 {CTL, I, CAN}. Eligible이 있으면 e*를 예비 확정 후보로 기록 | `CONTINUE` |
| 4 | I_conf, B_rem ≥ 2, R_rem ≥ 1 | **CONFIRM_ROUND(I)** → 확인 차수 | `CONFIRM_INCUMBENT` |
| 5 | Eligible ≠ ∅ | **FINALIZE(e*)** → E. "더 나은 처리 미확정"을 사유로 남긴다 | `CONFIRMED_AT_CAP` / `CONFIRMED_AT_STAGNATION` |
| 6 | 그 밖 | **STOP** → 중단 보고(생장 가이드 없음, 명세 B11) | `BUDGET` / `STAGNATION` / `NO_CANDIDATE` / `NO_CONFIRMED_FACTOR` |

- **규칙 순서의 예외(검토 stop-F8):** D 요인이 0개면(4.1절, 11장 #23) 규칙 1보다 먼저 STOP(`NO_CONFIRMED_FACTOR`)을 권고한다. 규칙 1의 사유(G0-5 실패 등)는 추적에만 남기고, 허용 옵션은 STOP·ADJUST_TARGET 그대로다.
- **탐색 공간 안(검토 stop-F3):** Eligible·CONFIRM_ROUND 대상·현 최적 강등 후보는 탐색 공간 안 처리(탐색하지 않는 설정값이 0차수 값과 같은 처리)로 제한한다.
- **부작용 규칙 확인(검토 safety-F13):** `d_input.safety_rules`가 비면 SAFETY 필터가 꺼지므로 `requires_ack`에 `SAFETY_RULES_MISSING`을 넣는다. 작물 프로파일의 D 입력 양식(`templates/stage_d.<작물 프로파일>.json`)에 있는 규칙이 빠졌거나 조건이 바뀌어도(`gates.safety_rules_changed`, 재확인 2026-12-12) 같다. 규칙을 더하기만 한 입력은 묻지 않는다. CONTINUE·CONFIRM_ROUND를 고르면 `flag_acks`에 사유가 필요하다.
- HELD는 별도 규칙이 아니다. HELD 처리는 MEETS를 쌓지 못하고, HELD 비교는 정체로 세지 않는다. 그래서 위 규칙이 그대로 작동한다. 다만 보고서에 경고를 단다.
- 현 최적이 1회 충족 상태여도 CONTINUE 차수에서 다시 재현되므로 확인이 탐색과 함께 진행된다. 별도 확인 차수는 정체나 예산 부족 때만 연다.
- 대조군은 Eligible에 넣지 않는다. 대조군이 충족하고 더 나은 처리가 없으면 중단 보고에 "관행 조건이 합격 기준 충족"을 적는다.
- **명세 4.8 FINALIZE와 다른 점:** 모델 `p_feasible ≥ 0.8`, cEI < 2%, 관능 확인을 요구하지 않는다. 모형 조건은 정체 판단(g)으로 옮겼고, 관능은 E로 넘겼다. D에서 2개 차수 MEETS가 나와도 E의 독립 확인 재배를 대신하지 않는다.

**연구원 선택**(NEXT_ROUND v(k)의 `meta_option`·`meta_target`. 허용 범위는 Python이 다시 검사한다):

| 선택 | 허용 조건 |
|---|---|
| 권고 그대로 | 늘 가능(규칙 0 제외) |
| STOP, ADJUST_TARGET | 늘 가능. 권고와 다르면 사유 필수 |
| CONTINUE | B_rem ≥ 3, R_rem ≥ 1, 후보 있음, G0-5 통과. 필요한 플래그 확인(CR-EXTRAP, SENSITIVE_CHOICE, v2의 PLANT_LEVEL_DEPENDENT) |
| CONFIRM_ROUND(s) | B_rem ≥ 2, R_rem ≥ 1, s가 측정한 탐색 공간 안 비대조군 처리, ¬F(s), last(s) ∈ {MEETS, BORDERLINE}, G0-5 통과 |
| FINALIZE(s) | s ∈ Eligible일 때만. 조건 밖이면 Python이 거부한다 |

권고와 다르게 고르면 사유가 필요하고, `override_of_recommendation`을 기록한다. 연구원이 응답하지 않으면 아무것도 진행하지 않는다(MAINTAIN).

- **ADJUST_TARGET을 승인하면:** D는 멈추고 `d/adjust_target.json`(사유, d_floor, pf*, 제안: 검출 한계 미만 성분을 목표에서 빼거나 허용 거리를 조정하거나 바람직도 기준점을 다시 보기)을 남긴다. 목적 양식을 바꾸는 일은 A 단계 절차(REQUIREMENTS 재승인)이고 D 범위 밖이다. 목적 양식이 바뀌면 A·B·C·D 승인 사슬이 설계상 모두 무효가 된다는 점을 검수지에 보인다.
- **방 단위 요인:** D에 넣지 않는다. 단계안 15번의 "별도 차수"는 연구원이 요청할 때 다음 조각에서 설계한다. 그 초안은 작기 단위 ABBA 4작기 이상에 검출력 경고를 붙이는 것이다. 그때도 결과는 인과 주장 없는 관찰로만 남긴다(H06).
- **GC-MS 지연:** 기본은 대기다. 향을 반영하지 않는 설계와 예비 초안(`aroma_pending`)은 이번 범위 밖이다.

### 8.7 E로 넘기는 것 (`d/handoff_e.json`, FINALIZE 승인 뒤 `handoff`)

- 확정 처리와 대조군의 전체 설정값(단계별 일정 포함, 승인된 DESIGN에서 가져옴)
- 차수별 동결 판정 이력과 잠금 ID
- 충족 차수 수, 2차 추정 바람직도와 구간
- 정지 평가 해시와 사유
- `model_version`, E 처리(확정 처리·대조군)의 원장 예측 초안(E에서 등록·채점)
- 측정 처리 전체 목록(E 17번 변형 후보 재료)
- 적용 범위 재료: 시험한 범위, 고정 조건(방 조건, 품종 1개), 측정 절차 해시, 강도 기준점, 근거 DB 버전
- INTERPRETATION 승인 ID 사슬
- 남은 한계(13장)
- 권장 E 형태: 2작기 교차(확정 처리 대 대조군) + 관능
- 합격 판정은 `herb_ai/stage_d/acceptance.py`의 같은 함수를 E 17번이 import해서 쓴다

STOP이면 `d/stop_report.json`을 남긴다. 이것이 보고서만 담는 GUIDE_RELEASE의 입력이며, GUIDE_RELEASE 자체는 이번 범위가 아니다.

## 9. 승인·버전·사슬·폴더·번호 규칙

### 9.1 승인 종류와 버전 (새 종류 없음. NEXT_ROUND는 명세 12종의 하나다)

| 승인 | 버전 | 검수 대상(해시, 앞 승인 ID 포함) | 수정 항목과 별도 필드 |
|---|---|---|---|
| NEXT_ROUND | **v(k)** = k차수에 대한 결정(열기·확인·종료). 첫 D는 v2, 차수 상한 2면 마지막은 v4 | 직전 해석 ID(v2는 C INTERPRETATION v1, 그 뒤는 v(k−1)), EVIDENCE_TABLE v2 ID, 근거 DB v2 해시, TARGET v3 ID, `d_input` 해시, 모형에 쓴 모든 잠금 승인 ID(C + D), (k ≥ 3) DESIGN v(k) ID, 처리 등록부, `d/round{k}/next_round.json`(소급·동결 판정 이력, 현 최적, 정지 평가, `SearchSpace`, `model_version`, 신뢰 영역, 후보 표, 민감도, 플래그, 검출 가능 차이, 에이전트2 원안과 검증) | edits: `accept_modifications`, `set_candidate_value`(CONTINUE일 때만, 사유 필수). 별도 필드: `meta_option`, `meta_target`, `flag_acks[{flag, reason}]` |
| DESIGN | **v(k+1)**, 차수 k의 모든 작기를 덮는다 | NEXT_ROUND v(k) ID, `d/round{k}/design.json`(배치, 무작위화 시드·순열, 작기 번호, 측정·시료 계획, 사전 등록, `plan_hash`, 원장 예측과 해시, 등록 예상 결과) | 없음. 고칠 것이 있으면 거부하고 NEXT_ROUND를 다시 연다 |
| OPERATION_EVENT | 작기 n × 100 + i(작기당 99건) | B 규칙 그대로, 앞 승인 DESIGN v(k+1) | B 규칙 그대로 |
| DATA_LOCK | 프로젝트 전역 순번 | B 규칙 그대로 | B 규칙 그대로 |
| INTERPRETATION | **v(k)** | DESIGN v(k+1) ID, 그 차수 작기의 잠금 승인 ID, 보고서, 판정 기록, 원장 검증 결과 | 없음(C 규칙). 고칠 것이 있으면 거부하고 사유를 남긴다 |
| EVIDENCE_TABLE | D에서는 만들지 않는다 | — | v ≥ 3 검수지는 `_check_sheet`에서 거부한다. A 단계 추출을 다시 쓰는 경로를 막기 위해서다 |
| TARGET | D에서는 만들지 않는다 | — | v ≥ 4 검수지 거부(`feasibility_{v}.json` 경로 차단) |

`meta_option`·`meta_target`·`flag_acks`는 edits로 받지 않는다. edits로 받으면 `apply_review`가 결정을 APPROVED_WITH_EDITS로 강제하기 때문이다. 대신 TARGET v3의 `cultivar_decision`과 같은 모양의 `ReviewRecord` 필드로 두고, (NEXT_ROUND, v ≥ 2) 밖에서 받으면 거부한다.

### 9.2 사슬 (예시 양식: C 4작기)

```
INTERPRETATION v1 + EVIDENCE_TABLE v2 → NEXT_ROUND v2 → DESIGN v3 → 작기 5·6·7(OPERATION_EVENT 501~·601~·701~, DATA_LOCK 전역)
  → INTERPRETATION v2 → NEXT_ROUND v3 → (CONTINUE) DESIGN v4 → 작기 8·9·10 → INTERPRETATION v3
  → NEXT_ROUND v4 (FINALIZE / STOP / ADJUST_TARGET) → handoff 또는 stop-report
```

C 시험 고정 장치(조건 1개, 2작기)에서는 D 작기가 3부터이고 이상 사건은 301~이다. 탐색 차수 하나에 연구원 승인은 NEXT_ROUND 1 + DESIGN 1 + 잠금 3 + INTERPRETATION 1 = 6건이다(이상 사건 제외).

### 9.3 무효화와 변조 감지

- `StageD.approved`는 NEXT_ROUND v ≥ 2와 INTERPRETATION v ≥ 2를 **늘 다시 해시**한다.
  - C의 `approved`는 (INTERPRETATION, 1)과 (EVIDENCE_TABLE, 2)만 다시 해시하고, B는 DESIGN·DATA_LOCK·TARGET v3 말고는 검사 없이 통과시킨다. 그래서 빠뜨리면 바뀐 보고서로도 승인이 살아 있다.
  - DESIGN v ≥ 3은 B의 `approved`가 `_current_artifact_hash` → `StageD._artifact`로 다시 해시한다. D는 여기에 "그 차수 작기 파일의 `design_review_id`가 이 승인과 같다"는 검사를 더한다.
  - D 범위(NEXT_ROUND v ≥ 2, DESIGN v ≥ 3, INTERPRETATION v ≥ 2, D 작기의 이상 사건·잠금)에서 산출물을 계산할 수 없으면 None이다(실패하면 닫는다). A·B·C 종류는 기존 경로 그대로다.
- 차수 k의 첫 작기가 시작되면 NEXT_ROUND v(k)와 DESIGN v(k+1)의 재제안·재승인을 거부한다. C의 네 장치(`_started_runs` 등)를 차수별로 둔다.
- 다음 차수의 `next-round`는 INTERPRETATION v(k)가 승인된 뒤에만 열린다. 이전 NEXT_ROUND가 FINALIZE·STOP·ADJUST_TARGET이면 열리지 않는다.
- 상위 승인(목적 양식, TARGET v3, 근거 DB v2, C INTERPRETATION v1)이 무효가 되면 그 아래 D 산출물은 STALE이다. 설정 내보내기, 작기 진행, 분석을 모두 막는다(H09). 원자료는 지우지 않는다.
- **재잠금 정책:** 어떤 차수의 INTERPRETATION이 승인된 뒤 그 차수 또는 C의 작기를 다시 잠그려면 `--force-relock`과 사유가 필요하다. 하류 승인이 모두 STALE이 된다는 목록을 먼저 보이고, 감사에 `D_FORCE_RELOCK`을 남긴다.
  - 검토(2026-12-12)에서 바꾼 점(사용자 확인 필요):
    - "지금 유효한 해석"이 아니라 **승인 기록**으로 판단한다(chain-D-CHAIN-03). 측정 자료 재등록(`import-measurements`)에도 같은 정책을 적용한다.
    - 다음 차수 작기를 시작했거나 D 종료 산출물(handoff·stop_report)이 있으면 `--force-relock`으로도 거부한다(chain-D-CHAIN-07). 이전 규칙대로면 하류가 STALE이 된 뒤 시작 뒤 재제안 거부와 겹쳐 D가 영구히 멈춘다. 이 막다른 길에서 빠져나오는 복구 절차(포기 기록, STOP 보고 등)는 정하지 않았다.
    - D 프로젝트에서는 0차수 재잠금·재등록·재분석과, D 작기를 시작한 뒤의 C 재분석·근거 갱신을 B·C 명령줄과 `StageD`가 거부한다.
    - D 작기 "시작"은 가상 시설 시작, `export-config`, `import-measurements` 가운데 처음 것이다(chain-D-CHAIN-02). `export-config`도 G-LEDGER를 통과해야 한다.
    - D 프로젝트에서 같은 검수지를 다시 반영하면 새 기록을 만들지 않고 기존 기록을 돌려준다(chain-D-CHAIN-04). 종료 산출물을 만든 뒤에는 NEXT_ROUND 재결정을 거부한다(stop-F4).
- **원장 게이트:**
  - 작기 시작 게이트(G-LEDGER)는 네 가지를 확인한다.
    1. 그 차수 모든 처리 × 지표의 예측이 원장에 있다.
    2. 사슬이 처음부터 이어진다.
    3. 예측 묶음 해시가 DESIGN 승인 산출물과 같다.
    4. `registered_at` < 작기 시작 시각이다.
  - 해석 게이트는 분석 전에 같은 검사를 한다. 실패하면 `LEDGER_TAMPERED`로 분석하지 않는다.
- **확인 비용:** 승인을 확인할 때마다 C까지 다시 해시한다. 공개 명령 1회 안에서만 쓰는 메모(명령 시작 때 비움)를 두고, 시험에서 시간을 잰다.

### 9.4 폴더·파일·번호·ID

| 항목 | 규칙 |
|---|---|
| D 작기 번호 | 전역. C 설계의 최대 작기 번호 + 1부터 |
| 작기 폴더 | `d/run<n>/`(재배·측정·잠금 파일). 승인 기록과 감사는 프로젝트 공통 |
| 차수 산출물 | `d/round<k>/{next_round,surrogate,design,report,judgments}.json` |
| 프로젝트 D 파일 | `d/d_input.json`, `d/treatments.json`, `d/ledger.jsonl`, `d/handoff_e.json`, `d/stop_report.json`, `d/adjust_target.json` |
| 이상 사건 | 작기 n × 100 + i(C와 겹치지 않음) |
| 잠금 | 프로젝트 전역 순번(지금 규칙) |
| ID | 제안 `NXT-R{k}-001`, 설계 `DSN-R{k}-001`, 작기 계획 `PLAN-R{k}-RUN{n}`, 보고서 `RPT-R{k}-001`, 처리 `TRT001`…, 차수 안 역할 `R{k}-CTL·INC·CAN·CAN2·CFM`, 효과 `EFF-D:R{k}:{TRT}:{결과}`, 비교 `CMP-D:R{k}:{CAN}:{INC}`, 예측 `PRD-R{k}-{TRT}-{지표}`, 예상 `EXP-A-R{k}-{TRT}-{결과}`, 수정안 `MOD-R{k}-001`, 모의 등록 키 `round{k}:agent2`. C의 `C{i}`·`EFF:`·`DSN-R1-001`과 겹치지 않는다 |
| 감사 사건 | `D_NEXT_ROUND_PROPOSED`, `D_SURROGATE_FIT`, `D_DESIGN_PROPOSED`, `D_LEDGER_REGISTERED`, `D_ROUND_REPORT`, `D_FORCE_RELOCK`, `D_HANDOFF_SAVED`, `D_STOP_SAVED`(C 사건 이름과 섞이지 않게) |
| 시드 | 작기 계획 `d_input.seed + n`, 배치 `d_input.seed + 1000·k`, 사후 표본은 `model_version` 해시. 가상 시설은 `seed + n × 101`, `facility_seed = seed`(C와 같음). 그래서 선반 고유 효과가 C와 D에서 같고 자료를 합칠 수 있다 |

## 10. 가상 재배 시설 변경 (정답은 모두 가정값, `herb_ai`는 import하지 않는다)

| 변경 | 내용 |
|---|---|
| 정답 변형 | `virtual_farm/truth/variants/<작물 프로파일>.<변형>.json`을 기본 정답 위에 덮어쓴다. `VirtualLab(..., truth_variant=None)`. **변형이 없으면 출력이 바이트 단위로 지금과 같다** |
| 반응 확장 | `response()`에 선택 키를 더한다(기본 0): `treatment_response_quadratic`(Σ quad·δ²), `treatment_response_interaction`([{vars:[a,b], outcome, coef}], coef·δ_a·δ_b), `treatment_response_saturation`({var:{delta_sat, outcome:coef}}, −coef·max(0, \|δ\| − delta_sat)²). 포화 항은 `delta_sat`을 C 시험 수준 이상으로 두면 C 출력이 바뀌지 않는다 |
| 성분별 잡음 | `sigma_run_compound`, `sigma_sxr_compound`(성분별 작기, 선반×작기 효과, 기본 0)를 더한다. 별도 난수 흐름 `default_rng([seed, 13])`에서 뽑아 기존 난수 순서를 보존한다. 지금 정답은 선반·작기·선반×작기 효과가 모든 성분에 공통으로 곱해져 상대 조성에서 상쇄되므로, 이 키 없이는 향 쪽 ω² 장치를 시험할 수 없다 |
| 변형 V0~V3 | V0: 기본(직선 가법, 최적이 경계) → 회귀. V1: 포화(원적색 생체중·성분, C 수준 밖에서만) → 내부 최적, 확정까지. V2: V1 + 원적색×EC 상호작용(생체중 −0.3, 첫 목표 성분 +0.2, 단위 비율·mS/cm) + 성분별 선반×작기 잡음 0.05 → 2요인 조합, 상호작용·ω² 추정. V3: 정점이 C 수준 근처(이차항) → 정체 → 확정 또는 중단 보고 |
| 변형 고정 | `virtual_farm.run --truth-variant`는 프로젝트 폴더의 `virtual_farm_variant.json`에 처음 값을 기록한다. 다른 작기에서 다른 변형을 요청하면 거부한다(C와 D가 같은 정답이어야 합동 분석이 성립한다). 작기 설정 `virtual_farm_config.json`에도 남겨 재개 때 같은 변형을 쓴다 |
| 실행 범위 | `virtual_farm/run.py`는 `StageD`를 써서 C·D 작기를 모두 찾는다. 반응 기준점은 지금처럼 0차수 설정값이다 |
| 시험용 목적 양식 | `tests/fixtures/`에 미량 목표 성분을 빼고 목표 조성을 도달 가능하게 바꾼 변형(가정값)을 둔다. G0-5를 통과하는 종단 시험용이다 |
| 감시 | 원적색 비율과 광주기는 가상 시설이 측정값을 내지 않아 감시하지 못한다. readback과 감시 허용 폭 추가는 다음 조각이다(13장) |

## 11. 구현에서 정할 결정 (잠정 결정)

**아래 결정은 모두 사용자가 아직 확인하지 않았다.** 구현은 권장값으로 진행하되, 입력 양식(`d_input`)의 값으로 바꿀 수 있게 한다. 1~3번은 구현 전에 꼭 묻는다.

| # | 결정 | 권장값 | 이유 |
|---|---|---|---|
| 1 | **예시 목표의 도달 가능성** | 검출 한계 미만인 미량 목표 성분(0.5%)을 목표에서 빼거나 `aroma_distance_max`를 다시 정한다. 바람직도 기준점 k = 2를 다시 볼지도 함께 정한다. 시험은 변형 양식으로 한다 | d_floor ≈ 1.99 > 0.5라 MEETS가 구조적으로 불가능하다. 대조군 거리 약 2.1에서는 향 점수가 거의 움직이지 않아 바람직도가 수량에 끌린다(8.5절) |
| 2 | **납기, D 작기·차수 상한** | `max_runs` 6, `max_rounds` 2. 납기를 받으면 3.5절 식으로 다시 계산한다. 대안은 5작기(탐색 1 + 확인 1) | 단계안의 "D 2~3작기"는 선반 2개 제약 전 값이다. 전체 8~13작기, 약 1.5~2.3년이 된다 |
| 3 | **C 브랜치 병합 선행** | D 구현 전에 C를 연구원이 검토하고 병합할지 정한다 | D 승인 사슬이 C 승인에 기댄다 |
| 4 | 차수 구조 | 탐색 = 유든 3작기 {CTL, INC, CAN}, 확인 = 교차 2작기 | 3.3절 |
| 5 | "2개 차수 충족"의 뜻 | 서로 다른 차수(연속 불요) + 최근 MEETS + FAILS 없음 + D 사전 등록 재현 1회. C 1차수는 G0-4 통과 때 포함. `rounds_meeting_required` 설명 "연속 충족 차수"를 고친다 | 목적 양식(연속), 단계안(2개 이상), 명세(서로 다른)가 다르다 |
| 6 | 반복 단위와 분산 | 선반×작기 단위. ω² 사전 ν₀ = 2, 향·강도 0.005, 생체중 0.0025. 작기 간 분산 사전 생체중 0.005, 조성 0.0025 | 가반복 방지. 사전과 합친 값과 t(ν)를 끝까지 쓴다 |
| 7 | 합격 판정 구간 | 양측 95%, 정확한 t(ν). 판정에는 식물 단위 구간과 단위 구간 가운데 넓은 쪽 | 오류율을 지표마다 같게 |
| 8 | 강도 기준점 | `COMPONENT_SPEC`이면 같은 차수 대조군의 목표 성분 절대 함량 합 | 예시 양식에는 기준 시료가 없다 |
| 9 | 바람직도 기준점과 하한 | 같은 차수 대조군(k = 2, r = 1.2). 바람직도에는 `yield_floor_g_per_plant`, 합격에는 `yield_min_g_per_plant` | 명세 B21, C 결정 |
| 10 | D 요인 | C에서 POSITIVE이고 보류 없는 선반 단위 요인만, 최대 3 | 단계안 13번 "효과가 확인된 요인" |
| 11 | 대리 모델 | 성분·생체중·강도별 베이지안 선형(1·2차·상호작용), `LAB_ONLY`. 문헌 사전은 민감도에만 쓰고, 쓸 때는 v1 확실성 | 설계점이 적다. 이중 계산을 피한다 |
| 12 | 신뢰 영역과 외삽 | ρ 처음 0.25(0.1~0.4, 성공 ×1.5, 실패 ×0.5), 정규화 거리 0.5에서 차단, 0.3 초과는 확인 필요, 사후 sd 0.30은 보수 모드에서만 차단 | 외삽 위험과 너무 이른 정지를 함께 줄인다 |
| 13 | 후보 선택 | CONFIRMABLE이면 EXPLOIT(`p_meet ≥ 0.3`, cEI 최대), 아니면 FEASIBILITY_SEEK(`p_meet` 최대) | 명세 4.5 |
| 14 | 비교·교체·정체 | BETTER = P ≥ 0.9 그리고 E[ΔD] ≥ 0.02. 교체 = BETTER + 등급 이상. 정체 = BETTER 없음 + 개선 평균 최대 < max(0.02, 0.5 × MDE), 1회 | 잡음 교체 방지, 검출력 반영 |
| 15 | 목표 조정 권고 | d_floor 초과 또는 pf* < 0.05면 즉시, pf* < 0.2가 2회 연속이면 권고. D는 권고하고 멈춘다 | 도달 불가능한 목표에 작기를 쓰지 않는다 |
| 16 | 다음 행동 승인 | NEXT_ROUND를 도입한다(`ReviewKind`에 추가). `meta_option`·`meta_target`·`flag_acks`는 `ReviewRecord` 필드 | 명세 R2 승인 순서. 해석과 다음 행동을 따로 거부·재승인할 수 있다 |
| 17 | 에이전트 역할 | 에이전트2는 차수당 1회 NEXT_ROUND 직전(AG26 (a))에 후보 수정안과 예상만 낸다. 에이전트3은 판정 기록. 에이전트1은 D에서 쓰지 않는다 | C 결정 5, 단계안 6장 |
| 18 | 예상 결과 두 층 | 원장 예측(Python, 80% 구간)과 에이전트2 예상(방향·크기 %, Python 채점). 채택 집합과 전제가 다르면 미채점 등록 | 명세 P9와 C 방식의 절충 |
| 19 | 원장 | 해시 사슬 추가 전용 + 작기 시작·해석 게이트 | 명세 G-LEDGER |
| 20 | 재잠금 | INTERPRETATION 승인 뒤에는 `--force-relock`과 사유가 필요하고, 하류는 STALE로 표시 | 조용한 무효화 방지 |
| 21 | 방 단위 요인 | 제외(`NOT_IDENTIFIABLE`). 별도 차수는 요청 시 다음 조각 | 방 1개 |
| 22 | ADD_FACTOR, 근거 표 갱신 | D에서 하지 않는다. 실측은 E 18번 지식 DB로 보낸다 | 예산상 "남은 차수 ≥ 2"를 채우지 못한다. 조합은 문헌 조건이 아니다 |
| 23 | POSITIVE 0개 | NEXT_ROUND v2 권고 STOP, 허용 옵션은 STOP·ADJUST_TARGET | 승인으로 기록을 남긴다 |
| 24 | 가상 시설 | 변형 V0~V3와 성분별 잡음(가정값). 기본 정답 파일은 그대로. 가정값 범위는 연구원이 정한다 | 선형 가법 정답으로는 정체·상호작용·신뢰 영역 경로를 시험할 수 없다 |
| 25 | E 형태 | 2작기 교차(확정 처리 대 대조군) + 관능 | 선반 2개로 1작기는 선반 효과와 구분이 안 된다 |
| 26 | 차수 사이 파이프라이닝 | 끔 | 현 최적이 바뀌면 먼저 시작한 작기가 무효가 된다 |
| 27 | 명세 D12 | 에이전트 호출은 `stage_d/slots.py` 한 곳. `pipeline.py`는 `slots`만 import | C보다 엄격하다. 명세와 완전히 같지는 않다 |
| 28 | 명세 반영 | 이 문서와 단계안 8장에만 적고, 명세는 사용자 확정 뒤 반영 | 단계안이 아직 초안이다 |

## 12. 구현 계획

### 12.1 순서 (조각마다 시험을 통과한 뒤 다음으로)

1. **출력 불변 리팩터:** `_plant_conc` 분리, `fit_ols`, `StageA._sheet(extra_fields)`, `ReviewKind`·`ReviewRecord` 필드, `apply_review`·`fill_sheet`의 다음 행동 필드. 기존 시험이 모두 그대로 통과해야 한다.
2. **도메인과 결정론 모듈**(`domain/round_d.py`, `stage_d/{space,layout,stats,acceptance,surrogate,acquire,stop_rule,ledger,analysis}.py`)과 단위 시험
3. **가상 시설 변형**과 C 출력 불변 회귀
4. `stage_d/pipeline.py`(실행 범위, 검수 훅)와 종단 시험(모의 LLM, SIMULATED 연구원)
5. **에이전트·LLM**(스키마, 프롬프트, 모의 분기, 검증)과 `slots.py`
6. **명령줄**(`stage_d/cli.py`, `virtual_farm/run.py`)
7. **운영 특성 시뮬레이션**, 실제 API 시험, `docs/reviews/`·`docs/STATUS.md` 기록

### 12.2 도메인 클래스 (`herb_ai/domain/round_d.py`, 모두 `extra="forbid"`, `allow_inf_nan=False`, `is_example=True`)

| 클래스 | 필드 |
|---|---|
| `TrustRegionSpec` | `init=0.25, min=0.1, max=0.4, expand=1.5, shrink=0.5, conservative_factor=0.5` |
| `SurrogatePriorSpec` | `source: Literal["LAB_ONLY","LAB_PLUS_LITERATURE"]="LAB_ONLY", linear_sd=1.0, quadratic_sd=0.5, interaction_sd=0.5, literature_shrink=0.5, literature_sd_min=0.3` |
| `VariancePriorSpec` | `nu0=2, unit_var={"aroma":0.005,"fresh_weight":0.0025,"intensity":0.005}, run_var={"aroma":0.0025,"fresh_weight":0.005,"intensity":0.005}` |
| `StopRuleSpec` | `delta_min=0.02, mde_fraction=0.5, stagnation_rounds=1, better_prob=0.9, worse_prob=0.1, better_delta=0.02, surprise_z=2.5, p_meet_adjust=0.05, p_meet_low=0.2, p_meet_min=0.3` |
| `StageDInput` | `max_runs=6, max_rounds=2, deadline: str\|None, run_cycle_days=57, gcms_turnaround_days=14, analysis_days=7, e_stage_days=135, report_days=14, gcms_samples_max: int\|None, factor_steps: dict[str,float], max_factors=3, evidence_margin=0.1, trust, extrapolation_max=0.5, extrapolation_flag=0.3, posterior_sd_flag=0.30, min_new_distance=0.05, grid_max_points=20000, prior, variance_prior, lod_bound_share=0.5, mc_variance_draws=64, mc_coef_draws=16, acceptance_draws=2000, acceptance_ci=0.95, min_sample_share=0.75, min_gcms_samples=6, max_modifications=3, stop, desirability={"aroma_ref_multiple":2.0,"yield_ref_ratio":1.2}, intensity_reference: Literal["SAME_ROUND_CONTROL","REFERENCE_SAMPLE"]="SAME_ROUND_CONTROL", safety_rules: list[dict], seed=20261214` |
| `TreatmentRecord` | `treatment_id, setting_key, setpoints: dict[str,float], d_values: dict[str,float], first_round, source: Literal["CONTROL","C_CONDITION","D_CANDIDATE","D_MODIFIED","RESEARCHER"], c_condition_id: str\|None, modified_by: list[str]` |
| `SearchDimension` | `factor_code, setpoint_key, unit, lab_lo, lab_hi, evidence_lo, evidence_hi, lo, hi, step, control_value, tested_levels: list[float], source_condition_ids, origin: Literal["C_POSITIVE"], added_in_round` |
| `SearchSpace` | `version, dimensions, fixed_setpoints, excluded: list[dict], farm_range: None, trace` |
| `TrustBox` | `radius, bounds: dict[str, tuple[float,float]], mode: Literal["NORMAL","CONSERVATIVE"], history: list[str]` |
| `UnitSummary` | `run_no, round_no, shelf_id, treatment_id, n_fw, n_gcms, n_gcms_planned, y: dict[str, float\|None], within_var: dict[str, float\|None]` |
| `VarianceEstimate` | `outcome, plant_var, plant_df, unit_var, unit_var_resid_df, unit_var_df, run_var, run_var_df, source: Literal["PRIOR","POOLED"]` |
| `OutcomePosterior` | `outcome, basis: list[str], prior_mean, prior_sd, post_mean, post_cov` |
| `SurrogateSnapshot` | `model_version, after_round, lock_review_ids, space_version, prior, variance: dict[str, VarianceEstimate], outcomes: dict[str, OutcomePosterior], lod_bound: list[str], control_baseline: {composition, fresh_weight_g}, cells_used, cells_dropped, diagnostics, status: Literal["OK","MODEL_WARNING","INSUFFICIENT","MODEL_FAILED"], seed, trace` |
| `CandidateScore` | `point, z, p_meet, cei, mean_improvement, prob_improve_delta, mean_D, D_q10, D_q90, pred: dict[str, dict], max_sd, extrapolation, changed_factors, blocked_by, flags, rationale_template` |
| `RoundModification` | `modification_id, arm_id, factor_code, setpoint_key, proposed_value, unit, evidence_ids, rationale, valid, invalid_reason, model_score: CandidateScore\|None` |
| `RoundExpectation` | `expectation_id, treatment_id, arm_id, outcome, direction, magnitude_pct, evidence_ids, for_modifications, source: Literal["AGENT2"], status: Literal["REGISTERED","NOT_SCORED_CONDITION_MISMATCH"]` (C `score_expectations`가 쓰는 속성 이름과 같다) |
| `AcceptanceEntry` | `treatment_id, setting_key, round_no, role, status, comparison, preregistered, surprise, lock_review_ids, frozen_in_review_id` |
| `StopEvaluation` | `after_round, budget, gates, settings, eligible, incumbent_id, incumbent_status, finalist_id, stagnation, mde_D, pf_star, rules: list[{rule, inputs, thresholds, result}], recommendation: Literal["FINALIZE","CONTINUE","CONFIRM_ROUND","STOP","ADJUST_TARGET"], reason_code, target_treatment, allowed_options, requires_ack, trace` |
| `NextRoundProposal` | `proposal_id, round_no, d_input_hash, search_space, treatments_hash, acceptance_history, incumbent, stop_eval, surrogate_version, trust_box, ranking, selection_mode, chosen, sensitivity, flags, power, modifications, expected, agent2_check, accepted_modifications, final_arms, trace` |
| `RoundArm` / `DRun` | `arm_id, role: Literal["CONTROL","INCUMBENT","CANDIDATE","CONFIRM_TARGET"], treatment_id, setpoints` / `run_no, round_no, shelf_arms: dict[str,str], run_dir` |
| `LedgerPrediction` | `prediction_id, round_no, treatment_id, arm_id, metric, scale, mean, sd, lo80, hi80, observe_by, model_version, target_review_id, design_id, plan_hash` |
| `RoundDesign` | `design_id, round_no, kind: Literal["EXPLORE","CONFIRM"], next_round_review_id, arms, runs, randomization, sample_plan, preregistration, plan_hash, predictions, predictions_hash, expected, trace` |
| `Interval` / `RoundEffect` | `mean, se, df, lo, hi` / `effect_id, treatment_id, outcome, lnrr, ci95, ci95_plant, df` (C `EffectEstimate`와 같은 속성 이름) |
| `ArmRoundResult` | `arm_id, treatment_id, role, units_valid, shelves, n_gcms, n_gcms_planned, ls, contrast_vs_control, plant_level, aroma_distance, fresh_weight, intensity_ratio, desirability, acceptance, acceptance_trace, effect_judgment, effect_trace, hold_reason` |
| `RoundReport` | `report_id, round_no, design_id, units, variance, arms, effects, comparison, round_outcome, ledger_scoring, expectation_scoring, interaction_check, distance_dominance, data_lock_ids, ledger_check, warnings, method_trace` |
| `RoundJudgmentRecord` | `arm_id, treatment_id, judgment, acceptance_status, comparison, evidence, counter_evidence, feedback_to_agent2, statement, cited_numbers` |
| `HandoffE` | `finalist_id, finalist_setpoints, control_setpoints, history, model_version, predictions_draft, measured_treatments, validity_inputs, stop_eval_hash, interpretation_chain, limitations` |

### 12.3 결정론 모듈 (`herb_ai/stage_d/`, `herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다)

| 파일 | 함수 시그니처 |
|---|---|
| `space.py` | `eligible_factors(c_design: Round1Design, c_report: Round1Report, form, tank_per_shelf: bool, steps: dict, max_factors: int) -> tuple[list[SelectedCondition], list[dict]]` · `build_search_space(conds, form, steps, margin, base_setpoints: dict) -> SearchSpace` · `setting_key(setpoints: dict, duration_days: int, protocol_hash: str) -> str` · `register(registry: list[TreatmentRecord], setpoints: dict, *, round_no, source, c_condition_id=None, modified_by=()) -> tuple[TreatmentRecord, list[TreatmentRecord]]` · `to_z(point, space) -> np.ndarray` · `from_z(z, space) -> dict` · `trust_box(space, tested: dict[str, list[float]], radius: float, mode: str) -> TrustBox` · `grid(space, box, max_points) -> list[dict[str, float]]` · `point_blocks(point, space, box, measured: list[dict], d_input, base_setpoints, form) -> list[str]` (6.2절 필터, 에이전트2 검증도 같은 함수) · `on_step(value, step, origin) -> bool` |
| `layout.py` | `youden_runs(arm_ids: list[str], shelves: list[str], run_start: int, round_no: int, seed: int) -> tuple[list[DRun], dict]` · `confirm_runs(arm_ids, shelves, run_start, round_no, seed) -> tuple[list[DRun], dict]` · `sample_plan(runs, gcms_per_shelf: int) -> dict` · `plan_hash(obj) -> str` |
| `stats.py` | `t_cdf(t: float, df: int) -> float` · `t_quantile_exact(p: float, df: int) -> float` · `fit_ols(rows: list[dict], columns: list[str], *, y_key="y", weights=None) -> OlsFit \| None` (계수 dict, `xtwx_inv`, 계수 행렬 순위, `df_resid`, `rss`; 순위가 모자라면 None) · `contrast(fit, c: dict[str, float], var_scale=1.0) -> tuple[float, float]` · `cell_multiplier(design_rows, columns, c) -> float` · `unit_summaries(plant_rows, outcomes, lod_sub_rel) -> list[UnitSummary]` · `pooled_variance(units, prior: VariancePriorSpec) -> dict[str, VarianceEstimate]` · `round_fit(units, variance, arm_of: dict) -> RoundFit` · `draw_mvt(mean, cov, df, n, rng) -> np.ndarray` |
| `acceptance.py` | `aitchison(a, b)` (`stage_c.analysis._aitchison`를 그대로 import해 공개 이름으로 둔다) · `lod_bound(detect_share: dict[str, float], share_min) -> set[str]` · `d_floor(target_pct: dict, lod_bound: set, substitute_pct: float) -> float \| None` · `distance_dominance(comp, target, lod_bound) -> float` · `hold_reason(units_valid, shelves, n_gcms, n_planned, min_share, min_n) -> str \| None` · `acceptance_status(distance: Interval, fresh_weight: Interval, intensity_ratio: Interval, criteria: AcceptanceCriteria, hold: str \| None) -> tuple[str, list[str]]` (E 17번이 import) |
| `surrogate.py` | `basis_names(dims) -> list[str]` · `phi(Z, n_dims) -> np.ndarray` · `build_cells(units, registry, space) -> tuple[list[dict], list[dict]]` · `fit_outcome(y, Phi, run_idx, shelf, v, prior_mean, prior_sd) -> OutcomePosterior \| None` · `fit_surrogate(cells, space, variance, prior, lod_bound, control_baseline, lock_review_ids, after_round) -> SurrogateSnapshot` · `sample_outcomes(snap, Z, rng, n_var, n_coef) -> dict[str, np.ndarray]` · `predict_metrics(snap, samples, form, d_input) -> dict[str, np.ndarray]` (d, y, I, D, F) · `desirability_array(d, d_ctrl, y, y_ctrl, floor, k, r, w_aroma, w_yield) -> np.ndarray` · `loso(cells, space, variance, prior) -> list[dict]` · `condition_on(snap, point, n_units) -> SurrogateSnapshot` |
| `acquire.py` | `score_points(snap, points, incumbent_point, space, form, d_input) -> list[CandidateScore]` · `choose(scores, mode: Literal["EXPLOIT","FEASIBILITY_SEEK"], spec) -> CandidateScore \| None` · `second_candidate(snap, first, points, ...) -> CandidateScore \| None` · `sensitivity(cells, space, variance, prior, chosen, ...) -> dict` · `mde_desirability(variance, multiplier, snap, d_input, df) -> float` · `update_radius(radius, outcome, surprise, spec) -> float` |
| `stop_rule.py` | `next_incumbent(current: str, status, round_results, comparison, pooled_D) -> tuple[str, str]` · `evaluate(history: list[AcceptanceEntry], registry, incumbent, model: dict, budget: dict, gates: dict, spec: StopRuleSpec, m_req: int) -> StopEvaluation` · `allowed_options(ev) -> list[str]` · `check_choice(ev, option, target, reason, acks) -> None` (위반이면 ValueError). `acquire`를 import하지 않는다(명세 D9 정신) |
| `ledger.py` | `class Ledger(path)`: `entries()`, `append(predictions, registered_at) -> str`(머리 해시), `verify() -> dict`, `for_design(design_id) -> list` · `score(pred, observed, se_obs, z_cut) -> dict` · `calibration(scores) -> dict` |
| `analysis.py` | `retro_round1(c_design, c_units, variance, registry, form, d_input) -> list[AcceptanceEntry]` · `analyze_round(design: RoundDesign, units, variance, registry, form, d_input, predictions, expectations, lod_bound, additive_snap) -> RoundReport` · `number_table(report) -> dict[str, float]` |

`slots.py`(유일하게 에이전트를 import):
- `agent2_round(context, slots, allowed_ids, key_outcomes, point_check, client, round_no) -> (mods, exps, check, prov)`
- `agent3_round(report, allowed_ids, numbers, python, client) -> (recs, check, prov)`

### 12.4 기존 코드 확장 (함수 단위)

| 대상(지금) | D에서 | 위치 |
|---|---|---|
| `RunScope(parent, run: CrossoverRun)`, `design_version = 2`(클래스 속성) | `DRunScope(RunScope)`: `__init__(parent: StageD, run: DRun)`에서 `super().__init__(parent, run)`을 부르고(`run_no`·`run_dir` 덕 타이핑) `self.design_version = run.round_no + 1`을 **인스턴스 속성**으로 둔다. `start_cultivation(adapter)`는 G-LEDGER 게이트 뒤 `super()`를 부른다. `lock_data(force=False, reason=None)`에는 재잠금 정책을 둔다. `CRunScope(RunScope)`: C 작기에 같은 재잠금 정책만 더한다 | `stage_d/pipeline.py` |
| `StageC.run_scope(run_no)`(1차수 설계만) | `StageD.run_scope(run_no) -> RunScope`: C 작기면 `CRunScope`, D 작기면 `DRunScope`. 없으면 StageError | 같음 |
| `StageC.run_plan(run_no)`(처리 선반에 키 1개) | `StageD.run_plan(run_no)`: C 작기면 `super()`. D 작기면 DESIGN v(k+1)에서 결정론으로 다시 만든다. 기본은 0차수 계획, 측정 절차·재배 일수·`tank_per_shelf`는 C 입력, 시드는 `d_input.seed + n`, `plan_id`는 `PLAN-R{k}-RUN{n}`, `shelf_setpoints`는 {선반: 0차수와 다른 키만}이다. 대조군 선반은 항목을 뺀다(빈 dict는 거부되므로). 만들기 전에 처리마다 `space.point_blocks`로 모든 키를 다시 검사한다(C에는 이 단계가 없었다) | 같음 |
| `StageC._started_runs()` | 그대로 둔다(C DESIGN v2 확인에 쓰임). `StageD._started_runs_d(k) -> dict[int, str\|None]`을 새로 만든다 | 같음 |
| `StageC._plant_rows(plan, h, g, bundle, run, idx)` | 농도 부분을 `StageC._plant_conc(plan, g, bundle) -> dict[str, dict[str, float]]`로 떼어 낸다(출력 불변, 회귀 시험). `StageD._unit_rows(run_no) -> list[dict]`는 승인 잠금 사본으로 식물별 {run, shelf, treatment_id, fw, rel, abs_total}을 만든다. `StageD._shelf_treatments(run_no) -> dict[str, str]`가 C·D 작기 모두에서 선반과 처리 ID를 대응시킨다 | `stage_c/pipeline.py`, `stage_d/pipeline.py` |
| `fit_treatment(rows)`(열 `[1,T,S,R]` 고정) | 고치지 않는다. `stats.fit_ols(rows, columns, weights)`로 일반화하고, C 행 `["1","T","S","R"]`에서 같은 계수와 구간이 나오는지 회귀 시험한다 | `stage_d/stats.py` |
| `t_quantile`(Cornish-Fisher) | C용으로 그대로 둔다. D는 `t_quantile_exact` | 같음 |
| `desirability(d, d_ctrl, y, y_ctrl, form, inp)` | 스칼라 판정에는 그대로 쓴다(`inp`에 `StageDInput`을 넘긴다. `inp.desirability`만 쓰므로 가능). 표본 계산에는 `desirability_array`를 쓰고 같은 값인지 시험한다 | `stage_d/surrogate.py`, `analysis.py` |
| `score_expectations(expected, effects)` | 처리별로 거른 `RoundExpectation`(REGISTERED만)과 `RoundEffect`로 그대로 쓴다 | `stage_d/analysis.py` |
| `StageA._sheet(kind, version, artifact, summary, edits_template=None)` | `extra_fields: dict \| None = None`을 더한다. NEXT_ROUND 검수지에 `meta_option: null`, `meta_target: null`, `flag_acks: []`, `recommendation`, `allowed_options`를 넣는다 | `stage_a/pipeline.py` |
| `StageA.apply_review` | `meta_option`·`meta_target`·`flag_acks`를 읽는다. (NEXT_ROUND, v ≥ 2) 밖에서 받으면 거부하고(`cultivar_decision`과 같은 방식), `ReviewRecord`에 넣는다. 값 검사는 `StageD._check_sheet`가 한다 | 같음 |
| `fill_sheet(...)` | `meta_option=None, meta_target=None, flag_acks=None`을 더한다 | 같음 |
| `ReviewKind`, `ReviewRecord` | `"NEXT_ROUND"`를 더한다(명세 12종 안, docstring에 D 승인 설명 추가). `meta_option: Literal["FINALIZE","CONTINUE","CONFIRM_ROUND","STOP","ADJUST_TARGET"] \| None = None`, `meta_target: str \| None = None`, `flag_acks: list[dict] = []`. 기존 `reviews.json`은 기본값으로 읽힌다 | `domain/review.py` |
| `AcceptanceCriteria.rounds_meeting_required` | 설명을 "서로 다른 충족 차수(연속 불요, 최근 MEETS, FAILS 없음)"로 고친다(11장 #5 확인 뒤) | `domain/purpose.py` |
| `_artifact(kind, version)` | `StageD._artifact`는 D 버전을 **`super()`보다 먼저** 처리한다. `StageC._artifact`가 v1이 아닌 INTERPRETATION을 거부하기 때문이다. (NEXT_ROUND, k ≥ 2), (DESIGN, k+1 ≥ 3), (INTERPRETATION, k ≥ 2)는 9.1절 대상을 돌려준다. (EVIDENCE_TABLE, ≥ 3)과 (TARGET, ≥ 4)는 StageError. 그 밖은 `super()` | `stage_d/pipeline.py` |
| `approved(kind, version)` | `StageD.approved`: `rec = super().approved(...)`. 그다음 NEXT_ROUND v ≥ 2와 INTERPRETATION v ≥ 2는 `_current_artifact_hash`와 비교한다. DESIGN v ≥ 3은 `_started_runs_d(k)`의 `design_review_id`를 비교한다. D 범위에서 계산할 수 없으면 None. 명령 단위 메모를 쓴다 | 같음 |
| `review_owner(kind, version)` | `StageD.review_owner`: OPERATION_EVENT v > 100이면 `run_scope(version // 100)`(C·D 모두). DATA_LOCK이면 C·D 모든 작기의 `lock_version()`을 뒤진다 | 같음 |
| `apply_review(kind, version)` | `StageD.apply_review`: `rec = super().apply_review(...)`(StageC가 작기 위임과 `_cur_version` 설정). DESIGN v ≥ 3이 거부가 아니면 `_register_predictions(version − 1, rec)`(원장 추가, 멱등, `D_LEDGER_REGISTERED`) | 같음 |
| `_check_sheet(kind, version, sheet)` | `StageD._check_sheet`: (NEXT_ROUND, k)는 차수 시작 뒤 거부. edits 키 ⊆ {`accept_modifications`, `set_candidate_value`}, 항목마다 사유, CONTINUE일 때만. 거부가 아니면 `meta_option` 필수, 허용 옵션 안. 권고와 다르면 사유. FINALIZE·CONFIRM_ROUND면 `meta_target`. `requires_ack` 플래그마다 `flag_acks` 사유. `stop_rule.check_choice`로 다시 검사. (DESIGN, ≥ 3)은 edits 없음, 차수 시작 뒤 거부. (INTERPRETATION, ≥ 2)는 edits 없음. (EVIDENCE_TABLE, ≥ 3)과 (TARGET, ≥ 4)는 거부. 그다음 `super()` | 같음 |
| `_apply_edits(kind, edits, reviewer)` | `StageD._apply_edits`: (NEXT_ROUND, `self._cur_version`)이면 수정안과 직접 수정을 합친 점을 `space.point_blocks`로 다시 검사한다. 같은 스냅숏으로 `acquire.score_points`를 돌려 다시 채점한다. 등록부(`D_MODIFIED`·`RESEARCHER`)와 `next_round.json`을 다시 쓰고 `_current_artifact_hash("NEXT_ROUND", k)`를 돌려준다. 실패하면 쓰기 전에 StageError를 낸다(직전 결과 유지). 그 밖은 `super()` | 같음 |
| `status()` | C 상태 + 차수별 NEXT_ROUND·DESIGN·작기(일, 수확, 이상, 잠금)·INTERPRETATION·`meta_option`, 원장 머리 해시, 남은 작기·차수 | 같음 |

**`StageD(StageC)`의 공개 메서드**

| 메서드 | 단계 | 하는 일 |
|---|---|---|
| `d_input() -> StageDInput` | 공통 | `d/d_input.json` 읽기 |
| `d_runs() -> list[DRun]` | 공통 | 승인된 모든 D 설계의 작기 |
| `next_round(inp: StageDInput \| dict \| None = None) -> Path` | 13 | k를 추론하고, 게이트, 소급·동결 이력, 분산, 현 최적, 스냅숏, 후보, 정지 평가, (CONTINUE 허용 시) `slots.agent2_round`를 거쳐 NEXT_ROUND v(k) 검수지를 만든다. k = 2면 `inp`가 필요하다 |
| `propose_design() -> Path` | 13 | NEXT_ROUND v(k)가 CONTINUE·CONFIRM_ROUND로 승인된 뒤 배치, 측정 계획, 사전 등록, 원장 예측, 예상 결과를 만들어 DESIGN v(k+1) 검수지를 만든다 |
| `analyze_round() -> Path` | 14 | 원장 검증, `analysis.analyze_round`, `slots.agent3_round`를 거쳐 INTERPRETATION v(k) 검수지를 만든다 |
| `handoff() -> Path` / `stop_report() -> Path` | 15 | FINALIZE 또는 STOP·ADJUST_TARGET 승인 뒤 산출물을 만든다 |
| `ledger_verify() -> dict` | 공통 | 원장 사슬 검증 |

### 12.5 에이전트·LLM

| 파일 | 변경 |
|---|---|
| `llm/schemas.py` | `RoundModificationOut`, `RoundExpectationOut`, `RoundAgent2Draft`, `RoundJudgmentOut`, `RoundJudgmentDraft`(모든 키 필수·null 허용, `allow_inf_nan=False`). `SCHEMAS["propose_round_modification"]`, `SCHEMAS["draft_round_judgment"]`에 등록해 금지 필드 시험을 받게 한다 |
| `llm/prompts.py` | D 전용 시스템 프롬프트 2개. "n차수", "현 최적", "조합"을 쓰고 "1차수", "교차 배치" 문구는 쓰지 않는다. 수치는 숫자 필드로만 내게 한다 |
| `llm/mock_client.py` | 작업 이름별 분기 2개. 에이전트2 모의는 근거 ID가 있는 후보에 간격 1칸 수정안 1개와 예상을 낸다. 에이전트3 모의는 Python 값을 그대로 옮긴 템플릿 기록을 낸다 |
| `llm/grounding.py` | `check_round_agent2(draft, slots: dict, allowed_ids: set, key_outcomes: set, point_check: Callable[[dict], list[str]], max_mods=3, max_pct=300) -> (mods, exps, removed)`, `check_round_judgments(draft, python: dict[str, dict], allowed_ids: set, numbers: dict) -> (kept, removed)`. `grounding`은 `stage_d`를 import하지 않고, 필터는 `point_check` 호출 객체로 받는다 |
| `agents/agent2_decision.py` | `propose_round_modifications(context, slots, allowed_ids, key_outcomes, point_check, client, source_key) -> (list[RoundModification], list[RoundExpectation], dict, Provenance \| None)` (슬롯 S18, 출처 키 `round{k}:agent2`) |
| `agents/agent3_analysis.py` | `draft_round_judgments(report, allowed_ids, numbers, python, client, source_key) -> (list[RoundJudgmentRecord], dict, Provenance \| None)` (출처 키 `RPT-R{k}-001`) |

### 12.6 명령줄 (`python -m herb_ai.stage_d.cli <명령> --project <ID>`)

| 명령 | 동작 |
|---|---|
| `d-template --crop <프로파일> [--overwrite]` | `herb_ai/knowledge/templates/stage_d.<프로파일>.json`을 `d_input.draft.json`으로 복사. 초안이 있으면 `--overwrite` 없이는 덮어쓰지 않는다(검토 robust-D-ROB-11) |
| `next-round [--file d_input.json]` | NEXT_ROUND v(k) 검수지. 2차수는 `--file`이 필요하다 |
| `design [--redo]` | DESIGN v(k+1) 검수지. 승인된 설계가 지금 결정과 맞으면 다시 만들지 않는다(검토 robust-D-ROB-09) |
| `export-config` / `import-measurements --harvest --gcms [--force-relock --reason]` / `lock-data [--force-relock --reason]` (모두 `--run n`) | C·D 작기를 모두 찾는다. 설정 파일은 내보내기만 한다 |
| `analyze` | INTERPRETATION v(k) 검수지. 그 차수의 모든 잠금이 승인되어야 한다 |
| `review-apply --kind --version` | `KINDS`에 `NEXT_ROUND`를 추가한다. 이상 사건 번호와 잠금 버전으로 작기를 찾는다 |
| `handoff`, `stop-report`, `ledger-verify`, `status` | 8.7절, 9.3절 |

가상 시설은 `python -m virtual_farm.run --project <ID> --run <n> [--truth-variant V1]`이다.

### 12.7 시험 목록

**단위 (`tests/test_stage_d_units.py`, 모의·결정론)**
1. `t_quantile_exact`: 자유도 1·2·3·4·5·10·30의 표값(12.706, 4.303, 3.182, 2.776, 2.571, 2.228, 2.042)과 1e-3 안에서 일치한다. 자유도 5 이상에서 C 함수와 0.03 안이다.
2. `fit_ols`: C 행 `[1,T,S,R]`에서 `fit_treatment`와 같은 계수와 구간이 나온다. 합성 유든 자료에서 참값을 복원한다. 순위가 모자라면 None이다. `cell_multiplier`는 유든 대비 4/3, C 교차 1이다.
3. `youden_runs`: 시드 1,000개에서 처리마다 선반별 1회, 쌍마다 작기 1회. 같은 시드면 같은 배치. 작기 번호가 C 최대 + 1부터 시작한다. `confirm_runs`도 같은 성질을 확인한다.
4. `pooled_variance`: 자유도 회계(C 1요인 0, 유든 +2, {CTL,CAN,CAN2} +1, 확인 +2). 사전 결합식을 확인한다. 합성 자료 2,000회에서 ω² > 0일 때 단위 기준 95% 구간 포함률이 0.93~0.97이고, 식물 기준 구간은 더 낮다(가반복 문서화).
5. 베이지안 선형: 사전 sd → ∞이면 사영 가중 최소제곱과 같다. 시험한 점의 sd가 외삽 점의 sd보다 작다. 같은 시드면 같은 표본. jitter가 실패하면 `MODEL_FAILED`.
6. `desirability_array`가 C `desirability`와 같다(난수 5,000건).
7. 결합 `p_meet`: 음의 상관을 만든 표본에서 독립 곱과 다르다. cEI ≥ 0, 현 최적 자신은 0, cEI ≤ E[max(0, Δ)].
8. 신뢰 영역·격자·필터: 후보가 늘 허용 범위 ∩ 신뢰 영역 ∩ 간격 격자 안에 있다. 측정점 0.05 이내 제거, 방 단위·탱크 키 차단, SE-TIPBURN, 정규화 거리 0.5 차단, 반경 갱신, 보수 모드 전환을 확인한다.
9. `acceptance_status`·`hold_reason`: MEETS·BORDERLINE·FAILS·HELD 경계 사례, 대조군 강도비 1. `d_floor`가 예시 양식에서 약 1.99다.
10. 정지 규칙 진리표: 규칙 0~6과 모든 사유 코드, 우선순위, 비연속 2개 차수 인정, C 소급 산입(G0-4 통과·실패), P(s) 요구, SURPRISE 확인 요구를 확인한다. 연구원 선택은 사유가 없으면 거부, 조건 밖 FINALIZE 거부, G0-5 실패 뒤 CONTINUE 거부, 상한에서 CONTINUE 거부를 확인한다.
11. 처리 등록부: 간격 반올림 뒤 같은 설정이면 같은 ID. C 조건이 대응되고, 채택 수정안은 새 ID를 받는다.
12. 원장: 사슬 검증, 항목 하나 변조 감지, 처리×지표가 빠지면 작기 시작 거부, 작기 시작 뒤 등록 거부, 채점 등급(HIT·MISS·SURPRISE·UNOBSERVABLE).
13. 에이전트2 검증: 7.1절 사유 코드 각각, CTL·INC 수정 불가, 반올림하지 않음, 채택 집합과 전제가 다르면 미채점.
14. 에이전트3 검증: 판정·합격·비교 불일치, 다른 처리의 효과 ID, `ATTRIBUTION_IN_COMBINATION`, 모르는 숫자 ID, 표에 없는 숫자, 인과 표현, 반대 근거 미기재.

**구조 (`tests/test_architecture.py`)**

15. 결정론 허용 목록에 stage_d 모듈 9개(`space`, `layout`, `stats`, `acceptance`, `surrogate`, `acquire`, `stop_rule`, `ledger`, `analysis`)를 추가한다. `herb_ai/stage_d/` 안에서 `herb_ai.agents`·`herb_ai.llm`을 직접 import하는 파일은 `slots.py`뿐임을 확인한다. 새 스키마의 금지 필드 검사, 작물명·성분명 검사, `eval(`·`exec(` 검사를 통과해야 한다.

**종단 (`tests/test_stage_d.py`, 모의 LLM, SIMULATED 연구원, 가상 시설)**

16. 예시 양식 그대로: G0-5에 걸려 NEXT_ROUND v2 권고가 ADJUST_TARGET이다. CONTINUE와 FINALIZE 선택은 거부되고, STOP 승인 뒤 `stop-report`가 나온다.
17. 도달 가능 시험 양식 + V1(1요인): C → NEXT_ROUND v2(소급 판정, PROVISIONAL 현 최적) → DESIGN v3 → 작기 3·4·5(이상 사건 301~, 전역 잠금 버전) → INTERPRETATION v2 → NEXT_ROUND v3 → … → FINALIZE → `handoff`. 원장 채점과 사슬이 유효하다. 0차수·C 파일 해시와 A·B·C 승인이 그대로다.
18. V2(2요인, 근거 표에 EC 묶음을 둔 시험 고정 장치): 조합 후보, 첫 상호작용 추정, ω² 조성 추정.
19. V3: 정체 → 확정 처리가 있으면 FINALIZE, 없으면 STOP.
20. 현 최적 1회 충족 + 남은 작기 2: CONFIRM_ROUND와 교차 2작기.
21. POSITIVE 0개: NEXT_ROUND v2 권고 STOP, 허용 옵션 제한. 요인 1개면 상호작용 기저가 없다.
22. 에이전트2 채택: 사유가 있으면 반영되고 재채점된다. 사유가 없거나 범위 밖이면 거부되고 직전 결과가 유지된다. 직접 수정에 표시가 붙는다.

**회귀**

23. 2차수 보고서를 변조하면 INTERPRETATION v2가 무효가 되고 NEXT_ROUND v3가 거부된다. NEXT_ROUND v2를 변조하면 DESIGN v3가 무효가 되고 작기가 멈춘다. C 보고서를 변조하면 D 전체가 멈춘다. 설계 파일을 변조하면 작기 시작이 거부된다. 작기 시작 뒤 NEXT_ROUND·DESIGN 재제안과 재승인이 거부된다. EVIDENCE_TABLE v3와 TARGET v4 검수지가 거부된다. `review_owner`가 C·D 작기를 모두 찾는다. 다음 행동 필드를 다른 종류에서 받으면 거부된다. 강제 재잠금이 아니면 재잠금이 거부되고, 강제하면 하류가 STALE이 된다.
24. 기존 시험 전부가 통과한다. 변형이 없으면 가상 시설 출력이 바이트 단위로 같다(C 기대값 `tests/test_stage_c.py` 303–306). `_plant_conc` 분리 전후 출력이 같다.
25. 승인 확인 시간: D 2차수 뒤 `status` 실행 시간을 기록한다(C 기록의 측정하지 않은 가설).

**운영 특성 (`tools/oc_stage_d.py`, 기본 시험 밖)**

26. 변형 V0~V3마다 임시 프로젝트에서 전체 흐름(모의 LLM, SIMULATED 승인)을 100회(예시) 돌린다. 정답 파일로 계산한 "참 충족 여부"와 비교해 다음을 추정한다.
    - 거짓 FINALIZE 확률
    - 거짓 STOP 확률
    - 기대 D 작기 수
    - 단위 기준 95% 구간 포함률

    결과는 `docs/STATUS.md`와 검수 기록에 적는다. V2 없이는 향 쪽 ω²를 검증할 수 없다는 점도 적는다.

**실제 API (`tests/live_api/test_stage_d_live.py`, `HERB_LIVE_API=1`)**

27. `propose_round_modification`, `draft_round_judgment`를 각 1회 이상 돌린다. 검증 통과율과 숫자 인용을 확인한다.

**기록**
- STATUS에는 이 두 슬롯만 REAL_TESTED로 적고, 나머지는 MOCK_TESTED로 적는다. 연구원은 SIMULATED라고 명시한다.
- 매 조각마다 다음을 돌린다: `python -m pytest -q`, `python tools/check_concept_terms.py`, `git diff --check`. 시험 함수 이름에는 옛 개념 검사에 걸리는 이름(범위 관련 옛 이름)을 쓰지 않는다.
- `docs/reviews/YYYY-MM-DD-stage-d*.md`에 기준 커밋, 근거, 재현 입력, 기대값과 실제 결과, 수정 전후 시험 결과를 남긴다.

## 13. 한계

### 13.1 약점과 가정

1. **탐색이 느리다.** 탐색 차수 하나(3작기)에 새 후보는 1개뿐이다. 상한 6작기면 후보는 최대 2개다. D는 전역 최적화가 아니라 "시험 범위 주변의 국소 개선 + 확인"이고, 생장 가이드는 "시험한 것 가운데 최선"이다. 신뢰 영역 때문에 경계 최적에 닿지 못할 수 있다.
2. **검출력.** 유든 대비 분산은 C 교차의 4/3배다. 한 차수로 검출할 수 있는 바람직도 차이는 약 0.07~0.17(대략값)이라 작은 개선은 실측으로 확인할 수 없다. 정체가 자주 날 수 있고, 95% 구간과 작은 자유도 때문에 BORDERLINE이 많아 충족이 늦어질 수 있다.
3. **분산 사전이 초기 판정을 좌우한다.** C 뒤 ν = 2, 2차수 뒤 4다. ω₀²와 작기 간 분산 사전값은 가정값이다. 작기 간 분산 추정은 고정효과 추정값의 적률법이라 근사다.
4. **모형 가정.** 처리×작기 상호작용은 ω²에 흡수된다고 보고, 선반 효과는 작기와 무관하다고 본다. 결과 사이 사후 상관은 0으로 두므로 결합 `p_meet`가 과신될 수 있다. 2차 기저로 충분한지 모르며, 급한 포화나 문턱은 LOSO로만 찾는다. 대조군 기준값은 점추정으로 고정한다. 상대 조성의 닫힘과 미검출 대체는 근사로 다룬다.
5. **바람직도 정규화가 불안정하다.** 향 점수 0점이 대조군 거리의 2배다. 그래서 대조군이 목표에서 멀면 향 점수가 거의 움직이지 않고, 가까우면 작은 악화에도 0이 된다. 예시 데이터에서는 향 최적화가 사실상 수량 최적화다(8.5절).
6. **미량 성분이 거리를 지배한다.** 예시 양식으로는 목표에 도달할 수 없다(G0-5). `LOD_BOUND` 판정 기준(검출 비율 50%)은 예시값이다.
7. **C 차수 산입에는 선택 편향이 남는다.** 사전 등록 재현 1회 요구로 줄였지만 없애지는 못한다. E의 독립 확인이 최종 방어선이다. C는 조건마다 다른 작기 쌍에서 쟀다.
8. **판정 동결.** 나중에 분산 추정이 좋아져도 이전 판정을 고치지 않는다.
9. **생체중 하한은 절대값이다.** 작기 간 분산을 넣었지만 작기 운에 따라 MEETS가 달라질 수 있다. 강도 기준점을 같은 차수 대조군으로 두면 대조군은 강도 기준을 늘 충족하고, 목적 양식의 "기준 시료 대비"와 뜻이 다를 수 있다.
10. **원적색 비율과 PPFD의 결합**은 상호작용 항으로만 흡수한다. 원적색 비율과 광주기는 감시하지 않는다(가상 시설이 측정값을 내지 않는다).
11. **비목표 성분의 상한이 없다.** 규제 대상일 수 있는 성분이 늘어도 막지 못한다. 목적 양식에 데이터로 추가할지는 다음에 정한다.
12. **STALE 복구 경로가 없다.** 하류 작기가 시작된 뒤 상류가 무효가 되면 그 차수 자료를 D 판단에 쓸 수 없다. 목표를 조정하면 A·B·C·D 사슬 전체를 다시 승인해야 한다.
13. **연구원 승인 부담이 크다.** 탐색 차수마다 6건이다(이상 사건 제외).
14. **가상 시설 정답은 모두 가정값이다.** 변형 V2 전까지는 향 쪽 분산 장치를 시험할 수 없다. 운영 특성 수치는 정답 가정에 따라 달라진다.
15. **검증하지 않은 경로가 남는다.** 실제 연구원 검수, 실제 GC-MS 파일, 에이전트2 수정안 채택의 실제 API 경로가 그렇다(C와 같음). 실제 장비 경로는 없다.
16. **D는 검수받지 않은 C 위에 선다.** C를 다시 고치면 D 승인이 줄줄이 무효가 된다.

### 13.2 명세·단계안과 다른 점 (이 문서에만 기록한다. 명세 반영은 사용자 결정)

| # | 명세·단계안 | 이 설계 |
|---|---|---|
| 1 | 차수 = 한 작기에 처리 6 × 반복 3, 매 차수 앵커와 현 최적 재현 | 차수 = 유든 3작기(탐색) 또는 교차 2작기(확인). 앵커와 재현은 유지 |
| 2 | REPS_MIN 3(FAIL), `review.min_replicates` 3, 실험 단위 = 선반 | 처리마다 차수당 선반×작기 단위 2개 + 합동 분산. H02(유효 단위 < 2면 HELD)는 유지 |
| 3 | GP 3개, 성분별 GP 없음(B21), 초모수 격자, LOO < 0.6이면 H08 | 성분별·생체중·강도 베이지안 선형. LOSO는 표시와 보수 모드에만. 수치 실패면 후보 없음 |
| 4 | 앵커 δ_k 보정 | 작기 고정효과(사영) |
| 5 | 무작위 후보 풀, `batch_quota`, kriging believer | 간격 격자 ∩ 신뢰 영역, 설계가 정한 칸. kriging believer는 현 최적이 대조군일 때만 |
| 6 | `p_feasible` = 강도 제약 | `p_meet` = 합격 기준 3개 결합 |
| 7 | 모든 후보가 차단되면 05 1회 재생성 | 바로 `NO_CANDIDATE` → 정지 규칙 |
| 8 | FINALIZE = 2차수 MEETS + 모델 `p_feasible ≥ 0.8` + cEI < 2% + 관능 + F3 없음 | 서로 다른 2차수 MEETS + 최근 MEETS + FAILS 없음 + 사전 등록 재현 1회 + SURPRISE 없음. 모형 조건은 정체 판단으로, 관능은 E로 |
| 9 | 목적 양식 `rounds_meeting_required` = "연속 충족 차수" | 서로 다른 차수(연속 불요) |
| 10 | ADD_FACTOR, ADJUST_TARGET(TARGET 재승인), 근거 표 새 판 | D에서 ADD_FACTOR와 근거 표 갱신은 없다. ADJUST_TARGET은 권고 후 D 정지(A 절차로 넘김) |
| 11 | 강도 기준 = 기준 시료 × 0.8 | 성분 사양 목표면 같은 차수 대조군 대비 |
| 12 | 에이전트1 S06·S07·S12·S13, `CR-*` 9개 | 에이전트1 미사용(단계안 6장). `CR-EXTRAP`·`CR-BOUNDARY`·`CR-MEAS`만 플래그로 |
| 13 | `expected_outcome` = 문장, 에이전트3 대조만 | 원장 예측(Python 채점)과 에이전트2 숫자 예상(Python 채점) 두 층. 에이전트3은 채점표를 인용 |
| 14 | 에이전트2가 운영 조절 수치까지 판단(AG22) | 후보 처리 수정안과 예상 결과만(C 결정 5) |
| 15 | D12: 단계는 에이전트를 import하지 않음 | `stage_d/slots.py` 한 곳만 import(C보다 엄격하지만 같지는 않다) |
| 16 | 방 단위 요인은 식별성 검사 뒤 H06. 단계안 15번은 "별도 차수" | 제외. 별도 차수는 요청 시 다음 조각 |
| 17 | 단계안 7장: D 2~3작기, 전체 약 1년 | D 3~6작기(상한 6, 차수 2), 전체 약 1.5~2.3년 |
| 18 | GC-MS 지연 선택지 (b)(c), `aroma_pending` 예비 초안 | 기본 대기만 |