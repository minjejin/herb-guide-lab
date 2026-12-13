# D 재검수 병합과 미검출 성분 대체 규칙 통일

- 날짜: 2026-12-13
- 범위:
  - `claude/stage-d-check`의 D 재검수 커밋 `7e2f1fb`([재검수 기록](2026-12-13-stage-d-recheck.md))을 `claude/stage-a-preparation`에 병합했다.
  - 그 커밋이 만든 미검출 대체 회귀(RNM-01·RNM-02)를 "검출 여부로 나누는 규칙"으로 고쳤다.
- 기준 버전:
  - 병합 전: `a193511`(PR #8 머리, E 설계 포함)
  - 재검수: `7e2f1fb`
  - 병합 커밋: `4fbddf8`(충돌 없음)
- 판단 근거:
  - 사용자 요청: "검출 여부로 나누는 방안으로 너가 고쳐줘. 그 이후에 해당 부분에서의 테스트를 다시 진행해서 같은 문제가 없도록 조치를 취해"
  - 재검수 커밋 반박 검토(작업 흐름 `wf_417ffc3b-874`, 아래 1절)
- 모의와 실제: 모두 모의 LLM, 모의 연구원(SIMULATED), 가상 재배 시설로 확인했다. Claude API는 쓰지 않았다.

## 1. 재검수 커밋 검토 결과 (병합 전)

세 관점(기록 주장 대조, 회귀·호환, 수치·정지 규칙)으로 결함을 찾고 관점마다 반박 검증했다.

- **기록의 주장:** 26개 가운데 25개가 재현으로 확인됐다.
  - 새 시험 45개는 `9eceeea`에서 모두 실패하고 `7e2f1fb`에서 모두 통과했다.
  - 전체 시험은 364개 통과, 4개 건너뜀이었다.
  - 4절 첫 행의 후보 좌표·표준편차는 NumPy 2.3.5에서만 그대로 나온다(RCL-01, minor). 결론은 같다.
- **새 결함:**

| ID | 심각도(검증 후) | 내용 | 이번 처리 |
|---|---|---|---|
| RNM-01 | major, CONFIRMED | 측정 경로에서 상대 조성 하한을 빼면서, 미검출 성분이 농도 단계 대체값(검출 한계 × 0.5)을 총함량으로 나눈 값을 그대로 쓰게 됐다. 그 값이 총함량을 따라 움직여 가짜 효과가 생긴다. 예시 양식에서 C 소급 대조군 거리 2.10 → 5.52, estragole 효과 0 → −0.126, 바람직도 순위가 뒤집혔다 | **고침**(2절) |
| RNM-02 | major, CONFIRMED | 측정 경로만 대체 규칙이 바뀌었다. 목표 도달 기준값(d_floor), 대리 모델 기준값, C 분석, 운영 특성 도구는 고정 0.05%를 계속 썼다. 미량 목표 양식에서 예측 거리 0.5, 실측 3.9가 되어 탐색만 권고했다 | **고침**(2절) |
| RRG-01 | major, CONFIRMED | 첫 측정 자료 등록이 자료 파일을 쓴 뒤 시작 기록을 쓰기 전에 끊기면, NO_START_TIME 검사 때문에 재등록·설정 내보내기가 모두 거부되어 그 차수가 멈춘다 | 남음(이번 요청 범위 밖) |
| RNM-04 | minor, CONFIRMED | 극단값(EC 1e308) 수정이 연구원 직접 수정 경로(`set_candidate_value`)에 닿지 않아 OverflowError가 난다 | 남음 |
| RRG-03 | minor, CONFIRMED | 연구원 안내 35행(C 명령 거부)과 107행(C 명령으로 복구)이 모순된다 | 남음 |
| RRG-02, RNM-03 | minor, PLAUSIBLE | 재검수 전 미승인 잠금 검수지의 오류 문구가 원인을 잘못 설명한다. 검출 한계 없는 미검출 행이 있으면 GC-MS 집계에서 빠진다(재검수 의도와 같음) | 남음 |

## 2. 원인과 수정: 미검출 대체 규칙을 한 곳으로

**원인.** 미검출 대체 규칙이 둘이었다.
1. 농도 단계 대체: 검출 한계 × 대체 계수를 넣고 총함량으로 나눈다. 상대 조성이 총함량을 따라 움직인다.
2. 상대 조성 하한: max(상대 조성, 0.05%).

재검수 전에는 ①에 ②를 다시 씌워서 미검출은 늘 0.05%였다. 대신 검출된 미량값(0.01%·0.02%)까지 0.05%로 눌렸다. 재검수는 이 문제를 고치려고 측정 경로에서 ②를 뺐고, 그러자 미검출이 ①을 따라 움직이게 되었다.

**수정(사용자 결정: 검출 여부로 나눈다).**
- 새 모듈 `herb_ai/core/composition.py`가 규칙을 한 곳에서 정한다.
  - `is_detected(conc, lod)`: 농도가 양수이고 검출 한계 이상이면 검출이다(B·C·D 공통).
  - `substituted_rel(rel, 성분, detected, lod_sub)`: 검출된 성분은 측정 상대 조성을 그대로, 미검출 성분은 고정 대체값 `below_lod_relative_pct × lod_replacement_factor`(예시 0.05%)를 쓴다. 검출 정보가 없는 구형 행은 예전 규칙(max)을 유지한다.
- 이 규칙을 쓰는 곳:

| 파일 | 변경 |
|---|---|
| `herb_ai/stage_d/stats.py` `unit_summaries` | 목표 성분 log 상대 조성에 `substituted_rel`을 쓴다 |
| `herb_ai/stage_d/pipeline.py` `_unit_rows_raw` | 검출 판정을 `is_detected`로 바꿨다(동작은 같다) |
| `herb_ai/stage_c/pipeline.py` `_plant_rows`, 새 `_plant_detected` | C 식물 행에 `detected`(검출된 성분 목록)를 더했다 |
| `herb_ai/stage_c/analysis.py` `analyze_condition` | 효과와 바람직도의 상대 조성에 `substituted_rel`을 쓴다(검출된 미량값은 하한을 씌우지 않는다) |
| `tools/oc_stage_d.py` 참값 | 파이프라인과 같은 규칙으로 참 조성을 계산한다 |
| `acceptance.d_floor`, `surrogate.pooled_control_baseline` | 바꾸지 않았다. 이미 같은 고정 대체값(`StageD._lod_sub`)을 쓴다 |

- 농도 단계 대체(①)는 절대 함량(강도) 계산에만 남는다.
- 문서: `docs/stage_d_guide.md`(56행), `docs/decisions/stage_d_design.md` 8.1절 목표 성분 행을 고쳤다.

**A·B·C에 미치는 영향.** C 판정은 검출된 성분의 상대 조성이 0.05% 미만일 때만 달라진다(이전에는 0.05%로 눌렸다). 기존 C 시험은 모두 그대로 통과했다. `herb_ai/feasibility/assess.py`(실현 가능성 판정)는 측정 판정 경로가 아니라 문헌·기준 평균을 쓰는 계산이어서 이번에 바꾸지 않았다.

## 3. 시험

### 3.1 재현 확인 (검토자 재현 스크립트를 다시 돌림)

| 경우 | 재검수 커밋(`7e2f1fb`) | 수정 뒤 |
|---|---|---|
| 예시 양식, D가 다시 계산한 C 결과의 향 거리(대조군 / 처리) | 5.5196 / 5.5586 | **2.1004 / 2.0292**(C 보고서와 같다) |
| 예시 양식, estragole 효과 lnRR | −0.1261(식물 단위 구간 유의) | **약 0**(−3.7e−16) |
| 예시 양식, 처리 바람직도 | 0.5920 | **0.6066**(C 보고서와 같다) |
| 미량 목표 양식(0.08%, 상한 0.75), 측정 대조군 거리 / 대리 모델 기준 거리 | 3.93 / 0.41 | **0.5452 / 0.5452** |
| 미량 목표 양식, C 소급 합격 판정과 허용 옵션 | 둘 다 FAILS, 확인 차수 빠짐 | BORDERLINE, CONTINUE·CONFIRM_ROUND·STOP·ADJUST_TARGET |

### 3.2 새 회귀 시험 `tests/test_nondetect_substitution.py` (5개)

| 시험 | 확인하는 것 |
|---|---|
| `test_core_rule_splits_by_detection` | 검출 미량값은 그대로, 미검출은 고정값, 구형 행은 max, 검출 정의 |
| `test_nondetect_does_not_follow_total_content` | 총함량만 1.3배 바꿔도 미검출 성분의 log 상대 조성이 같다. 강도는 log 1.3만큼 바뀐다 |
| `test_d_retro_matches_c_report_and_nondetect_has_no_effect` | 예시 양식 종단: D가 다시 계산한 C 결과의 거리·바람직도가 C 보고서와 같다. 늘 미검출인 목표 성분의 효과가 0이고 구간이 0을 포함한다 |
| `test_gate_surrogate_and_measurement_use_one_substitute` | 미량 목표 양식 종단: d_floor, 대리 모델 기준값, 실측이 같은 대체값을 쓴다. 대리 모델 대조군 거리가 실측 대조군 거리와 같고, 대조군이 구조적으로 FAILS가 되지 않는다 |
| `test_no_second_substitution_rule_in_measured_paths` | C·D 분석과 운영 특성 도구에 `max(… lod_sub)` 같은 별도 대체 규칙이 다시 들어오지 않는다(구형 행 설명 줄만 예외) |

**되돌림 확인.** 수정을 하나씩 되돌린 사본에서 새 시험을 돌렸다.
- D `unit_summaries`를 재검수 규칙으로 되돌리면 시험 3개가 실패했다(총함량, C·D 일치, 게이트·대리 모델·실측 일치).
- C `analyze_condition`을 max 규칙으로 되돌리면 마지막 감시 시험이 실패했다. 처음 쓴 검색식은 괄호가 겹친 표현을 놓쳐서 고친 뒤 확인했다.
- 운영 특성 도구를 max 규칙으로 되돌려도 마지막 감시 시험이 실패했다.

**고친 기존 시험(결함 동작을 단언하던 것).**
- `tests/test_stage_d_recheck_stats.py::test_incomplete_locked_profiles_do_not_count_as_gcms`: 미검출 k2가 log 0.01이라고 단언하던 것을 log 0.05로 바꿨다. 검출된 미량값이면 log 0.01이라는 단언을 따로 더했다.
- `tests/test_stage_d_stats.py`의 기준 구현 `_plant_rows_reference`: C 식물 행에 `detected`를 독립적으로 계산해 더했다.

### 3.3 명령과 결과

| 명령 | 결과 |
|---|---|
| `python -m pytest -q -p no:cacheprovider` | **369개 통과, 4개 건너뜀**(실제 API 시험). 병합 직후 364개에 새 시험 5개를 더했다 |
| `python tools/check_concept_terms.py` | 0건 |
| `git diff --check` | 문제 없음 |
| `python tools/oc_stage_d.py --reps 1 --variants V1 --form reachable`과 `--form example` | 오류 없이 실행된다(도달 가능 양식 FINALIZE 1, 예시 양식 ADJUST_TARGET 1) |

## 4. 남은 한계

- 대체값 0.05%는 가정값이다. 검출된 미량값이 대체값보다 작을 수도 있다(예: 검출 0.01%, 미검출 0.05%). 미량 목표 성분이 거리를 지배하는 문제는 그대로이며, D 설계 11장 #1의 사용자 결정으로 남는다.
- 재검수 검토의 RRG-01(측정 등록 중단 뒤 막다른 길, major), RNM-04, RRG-03, RRG-02, RNM-03은 이번에 고치지 않았다.
- 재검수 기록이 말하는 C 재검수 브랜치(`claude/stage-c-check`)는 원격 저장소에 없다. 그 브랜치도 C `_plant_rows`에 `detected`를 더한다고 적혀 있어, 나중에 합칠 때 이 파일에서 충돌이 날 수 있다.
- 운영 특성(변형마다 20회)은 다시 돌리지 않았다. 도달 가능 양식에는 미검출 목표 성분이 없어서 이번 수정의 경로를 지나지 않는다.
