# E 단계(확인 재배와 마무리) 설계

| 항목 | 내용 |
|---|---|
| 상태 | **B6 아래 개정은 `docs/decisions/stage_e_paired.md`가 우선한다(2026-12-14 구현, 그 문서 1장에 바꾼 장치 표).** 아래는 그 전 설계 초안이며 사용자가 아직 확인하지 않았다. 11장 잠정 결정 가운데 ★ 표시는 구현 전에 꼭 묻는다. 명세(`docs/ARCHITECTURE.md`)와 단계안에는 반영하지 않았다. 부록 B(`docs/decisions/lab_workflow_stages.md`, 2026-12-13) 이전 초안이다. B6과 R2·FIXED_2 근거(선반 교락)가 맞는지 연구원 확인 필요: `docs/reviews/2026-12-14-의사결정-필요.md` E1 |
| 작성일 | 2026-12-13 |
| 기준 | `docs/decisions/lab_workflow_stages.md` 3장 E(16~18번)·6·7장, 명세 0.1~0.5(0.1 가이드 생성 규칙, 0.2 B1·B3·B4·B9·B11·B12·B17·B18·B20·B21, 0.3 AG3·AG6·AG11·AG16·AG18, 0.4 AG23), 4.7·4.8, 6.4·6.7·6.9, 7.6, 8.1·8.2, 9.9, 12.5·12.6, `docs/decisions/stage_d_design.md` 8.7(E 인계)·9장·11장 #25, 브랜치 `claude/stage-a-preparation` 작업 트리(HEAD `9eceeea`)의 코드(읽기만 함) |
| D 의존 | D는 PR #8에서 재검수 중이다. 그래서 E가 기대는 D 접점이 바뀔 수 있다. **[D 안정]**은 E가 직접 기대도 되는 접점이다: `d/handoff_e.json`의 `HandoffE`, `d/stop_report.json`, `herb_ai/stage_d/acceptance.py` 판정 함수(`acceptance_status`, `hold_reason`, `control_intensity`), 승인 사슬 규칙(실패하면 닫음, 확인할 때마다 다시 해시, 멱등, 시작 뒤 재제안 거부, 종료 뒤 재결정 거부). **[D 변경 가능]**은 재검수로 바뀔 수 있는 D 내부다. 이런 호출은 새 모듈 `herb_ai/stage_e/d_adapter.py` 한 곳에 모은다. D 재검수를 반영하면 12.8의 E 회귀 시험을 다시 돌린다 |
| 작성 경위 | 설계안 3개(재사용 우선, 타당성·위험 우선, 결과물 우선)를 심사 2건으로 비교했다. 심사는 승자를 다르게 골랐다(재사용 우선 1건, 위험 우선 1건). 뼈대는 **재사용 우선안**으로 했다. 저장소 코드를 확인해 보니 D 승인 번호와 `d/round{k}/` 위치를 쓰면 D 기계(`apply_review`의 원장 등록, `_approved`, `_round_of_run`, `review_owner`)가 그대로 맞물렸기 때문이다. 다만 연장 차수(k+1)에서는 D의 DESIGN 검수와 작기 시작 검사가 NEXT_ROUND v(k+1)을 요구하므로 그 두 곳은 E가 따로 처리한다(3.8, 9.1). 위험 우선안에서는 거짓 확정 방어, 군 순차 연장, 비열등 관능 관문, 민감도 판정, 맹검 입력 순서, 설정값 기록을 가져왔다. 결과물 우선안에서는 설정값 해시 결속, 결정론 문서 뼈대, 출처 등급, 가이드 색인 사건을 가져왔다. 두 심사의 must_fix는 모두 반영했다. 두 심사가 서로 반대로 권한 것(승인 번호, 원장 분리)은 권장 선택으로 정하고 11장 ★로 보냈다 |
| 수치 | 계수, 임계값, 인원, 횟수, 일수, 확률은 **모두 예시값**이다. 코드와 입력 양식에 `is_example=True`와 "예시" 주석을 단다. 검출력은 가정 분산으로 계산한 **대략값**이며 측정한 값이 아니다 |
| 표시 | **(새)**: 새로 만드는 파일·클래스·함수. 나머지 코드 이름은 저장소에서 확인한 실제 이름이다 |

---

## 0. 핵심 원칙과 거짓 확정 방어

**원칙.** 생장 가이드(`GrowthGuide`)는 아래 다섯 가지가 모두 참일 때만 나간다.

1. E 작기 자료만으로 한 사전 등록 계측 판정이 MEETS다.
2. 관능 관문이 PASS다.
3. 승인 사슬이 유효하다.
4. 차단 플래그가 0개다.
5. 확정 처리의 단계별 설정값 해시가 E 작기에 실제로 쓴 설정값 해시와 같다.

그 밖의 결과는 모두 **보고서만 담은 GUIDE_RELEASE**로 닫는다(명세 B11 경로). 연구원은 Python이 확인한 것을 보고서만으로 낮출 수 있다. 그러나 **Python이 확인하지 않은 것을 확정으로 올릴 수는 없다.** 사유나 `flag_acks`로 이 조건을 우회하는 경로는 두지 않는다.

| # | 거짓 확정 경로 | 막는 장치(장) |
|---|---|---|
| R1 | 승자의 저주: D가 좋아 보여서 고른 처리라 D 추정이 위로 치우친다 | 판정과 가이드 수치는 **E 작기 자료만** 쓴다. D 이력은 진입 조건과 보고서 정보로만 쓴다(3.3, 5.4, 6.6) |
| R2 | 선반 교락: 1작기면 처리와 선반이 1:1로 섞인다 | 1작기 설계는 스키마에서 거부한다. 교차 배치를 쓴다(3.1) |
| R3 | 가반복: 식물이나 패널원을 반복으로 센다 | 반복 단위는 선반×작기다. 관능 구간의 한계를 고정 문장으로 남긴다. 삼점 검사도 반복 시행을 독립으로 보지 않는다(3.2, 4.6) |
| R4 | 분산 과소: 사전 분산 ν₀ = 2(예시)는 가정이다 | 분산을 DESIGN 승인 때 동결한다. **E 잔차 진단은 1단계에서 불가하고, 연장 뒤에도 분산이 2~3배 과소일 때 검출력이 약 5~10%뿐이다(대략값).** 그래서 실제 방어는 모든 단계에서 늘 계산하는 부풀린 분산 민감도(`VARIANCE_STRESS`, 2배, 예시)다. 이 민감도를 차단으로 둘지는 11장 #28★에서 묻는다. 연장 뒤 진단에 걸려 결론이 바뀌면 `SENSITIVITY_FLIP`(차단)이다(5.2) |
| R5 | 선택적 연장: BORDERLINE이 나올 때마다 더 기른다 | 연장은 사전 등록한 1회만 허용한다. 단계별 구간 수준은 사전 등록한 α 소비 함수로 정한다(3.1, 5.2) |
| R6 | 사후 제외와 사후 기준 변경 | 제외 사유 코드를 사전 등록한다. 등록 밖 제외(`POST_HOC`)와 **맹검 해제 뒤 새로 더한 모든 제외**는 넣은 판정과 뺀 판정이 모두 MEETS여야 한다(3.4, 5.2, 9.4) |
| R7 | 맹검 붕괴 | 3자리 부호를 공개 시드가 아닌 운영체제 난수로 만든다. 관능 점수를 GC-MS보다 먼저 입력하게 강제한다. 부호 결합은 DATA_LOCK 승인 뒤에만 한다. 관능 자료가 있는데 확인서가 없거나 맹검이 깨졌으면 연구원이 풀 수 없는 HELD다(4.3) |
| R8 | 대조군 이상: 같은 작기 대조군이 낮으면 강도비가 부푼다 | `CONTROL_DRIFT`와 과거 대조군 기준 민감도를 본다. E 대조군이 HELD면 확정을 금지한다(5.2) |
| R9 | 설정값 미적용: 원적색 비율과 광주기는 감시하지 않는다 | 설정값 확인 방법(READBACK·MANUAL_RECORD)을 사전 등록한다. 기록이 없으면 `HOLD_SETPOINT_RECORD`이고, 그 단위는 연장 합동 판정에서도 뺀다(3.4) |
| R10 | 지표 타당성: GC-MS 거리가 지각하는 향과 다를 수 있다 | 관능 관문, 지표 불일치 플래그(명세 F5), `distance_dominance` 경고를 둔다(4.7) |
| R11 | 인계와 사슬 변조 | 시작 게이트, 감사 해시 대조, 인계 해시 동결, 재실행 거부(3.7) |
| R12 | 문서의 과잉 주장("최적", "보장", "관행보다 낫다") | 슬롯 참조, 판정·비교·과잉 일반화 어휘 검사, 표시 보존(7.6) |
| R13 | 시험용 가이드가 실제로 쓰인다 | `delivery_status = TEST_ONLY`, 배너, 지식 DB 재사용에서 기본 제외(6.12, 8.4) |
| R14 | "차이를 검출하지 못함"을 "같다"로 읽는다 | 관능 관문은 비열등 판정이다. 삼점 검사는 정보로만 쓴다(4.1) |
| R15 | 비목표 성분 변화와 이취 | 이취를 관문에 넣는다. 비목표 성분 관찰 표를 둔다(4.4, 5.2) |
| R16 | 확인한 것과 내보내는 것이 다르다 | 설정값 해시를 결속한다(`stage_setpoints_hash`, 6.5) |
| R17 | 자료 처리 오류·처리 뒤바뀜: 측정이 위로 치우친 예측보다도 유리하게 나온다 | 유리한 방향 원장 SURPRISE는 Python 원자료 대조(`RAW_RECHECK`)를 통과해야만 확인 필요로 내려간다. 통과하지 못하면 차단이다(3.5, 5.2) |

---

## 1. E 단계가 하는 일과 범위 밖

### 1.1 흐름

```
D: NEXT_ROUND v(k) = FINALIZE → handoff() → d/handoff_e.json (감사 D_HANDOFF_SAVED)
E: e-template → e-gate(인계 재검증, 감사 해시 대조, 해시 동결, 패널 등록 인원 검사) → e/e_gate.json
 → e-design: 단계별 설정값 초안과 해시, 교차 2작기, GC-MS 식물 미리보기와 관능 식물, 부호(운영체제 난수)·제시 순서,
   분산 동결, 사전 등록, 원장 예측
 → [DESIGN v(k+1)] → D apply_review 훅이 d/ledger.jsonl에 원장 예측을 등록
 → 작기 n, n+1: 설정 파일 내보내기 또는 가상 시설 → 감시 [OPERATION_EVENT n×100+i]
   → 수확 → 관능(부호 상태) → import-sensory(작기 시작으로 셈) → (GC-MS 회신 뒤) import-measurements
   → [DATA_LOCK 전역 순번] × 2 (묶음 = 생체중·GC-MS·관능·맹검 확인서·설정값 기록)
 → e-analyze: 부호 결합 → 계측 판정(동결 분산, 단계 수준) + 관능 관문(95%) + 민감도·플래그 → 결과 분류
   → 에이전트3 E 판정 기록 초안(선택) → [INTERPRETATION v(k)]
     ├ E_CONFIRMED → build_guide(결정론) → S14·S15(슬롯) → 검증·렌더 → [GUIDE_RELEASE v1, 전체]
     ├ 연장 허용(사전 등록, 1단계 BORDERLINE·해소 가능 HELD) → e-extend → [DESIGN v(k+2)] → 작기 2개
     │   → [DATA_LOCK] × 2 → e-analyze(E 4단위, 2단계 수준) → [INTERPRETATION v(k+1)] → 위와 같이 분기
     └ 그 밖(또는 연구원이 낮춤) → 보고서만 요약 → S14만 → [GUIDE_RELEASE v1, 보고서만]
 → e-archive: 사슬 재검증 → runs/_knowledge/ 보관(새 승인 없음, 멱등, 감사 E_KNOWLEDGE_SAVED)
D: NEXT_ROUND v(k) = STOP → d/stop_report.json → e-gate(STOP 변형) → 보고서만 → [GUIDE_RELEASE v1] → e-archive
D: NEXT_ROUND v(k) = ADJUST_TARGET → d/adjust_target.json → (선택) e-archive --adjust-pending
```

### 1.2 16~18번

| # | 입력 | 처리(담당) | 산출물 | 승인 |
|---|---|---|---|---|
| **16** 확인 재배 | `d/handoff_e.json`(`HandoffE`)과 마지막 `D_HANDOFF_SAVED` 감사 해시, `StageD.verify_terminal()`, TARGET v3와 목적 양식 합격 기준(`AcceptanceCriteria`), C·D 승인 잠금 단위(분산 동결용), E 입력 `e/e_input.json`(새: 설계 선택지, 관능 절차, 패널 가명 등록, 재배 방식, 생육 단계 정의, 설정값 확인 방법, 제외 코드, 문서 설정, 납기) | **Python**: 시작 게이트 → 단계별 설정값 초안과 해시 → 교차 배치 → GC-MS 식물 미리보기·관능 식물·부호·제시 순서 → 분산 동결 → 사전 등록 → 원장 예측 → DESIGN 검수지 → 작기 실행(가상 시설 또는 설정 파일 내보내기와 CSV) → 관능·측정·설정값 기록 입력(순서 강제) → 잠금 검수지 | 확인 데이터: `e/run<n>/data/locks/v<m>.json` 잠금 사본(생체중, GC-MS, 관능 원점수, 맹검 확인서, 설정값 기록) | DESIGN v(k+1)(연장 시 v(k+2)), OPERATION_EVENT(필요할 때), DATA_LOCK(작기마다 1건) |
| **17** 판정과 문서 | 승인된 E 잠금 사본, 동결 분산, 사전 등록 묶음, 부호 대응표(잠금 승인 뒤 결합), 원장, `HandoffE.history`(정보) | **Python**: 계측 판정(`acceptance_status`), 관능 관문, 민감도와 플래그, 결과 분류와 허용 경로. **에이전트3**: E 판정 기록 초안(선택). **연구원**: INTERPRETATION 승인. **Python**: (확인됨이면) `build_guide`. **에이전트3**: 연구 보고서(S14)와 농장주용 설명문(S15) 초안(슬롯 참조만). **Python**: 슬롯 검증, 결정론 표·배너, 렌더링, 묶음. **연구원**: 최종 승인 | `d/round{k}/report.json`·`judgments.json`, `e/verdict_<s>.json`, `e/guide/growth_guide.json`, `e/guide/research_report.md`, `e/guide/guide_text.md`, `e/guide/release_bundle.json` | INTERPRETATION v(k)(연장 시 v(k+1)), GUIDE_RELEASE v1 |
| **18** 지식 DB | 승인된 GUIDE_RELEASE(보고서만 포함), 프로젝트의 승인 산출물과 결정론 결과 | **Python**: 사슬 전체 재검증(실패하면 닫음) → 봉인 사본 보관 → 색인 해시 사슬 추가 → 가이드 색인 사건 | `runs/_knowledge/…` 항목 | 새 승인 없음. GUIDE_RELEASE 승인이 선행 조건이다 |

단계안 17번의 "에이전트3이 생장 가이드 초안"은 명세 0.1 규칙에 맞춰 이렇게 나눈다. **`GrowthGuide` 본체(변형, 설정값, 적용 범위, 이탈 점검 규칙)는 Python 결정론이 만든다.** 에이전트3은 농장주용 설명문(S15)과 연구 보고서(S14)의 서술 문장만 쓴다.

### 1.3 D 종료 유형별 진입

| D 종료 | E 진입 | 16번 | 17번 | 18번 |
|---|---|---|---|---|
| FINALIZE(`d/handoff_e.json`) | `e-gate` → `e-design` | 확인 재배와 관능 | 판정 → 확인됨이면 가이드 전체, 아니면 보고서만 | 보관 |
| STOP(`d/stop_report.json`) | `e-gate`(STOP 변형) → `e-guide` | 없음 | Python 중단 요약 → S14만 → GUIDE_RELEASE(보고서만) | 부정 결과까지 보관 |
| ADJUST_TARGET(`d/adjust_target.json`) | 없음(명세상 GUIDE_RELEASE 대상이 아니다) | 없음 | 없음 | 선택: `e-archive --adjust-pending`(목적 양식을 바꾸기 전에 승인 산출물을 동결 보관) |

### 1.4 재사용 지도

| 일 | 그대로 쓴다 | 감싸거나 훅만 재정의한다 | 새로 만든다 |
|---|---|---|---|
| 승인 번호와 사슬 | DESIGN v(k+1), INTERPRETATION v(k), DATA_LOCK 전역 순번, OPERATION_EVENT n×100+i, `StageD._approved`의 DESIGN 시작 검사, `_invalid_chain`, `verify_terminal` | `StageE._artifact`(FINALIZE일 때 DESIGN v(k+1)·v(k+2), INTERPRETATION에 판정 추가, GUIDE_RELEASE), `_approved`(GUIDE_RELEASE 재해시), `_check_sheet`(DESIGN v(k+2)는 D DESIGN 가지를 건너뜀), `_review_extra`, `_relock_blocked`, `_run_starts`(관능·설정값 기록 파일도 시작 증거) | `ReviewKind`의 `GUIDE_RELEASE`, `ReviewRecord.self_authored`·`second_reviewer`, `_next_round_fields`의 GUIDE_RELEASE `flag_acks` 허용, `_same_decision`의 계산 필드 비교 |
| 설계 | `RoundDesign`·`RoundArm`·`DRun`·`LedgerPrediction`, `layout.confirm_runs`(1단계만)·`sample_plan`·`plan_hash`·`layout_seed`, `_design_seq`, `_check_point`, B `make_plan`(어댑터의 승인 없는 미리보기) | `confirm_runs` 결과의 `run_dir`을 `e/run{n}/`로 바꾼다(`model_copy`) | `e/e_design.json`(관능 부호 해시, 분산 동결, E 사전 등록, 설정값 해시), 연장 배치(1단계 표 뒤집기) |
| 원장 | `Ledger`, `_register_predictions`(D `apply_review` 훅), `_ledger_gate`, `_round_gate`, `_precheck_ledger`, `ledger.score` | 없음 | 대체 예측(모델 없을 때) |
| 작기 실행 | `DRunScope`(`_mark_started`는 1단계만, G-LEDGER, `export_config`), `run_plan`, `_shelf_treatments`, `_round_of_run`, `review_owner`, `_units_for_runs` | `ERunScope(DRunScope)`(새): E 납기, 연장 작기 시작 검사, 내보내기 문구, 관능·확인서·설정값 기록 입력(작기 시작 검사 포함), 입력 순서, 잠금 묶음 | `import_sensory`, `sensory_sheet` |
| 판정 | `acceptance.acceptance_status`·`hold_reason`·`control_intensity`·`aitchison`·`distance_dominance`, `stats.pooled_variance`·`t_quantile_exact`·`unit_summaries`, `analysis.analyze_round`·`distance_interval`·`number_table`(어댑터 경유) | `d_adapter.py`(새)가 D 내부 호출을 모은다 | `stage_e/judge.py`·`sensory.py`·`verdict.py`·`sequential.py` |
| 판정 기록 | `slots.judgment_inputs`, `grounding.check_round_judgments` | E 숫자 표와 E ID를 넘기는 감싸개 | `stage_e/slots.agent3_e_round` |
| 가이드·문서 | `Quantity`·`derive`, `MonitorBand`, `knowledge/citation.numbers_in`, `grounding.CAUSAL_WORDS`, `agents/common.call` | 없음 | `domain/guide.py`·`documents.py`, `stage_e/guide.py`·`stages.py`·`playbook.py`·`slot_table.py`·`templates.py`, `reporting/*`, S14·S15 스키마와 프롬프트 |
| 보관 | `content_hash`, 원장식 해시 사슬 | 없음 | `knowledge/store.py`(`KnowledgeStore`) |

### 1.5 범위 밖

- 농장 맞춤판(`adapt_guide`, `FarmAdaptation`, FARM_ADAPTATION), 맞춤판 설명문(S16), 농장 제어기용 설정 파일(명세 B1: FARM_ADAPTATION 묶음 전용), 현장 검증(FIELD_PLAN, L4). 단계안 18번이 다음 단계로 정했다.
- 실제 장비 작동(명세 0.4 AG23). E 작기는 가상 재배 시설 또는 연구실 설정 파일 내보내기와 CSV 입력으로만 돌린다.
- 다른 목적 변형(전력 최소, 수량 최대, 이익 최대). 6.4절에서 이유를 적는다.
- 근거 표 갱신(EVIDENCE_TABLE v3), TARGET v4, 요인 추가. D와 같이 거부한다. D 구현 결정 #29(단계안 6장)는 요인 추가와 근거 표 갱신을 E로 넘긴다고 적었지만, 이 설계는 받지 않고 지식 DB 실측 층과 새 프로젝트(A 단계)로 넘긴다(13.3 #6, 11장 #21★).
- D 복귀(종료 뒤 NEXT_ROUND 재결정). D `_check_sheet`가 종료 산출물 뒤 재결정을 거부하고, 예산도 거의 다 썼다. 필요하면 지식 DB를 사전 정보로 쓰는 새 가이드 프로젝트를 만든다.
- 목표 조정의 실행(목적 양식 변경, REQUIREMENTS 재승인). A 단계 절차다. E는 권고와 보관만 한다.
- 사전 등록하지 않은 연장, 두 번째 연장.
- PDF·Word 형식, 가이드 v2 이상의 발행 절차(색인 사건 형식만 정한다).

---

## 2. 제약

### 2.1 사용자 결정에서 온 제약

| 제약 | E 설계에 주는 영향 |
|---|---|
| 방 1개, 선반 2개, 선반당 12주(2행 × 6열), 품종 1개, 선반마다 양액 탱크를 따로 둔다 | 한 작기에 선반 단위 처리 2개(확정 처리와 대조군)만 넣는다. 방 단위 변수(기온, 습도, CO₂)는 식별할 수 없으므로(NOT_IDENTIFIABLE, H06) 고정하고 최적을 주장하지 않는다 |
| 주 목적 = 향 점수^0.6 × 수량 점수^0.4, 수량 하한 미만이면 0(B21) | **합격은 합격 기준만 정한다**(C 결정). 바람직도는 순위와 요약 정보로만 쓴다. E는 "주 목적이 관행보다 낫다"를 확인하지 않는다(13.1) |
| 판단은 Python, 에이전트는 초안만(에이전트3은 해석과 문서), 연구원이 모든 결정을 승인한다 | 에이전트1과 에이전트2는 E에서 쓰지 않는다. 에이전트3은 판정하지 않는다 |
| AI 문자열을 코드나 장비 명령으로 실행하지 않는다 | 설정 파일 값은 승인된 설계에서 Python이 다시 만든다. 문서 렌더링은 정규식 치환만 쓴다 |
| 실제 장비를 작동시키지 않는다 | `controller_config.json`은 내보내기 전용이고 "장비에 적용하지 않는다" 문구를 단다. 이탈 점검 규칙은 정보 제공이고 제어 명령이 아니다 |
| `herb_ai/`에 작물명·성분명 상수를 두지 않는다 | 관능 속성 이름, 향 기술어, 생육 단계 정의, 성분 표시명, 관능 시료 보관 조건은 모두 데이터다. 문서에서 성분명은 `{{c:ID}}`로 쓴다. 주석과 docstring도 검사 대상이다 |
| 모든 계수·임계값은 예시값이다 | `is_example=True`, 문서에 "예시 기준" 표시 |
| 측정값·추정값·설정값·파생값을 구분하고 근거 ID를 남긴다. 근거가 부족하면 보류한다 | 가이드 필드마다 값 구분을 정한다(6장). 값 구분은 `derive`의 "가장 약한 입력 종류" 규칙을 따른다. **관능 자료가 없는 것은 관능 합격이 아니다.** 누락은 미검출이 아니다 |
| 실제 Claude API 검증과 모의 검증을 구분한다 | `docs/STATUS.md`에 `REAL_TESTED(날짜, 모델, 작업)`와 `MOCK_TESTED`를 나눠 적는다 |
| 새 승인 종류를 만들지 않는다(2026-12-10 결정) | 명세 12종 안의 `GUIDE_RELEASE`만 `ReviewKind`에 더한다. 나머지는 DESIGN, OPERATION_EVENT, DATA_LOCK, INTERPRETATION을 다시 쓴다 |

### 2.2 기존 구현에서 온 제약

1. **승인 해시 보호.** 목적 양식(`PurposeForm`, `AcceptanceCriteria`), 측정 절차서(`MeasurementProtocol`), B 시설 정의, B·C·D 잠금 묶음의 직렬화를 바꾸면 A~D 승인이 무효가 된다. 그래서 관능 기준, 재배 방식, 생육 단계 정의, E 설정은 **E 입력 파일에만** 둔다. `AcceptanceCriteria.sensory_required`(예시 양식 False)는 바꾸지 않는다.
2. **승인 기록 필드.** `ReviewRecord`에 필드를 더할 때는 기본값을 직렬화에서 빼야 한다(`_NEXT_ROUND_DEFAULTS` 방식). 근거 DB 승인 사본을 바이트 단위로 대조하기 때문이다. `_same_decision`(`herb_ai/stage_a/pipeline.py`)은 (decision, artifact_hash, override, cultivar_decision, meta_option, meta_target, flag_acks)만 비교하므로, 새 계산 필드를 멱등 비교에 넣으려면 이 함수를 넓혀야 한다(E0, 9.5).
3. **`_next_round_fields`**(`herb_ai/stage_a/pipeline.py`)는 `meta_option`·`meta_target`·`flag_acks`가 NEXT_ROUND v≥2 밖에 있으면 거부한다. E는 GUIDE_RELEASE에서 `flag_acks`만 받도록 이 함수를 고친다(E0 조각). INTERPRETATION에서는 다음 행동 필드를 쓰지 않는다(5.5).
4. **D 훅.** `StageD.apply_review`는 DESIGN v≥3 승인 뒤 늘 `_register_predictions(v−1)`을 부른다. `StageD._artifact`는 DESIGN v≥3에서 NEXT_ROUND v(k)가 CONTINUE·CONFIRM_ROUND가 아니면 거부한다. `StageD._check_sheet`의 DESIGN v≥3 가지는 `_require("NEXT_ROUND", v−1)`과 `_deadline_problem`을 부르고, `DRunScope._mark_started`는 차수 첫 작기에서 `_require("NEXT_ROUND", k)`를 부른다. 그래서 NEXT_ROUND v(k+1)이 없는 연장 차수에서는 이 두 곳을 E가 대신한다(3.8, 9.1). `_relock_blocked`는 종료 파일이 있으면 모든 작기의 재잠금을 막는다. `_round_of_run`·`_shelf_treatments`·`run_scope`·`review_owner`는 `_all_d_runs`(`d/round{j}/design.json`을 차례로 읽음)에 기댄다. `_run_starts`는 `data/lock_edits.json`, `lock_bundle.json`, `harvest.csv`, `gcms.csv`만 시작 증거로 본다. E 설계 위치와 승인 번호는 이 동작에 맞춰 정한다(9.1).
5. **구조 시험.** 결정론 모듈은 `herb_ai.llm`, `herb_ai.agents`, `anthropic`을 직접이든 전이적으로든 import하지 않는다(`tests/test_architecture.py`의 `_import_closure`). pipeline, slots, cli 파일도 import하지 않는다. `eval(`, `exec(`, `subprocess`는 금지다. `herb_ai`는 `virtual_farm`을 import하지 않는다. 명세 0.3.8에 따라 `jinja2`와 `string.Template`은 `herb_ai/` 전체에서, `.format(`과 `format_map(`은 `reporting/`, `llm/`, `agents/`, 그리고 이 설계의 `stage_e/slots.py`에서 쓰지 않는다.
6. **옛 개념어.** 문서, 코드, 시험 함수 이름에 옛 개념어를 쓰지 않는다. 명세 필드 이름 `stage_recipe`는 그대로 쓰지만, 새 식별자에는 그 낱말을 쓰지 않는다(`stage_setpoints_hash`, `expand_stage_setpoints`).

### 2.3 제약에서 바로 나오는 결론

- 1작기 확인은 판정할 수 없다. 처리마다 선반이 1개뿐이라 `hold_reason`이 `HOLD_ONE_SHELF`를 내고, 결과는 늘 HELD다.
- 처리당 반복 단위는 2작기 교차면 2개, 연장하면 4개다. 시설로는 이보다 검출력을 키울 수 없다.
- 2작기 교차에서 E 단위 4개에는 모수가 4개(작기 2 + 선반 1 + 처리 1)라 **E만의 잔차 자유도가 0**이다. 그래서 판정 분산은 C·D 합동값으로 동결해야 하고, E 자료만으로는 분산을 진단할 수 없다(연장하면 자유도 약 2, 예시).

---

## 3. 확인 재배 설계

### 3.1 작기 수와 설계 선택지 ★

단계별 구간 수준은 **사전 등록한 α 소비 함수**(Lan-DeMets형)로 정한다. 아래 수준은 두 단계의 정보량이 같을 때(처리당 단위 2 + 2)의 명목값이다. 1단계 단위를 잃어 정보 비율이 바뀌면 2단계 수준은 실제 정보 비율로 다시 계산한다(5.2). 구간의 t 분위수는 동결 분산 자유도를 쓴다.

| 선택지(`EInput.design_option`) | 판정 | 단계별 판정 구간 수준(양측, 정보량이 같을 때의 명목값, 예시) | 기간(예시) | 이 설계의 평가 |
|---|---|---|---|---|
| 1작기(단계안 7장) | **불가**(`HOLD_ONE_SHELF`, 처리와 선반이 섞임) | — | 약 57일 + 회신·분석 21일 ≈ 78일 | **스키마에서 거부한다.** 판정할 수 없는 설계를 승인 대상으로 두지 않는다 |
| `FIXED_2`: 교차 2작기 고정 | 처리당 2단위 | 95% | 2 × 57 + 21 ≈ 135일 | 허용. BORDERLINE이면 보고서만 낸다. 참으로 좋은 처리도 놓치기 쉽다. **먼저 구현한다** |
| `SEQ_POCOCK`: 2 + 2, Pocock형 소비 | 1단계 2작기로 판정하고, 결정표가 허용하면 2작기를 더해 E 4단위 전체로 판정한다 | 1·2단계 모두 약 97.1%. 두 번 보아도 전체 한쪽 수준 약 2.5%(정규 근사) | 135일 + 연장 약 135일 ≈ 270일 | **잠정 권장값.** 1단계 조기 확인 가능성이 있는 유일한 연장형이다(3.9) |
| `SEQ_OBF`: 2 + 2, O'Brien-Fleming형 소비 | 같음 | 1단계 약 99.5%, 2단계 약 95.2% | 같음 | 비권장 대안. 동결 자유도 6(예시)에서 1단계 확정 확률이 사실상 0이라(3.9) 1단계는 무익 중단 전용 중간 분석과 같다. 늘 연장되는 약 270일 설계다 |

- 선택지는 E 입력에서 고르고 DESIGN v(k+1) 승인으로 고정한다. 작기를 시작한 뒤에는 바꿀 수 없다.
- **보정 없는 연장(같은 95%로 다시 보는 것)은 금지한다.** 연장은 `SEQ_*`를 사전 등록했을 때만 할 수 있다.
- E 작기 상한은 `FIXED_2`가 2, `SEQ_*`가 4(예시)다. D `max_runs`와 따로 센다.
- `SEQ_*`는 납기 조건 `오늘 + 2 × e_stage_days(135) + report_days(14) ≤ 납기`(예시)를 채울 때만 고를 수 있다. 채우지 못하면 `FIXED_2`만 허용한다(3.4 #15).
- 최종 선택지는 `tools/oc_stage_e.py`(새)로 실제 동결 분산을 넣어 운영 특성을 잰 뒤 사용자에게 묻는다(11장 #1★). 대안 `FIXED_4`(4작기 고정, 95%)도 함께 묻는다.
- 구현 순서: `FIXED_2`를 먼저 만들고(E3~E9 조각), 연장은 E10 조각에서 만든다.

### 3.2 배치, 처리, 반복 단위

**배치(선반 × 작기)**

```
1단계                                   2단계(연장, SEQ_*만)
작기 n   : S1 = R{k}-CFM, S2 = R{k}-CTL   작기 n+2 : S1 = R{k+1}-CTL, S2 = R{k+1}-CFM
작기 n+1 : S1 = R{k}-CTL, S2 = R{k}-CFM   작기 n+3 : S1 = R{k+1}-CFM, S2 = R{k+1}-CTL
```

- 1단계는 `layout.confirm_runs([R{k}-CTL, R{k}-CFM], shelves, run_start, k, d_input.seed)`를 그대로 쓴다. 첫 작기에서 어느 처리를 S1에 둘지만 시드로 정하고, 둘째 작기에서 바꾼다. 결과의 `run_dir`는 `model_copy(update={"run_dir": f"e/run{n}/"})`로 바꾼다. D 코드는 고치지 않는다 **[D 변경 가능: `confirm_runs`]**.
- 연장은 `confirm_runs`를 쓰지 **않는다.** `round_no=k+1`로 부르면 배치 시드가 바뀌어 첫 선반 처리를 다시 고르므로 ABBA가 보장되지 않는다. 대신 결정론 함수 `design.e_runs(stage=2)`(새)가 1단계 표를 뒤집어 만든다. 그러면 전체가 ABBA 꼴이 되어 선형 작기 추세도 상쇄된다.
- 선반 안 식물 배정: GC-MS 6주는 작기 계획과 같은 규칙(B `make_plan`의 가장자리·안쪽 층화 무작위, 시드 `d_input.seed + n`)으로 정한다. 설계 때는 승인 전이라 D `run_plan`을 부를 수 없으므로, `d_adapter.plan_preview(n)`(새)이 `run_plan`과 같은 입력으로 `make_plan`을 승인 없이 불러 `gcms_samples`를 미리 얻는다. **관능 6주는 그 여집합이다.** 작기 시작 때 실제 `run_plan`의 `gcms_samples`가 설계 때 값과 같은지 대조하고, 다르면 시작을 거부한다(T14).

**처리**

| 칸 | 처리 ID | 설정값 출처 | 검사 |
|---|---|---|---|
| `R{k}-CFM`(확정 처리) | `HandoffE.finalist_id` | `HandoffE.finalist_setpoints` | 처리 등록부와 `_same_setpoints`로 같은지, 승인된 D 설계 칸과 같은지, `_check_point`(하드 필터)를 통과하는지, `expand_stage_setpoints(초안)`과 같은지 |
| `R{k}-CTL`(대조군, 0차수 관행 조건) | `TRT001` | `HandoffE.control_setpoints` | 같다 |

- **E에서 처리를 고치지 않는다.** 에이전트2 수정안도 연구원 직접 수정도 받지 않는다. 고쳐야 한다면 확인이 아니라 새 탐색이므로 E 밖의 일이다.
- 작기 중 보정은 승인 설정값으로 되돌리는 것만 허용한다(B 규칙).
- 처리 등록부 격자 반올림 결함(ROB-07) **[D 변경 가능]** 때문에 인계 값과 실행 값이 다르면 작기 시작을 거부한다.

**반복 단위**

| 층 | 무엇인가 | 판정에서의 역할 |
|---|---|---|
| 선반 × 작기 단위 | 처리의 반복. 1단계 처리당 2개, 연장 뒤 4개 | 판정 구간의 바탕 |
| 식물 | 부표본(생체중 12주, GC-MS 6주) | 단위 평균의 정밀도(ψ²/m)에만 들어간다. 식물 단위 구간은 참고용(가반복)이다. 판정에는 단위 구간과 식물 단위 구간 가운데 **넓은 쪽**을 쓴다(D 8.1·8.2) |
| 관능 패널원 × 반복 제시 | 측정 도구의 반복 | 처리의 반복이 아니다(4.6 한계) |

### 3.3 판정 자료와 분산 동결

- **판정 추정치는 E 작기 자료만 쓴다.** D 이력과 섞지 않는다(R1, D `LIMITATIONS` "E의 독립 확인 재배가 최종 방어선이다").
- **분산은 DESIGN 승인 때 C·D 합동값으로 동결한다.** D `analyze_round` 호출부와 같은 규칙인 `stats.pooled_variance([u for u in units if u.round_no < k], inp.variance_prior)`로 ω²·ψ²·σ_run²와 자유도를 계산한다. 값과 해시를 `e/e_design.json`의 `variance_frozen`에 넣고, DESIGN 검수 대상 해시에 포함한다. E 판정은 이 값만 쓴다. 연장 판정도 같은 값을 쓴다.
- 동결 분산은 사전(`variance_prior`, ν₀ = 2, 예시)과 섞인 값이므로, 값 구분에서는 `ASM:` 근거를 가진 입력으로 다룬다(6.6).

### 3.4 사전 등록 (DESIGN 승인 대상, 첫 작기 시작 전 동결)

DESIGN v(k+1)의 검수 대상은 다음 두 파일과 해시다.

1. **`d/round{k}/design.json`**(`RoundDesign`, `kind="CONFIRM"`): D와 같은 형식이다.
   - `design_id = DSN-R{k}-{seq:03d}`(`_design_seq(k)`)
   - `next_round_review_id`: NEXT_ROUND v(k) FINALIZE 승인 ID
   - `arms`, `runs`(`run_dir="e/run{n}/"`), `randomization`, `sample_plan`(`layout.sample_plan`, GC-MS만)
   - `preregistration`: D와 같은 키에 `"stage": "E"`, `"e_stage": 1`을 더한다. `metrics`는 3.5 규칙을 따른다
   - `plan_hash`, `predictions`, `predictions_hash`, `expected = []`(E에서 에이전트2를 쓰지 않는다)
2. **`e/e_design.json`**(`EDesignExtra`, 새): 아래 항목을 담는다.

| # | 항목 | 내용(예시) |
|---|---|---|
| 1 | 연결 | `design_id`, `e_input_hash`, 동결 `handoff_hash`, `gate_hash`, `design_option` |
| 2 | 1차 평가변수와 판정 함수 | 향 거리 상한, 생체중 하한, 강도비 하한을 `acceptance.acceptance_status`로 판정한다. 합격 기준 값은 목적 양식에서 복사하고 REQUIREMENTS 승인 ID와 해시를 적는다. 관능 관문 규칙(4.7) |
| 3 | 판정 자료 범위 | E 작기 단위만. D 이력은 판정에 넣지 않는다 |
| 4 | 분산 동결 | `variance_frozen{omega2, psi2, sigma_run2, df, hash}` |
| 5 | 단계별 구간 수준 | 3.1의 α 소비 함수(`POCOCK` 또는 `OBF`)와 정보 비율 정의(처리당 유효 단위 수 비율). 관능 관문 수준은 95% 고정(4.6). 향 거리 몬테카를로 뽑기 수는 1단계 20,000회(예시). 99.5% 같은 높은 수준의 꼬리를 안정적으로 잡으려면 2,000회로는 모자라다 |
| 6 | 보류 규칙 | 세 갈래로 나눈다. **계측 보류**(`acceptance_status`에 넘김): `hold_reason`의 HOLD_UNITS·HOLD_ONE_SHELF·HOLD_GCMS_SHARE(75%, 예시)·HOLD_GCMS_MIN(6, 예시)·HOLD_LOCK과 `HOLD_CONTROL`. **설정값 보류**: `HOLD_SETPOINT_RECORD`(종합 단계에서 처리, 5.4). **관능 보류**: `HOLD_SENSORY_MISSING`, `HOLD_PANEL`(출석 부족), `HOLD_BLIND`, `HOLD_SENSORY_REIMPORT`, `HOLD_SENSORY_HANDLING`(보관 조건 이탈) |
| 7 | 제외 사유 코드 | `PLANT_DEAD`, `PEST_DISEASE`(승인된 OPERATION_EVENT 필요), `SAMPLE_LOST`, `GCMS_QC_FAIL`(내부표준 범위 밖), `EQUIP_FAULT_SHELF`(승인된 OPERATION_EVENT 필요). 이 밖의 제외는 `POST_HOC`이고 사유가 있어야 하며 민감도 판정 대상이다. **맹검 해제(`E_SENSORY_UNBLINDED`) 뒤 새로 더한 제외는 코드와 상관없이 `POST_HOC`으로 취급한다** |
| 8 | 민감도 판정 규칙 | 등록 밖 제외가 있으면 넣은 판정과 뺀 판정이 모두 MEETS여야 한다. 부풀린 분산(`VARIANCE_STRESS`, ω²·σ_run² 2배, 예시)으로 늘 다시 판정한다(잠정: 확인 필요 플래그, 차단 여부는 11장 #28★). 연장 뒤 분산 진단에 걸리면 부풀린 분산으로도 MEETS여야 한다. 관능을 다시 입력했으면 원래 점수와 고친 점수의 관문 결과가 같아야 한다 |
| 9 | 결과별 다음 경로표 | 5.5 표 |
| 10 | 관능 절차서 해시와 부호 | `sensory_protocol_hash`, 작기별 `sensory_key` 파일 해시, 패널원별 제시 순서 |
| 11 | 설정값 확인 방법 | 변수마다 `MONITORED`(감시 대역), `READBACK`(내보낸 설정 파일과 장치 기록 대조), `MANUAL_RECORD`(작기 시작과 주 1회 수동 기록, 예시) 가운데 하나. CFM과 CTL 사이에 값이 다른 선반 변수 가운데 감시하지 않는 것(원적색 비율, 광주기)은 `READBACK`이나 `MANUAL_RECORD`가 필수다 |
| 12 | 설정값 해시 | `stage_setpoints_hash`(6.5): 확정 처리 단계별 설정값 초안의 해시 |
| 13 | 원장 예측과 해시 | 3.5 |
| 14 | 운영 특성 요약 | `tools/oc_stage_e.py` 결과(3.9, 10장): P(E_CONFIRMED), 거짓 확정율과 Wilson 95% 구간 |
| 15 | 일정 | 납기가 있으면 `FIXED_2`는 `오늘 + e_stage_days(135) + report_days(14) ≤ deadline`, `SEQ_*`는 `오늘 + 2 × 135 + 14 ≤ deadline`(예시). `SEQ_*`가 이 조건을 채우지 못하면 검수지 생성을 거부한다 |
| 16 | 작기 상한 | `max_runs_e` |
| 17 | 연장 합동 판정의 단위 포함 규칙 | `SEQ_*`만. 1단계에서 `HOLD_SETPOINT_RECORD`인 단위는 2단계 합동 판정에서 빼고 그 처리의 단위 수를 다시 센다. 잠금이 무효인 단위도 뺀다. 대조군 단위가 빠진 작기는 그 작기의 강도비 대비를 쓰지 않는다. 정보 비율은 이 규칙을 적용한 뒤의 유효 단위 수로 계산한다 |

DESIGN 검수지에는 수정 항목이 없다. 고칠 것이 있으면 거부하고, E 입력을 고친 뒤 다시 제안한다(D DESIGN 규칙과 같다).

### 3.5 원장 예측 (G-LEDGER, 명세 P9)

- **원장 파일**: `d/ledger.jsonl`을 **공유한다**(잠정 결정 #5★). DESIGN v(k+1)을 승인하면 D `apply_review` 훅이 `_register_predictions(k)`로 그대로 등록하고 감사 `D_LEDGER_REGISTERED`(round_no=k)를 남긴다. `_precheck_ledger(k)`도 그대로 돈다. **[D 변경 가능: `apply_review`의 DESIGN v≥3 훅]** 이 동작에 기대므로 회귀 시험(T13)을 둔다.
- **원천**: `HandoffE.predictions_draft`(`predict_point(..., noise_multiplier=CONFIRM_MULTIPLIER=1.0)`, 교차 2작기 전제)다. 이때 `preregistration.metrics`는 D 규칙(스냅숏의 결과 + `AROMA_DISTANCE`·`DESIRABILITY`)을 그대로 쓴다.
- **변환**: 초안마다 `LedgerPrediction`을 만든다. `prediction_id = PRD-R{k}-{TRT}-{지표}`(순번 2 이상이면 `-{seq}`, D 규칙), `round_no=k`, `arm_id="R{k}-CFM"`, `observe_by`(마지막 1단계 작기 수확 + 회신 14일 + 7일, 예시), `target_review_id`(TARGET v3), `design_id`, `plan_hash`.
- **재계산 대조**: 설계를 만들 때 `d_adapter.predict_point`로 같은 스냅숏에서 다시 계산해 초안과 대조한다. 다르면 게이트가 실패한다 **[D 변경 가능: `surrogate.predict_point`]**.
- **모델이 없을 때**(스냅숏 없음 또는 MODEL_FAILED라 `predictions_draft`가 빔): **측정 기반 대체 예측**을 등록한다. 지표는 **목표 성분 결과(LOG 척도 Δlog)만**이고 `preregistration.metrics`에도 같은 목록을 넣는다(`AROMA_DISTANCE`·`DESIRABILITY`는 넣지 않는다). 그래서 G-LEDGER(`_ledger_gate`의 지표 × 비대조 처리 요구)가 이 목록으로 채워진다. C·D 합동 최소제곱 대비(확정 처리 대 대조군 Δlog)를 평균으로 쓰고, 그 표준오차와 교차 설계 관측 잡음을 sd로 쓴다. `model_version = "MEAS-POOLED-<해시12>"`이고 플래그 `PREDICTION_FALLBACK`(확인 필요)을 단다. 이 예측은 **D 자료라 승자의 저주로 위로 치우쳐 있다**는 표시를 함께 단다. 빈 예측으로 "실행 전 예상 결과 등록" 원칙을 우회하지 않으려는 것이다.
- **연장**: 2단계 예측(`PRD-R{k+1}-…`)은 같은 `model_version`(또는 같은 대체 규칙)으로 연장 작기에 맞춰 다시 계산하고, DESIGN v(k+2) 승인 때 D 훅이 등록한다. 연장 예측의 관측은 **2단계 작기 자료만**이며, 채점도 2단계 단위만으로 한다(4단위 합동 판정과 따로).
- **채점**: `ledger.score`(z는 예측 sd로만 나눈다, STAT-03). 채점은 판정을 바꾸지 않는다. SURPRISE(|z| > 2.5, 예시)는 방향에 따라 다르게 다룬다.
  - **불리한 방향**(측정이 예측보다 기준에서 먼 쪽): `E_LEDGER_SURPRISE`(확인 필요). GUIDE_RELEASE에서 사유를 요구한다.
  - **유리한 방향**(위로 치우친 예측보다도 측정이 기준 쪽으로 좋음): 자료 처리 오류, 처리 뒤바뀜, 맹검 붕괴일 가능성이 가장 크다. `E_LEDGER_SURPRISE_FAVORABLE`을 달고 Python 원자료 대조 `RAW_RECHECK`(잠금 사본 대 원 CSV 해시, 부호 대응표 재해시와 DESIGN 승인 해시 대조, 작기 계획의 선반 → 처리 대응 재계산, 설정값 기록 대조)를 돌린다. 통과하면 확인 필요로 내려가고, 실패하면 **차단**이다. 사유로 풀 수 없다.
- **원장 예측은 가이드 수치에 쓰지 않는다**(6.6). 보고서 비교와 SURPRISE에만 쓴다.

### 3.6 측정·시료 계획 (선반당 12주, 예시)

| 용도 | 식물 | 시점·방법 | 값 구분과 근거 ID |
|---|---|---|---|
| 생체중 | 12주 전부 | 수확 당일, 무작위 수확 순서(`make_plan`). 관능 잎을 따기 **전에** 잰다 | MEASURED `HARV:` |
| GC-MS | 6주(`protocol.gcms_plants_per_shelf`). `make_plan`의 가장자리·안쪽 층화 무작위(시드 `d_input.seed + n`) | 측정 절차서 그대로(같은 `protocol_hash`, 잎 위치, 채취 시각, 보관). 한 작기 시료는 같은 배치, 분석 순서 무작위. 의뢰 라벨은 E 부호로 붙이기를 권장한다(분석자 맹검, 11장 #22) | MEASURED `GCMS:` |
| 관능 | GC-MS 시료의 여집합 6주(3.2). 측정 절차서와 같은 잎 위치에서 따서 선반마다 합성 시료 1개 | 4장. 수확 뒤 `max_hours_after_harvest`(24시간, 예시) 안. 보관 온도·시간은 **작물 데이터**(`SensoryProtocol.sample_prep.storage_temp_c`·`storage_max_hours`)에서 받는다. 저온에 민감한 작물(첫 대상 스위트바질 포함)은 냉장 보관에서 잎 갈변과 향 변화가 생길 수 있으므로 상온에 가까운 보관이나 수확 즉시 평가를 기본값(예시)으로 둔다 | MEASURED `MEAS:SENSORY:` |
| 비목표 성분 | GC-MS 시료 전체(매핑된 모든 성분) | 같음 | 관찰 표에만 쓴다(DERIVED) |
| 설정값 기록 | 선반마다, 3.4 #11 방법 | `setpoint_log.csv` | MEASURED `MEAS:SETPOINT:` 또는 SETPOINT(내보낸 값) |

- 관능 절차는 측정 절차서(`MeasurementProtocol`)에 넣지 않는다. 절차서 해시가 바뀌면 처리 동일성(`setting_key`, G0-4)이 깨지기 때문이다. 관능 절차는 E 입력의 `SensoryProtocol`(새)에 둔다.
- `sample_plan`(D)은 GC-MS 계획만 담는다. 관능 시료 식물 ID와 부호는 `e/e_design.json`과 `e/run<n>/sensory_key.json`에 둔다.
- 두 선반은 같은 날 같은 시각대에 수확하고, 선반 수확 순서는 무작위로 한다.

### 3.7 E 시작 게이트 (`e-gate`, 결과 `e/e_gate.json`, 감사 `E_GATE_VERIFIED`)

모두 통과해야 한다. 하나라도 실패하면 닫는다.

| # | 검사 | 비고 |
|---|---|---|
| 1 | `verify_terminal() == {"d/handoff_e.json": True}`이고 다른 종료 산출물이 없다 | [D 안정] |
| 2 | 마지막 `D_HANDOFF_SAVED` 감사 해시 == 지금 `content_hash(handoff)` | `verify_terminal`은 NEXT_ROUND 승인만 본다. `handoff()` 재실행이나 손 수정은 이 검사가 잡는다 |
| 3 | `HandoffE.model_validate` 통과(`extra="forbid"`) | [D 안정] |
| 4 | `nr = approved("NEXT_ROUND", k)`: `meta_option == "FINALIZE"`, `meta_target == finalist_id`, `review_id == validity_inputs.next_round_review_id`, `_recheck_choice(k, nr)` 통과 | |
| 5 | `stop_eval_hash == content_hash(_proposal(k).stop_eval)`, `history == _proposal(k).acceptance_history` | |
| 6 | 확정 처리 D 자격 재계산: 서로 다른 MEETS 차수 ≥ `rounds_meeting_required`, 최근 MEETS, FAILS 없음, 사전 등록 재현, SURPRISE가 없거나 확인됨 | [D 변경 가능: D 11장 #5 충족 정의] |
| 7 | `finalist_setpoints`·`control_setpoints`가 처리 등록부와 같다(`_same_setpoints`) | |
| 8 | `interpretation_chain`이 지금 유효한 INTERPRETATION v1..v(k−1) 승인 ID와 같다 | |
| 9 | TARGET v3, REQUIREMENTS, EVIDENCE_TABLE v2 유효, `evidence_db_v2_hash == _db_v2_hash()` | |
| 10 | `protocol_hash`·`duration_days`·`tank_per_shelf`가 `_d_base()`와 같고 선반이 2개다 | |
| 11 | 원장 `verify().ok`, 모든 C·D 작기에 열린 OPERATION_EVENT 없음, 잠그지 않은 작기 없음 | |
| 12 | `predictions_draft`를 다시 계산한 값과 같다(시드 고정) | [D 변경 가능] |
| 13 | 납기 조건(3.4 #15, 설계 선택지별) | |
| 14 | `d/round{k}/design.json`이 이미 있으면(CONTINUE 승인 → DESIGN 승인 → 작기 시작 전에 FINALIZE로 재결정한 경우) `_started_runs_d(k) == {}`를 확인한다. 그 설계를 `abandoned_design{design_id, run_nos}`로 `e_gate.json`에 기록한다 | E 설계는 이 파일을 덮어쓰고(순번 증가) `StageE.run_scope`는 버려진 작기 번호를 거부한다 |
| 15 | E 입력 패널 등록 인원 ≥ `panel_min`(8, 예시)이고 모든 패널원이 `screening_passed` | 등록 인원 부족은 연장으로 풀리지 않으므로 여기서 거부한다(4.2) |

- 통과하면 `e/e_gate.json`에 `handoff_hash`, 검사 항목별 결과, `abandoned_design`을 쓰고 해시를 동결한다. 그 뒤 `StageE.handoff()`와 `StageE.stop_report()`는 재실행을 거부한다. 인계 파일이 바뀌면 동결 해시와 달라지므로 E 산출물은 STALE이다.
- **STOP 변형**은 1(`{"d/stop_report.json": True}`), 2(`D_STOP_SAVED`), `decision == "STOP"`, `stop_eval_hash` 재계산 대조, 9, 11만 검사하고 보고서만 경로로 간다.

### 3.8 D 작기 체계와의 연결

| 항목 | 규칙 | 구현 |
|---|---|---|
| 차수 번호 | E 1단계 = k차수(FINALIZE를 고른 NEXT_ROUND의 버전), 연장 = k+1차수. D에서 이 차수는 열리지 않았으므로 번호가 비어 있다 | `StageD._current_round()`는 FINALIZE 뒤에도 k를 돌려준다(그대로) |
| 작기 번호 | 전역 순번이다. 값은 **지금 있는 모든 설계 파일(C, D 2..k)과 `e_gate.json`에 기록한 버려진 설계 작기의 최대값 + 1**이다. 번호가 비어도 된다 | 새 `StageE._e_run_start()`. D `_run_start(k)`는 쓰지 않는다(버려진 설계와 겹침 방지) |
| 작기 폴더 | `e/run<n>/` | 3.2의 `model_copy`(1단계), `design.e_runs(stage=2)`(연장) |
| 실행 범위 | `ERunScope(DRunScope)`(새). `design_version = round_no + 1`은 D 생성자 그대로다 | `StageE.run_scope(n)`이 E 작기면 `ERunScope`, 버려진 작기면 거부, 나머지는 `super()` |
| 작기 계획 | D `run_plan` 그대로(`PLAN-R{k}-RUN{n}`, 시드 `d_input.seed + n`, 하드 필터 재검사). `gcms_samples`가 설계 때 미리보기와 같아야 한다 | 그대로 + 대조 |
| 작기 시작 | 가상 시설 시작, `export-config`, **`import-sensory`, `import-setpoint-log`**, `import-measurements` 가운데 처음 것. 검사: DESIGN 승인, G-LEDGER(등록 시각 < 시작), 인계 동결 해시 일치, 설정값 결속, E 납기(측정 자료 등록에서는 검사하지 않음) | **1단계 작기**: `ERunScope._mark_started`가 E 검사를 한 뒤 `DRunScope._mark_started`를 부른다(D 납기 분기는 NEXT_ROUND v(k) FINALIZE에서 문제없음). **연장 작기**: D `_mark_started`는 차수 첫 작기에서 없는 NEXT_ROUND v(k+1)을 요구하므로 부르지 않는다. 같은 DESIGN·G-LEDGER·기록 부분을 `d_adapter`로 다시 구현하고 납기는 E 규칙으로 검사한다. 관능·설정값 기록 입력도 `_before_data`·`_after_data`를 거쳐 `cultivation.json`에 시작을 남긴다. 또 `StageE._run_starts`를 재정의해 `data/sensory_*.csv`와 `setpoint_log.csv`도 시작 증거로 센다 |
| 이상 사건 | n×100+i, 작기당 99건 | B 규칙 그대로 |
| 잠금 | 프로젝트 전역 순번, 작기마다 1건. 묶음에 관능·확인서·설정값 기록을 넣는다 | `ERunScope._measurements`·`_lock_bundle`·`apply_review` 재정의(4.5) |
| 원장 게이트 | 작기 시작 게이트와 해석 게이트 | `_ledger_gate`, `_round_gate(k)` 그대로 |
| 검수 주인 찾기 | OPERATION_EVENT·DATA_LOCK | D `review_owner`가 `_all_d_runs`로 E 작기를 찾는다. `StageE.run_scope`가 `ERunScope`를 돌려준다 |

### 3.9 검출력 (대략값, 가정 분산, 측정하지 않은 가설)

**가정**: 동결 분산 자유도 ν = 6. 성분·강도 ω² = 0.005, 생체중 ω² = 0.0025(D 사전값, 예시). 식물 분산은 log 강도 ψ² = 0.03, log 생체중 ψ² = 0.02(가정). σ_run² = 0.005(예시). 구간은 정확 t 분위수(ν = 6)로 계산했다: 95% 2.447, 97.1% 2.855, 99.5% 4.317.

- **강도비**(작기 안 대비, 2작기): se ≈ 0.10(log). 95% 구간 하한이 0.8 이상이려면 점추정이 약 1.02 이상이어야 한다. 대조군보다 강도가 낮지 않아야 MEETS가 된다는 뜻이다. 99.5%이면 문턱이 약 1.23이다.
- **생체중**(절대 수준, 작기 분산 포함): se ≈ 0.068(log). 95%에서 하한이 40 g(예시) 이상이려면 점추정이 약 47 g 이상이어야 한다. 99.5%이면 약 53.6 g이다.

| 참값(가정) | 2작기 95% (`FIXED_2`) | 4작기 95% | `SEQ_POCOCK` 1단계 97.1% | `SEQ_POCOCK` 2단계(4작기) 97.1% | `SEQ_OBF` 1단계 99.5% |
|---|---|---|---|---|---|
| 강도비 1.0 | P(MEETS) ≈ 0.41 | ≈ 0.76 | ≈ 0.27 | ≈ 0.62 | ≈ 0.02 |
| 강도비 1.1 | ≈ 0.77 | ≈ 0.98 | ≈ 0.63 | ≈ 0.95 | ≈ 0.13 |
| 강도비 1.2 | ≈ 0.95 | ≈ 1.00 | ≈ 0.88 | ≈ 1.00 | ≈ 0.40 |
| 생체중 45 g | ≈ 0.24 | ≈ 0.51 | ≈ 0.13 | ≈ 0.35 | < 0.01 |
| 생체중 50 g | ≈ 0.80 | ≈ 0.99 | ≈ 0.67 | ≈ 0.96 | ≈ 0.15 |
| 생체중 55 g | — | — | ≈ 0.97 | ≈ 1.00 | ≈ 0.65 |

- 세 계측 지표와 관능 관문이 모두 통과해야 하므로 대략 곱이다. 참으로 여유 있게 충족하는 처리도 1단계 확인 확률이 절반을 밑돌 수 있다.
- **`SEQ_OBF` 1단계는 사실상 확정할 수 없다.** 넉넉한 참값(강도비 1.2, 생체중 55 g)에서도 계측 두 지표만으로 0.40 × 0.65 ≈ 0.26이고, 관능 관문(아래)과 향 거리까지 곱하면 약 0.07 이하다. 그래서 `SEQ_OBF`는 늘 연장되는 약 270일 설계이고 잠정 권장값에서 뺐다(3.1).
- **거짓 확정 상한**: 교집합-합집합 판정이라, 지표 하나가 참으로 경계에 있으면 거짓 MEETS율은 그 지표의 한쪽 수준(예시 2.5%) 이하다. **단, 분산이 맞을 때만이다.** 동결 분산이 참의 1/2이면 약 4%, 1/3이면 약 8%로 오른다(정규 근사, 가정). 연장 뒤 분산 진단(F 검정, F₀.₉₉(2, 6) ≈ 10.9)도 참 분산이 동결값의 2배·3배일 때 검출 확률이 약 0.045·0.092뿐이다. 그래서 부풀린 분산 민감도(`VARIANCE_STRESS`)를 늘 계산한다(5.2). 이것을 차단으로 두면 검출력이 크게 떨어진다(분산 2배에서 `FIXED_2` 강도비 1.2의 P(MEETS) 약 0.95 → 0.72, 생체중 50 g 약 0.80 → 0.43, 대략값). 그래서 차단 여부는 11장 #28★에서 묻는다.
- **관능 비열등 통과 확률**(패널원 차이 sd 1점, 참 차이 0, 여유 1점, 비중심 t 정확 계산, 품질과 이취가 독립이라고 보고 둘 다 통과, 작기별 일관성 조건은 넣지 않았으므로 실제는 더 낮다):

| 패널 인원 | 95%(관문 기본) 품질 단독 / 품질×이취 | 97.1% 품질×이취 | 99.5% 품질×이취 |
|---|---|---|---|
| 5명 | 0.40 / 0.16 | 0.08 | < 0.01 |
| 8명 | 0.68 / 0.46 | 0.32 | 0.06 |
| 12명 | 0.88 / 0.78 | 0.66 | 0.27 |
| 14명 | 0.93 / 0.87 | — | — |
| 16명 | 0.96 / 0.93 | 0.87 | 0.56 |

  관능 관문은 안전 관문이고 거짓 확정 상한은 계측이 맡으므로, 관능 구간 수준은 단계와 상관없이 95%로 고정한다(잠정, 11장 #2★). 단계 수준을 쓰면 위 표처럼 통과 확률이 크게 떨어진다.
- **삼점 검사**(정보용): 권장 14명 × 2세트 × 2작기 = 56회를 독립 시행으로 보면 26회 이상이 유의하고(한쪽 0.05) 구별자 비율 0.3에서 검출력 약 0.88이다. 그러나 같은 패널원의 반복은 독립이 아니므로(가반복) 이 값은 상한이다. 주 검정은 작기별 패널원 첫 세트 이항 검정(작기당 14회, 9회 이상, 검출력 약 0.29)과 두 작기 첫 세트 합동(28회, 15회 이상, 약 0.57)으로 하고, 모든 세트 합동은 베타이항(과산포 보정)으로 계산한다.
- **결론**: 위 값은 가정이다. **DESIGN 승인 전에 `tools/oc_stage_e.py`로 실제 동결 분산을 넣어 다시 재고 검수지에 보인다.** D 추정 처리를 정답으로 둘 때와 D 추정과 대조군의 중간을 정답으로 둘 때(승자의 저주를 반영한 비관 정답)의 P(E_CONFIRMED)가 0.5(예시) 미만이면 `LOW_POWER` 경고를 단다. 참 불충족 변형의 거짓 확정율이 10장 운영 특성 목표(점추정 ≤ 0.025이고 Wilson 상한 ≤ 0.05, 예시)를 넘으면 기본 설계를 바꾼다.

---

## 4. 관능평가

### 4.1 무엇을 묻는가

예시 목표는 성분 사양(`COMPONENT_SPEC`)이라 **실물 기준 시료가 없다.** 그래서 명세의 "목표 유사도 0~10"(`ASM:sensory_scale`)을 그대로 쓰면 무엇과 비교하는지가 비어 있다. 또 차이 검정에서 "차이를 못 찾음"은 "같음"의 증거가 아니다(R14). 질문을 다섯으로 나누고, 관문으로 쓰는 것은 Q1뿐이다.

| # | 질문 | 방법 | 역할 |
|---|---|---|---|
| Q1 | 확정 처리의 향 품질이 관행 조건보다 **떨어지지 않는가**, 이취가 늘지 않는가 | 0~10 척도의 "전반 향 품질·전형성"(`quality_attribute_id`)과 "이취 강도"(`off_odor_attribute_id`, 이취 있음/없음 포함)의 **비열등** 판정 | **관문(합격 조건)** |
| Q2 | 연구원이 쓴 **목표 향 기술서**와 얼마나 맞는가 | `TARGET_FIT` 0~10(기술서: 기술어, 목표 강도, 근거 ID. 데이터로 둔다) | 정보. 목표 근접에 대한 유일한 관능 신호다. CFM 적합도와 대조군 대비 차이를 보고한다 |
| Q3 | 패널이 두 처리의 차이를 **지각하는가** | 삼점 검사 | 정보. 유의하면 "지각할 수 있는 차이 있음", 아니면 "차이 미확인(같다는 뜻이 아님)" |
| Q4 | 어느 향 특성이 어느 쪽으로 바뀌었는가 | 속성 강도 평가. 속성 목록과 속성별 연결 성분 ID(`linked_compound_ids`)는 작물 데이터 | 정보. GC-MS 변화 방향과 어긋나는지 본다(명세 F5) |
| Q5 | 목표 기준 시료와 얼마나 비슷한가 | 0~10 유사도 | `REFERENCE_SAMPLE` 목표일 때만. 지금은 D G0-6이 이 경로를 막으므로 `NOT_APPLICABLE`이다 |

- 가이드와 보고서에서 관능 결과의 뜻은 **"관행 조건 대비 향 품질 저하·이취 증가가 없었다(예시 기준, 패널 판단)"**로 제한한다. "목표 향에 가깝다는 관능 확인"은 Q5가 생기기 전까지 쓸 수 없다. 렌더러가 이 문장 틀만 허용한다(T61).
- 관능은 **늘 실시하고 늘 관문으로 쓴다.** 끄는 선택지(`sensory.required=false`)는 두지 않는다(명세 P3 "생략 불가", 단계안 16번). 목적 양식의 `sensory_required`는 바꾸지 않는다. 이 차이는 13.2에 기록한다.

### 4.2 패널 ★

- **인원**: 명세 예시는 훈련 패널 5명이다. 그러나 5명이면 품질×이취 결합 통과 확률이 약 0.16이라서 참으로 같아도 대부분 BORDERLINE이다(3.9). **잠정 권장값은 14명(예시, 95% 결합 약 0.87)**이다. 운영 특성 결과를 보고 사용자에게 묻는다(11장 #3★).
- **문턱(서로 겹치지 않게 나눈다)**:
  - 등록 인원 < `panel_min`(8, 예시): E 입력을 `e-gate`·`e-design`에서 거부한다(연장으로 풀리지 않으므로). 명세 예시 5명 패널을 쓰려면 E 입력의 `panel_min`을 낮춰 DESIGN 승인으로 확정해야 한다.
  - `panel_min` ≤ 등록 인원 < `panel_recommended`(14, 예시): `PANEL_SMALL`(확인 필요) 플래그.
  - 출석 부족: 어느 작기 세션 출석이 등록 인원의 `min_present_share`(80%, 예시) 미만이거나 CFM을 평가한 패널원이 `panel_min` 미만이면 `HOLD_PANEL`이다. 출석 문제라 연장으로 풀릴 수 있다.
- **선발과 훈련(예시)**: 속성별 기준 물질로 훈련한다(목록은 작물 데이터, 성분은 `{{c:ID}}`). 선발 삼점 검사 3회 가운데 2회 이상 정답, 반복 제시 점수의 상관 0.6 이상을 통과해야 한다. 통과 기록은 E 입력 패널 등록의 `screening_passed`에 넣는다. 훈련 절차 자체는 시스템 밖 연구실 절차이고, 훈련 기록 문서 ID만 둔다.
- **같은 패널**: 모든 E 작기에 같은 패널을 쓴다. 패널원 교체는 E 입력 수정, 곧 DESIGN 재승인으로만 한다. 작기를 시작한 뒤에는 바꿀 수 없다. 어떤 작기에 빠진 패널원은 그 작기만 빼고 계산한다.
- **개인정보**: 저장소와 프로젝트 폴더에는 가명 부호(`P01`~`P99`)만 둔다. 이름, 연락처, 건강 정보는 시스템에 넣지 않는다. 관능 스키마에 이름 필드를 두지 않는다. 동의서는 시스템 밖 연구실 절차이고 동의 절차 문서 ID만 둔다.

### 4.3 맹검과 무작위화

1. **부호**: Python이 작기·시료마다 서로 다른 3자리 무작위 부호를 **운영체제 난수(`secrets`)**로 만든다. 공개 시드(`d_input.seed`는 프로젝트 파일에 있어 누구나 대응표를 다시 계산할 수 있다)에서 끌어내지 않는다. 제시 순서와 삼점 세트 배열의 무작위 선택도 같다. 재현성은 대응표 파일 자체와 그 해시로 보장한다. 부호는 처리, 선반, 작기 정보를 담지 않는다. 대응표 `e/run<n>/sensory_key.json`(부호 → 선반·칸, 삼점 세트 구성, 패널원별 제시 순서)은 시료 준비자 전용이고, DESIGN 검수 대상에는 **해시만** 넣는다. 만들 때 감사 `E_SENSORY_CODES_ISSUED`에 해시를 남긴다. 맹검이 필요 없는 무작위화(선반 배치, 식물 배정)는 지금처럼 시드를 쓴다. 시험에서는 난수 생성기를 주입한다.
2. **준비자 분리**: 시료 준비자 부호와 패널원 부호는 달라야 한다. 패널 진행자도 준비자와 다른 사람을 권장한다.
3. **제시 순서**: 평정 시험은 패널원별 Williams 균형 방진, 삼점 검사는 6가지 배열(AAB, ABA, BAA, BBA, BAB, ABB)의 균형 무작위 배분이다. 두 작기에 걸쳐 각 순서가 같은 횟수가 되도록 한다. 같은 양, 같은 용기, 같은 온도로 내고 색 가림 조명을 권장한다(예시).
4. **패널 용지**: `sensory-sheet --run N`이 `e/run<n>/sensory_sheet.csv`를 만든다. 패널원, 세트, 부호, 제시 위치만 담고 처리는 담지 않는다.
5. **입력 순서 강제**:
   - 관능 점수는 부호 상태로 `import-sensory`로 입력한다. 이 입력은 작기 시작 검사(G-LEDGER 등)를 거치고 작기 시작으로 센다(3.8). 감사 `E_SENSORY_IMPORTED`에 해시를 남긴다.
   - **그 작기의 `import-measurements`(생체중·GC-MS)는 관능 입력 뒤에만 받는다.** GC-MS 결과를 보고 관능 점수를 고치는 것을 막는다.
   - 부호 결합(처리 이름 드러내기)은 그 작기의 DATA_LOCK 승인 뒤 `e-analyze`에서만 한다. 감사 `E_SENSORY_UNBLINDED`. 이 감사 뒤에는 재잠금과 제외 규칙이 엄격해진다(9.4).
6. **재입력**: 측정 자료 입력 뒤 관능을 다시 입력하려면 `--force`와 사유가 필요하다. 이때 원래 점수와 고친 점수 양쪽으로 관문을 판정하고, 결과가 다르면 `HOLD_SENSORY_REIMPORT`다.
7. **맹검 확인서**: 세션마다 `sensory_session.csv`에 준비자 부호, 진행자 부호, `blind_ok`, 이탈 기록, 수확 시각, 평가 시각, 보관 온도를 적는다. 잠금 묶음은 `attestation.status`(PRESENT/MISSING)를 따로 둔다. 판정 순서:
   - 관능 행과 확인서가 모두 없으면 `HOLD_SENSORY_MISSING`이다. 관능을 입력하지 않은 작기를 잠그려면 그 사유를 담은 승인된 OPERATION_EVENT가 있어야 한다. 없으면 잠금 검수지 생성을 거부한다(관능 자료를 일부러 내지 않고 연장 경로로 가는 길을 막는다).
   - 관능 행이 있는데 확인서가 없거나(입력 뒤 파일이 사라진 경우 포함), `blind_ok = false`이거나, 평가 시각이 수확 뒤 `max_hours_after_harvest`(24시간, 예시)를 넘으면 `HOLD_BLIND`다. **이 보류는 연구원 확인으로 풀리지 않는다.**
   - 기록된 보관 온도·시간이 `sample_prep.storage_temp_c`·`storage_max_hours`(작물 데이터) 범위를 벗어나면 `HOLD_SENSORY_HANDLING`이다(관능 점수가 재배 조건이 아니라 보관 조건을 반영할 수 있다).

### 4.4 척도와 속성 (예시)

| 속성 | 척도 | 역할 |
|---|---|---|
| 전반 향 품질·전형성(`quality_attribute_id`) | 0~10 비구조 선척도(양 끝 표현은 데이터) | 관문 |
| 이취 강도(`off_odor_attribute_id`) + 이취 있음/없음 | 0~10, 0/1 | 관문 |
| `TARGET_FIT`(기술서 적합도) | 0~10, 0.5 단계 | 정보 |
| 향 특성 속성 3~6개(작물 데이터) | 0~10 강도 | 정보(F5 대조) |
| 삼점 검사 | 강제 선택 | 정보 |

- 평정 시험은 세션마다 시료당 반복 2회 제시, 삼점 검사는 패널원당 2세트다(예시).
- 척도, 비열등 여유(1.0점), 이취 여유(1.0점)는 ASSUMED(`ASM:sensory_scale`, 확인 필요) 예시값이다.

### 4.5 자료 형식, 입력 경로, 잠금

| 파일(`e/run<n>/data/`) | 열(정해진 열만 받는다. 추가 열이 있으면 거부) |
|---|---|
| `sensory_scores.csv` | session_id, run_no, panelist_code, sample_code, replicate, presentation_order, attribute_id, value, off_odor_present, evaluated_at |
| `sensory_triangle.csv` | session_id, run_no, panelist_code, set_id, code_a, code_b, code_c, chosen_odd_code, presentation_order |
| `sensory_session.csv` | session_id, run_no, preparer_code, leader_code, blind_ok, deviations, harvest_at, evaluated_at, storage_temp_c |
| `setpoint_log.csv` | run_no, shelf_id, variable, recorded_value, method(READBACK/MANUAL_RECORD), recorded_at, recorder_code |

- **도메인**: `SensoryScoreRow`, `TriangleRow`, `SessionAttestation`, `SetpointRecordRow`(새, `extra="forbid"`). `panelist_code`는 `^P\d{2}$`, `sample_code`는 `^\d{3}$`이다.
- **입력**: `import-sensory --run N --scores F --triangle F --session F [--force --reason R]`, 설정값 기록은 `import-setpoint-log --run N --file F`(새, `ERunScope`). 두 명령 모두 작기 시작 검사를 거친다(3.8). 등록 전에 거부하는 것(B 7번 원칙, 실패하면 기존 파일을 그대로 둠):
  - 중복 행, 같은 (패널원, 부호, 반복, 속성)의 두 번 입력
  - 범위 밖 값, 척도 단계 위반, 숫자 칸의 불리언·문자열
  - 대응표에 없는 부호, 그 작기 부호가 아닌 것, 세트에 없는 선택 부호
  - 미등록 패널원, 가명 형식이 아닌 것
  - 세션 확인서 파일이 없거나, 점수 행의 `session_id`에 맞는 확인서 행이 없는 것
- 해석 승인 뒤 재등록에는 `_RelockMixin._relock_policy`(force, 사유, `D_FORCE_RELOCK`, action `IMPORT_SENSORY`)를 적용한다. 등록하면 `data/lock_edits.json`의 `revision`을 1 올려 이전 잠금을 무효로 만든다.
- **잠금 묶음**: `ERunScope`만 아래를 재정의한다. B·C·D 잠금 형식과 승인 해시는 바이트 단위로 그대로다.
  - `_measurements()`: (h, g, edits)에 s(관능 원점수와 삼점), a(맹검 확인서), p(설정값 기록)를 더한다.
  - `_lock_bundle()`: `super()` 결과에 `sensory{rows_hash, expected, got, status: COMPLETE|INCOMPLETE|MISSING, key_hash}`, `attestation{hash, status: PRESENT|MISSING}`, `setpoint_log{hash, status}`를 더한다. `data_hash = content_hash({"h","g","s","a","p"})`다.
  - 잠금 때 대응표를 다시 해시해 DESIGN 승인 해시와 같은지 확인한다(봉인).
  - `apply_review(DATA_LOCK)`: 잠금 사본 `rows`에 s·a·p를 넣는다. B `_snapshot`의 `content_hash(rows) == data_hash` 검사는 그대로 성립한다. D `_unit_rows_raw`는 `rows["h"]`·`rows["g"]`만 읽으므로 영향이 없다.
  - 관능이 MISSING인 잠금은 승인된 OPERATION_EVENT가 있을 때만 검수지를 만든다(4.3 #7). 그러면 관능은 `HOLD_SENSORY_MISSING`이다.
- **값 구분**: 원점수는 MEASURED이고 근거 ID는 `MEAS:SENSORY:LOCK-{v:06d}@v{v}:{run}:{session}`이다(기존 `MEAS:` 접두어, `Quantity` 규칙 변경 없음). 패널 평균과 차이는 DERIVED(`DRV:SENSORY-R{k}:{속성}`), 척도와 여유는 ASSUMED(`ASM:`)다.
- **가상 시설**: `virtual_farm.run --sensory`가 같은 CSV를 만들어 같은 명령으로 넣는다(10장).

### 4.6 통계 (결정론, `herb_ai/stage_e/sensory.py`, 새)

- **구간 수준**: 관능 관문 구간은 단계와 상관없이 **95%로 고정**한다(잠정, 11장 #2★). 안전 관문이고 거짓 확정 상한은 계측 판정의 단계 수준이 맡는다.
- **속성별 처리 차이(관문 속성)**: 속성 a마다 패널원 p의 차이 d_p = 평균(작기·반복){x(p, CFM) − x(p, CTL)}. Δ̂ = 평균 d_p, se = sd(d_p)/√P, 구간 = Δ̂ ± t(P − 1)·se. t 분위수는 `stats.t_quantile_exact`를 쓴다.
- **작기별 일관성**: 작기마다 패널 평균 차이 Δ̂_r을 따로 낸다.
- **`TARGET_FIT`**: CFM 적합도 평균과 구간, 대조군 대비 차이(정보).
- **삼점 검사**: 정확 이항 한쪽 꼬리확률(귀무 1/3)을 작기별 패널원 첫 세트로 계산하고, 두 작기 첫 세트 합동도 낸다. 모든 세트 합동은 베타이항(과산포 보정)으로 낸다. 반복 시행을 독립으로 보지 않는다는 고정 문장을 보고서에 남긴다.
- **이취**: 이취 강도 차이 구간과 처리별 이취 있음 비율.
- **연장 뒤**: 1·2단계 작기를 모두 넣어 같은 방식으로 다시 계산한다(수준은 95% 그대로).
- **숫자 표**: E 숫자 표(5.3)에 `N:R{k}:{TRT}:sq_diff`·`sq_diff_lo`·`sq_diff_hi`·`so_diff`·`so_diff_hi`·`sfit`·`sfit_lo`·`sfit_hi`·`soff_share`·`stri_correct`·`stri_n`을 더한다. 표시 자릿수는 1(예시)이고 구간 끝값은 바깥쪽으로 반올림한다(STAT-06).
- **한계(문서에 고정 문장으로 들어감)**:
  - 이 구간은 **이 패널이 이 시료들에서 지각한 차이**에 대한 것이다.
  - 처리 반복은 선반×작기 2개(연장 4개)뿐이라 재배 단위 간 변동은 관능 구간에 들어가지 않는다. 늘 `SENSORY_PANEL_ONLY_INTERVAL` 표시를 단다.
  - 그래서 관능 관문은 "처리 수준 동등성 증명"이 아니라 "**분명한 품질 저하·이취를 걸러 내는 안전 관문**"이다. 작기별 일관성 조건이 일부를 보완한다.

### 4.7 관능 관문 판정 (Python, 사전 등록, 예시값, 95% 구간)

| 결과 | 조건(순서대로) |
|---|---|
| **HELD** | `HOLD_SENSORY_MISSING`, `HOLD_PANEL`, `HOLD_BLIND`, `HOLD_SENSORY_REIMPORT`, `HOLD_SENSORY_HANDLING` 가운데 하나, 또는 잠금 무효 |
| **FAIL** | 품질 차이 구간 상한 < −1.0, 또는 이취 차이 구간 하한 > 1.0(구간 전체가 불리한 쪽) |
| **PASS** | 품질 차이 구간 하한 ≥ −1.0이고, 모든 작기의 Δ̂_r ≥ −1.0이고, 이취 차이 구간 상한 ≤ 1.0 |
| **BORDERLINE** | 그 밖 |

**지표 불일치 `SENSORY_METRIC_MISMATCH`**(명세 F5, 확인 필요 플래그):

- 연결 성분의 GC-MS 대비 구간이 0을 제외해 한쪽으로 움직였는데, 그 속성의 관능 차이 구간이 0을 제외하면서 **반대 방향**이면 단다.
- 향 거리 MEETS인데 품질 차이 점추정이 −0.5(예시) 아래여도 단다.
- 이 플래그는 관문 결과를 바꾸지 않는다. 관문이 PASS여도 플래그가 있으면 GUIDE_RELEASE에서 사유가 필요하고, 한계 절에 자동으로 들어간다. 보고서에 핵심 성분·가중치 재검토(새 프로젝트, A 단계) 권고를 넣는다.
- 향 거리 MEETS인데 관능 FAIL이면 `METRIC_REVIEW` 플래그를 단다. 종합 결과는 관능 FAIL로 이미 확인 안 됨이다.

### 4.8 가상 시설에서의 모의

10장에 적는다. 가상 패널은 처리 이름을 보지 않고 시료 조성만 보고 점수를 만든다. 숨은 냄새 기여 가중은 목표 정의 가중과 일부러 다르게 둔다(명세 9.9 취지). 모든 계수는 가정값이고, 가상 관능 결과에는 "가상 관능(가정값)" 표시가 붙는다.

---

## 5. 합격 판정 (17번, Python)

### 5.1 기준 (목적 양식 `AcceptanceCriteria`와 E 입력, 모두 예시)

| 기준 | 값(예시 양식) | 계산(E 자료만, 동결 분산) | 출처 |
|---|---|---|---|
| 향 거리 | `aroma_distance_max` 0.5 | 처리별 성분 최소제곱 평균 조성과 목표의 Aitchison 거리. 몬테카를로 구간(상한은 백분위, 하한은 기본 붓스트랩 하한)이고 수준은 그 단계 수준 | `acceptance.aitchison`, `analysis.distance_interval`(어댑터) |
| 생체중 | `yield_min_g_per_plant` 40 g | 처리 최소제곱 평균(교차라 선반 효과 상쇄). 분산 = 평균 분산 + σ_run²/J, t(min(ν_ω, ν_run)) | |
| 강도비 | `intensity_min_ratio` 0.8 | **같은 작기 E 대조군 대비** log 대비의 작기 평균(`SAME_ROUND_CONTROL`), t(ν_ω). 대조군은 정의상 1(`control_intensity()`) | D 11장 #8 |
| 관능 | 4.7 | 관문(95%) | E 입력 |

- 예시 양식은 d_floor ≈ 1.99 > 0.5라 MEETS가 구조적으로 불가능하다(D 11장 #1). E 종단 시험은 D 시험의 도달 가능 양식 `REACHABLE_FORM`에 관능 절차를 더해 쓴다(11장 선행★).

### 5.2 판정 구간, 보류, 민감도, 플래그

**계산 위치(심사 충돌 해소)**: 판정 계산은 새 `herb_ai/stage_e/judge.py`가 한다. 이유는 `analysis.analyze_round`가 **여러 차수(k, k+1)를 합친 E 4단위 판정**을 받지 않고(설계 차수와 다른 작기면 ValueError), E 보류 사유를 세 갈래로 나눠 다루지 않기 때문이다. 단계 수준 자체는 `d_input.model_copy(update={"acceptance_ci": …, "acceptance_draws": …})`로 넘길 수 있으므로 1단계만이라면 `analyze_round`로도 만들 수 있다. 그러나 1·2단계 판정 규칙을 한 곳에 두려고 `judge.py`로 통일하고, 대신 D 규칙과 어긋나지 않도록 다음을 지킨다.

- 구간의 부품은 D에서 가져온다: `stats.unit_summaries`, `stats.round_fit`, `analysis.distance_interval`, `stats.t_quantile_exact`, `acceptance.aitchison`. D 내부 호출은 `stage_e/d_adapter.py`(새)에 모은다 **[D 변경 가능]**.
- `judge.e_intervals`는 몬테카를로 뽑기 수와 난수 생성기를 인자로 받는다. 단계 수준 판정에는 E 설계 해시에서 만든 시드와 `mc_draws_stage1`(20,000회, 예시)을 쓰고, **D 호환 모드**에서는 D `_seed(d_input, round_no, seed_key, 1, idx, part)`와 `d_input.acceptance_draws`(2,000)를 넘긴다.
- 판정 함수는 `acceptance.acceptance_status(distance, fresh_weight, intensity_ratio, criteria, hold)`를 **그대로** 부른다 **[D 안정]**. `hold`에는 **계측 보류만** 넘긴다: `acceptance.hold_reason(units_valid, shelves, n_gcms, n_planned, min_share, min_n, lock_valid=...)`의 결과와 `HOLD_CONTROL`(대조군 단위 결손)을 " / "로 이은 문자열이다. `acceptance_status` 안에서는 계측 hold가 FAILS보다 앞선다(HELD → FAILS → MEETS → BORDERLINE).
- 설정값 보류(`HOLD_SETPOINT_RECORD`)와 관능 보류는 `acceptance_status`에 넘기지 않고 각각 `EArmResult.setpoint_hold`, `SensoryResult.hold_reason`에 둔다. 종합(5.4)에서 처리한다.
- **회귀 시험(필수, T22)**: `FIXED_2` 1단계(95%)에서 같은 입력에 대해 `judge.py` 결과를 D `analysis.analyze_round`와 대조한다. 강도비·생체중 구간과 상태는 정확히 같아야 하고, 향 거리 구간은 D 호환 모드(같은 뽑기 수, 같은 시드 경로)에서 같아야 한다. D와 E의 판정 규칙이 갈라지는 것을 막는다.
- D 형식 보고서 `d/round{k}/report.json`도 `analysis.analyze_round`로 만든다(95%, D INTERPRETATION 산출물 호환). `SEQ_*` 1단계에서는 이 보고서가 "D 형식 참고(95%)"이고, **판정은 `e/verdict_<s>.json`(단계 수준)만 쓴다.** 렌더러와 판정 기록은 `verdict`만 읽는다.
- **연장 판정의 수준**: 2단계 수준은 사전 등록한 α 소비 함수에 3.4 #17 규칙을 적용한 실제 정보 비율을 넣어 `sequential.stage_level`이 계산한다.

**민감도와 진단**

| 이름 | 규칙(예시) | 결과 |
|---|---|---|
| 분산 부풀림 `VARIANCE_STRESS` | 모든 단계에서 ω²·σ_run²를 2배(예시)로 부풀려 다시 판정한다 | MEETS가 바뀌면 `VARIANCE_STRESS_FLIP`(잠정: 확인 필요. 차단으로 둘지는 11장 #28★) |
| 분산 진단 `VARIANCE_CHECK` | E 잔차로 r = s²_E / ω̂²_동결을 계산한다. 1단계는 잔차 자유도가 0이라 `NOT_AVAILABLE`이다. 연장 뒤(자유도 약 2)에만 계산한다. r이 F(0.99; df_E, ν)를 넘으면 ω²에 r을 곱해 다시 판정한다. 검출력은 낮다(3.9) | 확인 필요 플래그 `VARIANCE_INFLATED`. **결론이 MEETS에서 바뀌면 `SENSITIVITY_FLIP`(차단)** |
| 등록 밖 제외 | `POST_HOC` 제외(맹검 해제 뒤 새로 더한 제외 포함)가 있으면 넣은 판정과 뺀 판정을 둘 다 한다 | 둘 다 MEETS가 아니면 `SENSITIVITY_FLIP` |
| 관능 재입력 | 원래 점수와 고친 점수 양쪽 관문 | 다르면 `HOLD_SENSORY_REIMPORT` |

검정력이 낮다는 점(1단계 진단 불가, 연장 뒤 자유도 약 2)은 13.1에 적는다.

**정보·확인 플래그**(판정을 바꾸지 않음)

| 플래그 | 언제(예시) | 확인 |
|---|---|---|
| `CONTROL_DRIFT` | E 대조군의 생체중·log 강도 최소제곱 평균이 C·D 대조군 합동 추정의 99% 예측 구간(σ_run 포함) 밖 | 필요 |
| `REFERENCE_SENSITIVE` | 과거 대조군 합동값 기준 강도비로는 MEETS가 아님 | 필요 |
| `D_E_INCONSISTENT` | E 점추정이 D 2차 추정(`validity_inputs.pooled_desirability`의 지표값)에서 낸 새 작기 95% 예측 구간 밖 | 필요 |
| `NONTARGET_SHIFT` | 비목표 성분 상대 함량 변화 > ±50%이고 구간이 0을 제외 | 필요 |
| `DISTANCE_DOMINANCE` | E 대조군 거리에서 LOD_BOUND 성분 비중 > 0.5(`acceptance.distance_dominance`) | 필요 |
| `E_LEDGER_SURPRISE` | 원장 채점 SURPRISE(불리한 방향, 또는 유리한 방향이고 `RAW_RECHECK` 통과) | 필요 |
| `E_LEDGER_SURPRISE_FAVORABLE` | 유리한 방향 SURPRISE이고 `RAW_RECHECK` 실패(3.5) | **차단** |
| `PREDICTION_FALLBACK` | 대체 예측을 썼음 | 필요 |
| `SENSORY_METRIC_MISMATCH`, `METRIC_REVIEW` | 4.7 | 필요 |
| `PANEL_SMALL`, `LOW_POWER` | 4.2, 3.9 | 필요 |
| `VARIANCE_STRESS_FLIP` | 위 표 | 필요(잠정) |
| `E_OPERATION_EVENT` | E 작기에 승인된 이상 사건이 있음 | 필요 |
| `SENSORY_PANEL_ONLY_INTERVAL` | 늘 | 표시만 |

**관행 대비 비교(정보)**: 지표별 lnRR과 구간(`EFF-E:R{k}:{TRT}:{결과}`)과 비교 판정 `cmp.{지표}`(BETTER/WORSE/UNDETERMINED)를 낸다. 이 결과는 문서에서 "개선·향상" 같은 비교 표현을 허용할지 정할 때만 쓴다(7.6).

### 5.3 E 판정 산출물 `e/verdict_<s>.json`(`EVerdict`, 새)

- 처리 칸마다 `EArmResult`(단위 수, 선반, GC-MS 수, 세 구간, `acceptance`, `acceptance_trace`, 계측 `hold_reason`, `setpoint_hold`, 민감도 결과)를 담는다.
- `SensoryResult`, 플래그 목록(`EFlag{code, blocking, ack_required, detail}`), 원장 채점(방향과 `RAW_RECHECK` 결과 포함), 결과 분류(5.4), 허용 경로(5.5), 숫자 표(`N:R{k}:{TRT}:{지표}`, 관능 포함), `variance_used_hash`, `level`과 정보 비율, `data_lock_ids`, `is_example`.
- 숫자 표 ID는 D 체계(`N:R{k}:…`)를 그대로 쓴다. 그래서 `grounding.check_round_judgments`의 숫자 대조와 ID 마스킹(`_D_ID_TOKEN`)을 그대로 쓸 수 있다. 연장 판정은 `N:R{k+1}:…`이다.
- `e-analyze`를 다시 돌리면(재잠금 뒤, INTERPRETATION 거부 뒤) 이전 판정을 덮어쓰지 않고 `e/verdict_history/verdict_<s>_r<n>.json`으로 옮겨 쌓는다. GUIDE_RELEASE 검수지는 판정 이력(판 번호와 해시)을 보인다.

### 5.4 종합 판정과 "확정"의 뜻

**종합표**(`stage_e/verdict.py` `combine`, 새, 결정론). **종합 단계에서는** 판정할 수 있는 FAILS가 HELD보다 앞선다(`acceptance_status` 안에서는 계측 hold가 FAILS보다 앞선다. 계측 표의 HELD는 그 결과다).

| 계측(CFM) \ 관능 | PASS | BORDERLINE | FAIL | HELD |
|---|---|---|---|---|
| MEETS | **CONFIRMED 후보** | BORDERLINE | FAILS | HELD |
| BORDERLINE | BORDERLINE | BORDERLINE | FAILS | HELD |
| FAILS | FAILS | FAILS | FAILS | FAILS |
| HELD | HELD | HELD | FAILS | HELD |

- 설정값 보류(`HOLD_SETPOINT_RECORD`)가 있으면 표 결과가 FAILS면 FAILS 그대로, 그 밖이면 HELD로 바꾼다. 그래서 계측 구간 전체가 기준 밖인 처리가 설정값 기록 하나 때문에 연장 경로로 가지 않는다.

**`E_CONFIRMED`의 정의.** 아래가 모두 참이어야 한다. 판정할 때와 `build_guide` 시작 때와 GUIDE_RELEASE 검수지를 만들 때 **다시 계산한다.**

1. **D 확정 조건**: 시작 게이트(3.7)가 NEXT_ROUND v(k) FINALIZE와 `_recheck_choice`, D 자격을 다시 확인했고 지금도 유효하다 **[D 변경 가능: D 11장 #5]**.
2. **계측**: E 작기 자료만으로 그 단계 수준에서 `R{k}-CFM`의 `acceptance_status`가 MEETS다.
3. **민감도**: 해당하는 사전 등록 민감도 판정이 모두 MEETS 또는 PASS다(`VARIANCE_STRESS`는 11장 #28★ 결정에 따라 포함 여부가 정해진다).
4. **대조군**: `R{k}-CTL`이 HELD가 아니다(강도비 기준점).
5. **관능**: 관문 PASS다. 그래서 명세 B12의 `sensory_confirmed = True`가 확정 규칙상 늘 성립한다.
6. **차단 플래그 0**: `HOLD_*` 전부(계측·설정값·관능), `SENSITIVITY_FLIP`, `E_LEDGER_SURPRISE_FAVORABLE`, `CHAIN_INVALID`.
7. **설정값 결속**: `stage_setpoints_hash`가 E 설계와 모든 E 작기 계획의 확정 처리 선반 설정값과 같다.

확인 필요 플래그는 확정 여부를 바꾸지 않는다. 대신 GUIDE_RELEASE 검수지의 `flag_acks`에 사유가 모두 있어야 승인된다.

**D 이력과 E 결과의 결합**

| 층 | 쓰임 | 판정에 섞는가 |
|---|---|---|
| D 이력(`HandoffE.history`, 동결) | 진입 조건(게이트 #6), 보고서 정보 | **섞지 않는다** |
| C·D 잠금 단위 | 분산 동결, `CONTROL_DRIFT` 기준 | 분산만 쓴다 |
| E 작기 단위 | 판정과 가이드 수치 | 이것만으로 판정한다 |
| D·E 합동 최소제곱 평균 | 보고서 2차 추정(정보) | 섞지 않는다 |

- E 결과는 D 판정 이력(`AcceptanceEntry`)에 **넣지 않는다.** `role` enum에 E가 없고, `acceptance_entries`가 확인 대상을 `preregistered=True`로 기록해 D 충족 집계가 바뀌기 때문이다.
- 가이드의 확인 기록은 D 충족 차수(`validity_inputs.meet_rounds`)와 E 확인(작기 번호, 단계)을 따로 적는다. 예: "D 2개 차수 충족, E 독립 확인 충족".
- 명세의 FINALIZE 조건 `p_feasible ≥ 0.8`은 판정에 쓰지 않고 보고만 한다(D 13.2 #8).

### 5.5 결과별 다음 경로와 승인 (E DESIGN에 사전 등록)

다음 경로는 **Python 결정표가 정한다.** INTERPRETATION에서는 `meta_option`을 쓰지 않는다(D 훅이 오인할 위험을 없애고 `_next_round_fields`를 넓히지 않는다). 연구원이 할 수 있는 것은 다음 두 가지뿐이다.

- **낮추기**: 확인된 것을 보고서만으로 낼 수 있다(`e-guide --report-only --reason`, 감사 `E_REPORT_ONLY_CHOSEN`, 플래그 `OVERRIDE_REPORT_ONLY`).
- **연장 결정**: 결정표가 연장을 허용할 때만 `e-extend`(새)로 연장 설계를 제안할 수 있다. **DESIGN v(k+2)를 승인하는 것이 곧 연장 결정이다.** 권고가 연장인데 보고서만을 고르면 사유가 필요하고 GUIDE_RELEASE 기록에 `override_of_recommendation`이 남는다(계산 규칙은 9.1). 연장은 권고가 연장인 칸에서만 허용되므로 그 반대 경우는 없다.

| E 결과 | 1단계(`SEQ_*`이고 연장 남음) [권고] / 허용 | 최종 단계(또는 `FIXED_2`) [권고] / 허용 |
|---|---|---|
| E_CONFIRMED | **가이드 전체** / 가이드 전체, 보고서만 | **가이드 전체** / 가이드 전체, 보고서만 |
| 계측 또는 관능 BORDERLINE | **연장** / 연장, 보고서만 | **보고서만** / 보고서만 |
| 해소 가능한 HELD(자료 결손: `HOLD_UNITS`, `HOLD_ONE_SHELF`, `HOLD_GCMS_SHARE`, `HOLD_GCMS_MIN`, `HOLD_CONTROL`, `HOLD_SETPOINT_RECORD`(계측이 FAILS가 아닐 때), `HOLD_SENSORY_MISSING`(승인된 이상 사건 있음), `HOLD_PANEL`(출석 부족), `HOLD_SENSORY_HANDLING`) | **연장** / 연장, 보고서만 | **보고서만** / 보고서만 |
| `HOLD_LOCK`(잠금 무효) | 잠금 복구(재잠금, 9.4 규칙) 뒤 `e-analyze`를 다시 돌린다 | 같음 |
| `HOLD_BLIND`, `HOLD_SENSORY_REIMPORT`, `SENSITIVITY_FLIP`, `E_LEDGER_SURPRISE_FAVORABLE` | **보고서만**(연장 불가. 같은 설계로는 원인을 고칠 수 없다) | 보고서만 |
| `CHAIN_INVALID`(상위 승인 무효, STALE) | **진행 중단**(H09). 사슬을 복구한 뒤 `e-analyze`를 다시 돌린다. 복구할 수 없으면 새 프로젝트 | 같음 |
| FAILS(계측 하나라도) 또는 관능 FAIL | **보고서만**(무익 중단, 연장 불가). 보고서에 목표 재검토(새 프로젝트, A 단계) 권고 | 같음 |

- 등록 인원 부족은 HELD가 아니라 시작 게이트에서 거부된다(3.7 #15).
- 연장 거부 조건: `FIXED_2`, 연장을 이미 씀, 결정표가 허용하지 않음, 납기 조건 위반, 작기 상한 초과.
- **조건부 가이드는 없다.** BORDERLINE·HELD·관능 불일치에서 사유를 쓰고 가이드를 내는 경로는 이 설계에 없다(명세 B12, 거짓 확정 방지, 11장 #4★).
- **D 복귀는 없다.** 보고서 권고 절에 "지식 DB를 사전 정보로 쓰는 새 가이드 프로젝트"를 적는다.
- **목표 조정**: E에서 실행하지 않는다. 보고서 권고와 지식 DB 보관 뒤 새 프로젝트의 A 단계에서 한다.
- **INTERPRETATION 승인**: 검수 대상은 D 산출물(DESIGN 승인 ID, 잠금 ID, `report.json`, `judgments.json`, 원장 검사)에 `e/verdict_<s>.json`과 관능 요약, 판정 이력을 더한 것이다. 수정 항목은 없다. 거부하면 사유를 남기고 `e-analyze`를 다시 돌린다(이때도 맹검 해제 뒤 새 제외는 `POST_HOC`, 9.4). 승인하면 판정을 동결하고 소급해 고치지 않는다.
- **에이전트3 E 판정 기록**(선택, `E17`): 5.3 숫자 표와 `EVerdict` 값을 넘긴다. 실패(H10)하면 "초안 없음"으로 INTERPRETATION 검수지를 연다(D와 같다). 명세 0.4.4에 따라 반복이 3 미만이면 효과 판단은 UNDETERMINED로 강제되므로 설명 문장만 의미가 있다.

---

## 6. 생장 가이드 구조와 생성 규칙 (결정론)

### 6.1 원칙과 시그니처

- `build_guide`(새, `herb_ai/stage_e/guide.py`)는 LLM을 부르지 않는다. 같은 입력이면 같은 바이트와 같은 `content_hash`가 나온다. 페이로드에 시각을 넣지 않는다. 몬테카를로 시드는 E 설계 해시에서 만든다.
- 만드는 때: INTERPRETATION v(k)(연장이면 v(k+1)) 승인 뒤 결과가 E_CONFIRMED이고 연구원이 낮추지 않았을 때 `e-guide`가 만든다. 시작할 때 E_CONFIRMED와 사슬을 **다시 계산하고**, 아니면 예외를 낸다. 감사 `E_GUIDE_BUILT(hash)`.
- 가이드는 S14·S15보다 먼저 만들고 해시를 고정한다. **AG3 불변식**: 입력에 문서 초안이 들어가지 않는다. 초안을 무작위로 바꾸거나 H10으로 만들어도 `content_hash(GrowthGuide)`가 같다(T41).
- 명세 8.2 시그니처의 `GoalPackage`·`SurrogateBundle`·`TreatmentProposal`은 저장소에 없다. 저장소 자료형에 맞춘다(13.2).

```python
def build_guide(*, form: PurposeForm, handoff: HandoffE, verdict: EVerdict, e_design: EDesignExtra,
                design: RoundDesign, e_input: EInput, protocol: MeasurementProtocol, layout: FacilityLayout,
                bands: Sequence[MonitorBand], e_units: Sequence[UnitSummary], ctl_units: Sequence[UnitSummary],
                lock_ids: Sequence[str], approvals: GuideApprovalRefs, provenance: ProvenanceGrade,
                version: int) -> GrowthGuide: ...
def target_key(form: PurposeForm, protocol_hash: str) -> str: ...
```

### 6.2 `GrowthGuide` 필드와 출처

| 필드 | 값 | 출처 |
|---|---|---|
| `guide_id` / `version` | `GG-{project_id}` / 1 | 이번 범위는 v1만 발행한다 |
| `crop_profile_id` | 목적 양식 | 데이터 |
| `target_id` / `target_version` | `TGT-{content_hash({crop_profile_id, target_aroma, acceptance, objective_weights, yield_floor, protocol_hash, quant_basis})[:16]}` / 1 | 저장소에 `TargetSpec`이 없어 내용 해시로 정한다. 같은 목표 내용이면 프로젝트가 달라도 같은 ID다. 판 번호는 같은 계보에서 목표를 조정할 때만 올린다(이번 범위는 1). 프로젝트 안 TARGET v3 승인 ID는 `evidence_ids`에 넣는다(11장 #13) |
| `scope` | `GuideScope(request_type="STANDARD", target_farm_ids=[], farm_class_id=None)` | 대표 농장 사양이 없다. 한계 문장 "대표 농장 사양 미정: 농장에 쓰기 전에 맞춤판이 필요하다"(11장 #9★) |
| `variants` | 주 목적 변형 1개 | 6.3 |
| `anchor`(보충) | 같은 작기 관행 조건(`R{k}-CTL`, `TRT001`)의 `stage_recipe`와 E 실측 범위(`observed`) | 농장주가 기대 범위를 해석할 기준점. 정보 |
| `validity` | `ValidityDomain` | 6.7 |
| `deviation_playbook` | `deviation_playbook(V1, bands, unmonitored=...)` | 6.8 |
| `field_validation` | 템플릿 | 6.9 |
| `limitations` | `LIM-<출처>-<번호>: 문장` 목록(6.10) | 결정론 |
| `evidence_ids` | REQUIREMENTS, TARGET v3, EVIDENCE_TABLE v1·v2, INTERPRETATION v1..v(k−1), NEXT_ROUND v(k), E DESIGN·INTERPRETATION 승인 ID, `DSN-R{k}-…`, `RPT-R{k}-001`, `EVD-R{k}-…`, C·D·E 잠금 ID, 관능 `MEAS:SENSORY:…`(명세 4.7), 근거 DB v1·v2 해시 키(`EVDB:<해시12>`) | 결정론 |
| `provenance_grade`(보충) | 6.12 | |
| `delivery_status`(보충) | `TEST_ONLY` / `DELIVERABLE` | 6.12 |
| `is_example` | 예시값이 하나라도 있으면 True | |

`GrowthGuide`에는 상태 필드를 두지 않는다. 승인 상태는 승인 기록과 지식 DB 가이드 색인에 있다(명세 6.7).

### 6.3 주 목적 변형 (`GuideVariant`, `is_primary=True`, 유일한 변형)

| 필드 | 규칙 | 값 구분과 근거 |
|---|---|---|
| `variant_id` | `V1` | — |
| `objective` | `ObjectiveSpec(objective_id="AROMA_YIELD_DESIRABILITY", direction="MAX", weights=form.objective_weights(0.6/0.4), params(예시), yield_floor_g_per_plant)`(새, 최소형) | USER_INPUT, 예시 |
| `stage_recipe` | 6.5 | SETPOINT |
| `stage_setpoints_hash`(보충) | 6.5 | — |
| `expected` | 6.6, E 자료 측정 모형의 다음 연구실 작기 80% 예측 구간 | `derive` 규칙(6.6) |
| `observed` | 6.6, E 단위 실측 범위(DERIVED)와 판정 구간(`derive` 규칙) | 6.6 |
| `constraint_probs` | `{}`(비운다). E 단위 2~4개로 확률을 내면 과신이고, 판정에는 모형을 쓰지 않는다. 한계 절에 적는다 | — |
| `basis` | `MEASURED_CONFIRMED`(E_CONFIRMED일 때만. 그 밖에는 가이드를 만들지 않는다) | — |
| `supporting_treatment_ids` | `[finalist_id]` | — |
| `confirmation`(보충) | `ConfirmationSummary{d_meet_rounds, e_runs, e_stage, design_option, e_status, sensory_gate, interpretation_review_id, next_round_review_id, handoff_hash}` | — |
| `equipment_requirements` | 관행(`TRT001`)과 값이 다른 선반·탱크 변수마다 `EquipmentRequirement(variable, required_range = 설정값 ± MonitorBand 허용 폭(없으면 (값, 값)), reason="관행 조건과 다른 설정값: 농장 장비 지원 확인 필요"(템플릿), evidence_ids=[E DESIGN 승인 ID, finalist_id])`. 감시 대역이 없는 변수(원적색 비율, 광주기)는 사유에 "감시하지 않음"을 적는다. 농장 범위 자료가 없으므로 지원 여부는 판정하지 않는다(명세 12.6 #9 미결) | SETPOINT |
| `requires_field_validation` | 늘 True | — |
| `sensory_confirmed` | 늘 True(관문 PASS 없이는 가이드가 없다) | — |

### 6.4 다른 목적 변형

**만들지 않는다(변형 0개).** 이유는 다음과 같다.

- 요청된 목적(`requested_objectives`)이 없다. 명세 B9에 따라 주 목적 변형만 만든다.
- 전력량(kWh)을 재지 않았다.
- 판매 단가와 전기 요금이 USER_INPUT이 아니다(B21·C8).
- D 측정 처리는 대부분 한 차수 실측이고 E 확인을 받지 않았다.

보고서 결과 절에 "D 실측 처리 가운데 향 허용 범위를 충족한 처리의 생체중 순위"를 **참고 표(확인되지 않음, 연구실 확인 권장)**로만 둔다. 이것은 `GuideVariant`가 아니다. `MODEL_ESTIMATED` 변형은 0건이다(명세 B13 신뢰 영역을 쓰지 않음).

### 6.5 `stage_recipe` 변환과 설정값 해시 결속

`herb_ai/stage_e/stages.py`(새, 결정론):

```python
def to_stage_setpoints(setpoints: dict[str, float], stage_defs: list[StageDef], duration_days: int, *,
                       evidence_ids: list[str], is_example: bool) -> tuple[list[StageSetpoints], list[str]]:
    """처리 설정값 → 단계별 설정값(명세 6.4). 두 번째 값은 시험 작기 창 밖이라 뺀 단계(한계 문장 재료).
    1. 단계 정의를 [0, duration_days]에 맞춰 자른다. 빈틈·겹침이 있으면 오류.
    2. 창 안 단계마다 VARIABLES 9개 전부를 SETPOINT Quantity로 만든다(처리 등록부 값 그대로, 반올림 없음).
    3. 모든 단계의 값이 같아야 한다(연구실 실행 경로가 작기 안 설정값 변경을 지원하지 않는다). 다르면 오류."""

def expand_stage_setpoints(stages: list[StageSetpoints], base: dict[str, float]) -> dict[str, float]:
    """단계별 설정값 → 작기 계획 shelf_setpoints(대조군 기본값과 다른 값만). E 작기 설정 파일과 같은 변환이다.
    다음 단계 adapt_guide도 이 함수를 공용으로 쓴다."""

def stage_setpoints_hash(stages: list[StageSetpoints]) -> str:
    """단계, 일수, 변수, 값, 단위만 정렬 JSON SHA-256으로 해시한다(근거 ID는 넣지 않는다. 설계 때 승인 ID가 없다)."""
```

- **단계 정의**: `e_input.stage_defs`(USER_INPUT, 예시)에 둔다. **기본은 1단계 `WHOLE_CYCLE`**(0일 ~ `duration_days`)이다. 작물 프로파일에 단계 정의가 있으면 `e-template`가 미리 채운다. 다단계 정의를 쓰더라도 값은 모든 단계가 같고, 단계별로 시험하지 않았다는 한계 문장을 넣는다. 육묘처럼 연구실 시험 작기 밖 단계(`in_lab_run=false`)는 설정값을 내지 않고 한계 문장 "육묘 단계 설정값은 시험하지 않았다(관행대로)"를 넣는다.
- `StageSetpoints.stage`는 명세의 Literal 3개 대신 `str`이고, 단계 정의 데이터에 있는 이름이어야 한다(13.2).
- **단위**: 변수 → 단위 표 `VARIABLE_UNITS`(작물과 무관한 공통 상수). 원적색은 "PPFD 대비 비율"로 적는다(D 13.1 #10).
- 값마다 `Quantity(kind=SETPOINT, unit, evidence_ids=(E DESIGN 승인 ID, finalist_id, DSN-R{k}-…), is_example=form.example_values)`를 만든다.
- **결속(R16)**:
  1. E 설계는 `to_stage_setpoints(finalist_setpoints, …)`의 `stage_setpoints_hash`를 `e_design.json`에 기록한다(DESIGN 승인 대상).
  2. `ERunScope`의 확정 처리 선반 `shelf_setpoints`는 `expand_stage_setpoints(초안)`과 같아야 한다. 다르면 작기 시작을 거부한다.
  3. 내보낸 `controller_config.json`에 이 해시를 넣고, 다시 읽어 해시를 대조한다(readback).
  4. `build_guide`가 만든 V1의 해시가 E 설계 값과 같아야 GUIDE_RELEASE 묶음을 만든다.

### 6.6 `expected`와 `observed`

새 값 타입 `QuantityRange{point: Quantity, lo: Quantity, hi: Quantity, level: float | None, n_units: int | None, method_id: str}`을 둔다(검사: lo ≤ point ≤ hi, 같은 단위). 명세의 `dict[str, Quantity]` 대신 `dict[str, QuantityRange]`다(13.2). 구간 하나를 슬롯 하나로 렌더링하려는 것이다.

**값 구분은 저장소 `derive` 규칙(가장 약한 입력 종류를 물려받음, `force_kind`는 더 약한 쪽으로만 내림)으로 정한다.** 동결 분산은 사전(ν₀, ASSUMED)과 섞인 값이므로 `ASM:` 근거를 단 Quantity로 입력에 넣는다. 그래서 분산을 쓰는 구간은 사전이 섞인 동안 ASSUMED가 될 수 있고, 렌더러는 그 종류에 맞는 표시를 붙인다. ESTIMATED로 올려 적지 않는다.

| 키 | 값 | 입력과 값 구분 |
|---|---|---|
| `expected[<지표>]`(80%, 예시, **E 자료만**) | `fresh_weight_g_per_plant`: E 최소제곱 평균 μ̂(log)와 예측 분산 Var μ̂ + σ_run² + ω² + ψ²/m으로 exp(μ̂ ± t₀.₉(ν)·sd). `intensity_ratio_vs_practice`: 같은 작기 대비 ± t₀.₉·√(Var + 2(ω² + ψ²/m_g)). `aroma_distance`: 성분별 예측 표본을 거리로 옮긴 10%·90% 분위(몬테카를로). `composition_pct:<compound_id>`: 목표 성분마다 상대 조성 예측 구간("합을 100으로 닫지 않음" 표시) | 입력: E 잠금 측정값, 동결 분산 Quantity. 종류는 `derive`가 정한다(분산 입력이 ASSUMED면 ASSUMED). 근거 `DRV:E-PRED-1`, E 잠금 ID, E 설계 ID, `is_example=True` |
| `observed[<지표>]` | E 단위 평균의 최소~최대(`n_units`), 기하평균, E 단위별 조성 | 측정 입력만(`HARV:{잠금}`·`GCMS:{잠금}:{성분}`) → DERIVED |
| `observed[<지표>:judgment_ci]` | 그 단계의 판정 구간 | 입력에 동결 분산 Quantity를 넣어 `derive`가 종류를 정한다 |
| `observed[sensory_quality_diff]` | 관능 품질 차이와 구간(가반복 표시) | 입력: `MEAS:SENSORY:…`, 척도·여유는 `ASM:` → `derive` 규칙 |

- **왜 E 자료만 쓰는가**: 확정 처리는 D에서 최선이라 뽑힌 처리다. D 대리 모델이나 C·D 합동 추정을 쓰면 위로 치우친다(R1). D 검수에서 대리 모델 치우침도 확인됐다. C·D·E 합동 추정과 원장 예측은 보고서 비교용으로만 싣는다.
- 전력량(kWh/kg)과 이익은 넣지 않고 한계 문장을 넣는다.
- 대리 모델 스냅숏 버전은 `ValidityDomain.model_version`에 기록만 한다(다음 단계 `adapt_guide`용, B17).

### 6.7 `ValidityDomain`

| 필드 | 값 |
|---|---|
| `crop_profile_id` | 목적 양식 |
| `cultivation_method` | **E 입력 필수값**(`HYDROPONIC`·`SUBSTRATE` 등, USER_INPUT, 근거 `ASM:lab_cultivation_method`). 0차수 시설 양식에 필드를 더하지 않는다(B 해시 보호). 값이 없으면 가이드 생성을 보류한다(11장 #10★) |
| `explored_ranges` | `validity_inputs.tested_levels_range`(D 탐색 차원의 측정 처리 최소~최대). `HandoffE.measured_treatments`에서 다시 계산해 대조하고 다르면 경고한다 **[D 변경 가능]** |
| `fixed_conditions` | `validity_inputs.fixed_conditions`(0차수 앵커 값, B18)를 `Quantity(SETPOINT, 근거=0차수 DESIGN 승인 ID)`로. 방 단위 변수는 "연구실 고정값"으로만 적고 최적을 주장하지 않는다(H06) |
| `target_id`, `target_version` | 6.2 |
| `measurement_basis` | 결정론 문자열: 측정 절차서 `analysis_method`, `quant_basis`(상대 조성), 잎 위치, 채취 시각, `protocol_hash` 앞 12자, 재배 일수, 강도 기준점("같은 작기 관행 조건 대비"), 수확 시점, 관능 방법과 관능 절차서 해시 |
| `data_lock_ids` | 판정과 분산에 쓴 C·D·E 잠금 ID(`LOCK-{v:06d}@v{v}`) |
| `model_version` | `HandoffE.model_version`. 없으면 `NONE`이고 한계 문장 "대리 모델 없음: 농장 맞춤 예측 불가"를 넣는다 |
| 명세 보충 | `cultivar`, `facility_id`, `tank_per_shelf`, `plants_per_shelf`, `facility_layout_hash` |

농장주용 설명문의 "적용 조건" 절은 이 필드를 표로 렌더링한다. "시험했지만 확인하지 않은 범위"(`explored_ranges`)와 "확인한 값"(V1 설정값)을 나눠 보인다.

### 6.8 `FarmerRule` (E 범위에 넣되 결정론 템플릿만)

원천은 B 감시 대역(`MonitorBand`: 변수, 절대·상대 허용 폭, 지속 일수)과 B L1의 "승인 설정값으로 되돌리기"뿐이다(명세 4.4 진단 트리를 줄인 판). LLM은 쓰지 않는다. **정보 제공이며 제어 명령이 아니다.**

`herb_ai/stage_e/playbook.py`(새): `deviation_playbook(variant, bands, *, unmonitored) -> list[FarmerRule]`, `FARMER_RULE_TEMPLATES`, `VARIABLE_LABELS`(작물과 무관한 공통 변수 표시명).

| 원천 | `rule_id` | `trigger`(템플릿, 값은 슬롯) | `check` | `suggested_response` | `derived_from` |
|---|---|---|---|---|---|
| 감시 대역이 있는 변수 | `FR-<variable>` | "<변수>가 가이드 설정값에서 허용 폭을 <지속 일수>일 넘게 벗어남" | 변수 묶음별 고정 문구(기후: 센서 위치와 교정, 양액: 따로 측정해 센서와 비교, 광: 선반 높이에서 광량계로 잰다) | "제어기 설정값이 가이드 값과 같은지 확인하고 같게 되돌린 뒤 기록한다. 같은데도 벗어나면 설비를 점검한다. 이 규칙은 정보 제공이며 제어 명령이 아니다" | `B_MONITOR_BAND:{variable}` |
| 감시하지 않는 변수(원적색 비율, 광주기) | `FR-<variable>-CHECK` | "설치할 때와 작기를 시작할 때" | "조명 타이머와 비율 설정을 눈으로 확인한다" | "가이드 값과 다르면 맞춘다(정보 제공)" | `B_UNMONITORED:{variable}` |

보충 필드: `variable`, `tolerance: Quantity | None`(SETPOINT, 예시), `persist_days`. 렌더러가 표를 결정론으로 만들고 값마다 표시를 붙이게 하려는 것이다.

### 6.9 `FieldValidationProtocol` (템플릿만)

필수 필드라 자리를 채우고, 다음 단계(FARM_ADAPTATION → FIELD_PLAN)에서 농장주와 다시 합의한다고 표시한다(명세 B3).

- 보충 필드 `basis: Literal["LAB_SETPOINT_TEMPLATE", "FARMER_AGREED"] = "LAB_SETPOINT_TEMPLATE"`
- `cycles = 1`(예시)
- `acceptance`: 모두 `is_example=True`
  - `aroma_distance_max`, `yield_min_g_per_plant`: USER_INPUT(목적 양식의 합격 기준 값이지 장비 설정값이 아니다), 근거 REQUIREMENTS·TARGET v3 승인 ID
  - `intensity_min_abs`: 연구실 E 관행 조건 총함량 × `intensity_min_ratio`로 `derive`한다(농장에는 같은 작기 대조군이 없다). 입력이 MEASURED와 USER_INPUT이므로 규칙상 USER_INPUT 종류가 된다. "분석 기관이 다르면 비교할 수 없을 수 있다" 한계 문장을 단다
- `gcms_samples = 6`(예시)
- `records_required`: 일별 환경 기록(감시 변수 전부), 수확 생체중, GC-MS 원자료(같은 분석법), 설정값 기록, 이탈 점검 규칙 발생 기록, 관능(선택)

### 6.10 `limitations` (순서 고정)

1. `TEST_ONLY`면 배너 문장
2. `HandoffE.limitations`(`LIM-D-*`) **[D 변경 가능: 문구]**
3. E 고정 문장(`E_LIMITATIONS`, 작물명 없음, `LIM-E-*`): 방 단위 변수는 최적화하지 않음, 관능은 패널 수준 안전 관문이고 기준 시료가 없음, 처리 반복 2(또는 4) 단위, "시험한 것 가운데 최선"(국소 탐색), 전력 미측정, 제약 확률 미보고, 강도비 기준의 뜻(같은 작기 관행 대비), 원적색 비율·광주기 감시 없음, 분산 사전이 섞인 구간
4. 자동 항목: 합성 근거(`LIT-SYNTH`) 목록(0건이면 "합성 근거 없음"), 가상 재배, 모의 연구원, 모의 LLM, 가짜 근거, 대리 모델 없음, 육묘 미시험, 대표 농장 사양 미정, 품종 1개, 연장 사용
5. 확인한 플래그와 사유(GUIDE_RELEASE `flag_acks`에서. 그래서 묶음에서는 가이드 본문 해시와 따로 `release_limitations`로 둔다. 가이드 해시가 문서·승인에 따라 바뀌지 않게 하려는 것이다)

### 6.11 설정 파일 내보내기

| 파일 | E 범위 | 만드는 법 |
|---|---|---|
| E 작기 연구실 제어기 설정 파일 `e/run<n>/controller_config.json` | 넣는다 | `ERunScope.export_config()`가 D 결과를 덮어쓴다. 바꾸는 것: ① `note`("내보내기 전용이다. 실제 장비 작동 대상이 확정되지 않아 이 시스템은 장비에 적용하지 않는다. 연구원이 제어기에 직접 입력한다. 모든 값은 승인된 E 확인 재배 설계(확인 차수, DESIGN 승인 버전, 승인 ID)로 만든 작기 계획의 설정값이다") ② `source_approval{kind: "DESIGN", version: k+1(연장 작기는 k+2), review_id, design_id, round_no: k(연장 k+1), stage: "E"}` ③ `stage_setpoints_hash`. `ExportFile`(새)로 내용 해시를 남기고 다시 읽어 대조한다 |
| 농장 제어기용 설정 파일 | **넣지 않는다**(명세 B1) | `expand_stage_setpoints`와 `ExportFile`을 공용으로 만들어 두어 다음 단계 `adapt_guide`가 같은 변환을 쓰게 한다. 설명문 "다음 단계" 절에 결정론 문장 "농장 제어기 설정 파일은 농장 맞춤판 승인 뒤에 만든다"를 넣는다 |

### 6.12 출처 등급과 전달 가능 여부

| 등급 | 값 | 정하는 법(판단할 수 없으면 시험용 쪽으로 닫는다) |
|---|---|---|
| `cultivation` | `VIRTUAL` / `REAL` | 사슬 잠금 묶음 `origin`에 가상 시설이 하나라도 있으면 VIRTUAL(정답 변형 이름 포함) |
| `researcher` | `SIMULATED` / `HUMAN` | 사슬 승인 기록 `actor`에 SIMULATED가 하나라도 있으면 SIMULATED |
| `llm` | `MOCK` / `REAL`(+ 모델 목록) | E17·S14·S15 `Provenance.llm_mode`, `served_model`, `fallback_used` |
| `evidence` | `FIXTURE` / `REAL` | 근거 DB 출처 표시. 판단할 수 없으면 FIXTURE |

- `delivery_status`는 모두 REAL·HUMAN이고 `is_example=False`일 때만 `DELIVERABLE`이다. 그 밖은 `TEST_ONLY`다.
- `TEST_ONLY` 가이드도 승인할 수는 있다(시스템 시험). 모든 문서 맨 위에 "시험용: 전달 불가" 배너가 붙고, GUIDE_RELEASE에 `TEST_PROVENANCE` 플래그 확인이 필요하며, 지식 DB `find_guide`는 기본으로 돌려주지 않는다.

---

## 7. 에이전트3 문서 초안 (S14 연구 보고서, S15 농장주용 설명문)

### 7.1 문서 = 결정론 뼈대 + 결정론 표·배너 + 에이전트3 서술

- 결과 문서 수치는 명세 0.3 AG6을 따른다. 문장에 숫자를 쓰지 않고 `{{q:ID}}`(양), `{{v:ID}}`(판정), `{{c:ID}}`(성분명)만 쓴다. 값, 단위, 표시는 결정론 렌더러가 붙인다.
- 수치의 대부분은 결정론 표가 싣는다. 에이전트3이 실패해도 뼈대, 표, 배너는 그대로 있고 서술 부분만 비어 연구원 작성을 기다린다.
- 결과 문서는 결정에 쓰지 않는다(판정, 가이드 수치, 원장에 쓰지 않는다).

| 층 | 만드는 것 | 모듈(새) |
|---|---|---|
| 뼈대 | 절 순서, 제목, 필수 여부, 절마다 허용 슬롯 | `reporting/sections.py` |
| 결정론 표와 배너 | 단계별 설정값 표, 부합도 표, 기대·실측 표, 이탈 점검 규칙 표, 적용 범위 표, 합성 근거 목록, 출처 등급 배너, 표시 범례 | `reporting/render.py` |
| 서술 | 에이전트3 S14·S15, 모의 모드 슬롯 템플릿, 연구원 직접 작성 | `stage_e/slots.py`, `reporting/templates.py` |

### 7.2 연구 보고서 (S14 `draft_report`, slot_id `S14`, effort `medium`, REQUIRED) 절 구성

| 절 ID | 결정론 표 | 서술 | 필수 |
|---|---|---|---|
| `GOAL_CRITERIA` | 목표 성분 조성(`{{c:}}`), 합격 기준(예시 표시), 주 목적 가중치 | 목표의 뜻 | |
| `EVIDENCE` | 근거 표 요약 | 근거의 강약 | |
| `SYNTHETIC_EVIDENCE` | **합성 근거 목록**(0건이면 "합성 근거 없음" 행) | (선택) | 표가 필수 조건을 채운다 |
| `DESIGN` | 단계별 승인과 작기 일정표, 설계 선택지, 분산 동결 요약 | 경과 요약 | |
| `RESULTS` | E 부합도 표(기준별 점추정, 구간, 기준값, 여유, 상태), D 동결 이력 표, 원장 채점, 관행 대비 비교, 판정 이력 | 결과 해석 | ✓ |
| `SENSORY` | 관문 표, 삼점(첫 세트 검정과 베타이항), 속성, 적합도 | 해석 | |
| `GUIDE_SUMMARY` | V1 설정값, 기대·실측, 다른 목적 참고 표 | 요약 | |
| `NEGATIVE_AND_LIMITS` | `limitations`, 플래그와 사유, 버린 후보, 확인 실패 항목 | 한계 설명 | ✓ |
| `PROVENANCE` | 가상·실제, 모의·사람, 모의·실제 LLM(모델), 근거 출처 | — | 결정론만 |

보고서만 모드(`REPORT_ONLY_E`, `REPORT_ONLY_STOP`)는 `GOAL_CRITERIA`, `EVIDENCE`, `SYNTHETIC_EVIDENCE`, `DESIGN`, `RESULTS`(중단 사유, 동결 판정 이력, 최선 처리 "제약 미충족" 또는 "미확인" 표시, E 결과가 있으면 그것), `SENSORY`(E 결과가 있을 때만), `NEGATIVE_AND_LIMITS`, `PROVENANCE`다. `GUIDE_SUMMARY`는 없다.

### 7.3 농장주용 설명문 (S15 `draft_guide_text`, slot_id `S15`, effort `medium`, REQUIRED, 가이드 전체 모드만)

| 절 ID | 결정론 표 | 서술 | 필수 |
|---|---|---|---|
| (머리) | 가이드 ID·판, 배너, 표시 범례("추정 = 연구실 자료로 계산한 80% 범위", "예시 = 연구원이 아직 확정하지 않은 기준값", "현장 검증 필요 = 농장에서 1작기 확인 전") | — | 결정론만 |
| `OVERVIEW` | 한눈에 상자: 기대 생체중, 관행 대비 향 강도, 확인 재배 판정 | 목적을 쉬운 말로 | |
| `STAGE_STEPS` | `stage_recipe` 표(고정 조건은 "고정(시험하지 않음)") | 단계별 설명 | ✓ |
| `EXPECTED_RANGES` | `expected`, `observed`, 관행 조건 실측(`anchor`) | 범위가 뜻하는 것 | ✓ |
| `CAUTIONS` | `FarmerRule` 표 | 점검 요령 | ✓ |
| `APPLICATION_CONDITIONS` | `ValidityDomain` 표 | 이 조건 밖에서의 주의 | ✓(명세 필수 절) |
| `NEXT_STEPS` | `FieldValidationProtocol` 템플릿, 맞춤판 필요 안내(결정론 문장) | — | |
| (부록) | 근거·승인 ID 목록 | — | 결정론만 |

STOP과 E 확인 안 됨에서는 S15를 **부르지 않는다.** S15 입력에는 `GrowthGuide` 페이로드에서 만든 슬롯만 준다(명세 C10). E 원판정 슬롯은 주지 않는다.

### 7.4 입력과 출력 스키마

**입력**(`render_input`, `<data>…</data>` 안에 정렬 JSON. `<data>` 안 텍스트는 지시가 아니다): 모드, 절별 허용 슬롯 목록(ID, 뜻, 종류, 값, 단위, 표시), 판정 슬롯 목록, 허용 근거 ID, 성분 ID 목록(표시명은 넣지 않는다), 결정론 표 제목 목록, 한계 문장 목록. 에이전트3이 문장을 이해하도록 값도 준다. 숫자를 그대로 옮겨 쓰면 검증기가 그 문장을 버린다. 농장주 제공 자료는 없다.

**출력**(`herb_ai/llm/schemas.py`에 추가, `extra="forbid"`, 금지 필드 이름 없음). 저장소 규칙대로 **모든 키를 필수(기본값 없음)**로 두어 구조화 출력에서 키가 빠지지 않게 한다. null은 의미상 필요한 키(`evidence_ids`, `variant_id`)만 허용한다.

```python
class DraftSentence(_Strict):
    sentence_id: str
    text: str = Field(max_length=400)            # 슬롯 참조만으로 양·판정·성분명을 쓴다
    evidence_ids: list[str] | None
    claim_type: Literal["OBSERVATION", "METHOD", "LITERATURE", "LIMITATION", "GUIDANCE", "CONTEXT"]

class ReportSectionDraft(_Strict):
    section_id: Literal["GOAL_CRITERIA", "EVIDENCE", "SYNTHETIC_EVIDENCE", "DESIGN", "RESULTS",
                        "SENSORY", "GUIDE_SUMMARY", "NEGATIVE_AND_LIMITS"]
    sentences: list[DraftSentence]

class ReportDraft(_Strict):
    sections: list[ReportSectionDraft]

class GuideSectionDraft(_Strict):
    section_id: Literal["OVERVIEW", "STAGE_STEPS", "EXPECTED_RANGES", "CAUTIONS",
                        "APPLICATION_CONDITIONS", "NEXT_STEPS"]
    variant_id: str | None                        # "V1"
    sentences: list[DraftSentence]

class GuideTextDraft(_Strict):
    sections: list[GuideSectionDraft]
```

`SCHEMAS["draft_report"] = ReportDraft`, `SCHEMAS["draft_guide_text"] = GuideTextDraft`.

### 7.5 슬롯 표 (`stage_e/slot_table.py` `build_slot_table`, 새, 결정론)

슬롯 정규식은 명세 그대로 `\{\{(q|v|c):([A-Za-z0-9_:.\-]{1,64})\}\}`다. 슬롯마다 값 출처 `source_path`(JSON 포인터)를 기록한다.

| ID 형식 | 종류 | 값 출처 | 기본 표시 |
|---|---|---|---|
| `G:V1:sp:{stage}:{변수}` | q 점 | `GrowthGuide` V1 `stage_recipe` | 예시(설정이 예시면), 현장 검증 필요 |
| `G:V1:exp:{지표}` | q 구간 | V1 `expected` | 값 종류에 맞는 표시(추정·80% 또는 가정 포함), 예시, 현장 검증 필요 |
| `G:V1:obs:{지표}` | q 구간 | V1 `observed` | 실측 범위(연구실), 예시, 가상 재배 자료(가상이면) |
| `G:CTL:obs:{지표}` | q 구간 | `anchor.observed` | 실측 범위(연구실) |
| `G:VD:range:{변수}`, `G:VD:fixed:{변수}` | q | `validity` | 예시 |
| `G:FR:{변수}:{tol\|days}` | q | `deviation_playbook` | 예시 |
| `N:R{k}:{TRT}:{지표}` | q | `EVerdict` 숫자 표(관능 포함) | 측정 파생, 예시 기준 |
| `v` `E:instrument`, `E:sensory`, `E:combined`, `E:confirmation`, `H:R{j}:{TRT}` | v | `EVerdict`, `handoff.history` | Python 판정, 예시 기준 |
| `v` `cmp:{지표}` | v | 관행 대비 비교(5.2) | Python 판정, 예시 기준 |
| `v` `flag:{코드}`, `v` `delivery_status`, `v` `synthetic_none` | v | 플래그, 6.12 | — |
| `S:{키}` | q·v | `ReportOnlySummary`(예산, 사유 코드) | 예시 |
| `q:E:runs`, `q:round_no`, `q:variant_count`, `q:panel_n` | q | 결정론 | — |
| `c:{성분 ID}` | c | 성분 사전 → `compound_names`(오케스트레이터가 넘긴다) | — |

판정 슬롯은 한국어 고정 사전으로 렌더링한다(예: MEETS → "기준 충족", E_CONFIRMED → "확인 재배에서 확인됨", PASS → "관행 대비 품질 저하·이취 증가 없음"). 끝에 "(Python 판정, 예시 기준)"을 붙인다. 사전은 작물과 무관한 공통 상수다.

**절별 허용 목록**(`ALLOWED_BY_SECTION`, 새 상수)

| 절 | 허용 슬롯 |
|---|---|
| `GOAL_CRITERIA` | 합격 기준 `N:…:crit_*`, `c:*` |
| `DESIGN` | `q:E:runs`, `q:panel_n`, `q:round_no` |
| `RESULTS` | `N:R{k}:*`, `v:E:*`, `v:H:*`, `v:cmp:*` |
| `SENSORY` | 관능 `N:*:s*`, `v:E:sensory` |
| `GUIDE_SUMMARY` | `G:V1:*` |
| `NEGATIVE_AND_LIMITS` | `v:flag:*`, `v:H:*`, `S:*`, `v:cmp:*` |
| `SYNTHETIC_EVIDENCE` | `v:synthetic_none` |
| `STAGE_STEPS` | `G:V1:sp:*` |
| `EXPECTED_RANGES` | `G:V1:exp:*`, `G:V1:obs:*`, `G:CTL:obs:*` |
| `CAUTIONS` | `G:FR:*`, `v:flag:*`, `v:delivery_status` |
| `APPLICATION_CONDITIONS` | `G:VD:*`, `v:delivery_status` |

### 7.6 Python 검증 규칙과 사유 코드

두 층으로 나눈다.

- `reporting/slotcheck.resolve_slots(doc, table, *, on_error: Literal["DROP", "BLOCK"])`, `check_caveats(rendered, doc, table)`(새, 결정론. 연구원 문서에도 쓴다)
- `llm/grounding.check_slot_draft(draft, ctx, *, required_sections, max_dropped_share)`(새, LLM 전용. 위 결정론 검사와 근거 ID·인과·문헌 주장 검사를 묶는다)

| 순서 | 검사 | 사유 코드 | 초안(DROP) / 연구원 문서(BLOCK) |
|---|---|---|---|
| 1 | 스키마, 추가 키, 금지 필드, 절 ID | `SCHEMA_BREAK`, `FORBIDDEN_FIELD` | 초안 전체 H10 / 제출 거부 |
| 2 | 근거 ID가 허용 목록 안에 있고 해결된다 | `FABRICATED_EVIDENCE_ID` | 문장 버림 / 제출 막음 |
| 3 | 슬롯 정규식에 맞지 않는 `{{`, `{%`, `${`, `}}` | `TEMPLATE_INJECTION` | 같음 |
| 4 | 미해결 슬롯 / 절 허용 목록 밖 | `UNKNOWN_SLOT`, `OUT_OF_SECTION_SLOT` | 같음 |
| 5 | 가린 뒤 남은 숫자(전각 숫자 포함). 가리는 것: 슬롯, 성분 사전 이름, 승인·잠금·처리·근거·차수·단계 ID, 생육 단계 이름, 절 번호, `literal_allowlist`(데이터: CO2, CO₂, GC-MS, pH 등). 숫자 탐지는 `knowledge/citation.numbers_in` 재사용 | `LITERAL_NUMBER` | 같음 |
| 6 | 한국어 수사 + 단위어 닫힌 목록(두 배, 절반, 열흘, 보름, 이틀, 세 번, 한 달 등). 서수("두 번째")와 구조("두 가지")는 허용 | `KOREAN_NUMERAL` | 같음 |
| 7 | 판정 어휘(도달, 달성, 충족, 합격, 불합격, 유의, 확정, 확인되었, 검증되었, 성공, 실패)를 `{{v:}}` 없이 씀 | `VERDICT_CLAIM` | 같음 |
| 8 | 비교·우월 어휘(개선, 향상, 더 좋, 우수, 보다 높, 보다 낮, 늘었, 줄었, 악화)가 있는데 같은 문장에 `{{v:cmp:*}}`가 없음 | `UNGROUNDED_COMPARISON` | 같음 |
| 9 | 과잉 일반화(최적이다, 최고의, 보장, 반드시, 항상, 어느 농장에서나, 모든 농장). "시험한 조건 가운데"가 앞에 붙은 문장은 예외 | `OVERGENERALIZATION` | 같음 |
| 10 | 표시 부정("검증된 값", "확실히", "틀림없") | `DROPPED_CAVEAT` | 같음 |
| 11 | 인과 표현(`grounding.CAUSAL_WORDS` + "효과가 있다")에 실험 효과 ID(`EFF-E:`, `EFF-D:`, `EFF:`)가 없음. 문헌 주장에 `LIT:`·`LIT-SYNTH:`·`SRC:`가 없음 | `CAUSAL_OVERCLAIM` | 같음 |
| 12 | 관능 결과를 목표 근접으로 표현("목표 향에 가깝", "목표 향과 같") | `SENSORY_OVERCLAIM` | 같음 |
| 13 | `<data>` 지시문 되풀이 | `INJECTION_ECHO` | 문장 버림 |
| 14 | 렌더 뒤 슬롯마다 표시가 보존되었는가, 배너가 있는가 | `MISSING_CAVEAT`(규칙 `VAL-CAVEAT`) | H10 / 제출 막음 |
| 15 | 필수 절에 남은 문장이 0개, 또는 버린 문장 비율 > 30%(예시, E 입력 `documents.max_dropped_share`) | `MISSING_SECTION`, `TOO_MANY_DROPPED` | H10 |
| — | 호출 실패 | `REFUSAL`, `TIMEOUT` | H10 |

- 필수 절이 결정론 표로 채워지는 경우(합성 근거 0건 → "합성 근거 없음" 행)는 서술 문장이 없어도 통과한다. 이것은 LLM 문장이 아니다.
- 문장을 몰래 고쳐 쓰지 않고 버린다. 버린 문장과 사유는 GUIDE_RELEASE 검토 요약지에 보인다(`DOC_SENTENCES_DROPPED` 플래그).
- 실제 API 시험이 실패해도 검증기를 느슨하게 하지 않는다. 프롬프트를 고친다.
- **회귀 말뭉치**: 오탐용(반복, 이상, 일부, 한편, 숫자가 든 성분 표시명, CO₂, GC-MS, `TRT004`, `LOCK-000012@v12`, `R4절`, 0차수, 첫째, 두 가지 변형)과 미탐용(두 배, 절반, 열흘, 세 번, 10%, 전각 숫자, 3.5, "2작기", 목표 향에 가깝다).
- **측정 항목**(명세 AG18): 사유별 버린 문장 수, H10 분포, 문장 유지율, 연구원 수정 diff 크기. 실제 연구원 실행만 집계한다.

### 7.7 렌더링 (`reporting/render.render_document`, 새)

```python
def render_document(doc: SlotDocument, slots: Mapping[str, QuantitySlot | VerdictSlot], *,
                    compound_names: Mapping[str, str], tables: Sequence[RenderedTable],
                    banners: Sequence[str]) -> str: ...
```

- 정규식 치환만 쓴다. `jinja2`, `string.Template`, `.format(`, `format_map(`을 쓰지 않는다(구조 시험, 2.2 #5의 범위).
- 점추정은 가장 가깝게, 구간 끝값은 바깥쪽으로 반올림한다(STAT-06, `reporting/units.py` 지표별 자릿수).
- 표시 규칙:

| 조건 | 붙는 표시 |
|---|---|
| 예시값 | "예시" |
| ESTIMATED | "추정·80%" |
| ASSUMED가 섞인 구간 | "가정 포함" |
| 가이드 설정값과 기대 범위 | "현장 검증 필요" |
| 연구실 실측 | "실측 범위·연구실" |
| 가상 시설 자료 | "가상 재배 시설 결과" |
| 판정 슬롯 | "Python 판정, 예시 기준" |

- 렌더링 예(값은 모두 예시): `{{q:G:V1:exp:fresh_weight_g_per_plant}}` → "46~63 g/주(추정·80%·예시·현장 검증 필요)".
- `TEST_ONLY`면 문서 첫 줄에 "시험용: 전달 불가" 배너를 넣는다. 보고서만 모드에서 최선 처리 설정값 표 옆에는 "생장 가이드 아님" 배너를 넣는다.
- 같은 입력이면 같은 바이트가 나온다.

### 7.8 실패하면(초안 없음): 연구원 직접 작성

S14·S15는 REQUIRED다(명세 AG11). D 판정 기록처럼 "초안 없음"으로 진행하지 **않는다.**

1. H10이면 `e/guide/drafts/<doc>.agent3.json`에 상태와 버린 문장만 남기고 GUIDE_RELEASE 검수지를 만들지 않는다. 묶음 상태는 "연구원 작성 대기"다.
2. `doc-template --doc report|guide_text`(새)가 절별 **슬롯만 쓴 결정론 틀**(`reporting/templates.template_document`)과 쓸 수 있는 슬롯 목록을 `e/guide/drafts/<doc>.researcher.json`으로 만든다.
3. 연구원이 슬롯 참조로 문장을 써서 `doc-submit --doc … --file … --author <연구실 내부 식별자>`로 낸다. 검증은 같은 검사를 **BLOCK** 모드로 돌린다. 문장을 버리지 않고 오류 목록을 보이며 제출을 막는다. 통과하면 `author_kind="RESEARCHER"`다.
4. GUIDE_RELEASE 승인 기록의 `self_authored=True`는 Python이 `_review_extra`로 넣는다. **작성자와 승인자가 같으면 `second_reviewer` 또는 비어 있지 않은 사유가 필요하다.** 2인 승인은 기본으로 켜지 않는다(11장 #16★). 같은 검수지를 `second_reviewer`나 사유만 바꿔 다시 반영하면 이전 기록을 돌려주지 않고 새 기록을 만든다(9.5).
5. 시험에서는 SIMULATED 연구원이 틀을 그대로 낸다(`created_by=SIMULATED_RESEARCHER`). 모의 LLM으로 몰래 대체하지 않는다.
6. GUIDE_RELEASE에는 수정 항목이 없다. 문장을 고치려면 거부하고 `doc-submit`으로 새 문서를 낸 뒤 새 검수지를 받는다. 가이드 JSON은 고칠 수 없다(고칠 것이 있으면 입력을 바로잡는다).

### 7.9 보고서만 만드는 경로 (D STOP, E 확인 안 됨, 연구원 낮춤)

1. 입력과 게이트: D STOP이면 3.7의 STOP 변형을 통과한다. E 확인 안 됨이면 INTERPRETATION 승인이 유효해야 한다.
2. `ReportOnlySummary`(새, 결정론, `stage_e/summary.py`)를 만든다. 담는 것:
   - `source`: `D_STOP` / `E_NOT_CONFIRMED` / `RESEARCHER_CHOICE`
   - `reason_code`(BUDGET·STAGNATION·NO_CANDIDATE·NO_CONFIRMED_FACTOR, 또는 E 결과 분류)
   - 예산, 동결 판정 이력, `control_meets`
   - 최선 처리와 "제약 미충족/미확인" 판정 슬롯
   - E 결과가 있으면 부합도 표와 관능
   - 부정 결과 목록, 한계
3. 결정론 고정 문장: "개선을 확인하지 못함은 개선이 없음과 같지 않다". 대조군이 충족했으면 "관행 조건은 기준을 충족했다. 더 나은 처리는 확인하지 못했다"(판정 슬롯으로).
4. S14만 부른다(모드별 허용 슬롯). S15와 가이드는 없다(명세 B11).
5. GUIDE_RELEASE v1(`mode=REPORT_ONLY`) → `e-archive`.

### 7.10 모의와 실제의 구분, 프롬프트

- 호출은 `herb_ai/stage_e/slots.py`(새, `stage_e` 안에서 에이전트를 import하는 **유일한** 파일) 한 곳에서만 한다: `agent3_report`, `agent3_guide_text`, `agent3_e_round`(E 판정 기록, `slots.judgment_inputs`를 쓰고 `grounding.check_round_judgments`를 E 숫자 표와 함께 부른다) **[D 변경 가능: `check_round_judgments`]**.
- `agents/agent3_analysis.draft_report(client, payload)`, `draft_guide_text(client, payload)`(새)는 `common.call(client, task, "S14"/"S15", payload, source_key, "medium")`을 쓴다.
- 프롬프트는 `SYSTEM_PROMPTS["draft_report"]`, `SYSTEM_PROMPTS["draft_guide_text"]`(새)다. 슬롯만 쓰고, 숫자를 쓰지 않으며, 판정 어휘는 `{{v:}}`, 비교 어휘는 `{{v:cmp:}}`, 인과에는 효과 ID를 쓰라고 지시한다. 기존 작업의 프롬프트 문구와 `PROMPT_VERSION`은 바꾸지 않는다. 작업별 프롬프트 해시를 provenance에 남긴다.
- 모의 클라이언트(`mock_client.py`)에 `_template_report`, `_template_guide_text`(새, `reporting.templates` 사용, 숫자 리터럴 0개, 잘린 문장 0개, `.format(`·`format_map(` 없음) 분기를 더한다. 모의 클라이언트의 스키마 위반도 LLM 실패로 다룬다(F11).
- provenance: `Provenance.llm_mode`, `served_model`, `fallback_used`, `slot_id`(E17·S14·S15)를 `provenance.jsonl`에 남기고 묶음 요약지와 `PROVENANCE` 절에 표시한다.
- `docs/STATUS.md`에는 `REAL_TESTED(날짜, 모델, 작업)`와 `MOCK_TESTED`를 나눠 적는다. 대체 모델이 답한 작업은 따로 표시한다. 키가 없어 실제 API 시험을 못 돌렸으면 NOT_RUN과 이유를 적는다.

---

## 8. 지식 DB (18번)

### 8.1 무엇을 남기는가 (승인 산출물과 결정론 결과만, 명세 AG16)

| 항목 | 내용 | 값 구분 |
|---|---|---|
| `manifest.json` | 8.2 키, 파일 해시 목록, 봉인 해시 | — |
| `approvals.json` | `reviews.json` 사본 + 보관 시 재검증 결과(실제 연구원과 SIMULATED 연구원 구분) | — |
| `audit.jsonl`, `audit.seal.json`, `provenance.jsonl` | 감사·출처 사본. `AuditLog`에 해시 사슬이 없으므로 봉인 해시로 보호한다 | — |
| `evidence/db_v1.json`, `db_v2.json` | 근거 DB 그대로(원문 PDF 없음: 링크, 원문 해시, 답, 인용, 대조 결과) | — |
| `raw/<단계>/run<n>/*.csv` | 원 CSV(수확, GC-MS, 관능, 확인서, 설정값 기록) | MEASURED |
| `locks/<단계>/run<n>/v<m>.json` | B·C·D·E 승인 잠금 사본 | — |
| `observations/plants.jsonl`, `gcms.jsonl` | 식물 단위 생체중(`HARV:`), **매핑된 모든 성분**의 GC-MS(`GCMS:`), 제외 표시 | MEASURED. 목표와 무관한 원자료라 다른 목표에 재사용하는 핵심이다 |
| `observations/sensory.jsonl` | 관능 행(가명 부호만), 관능 절차서 해시, 부호 대응표 | MEASURED |
| `derived/units.jsonl`, `variance.json`, `ledger.jsonl`, `calibration.json` | 단위 요약, 분산 성분과 자유도, 원장과 채점, 보정 통계 | DERIVED |
| `treatments.json` | 처리 등록부 | SETPOINT |
| `judgments/` | B·C·D 동결 판정, E `verdict_<s>.json`과 판정 이력(목표 해시 표시). 덮어쓰지 않는다 | DERIVED |
| `guide/growth_guide.json`, `research_report.md`, `guide_text.md`, `release_bundle.json`, `surrogate_snapshot.json` | **GUIDE_RELEASE 승인본만**. 같은 `model_version`의 대리 모델 스냅숏(B17) | — |
| `reports/research_report.md` | 보고서만 끝난 프로젝트도 남긴다 | — |

승인되지 않은 LLM 초안, 버린 문장, 검토 중인 묶음은 넣지 않는다.

### 8.2 형식

```
runs/_knowledge/                                   # 명세 6.9, git에 커밋하지 않음(runs/ 아래), JSON/JSONL만
  index.jsonl                                      # 프로젝트 보관 사건. 추가 전용 {seq, prev_hash, entry, entry_hash}(원장과 같은 방식)
  guides/index.jsonl                               # 가이드 색인 사건 RELEASED·SUPERSEDED·STALE·WITHDRAWN(명세 B20)
  guides/<guide_id>/v<n>/ …                        # 승인된 가이드 묶음
  projects/<crop_profile_id>/<project_id>/<entry_seq>/ …(8.1)
```

**`manifest.json`(`KnowledgeManifest`, 새)**

- 식별: `crop_profile_id`, `cultivar`, `target_id`, `target_version`, `purpose_form_hash`, `catalog_version`, `rule_version`
- 조건: `protocol_hash`, `sensory_protocol_hash`, `facility_id`, `layout_hash`, `tank_per_shelf`, `cultivation_method`, `duration_days`
- 결과: `outcome`(`GUIDE_RELEASED` / `REPORT_ONLY` / `STOPPED` / `ADJUST_PENDING`), E 결과 분류, `guide_id`·`guide_version`, `release_review_id`, `bundle_hash`, `delivery_status`
- 출처 등급: 6.12와 같은 값, `code_commit`, `is_example`
- 데이터 권리 `data_rights`: `owner=LAB`, `reuse=LAB_DEFAULT_ALLOWED`, `basis=ASM:lab_data_ownership`(확인 필요), `farmer_data=none`
- 파일 목록 `[{path, sha256}]`과 `seal_hash`. 저장 시각은 해시에서 뺀다.

`KnowledgeStore`(새, `herb_ai/knowledge/store.py`, 결정론, pydantic `model_dump_json`, 해시는 `content_hash`, 새 의존성 없음):

```python
class KnowledgeStore:
    def put(self, src: ArchiveInput, manifest: KnowledgeManifest) -> KnowledgeIndexEntry: ...  # 같은 seal_hash면 기존 항목(멱등)
    def entries(self) -> list[KnowledgeIndexEntry]: ...
    def verify(self) -> dict: ...                                    # 색인 사슬, 봉인 해시
    def guide_event(self, event: GuideIndexEvent) -> None: ...
    def find_guide(self, crop_profile_id: str, target_id: str, target_version: int, *,
                   allow_test: bool = False) -> GrowthGuide | None: ...
    def observations(self, crop_profile_id: str, *, protocol_hash: str | None = None,
                     real_only: bool = True) -> list[ObservationRecord]: ...
    def variance_priors(self, crop_profile_id: str, *, protocol_hash: str, layout_hash: str,
                        real_only: bool = True) -> dict[str, VariancePrior]: ...
```

`search_similar`(같은 작물 안에서 목표 조성 거리 순 결정론 정렬)는 다음 조각이다.

### 8.3 언제, 어떤 승인 뒤에

- **트리거**: GUIDE_RELEASE v1 승인 뒤(가이드 전체와 보고서만 모두) `e-archive`를 실행한다. 명령줄 `review-apply --kind GUIDE_RELEASE`는 승인 반영 뒤 이어서 `e-archive`를 부른다. 보관이 실패해도 승인 기록은 그대로이고, 사유를 보이며 `e-archive`로 다시 시도할 수 있다. 명세 L5 트리거 `DELIVERED`는 맞춤과 현장 검증 뒤의 상태라 범위 밖이므로, 연구실 자산을 잃지 않도록 GUIDE_RELEASED·REPORT_ONLY에서 보관한다(13.2).
- **보관 전 사슬 재검증**(하나라도 무효면 사유와 함께 거부, 감사 `E_KNOWLEDGE_REFUSED`): `verify_terminal`, 인계 동결 해시, A~E 승인 재해시(GUIDE_RELEASE, 모든 DATA_LOCK·INTERPRETATION·DESIGN), 원장 `verify`, 근거 DB v1·v2, 묶음 해시.
- 새 승인 종류는 없다. 성공하면 감사 `E_KNOWLEDGE_SAVED(entry_hash)`와 `e/knowledge_receipt.json`을 남긴다.
- **멱등**: 같은 `seal_hash`면 다시 쓰지 않는다. 내용이 다르면 새 항목으로 추가하고 덮어쓰지 않는다.
- **ADJUST_TARGET**: 목적 양식을 바꾸기 **전에** `e-archive --adjust-pending`으로 그때까지의 승인 산출물만 `ADJUST_PENDING`으로 보관한다.

### 8.4 다음 프로젝트 재사용 규칙

| 상황 | 재사용 |
|---|---|
| 같은 `crop_profile_id`, 같은 `target_id`·`target_version` | `find_guide`가 **GUIDE_RELEASE 승인된 최신 가이드 전체**를 돌려준다. 보고서만 항목, SUPERSEDED·STALE·WITHDRAWN은 제외한다. **`TEST_ONLY`는 `allow_test=True`일 때만** 돌려준다. 봉인 해시가 맞지 않으면 None과 경고. 다음 단계 `adapt_guide`는 함께 보관한 스냅숏만 쓴다(B17). 재사용 경로 자체(명세 B4·C11)는 범위 밖이고 조회 함수만 둔다 |
| 같은 작물, 다른 목표 | 잠금 원자료(모든 매핑 성분)로 새 목표의 거리, d_floor, `LOD_BOUND`를 미리 계산해 A 단계 실현 가능성 판정의 실측 입력으로 쓴다. `variance_priors`는 다음 프로젝트의 분산 사전 후보다(예시 ν₀ = 2를 대신할 수 있음). 판정과 거리 결과는 목표에 묶여 있으므로 재사용하지 않고 표시만 한다 |
| 같은 목표, 다른 품종·시설·측정 절차 | 문헌 층만 그대로 쓴다. 원자료는 할인한 사전 정보로만 쓴다(할인 규칙은 다음 프로젝트 설계에서 정한다) |
| 다른 작물 | 사전 정보로 쓰지 않는다(B20) |
| 시험 출처(VIRTUAL, SIMULATED, MOCK, FIXTURE, 예시 양식) | `real_only=True`·`allow_test=False`(기본)면 조회와 사전 정보에서 뺀다 |
| 이중 계산 | 이전 프로젝트 원자료를 가능도로 쓰면, 그 자료로 올린 v2 확실성은 사전에 쓰지 않는다(D 5.3) |
| 가이드 판 | 새 연구실 자료나 다른 `model_version`이면 새 판(v2)이다. 이전 판에는 `SUPERSEDED` 사건을 추가한다. 상위 승인이 무효가 된 판은 `STALE` 사건으로 표시한다(형식만 이번 범위) |

### 8.5 개인정보와 데이터 권리

- 관능 패널은 입력 단계부터 가명 부호만 쓴다. CSV 열이 고정이라 이름 열은 입력 단계에서 거부된다. 관능 스키마에 이름 필드가 없다.
- 승인 기록의 `reviewer`는 감사에 필요하므로 그대로 둔다. 연구실 내부 식별자를 권장한다. 외부 서비스로 보내지 않는다. 지식 DB는 연구실 내부 전용이다.
- 연구실 실험 자료는 연구실 소유이고 재사용을 기본 허용한다(`ASM:lab_data_ownership`, 명세 12.6 #6 미결, 확인 필요). E에는 농장주 자료가 없다. 나중에 들어오면 동의 범위(`ASM:data_rights`) 필터를 `observations`에 적용한다.

### 8.6 원본 보존

- 프로젝트 폴더 원본(원 CSV, 잠금 사본)은 지우지 않는다. 보관은 복사와 해시다.
- 동결 판정은 덮어쓰지 않는다. 다시 분석한 결과는 새 항목으로 둔다.
- 논문 원문은 A 단계 결정대로 이미 지웠다. 지식 DB에는 링크와 해시만 있다. GC-MS 장비 원파일은 범위 밖이다(CSV만).

---

## 9. 승인·버전·사슬·폴더·파일·번호 규칙

### 9.1 승인 종류와 버전 (새 종류는 명세 12종 안의 GUIDE_RELEASE뿐)

| 승인 | 버전 | 검수 대상(재해시) | 수정 항목과 별도 필드 |
|---|---|---|---|
| DESIGN(E 1단계) | **v(k+1)**(k = FINALIZE한 NEXT_ROUND 버전) | NEXT_ROUND v(k) ID, `d/round{k}/design.json`, `e/e_design.json`, `e/e_input.json` 해시, 동결 `handoff_hash`, `gate_hash`, 부호 대응표 해시 | 없음. 거부하고 `e-design`을 다시 돌린다 |
| DESIGN(E 연장) | **v(k+2)** | INTERPRETATION v(k) ID, `d/round{k+1}/design.json`, `e/e_design_2.json`. 연장 설계의 `next_round_review_id`(필수 필드)에는 NEXT_ROUND v(k)(FINALIZE) ID를 넣고, `preregistration.parent_interpretation_review_id`에 INTERPRETATION v(k) ID를 더한다. `StageE._artifact`는 이 두 값을 지금 승인과 대조한다 | 없음 |
| OPERATION_EVENT | n×100+i | B 규칙. 앞 승인은 그 작기의 E DESIGN | B 규칙 |
| DATA_LOCK | 전역 순번, 작기마다 1건 | B 묶음 + 관능·확인서·설정값 기록(4.5) | B 규칙(성분 매핑, 제외). 제외는 사전 등록 코드나 `POST_HOC`+사유(맹검 해제 뒤 새 제외는 모두 `POST_HOC`). 관능 행 제외도 `exclusions`(행 ID)로 받는다 |
| INTERPRETATION(E) | **v(k)**(연장 v(k+1)) | D 산출물(DESIGN ID, 잠금 ID, `report.json`, `judgments.json`, 원장 검사) + `e/verdict_<s>.json` + 관능 요약 + 판정 이력 | 없음 |
| GUIDE_RELEASE | **v1** | 모드(FULL / REPORT_ONLY), 상위 ID(NEXT_ROUND, E DESIGN·INTERPRETATION, TARGET v3, REQUIREMENTS), `handoff_hash` 또는 `stop_report` 해시, `growth_guide.json` 해시와 `stage_setpoints_hash`, 렌더 문서 해시, 문서별 `SlotDocument` 해시, 슬롯 표 해시, 검증 보고서, `DraftLink`, 플래그, 판정 이력, 요약지 해시 | 수정 항목 없음. 검수지 필드 `flag_acks`, `second_reviewer`. 계산 필드 `self_authored`(`_review_extra`), `override_of_recommendation` |
| EVIDENCE_TABLE v≥3, TARGET v≥4 | 거부(D와 같다) | — | — |
| NEXT_ROUND v ≥ k+1 | E는 만들지 않는다. D `_terminal()`이 뒤 차수 승인을 사슬 이상으로 본다 | — | — |

**`override_of_recommendation` 계산 규칙**: `verdict.recommendation ∈ {FULL, EXTEND, REPORT_ONLY}`와 GUIDE_RELEASE의 선택 모드를 비교해 `override_of_recommendation = (recommendation ≠ 선택 모드)`로 둔다. 권고 EXTEND에서 보고서만을 고른 경우가 여기에 해당하고 사유가 필요하다. E_CONFIRMED(권고 FULL)에서 보고서만으로 낮춘 경우는 이 필드와 **따로** `OVERRIDE_REPORT_ONLY` 플래그로도 구분한다.

**연장 차수 DESIGN 검수(`StageE._check_sheet`)**: D `_check_sheet`의 DESIGN v≥3 가지는 `_require("NEXT_ROUND", v−1)`과 `_deadline_problem(v−1, …)`(안에서 `_proposal(k+1)`을 읽음)을 부르므로 DESIGN v(k+2)에서는 NEXT_ROUND v(k+1)이 없어 실패한다. 그래서 `StageE._check_sheet`는 DESIGN v(k+2)에서 D 가지를 타지 않는다. E 검사(작기 시작 뒤 거부 `_started_runs_d(k+1)`, 수정 항목 없음, 승인이면 `_precheck_ledger(k+1)` 직접 호출, E 납기, 작기 상한, 결정표 허용)를 한 뒤 `StageC._check_sheet`(D의 상위)로 바로 넘긴다. StageC가 DESIGN v≥3에서 하는 일이 없는지와 D `apply_review`의 DESIGN v≥3 후처리(원장 등록) 밖에 NEXT_ROUND v(k+1)을 요구하는 곳이 없는지는 E10에서 확인한다. DESIGN v(k+1)은 NEXT_ROUND v(k)가 있으므로 D 가지를 그대로 탄다.

**승인 번호 선택(심사 충돌, 11장 #5★)**: D 번호대(DESIGN v(k+1), INTERPRETATION v(k), `d/round{k}/`)를 권장한다. 저장소 코드를 확인해 보니 이 선택이면 다음이 그대로 맞물린다.

- `StageD.apply_review`의 DESIGN v≥3 훅이 E 원장 예측을 등록한다.
- `_round_of_run`, `_shelf_treatments`, `review_owner`, `run_plan`이 `_all_d_runs`로 E 작기를 찾는다.
- `_approved`가 DESIGN 승인과 작기 시작 기록의 일치를 검사한다.
- `_invalid_chain`이 E 1단계 승인 무효를 보인다.

연장 차수에서는 위와 같이 `_check_sheet`의 DESIGN 가지와 `_mark_started`의 납기 분기를 E가 대신한다(3.8). 대안 v1001(별도 번호대)은 `apply_review`가 `_register_predictions(1000)`을 불러 **승인 기록을 저장한 뒤에 실패한다**. 그래서 `StageE.apply_review`가 D 후처리를 우회해야 하고, 가로챌 훅이 10개를 넘는다. D 재검수가 13.4의 전환 조건 가운데 하나를 바꾸면 분리형(13.4)으로 옮긴다.

**D 뷰 불간섭**: E 승인이 D의 `_terminal`, `_current_round`, `_invalid_chain`, `status`, `verify_terminal`을 바꾸지 않음을 시험한다(T19, 조각별로 나눔). INTERPRETATION에서 `meta_option`을 쓰지 않으므로 D가 그것을 NEXT_ROUND로 오인할 길이 없다.

**연장 차수 주의**: D `_invalid_chain`은 next_round 파일이 있는 차수만 훑으므로 k+1(연장) 승인을 보지 않는다. `StageE._e_invalid_chain()`(새)이 E 승인 전부(DESIGN v(k+1)·v(k+2), INTERPRETATION v(k)·v(k+1), E DATA_LOCK, GUIDE_RELEASE)를 따로 훑는다.

### 9.2 사슬 예 (D 9.2 예시에 이어서)

```
… INTERPRETATION v3 → NEXT_ROUND v4(FINALIZE) → handoff → e-gate → DESIGN v5 → 원장 등록
  → 작기 11·12(OPERATION_EVENT 1101~·1201~, DATA_LOCK 전역) → INTERPRETATION v4
  → (SEQ_*·연장: DESIGN v6 → 작기 13·14 → DATA_LOCK → INTERPRETATION v5)
  → GUIDE_RELEASE v1 → e-archive
STOP: NEXT_ROUND v4(STOP) → stop-report → e-gate(STOP) → e-guide(보고서만) → GUIDE_RELEASE v1 → e-archive
```

연구원 승인은 연장 없이 5건(예시, 이상 사건 제외)이다: DESIGN 1, 잠금 2, INTERPRETATION 1, GUIDE_RELEASE 1. 연장하면 4건이 더 든다. 관능은 작기 잠금에 합쳐 따로 받지 않는다.

### 9.3 무효화와 재해시

- D `_approved`가 그대로 하는 일: DESIGN은 B 재해시(`StageE._artifact`로 다시 계산)와 작기 파일의 `design_review_id` 일치 검사. INTERPRETATION은 재해시.
- `StageE._approved`가 더하는 일: **GUIDE_RELEASE를 확인할 때마다 지금 내용으로 다시 해시한다.** 그렇지 않으면 B가 검사 없이 통과시킨다. 산출물을 계산할 수 없으면 None이다(실패하면 닫는다). 공개 명령 1회 안에서만 쓰는 메모를 둔다(D 방식).
- `StageE._artifact`의 순서: DESIGN v(k+1)·v(k+2)이고 NEXT_ROUND v(k)가 FINALIZE면 E 산출물을 `super()`보다 **먼저** 돌려준다(D `_artifact`는 FINALIZE에서 예외를 낸다). INTERPRETATION v(k)·v(k+1)이면 `super()` 결과(또는 연장 차수는 E 직접 구성)에 `verdict`를 더한다. GUIDE_RELEASE면 `GuideReleaseBundle`. 나머지는 `super()`.
- 상위 승인(목적 양식, TARGET v3, 근거 DB v1·v2, C·D 해석 사슬, NEXT_ROUND FINALIZE, 인계 동결 해시)이 무효가 되면 E 산출물은 STALE이다(`CHAIN_INVALID`). 설정 내보내기, 작기 진행, 분석, 가이드 생성, 문서 묶음, 보관을 모두 멈춘다(H09). 원자료는 지우지 않는다.
- 원장을 공유하므로 원장 사슬이 깨지면 `check_gate`가 실패해 D INTERPRETATION 산출물(원장 검사 포함)의 해시도 바뀐다. 즉 D 사슬과 E 사슬이 함께 무효가 되어 **실패 쪽으로 닫힌다.** D 확인 차수와 같은 노출이다(13.1).

### 9.4 재잠금

| 시점 | 규칙 |
|---|---|
| 그 작기의 맹검 해제(`E_SENSORY_UNBLINDED`, 또는 그 단계의 첫 `E_VERDICT`) 전 | 자유롭게 다시 잠근다(B 규칙) |
| 맹검 해제 뒤, 그 단계 INTERPRETATION 승인 기록 전 | `--force-relock`과 사유가 필요하다. 이때 새로 더한 제외는 코드와 상관없이 모두 `POST_HOC`으로 취급해 넣은 판정과 뺀 판정이 모두 MEETS여야 한다(아니면 `SENSITIVITY_FLIP`). 이전 판정은 판정 이력으로 남긴다(5.3) |
| 그 단계 INTERPRETATION 승인 기록 뒤 | `--force-relock`, 사유, STALE 하류 목록 표시가 필요하다. 감사 `D_FORCE_RELOCK`(`_RelockMixin` 그대로, 하류 목록은 D `_relock_downstream`이 `_round_of_run`으로 계산). 새 제외는 위와 같이 `POST_HOC` |
| 연장 작기를 시작한 뒤의 1단계 작기 | 거부(연장 결정의 근거가 바뀐다. D의 "뒤 차수 활동" 규칙과 같다) |
| GUIDE_RELEASE 승인 기록 뒤 | force로도 거부한다. 새 자료는 새 가이드 판으로만 반영한다 |

구현: `StageE._relock_blocked(run)`(새 재정의). E 작기면 위 표로 판단하고, 그 밖은 `super()`다. D 원래 동작은 종료 파일 때문에 E 작기도 늘 막는다. C·D 작기는 E를 시작한 뒤 D 규칙(`_later_activity`)대로 막힌다.

### 9.5 멱등, 시작 뒤 재제안 거부, 종료 뒤 거부

- 같은 검수지를 다시 반영하면 기존 기록을 돌려준다(`_same_decision`은 `d/d_input.json`이 있는 프로젝트에서 이미 켜져 있다). E0에서 `_same_decision`이 `_review_extra`가 계산한 필드(`second_reviewer`, `self_authored`, `override_of_recommendation`)와 사유도 비교하게 넓힌다. 이 필드가 비어 있는 A~D 검수는 비교 결과가 지금과 같다(직렬화 불변 확인 포함). 그래서 GUIDE_RELEASE 검수지에서 `second_reviewer`나 사유만 바꿔 다시 반영하면 새 기록이 생긴다. 원장 등록, 렌더링, 보관도 같은 내용이면 다시 쓰지 않는다. 내용 해시에서 저장 시각을 뺀다.
- 첫 E 작기를 시작한 뒤에는 `e-design` 재제안과 DESIGN v(k+1) 재승인을 거부한다(D `_check_sheet`의 `_started_runs_d` 검사 그대로 + `StageE.propose_e_design`). 작기 시작은 관능·설정값 기록 입력도 포함한다(`StageE._run_starts` 재정의, 3.8). 연장 설계도 첫 연장 작기 시작 뒤에는 같다(`StageE._check_sheet`의 DESIGN v(k+2) 검사).
- `e-gate` 뒤에는 `handoff()`와 `stop_report()` 재실행을 거부한다.
- 그 단계 INTERPRETATION 승인 뒤에는 그 단계 `e-analyze` 재실행을 거부한다(거부된 경우는 다시 돌린다).
- GUIDE_RELEASE 승인 뒤에는 `e-design`, `e-extend`, `e-analyze`, `e-guide`, `doc-submit`, 재잠금, 관능 재등록을 거부한다.
- E를 시작한 프로젝트에서 B·C·D 산출물 재생성 명령은 이미 D 규칙(`_guard_upstream`, `_later_activity`)으로 거부된다.
- D 명령줄로 E 작기를 다루면 D `_artifact`가 FINALIZE에서 DESIGN v(k+1)을 거부하므로 승인 없음으로 실패한다. `herb_ai/stage_d/cli.py`에 "`herb_ai.stage_e.cli`를 쓴다" 안내를 더하는 것은 선택이다 **[D 변경 가능]**.
- 사유와 강행 값은 JSON 불리언과 비어 있지 않은 문자열이어야 한다. 실패하면 직전 결과를 그대로 둔다.

### 9.6 폴더와 파일

| 위치 | 내용 |
|---|---|
| `d/round{k}/design.json`, `d/round{k+1}/design.json` | E 1단계·연장 설계(`RoundDesign`). D 차수 파일 위치를 재사용한다 |
| `d/round{k}/report.json`, `judgments.json` | D 형식 참고 보고서(95%), 에이전트3 E 판정 기록 |
| `d/ledger.jsonl` | E 원장 예측(k, k+1차수) |
| `e/e_input.json`(+ `e_input.draft.json`) | E 입력 |
| `e/e_gate.json`, `e/e_design.json`, `e/e_design_2.json`, `e/verdict_1.json`, `e/verdict_2.json`, `e/verdict_history/`, `e/report_only.json`, `e/knowledge_receipt.json` | E 고유 산출물 |
| `e/run<n>/` | `cultivation.json`, `controller_config.json`, `sensory_key.json`, `sensory_sheet.csv`, `data/{harvest,gcms,sensory_scores,sensory_triangle,sensory_session,setpoint_log}.csv`, `data/lock_edits.json`, `data/lock_bundle.json`, `data/locks/v{m}.json` |
| `e/guide/` | `growth_guide.json`, `slots.json`, `drafts/{report,guide_text}.{agent3,researcher}.json`, `research_report.md`, `guide_text.md`, `validation.json`, `summary.json`, `release_bundle.json` |
| `runs/_knowledge/` | 8장 |

명세 6.9의 `runs/<run_id>/guides/`·`reports/` 위치와 다르다. 이 저장소의 프로젝트 폴더 관례를 따른다(13.2).

### 9.7 번호와 ID

| 대상 | 형식 |
|---|---|
| 설계 | `DSN-R{k}-{seq}`(D 규칙. 버려진 설계가 있으면 seq ≥ 2), 연장 `DSN-R{k+1}-{seq}` |
| 칸 | `R{k}-CTL`, `R{k}-CFM`(연장 `R{k+1}-…`) |
| 작기 계획 | `PLAN-R{k}-RUN{n}`(D `run_plan` 그대로) |
| 예측 | `PRD-R{k}-{TRT}-{지표}[-seq]` |
| 보고서, 효과, 비교 | `RPT-R{k}-001`, `EFF-E:R{k}:{TRT}:{결과}`, `CMP-D:R{k}:…`(D 규칙) |
| 숫자 | `N:R{k}:{TRT}:{지표}` |
| E 판정 | `EVD-R{k}-001` |
| 관능 | 근거 `MEAS:SENSORY:LOCK-…@v…:{run}:{session}`, 파생 `DRV:SENSORY-R{k}:{속성}`, 세션 `SNS-R{k}-RUN{n}-{i}`, 부호 3자리, 패널원 `P01`… |
| 설정값 기록 | `MEAS:SETPOINT:LOCK-…@v…:{선반}:{변수}` |
| 가이드 | `GG-{project_id}`, 변형 `V1`, 규칙 `FR-{변수}`, 목표 `TGT-{hash16}`, 한계 `LIM-{출처}-{번호}`, 초안 연결 `DL-S14-{seq}`·`DL-S15-{seq}`, 묶음 `REL-E-v{n}` |
| 지식 DB | `KN-{seq:06d}` |

D ID 규칙을 그대로 쓰므로 E ID가 "k차수"로 보인다. 그 차수가 E 확인 차수라는 것은 `RoundDesign.preregistration.stage="E"`와 `e/` 산출물로 표시한다. 문서 검증의 ID 마스킹 목록에 `EFF-E:`·`EVD-`·`MEAS:SENSORY:`를 더한다.

### 9.8 감사 사건

- E 고유: `E_GATE_VERIFIED`, `E_DESIGN_PROPOSED`, `E_SENSORY_CODES_ISSUED`, `E_SENSORY_SHEET_EXPORTED`, `E_SENSORY_IMPORTED`, `E_SETPOINT_LOG_IMPORTED`, `E_SENSORY_UNBLINDED`, `E_VERDICT`, `E_RAW_RECHECK`, `E_EXTENSION_PROPOSED`, `E_RUN_STARTED`(연장 작기), `E_GUIDE_BUILT`, `E_DOCS_DRAFTED`, `E_DOC_SUBMITTED`, `E_RELEASE_BUNDLED`, `E_REPORT_ONLY_BUILT`, `E_REPORT_ONLY_CHOSEN`, `E_KNOWLEDGE_SAVED`, `E_KNOWLEDGE_REFUSED`
- 재사용하는 D 기계는 D 이름(round_no=k)으로 남는다: `D_RUN_STARTED`(1단계 작기), `D_LEDGER_REGISTERED`, `D_FORCE_RELOCK`. 재사용의 대가이고 13장에 기록한다.

---

## 10. 가상 재배 시설 변경 (모두 가정값, `herb_ai`는 `virtual_farm`을 import하지 않는다)

| 변경 | 내용 |
|---|---|
| 관능 패널 `virtual_farm/sensory.py`(새) `VirtualPanel(truth, seed)` | 입력은 시료 부호와 그 시료의 참 조성·강도뿐이다(처리 이름은 받지 않는다). 같은 실행의 수확 계산에서 숨은 선반 참 조성을 메모리로 받고 상태 파일에는 쓰지 않는다. 품질 점수 = clip(반올림_0.5(10 − a·d_perc + b_p + ε), 0, 10), a = 2.0, b_p ~ N(0, 0.5²), ε ~ N(0, 0.8²). d_perc는 **숨은 냄새 기여 가중**으로 계산하고 이 가중은 목표 가중과 일부러 다르게 둔다(명세 9.9). 속성 점수 = μ_a + Σ_c L_{a,c}·clr_c + β_a·log 강도 + 패널원 편향 + 잡음. `TARGET_FIT`는 기술서 목표 강도와 속성 점수의 거리로 만든다. 이취 확률은 숨은 이취 성분 비중의 로지스틱 함수(기저 0.05). 삼점 정답 확률은 1/3 + 2/3·(1 − exp(−(δ/σ)²)) |
| 관능 가정값 파일 | `virtual_farm/truth/sensory/<crop_profile_id>.json`(새, 기본)과 관능 변형 `virtual_farm/truth/sensory/<crop_profile_id>.<변형>.json`: `n_panel`, `a`, `panelist_sd`, `noise_sd`, `hidden_odor_weights`, `attribute_loadings`, `off_odor_base`, `off_odor_compounds`, `triangle_sigma`, 보관 영향 계수. 속성 ID는 관능 절차 데이터와 같은 ID를 쓴다. 재배 정답 파일과 정답 변형은 그대로이므로 `truth_hash`가 바뀌지 않는다. 파일이 없으면 관능 출력이 없고 판정은 `HOLD_SENSORY_MISSING`이다 |
| 난수 | 관능 `default_rng([seed, 17])`, 삼점 `[seed, 19]`. 기존 `[seed, 7]`(수확), `[seed, 13]`(GC-MS), `[seed, 1000 + day]`(감시)는 손대지 않는다. 관능은 수확 출력에서 사후에 계산하므로 기존 출력은 바이트 단위로 같다. 부호 대응표는 가상 시설이 만들지 않고 Python 설계가 만든 파일을 읽는다 |
| 설정값 기록 | E 작기에만 `setpoint_log.csv`(적용값, 판독값)를 쓴다. 결함 주입 `setpoint_drift`(원적색 등)로 `HOLD_SETPOINT_RECORD`와 불일치를 시험한다 |
| 맹검 확인서 | 기본 `blind_ok = true`, 보관 온도는 관능 절차 데이터 값. 결함 주입 `blind_break`로 false를, `storage_breach`로 보관 이탈을 만들어 `HOLD_BLIND`·`HOLD_SENSORY_HANDLING`을 시험한다(가상 시설에서는 맹검 붕괴의 편향 자체를 자료로 탐지할 수 없으므로 확인서 규칙만 시험한다) |
| 포트 | `herb_ai/stage_e/ports.py`(새) `SensoryAdapter(Protocol)`: `evaluate(plan, code_map, protocol) -> list[dict]`. `VirtualPanel`이 구현한다. B `CultivationAdapter`는 바꾸지 않는다 |
| 실행 | `virtual_farm/run.py`는 `e/e_gate.json`이 있으면 `StageD` 대신 `StageE`(상위 집합)를 쓴다. E 작기면 `--sensory`로 수확 뒤 관능 CSV와 확인서를 만들어 `import_sensory`로 먼저 넣고, 그다음 측정 자료를 넣는다. 목표 조성은 목적 양식에서 넘긴다(`virtual_farm` 쪽이라 import 허용). 인자는 기존 `--truth-variant`를 그대로 쓰고, 관능 변형은 `--sensory-variant`(새)다. 관능 변형도 프로젝트 첫 E 작기에서 기록해 고정한다 |
| 정답 변형 고정 | `check_truth_variant`·`check_facility_seed`가 `rglob`이라 `e/run*/`에도 그대로 적용된다. 가상 시설로 C·D를 돌린 프로젝트에서는 C·D·E가 같은 정답이어야 한다. 변형을 E에서 바꾸는 예외는 두지 않는다 |
| 정답 변형 추가 | 아래 표. 재배 정답 변형은 기존 이름 규칙 `virtual_farm/truth/variants/<crop_profile_id>.<변형>.json`을 따른다 |

| 변형 | 종류 | 내용(가정) | 시험 |
|---|---|---|---|
| (기본) | 관능 기본 파일 | 관능이 GC-MS와 일치 | 정상 경로(T93) |
| `E_S1` | 관능 변형 | 숨은 냄새 가중이 다름 | `SENSORY_METRIC_MISMATCH` |
| `E_S2` | 관능 변형 | 확정 처리 영역에서 이취 발생 | 관능 FAIL, 가이드 0 |
| `E_F1` | 재배 정답 변형 | 확정 처리가 **참으로** 생체중 하한 아래(기존 설계안의 V1F와 같은 뜻) | 거짓 확정 |
| `E_F2` | 재배 정답 변형 | 확정 처리가 참으로 강도비 0.78(예시, 기준 살짝 아래) | 거짓 확정 |
| `E_B1` | 재배 정답 변형 | 확정 처리가 한 기준의 정확히 경계 | 거짓 MEETS율이 명목 수준 근처인지 |

- 관능 변형(`E_S*`)은 재배 정답을 바꾸지 않으므로 D 흐름 뒤 E 작기에 그대로 쓸 수 있다.
- 재배 정답 변형(`E_F*`, `E_B1`)은 D 흐름으로는 시험할 수 없다. 처음부터 그 변형으로 돌리면 D도 같은 정답으로 판정해 그 처리를 FINALIZE하지 않을 가능성이 크고, C·D 뒤에는 변형이 고정되어 바꿀 수 없다. 그래서 **FINALIZE 고정 장치**(합성 C·D 단위 요약, 인계 파일, 승인 사슬을 만들어 둔 장치. 가상 시설 정답 변형 기록 없음)에서 E 작기만 가상 시설로 돌린다. 그러면 E 첫 작기가 변형을 기록·고정한다.

D 운영 특성에서는 모든 처리가 참으로 충족해 거짓 FINALIZE를 잴 수 없었다(D 검수 5.2 #1). 이 변형들이 그것을 보완한다.

**운영 특성 도구 `tools/oc_stage_e.py`(새, 합격 시험이 아니라 측정)**

- FINALIZE 고정 장치 또는 합성 정답에서 E를 반복 모의한다. 반복 수는 판정이 가능한 크기로 정한다: 거짓 확정 변형(`E_F1`·`E_F2`·`E_B1`)은 2,000회, 나머지 변형은 200회(예시).
- 설계 선택지(`FIXED_2`, `SEQ_POCOCK`, `SEQ_OBF`)와 정답 변형마다 보고하는 값: P(E_CONFIRMED), 1단계 확정 확률, 거짓 확정율(`E_F1`·`E_F2`·`E_B1`), P(HELD), 연장 사용률, 관능 관문 통과율(품질×이취 결합), 패널 인원별 통과율, `VARIANCE_STRESS`를 차단으로 둘 때와 아닐 때의 차이. 모두 Wilson 95% 구간과 함께 낸다.
- 목표(예시): `E_F*`와 `E_B1`의 거짓 확정 점추정 ≤ 0.025(한쪽 명목 수준)이고 Wilson 95% 상한 ≤ 0.05. 참고: 200회에서 명목값과 같은 5/200도 Wilson 상한이 약 0.057이라 판정할 수 없고, 1,000회에서 25/1000이면 상한 약 0.037이다.
- 결과는 `docs/reviews/`와 `docs/STATUS.md`에 적고, 요약은 DESIGN 검수지에 보인다(3.4 #14).

---

## 11. 잠정 결정 표 (모두 사용자 확인 전, ★ = 구현 전에 꼭 묻는다)

| # | 결정 | 권장값 | 이유 |
|---|---|---|---|
| 선행★ | D 잠정 결정 확정 | D 11장 #1(예시 목표로는 FINALIZE 불가, d_floor ≈ 1.99 > 0.5), #2, #5(충족 정의), #7(판정 구간), #25(E 형태), 대리 모델 치우침, 처리 등록부 격자 반올림(ROB-07), 막다른 길 복구 절차, `HandoffE`·`stop_report` 형식 고정 | E가 D 접점 위에 선다. 예시 양식으로는 E 데모 경로가 없으므로 E 시험은 `REACHABLE_FORM`으로 한다 |
| 1★ | E 작기 수와 형태(단계안 7장 "1회"와 다름) | 1작기 거부. `FIXED_2`(95%, 약 135일)를 먼저 구현하고, 연장형 잠정 기본값은 `SEQ_POCOCK`(1·2단계 약 97.1%, Lan-DeMets 소비, 약 270일). `SEQ_OBF`는 1단계 확정 확률이 사실상 0(강도비 1.2에서 약 0.40, 생체중 55 g에서 약 0.65, 결합 약 0.07 이하)이라 비권장. 대안 `FIXED_4`도 함께 묻는다. 보정 없는 연장은 금지. `SEQ_*`는 납기가 2 × 135 + 14일을 허용할 때만 | 1작기는 구조상 HELD다. 연장을 사전 등록하지 않으면 선택적 연장이 거짓 확정을 늘린다. 운영 특성 결과로 확정한다 |
| 2★ | 관능 방법과 합격에서의 역할 | 관행 대비 비열등 관문(품질·전형성, 이취, 여유 1.0점, 작기별 일관성). **관문 구간은 단계와 상관없이 95% 고정**(안전 관문, 거짓 확정 상한은 계측이 맡음). 기술서 적합도·삼점·속성은 정보. 늘 실시, 끄는 선택지 없음. 목적 양식 `sensory_required`는 그대로 | 기준 시료가 없는 성분 사양 목표라 절대 유사도 척도는 비교 대상이 비어 있다. 99.5%를 쓰면 14명 패널도 결합 통과가 크게 떨어진다. 명세 P3·12.6 #4 미결. 양식을 고치면 A~D 사슬이 무효가 된다 |
| 3★ | 관능 패널 인원 | 14명(예시, 95% 품질×이취 결합 통과 약 0.87). 등록 < 8명이면 E 입력 거부, 8~13명이면 `PANEL_SMALL` | 5명이면 결합 통과 약 0.16, 12명이면 약 0.78(가정 계산, 작기별 일관성 조건 전). 연구실 운영 부담과 맞바꾼다 |
| 4★ | 확인 안 됨일 때(관능 불일치·BORDERLINE·HELD) 조건부 가이드 | 허용하지 않는다. 보고서만 낸다 | 주 목적 변형은 `MEASURED_CONFIRMED`여야 한다. 조건부 가이드는 거짓 확정의 통로다 |
| 5★ | E 승인 번호와 원장 | DESIGN v(k+1)·INTERPRETATION v(k), `d/round{k}/`, 원장 `d/ledger.jsonl` 공유. 연장 차수의 DESIGN 검수와 작기 시작 검사는 E가 대신한다. 대안: v1001부터와 `e/ledger.jsonl` 분리(13.4) | 코드 확인: D `apply_review` 훅과 `_all_d_runs` 기계가 그대로 맞물린다. v1001은 승인 저장 뒤 원장 등록이 실패하고 가로챌 훅이 10개를 넘는다. 원장 공유의 노출(E 원장이 깨지면 D 사슬도 무효)은 실패 쪽으로 닫히며 D 확인 차수와 같다. 심사 하나는 분리를 권했으므로 묻는다 |
| 6 | 다음 경로 결정 방식 | Python 사전 등록 결정표. 연구원은 낮추기(보고서만)와 연장 설계 승인만. INTERPRETATION에 `meta_option`을 쓰지 않는다 | 확인되지 않은 것을 확정으로 올리는 길을 없앤다. `_next_round_fields`를 넓히지 않고 D 오인 위험을 없앤다 |
| 7 | 판정 계산 위치 | `stage_e/judge.py`(단계 수준, E 4단위 합동, 보류 세 갈래). D 부품은 `d_adapter.py` 경유. `FIXED_2` 95%에서 D `analyze_round`와 일치하는 회귀 시험 필수(향 거리는 D 호환 모드) | `analyze_round`는 여러 차수 합동 판정을 받지 않는다 |
| 8 | 판정 분산 | C·D 합동 동결(DESIGN 해시 포함) + 모든 단계 부풀린 분산 민감도 + 연장 뒤 E 잔차 진단 + 민감도 판정 | 사후 조정 여지를 없앤다. 1단계는 E 잔차 자유도가 0이고 연장 뒤 진단도 검출력이 낮다 |
| 9★ | `GuideScope` | STANDARD, `farm_class_id=None` + 한계 문장. 대표 농장 사양 프리셋을 만들지 묻는다 | 프리셋이 없다(명세와 다름) |
| 10★ | 재배 방식 | E 입력 필수 USER_INPUT. 없으면 가이드 생성 보류. 실제 연구실 값을 묻는다 | 저장소에 필드가 없고, 시설 양식을 고치면 B 해시가 바뀐다 |
| 11 | `expected` 출처와 값 구분 | E 자료만 쓴 측정 모형 80% 예측 구간. 값 구분은 `derive` 규칙(분산 사전이 섞이면 ASSUMED). 원장 예측은 보고서와 SURPRISE에만. `constraint_probs`는 비운다 | 승자의 저주, 대리 모델 치우침, 작은 단위 수의 과신, 저장소 값 구분 규칙 |
| 12 | `stage_recipe` | `stage: str`(작물 데이터), 기본 1단계 `WHOLE_CYCLE`. 다단계는 데이터가 있을 때만(값 동일, 육묘 제외, 한계 문장) | 설정값이 작기 내내 하나다 |
| 13 | 목표 키 | `target_id = TGT-` 내용 해시(16자), `target_version = 1`(같은 계보 조정 때만 올림), TARGET v3 승인 ID는 `evidence_ids` | 저장소에 `TargetSpec`이 없다. 프로젝트를 넘는 재사용 조회 |
| 14 | 원장 SURPRISE, `CONTROL_DRIFT` 등 | 확인 필요(GUIDE_RELEASE `flag_acks`). 자동 차단은 `HOLD_*`·`SENSITIVITY_FLIP`·`E_LEDGER_SURPRISE_FAVORABLE`(원자료 대조 실패)·`CHAIN_INVALID`만 | 측정이 판정의 근거이고 예측은 경보용이다(명세 F3과 다름). 유리한 방향 SURPRISE는 자료 오류 가능성이 가장 크다 |
| 15 | 모델 없을 때 원장 예측 | 측정 기반 대체 예측(목표 성분 Δlog만, `preregistration.metrics`도 같은 목록) + `PREDICTION_FALLBACK`(D 자료라 치우침 표시) | "실행 전 예상 등록"을 빈 예측으로 우회하지 않는다 |
| 16★ | GUIDE_RELEASE 승인자 | 1인. 연구원 직접 작성이고 작성자 = 승인자면 두 번째 승인자나 사유. `DELIVERABLE` 등급에서 2인 승인을 켤지 묻는다 | 명세 0.3.8·12.6 #7 미결. 외부로 나가는 유일한 산출물이다 |
| 17 | 문서 숫자 방식 | 명세 AG6 슬롯 + 결정론 뼈대·표·배너. S14·S15 REQUIRED. 판정 기록만 D 숫자 대조 방식 | 결과 문서는 0.3이 우선한다. 농장주 문서는 더 엄격해야 한다 |
| 18 | 합성 근거 0건 | 결정론 표 행 "합성 근거 없음"으로 필수 절을 채운다 | 실제 문헌을 쓴다 |
| 19 | 시험용 가이드 | 만들고 승인할 수 있다. `TEST_ONLY`, 배너, `TEST_PROVENANCE` 확인, 지식 DB 재사용 기본 제외 | 지금 근거와 시설이 모두 가짜·가상이다 |
| 20 | 지식 DB 위치와 시점 | `runs/_knowledge/`, GUIDE_RELEASE 승인 뒤(보고서만 포함), 사슬 재검증 실패 시 거부. ADJUST_TARGET은 `--adjust-pending`. 새 승인 없음 | 명세 6.9·AG16. L5 `DELIVERED`와 다르다 |
| 21★ | 근거 표 갱신(EVIDENCE_TABLE v3)과 요인 추가 | 둘 다 E에서 하지 않는다. 지식 DB 실측 층과 새 프로젝트(A 단계)로 넘긴다. D 구현 결정 #29("요인 추가와 근거 표 갱신은 E로 넘긴다", 단계안 6장) 문구를 이에 맞게 고칠지도 함께 묻는다 | 조합 처리는 문헌 조건이 아니다(D 11장 #22). D가 v3를 거부한다. 이중 계산 방지. 두 결정 문서가 지금 서로 다른 말을 한다 |
| 22 | GC-MS 시료 라벨 부호화(분석자 맹검) | 권장(선택) | 분석 단계의 처리 인지를 줄인다 |
| 23 | 관능 시료와 시점 | 선반당 GC-MS 여집합 6주 합성 시료, 수확 뒤 24시간 안(예시). 보관 온도·시간은 작물 데이터(저온 민감 작물은 상온에 가까운 보관이나 즉시 평가를 기본값)이고 확인서에 기록 | 측정 절차서를 바꾸지 않는다. `ASM:measurement_timepoint = HARVEST`. 보관 조건이 관능 점수를 바꿀 수 있다 |
| 24 | 관능 근거 ID | `MEAS:SENSORY:…`(기존 MEASURED 접두어) | `Quantity` 규칙을 바꾸지 않는다 |
| 25 | 데이터 권리 | 연구실 자료 재사용 기본 허용(`ASM:lab_data_ownership`), 패널 가명 | 명세 12.6 #6 미결 |
| 26★ | 납기 | 없으면 생략한다. 있으면 DESIGN 승인·첫 작기 시작·연장 제안 때 검사한다(`FIXED_2` 135 + 14일, `SEQ_*` 2 × 135 + 14일, 예시) | D 3.5에서 묻기로 했으나 아직 묻지 않았다 |
| 27 | 다음 단계용 공용 부품 | `expand_stage_setpoints`, `ExportFile`, `domain/guide.py`, `reporting/`을 공용으로 둔다 | 농장 맞춤판이 같은 변환과 렌더러를 쓴다 |
| 28★ | 부풀린 분산 민감도(`VARIANCE_STRESS`, 2배, 예시)의 역할 | 잠정: 모든 단계에서 계산하고 결론이 바뀌면 확인 필요 플래그. 차단으로 둘지 묻는다 | R4 방어의 실효는 이것뿐이다. 차단이면 검출력이 크게 준다(`FIXED_2` 강도비 1.2 약 0.95 → 0.72, 대략값). 운영 특성 도구로 함께 잰다 |
| 29 | 맹검 해제 뒤 재잠금과 제외 | 맹검 해제 뒤 재잠금은 INTERPRETATION 승인 전이라도 force와 사유, 새 제외는 모두 `POST_HOC`, 판정 이력 보존 | 판정과 처리 이름을 본 뒤의 사후 제외를 막는다 |
| 30 | 관능 부호의 난수 | 운영체제 난수, 대응표 파일과 해시로 재현 | 공개 시드로 만들면 누구나 대응표를 다시 계산할 수 있다 |

---

## 12. 구현 계획

### 12.1 순서 (조각마다 시험을 통과한 뒤 다음으로, 조각마다 `docs/reviews/` 기록)

| 조각 | 내용 | 끝 조건 |
|---|---|---|
| E0 출력 불변 리팩터 | `ReviewKind`에 `GUIDE_RELEASE`. `ReviewRecord.self_authored: bool = False`, `second_reviewer: str \| None = None`(기본값은 직렬화에서 뺀다). `_next_round_fields`가 GUIDE_RELEASE에서 `flag_acks`만 허용(`meta_option`·`meta_target`은 계속 거부). `_same_decision`이 `_review_extra` 계산 필드와 사유를 비교(빈 경우 기존과 같음). B `apply_review`가 검수지 추가 키(`second_reviewer`)를 어떻게 다루는지 확인하고 `_review_extra` 경로로 넣는다 | 기존 시험 전부 통과, A~D `reviews.json`과 근거 DB 승인 사본 바이트 불변(T01·T02·T03) |
| E1 도메인 | `domain/round_e.py`, `domain/guide.py`, `domain/documents.py`, `domain/knowledge.py`(모두 새)와 스키마 시험 | T04·T05 |
| E2 시작 게이트와 뼈대 | `StageE(StageD)`: `e_input`, `e_gate`(FINALIZE·STOP 변형, 패널 등록 인원), `handoff`/`stop_report` 재실행 거부, `_e_invalid_chain`. `d_adapter.py`. 고정 장치는 `tests/test_stage_d.py`의 `flow`를 복사하고 도달 가능 양식을 쓴다. 합성 FINALIZE 고정 장치(10장)도 여기서 만든다 | T06~T12 |
| E3 E 설계 | `propose_e_design`, `_e_run_start`, `stage_e/design.py`, `stage_e/stages.py`, `d_adapter.plan_preview`, 분산 동결, 사전 등록, 원장 예측(초안 대조, 대체 예측), 부호 대응표(운영체제 난수), `_artifact`·`_check_sheet`(DESIGN v(k+1)) | T13~T20(T19는 DESIGN v(k+1) 부분) |
| E4 작기·관능 입력 | `ERunScope`: `run_scope`, `_mark_started`(E 검사), `export_config`(문구, 해시, readback), `import_sensory`, `import_setpoint_log`(작기 시작 검사), `StageE._run_starts`, 입력 순서, `_measurements`, `_lock_bundle`, `apply_review`, `_relock_blocked`. `virtual_farm/sensory.py`, `run.py`를 `StageE`로 | T21, T23~T32, C·D 출력 불변 |
| E5 판정 | `stage_e/judge.py`, `sensory.py`, `verdict.py`, `sequential.py`, `analyze_e`(D 형식 보고서 + `verdict` + 판정 이력), 에이전트3 판정 기록 감싸개 → INTERPRETATION v(k) | T22, T33~T45 |
| E6 운영 특성 | `tools/oc_stage_e.py`, 정답 변형과 관능 변형. **결과를 보고 ★1·★3·★28 기본값을 다시 검토한다** | 운영 특성 결과 기록(시험 번호 없음, `docs/reviews/`) |
| E7 가이드 조립 | `stage_e/guide.py`, `playbook.py`, `provenance.py` | T46~T56 |
| E8 문서 층 | `reporting/units.py`·`sections.py`·`slotcheck.py`·`render.py`·`templates.py`, `stage_e/slot_table.py`, 데이터 사전(허용 리터럴, 과잉 표현), 회귀 말뭉치 | T57~T64 |
| E9 에이전트3과 발행 | 스키마, 프롬프트, 모의 분기, `agents/agent3_analysis.draft_report`·`draft_guide_text`, `llm/grounding.check_slot_draft`, `stage_e/slots.py`, `e-guide`, 연구원 작성 경로, GUIDE_RELEASE, 보고서만 경로(D STOP, E 확인 안 됨, 연구원 낮춤) | T65~T76 |
| E10 연장 | `e-extend`, `design.e_runs(stage=2)`, DESIGN v(k+2)(`StageE._check_sheet`의 D 가지 우회), 연장 작기 시작(`ERunScope._mark_started`의 NEXT_ROUND 없는 경로), INTERPRETATION v(k+1), α 소비 수준, 단위 포함 규칙, 분산 진단 | T77~T80 |
| E11 지식 DB | `knowledge/store.py`, `e-archive`, `find-guide`, 가이드 색인 사건 | T81~T88 |
| E12 마무리 | 명령줄, 종단 시험, 실제 API 시험, `docs/STATUS.md`·`docs/reviews/` | T89~T100 |

매 조각마다 `python -m pytest -q`, `python tools/check_concept_terms.py`, `git diff --check`를 돌린다. 회귀 시험은 수정 전 코드에서 실패하는지 되돌려 확인한다.

### 12.2 도메인 클래스 (모두 `extra="forbid"`, `allow_inf_nan=False`, 예시 수치에 `is_example=True`)

**`herb_ai/domain/round_e.py`(새)**

| 클래스 | 필드 |
|---|---|
| `SensoryAttribute` | `attribute_id`, `label_ref`, `role: Literal["GATE_QUALITY","GATE_OFF_ODOR","TARGET_FIT","DESCRIPTIVE"]`, `linked_compound_ids: list[str]` |
| `DescriptorItem` | `descriptor_id`, `text`, `target_intensity: float(0~10)`, `evidence_ids: list[str]` |
| `PanelistRegistration` | `code(^P\d{2}$)`, `screening_passed: bool`, `trained_on: str`(훈련 기록 문서 ID). 이름 필드 없음 |
| `SensoryProtocol` | `protocol_id`, `attributes: list[SensoryAttribute]`, `descriptor_sheet: list[DescriptorItem]`, `scale_min=0.0`, `scale_max=10.0`, `scale_step=0.5`, `replicates=2`, `triangle_sets=2`, `ni_margin=1.0`, `off_odor_margin=1.0`, `gate_level=0.95`, `panel_min=8`, `panel_recommended=14`, `min_present_share=0.8`, `max_hours_after_harvest=24`, `sample_prep{plants_per_shelf: 6, leaf_position, grams_per_presentation, serving_temp_c, storage_temp_c, storage_max_hours}`(보관 값은 작물 데이터), `consent_procedure_id`, `is_example=True` |
| `StageDef` | `stage: str`, `day_from: int`, `day_to: int`, `in_lab_run: bool`, `is_example` |
| `DocumentSettings` | `max_dropped_share=0.3`, `literal_allowlist: list[str]`, `overclaim_words: list[str]` |
| `EInput` | `design_option: Literal["FIXED_2","SEQ_POCOCK","SEQ_OBF"]`, `max_runs_e`, `sensory: SensoryProtocol`, `panel: list[PanelistRegistration]`, `cultivation_method: str \| None`, `cultivation_method_evidence: list[str]`(`ASM:` 필수), `stage_defs: list[StageDef]`, `setpoint_verification: dict[str, Literal["MONITORED","READBACK","MANUAL_RECORD"]]`, `exclusion_codes: list[str]`, `documents: DocumentSettings`, `guide_scope: GuideScope`, `e_stage_days=135`, `report_days=14`, `mc_draws_stage1=20000`, `variance_stress_factor=2.0`, `is_example=True` |
| `SensoryScoreRow`, `TriangleRow`, `SessionAttestation`, `SetpointRecordRow` | 4.5 열과 같다 |
| `SensoryKey` | `run_no`, `codes: dict[str, {shelf_id, arm_id}]`, `triangle_sets: list[{set_id, codes, odd_code}]`, `presentation: dict[str, list[str]]`, `plants: dict[str, list[str]]`(선반별 관능 식물) |
| `EGateResult` | `ok`, `source: Literal["HANDOFF","STOP_REPORT"]`, `k`, `finalist_id`, `handoff_hash`, `checks: list[{check, ok, detail}]`, `abandoned_design: {design_id, run_nos} \| None` |
| `EDesignExtra` | `design_id`, `e_stage: Literal[1,2]`, `design_option`, `e_input_hash`, `handoff_hash`, `gate_hash`, `variance_frozen{omega2, psi2, sigma_run2, df, hash}`, `level_rule{spending: Literal["NONE","POCOCK","OBF"], alpha_one_sided, nominal_levels, info_definition}`, `sensory_level`, `stage_setpoints_hash`, `gcms_preview: dict[int, list[str]]`, `sensory_protocol_hash`, `sensory_key_hashes: dict[int, str]`, `preregistration_e: dict`, `stage1_inclusion_rule: dict`, `decision_table: list[dict]`, `setpoint_verification`, `exclusion_codes`, `oc_summary: dict \| None`, `deadline_check: dict \| None`, `max_runs_e`, `trace` |
| `SensoryResult` | `attributes: dict[str, {diff: Interval, per_run: dict[int, float], n_panelists}]`, `target_fit{cfm: Interval, vs_control: Interval} \| None`, `triangle{n_first, correct_first, p_value_first, per_run, n_all, p_value_betabinomial}`, `off_odor{diff: Interval, share_cfm, share_ctl}`, `gate: Literal["PASS","BORDERLINE","FAIL","HELD"]`, `gate_trace`, `hold_reason`, `attestation_status`, `flags` |
| `EArmResult` | `arm_id`, `treatment_id`, `units_valid`, `shelves`, `n_gcms`, `n_gcms_planned`, `aroma_distance`·`fresh_weight`·`intensity_ratio: Interval \| None`, `acceptance`, `acceptance_trace`, `hold_reason`(계측), `setpoint_hold`, `sensitivity: list[{name, status, detail}]` |
| `EFlag` | `code`, `blocking: bool`, `ack_required: bool`, `detail` |
| `EVerdict` | `verdict_id`, `round_no`, `e_stage`, `level`, `info_fraction`, `report_id`, `arms: list[EArmResult]`, `sensory: SensoryResult`, `combined: Literal["E_CONFIRMED","BORDERLINE","FAILS","HELD"]`, `combine_trace`, `outcome_class`, `flags: list[EFlag]`, `allowed_paths: list[str]`, `recommendation: Literal["FULL","EXTEND","REPORT_ONLY","HALT"]`, `numbers: dict[str, float]`, `effects`, `ledger_scoring: list[dict]`, `raw_recheck: dict \| None`, `control_drift`, `d_e_consistency`, `distance_dominance: float \| None`, `nontarget_table`, `variance_used_hash`, `data_lock_ids`, `history_refs: list[str]`, `is_example` |
| `ReportOnlySummary` | `source: Literal["D_STOP","E_NOT_CONFIRMED","RESEARCHER_CHOICE"]`, `reason_code`, `budget: dict`, `history: list[AcceptanceEntry]`, `control_meets: bool \| None`, `best_treatment{id, setpoints, status_slot} \| None`, `e_verdict_id \| None`, `statements: list[str]`, `limitations: list[str]` |
| `GuideApprovalRefs` | `requirements_review_id`, `target3_review_id`, `next_round_review_id`, `design_review_ids: list[str]`, `interpretation_review_ids: list[str]` |
| `GuideReleaseBundle` | `bundle_id`, `mode: Literal["FULL","REPORT_ONLY"]`, `upstream: GuideApprovalRefs`, `handoff_hash \| None`, `stop_report_hash \| None`, `guide_hash \| None`, `stage_setpoints_hash \| None`, `documents: list[DocRef]`, `slot_table_hash`, `draft_links: list[DraftLink]`, `validation_hash`, `flags: list[EFlag]`, `release_limitations: list[str]`, `banners`, `summary_hash`, `verdict_id \| None`, `verdict_history_hashes: list[str]` |

**`herb_ai/domain/guide.py`(새, 명세 8.1 위치)**

| 클래스 | 필드 |
|---|---|
| `QuantityRange` | 6.6 |
| `ObjectiveSpec` | `objective_id`, `direction: Literal["MAX","MIN"]`, `weights: dict[str, float]`, `params: dict[str, float]`, `yield_floor_g_per_plant`, `is_example` |
| `StageSetpoints` | `stage: str`, `start_day`, `end_day`, `setpoints: dict[str, Quantity]`(SETPOINT만) |
| `EquipmentRequirement` | 명세 그대로 |
| `GuideScope` | 명세 그대로(STANDARD에서 `farm_class_id=None` 허용, CUSTOM이면 `target_farm_ids` 1개 이상) |
| `ConfirmationSummary` | 6.3 |
| `GuideVariant` | 명세 필드 + B12(`observed`, `sensory_confirmed`) + `stage_setpoints_hash`, `confirmation`. `expected`·`observed`는 `dict[str, QuantityRange]` |
| `ValidityDomain` | 명세 필드 + `cultivar`, `facility_id`, `tank_per_shelf`, `plants_per_shelf`, `facility_layout_hash` |
| `FarmerRule` | 명세 필드 + `variable`, `tolerance: Quantity \| None`, `persist_days: int \| None` |
| `FieldValidationProtocol` | 명세 필드 + `basis` |
| `AnchorReference` | `source: Literal["STANDARD_PRACTICE"]`, `treatment_id`, `stage_recipe`, `observed: dict[str, QuantityRange]` |
| `ProvenanceGrade` | `cultivation`, `cultivation_variant`, `researcher`, `llm`, `llm_models: list[str]`, `evidence` |
| `GrowthGuide` | 명세 필드 + `anchor`, `provenance_grade`, `delivery_status: Literal["TEST_ONLY","DELIVERABLE"]`, `is_example` |
| `ExportFile` | `export_id`, `target: Literal["LAB_RUN","FARM"]`, `path`, `content_hash`, `source_approval: dict`, `stage_setpoints_hash` |

**`herb_ai/domain/documents.py`(새, 명세 8.1 위치)**

| 이름 | 필드 |
|---|---|
| `SLOT_REF_PATTERN` | 명세 정규식 |
| `CaveatCode` | `Literal["EXAMPLE","ESTIMATED","ASSUMED","FIELD_VALIDATION","LAB_OBSERVED","VIRTUAL","MOCK","PYTHON_VERDICT"]` |
| `QuantitySlot` | `slot_id`, `shape: Literal["POINT","RANGE"]`, `quantity: Quantity \| None`, `range: QuantityRange \| None`, `digits`, `caveats: list[CaveatCode]`, `source_path`, `sections: list[str]`, `is_example` |
| `VerdictSlot` | `slot_id`, `code`, `evidence_ids`, `caveats`, `source_path`, `sections`, `is_example` |
| `SlotTable` | `quantities`, `verdicts`, `compounds: list[str]`, `allowed_by_section: dict[str, list[str]]` |
| `SectionSpec` | `section_id`, `title`, `required: bool`, `deterministic_fill: bool`, `allowed_prefixes` |
| `SlotSentence`, `SlotSection` | `{sentence_id, text, claim_type, evidence_ids}`, `{section_id, variant_id, sentences}` |
| `SlotDocument` | `doc_id`, `doc_kind: Literal["RESEARCH_REPORT","GUIDE_TEXT"]`, `mode: Literal["FULL","REPORT_ONLY_E","REPORT_ONLY_STOP"]`, `sections`, `source_hash`, `author_kind: Literal["AGENT3","RESEARCHER","SIMULATED_RESEARCHER"]`, `author: str \| None` |
| `ValidationReport` | `kept: int`, `removed: list[{sentence_id, reason_code}]`, `errors`, `status: Literal["OK","H10"]`, `reason_counts` |
| `DocRef`, `DraftLink` | `DocRef{doc_id, doc_kind, md_path, slots_path, content_hash, author_kind, self_authored, provenance_ref, validation_ref}`, `DraftLink{link_id, slot_id, source_artifact_ids, draft_artifact_id, supersedes}` |

**`herb_ai/domain/knowledge.py`(새)**: `DataRights`, `KnowledgeManifest`, `KnowledgeIndexEntry{seq, prev_hash, entry_hash, project_id, manifest_hash}`, `GuideIndexEvent{guide_id, version, event, crop_profile_id, target_id, target_version, bundle_hash, delivery_status, review_id, prev_hash, entry_hash}`, `ObservationRecord`, `VariancePrior`, `ArchiveInput`.

### 12.3 결정론 모듈 (`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 전이적으로도 import하지 않는다. pipeline·slots·cli를 불러오지 않는다)

| 파일(새) | 공개 함수 |
|---|---|
| `herb_ai/stage_e/d_adapter.py` | D 내부 호출 모음 **[D 변경 가능]**: `confirm_layout`(→ `layout.confirm_runs`, 1단계만), `plan_preview`(승인 없이 `run_plan`과 같은 입력으로 B `make_plan`), `sample_plan`, `plan_hash`, `pooled_variance`, `unit_summaries`, `round_fit`, `distance_interval`, `d_seed`(D 호환 모드 난수), `predict_point`, `number_table_d`, `analyze_round_d`, `mark_started_ext`(연장 작기용 DESIGN·G-LEDGER·기록 검사) |
| `herb_ai/stage_e/design.py` | `e_runs(arms, shelves, run_start, k, seed, stage)`(stage 2는 1단계 표를 뒤집음), `sensory_plants(preview) -> dict[str, list[str]]`(GC-MS 여집합), `make_sensory_key(run, plants, panel, rng) -> SensoryKey`(rng는 운영체제 난수, 시험에서 주입), `williams_orders(panel, n_samples, rng)`, `triangle_sets(panel, sets, rng)`, `freeze_variance(units, prior) -> dict`, `fallback_predictions(units, variance, finalist, control, metrics) -> list[dict]`, `decision_table(option) -> list[dict]`, `build_e_design(...) -> tuple[RoundDesign, EDesignExtra]` |
| `herb_ai/stage_e/stages.py` | `to_stage_setpoints`, `expand_stage_setpoints`, `stage_setpoints_hash`, `VARIABLE_UNITS` |
| `herb_ai/stage_e/sequential.py` | `spending(option, t) -> float`(Lan-DeMets Pocock형·O'Brien-Fleming형), `stage_level(option, stage, info_fraction) -> float`, `t_bound(level, df) -> float` |
| `herb_ai/stage_e/sensory.py` | `validate_rows(rows, key, protocol, panel, run_no) -> None`(위반이면 ValueError), `decode(rows, key) -> list[dict]`, `panel_differences(decoded, attribute, level)`, `target_fit(decoded, level)`, `triangle(rows, key)`(첫 세트 이항, 베타이항), `off_odor(decoded, level)`, `attestation_check(attest, protocol, has_rows) -> list[str]`, `gate(result, protocol, attest, panel) -> tuple[str, list[str]]`, `metric_mismatch(result, gcms_contrasts, protocol) -> list[str]`, `sensory_numbers(result, k, trt) -> dict[str, float]`. import: `domain`, `stage_d.stats` |
| `herb_ai/stage_e/judge.py` | `e_intervals(units, variance, arm_of, form, level, draws, rng) -> dict`, `judge_arm(...) -> EArmResult`(`acceptance.acceptance_status`·`hold_reason` 호출, 계측 보류만 넘김), `variance_stress(...)`, `variance_check(...)`, `sensitivity(...)`, `control_drift(...)`, `d_e_consistency(...)`, `nontarget_table(...)`, `comparisons(...)`, `raw_recheck(...)` |
| `herb_ai/stage_e/verdict.py` | `combine(instrument, sensory, setpoint_hold) -> tuple[str, list[str]]`, `e_flags(...) -> list[EFlag]`, `classify(combined, holds, flags, stage, option, extension_left, deadline_ok) -> tuple[str, list[str], str]`(결과 분류, 허용 경로, 권고), `confirmed(verdict, chain_ok, setpoints_ok) -> bool`. import: `stage_d.acceptance` |
| `herb_ai/stage_e/summary.py` | `report_only_summary(...) -> ReportOnlySummary` |
| `herb_ai/stage_e/guide.py` | `build_guide`, `target_key`, `primary_variant`, `anchor_reference`, `expected_ranges`, `observed_ranges`, `validity_domain`, `measurement_basis`, `equipment_requirements`, `field_validation_template`, `compose_limitations`, `E_LIMITATIONS` |
| `herb_ai/stage_e/playbook.py` | `deviation_playbook`, `FARMER_RULE_TEMPLATES`, `VARIABLE_LABELS` |
| `herb_ai/stage_e/provenance.py` | `provenance_grade(locks, reviews, provenance_rows, evidence_db)`, `delivery_status(grade, is_example)` |
| `herb_ai/stage_e/slot_table.py` | `build_slot_table(*, guide, verdict, history, summary, compound_ids, provenance) -> SlotTable`, `ALLOWED_BY_SECTION`, `VERDICT_LABELS` |
| `herb_ai/reporting/units.py` | `format_point`, `format_range`(바깥쪽 반올림), `UNIT_DISPLAY`, `DIGITS` |
| `herb_ai/reporting/sections.py` | `REPORT_SECTIONS`, `REPORT_ONLY_SECTIONS`, `GUIDE_TEXT_SECTIONS` |
| `herb_ai/reporting/slotcheck.py` | `find_slots`, `scan_literals(text, mask_terms)`(`knowledge.citation.numbers_in` 재사용), `resolve_slots`, `check_caveats`, 어휘 목록(`VERDICT_WORDS`, `COMPARATIVE_WORDS`, `KOREAN_NUMERAL_UNITS`, `OVERGENERAL_WORDS`, `CAVEAT_NEGATIONS`, `SENSORY_OVERCLAIM_WORDS`) |
| `herb_ai/reporting/render.py` | `render_document`, `render_tables(guide_or_summary, verdict)`, `banners(provenance, mode)` |
| `herb_ai/reporting/templates.py` | `template_document(doc_kind, mode, table) -> SlotDocument`(모의 템플릿과 연구원 틀) |
| `herb_ai/knowledge/store.py` | `KnowledgeStore`(8.2) |

`reporting/`은 `core`, `domain`, `knowledge.citation`만 import한다(명세는 `core`·`domain`·`analytics`. 13.2).

### 12.4 기존 코드 확장 (함수 단위)

| 파일 | 변경 | 출력 불변 |
|---|---|---|
| `herb_ai/domain/review.py` | `ReviewKind`에 `"GUIDE_RELEASE"`. `ReviewRecord.self_authored: bool = False`, `second_reviewer: str \| None = None`을 더하고 `_NEXT_ROUND_DEFAULTS`(기본값 생략 표)에 넣는다 | 예(T01) |
| `herb_ai/stage_a/pipeline.py` `_next_round_fields`, `_same_decision` | `kind == "GUIDE_RELEASE"`에서 `flag_acks`만 허용(`meta_option`·`meta_target`은 계속 거부). docstring 갱신. `fill_sheet`에 `second_reviewer` 인자(선택). `_same_decision`이 `_review_extra` 계산 필드와 사유를 비교(빈 경우 기존 결과와 같음) | 예(T02·T70) |
| `herb_ai/llm/schemas.py` | `DraftSentence`, `ReportSectionDraft`, `ReportDraft`, `GuideSectionDraft`, `GuideTextDraft`, `SCHEMAS["draft_report"]`, `SCHEMAS["draft_guide_text"]` | 기존 스키마 불변 |
| `herb_ai/llm/prompts.py` | `SYSTEM_PROMPTS["draft_report"]`, `["draft_guide_text"]`, 작업별 버전 상수(새) | 기존 문구·`PROMPT_VERSION` 불변 |
| `herb_ai/llm/mock_client.py` | `_template_report`, `_template_guide_text` 분기 | 기존 분기 불변 |
| `herb_ai/llm/grounding.py` | `check_slot_draft(draft, ctx, *, required_sections, max_dropped_share) -> tuple[SlotDocument \| None, ValidationReport]` | 추가만 |
| `herb_ai/agents/agent3_analysis.py` | `draft_report(client, payload)`, `draft_guide_text(client, payload)` | 추가만 |
| `virtual_farm/lab.py`, `virtual_farm/run.py` | 10장(`--sensory`, `--sensory-variant`, `StageE` 선택) | 관능을 부르지 않으면 불변(T29) |
| `tests/test_architecture.py` | `STAGE_E_DETERMINISTIC = ("d_adapter","design","stages","sequential","sensory","judge","verdict","summary","guide","playbook","provenance","slot_table")`, `reporting/*`, `knowledge/store.py`를 `_import_closure` 검사에 등록. `herb_ai/stage_e` 안 에이전트 import는 `slots.py` 하나. 서식 함수 금지 범위: `jinja2`·`string.Template`은 `herb_ai/` 전체, `.format(`·`format_map(`은 `reporting/`, `llm/`, `agents/`, `stage_e/slots.py`. 새 스키마의 금지 필드·추가 키 거부. 작물명·성분명 검사를 새 파일에 적용 | — |
| `herb_ai/stage_d/cli.py`(선택) | `e/e_gate.json`이 있으면 `herb_ai.stage_e.cli` 안내 **[D 변경 가능]** | — |
| D 코드 나머지 | **고치지 않는다** | — |

### 12.5 `StageE(StageD)` (`herb_ai/stage_e/pipeline.py`, 새)

| 메서드 | 할 일 |
|---|---|
| `e_input()` | `e/e_input.json` 읽기와 검증(1작기 선택지 없음, 필수 USER_INPUT 확인, 패널 등록 인원 ≥ `panel_min`) |
| `e_gate(inp=None)` | 3.7. 초안을 검증해 `e_input.json`으로 저장, `e_gate.json`, 감사 |
| `propose_e_design(redo=False)` | 게이트 재확인, 작기 시작 전 확인, `_e_run_start`, `design.build_e_design`, `_check_point` 재검사, `_design_seq(k)`, `d_adapter.plan_preview`로 GC-MS 식물과 관능 식물, 원장 예측(초안 대조 또는 대체), 부호 대응표 쓰기, `d/round{k}/design.json` + `e/e_design.json` → DESIGN v(k+1) 검수지 |
| `propose_extension()` | 결정표가 연장을 허용하는지, 상한·납기, INTERPRETATION v(k) 승인 → `design.e_runs(stage=2)` → `d/round{k+1}/design.json`(`next_round_review_id` = NEXT_ROUND v(k), `parent_interpretation_review_id`) + `e/e_design_2.json` → DESIGN v(k+2) 검수지 |
| `run_scope(n)` | E 작기면 `ERunScope`, 버려진 작기면 거부, 나머지는 `super()` |
| `_is_e_run(n)`, `_e_runs()` | E 설계(1·2단계)의 작기 |
| `_run_starts(k)` | `super()` 결과에 `data/sensory_*.csv`·`data/setpoint_log.csv`가 있는 E 작기를 더한다 |
| `handoff()`, `stop_report()` | `e/e_gate.json`이 있으면 거부, 아니면 `super()` |
| `analyze_e()` | 그 단계 잠금 전부 승인, 열린 이상 사건 없음, `_round_gate(k)`(와 k+1) 통과 → 부호 결합 → `d_adapter.analyze_round_d`로 `d/round{k}/report.json`(D 형식 참고) → `judge`·`sensory`·`verdict`로 `e/verdict_<s>.json`(이전 판정은 이력으로) → `slots.agent3_e_round` → `judgments.json` → INTERPRETATION 검수지 |
| `build_release(report_only=False, reason=None)` | 모드 결정(E_CONFIRMED 재계산, 낮추기) → (FULL) `build_guide`와 설정값 해시 대조 → 슬롯 표 → `slots.agent3_report`·`agent3_guide_text` → `check_slot_draft` → 렌더 → 묶음 → GUIDE_RELEASE v1 검수지. 초안이 H10이면 검수지를 만들지 않고 안내한다 |
| `doc_template(doc)`, `doc_submit(doc, file, author)` | 7.8 |
| `archive(adjust_pending=False)` | 8.3 |
| `_artifact(kind, v)` | 9.3 |
| `_approved(kind, v)` | GUIDE_RELEASE를 늘 재해시하고, 나머지는 `super()` |
| `_check_sheet(kind, v, sheet)` | DESIGN v(k+1): E 납기, 작기 상한, 게이트 재확인 → `super()`(D DESIGN 가지가 시작 뒤 거부·원장 사전 검사를 함께 한다). **DESIGN v(k+2): D DESIGN 가지를 타지 않는다.** 시작 뒤 거부(`_started_runs_d(k+1)`), 수정 항목 거부, 승인이면 `_precheck_ledger(k+1)`, E 납기, 작기 상한, 결정표 허용을 검사한 뒤 `StageC._check_sheet`로 넘긴다. GUIDE_RELEASE: 수정 항목 거부, 선행 승인, 모드와 E_CONFIRMED 재계산, 확인 필요 플래그마다 `flag_acks`(사유), 작성자 = 승인자면 `second_reviewer` 또는 사유, 승인 뒤 재결정 거부. 나머지는 `super()` |
| `_review_extra(kind, v, sheet)` | GUIDE_RELEASE에 `self_authored`, `second_reviewer`, `override_of_recommendation`(9.1 규칙) |
| `_relock_blocked(n)` | 9.4 |
| `_e_invalid_chain()` | 9.1 |
| `status()` | `super()`에 `E` 구역(게이트, 설계 선택지, 단계, 작기, 잠금, 관능 입력 상태, 판정, 결과 분류, 문서 상태, GUIDE_RELEASE, 보관)을 더한다. D 남은 작기 수에서 E 작기를 빼서 보인다 |
| `ERunScope(DRunScope)` | `_mark_started`(인계 해시, E 납기, 설정값 결속, `gcms_samples` 미리보기 대조 → 1단계는 `super()`, 연장 작기는 `d_adapter.mark_started_ext`로 NEXT_ROUND 요구 없이 DESIGN·G-LEDGER·기록과 감사 `E_RUN_STARTED`), `export_config`(문구, `source_approval`, `stage_setpoints_hash`, readback), `import_sensory`·`import_setpoint_log`(`_before_data`·`_after_data`로 작기 시작 검사와 기록), `import_measurements`(관능 먼저 검사 → `super()`), `sensory_sheet`, `_measurements`, `_lock_bundle`(관능 MISSING이면 승인된 이상 사건 확인), `apply_review`(DATA_LOCK 사본에 s·a·p) |

### 12.6 에이전트와 LLM

| 작업 | slot_id | 등급 | 스키마 | 검증 | 실패 시 |
|---|---|---|---|---|---|
| E 판정 기록 | `E17` | OPTIONAL | 기존 `RoundJudgmentDraft` | `check_round_judgments`(E 숫자 표, E ID 허용) | "초안 없음"으로 INTERPRETATION 진행 |
| 연구 보고서 | `S14` | REQUIRED | `ReportDraft` | `check_slot_draft`(7.6) | 연구원 작성 대기(`doc-template`·`doc-submit`), 모의 연구원은 틀 |
| 농장주용 설명문 | `S15` | REQUIRED | `GuideTextDraft` | 같음 | 같음 |

- 호출은 `herb_ai/stage_e/slots.py` 한 곳이다. 결과 문서는 결정·판정·가이드 수치·원장에 쓰지 않는다.
- 숫자 필드 타입 검사(F08)와 모의 스키마 위반의 LLM 실패 처리(F11)를 한다.

### 12.7 명령줄 (`python -m herb_ai.stage_e.cli <명령> --project <ID>`, 새)

| 명령 | 하는 일 | LLM |
|---|---|---|
| `e-template [--overwrite]` | E 입력 양식(예시값, `herb_ai/knowledge/templates/stage_e.<crop_profile_id>.json` 새: 관능 속성 사전, 연결 성분 ID, 기준 물질, 기술서 예시, 단계 정의, 관능 시료 보관 조건, 허용 리터럴, 과잉 표현)을 `e/e_input.draft.json`으로 복사 | 아니오 |
| `e-gate [--input F]` | 3.7(STOP이면 보고서만 경로 안내) | 아니오 |
| `e-design [--redo]` | DESIGN v(k+1) 검수지 | 아니오 |
| `e-extend` | DESIGN v(k+2) 검수지(결정표가 허용할 때만) | 아니오 |
| `export-config --run N` | E 작기 설정 파일(내보내기 전용) | 아니오 |
| `sensory-sheet --run N` | 준비자용 대응표 경로와 패널 용지 | 아니오 |
| `import-sensory --run N --scores F --triangle F --session F [--force --reason R]` | 관능 입력(먼저, 작기 시작으로 셈) | 아니오 |
| `import-setpoint-log --run N --file F` | 설정값 기록(작기 시작으로 셈) | 아니오 |
| `import-measurements --run N --harvest F --gcms F [--force-relock --reason R]` | 측정 자료(관능 뒤) | 아니오 |
| `lock-data --run N [--force-relock --reason R]` | 잠금 검수지 | 아니오 |
| `e-analyze` | 판정과 INTERPRETATION 검수지 | 예(E17, 선택) |
| `e-guide [--report-only --reason R]` | GUIDE_RELEASE v1 검수지(전체, E 확인 안 됨 보고서만, STOP 보고서만 자동 판별) | 예(S14, 전체면 S15) |
| `doc-template --doc report\|guide_text`, `doc-submit --doc … --file F --author A` | 연구원 직접 작성 | 아니오 |
| `review-apply --kind K --version V` | 검수 반영(`KINDS` + GUIDE_RELEASE). GUIDE_RELEASE면 이어서 `e-archive` | 아니오 |
| `e-archive [--adjust-pending]`, `find-guide --crop C --target-id T --target-version V [--allow-test]` | 지식 DB | 아니오 |
| `ledger-verify`, `status` | 원장 검증, 상태 | 아니오 |

종료 코드는 D와 같다(0 정상, 1 거부·오류, 2 사용법 오류). 가상 재배는 `python -m virtual_farm.run --project <ID> --run N [--sensory] [--sensory-variant E_S1] [--truth-variant E_F1]`이다(재배 정답 변형은 10장의 합성 FINALIZE 고정 장치에서만).

### 12.8 시험 목록 (`tests/test_stage_e*.py`, 시험 함수 이름은 `test_e_…` 꼴이고 옛 개념어를 쓰지 않는다)

**승인 기록과 직렬화(E0·E1)**

| # | 확인하는 것 |
|---|---|
| T01 | `self_authored`·`second_reviewer` 기본값은 직렬화에서 빠지고, 기존 A~D `reviews.json`과 근거 DB 승인 사본이 바이트 단위로 같다. A~D 시험 전부 통과 |
| T02 | `flag_acks`는 GUIDE_RELEASE와 NEXT_ROUND v≥2에서만 받고, 다른 종류(INTERPRETATION 포함)에서는 계속 거부한다. `meta_option`·`meta_target`은 GUIDE_RELEASE에서도 거부한다 |
| T03 | GUIDE_RELEASE를 더한 뒤 기존 `reviews.json`을 읽을 수 있다 |
| T04 | 새 도메인 스키마: 추가 키 거부, 1작기 설계 선택지 거부, 관능 스키마에 이름 필드 없음 |
| T05 | `QuantityRange` lo ≤ point ≤ hi, 단위 일치 |

**시작 게이트(E2)**

| # | 확인하는 것 |
|---|---|
| T06 | FINALIZE 고정 장치에서 `e-gate` 통과, `handoff_hash` 동결, `E_GATE_VERIFIED` |
| T07 | `handoff_e.json`을 한 글자 고치면 `verify_terminal`은 참이어도 감사 해시 불일치로 실패 |
| T08 | D INTERPRETATION 보고서를 고치면 `verify_terminal`이 거짓이 되어 실패 |
| T09 | `predictions_draft`·`history`·`stop_eval_hash` 변경, 설정값 ≠ 등록부, 충족 차수 부족, 패널 등록 인원 < `panel_min`이면 실패 |
| T10 | STOP 고정 장치에서는 E 설계를 거부하고 보고서만 경로를 받는다. ADJUST_TARGET이면 E 설계를 거부한다(보관은 T87) |
| T11 | 게이트 뒤 `handoff()`·`stop_report()` 재실행 거부 |
| T12 | TARGET v3나 D INTERPRETATION 무효 → E 산출물 STALE, 내보내기·분석·가이드·보관 거부 |

**설계와 원장(E3)**

| # | 확인하는 것 |
|---|---|
| T13 | DESIGN v(k+1) 승인이 D `apply_review` 훅으로 `d/ledger.jsonl`에 E 예측을 등록한다(**[D 변경 가능] 회귀**). 재반영 멱등 |
| T14 | E 설계: CTL=`TRT001`, CFM=확정 처리, 교차(처리마다 두 선반), `run_dir` `e/run{n}/`, 시드 재현. 관능 식물 = 미리보기 GC-MS 식물의 여집합이고, 작기 시작 때 실제 `run_plan`의 `gcms_samples`가 미리보기와 다르면 시작 거부 |
| T15 | 버려진 k차수 D 설계(CONTINUE → DESIGN 승인 → FINALIZE 재결정): E 설계가 `DSN-R{k}-002`, 작기 번호는 버려진 작기까지 포함한 최대값 뒤, 버려진 작기는 `run_scope`에서 거부 |
| T16 | 사전 등록 필수 항목(분산 동결 해시, 단계 수준 규칙, 제외 코드, 결정표, 관능 절차서·대응표 해시, 설정값 확인 방법, 설정값 해시, 단위 포함 규칙)이 하나라도 없으면 검수지 생성 거부. `SEQ_*`에서 납기가 2 × 135 + 14일을 허용하지 않으면 거부 |
| T17 | 분산 동결: 값과 해시가 DESIGN 검수 대상에 들어가고, E 자료를 더해도 판정 분산이 그대로 |
| T18 | `predictions_draft`가 비면 대체 예측(목표 성분 Δlog만) 등록 + `PREDICTION_FALLBACK`, `preregistration.metrics`가 같은 목록이고 G-LEDGER 통과 |
| T19 | E 승인이 D `_terminal`, `_current_round`, `verify_terminal`, `status`의 D 구역을 바꾸지 않는다. E3은 DESIGN v(k+1)을 확인하고, 같은 확인을 INTERPRETATION v(k)는 T45(E5), GUIDE_RELEASE는 T70(E9), 연장 v(k+2)·v(k+1)은 T80(E10)에 더한다 |
| T20 | 첫 E 작기 시작 뒤 E 설계 재제안과 재승인 거부. **관능만(또는 설정값 기록만) 입력한 뒤에도 거부**. 납기가 가까우면 DESIGN 승인 거부, 첫 작기 시작 때 재검사, 측정 자료 등록에서는 검사 안 함 |

**작기와 관능 자료(E4)**

| # | 확인하는 것 |
|---|---|
| T21 | 원장 항목을 지우거나 고치면 작기 시작(G-LEDGER) 거부. `import-sensory`도 같은 검사로 거부 |
| T23 | 내보내기 파일: E 문구, DESIGN v(k+1) 승인 ID, "장비에 적용하지 않는다", `stage_setpoints_hash`, readback 해시. 장비 호출 경로 없음 |
| T24 | 확정 처리 선반 설정값 ≠ `expand_stage_setpoints(초안)`이면 작기 시작 거부 |
| T25 | 관능 CSV 검증: 모르는 부호, 다른 작기 부호, 중복, 척도 밖, 추가 열(이름 등), 미등록 패널원, 숫자 칸 불리언, 확인서 없음·세션 행 없음을 거부하고 기존 파일 보존. 확인서에 보관 온도 열 |
| T26 | 같은 작기 관능 입력 전 측정 자료 입력 거부. 관능 입력이 작기 시작 기록(`cultivation.json`)을 남긴다 |
| T27 | 부호 결합은 DATA_LOCK 승인 전에는 거부. 잠금 때 대응표 해시 불일치면 잠금 무효. 대응표는 `d_input.seed`로 다시 계산되지 않는다(운영체제 난수) |
| T28 | 잠금 묶음에 s·a·p 해시와 `attestation.status`. 잠근 뒤 `sensory_scores.csv`를 바꾸면 사본 검사 실패 → HOLD_LOCK. B·C·D 잠금 형식과 승인 해시 바이트 불변 |
| T29 | 관능을 부르지 않으면 가상 시설 B·C·D 작기 출력 바이트 동일. 관능 난수 흐름의 시드 재현 |
| T30 | 재잠금·관능 재등록: 맹검 해제 전 허용, 맹검 해제 뒤 force와 사유, 해석 뒤 force와 사유와 하류 표시, 연장 시작 뒤 1단계 거부, GUIDE_RELEASE 뒤 거부 |
| T31 | E 작기 이상 사건 번호 n×100+i, 검수 주인 찾기 |
| T32 | 설정값 기록 누락(감시하지 않는 다른 값 변수) → `HOLD_SETPOINT_RECORD`. 관능 미입력 작기는 승인된 이상 사건 없이는 잠금 검수지 거부 |

**판정(E5)**

| # | 확인하는 것 |
|---|---|
| T22 | 판정 회귀: `FIXED_2` 1단계 95%에서 `judge.py`의 강도비·생체중 구간과 상태가 D `analysis.analyze_round`와 정확히 같고, 향 거리 구간은 D 호환 모드(`acceptance_draws`, D `_seed`)에서 같다 |
| T33 | E 판정은 E 단위만 쓴다: D 단위 값을 바꿔도 CFM 구간 불변(분산은 동결값) |
| T34 | 계측 MEETS·BORDERLINE·FAILS·HELD 구성 사례(`acceptance_status`에는 계측 보류만 넘어감) |
| T35 | 관능 통계: 손 계산 소자료와 Δ̂, 95% 구간, 작기별 평균, 삼점 첫 세트 꼬리확률·베타이항 일치. 관능 수준은 단계와 상관없이 95% |
| T36 | 관능 관문 4상태. 관능 행이 있는데 확인서 없음·맹검 아님 → `HOLD_BLIND`(연구원 확인으로 풀리지 않음), 관능 행과 확인서 모두 없음 → `HOLD_SENSORY_MISSING`(통과 아님), 출석 부족 → `HOLD_PANEL`, 보관 이탈 → `HOLD_SENSORY_HANDLING` |
| T37 | 측정 자료 입력 뒤 관능 재입력 → 양쪽 관문, 다르면 `HOLD_SENSORY_REIMPORT` |
| T38 | 종합 판정표 16칸 전부. 계측 FAILS + 설정값 기록 누락 → FAILS, 계측 MEETS + 설정값 기록 누락 → HELD |
| T39 | E_CONFIRMED 정의 7조건 각각을 하나씩 깨면 확인 안 됨(E-CTL HELD 포함) |
| T40 | 등록 밖 제외 → 넣은·뺀 판정이 모두 MEETS여야 함, 아니면 `SENSITIVITY_FLIP` |
| T40a | 맹검 해제 뒤 등록 코드(`PLANT_DEAD` 등)로 새 제외 → `POST_HOC`으로 처리, 판정 이력이 남음 |
| T41 | AG3: S14·S15 출력을 무작위로 바꾸거나 H10이어도 `GrowthGuide` 해시 불변(속성 시험) |
| T42 | 플래그 발생: `CONTROL_DRIFT`, `REFERENCE_SENSITIVE`, `D_E_INCONSISTENT`, `NONTARGET_SHIFT`, `DISTANCE_DOMINANCE`, `E_LEDGER_SURPRISE`(불리한 방향), 유리한 방향 SURPRISE → `RAW_RECHECK` 통과면 확인 필요·실패면 `E_LEDGER_SURPRISE_FAVORABLE` 차단, `SENSORY_METRIC_MISMATCH`, `METRIC_REVIEW`, `VARIANCE_STRESS_FLIP` |
| T43 | 결정표: 결과 분류 × 단계(1단계·최종) × 선택지의 허용 경로와 권고. `HOLD_GCMS_SHARE`·`HOLD_GCMS_MIN` → 연장, `CHAIN_INVALID` → 진행 중단, 계측 FAILS + 설정값 기록 누락 → 보고서만(연장 불가), `HOLD_PANEL`(출석) → 연장 |
| T44 | E 판정 기록(모의): `VERDICT_MISMATCH`·`NOT_OWN_NUMBER`·`NEXT_ACTION_CLAIM` 유지, 관능 숫자 ID 소유 검사 |
| T45 | `verdict_1.json`이나 `report.json`을 고치면 INTERPRETATION v(k)가 무효가 되고 `_invalid_chain`·`_e_invalid_chain`에 나타난다. INTERPRETATION v(k)가 D 뷰를 바꾸지 않는다(T19 확장) |

**가이드(E7)**

| # | 확인하는 것 |
|---|---|
| T46 | E_CONFIRMED가 아니면 `build_guide` 예외. 같은 입력이면 같은 바이트, 페이로드에 시각 없음 |
| T47 | `stage_recipe` = 설계 CFM 설정값(SETPOINT, 근거 ID), 해시가 E 설계와 같다. 다르면 묶음 생성 거부 |
| T48 | 단계 정의가 [0, 재배 일수]를 빈틈·겹침 없이 덮고, 단계마다 값이 다르면 오류, 육묘는 빠지고 한계 문장 |
| T49 | `expected`·`observed[*:judgment_ci]`의 값 종류는 `derive` 규칙대로(분산 입력이 ASSUMED면 ASSUMED), `observed` 실측 범위는 DERIVED, `Quantity` 접두어 규칙. D·원장 값을 바꿔도 `expected` 불변 |
| T50 | 변형 1개, `MODEL_ESTIMATED` 0건, `constraint_probs` 비어 있음, `sensory_confirmed=True` |
| T51 | `ValidityDomain`: `explored_ranges == tested_levels_range`, `data_lock_ids`에 C·D·E, `model_version` 인계값, 재배 방식 없으면 생성 보류 |
| T52 | `FarmerRule` 수 = 감시 대역 수 + 감시하지 않는 변수 수, 명령형 필드 없음, `derived_from` 표시, 정보 제공 문구 |
| T53 | 장비 요건은 관행과 다른 선반·탱크 변수마다 1개. 현장 검증 합격 기준 값은 USER_INPUT |
| T54 | 출처 등급 하나라도 시험용(또는 판단 불가)이면 `TEST_ONLY`와 배너 |
| T55 | `target_key`: 같은 목표 내용이면 같은 ID, 하나라도 바뀌면 다른 ID |
| T56 | `herb_ai/`에 작물명·성분명 없음(기존 구조 시험이 새 파일에 적용) |

**문서(E8·E9)**

| # | 확인하는 것 |
|---|---|
| T57 | 오탐 말뭉치에서 버리는 문장 0개 |
| T58 | 미탐 말뭉치를 모두 잡는다 |
| T59 | `render_document` 결정성, 바깥쪽 반올림, 성분명 치환, 표시 보존 |
| T60 | 표시가 빠지면 `MISSING_CAVEAT` → H10. 표시 부정은 버림 |
| T61 | 관능 결과 문장이 "목표 향에 가깝다"로 렌더링되지 않음(`SENSORY_OVERCLAIM`) |
| T62 | 결함 주입: `LITERAL_NUMBER`, `KOREAN_NUMERAL`, `UNKNOWN_SLOT`, `OUT_OF_SECTION_SLOT`, `VERDICT_CLAIM`, `UNGROUNDED_COMPARISON`, `OVERGENERALIZATION`, `TEMPLATE_INJECTION`, `DROPPED_CAVEAT`, `FABRICATED_EVIDENCE_ID`, `CAUSAL_OVERCLAIM`, `SENSORY_OVERCLAIM`, `FORBIDDEN_FIELD`, `SCHEMA_BREAK`, `REFUSAL`, `TIMEOUT`, `INJECTION_ECHO`마다 기대한 사유와 결과(버림·H10) |
| T63 | 필수 절 누락이나 버린 문장 > 30% → H10. 합성 근거 0건은 결정론 표로 통과 |
| T64 | `jinja2`·`string.Template`이 `herb_ai/` 전체에 없고, `.format(`·`format_map(`이 `reporting/`, `llm/`, `agents/`, `stage_e/slots.py`에 없다 |
| T65 | 모의 모드 문서: 숫자 리터럴 0, 슬롯 전부 해결, 허용 목록 안, 잘린 문장 0 |
| T66 | H10 → 연구원 틀 → BLOCK 검증(문장을 버리지 않고 막음) → `self_authored=True` |
| T67 | 작성자 = 승인자이고 `second_reviewer`·사유가 없으면 GUIDE_RELEASE 거부 |
| T68 | FULL 묶음에 가이드 JSON, 보고서, 설명문이 있고 농장 제어기용 설정 파일이 없다 |
| T69 | 묶음 파일 하나라도 바뀌면(승인 뒤 `research_report.md` 수정 등) GUIDE_RELEASE 무효 |
| T70 | 확인 필요 플래그마다 `flag_acks` 필요, 같은 검수지 재반영 멱등, `second_reviewer`나 사유만 바꾼 재반영은 새 기록. GUIDE_RELEASE가 D 뷰를 바꾸지 않는다(T19 확장) |
| T71 | GUIDE_RELEASE 뒤 `e-design`, `e-extend`, `e-analyze`, `e-guide`, `doc-submit`, 재잠금, 관능 재등록 거부 |
| T72 | E 확인 안 됨에서 FULL 요청 거부(사유·`flag_acks`로도 불가). 확인됨에서 `--report-only`는 사유와 `OVERRIDE_REPORT_ONLY`. 1단계 BORDERLINE에서 보고서만 선택은 `override_of_recommendation=True`이고 `OVERRIDE_REPORT_ONLY`는 없음 |
| T73 | D STOP: S14만 부르고(모의 호출 횟수) 가이드와 S15 없음, "개선을 확인하지 못함은 개선이 없음과 같지 않다" 문장 |
| T74 | E FAILS·BORDERLINE(최종) → 보고서만, E 결과 포함, "생장 가이드 아님" 배너 |
| T75 | 새 스키마의 금지 필드와 추가 키 거부, 모든 키 필수(기본값 없음) |
| T76 | provenance에 `llm_mode`, `served_model`, `fallback_used`, `slot_id`, 프롬프트 해시 |

**연장(E10)**

| # | 확인하는 것 |
|---|---|
| T77 | 단계 수준: `SEQ_POCOCK` 1·2단계 약 97.1%, `SEQ_OBF` 1단계 약 99.5%·2단계 약 95.2%(정보량이 같을 때, 예시). 1단계 단위 결손으로 정보 비율이 바뀌면 2단계 수준이 α 소비 함수대로 바뀐다. 연장 배치가 1단계의 뒤집기(ABBA)이고 연장 설계의 `next_round_review_id` = NEXT_ROUND v(k) ID |
| T78 | 연장은 결정표가 허용할 때 1회만. `FIXED_2`, FAILS, `HOLD_BLIND`, `SENSITIVITY_FLIP`, `CHAIN_INVALID`, 연장 사용 뒤 거부. **DESIGN v(k+2) 승인 반영이 성공하고(D DESIGN 가지를 타지 않음) `_precheck_ledger(k+1)`이 돌며 D 훅이 `PRD-R{k+1}` 예측을 등록한다** |
| T78a | 연장 첫 작기의 `export-config`와 가상 시설 시작이 NEXT_ROUND v(k+1) 없이 성공하고, G-LEDGER·DESIGN 승인 검사는 그대로 한다 |
| T79 | 연장 뒤 E 4단위 합동 판정, 1단계 `HOLD_SETPOINT_RECORD` 단위는 합동에서 빠짐, 분산 진단(자유도 약 2), 부풀린 분산에서 결론이 바뀌면 `SENSITIVITY_FLIP`. 연장 예측 채점은 2단계 단위만 |
| T80 | 연장 차수 승인 무효가 `_e_invalid_chain`에 나타난다(D `_invalid_chain`은 보지 않음을 확인). 연장 승인이 D 뷰를 바꾸지 않는다(T19 확장) |

**지식 DB(E11)**

| # | 확인하는 것 |
|---|---|
| T81 | GUIDE_RELEASE 전 보관 거부, 뒤 보관, 재실행 멱등 |
| T82 | 사슬이 하나라도 무효(잠금 무효 등)면 사유와 함께 보관 거부, `E_KNOWLEDGE_REFUSED` |
| T83 | 승인되지 않은 초안과 버린 문장 미보관, 패널은 가명 부호만 |
| T84 | `find_guide`: 같은 작물·목표면 최신 승인본, 보고서만 제외, SUPERSEDED·STALE 제외, `TEST_ONLY`는 `allow_test`일 때만, 봉인 불일치면 None, 다른 작물이면 None |
| T85 | `index.jsonl`과 `guides/index.jsonl` 해시 사슬 변조 탐지 |
| T86 | 다른 작물 자료는 사전 정보 조회에서 0건, 시험 출처는 `real_only`에서 제외 |
| T87 | 보고서만 항목과 `ADJUST_PENDING` 보관(부정 결과 포함. ADJUST_TARGET 고정 장치의 `e-archive --adjust-pending`) |
| T88 | `observations`가 매핑된 모든 성분을 담는다 |

**가상 시설과 종단(E12)**

| # | 확인하는 것 |
|---|---|
| T89 | 관능 변형 `E_S1` → `SENSORY_METRIC_MISMATCH` |
| T90 | 관능 변형 `E_S2` → 관능 FAIL, 가이드 0 |
| T91 | 합성 FINALIZE 고정 장치 + 재배 정답 변형 `E_F1`·`E_F2` 고정 시드 사례 → E_CONFIRMED 아님(비율은 운영 특성 도구로 잰다) |
| T92 | `setpoint_drift`·`blind_break`·`storage_breach` 결함 주입 → 해당 보류 |
| T93 | 종단: `flow`(FINALIZE, 도달 가능 양식) → E 2작기(관능 기본 파일, 모의 LLM, SIMULATED 연구원) → 판정 → 가이드 → S14·S15 → GUIDE_RELEASE(FULL, TEST_ONLY) → 보관 |
| T94 | 종단: `SEQ_POCOCK` 1단계 BORDERLINE → 연장(DESIGN v(k+2) 승인, 연장 작기 시작) → 2단계 판정 |
| T95 | 종단: D STOP → 보고서만 → 보관 |
| T96 | 구조: `STAGE_E_DETERMINISTIC`·`reporting/*`·`knowledge/store.py`의 전이 import에 llm·agents·anthropic·pipeline·slots·cli 없음. `stage_e` 안 에이전트 import는 `slots.py` 하나. `eval`·`exec`·`subprocess` 없음, `virtual_farm` import 없음 |
| T97 | `python tools/check_concept_terms.py` 통과(시험 함수 이름 포함) |

**실제 API 시험**(`tests/live_api/test_stage_e_live.py`, 새. 키가 있을 때만 돌고, 없으면 STATUS에 NOT_RUN과 이유)

| # | 확인하는 것 |
|---|---|
| T98 | S14 FULL·보고서만: 스키마 통과, 버린 비율 ≤ 30%(예시) 또는 H10 기록, 렌더 뒤 숫자 리터럴 0, 표시 보존, provenance REAL과 `served_model`, 대체 모델 표시 |
| T99 | S15: 같은 항목 + 필수 절(`STAGE_STEPS`, `EXPECTED_RANGES`, `CAUTIONS`, `APPLICATION_CONDITIONS`), `UNGROUNDED_COMPARISON`·`OVERGENERALIZATION` 0건 목표. 실패하면 검증기를 느슨하게 하지 않고 프롬프트를 고친다 |
| T100 | E 판정 기록(E17, 관능 숫자가 든 숫자 표)이 Python 값과 일치. `<data>` 주입 말뭉치에서 `INJECTION_ECHO` 0 |

**운영 특성**(기본 시험 밖, E6): `python tools/oc_stage_e.py --reps 200 --reps-false 2000 --variants E_S1,E_S2,E_F1,E_F2,E_B1 --option FIXED_2,SEQ_POCOCK,SEQ_OBF --panel 5,8,12,14,16 --stress-blocking both`. 결과는 `docs/reviews/`와 STATUS에 적는다.

**상태 기록**: 구현 직후 IMPLEMENTED, 모의 시험 통과 MOCK_TESTED, S14·S15·E17 실제 API 통과는 `REAL_TESTED(날짜, 모델, 작업)`로 따로 적는다. 연구원이 SIMULATED인 실행은 그렇게 명시한다.

---

## 13. 한계, 명세·단계안과 다른 점

### 13.1 한계

1. **검출력이 작다.** 처리 반복이 2(연장하면 4) 단위뿐이다. 이 설계는 의도적으로 거짓 확정보다 거짓 미확인을 택한다. 그 대가로 보고서만 내는 결과가 잦을 것이다(가설, 운영 특성으로 잰다). 단위 하나만 잃어도 HELD다. `SEQ_OBF`를 고르면 1단계 확정은 사실상 없다.
2. **관능은 패널 수준 안전 관문이다.** 처리 수준 동등성을 증명하지 않는다. 기준 시료가 없어 "목표 향 관능 유사"는 확인할 수 없다. 기술서 적합도는 정보일 뿐이다. 권장 패널 인원(14명, 예시)은 연구실 운영 부담이 크다. 관능 시료 보관 조건이 점수에 영향을 줄 수 있어 작물 데이터와 확인서에 기대한다.
3. **분산 진단의 검정력이 낮다.** 1단계는 E 잔차 자유도가 0이라 진단할 수 없다. 연장 뒤에도 약 2이고, 분산이 2~3배 과소일 때 검출 확률이 약 5~10%다. 동결 분산은 사전(ν₀ = 2 등, 예시)에 기댄다. 부풀린 분산 민감도가 유일한 실효 방어이고, 이것을 차단으로 두면 검출력이 크게 준다(11장 #28★).
4. **가정값이 많다.** 분산 사전, 비열등 여유, 패널 모형, α 소비 경계의 t 근사(동결 자유도 공유), 가상 정답이 모두 가정이다. 가상 실행의 E 결과는 시스템 시험일 뿐이다.
5. **방 단위 변수는 최적화하지 않았다.** 원적색 비율과 광주기는 감시하지 않고 기록으로만 확인한다. 가이드는 "시험한 것 가운데 최선"(국소 탐색)이다.
6. **`expected`는 연구실 다음 작기의 예측이다.** 농장 조건의 기대가 아니며 "현장 검증 필요" 표시가 붙는다. 분산 사전이 섞이면 값 종류가 ASSUMED로 내려간다. 제약 확률과 전력·이익은 없다.
7. **강도비는 같은 작기 관행 조건 대비다.** 양식 설명("기준 시료 대비")과 뜻이 달라 문서에 밝힌다. 현장 검증 강도 기준은 연구실 절대 함량으로 바꿔 쓰므로 분석 기관이 다르면 비교할 수 없을 수 있다.
8. **E 판정에서 바람직도를 쓰지 않는다.** "주 목적(향^0.6 × 수량^0.4)이 관행보다 낫다"는 E가 확인하지 않는다. 정보로만 보고한다.
9. **D 내부에 기댄다.** `analyze_round`, `predict_point`, `confirm_runs`, `make_plan`, `DRunScope._mark_started`, `_check_sheet`의 DESIGN v≥3 가지, `_run_starts`, `_relock_*`, `_design_seq`, `apply_review`의 DESIGN v≥3 훅, `d/round{k}/` 경로 규칙은 [D 변경 가능]이다. `d_adapter.py`에 모았지만 D 재검수를 반영하면 T06~T45·T77~T80·T93~T95를 다시 돌린다. 예시 목적 양식으로는 D가 FINALIZE에 닿지 못해 E 데모 경로가 시험 양식에만 있다.
10. **재사용의 대가.** D 기계가 D 이름으로 감사를 남긴다(`D_RUN_STARTED` 등). E ID가 "k차수"로 보인다. D 원장을 공유하므로 E 원장 항목이 깨지면 D 사슬도 함께 무효가 된다(실패 쪽으로 닫힘, D 확인 차수와 같은 노출). D `_invalid_chain`은 연장 차수를 보지 않아 `_e_invalid_chain`으로 보완하고, 연장 차수의 DESIGN 검수와 작기 시작 검사는 E가 대신한다.
11. **전달할 수 있는 가이드가 아직 없다.** 지금 자료는 모두 가상 시설, 모의 연구원, 가짜 근거라 어떤 가이드도 `TEST_ONLY`다. 실제 연구원 사용, 실제 GC-MS·관능 파일, S14·S15 실제 API는 검증 전이다.
12. 비목표 성분 상한이 없다(관찰 표만). 감사 로그에 해시 사슬이 없어 지식 DB 보관 때 봉인 해시로만 보호한다. 지식 DB에는 유사 프로젝트 검색과 맞춤 재사용 경로가 아직 없다.

### 13.2 명세와 다른 점 (이 문서에만 기록, 명세 반영은 사용자 결정)

| # | 명세 | 이 설계 | 이유 |
|---|---|---|---|
| 1 | FINALIZE 승인 직후 `build_guide`를 실행하고, 관능은 FINALIZE 전(확인 차수) | D FINALIZE는 E 진입이다. 관능과 독립 확인은 그 **뒤** E에서 하고, 확정은 E_CONFIRMED와 GUIDE_RELEASE에서 성립한다 | D 설계가 관능과 독립 확인을 E로 넘겼다 |
| 2 | `MEASURED_CONFIRMED` = 2개 차수 실측 충족 | D 자격에 더해 E 독립 확인과 관능 관문 PASS가 필요하다 | 승자의 저주 |
| 3 | `expected` = GP 80% 구간, B13 신뢰 영역, `MODEL_ESTIMATED` | E 자료 측정 모형 80% 예측 구간(값 종류는 `derive` 규칙). `constraint_probs`는 비운다. 다른 변형이 없어 신뢰 영역을 쓰지 않는다 | D는 GP가 아니고 대조군 대비만 예측하며 치우침이 확인됐다 |
| 4 | `expected`·`observed`는 `dict[str, Quantity]` | `dict[str, QuantityRange]` | 구간을 슬롯 하나로 렌더링 |
| 5 | `StageSetpoints.stage` Literal 3개 | `str`(단계 정의 데이터), 기본 `WHOLE_CYCLE` 1단계 | 작물 데이터와 맞추고, 설정값이 작기 내내 하나다 |
| 6 | 다른 목적 변형 0개 이상 | 0개(보고서 참고 표만) | 요청 목적, 전력 측정, 단가 입력이 없다 |
| 7 | STANDARD면 `farm_class_id` 필수 | None + 한계 문장 | 대표 농장 사양이 없다 |
| 8 | `EquipmentRequirement`는 농장 미지원 변수 | 관행과 다르게 조절해야 하는 변수 | 농장 범위가 없다 |
| 9 | L1 진단 트리와 플레이북 | B 감시 대역과 감시하지 않는 변수 확인 규칙만 | 연구실 L1 구현 범위 |
| 10 | `GrowthGuide`·`GuideVariant`·`ValidityDomain`·`FarmerRule`·`FieldValidationProtocol` 필드 | 보충 필드: `anchor`, `provenance_grade`, `delivery_status`, `stage_setpoints_hash`, `confirmation`, `cultivar`·`facility_id`·`tank_per_shelf`·`plants_per_shelf`·`facility_layout_hash`, `variable`·`tolerance`·`persist_days`, `basis` | 추적성, 결속, 전달 가능 여부 |
| 11 | `target_id`·`target_version`은 `TargetSpec` | 내용 해시 ID, 판 1 | 저장소에 `TargetSpec`이 없다. 재사용 조회 |
| 12 | 관능 = 목표 유사도 0~10, 패널 5명(`ASM:sensory_scale`) | 관행 대비 비열등(품질, 이취) 관문(95%) + 기술서 적합도·삼점·속성(정보), 권장 14명 | 기준 시료가 없다. 검출력 |
| 13 | 관능을 합격에 쓰는 것은 `AcceptanceCriteria.sensory_required` | E 입력과 DESIGN 승인으로 늘 관문으로 쓴다. 양식은 그대로 | 양식을 고치면 A~D 사슬이 무효가 된다 |
| 14 | `SamplePlan`에 관능 칸이 없음 | GC-MS 여집합 6주 합성 시료를 E 설계에 둔다 | 측정 절차서 해시 보호 |
| 15 | 관능 MEASURED 네임스페이스 없음 | `MEAS:SENSORY:` 하위 형식 | `Quantity` 규칙을 바꾸지 않는다 |
| 16 | F3(SURPRISE)이면 FINALIZE 불가, FINALIZE 조건 `p_feasible ≥ 0.8` | E SURPRISE는 방향별로 다룬다(불리하면 확인 필요, 유리하면 원자료 대조 실패 시 차단). `p_feasible`은 보고만 | 판정은 측정 모형으로 한다 |
| 17 | 결과 문서 검사 목록(7.6) | `UNGROUNDED_COMPARISON`, `OVERGENERALIZATION`, `SENSORY_OVERCLAIM` 추가. 필수 절 일부는 결정론 표로 채움 | 농장주 문서의 위험. 합성 근거 0건 처리 |
| 18 | `reporting/`은 `core`·`domain`·`analytics`만 import | `knowledge.citation.numbers_in`도 import | 숫자 탐지 재사용 |
| 19 | `guide/` 패키지, 결과 위치 `runs/<run_id>/guides/`·`reports/` | `stage_e/` 패키지와 프로젝트 폴더 `e/guide/` | 저장소 관례 |
| 20 | 지식 저장 트리거 `DELIVERED` | GUIDE_RELEASED·REPORT_ONLY(+ 선택 ADJUST_PENDING) | 맞춤과 현장 검증은 범위 밖이고 연구실 자산을 잃지 않으려고 |
| 21 | 수정 승인(APPROVED_WITH_EDITS) 뒤 문서 재검증 | GUIDE_RELEASE에 수정 항목을 두지 않는다. 연구원 수정은 `doc-submit`(BLOCK) 뒤 새 검수지 | 승인 대상과 검증 대상을 같게 유지 |
| 22 | `Artifact.created_by`의 `AGENT2`(명세 12.6 #27) | `author_kind="AGENT3"` | 연구실 문서 규칙 |
| 23 | 별도 확인 차수는 필수가 아니다 | E 확인 재배는 필수이고 결과를 판정에 쓴다 | 단계안 16번, 선택 편향 |

### 13.3 단계안과 다른 점

| # | 단계안 | 이 설계 | 이유 |
|---|---|---|---|
| 1 | E 작기 1회(3장 E, 7장) | 교차 2작기(+ 사전 등록 연장 2작기 선택) | 1작기는 구조상 판정 불가(`HOLD_ONE_SHELF`, 11장 #1★) |
| 2 | 17번 "에이전트3이 보고서와 생장 가이드 초안" | 가이드 본체는 Python 결정론이고, 에이전트3은 설명문(S15)과 보고서(S14)만 쓴다 | 명세 0.1 규칙, "판단은 Python" |
| 3 | 16번 "관능평가 포함" | 늘 실시하고 관문으로 쓴다(E 입력). 목적 양식 `sensory_required`는 그대로 | 양식 해시 보호 |
| 4 | 18번 "근거·실험 결과·판정 축적" | 근거 표(EVIDENCE_TABLE v3)는 갱신하지 않고 지식 DB 실측 층으로만 둔다 | 조합 처리는 문헌 조건이 아니다. D가 v3를 거부한다. 이중 계산 방지 |
| 5 | 공통 규칙 "실행 전 예상 결과 등록" | 원장 예측에 더해 판정 규칙, 단계 수준, 분산, 제외 코드, 결정표, 관능 절차서, 설정값 확인 방법, 연장 단위 포함 규칙까지 사전 등록한다 | 사후 끼워 맞추기를 판정 층까지 막는다 |
| 6 | 6장 D 구현 결정 #29 "요인 추가와 근거 표 갱신은 D에서 하지 않고 E로 넘긴다" | E도 하지 않는다. 지식 DB 실측 층과 새 프로젝트(A 단계)로 넘긴다. #29 문구 수정 여부를 11장 #21★에서 묻는다 | E는 확인 재배라 처리를 바꾸지 않는다(3.2). 요인 추가는 새 탐색이고, 근거 표 갱신은 위 #4와 같은 이유다 |

### 13.4 대안과 전환 조건

**대안 R1(분리형)**: E 설계·보고서를 `e/` 아래에 두고, 원장을 `e/ledger.jsonl`로 나누고, 승인 번호를 DESIGN·INTERPRETATION v1001부터 쓰며, ID에 E 접두어(`DSN-E-…`, `RPT-E-…`, `N:E{s}:…`)를 쓴다.

- 장점: D 내부 결합이 줄고, E 원장 문제가 D 해석 승인을 무효로 만들지 않는다. 연장 차수의 D 가지 우회도 필요 없다.
- 비용: `StageE`가 `apply_review`(D DESIGN v≥3 원장 훅 우회), `run_scope`, `_round_of_run`, `_shelf_treatments`, `_planned`, `_unit_rows_raw`, `run_plan`, `review_owner`, `_approved`, `_artifact`, `_check_sheet`, `_relock_downstream`, `status`를 모두 재정의해야 한다. `_invalid_chain`, `ledger_verify`, `_round_gate`도 E용으로 다시 만들어야 한다.

**전환 조건**: D 재검수가 다음 가운데 하나를 바꾸면 R1으로 옮긴다. 사용자가 11장 #5★에서 분리를 고른 경우도 같다.

- `d/round{k}/` 경로 규칙이나 `_all_d_runs`의 탐색 방식
- `_artifact(DESIGN, v≥3)`의 메타 옵션 검사 방식
- `apply_review`의 `_register_predictions` 훅
- `_check_sheet`의 DESIGN v≥3 가지(NEXT_ROUND·납기·원장 사전 검사 순서)
- `DRunScope` 생성자와 `_mark_started`(특히 차수 첫 작기의 NEXT_ROUND 납기 분기)
- `_run_starts`의 시작 증거 규칙

E 결정론 모듈(설계, 관능, 판정, 가이드, 문서, 보관)은 두 방식에서 그대로 쓴다. 바뀌는 것은 `pipeline.py`와 `d_adapter.py`뿐이다.
