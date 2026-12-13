# D 단계 재검수와 수정 근거

2026-12-13 · `minjejin/herb-guide-lab` · `claude/stage-d-check`

## 범위와 판정 기준

연구원의 D 단계 검수 요청과 변경 근거를 Markdown으로 남기라는 요청에 따라 2차수 이후 조합 최적화, 승인 사슬, 가상 시설 결과를 점검했다. 기준은 [PR #8](https://github.com/minjejin/herb-guide-lab/pull/8)의 `9eceeeaee36672168dd53764efe5a30154f05943`이다. 조회 당시 `main`은 PR #7 병합본 `ff422a0`이고 파일 내용은 D가 갈라진 `204a0b5`와 같았다. 기존 C 재검수 작업 폴더는 보존하고 별도 작업 트리에서 수행했다.

- [D 설계](../decisions/stage_d_design.md) 3.5절의 자원 상한, 6장의 후보 선정, 7장의 에이전트 근거, 8장의 통계·정지·인계, 9장의 승인·원장, 12.7절의 종단 시험을 기준으로 삼았다.
- [D 연구원 안내](../stage_d_guide.md)와 [이전 D 검토](2026-12-12-stage-d.md), C 재검수 작업본의 `docs/reviews/2026-12-12-stage-c-recheck.md` 및 해당 회귀 시험을 대조했다. C 재검수 문서는 PR #8에 포함되지 않는다.
- A 목적·카탈로그·문헌 검수 → B 기준 재배·품종 확정 → C 작기 1·2 잠금, INTERPRETATION v1, EVIDENCE_TABLE v2와 DB v2 → D NEXT_ROUND v2, DESIGN v3 → 탐색 작기 3·4·5 → INTERPRETATION v2 → 확인 작기 6·7 → FINALIZE와 E 인계까지 연결했다. 다른 경로의 STOP과 ADJUST_TARGET도 확인했다.
- `tests/test_stage_d.py`의 도달 가능 시험 양식, V1, 선반 시드 7, C 시드 601·602, D 작기 n의 시드 500 + 101×n을 사용했다. 모든 승인자는 SIMULATED, 에이전트는 모의 클라이언트다. 아래 임계값·농도·수량은 재현용 예시다.

## 원인과 조치

표의 시험명은 각 절에 적은 파일의 함수명에서 `test_` 접두사만 생략했다. 매개변수 조합은 개별 시험으로 센다.

### 1. 작기·시료 예산과 확인 대상

`herb_ai/stage_d/stop_rule.py`, `herb_ai/stage_d/pipeline.py`에 반영했다. 시험은 `tests/test_stage_d_recheck_stop.py` 9건 및 `tests/test_stage_d_recheck_pipeline.py`의 시료 예산 3건이다.

| 재현 및 시험 | 수정 전 결과와 원인 | 기대값과 수정 결과 |
|---|---|---|
| `gcms_remaining_controls_both_recommendation_and_choice`에서 D 3작기 사용, 작기당 12개, 잔여 0·23·24·35·36개 | `gcms_samples_max`가 예산 계산으로 전달되지 않아 모두 CONTINUE. 사용량도 없었다 | 0·23개는 STOP(BUDGET), 24·35개는 CONFIRM_ROUND, 36개는 CONTINUE. 승인 선택 검사와 권고가 일치한다 |
| `gcms_cap_from_approved_protocol`에서 최초 상한 0·35·36개, `gcms_budget_uses_protocol_and_preserves_unlimited_input`에서 작기당 8개 | 예산 0에도 탐색을 허용했다. 절차서로부터 차수별 필요량을 구할 수 없었다 | 선반당 6주면 탐색 36개, 확인 24개다. 작기당 8개라면 각 24·16개다. 유한 상한은 검수·설계·첫 재배 시작 때 재검사하고 남은 시료를 상태에 표시한다. 상한 미지정은 기존 동작을 유지한다 |
| `gcms_cap_does_not_prevent_finalization` | 잔여 0개에도 새 탐색을 허용했다 | 기존 자료로 가능한 FINALIZE는 유지하고 추가 차수를 막는다 |
| `outside_incumbent_is_never_recommended_for_confirmation`에서 탐색 공간 밖 TRT002가 1회 MEETS이고 두 작기만 남은 경우 | 현 최적의 확인 자격을 검사하지 않아 다른 대상이 없으면 AssertionError, 있으면 승인 단계에서 거부할 TRT002를 권고했다 | `can_confirm`을 확인해 STOP(BUDGET). 공간 안 TRT004가 유효하면 사유를 남기고 수동 확인 가능 |

예산은 시작한 D 작기 수에 승인된 두 선반의 계획량을 곱해 차감한다. 실패·결측을 자동 환급하지 않는다. 정지 규칙은 탐색에 3작기분을 확보한다. 탐색이 두 처리만 남아 축소되더라도 다음 차수에서는 실제 시작한 작기만 차감한다. 실험실 청구량·단가를 계산하지 않는다.

### 2. 잠금, 기록 누락, 재시도, C 복구와 종료 파일

`herb_ai/stage_d/pipeline.py`, `herb_ai/stage_d/ledger.py`, `herb_ai/stage_c/cli.py`에 반영했다. 아래 시험과 1절·3절의 파이프라인 시험을 합쳐 `tests/test_stage_d_recheck_pipeline.py` 15건이다.

| 재현 및 시험 | 수정 전 결과와 원인 | 기대값과 수정 결과 |
|---|---|---|
| `d_lock_is_bound_to_its_run`에서 선반당 12주 전수 채취, 작기 3의 data 폴더를 작기 4로 복사 | 두 작기가 같은 설계 승인과 동일한 식물·시료 명단을 써서 다른 선반 배치에도 잠금이 유효했다. 일부 채취 시에는 명단 차이로 거부돼 전수 채취로 좁혔다 | 새 D 잠금에 작기와 선반 배치를 함께 해시한다. 원본만 유효하다. 구판은 승인 해시가 맞고 같은 차수에서 잠금 버전이 중복되지 않아야 한다 |
| `missing_start_not_restamped_on_export`, `export_only_start_cannot_disappear_from_budget`에서 CSV 등록 뒤 시작 시각 또는 설정 내보내기 뒤 작기 시작 정보 유실 | 재내보내기로 시각이 새로 붙거나 잔여 작기가 5에서 6으로 증가했다. 시작 출처와 감사 사건을 읽지 않았다 | 시작 출처·감사 사건·측정 자료를 대조한다. 잔여 5작기를 유지하고 NO_START_TIME으로 거부한다. 처음 등록하는 자료는 성공한 경우에만 시작 처리한다 |
| `ledger_partial_registration_retry_before_start`에서 DESIGN v3 승인 후 첫 예측만 저장하고 입출력 오류를 주입 | 재시도 시 같은 검수지라 조기 반환해 원장 게이트가 계속 실패했다 | 작기 시작 전 등록 완료 사건이 없으면 동일 승인으로 미등록 예측만 추가한다. 다시 실행해도 승인 ID와 완료 사건 1건을 유지한다. 완료 사건 뒤 지운 행은 복구하지 않는다 |
| `ledger_valid_last_row_without_newline`에서 첫 줄 끝 개행만 제거 후 6건 등록 | 기존 검증을 통과한 마지막 JSON과 다음 JSON이 한 줄로 붙어 사슬이 깨졌다 | 필요할 때만 구분 개행을 추가한다. 6행, 머리 해시, 순번 검증이 일치한다 |
| `c_relock_recovery_before_first_d_run`에서 설계 승인 뒤 D 작기 시작 전 C 작기 1 재잠금 | C 분석 승인이 무효가 되었으나 C 명령은 D 입력 파일이 있으면 무조건 종료 코드 2였다 | 유효했던 C 분석·근거 표가 무효이고 D 시작·종료 기록이 없을 때만 StageD 보호 검사를 거쳐 복구한다. 두 재승인과 DB v2 저장 뒤 NEXT_ROUND를 다시 열었다. D 시작 뒤에는 기존 금지를 유지한다 |
| `terminal_must_match_saved_content_and_decision`, `saved_finalist_matches_approval_target`, `stop_outputs_reject_content_change` | 설정값 삭제, 승인 대상 변경, 중단·목표 조정 사유 수정에도 ID만 같으면 유효했다 | 승인 ID, 결정과 파일 종류, 확정 처리, 감사 사건의 마지막 저장 해시를 검사한다. 다른 종류로 복사하거나 내용이 바뀌거나 JSON이 깨지면 무효다. 원본 승인에서 같은 인계 파일을 다시 생성하면 유효하다 |

구판 호환 확인에는 PR 원본의 V1 종단 시험이 만든 프로젝트 사본을 새 코드로 열었다. 작기 3~7의 기존 잠금 5건, 원장 사슬과 E 인계가 유효했다. 과거에 기록하지 않은 작기 식별자를 소급 생성하지 않았다. 구판 단일 사본의 출처나 감사 기록과 산출물이 함께 변조된 경우까지 증명할 수 없다.

### 3. GC-MS 자료와 통계 판정

`herb_ai/stage_d/pipeline.py`, `herb_ai/stage_d/stats.py`, `herb_ai/stage_d/analysis.py`에 반영했다. 시험은 `tests/test_stage_d_recheck_stats.py` 10건과 파이프라인 2건이다.

| 재현 및 시험 | 수정 전 결과와 원인 | 기대값과 수정 결과 |
|---|---|---|
| `recorded_nd_and_omitted_target_are_distinct`, `incomplete_locked_profiles_do_not_count_as_gcms`에서 12주 중 한 행 누락, 0·한계 미기재 1주, 한계 0.01 미검출 1주, 검출 9주 | 누락한 식물의 나머지 성분만 합해 강도 입력이 602.835가 됐다. 미검출 대체 불가 시료도 GC-MS 1주로 셌다 | 누락·대체 불가의 절대 합은 없음, 명시한 미검출은 한계 대체 후 사용한다. 검출 비율은 9/11이다. 불완전 시료의 GC-MS 기여는 0이며 생체중은 남긴다 |
| `trace_concentrations_keep_c_recheck_effect`에서 상대 조성 0.01%와 0.02%, 상대 대체값 0.05% | 이미 농도 단계에서 미검출을 대체했는데 양수에 다시 하한을 적용해 두 로그값의 차이가 0이었다 | 측정 정보가 있는 잠금 행은 양수 조성을 그대로 쓰며 차이는 ln(2) ≈ 0.693147이다. 측정·검출 정보가 모두 없는 구형 요약 입력에만 기존 하한을 유지한다 |
| `noncomparable_concentration_units`에서 C 작기 1·2와 D 작기 3의 농도 단위가 다름 | 한 작기 안에서만 단위를 검사해 단위가 섞인 절대 함량을 함께 추정했다 | 합동 요약 전에 작기 간 단위 불일치로 중단한다. 자동 환산하지 않는다 |
| `iterator_keeps_c_shelf_prior_after_unit_loss`, `duplicate_shelf_run_is_not_independent_replication` | 현 최적 단위 하나를 뺀 단발 반복자의 두 번째 순회에서 C 자료를 잃어 전부 HELD였다. 중복 선반도 반복으로 셌다 | 입력을 한 번만 읽어 목록과 동일한 MEETS·HELD·MEETS를 얻고, 현 차수의 중복 작기·선반은 거부한다 |
| `exact_target_has_no_log_distance_ratio`에서 처리 또는 대조군 향 거리 0 | log(0) 예외 또는 바람직도 비교 불가를 NEGATIVE로 판정했다 | 로그 비율을 채점할 수 없으면 UNOBSERVABLE, 비교할 바람직도가 없으면 UNDETERMINED로 남긴다 |
| `expectation_direction_uses_unrounded_interval`, `agent_number_table_covers_scored_expectations` | 구간 하한 0.0000003을 6자리로 반올림해 방향이 미정이 됐다. 예상·관측·절대 오차의 인용 ID가 없었다 | 원 구간으로 DIRECTION_HIT을 판정하고 표시할 때만 반올림한다. 처리와 예상 ID에 세 수치를 연결한다 |
| `reference_sample_interval_covers_plant_interval_and_trace`에서 기준 시료 1000, 신뢰수준 90%, 단위 내 분산 1 | 식물 단위 구간을 빠뜨려 강도 하한 0.89887, MEETS. 설명은 대조군과 97.5%로 고정됐다 | 두 구간을 포괄해 하한 0.58665, 상한 1.73326, BORDERLINE이다. 기준 시료와 실제 95% 상한 분위 계산을 표시한다. 분석 함수 직접 시험이며 G0-6 입력 제한은 유지했다 |

### 4. 탐색 범위, 불확실성과 민감도

`herb_ai/stage_d/acquire.py`, `herb_ai/stage_d/surrogate.py`, `herb_ai/stage_d/space.py`와 `tests/test_stage_d_recheck_model.py` 4건에 반영했다.

| 재현 및 시험 | 수정 전 결과와 원인 | 기대값과 수정 결과 |
|---|---|---|
| `conservative_can2_must_pass_original_uncertainty_limit`에서 합성 선반 모형 시드 1, 현 최적 CONTROL, 반경 0.1, 과신 원장, 사후 표준편차 상한 0.031 | 첫 후보를 가상 관측한 모형으로만 걸러 두 번째 후보 (원적색 0.05, EC 1.8)의 원모형 표준편차 0.037120이 상한을 넘었다 | 실제 원모형과 가상 모형 양쪽에서 상한을 확인한다. 첫 후보 (0.02, 1.8)는 유지하고 두 번째 후보는 (0.04, 1.7), 표준편차 0.027481이다 |
| `optional_lod_exclusion_preserves_candidates_when_distance_undefined`에서 검출 한계에 묶인 성분 제외 후 한 성분만 남거나 대조군과 목표가 일치 | 보조 민감도 계산에서 향 점수를 정의할 수 없어 전체 제안이 ValueError로 중단됐다 | 해당 계산에 한해 NOT_AVAILABLE과 사유를 기록하고 주 후보 2개와 나머지 검사를 보존한다 |
| `extreme_finite_value_blocked_even_when_step_ratio_overflows`에서 EC 1e308, 간격 0.1 | 간격비가 무한대가 되어 반올림 중 OverflowError가 났다 | 간격비 유한성을 확인하고 거리에는 hypot을 사용해 RANGE·GRANULARITY 등 차단 사유를 반환한다 |

### 5. 에이전트 근거와 숫자 인용

`herb_ai/llm/grounding.py`의 D 전용 검사와 `tests/test_stage_d_recheck_agents.py` 7건에 반영했다. 설계 7.1·7.2절과 D 판정 초안 프롬프트의 근거·반대 근거 지침을 대조했다.

| 재현 및 시험 | 수정 전 결과와 원인 | 기대값과 수정 결과 |
|---|---|---|
| `huge_finite_modification_preserves_other_draft_items`에서 EC 1e308, 간격 0.1 | 반올림 예외로 전체 초안 처리가 멈췄다 | OUT_OF_RANGE로 해당 수정안과 그 전제에 의존한 예상만 제외한다 |
| `positive_draft_needs_own_effect_alongside_other_references`에서 B1, 예측 또는 비교 ID만 제시 | 빈 근거 여부만 확인해 POSITIVE를 통과시키고 뒤의 정상 초안을 중복으로 버렸다 | POSITIVE·NEGATIVE는 자신의 EFF-D 효과를 하나 이상 인용해야 한다 |
| `second_candidate_name_is_not_a_citation_of_first_candidate`에서 CAN2 문장이 CAN의 50.1g을 사용 | 부분 문자열을 검사해 CAN까지 언급한 것으로 처리했다 | 처리 ID·역할 ID 경계를 확인해 잘못된 숫자 인용을 제외한다 |
| `unrelated_absence_in_text_does_not_declare_counter_evidence`, `counter_evidence_id_does_not_replace_required_statement` | ‘비교 값은 없음’ 또는 반대 근거 ID와 공백 문장이 통과했다 | 반대 근거가 없으면 ‘반대 근거 없음’을 명시하고, 공백만 있으면 MISSING_FIELD로 제외한다 |

## 재현 방법과 검증 기록

Python 3.12.14, pytest 9.2.0, Pydantic 2.13.4, NumPy 2.3.5를 사용했다. 저장소 루트에서 다음과 같이 실행했다. `python`은 검수 가상환경의 인터프리터다. 외부 API를 끄고 외부 pytest 플러그인을 자동으로 불러오지 않았다. 최종 병렬 작업에서는 각 프로세스의 BLAS 스레드를 1개로 제한했다.

```bash
export HERB_LIVE_API=0 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest -q -rs --tb=short
before=$(mktemp -d)
git archive 9eceeea | tar -xf - -C "$before"
cp tests/test_stage_d_recheck*.py "$before/tests/"
(cd "$before" && python -m pytest -q tests/test_stage_d_recheck*.py --tb=short)
export OPENBLAS_NUM_THREADS=1
python -m pytest -q --tb=short -rs
python tools/oc_stage_d.py --reps 5 --variants V0,V1,V2,V3 --seed 20261212 --form reachable --workers 1
git diff --check
```

첫 번째 전체 시험은 수정 전 기준 버전에서 실행한다. 아래 결과는 시험을 추가한 순서대로 구분했다.

| 검증 범위 | 확인 결과 |
|---|---|
| PR #8 원본 전체 | 319건 통과, 실시간 API 4건 제외 |
| 1차 신규 시험 40건만 원본에 복사 후 실행 | 40건 실패. 첫 부분 채취 시험이 잠금 복사를 거부해 전수 채취 재현으로 보완한 뒤의 결과다 |
| 1차 수정 후 `python -m pytest -q tests/test_stage_d_recheck*.py --tb=short` 및 전체 | 신규 40건 통과, 전체 359건 통과, 4건 제외 |
| 미량 농도, 설정 내보내기 후 시작 정보 유실, 확정 대상 불일치, STOP·ADJUST_TARGET 파일 검사 5건 추가 후 원본 재실행 | 신규 45건 전부 실패. 에이전트 7건, 모형 4건, 파이프라인 15건, 통계 10건, 정지 9건 |

시료와 납기 상호작용은 아래 조건으로 380개를 모두 확인했다. `_r2(counts=False)`는 첫 차수의 소급 충족을 세지 않는 모의 이력이다. 평가일 2026-01-01부터 남은 기간이 확인 284일, 탐색 341일과 정확히 같은 날도 허용한다.

```python
from datetime import date, timedelta
from itertools import product
from tests.test_stage_d_rules import SR, ev, _r2, _b

today = date(2026, 1, 1)
for p, rem, days in product((8, 12), range(38), (None, 283, 284, 340, 341)):
    budget = _b(gcms_samples_max=3*p + rem, gcms_samples_per_run=p,
                today=today.isoformat(), deadline=(today + timedelta(days=days)).isoformat() if days else None)
    e = ev(_r2(counts=False), inc="TRT002", budget=budget)
    explore = rem >= p*3 and (days is None or days >= 341)
    confirm = rem >= p*2 and (days is None or days >= 284)
    assert ("CONTINUE" in e.allowed_options) == explore
    assert ("CONFIRM_ROUND" in e.allowed_options) == confirm
    assert e.recommendation == ("CONTINUE" if explore else "CONFIRM_ROUND" if confirm else "STOP")
    SR.check_choice(e, e.recommendation, e.target_treatment)
```

최종 D 작업 트리에서 전체 **364건 통과, 4건 제외**를 확인했다. 신규 45건과 기존 319건이 모두 통과했다. 제외한 시험은 A·B·C·D 각 1건의 실시간 API 연동이다. `git diff --check`에서 공백 오류가 없었다.

## 가상 시설 운영 특성

예비로 변형당 3회 실행했을 때 12회 모두 STOP이었다. 미량 성분 처리 등 최종 보완 뒤 같은 첫 세 시드를 포함해 5회씩 다시 실행했다. 아래 집계는 최종 20회만 포함한다. 시드 20261212, 20262221, 20263230, 20264239, 20265248을 네 변형에 공통으로 사용했다. 목적 양식은 `reachable`이다.

| 가상 정답 | FINALIZE | STOP | 측정한 비대조군에 참 충족 처리가 있는데 STOP | 평균 D 작기 수 |
|---|---:|---:|---:|---:|
| V0 | 2 | 3 | 3/5 | 3.8 |
| V1 | 2 | 3 | 3/5 | 3.8 |
| V2 | 1 | 4 | 4/5 | 3.8 |
| V3 | 0 | 5 | 5/5 | 1.2 |
| 합계 | 5 | 15 | 15/20 | 3.15 |

- 실행 오류와 ADJUST_TARGET은 각 0건이다. 확정한 5건은 모두 C에서 측정한 TRT002(원적색 비율 0.12)였고 가상 참값에서 기준을 충족했다. 이 시험에서 측정한 처리 기록 57개가 모두 모의 기준을 충족하므로, 부적합한 처리를 잘못 확정할 위험을 평가할 수 없다.
- STOP 15건 중 정체(STAGNATION) 11건, C에서 확인된 요인 없음(NO_CONFIRMED_FACTOR) 3건, 예산·차수 소진(BUDGET) 1건이었다. 정체 11건 모두 2차수 대조군·현 최적·후보가 BORDERLINE이고 잔여 3작기와 1차수가 있었다. 연구원은 확인 차수를 선택할 수 있었지만 모의 연구원은 정지 권고를 따랐다.
- V0, 시드 20261212에서 TRT002의 모의 참 바람직도는 0.8525, 대조군은 0.5270이다. TRT002는 C 소급 MEETS였지만 2차수에서는 BORDERLINE이었다. 정지 규칙은 비교 정체가 지속되고 모형의 개선 평균 최댓값이 문턱보다 작으면 정체로 본다. 이번 예에서는 확인 권고에 필요한 최근 MEETS가 없어 STOP으로 이어졌다. 허용 자원이 남은 정체 시점에 확인 재배를 우선할지 별도 평가할 필요가 있다.
- 기존 변형당 20회 결과와 이번 5회 결과의 차이를 성능 개선이나 악화로 해석할 수 없다. 거짓 STOP은 가상 참값을 아는 평가 도구의 지표다. 실제 연구자는 이 값을 볼 수 없고 판정 구간이 기준을 넘는지 확인해야 한다. 중단 기준·목표·사후 표준편차 기본값은 조정하지 않았다.

원본에서도 `python tools/oc_stage_d.py --reps 1 --variants <변형> --form reachable --workers 1 --seed <시드>`로 대표 사례를 대조했다. V0/20261212 정체, V1/20265248 목표 충족, V2/20264239 상한, V3/20261212 요인 없음에서 수정 전후 행동 이력·판정 이력·최종 결정·사유·확정 처리·D 작기 수가 모두 같았다. 거짓 STOP이 이번 수정에서 처음 생겼다는 근거는 없었다.

## 미반영 C 재검수와의 별도 연동 시험

`claude/stage-c-check`의 작업 중인 파일 14개를 읽고 공통 기준 `204a0b5`에서 갈라진 D 사본과 임시 폴더에서만 대조했다. 원래 C 작업 트리와 GitHub 브랜치는 변경하지 않았다.

1. `git merge-file -p <D 파일> <204a0b5 파일> <C 파일>`로 같은 파일의 양쪽 변경을 비교했다. `herb_ai/llm/grounding.py`에서는 D 숫자 검사와 C 조건별 근거 인자를 모두 보존했다. `herb_ai/stage_c/pipeline.py`에서는 D가 호출하는 `_plant_conc`와 C의 검출 집합을 담은 `_plant_rows`를 유지했다. `docs/STATUS.md`의 양쪽 기록은 임시 사본에서 함께 보관했다.
2. 1차 임시 통합본의 전체 시험에서 386건 통과, 1건 실패, 실시간 API 4건 제외였다. `tests/test_stage_d_stats.py::test_plant_conc_split_keeps_plant_rows`의 기준 행은 PR #8이 가정한 원래 C 스키마였고, C 재검수에서는 `detected` 필드가 추가됐다.
3. 임시 사본의 기준 함수에서 제외·매핑 후 양수이며 검출 한계 이상인 성분으로 `detected` 집합을 독립 계산했다. 기존 행 전체와 농도 비교 단언은 유지했다. PR #8 단독 작업 트리의 기준 시험은 바꾸지 않았다. 실제 C 재검수본을 통합할 때도 이 세 파일의 충돌과 시험 기준 행을 함께 정리해야 한다.
4. 최종 D 코드·시험을 반영한 임시 통합본의 `python -m pytest -q -rs --tb=short`는 **392건 통과, 실시간 API 4건 제외**였다. 이는 충돌 해결 방식을 적용한 사본의 결과다. 두 브랜치를 병합하거나 원격 PR을 수정하지 않았다.

## 문서와 남은 제약

- [연구원 안내](../stage_d_guide.md)에 시료 예산 계산, 결측과 미검출, 승인 후 원장 등록 재시도, C 재잠금 복구, 인계 확인 방법을 추가했다. [상태 문서](../STATUS.md)에서 이 기록을 연결하고 이전 시험과 이번 시험을 구분했다. 신규 시험 함수 32개의 이름과 문서 링크 대상을 확인했다.
- 모든 재배·측정과 모의 승인은 가상 자료다. 실제 연구원, 실측 GC-MS 파일, 장비 제어, 유료 API는 사용하지 않았다. 자연어 검증은 ID·수치·필수 문구의 구조 검사 범위다. 실제 E 확인 재배는 범위 밖이다.
- 공간 밖 현 최적과 기준 시료 강도는 함수에 직접 입력해 검사했다. 전자의 정상 프로젝트 발생 빈도와 후자의 실제 기준 시료 연결은 확인하지 못했다.
- 기존 검토에서 보류된 `robust-D-ROB-07`은 유지했다. 예를 들어 원적색 비율 0.004를 간격 0.01로 반올림하면 대조군 0과 겹친다. 두 처리의 측정 근거를 합칠지 별도 식별할지 합의가 필요해 기존 거부 동작을 유지했다.
- 이번 작업으로 가상 시설에서 거짓 중단이 많다는 문제가 해소되지는 않았다. 다음 검증에서는 충족·미충족 조건을 섞고 동일 시드에서 현재 정지 규칙과 정체 시 확인 우선 규칙의 거짓 확정·거짓 중단·시료 소비량을 함께 비교하는 것이 좋다.
