# 간결화 계획: 동작을 바꾸지 않는 구조 정리 (반박 검토 반영판)

## 0. 머리

| 항목 | 내용 |
|---|---|
| 상태 | **계획.** 9장 질문은 권장안을 기본값으로 삼아 진행한다(사용자가 다르게 정하면 고친다). 이 문서를 커밋할 때 저장소 코드는 아직 바꾸지 않았다 |
| 날짜 | 2026-12-13 |
| 기준 커밋 | `58d9997` (브랜치 `claude/stage-a-preparation`). 전체 시험은 375개 통과, 4개 건너뜀이다 |
| 근거 분석 | 다섯 갈래로 나눠 분석했다. 단계 공통 기계(MCH), stage_d(SDD), LLM·에이전트(LLM), 바탕·명령줄·가상 시설·도구(BAS), 시험(TST). 후보 ID의 뜻은 부록 A에 적었다. 각 조각(6장)은 ID 없이도 읽히도록 대상 파일:줄을 직접 적었다 |
| 원형 | 분석 원형은 저장소 밖 임시 폴더 `/tmp/claude-0/s/016891544534/scratchpad/simplify/`에 있다. 골든 실행기 `mch/golden.py`, 변조 행렬 `mch/tamper.py`, 승인 유효성 표를 적용한 저장소 사본 `mch/proto/`, 고정 시계 실행기 `TST/golden_frozen.py`, 비교기 `TST/golden_diff.py`, 명령줄 행렬 `BAS/cli_matrix.py`. SP-00·SP-01·SP-13에서 이것을 출발점으로 저장소에 옮겨 온다(임시 폴더는 지워질 수 있다) |
| 이번 판의 변화 | 반박 검토 44건을 저장소에서 확인해 반영했다. 큰 변화: (1) 계획을 **핵심 간결화(25조각)**와 **선택 구조 정리(15조각)**로 나눴다. (2) 승인 기계 패키지(SP-36)는 뺐고, 명령줄 공용 모듈(SP-31)은 결함 단계로 옮겼다. (3) 작기 범위 조각을 훅(SP-37a, 핵심)과 위임(SP-37b, 선택)으로 나눴다. (4) 검수 반영 분해(SP-15·16)와 보호 표(SP-21)를 최소 형태로 줄였다. (5) 골든 장치에 계수기 시계, 확장한 변조 행렬, 검수지 변조 행렬, 출력 전체를 담는 명령줄 행렬, 동결 입력을 더했다. (6) 옛 이름을 남기는 규칙을 좁혔다(4.3) |

**목적.** 지금 코드는 단계(A→B→C→D)를 지날 때마다 상속 훅과 if 분기를 덧대어 왔다. 이대로 결함 수정을 이어 가면 같은 규칙을 여러 곳에서 따로 고치게 되고, 갈수록 더 꼬인다. 그래서 결함 수정보다 먼저 동작을 바꾸지 않는 간결화를 한다.
- 같은 질문에 대한 답을 한 곳에 모은다.
- 숨은 상태(객체 속성으로 훅 사이에 값을 넘기는 것)를 인자로 바꾼다.
- 단계마다 다르게 쓴 같은 계산을 하나로 모은다.
- 시험이 서로의 모듈과 고정 장치 재생성에 덜 기대게 한다.

결함 수정과 E 구현은 **핵심 간결화가 끝난 구조 위에서** 한다. 선택 구조 정리는 그 뒤에 다시 판단한다(9장 질문 2).

**원칙.**
1. **동작 보존이 기본이다.**
   - 산출 파일(JSON·CSV·JSONL)의 바이트, 승인 검수 대상 해시, 감사 기록, 명령줄 종료 코드와 표준 출력·표준 오류가 같아야 한다.
   - 직렬화 결과가 바뀌면 이미 만든 프로젝트의 승인이 무효가 된다. 이번 계획에는 바이트가 바뀌는 조각이 없다. 닿지 않는 실패 경로의 중간 파일 차이 하나(SP-37a)만 기록으로 남긴다.
2. **작은 조각으로 나눈다.** 조각 하나는 하루 안에 검토할 수 있는 크기, 커밋 하나다. 빅뱅 재작성은 하지 않는다.
3. **골든 출력으로 비교한다.** 첫 조각에서 시계를 고정한 A→D 흐름의 파일별 해시를 기준 커밋 제품 코드로 만든다. 그 뒤 모든 조각에서 이 기대값과 비교한다.
4. **결함 수정은 뒤로 미룬다.** 간결화 중에 결함을 발견해도 고치지 않는다. 7장 표에 "어느 조각 뒤에 쉬워지는가"로 적어 두고 간결화가 끝난 뒤 따로 고친다. 도구의 결함도 마찬가지다.
5. **사용자 규칙을 지킨다.**
   - 판단은 Python 결정론으로 하고, 에이전트는 초안만 만든다. 연구원이 승인한다.
   - AI가 만든 문자열을 실행하지 않는다. 실제 장비는 쓰지 않는다.
   - `herb_ai/`에 작물명·성분명을 하드코딩하지 않는다. 계수에는 예시값 표시를 유지한다.
   - 결정론 모듈은 LLM·에이전트를 import하지 않는다(`tests/test_architecture.py`). 새 결정론 모듈은 이 시험 목록에 더한다.

---

## 1. 현황 진단

### 1.1 수치 (기준 커밋, AST와 `wc`로 측정)

| 항목 | 값 |
|---|---|
| `herb_ai/` | 64개 파일, 14,596줄 |
| `virtual_farm/` + `tools/` | 2,768줄 (`inspect_code.py` 1,417, `oc_stage_d.py` 735) |
| `tests/` | 36개 파일, 9,652줄. 시험 함수 340개, 수집 379개 |
| 가장 큰 모듈 | `stage_d/pipeline.py` 1,984줄. 함수 113개(공개 28, 비공개 85) |
| 단계 파이프라인 4개(A·B·C·D) | 3,675줄, 함수 227개 |
| 60줄을 넘는 함수 | `herb_ai/` 29개(도구 포함 34개) |
| 가장 긴 함수 | `StageD.next_round` 264줄, `analysis._block` 255줄, `stop_rule.evaluate` 193줄, `analysis.analyze_round` 156줄, `_apply_next_round_edits` 138줄, `propose_design` 125줄 |
| 같은 이름 재정의 | `approved`·`_check_sheet`가 각 5곳. `_artifact`·`apply_review`·`_apply_edits`·`_write`·`status`·`export_config`가 각 4곳 |
| 상속 사슬 | `DRunScope → _RelockMixin → RunScope → StageB → StageA`. 작기 범위 객체도 A 흐름 전체를 상속한다. `StageD`의 MRO는 `StageD → StageC → StageB → StageA → object`다 |
| 시험의 내부 의존 | 제품 비공개 이름 사용 258곳. 시험 모듈 사이 import 42쌍. `flow` 고정 장치(약 9초)를 한 번 실행에 3번 만든다 |
| 승인 확인 비용 | `approved("NEXT_ROUND", 4)` 한 번에 검수 대상 재계산 27회, 파일 읽기 405회. 성능은 이번 목표가 아니다(3.1 E-18) |
| 실행 환경 | Python 3.13.18, numpy 2.5.3, pydantic 2.13.5. `pyproject.toml`은 `numpy>=1.24`, `pydantic>=2.11`로 버전을 고정하지 않는다 |

### 1.2 왜 꼬였는가: 덧댄 패턴의 뿌리 6개

1. **상속으로 단계를 덧댔다.**
   - `StageA ⊂ StageB ⊂ StageC ⊂ StageD`로 이어지고, 클래스마다 `super()` 결과에 if 사슬을 덧붙인다.
   - 어느 (종류, 버전)을 다시 해시하는지, 어느 예외를 잡는지가 4~5개 클래스에 흩어져 있다. 그래서 CODE_MAP 4장 표를 손으로 맞춰야 한다.
   - 작기 범위(`RunScope`)도 프로젝트 전체를 상속한 새 객체다. 그래서 `scope.submit_round0()` 같은 틀린 호출도 열려 있다.
2. **규칙이 데이터가 아니라 분기로 존재한다.** 승인 유효성, 검수 대상 모양, 검수지 수정 항목, 상위 보호, 명령줄 오류 정책이 각 진입점의 if 문에 있다. 같은 보호가 진입점마다 다르게 동작한다. 예를 들어 `StageD.submit_round0`은 막지 않는데 B 명령줄은 막는다.
3. **같은 질문에 단계마다 다른 사본이 있다.**
   - 작기 시작 판정 3벌, 잠금 사본 읽기 3벌, 식물 농도·검출 계산 3벌과 도구 1벌, 문장 속 숫자 검사 4가지 방식, Provenance 만들기 3벌, 명령줄 오류 처리 5가지, 시험의 A→C 흐름 6벌.
   - 그래서 D 검수가 D만 고치고 B·C는 옛 방식에 남았다(AIB-05·09, CHN-01).
4. **숨은 상태와 암묵 약속이 있다.**
   - 훅 사이 값을 객체 속성으로 넘긴다(`_cur_version`, `_pending_choice`, `_pending_acks`).
   - D 메모는 "`_write` 뒤에만 비운다"는 약속에 기댄다.
   - D `apply_review`는 `len(reviews) == n_before`로 멱등 경로를 추측한다(`stage_d/pipeline.py:1807·1813`).
   - 시각 함수를 이름째 import해서, 하나만 고정해서는 시각이 고정되지 않는다.
5. **큰 함수에 단계가 쌓였다.** `next_round` 264줄(9단계), `_block` 255줄(클로저 3개), `evaluate` 193줄.
6. **시험이 내부 구현과 서로에 기댄다.** 비공개 이름 258곳, `test_stage_b`가 상수 창고 역할을 해서 13곳이 import한다, 12.7 대응표가 "파일::함수" 꼴이다. 그래서 구조를 바꾸면 시험 수십 곳이 깨지고 덧대는 수정을 하게 만든다.

### 1.3 같은 개념, 여러 구현 (대표만)

| 개념 | 지금 | 근거 |
|---|---|---|
| 승인 유효성 재해시 | A·B·C·D `approved` 4곳에 if 사슬(`stage_a:131`, `stage_b:350`, `stage_c:322`, `stage_d:1765·1771`) | MCH-04 |
| 검수 대상(artifact) | `_artifact` 4곳, "지원하지 않는" 거부 문구 3종 | MCH-05 |
| 검수지 수정 항목 검사 | 4번 복사(`stage_a:593-602`, `stage_b:411-420`, `stage_c:363-368`, `stage_d:1843-1851`). C만 목록 검사가 없고 순회 방식도 다르다 | MCH-06 |
| `reviews.json` 다시 파싱 | 9곳 | MCH-03 |
| 작기 시작 판정·결속 | B `_cult()["started"]`, C `.get("started")`, D 신호 4종 | MCH-09 |
| "시작했으면 거부" | 8곳 | MCH-10 |
| 작기 찾기 `next(... run_no ==)` / 차수 while 반복 | 6곳 / 6곳 | MCH-11, SDD-16 |
| 대조군 ID, 설정값 같음 판정 | 4곳, 7곳 | SDD-03 |
| `ValueError → StageError` 감싸기 | 11곳 | SDD-17 |
| 시각 함수 | 4종, 이름 import 5곳(`stage_a:19`, `stage_c:26`, `agents/common:5`, `agent1_research:14`, `agent3_analysis:13`) | BAS-03 |
| D 프로젝트 표시 `d/d_input.json` | 6곳 | MCH-02, BAS-07 |
| 틀 경로 `DATA_DIR / "templates"` | 5곳 | BAS-11 |
| 상위 보호 | 명령줄 3곳, 파이프라인 `_guard_upstream` 1곳 | MCH-17, BAS-09 |
| H10(LLM 실패) 처리 | 3갈래(공통 `call`, B 해석 자체 try, A는 올림) | LLM-04 |
| 시험의 A→C 흐름 도우미 | 6벌(도구까지 7벌) | TST-05 |

---

## 2. 목표 구조

### 2.1 그림 (핵심 간결화 뒤. `(선택)`은 선택 구조 정리를 할 때만 생긴다)

```
herb_ai/
├─ core/
│  ├─ clock.py         now_s, now_us, today (새)  ← 시험이 고정하는 유일한 시계 [SP-02]
│  ├─ audit.py         AuditLog.append/read/last(event)                              [SP-07]
│  ├─ hashing.py       그대로
│  ├─ composition.py   + is_detected, clr_sq_terms, PlantComposition, plant_composition, relative_pct [SP-05, SP-22]
│  ├─ grid.py          STEP_TOL(예시값), on_step (새)                                [SP-29]
│  └─ quantity.py      그대로
├─ domain/
│  ├─ vocab.py         Direction, EffectJudgment, Feedback, DEFAULT_DESIRABILITY (새)  [SP-04]
│  ├─ literature.py    + outcome_base, direction_of                                  [SP-04]
│  ├─ review.py        + META_OPTIONS = get_args(MetaOption), REVIEW_KINDS             [SP-04]
│  ├─ round_d.py       + CONTROL_ID, LOCKED_ROLES (클래스 모양·필드 순서 그대로)        [SP-04]
│  └─ catalog.py       + FeasibilityRules.relative_lod_substitute()                   [SP-22]
├─ knowledge/          catalogs.py(+template_path, load_template), search.py(+_get_json)  [SP-07]
├─ llm/
│  ├─ client.py        + TASK_EFFORT(예시값), TASK_SLOT                               [SP-27]
│  ├─ mock_client.py   _RULES[task] 표, _FEEDBACK                                    [SP-27]
│  ├─ schemas.py       + answer_out                                                  [SP-27]
│  ├─ text_rules.py    (새) 숫자·ID·인과 문장 검사 함수와 코드 표                      [SP-28]
│  └─ grounding.py     검증기(파일은 나누지 않는다. C·D 짝은 같은 파일 안에서 나란히)  [SP-28]
├─ agents/common.py    provenance, invoke(LLMFailure 올림), call(H10)                 [SP-27]
├─ stage_a/pipeline.py StageA: Validity·ArtifactRule 표, ReviewContext, 승인 기록 조회 4함수,
│                      _read_context/_record/_after_review, _write(+_on_write), _save_anchored,
│                      D_INPUT, is_d_project(_dir)                         [SP-12~16, SP-20]
├─ stage_b/pipeline.py StageB: B 규칙 행, run_starts(0), locked_data, lock_label     [SP-13, SP-18, SP-19]
├─ stage_c/pipeline.py StageC: _runs, review_owner(하나), run_starts(1), _base_plan/_finish_plan,
│                      _refuse_if_started + C 규칙 행                       [SP-17~19]
├─ stage_d/
│  ├─ pipeline.py      StageD(약 1,750줄로 준다): D 규칙 행, _find_d_run, _rounds_with, _round_chain,
│  │                   run_starts(k), upstream_refusal, relock_preview,
│  │                   DRunScope._before_start/_record_start/_config_source   [SP-12~21, SP-37a]
│  ├─ space, layout, stats, acceptance, surrogate, acquire, stop_rule, ledger, analysis (결정론)
│  │                   analysis + register_round_expectations(llm에서 옮김)    [SP-29]
│  ├─ judgment.py, retro.py, edits.py                                        (선택) [SP-26, SP-34]
│  ├─ flow/ next_round.py, design.py, terminal.py  (믹스인 3개 이하)          (선택) [SP-38a]
│  ├─ slots.py         에이전트 접점(그대로, register_expectations 재내보내기)
│  └─ cli.py           relock_preview만 부른다                                [SP-21]
├─ stage_b/run_scope.py RunExecution, ProjectView, RunScope 위임              (선택) [SP-37b]
├─ ports.py            CultivationAdapter                                    (선택) [SP-32]
virtual_farm/  lab.py(그대로), run.py(그대로. 선택: run_config.py 분리 [SP-32])
tools/         inspect_code.py(결정론 표 원소 추가만), oc_stage_d.py(core.composition 사용)
tests/         golden/(장치·동결 입력·기대값), support/(상수·세계·흐름·검수지 도우미),
               conftest.py(세션 고정 장치: 사본 공장), 계약·특성 시험
```

### 2.2 층별 책임

| 층 | 책임 | 하지 않는 것 |
|---|---|---|
| `core` | 시각, 해시, 감사 기록, 조성·격자 수식 | domain·단계 import |
| `domain` | pydantic 계약, 어휘(Literal), 상수(CONTROL_ID, LOCKED_ROLES) | 계산 흐름 |
| `stage_a/pipeline` 승인 기계 부분 | 파일 저장, 승인 기록 조회, 규칙 표에 따른 유효성·검수 대상 계산, 검수 반영 뼈대 | 단계별 산출물. 규칙 행은 각 단계가 더한다 |
| `stage_a/b/c/d` | 단계 흐름과 그 단계의 규칙 행·검수지 검사 | 다른 단계 규칙 재정의 |
| `stage_d` 결정론 모듈 | 공간, 통계, 대리 모델, 획득, 정지 규칙, 해석, 예상 등록 | 파일·승인·LLM |
| `llm`·`agents` | 프롬프트, 스키마, 검증기(초안 거르기), 호출 계약 | 결정론 규칙(LOCKED_ROLES, 예상 등록) |
| 각 `cli` | 인자, 오류 정책, 명령 분기 | 보호 판단 내부 호출(공개 메서드만 부름) |

### 2.3 지금 → 뒤 대응표 (핵심)

| 지금 | 뒤 | 조각 |
|---|---|---|
| `audit.utcnow`, `llm.client.now`, `stage_d._now_us`, `stage_d`의 `date.today()` 3곳 | `core.clock.now_s/now_us/today`. 옛 이름은 지운다(시험이 쓰지 않는다) | SP-02 |
| `stage_a._D_STARTED_MARK`, `stage_d.D_INPUT`, 명령줄 경로 결합 3곳 | `stage_a.D_INPUT`, `StageA.is_d_project()`, `is_d_project_dir()`. stage_d는 import해서 쓴다 | SP-12 |
| A·B·C·D `approved` if 사슬 | `Validity` 규칙 행(클래스 4곳, 모양 통일) + `StageA.approved` 한 루프. D는 메모만 감싼다 | SP-13 |
| A·B·C·D `_artifact` | `ArtifactRule` 규칙 행. 클래스는 파생→기반, 클래스 안은 선언 순서로 찾는다 | SP-14 |
| 수정 항목 검사 4벌, `_cur_version`·`_pending_*` | `_check_edit_rows`·`_check_row_reasons` 도우미 + `ReviewContext` 인자 | SP-15 |
| `StageA.apply_review` 76줄 + B·D 뒤 덧대기, D `n_before` 추측 | `_read_context` + `_record` + `_after_review(ctx, rec, duplicate)` | SP-16 |
| `_all_d_runs`/`next(...)` 6곳, while 반복 6곳, `review_owner` 2벌 | `_runs`, `_find_d_run`, `_rounds_with`, `_round_chain`, `review_owner` 하나 | SP-17 |
| B·C·D 시작 판정·결속 | `run_starts(round_no)`, `started_runs(round_no)`, 결속 함수 하나(행은 제자리), `_refuse_if_started` | SP-18 |
| 잠금 사본 읽기 3벌, 계획 뼈대 2벌 | `locked_data()`, `lock_label()`, `_base_plan()`·`_finish_plan()` | SP-19 |
| JSON 쓰기 4변형, 감사 묶음 파일 3벌 | `StageA._write` 하나 + `_on_write` 훅, `_save_anchored`/`_load_anchored` | SP-20 |
| 명령줄이 `_later_activity`·`_ever_approved`·`_relock_downstream`·`_relock_blocked`를 직접 부름 | `StageD.upstream_refusal(command)`, `relock_preview(run_no)`, `is_d_project_dir` | SP-21 |
| `DRunScope._mark_started(write=...)`, 설정 파일 두 번 쓰기 | `_before_start`/`_record_start`, `_config_source`, `controller_config(plan, note=, source_approval=)` 한 번 쓰기 | SP-37a |
| C `_plant_conc`/`_plant_detected`, D `_unit_rows_raw`, 도구 `Truth.raw` | `core.composition.plant_composition`, `stats.plant_unit_rows` | SP-22 |
| H10 3갈래, effort·slot 흩어짐 | `agents.common.invoke/call`, `TASK_EFFORT`, `TASK_SLOT` | SP-27 |
| 숫자·ID 검사 4가지 | `llm/text_rules.py`(호출처마다 지금 방식을 인자로) | SP-28 |
| `grounding.register_round_expectations`, 격자 허용 오차 2벌 | `stage_d/analysis.register_round_expectations`, `core/grid` | SP-29 |

### 2.4 분석끼리 겹치거나 충돌한 곳과 결정 (저장소를 직접 확인함)

| 쟁점 | 결정 | 근거 |
|---|---|---|
| 골든 장치 다섯 벌(MCH-01, SDD-00, LLM-00, BAS-01·02, TST-01) | **`tests/golden/` 하나.** 바탕은 TST-01 모양, 변조 행렬·검수지 변조 행렬·명령줄 행렬을 보조 기록기로 붙인다. LLM은 기록기 대신 계약·특성 시험으로 한다(4.1) | 시나리오와 입력은 기준선이라 동결해야 한다 |
| 시계 위치: `core/clock.py`와 `flow/clock.py` | **`core/clock.py` 하나** | llm·agents도 같은 시계를 쓴다 |
| D 표시 이름 | **`D_INPUT` + `is_d_project()` + `is_d_project_dir()`** | 지금 뜻은 "D 입력 파일이 있다"이다. CHN-02·03을 고칠 때 다른 술어를 따로 둔다 |
| 보호 표: `REBUILD_GUARDS` 대 `UPSTREAM_COMMANDS` | **표를 만들지 않는다.** 공개 메서드 2개와 `is_d_project_dir`만 둔다(SP-21) | 진입점 사이 차이는 결함(CHN-03, STR-02, ROB-02)이다. 차이를 표로 재현하는 손잡이는 결함 단계에서 죽는다 |
| 계획 뼈대·잠금 표지 | `_base_plan`·`_finish_plan`, `lock_label`을 SP-19 한 조각으로 | D `run_plan`은 `make_plan` 뒤, 검증 앞에 검사를 끼운다(`stage_d:603-627`) |
| 차수 반복 | **`_rounds_with(*names, start=2)`** | 멈추는 조건이 셋이다(design만, next_round만, 둘 중 하나) |
| 작기 찾기 | **`_find_d_run(run_no) -> DRun`**. 없으면 "작기 {n}가 C·D 설계에 없다". `_round_of_run`의 `next()`는 그대로 | 손상 경로의 오류 종류 유지 |
| `_plant_conc`의 `plan` 인자 | **남긴다**(얇은 감싸개) | docstring(stage_c:222)과 시험이 같은 호출 모양을 쓴다 |
| `_before_data`/`_after_data` | **남긴다** | E 설계 305·1419행 |
| `sample_outcomes` 삭제 | **보류** | 12.7 대응표 #5 시험이 이 함수로 재현성을 본다 |
| `acquire.update_radius` | 삭제. 12.7 #8은 `space.update_radius` 시험으로 | 감싸개뿐이다 |
| `expected_pct` | **삭제**(SP-03) | 호출처 0 |
| `number_table` 이름 충돌 | 에이전트3 쪽을 `baseline_number_table`로(SP-27). D 이름은 그대로 | E 설계 99행 |
| `_dump` 이동 | **옮기지 않는다** | 중복 구현이 없고 시험 36곳이 쓴다. 새 이름을 만들면 옛 이름을 지울 수 없다(4.3 이름 규칙) |
| `table_to_json`·`table_from_json`과 `EvidenceTable.to_json/from_json` | **새 메서드를 만들지 않는다** | 같은 이유 |
| 격자 | `core/grid`에 `STEP_TOL`·`on_step`(llm이 stage_d를 import하지 못한다). `same_value`는 `space` | — |
| `pipeline.py:1517`의 절대 오차 1e-9 | **그대로 둔다**(결함 단계) | 바이트 동일 보장에 예외를 두지 않는다 |
| 0차수 `started` 키가 없을 때의 KeyError | **유지한다**(`_cult()["started"]`) | 손상 파일 경로도 보존한다 |
| MCH-21 2번 `design_version` 조건 | **하지 않는다** | 없으면 D의 DESIGN v3가 0차수 시작 결속을 잘못 탄다 |
| 규칙 표 셋의 평가 방식 | **Validity는 기반→파생 순서로 맞는 행을 모두 통과해야 한다. ArtifactRule은 파생→기반 클래스 순서, 클래스 안은 선언 순서로 첫 행이 이긴다. 검수지 검사는 표가 아니라 지금의 `_check_sheet` 사슬(파생→기반, 첫 예외에서 멈춤)을 그대로 둔다** | `stage_c:63-66`, `stage_d:1881`이 자기 검사 뒤 super를 부른다. C `_artifact`는 INTERPRETATION v1 행 뒤에 다른 버전 거부 행이 있다(`stage_c:308-319`) |
| D `_draw`와 `stats.draw_mvt` | **바꾸지 않는다** | df=0·None과 모양 불일치에서 예외 형·문구가 다르고(`analysis:454-459`, `stats:504-516`) 그 문구가 StageError로 나간다 |
| `super().run_plan(...)`(stage_d:858)을 `self.run_plan`으로 | **하지 않는다** | `@_command`와 `_is_c_run`을 더 거친다. 이득이 없다 |

---

## 3. 하지 않는 것

### 3.1 의도된 차이 (겉보기 중복이지만 합치면 동작이 바뀐다)

**해시·직렬화**

| # | 하지 않는 것 | 이유 |
|---|---|---|
| E-01 | `canonical_json`을 재귀로 바꾸거나 `_dump`와 합치기 | 모든 승인 해시의 함수다. 중첩 모델은 `default=str`로 문자열화된다(`core/hashing.py:11-14`) |
| E-02 | A 단계 목록 해시(`[앞 승인 ID, …]`)를 B~D의 dict 형식으로 바꾸기 | 기존 승인 전부가 무효가 된다 |
| E-03 | 승인 규칙의 예외 범위를 하나로 넓히기 | A는 (StageError, ValidationError), B~D는 (StageError, ValueError)를 잡는다 |
| E-05 | 근거 DB v1(같으면 다시 쓰지 않음)과 v2(`_db_v2_hash`가 saved_at 제외)의 저장 시각 처리 합치기, `_db_v2_hash`를 파일 해시로 바꾸기 | v2 승인 해시나 감사 줄 수가 바뀐다 |
| E-07 | `ReviewRecord`에 필드 더하기, `review.py`의 직렬화 함수·`_NEXT_ROUND_DEFAULTS` 없애기 | 근거 DB 안 승인 사본과 승인 기록의 바이트가 바뀐다 |
| E-08 | 종류별 검수 대상 모양을 범용 함수 하나로 묶기 | NEXT_ROUND v≥2는 `first_round ≤ k` 행만, INTERPRETATION은 작기 번호를 문자열 키로, TARGET v3는 provenance를 포함한다 |
| E-09 | 잠금 표지 `LOCK-{v:06d}@v{v}`와 잠금 승인 ID 합치기 | 승인 ID는 대리 모델 `model_version`과 NEXT_ROUND 산출물에 들어간다 |
| E-10 | check dict의 키 집합·순서, removed 참조 형식, C·D 사유 코드 이름 바꾸기 | 산출 파일과 승인 해시에 들어간다 |
| E-11 | 비슷한 C·D 클래스를 상속으로 합치기, `_M` 기반 클래스 합치기, 별칭을 PEP 695 `type X = …`로 쓰기 | 필드 순서, 검증 설정, LLM 스키마(`$defs`)가 바뀐다 |
| E-26 | 직렬화되는 이름 문자열 바꾸기: `acceptance_module`(`"herb_ai.stage_d.acceptance"`, stage_d:1648), provenance의 `schema_name`(세 방식: `SCHEMAS[task].__name__`, `type(out).__name__`, 리터럴 `"InterpretationDraft"`), `slot_id`(B8·S01·S02·S03·S11·S18), `effort`(`EFFORT_BY_TASK`, agent3 `EFFORT`, `call` 기본 `"medium"`), `prompt_version`, argparse `prog` | TARGET v3·INTERPRETATION 해시와 handoff 파일, 명령줄 오류 출력에 들어간다. 함수를 옮겨도 문자열은 그대로 둔다 |

**수치·난수·예외 문구**

| # | 하지 않는 것 | 이유 |
|---|---|---|
| E-12 | 스칼라 바람직도와 numpy 바람직도 합치기, Aitchison 거리 구현 셋 합치기 | 마지막 비트가 다르다(20만 건 가운데 9,155건 등). 바람직도는 매개변수 읽기만, 거리는 clr 항만 합친다(SP-05) |
| E-13 | 난수 흐름을 합치거나 소비 순서 바꾸기 | 흐름마다 독립이고 순서가 고정이다 |
| E-14 | 4/3을 `cell_multiplier`로, C의 t 분위수 근사를 정확한 함수로, `2.718281828 ** x`를 `math.exp`로 바꾸기, 숫자 표 반올림 통일 | 마지막 비트나 반올림 경계가 바뀐다 |
| E-27 | 산출물로 들어가는 예외 문구의 형·문구·발생 지점 바꾸기: `analysis.py:223`("측정 모형을 맞추지 못했다: {e}"), `analysis.py:448`(Cholesky 실패), `analysis.py:606`("가법 예측 표본 실패: {e}"), `acquire.py:397`(`str(exc)`), `acquire.py:518`("표본 계산 실패: {e}") | trace·checks를 거쳐 승인 해시에 묶인다. 구현을 바꿔 끼우는 조각은 경계 입력에서 예외 동등성을 확인한다(4.2) |

**규칙의 의도된 차이**

| # | 하지 않는 것 | 이유 |
|---|---|---|
| E-15 | `point_blocks` 호출 변형 합치기, "바뀐 요인" 허용 오차 통일, `_mod_problem`의 이중 검사 없애기, D NO_CHANGE와 C `==`를 같게 만들기 | 검수에서 의도적으로 넣은 차이다 |
| E-16 | B·C·D 검증기를 플래그 하나로 합치기, C·D 스키마 합치기, 프롬프트 문구 통일 | C 동작이 조용히 바뀌거나 스키마·prompt_hash가 바뀐다(결함 단계 LLM-15) |
| E-21 | `criteria._level_value`와 `select._num` 합치기, B 농도 대체를 C·D 도우미에 넣기 | C 처리값이나 TARGET v3가 바뀐다 |
| E-28 | C DESIGN v2 수정 항목 검사의 순회 방식 바꾸기 | 지금은 `edits.get("accept_modifications") or []`만 돈다(`stage_c:365`). 값이 null·빈 문자열이면 통과하고, 문자열이면 글자 단위로 돈다. A·B·D식 목록 검사로 바꾸면 지금 승인되는 검수지가 거부된다 |

**순서·번호 체계**

| # | 하지 않는 것 | 이유 |
|---|---|---|
| E-04 | OPERATION_EVENT를 `approved()`로 옮기기, DATA_LOCK 재반영 거부를 멱등 경로 뒤로 옮기기 | REJECTED 처리와 오류 우선순위가 바뀐다 |
| E-06 | 번호 체계 바꾸기(이상 사건 n×100+i, DATA_LOCK 전역 순번, 열린 검수지 glob) | 검수지 파일 이름이자 승인 버전이다 |
| E-17 | D 작기 시작의 검사 → 쓰기 → 시작 기록 순서, `_now_us` 호출 두 번(검사, 기록), `next_round`의 첫 등록부 쓰기(853행), `apply_review` 등록 재시도, 감사 추가 순서 바꾸기 | 상태 근거로 쓰인다 |
| E-20 | `_relock_downstream`("기록이 있었는가")과 `_invalid_chain`("지금 무효인가")의 의미 합치기 | 나열 방식만 공유한다 |
| E-29 | `apply_review` 검사 순서 바꾸기(부록 B) | 오류 우선순위가 바뀐다. 위임은 검수지를 읽기 전이다 |

**메모·저장·형식**

| # | 하지 않는 것 | 이유 |
|---|---|---|
| E-18 | 메모를 A·B·C로 넓히기, 승인 재검증을 명령 사이에 캐시하기 | 변조 시험과 "실패하면 닫는다" 원칙 |
| E-19 | `_write_csv`(utf-8-sig)와 `_write_rows`(utf-8) 합치기, `truth_hash`를 `content_hash`로, `corpus` 두 해시 합치기, 옛 원문 경로 대체 지우기 | 바이트나 기존 프로젝트 호환 |

**경계·시험 장치**

| # | 하지 않는 것 | 이유 |
|---|---|---|
| E-22 | slots 층과 agents 층 합치기, FILTER_REASON을 stage_d로 옮기기, stage_d 안에 공용 명령줄 모듈 두기 | `test_only_slots_imports_agents_in_stage_d`, 설계 11장 #27 |
| E-23 | `test_architecture.py`의 상수 이름·리터럴 튜플·시험 함수 이름 바꾸기(원소 추가는 된다), 12.7 대응표 지우기, `test_virtual_farm_variants.py`의 GOLDEN 다시 만들기, 골든에 subprocess·exec 쓰기 | `inspect_code` RULE_TABLE이 AST로 읽는다 |
| E-24 | `fill_sheet`의 필드 유지 동작 바꾸기, 세션 고정 장치가 살아 있는 StageD 객체나 같은 폴더를 공유하기, `_now_us`를 상수로 고정하기 | SIMULATED 연구원 동작과 골든, G-LEDGER의 단조 시각 요구 |
| E-25 | 시험·도구가 비공개로 쓰는 이름(`_p`, `_read`, `_write`, `_r`, `_cult`, `_started_runs_d`, `_lod_sub`, `_dump`, `_plant_conc`, `_later_activity`, `_relock_blocked`, `_guard_upstream`, `make_client`, `crossover`, `d_run` 등) 지우기 | 4.3 이름 규칙의 허용 범위 |

### 3.2 동작 변화가 필요한 정리 (결함 수정 단계로 미룬다)

- **명령줄 정책 통일 + 공용 모듈(옛 SP-31)**: 종료 코드(A·B·C 2, D 1, 가상 시설 1·2), 잡는 예외 4가지, try 범위, 덮어쓰기 보호, 프로젝트 ID 검사, `--kind` 누락(STR-06·07, ROB-08·09). 먼저 정책을 통일하고, 그다음 손잡이 없는 공용 함수로 뽑는다. 한 PR로 한다.
- **진입점 사이 보호 차이 없애기**(MCH-17 2단계): `StageD.submit_round0` 보호, A 명령줄 보호(CHN-03, STR-02, ROB-02).
- **LLM-15**: B·C 검증기에 D 규칙을 맞추는 일(AIB-05~10, 새 관찰 "C 요인 후보 rationale의 CO2·BND-0001"). 
- **LLM-16**: B·C 슬롯 상태 dict 모양 통일. TARGET v3와 INTERPRETATION v1 해시 대상이 바뀐다.
- **C DESIGN v2 수정 항목 목록 검사 추가**: AIB-07과 함께(E-28).
- **B·C 시작 증거를 FULL로 바꾸기**: CHN-01·STR-03.
- **TARGET v3 검수 대상에서 `provenance.started_at` 빼기**: CHN-03.
- **`pipeline.py:1517` 절대 오차를 상대 오차로**: SDD-03·21의 이론상 차이.
- **`virtual_farm/run.py`를 `demo/`로 옮기거나 명세 D5 예외로 적기**: CON-08. 사용자 결정이 필요하다.
- **`ClaudeClient.structured`의 닿지 않는 재시도 분기**: AIB-01.
- **읽지 않는 직렬화 필드**(`SearchSpace.farm_range`, `MeasurementProtocol.quant_basis`): CON-06.
- **구판 잠금 분기(`stage_d/pipeline.py:199-210`) 삭제 여부**: 병합 커밋 `4fbddf8` 전에 D로 잠근 실제 프로젝트가 있는지 확인한 뒤 결함 단계에서 묻는다. 간결화에서는 남긴다.
- **도구 `oc_stage_d`의 총합 0 경로**(0 나누기 예외): 간결화에서는 예외를 유지한다.

### 3.3 가치가 낮거나 위험이 커서 빼거나 미루는 후보

| 후보 | 처리 | 이유 |
|---|---|---|
| 옛 SP-36 승인 기계 패키지(`herb_ai/chain/`) | **뺀다** | 옮기기만 하는 조각(줄 수 ±0)인데 모듈 4개, 재수출, 상속 두 층이 는다. 7장 결함과 8장 E에 효과가 없다. 승인 기계를 결정론 모듈로 분리하려면 `stage_a/pipeline.py`에서 에이전트 호출(18·33행 import)을 떼어야 하므로 별도 판단이 필요하다 |
| 검증기 파일 3개 분리, `SYSTEM_PROMPTS` 한 리터럴, 알려진 ID 함수 공개(옛 SP-29 일부) | **뺀다** | C·D 검증기는 이미 같은 파일에 있다(`grounding.py:141`, `337`). 시험 7곳·agents·slots import만 바뀌고 7장에 쉬워지는 결함이 없다. 알려진 ID 함수 공개는 실제 API 시험이 필요해질 때 한다 |
| `feasibility.log_target_gaps` | 뺀다 | 효과 대비 범위가 넓다 |
| `EvidenceTable.to_json/from_json`, `core.hashing.to_jsonable` | 뺀다 | 4.3 이름 규칙(옛 이름을 지울 수 없으면 새 이름을 만들지 않는다) |
| D `_draw` → `stats.draw_mvt` | 뺀다 | 2.4 |
| 골든 `explain`(정규화 필드 15종 비교) | 뺀다 | 주 비교는 고정 시계라 필요 없다. 차이는 보존 폴더를 `diff -r`과 JSON 비교로 본다 |
| 선택 시나리오 6개(`d_continue_stop`, `d_adjust_target`, `d_v3_stop`, `d_v2_two_factor`, `d_confirm_5runs`, `d_cli`) | 처음에는 만들지 않는다 | 그 경로를 건드리는 조각이 생길 때 SP-01 커밋 worktree로 기대값을 만들어 더한다(4.1) |
| BAS-19 `VirtualLab.harvest` 일부 꺼내기 | 하지 않음 | 0차수 계산 순서와 난수 순서 위험 |
| BAS-17 `inspect_code.render_markdown` 분해 | 선택(맨 뒤) | 제품 꼬임과 무관 |
| TST-12 겹치는 변조 시험 합치기 | 선택(SP-39 뒤) | 상태별 단언을 잃을 위험 |
| TST-18 시험 import 해석기 통일 | 보류 | RULE_TABLE이 함수 본문을 AST로 읽는다 |
| SDD-12의 `numbers.py` | 하지 않음 | 이름 충돌은 SP-27로 풀린다 |
| `criteria.build_cells`의 미사용 `pub` | 지우지 않고 결함 후보로 | 의도 확인이 먼저다 |
| `domain/round_d.py`(739줄) 쪼개기 | 하지 않음 | 절로 나뉜 순수 계약이고 E 접점(`HandoffE`)이 있다 |
| `stage_c/select.py`, `stage_b/analysis.py`, `stage_c/analysis.py` 분해 | 범위 밖 | C 결함(AIB-03, NUM-01·03·04·06)과 함께 결함 단계에서 |
| 성능(승인 재검증 비용) | 범위 밖 | E-18 |

### 3.4 빅뱅 재작성과 그 밖

- 클래스 계층이나 승인 기계를 한 번에 새로 쓰지 않는다. 규칙 행(SP-13·14)은 기존 클래스 안에서 만든다.
- 시험과 제품을 같은 조각에서 함께 바꾸지 않는다. 기계적 변경(시험 import 경로, 날짜 대역 이음매, 바뀐 비공개 시그니처 호출 1~2곳)만 예외다. 그런 시험 변경은 조각 기록에 줄 번호로 적는다.
- 골든 기대값을 "맞추려고" 다시 쓰지 않는다. 다시 쓰는 경우는 4.1 갱신 규칙을 따른다. 이번 계획에는 그런 조각이 없다.

---

## 4. 안전장치

### 4.1 골든 출력 비교 장치 (`tests/golden/`, SP-00·SP-01)

**동결 입력.** 시나리오는 시험 모듈을 import하지 않는다.
- 시나리오 절차 코드를 `tests/golden/scenarios.py`에 복사해 자립시킨다. 출발점은 원형 `TST/golden_frozen.py`와 `mch/golden.py`인데, 이 원형은 `tests.test_stage_d`, `tests.test_stage_a_e2e`, `tests.test_stage_b`를 import하므로 그 절차와 상수를 옮겨 와야 한다.
- 입력은 `tests/golden/inputs/*.json`에 데이터로 동결한다. 대상: 목적 양식, 모의 응답 등록부(`tests/fixtures/stage_a/papers.py`의 `registry()` 내용. 튜플 키는 `[작업, 키]` 목록으로), 원문 자료, 0·1차수 입력, D 입력, 가상 시설 고장 목록, 수정 경로 초안(`edits.json`), b_only의 화학형 문헌 변형(`chem_below_lod.json`), d_finalize의 납기·시료 상한 덧씌우기(`d_budget.json`).
- 화학형 문헌 변형(SP-00 검증 지적 반영): 원래 등록부의 문헌 V2 값(52.3, 12.1, 7.4)은 모두 `below_lod_relative_pct`(0.1%, 예시값) 이상이라 `build_cultivar_baseline`의 "0.1% 미만 문헌값 → 검출 한계 × `lod_replacement_factor`" 갈래(`feasibility/assess.py:61-63`, SP-22가 바꿀 4곳 가운데 하나)가 한 번도 돌지 않았다. 그래서 b_only만 같은 문헌의 둘째 실험(개화기 수확, 에스트라골 0.03%)을 담은 초안을 쓴다. 다른 시나리오는 원래 초안(에스트라골 nd만)을 써서 "문헌값 없이 미검출만 있는 목표 성분" 갈래(`assess.py:227-229`)를 지킨다. 대체값 계수를 `× 1.0000001`이나 `× 10`으로 바꾸면 b_only가 다름으로 실패한다.
- 납기·GC-MS 시료 상한 덧씌우기(SP-00 검증 지적 반영): 기본 D 입력은 `deadline`과 `gcms_samples_max`가 null이라 정지 평가의 오늘 날짜(`stage_d/pipeline.py:941`), 납기·시료 재검사(`_deadline_problem`, 1567-1592행), status의 `remaining.gcms_samples`가 돌지 않았다(SP-02가 바꿀 `date.today()` 3곳 가운데 2곳). 그래서 d_finalize만 NEXT_ROUND v2의 D 입력에 납기 2026-12-08과 시료 상한 96을 덧씌운다. 두 값은 흐름과 거부 문구를 바꾸지 않는 경계값이다. 고정 날짜 2026-01-01에 탐색 차수 종료 예정일과 납기 상한이 같은 날(2026-07-12)이라, 오늘 날짜를 하루만 늦게 계산해도 NEXT_ROUND v2의 CONTINUE가 막혀 실패한다. 4차수 제안 때 시료 잔여 36이 탐색 필요량 36과 같아, 정지 규칙 선택 거부 사유(`_why_not`, `stop_rule.py:527`)의 시료 비교가 엄격해지면 v4 거부 문구가 바뀐다. **골든이 지키는 시료 비교는 이 하나뿐이다.** 정지 규칙 예산 계산의 시료 비교(`stop_rule.py:268·270`. 4차수에서는 남은 차수가 이미 0이라 `<`를 `<=`로 바꿔도 바이트가 같다)와 `_deadline_problem`의 시료 재검사(`stage_d/pipeline.py:1584`)는 지키지 않는다(SP-00 minor 지적. 사본에서 세 곳을 `<=`로 바꾸면 d_finalize가 같음, 527만 다름). 그래서 이 비교를 옮기거나 바꿔 끼우는 조각(SP-06, 선택 단계 SP-23)은 예외 동등성 확인의 경계 입력에 "잔여 시료 = 필요량"을 넣는다(4.2). 기대값 차이는 입력 범위(D 입력, NEXT_ROUND v2~v4 제안·검수지·승인 해시, handoff, 감사, status의 남은 시료 수)에만 있다. 고정 날짜에서는 제안과 승인이 같은 날이라 `_deadline_problem`이 거부하는 경로(제안 때 허용, 승인 때 납기 초과)에는 닿지 않는다(정지 규칙 선택 검사가 먼저 거부한다). 그래서 납기 재검사를 느슨하게 하거나 빼는 변화는 골든이 잡지 못한다. null 갈래는 d_stop_example과 edits가 지킨다.
- `tests/golden/` 안의 import는 `herb_ai`·`virtual_farm`·`tests.golden`과 표준 라이브러리, numpy, pydantic만 허용한다. 표준 라이브러리라도 동적 import·프로세스 실행 모듈(`importlib`, `runpy`, `subprocess`, `multiprocessing`, `pkgutil`, `zipimport`, `pty`, `posix`, `nt`), os의 프로세스 실행 함수(`os.system`, `os.popen`, `os.exec*`, `os.spawn*`, `os.posix_spawn*`, `os.fork` 등), `__import__`·`exec`·`eval` 이름, `fixtures`·`test_`·`tests/test`를 담은 문자열(docstring 제외)은 쓰지 않는다. 이것을 보는 시험 `test_golden_is_self_contained`를 SP-00에 둔다. 문자열을 조합해 만든 경로로 다른 파일을 읽는 것과 이름을 문자열로 찾는 것(`getattr(os, "system")`)은 검사하지 못한다.

**고정 방식.** 필드를 정규화하지 않고 **시계를 고정해 바이트를 그대로 비교한다.** 실측에서 승인 28건 가운데 9건은 artifact_hash가 시각에 묶여 있었다.

**`frozen_clock()`**
- 기준 시각 `BASE_TIME = 2026-01-01T00:00:00Z`(실제 날짜보다 과거).
- **공유 계수기**를 쓴다. 초 단위 시각 함수(`utcnow`, `now`, 뒤의 `clock.now_s`)와 마이크로초 함수(`_now_us`, 뒤의 `clock.now_us`)는 불릴 때마다 같은 계수기를 1초 진행하고, 그 시각을 지금 코드의 형식 식 그대로(`isoformat(timespec="seconds")`, `isoformat(timespec="microseconds")`) 돌려준다. 그래서 시각 호출의 개수·순서·위치가 바뀌면 바이트가 바뀐다. 두 형식의 시각이 서로 같은 순서를 지키므로 실제 시계와 같은 단조성을 유지하고, G-LEDGER(`ledger.py:169-172`, 등록 < 시작)도 통과한다.
- `today()`는 2026-01-01이다. 계수기가 86,400에 닿으면(시각이 다음 날 00:00:00이 되므로) 장치가 실패한다(날짜와 시각이 어긋나지 않게).
- 모의 클라이언트를 감싸 `structured` 호출마다 계수기를 한 칸 진행한다. 그래서 provenance `now()`를 LLM 호출 앞뒤로 옮기는 변화도 잡힌다(지금 `started_at`은 호출이 끝난 뒤의 시각이다, `agents/common.py:13-22`, `agent3_analysis.py:55-66`).
- 대역 지점은 옛 지점과 새 지점의 **합집합**이고, 없는 속성은 건너뛴다(`monkeypatch.setattr(..., raising=False)`). 옛 지점 9곳: `core.audit.utcnow`, `stage_a.pipeline.utcnow`, `stage_c.pipeline.utcnow`, `llm.client.now`, `agents.common.now`, `agents.agent1_research.now`, `agents.agent3_analysis.now`, `stage_d.pipeline._now_us`, `stage_d.pipeline.date`(`datetime.date`를 상속한 대역 클래스). 새 지점 3곳: `core.clock.now_s/now_us/today`. 그래서 같은 골든 코드로 기준 커밋에서도, SP-02 뒤에도 기대값을 만들 수 있다. 모듈은 `herb_ai.core.clock`만 선택 import이고 나머지 8개 모듈은 바로 import한다(그 모듈을 없애는 조각은 이 계획에 없다. 생기면 골든 장치 import가 큰 소리로 실패한다).
- 키 환경 변수 두 개(`SMARTFARM_ANTHROPIC_API_KEY`, `ANTHROPIC_API_KEY`)를 지워 AUTO가 MOCK이 되게 한다.
- 시나리오를 시작할 때 `load_catalog`·`load_crop_profile`의 `lru_cache`를 비운다(`knowledge/catalogs.py:13-24`).

**시각 출처 시험** (`tests/test_clock_sources.py`, SP-00)
- (a) 시각 원천 호출(`datetime.now`, `date.today`, `time.time`, `time.clock_gettime`, `fromtimestamp` 등. `datetime`·`date`에서 속성 체인으로 닿는 `datetime.min.now()`, `datetime.fromisoformat(s).now()`도 센다. 시각에 기반한 간접 원천 `uuid.uuid1`, `os.path.getmtime`, 파일 시각 속성 `st_mtime`·`st_ctime`·`st_atime`도 센다)이 허용 목록에만 있다. 기준 커밋 허용 목록은 `core/audit.py`, `llm/client.py`, `stage_d/pipeline.py`(now와 today 3곳)이고, SP-02 뒤에는 `core/clock.py`뿐이다. `llm/claude_client.py`의 `time.monotonic`(43·73행)은 "모의 모드에서는 쓰지 않음"으로 허용한다. 범위는 herb_ai·virtual_farm이다.
- (b) 시각 함수(`utcnow`, `now`, `_now_us`, `now_s`, `now_us`, `today`)를 **이름으로 import하는 모듈 집합**이 기대 목록과 같다. 대역 지점 이름을 그 지점 모듈에서 이름으로 가져가는 것(`from herb_ai.stage_d.pipeline import date`)도 센다. 기준 커밋 기대 목록은 5개 모듈이고 SP-02 뒤에는 0개다. 새로 이름 import를 더하면 이 시험이 실패한다. star import(`from datetime import *` 등)는 이름 import를 숨기므로 어느 모듈에서든 쓰지 않는다. 또 **import 시점에 시각 함수나 대역 지점을 붙잡거나 부르는 곳**(모듈 수준·클래스 본문의 대입과 호출, 함수의 기본 인자·데코레이터. 예: `_STAMP = utcnow`, `_S = clock.now_s`, `_snap = audit.utcnow`, `_D = pipeline.date`, `field(default_factory=now)`, `def f(clock=utcnow)`)이 없어야 한다. 함수 본문 안의 참조는 부를 때마다 모듈 속성을 다시 읽으므로 허용한다. `getattr(모듈, "utcnow")` 우회는 범위 밖이다(새면 골든 바이트 비교가 실패한다).
- 고정 시계가 실제로 바꿔 끼우는 지점(`patched_sites()`)이 기대 목록(기준 커밋 옛 지점 9곳, SP-02 뒤 새 지점)과 같고, 나갈 때 되돌린다.
- 형식 계약(SP-00 검증 지적 반영): 고정 시계는 시각 함수를 통째로 바꿔 끼우므로 제품 쪽 형식 식(`isoformat`의 `timespec`, 시간대)이 바뀌어도 골든 바이트는 그대로다. 그래서 대역 지점마다 고정 시계 밖에서 원래 함수를 불러, 숫자를 0으로 바꾼 모양(`re.sub(r"\d", "0", …)`)이 대역값과 같은지 본다. 날짜 지점은 원래 `today()`의 형과 `isoformat()` 모양을 본다. 지점 목록이 `patched_sites()`라 SP-02 뒤에는 그대로 `core.clock` 지점에 적용된다.

**비교 대상 흐름**

| 시나리오 | 내용 | 파일 수 / 계수기 / 시간(SP-00 실측) | 실행 |
|---|---|---|---|
| `b_only` | StageB: 이상 사건, 제외 수정 검수, TARGET v3. 화학형 문헌은 0.1% 미만 문헌값이 있는 변형 | 42 / 75 / 0.4초 | 기본 |
| `c_only` | StageC: ADJUST_TARGET에서 CONFIRM으로 재결정, 작기 2개, 근거 DB v2 | 72 / 119 / 2.1초 | 기본 |
| `d_finalize` | REACHABLE_FORM, V1, CONTINUE → CONFIRM_ROUND → FINALIZE, handoff. D 입력에 경계값 납기·시료 상한(`d_budget.json`) | 153 / 220 / 11.3초 | 기본 |
| `d_stop_example` | 예시 양식, ADJUST_TARGET 권고를 STOP으로(사유 포함), stop_report | 78 / 117 / 1.4초 | 기본 |
| `edits` | C DESIGN v2 수정안 채택, D NEXT_ROUND 수정안 채택과 연구원 직접 수정(`set_candidate_value`), 확인 플래그 동의 | 117 / 168 / 5.2초 | `--all` |

시간은 `python -m tests.golden check --all`의 시나리오별 실측이다(같은 기계). 계수기는 시나리오 끝의 값(시각 호출 + LLM `structured` 호출)이다. pytest에서는 골든·시각 출처 시험 10개가 약 16초(d_finalize 11.0초, c_only 2.2초, d_stop_example 1.4초, b_only 0.4초, 나머지 1초 미만)를 더한다. 전체 시험은 385개 통과·4개 건너뜀, 약 140초다(새 시험을 뺀 375개는 약 127초). SP-01a 뒤에는 보조 기록기 시험 1개가 더해져 386개다. SP-01b 뒤에는 LLM 계약 3개, LLM 특성 11개, LLM 검증기 갈래 23개, H10 특성 9개, 이음매 18개가 더해져 450개다(새 시험은 모두 합쳐 약 6초). 시간이 문제가 되면 d_finalize만 기본 시험에서 빼는 방안을 사용자에게 묻는다(9장 질문 1).

**manifest 내용** (`tests/golden/expected/<시나리오>.json`)
- `scenario`, `baseline_commit`(58d9997), 환경(`python`, `numpy`, `pydantic`, `pydantic_core`, OpenBLAS 실행 커널 `blas_core`), `clock`
- 정보 필드(비교하지 않는다): `product_code`(실행할 때의 HEAD 커밋, 제품 코드가 기준 커밋과 같았는가, 다른 파일. 기준은 `tests/golden/baseline_product.json`의 파일별 sha256), 환경의 BLAS 이름·버전·빌드 설정과 `platform.machine()`·CPU 이름(다른 기계에서 마지막 비트가 달라 실패했을 때 원인을 보려고 남긴다). 빌드 설정에는 빌드 기본 커널(Haswell)이 적히고 실제 실행 커널은 `blas_core`에 있다
- `files`: {상대 경로: sha256}
- `dirs`: 빈 폴더 목록
- `approvals`: [review_id, kind, version, decision, artifact_hash, 소유 범위에서 유효한가]
- `status`: 그 단계 명령줄과 같은 식의 **문자열**. D는 `json.dumps(st.status(), ensure_ascii=False, indent=1, default=str)`이고 A·B·C는 `default` 없이 덤프한다(명령줄처럼 직렬화할 수 없는 값이면 실패한다). 키 순서까지 문자열로 비교한다
- `checks`: `ledger_verify` 결과의 같은 방식 문자열, `verify_terminal`
- `refusals`: 시나리오 안에서 기대한 거부의 (예외 형, 문구)

**보조 기록기** (SP-01)

1. **변조 행렬**(`tamper`). `d_finalize`와 `c_only` 끝 상태에서 파일마다 사본을 만들어 바꾸고 관찰한다.
   - 변조 방식: JSON은 문법 손상(끝 5바이트 자르기), 파일 삭제, 첫 최상위 키 삭제, 끝 최상위 키 삭제, dict↔list 형 바꾸기, 원형의 `_tamper` 키 추가. JSONL은 중간 줄 손상, 한 줄의 `event` 키 삭제, 끝 줄 자르기, 파일 삭제. CSV는 끝에 `x` 줄 덧붙이기와 삭제.
   - 관찰: 17개 (종류, 버전)과 끝 상태의 작기 단위 승인의 `approved`와 `review_owner(...).approved(...)`, 작기별 잠금 버전, `verify_terminal`, status·`ledger_verify` 문자열의 sha256(차이가 나면 골든 `check --keep`으로 전체 문자열을 본다), `_invalid_chain()`, `_later_activity(1)`, 관찰이 파일을 바꿨는가. 잡히지 않고 올라오는 예외는 형 이름으로 기록한다.
   - `reviews/` 폴더의 검수지는 건너뛴다(검수지 변조 행렬이 맡는다).
   - 빠른 모드(`--quick`, 파일 형식마다 문법 손상과 원형 방식(JSON 끝 5바이트·`_tamper` 키, JSONL 중간 줄·끝 줄, CSV `x` 줄))는 사례 340개로 프로세스 4개에 약 4분, 전체는 사례 966개로 프로세스 4개에 약 10분이다(SP-01 실측, 4코어. 사본마다 독립이라 `--shard K/N`으로 나눠 돌리고, 전체 기대값은 조각 결과를 `--merge`로 합친다).
2. **검수지 변조 행렬**(`sheets`). 시나리오 함수가 `apply_review`를 부르기 직전마다 `on_sheet(kind, version, root)` 콜백을 부르게 하고, 그 순간의 프로젝트를 사본으로 잡는다. 대상은 열린 검수지 TARGET v1~v3, SCREENING, EVIDENCE_TABLE v1·v2, DESIGN v1~v3, OPERATION_EVENT, DATA_LOCK, INTERPRETATION v1·v2, NEXT_ROUND v2·v3다.
   - 변조: decision 누락, reviewer 공백, reason 공백, kind·version 불일치, artifact_hash 변경, edits 비dict, 허용 안 된 키, 사유 없는 행, 목록 아닌 행, 수정 항목 값 null·문자열·dict(E-28), 수정 항목이 있는데 APPROVED, 사유 없는 REJECTED, override 비bool, 엉뚱한 종류의 cultivar_decision, meta 필드 오류(meta_option, meta_target, flag_acks), APPROVED_WITH_EDITS 요건(수정 내용 없음, 사유 없음), 수정 항목 검사 안의 순서(허용 안 된 키의 값이 목록도 아님, 둘째 수정 키의 사유 없는 행, 앞 키는 사유 없는 행이고 뒤 키는 목록이 아님), D NEXT_ROUND 갈래(meta_option 삭제, 사유 있는 올바른 수정 행. v3(CONFIRM_ROUND)에서는 "CONTINUE일 때만" 거부, v2에서는 선택지 검사를 지나 수정 반영에 닿는다), 없는 작기의 OPERATION_EVENT 9999, 검수지 없는 DATA_LOCK 99, d_finalize 끝 상태에서 같은 검수지의 재반영(NEXT_ROUND v2·DESIGN v3은 작기 시작 뒤, NEXT_ROUND v4는 D 종료 산출물 뒤), 그리고 오류 두 개를 겹친 조합 19개.
   - 겹친 조합은 부록 B 3~17번에서 두 오류가 함께 있을 수 있는 인접 쌍을 모두 덮는다(함께 있을 수 없는 쌍은 8↔9, 12↔13). 예외를 내지 않는 5번(빈 reason 정리)은 그 값을 읽는 11번·13번과의 순서를 조합으로 덮는다. 17번 안(D `_check_sheet`의 NEXT_ROUND 갈래)에서는 meta_option 없음 ↔ CONTINUE 전용 수정 쌍을 조합으로 덮는다(덮지 않는 갈래 안 쌍은 단계 0 기록 3.4). 쌍마다 그 두 검사를 바꾼 돌연변이가 잡히는지 확인한 표는 단계 0 기록 3.6(3회차에 더한 쌍은 3.8)에 있다. SP-15(`_check_edit_rows`, D `_check_sheet`의 `_pending_choice`·`_pending_acks`를 ctx로)·SP-16(`_read_context`)은 이 행렬로 순서와 D NEXT_ROUND 갈래(meta_option 누락, CONTINUE 밖의 수정 행, 작기 시작·종료 산출물 뒤 재결정)가 그대로인지 본다. 갈래마다 그 검사를 끄거나 넓힌 돌연변이가 잡히는지 확인한 표는 단계 0 기록 3.7에 있다.
   - 기록: (예외 형, 문구, 반영 뒤 바뀐 파일의 해시).
   - 약 40초다(SP-01 실측, 행 838개).
3. **명령줄 행렬**(`cli`). 프로세스 안에서 `main(argv)`를 부르고 `SystemExit`을 잡는다. 행마다 종료 코드, **표준 출력 전체와 표준 오류 전체**(절대 경로는 `<ROOT>`로, 저장소 루트는 `<REPO>`로), 빈 폴더 생성 여부, 트레이스백 예외 형과 문구를 기록한다. 프로젝트 상태는 골든 시나리오 끝 상태의 사본을 쓴다. 행 정의:
   - 모든 명령줄(A·B·C·D, `virtual_farm.run`): `--help`, `--project` 누락(argparse 오류), 잘못된 `--kind` 값(`virtual_farm.run`에는 `--kind`가 없어 알 수 없는 인자 경로).
   - A·B·C 양식 명령(`form-template`, `round0-template`, `round1-template`): `--crop` 없음, 양식이 없는 작물(`--crop NOPE`, 지금은 FileNotFoundError 트레이스백). D `d-template --crop NOPE`(종료 1).
   - A: `review-apply`에 `--kind` 없음(지금 동작: `None_v1.json`을 찾는다), 없는 프로젝트의 `status`, `submit-form`에 없는 파일(지금은 트레이스백), 빈 프로젝트의 `chemotype --mode MOCK`(표준 출력 "LLM 모드:", 앞 승인 없음 거부, 프로젝트 폴더 생성).
   - B: 빈 프로젝트의 `lock-data`(앞 승인 없음 거부)와 `review-apply --kind DESIGN`(검수지 없음. 둘 다 양식 명령이 아닌데 프로젝트 폴더를 만든다), D 프로젝트에서 재생성 명령(거부), `submit-round0`에 `--file` 없음, `status`.
   - C: D 프로젝트에서 `analyze`·`update-evidence` 복구 경로(허용되는 상태와 거부되는 상태 둘 다. `update-evidence`의 허용은 다시 만든 해석 v1을 승인한 뒤 근거 표를 실제로 다시 만드는 데까지 간다). 복구 판정(`stage_c/cli.py:64-66`)의 조건 넷이 저마다 거부를 결정하는 상태를 둔다: 해석 승인 유효, D 활동만(D 종료 뒤 C 해석 v1 거부 반영), 복구 대상 밖 명령만(D 활동 없는 D 프로젝트의 `propose`). 그 밖에 `propose`에 `--file` 없음, 작기 명령에 `--run` 없음, D 프로젝트의 작기 명령, `review-apply`에 `--kind` 없음.
   - D: 없는 프로젝트 폴더, `d-template`, `lock-data --force-relock`에 `--reason` 없음, `lock-data --force-relock --reason`(표준 오류의 재잠금 미리보기. 세 꼴을 저마다 돌린다: 하류 승인 목록(C 복구 경로, NEXT_ROUND v2 승인 직전 사본), 목록과 "복구 불가"(D 끝 상태), "없음"(INTERPRETATION v2 승인 직전 사본, 하류 승인 없는 강제 재잠금 성공)), `review-apply` NEXT_ROUND(표준 오류의 "다음:"), `ledger-verify`(표준 오류의 "주의:"), `status`, `--mode MOCK`의 LLM 명령(표준 출력 "LLM 모드:").
   - 가상 시설: 잘못된 고장 인자, 진실 변형 오류(지금은 트레이스백, 7.3).
   - 묶음 51개, 행 75개, 약 15초다(SP-01 실측).
4. **LLM 계약·특성 시험**(조각마다 전체 시험을 기록해 비교하는 플러그인은 두지 않는다. 수집기는 기준 커밋에서 한 번만 `-p`로 부른다).
   - `tests/test_llm_contracts.py`: 작업마다 `SYSTEM_PROMPTS[task]`의 sha256, `prompt_hash(task)`, `PROMPT_VERSION`, `SCHEMAS[task].__name__`(provenance의 `schema_name`), `SCHEMAS[task].model_json_schema()`의 정규 JSON(키 정렬, 공백 없음) 해시를 기대값 표와 비교한다. JSON 스키마에 나오지 않는 검증 설정(`Field(strict=True)`, `ConfigDict(allow_inf_nan=False)`, `extra`)은 **검증 설정 해시**(출력 스키마에서 닿는 모델마다 `model_config`와 `repr(FieldInfo)`)로 따로 본다(SP-01b 검증 지적. `tests/test_stage_d_review_fixes_b.py`의 F08·F11도 지킨다). 검증 설정은 응답을 받는 쪽의 검사라 실제 API 재검증 기준(4.3)에는 넣지 않는다. 스키마 해시와 검증 설정 해시는 pydantic 버전이 기준(2.13.5, 2.46.5)과 다르면 이유를 밝혀 건너뛴다.
   - `tests/golden/llm_cases.json` + `tests/test_llm_characterization.py`: 기준 커밋에서 한 번만 `tests/golden/harvest_llm.py`로 시험을 돌리며(`python -m pytest -q -p tests.golden.harvest_llm -p no:cacheprovider`) `grounding.py`의 공개 검증 함수(`check_`로 시작) 전부, `register_round_expectations`, `render_input`의 입력(인자를 이름별 JSON으로)과 출력을 모은다. 함수마다 입력 해시로 중복을 빼고, 출력 모양(사유 코드·판정 값 집합, `render_input`은 작업 이름)이 다른 것 → 고정 사례(모듈 전역 `HARVEST_PIN = True`인 시험 파일 `tests/test_llm_validator_branches.py`가 부른 입력) → 출력이 다른 것 → 나머지 순서로 고르되 같은 무리 안에서는 작은 사례를 먼저 골라 최대 30건을 남긴다. 출력 모양마다 하나와 고정 사례는 늘 담고(담지 못하면 쓰지 않는다), 그 밖은 함수마다 파일에 더하는 크기 상한(약 20KB, 같은 blob은 한 번) 안에서만 더한다(SP-01b 검증 2회차 반영 뒤 실측: 파일 352KB, 사례 173건, blob 90개). 수집 중에는 키 환경 변수를 지우고 문헌 검색의 네트워크 함수(`search._get`)를 `SearchUnavailable`을 올리는 함수로 바꿔 끼워, 네트워크가 열린 환경에서 다시 모아도 결과가 같다. 기본 파일에는 `testpaths` 전체를 거르지 않고 돈 수집만 쓴다. 시험 경로·노드 인자가 `testpaths`와 다르거나, `-k`·`-m`·`--collect-only`·`--ignore`가 있거나, 특성 시험 밖의 시험을 뺐으면(`--deselect`, `--lf` 등) 쓰지 않는다(일부만 돈 수집은 사례를 조용히 줄인다. 그런 실행은 `GOLDEN_LLM_OUT`으로 다른 파일에 쓴다). 쓰기 전에 고른 사례를 JSON 왕복 뒤 원래 함수로 다시 불러 출력이 같은지 확인한다. 특성 시험은 시험을 다시 돌리지 않고, **논리 이름 → 호출 대상 표**(예: `"check_round_agent2": "herb_ai.llm.grounding:check_round_agent2"`, 인자마다 pydantic 모델 경로)로 이 사례를 재생해 출력을 비교한다. 인자 안의 모델은 그 모델의 필드 주석에서 닿는 모델·Enum으로 `model_construct`해 되살리고(검증 없이 값 그대로. NaN을 담은 초안도 재생된다), 호출 객체 인자(`point_check`)는 수집 때 기록한 (인자 → 결과) 표로 되살린다(기록에 없는 인자로 불리면 실패). 함수를 옮기는 조각은 이 표의 경로 문자열만 고치고 기대값은 그대로 둔다. 표의 모듈은 `importlib` 없이 이미 불러 둔 모듈(`sys.modules`)에서 찾는다(`inspect_code`가 시험의 `importlib`를 허용 목록 밖 위험 호출로 본다). 새 모듈이 `herb_ai.stage_d.pipeline`과 함께 불리지 않으면 시험 머리에 import를 더한다.
   - 사례는 시험이 부른 입력에서만 나온다. 기준 커밋의 기존 시험은 A·B·C 검증기의 거부 갈래 여럿을 한 번도 부르지 않아, `grounding.py` 함수 본문의 대문자 사유 코드 리터럴 91곳 가운데 17곳(A·B·C 함수 45곳 가운데 17곳: `check_factor_proposals` 3, `check_agent2` 4, `check_judgments` 4, `check_interpretation` 1, `check_answer`·`_list_ok` 5)을 바꿔도 특성 시험이 잡지 못했다(SP-01b 검증 지적). D 단계 경계 셋(`NONE_MAX_PCT` 5→6, 다음 행동 표현 "계속 탐색" 삭제, `_strip_ids`의 정렬 방향)도 마찬가지였다. 그래서 `tests/test_llm_validator_branches.py`(갈래마다 최소 입력, 우선순위, 경계값, 단어 목록의 단어마다 한 문장, D 경계 셋)를 더하고 그 입력을 고정 사례로 모았다. SP-28이 텍스트 규칙 모듈로 옮기는 경계(숫자 대조에서 빼는 ID 토큰 정규식의 갈래: B·C `_ID_TOKEN`의 `\d+번`·`[-_]?`, D `_D_ID_TOKEN`의 접두어·`[CMX]\d+`·`\s*` 등. `_code_in`의 밑줄 경계, D NO_CHANGE의 `<`, `_GRID_TOL` 값, 해석문 버린 비율 기본값 0.3)도 처음에는 전체 시험 어디에서도 지켜지지 않아(SP-01b 검증 2회차 지적) 갈래마다 고정 입력을 더했다. 판정 코드·표현 단어 목록 가운데 갈래 시험이 문장을 두지 않았던 값(B 판정 코드·표현 전부, D 판정 코드 가운데 시험의 자기 값이던 POSITIVE·MEETS·BETTER)도 함께 더했다. 다시 돌린 탐침의 결과는 단계 0 기록 4.2·4.6·4.7에 있다. 남은 한계: 같은 출력 모양 안의 값에만 따라 달라지는 변화와, 고정 사례 밖의 입력에만 나타나는 변화는 담은 사례에 따라 잡히거나 잡히지 않는다(단계 0 기록 4.4).
   - `render_input`과 프롬프트의 정상 경로는 골든의 `provenance.jsonl`(작업 8개 모두의 prompt_hash·input_hash·output_hash·schema_name)이 함께 지킨다.
5. **H10 특성 시험**(`tests/test_llm_failure_contract.py`). 실패하는 가짜 클라이언트로 다음을 단언한다. `draft_baseline_interpretation`의 반환값이 `(None, {'passed': False, 'reason': 'H10:<kind>', 'kept': [], 'removed': []}, None)`이고 dict 키 순서가 그대로다(`list(d)` 비교). `agents.common.call`이 `(None, None, 'H10:<kind>')`를 돌려준다. A의 에이전트1 호출(`screen_publication`, `extract_publication`)은 `LLMFailure`를 그대로 올린다.
6. **이음매 시험**(`tests/test_seams.py`). 시험이 바꿔 끼우는 이름(부록 C)이 그 모듈 속성으로 남아 있는지 `hasattr`로 보고, 제품 코드가 그 이름을 `from 모듈 import 이름`(또는 `*`)으로 따로 가져가지 않는지 AST로 본다(예: `search._get_json`은 모듈 전역 `_get`을 부른다). import 시점에 이음매를 붙잡는 곳(모듈 수준·클래스 본문의 식, 함수의 기본 인자·데코레이터에서 이음매를 읽는 것. 예: `_X = search._get`, `def f(c=make_client)`)이 없는지도 본다. SP-01b 검증 지적을 반영해 셋을 더 본다. (가) 점 없는 이음매마다 제품 함수 본문 어딘가가 그 경로로 읽는다(그 모듈 안의 맨 이름 `make_client(…)`, 다른 모듈의 모듈 속성 `S.crossref_status(…)`). (나) 다른 모듈에서 가져온 이음매(`make_client`, `StageD`, `cholesky_jitter`, `analyze_condition`, `select_conditions`, `date`)는 그 모듈의 함수 본문이 원래 대상을 다른 경로(`_cli.make_client`, 별칭 import)로 읽지 않는다. (다) 그 모듈에서 정의한 이음매(`DEFINED_HERE`: `search._get`, `search.crossref_status`, `Ledger.append`, `lab.VARIANT_DIR`)는 최상위 정의가 그 모듈에 남고 import로 묶이지 않는다(정의를 새 모듈로 옮기고 가져오게 하면 옮긴 모듈 안의 호출이 이음매를 거치지 않는다). 읽는 곳 여럿 가운데 일부만 이음매 밖 경로로 옮기는 것과 문자열 `getattr`은 보지 못한다(단계 0 기록 4.4).
7. **해석 지도**(`resolve`). StageA·StageB·StageC·StageD·RunScope·CRunScope·DRunScope에서 공개·비공개 이름마다 MRO로 찾은 정의(소유 클래스)와 그 AST 해시(docstring 제외 `ast.dump`. 클래스 본문의 값 정의는 그 문장)와, 지정한 모듈(기본: herb_ai, virtual_farm의 모든 .py)의 함수별 AST 해시를 출력한다. 모듈 수준과 클래스 본문의 값 정의(대입문)도 `=이름`(`클래스.=이름`) 키로 값 식의 해시를 출력한다(SP-01b 검증 지적: 옮기기 조각에서 상수 값이 바뀌는 것, 예: `NONE_MAX_PCT`, SP-29의 `_GRID_TOL`·`_STEP_TOL` → `core/grid.py`의 `STEP_TOL`). 출력에는 시각·경로·커밋이 없어 같은 코드면 바이트가 같다. 옮기기만 하는 조각(SP-29의 함수 이동, 선택 단계의 SP-26·37b·38a)에서 앞 커밋과 이 조각의 출력을 `--compare`로 비교한다(없어진 함수·값과 해시·이름이 같은 새 것은 "옮김", 이름이 다르고 값 해시가 같은 새 값 정의는 "옮김(이름 바뀜, 값 같음)"으로 묶는다). 모듈 수준 `if`·`try` 안의 문장과 import가 가리키는 대상은 보지 않는다.

**명령** (작업 폴더는 저장소 밖 임시 폴더)

```
python -m tests.golden write --all --update-expected # 기대값. SP-01 커밋 worktree에서만(제품 코드 = 58d9997이 아니면 거부)
python -m tests.golden write --all --out <폴더>       # 다른 폴더에 쓰기(결정성 확인용. 제품 코드 검사는 같다)
python -m tests.golden check                         # 기본 4개(기본 시험에도 포함, 실측 +약 16초. 아래 참고)
python -m tests.golden check --all                   # edits 포함
python -m tests.golden check --scenario X --keep <폴더>   # 실패 때 산출물을 남겨 diff -r로 본다(시나리오 폴더가 비어 있지 않으면 종료 코드 2)
python -m tests.golden tamper --check [--quick] [--shard K/N]   # 변조 행렬(셸에서 K = 0..3을 따로 띄워 나눠 돌린다)
python -m tests.golden tamper --write --shard K/N --out <조각 K>  # 전체 기대값을 나눠 만들고 --merge <조각 0..N-1>로 합친다
python -m tests.golden sheets --check                # 검수지 변조 행렬
python -m tests.golden cli --check                   # 명령줄 행렬
python -m tests.golden resolve --out <파일> [--compare <앞 커밋 출력>]   # 해석 지도
python -m pytest -q -p tests.golden.harvest_llm -p no:cacheprovider   # LLM 특성 사례 수집(기준 커밋에서 한 번만)
```

**환경 버전**
- manifest의 python·numpy·pydantic·pydantic_core 버전이 지금과 다르면 pytest 안의 골든 시험은 실패하지 않고 이유를 밝혀 건너뛴다. numpy 버전이 바뀌면 코드와 무관하게 대리 모델 표본이 바뀌기 때문이다(RCL-01: 후보 좌표·표준편차가 버전마다 다르다).
- OpenBLAS 실행 커널(`blas_core`)도 같은 방식으로 비교한다(SP-00 검증 지적 반영). 버전이 같아도 AVX2만 있는 기계(Haswell·Zen 커널)에서는 d_finalize·d_stop_example·edits의 마지막 비트가 달랐다. 기대값은 SkylakeX 커널(AVX-512)로 만들었다. 커널은 `ctypes`로 OpenBLAS의 `get_corename`을 불러 읽고, 못 읽으면 `unknown`이다. 커널은 numpy를 불러오기 전에 `OPENBLAS_CORETYPE` 환경 변수로만 바꿀 수 있고 그 CPU가 지원하는 커널만 쓸 수 있으므로, pytest 안에서 고정하지 않는다.
- 간결화 기간에는 `tests/golden/constraints.txt`(numpy==2.5.3, pydantic==2.13.5, pydantic_core는 그 짝)로 버전을 고정한다.
- 조각 확인 절차의 `python -m tests.golden check`는 버전이나 커널이 달라 건너뛰면 종료 코드 3을 내고, 그 조각 확인은 **실패**로 본다. 건너뛴 채로 조각을 올리지 않는다.

**갱신 규칙**
- 기대값의 기준은 **SP-01 커밋**이다(SP-01은 SP-01a·SP-01b 커밋 둘로 나눈다, 6장 SP-01). 이 커밋은 제품 코드가 58d9997과 같고 골든 코드를 포함한다. 기대값을 다시 만들거나 시나리오를 더할 때는 이 커밋을 worktree로 꺼내 `write --update-expected`만 한다. `write`는 `--update-expected`나 `--out` 없이는 쓰지 않고, 제품 코드(herb_ai, virtual_farm, tools)가 `baseline_product.json`과 다르면 거부한다(종료 코드 4, 강행은 `--force`이고 manifest에 `matches_baseline: false`로 남는다). `--update-expected`는 기존 기대값의 환경(버전·커널)이 지금과 달라도 거부한다(종료 코드 4, 강행은 `--force`). 기준 환경이 조용히 바뀌지 않게 하려는 것이다. git 명령은 부르지 않는다(E-23). `test_golden_is_self_contained`가 기대값마다 `product_code.matches_baseline`이 참인지 본다. 조각 작업 중 산출물을 보려면 `check --keep`을 쓴다.
- 비교가 실패하면 `--keep`으로 남긴 두 산출물을 `diff -r`과 JSON 비교로 본다. 시각 값만 밀렸다면 시각 호출 횟수나 위치가 바뀐 것이다. 이것도 제품 변화로 보고 되돌린다.
- 의도한 직렬화 변화는 이번 계획에 없다. 생기면 그 조각을 "직렬화 변화"로 표시하고, `docs/reviews/`에 바뀐 파일·필드와 무효가 되는 승인 (종류, 버전)을 적고, 기준 커밋으로 만든 구판 프로젝트를 새 코드로 열어 `status`와 `approved`를 비교한다.
- `write`를 경로 길이가 다른 두 폴더에서 돌려 결과가 같아야 한다(`PYTHONHASHSEED`를 1과 2로 바꿔서도).

### 4.2 조각마다 확인 절차

| 이름 | 명령 | 쓰는 조각 | 대략 시간 |
|---|---|---|---|
| 기본 확인 | `python -m pytest -q`(수집 이름 집합이 앞 조각과 같거나 바뀐 이름을 기록) + `python -m tests.golden check` + `python tools/inspect_code.py --strict --out <작업 폴더>/report.md --json <작업 폴더>/report.json` + `python tools/check_concept_terms.py` | 모든 조각 | 3분 |
| 전체 시나리오 | `python -m tests.golden check --all` | 제품 코드를 바꾸는 모든 조각 | 30초 |
| 변조 행렬 | 빠른 모드 `tamper --check --quick`, 전체 `tamper --check`(둘 다 `--shard K/N`으로 프로세스 4개에 나눠 돌린다) | 빠른 모드: 제품 코드 조각. 전체: SP-12~SP-21, SP-37a(선택 단계는 SP-37b, SP-38a) | 4분 / 10분(프로세스 4개) |
| 검수지 변조 행렬 | `python -m tests.golden sheets --check` | SP-12~SP-16, SP-18(선택 단계는 SP-34) | 40초 |
| 명령줄 행렬 | `python -m tests.golden cli --check` | SP-07, SP-12, SP-21, SP-37a, 가상 시설·명령줄을 건드리는 조각 | 15초 |
| LLM 계약·특성 | 기본 확인에 포함(`test_llm_contracts.py`, `test_llm_characterization.py`, `test_llm_validator_branches.py`, `test_llm_failure_contract.py`). 검증기를 다시 짜는 조각(SP-28)은 갈래 시험 파일을 고치지 않는다(단어 목록도 값으로 적어 두었다) | llm·agents·slots·도메인 어휘 조각 | 포함 |
| 예외 동등성 | 앞 커밋 worktree의 옛 함수와 새 함수를 경계 입력(df None·0, 모양 불일치, 특이 공분산, NaN, 빈 입력)으로 불러 예외 형과 `str(e)`가 같은지, 예외가 없으면 **반환값이 같은지**(float는 `repr`까지) 저장소 밖 스크립트로 비교하고 결과를 기록에 붙인다. 술어·대체값을 바꿔 끼우는 조각은 검출 경계 입력(농도가 검출 한계와 같음, 농도 0, 농도 None, 검출 한계 None·0)도 넣는다. 골든 시나리오에는 이런 경계 행이 없다(가상 시설은 검출 한계 미만을 None으로 낸다). 정지 규칙·납기 재검사의 GC-MS 시료 비교(`stop_rule.py:268·270·527`, `stage_d/pipeline.py:1584`)를 옮기거나 바꿔 끼우는 조각은 잔여 시료가 필요량과 같은 경계 입력도 넣는다(골든은 527만 지킨다, 4.1). 같게 만들 수 없으면 옛 함수를 남긴다 | 구현을 바꿔 끼우는 조각(SP-05, SP-06, SP-22, SP-28의 텍스트 규칙 함수, 선택 단계 SP-23~25·33) | 10분 |
| 해석 지도 | `resolve --out`을 앞 커밋과 이 조각에서 돌려 비교. 옮긴 이름 외 차이 0 | 옮기기 조각(SP-29, 선택 단계 SP-26·37b·38a) | 1분 |
| 수집 이름 | `python -m pytest --collect-only -q`의 함수 이름 집합(파일 경로를 뗀 것)이 같은지 | 시험 이동 조각 | 1분 |
| 해시 시드 | `PYTHONHASHSEED=1`과 `2`로 `check --all`(수동) | SP-00, 집합·dict 순서를 건드리는 조각 | 1분 |

`inspect_code`의 기존 보고서와도 비교한다. 경계 위반 0과 순환 0을 유지하고, 새 결정론 모듈이 결정론 표에 들어갔는지 본다.

**대략 기간.** 조각 하나는 구현 1~3시간과 확인 10~45분이다. 핵심 25조각은 측정 조각(SP-00·01) 2~3일을 포함해 약 10~15 작업일, 선택 15조각은 약 7~10 작업일로 본다(대략값).

### 4.3 커밋·되돌리기·이름·기록

- **브랜치**: 이 세션의 작업 브랜치 `claude/stage-a-preparation`에서 한다. 조각마다 커밋 하나로 하고(SP-01만 SP-01a·SP-01b 커밋 둘, 6장), 단계(0~4)가 끝날 때마다 PR을 만들지 사용자에게 묻는다(PR 생성·승인·병합은 사용자가 정한다). `main`에는 직접 push하지 않는다. 강제 push와 기존 커밋 고쳐 쓰기는 하지 않는다.
- **되돌리기**: 조각 커밋은 다음 조각이 올라가기 전까지 `git revert` 하나로 되돌릴 수 있어야 한다. 그 뒤에는 뒤 조각부터 차례로 되돌린다. 확인 절차에서 하나라도 실패하면 조각을 고치며 덧대지 말고 되돌린 뒤 더 작게 나눈다. 한 조각이 다음 조각의 이름 바꾸기를 미리 하지 않는다.
- **이름 규칙**:
  - 새 이름을 만드는 조각은 저장소 안 호출처(제품·도구·시험)를 모두 옮기고 옛 이름을 지운다.
  - 남겨도 되는 것은 두 가지뿐이다. (1) 시험이나 도구가 비공개로 쓰는 이름(E-25)이고 아직 시험 받침이 받지 않은 것. (2) 기존 프로젝트 파일 호환에 필요한 것.
  - E 설계 문서에 나오는 이름은 남길 이유가 아니라 고칠 대상이다.
  - 옛 이름을 지울 수 없으면 새 이름을 만들지 않는다.
  - 단계 끝마다 남긴 별칭 수를 세어 기록에 적는다. 목표는 허용 범위 밖 별칭 0이다.
- **기록**: 단계마다 `docs/reviews/<날짜>-simplification-<단계>.md` 한 파일에 조각별 표 한 줄씩 쓴다. 근거(후보 ID와 파일:줄), 바뀐 파일, 지운 이름과 남긴 이름(허용 사유), 시험 수, 골든·변조·검수지·명령줄 결과, 보존 등급. `docs/STATUS.md`에는 "간결화 조각 n: MOCK_TESTED, 골든 바이트 동일"을 적는다.
- **실제 API 재검증**: 프롬프트 해시와 스키마 해시가 같은 조각은 실제 API 재검증(REAL_TESTED)이 필요 없다. 그렇다는 것을 기록에 남긴다.
- **문서**: `docs/CODE_MAP.md`의 파일:줄 표와 E 설계 문서(`docs/decisions/stage_e_design.md`)의 D 접점 이름은 **핵심 단계가 끝날 때 한 번** 한꺼번에 고친다. 선택 단계를 하면 그 끝에 한 번 더 고친다.
- **계획 문서**: 이 계획을 커밋할 때 `docs/reviews/2026-12-13-simplification-plan.md`에 부록 A~C를 함께 둔다.

---

## 5. 조각 순서 표

보존 등급:
- **바이트 동일**: 산출 파일·해시·종료 코드·출력이 같다. 시험 쪽 기계적 변경은 같은 조각에 들어갈 수 있다.
- **시험만 바뀜**: 제품 코드는 바뀌지 않는다.
- **의도된 동작 변화**: 이번 계획에는 없다.

줄 수는 대략값이고, 새 모듈의 머리(import, docstring, 약 15~20줄)를 넣어 잡았다. "제품"은 herb_ai·virtual_farm·tools다.

### 5.1 (가) 핵심 간결화 — 25조각. 끝나면 결함 수정과 E 구현을 시작한다

| ID | 내용(후보 ID) | 바뀌는 파일 | 보존 등급 | 줄 수 | 끝 조건 | 위험 | 의존 |
|---|---|---|---|---|---|---|---|
| **단계 0: 측정** | | | | | | | |
| SP-00 | 골든 장치 본체: 계수기 고정 시계, 자립 시나리오, 동결 입력, manifest, 시각 출처 시험(TST-01, SDD-00, BAS-01) | `tests/golden/{__init__,__main__,clock,scenarios,manifest}.py`, `tests/golden/inputs/*.json`, `tests/golden/expected/*.json`, `tests/golden/constraints.txt`, `tests/golden/baseline_product.json`, `tests/test_golden_outputs.py`, `tests/test_clock_sources.py` | 시험만 바뀜 | 시험 +550(실측: 코드 약 1,050줄, docstring·주석 포함 1,500줄(검증 지적 반영 뒤)), 기대·입력 JSON | 경로 길이가 다른 두 폴더와 해시 시드 1·2에서 `write` 결과가 같음. 자립 시험 통과. 기본 확인 | 시각 지점 누락 → 시각 출처 시험 | 없음 |
| SP-01 | 보조 기록기와 특성 시험: 변조 행렬(확장), 검수지 변조 행렬, 명령줄 행렬, LLM 계약·특성, H10 특성, 이음매, 해석 지도(MCH-01, BAS-02, LLM-00). 커밋 둘(SP-01a·SP-01b, 6장) | `tests/golden/{tamper,sheets,cli_matrix,resolve,harvest_llm}.py`, `tests/golden/expected/{tamper,sheets,cli}.json`, `tests/golden/llm_cases.json`, `tests/test_llm_contracts.py`, `tests/test_llm_characterization.py`, `tests/test_llm_validator_branches.py`, `tests/test_llm_failure_contract.py`, `tests/test_seams.py` | 시험만 바뀜 | 시험 +700 | 각 기록기를 두 번 돌린 결과가 같음. 이 커밋을 기대값 기준으로 기록. 기본 확인 | 프로세스 밖 실행 금지 | SP-00 |
| **단계 1: 바닥 정리** | | | | | | | |
| SP-02 | 시각 한 곳(BAS-03) | `core/clock.py`(새), `core/audit.py`, `llm/client.py`, `agents/{common,agent1_research,agent3_analysis}.py`, `stage_{a,c,d}/pipeline.py`, `tests/test_stage_d_review_fixes_b.py`(날짜 대역 5곳), `tests/test_clock_sources.py`(기대 목록) | 바이트 동일 | 제품 +10 | 기본 확인, 전체 시나리오, 시각 출처 시험 (a)(b) | 이름 import가 남으면 고정이 샌다 | SP-01 |
| SP-03 | 죽은 코드(MCH-21의 1·8, SDD-01, SDD-11의 `plan_all`, LLM-07, BAS-14의 `by_id`, BAS-18의 import, TST-03) | `stage_c/pipeline.py`, `stage_d/{acquire,space,stats,analysis,slots}.py`, `llm/{prompts,client}.py`, `agents/*`, `knowledge/criteria.py`, `tools/oc_stage_d.py`, 시험 4개, 12.7 대응표 #8 | 바이트 동일 | 제품 −70, 시험 −35 | 기본 확인(지운 시험 목록 기록), 전체 시나리오 | 12.7 대응 시험(#5는 보류) | SP-01 |
| SP-04 | 도메인 어휘·상수(BAS-12, BAS-13, SDD-03의 CONTROL_ID, LLM-09의 LOCKED_ROLES) | `domain/{vocab(새),literature,review,round1,round_d}.py`, `llm/{schemas,mock_client,grounding}.py`, `knowledge/criteria.py`, `feasibility/assess.py`, `stage_c/{select,analysis}.py`, `stage_d/*` | 바이트 동일 | 제품 +10 | 기본 확인, 전체 시나리오, LLM 계약(스키마 해시 같음) | 스키마 `$defs` 생성 | SP-01 |
| SP-05 | D 결정론 작은 통합 1: 통계·조성(SDD-02, 04, 05, 15) | `stage_d/{stats,analysis,surrogate,ledger,acceptance}.py`, `core/composition.py`, `stage_c/analysis.py` | 바이트 동일 | 제품 −35 | 기본 확인, 전체 시나리오, 비트 일치 시험, 예외 동등성 | 마지막 비트, 예외 문구(E-27) | SP-00 |
| SP-06 | D 결정론 작은 통합 2: 정책 도우미(SDD-03 나머지(1517 제외), 06, 07, 08) | `stage_d/{space,layout,stop_rule,acquire,acceptance,analysis,surrogate,slots,pipeline}.py` | 바이트 동일 | 제품 −65 | 기본 확인, 전체 시나리오, 빠른 변조 행렬, 예외 동등성 | trace 순서 | SP-04 |
| SP-07 | 저장·조회 작은 도우미(BAS-05의 감사 조회, BAS-11, BAS-16, SDD-25) | `core/audit.py`, `knowledge/{catalogs,search}.py`, `stage_{a,b,c,d}/cli.py`, `stage_{a,c,d}/pipeline.py`, `stage_d/ledger.py` | 바이트 동일 | 제품 −15 | 기본 확인, 전체 시나리오, 명령줄 행렬, 이음매 시험 | 해석 예외를 잡지 않던 것 유지 | SP-01 |
| **단계 2: 시험 받침** | | | | | | | |
| SP-09 | 공용 상수·세계·흐름(TST-04, 05) | `tests/support/{__init__,constants,worlds,flows}.py`(새), 시험 약 12개 | 시험만 바뀜 | 시험 −150 | 기본 확인, 수집 이름 | 이름이 같고 뜻이 다른 상수 | SP-00 |
| SP-10 | 검수지 도우미·세션 고정 장치(사본 공장)(TST-06, 07, 09, 15) | `tests/support/{sheets,clock}.py`, `tests/conftest.py`(새), 시험 약 10개 | 시험만 바뀜 | 시험 −100, 시간 −24초 | 기본 확인, 수집 이름 | 고정 장치 안 단언 이동 누락 | SP-09, SP-02 |
| **단계 3: 승인 기계와 작기 훅** (단계 2가 끝난 뒤) | | | | | | | |
| SP-12 | D 표시, 승인 기록 조회, status 작은 도우미(MCH-02 = BAS-07, MCH-03, MCH-20) | `stage_{a,b,c,d}/pipeline.py`, `stage_{b,c}/cli.py` | 바이트 동일 | 제품 −45 | 기본 확인, 전체 시나리오, 전체 변조 행렬, 검수지 변조 행렬, 명령줄 행렬 | 낮음 | SP-01, SP-10 |
| SP-13 | 승인 유효성 규칙 행(MCH-04) | `stage_{a,b,c,d}/pipeline.py` | 바이트 동일 | 제품 +9 | 같음(원형 diff는 출발점일 뿐, SP-00·01 장치로 다시 확인) | 같은 종류 행의 순서, 예외 범위 | SP-12 |
| SP-14 | 검수 대상 규칙 행(MCH-05) | `stage_{a,b,c,d}/pipeline.py`, 새 시험(행 겹침) | 바이트 동일 | 제품 −20 | 같음 + 클래스 안 행 겹침 시험 | 클래스 안 탐색 순서, A 목록 해시 | SP-13 |
| SP-15 | 수정 항목 검사 도우미와 ReviewContext(MCH-06 일부, MCH-07, SDD-19의 승인 확인 인자) | `stage_{a,b,c,d}/pipeline.py`, `tests/test_stage_d_review_fixes_b.py:451-457`, `tests/test_stage_c.py:395` | 바이트 동일 | 제품 −10 | 같음 | C 순회 방식(E-28), 검사 시점 | SP-14 |
| SP-16 | apply_review에서 세 가지 꺼내기(MCH-08 축소) | `stage_{a,b,c,d}/pipeline.py`, 부록 B 순서표 | 바이트 동일 | 제품 −5 | 같음 + 위임 오류가 검수지 없음 오류보다 먼저 나오는 단언 | 검사 순서(E-29), 메모 상태 | SP-15 |
| SP-17 | 작기 찾기, 차수 반복, 하류 목록, 차수 파일 읽기(MCH-11, SDD-16, MCH-19) | `stage_c/pipeline.py`, `stage_d/pipeline.py` | 바이트 동일 | 제품 −60 | 같음(status 문자열 비교) | 멈추는 조건 셋 | SP-12 |
| SP-18 | 작기 시작 판정과 시작 뒤 거부(MCH-09, 10). 정책은 보존 | `stage_{b,c,d}/pipeline.py` | 바이트 동일 | 제품 −25 | 같음 + 손상 cultivation.json 변조 결과 같음 | 중간(B KeyError 경로, 행 위치) | SP-13, SP-17 |
| SP-19 | 잠금 사본, 작기 계획 뼈대, 등록부 일치 검사(MCH-12, MCH-13 = SDD-29, SDD-24) | `stage_{b,c,d}/pipeline.py` | 바이트 동일 | 제품 −30 | 같음 | 계획 해시가 DESIGN·잠금 사슬에 들어감, 오류 우선순위 | SP-17 |
| SP-20 | 파일 쓰기 한 곳, 감사로 묶은 파일(MCH-16, 18) | `stage_{a,b,c,d}/pipeline.py` | 바이트 동일 | 제품 −30 | 같음 + `dirs` 같음 | 메모 무효화 지점, 감사 필드 순서 | SP-12 |
| SP-21 | 명령줄이 부르는 보호 공개 메서드(MCH-17 1단계 최소, BAS-09) | `stage_d/pipeline.py`, `stage_{b,c,d}/cli.py` | 바이트 동일 | 제품 −10 | 같음 + 명령줄 행렬(C 복구 경로 포함) | 검사 순서, 실행 객체 | SP-12, SP-17 |
| SP-37a | 작기 시작 훅 분리, 설정 파일 한 번 쓰기(MCH-14, MCH-15의 훅 부분) | `stage_d/pipeline.py`, `stage_c/pipeline.py`, `stage_b/{pipeline,design}.py` | 바이트 동일(닿지 않는 실패 경로 차이 하나 기록) | 제품 −5 | 같음 + 감사 순서·`_now_us` 순서·키 집합 단언 | 중간(시작 기록 순서) | SP-18, SP-20, SP-02 |
| **단계 4: 결정론 모듈·LLM** (단계 3과 독립. SP-22는 SP-05 뒤) | | | | | | | |
| SP-22 | 미검출·조성 규칙 한 곳(BAS-06, SDD-23, BAS-18 나머지) | `core/composition.py`, `domain/catalog.py`, `stage_c/pipeline.py`, `stage_d/{pipeline,stats}.py`, `stage_b/analysis.py`(165행 술어만), `feasibility/assess.py`, `tools/oc_stage_d.py` | 바이트 동일(도구 포함. 총합 0 예외 유지) | 제품 −50 | 기본 확인, 전체 시나리오, 빠른 변조 행렬, 예외 동등성 | 중간(합 순서, B 규칙은 넣지 않음) | SP-05 |
| SP-27 | LLM 호출 한 벌, 작업 표, 모의 규칙 표, 이름 충돌, import 정리(LLM-04, 05, 06, 12, 01) | `agents/*`, `llm/{client,mock_client,schemas,grounding}.py`, `stage_a/pipeline.py`, 새 일치 시험 | 바이트 동일 | 제품 −45 | 기본 확인, 전체 시나리오, LLM 계약·특성, H10 특성, 시각 호출 개수·순서 불변 | 낮음(A의 LLMFailure 전파 유지, E-26) | SP-01, SP-04 |
| SP-28 | 텍스트 규칙 모듈, 검증기 반복 모양, 작은 정리(LLM-02, 03, 11, 10) | `llm/{text_rules(새),grounding}.py`, `agents/{agent2_decision,agent3_analysis}.py`, `stage_d/slots.py`, 시험 import 2곳 | 바이트 동일 | 제품 ±0 | 같음(갈래 시험 `test_llm_validator_branches.py` 포함) + 해석 지도로 옮긴 상수·단어 목록이 "옮김"으로만 나옴(값 해시 같음) + 텍스트 규칙 함수의 예외 동등성(갈래 시험의 경계 입력, 6장) | 중간(사유 코드 순서) | SP-27 |
| SP-29 | 예상 등록을 결정론 모듈로, 격자 허용 오차 한 곳(LLM-09 일부, LLM-17) | `stage_d/{analysis,slots,space}.py`, `llm/{grounding,mock_client}.py`, `core/grid.py`(새), `tests/test_llm_characterization.py` 호출 대상 표 | 바이트 동일 | 제품 −5 | 같음 + 해석 지도 | 낮음 | SP-28 |

### 5.2 (나) 선택 구조 정리 — 15조각. 핵심이 끝나고 E 구현 뒤에 하거나, 그 파일의 결함을 고칠 때 첫 커밋으로 함께 한다

| ID | 내용(후보 ID) | 함께 하기 좋은 때 | 보존 등급 | 줄 수 | 의존 |
|---|---|---|---|---|---|
| SP-08 | 대응표 이름 기준, 실제 API 도우미, known_defect 표시, 도구 양식 값 일치 시험(TST-02, 13, 16, 17) | SP-39 전 | 시험만 바뀜 | 시험 −60 | 핵심 끝 |
| SP-11 | 비공개 의존 모으기·가짜 공용화·시험 사이 import 금지(TST-08, 14, 10) | SP-37b·38a 전 | 시험만 바뀜 | 시험 −30 | SP-10 |
| SP-23 | `stop_rule.evaluate` 분해(SDD-13) | 정지 규칙 결함 수정 때 | 바이트 동일 | ±0 | SP-06 |
| SP-24 | `acquire.score_points`·`propose_candidates` 분해(SDD-14) | 획득 결함 수정 때 | 바이트 동일 | ±0 | SP-06 |
| SP-25 | analysis 함수 분해(SDD-09, 10, 11) | 판정 결함 수정 때 | 바이트 동일 | 제품 +5 | SP-05 |
| SP-26 | analysis 모듈 분리(SDD-12, `numbers.py` 제외) | SP-25 뒤 | 바이트 동일 | 제품 +50(새 모듈 2) | SP-25 |
| SP-30 | 지식·실현 가능성 함수 분해(BAS-14, 15) | NUM-05·07·08, AIB-03·13 수정 때 | 바이트 동일 | 제품 +5 | SP-04, SP-22 |
| SP-32 | 가상 시설 실행부 나누기, 포트 위치, D5 시험(BAS-10) | CON-08 사용자 결정 뒤, ROB-04 수정 때 | 바이트 동일 | 제품 +30(새 모듈 2) | SP-07 |
| SP-33 | StageError 감싸기, `next_round` 분해(SDD-17, 18) | D 흐름 결함 수정 때 | 바이트 동일 | 제품 −25 | SP-06, SP-17 |
| SP-34 | 수정 반영 순수 함수(SDD-19) | RNM-04 수정 때 | 바이트 동일 | ±0(새 모듈 1) | SP-15, SP-33 |
| SP-35 | 설계 제안, 해석, 종료 산출물 정리(SDD-20, 21(1517 제외), 22) | SP-34 뒤 | 바이트 동일 | 제품 −20 | SP-34 |
| SP-37b | 작기 실행 범위 상속 → 위임(MCH-15 나머지) | E 구현 뒤 | 바이트 동일 | 제품 −50(새 모듈 1) | SP-11, SP-17, SP-19, SP-37a |
| SP-38a | StageD 파일 분리, 이동만(SDD-27). 믹스인 3개 이하 | SP-33~35, 37b 뒤 | 바이트 동일 | 제품 +80(머리·import) | SP-35, SP-37b |
| SP-38b | 검토 이력 주석 정리(SDD-26) | SP-38a 바로 뒤 | 바이트 동일 | 제품 −20 | SP-38a |
| SP-39 | 검토 회차 파일을 주제별로, 명령줄 시험 한 파일(TST-11, BAS-20) | 마지막 | 시험만 바뀜 | 시험 −80 | SP-08, SP-11, SP-38b |

### 5.3 다른 곳으로 옮긴 조각

- **옛 SP-31 명령줄 공용 모듈** → 결함 단계(3.2 첫 항목). 정책 통일과 한 PR.
- **옛 SP-36 승인 기계 패키지** → 뺐다(3.3).
- **옛 SP-29의 검증기 파일 분리·프롬프트 한 리터럴·알려진 ID 공개** → 뺐다(3.3).

**병렬 가능성**
- 단계 3은 단계 2가 끝난 뒤에 한다. SP-02·SP-15가 `tests/test_stage_d_review_fixes_b.py`를, SP-15가 `tests/test_stage_c.py`를 고치는데, 단계 2가 같은 파일들의 도우미를 옮기기 때문이다.
- 단계 4의 LLM 줄(SP-27~29)은 단계 3과 독립이다. SP-22는 SP-05 뒤면 언제든 된다.

---

## 6. 조각별 상세

이 장에서 "지운다"는 4.3 이름 규칙에 따라 호출처를 모두 옮긴 뒤 옛 이름을 없앤다는 뜻이다. "남긴다"는 허용 범위(시험·도구의 비공개 사용, 기존 프로젝트 호환) 안의 것만이다.

### SP-00 골든 장치 본체
- **새 파일**:
  - `tests/golden/clock.py`: `BASE_TIME`, `OLD_SITES`(9곳), `NEW_SITES`(3곳), `frozen_clock()` 컨텍스트 관리자(공유 계수기, 1초씩 진행, 86,400 상한(닿으면 실패), 합집합 대역 `raising=False`, 키 환경 변수 제거, 카탈로그 캐시 비우기), `ticking_client(client)`(모의 클라이언트의 `structured` 호출마다 계수기 진행), `patched_sites()`.
  - `tests/golden/scenarios.py`: `SCENARIOS: dict[str, Callable[[Path, Hook], list[list[str]]]]`(구현: 시나리오가 기대한 거부의 (예외 형, 문구) 목록을 돌려준다). 원형(`TST/golden_frozen.py`, `mch/golden.py`)의 절차를 복사하되 `tests.test_*` import를 없애고 입력은 `tests/golden/inputs/`에서 읽는다. 공개 API와 `fill_sheet`만 쓴다. `apply_review` 직전마다 `hook.on_sheet(kind, version, root)`를 부른다.
  - `tests/golden/inputs/*.json`: 목적 양식, 모의 응답 등록부, 원문 자료, 0·1차수 입력, D 입력, 가상 시설 고장 목록, 수정 경로 초안, b_only 화학형 문헌 변형(4.1).
  - `tests/golden/manifest.py`: `snapshot(root, st) -> dict`(파일·빈 폴더와 관찰. 구현은 `tree`와 `observe`를 묶는다), `run_scenario(name, root, hook) -> dict`(4.1의 manifest 필드. status·ledger_verify는 명령줄과 같은 `json.dumps(…, ensure_ascii=False, indent=1, default=str)` 문자열. JSON을 한 번 거친 값을 돌려준다), `compare(expected, actual) -> list[str]`, 환경 버전 비교, `product_state()`.
  - `tests/golden/__main__.py`: `write`(`--update-expected` 또는 `--out`, 제품 코드가 기준과 다르면 거부, `--force`), `check`(버전 다르면 종료 코드 3), `--all`, `--scenario`, `--keep`.
  - `tests/golden/constraints.txt`, `tests/golden/baseline_product.json`(기준 커밋 제품 코드의 파일별 sha256).
- **새 시험**: `tests/test_golden_outputs.py`의 `test_golden_outputs_match(name)`(기본 4개, 버전 다르면 이유를 밝혀 건너뜀), `test_golden_is_self_contained`. `tests/test_clock_sources.py`의 (a)(b)와 import 시점 붙잡기 검사, 대역 지점 검사(4.1).
- **기대값**: 기준 커밋 제품 코드로 `write --all --update-expected`(b_only, c_only, d_finalize, d_stop_example, edits).
- **끝 조건**: 경로 길이가 다른 두 폴더(`a`, `bb_longer`)와 해시 시드 1·2에서 `write` 결과가 같다. 기본 확인 통과.

### SP-01 보조 기록기와 특성 시험
- **커밋 둘로 나눈다**: SP-01a는 보조 기록기 1~3(변조 행렬, 검수지 변조 행렬, 명령줄 행렬, 4.1-1~3), SP-01b는 4.1-4~7(LLM 계약·특성, H10 특성, 이음매, 해석 지도)이다. 기대값 기준은 두 커밋 모두 제품 코드 = 58d9997이다(4.1 갱신 규칙의 "SP-01 커밋"은 둘 다를 가리킨다. 기대값을 다시 만들 때는 SP-01b를 올리기 전에는 SP-01a 커밋을, 그 뒤에는 기록기 모두를 담은 SP-01b 커밋을 꺼낸다).
- `tests/golden/tamper.py`: `run_tamper(root, *, quick, shard, progress) -> dict`(머리, 출발 상태 해시, 시나리오별 기준 관찰과 사례별로 달라진 관찰). 원형 `mch/tamper.py`에서 출발해 변조 방식과 관찰 항목을 4.1대로 넓힌다. 결과는 `expected/tamper.json`(전체 모드, 조각은 `merge_shards`로 합친다).
- `tests/golden/sheets.py`: `run_sheet_matrix(tmp, progress) -> dict`(머리, 사본 해시, 행 이름, 행 목록 [대상, 변조, 결과, 문구, 바뀐 파일]). 시나리오 hook으로 열린 검수지 순간의 사본을 잡고 4.1의 변조를 적용해 (예외 형, 문구, 바뀐 파일 해시)를 기록한다.
- `tests/golden/cli_matrix.py`: `run_cli_matrix(tmp, progress) -> dict`(머리, 상태 해시, 행 목록). 4.1의 행 정의. 원형 `BAS/cli_matrix.py`에서 출발해 표준 출력·표준 오류 전체를 기록한다.
- `tests/golden/resolve.py`: 해석 지도 출력(`resolve --out`, `--module`, `--compare`).
- `tests/golden/harvest_llm.py`(기준 커밋에서 한 번만 `python -m pytest -q -p tests.golden.harvest_llm -p no:cacheprovider`로 실행. 사례 파일을 읽는 특성 시험은 그 실행에서 뺀다) → `tests/golden/llm_cases.json`. `tests/test_llm_characterization.py`는 논리 이름 → 호출 대상 표로 재생한다.
- `tests/test_llm_contracts.py`(프롬프트·스키마·검증 설정 해시), `tests/test_llm_validator_branches.py`(검증기 거부 갈래·우선순위·경계·단어 목록, 모듈 전역 `HARVEST_PIN`으로 수집기가 늘 담는다, 4.1-4), `tests/test_llm_failure_contract.py`(H10, 4.1-5), `tests/test_seams.py`(부록 C).
- **끝 조건**: 각 기록기를 두 번 돌린 결과가 같다. 새 시험이 기준 제품 코드에서 통과한다. 이 커밋 해시를 기대값 기준으로 기록에 적는다.

### SP-02 시각 한 곳
- **새 모듈** `herb_ai/core/clock.py`: `now_s() -> str`(`audit.utcnow`의 식 `datetime.now(timezone.utc).isoformat(timespec="seconds")` 그대로), `now_us() -> str`(`stage_d._now_us`의 식, `timespec="microseconds"`), `today() -> date`.
- **부르는 쪽**: `from herb_ai.core import clock`으로 받아 `clock.now_s()`처럼 모듈 속성으로 부른다. 대상: `core/audit.py:20`(append), `stage_a`·`stage_c`의 `utcnow()` 호출, `agents/{common,agent1_research,agent3_analysis}`의 `now()`, `stage_d`의 `_now_us()` 호출(229·1462 등)과 `date.today()` 3곳(941·1391·1576).
- **지운다**: `core.audit.utcnow`, `llm.client.now`, `stage_d.pipeline._now_us`(시험이 쓰지 않는다). `stage_d`의 `date` import는 다른 쓰임이 없으면 지운다.
- **시험**: `tests/test_stage_d_review_fixes_b.py:361·364·366·369·665`의 `monkeypatch.setattr(d_pipeline, "date", …)`를 `clock.today` 대역으로 바꾼다. `tests/test_clock_sources.py`의 기대 목록을 SP-02 뒤 값으로 바꾼다. 골든 장치 코드와 기대값은 고치지 않는다(합집합 대역).
- **끝 조건**: 기본 확인, 전체 시나리오, 시각 출처 시험.

### SP-03 죽은 코드
- **지운다**: `stage_c/pipeline.py:421` `expected_pct`, `acquire.py:434` `mde_desirability`, `acquire.py:441` `update_radius`, `space.py:209` `from_z`, `space.py:429` `changed_factors`, `stats.py:386` `RoundFit.contrast`, `analysis.py:859` `plan_all = {}`, `prompts.render_input`의 `task` 매개변수(호출처 5곳 고침), `catalog_payload`의 `only`, `slots.__all__`의 "FILTER_REASON"과 그 import, `criteria.py:521·553` `by_id`, `oc_stage_d.py:86` `StageError` import, `test_stage_d_model.py:700-709`와 그것만 쓰는 import, 쓰지 않는 import 3개(rules `np`, test_stage_c `math`, test_stage_b `load_catalog`).
- **남긴다**: `LLMClient` Protocol(타입 표기로 쓴다), `draw_mvt`·`t_interval`(시험이 쓴다), `cell_multiplier`(12.7 #2), `verify_terminal`, `sample_outcomes`(보류), `_before_data`/`_after_data`.
- **시험**: `test_update_radius_wrapper`는 `space.update_radius` 대상으로 바꾸고 12.7 #8 항목 이름을 고친다. `from_z`·`changed_factors`·`mde_desirability` 시험은 공개 함수 시험으로 옮기거나 지운다. `RoundFit.contrast` 시험은 `contrast(f.fit, …)`로 바꾼다.
- `render_input`의 `task` 매개변수를 지울 때 `render_input` 출력은 그대로여야 한다(LLM 특성 시험의 `render_input` 사례 확인).

### SP-04 도메인 어휘·상수
- **새 모듈** `domain/vocab.py`: `Direction = Literal["UP","DOWN","NONE"]`, `EffectJudgment`, `Feedback`, `DEFAULT_DESIRABILITY`. 대입 별칭으로 쓴다(E-11).
- `domain/review.py`: `META_OPTIONS = get_args(MetaOption)`(이미 있으면 그대로), `REVIEW_KINDS = get_args(ReviewKind)`.
- `domain/literature.py`: `outcome_base(outcome) -> str`(16곳), `direction_of(x, eps) -> Direction`(4곳).
- `domain/round_d.py`: `CONTROL_ID`, `LOCKED_ROLES`. `stage_d/{pipeline,analysis,surrogate,stop_rule}`과 `llm/grounding`은 이것을 import해서 쓴다. 시험이 `d_pipeline.CONTROL_ID` 꼴로 쓰는 경우만 그 모듈의 import가 남는다.
- **기본값**: `default_factory=lambda: dict(DEFAULT_DESIRABILITY)`.
- **끝 조건**: LLM 계약 시험의 스키마 해시가 같다.

### SP-05 D 결정론 작은 통합 1
- `analysis._ls_vec` → `stats.ls_contrast(runs, shelves, arm, control_arm)`.
- `stats.m1_rows(items, y_of, run_of, shelf_of, is_ref, effect_of)`를 공개하고 `surrogate.loso`가 쓴다.
- 수학 상수 `stats.Z_95 = 1.959963984540054`를 하나 두고, 정책 이름 `ledger._WILSON_Z = Z_95`(95% Wilson 구간)와 `analysis.INTERACTION_Z = Z_95`(상호작용 표시 구간)는 각 모듈에 남긴다. 두 선택을 따로 바꿀 수 있어야 한다.
- clr 항: `acceptance._clr_sq_terms`의 본문을 `core.composition.clr_sq_terms(a, b) -> dict | None`로 옮기고, `acceptance.distance_dominance`가 그것을 쓴다. C `_aitchison`이 같은 항을 같은 순서로 계산하면 그것도 쓴다. 거리 구현 셋은 합치지 않는다(E-12). `acceptance.aitchison` 별칭과 C `_aitchison` 이름은 그대로 둔다.
- `surrogate.desirability_params(form, d_input) -> (floor, k, r, w_aroma, w_yield)`, `surrogate._combine`.
- `analysis._Q`와 구간 계산 7곳의 `stats.t_interval` 바꿔 끼우기는 **조건부**다. `_Q`는 지금 try 밖(218·889행)에서 계산된다. 바꿔 끼운 뒤에도 분위수 계산 위치가 원래 try 범위 밖이고 예외 동등성 검사를 통과하는 곳만 바꾼다. `t_quantile_exact`에 `lru_cache`를 단다.
- **하지 않는다**: `_draw` → `draw_mvt`(2.4).
- **확인**: 비트 일치 시험(clr 2,000건, ls_contrast·m1_rows 사례)을 이 조각의 시험으로 넣는다. 예외 동등성 결과를 기록에 붙인다.

### SP-06 D 결정론 작은 통합 2
- `acceptance.target_composition(form)`, `acceptance.judged_outcomes(form)`.
- `space.same_value(a, b)`, `off_space_keys(setpoints, space)`, `changed_keys(sp, ref, keys)`. **`pipeline.py:1517`은 그대로 둔다.**
- `layout.YOUDEN_RUNS/CROSSOVER_RUNS/YOUDEN_MULTIPLIER/CROSSOVER_MULTIPLIER`, `layout._runs(...)`. `pipeline.EXPLORE_MULTIPLIER`와 `stop_rule.EXPLORE_RUNS`는 시험이 쓰면 import로 남긴다.
- `stop_rule._explore_budget_ok(b)`, `_confirm_budget_ok(b)`, `g05(d_floor, dmax, history)`, `budget_state(b)`. `_budget`은 호출처를 옮기고 지운다(시험이 쓰면 남긴다).
- `acquire.modification_flags(...)`, `ack_flags(conservative)`, `score_point(...)`, `no_proposal() -> dict`(매번 새 dict), `space.dim_point(point, space)`.
- **확인**: trace 추가 순서 그대로. 예외 동등성. 시료 예산 도우미(`_explore_budget_ok`, `_confirm_budget_ok`, `budget_state`)와 `_budget`을 옮길 때는 잔여 시료 = 필요량 경계 입력을 넣는다(골든은 `stop_rule.py:527`의 시료 비교만 지키고 268·270행과 `_deadline_problem`의 1584행은 지키지 않는다, 4.1).

### SP-07 저장·조회 작은 도우미
- `AuditLog.last(event) -> dict | None`: `next((e for e in reversed(self.read()) if e["event"] == event), None)`. `e["event"]` 접근(키가 없으면 KeyError)을 그대로 쓴다. 지금 `e["event"]`로 찾는 4곳(`stage_a:422·437`, `stage_c:295`, `stage_d:446` 근처 등, 구현자가 `grep -n 'reversed(self.audit.read())'`로 확인)만 바꾼다. `e.get("event")`로 찾는 곳(`stage_d:1977` 등)은 바꾸지 않는다.
- `knowledge/catalogs.TEMPLATE_KINDS`, `template_path(kind, crop) -> Path`, `load_template(kind, crop)`. `DATA_DIR / "templates" / …` 5곳(`stage_a/cli.py:53`, `stage_b/cli.py:47`, `stage_c/cli.py:52`, `stage_d/cli.py:80`, `stage_d/pipeline.py:371`)이 쓴다.
- `search._get_json(url)`: 4곳에서 쓴다. 모듈 전역 `_get`을 부른다(시험 이음매). JSON 해석 예외는 지금처럼 잡지 않는다.
- `ledger._load() -> (lines, entries, check)`: 한 번만 읽는다.
- **하지 않는다**: `_dump`의 core 이동, `EvidenceTable.to_json/from_json`(2.4).

### SP-09 공용 상수·세계·흐름
- `tests/support/constants.py`, `worlds.py`(`d_input`, `cond`, `C_FR/C_EC/C_PP`, rules 세계), `flows.py`(`open_stage`, `copy_project`, `setup_sources`, `build_to_target3(root, form, *, cls, round0_variant=None, decision)`, `cultivate`, `design_c`, `run_c`, `finish_c`, `run_round`, `design_and_run`, `interpret`, `cli_layout`, `grow_rows`, `lock`).
- 이름이 같고 뜻이 다른 것은 나눈다(`FORM_EXAMPLE`, `FORM_MODEL`, `FORM_RULES`). C 쪽 0차수 변형 기본값은 None.
- 시험 모듈이 다른 시험 모듈에서 가져오던 상수·흐름을 `tests/support`로 옮긴다. 골든은 `tests/support`를 import하지 않는다.

### SP-10 검수지 도우미·세션 고정 장치
- `tests/support/sheets.py`: `version_of`, `read_sheet`, `rewrite_sheet`, `reset_next_action`, `acks`, `approve`, `approve_next`. 실패를 단언하는 경로에는 쓰지 않는다.
- `tests/support/clock.py`: `shifted_today`(SP-02의 `clock.today` 대역 위에 둔다).
- `tests/conftest.py` 세션 고정 장치: `t3 → c_designed → c_locked_v1 → c_done_v1 → flow / confirm_flow`, `v3_c`, `v2_c`, `example_nr2`, `trace_nr2`. 세션 고정 장치는 만든 프로젝트를 숨긴 폴더에 두고, 시험에는 **부를 때마다 새 사본을 만들어 주는 함수**(copytree)를 넘긴다. 공유 폴더를 시험에 넘기지 않으므로 오염 감시(`_guard`)는 두지 않는다. `flow`와 `confirm_flow`는 합치지 않는다(max_runs 6과 5).
- 고정 장치 안의 `pytest.raises` 단언은 별도 시험으로 옮긴다.
- A·B·C 함수 범위 고정 장치는 모듈 범위로 한 번 만들고 복사한다.

### SP-12 D 표시·승인 기록 조회·status 도우미
- `stage_a/pipeline.py`: `D_INPUT = "d/d_input.json"`(공개), `StageA.is_d_project() -> bool`, 모듈 함수 `is_d_project_dir(project_dir: Path) -> bool`. `_D_STARTED_MARK`(3곳)를 지운다. `stage_d.pipeline`은 `D_INPUT`을 stage_a에서 import한다. 명령줄 3곳(`stage_b/cli.py:55`, `stage_c/cli.py:60·68`)은 `is_d_project_dir(pdir)`를 쓴다.
- `StageA`에 승인 기록 조회 넷: `_last_review(kind, version) -> ReviewRecord | None`(결정 무관 최근 기록), `_ever_approved(kind, version) -> bool`(D에서 올림), `_review_versions(kind, *, approved_only=False) -> list[int]`, `_review_by_id(review_id)`. B의 `_decision`(제품 2곳, 시험 0곳)은 `_last_review`로 바꾸고 지운다. `reviews.json` 다시 파싱 9곳은 이 네 함수로 바꾸고 같은 파일을 같은 순서로 조회한다. 캐시는 넣지 않는다.
- `_ok(kind, version)`, `_write_draft(...)`, `_log_prov(*provs)`: status의 `bool(approved()) if have(...)` 14곳이 쓴다.

### SP-13 승인 유효성 규칙 행
- 출발점: 원형 `mch/proto/`(승인 유효성 표를 적용한 저장소 사본). 끝 조건은 원형의 확인이 아니라 SP-00·01 장치(확장한 변조 행렬 포함)로 다시 확인한 결과다.
- **새 타입**(stage_a): `class Validity(NamedTuple): kind: str; applies: Callable[[StageA, int], bool]; check: Callable[[StageA, ReviewRecord], bool]; catch: tuple`. 원형의 `versions(v)`를 `applies(st, v)`로 바꾼다(B 결속 행이 `st.design_version`을 보고, E가 실행 상태를 볼 수 있게). `_same_hash(st, rec)`.
- **규칙 행**(클래스 속성):
  - `StageA.VALIDITY`: REQUIREMENTS와 `_PREVIOUS` 4종. catch는 (StageError, ValidationError).
  - `StageB.VALIDITY = StageA.VALIDITY + (…)`: DESIGN(결속 + 재해시), DATA_LOCK(재해시 + 사본), TARGET v3. catch는 (StageError, ValueError).
  - `StageC`: INTERPRETATION v1·EVIDENCE_TABLE v2 재해시, DESIGN v2 결속.
  - `StageD`: NEXT_ROUND≥2·INTERPRETATION≥2 재해시, DESIGN≥3 결속, "늘 무효" 행(NEXT_ROUND<2, EVIDENCE_TABLE≥3, TARGET≥4). D의 if/elif 배타 조건을 행 조건으로 그대로 옮긴다.
- **`StageA.approved`는 한 루프**: 최근 기록 → 승인 결정인가 → `type(self).VALIDITY`를 앞에서부터(기반→파생) 돌며 `kind`와 `applies`가 맞는 행을 모두 통과하는가.
- **지운다**: B·C의 `approved` 재정의. `StageD.approved`는 메모만 감싸고 `_approved`는 `super().approved`를 부르는 한 줄이 되거나 없어진다. `RunScope.approved`(소유 경계, `stage_c:57-61`)는 그대로 둔다.
- **정직한 표시**: 이 조각은 판단 위치를 한 곳으로 모으는 것이 아니라 if 사슬을 같은 모양의 행으로 바꾸는 것이다. 효과는 E가 GUIDE_RELEASE 행 하나만 더하게 하는 확장점이다(8장).

### SP-14 검수 대상 규칙 행
- `class ArtifactRule(NamedTuple): kind; applies: Callable[[StageA, int], bool]; build: Callable[[StageA, int], object]`. 기본 해시는 `content_hash(_dump(x))`(`stage_a:545`).
- **탐색 규칙**: 클래스는 파생→기반 순서, 클래스 안은 **선언 순서**로 첫 맞는 행이 이긴다. 그래서 C의 INTERPRETATION v1 행이 C의 "INTERPRETATION 다른 버전 거부" 행보다 먼저 맞고, D의 INTERPRETATION v≥2 행은 C의 거부 행을 이긴다. 행 단위로 `reversed()` 하지 않는다. 구현은 클래스마다 `_ARTIFACT_ROWS`를 두고 `type(self).__mro__`를 돌며 그 클래스 `__dict__`의 묶음을 선언 순서로 본다.
- A는 B·C·D 행에서 맞는 것이 없을 때만 지금의 목록 해시(`stage_a:546-571`)를 쓴다. 거부 문구 3종("지원하지 않는 검수 종류·버전", "지원하지 않는 검수 버전", "D 단계에서는 {kind} v{version}을 만들지 않는다")은 행별로 그대로 둔다.
- **새 시험**: 같은 클래스 묶음 안에서 (종류, 버전 0~10)에 맞는 행이 둘 이상이면, 그 겹침이 의도한 거부 행 하나뿐인지 확인한다(C INTERPRETATION만 허용 목록).
- **지운다**: `_artifact` 사슬 4곳, `stage_a:538-540`의 빈 기본 훅.

### SP-15 수정 항목 검사 도우미와 ReviewContext
- **도우미**(stage_a 모듈 함수): `_check_row_reasons(rows, reason_msg) -> None`(`for row in rows: why = row.get("reason") if isinstance(row, dict) else None …`), `_check_edit_rows(edits, allowed, *, unknown_msg, list_msg, reason_msg) -> None`(허용 키 → 목록 검사 → `_check_row_reasons`). A(`stage_a:593-602`), B(`stage_b:411-420`), D(`stage_d:1843-1851`)는 `_check_edit_rows`를 지금 문구 그대로 부른다. **C는 지금 순회를 유지해** `_check_row_reasons(edits.get("accept_modifications") or [], "수정안을 고를 때마다 사유가 필요하다")`만 부른다(E-28). 검사 시점은 각자 지금 자리다(A는 `apply_review` 본문, B·C·D는 `_check_sheet` 안).
- **규칙 표(SheetRule)는 만들지 않는다.** `_check_sheet` 사슬(파생→기반, 자기 검사 뒤 super)을 그대로 둔다.
- **`@dataclass class ReviewContext`**(stage_a): `kind, version, sheet, decision=None, reviewer="", reason=None, edits=field(default_factory=dict), has_edits=False, override=False, cultivar_decision=None, meta_option=None, meta_target=None, flag_acks=field(default_factory=list), choice=None, acks=None`. `apply_review`가 `_next_round_fields` 직후(`stage_a:616` 뒤) 만든다. `ctx.sheet`는 지금의 `sheet` dict 그 자체다(585행의 reason 수정이 반영된 같은 객체).
- **훅 시그니처**: `_check_sheet(ctx)`, `_review_extra(ctx) -> dict`, `_apply_edits(ctx) -> str`, `_apply_next_round_edits(k, edits, reviewer, acks)`. 훅 안에서는 지금 `sheet`에서 읽던 값을 `ctx.sheet`에서 그대로 읽는다(`sheet["decision"]`의 KeyError 같은 의미를 유지).
- D `_check_sheet`는 `self._pending_choice = …` 대신 `ctx.choice = …`, `self._pending_acks = …` 대신 `ctx.acks = …`를 둔다. `_review_extra`는 `ctx.choice`를 읽는다. `_apply_edits`는 `ctx.version`과 `ctx.acks`를 쓴다.
- **지운다**: `self._cur_version`(C·D), `self._pending_choice`, `self._pending_acks`, D `apply_review`의 초기화(1805-1806), `getattr`로 읽던 곳.
- **시험**: `tests/test_stage_d_review_fixes_b.py:451-457`은 `st._pending_acks = …` 대신 `st._apply_next_round_edits(2, edits, "sim", acks)`로 인자를 넘긴다. `tests/test_stage_c.py:395`는 `st.run_scope(1)._check_sheet(ReviewContext(kind="OPERATION_EVENT", version=201, sheet={}))`로 바꾼다.
- **확인**: 검수지 변조 행렬이 D `_check_sheet` NEXT_ROUND 갈래를 돌린다(`meta_option_missing`, `edits_valid`, 조합 `meta_option_missing+edits_valid`, 끝 상태 재반영 세 행. 4.1-2). 이 갈래의 검사를 끄거나 넓힌 돌연변이 다섯 개가 저마다 잡히는 것을 단계 0 기록 3.7에서, meta_option 없음과 CONTINUE 전용 수정의 순서를 바꾼 돌연변이가 잡히는 것을 3.8에서 확인했다. 이 갈래 안에서 조합으로 덮지 않는 쌍은 3.4에 있다.

### SP-16 apply_review에서 세 가지 꺼내기
- **위임은 그대로 맨 앞이다.** C `apply_review`(`stage_c:351-354`)의 `review_owner` 위임은 검수지를 읽기 전에 한다. 이 순서를 바꾸지 않는다. 바꾸면 작기 단위 검수가 0차수 파일로 계산되어 거부된다.
- **꺼낼 것**:
  1. `_read_context(kind, version) -> ReviewContext`: `stage_a:574-616`(검수지 존재 → 읽기 → decision → reviewer → reason 정리 → kind·version → artifact_hash → edits 형식 → A 수정 항목 검사 → has_edits → REJECTED 사유 → 수정 있는 APPROVED → APPROVED_WITH_EDITS 요건 → override → cultivar_decision → `_next_round_fields`)를 순서 그대로 옮긴다.
  2. `_record(ctx, artifact_hash, extra) -> ReviewRecord`: `stage_a:636-647`(기록 생성, reviews.json 쓰기, REVIEW_DECIDED 감사)를 그대로 옮긴다.
  3. `_after_review(ctx, rec, duplicate: bool) -> ReviewRecord` 훅. 기본은 `rec`를 돌려준다. 멱등 경로(`stage_a:627-632`)와 새 기록 경로 모두 마지막에 부른다.
- 본문에 남는 것: `_check_sheet(ctx)` → TARGET 판정 강행 검사(618-623, 그대로) → `extra = self._review_extra(ctx)` → `_same_decision` → (같으면 감사 후 `_after_review(ctx, same, True)`) → `_apply_edits(ctx)` → `_record` → `_after_review(ctx, rec, False)`.
- **옮길 것**:
  - B 래퍼(`stage_b:366-373`)의 잠금 사본 쓰기를 B `_after_review`로. 멱등 경로에서도 지금처럼 실행한다(지금 래퍼는 두 경로를 구분하지 않는다).
  - D 래퍼(`stage_d:1812-1819`)의 원장 등록을 D `_after_review`로. 시작에서 `self._memo_clear()`를 불러 지금과 같은 빈 메모 상태로 실행한다. `duplicate`가 참이면 지금처럼 D_LEDGER_REGISTERED 감사를 찾아 있으면 등록하지 않는다.
- **지운다**: D의 `n_before`와 `len(self.reviews()) == n_before` 추측, B의 `apply_review` 래퍼.
- **끝 조건**: 부록 B 순서표와 대조. 새 단언: 없는 작기의 OPERATION_EVENT 9999는 "작기 99가 … 설계에 없다" 계열 오류가, 검수지 없는 DATA_LOCK 99는 "검수지가 없다"가 나오고, 위임 쪽 오류가 검수지 없음 오류보다 먼저 나온다. D의 n_before 추측과 B 잠금 사본 덧대기가 사라졌다.

### SP-17 작기 찾기·차수 반복·하류 목록
- `StageC._runs() -> list`(D는 C+D로 재정의), `_find_d_run(run_no) -> DRun`(없으면 "작기 {n}가 C·D 설계에 없다", 3곳 같은 문구), `_rounds_with(*names, start=2) -> Iterator[int]`, `_round_chain(j) -> tuple`((NEXT_ROUND j), (DESIGN j+1), (INTERPRETATION j)).
- `StageC.review_owner` 하나로 합친다. 작기마다 `self.run_scope(n)`을 쓴다(StageD에서는 CRunScope·DRunScope가 나온다). D의 재정의(`stage_d:1789-1800`)는 지운다.
- `_run_status(run) -> dict`(키 순서 유지).
- 차수 파일 읽기: `_round_file(k, name, model, *, required=True)`, `_c_report()`, `_runs_started_total(upto)`, `_lod_rel_pct()`. 940행은 `_gcms_per_run()`을 쓴다.
- `d_runs()`, `_all_d_runs()`, `_later_activity`, `_invalid_chain`, `ledger_verify`, `status`는 `_rounds_with`를 쓴다. 멈추는 조건은 2.4대로(design만: 403·411·1693, next_round만: 512·1934, 둘 중 하나: 499). 하류 목록 문구는 그대로.
- `_all_d_runs`가 호출처를 모두 옮겨 비면 지운다(시험 0곳).

### SP-18 작기 시작 판정(정책 보존)
- `RunStart(NamedTuple): design_review_id; started_at`.
- `run_starts(round_no) -> dict[int, RunStart]`:
  - B(0차수): `_cult()["started"]`(KeyError 경로 유지)이면 {0: RunStart(`_cult().get("design_review_id")`, None)}.
  - C(1차수): 지금 `_started_runs()`(`stage_c:89-98`)의 `.get("started")` 판정.
  - D(2차수 이상): 지금 `_run_starts(k)`(`stage_d:432-456`)의 4가지 신호와 메모 키 `("D_RUN_STARTED", k)`. 측정 자료 증거 파일 목록은 클래스 속성 `START_EVIDENCE_FILES = ("data/lock_edits.json", "data/lock_bundle.json", "data/harvest.csv", "data/gcms.csv")`로 꺼낸다(E가 늘린다).
  - 나머지 차수는 `super()`로 넘긴다.
- `started_runs(round_no) -> dict[int, str | None]`. C `_started_runs()`(시험 0곳)와 D `_run_starts`(시험 0곳)는 지운다. D `_started_runs_d(k)`는 시험 8곳이 쓰므로 남긴다(`started_runs(k)`를 부르는 한 줄).
- **결속 함수 하나, 행은 제자리**: `_bound_to_start(st, rec) = not any(rid != rec.review_id for rid in st.started_runs(rec.version - 1).values())`. B 결속 행(`applies: v == st.design_version`, 재해시 행 앞), C 행(v == 2), D 행(v ≥ 3)은 SP-13에서 정한 자리 그대로 이 함수를 쓴다. 행 위치를 합치지 않는다(합치면 잡히지 않는 예외의 순서가 바뀐다).
- `_refuse_if_started(round_no, message)`가 "시작했으면 거부" 8곳을 대신한다. 문구는 호출처 인자로 그대로 넘긴다.

### SP-19 잠금 사본·작기 계획 뼈대
- `locked_data() -> LockedData(rec, bundle, harvest, gcms)`, `lock_label(rec) -> str`. 3곳에서 쓴다. D의 작기 확인 루프 2벌은 문구가 달라서 그대로 둔다.
- 계획 뼈대는 둘로 나눈다(D `run_plan`이 두 호출 사이에 검사를 끼우기 때문, `stage_d:603-627`):
  - `StageC._base_plan(plan_id, run_no, seed, *, duration, protocol, tank) -> Round0Plan`: `Round0Input` 조립, `make_plan`, `DesignError` → "작기 {n} 계획을 만들 수 없다".
  - `StageC._finish_plan(plan, run_no, label, shelf_setpoints) -> Round0Plan`: `model_validate`와 `ValueError` → "작기 {n}의 처리 설정값을 확인한다".
  - C `run_plan`은 두 함수를 이어 부르고, D `run_plan`은 그 사이에 지금처럼 등록부 대조와 `_check_point`를 한다. `_d_base`는 C로 올린다.
- `_check_matches_registry(setpoints, rec, what)`.
- `stage_d:858`의 `super().run_plan(...)`은 그대로 둔다.

### SP-20 파일 쓰기·감사 묶음
- `StageA._write(name, data)` 하나: 부모 폴더 생성(`parents=True, exist_ok=True`, B의 재정의 `stage_b:78-79`를 올림), 지금과 같은 `json.dumps(_dump(data), ensure_ascii=False, indent=1)`, 끝에 `self._on_write()` 훅. A의 쓰기 대상 폴더는 모두 이미 있으므로 폴더 생성은 A에서 아무 일도 하지 않는다(`dirs`로 확인).
- `StageD._on_write`가 메모를 비운다. `_RelockMixin._write`(`stage_d:149-151`)는 `_on_write`에서 `self.parent._memo_clear()`를 부르는 것으로 대신한다. `StageD._write`(306-308)와 B `_write` 재정의는 지운다.
- `_save_anchored(name, event, body, *, audit_fields: tuple[tuple[str, object], ...] = ()) -> Path`: `self._write(name, body)` 뒤 감사 줄을 `{**dict(audit_fields), "hash": content_hash(body)}` 순서로 쓴다. 해시식은 지금 호출처 그대로 `content_hash(body)`다(`_dump`를 더하지 않는다). D_HANDOFF_SAVED는 `audit_fields=(("finalist_id", fid),)`, D_STOP_SAVED는 `(("decision", nr.meta_option),)`.
- `_load_anchored(name, event, *, match=None) -> tuple[dict | None, dict | None]`: 마지막 감사 줄(`match`로 decision 등을 거름)과 파일을 돌려준다. `_approved_db`, `approved_db_v2`, `_terminal_current`가 쓴다. 각 호출처의 추가 비교(승인 사본, supersedes 해시, decision)는 호출처에 남긴다.
- 근거 DB v1의 건너뛰기 조건(D 표시, 옛 파일 해시, saved_at 제외 비교에서 한쪽만 `_dump`, `stage_a:419-427`)은 호출처에 그대로 둔다. `saved_at`용 시각 호출은 건너뛰기 판정 **전에** 계속 부른다(`stage_a:412`).
- **확인(직접 탐침)**: 변조 행렬은 `verify_terminal`(`_terminal_current`)의 해시 조건만 지킨다. 변조가 문법·구조 손상이라 해시 대조가 먼저 거짓을 내므로 보조 조건 넷(승인 ID 대조, meta_option 대조, FINALIZE의 finalist·meta_target 대조, D_STOP_SAVED의 decision 거름)은 가려진다(단계 0 기록 3.4). 그래서 이 조각은 앞 커밋 worktree의 옛 `_terminal_current`와 새 함수를 저장소 밖 스크립트로 같은 경계 입력에 불러 반환값을 비교하고 결과를 기록에 붙인다. 입력: 결정이 다른 D_STOP_SAVED 두 줄(마지막 줄만 결정이 다름, 앞 줄만 결정이 맞음), 해시를 다시 맞춘 다른 `next_round_review_id`, 해시를 다시 맞춘 다른 `finalist_id`, meta_option이 다른 유효 승인, 감사 줄이 없는 종료 산출물, 승인 기록이 없는 review_id(None 포함). d_finalize·d_stop_example 끝 상태 사본에서 파일과 감사를 고친 뒤 `verify_terminal()`과 `status()["D"]["terminal"]`을 비교한다.

### SP-21 명령줄이 부르는 보호 공개 메서드(최소)
- **보호 표와 Guard 자료형은 만들지 않는다.** 진입점 사이 차이는 결함 단계에서 없앤다.
- `StageD.upstream_refusal(command: str) -> str | None`: C 명령줄 복구 판정(`stage_c/cli.py:63-67`의 `a.command not in recover or st._later_activity(1) or st.approved(*recover) or not st._ever_approved(*recover)`)을 그대로 옮기고 거부면 지금 문구를 돌려준다. C 명령줄은 지금처럼 StageD로 바꿔 끼운 뒤 이 메서드를 부르고, 허용이면 **그 StageD로** 명령을 실행한다(지금과 같은 실행 객체).
- `StageD.relock_preview(run_no) -> tuple[list[str], str | None]`: D 명령줄 105-106행(`_relock_downstream`, 있으면 `_relock_blocked`). 표준 오류 문구 조립(107-108행)은 명령줄에 그대로 둔다.
- B 명령줄과 C 작기 명령의 D 판정은 `is_d_project_dir(pdir)`(SP-12)만 본다. StageD 객체를 새로 만들지 않는다.
- 파이프라인 `_guard_upstream`(시험 1곳)은 그대로 둔다.
- **끝 조건**: 명령줄 행렬(C 복구 경로 허용·거부, D 재잠금 미리보기 표준 오류 전체. 미리보기의 세 꼴(하류 승인 목록, "복구 불가", "없음")은 `C:recovery`, `D:relock_end`, `D:relock_no_downstream`이 저마다 돌린다)이 같다. 명령줄 코드에 `st._` 호출이 없다.

### SP-37a 작기 시작 훅 분리, 설정 파일 한 번 쓰기
- `DRunScope._mark_started(origin, write)`(`stage_d:215-249`)를 둘로 나눈다. 상속 구조는 그대로다.
  - `_start_checks(origin, *, recording) -> (design_rec, mark_or_existing)`: 지금 함수의 검사 부분(DESIGN 요구, 기존 시작 확인, NO_START_TIME, `now = start or clock.now_us()`, G-LEDGER, 납기). `recording`은 지금의 `write and origin == "IMPORT_MEASUREMENTS"` 조건에 쓰던 값이다.
  - `_before_start(origin) -> dict`: 지금의 `write=False` 경로. 검사만 하고 mark를 돌려준다.
  - `_record_start(origin) -> dict`: 지금의 `write=True` 경로. **검사를 새 시각으로 다시 하고**(지금처럼 `_now_us` 두 번째 호출) 처음이면 cultivation.json과 D_RUN_STARTED를 쓴다.
  - `_before_data`/`_after_data`는 이 둘을 부른다. `_mark_started`(시험 0곳)는 지운다.
- `stage_b/design.controller_config(plan, *, note=None, source_approval=None)`: `note`가 있으면 둘째 키 `note`의 값을 바꾸고(키 위치 유지), `source_approval`이 있으면 맨 끝에 붙인다. 없으면 지금과 같은 dict.
- `StageB.export_config(self, *, source: dict | None = None)`, `RunScope.export_config(self, *, source=None)`(round0_plan.json 쓰기 뒤 super에 넘김).
- `DRunScope._config_source(mark) -> dict`: 지금 `stage_d:262-268`의 note 문구와 `source_approval` dict를 돌려준다. `DRunScope.export_config`는 `mark = self._before_start("EXPORT_CONFIG")` → `super().export_config(source=self._config_source(mark))` → `self._record_start("EXPORT_CONFIG")` 순서다. 다시 읽어 덮어쓰던 코드(258-269)는 지운다.
- **불변식(끝 조건으로 단언)**: 실제 재배 경로의 감사 순서 CONFIG_EXPORTED → D_RUN_STARTED, 가상 시설 경로 D_RUN_STARTED → CONFIG_EXPORTED → CULTIVATION_STARTED. `_now_us` 호출 순서(검사 → 기록). `source_approval.review_id`는 이미 시작한 작기면 cultivation.json의 옛 값이다(`_before_start`가 돌려준 mark에서 온다. 지금 쓰던 `write=True` mark와 값이 같다). note는 둘째 키, `source_approval`은 맨 끝. shelf_setpoints가 없으면 `run_label` 등이 없는 키 집합.
- **기록할 차이**: 시작 기록 단계가 실패하면 지금은 B 형식 설정 파일이 남고, 바뀐 뒤에는 D 형식이 남는다. 검사를 통과한 직후 같은 날짜에 다시 검사하므로 사실상 닿지 않는다. 조각 기록에 적는다.

### SP-22 미검출·조성 규칙 한 곳
- `core/composition.py`: `GcmsLike(Protocol)`, `PlantComposition(conc, detected, measured)`, `plant_composition(rows, mapping, exclusions, lod_replacement_factor)`(합을 쌓는 순서 유지), `relative_pct(conc)`, `is_detected`.
- `FeasibilityRules.relative_lod_substitute()`가 4곳을 대신한다. `StageD._lod_sub`(시험 3곳)는 남긴다.
- C `_plant_conc(plan, g, bundle)`(시험 3곳)은 얇은 감싸개로 남기고, `_plant_detected`(시험 0곳)는 지운다.
- D `_unit_rows_raw`는 `stats.plant_unit_rows(h, g_rows, conc, detected, targets, excl, shelf_of, tids, run_no, round_no)`를 쓴다. 검출 목록은 `sorted(c_detected[pid] & targets)`.
- B `analysis.py:165`의 술어만 `is_detected`로 바꾼다. **B 대체값 규칙은 넣지 않는다.**
- `oc_stage_d`의 `Truth.raw`는 core를 쓴다. **총합 0 경로는 지금 동작(0 나누기 예외)을 유지한다.** 공용 함수 결과를 받은 뒤 총합이 0이면 지금과 같은 예외를 다시 낸다. 양식 값 자료는 옮기지 않는다(도구가 시험 폴더를 읽게 하지 않는다).
- **끝 조건**: 기본 확인, 전체 시나리오(4곳의 대체값은 b_only 화학형 문헌 변형, C·D 시나리오가 지킨다), 빠른 변조 행렬, 예외 동등성. 예외 동등성에는 검출 술어 3곳(B `analysis.py:165`, `core.composition.is_detected`, C `_plant_conc`)의 경계 입력(농도 = 검출 한계, 농도 0, 농도 None, 검출 한계 None·0)에서 옛 함수와 새 함수의 **반환값** 비교를 넣는다. `conc >= lod`를 `conc > lod`로 바꾼 돌연변이는 골든 시나리오가 잡지 못하기 때문이다(SP-00 검증).

### SP-27 LLM 호출 한 벌, 작업 표, 모의 규칙 표
- `agents/common.py`:
  - `provenance(client, task, slot_id, user, draft, meta, effort, *, schema_name) -> Provenance`. `schema_name`은 호출처가 지금 방식 그대로 넘긴다(E-26).
  - `invoke(client, task, payload, source_key, *, slot_id, effort, schema_name) -> (draft, prov)`: LLMFailure를 올린다. 에이전트1용.
  - `call(...) -> (draft | None, prov | None, err | None)`: H10.
  - B 해석(`agent3_analysis.py:52-66`)은 `call`을 쓰되, 실패 반환 dict의 키 순서·값과 provenance None을 H10 특성 시험대로 유지한다. `started_at`은 지금처럼 **호출이 끝난 뒤** 만든다(계수기 시계가 확인한다).
- `llm/client.py`: `TASK_EFFORT`(8개 작업, "예시값" 표시), `TASK_SLOT`. 이 값은 지금 쓰는 값과 같아야 한다.
- **새 일치 시험**: (1) SCHEMAS, SYSTEM_PROMPTS, TASK_EFFORT, TASK_SLOT, `_RULES`의 키 집합이 같다. (2) 기준 커밋 골든 `provenance.jsonl`에서 뽑은 (task, slot_id, effort, schema_name) 집합이 TASK_SLOT·TASK_EFFORT·호출처 schema_name과 같다.
- `mock_client`: `_RULES: dict[str, Callable]`, `_FEEDBACK`. schemas import를 맨 위로. `schemas.answer_out(raw)`가 3곳을 대신한다.
- `agent3_analysis.number_table` → `baseline_number_table`(호출처 1곳).
- `grounding.py`의 import를 맨 위로 옮기고 밑줄 별칭을 없앤다. docstring에 검증기 목록을 적는다.
- **끝 조건**: 시각 호출의 개수·순서 불변(골든 바이트 동일로 확인), LLM 계약·특성·H10 특성 시험 통과.

### SP-28 텍스트 규칙·검증기 모양
- `llm/text_rules.py`: `strip_ids_legacy`, `strip_known_ids`, `numbers_outside_ids`, `only_cited_numbers`, `has_number`, `has_causal_claim`, `code_in`, `is_finite_number`, `CAUSAL_WORDS`, `VERDICT_LABELS`, `VERDICT_CODES`(도메인 Literal에서 만듦), `NEXT_ACTION_CODES = META_OPTIONS`.
- 호출처마다 **지금 방식을 그대로 넘긴다.** B·C 판정은 legacy, C 요인 후보는 날것, D는 알려진 ID 방식.
- 문제 함수 `_factor_problem`, `_c_mod_problem`, `_c_exp_problem`, `_judgment_problem`, `_round_expectation_problem`, `_round_judgment_problem`(모두 `-> str | None`), 반복은 `_partition(items, ref_of, problem)`. `check_round_agent2`의 수정안 3단계 처리는 그대로. C·D 짝 검증기는 같은 파일 안에서 나란히 놓는다(파일은 나누지 않는다).
- `propose_round_modifications`는 `codes = dict(removed)`를 한 번만 만든다.
- slots·agent3는 진입점에서 `RoundReport.model_validate`로 맞추고 `_get` 두 벌을 지운다. `_significant` 하나로 쓴다.
- 시험 import 2곳(`G._has_number`, `_strip_ids`)을 새 이름으로 바꾼다.
- **끝 조건**: 기본 확인(갈래 시험·특성 시험은 고치지 않고 통과). 해석 지도에서 옮긴 정규식 상수(`_ID_TOKEN`, `_D_ID_TOKEN`)와 단어 목록은 "옮김" 또는 "옮김(이름 바뀜, 값 같음)"으로만 나온다. 이름이 바뀌는 함수(`_strip_ids` → `strip_known_ids`, `_code_in` → `code_in`, `_mod_problem` 안의 비교)는 해석 지도에서 "없어짐/새로 생김"으로만 보이므로, 그 안의 인라인 정규식(`_code_in`의 `(?<![A-Za-z_])`·`(?![A-Za-z_])`)과 비교(`_mod_problem`의 NO_CHANGE `< step / 2`, RESOLUTION `> _GRID_TOL`)는 갈래 시험의 경계 입력과 그 고정 사례가 지킨다(`BC_ID_SHAPES`, `D_ID_SHAPES`, 코드 경계 `X_FAILS`·`FAILS_X`·`XFAILS`·`FAILSX`·`X_STOP`·`STOP_X`, 정확히 반 칸, 격자 어긋남 1e-5·1e-7·정확히 1e-6 칸, 버린 비율 7/23, 단계 0 기록 4.7). 예외 동등성 확인(4.2)에서도 앞 커밋의 옛 함수와 새 텍스트 규칙 함수를 이 입력으로 불러 반환값이 같은지 본다.

### SP-29 예상 등록을 결정론 모듈로, 격자 허용 오차 한 곳
- `grounding.register_round_expectations`(`grounding.py:430`)의 본문을 `stage_d/analysis.py`로 옮긴다(도메인만 쓰는 순수 함수). `slots.register_expectations`는 새 위치를 재내보낸다. grounding의 옛 정의는 지운다(시험 0곳). LLM 특성 시험의 호출 대상 표 경로만 고친다.
- `core/grid.py`(새): `STEP_TOL = 1e-6  # 예시값`, `on_step(value, step, origin)`. `space._STEP_TOL`·`space.on_step`, `grounding._GRID_TOL`(252행), `mock_client`의 같은 값이 이것을 쓴다. `space.on_step`은 시험이 쓰면 import로 남긴다. `_mod_problem`의 OUT_OF_RANGE 우선 순서는 유지한다.
- `tests/test_architecture.py`의 결정론 확인이 `analysis`에 대해 계속 통과해야 한다.
- **끝 조건**: 해석 지도에서 옮긴 함수의 AST가 같고, 옮긴 허용 오차 상수(`grounding._GRID_TOL`, `space._STEP_TOL` → `core.grid.STEP_TOL`)가 "옮김(이름 바뀜, 값 같음)"으로만 나온다. 기본 확인.

### 선택 단계 조각 (요약. 시작할 때 그 시점 코드로 파일:줄을 다시 적는다)

- **SP-08**: `COVERAGE`를 함수 이름 기준으로, `_all_test_names()`·`test_test_names_are_unique()`. `tests/live_api/_live.py`의 `LIVE`, `save_summary`. `@pytest.mark.known_defect("ID")`는 점검 기록(`docs/reviews/2026-12-13-code-inspection.md`)의 결함 ID로 대상을 정해 단다. `pyproject.toml` markers 등록. `test_oc_tool_reachable_values_match_fixture()`(도구 양식 값과 `tests/fixtures/stage_d_forms.py` 값 일치, 자료는 옮기지 않는다).
- **SP-11**: `tests/support/{artifacts,fakes}.py`, `test_fake_stage_covers_run_surface`(AST), `test_tests_do_not_import_other_test_modules`. 남는 비공개 호출은 정책 시험 파일에만.
- **SP-23**: `evaluate`를 `_check_inputs`, `_g05_gate`, `_stagnation`, `_rule1_code`, `_rule_checks`, `_recommend`, `_required_acks`로. trace 순서 고정(시료 → G0-5 → 정체 → 규칙 1 → Eligible → 규칙 → HELD → 식물 단위 → 부작용). 예외 동등성.
- **SP-24**: `_incumbent_D`, `_geometry`, `_point_flags`, `_pred_dict`, `_ChunkEval`, `_grid_flags`, `_select`. `get_f` 호출 순서와 sd 세는 순서 유지. 예외 동등성(E-27의 acquire 두 곳).
- **SP-25**: `_BlockFit`, `_fit_block`, `_arm_intervals`, `_exp_interval`, `_hold_reasons`, `_effect_judgment`, `_arm_effects`, `_block_draws`, `analyze_round`과 `retro_round1` 분해. 키 순서, 시드 튜플, warnings·method 순서 유지. 예외 동등성(E-27의 analysis 세 곳).
- **SP-26**: `judgment.py`·`retro.py`. `analysis.py`는 시험·도구·E가 쓰는 이름만 import로 남긴다. `STAGE_D_DETERMINISTIC` 튜플과 `inspect_code` 기본 표에 원소 추가. 해석 지도.
- **SP-30**: `build_cells` → `_levels_by_factor`, `_numeric_cells`, `_direction_cells`(셀 번호 인자), `assess_stage2` → `_known_composition`, `_gap_distances`, `_verdict`. `rule_trace` 순서 유지.
- **SP-32**: `virtual_farm/run_config.py`(herb_ai import 없음), `herb_ai/ports.py`의 `CultivationAdapter`, D5 시험 함수 추가.
- **SP-33**: `_stage_errors(what, exc=(ValueError,))` 컨텍스트 관리자로 11곳. **with 블록 범위 = 원래 try 범위**(끝 조건). `_NrCtx`와 단계 메서드로 `next_round`를 약 40줄 조립으로. 첫 등록부 쓰기와 쓰기 순서(등록부 → 대리 모델 → 소급 판정 → 제안 → 감사 → 검수지), trace 순서 유지.
- **SP-34**: `stage_d/edits.py`(결정론) `parse_next_round_edits(prop, edits, k, reviewer) -> EditPlan`, `space.point_blocks_snapped`, `_rewrite_proposal`. `RES-R{k}-{i:03d}` 번호와 합집합 순서. 검수지 변조 행렬과 `edits` 시나리오.
- **SP-35**: `_design_guard`, `_design_arms`, `_design_layout`, `_preregistration`, `_ledger_predictions`, `_registered_expectations`, `layout.arm_id`, `_c_evidence_ids()`, `_terminal(options)`과 `TERMINAL_FILES` 역표(`_decided_option` 지움).
- **SP-37b**: 시작할 때 그 시점 커밋에서 골든과 전체 시험을 돌리며 RunScope·CRunScope·DRunScope 객체의 속성 접근을 `__getattribute__` 감싸개로 모아 이름마다 "로컬/부모" 위임표를 만들고 이 조각 명세에 붙인다. 승인 확인은 OPERATION_EVENT·DATA_LOCK만 로컬, 나머지는 부모. `_artifact` 행·`_check_sheet`·`_apply_edits`·`_after_review`는 로컬. `_p`·`_read`·`_write`·`reviews`·`audit`·`form`·`catalog`·`client`·`actor`는 부모. `CRunScope`는 별칭이 아니라 재잠금 정책 훅만 켠 얇은 하위 클래스로 둔다(순수 StageC에는 `_relock_downstream`·`_memo_scope`가 없다). 끝 조건은 위임표 일치와 해석 지도 일치, isinstance 시험 4곳(`tests/test_stage_d.py:313-314`, `tests/test_stage_d_more.py:569-570`, `tests/test_stage_c.py:207·388`) 통과. `dirs` 비교는 이 조각의 근거가 되지 않는다(작기 범위를 만들 때 새 폴더가 생기지 않는다, `stage_a:82-89`).
- **SP-38a**: 이동만. 믹스인은 3개 이하(`flow/next_round.py`, `flow/design.py`, `flow/terminal.py`). `_command`와 시각 감싸개는 `flow/common.py`가 아니라 pipeline에 둘 수 없으면 순환을 피해 `flow/__init__.py`로. 함수별 AST(docstring 제외)가 기준과 같고, `git diff --color-moved`로 내용 변경 0줄을 기록한다. 믹스인끼리 같은 메서드 이름을 정의하면 실패하는 시험을 둔다. `tests/test_architecture.py` 전이 금지 목록에 flow 추가. 해석 지도.
- **SP-38b**: 검토 이력 주석을 "왜" 한 문장으로 줄이고 검토 ID는 모듈 docstring 끝 근거 표로. 주석·docstring만 바뀐다.
- **SP-39**: 옮길 대응표(지금 시험 파일 → 주제별 파일)는 시작할 때 만든다. 새 파일 후보: `test_stage_d_analysis.py`, `test_stage_d_stop_rule.py`, `test_stage_d_chain.py`, `test_stage_d_edits.py`, `test_stage_d_flow.py`, `test_stage_d_coverage.py`, `test_cli.py`. A 명령줄 직접 시험(지금 동작 단언)을 더한다. 함수 이름 집합은 새 A 명령줄 시험 외에 같다.

---

## 7. 결함 수정과의 관계

간결화 중에는 결함을 고치지 않는다. "고칠 자리"는 그 조각 뒤에 수정이 한두 곳으로 줄어드는 지점이다. 해결된 것(CHN-07, ROB-05, CON-04, CON-05)은 뺐다.

### 7.1 코드 점검 결함

| 결함 | 쉬워지는 조각 | 고칠 자리 |
|---|---|---|
| CHN-01, STR-03 작기 시작 미기록 | SP-18, SP-37a | `run_starts`의 B·C 증거 방식, `_record_start`를 B·C 내보내기·등록에 연결 |
| CHN-02 멱등이 D 표시에만 걸림 | SP-12, SP-16 | `_same_decision` 게이트 한 줄(`is_d_project` 대신 사슬 시작 술어) |
| CHN-03, STR-02, ROB-02 앞 단계 재반영·재생성 | SP-12, SP-18, SP-21 | `_refuse_if_started`, `upstream_refusal`·`_guard_upstream`을 A 명령줄과 `submit_round0`에서 부르기. TARGET v3의 `started_at`은 SP-14의 TARGET 행 |
| CHN-04 철회 조회 실패 덮어쓰기 | 독립(SP-07 `_get_json`과 함께 보면 좋음) | `stage_a` screen 흐름 |
| CHN-05 잠금 확인 때 매핑 재계산 | SP-14, SP-19 | DATA_LOCK 검수 대상 행 하나 |
| CHN-06 reviews.json 무결성, 감사 필드 | SP-12, SP-16 | 승인 기록 조회 4함수의 읽기 지점, `_record` |
| CHN-08 작기 감사 필드·`source_approval` | SP-37a | `_config_source`, `_record_start` |
| AIB-01, AIB-02, ROB-08(LLM 쪽) | SP-27 | `invoke`/`call` 한 곳, 실제 예외 형 시험 |
| AIB-03, NUM-03 수준 문자열 | 선택 SP-30(결함 수정 때 함께) | `criteria` |
| AIB-04 인용문 최소 길이 | SP-28 | `text_rules` |
| AIB-05~09 C·B 검증기의 D 규칙 누락 | SP-28 | LLM-15. 넘기는 방식이나 문제 함수 한 줄, 같은 파일 안 C·D 짝 |
| AIB-10 근거 ID 판정 입력 | SP-28(선택 SP-35) | LLM-15e, `_c_evidence_ids` |
| AIB-11 `<data>` 이스케이프 | 독립 | `prompts.render_input` 한 곳(이미 한 곳이다) |
| AIB-12 fallback 판단 | 독립 | `claude_client` |
| AIB-13 단일 선택 답 충돌 | 선택 SP-30 | `criteria` |
| NUM-01, NUM-04, NUM-06 C 판정·처리 수준·예상 ID | 범위 밖(3.3) | `stage_c/analysis`, `select` |
| NUM-02 목표 0% 성분 | SP-05, SP-06 | `target_composition`, `core.composition.clr_sq_terms` |
| NUM-05, NUM-07, NUM-08, CON-01 실현 가능성 | 선택 SP-30(결함 수정 첫 커밋으로) | `_known_composition`, `_gap_distances`, `_verdict` |
| NUM-09, NUM-11 B 기준 데이터 | 독립 | `stage_b/analysis`, B 3차 판정 |
| NUM-10, CON-02, STR-01 남은 B 대체값 | SP-22 | `plant_composition`에 B 규칙을 맞출지 결정 |
| CON-03 C 측정 누락 | SP-22 | `PlantComposition.measured` |
| CON-06 `quant_basis` 미사용 | SP-22 | 농도 읽는 곳 한 곳 |
| CON-07 성분 사전의 `eo_total` | 독립(데이터) | 카탈로그 |
| CON-08, STR-08 virtual_farm 경계 | 선택 SP-32(사용자 결정 뒤) | `run.py` |
| ROB-01 쓰기 원자성 | SP-20 | `StageA._write` 한 곳 |
| ROB-03 run_days 저장 순서 | 독립 | `StageB.run_days` |
| ROB-04 고장 인자 검사 순서 | 독립(선택 SP-32와 함께) | `parse_faults` |
| ROB-06 원장 반쪽 줄 | SP-07 | `ledger._load` |
| ROB-07 검색 응답 해석 | SP-07 | `_get_json` |
| ROB-08, ROB-09, STR-06, STR-07 명령줄 정책 | 결함 단계의 명령줄 정책 통일 + 공용 모듈(옛 SP-31) | 정책을 먼저 하나로 정하고 손잡이 없는 공용 함수로 뽑는다 |

### 7.2 D 재검수 남은 결함

| 결함 | 쉬워지는 조각 | 고칠 자리 |
|---|---|---|
| RRG-01 측정 등록이 끊기면 막다른 길(major) | SP-18, SP-37a | `_before_start`/`_record_start` 분리 위에서 자료 쓰기와 시작 기록의 순서·복구를 정한다 |
| RRG-02 미승인 잠금 검수지 오류 문구 | SP-15 | B `_check_sheet`의 `_check_edit_rows` 문구 인자 |
| RRG-03 연구원 안내 35행·107행 모순 | SP-21 | `upstream_refusal`·`relock_preview`가 하나의 사실이 된다. 안내 문서는 이것을 따라 고친다 |
| RNM-03 검출 한계 없는 미검출 행 | SP-22 | `plant_composition` |
| RNM-04 `set_candidate_value` 극단값 | 선택 SP-34(결함 수정 첫 커밋으로) | `edits.parse_next_round_edits` |
| RCL-01 numpy 버전 차이 | SP-00 | 골든이 버전을 기록하고, 다르면 건너뛴다(고칠 것 없음) |

### 7.3 간결화 중 새로 드러난 결함 후보 (점검 기록에 추가할 것, 간결화에서는 그대로 둔다)

- `roles.json`의 값이 목록이 아니면 모든 `approved()`가 TypeError로 올라온다(`stage_a:564`).
- D 설계 파일에 키가 하나 더 있으면 `run_scope()`가 ValidationError를 그대로 올린다.
- C 요인 후보 rationale에 "CO2", "BND-0001"이 들어가면 NUMBER_IN_RATIONALE로 버려진다(D 규칙보다 엄격하다).
- 모의 C 판정 규칙의 반대 효과 문장이 CAUSAL_WORDS에 걸려 늘 버려진다(`mock_client.py:186-187`).
- A·B `review-apply`에 `--kind`가 없으면 "None_v1.json"을 찾는다.
- `virtual_farm/run.py:152`의 VirtualLab 생성이 try 밖이라 TruthVariantError가 트레이스백으로 나온다.
- `distance_interval`이 점추정을 `_log_dist`로, 평균을 `aitchison`으로 계산해서 하한이 평균보다 1비트 클 수 있다.
- `criteria.build_cells`의 미사용 `pub`.
- D `_draw`는 df=0에서 numpy의 ValueError 문구를, `stats.draw_mvt`는 자체 문구를 낸다. 같은 계산의 두 구현이 실패 문구만 다르다.
- `DRunScope.export_config`의 시작 기록이 실패하면 B 형식 설정 파일이 남는다(SP-37a 뒤에는 D 형식).
- D가 FINALIZE로 끝난 프로젝트에서도 C 명령줄 `review-apply --kind INTERPRETATION --version 1`의 REJECTED 반영을 받아들인다. 그러면 C 해석 v1·근거 표 v2와 D 승인 사슬 전체(INTERPRETATION v1부터 NEXT_ROUND v4까지 9건, `_invalid_chain()`)와 인계 파일(`d/handoff_e.json`의 `verify_terminal`)이 무효가 된다. 재생성(`analyze`·`update-evidence`)은 막혀 있지만 재검수 거부는 막혀 있지 않다. 의도한 동작인지 사용자에게 확인한다(SP-01a 검증에서 발견. 명령줄 행렬 `C:recovery_rejected_after_d`가 지금 동작을 고정해 두므로 결함을 고치면 그 행이 바뀐다).

### 7.4 간결화 중 저절로 해소되는 것 (동작 변화 없는 것만)

코드 점검 결함(CHN·AIB·NUM·CON·ROB·STR)은 모두 동작 변화가 필요하므로 간결화만으로 해소되는 것은 없다. CODE_MAP 8.6 구조 항목은 다음이 해소된다.

| 항목 | 해소 조각 |
|---|---|
| S-02 D 시작 표시가 네 곳에 있음 | SP-12 |
| S-05 죽은 코드와 중복 계산(4/3 상수는 E-14로 유지) | SP-03, SP-06 |
| S-06 `number_table` 이름 충돌 | SP-27 |
| S-11 고정 장치 재생성·시험 모듈끼리 import | SP-10(재생성), 선택 SP-11(import 금지 시험) |
| S-12 대응표 이름 기준 | 선택 SP-08 |
| S-10 도구의 양식 값 복제·비공개 의존(일부) | SP-22(조성 계산), 선택 SP-08(값 일치 시험) |
| CODE_MAP 6.1 "LLM 실패 계약 세 벌" | SP-27 |

---

## 8. E 구현과의 관계

E 설계(`docs/decisions/stage_e_design.md`)는 D 접점을 [D 안정]과 [D 변경 가능]으로 나누고, 변경 가능한 호출을 `stage_e/d_adapter.py`에 모은다. 핵심 간결화로 바뀌는 접점은 다음과 같다. E 설계 문서는 핵심 단계가 끝날 때 한 번 고친다(4.3).

| E 설계가 기대는 D 접점(설계 문서 행) | 핵심 간결화 뒤 | 조각 | E 쪽 효과 |
|---|---|---|---|
| `StageD._approved`의 DESIGN 시작 검사, `StageE._approved`의 GUIDE_RELEASE 재해시(95, 1128) | `Validity` 행. `StageE.VALIDITY = StageD.VALIDITY + (GUIDE_RELEASE 행,)` | SP-13, SP-18 | `approved` 재정의가 필요 없다 |
| `StageE._artifact`: FINALIZE일 때 DESIGN v(k+1)·v(k+2)를 super보다 먼저, INTERPRETATION에 verdict 추가, GUIDE_RELEASE(95, 1130) | `ArtifactRule` 행. 조건은 `applies(st, v)`라 "NEXT_ROUND v(k)가 FINALIZE" 같은 실행 상태를 볼 수 있고, E 행이 D 행보다 먼저 맞는다 | SP-14 | DESIGN·GUIDE_RELEASE는 행만 더한다. **INTERPRETATION의 "아래 결과에 verdict 덧붙이기"는 지금 행 모양으로는 표현되지 않는다.** E 구현 때 `ArtifactRule`에 확장 필드(아래 행 결과를 받아 덧붙이는 함수)를 더하거나 E가 `_current_artifact_hash` 한 곳을 감싼다. 지금 미리 만들지 않는다 |
| `StageE._check_sheet`가 DESIGN v(k+2)에서 D 가지를 건너뛰고 `StageC._check_sheet`를 직접 부름(1099) | `_check_sheet(ctx)` 사슬은 그대로다(검수지 규칙 표를 만들지 않는다) | SP-15 | **직접 호출은 남는다.** 시그니처만 `ctx`로 바뀐다 |
| `_review_extra`, `_same_decision`의 계산 필드 비교, `_next_round_fields` GUIDE_RELEASE `flag_acks`(95) | `ReviewContext` 필드, `_record`, `_after_review(ctx, rec, duplicate)` | SP-15, SP-16 | 숨은 상태 없이 인자로 받는다 |
| `StageD.apply_review`의 DESIGN v≥3 훅(원장 예측 등록) | `_after_review` | SP-16 | 래퍼 대신 훅 하나 |
| `_relock_blocked` 재정의(95) | 그대로. 명령줄은 `relock_preview`만 부른다 | SP-21 | E는 `_relock_blocked`를 재정의하면 명령줄 미리보기에도 반영된다 |
| `_run_starts` 재정의(관능·설정값 기록 파일도 시작 증거)(95, 305) | `run_starts(round_no)`와 `START_EVIDENCE_FILES` | SP-18 | 메서드 전체 대신 튜플만 늘린다 |
| `DRunScope._mark_started`, 연장 작기는 `d_adapter.mark_started_ext`로 다시 구현(305, 1419) | `_before_start` / `_record_start` 분리 | SP-37a | 연장 작기는 검사 쪽만 바꾸고 `_record_start`를 그대로 부른다 |
| `ERunScope.export_config`가 D 결과를 덮어씀(762) | `_config_source(mark)` 훅, 한 번만 쓴다 | SP-37a | 세 번째 덮어쓰기가 없어진다 |
| `_before_data`·`_after_data`(305, 1419) | 그대로 | — | 없음 |
| `ERunScope(DRunScope)`, `design_version = round_no + 1`(303, 1419) | 상속 그대로(위임은 선택 SP-37b) | — | **E 구현 규칙**: ERunScope는 프로젝트 메서드를 `self.parent`를 거쳐서만 부른다. 나중에 위임으로 바꾸는 길을 열어 둔다 |
| `review_owner`가 `_all_d_runs`로 E 작기를 찾음(309) | `StageC.review_owner` 하나(`run_scope(n)` 사용), `_runs()`, `_find_d_run` | SP-17 | E는 `_runs`와 `run_scope`만 재정의한다 |
| `run_plan`, `d_adapter.plan_preview`(183, 1359) | `_base_plan`·`_finish_plan` | SP-19 | `plan_preview`가 `make_plan`을 다시 감쌀 필요가 없다 |
| `_design_seq`, `_check_point`, `_round_gate`, `_ledger_gate`, `_precheck_ledger`, `_register_predictions`, `_current_round`, `_started_runs_d`, `_deadline_problem`, `_proposal`, `_invalid_chain`, `verify_terminal` | 그대로 | — | 없음 |
| `analysis.analyze_round`·`distance_interval`·`number_table`, `stats.*`, `acceptance.aitchison`(99, 483) | 그대로(`register_round_expectations`가 analysis에 더해진다) | SP-29 | import 경로 그대로 |
| `layout.confirm_runs`·`sample_plan`·`plan_hash`·`layout_seed`, `surrogate.predict_point` | 그대로(상수만 `layout`에 추가) | SP-06 | 없음 |
| `HandoffE`, `d/stop_report.json` 형식 | 그대로(E-10, E-26) | — | 없음 |
| `tests/test_stage_d.py`의 `flow` 복사(1280) | `tests/conftest.py`의 세션 고정 장치(사본 공장)와 `tests/support/flows.py` | SP-10 | 복사 대신 쓴다 |
| `STAGE_E_DETERMINISTIC`, `_import_closure` 등록(1392) | 그대로 | — | E는 같은 방식으로 등록한다 |
| E 시작 표시 `e/e_gate.json` | `D_INPUT`·`is_d_project` 옆(stage_a)에 E 표시 | SP-12 | 표시 경로가 한 곳이다 |

**권장.** E 구현은 **핵심 간결화가 끝난 뒤(SP-37a 포함)** 시작한다. E가 재정의하려던 훅 가운데 `approved`, `_artifact`의 대부분, `_run_starts`, `apply_review` 후처리, `_mark_started` 재구현, 설정 파일 덮어쓰기가 "행 추가"나 "훅 하나"로 바뀐다. `_check_sheet`의 직접 호출과 INTERPRETATION verdict 덧붙이기는 남는다(위 표).

---

## 9. 사용자에게 물을 것

1. **골든 장치를 저장소에 커밋할까?**
   - 권장: **커밋한다**(`tests/golden/`).
   - 기본 시험에 시나리오 4개가 들어가 약 12초 늘어난다고 보았는데, SP-00 실측은 약 16초(전체 약 127초 → 약 143초, d_finalize 하나가 11.2초)다. SP-10의 세션 고정 장치로 약 24초가 줄어든다. 시간이 문제가 되면 d_finalize만 기본 시험에서 빼고 `check`(조각 확인 절차)에서만 돌릴 수 있다.
   - numpy·pydantic 버전이 기대값과 다르면 pytest 안의 골든 시험은 이유를 밝혀 건너뛴다. 간결화 기간에는 제약 파일로 numpy 2.5.3·pydantic 2.13.5를 고정하고, 조각 확인 절차에서 골든 비교가 건너뛰면 그 조각 확인은 실패로 본다. 이 처리 방식도 함께 확인해 주면 좋겠다.
   - 커밋하지 않으면 간결화 뒤 결함 수정에서 "직렬화가 바뀌었는가"를 확인할 수단이 사라진다.
2. **핵심 간결화만 할까, 선택 구조 정리까지 할까?**
   - 핵심(25조각): 제품 약 −500줄, 새 모듈 4개. 같은 질문의 답을 한 곳에 모으고 숨은 상태를 없앤다. 끝나면 결함 수정과 E 구현을 시작한다.
   - 선택(15조각): 줄 수는 약 +55로 거의 그대로이고 새 모듈이 약 9개 는다. 큰 함수 분해와 파일 분리(가장 큰 모듈 약 1,750줄 → 약 1,000줄)가 이득이다.
   - 권장: **핵심만 먼저 한다.** 선택 조각은 E 구현 뒤에 다시 판단하거나, 그 파일의 결함을 고칠 때 첫 커밋으로 함께 한다(SP-30은 NUM-05·07·08과, SP-34는 RNM-04와).
3. **E 구현을 언제 시작할까?**
   - 권장: **핵심 간결화가 끝난 뒤(SP-37a 포함)**(8장).
   - E 구현 규칙으로 "ERunScope는 프로젝트 메서드를 parent를 거쳐서만 부른다"를 둔다.

작업 브랜치는 `claude/stage-a-preparation`이다. 조각마다 커밋 하나로 하고, 단계가 끝날 때마다 PR을 만들지 묻는다. 다르게 원하면 알려 주면 된다.

---

## 10. 예상 효과 (대략값)

| 항목 | 지금 | 핵심만 한 뒤 | 핵심 + 선택 | 비고 |
|---|---|---|---|---|
| 제품 줄 수(herb_ai + virtual_farm + tools) | 17,364 | 약 16,860(−500, 약 −2.9%) | 약 16,920(−445) | 새 모듈 머리 15~20줄씩을 넣었다. 줄 수 감소는 목표가 아니다 |
| 시험 줄 수(골든 제외) | 9,652 | 약 9,570(−285, 새 계약·특성 시험 +200) | 약 9,400 | 골든 장치 약 +1,250줄과 기대값·입력 JSON은 별도 |
| `herb_ai/` 모듈 수 | 64 | 68(+4: core/clock, core/grid, domain/vocab, llm/text_rules) | 약 77(+9: judgment, retro, edits, ports, run_scope, flow 4) | |
| 가장 큰 모듈 | 1,984(`stage_d/pipeline.py`) | 약 1,750(같은 파일) | 약 1,000(같은 파일). 흐름 믹스인 가장 큰 것 약 450 | |
| 60줄을 넘는 함수(`herb_ai/`) | 29 | 약 28 | 약 14 | 핵심은 함수 크기를 거의 줄이지 않는다 |
| 가장 긴 함수 | 264(`next_round`) | 약 250(`next_round`) | 약 97(C `select_conditions`, 범위 밖) | |
| 같은 규칙이 여러 곳에 있던 지점 | — | 약 55곳이 한 곳으로 | 약 70곳 | 1.3 표 항목과 소규모 통합 |
| 승인 유효성·검수 대상 판단 | 각 4~5곳의 if 사슬 | 규칙 행 모양 통일(클래스 4곳) | 같음 | 판단 위치는 여전히 클래스별이다. 이득은 E의 확장점 |
| 검수 반영의 숨은 상태 | `_cur_version`, `_pending_choice`, `_pending_acks`, `n_before` | 0(ReviewContext 인자, `duplicate` 인자) | 같음 | |
| 시험의 비공개 이름 사용 / 시험 모듈 사이 import | 258곳 / 42쌍 | 약 250곳 / 약 10쌍 | 약 40곳 / 0쌍 | |
| 전체 시험 시간 | 142초 | 약 130초 | 약 130초 | 골든 +12, 고정 장치 −24, A·B·C 복사 −4, 새 시험 +수 초 |
| 허용 범위 밖 별칭 | — | 0 | 0 | 4.3 이름 규칙 |
| 바이트가 바뀌는 조각 | — | 0 | 0 | SP-37a의 닿지 않는 실패 경로 차이 하나만 기록 |
| 대략 기간 | — | 약 10~15 작업일 | 추가 약 7~10 작업일 | 4.2 |

**얻는 것.**
- 줄 수는 크게 줄지 않는다.
- 이득은 같은 질문의 답이 한 곳에만 남는 데 있다. 시각, 승인 기록 조회, 시작 판정, 조성 규칙, 숫자 검사, LLM 실패 계약, 파일 쓰기, 수정 항목 검사가 그렇다.
- 검수 반영의 숨은 상태가 인자로 바뀐다.
- 그 결과 결함 수정(7장)이 대부분 "행 하나"나 "함수 하나"를 고치는 일이 되고, E는 훅을 다시 구현하지 않고 행과 훅을 더한다.

---

## 부록 A. 후보 ID 색인 (분석 갈래 번호 → 이 계획의 조각)

분석 원문은 저장소에 없다. 아래 한 줄 뜻은 이 계획에서 그 ID로 가리키는 일이다.

| ID | 뜻 | 조각 |
|---|---|---|
| MCH-01 | 골든·변조 행렬 | SP-00, SP-01 |
| MCH-02 | D 프로젝트 표시 이름(= BAS-07) | SP-12 |
| MCH-03 | `reviews.json` 다시 파싱 9곳 | SP-12 |
| MCH-04 | 승인 유효성 규칙 행 | SP-13 |
| MCH-05 | 검수 대상 규칙 행 | SP-14 |
| MCH-06 | 수정 항목 검사 4벌 | SP-15 |
| MCH-07 | 검수 훅 사이 숨은 상태 | SP-15 |
| MCH-08 | `apply_review` 분해 | SP-16 |
| MCH-09 | 작기 시작 판정·결속 | SP-18 |
| MCH-10 | 시작 뒤 거부 8곳 | SP-18 |
| MCH-11 | 작기 찾기·차수 반복 | SP-17 |
| MCH-12 | 잠금 사본 읽기 3벌 | SP-19 |
| MCH-13 | 작기 계획 뼈대(= SDD-29) | SP-19 |
| MCH-14 | 설정 파일 한 번 쓰기 | SP-37a |
| MCH-15 | 작기 실행 범위 훅·위임 | SP-37a, SP-37b |
| MCH-16 | JSON 쓰기 4변형 | SP-20 |
| MCH-17 | 상위 보호 | SP-21(1단계 최소), 결함 단계(2단계) |
| MCH-18 | 감사로 묶은 파일 3벌 | SP-20 |
| MCH-19 | 하류 목록·차수 파일 읽기 | SP-17 |
| MCH-20 | status 작은 도우미 | SP-12 |
| MCH-21 | 죽은 코드(1·8번), `design_version` 조건(2번, 하지 않음) | SP-03 |
| SDD-00 | 골든 | SP-00 |
| SDD-01 | D 죽은 코드 | SP-03 |
| SDD-02·04·05·15 | 통계·조성 작은 통합 | SP-05 |
| SDD-03 | CONTROL_ID, 설정값 같음 판정(1517 제외) | SP-04, SP-06 |
| SDD-06·07·08 | 정책 도우미 | SP-06 |
| SDD-09·10·11 | analysis 함수 분해(`plan_all`은 SP-03) | SP-25 |
| SDD-12 | analysis 모듈 분리 | SP-26 |
| SDD-13 | `stop_rule.evaluate` 분해 | SP-23 |
| SDD-14 | acquire 분해 | SP-24 |
| SDD-16 | 작기 찾기·차수 반복 | SP-17 |
| SDD-17·18 | StageError 감싸기, `next_round` 분해 | SP-33 |
| SDD-19 | 수정 반영 순수 함수(승인 확인 인자는 SP-15) | SP-34 |
| SDD-20·21·22 | 설계·해석·종료 정리 | SP-35 |
| SDD-23 | 미검출 처리 | SP-22 |
| SDD-24 | 등록부 일치 검사 | SP-19 |
| SDD-25 | 원장 `_load` | SP-07 |
| SDD-26 | 검토 이력 주석 | SP-38b |
| SDD-27 | StageD 파일 분리 | SP-38a |
| SDD-28 | 시험 재배치 | SP-39 |
| SDD-29 | 계획 뼈대 | SP-19 |
| LLM-00 | LLM 기록 → 계약·특성 시험 | SP-01 |
| LLM-01 | import 정리 | SP-27 |
| LLM-02·03·10·11 | 텍스트 규칙·검증기 모양·작은 정리 | SP-28 |
| LLM-04·05·06 | LLM 호출 한 벌, 작업 표, 모의 규칙 표 | SP-27 |
| LLM-07 | LLM 죽은 매개변수 | SP-03 |
| LLM-08 | 검증기 파일 분리 | 뺐다 |
| LLM-09 | 결정론 규칙 llm 밖으로(LOCKED_ROLES는 SP-04, 예상 등록은 SP-29) | SP-04, SP-29 |
| LLM-12 | `number_table` 이름 충돌 | SP-27 |
| LLM-13 | 프롬프트 한 리터럴 | 뺐다 |
| LLM-14 | 알려진 ID 함수 공개 | 뺐다 |
| LLM-15 | B·C 검증기에 D 규칙 적용(AIB-05~10) | 결함 단계 |
| LLM-16 | B·C 슬롯 상태 dict 모양 | 결함 단계 |
| LLM-17 | 격자 허용 오차 | SP-29 |
| BAS-01·02 | 골든, 명령줄 행렬 | SP-00, SP-01 |
| BAS-03 | 시각 | SP-02 |
| BAS-04 | `_dump` 이동 | 뺐다 |
| BAS-05 | 감사 조회(`EvidenceTable` 메서드는 뺐다) | SP-07 |
| BAS-06 | 미검출·조성 | SP-22 |
| BAS-07 | D 표시(= MCH-02) | SP-12 |
| BAS-08 | 명령줄 공용 모듈 | 결함 단계 |
| BAS-09 | 보호 | SP-21 |
| BAS-10 | 가상 시설 실행부 | SP-32 |
| BAS-11 | 틀 경로 | SP-07 |
| BAS-12·13 | 도메인 어휘 | SP-04 |
| BAS-14·15 | 지식·실현 가능성 분해(`by_id`는 SP-03) | SP-30 |
| BAS-16 | 검색 응답 읽기 | SP-07 |
| BAS-17 | `inspect_code` 분해 | 선택(맨 뒤) |
| BAS-18 | import 정리 | SP-03, SP-22 |
| BAS-19 | `VirtualLab.harvest` | 하지 않음 |
| BAS-20 | 명령줄 시험 한 파일 | SP-39 |
| TST-01 | 골든 | SP-00 |
| TST-02·13·16·17 | 시험 작은 정리 | SP-08 |
| TST-03 | 죽은 시험 | SP-03 |
| TST-04·05 | 공용 상수·흐름 | SP-09 |
| TST-06·07·09·15 | 검수지 도우미·세션 고정 장치 | SP-10 |
| TST-08·10·14 | 비공개 의존·시험 사이 import·가짜 | SP-11 |
| TST-11 | 시험 재배치 | SP-39 |
| TST-12 | 겹치는 변조 시험 합치기 | 선택 |
| TST-18 | 시험 import 해석기 | 보류 |

## 부록 B. `apply_review` 검사 순서 (기준 커밋, E-29)

| 순서 | 검사·동작 | 위치 |
|---|---|---|
| 0a | (D 래퍼) 메모 비우기, `_pending_*` 초기화, `n_before` | `stage_d:1802-1807` |
| 0b | (C 래퍼) `review_owner` 위임. 작기 단위 검수면 작기 범위 객체의 `apply_review`로 넘어간다(검수지를 읽기 전) | `stage_c:351-354`, `stage_c:338-349`, `stage_d:1789-1800` |
| 1 | 검수지 파일 존재 "검수지가 없다" | `stage_a:574-576` |
| 2 | 검수지 JSON 읽기(해석 오류는 그대로 올라감) | `stage_a:577` |
| 3 | decision 값 | `stage_a:579-580` |
| 4 | reviewer | `stage_a:581-582` |
| 5 | 빈 reason → None(검수지 dict도 고침) | `stage_a:583-585` |
| 6 | kind·version 일치 | `stage_a:586-587` |
| 7 | artifact_hash 대조(`_current_artifact_hash`, 앞 승인 요구 오류 포함) | `stage_a:588-589` |
| 8 | edits 형식 dict | `stage_a:590-592` |
| 9 | A 수정 항목 검사(SCREENING, EVIDENCE_TABLE) | `stage_a:593-602` |
| 10 | has_edits 계산 | `stage_a:603` |
| 11 | REJECTED 사유 | `stage_a:604-605` |
| 12 | 수정 있는데 APPROVED 아님 | `stage_a:606-607` |
| 13 | APPROVED_WITH_EDITS 요건 | `stage_a:608-609` |
| 14 | override bool | `stage_a:610-612` |
| 15 | cultivar_decision은 TARGET v3만 | `stage_a:613-615` |
| 16 | `_next_round_fields` | `stage_a:616` |
| 17 | `_check_sheet` 사슬. 프로젝트 객체: D(1829-1881) → C(358-371) → B(395-425) → A(빈 함수). 작기 범위 객체: RunScope 번호 검사(`stage_c:63-66`) → B → A | `stage_a:617` |
| 18 | TARGET 판정 강행 검사 | `stage_a:618-623` |
| 19 | `_review_extra` | `stage_a:624` |
| 20 | `_same_decision` → 같으면 REVIEW_DUPLICATE_IGNORED 감사 후 반환 | `stage_a:625-632` |
| 21 | `_apply_edits`(APPROVED_WITH_EDITS) | `stage_a:633-635` |
| 22 | ReviewRecord 생성(review_id, 시각) | `stage_a:636-641` |
| 23 | reviews.json 쓰기 | `stage_a:642` |
| 24 | REVIEW_DECIDED 감사 | `stage_a:643-647` |
| 25 | (B 래퍼) DATA_LOCK 잠금 사본 쓰기. 멱등 경로 포함 | `stage_b:366-373` |
| 26 | (D 래퍼) 메모 비우기(finally), DESIGN v≥3 원장 등록·재시도 | `stage_d:1808-1820` |

SP-15·SP-16 뒤에도 이 순서는 같아야 한다. 25·26은 `_after_review`로 옮겨 가지만 실행 시점(기록 뒤, 멱등 경로 포함)은 같다.

## 부록 C. 시험 이음매 (이름이 그 모듈 속성으로 남아야 한다)

| 이음매 | 바꿔 끼우는 시험 |
|---|---|
| `virtual_farm.run.make_client`, `virtual_farm.run.StageD` | 가상 시설 명령줄 시험 |
| `herb_ai.stage_d.surrogate.cholesky_jitter` | `tests/test_stage_d_model.py:280` |
| `herb_ai.stage_c.pipeline.analyze_condition`, `select_conditions` | `tests/test_stage_d.py:527`, `tests/test_stage_d_more.py:211-214` |
| `herb_ai.knowledge.search._get` | `tests/test_search_parse.py:77`(SP-07의 `_get_json`은 이것을 모듈 전역으로 부른다) |
| `herb_ai.knowledge.search.crossref_status` | `tests/test_stage_a_e2e.py:297` |
| `herb_ai.stage_d.ledger.Ledger.append` | `tests/test_stage_d_recheck_pipeline.py:49` |
| `virtual_farm.lab.VARIANT_DIR` | `tests/test_virtual_farm_variants.py:218` |
| `herb_ai.stage_d.pipeline.date` → SP-02 뒤 `herb_ai.core.clock.today` | `tests/test_stage_d_review_fixes_b.py:361-369·665` |
