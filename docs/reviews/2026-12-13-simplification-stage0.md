# 간결화 단계 0 기록: 골든 출력 비교 장치

- 날짜: 2026-12-13
- 기준 커밋: `3ab07a5`(간결화 계획을 더한 커밋). 제품 코드(herb_ai, virtual_farm, tools)는 `58d9997`과 같다.
- 근거: [간결화 계획](../decisions/simplification_plan.md)의 0장 원칙, 3.1(하지 않는 것), 4.1(골든 장치), 4.2(확인 절차), 4.3(이름 규칙과 기록), 6장 SP-00, 부록 C(시험 이음매).
- 범위: 단계 0(측정). 조각 SP-00(골든 장치 본체)과 SP-01(보조 기록기와 특성 시험). 조각마다 아래 표에 한 줄을 쓰고, 조각 아래에 짧은 절을 둔다(계획 4.3).
- 모의와 실제: **실제 Claude API 호출 없음.** 모두 모의 LLM, 모의 연구원(SIMULATED), 가상 재배 시설로 확인했다. 골든 실행과 전체 시험 중에는 키 환경 변수 두 개(`SMARTFARM_ANTHROPIC_API_KEY`, `ANTHROPIC_API_KEY`)를 지워 모의 모드로 돌렸다. 제품 코드가 그대로라 프롬프트·스키마 해시가 같으므로 실제 API 재검증(REAL_TESTED)은 필요 없다(계획 4.3).
- 보존 등급: 단계 0은 **시험만 바뀜**이다. `git diff -- herb_ai virtual_farm tools`가 비어 있다.

## 1. 조각 표

| 조각 | 내용 | 바뀐 파일 | 시험 수 | 확인 결과 | 보존 등급 | 남은 한계 |
|---|---|---|---|---|---|---|
| SP-00 골든 장치 본체 | 계수기 고정 시계, 자립 시나리오 5개(기본 4개와 `--all`의 edits), 동결 입력, manifest 기록·비교, `write`·`check` 명령, 시각 출처 시험(후보 TST-01·SDD-00·BAS-01). 기대값은 기준 제품 코드로 만들었다 | 새 파일만: `tests/golden/{__init__,__main__,clock,scenarios,manifest}.py`, `tests/golden/inputs/*.json`(10개), `tests/golden/expected/*.json`(5개), `tests/golden/constraints.txt`, `tests/golden/baseline_product.json`, `tests/test_golden_outputs.py`, `tests/test_clock_sources.py`. 문서: 계획 4.1·4.2·5.1·6장(SP-00·SP-06·SP-22)·9장 질문 1, `docs/STATUS.md`, 이 기록 | 전체 385개 통과, 4개 건너뜀(기준 375개 + 새 10개, 148.8초). 건너뛴 4개는 기존 실제 API 시험이다 | `check` 기본 4개 같음(종료 0). `check --all` 5개 같음(해시 시드 2). 경로 길이가 다른 두 폴더와 해시 시드 1·2의 `write --out`이 기대값과 바이트가 같다. 옛 개념 표현 0건. `inspect_code --strict` 경계 위반 0·순환 0·허용 목록 밖 위험 호출 0. 돌연변이 탐지는 2.3절 | 시험만 바뀜 | 검출 술어 경계(`>=`→`>`), 느슨해지는 납기 재검사, GC-MS 시료 비교 268·270·1584행은 골든이 잡지 못한다(예외 동등성으로 보완, 계획 4.2). 기대값은 OpenBLAS 실행 커널 SkylakeX 전용이다. 기본 시험 시간이 약 16초 는다 |
| SP-01a 보조 기록기 1~3 | 변조 행렬(`tamper`, 사례 966개), 검수지 변조 행렬(`sheets`, 행 838개), 명령줄 행렬(`cli`, 묶음 51개·행 75개)과 세 기록기의 `--check`·`--write` 명령(분석 갈래 MCH·BAS·TST의 원형에서 출발). 기대값 셋은 기준 제품 코드로 만들었다 | 새 파일: `tests/golden/{tamper,sheets,cli_matrix}.py`, `tests/golden/expected/{tamper,sheets,cli}.json`. 고친 파일: `tests/golden/{__init__,__main__,manifest}.py`, `tests/test_golden_outputs.py`. 문서: 계획 4.1·4.2·4.3·5.1·6장(SP-01·SP-15·SP-20·SP-21)·7.3, `docs/STATUS.md`, 이 기록 | 전체 386개 통과, 4개 건너뜀(SP-00 뒤 385개 + 새 1개 `test_golden_recorders_import`, 132.4초). 건너뛴 4개는 기존 실제 API 시험이다. 기록기 실행은 기본 시험 밖이다 | 커밋 직전(3.10): `check` 기본 4개 같음(종료 0), `cli --check`·`sheets --check` 같음, 옛 개념 표현 0건, `inspect_code --strict` 경계 위반 0·순환 0·허용 목록 밖 위험 호출 0. 기록기마다 두 번 이상 돌린 결과가 바이트 같다(해시 시드·작업 경로 길이·`COLUMNS`를 바꿔서). 검증 세 회차(막는 지적 2→1→0)의 돌연변이 탐지 요약은 3.9절, 자세히는 3.6~3.8절 | 시험만 바뀜 | 3.4절(변조 행렬은 예외 형 이름만, `verify_terminal`은 해시 조건만, JSONL 13파일 39사례는 관찰이 기준과 같음, 명령줄 행렬은 `--mode CLAUDE`·`import-measurements` 밖) |

## 2. SP-00 골든 장치 본체

### 2.1 만든 것

- 고정 시계(`tests/golden/clock.py`): 초 단위·마이크로초 단위 시각 함수가 공유 계수기 하나를 1초씩 진행한다. 기준 시각은 2026-01-01T00:00:00Z, `today()`는 2026-01-01이고, 계수기가 86,400에 닿으면 `GoldenClockError`로 실패한다. 대역 지점은 옛 9곳과 새 3곳(`core.clock.now_s`·`now_us`·`today`)의 합집합이다. 키 환경 변수 두 개를 지우고 `load_catalog`·`load_crop_profile`의 캐시를 비운다. `ticking_client`는 모의 클라이언트의 `structured` 호출마다 계수기를 한 칸 진행한다.
- 자립 시나리오(`tests/golden/scenarios.py`): b_only, c_only, d_finalize, d_stop_example, edits. `tests.test_*`와 `tests/fixtures`를 import하지 않고, 제품의 공개 API와 `fill_sheet`만 쓴다. `apply_review` 직전마다 `hook.on_sheet(kind, version, root)`를 부른다. 기대한 거부는 (예외 형, 문구)로 기록하고, 문구 안의 폴더 경로는 `<ROOT>`로 바꾼다.
- 기록과 비교(`tests/golden/manifest.py`), 명령(`tests/golden/__main__.py`): 종료 코드는 0 같음, 1 다름 또는 실행 실패, 2 인자 오류, 3 환경 버전·실행 커널 차이로 건너뜀(조각 확인에서는 실패로 본다), 4 `write` 거부다.
- 새 시험 10개: `test_golden_outputs_match`(기본 시나리오 4개), `test_golden_is_self_contained`, 시각 출처 시험 5개(`test_time_sources_only_in_allowlist`, `test_time_functions_imported_by_name`, `test_time_functions_not_captured_at_import`, `test_frozen_clock_patches_expected_sites`, `test_frozen_clock_matches_product_time_format`).

시나리오별 실측(`python -m tests.golden check --all`, 같은 기계, OpenBLAS 실행 커널 SkylakeX):

| 시나리오 | 파일 | 승인 기록 | 기대한 거부 | 계수기 | 시간 |
|---|---|---|---|---|---|
| b_only | 42 | 9 | 6 | 75 | 0.4초 |
| c_only | 72 | 15 | 2 | 119 | 2.3초 |
| d_finalize | 153 | 28 | 13 | 220 | 12.5초 |
| d_stop_example | 78 | 15 | 5 | 117 | 1.6초 |
| edits(`--all`) | 117 | 21 | 4 | 168 | 5.8초 |

기대값 manifest의 정보 필드(비교하지 않는다)에는 쓸 때의 HEAD(`3ab07a5`), 제품 코드가 기준과 같았는가(`matches_baseline: true`), CPU 이름과 BLAS 빌드 문자열이 남는다. 절대 경로, 사용자 이름, 키, 실제 현재 시각은 없다(날짜는 고정 날짜 2026-01-01뿐).

### 2.2 마무리 확인 (커밋 직전)

| 확인 | 결과 |
|---|---|
| `git diff -- herb_ai virtual_farm tools` | 비어 있음 |
| `python -m pytest -q`(키 환경 변수를 지우고) | 385개 통과, 4개 건너뜀, 148.8초 |
| `python -m tests.golden check` | 기본 4개 같음, 종료 0 |
| `PYTHONHASHSEED=2 python -m tests.golden check --all` | 5개 같음, 종료 0 |
| `write --all --out`을 짧은 폴더(`a/`, 해시 시드 1)와 긴 폴더(`bb_longer_folder_name_for_path_check/deeper/`, 해시 시드 2)에서 | 두 결과 모두 `tests/golden/expected`와 `diff -r` 차이 없음 |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |

### 2.3 검증 회차 요약

조각을 만든 뒤 반박 검증을 세 회차 받았다. 검증자는 회차마다 둘이다. 돌연변이는 모두 저장소 밖 사본에서 제품 코드를 바꿔 `check`(또는 해당 시험)를 돌린 것이다.

| 회차 | 검증자 통과 | 막는 지적 | minor | 주요 지적과 처리 | 돌연변이·탐침 결과 |
|---|---|---|---|---|---|
| 1 | 1/2 | 1 | 15 | 막는 지적: 화학형 문헌의 "0.1% 미만 문헌값 → 검출 한계 × 대체 계수" 갈래(`feasibility/assess.py:61-63`)가 골든에서 한 번도 돌지 않았다. b_only만 0.1% 미만 문헌값이 있는 변형(`inputs/chem_below_lod.json`)을 쓰게 했다. minor는 같은 회차에 반영했다(대표: import 시점에 시각 함수를 붙잡는 우회, 자립 시험의 subprocess·exec·시험 모듈 경로 문자열을 잡도록 시험을 넓혔다) | 검증자 돌연변이 21개 가운데 20개 탐지, 문헌 미검출 대체(d5)만 놓쳤다. 수정 뒤 21개 모두 탐지(종료 1), 원상 복구에서 종료 0. 돌연변이 종류: 직렬화 들여쓰기, 시각 호출 추가와 위치 이동, 키·감사 순서, 미검출 대체 6곳, 거부 문구 한 글자, status 키, provenance 시각 위치 3곳, 빈 폴더·숨은 파일. 추가 4개 가운데 대체 계수 × 10은 수정 뒤 탐지, 검출 술어 경계 `>=`→`>` 3곳은 탐지 못 함(남은 한계, SP-22 끝 조건에 반환값 비교를 넣었다) |
| 2 | 1/2 | 3 | 7 | 막는 지적 3건: (1) 고정 시계가 시각 함수를 통째로 바꿔 제품의 `isoformat` 형식이 골든에서 돌지 않는다 → 형식 계약 시험을 더했다. (2) 납기·GC-MS 시료 경로가 돌지 않는다 → d_finalize만 NEXT_ROUND v2의 D 입력에 경계값 납기 2026-12-08과 시료 상한 96(`inputs/d_budget.json`)을 덧씌웠다. (3) 골든 바이트가 OpenBLAS 실행 커널에 묶여 있다 → manifest 환경에 `blas_core`를 넣어 다르면 건너뛴다(종료 3). minor 7건: 시각 출처 우회 넓히기, status 직렬화를 단계 명령줄과 같게, `write --update-expected`의 환경 검사, `check --keep`의 비어 있지 않은 폴더는 종료 2, manifest 정리, 기록·STATUS 작성, 설계상 미검출(조치 불필요) | 수정 확인 돌연변이 11개 가운데 9개 탐지. 형식 4개(`_now_us` 밀리초, `utcnow` 시간대 제거, `llm.client.now` 분 단위, `date`를 `datetime`으로)는 형식 계약 시험이, 날짜·납기·시료 5개(941행 today +1일, 1576행 today +1일, status 남은 시료, 정지 규칙 납기 `>`→`>=`, 시료 `<`→`<=`)는 d_finalize가 잡았다. 1576행 today −1일과 납기 재검사 건너뛰기는 탐지 못 함(남은 한계). `OPENBLAS_CORETYPE=Haswell`로 `check --all`은 5개 건너뜀(종료 3) |
| 3 | 2/2 | 0 | 7 | 7건을 반영했다: 골든이 지키는 시료 비교는 527행뿐임을 계획 4.1·4.2·SP-06에 적기, 자립 시험에 os의 프로세스 실행 함수와 `pkgutil`·`zipimport`·`pty`·`posix`·`nt` 금지, 시각 출처 시험에 대역 지점 `date` 재import·`uuid.uuid1`·파일 시각 속성 더하기, 이전 기록의 "고친 문서" 칸 바로잡기, ruff 지적 정리(import 정렬 2건과 `datetime.UTC` 1건은 남김), CPU 이름 정보 필드 설명(조치 없음), `check`가 차이를 자를 때 남은 줄 수 표시와 오류 문구를 표준 오류로 | 시료 비교 `<`→`<=` 4곳 가운데 527행만 탐지(종료 1), 268·270·1584행은 같음(종료 0, 남은 한계로 문서화). 탐침 24개가 모두 기대대로였다. 잡혀야 할 20개(os 프로세스 함수·금지 모듈 10개, `date` 재import·붙잡기·`uuid1`·파일 시각 10개)는 실패로 잡혔고, 허용 패턴·범위 밖 4개는 통과했다 |

### 2.4 계획과 다른 점

계획 문서에 이미 반영한 것은 계획 4.1·6장 SP-00에도 적었다.

- 시나리오 함수는 None 대신 기대한 거부 목록을 돌려준다. 시나리오별 클래스 표 `STAGE_OF`와 `open_project`를 더했고, manifest의 끝 상태 관찰은 명령줄처럼 프로젝트를 새 객체로 다시 열어서 한다(메모리 상태에 기대지 않으려고).
- 고정 시계는 monkeypatch 대신 직접 바꿔 끼우고 되돌리는 컨텍스트 관리자다(명령줄에서도 쓰려고). 대역 지점이 없으면 속성을 새로 만들지 않고 건너뛴다. 이 방식이 SP-02 뒤에도 맞는지는 저장소 밖 사본으로 확인했다.
- 명령 인자를 더했다. `write`는 `--update-expected`나 `--out`이 있어야 쓰고(`--work`, `--force`), 제품 코드가 `baseline_product.json`과 다르거나 기존 기대값과 환경이 다르면 거부한다(종료 4). `check`에는 `--expected`를 두었고 `--scenario`는 여러 번 줄 수 있다.
- manifest에 정보를 더했다. `clock`에 시나리오 끝과 관찰 끝의 계수기 값, `files`에 프로젝트 `p/`와 원문 저장소 `c/`(해시 앞에 `sha256:`), 정보 필드 `product_code`, 환경의 OpenBLAS 실행 커널 `blas_core`(비교한다)다. `baseline_commit`과 `environment`는 비교에서 빼고 환경은 따로 비교한다.
- 동결 입력은 계획의 6종에 수정 경로 초안(`edits.json`), b_only 화학형 문헌 변형(`chem_below_lod.json`), d_finalize 납기·시료 상한 덧씌우기(`d_budget.json`)를 더해 10개다. 뒤의 둘은 검증 지적 반영이다.
- 거부 기록은 `StageError`만이 아니라 모든 예외를 받아 예외 형 이름을 남긴다. 고정 시계 오류와 시나리오 오류는 그대로 올리고, 기대 문구가 없거나 예외가 나지 않으면 `ScenarioError`로 멈춘다.
- 기준 시험의 거부 경로를 시나리오에 더했다. b_only: 근거 부족 판정의 강행 사유, DESIGN 승인 전 `export_config`, 검수 전 수확, 잠금 승인 전 분석. c_only: DESIGN v2 승인 전 `run_plan`. d_finalize: NEXT_ROUND 거부 4가지(확인 없는 CONTINUE, 자격 없는 FINALIZE, CONTINUE에 준 대상, 상한에서의 CONTINUE)와 끝 상태 거부(중단 보고, 재제안, 재잠금 정책).
- `hook.on_sheet`는 거부를 기대하는 반영 앞에서도 부른다(계획의 "apply_review 직전마다"). SP-01 검수지 변조 행렬은 종류·버전별 마지막 호출이 성공한 반영 직전이라는 점을 고려해 골라 써야 한다.
- 자립 시험이 금지하는 `importlib`을 쓰지 않으려고 pydantic_core 버전은 `pydantic.version`에서 읽는다.
- 시각 출처 시험은 계획의 (a)(b) 두 시험보다 넓은 5개다(import 시점 붙잡기, 대역 지점, 형식 계약을 더했다).
- 기본 시험 시간은 계획 추정 +약 12초가 아니라 실측 +약 16초다(d_finalize 하나가 11~12초). 계획 9장 질문 1에 적었다.
- 기록 파일 이름: 계획 4.3의 형식(`<날짜>-simplification-<단계>.md`)과 달리 작업 지시에 따라 이 파일 이름을 `2026-12-13-simplification-stage0.md`로 했다. 커밋 전에 쓴 초안 기록(`2026-12-13-simplification-0.md`)의 내용은 이 파일로 옮기고 초안은 저장소에서 뺐다.

### 2.5 남은 한계 (골든이 잡지 못하는 것)

- **검출 술어 경계.** `conc >= lod`를 `conc > lod`로 바꾸는 돌연변이 3곳(B `analysis.py:165`, `core.composition.is_detected`, C `_plant_conc`)은 잡지 못한다. 가상 시설은 검출 한계 미만을 None으로 내므로 골든 시나리오에 경계 행이 없다. SP-22는 예외 동등성 확인에서 경계 입력의 반환값을 비교한다(계획 4.2, 6장 SP-22).
- **GC-MS 시료 비교 가운데 `stop_rule.py:527` 밖의 것.** 예산 계산의 268·270행은 4차수에서 남은 차수가 이미 0이라 바이트가 같고, `_deadline_problem`의 1584행에는 닿지 않는다. 이 경로를 옮기는 조각은 "잔여 시료 = 필요량" 경계 입력을 넣는다(계획 4.2, SP-06).
- **`_deadline_problem`의 거부 경로.** 고정 날짜가 하나라 제안과 승인이 같은 날 평가되고, 정지 규칙 선택 검사가 먼저 거부한다. 그래서 1576행 today −1일(느슨해지는 쪽)과 납기 재검사 건너뛰기는 잡히지 않는다. 엄격해지는 쪽(+1일)은 경계값 때문에 잡힌다.
- **형식 계약의 범위.** 숫자 자리 모양만 본다. 값에 따라서만 모양이 달라지는 변화(예: 마이크로초가 0일 때만 자리가 빠지는 기본 `isoformat`)는 잡지 못한다.
- **시각 출처 시험과 자립 시험의 범위.** 이름을 문자열로 찾는 `getattr` 우회, 시각 원천을 변수에 담은 뒤 부르는 것, 다른 모듈 속성을 거친 붙잡기(`_D = cli.pipeline.date`, `shutil.os.system`), 문자열을 조합한 경로로 다른 파일을 읽는 것은 잡지 못한다. 시각이 새면 골든 바이트 비교가 실패한다.
- **실행 커널.** 기대값은 SkylakeX(AVX-512) 커널로 만들었다. AVX2만 있는 기계(Haswell·Zen 커널)에서는 마지막 비트가 달라 골든 비교를 건너뛴다(조각 확인에서는 실패로 본다). 그런 기계에서 조각을 확인해야 하면 그 커널용 기대값을 따로 만들지 사용자에게 묻는다.
- 명령줄 전용 출력과 모의 규칙 임계의 미세 변경은 골든 범위 밖이다. 명령줄 출력은 SP-01 명령줄 행렬이 맡는다.

### 2.6 확인에 쓴 저장소 밖 작업 폴더

`/tmp/claude-0/s/016891544534/scratchpad/simplify/run/` 아래 `sp00/`(구현), `sp00-v1/`·`sp00-v2/`(검증), `sp00-fix/`·`sp00-fix2/`·`sp00-minor/`(지적 반영과 돌연변이 결과 `mut_results.json`·`results_mutants.json`·`results_probes.json`), `SP-00-final/`(마무리 확인 로그와 점검 보고서). 임시 폴더라 지워질 수 있으므로 결론은 이 기록에 옮겼다.

## 3. SP-01a 보조 기록기: 변조 행렬, 검수지 변조 행렬, 명령줄 행렬

SP-01의 첫 묶음(계획 4.1 보조 기록기 1~3)이다. LLM 계약·특성, H10 특성, 이음매, 해석 지도는 SP-01의 다음 묶음(SP-01b, 커밋을 따로 둔다. 계획 6장 SP-01)이 맡는다. 조각 표에는 SP-01a 줄을 두었고(검증 2회차 지적), SP-01의 다음 묶음은 마칠 때 줄을 더한다. `docs/STATUS.md`에도 SP-01a 줄을 썼다.

이 절의 수치는 검증 3회차 반영 뒤의 것이다(검수지 행 838개, 명령줄 묶음 51개·행 75개). 3.6·3.7절은 그 회차 반영 당시의 수치(3.6: 767행, 47개·69행. 3.7: 804행, 51개·75행)를 그대로 남긴다.

### 3.1 만든 것

- `tests/golden/tamper.py`(변조 행렬, `run_tamper(root, *, quick, shard)`): d_finalize·c_only 끝 상태에서 검수지(`p/reviews/`)를 뺀 파일(원문 저장소 `c/` 포함)마다 사본을 만들어 바꾼다. JSON 6방식(끝 5바이트 자르기, 삭제, 첫·끝 최상위 키 삭제, dict↔list, 원형의 `_tamper` 키), JSONL 4방식(중간 줄 손상, 한 줄의 `event` 키 삭제, 끝 줄 자르기, 삭제. 삭제는 검증 지적으로 더했다), CSV 2방식(`x` 줄 덧붙이기, 삭제). 사례마다 새 고정 시계 안에서 프로젝트를 새로 열어 17개 (종류, 버전)과 끝 상태의 작기 단위 승인(이상 사건·잠금 11건)마다 [`approved`, `review_owner(...).approved(...)`], 작기 0~7 잠금 버전, status 문자열 해시, D는 `verify_terminal`·`ledger_verify` 문자열 해시·`_invalid_chain()`·`_later_activity(1)`, 관찰이 파일을 바꿨는가를 모은다. 기준 관찰과 다른 값만 남긴다. 잡히지 않은 예외는 `EXC:<형>`.
- `tests/golden/sheets.py`(검수지 변조 행렬, `run_sheet_matrix(tmp)`): d_finalize를 돌리며 `hook.on_sheet`로 대상 17개의 "처음 승인 기록 직전의 마지막 호출" 사본을 잡는다(`SheetCapture`). 대상마다 변조 행 49개(변조 없음 1, 단일 29, 겹친 조합 19)와 특별 행 5개(없는 작기의 OPERATION_EVENT 9999, 검수지 없는 DATA_LOCK 99, d_finalize 끝 상태에서 NEXT_ROUND v2·v4와 DESIGN v3 재반영), 모두 838행(처음 580행에서 검증 1회차 지적으로 단일 6개·조합 5개를, 2회차 지적으로 단일 2개와 끝 상태 특별 행 3개를, 3회차 지적으로 조합 2개를 더했다, 3.6~3.8). 행마다 (대상, 변조, 결과(`OK` 또는 예외 형), 문구, 반영 뒤 바뀐 파일 해시).
- `tests/golden/cli_matrix.py`(명령줄 행렬, `run_cli_matrix(tmp)`): A·B·C·D 명령줄과 `virtual_farm.run`의 `main(argv)`를 이 프로세스 안에서 부르고 `SystemExit`을 잡는다. 묶음 51개, 행 75개(처음 39개·53개에서 검증 1회차 지적으로 47개·69개, 2회차 지적으로 51개·75개, 3.6·3.7). 행마다 종료 코드, 표준 출력·표준 오류 전체(작업 폴더는 `<ROOT>`, 저장소 루트는 `<REPO>`로 치환), 트레이스백 예외 형과 문구, 프로젝트 폴더가 새로 생겼는가, 작업 폴더 차이. 상태는 b_only·c_only·d_finalize 끝 상태와 d_finalize의 검수 반영 직전 사본 4개(DESIGN v3, NEXT_ROUND v2, INTERPRETATION v2, NEXT_ROUND v3)다. `COLUMNS`를 100으로 고정하고 행마다 경고 필터를 새로 시작한다.
- `tests/golden/__main__.py`: `tamper|sheets|cli (--check | --write) [--out 파일] [--work 폴더] [--force]`, tamper는 `--quick`, `--shard K/N`, `--merge 조각…`. `--write`는 `write`와 같은 제품 코드·환경 거부(종료 4)를 한다. 차이는 행 이름(sheets·cli)이나 기준 관찰을 덮은 전체 값(tamper)으로 보인다.
- `tests/golden/manifest.py`: 보조 기록기 공통 도우미(`exc_label`, `scrub`, `assert_no_root`, `build_end_state`, `tree_digest`, `tree_changes`, `recorder_header`, `diff_values`, `compare_recorder`)를 더했다. 시나리오 manifest 쪽 함수는 바꾸지 않았다(골든 `check --all` 5개 같음).
- 기대값 `tests/golden/expected/{tamper,sheets,cli}.json`(679KB, 138KB, 65KB). 모두 기준 제품 코드(`matches_baseline: true`)로 만들었다. tamper는 전체 모드 조각 4개를 합친 것이다.
- 시험: `tests/test_golden_outputs.py::test_golden_recorders_import`(가벼운 시험 1개. 기록기 import, 기대값 머리, 변조 방식 적용, 빠른 모드·조각 부분집합, 조각 합치기, 검수지 행 조합, 명령줄 행 정의). 기록기 실행은 기본 pytest에 넣지 않았다. 자립 시험의 필수 파일 목록에 새 모듈 셋을 더했다.

### 3.2 확인 결과

| 확인 | 결과 |
|---|---|
| `git diff -- herb_ai virtual_farm tools` | 비어 있음 |
| `python -m pytest -q`(키 환경 변수를 지우고) | 386개 통과, 4개 건너뜀(실제 API 시험), 148.2초(변조 행렬을 함께 돌리는 중) |
| tamper 전체 | 1회차: `--write --shard K/4 --out`(해시 시드 11~14) 4개 함께 549~568초 → `--write --merge`로 기대값. 사례 950개(d_finalize 647, c_only 303), 해당 없음 14, 기준과 달라진 사례 616, 같은 사례 320, 열기 실패 0. 검증 지적 반영 뒤(JSONL 삭제 16사례 추가): `--write --shard K/4 --out`(해시 시드 50~53) 4개 함께 493~553초 → `--write --merge`. 사례 966개(d_finalize 658, c_only 308), 해당 없음 14, 달라진 사례 619, 같은 사례 333. 앞의 950사례는 1회차 기대값과 값이 모두 같다(조각 배정이 바뀐 독립 실행). 전체 모드 재확인은 3.6 |
| tamper 빠른 모드 1·2회 | 조각 4개 `--write --quick --out`을 두 번(해시 시드 0~3, 5~8, 작업 폴더 경로 길이 다름) 돌린 결과가 서로, 그리고 기대값의 빠른 모드 부분집합과 바이트가 같다. `--check --quick --shard K/4`(해시 시드 21~24) 4개 모두 같음(184~235초). `--check --quick` 한 프로세스(해시 시드 31, 긴 경로) 같음(730.8초) |
| sheets | 1회차(580행): `--write --out` 두 번(해시 시드 1·2, 경로 길이 다름) 바이트 같음, `--check` 두 번 같음(약 32초). 검증 1회차 반영 뒤(767행): `--write --out`(해시 시드 2)과 기대값 `--write`(해시 시드 4, 다른 작업 폴더)가 바이트 같음, 앞의 580행은 값이 그대로다. 결과: OK 69행, StageError 698행(약 40초). 검증 2회차 반영 뒤(804행): 앞의 767행과 사본 해시 17개는 값이 그대로다. 결과: OK 84행, StageError 720행(약 37초). 결정성과 돌연변이 탐지는 3.7. 검증 3회차 반영 뒤(838행): 앞의 804행과 사본 해시 18개는 값이 그대로다. 결과: OK 84행, StageError 754행(약 37초). 3.8 |
| cli | 1회차(53행): `--write --out` 두 번(해시 시드 1·2, 경로 길이 다름, 두 번째는 환경 `COLUMNS=37`) 바이트 같음, `--check` 두 번 같음(약 14초). 검증 1회차 반영 뒤(69행): 앞의 53행은 값이 그대로다. 결정성 확인은 3.6. 검증 2회차 반영 뒤(75행): 앞의 69행과 상태 해시 7개는 값이 그대로다(약 13초). 결정성과 돌연변이 탐지는 3.7 |
| 탐지 탐침(저장소 밖 사본) | sheets: 거부 문구 한 글자(34줄 다름), decision·reviewer 검사 순서 바꾸기(조합 행 17줄 다름). cli: `--run` 거부 문구(1줄 다름). tamper: `_approved_db`의 감사 조회 `e["event"]` → `e.get("event")`(전체 조각 11/20에서 다름, 같은 사본의 골든 `check` d_finalize·c_only는 같음 = 골든이 잡지 못하는 변화를 잡는다) |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |

### 3.3 계획과 다른 점

- tamper: status와 `ledger_verify`는 문자열 전체가 아니라 그 sha256을 남긴다(기대값 크기. 기준 관찰의 두 해시는 골든 manifest의 문자열 해시와 같음을 확인했다). 관찰에 끝 상태의 작기 단위 승인 11건과 "관찰이 파일을 바꿨는가"를 더했다. `approved`와 `review_owner(...).approved(...)`는 한 쌍으로 남기고, 소유 범위가 프로젝트 자신이면 같은 호출이라 첫 값을 다시 쓴다(바이트가 같음을 확인). 원문 저장소 `c/`도 변조한다. 빠른 모드는 파일 형식마다 "문법 손상"과 "원형 방식"이다(JSON 끝 5바이트·`_tamper` 키, JSONL 중간 줄·끝 줄, CSV `x` 줄).
- tamper 병렬: 이 패키지 안에서 프로세스를 만들지 않는다(자립 시험이 `multiprocessing`·`subprocess`를 막는다, E-23). 대신 `--shard K/N`을 셸에서 따로 띄우고, 전체 기대값은 `--merge`로 합친다(합친 결과는 한 번에 돈 결과와 같은 꼴이고, 빠진 조각·다른 머리·다른 기준 관찰은 거부한다). 전체 모드를 한 프로세스로 돌리는 실행은 약 35~40분으로 추정해 시작했지만 도중에 멈췄고, 기대값은 전체 모드를 조각 4개로 나눠 돌린 결과를 합쳐 만들었다.
- 커밋: 계획은 SP-01을 커밋 하나로 두었지만, 보조 기록기 1~3(SP-01a, 이 커밋)과 4.1-4~7(SP-01b)의 커밋 둘로 나눴다. 기대값 기준은 두 커밋 모두 제품 코드 = 58d9997이다(계획 4.1 갱신 규칙·4.3·5.1 표·6장 SP-01에 반영).
- sheets: 대상은 계획의 15개에 이상 사건·잠금의 작기 범위 갈래(OPERATION_EVENT v301, DATA_LOCK v2)를 더해 17개다(프로젝트 객체와 작기 범위 객체의 검사 사슬이 다르다, 부록 B 17번). 변조 행에 세 개(값이 빈 문자열, 사유 있는 REJECTED, flag_acks 비목록)를 더했고, 검증 지적으로 여섯 개(meta_target 형 오류, APPROVED_WITH_EDITS 요건 둘, 수정 항목 검사 안의 순서 셋)와 조합 다섯 개를 더 넣었다(3.6). 검증 3회차 지적으로 조합 두 개(D NEXT_ROUND 갈래 안의 meta_option 없음 ↔ CONTINUE 전용 수정, 5→13)를 더했다(3.8). 수정 키가 둘 이상인 종류(EVIDENCE_TABLE, DATA_LOCK, NEXT_ROUND)는 둘째 수정 키(`EDIT_KEY2`)도 쓴다. "목록 아닌 행"은 원소가 dict가 아닌 행(`["x"]`)으로 읽었다. 값이 참인 수정 행은 결정을 APPROVED_WITH_EDITS로 바꾼다(그러지 않으면 모두 12번 "수정 내용이 있으면 decision은 APPROVED_WITH_EDITS다"에서 멈춰 종류별 수정 항목 검사에 닿지 않는다).
- cli: 계획의 행에 몇 행을 더했다. C status, D `review-apply`의 `--version` 없음, `d-template` 연속(크롭 없음, 만들기, 초안 있음 거부, `--overwrite`), D 끝 상태의 재잠금(복구 불가 미리보기), 미등록 설계의 `ledger-verify`("주의:"), 가상 시설 `--fault` 두 꼴과 `--truth-variant NOPE`. 검증 지적으로 양식 명령의 `--crop` 없음·`--crop NOPE`(A·B·C는 트레이스백, D는 종료 1), A `submit-form`의 없는 파일, C `propose`의 `--file` 없음, C `export-config`의 `--run` 없음, C 복구 판정의 조건별 행(3.6)을 더했다. 가상 시설 명령에는 `--kind` 인자가 없어서 "잘못된 --kind" 행(`V:bad_kind`)은 argparse의 알 수 없는 인자 경로(`unrecognized arguments: --kind BOGUS`, 종료 2)를 기록한다. C 복구 경로는 NEXT_ROUND v2 승인 직전 사본에서 해석 유효(거부) → D 재잠금(`--reason` 없음 거부, 미리보기와 새 잠금) → 새 잠금 승인 → 해석 무효(복구 허용) → 근거 표(해석 승인 전 거부) → 다시 만든 해석 v1 승인 → 근거 표 복구(허용, 근거 표 v2 검수지를 다시 만든다)를 차례로 돈다. 진실 변형 트레이스백(계획 7.3)은 정답 변형 V1로 시작한 상태 파일을 둔 b_only 사본에서 재현했다. 검증 2회차 지적으로 INTERPRETATION v2 승인 직전 사본(`d_pre_interpretation2`)과 D 재잠금 미리보기 "없음" 꼴 묶음(`D:relock_no_downstream`), 빈 폴더의 원형 행 셋(A `chemotype --mode MOCK`, B `lock-data`, B `review-apply --kind DESIGN`. 묶음마다 하나씩이라 셋 모두 프로젝트 폴더 생성을 기록한다)을 더했다(3.7).
- sheets(검증 2회차): 변조 행 `meta_option_missing`(meta_option 삭제, 결정 유지)과 `edits_valid`(사유 있는 수정 행, APPROVED_WITH_EDITS, 검수지 사유)를 더했다. NEXT_ROUND가 아닌 대상에서 `meta_option_missing`은 변조 없음과 같은 결과다(15행). 특별 행의 출발 사본에 d_finalize 끝 상태(`end`)를 더해 같은 검수지의 재반영 셋을 돌린다. 결과의 `snapshots`에 `end` 해시가 더해졌다.
- 시간: 계획 추정(빠른 6분·전체 25분, 검수지 5~10분, 명령줄 30초)과 실측이 달라 계획 4.1·4.2에 실측(빠른 4분·전체 10분, 둘 다 프로세스 4개, 검수지 30초(검증 지적 반영 뒤 40초), 명령줄 15초)을 적었다.

### 3.4 남은 한계

- 변조 행렬의 관찰은 형 이름만 남기므로 같은 형의 예외 문구가 바뀌는 것은 잡지 못한다(검수지 변조 행렬과 명령줄 행렬은 문구까지 본다).
- **변조 행렬은 `verify_terminal`(`_terminal_current`)의 해시 조건만 지킨다.** 변조 방식이 문법·구조 손상뿐이라 해시 대조가 먼저 거짓을 내서 보조 조건 넷(승인 ID 대조 `cur.review_id != review_id`, meta_option 대조, FINALIZE의 finalist·meta_target 대조, D_STOP_SAVED의 decision 거름)은 가려진다. 검증자 돌연변이로 확인된 사실이다: 해시 대조 삭제(f_hash)는 빠른 모드 조각 3/4에서 다름 2줄로 잡혔고, finalist 대조 끄기(f_final)와 승인 ID·meta_option 대조와 decision 거름 삭제(f_sem)는 전체 모드 `tamper --check --shard K/4` 4개 모두 같음이었다. 골든 시나리오도 끝 상태에서 참만 보므로 잡지 못한다. SP-20(`_load_anchored(name, event, match=…)`가 decision 거름을 옮긴다)의 확인 절차에 옛 함수와 새 함수의 직접 탐침을 넣었다(계획 6장 SP-20).
- 검수지 변조 행렬은 d_finalize의 검수지만 쓴다. 수정안 채택 성공 경로(APPROVED_WITH_EDITS 통과)는 골든 `edits` 시나리오가 지킨다.
- 명령줄 행렬은 `--mode CLAUDE`(키 없음의 LLMFailure 트레이스백)와 실제 측정 자료 가져오기(`import-measurements`)를 돌리지 않는다.
- C 명령줄 복구 판정의 `not st._ever_approved(...)` 조건은 빼도 잡히지 않는다(3.6 돌연변이 d5). 제품 경로로는 D 입력이 생기려면 해석 v1과 근거 표 v2 승인이 먼저 있어야 하므로(`stage_d/pipeline.py` `next_round`의 `_require`) D 프로젝트에서 이 조건만 참인 상태는 손으로 파일을 고쳐야 생긴다. 이 조건을 뒤집는 변화(d2)는 잡힌다.
- 변조 행렬에서 측정 기록(`readings.jsonl` 11개: d_finalize의 `p/c/run1~2`·`p/d/run3~7`·`p/readings.jsonl`, c_only의 `p/c/run1~2`·`p/readings.jsonl`)과 `provenance.jsonl` 2개, 모두 **13파일 × 3방식(중간 줄 손상, 끝 줄 자르기, 삭제) = 39사례**는 관찰값이 기준과 같다(승인 해시·status·원장 점검이 이 파일을 보지 않는다. 넷째 방식 `event` 키 삭제는 이 파일에 `event` 키가 없어 해당 없음이다). 그래서 이 파일을 다루는 코드가 바뀌어도 변조 행렬은 잡지 못하고, 이 파일의 변화는 골든 바이트 비교(산출 파일의 sha256)만 지킨다. (1회차 기록은 삭제 13사례만 같다고 적었는데 틀렸다. 검증 2회차 지적으로 바로잡았다.)
- 검수지 변조 행렬의 조합은 부록 B의 인접 쌍만 덮는다(3.6). 검사 순서를 바꾸는 변화는 원래 순서에서 이웃한 어떤 두 검사의 상대 순서를 반드시 바꾸므로, 두 오류가 함께 있을 수 있는 인접 쌍이 모두 덮이면 순서 변화는 잡힌다고 보았다. 다만 종류마다 있는 검사가 달라서(9번은 SCREENING·EVIDENCE_TABLE만, 17번의 수정 항목 검사는 C DESIGN v2·B DATA_LOCK·D NEXT_ROUND만) 그 쌍은 해당 종류의 대상에서만 잡힌다. 9번이 없는 종류에서는 8번과 11번이 이웃이라 그 쌍도 따로 넣었다. 예외를 내지 않는 5번(빈 reason 정리)은 그 값을 읽는 11번(`rejected_with_reason+reason_blank`)과 13번(`edits_valid+reason_blank`, 3.8)과의 순서를 조합으로 덮는다.
- D `_check_sheet`(17번) NEXT_ROUND 갈래 안의 인접 쌍 가운데 덮는 것은 작기 시작 ↔ 종료 산출물(끝 상태 NEXT_ROUND v2 재반영, 3.7 표 5의 h_started_nr), 허용 키 → 목록 → 사유(3.6 표 3), meta_option 없음 ↔ CONTINUE 전용 수정(`meta_option_missing+edits_valid`, 3.8)이다. 종료 산출물 ↔ 수정 키 검사, 사유 없는 수정 행 ↔ meta_option 없음, CONTINUE 전용 수정 ↔ 선택지 검사(`check_choice`) ↔ 납기 검사의 쌍은 두 오류를 함께 담은 행이 없어 순서 바꾸기를 잡지 못한다. 이 갈래를 고치는 SP-15는 검사 시점을 지금 자리에 둔다(계획 6장 SP-15).

### 3.5 확인에 쓴 저장소 밖 작업 폴더

`/tmp/claude-0/s/016891544534/scratchpad/simplify/run/sp01a/`: `out/`(두 번 돈 결과 `sheets_1·2.json`, `cli_1·2.json`, 빠른 모드 조각 `tq_*`·`tq2_*`, 전체 조각 `tf_*`, 확인 로그 `qc1_*`·`qc2.log`, 전체 시험 `pytest_full.log`), `mut/`(탐지 탐침 사본), `report.md`·`report.json`(점검 보고서).

검증 2회차 지적 반영(3.7)은 `/tmp/claude-0/s/016891544534/scratchpad/simplify/run/sp01a-fix2/`: `old_expected/`(반영 전 기대값 셋과 기록기 소스), `out/`(결정성 확인 `cli_a.json`·`sheets_a.json`), `a_considerably_longer_working_directory_for_determinism/`(기대값을 쓴 작업 폴더), `m/`(돌연변이 사본을 만드는 `mutate.py`, 실행 스크립트 `rec.sh`, 사본 `copies/`, 결과 로그 `logs/`), `final/`(마무리 확인 로그).

검증 1회차 지적 반영(3.6)은 `/tmp/claude-0/s/016891544534/scratchpad/simplify/run/sp01a-fix/`: `old_expected/`(반영 전 기대값 셋), `out/`(결정성 확인 `cli_1·2.json`·`sheets_1.json`), `tf/`(전체 변조 행렬 조각 `tf_0~3.json`), `a_much_longer_working_directory_path_for_full_tamper_recheck/tc/`(전체 모드 재확인 로그 `tc_0~3.log`), `mutate.py`·`rec.sh`·`copies/`·`m/`(돌연변이 사본과 결과 로그), `probe_reject.py`(D 종료 뒤 해석 거부 탐침), `final/`(마무리 확인 로그). 임시 폴더라 결론은 이 기록에 옮겼다.

검증 3회차 지적 반영(3.8)은 `/tmp/claude-0/s/016891544534/scratchpad/simplify/run/sp01a-fix3/`: `old_expected/`(반영 전 `sheets.json`·`sheets.py`), `out/`(결정성 확인 `sheets_b.json`과 로그), `m/`(돌연변이 사본을 만드는 `mutate.py`, 사본 `h2/`·`m513/`, 결과 `h2_sheets.*`·`m513_sheets.*`), `final/`(마무리 확인 로그).

커밋 직전 마무리 확인(3.10)은 `/tmp/claude-0/s/016891544534/scratchpad/simplify/run/SP-01a-final/`: 전체 시험 `pytest.log`, 골든 `golden_check.log`, 명령줄·검수지 행렬 `cli_check.log`·`sheets_check.log`(작업 폴더 `wc/`·`ws/`), 옛 개념 `concept.log`, 점검 보고서 `report.md`·`report.json`.

### 3.6 검증 지적 반영 (SP-01a 검증 1회차)

검증자 지적 12건(major 2, minor 10)을 반영했다. 다만 "원형 명령줄 행 일부가 빠졌다"는 지적은 1회차 반영에서 다 고치지 못했다. 원형 `BAS/cli_matrix.py`의 빈 폴더 행 셋(A `chemotype --mode MOCK`, B `lock-data`, B `review-apply --kind DESIGN`)이 빠진 채 설명도 없었다. 이 셋은 검증 2회차 지적으로 더했다(3.7). 이 절의 수치(검수지 767행, 명령줄 47개·69행)는 1회차 반영 당시의 것이다. 제품 코드는 그대로이고(`git diff -- herb_ai virtual_farm tools` 비어 있음) 기대값 셋은 지금(= 기준) 제품 코드로 다시 만들었다. 반영 전 기대값의 행·사례는 모두 값이 그대로다(앞 3.2).

| 지적 | 처리 |
|---|---|
| major: 명령줄 행렬이 C 복구 판정(`herb_ai/stage_c/cli.py:64-66`) 조건 넷 가운데 `_later_activity(1)`와 `a.command not in recover`를 빼는 변화를 잡지 못한다 | 묶음 `C:recovery_rejected_after_d`(d_end: C 해석 v1 거부 반영 → `analyze`·`update-evidence`·`propose` 거부 → D `status`)와 `C:propose_on_d`(d_pre_next_round2: D 활동 없는 D 프로젝트의 `propose`)를 더했다. 아래 표 1 |
| major: 검수지 변조 행렬의 조합이 부록 B 인접 쌍을 다 덮지 않고 13번은 어디서도 돌지 않는다 | 단일 행 6개(`meta_target_not_string`, `awe_no_edits`, `awe_no_reason`, `edits_unknown_key_not_list`, `edits_second_key_no_reason`, `edits_reason_then_not_list`)와 조합 5개를 더했다. 인접 쌍을 표로 확인하고 쌍마다 그 두 검사를 바꾼 돌연변이로 잡히는지 보았다. 아래 표 2·3 |
| minor: 계획 4.1의 빠른 모드 설명 | "파일 형식마다 문법 손상과 원형 방식(JSON 끝 5바이트·`_tamper` 키, JSONL 중간 줄·끝 줄, CSV `x` 줄)"으로 고쳤다 |
| minor: D 종료 뒤 C 해석 v1 거부가 받아들여지는 제품 결함 후보 | 계획 7.3에 적었다(간결화에서는 고치지 않는다). 직접 탐침으로 확인했다: 거부 반영 종료 0, 뒤에 `_invalid_chain()` 9건(INTERPRETATION v1부터 NEXT_ROUND v4), `verify_terminal`이 `{'d/handoff_e.json': False}`. 새 명령줄 행이 지금 동작을 고정한다 |
| minor: 계획 4.1-1 관찰 문구와 6장 SP-01 함수 꼴 | "status·ledger_verify 문자열의 sha256(차이가 나면 골든 `check --keep`으로 전체 문자열을 본다)"으로, 6장 꼴은 실제 꼴(결과 dict, `shard`, `progress`)로 고쳤다 |
| minor: 전체 모드 결정성은 빠른 모드로만 두 번 확인했다 | 전체 모드를 두 번 더 돌렸다: 기대값 재생성(조각 배정이 바뀐 독립 실행, 앞 950사례가 1회차와 같음)과 `tamper --check --shard K/4` 4개(해시 시드 70~73, 긴 작업 경로). 아래 표 4 |
| minor: 원형 명령줄 행 일부가 빠졌다 | A·B·C 양식 명령의 `--crop` 없음·`--crop NOPE`(트레이스백), D `d-template --crop NOPE`(C 끝 상태에서, 종료 1), A `submit-form`의 없는 파일(트레이스백), C `propose`의 `--file` 없음, C `export-config`의 `--run` 없음, D 프로젝트의 C `propose`(d_end와 d_pre_next_round2)를 더했다. 트레이스백 문구의 저장소 절대 경로는 `<REPO>`로 바꾼다(작업 폴더 `<ROOT>`를 먼저 바꾼다) |
| minor: meta_target 오류와 `set_candidate_value` 키를 변조하지 않는다 | `meta_target_not_string`(값 123)과 둘째 수정 키 행(`EDIT_KEY2`: EVIDENCE_TABLE `duplicates`, DATA_LOCK `compound_mappings`, NEXT_ROUND `set_candidate_value`)을 더했다 |
| minor: 시험 소스의 보이지 않는 U+FEFF | `"\ufeffa,b\n1,2\n"`처럼 이스케이프로 고쳤다 |
| minor: `V:bad_kind`가 알 수 없는 인자 경로임이 기록에 없다 | 3.3과 계획 4.1-3에 적었다 |
| minor: 계획의 시험 수(385)와 시험 docstring의 시간 | 계획 4.1에 "SP-01a 뒤 386개"를 더했고, docstring을 "변조 행렬 약 10분(프로세스 4개)·한 프로세스 약 40분, 검수지 약 40초, 명령줄 약 20초"로 고쳤다 |
| minor: JSONL 파일 삭제가 없다 | JSONL에도 삭제를 더했다(사례 16개 증가, 966개). 13사례는 관찰이 기준과 같다(3.4) |

**표 1. C 복구 판정 조건마다 그 조건만 거부를 결정하는 행과 돌연변이**(저장소 밖 사본, `cli --check`, 대조 사본은 같음 행 69개)

| 조건 | 그 조건만 참인 행 | 돌연변이 | 결과 |
|---|---|---|---|
| `a.command not in recover` | `C:propose_on_d`(D 활동 없음, 해석·근거 표 유효) | d3: 조건 빼기 | 다름 3줄(종료 2 → 트레이스백 `KeyError: 'propose'`) |
| `st._later_activity(1)` | `C:recovery_rejected_after_d`의 `analyze`·`update-evidence`(해석 거부 뒤: 승인 무효, 승인 기록 있음) | d: 조건 빼기 | 다름 2줄(거부 문구가 "D 활동 [...]이 있어 …"로) |
| `st.approved(...)` | `C:recovery` 첫 행(해석 유효) | d4: 조건 빼기 | 다름 17줄(분석을 다시 만든다) |
| `not st._ever_approved(...)` | 없음(제품 경로로 닿지 않음, 3.4) | d5: 조건 빼기 / d2: 뒤집기 | d5 같음, d2 다름 9줄 |

**표 2. 부록 B 3~17번 인접 쌍과 덮는 조합**(번호는 부록 B. 5번 빈 reason 정리와 10번 has_edits 계산은 예외를 내지 않으므로 그 값을 쓰는 검사와의 순서만 본다. 돌연변이는 `herb_ai/stage_a/pipeline.py`에서 두 검사 블록을 바꾼 사본이고 결과는 `sheets --check`)

| 쌍 | 덮는 조합 | 돌연변이 | 결과 |
|---|---|---|---|
| 3↔4 | `decision_missing+reviewer_blank` | p34 | 다름 17줄 |
| 4↔6 | `reviewer_blank+kind_mismatch` | p46 | 다름 17줄 |
| 6↔7 | `version_mismatch+artifact_hash_changed` | p67 | 다름 17줄 |
| 7↔8 | `artifact_hash_changed+edits_not_dict` | p78 | 다름 17줄 |
| 8↔9 | 함께 있을 수 없다(edits가 dict가 아니면 9번 키 검사가 없다) | - | - |
| 8↔11(9번이 없는 종류) | `edits_not_dict+rejected_no_reason` | p8_11: 11번을 8번 앞으로 | 다름 20줄 |
| 9↔11(SCREENING·EVIDENCE_TABLE) | `edits_row_no_reason+rejected_no_reason` | p9_11: 11번을 9번 앞으로 | 다름 3줄 |
| 5→11 | `rejected_with_reason+reason_blank`(새 조합) | p5_11: 5번을 11번 뒤로 | 다름 68줄(빈 사유 거부가 통과한다) |
| 11↔12 | `edits_with_approved+rejected_no_reason`(새 조합), `edits_row_no_reason+rejected_no_reason` | p11_12 | 다름 31줄 |
| 12↔13 | 함께 있을 수 없다(12번은 결정이 APPROVED_WITH_EDITS가 아닐 때, 13번은 그것일 때만 난다) | - | - |
| 13↔14 | `awe_no_edits+override_not_bool`(새 조합) | p13_14 | 다름 17줄 |
| 14↔15 | `override_not_bool+cultivar_decision_wrong`(새 조합) | c5(검증자 사본과 같은 변화) | 다름 16줄(반영 전 같음) |
| 15↔16 | `cultivar_decision_wrong+meta_field_error` | p15_16 | 다름 16줄 |
| 16↔17 | `edits_row_no_reason+meta_field_error`(새 조합. C DESIGN v2·D DESIGN v3·B DATA_LOCK 등에서 17번이 거부) | c7 | 다름 15줄(새 조합 8줄 포함) |
| 5→13(검증 3회차에 더함, 3.8) | `edits_valid+reason_blank` | m513: 13번이 정리 전 reason을 읽는다(순서는 그대로, 데이터 의존만 바꿈) | 다름 17줄(반영 전 같음) |
| 13번 삭제 | `awe_no_edits`, `awe_no_reason`(새 행) | c8 | 다름 73줄(반영 전 같음) |

**표 3. 수정 항목 검사 안의 순서**(SP-15 `_check_edit_rows`가 옮길 부분. A는 9번, B DATA_LOCK·D NEXT_ROUND는 17번)

| 순서 | 덮는 행 | 돌연변이 | 결과 |
|---|---|---|---|
| 허용 키 → 목록(A) | `edits_unknown_key_not_list`, `edits_reason_then_not_list`(SCREENING은 둘째 키가 허용 밖) | c6(검증자 사본과 같은 변화) | 다름 6줄(반영 전 같음) |
| 허용 키 → 목록(B) | 같음 | c6b | 다름 4줄 |
| 허용 키 → 목록(D) | 같음 | c6d | 다름 4줄 |
| 키마다 목록 → 사유(A): "모든 키의 목록을 먼저, 사유는 뒤에"로 나누는 재배열 | `edits_reason_then_not_list`(앞 키는 사유 없는 행, 뒤 키는 목록이 아님) | c9a | 다름 2줄(EVIDENCE_TABLE v1·v2) |
| 같음(B) | 같음 | c9b | 다름 2줄(DATA_LOCK v1·v2) |
| 같음(D) | 같음 | c9d | 다름 2줄(NEXT_ROUND v2·v3) |

**표 4. 결정성과 마무리 확인**

| 확인 | 결과 |
|---|---|
| cli 결정성 | 기대값(해시 시드 3)과 `--write --out`(해시 시드 9, 긴 작업 경로, 환경 `COLUMNS=37`)이 바이트 같음. `--check`(해시 시드 8) 같음(행 69개, 16.5초) |
| sheets 결정성 | 기대값(해시 시드 4)과 `--write --out`(해시 시드 2, 다른 작업 폴더)이 바이트 같음 |
| tamper 전체 모드 재확인 | `tamper --check --shard K/4` 4개(해시 시드 70~73, 긴 작업 경로 `a_much_longer_working_directory_path_for_full_tamper_recheck/`) 모두 같음(종료 0, 475~535초). 사례 966개 전체, 10가지 방식이 모두 들어 있다. 기대값을 만든 실행(해시 시드 50~53)과 합쳐 전체 모드를 두 번 돈 결과가 같다. 앞 950사례는 1회차 기대값(해시 시드 11~14)과도 같으므로 세 번이다 |
| 대조 사본(제품 코드 그대로) | `sheets --check` 같음(행 767개, 42.1초), `cli --check` 같음(행 69개) |
| `git diff -- herb_ai virtual_farm tools` | 비어 있음 |
| `python -m pytest -q`(키 환경 변수를 지우고) | 386개 통과, 4개 건너뜀(실제 API 시험), 148.2초 |
| `python -m tests.golden check --all` | 5개 같음(종료 0) |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |

### 3.7 검증 지적 반영 (SP-01a 검증 2회차)

검증자 지적 7건(major 1, minor 6)을 모두 반영했다. 고치지 않은 지적은 없다. 제품 코드는 그대로이고(`git diff -- herb_ai virtual_farm tools` 비어 있음) 기대값 `sheets.json`·`cli.json`은 지금(= 기준) 제품 코드로 다시 만들었다(`tamper.json`은 그대로). 반영 전 기대값의 행(검수지 767행, 명령줄 69행)과 사본·상태 해시는 모두 값이 그대로다.

| 지적 | 처리 |
|---|---|
| major: 명령줄 행렬이 D 재잠금 미리보기 표준 오류의 "하류 승인 없음" 꼴(`herb_ai/stage_d/cli.py:107`의 `if stale else "없음"`)을 돌리지 않아, 이 문구를 한 글자 바꿔도(e3) `cli --check`가 같음이다 | 상태 `d_pre_interpretation2`(d_finalize의 INTERPRETATION v2 승인 직전 사본)와 묶음 `D:relock_no_downstream`(`lock-data --run 3 --force-relock --reason …`)을 더했다. 종료 0, 표준 오류 "STALE이 될 하류 승인: 없음", 새 잠금 검수지 DATA_LOCK v7과 `d/run3/data/lock_bundle.json`이 바뀐다(하류 승인 없는 강제 재잠금 성공 경로). 이제 미리보기의 세 꼴(목록 `C:recovery`, "복구 불가" `D:relock_end`, "없음" `D:relock_no_downstream`)을 모두 돌린다. 계획 4.1-3과 SP-21 끝 조건에 적었다. 아래 표 5 |
| minor: 검수지 변조 행렬이 D `_check_sheet`의 NEXT_ROUND 거부 갈래(meta_option 누락, CONTINUE가 아닌 선택지의 유효한 수정 행, 종료 산출물 뒤 재결정·작기 시작 뒤 재승인)를 돌리지 않는다. SP-15가 이 함수를 고친다 | 변조 행 `meta_option_missing`·`edits_valid`와 d_finalize 끝 상태의 특별 행 셋(NEXT_ROUND v2·DESIGN v3 재반영: 2차수 작기 시작 뒤, NEXT_ROUND v4 재반영: D 종료 산출물 뒤)을 더했다. NEXT_ROUND v3의 `edits_valid`는 "수정안 채택·직접 수정은 meta_option이 CONTINUE일 때만 받는다", v2의 `edits_valid`는 선택지 검사와 납기 검사를 지나 수정 반영(`_apply_next_round_edits`, "수정안 선택이 잘못되었다")에 닿는다. 계획 4.1-2와 SP-15 확인에 적었다. 아래 표 5 |
| minor: `verify_terminal`(`_terminal_current`)의 보조 조건 넷은 전체 변조 행렬로도 잡히지 않는다(해시가 가린다). SP-20이 decision 거름을 옮긴다 | 3.4에 한계로 적고, 계획 SP-20에 옛 함수와 새 함수를 같은 경계 입력(결정이 다른 D_STOP_SAVED 두 줄, 해시를 다시 맞춘 다른 `next_round_review_id`·`finalist_id`, meta_option이 다른 유효 승인, 감사 줄 없음, 승인 기록 없는 review_id)으로 비교하는 직접 탐침을 확인 절차로 넣었다. 변조 행렬에 의미 변조(해시를 다시 맞춘 변조)를 더하지는 않았다. 경계 입력을 조합하는 탐침이 더 직접적이고, 그 조각에서만 필요하기 때문이다 |
| minor: 원형 명령줄 행 셋(빈 폴더의 A `chemotype --mode MOCK`, B `lock-data`, B `review-apply --kind DESIGN`)이 빠졌는데 기록 3.6은 "고치지 않은 지적은 없다"고 적었다 | 묶음 `A:chemotype_empty`, `B:lock_empty`, `B:review_empty`(상태 `none`, 묶음마다 하나씩이라 셋 모두 프로젝트 폴더 생성을 기록한다)를 더했다. A는 표준 출력 "LLM 모드: MOCK"와 "REQUIREMENTS 승인이 없거나 …" 거부, B는 "DESIGN v1 승인이 없거나 …"와 "검수지가 없다: …" 거부이고 셋 다 종료 2, `projects/P/reviews` 빈 폴더가 생긴다. 3.6의 문장을 바로잡았다 |
| minor: C 복구 경로의 `update-evidence` 허용 상태가 복구 판정만 지나고 해석 v1 승인 없음으로 거부되어, 근거 표를 실제로 다시 만드는 경로가 돌지 않는다 | `C:recovery` 끝에 두 단계를 더했다: 다시 만든 해석 v1 검수지를 승인으로 채워 C `review-apply --kind INTERPRETATION --version 1`(종료 0) → C `update-evidence`(종료 0, 근거 표 v2 검수지를 다시 만든다). 계획 4.1-3에 적었다 |
| minor: 기록 3.4의 JSONL 문장이 삭제 13사례만 관찰이 같다고 적었는데 실제로는 세 방식 모두 같다 | 기대값에서 다시 세었다: 13파일 × 3방식(중간 줄 손상, 끝 줄 자르기, 삭제) = 39사례가 `{}`이고 `event` 키 삭제는 해당 없음이다. 3.4를 바로잡고 이 파일의 변화는 골든 바이트 비교만 지킨다고 적었다 |
| minor: `docs/STATUS.md`에 SP-01a 줄이 없다 | STATUS에 "간결화 조각 SP-01a: MOCK_TESTED, 시험만 바뀜, 기록기 기대값 셋 = 기준 제품 코드" 줄을 더했다. 이 기록의 조각 표에도 SP-01a 줄을 두었다(1절) |

**표 5. 새 행이 잡는 돌연변이**(저장소 밖 사본, 기대값은 반영 뒤 것. 대조 사본은 `cli --check` 같음(행 75개, 13.5초), `sheets --check` 같음(행 804개, 36.6초))

| 돌연변이 | 바꾼 곳 | 확인 | 결과 |
|---|---|---|---|
| e3(검증자 사본과 같은 변화) | `stage_d/cli.py:107` `"없음"` → `"없슴"` | `cli --check` | 다름 1줄(`D:relock_no_downstream` 표준 오류). 반영 전 행렬로는 같음이었다(검증자 확인) |
| c_upd | C `update-evidence` 출력 뒤 빈 줄 하나 더 | `cli --check` | 다름 1줄(`C:recovery` 근거 표 복구 표준 출력) |
| a_mode | A `"LLM 모드: "` → `"LLM 모드 : "` | `cli --check` | 다름 1줄(`A:chemotype_empty` 표준 출력) |
| h_opt_none(검증자 사본과 같은 변화) | D `_check_sheet`의 `if opt is None` 검사 삭제 | `sheets --check` | 다름 2줄(NEXT_ROUND v2·v3 `meta_option_missing`: 문구가 "알 수 없는 메타 옵션: None"으로) |
| h_continue(검증자 사본과 같은 변화) | `opt != "CONTINUE"` → `opt not in ("CONTINUE", "CONFIRM_ROUND")` | `sheets --check` | 다름 1줄(NEXT_ROUND v3 `edits_valid`) |
| h_terminal(검증자 사본과 같은 변화) | 종료 산출물 뒤 재결정 거부 끔 | `sheets --check` | 다름 3줄(NEXT_ROUND v4 끝 상태 재반영이 OK와 감사 기록으로) |
| h_started_nr | NEXT_ROUND 작기 시작 뒤 재승인 거부 끔 | `sheets --check` | 다름 1줄(NEXT_ROUND v2 끝 상태 재반영이 종료 산출물 거부로) |
| h_started_design | DESIGN v3 이상 작기 시작 뒤 재승인 거부 끔 | `sheets --check` | 다름 3줄(DESIGN v3 끝 상태 재반영이 OK와 감사 기록으로) |

이 표의 돌연변이는 갈래의 검사를 끄거나 넓힌 것이다. 갈래 안 두 검사(meta_option 없음, CONTINUE 전용 수정)의 순서를 바꾼 돌연변이 h2는 이 반영 뒤 행렬로 같음이었고, 검증 3회차 지적으로 조합 `meta_option_missing+edits_valid`를 더해 잡았다(3.8).

**표 6. 결정성과 마무리 확인**

| 확인 | 결과 |
|---|---|
| cli 결정성 | `--write --out`(해시 시드 3, 짧은 작업 경로)과 기대값 `--write`(해시 시드 9, 긴 작업 경로, 환경 `COLUMNS=37`)가 바이트 같음 |
| sheets 결정성 | `--write --out`(해시 시드 4, 짧은 작업 경로)과 기대값 `--write`(해시 시드 7, 긴 작업 경로)가 바이트 같음 |
| 반영 전 값 보존 | 반영 전 기대값과 비교해 명령줄 69행·상태 해시 7개, 검수지 767행·사본 해시 17개, 머리 필드가 모두 같다. 바뀐 것은 더한 행(명령줄 6행, 검수지 37행)과 상태 `d_pre_interpretation2`·사본 `end` 해시뿐이다 |
| `git diff -- herb_ai virtual_farm tools` | 비어 있음 |
| `python -m pytest -q`(키 환경 변수를 지우고) | 386개 통과, 4개 건너뜀(실제 API 시험), 147.5초. 시험 수는 그대로다(기존 `test_golden_recorders_import`에 새 묶음·행이 있는지 보는 단언을 더했다) |
| `python -m tests.golden check --all`(해시 시드 5) | 5개 같음(종료 0) |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |

### 3.8 검증 지적 반영 (SP-01a 검증 3회차)

검증자 지적 4건(모두 minor)을 모두 반영했다. 고치지 않은 지적은 없다. 제품 코드는 그대로이고(`git diff -- herb_ai virtual_farm tools` 비어 있음) 기대값 `sheets.json`만 지금(= 기준) 제품 코드로 다시 만들었다(`tamper.json`·`cli.json`과 두 기록기 코드는 그대로). 반영 전 기대값의 804행과 사본 해시 18개, 머리 필드는 값이 그대로이고, 더한 것은 조합 두 개의 행 34개(대상 17개 × 2)다.

| 지적 | 처리 |
|---|---|
| minor: 겹친 조합이 D `_check_sheet` NEXT_ROUND 갈래 안의 "meta_option 없음" 검사와 "CONTINUE일 때만 수정 행 받음" 검사의 순서를 지키지 않는다(두 블록을 바꾼 돌연변이 h2가 `sheets --check` 같음) | 조합 `meta_option_missing+edits_valid`(17번 안)를 더했다. NEXT_ROUND v2·v3에서 "meta_option(다음 행동)이 필요하다"로 거부되고, 다른 대상에서는 `edits_valid` 단일 행과 같은 검사에서 거부된다. 3.4에 이 갈래 안의 쌍 가운데 덮는 것과 덮지 않는 것을 적었고, 계획 4.1-2와 SP-15 확인에 이 조합을 적었다. 아래 표 7 |
| minor: 부록 B 5번(빈 reason 정리)과 13번(APPROVED_WITH_EDITS 요건) 사이의 데이터 의존을 덮는 행이 없다 | 조합 `edits_valid+reason_blank`(5→13)를 더했다. 대상 17개 모두 "APPROVED_WITH_EDITS에는 수정 내용과 사유가 필요하다"로 거부된다. 3.6 표 2에 줄을 더했다. 아래 표 7 |
| minor: 이 기록 3.6의 U+FEFF 처리 행에 보이지 않는 U+FEFF 문자가 그대로 들어 있다 | 백틱 안을 백슬래시 u 글자(`\ufeff`)로 바꿨다. 이 기록, 계획, `docs/STATUS.md`, `tests/golden/*.py`, `tests/test_golden_outputs.py`에서 Cf 범주 문자와 보통 공백이 아닌 Zs 범주 문자를 다시 찾아 0개임을 확인했다 |
| minor: 계획의 조각 정의와 시간 표기가 어긋난다(SP-01a를 5.1 표·6장이 정의하지 않고, 시험 docstring의 명령줄 시간이 약 20초) | 계획 6장 SP-01에 "SP-01a: 기록기 1~3, SP-01b: 4.1-4~7, 커밋 둘. 기대값 기준은 두 커밋 모두 제품 코드 = 58d9997"을 적고, 5.1 표 SP-01 줄, 4.1 갱신 규칙, 4.3 브랜치 항목에서 이 나눔을 가리킨다. `test_golden_recorders_import` docstring의 명령줄 시간을 "약 15초"로 맞췄다(이번 실측 12.3초. 3.6 표의 "약 20초"는 그때 처리 기록이라 그대로 둔다) |

**표 7. 새 조합이 잡는 돌연변이**(저장소 밖 사본, 기대값은 반영 뒤 것. 대조는 저장소의 `sheets --check` 같음(행 838개, 37.5초))

| 돌연변이 | 바꾼 곳 | 확인 | 결과 |
|---|---|---|---|
| h2(검증자 사본과 같은 변화) | `stage_d/pipeline.py` `_check_sheet` NEXT_ROUND 갈래의 `if opt is None` 블록과 CONTINUE 전용 블록의 순서 바꾸기 | `sheets --check` | 다름 2줄(NEXT_ROUND v2·v3의 `meta_option_missing+edits_valid` 문구가 "수정안 채택·직접 수정은 meta_option이 CONTINUE일 때만 받는다"로). 반영 전 행렬로는 같음이었다(검증자 확인) |
| m513(검증자 사본과 같은 변화) | `stage_a/pipeline.py` 정리 전 reason을 `raw_reason`으로 잡아 두고 13번 검사가 그것을 읽는다 | `sheets --check` | 다름 17줄(대상 17개의 `edits_valid+reason_blank`가 13번 대신 종류별 수정 항목 검사·품종 판정·CONTINUE 전용 검사에서 거부된다). 반영 전 행렬과 골든 `check --all`로는 같음이었다(검증자 확인) |

**표 8. 결정성과 마무리 확인**

| 확인 | 결과 |
|---|---|
| sheets 결정성 | 기대값 `--write`(해시 시드 17, 긴 작업 경로)와 `--write --out`(해시 시드 3, 짧은 작업 경로)이 바이트 같음(행 838개, 36.6초·36.2초) |
| 반영 전 값 보존 | 반영 전 기대값과 (대상, 변조)로 맞춰 비교해 804행이 모두 같고, 사본 해시 18개·수정 키 표 둘·머리 필드가 같다. 행 이름 목록은 앞 47개의 순서가 그대로이고 뒤에 조합 두 개가 붙었다. 결과: OK 84행, StageError 754행 |
| `git diff -- herb_ai virtual_farm tools` | 비어 있음 |
| `python -m pytest -q`(키 환경 변수를 지우고) | 386개 통과, 4개 건너뜀(실제 API 시험), 137.9초. 시험 수는 그대로다(`test_golden_recorders_import`의 조합 수 단언을 19로 고치고 새 조합 두 개가 있는지 보는 단언을 더했다) |
| `python -m tests.golden check --all`(해시 시드 6) | 5개 같음(종료 0) |
| `python -m tests.golden sheets --check`(해시 시드 8) | 같음(행 838개, 37.5초) |
| `python -m tests.golden cli --check`(해시 시드 9) | 같음(행 75개, 12.3초. 기록기와 기대값은 그대로다) |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |

### 3.9 검증 회차 요약

조각을 만든 뒤 반박 검증을 세 회차 받았다. 검증자는 회차마다 둘이다. 돌연변이는 모두 저장소 밖 사본에서 제품 코드를 바꿔 해당 기록기의 `--check`(또는 골든 `check`)를 돌린 것이다. 회차별 처리의 자세한 내용은 3.6~3.8절에 있다. 검증 전 구현 단계의 탐지 탐침 4개(3.2)는 모두 잡혔다. 그 가운데 `_approved_db`의 감사 조회 `e["event"]` → `e.get("event")`는 같은 사본의 골든 `check`가 같음이었는데 변조 행렬이 잡았다(3.2).

| 회차 | 검증자 통과 | 막는 지적 | minor | 주요 지적과 처리 | 돌연변이·탐침 결과 |
|---|---|---|---|---|---|
| 1 | 1/2 | 2 | 10 | 막는 지적 2건: (1) 명령줄 행렬이 C 복구 판정(`stage_c/cli.py:64-66`) 조건 넷 가운데 `_later_activity(1)`과 `a.command not in recover`를 빼는 변화를 잡지 못한다 → 묶음 `C:recovery_rejected_after_d`·`C:propose_on_d`를 더했다. (2) 검수지 변조 행렬의 조합이 부록 B 인접 쌍을 다 덮지 않고 13번이 돌지 않는다 → 단일 행 6개와 조합 5개를 더했다. minor 10건(빠른 모드 설명, D 종료 뒤 C 해석 v1 거부를 계획 7.3에 결함 후보로, 전체 모드 결정성 재확인, 원형 명령줄 행, meta_target·둘째 수정 키, U+FEFF 이스케이프, JSONL 삭제 등)은 같은 회차에 반영했다. 다만 원형의 빈 폴더 명령줄 행 셋은 빠져 2회차에 더했다 | 24개 가운데 23개 탐지. C 복구 판정 조건 돌연변이 d3·d·d4·d2는 탐지, d5(`not st._ever_approved(...)` 빼기)는 같음(제품 경로로 닿지 않는 조건, 3.4). 부록 B 인접 쌍과 13번 삭제 돌연변이 13개(p34·p46·p67·p78·p8_11·p9_11·p5_11·p11_12·p13_14·c5·p15_16·c7·c8)와 수정 항목 검사 안의 순서 돌연변이 6개(c6·c6b·c6d·c9a·c9b·c9d)는 모두 탐지 |
| 2 | 1/2 | 1 | 6 | 막는 지적 1건: D 재잠금 미리보기의 "없음" 꼴을 돌리지 않아 그 문구를 바꿔도(e3) 같음이다 → 상태 `d_pre_interpretation2`와 묶음 `D:relock_no_downstream`을 더했다. minor 6건: D `_check_sheet` NEXT_ROUND 갈래 행(`meta_option_missing`, `edits_valid`, 끝 상태 재반영 셋), `verify_terminal` 보조 조건 넷의 한계 기록과 SP-20 직접 탐침, 원형 빈 폴더 명령줄 행 셋, C 복구 `update-evidence`의 근거 표 실제 재생성, JSONL 39사례 기록 바로잡기, `docs/STATUS.md` 줄 | 반영 뒤 8개 모두 탐지(e3, c_upd, a_mode, h_opt_none, h_continue, h_terminal, h_started_nr, h_started_design, 3.7 표 5). 검증자의 변조 행렬 돌연변이 가운데 해시 대조 삭제(f_hash)는 빠른 모드 조각 3/4에서 탐지, finalist 대조 끄기(f_final)와 승인 ID·meta_option 대조·decision 거름 삭제(f_sem)는 전체 모드로도 같음(해시가 가린다, 3.4). 갈래 안 두 검사의 순서를 바꾼 h2는 같음(3회차에 해소) |
| 3 | 2/2 | 0 | 4 | minor 4건을 모두 반영했다: 조합 `meta_option_missing+edits_valid`(17번 안), 조합 `edits_valid+reason_blank`(5→13), 기록 안에 남은 보이지 않는 U+FEFF, 계획의 SP-01a·SP-01b 정의와 시간 표기 | 2개 모두 탐지: h2(다름 2줄), m513(다름 17줄). 둘 다 반영 전 행렬로는 같음이었다(3.8 표 7) |

끝까지 잡지 못한 돌연변이는 d5와 f_final·f_sem이고, 모두 3.4절에 남은 한계로 적었다. f_final·f_sem이 건드리는 `_terminal_current`를 옮기는 SP-20에는 옛 함수와 새 함수의 직접 탐침을 확인 절차로 넣었다(계획 6장 SP-20).

### 3.10 마무리 확인 (커밋 직전)

키 환경 변수 두 개를 지운 모의 모드에서 돌렸다. 실제 Claude API는 부르지 않았다.

| 확인 | 결과 |
|---|---|
| `git diff -- herb_ai virtual_farm tools` | 비어 있음 |
| `python -m pytest -q` | 386개 통과, 4개 건너뜀(실제 API 시험), 132.4초 |
| `python -m tests.golden check` | 기본 4개 같음, 종료 0 |
| `python -m tests.golden cli --check`, `python -m tests.golden sheets --check` | 둘 다 같음(행 75개 13.2초, 행 838개 36.4초, 종료 0) |
| 변조 행렬 | 다시 돌리지 않았다. `tamper.py`·`expected/tamper.json`과 이 기록기가 쓰는 `manifest.py`·`__main__.py`·`scenarios.py`·`clock.py`는 3.6 표 4의 전체 모드 재확인(4조각 모두 같음) 뒤로 바뀌지 않았고, 제품 코드도 그대로다 |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |
