# 검수 기록: D 단계 새 경로(PAIRED_COMBO) 반박 검수·실제 API 시험 실패 수정 (2026-12-14)

- 브랜치 `claude/d-paired-combo`, 수정 전 기준 HEAD `20dcbd5`(D 새 경로와 E 단계까지 구현).
- 근거: D 새 경로 반박 검수 지적 8건과 구현자 자기 보고의 확인 필요 항목 1건, 실제 Claude API 시험
  `tests/live_api/test_stage_d_combo_live.py` 실패 1건. 명세 `docs/decisions/stage_d_paired_combo.md`, 연구원 결정 필요 목록
  `docs/reviews/2026-12-14-의사결정-필요.md`의 [임시 결정 P1~P4].
- 지킨 것: 옛 CROSSOVER 경로와 E 단계(`herb_ai/stage_e`, 그 시험)는 바꾸지 않았다. [임시 결정 P1~P4]의 값과 정책은 바꾸지 않았고
  값은 그대로 `StageDInput.combo` 한 곳에서만 읽는다. 모든 계수·임계값은 예시값이다. 재배는 가상 재배 시설(정답 변형 V4,
  가정값), 연구원은 SIMULATED, LLM은 모의다. 실제 API 시험은 이번 수정 뒤 돌리지 않았다(주 세션이 돌린다).

## 1. 실제 API 시험 실패 사례

- 시험: `HERB_LIVE_API=1 python -m pytest -q -s tests/live_api/test_stage_d_combo_live.py`(이번 수정 전, 결과 `runs/live_stage_d_combo.json`).
- 상황: NEXT_ROUND v2 권고 CONFIRM_ROUND(대상 TRT002, 광질 단독 C 조건 = 현 최적). 토의 회차 2에서 실제 에이전트2(S18)가 쌍 두 개를
  냈고 둘 다 Python 검증(`check_combo_pairs`)을 통과했다. 두 쌍 모두 첫 트레이를 `factors_on = [LIGHT_QUALITY]`(이미 잰 C 조건,
  곧 현 최적)로 적었다. 이유 문장은 "정지 권고가 현 최적 확정 재배이므로 광질 단독 조건을 다시 기르고…", 메모 답은 "두 쌍 모두 현 최적
  확정 재배를 함께 둔다"였다.
- 실패: 시험이 쌍을 `_combo_resolve(..., "CONTINUE", None)`로 배정해 보자 Python은 AGENT2 트레이를 언제나 새 조합(COMBO) 역할로 보고
  하드 필터를 돌려 `트레이 S1(AGENT2:A2-R2-P1-T1): 하드 필터 ['DUPLICATE']에 걸린다`로 거부했다. 단언
  `all(x["resolvable"] is True ...)`가 실패했다.
- 원인(확인): 에이전트2 스키마에는 트레이 역할이 없어 "현 최적 다시 재배"를 요인 목록으로밖에 적을 수 없다. 검증 쪽(`resolve`)은
  확정 대상 조합을 이미 잰 조합이어도 받았지만, 트레이 배정 쪽은 그 트레이를 새 조합으로 해석했다. 설계 빈틈이며 아래 지적 2와 같은 뿌리다.

## 2. 지적별 처리

| 지적 | 처리 | 근거(코드에서 다시 확인한 것) | 시험 |
|---|---|---|---|
| 1 (medium) 현 최적이 그 작기에 없으면 "등급 이상" 조건이 무력 | 고침 | `stop_rule.next_incumbent` 규칙 2가 `round_results.get(cur, "HELD")`로 현 최적 등급을 HELD(0)로 보았다. 새 경로는 현 최적을 보통 그 작기에 두지 않으므로 BORDERLINE 새 조합이 MEETS 현 최적을 BETTER 하나로 밀어냈다(재현 `check_incumbent.py`: TRT002 MEETS → TRT010 BORDERLINE으로 교체) | `test_absent_incumbent_is_not_replaced_by_a_lower_grade_combo`, `test_incumbent_grade_default_keeps_the_old_path_rule`, `test_latest_status_takes_the_last_run_and_the_lower_grade`, `test_next_round_passes_the_frozen_grade_of_an_absent_incumbent` |
| 2 (low) 에이전트2가 확정 후보 조합을 넣은 쌍은 검증 통과하나 AGENT2 배정 불가 + 실제 API 빈틈 | 고침 | `combo_flow._combo_resolve` AGENT2 분기가 역할을 COMBO로 고정했다(재현 `flow2.py`: 쌍 ID 두 줄 CONFIRM_ROUND 승인이 거부됨). 1절 실제 API 실패와 같은 원인 | `test_agent2_tray_equal_to_the_incumbent_is_resolved_as_regrow`, `test_agent2_role_reading_by_setpoints` |
| 3 (low) INCUMBENT 트레이 MEETS는 미리 등록해도 확정 자격에 안 셈 | 문서로 올림(코드 정책 그대로) | `combo.combo_settings_summary`는 첫 충족 뒤의 충족을 `role == REGROW and preregistered`로만 센다. 재현 `check_stop.py`: INCUMBENT 두 번 MEETS(미리 등록) → qualifying [1], 권고 CONFIRM_ROUND / REGROW 한 번 MEETS → qualifying [1, 2], FINALIZE. [임시 결정 P1·P2]와 얽혀 있어 결정 문서 P1·P2에 결과와 연구원 질문을 적었다 | 기존 `test_stop_finalize_needs_preregistered_regrow_when_p2_true`가 지금 정책을 지킨다 |
| 4 (low) 원장 예측 없는 설계에서도 REGROW가 preregistered=True | 고침 | 설계는 M_A가 없거나 결과가 모자라면 예측 없이 만들어졌고(`metrics = []`), `analysis.acceptance_entries`는 역할만 보고 `preregistered=True`를 적었다 | `test_regrow_without_ledger_predictions_is_refused` |
| 5 (low) B6 문구가 DESIGN·INTERPRETATION 검수지와 보고서에 남음 | 고침 | `layout.combo_run`의 배치 기록 rule("무작위화·교대·뒤집기는 하지 않는다(사용자 가정 B6)"), `combo.METHOD_NOTE`("작기·선반 차이는 보정하지 않는다")가 설계·보고서 method_trace·검수지에 들어갔다(재현 `flow1.py`). 고친 뒤 끝까지 흐름 산출물을 다시 훑자 측정 계획 rule의 "분석 순서는 무작위"도 DESIGN 검수지에 남아 함께 고쳤다 | `test_full_flow_regrow_then_finalize_and_handoff`의 B6 단어 검사(넓힘) |
| 6 (low) 정체 판정에 명세에 없는 "예측 개선폭" 조건, REGROW·대조만 기른 작기도 정체로 셈 | 고침(추천대로) | `combo._combo_stagnation`이 새 조합이 없는 작기를 `n += 1`로 셌다. `combo_stop_evaluate`의 `flat` 조건은 명세 8장에 없었다 | `test_stagnation_skips_runs_without_a_new_combo`, `test_stagnation_needs_flat_predictions_and_breaks_on_better_or_held` |
| 7 (low) AGENT2 쌍 ID를 한 줄에만 쓰면 선반 위치로 트레이 결정 | 고침 | `_combo_resolve`가 쌍 ID면 `trays[i]`(i = 정렬된 선반 순번)를 골라, 같은 쌍 ID 한 줄이 놓인 선반에 따라 T1·T2가 바뀌었다 | `test_agent2_pair_id_on_one_row_is_refused[REGROW]`, `[RANK]` |
| 8 (low) 토의 입력 JSON 오류 메시지에 파일 이름 없음 | 고침 | `_combo_next_round`의 `self._read`가 `json.JSONDecodeError`를 그대로 올렸다 | `test_discussion_input_json_error_names_the_file` |
| 자기 보고: COMBO 대 현 최적 비교가 누적 M_P | 문서로 적음 | `_combo_analyze_round`가 `cum["model"]`로 비교한다. 현 최적은 보통 그 작기에 없어 작기별 적합에는 현 최적 집단이 없다 | 코드 변경 없음 |

## 3. 바꾼 것

| 파일 | 바뀐 점 | 지적 |
|---|---|---|
| `herb_ai/stage_d/stop_rule.py` | `next_incumbent(..., incumbent_grade=None)`. 현 최적이 이번 차수 판정에 없을 때 규칙 2의 등급 비교에 쓴다. None이면 지금처럼 HELD(옛 경로 동작 그대로). 알 수 없는 등급은 ValueError | 1 |
| `herb_ai/stage_d/combo_flow.py` | (가) NEXT_ROUND k ≥ 3에서 직전 현 최적의 등급을 동결된 작기별 판정 이력의 최신 판정(`_latest_status`)으로 넘긴다. (나) `_combo_agent2_same`: 에이전트2 트레이 설정이 대조군과 같으면 CONTROL, 현 최적·이번 선택의 CONFIRM_ROUND 대상·정지 권고의 CONFIRM_ROUND 대상과 같으면 그 처리의 REGROW, 그 밖은 COMBO. REGROW로 해석된 트레이는 REGROW 출처와 같은 검사(측정한 비대조군, 두 수준 조합)를 거치고 CONFIRM_ROUND의 "대상 REGROW 필요" 조건에도 센다. (다) 에이전트2 초안 검증의 `resolve`가 확정 대상뿐 아니라 현 최적 조합도 받는다. 에이전트2 입력에 `regrow_target_factors_on`을 더했다. (라) AGENT2 쌍 ID는 두 줄 모두 같은 쌍 ID일 때만 받고, 한 줄이면 트레이 ID(`-T1`·`-T2`)를 쓰라는 오류. (마) REGROW 트레이가 있는데 원장 예측을 만들 수 없으면 설계 거부. (바) 새 경로 측정 계획 rule에서 "무작위" 문구를 뺐다. (사) 토의 입력 JSON 오류 메시지에 파일 경로 | 1, 2, 4, 5, 7, 8 |
| `herb_ai/stage_d/analysis.py` | `acceptance_entries`: 설계 kind가 COMBO_RUN이면 `preregistered`는 그 처리의 원장 예측이 설계에 있을 때만 참(옛 경로는 그대로) | 4 |
| `herb_ai/stage_d/combo.py` | `METHOD_NOTE`를 "새 경로 식물 단위 모형 M_P: 합친 기준 자료 대비"로. `_combo_stagnation`이 새 조합이 없는 작기를 건너뛴다. `combo_stop_evaluate` 설명에 정체 정의를 명세 8장과 같게 적었다 | 5, 6 |
| `herb_ai/stage_d/layout.py` | `combo_run` 배치 기록 rule을 "정렬된 선반 순서로 고정 배정한다"까지만 | 5 |
| `herb_ai/llm/prompts.py` | `propose_combo_pairs` 규칙 3: 현 최적·확정 대상과 같은 조합은 이미 잰 조합이어도 쓸 수 있고 factors_on으로 그 처리가 켠 요인을 쓰면 Python이 REGROW로 해석한다. 다른 이미 잰 조합은 버려진다. 스키마는 바꾸지 않았다(역할 필드 대신 설정값으로 해석) | 2 |
| `tests/test_stage_d_combo_fixes.py`(새 파일, 12개) | 위 표의 회귀 시험 | 1, 2, 4, 6, 7, 8 |
| `tests/test_stage_d_combo_e2e.py` | B6 단어(보정·교대·무작위·뒤집·선반 효과·작기 효과·선반×작기·가반복·작기 간·교차·경고·B6) 검사를 D 차수마다 DESIGN·INTERPRETATION 검수지, `d/round{k}/report.json`·`design.json`, `d/handoff_e.json`으로 넓혔다 | 5 |
| `tests/live_api/test_stage_d_combo_live.py` | 쌍 단언을 현실적으로 바꿨다(아래 4절) | 2 |
| `docs/decisions/stage_d_paired_combo.md` | 6장: 쌍 ID 규칙, 에이전트2 트레이 역할 해석. 7장: REGROW는 원장 예측 필수, B6 산출물 문구, COMBO 대 현 최적 비교는 누적 M_P. 8장: 정체 정의(구현대로), 현 최적 교체의 등급 비교(없으면 동결 이력 최신 판정) | 1, 2, 4, 5, 6, 7, 자기 보고 |
| `docs/reviews/2026-12-14-의사결정-필요.md` | P1·P2에 지적 3 결과와 연구원 질문 | 3 |
| `docs/reviews/2026-12-13-d-paired-combo-flow.md` | 2절 표: 비교 행에 명세 반영 표시, 정체 판정 차이 행 | 6, 자기 보고 |
| `docs/STATUS.md` | 새 경로 행에 이 기록 연결, 실제 API 시험 실패와 미재실행 사실 | — |

## 4. 실제 API 시험 단언 변경

- 바꾼 것: `all(x["resolvable"] is True ...)`(모든 쌍이 CONTINUE로 배정되어야 함) →
  (1) 쌍 트레이의 후보 ID·설정값이 Python 순위표와 같음(그대로), (2) 허용된 작기 여는 선택(CONTINUE, 권고가 CONFIRM_ROUND면 그 대상의
  CONFIRM_ROUND)마다 `_combo_resolve`로 배정해 보고 하나라도 통과하면 쓸 수 있는 쌍, (3) 쓸 수 있는 쌍이 하나 이상,
  (4) 쓸 수 없는 쌍은 선택마다 비어 있지 않은 거부 사유, (5) 결과 파일 `agent2.resolvable`에 쓸 수 있는 쌍 수·전체 쌍 수·비율과
  선택별 해석 역할을 남긴다.
- 이유: 에이전트2 쌍은 연구원이 고를 때만 쓰는 초안이라 모든 쌍이 배정을 통과할 필요는 없다. 대신 쓸 수 있는 쌍이 하나도 없거나
  거부 사유 없이 버려지는 것은 실패로 본다.
- 모의 확인(실제 API 아님): 시험 본문을 모의 클라이언트로 돌리고 회차 2 초안을 1절 실패 사례와 같은 모양(첫 트레이 = 현 최적 요인 목록)으로
  바꾸자 쌍 1개가 CONTINUE·CONFIRM_ROUND 모두 `[["REGROW", "TRT002"], ["COMBO", ...]]`로 배정되었고 비율 1.0이 기록되었다
  (실행 스크립트는 작업 공간에 두었고 저장소에 넣지 않았다. 실제 결과 파일은 원래 내용으로 되돌렸다).

## 5. 검증

- 수정 전 코드로 새 회귀 시험을 돌리면(소스만 되돌림): `tests/test_stage_d_combo_fixes.py` 12개 가운데 11개 실패(남은 1개는 시험 안 도우미
  확인), 끝까지 흐름 시험은 B6 단어 검사에서 실패(`DESIGN_v3.json`의 "교대" 등 13건). 수정 뒤 모두 통과.
- `python -m pytest -q -p no:cacheprovider tests/test_stage_d_combo_flow.py tests/test_stage_d_combo_unit.py tests/test_stage_d_combo_e2e.py`
  → 92 통과(수정 직후, B6 시험을 넓히기 전).
- 전체 `python -m pytest -q -p no:cacheprovider`와 `python tools/check_concept_terms.py` 결과는 6절.

## 6. 전체 시험 결과

- `python -m pytest -q -p no:cacheprovider` → **626 통과, 7 건너뜀**(실제 API 시험), 2분 27초. 수정 전 기준(20dcbd5)에서 더한 시험은
  `tests/test_stage_d_combo_fixes.py` 12개이고, 옛 CROSSOVER 경로와 E 단계 시험은 바꾸지 않고 그대로 통과했다.
- `python tools/check_concept_terms.py` → 옛 개념 표현 0건.

## 7. 남은 것

- 실제 API 시험(`HERB_LIVE_API=1`)은 이번 수정 뒤 돌리지 않았다. 바뀐 프롬프트 규칙 3과 트레이 역할 해석은 모의로만 확인했다(MOCK_TESTED).
- 지적 3(INCUMBENT 트레이를 확정 자격에 셀지)은 [임시 결정 P1·P2] 연구원 답을 기다린다.
- 0차수·C 검수지(DESIGN v1·v2, INTERPRETATION v1)와 작기 계획(`round0_plan.json`의 식물 층화 무작위 표본)에는 "무작위"·"보정" 문구가
  남아 있다. 이번 범위(D 새 경로 산출물) 밖이다. NEXT_ROUND 검수지의 탐색 공간 추적에 있는 "경고: 원적색은 PPFD에 대한 비율…"은
  요인 정의 경고이며 작기·공간 차이와 관계없다.
