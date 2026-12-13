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
