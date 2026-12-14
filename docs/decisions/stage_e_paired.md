# E 단계 구현 결정: 확인 재배·합격 판정·생장 가이드·지식 DB (D 새 경로 PAIRED_COMBO 뒤)

작성 2026-12-14. 근거는 단계안 3장 E(16~18번), 부록 B(`docs/decisions/lab_workflow_stages.md`)의 B1~B7, D 새 경로 명세
(`docs/decisions/stage_d_paired_combo.md`), E 설계 초안(`docs/decisions/stage_e_design.md`, 2026-12-13)이다.
**B6(작기·공간 차이를 고려하지 않음) 아래에서 바뀐 것은 이 문서가 `stage_e_design.md`보다 우선한다.**
구현·검증 기록: `docs/reviews/2026-12-14-stage-e.md`. 연구원 안내: `docs/stage_e_guide.md`.
연구원 확인이 필요한 결정은 `docs/reviews/2026-12-14-의사결정-필요.md` "E 단계" 절에 모았다.

> **결정 표시 규칙.** 코드와 이 문서에서 `[결정 En]`은 연구원이 2026-12-14에 확정한 값이고, E1-b를 구현하며 더한
> `[임시 결정 E1-b-cap]`(E 작기 수 상한)만 아직 연구원 확인 전이다.
> 값은 모두 E 입력 `e/e_input.json`의 `provisional` 절(`EProvisional`, 템플릿
> `herb_ai/knowledge/templates/stage_e.<작물>.json`) 한 곳에서 바뀐다. 코드에 같은 값을 따로 두지 않는다.
> 계수·임계값·인원·횟수·일수는 모두 **예시값**이다(`is_example=True`).

## 1. 설계 초안(`stage_e_design.md`)의 장치 가운데 B6과 충돌해 바꾼 것

| # | 설계 초안 장치(위치) | 이 구현 |
|---|---|---|
| 1 | "1작기면 처리와 선반이 섞인다"로 1작기 거부(R2, 2.3, 3.1) | 1작기 허용. 그 근거 문장은 쓰지 않는다 |
| 2 | 반복 단위 선반×작기(R3, 3.2) | 식물 단위 모형 M_P(트레이 충분 통계), D 새 경로와 같음 |
| 3 | 교차 2작기·시드 선반 배정(`layout.confirm_runs`) | `layout.combo_run` 고정 배정(정렬된 선반 순서) |
| 4 | 순차 설계 FIXED_2·SEQ_POCOCK·SEQ_OBF·α 소비·연장(3.1, 3.2, 3.4 #17, 9.1) | 없음. E는 작기 1회이고 자동 연장은 없다. 판정 보류 뒤에만 연구원이 고르면 같은 구성으로 E 작기를 더 기르고 합쳐 판정한다(E1-b, 13장). 유의수준 조정은 하지 않는다 |
| 5 | 분산 동결(pooled_variance, ω², σ_run², ν₀=2)(R4, 3.3) | M_P ψ² 자료 추정, 정확한 t |
| 6 | VARIANCE_STRESS, VARIANCE_CHECK, 11장 #28 | 없음 |
| 7 | HOLD_UNITS, HOLD_ONE_SHELF, HOLD_CONTROL | `hold_reason(unit_rules=False)`. 기준 자료 보류는 HOLD_REFERENCE(`combo.reference_hold`). GC-MS 최소 시료·표본 비율 보류는 유지 |
| 8 | CONTROL_DRIFT, REFERENCE_SENSITIVE(R8, 3.4 #8, 5.2) | 없음. E 대조 대 기준 자료 차이는 숫자만 둔다(플래그·보류·문구 없음) |
| 9 | "E 대조군 HELD면 확정 금지"(R8, 5.4 #4) | "합친 기준 자료가 HOLD_REFERENCE면 확정 금지"(조건 REFERENCE_OK) |
| 10 | D_E_INCONSISTENT(5.2) | 없음. 원장 채점(`ledger.score`)으로 정보만 남긴다 |
| 11 | 생체중 분산 + σ_run²/J(5.1) | M_P 구간 Var(μ̂_기준 + θ̂) |
| 12 | 강도비 SAME_ROUND_CONTROL·intensity_min_abs E 관행 조건 | POOLED_REFERENCE(D `combo.arm_intervals`와 같음) |
| 13 | expected 분산 Var μ̂ + σ_run² + ω² + ψ²/m(6.6) | Var(μ̂_기준 + θ̂_확정) + ψ̂²/m, 값 종류 ESTIMATED |
| 14 | 관능 "처리 반복 선반×작기 2", SENSORY_PANEL_ONLY_INTERVAL, 작기별 일관성 | 패널원 짝 차이 구간 하나(E2) |
| 15 | 두 선반 같은 날 수확·수확 순서 무작위화(3.6) | 없음. 수확일만 기록한다 |
| 16 | 한계 문장의 반복 단위·분산 사전 문장(6.10) | 사실만: "E 확인 재배 작기 1회의 결과다", "기준 자료는 과거 작기 대조 트레이를 합친 것이며 작기·선반 차이를 보정하지 않는다(사용자 가정 B6)". 경고 어조 없음 |
| 17 | 검출력 표·`tools/oc_stage_e.py`(3.9, 10장) | 이번에는 만들지 않음(미룸) |
| 18 | 시험 T22, `d_adapter` | 없음. `combo.judge_run`을 직접 부르고 시험은 같은 값인지 대조한다 |
| 19 | 13.1 #1·#3, 13.3 #1 | 없음 |

유지한 것: 선반 안 GC-MS 시료 고르기(`layout.sample_plan`), 거짓 확정 방어 원칙(모든 조건 충족·조건부 가이드 없음·연구원은
낮추기만), E 작기 자료만으로 확정, 관능 맹검 부호(운영체제 난수), GC-MS 시료가 아닌 식물로 관능 시료, GUIDE_RELEASE,
S14·S15 슬롯 문서, 지식 DB.

E 산출물(`e/` 아래와 E 설계 파일)에는 CONTROL_DRIFT·VARIANCE_* 키가 없고, "무작위·교대·선반 보정·작기 보정" 같은 공간 관련
경고 문구도 없다(종단 시험이 검사한다). 문서 검사 규칙 SPACE_TIME_PHRASE가 에이전트3 문장에서 이런 표현을 거부한다.

## 2. 운영 결정 E1~E5 (모두 `EProvisional`, 2026-12-14 연구원 확정, E1-b-cap만 임시)

| 결정 | 필드 | 값 | 선택지와 이유 |
|---|---|---|---|
| E1 확인 재배 작기 구성 | `e_run_layout` | `CFM_PLUS_CTL` | (가) 작기 1회 {확정 조합, 관행 대조} / (나) `CROSSOVER_2` 교차 2작기(이름만 예약, design에서 거부) / (다) `CFM_TWO_TRAYS` 작기 1회 확정 조합 두 트레이. (가)는 B6·B7·단계안 "최적 + 대조, 작기 1회"와 맞고, 관능평가에 같은 작기 신선한 대조 시료가 필요하다. 판정은 확정 조합 대 합친 기준 자료(M_P)이고 대조 트레이는 관능 비교·지식 DB용이다 |
| E1-a 대조 트레이를 판정 기준 자료에 넣는가 | `reference_includes_e_control` | `false` | 기준 자료 구성·해시는 DESIGN 승인 때 D 인계 그대로 동결한다. E 대조는 별도 집단(E_CTL)으로 숫자만 보고한다 |
| E1-b 판정 보류(HELD)로 끝나면 | `regrow_on_hold` | `RESEARCHER_CHOICE` | 연구원 답(2026-12-14): 보류되면 연구원이 "보고서만" 또는 "다시 기름"을 정한다. 다시 기르면 같은 구성으로 E 작기를 하나 더 기르고 **E 작기들을 합쳐** 판정한다. 구현: GUIDE_RELEASE 선택 `REGROW`(사유 필수, E 판정이 HELD일 때만), 승인 사슬과 합친 판정은 13장. `NONE`(늘 보고서만)은 옛 E 입력 파일이 그대로 읽히도록 남겼다 |
| E1-b-cap E 작기 수 상한 **(임시 결정, 연구원 확인 전)** | `regrow_max_e_runs` | 3(예시값) | 다시 기르기를 거듭할 수 있는 E 작기 수 상한(첫 작기 포함). 상한에 이르면 REGROW를 고를 수 없고 보고서만이다. 보류가 거듭될 때 끝없이 기르지 않게 하려고 더했다 |
| E2 관능 역할 | `sensory_role` | `FOLLOW_FORM` | 목적 양식 `sensory_required`가 참이면 관문, 거짓이면 정보. `GATE`/`INFO`로 고정할 수 있다. 관능은 늘 실시·기록한다 |
| E2 관문 기준 | `sensory_quality_margin` −1.0, `sensory_offflavor_margin` +1.0, `sensory_ci` 0.95, `sensory_min_panelists` 5 | 예시값 | 같은 작기 확정 조합 대 대조 패널원 짝 차이: 품질 차 구간 하한 ≥ −1.0, 이취 차 구간 상한 ≤ +1.0, 패널원 ≥ 5 |
| E3 최종 합격 규칙 | `final_rule` | `E_RUN_ONLY` | E 작기 판정만으로 확정(D 새 경로 "확정은 작기별 판정"과 같음, 승자의 저주 회피). `E_RUN_AND_CUMULATIVE`는 누적 판정도 MEETS여야 한다. `CUMULATIVE`는 원칙과 맞지 않아 거부 |
| E3-a 충족 작기 수 | `count_d_runs_toward_required` | `true` | D 작기별 MEETS 수 + E 작기 1 ≥ 목적 양식 `rounds_meeting_required`. `false`면 E 작기 하나만 세므로 기본값 2에서는 확정할 수 없다 |
| E4 가이드 형식 | `guide_format` | `JSON_MARKDOWN` | 생장 가이드 JSON 원본 + Python 결정론 Markdown 표 + 에이전트3 S14 보고서·S15 설명문. PDF 없음 |
| E4-a 가이드 상태(2026-12-14 연구원 확정, 표시 이름 "농장 제공 불가(완성본 아님)") | `guide_status_rule` | `CSV_ONLY_DELIVERABLE` | 측정 자료에 가상 재배 시설 자료가 섞이거나 예시값이 들어가면 늘 TEST_ONLY. 실측 CSV만이고 예시값이 없을 때만 DELIVERABLE 후보 |
| E5 | `guide_release_approvers` 1, E 입력 `cultivation_method` 필수 | — | E 기간·보고 기한은 D 입력(`e_stage_days`, `report_days`)을 읽기만 한다. 재배 방식은 연구원 필수 입력(비면 design이 멈춘다). 연구원 직접 작성 문서는 `self_authored` 표시. 근거 표 v3 갱신은 하지 않는다(지식 DB에만). 장비 되읽기 대조는 미룸(설정 파일 해시 대조만) |

바꾸는 방법: `e/e_input.json`(또는 `e_input.draft.json`)의 `provisional`을 고쳐 `design --file`로 다시 넣는다. E 입력 해시가
바뀌므로 DESIGN 승인이 무효(STALE)가 되고 다시 승인해야 한다. E 작기를 시작한 뒤에는 바꿀 수 없다.

## 3. E 작기 계측 판정 (`herb_ai/stage_e/judge.py`)

- 판정은 D 새 경로와 같은 식물 단위 모형 M_P다. `stage_d.combo.judge_run(group_of=...)`을 그대로 부른다.
- 집단: E 작기 확정 조합 트레이 → CFM, E 작기 대조 트레이 → E_CTL(E1-a가 참이면 기준 집단), D 인계 때 동결한 합친 기준 자료
  트레이 → 기준 집단, 그 밖 → 제외. 기준 자료 구성 해시가 동결 값과 다르면 REFERENCE_OK가 거짓이다.
- 보류는 `hold_reason(..., unit_rules=False)`: 작기 1회·트레이 1개라는 이유로는 보류하지 않는다.
- 누적 판정(D·E 확정 조합 트레이 합동)은 정보용이다(E3가 `E_RUN_AND_CUMULATIVE`일 때만 조건이 된다).
- 예측 구간(가이드 expected): 다음 연구실 트레이 하나 = μ̂ + θ̂_CFM, 분산 Var(μ̂ + θ̂) + ψ̂²/m, 80% 정확한 t 구간(예시 수준).

## 4. 관능평가 (`herb_ai/stage_e/sensory.py`)

- 시료: 같은 E 작기 확정 조합·대조 트레이에서 GC-MS 시료가 아닌 식물을 식물 ID 정렬 순서로 고른다. 맹검 부호는 `secrets`로
  만든 4글자(헷갈리는 글자 제외)이고 `e/sensory_key.json`에 둔다. 설계·검수지에는 부호 목록과 해시만 둔다.
- 점수 CSV 열: `panelist_id, sample_code, quality_score, offflavor_score, session_date`. 패널원 ID는 E 입력 `panel`에 등록한
  것만, 부호는 맹검 부호 파일에 있는 것만 받는다. 점수 범위는 `sensory.score_min~score_max`(예시 1~9).
- 분석: 패널원별 (확정 조합 − 대조) 짝 차이 평균과 정확한 t 구간. 근거 ID `MEAS:SENS:<작기>:<패널원>`.
- 상태: PASS / NOT_PASS / MISSING / INFO_ONLY. 관문인데 자료가 없거나 패널원이 모자라면 MISSING이고 면제는 없다.
  정보 역할이면 자료가 없어도 진행하고 가이드에 `sensory_confirmed=false`와 "관능 자료 없음"을 적는다.
- `CFM_TWO_TRAYS`는 같은 작기 대조 시료가 없으므로 관능은 늘 MISSING이다(관문이면 확정할 수 없다).

## 5. 종합 판정 (`herb_ai/stage_e/verdict.py`)

E_CONFIRMED는 아래가 **모두** 참일 때만이다. 하나라도 거짓이면 REPORT_ONLY이고 조건부 가이드는 없다.

| 조건 | 내용 |
|---|---|
| E_RUN_MEETS | E 작기 판정에서 확정 조합 MEETS |
| CUMULATIVE_MEETS | E3가 `E_RUN_AND_CUMULATIVE`일 때만: 누적 판정도 MEETS |
| REFERENCE_OK | 기준 자료 보류 없음 + 구성 해시 = DESIGN 동결 값 |
| SENSORY_GATE | 관능이 관문이면 PASS(정보 역할이면 늘 참) |
| CHAIN_VALID | DESIGN v(K+1)·E 작기 DATA_LOCK 승인이 유효하고, 관능 자료가 등록 기록(해시)과 같고, E 입력·인계 파일이 설계 뒤 바뀌지 않았다. 다시 기른 경우(E1-b) 모든 E 작기의 DESIGN·DATA_LOCK·관능 자료 해시와 앞 E 작기의 INTERPRETATION·GUIDE_RELEASE(REGROW) 승인까지 |
| SETPOINT_HASH | 내보낸 설정 파일(`controller_config.json`)의 확정 조합 선반 설정값 해시 = D 인계 `finalist_setpoints` 해시(다시 기른 경우 모든 E 작기 각각) |
| MEETS_COUNT | E3-a 규칙의 충족 작기 수 ≥ `rounds_meeting_required` |

GUIDE_RELEASE에서 연구원은 낮추기만 한다(`downgrade_only`): E_CONFIRMED면 RELEASE 또는 REPORT_ONLY(사유 필수),
REPORT_ONLY면 REPORT_ONLY만. 거부(REJECTED)는 늘 된다. 사유나 `flag_acks`로 조건을 우회하는 길은 없다.
예외 하나([결정 E1-b]): E 판정이 HELD이고 `regrow_on_hold`가 `RESEARCHER_CHOICE`이고 E 단계가 끝나지 않았고 E 작기 수가
상한(`regrow_max_e_runs`) 아래면 `REGROW`(사유 필수)도 고를 수 있다(`verdict.regrow_allowed`). REGROW는 판정을 올리지 않는다.
FAILS·BORDERLINE이나 다른 조건 미충족(관능·설정값·사슬)은 보고서만이다.

## 6. 생장 가이드 (`herb_ai/stage_e/guide.py`, `herb_ai/domain/guide.py`)

- E_CONFIRMED일 때만 `build_guide`가 만든다. 목적별 변형 1개, 단계 WHOLE_CYCLE 1개, 설정값(확정 조합 선반), expected(예측,
  ESTIMATED)와 observed(E 실측), 유효 범위(시험 설정 범위, 시설 등급 LAB, 재배 방식), 농장주 점검 규칙(0차수 감시 허용 폭에서
  기계적으로 만듦, 정보용이며 제어 명령이 아님), 현장 확인 절차 틀, 범위 STANDARD(농장 맞춤판 없음).
- `guide_id = "GG-" + 내용 해시`. 같은 입력이면 같은 바이트다. Markdown 표는 Python이 결정론으로 만든다.
- 상태(E4-a): 가상 재배 시설 자료가 섞이거나 예시값(목적 양식·D 입력·E 입력의 예시값)이 있으면 TEST_ONLY.
  지금 템플릿은 모두 예시값이므로 실제로는 늘 TEST_ONLY다. TEST_ONLY 문서는 맨 위에
  "> 농장 제공 불가(완성본 아님, TEST_ONLY): 가상 재배 자료나 예시값으로 만든 문서다."를 붙인다(생장 가이드는 끝말이 "생장 가이드다". 2026-12-14 연구원 요청으로 "시험용"에서 이름을 바꿨다).
- 확정이 아니면 `build_report_only`가 보고서만 요약(`e/guide/report_only.json`)을 만든다.

## 7. 결과 문서 S14·S15 (`herb_ai/reporting/`, `herb_ai/stage_e/slot_table.py`, `herb_ai/stage_e/slots.py`)

- 숫자는 Python 슬롯 값 표에서만 나온다. 문장은 `{{q:키}}`(숫자), `{{v:키}}`(값), `{{c:키}}`(근거 ID 목록)로 슬롯을 참조하고,
  Python이 정규식 `re.sub`로만 채운다(`.format` 금지). AI 문자열은 실행하지 않는다.
- 에이전트3 작업: `draft_e_report`(S14 보고서, analyze 때), `draft_guide_text`(S15 가이드 설명문, guide-build 때). 응답 스키마
  `EDocumentDraft`. `herb_ai/stage_e` 안에서 에이전트를 import하는 파일은 `slots.py` 하나다.
- 문서 검사 8규칙(`slotcheck.RULES`): 슬롯 키 허용 목록, 슬롯 밖 숫자 금지, 필수 슬롯, 인과 표현 금지, REPORT_ONLY면 확정·권장
  단어 금지, 근거 ID 허용 집합, TEST_ONLY 표시 문장, 작기·선반 경고 문구 금지(B6). 통과하지 못한 절은 버리고, 필수 절이 빠지면
  초안이 없다(NO_DRAFT). 그때는 `doc-template`로 틀을 받아 연구원이 직접 써서 `doc-submit`으로 넣는다(같은 검사, `self_authored`).
- 한계 절은 LLM이 아니라 Python이 붙인다(사실 문장만).

## 8. 지식 DB (`herb_ai/knowledge/store.py`)

- 위치 `<projects-dir>/_knowledge/`. `objects/<해시>.json` + `manifest.jsonl`(앞 줄 해시를 잇는 해시 사슬, 같은 내용은 한 번만).
- GUIDE_RELEASE 승인 때 EXPERIMENT(E 실험 요약), VERDICT(종합 판정), RELEASE면 GUIDE, REPORT_ONLY면 REPORT를 넣는다.
  REJECTED면 넣지 않는다. TEST_ONLY 항목은 `test_only=true`로 표시하고 `find_guide`는 기본으로 제외한다.
- `knowledge-verify`가 사슬과 객체 해시를 다시 계산한다. 동시 쓰기 잠금은 아직 없다(한 연구실 한 프로세스 가정).

## 9. 구조와 승인 사슬

| 파일 | 역할 |
|---|---|
| `herb_ai/domain/round_e.py` | E 계약(`EProvisional`, `StageEInput`, `SensoryKey`, `EDesignExtra`, `EGateResult`, `SensoryResult`, `EVerdict`, `ReportOnlySummary`, `GuideReleaseBundle`) |
| `herb_ai/domain/guide.py`, `herb_ai/domain/documents.py` | `GrowthGuide` 등, 슬롯 문서 |
| `herb_ai/stage_e/judge.py`·`sensory.py`·`verdict.py`·`guide.py`·`slot_table.py` | 결정론 계산(LLM·에이전트 import 없음, 구조 시험이 검사) |
| `herb_ai/stage_e/slots.py` | 에이전트3 호출 자리 |
| `herb_ai/stage_e/pipeline.py`, `cli.py` | `StageE(StageD)`, `ERunScope(DRunScope)`, 명령줄 |
| `herb_ai/reporting/` | 슬롯 문서 틀·채우기·검사 |
| `herb_ai/knowledge/store.py`, `knowledge/templates/stage_e.<작물>.json` | 지식 DB, E 입력 템플릿 |
| `virtual_farm/sensory.py`, `virtual_farm/run.py --sensory` | 가상 관능 패널(가정값) |

**E 차수 K = D가 FINALIZE한 NEXT_ROUND 버전.** 승인 사슬:
NEXT_ROUND vK(FINALIZE) → D `handoff` → DESIGN v(K+1)(E 설계, `d/round{K}/design.json` kind CONFIRM + `e/e_design.json`, 승인 때
원장 예측 등록) → E 작기 DATA_LOCK → INTERPRETATION vK(종합 판정, 관능 자료 해시·설정값 대조 포함) → GUIDE_RELEASE v1 →
`e/final.json` + 지식 DB. 승인을 확인할 때마다 산출물을 다시 해시한다(관능 CSV·E 입력·인계 파일이 바뀌면 그 뒤 승인이 STALE).

## 10. 명세(`docs/ARCHITECTURE.md`)와 다른 점 (명세는 고치지 않았다)

- 명세의 가이드 생성 규칙(0.1)은 여러 목적별 변형·단계를 둔다. 이 구현은 변형 1개, 단계 WHOLE_CYCLE 1개다.
- 명세 B11의 보고서만 경로는 GUIDE_RELEASE 하나로 닫는다. 승인 종류 GUIDE_RELEASE를 새로 더했다(`ReviewKind`).
- 명세의 슬롯 문서는 18개를 둔다. 이 구현은 S14·S15 두 개와 검사 규칙 8개만 둔다(나머지 규칙은 미룸).
- 명세의 지식 DB는 가이드 색인·농장 맞춤판을 포함한다. 이 구현은 해시 사슬 저장·검증·`find_guide`만 둔다.
- 작기·공간 차이 보정과 경고(명세의 반복 단위·분산 관련 문장)는 B6에 따라 두지 않는다.

## 11. 계획(E 구현 계획)·설계 초안과 다르게 한 것

| 항목 | 계획 | 구현 | 이유 |
|---|---|---|---|
| E 차수 | K+1(DESIGN v(K+2), INTERPRETATION v(K+1), `d/round{K+1}/`) | **K**(DESIGN v(K+1), INTERPRETATION vK, `d/round{K}/`) | D는 FINALIZE한 차수 K에 설계를 만들지 않는다. D의 작기 탐색(`_all_d_runs`)이 `d/round{k}/design.json`을 차례로 읽으므로 비어 있는 K를 건너뛰면 E 작기를 찾지 못한다. K를 쓰면 D 기계(`run_plan`, `review_owner`, 원장 등록)가 고치지 않고 맞물린다 |
| 한계 절 | 에이전트3 문장 | Python이 붙인다 | B6 사실 문장("작기·선반 차이를 보정하지 않는다")이 B6 경고 금지 검사에 걸리지 않게, 그리고 한계를 AI가 빼먹지 못하게 |
| S14 검수 | INTERPRETATION 산출물 | S14는 analyze 때 초안을 만들고 GUIDE_RELEASE에서 검수한다 | 문서를 고쳐도 판정 승인이 STALE이 되지 않게. INTERPRETATION 산출물은 판정·관능·설정값 대조만 |
| E 작기 재잠금 | 계획에 없음 | GUIDE_RELEASE 전까지는 D와 같은 `--force` 재잠금 허용, 끝난 뒤 거부 | 측정 정정 경로가 필요하다. 재잠금하면 INTERPRETATION이 STALE이 된다 |
| DESIGN 재해시 | D `_approved`가 담당 | StageE가 DESIGN v(K+1)·INTERPRETATION vK·GUIDE_RELEASE v1을 다시 해시 | D는 v≥3 DESIGN을 작기 시작 여부로만 본다. E 입력·인계 파일 변경을 잡으려고 |
| 관능 재등록 | force+사유 | INTERPRETATION 승인 기록이 한 번이라도 있으면 force+사유, 그 승인은 STALE | 계획과 같음(구현 위치만 명시) |

## 12. 미룬 것

교차 2작기(`CROSSOVER_2`), 검출력 표·`tools/oc_stage_e.py`, 관능 삼점 검사·패널 확인서,
슬롯 검사 나머지 규칙, PDF, 장비 되읽기 대조, 근거 표 v3, 농장 맞춤판, 지식 DB 동시 쓰기 잠금, 승인자 2인 이상.

## 13. 판정 보류 뒤 다시 기르기([결정 E1-b], 2026-12-14 구현)

연구원 답(2026-12-14): "E 판정이 보류되면 연구원이 '보고서만' 또는 '다시 기름'을 정한다. 다시 기르면 같은 구성으로 E 작기를
하나 더 기르고, 최종 판정은 두 E 작기를 합쳐 한다." 구현 기록 `docs/reviews/2026-12-14-e1b-보류-뒤-다시-기르기.md`.

### 13.1 승인 사슬(i번째 E 작기, 첫 작기 i = 1)

E 작기 i의 E 차수는 j = K + i − 1이다. 승인 종류는 새로 만들지 않고 기존 종류의 다음 버전을 쓴다.

```
NEXT_ROUND vK(FINALIZE) → DESIGN v(K+1) → DATA_LOCK(작기 1) → INTERPRETATION vK → GUIDE_RELEASE v1
   └ meta_option REGROW(사유 필수) → e/regrows.json 기록(e/final.json·지식 DB 없음)
      → regrow-design → DESIGN v(K+2)(d/round{K+1}/design.json, 부모 = GUIDE_RELEASE v1 REGROW 승인)
      → DATA_LOCK(작기 2) → INTERPRETATION v(K+1)(E 작기 1·2 합친 판정) → GUIDE_RELEASE v2
         └ RELEASE / REPORT_ONLY → e/final.json + 지식 DB   (또 HELD면 상한 안에서 REGROW 다시)
```

- 이렇게 고른 이유: D의 작기 찾기·잠금·원장·작기 계획 코드가 `d/round{j}/design.json`을 차수 순서대로 읽으므로, 다시 기른 작기를
  다음 차수 K+i에 두면 D 기계(`run_plan`, `review_owner`, `DRunScope`, 원장 등록, G-LEDGER)를 그대로 쓴다. 설계 파일에
  작기를 덧붙이면 DESIGN v(K+1) 해시가 바뀌어 첫 작기 사슬이 무효가 되므로 쓰지 않았다. D 쪽 변경은 훅 두 개뿐이다
  (`_round_deadline_problem`: NEXT_ROUND가 없는 E 차수는 납기 검사를 하지 않음, `_round_space`: E 차수의 하드 필터 재검사는
  차수 K의 탐색 공간).
- 다시 기른 설계(DESIGN v(K+i+1))의 검수 대상에는 GUIDE_RELEASE vi REGROW 승인 ID가 들어간다. 그 승인이 무효가 되면(앞 작기
  판정·묶음 파일이 바뀜) 뒤 설계·해석이 모두 STALE이다. E 입력·인계 파일은 첫 E 설계와 같아야 한다(바뀌면 거부).
- i번째(2 이상) E 작기 전용 파일은 `e/attempt{i}/` 아래 같은 이름이다(설계 부속, 맹검 부호, 관능 표·점수, 판정, 문서, 묶음).
  첫 작기 파일은 지금 위치 그대로라 옛 프로젝트와 가상 시설 경로가 바뀌지 않는다. 앞 작기의 판정·묶음 파일은 지우지 않고
  승인 해시로 묶인 채 남는다.
- REGROW 승인은 `e/final.json`·지식 DB를 쓰지 않는다. 그 작기의 보류 결과(작기 번호, 판정, 보류 사유, 판정·묶음 해시, 연구원·사유)는
  `e/regrows.json`에 남고, E 단계를 마칠 때 지식 DB EXPERIMENT 항목에 `e_runs`(모든 E 작기 번호)와 `previous_attempts`(앞 E 작기의
  판정·보류 사유·REGROW 승인)로 함께 들어간다. `e/final.json`에는 `attempt`, `e_runs`, `regrow_review_ids`가 붙는다.
- 닫힌 작기: GUIDE_RELEASE vi에서 REGROW를 승인하면 i번째 작기의 관능 등록·분석·문서 제출·가이드 조립·재잠금은 거부된다
  (다음 E 작기 설계를 연다). GUIDE_RELEASE는 지금 E 작기 순번의 버전만 받는다.

### 13.2 다시 기른 작기 설계(`regrow_design`)

- 같은 처리 칸 구성([결정 E1] `e_run_layout`), 같은 확정 조합·관행 대조 처리와 설정값(인계 파일·처리 등록부와 대조), 같은 동결
  기준 자료 구성·해시, 같은 E 입력. 처리 칸 ID만 차수를 따른다(`R{j}-CFM`, `R{j}-CTL`). 선반 배정은 같은 고정 규칙(`layout.combo_run`).
- 원장 예측은 D 인계 초안을 새 설계 ID로 다시 등록한다(`PRD-R{j}-…`). DESIGN 승인 때 등록되고 G-LEDGER가 작기 시작 전에 검사한다.
- 설정 파일은 같은 `ERunScope.export_config`로 내보내고, 작기마다 `e/export_hashes.json`에 설정값 해시를 남긴다. SETPOINT_HASH는
  모든 E 작기 각각을 본다.
- 작기마다 자기 DATA_LOCK이 있다.
- 맹검 부호는 **작기마다 새로 만든다**(`e/attempt{i}/sensory_key.json`). 앞 작기 부호를 기억한 패널원이 시료를 알아보지 않게 하려는
  것이다. 패널원 명단은 E 입력 그대로이고, 패널원은 새 작기 시료를 새로 채점한다(`sensory-sheet`·`import-sensory`가 지금 작기에 쓴다).

### 13.3 합친 판정

- 계측: 모든 E 작기의 확정 조합 트레이를 한 집단 CFM으로, E 대조 트레이를 한 집단 E_CTL로 합치고([결정 E1-a] 거짓이므로 기준 자료에
  넣지 않는다), DESIGN 승인 때 동결한 합친 기준 자료 트레이와 함께 같은 식물 단위 모형 M_P로 판정한다(`judge.judge_e(more_runs=…)`
  → `combo.judge_groups`). 보류 규칙(GC-MS 최소 시료·표본 비율, 기준 자료 보류)은 합친 집단에 그대로 적용한다. 작기·선반 차이는
  보정하지 않는다(사용자 가정 B6).
- 관능: 짝을 유지한다. 패널원마다 두 시료를 모두 채점한 작기의 (확정 조합 − 대조) 차이를 평균해 패널원당 짝 차이 하나를 만들고
  그 짝 차이로 구간·비열등 판정을 한다(`sensory.analyze_runs`). 근거 ID는 작기별 `MEAS:SENS:<작기>:<패널원>`.
- 종합 판정 조건은 5장 그대로다. E3 `E_RUN_ONLY`의 "E 작기 판정"은 "E 판정(E 작기들을 합친 판정)"으로 읽고, E3-a는 합친 E 판정을
  충족 1회로 센다. `EVerdict.n_e_runs`에 합친 작기 수를 둔다.
- 다시 기른 뒤에도 HELD면 같은 연구원 선택(REGROW 또는 보고서만)을 다시 거친다. 판정은 늘 그때까지의 모든 E 작기를 합친다.
  상한은 `regrow_max_e_runs`([임시 결정 E1-b-cap], 예시값 3)이다.

### 13.4 보고서

- 한계 절(Python): 작기 1회 문장 대신 "E 확인 재배 작기 n개(작기 …)의 확정 조합 트레이를 한 집단으로 합쳐 판정한 결과다"와, 앞
  작기마다 "i번째 E 작기(작기 …)는 판정 보류(HELD, 사유: …)였고 연구원이 GUIDE_RELEASE vi에서 다시 기르기를 골랐다(승인 …, 사유: …)".
  생장 가이드 한계·보고서만 요약에도 같은 문장을 쓴다.
- 슬롯 값 표(`slot_table.slot_values`): `q:e_runs_n`, `v:e_runs`, 앞 작기마다 `v:regrow<i>_run_no`·`_e_acceptance`·`_hold_reason`·
  `_review_id`. 숫자는 여전히 Python 슬롯에서만 온다. 모의 에이전트3도 이 슬롯으로 요약 문장을 쓴다.
