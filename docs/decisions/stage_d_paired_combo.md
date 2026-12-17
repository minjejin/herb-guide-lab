# D 단계 새 경로: 작기 단위 조합 토의 반복 (PAIRED_COMBO)

작성 2026-12-14. 근거는 사용자 진행 방식 원문과 부록 B(`docs/decisions/lab_workflow_stages.md`)의 B1~B8이다.
설계 검토 기록: `docs/reviews/2026-12-14-d-paired-combo.md`. 연구원 확인이 필요한 결정은
`docs/reviews/2026-12-14-의사결정-필요.md`에 모은다.

> **결정 표시 규칙.** 이 문서와 코드에서 `[결정 Pn]`으로 표시한 값은 연구원이 2026-12-14에 확정한 값이다(P1 `TWO_NEW`,
> P2 확정 전 한 번 더 기름 + 결과가 이상하면 재실험 여부를 연구원이 정함, P3 `RESEARCHER_CHOICE`, P4 `C_TESTED`).
> 값은 모두 D 입력 `StageDInput.combo`(`ComboSettings`, 템플릿 `herb_ai/knowledge/templates/stage_d.<작물>.json`의
> `combo` 절) 한 곳에서 바뀐다. 코드에 같은 값을 따로 박지 않는다.

## 0. 사용자 원문과 이 경로의 대응

"제어 논문에서 얘기한 영향있을 요소 전부 다 실행한 이후에 조합 찾아서 토의+반복 -> 최적 방식 도출"

| 원문 | 이 경로 |
|---|---|
| 영향 요소 전부 실행한 이후 | C 짝 배치(PAIRED_SCREEN)의 모든 작기 잠금, C INTERPRETATION v1, EVIDENCE_TABLE v2 승인이 D 진입 게이트다 |
| 조합 찾아서 | Python이 C 단일 요인 효과로 주효과 가법 모형을 맞추고, 아직 재지 않은 조합의 순위표를 낸다 |
| 토의 | NEXT_ROUND 검수지 하나에서 연구원 메모 → `next-round --revise` → 에이전트2 재초안을 횟수 제한 없이 반복한다 |
| 반복 | 차수 하나 = 작기 하나(트레이 두 개). 결과를 본 뒤 다음 작기 환경을 정한다(B1) |
| 최적 방식 도출 | 정지 규칙이 FINALIZE를 권고하고 연구원이 확정하면 E 확인 재배로 넘긴다(B7) |

## 1. 경로 선택

- C 설계(`c/round1_design.json`)의 `round1_input.layout`이 `PAIRED_SCREEN`이면 새 경로, `CROSSOVER`이거나 키가 없으면
  지금 D 경로(유든 3작기·교차 2작기, 측정 모형 M1, 교차 쌍 소급 판정)를 그대로 쓴다(B2).
- 지금의 거부("D 단계는 새 C 배치를 아직 받지 않는다")는 이 분기로 바뀐다(B8 해소).
- 경로별 기본값은 `StageDInput` 검증기가 아니라 파이프라인이 C layout을 보고 정한다(D 입력은 layout을 모른다).

## 2. 차수 구조

- 차수 k(2부터) = 작기 하나 = 트레이 두 개. 작기 번호 = C 설계 최대 작기 번호 + (k − 1).
- 선반 배정은 정렬된 선반 순서로 고정한다. 무작위화·교대·뒤집기는 없다(B6). C `paired_screen_runs`와 같은 규칙.
- **[결정 P1] 트레이 기본 구성 `combo.tray_default = "TWO_NEW"`.** 탐색 작기는 {새 조합 a, 새 조합 b},
  확정 후보가 생기면 {확정 후보 다시 재배(REGROW), 새 조합}. 다른 값: `"CONTROL_PLUS_NEW"`({대조, 새 조합}),
  `"INCUMBENT_PLUS_NEW"`({현 최적 다시 재배, 새 조합}). 어느 값이든 연구원이 검수지 `tray_assignment`로 차수마다 바꿀 수 있다.
- 대조 트레이를 기르면 그 식물은 다음 차수부터 합친 기준 자료에 더해진다.
- 두 트레이가 다른 방이면 방 단위 설정값도 트레이마다 다를 수 있다. 같은 방이면 두 조합의 방 단위 값이 같아야 한다(B5).
- 차수당 조합 수 2는 시설 트레이 수에서 나온 값이다. 요인 수 N과 전체 차수 수는 변수다(B3).

## 3. 합친 기준 자료

- 구성: 0차수 승인 잠금 사본의 두 트레이 + C 설계에서 `shelf_arms`가 `CTL`인 모든 트레이 + 앞선 D 차수에서 대조로 기른 트레이.
  `control_sources` 문자열은 파싱하지 않고 잠금 사본과 설계에서 다시 계산한다.
- 구성 목록(작기, 선반, 식물 수, 잠금 ID)과 해시를 `next_round.json`에 남기고, 원장 예측·채점에 쓰는 구성은 DESIGN 승인 때 동결한다.
- 작기·공간 차이는 보정하지 않고 경고도 내지 않는다(B6).

## 4. 판정 모형 M_P (식물 단위, 하나의 모형)

- log y_식물 = μ_기준 + θ_집단 + e, e는 공통 분산 ψ², θ_기준 = 0. 집단은 합친 기준 자료 하나와 처리 ID마다 하나.
  같은 처리 ID는 작기·트레이가 달라도 한 집단이다(B6).
- 결과는 지금 D와 같다(목표 성분 log 상대 조성, log 생체중, log 강도).
- 트레이 단위 충분 통계(평균, 단위 안 분산, 식물 수)로 계수는 식물 수 가중 최소제곱으로, ψ̂²는
  (트레이 사이 가중 제곱합 + Σ(n_i − 1)·단위 안 분산_i) / (N − 집단 수)로 따로 계산해 대비에 넘긴다. 자유도 = N − 집단 수.
  단위 안 분산이 없는(식물 1개) 트레이는 (n_i − 1) = 0이라 기여가 없다. 구간은 정확한 t.
- 출력: 처리별 lnRR(θ)과 95% 구간, 절대 수준(생체중 exp(μ+θ), 향 거리, 강도비 = exp(θ_log 강도), 기준 = `POOLED_REFERENCE`),
  합격 판정(`acceptance.acceptance_status` 그대로; `hold_reason(..., unit_rules=False)`로 HOLD_UNITS·HOLD_ONE_SHELF를 끄고
  기준 자료가 모자라면 HOLD_REFERENCE), 처리 쌍 비교(결합 표본 + 기존 `_compare` 규칙, 문턱은 `StopRuleSpec`),
  가법 대비 L = θ_c − Σ_{f∈S} θ_f와 구간(0을 벗어나면 다음 토의 검수지에 "가법에서 벗어남"으로 올린다).
- **확정 판정은 그 작기 자료만으로 한다.** 각 처리의 "작기별 판정"은 그 작기의 그 처리 트레이 + 합친 기준 자료로 낸다.
  누적 판정(모든 작기 합침)은 정보용이다(선택 효과 논리, 검증 지적 반영).
- 새 경로에서 부르지 않는 장치: 작기 더미·선반 더미(M1), ω²·σ_run² 합동 추정, shelf_prior, 단위·식물 구간 겹침 경고,
  가반복 경고, PLANT_LEVEL_DEPENDENT, 교차 쌍 소급 판정 `retro_round1`, 작기 분산·선반 효과 LIMITATIONS 문구.

## 5. 조합 후보

- 요인: C 보고서에서 POSITIVE이고 보류 없는 조건의 요인(`space.eligible_factors`).
  **[결정 P3] `combo.include_undetermined = "RESEARCHER_CHOICE"`.** UNDETERMINED 요인은 연구원이 토의 입력
  `include_factors`(요인 코드와 사유)로 더할 때만 들어간다. 다른 값: `"NO"`(POSITIVE만), `"ALL_BUT_NEGATIVE"`.
- 요인 수 상한 `combo.max_factors` 기본 없음(None). 같은 `setpoint_key`에 대응하는 요인 둘은 요인 선별 단계에서 사유 코드
  `SETPOINT_CONFLICT`로 뒤의 것을 뺀다(지금은 탐색 공간 생성이 ValueError로 멈춘다).
- 방이 나뉘면 방 단위 요인을 `NOT_IDENTIFIABLE`로 빼지 않는다. 설정 간격(`factor_steps`)이 없는 키는 지금처럼 NO_STEP으로 빠진다.
- **[결정 P4] 수준 `combo.level_mode = "C_TESTED"`.** 요인마다 {0차수 값, C 시험 값} 두 수준이고 요인은 켜짐/꺼짐이다.
  다른 수준은 아직 받지 않는다(`"GRID"`는 예약값이며 고르면 "아직 구현하지 않음"으로 멈춘다).
- 예측 모형 M_A: log y = μ_기준 + Σ β_f x_f [+ 연구원이 승인한 상호작용 γ_fg x_f x_g] + e. 자료는 기준 자료와 지금까지 잰 모든
  처리. C만 있을 때 β_f = C 단일 요인 θ_f. 예측 분포는 계수 공분산과 ψ²로 표본을 만든다.
- 열거: 켜진 요인 부분집합 가운데 아직 재지 않은 것. 하드 필터 RANGE·SAFETY·SETPOINTS·DUPLICATE와 방 규칙을 거친다.
  후보 수가 `grid_max_points`(예시값)를 넘으면 Python이 멈추고 연구원에게 토의 입력 `fix_factors`로 일부 요인 고정을 요청한다.
- 점수: 결합 충족 확률 p_meet, 현 최적 대비 예측 ΔD, P(ΔD > 0), 예측 sd. 순위표는 "확정 쪽"(p_meet → ΔD)과
  "정보 쪽"(예측 sd) 두 정렬로 보인다. Python 기본 쌍은 확정 쪽 1위와, 그것과 요인 집합이 다른 다음 순위다.
- 에이전트2는 순위표 밖 조합도 제안할 수 있으나 같은 필터를 통과해야 하고 수치 예측은 Python이 다시 계산한다.

## 6. 토의 회차 (NEXT_ROUND 검수지 하나)

1. `next-round`: Python이 요인 표, 판정 이력, 합친 기준 자료 구성, 순위표 두 정렬, 가법 벗어남 목록, 원장 채점 요약,
   정지 권고를 만들고, 에이전트3의 지난 해석과 `feedback_to_agent2`를 싣는다(k = 2이면 C `round1_judgments.json`을 새로 연결).
   에이전트2가 조합 쌍 초안과 이유·근거 ID·예상 결과를 붙인다. Python 기본 쌍을 처리 등록부에 등록한다.
2. 토의: 연구원이 `d/round{k}/discussion/input.json`에 `notes`, `include_factors`, `fix_factors`, `add_interaction`을 적고
   `next-round --revise`를 실행한다. Python이 같은 잠금 자료로 다시 계산하고(입력이 바뀐 만큼만 결과가 바뀐다)
   에이전트2가 메모와 이전 초안을 데이터로 받아 새 초안과 답변을 낸다. 회차마다 입력·초안·해시를 `d/round{k}/discussion/`에
   남기고, 검수 대상에는 마지막 회차와 회차 목록 해시가 들어간다. 회차 수 상한은 없다.
3. 승인: `meta_option`(CONTINUE, CONFIRM_ROUND, FINALIZE, STOP, ADJUST_TARGET)과, CONTINUE·CONFIRM_ROUND이면 수정 항목
   `edits.tray_assignment`(선반마다 출처 RANK:<순위 ID> / AGENT2:<트레이 ID 또는 쌍 ID> / REGROW / CTL / INCUMBENT와 사유)를 쓴다.
   AGENT2의 쌍 ID는 두 줄 모두 같은 쌍 ID일 때만 받는다(정렬된 선반 순서로 T1·T2). 한 줄에만 에이전트2 트레이를 쓰려면
   트레이 ID(`<쌍 ID>-T1`·`-T2`)를 쓴다(한 줄 쌍 ID는 오류).
   새 처리는 승인 반영 중(`_apply_next_round_edits` 방식)에 등록·하드 필터·재해시한다. DESIGN 단계에서 등록하지 않는다
   (NEXT_ROUND 승인이 STALE이 되는 것을 막는다).
4. 연구원 메모는 지시가 아니라 참고 데이터로 넘긴다. 에이전트2 문자열은 실행하지 않고 Python이 검사만 한다.
   **메모 누적(2026-12-17 사용자 요청).** 에이전트2는 이번 메모와 직전 초안 말고도 `discussion_history`(이번 차수 앞 회차
   전부의 메모·답변)와 `previous_rounds_discussion`(지난 D 차수마다 회차 메모·답변과 승인된 결정: Python 권고, `meta_option`,
   `meta_target`, 사유)을 받는다. Python이 회차 기록 파일과 승인 기록에서 그대로 옮기며 LLM 요약을 거치지 않는다. 앞 메모와
   이번 메모가 다르면 이번 메모를 기준으로 읽는다(프롬프트 규칙 8-1). FINALIZE 인계 파일 `validity_inputs.discussion_log`에
   같은 기록(2차수~K차수)이 들어가고, E는 S14 보고서 끝에 "부록: D 단계 토의 기록"으로 붙인다(Python이 붙이며 판정에 쓰지 않는다).
5. **에이전트2 트레이의 역할 해석.** 에이전트2 스키마에는 트레이 역할이 없고 트레이는 후보 ID나 켠 요인 목록으로만 쓴다.
   그래서 Python이 트레이 설정값으로 역할을 정한다. 현 최적이나 확정 대상(이번 선택의 CONFIRM_ROUND 대상, 정지 권고의
   CONFIRM_ROUND 대상)과 설정이 같으면 그 처리를 다시 기르는 REGROW 트레이(예측을 미리 등록한 다시 재배)로, 대조군 설정과
   같으면 대조 트레이로, 그 밖은 새 조합(COMBO, 하드 필터·이미 잰 조합 검사)으로 해석한다. 에이전트2 초안 검증도 현 최적·확정
   대상과 같은 조합은 이미 잰 조합이어도 받는다(프롬프트 규칙 3). 다른 이미 잰 조합은 버린다.

## 7. 설계·실행·분석

- DESIGN v(k+1): 고른 두 처리를 고정 배정(`layout.combo_run`), 측정 계획, 원장 예측(합친 기준 자료 대비 Δlog와 바람직도,
  M_A 예측 + ψ²/식물 수 잡음; `LedgerPrediction.reference_basis = "POOLED_REFERENCE"`), 에이전트2 예상 등록.
- REGROW 트레이는 "예측을 미리 등록한 다시 재배"라서 확정 자격에 센다. 예측 모형 M_A가 없거나 맞추지 못한 결과가 있어 원장
  예측을 등록할 수 없으면 REGROW 트레이가 있는 설계는 거부한다. 판정 이력의 `preregistered`도 그 처리의 원장 예측이 설계에
  실제로 있을 때만 참이다.
- 설계·검수지·보고서·인계 파일에는 작기·공간 보정, 그에 관한 경고, 무작위·교대 배치 문구를 남기지 않는다(B6). 배치 기록은
  "정렬된 선반 순서로 고정 배정한다", 판정 방법은 "합친 기준 자료 대비"까지만 쓴다.
- 작기 실행·이상 사건·잠금은 지금 D와 같다(DRunScope, G-LEDGER). 실제 장비는 작동시키지 않는다.
- INTERPRETATION v(k): M_P 재적합, 작기별 판정과 누적 판정, 새 조합 대 현 최적 비교, 가법 대비, 원장 채점,
  에이전트3 판정 기록 초안, 연구원 승인.
- **새 조합 대 현 최적 비교는 누적 M_P(모든 작기를 합친 적합)의 결합 표본으로 한다.** 현 최적은 보통 이번 작기에 없어서
  작기별 적합에는 현 최적 집단이 없기 때문이다. 현 최적이 대조군이면 합친 기준 자료와 비교한다. 이 비교는 정보와 현 최적
  교체 규칙(8장)·정체 판정에만 쓰고, 확정 자격은 작기별 판정으로만 센다.

## 8. 정지 규칙 (새 경로)

- 확정 자격: 대조군이 아님, 최신 작기별 판정에 FAILS 없음, 작기별 판정 MEETS가 서로 다른 작기에서
  `rounds_meeting_required`(목적 양식, 기본 2) 번 이상, 그 가운데 첫 충족 뒤의 충족은 예측을 미리 등록한 REGROW 트레이여야 함,
  원장 SURPRISE가 없거나 연구원이 확인함.
- **[결정 P2] `combo.regrow_before_finalize = true`.** 위 규칙 그대로(확정 전 한 번 더 기름; 횟수는 목적 양식
  `rounds_meeting_required`가 정한다). `false`면 재현 확인을 E에 맡긴다. 이때 필요 충족은
  max(1, `rounds_meeting_required` − 1)이다(E 판정 1회를 더해 목적 횟수에 닿아야 E에서 확정할 수 있다, 2026-12-17 점검).
- **확정할 수 없는 처리(2026-12-17 점검).** 요인 표의 두 수준 조합으로 표현할 수 없거나 하드 필터에 걸리는 처리는 E 단계가
  받을 수 없으므로 확정·재실험 옵션이 없다(`settings[처리].blocked_reason`). 트레이당 GC-MS 시료가 `min_gcms_samples`보다
  적으면 모든 작기별 판정이 HELD라 2차수 NEXT_ROUND에서 거부한다. 작기 상한이 있고 남은 작기로 어떤 처리도 확정 자격에
  닿지 못하면 `BUDGET_CANNOT_QUALIFY` 확인을 요구한다(CONTINUE를 고르려면 `flag_acks`에 사유). INCUMBENT 트레이는 비교용이라
  충족 작기로 세지 않는다(세려면 예측을 미리 등록한 REGROW).
- **[결정 P2] 다시 기른 결과가 이상할 때(연구원 답 "매번 연구원이 정함").** 이력의 가장 최근 작기가 그 처리를 예측을
  미리 등록하고 다시 기른 작기(REGROW)이고, 결과가 깨끗한 MEETS가 아니면(BORDERLINE·HELD·FAILS, 또는 확인하지 않은 SURPRISE)
  `regrow_odd`다. 그 처리는 CONFIRM_ROUND(같은 조합 재실험)를 고를 수 있고, 정지 평가가 `REGROW_RESULT_ODD` 확인을 요구한다.
  어떤 선택을 하든 연구원은 `flag_acks`에 `{flag: REGROW_RESULT_ODD, reason}`으로 재실험 여부와 이유를 적는다. Python 권고는
  BORDERLINE·HELD·SURPRISE면 CONFIRM_ROUND, FAILS면 재실험을 권고하지 않는다(현 최적에서 내려가고 다음 후보로 간다).
  재실험으로 MEETS가 나와 자격을 채우더라도 FAILS 이력 때문에 현 최적 갱신 규칙이 그 처리를 현 최적으로 두지 않을 수 있다.
  그때는 연구원이 사유를 적고 FINALIZE의 대상으로 직접 고른다(can_finalize가 참이면 허용).
- 권고 순서: BLOCKED → ADJUST_TARGET(d_floor 실패, 또는 모든 후보 p_meet < `stop.p_meet_adjust`) → FINALIZE(현 최적 자격)
  → CONFIRM_ROUND(현 최적 MEETS·BORDERLINE, 또는 다시 기른 결과가 이상하고 FAILS가 아님, 자격 미달: 다음 작기
  {REGROW, 새 조합}) → CONTINUE(남은 후보 있음, 작기 상한
  `combo.max_runs`가 있으면 남음, 정체 아님) → STOP(후보 없음, 예산 소진, 정체).
- **정체** = (가) 새 조합을 기른 D 작기 가운데 최근 `stop.stagnation_rounds`(예시) 작기 연속으로 새 조합의 현 최적 대비 비교에
  BETTER가 없음 **그리고** (나) 남은 후보의 예측 ΔD 최대가 `stop.delta_min`(예시) 미만. (가)를 셀 때 새 조합이 없는 작기(다시
  재배·대조·현 최적만 기른 작기)는 새 조합을 시험하지 않았으므로 세지도 끊지도 않고 건너뛰고, HELD 비교가 있는 작기에서 끊는다.
  (나)는 옛 경로 정체 규칙의 예측 개선 조건과 같다(예측으로 더 나아질 후보가 남아 있으면 정체가 아니다).
- 첫 현 최적: M_P로 판정한 C 처리 가운데 FAILS 없는 것을 합격 등급 → 바람직도 → 조건 ID 순. 이후 교체는 새 조합이
  현 최적보다 BETTER(누적 M_P 비교, 7장)이고 FAILS·HELD가 아니며 작기별 판정 등급이 현 최적 등급 이상일 때. 현 최적이 그
  작기에 없으면 현 최적 등급은 동결된 작기별 판정 이력의 최신 판정이다(없는 것을 HELD로 보지 않는다).
- 권고는 기본값일 뿐이고 연구원이 다르게 고르면 사유가 override로 남는다.

## 9. E로 넘기기

- FINALIZE 승인 뒤 `handoff`가 `d/handoff_e.json`을 `HandoffE` 형식으로 쓴다. 새 경로 값: 합친 기준 자료 대비 예측(M_A 분산),
  `intensity_reference = POOLED_REFERENCE`, 합친 기준 자료 구성, 측정 작기 목록, `recommended_e_design = "E 설계에서 정함"`,
  M1·pooled_variance 대신 M_P 값. 작기·선반 경고 문구는 넣지 않는다.

## 10. 가상 재배 시설 시험

- 정답 변형 `V4`(작기 효과·선반×작기 효과·선반 고유 효과 0)를 더해 새 경로 시험의 기본으로 쓴다(코드 수정 없이 변형 JSON).
  변형은 프로젝트 첫 작기에 고정되므로 시험 프로젝트를 0차수부터 그 변형으로 만든다.

## 11. 바뀌지 않는 것

- 옛 CROSSOVER 경로와 그 시험(`tests/test_stage_d*.py`)은 그대로 통과해야 한다.
- `acceptance.hold_reason` 기본 동작(E 접점), 승인 사슬·재해시·STALE 규칙, 원장 해시 사슬, 에이전트 호출 경계(`slots`).
