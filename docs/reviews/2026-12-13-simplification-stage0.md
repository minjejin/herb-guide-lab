# 간결화 단계 0 기록: 골든 출력 비교 장치

- 날짜: 2026-12-13
- 기준 커밋: `3ab07a5`(간결화 계획을 더한 커밋). 제품 코드(herb_ai, virtual_farm, tools)는 `58d9997`과 같다.
- 근거: [간결화 계획](../decisions/simplification_plan.md)의 0장 원칙, 3.1(하지 않는 것), 4.1(골든 장치), 4.2(확인 절차), 4.3(이름 규칙과 기록), 6장 SP-00·SP-01, 부록 C(시험 이음매).
- 범위: 단계 0(측정). 조각 SP-00(골든 장치 본체)과 SP-01(보조 기록기와 특성 시험. SP-01a·SP-01b 커밋 둘). 조각마다 아래 표에 한 줄을 쓰고, 조각 아래에 짧은 절을 둔다(계획 4.3).
- 모의와 실제: **실제 Claude API 호출 없음.** 모두 모의 LLM, 모의 연구원(SIMULATED), 가상 재배 시설로 확인했다. 골든 실행과 전체 시험 중에는 키 환경 변수 두 개(`SMARTFARM_ANTHROPIC_API_KEY`, `ANTHROPIC_API_KEY`)를 지워 모의 모드로 돌렸다. 제품 코드가 그대로라 프롬프트·스키마 해시가 같으므로 실제 API 재검증(REAL_TESTED)은 필요 없다(계획 4.3).
- 보존 등급: 단계 0은 **시험만 바뀜**이다. `git diff -- herb_ai virtual_farm tools`가 비어 있다.
- 기대값 기준 커밋(계획 4.1 갱신 규칙, 6장 SP-01 끝 조건): SP-00 `fb7a3fc`(골든 기대값 5개), SP-01a `bd8e3d5`(기록기
  기대값 셋 `expected/{tamper,sheets,cli}.json`. SP-01b를 올리기 전에는 기대값을 다시 만들 때 이 커밋을 꺼낸다). 두
  커밋 모두 제품 코드가 `58d9997`과 같다. 그 뒤로는 기록기 모두와 LLM 특성 사례를 담은 SP-01b 커밋 `a57065d`가 기준이다
  (커밋 뒤 단계 0 마무리 때 적었다. 제품 코드는 역시 `58d9997`과 같다).
- 단계 0 마무리 확인(2026-12-14, `a57065d` 위, 키 환경 변수를 지운 모의 모드): `git diff 3ab07a5 -- herb_ai virtual_farm tools`
  비어 있음, `python -m pytest -q` 450개 통과·4개 건너뜀(171~182초), `python -m tests.golden check --all` 5개 같음(종료 0).

## 1. 조각 표

| 조각 | 내용 | 바뀐 파일 | 시험 수 | 확인 결과 | 보존 등급 | 남은 한계 |
|---|---|---|---|---|---|---|
| SP-00 골든 장치 본체 | 계수기 고정 시계, 자립 시나리오 5개(기본 4개와 `--all`의 edits), 동결 입력, manifest 기록·비교, `write`·`check` 명령, 시각 출처 시험(후보 TST-01·SDD-00·BAS-01). 기대값은 기준 제품 코드로 만들었다 | 새 파일만: `tests/golden/{__init__,__main__,clock,scenarios,manifest}.py`, `tests/golden/inputs/*.json`(10개), `tests/golden/expected/*.json`(5개), `tests/golden/constraints.txt`, `tests/golden/baseline_product.json`, `tests/test_golden_outputs.py`, `tests/test_clock_sources.py`. 문서: 계획 4.1·4.2·5.1·6장(SP-00·SP-06·SP-22)·9장 질문 1, `docs/STATUS.md`, 이 기록 | 전체 385개 통과, 4개 건너뜀(기준 375개 + 새 10개, 148.8초). 건너뛴 4개는 기존 실제 API 시험이다 | `check` 기본 4개 같음(종료 0). `check --all` 5개 같음(해시 시드 2). 경로 길이가 다른 두 폴더와 해시 시드 1·2의 `write --out`이 기대값과 바이트가 같다. 옛 개념 표현 0건. `inspect_code --strict` 경계 위반 0·순환 0·허용 목록 밖 위험 호출 0. 돌연변이 탐지는 2.3절 | 시험만 바뀜 | 검출 술어 경계(`>=`→`>`), 느슨해지는 납기 재검사, GC-MS 시료 비교 268·270·1584행은 골든이 잡지 못한다(예외 동등성으로 보완, 계획 4.2). 기대값은 OpenBLAS 실행 커널 SkylakeX 전용이다. 기본 시험 시간이 약 16초 는다 |
| SP-01a 보조 기록기 1~3 | 변조 행렬(`tamper`, 사례 966개), 검수지 변조 행렬(`sheets`, 행 838개), 명령줄 행렬(`cli`, 묶음 51개·행 75개)과 세 기록기의 `--check`·`--write` 명령(분석 갈래 MCH·BAS·TST의 원형에서 출발). 기대값 셋은 기준 제품 코드로 만들었다 | 새 파일: `tests/golden/{tamper,sheets,cli_matrix}.py`, `tests/golden/expected/{tamper,sheets,cli}.json`. 고친 파일: `tests/golden/{__init__,__main__,manifest}.py`, `tests/test_golden_outputs.py`. 문서: 계획 4.1·4.2·4.3·5.1·6장(SP-01·SP-15·SP-20·SP-21)·7.3, `docs/STATUS.md`, 이 기록 | 전체 386개 통과, 4개 건너뜀(SP-00 뒤 385개 + 새 1개 `test_golden_recorders_import`, 132.4초). 건너뛴 4개는 기존 실제 API 시험이다. 기록기 실행은 기본 시험 밖이다 | 커밋 직전(3.10): `check` 기본 4개 같음(종료 0), `cli --check`·`sheets --check` 같음, 옛 개념 표현 0건, `inspect_code --strict` 경계 위반 0·순환 0·허용 목록 밖 위험 호출 0. 기록기마다 두 번 이상 돌린 결과가 바이트 같다(해시 시드·작업 경로 길이·`COLUMNS`를 바꿔서). 검증 세 회차(막는 지적 2→1→0)의 돌연변이 탐지 요약은 3.9절, 자세히는 3.6~3.8절 | 시험만 바뀜 | 3.4절(변조 행렬은 예외 형 이름만, `verify_terminal`은 해시 조건만, JSONL 13파일 39사례는 관찰이 기준과 같음, 명령줄 행렬은 `--mode CLAUDE`·`import-measurements` 밖) |
| SP-01b 특성 시험과 해석 지도 | LLM 계약 시험(작업 8개의 프롬프트·프롬프트 해시·버전·스키마·검증 설정), LLM 특성 사례 수집기와 재생 시험(검증 함수 7개·예상 등록·입력 렌더링, 사례 173건), LLM 검증기 갈래 시험(거부 갈래·우선순위·경계·단어 목록·텍스트 규칙 경계, 수집기가 늘 담는 고정 사례), H10 특성 시험, 이음매 시험(부록 C 10개, 읽는 곳·우회·정의 위치), 해석 지도(`resolve`, 함수와 값 정의). 사례는 기준 제품 코드로 모았다 | 새 파일: `tests/golden/{harvest_llm,resolve}.py`, `tests/golden/llm_cases.json`, `tests/test_llm_{contracts,characterization,validator_branches,failure_contract}.py`, `tests/test_seams.py`. 고친 파일: `tests/golden/{__init__,__main__}.py`, `tests/test_golden_outputs.py`(자립 시험의 필수 파일 목록). 문서: 계획 4.1·4.2·5.1(SP-01·SP-28·SP-29 줄)·6장 SP-01·SP-28·SP-29, `docs/STATUS.md`, 이 기록 | 전체 450개 통과, 4개 건너뜀(SP-01a 뒤 386개 + 새 64개, 커밋 직전 178.4초). 건너뛴 4개는 기존 실제 API 시험이다. 새 시험은 모두 합쳐 약 6초 | `python -m tests.golden check` 기본 4개 같음, `cli --check`·`sheets --check` 같음(4.2·4.7절. 커밋 직전 확인은 4.9절). 수집 두 번(해시 시드 1·2)이 바이트 같음, 특성·갈래·계약·이음매 시험이 해시 시드 1·2에서 통과, `resolve` 세 번 바이트 같음, `grounding.py` 사유 코드 리터럴 탐침 91곳 모두 탐지(검증 지적 전 74곳), 돌연변이 탐침은 4.2·4.6·4.7절, 옛 개념 0건, `inspect_code --strict` 허용 목록 밖 위험 호출 0. 검증 지적 반영은 4.6절(1회차)·4.7절(2회차), 검증 두 회차(막는 지적 2→0)의 돌연변이 탐지 요약은 4.8절 | 시험만 바뀜 | 4.4절(사례는 시험이 부른 입력에서만 나온다. 같은 출력 모양 안의 값 차이, 이음매 읽는 곳 일부만 옮기기, 해석 지도의 `if`·`try` 안 문장 등) |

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

## 4. SP-01b 특성 시험: LLM 계약·특성, H10 특성, 이음매, 해석 지도

SP-01의 둘째 묶음(계획 4.1-4~7)이다. 제품 코드는 바꾸지 않았다(`git diff -- herb_ai virtual_farm tools` 비어 있음).
실제 Claude API는 부르지 않았다. 수집과 시험은 키 환경 변수 두 개를 지운 모의 모드에서 돌렸고, 수집기는 시작할 때
키 환경 변수와 `HERB_LIVE_API`를 지운다(값은 읽지 않는다). 프롬프트·스키마 해시가 기준과 같으므로 실제 API
재검증(REAL_TESTED)은 필요 없다(계획 4.3).

### 4.1 만든 것

- `tests/test_llm_contracts.py`(시험 3개): 작업 8개마다 `SYSTEM_PROMPTS[작업]`의 sha256, `prompt_hash(작업)`,
  `SCHEMAS[작업].__name__`(provenance의 `schema_name`), `PROMPT_VERSION`("stage-a-1.1"), 작업 이름과 순서를 기대값 표와
  비교한다. `SCHEMAS[작업].model_json_schema()`의 정규 JSON(키 정렬, 공백 없음) sha256도 비교하되, pydantic 버전이
  기준(2.13.5, pydantic_core 2.46.5)과 다르면 그 시험만 이유를 밝혀 건너뛴다(스키마 생성이 버전에 따라 달라질 수 있다).
  JSON 스키마에 나오지 않는 검증 설정(`Field(strict=True)`, `allow_inf_nan=False`, `extra`)은 검증 설정 해시(출력
  스키마에서 닿는 모델마다 `model_config`와 `repr(FieldInfo)`)로 따로 비교한다(검증 지적 반영, 4.6절. 같은 버전 조건).
- `tests/golden/harvest_llm.py`(수집기와 재생 도구): `python -m pytest -q -p tests.golden.harvest_llm -p no:cacheprovider`로
  전체 시험을 한 번 돌리며 `grounding`의 `check_` 함수 7개(`check_agent2`, `check_answer`, `check_factor_proposals`,
  `check_interpretation`, `check_judgments`, `check_round_agent2`, `check_round_judgments`), `register_round_expectations`,
  `prompts.render_input`을 감싸 입력(인자 이름별)과 출력을 모은다. 모듈 속성을 바꿔 끼우고, 이미 이름으로 가져간 모듈
  (`agents.common`의 `render_input` 등)도 다시 묶는다. 부호화는 꼬리표 JSON이다(튜플·집합·비문자열 키 dict·pydantic 모델·
  Enum·numpy 스칼라·NaN을 구분한다. 집합은 정규 JSON 순으로 정렬해 해시 시드와 무관하다). 호출 객체 인자(`point_check`)는
  (인자 → 결과) 표로 기록한다. 큰 입력 하위 값(600글자 이상)은 `blobs`로 빼 같은 카탈로그·원문을 한 번만 담고, 긴 출력
  문자열(1000글자 이상, `render_input` 출력)은 sha256과 길이만 남긴다. 고르기: 입력 해시로 중복을 빼고 출력 모양(사유
  코드·판정 값 집합, `render_input`은 작업 이름)이 다른 것 → 출력이 다른 것 → 나머지 순서, 같은 무리 안에서는 작은 사례
  먼저, 함수마다 최대 30건. 출력 모양마다 하나는 늘 담고 그 밖은 함수마다 파일에 더하는 크기 상한(20,000글자, 같은 blob은
  한 번) 안에서만 더한다. 쓰기 전에 고른 사례를 JSON 왕복 뒤 원래 함수로 다시 불러 출력이 같은지 확인하고, 다르면 쓰지
  않는다. 기본 파일(`tests/golden/llm_cases.json`)은 제품 코드가 기준과 같고 시험이 모두 통과할 때만 쓴다(2회차 지적
  반영, 4.7절: 시험 일부만 도는 실행에서도 쓰지 않는다). 사례 파일을
  읽는 특성 시험(모듈 전역 `HARVEST_SKIP = True`)은 수집 실행에서 뺀다. 검증 지적 반영(4.6절): 모듈 전역
  `HARVEST_PIN = True`인 시험 파일(`tests/test_llm_validator_branches.py`)이 부른 입력은 고정 사례로 늘 담고(고르기
  순서: 출력 모양 대표 → 고정 사례 → 출력이 다른 것 → 나머지), 늘 담을 사례를 30건 상한이나 재생 차이로 담지 못하면
  쓰지 않는다. 수집 중에는 문헌 검색의 네트워크 함수(`search._get`)를 `SearchUnavailable`을 올리는 함수로 바꿔 끼운다.
- `tests/golden/llm_cases.json`(352,150바이트, 사례 173건, blob 90개. 1회차 검증 지적 반영 전에는 267,230바이트,
  129건, 1회차 반영 뒤에는 309,245바이트, 165건): 함수별 사례 수와 수집 통계는 아래 표와 같다(2회차 반영 뒤 값, 4.7절.
  괄호는 1회차 반영 전). 모든 함수에서 부호화하지 못한 호출과 재생이 다른 사례는 0건이었다.

| 함수 | 호출 | 고유 입력 | 다른 출력 | 출력 모양 | 고정 사례 | 상한으로 뺀 것 | 담은 사례 |
|---|---|---|---|---|---|---|---|
| check_agent2 | 29 (22) | 12 (5) | 10 (3) | 9 (3) | 7 | 0 | 12 (5) |
| check_answer | 11,400 (11,387) | 231 (218) | 224 (211) | 15 (11) | 13 | 0 | 30 (30) |
| check_factor_proposals | 27 (21) | 7 (1) | 5 (1) | 5 (1) | 6 | 0 | 7 (1) |
| check_interpretation | 52 (36) | 31 (15) | 22 (6) | 11 (4) | 16 | 2 (1) | 29 (14) |
| check_judgments | 32 (21) | 20 (9) | 16 (6) | 11 (3) | 11 | 0 | 20 (9) |
| check_round_agent2 | 68 (66) | 40 (38) | 32 (30) | 19 (17) | 2 | 11 | 29 (27) |
| check_round_judgments | 34 (31) | 22 (19) | 22 (19) | 12 (9) | 3 | 5 | 17 (14) |
| register_round_expectations | 25 | 11 | 11 | 3 | 0 | 5 | 6 |
| render_input | 761 | 76 | 76 | 8 | 0 | 53 | 23 |

- `tests/test_llm_characterization.py`(시험 11개): 사례 파일이 호출 대상 표의 함수를 모두 담고 기준 제품 코드로 모은
  것이며 400,000바이트 미만인지, 사례의 입력 해시가 (blob을 펼친) 인자와 맞는지, 지금 grounding의 `check_` 함수가 모두
  표에 있는지 보고, 함수마다 사례를 재생해 출력을 비교한다. 호출 대상 표는 논리 이름 → ("모듈:함수", {인자 이름:
  "모듈:pydantic 모델"})이다. 인자 안의 모델은 표의 모델과 그 필드 주석에서 닿는 모델·Enum으로 `model_construct`해
  되살린다(검증 없이 값 그대로라 `model_construct`로 만든 NaN 초안도 재생된다).
- `tests/test_llm_validator_branches.py`(시험 23개. 1회차 검증 지적 반영으로 17개(4.6절), 2회차 반영으로 텍스트 규칙
  경계 4개와 판정 코드·표현 단어 목록 2개(4.7절)를 더함): `check_factor_proposals`, `check_agent2`, `check_judgments`,
  `check_interpretation`, `check_answer`의 거부 갈래마다 최소 입력으로 검증 함수를 직접 부르고 사유 코드를 단언한다.
  한 항목이 여러 규칙을 어길 때의 우선순위, 경계값(범위 양 끝, 버린 비율 0.3과 기본값 바로 위 7/23, 같은 조건의 둘째
  기록, `OTHER:` 접두어, 빠진 항목 키의 순서와 basis 예외), 문장 규칙의 단어 목록(인과 표현, B 판정 코드·표현, D 다음
  행동 표현·코드, D 판정 코드)의 단어마다 한 문장, D 단계 경계 셋(`NONE_MAX_PCT`, "계속 탐색", 알려진 ID를 긴 것부터
  지우는 순서), 텍스트 규칙 경계(숫자 대조에서 빼는 ID 토큰 정규식의 갈래마다 한 토큰, 판정·다음 행동 코드 앞뒤의
  글자·밑줄, D 수정안의 정확히 반 칸과 격자 허용 오차 양쪽)를 둔다. 단어 목록은 제품 모듈의 비공개 이름을 읽지 않고
  값으로 적었다(SP-28이 목록을 옮겨도 이 파일은 그대로). 질문은 카탈로그 데이터에서 성질(수치·항목 키·용어 목록)로
  고른다. 모듈 전역 `HARVEST_PIN = True`라 수집기가 이 입력을 모두 사례로 담는다.
- `tests/test_llm_failure_contract.py`(시험 9개, 실패 종류 3가지 × 3): `draft_baseline_interpretation`이
  `(None, {"passed": False, "reason": "H10:<kind>", "kept": [], "removed": []}, None)`을 돌려주고 dict 키 순서가
  `["passed", "reason", "kept", "removed"]`인지, `agents.common.call`이 `(None, None, "H10:<kind>")`를 돌려주는지,
  `screen_publication`·`extract_publication`이 같은 `LLMFailure` 객체를 그대로 올리는지 본다. 가짜 클라이언트는 불린 작업을
  기록해 실패 경로가 실제로 돌았는지도 본다. 카탈로그는 작물 프로파일 목록의 첫 항목에서 데이터로 읽는다.
- `tests/test_seams.py`(시험 18개): 부록 C 이음매 10개가 그 모듈(클래스) 속성으로 있는지, 제품 코드(herb_ai,
  virtual_farm, tools)가 이음매 모듈에서 그 이름을 `from 모듈 import 이름`(또는 `*`)으로 가져가지 않는지, import 시점에
  이음매를 붙잡지 않는지(모듈 수준·클래스 본문의 식, 함수의 기본 인자·데코레이터. 함수 본문과 주석은 뺀다) 본다.
  검증 지적 반영(4.6절)으로 셋을 더했다: 점 없는 이음매마다 제품 함수 본문 어딘가가 그 경로로 읽는가, 다른 모듈에서
  가져온 이음매는 그 모듈의 함수 본문이 원래 대상을 다른 경로로 읽지 않는가, 그 모듈에서 정의한 이음매(`DEFINED_HERE`
  4개)는 최상위 정의가 그 모듈에 남고 import로 묶이지 않는가.
- `tests/golden/resolve.py`와 `python -m tests.golden resolve [--out 파일] [--module 모듈 ...] [--compare 앞 출력]`:
  단계 클래스 7개의 이름(`dir`)마다 MRO로 찾은 소유 클래스와 정의의 AST 해시(함수는 docstring을 뺀 `ast.dump`, 클래스
  본문의 값 정의는 그 문장. `object`에서 온 이름과 파이썬이 만드는 이름은 뺀다), 지정 모듈(기본: herb_ai·virtual_farm의
  .py 67개)의 함수별 AST 해시 657개와 값 정의(모듈 수준·클래스 본문의 대입문, `=이름` 키, 값 식의 해시) 1,201개를 쓴다
  (값 정의는 검증 지적 반영으로 더함, 4.6절). 클래스별 이름 수: StageA 49, StageB 73, StageC 86, StageD 160, RunScope 73,
  CRunScope 76, DRunScope 77(소스에서 정의를 찾지 못한 이름 0). `--compare`는 바뀐 이름·없어진 이름·새 이름을 보이고,
  없어진 함수·값과 해시·이름이 같은 새 것은 "옮김"으로, 이름이 다르고 값 해시가 같은 새 값 정의는 "옮김(이름 바뀜,
  값 같음)"으로 묶는다(같으면 종료 0, 다르면 1).

### 4.2 확인 결과

| 확인 | 결과 |
|---|---|
| `git diff -- herb_ai virtual_farm tools` | 비어 있음 |
| 수집 결정성 | 검증 지적 반영 뒤(4.6절): 기본 파일 수집(해시 시드 1)과 저장소 밖 파일 수집(해시 시드 2)이 바이트 같음(309,245바이트). 수집 실행마다 433개 통과, 4개 건너뜀, 11개 뺌(특성 시험), 161~221초(다른 시험과 함께 돌려 느림). 시드 2 수집에는 네트워크 탐침 플러그인(저장소 밖, `urllib.request.urlopen`·`socket.create_connection`을 부른 시험을 적는다)을 함께 불렀고 네트워크 호출은 0건이었다. 반영 전 수집(시드 1·2·3)도 서로 바이트 같았다 |
| `python -m pytest -q`(키 환경 변수를 지우고) | 444개 통과, 4개 건너뜀(실제 API 시험), 194.4초(수집·돌연변이 탐침과 함께 돌려 느림). 반영 전에는 420개 통과, 130.7초 |
| `python -m tests.golden check` | 기본 4개 같음, 종료 0 |
| `python -m tests.golden cli --check`, `python -m tests.golden sheets --check` | 둘 다 같음(행 75개 12.8초, 행 838개 36.4초, 종료 0. `__main__.py`에 `resolve` 명령을 더했으므로 다시 돌렸다). 변조 행렬은 `tamper.py`·기대값과 그 기록기가 쓰는 모듈이 그대로라 다시 돌리지 않았다 |
| 새 시험(해시 시드 1·2) | `tests/test_llm_{characterization,validator_branches,contracts,failure_contract}.py`, `tests/test_seams.py`, 자립 시험이 두 시드 모두 통과(59개, 약 4초) |
| `resolve --out` 세 번(해시 시드 기본·5·6, 값 정의를 더한 뒤) | 모두 바이트 같음(302,776바이트, 반영 전 175,900바이트). `--compare`로 비교하면 "같음", 종료 0. 반영 전 네 번(시드 1·2·5·6)도 바이트 같았다. 가짜로 함수 하나를 옮기고, 메서드 소유 클래스를 바꾸고, 함수 하나의 해시를 바꾼 지도와 비교하면 "옮김"·"클래스"·"바뀜" 줄이 하나씩 나온다. 값 정의 탐침은 4.6절 |
| `python -m tests.golden check` | 검증 지적 반영 뒤 다시 돌림: 기본 4개 같음, 종료 0 |
| 사유 코드 리터럴 탐침(저장소 밖 사본, 특성 시험 `tests/test_llm_characterization.py` 하나만) | `grounding.py` 최상위 함수 본문의 대문자 사유 코드 리터럴 91곳을 한 곳씩 바꿨다. 반영 전 74곳 → 반영 뒤 91곳 탐지. 아래 둘째 표 |
| 돌연변이 탐침(저장소 밖 사본, 새 시험 파일) | 반영 전 21개 가운데 18개 탐지(아래 첫 표). 반영 뒤에는 못 잡던 3개(c3·c7·c11)를 포함한 갈래·D 경계·이음매·검증 설정·해석 지도 돌연변이를 4.6절 표로 돌렸다. 잡아야 할 것은 모두 잡았고, 주석만 바꾼 오탐 확인 2개는 같음이었다 |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |

**돌연변이 탐침**(사본마다 한 곳을 바꾸고 새 시험 4파일을 돌렸다)

| 돌연변이 | 바꾼 곳 | 결과 |
|---|---|---|
| c1 | `_mod_problem`의 `NUMBER_IN_RATIONALE` 사유 코드 글자 | 탐지(check_round_agent2) |
| c2 | `render_input`의 `indent=1` → 2 | 탐지(render_input) |
| c3 | `NONE_MAX_PCT` 5.0 → 6.0 | **같음**(4.4) |
| c4 | 예상 등록의 전제 비교 `==` → `<=` | 탐지(register_round_expectations) |
| c5 | `_mod_problem`의 근거 문장 숫자 검사 삭제 | 탐지(check_round_agent2) |
| c6 | C 판정 기록의 "없음" → "없다" | 탐지(check_judgments) |
| c7 | 다음 행동 표현에서 "계속 탐색" 삭제 | **같음**(4.4) |
| c8 | 해석문 버림 비율 기본값 0.3 → 0.5 | 탐지(check_interpretation) |
| c9 | `check_answer`의 `NUMBER_NOT_IN_QUOTE` 사유 코드 글자 | 탐지(check_answer) |
| c10 | 격자 반올림 값 대신 반 칸 옮긴 값으로 필터 재검사 | 탐지(check_round_agent2) |
| c11 | `_strip_ids`의 알려진 ID 정렬 방향 뒤집기 | **같음**(4.4) |
| h1 | H10 dict 키 순서(reason을 앞으로) | 탐지(3개) |
| h2 | `common.call`의 `H10:` → `H10-` | 탐지(3개) |
| h3 | `screen_publication`이 LLMFailure를 삼키고 빈 목록을 돌려줌 | 탐지(3개) |
| s1 | stage_a에 `from herb_ai.knowledge.search import crossref_status` | 탐지(from-import) |
| s2 | search 모듈 수준 `_GET_ALIAS = _get` | 탐지(import 시점 붙잡기) |
| s3 | `virtual_farm.lab.VARIANT_DIR` 이름 바꾸기 | 탐지(hasattr) |
| s4 | `virtual_farm.run`에 `def _probe(c=make_client)` | 탐지(기본 인자 붙잡기) |
| s5 | StageD 클래스 본문 `_append = Ledger.append` | 탐지(클래스 본문 붙잡기) |
| k1 | 에이전트1 공통 프롬프트 한 글자(띄어쓰기) | 탐지(프롬프트 계약) |
| k2 | `RoundExpectationOut.rationale`에 Field 설명 | 탐지(스키마 계약) |

표의 c3·c7·c11은 검증 지적 반영 뒤 특성 시험이 잡는다(4.6절).

**사유 코드 리터럴 탐침**(검증 지적의 탐침 `mut_codes.py`를 저장소 밖에서 다시 돌렸다. 리터럴마다 마지막 글자를 바꾼
사본에서 특성 시험 하나만 돌린다. 반영 전 수치는 검증 결과 `res_a_codes.json`)

| 함수 | 리터럴 | 반영 전 탐지 | 반영 뒤 탐지 |
|---|---|---|---|
| `_list_ok` | 1 | 0 | 1 |
| `check_answer` | 17 | 13 | 17 |
| `check_interpretation` | 7 | 6 | 7 |
| `check_factor_proposals` | 3 | 0 | 3 |
| `check_agent2` | 8 | 4 | 8 |
| `check_judgments` | 9 | 5 | 9 |
| A·B·C 합계 | 45 | 28 | 45 |
| `_mod_problem` | 13 | 13 | 13 |
| `check_round_agent2` | 16 | 16 | 16 |
| `register_round_expectations` | 2 | 2 | 2 |
| `check_round_judgments` | 15 | 15 | 15 |
| D 합계 | 46 | 46 | 46 |
| 전체 | 91 | 74 | 91 |

### 4.3 계획과 다른 점

계획 문서에 이미 반영한 것은 계획 4.1-4·4.1-6·4.1-7과 6장 SP-01에도 적었다.

- 계획 4.1-4의 "기록 플러그인은 만들지 않는다"는 조각마다 전체 시험을 기록해 비교하는 플러그인(분석 단계 원형
  `LLM/plugin/llm_golden.py`의 방식)을 두지 않는다는 뜻으로 읽었다. 기준 커밋에서 한 번 시험을 돌리며 모으는 수집기는
  pytest 플러그인 고리로 만들었고(`-p`로 부를 때만 돈다), 조각 확인은 재생 시험만 쓴다. 계획 문구를 그렇게 고쳤다.
- 고르기에 출력 모양(사유 코드 집합) 단계와 크기 상한을 더했다. "출력이 다른 것 우선, 최대 30건"만으로는 파일이
  512KB였다(golden 흐름의 큰 초안이 출력마다 달라서). 출력 모양마다 하나는 늘 담고 그 밖은 상한 안에서만 더해 267KB가
  되었다. 담은 사례의 출력 모양 집합은 상한 없이 고른 것과 같다. 검증 지적 반영으로 고정 사례 단계를 더한 뒤에는
  309KB다(4.6절).
- 호출 대상 표와 인자별 모델 표는 특성 시험 파일(`TARGETS`)에 두었다. 표의 모듈은 `importlib` 대신 이미 불러 둔 모듈
  (`sys.modules`)에서 찾는다. 처음에 `importlib.import_module`을 썼더니 `inspect_code`가 시험의 `importlib`를 허용 목록
  밖 위험 호출로 보아 `test_inspect_code`가 실패했다(허용 목록은 `tools/`에 있어 이 단계에서 고치지 않는다). 그래서 특성
  시험은 `herb_ai.stage_d.pipeline`을, 이음매 시험은 이음매 모듈 넷을 머리에서 import한다. 옮긴 함수의 새 모듈이 함께
  불리지 않으면 그 조각이 시험 머리에 import를 더한다.
- 출력의 긴 문자열(1000글자 이상)은 sha256과 길이만 남긴다. `render_input` 출력은 입력 payload에서 정해지므로 입력은
  모두 담고 출력은 해시로 비교한다.
- 계약 시험에 `SCHEMAS[작업].__name__`과 작업 이름·순서를 더했고, 스키마 해시는 pydantic 버전이 다르면 건너뛴다.
- 이음매 시험에 import 시점 붙잡기 검사를 더했다(계획 4.1-6의 예 `search._get_json`이 모듈 전역 `_get`을 부르는지를
  모듈 수준 `functools.partial(_get, …)` 같은 붙잡기로 어기는 경우). 함수 안의 `from 모듈 import 이음매`도 from-import로
  센다(부를 때 읽으므로 실제로는 바꿔 끼운 값을 보지만, 계획 문구대로 따로 가져가지 않게 했다).
- 해석 지도에 `--compare`(옮김 묶기)와 `--module`을 더했고, 기본 모듈 범위는 herb_ai·virtual_farm 전부다. 기대값 파일은
  두지 않는다(앞 커밋 worktree 출력과 비교한다). 출력에는 커밋·경로가 없어 같은 코드면 바이트가 같다.
- 자립 시험(`test_golden_is_self_contained`)의 필수 파일 목록에 `harvest_llm.py`, `resolve.py`를 더했다.
- 사례 파일을 읽는 특성 시험은 모듈 전역 `HARVEST_SKIP = True`로 수집 실행에서 뺀다. 처음 수집할 때는 사례 파일이 없어
  특성 시험이 실패하고, 시험이 하나라도 실패하면 수집기가 기본 파일을 쓰지 않기 때문이다. 같은 이유로 자립 시험에
  `llm_cases.json` 존재 확인을 더하지 않았다(특성 시험이 파일이 있는지, 크기와 기준 제품 코드 여부를 이미 본다).

### 4.4 남은 한계

- **사례는 시험이 부른 입력에서만 나온다.** 검증 지적 전에는 기준 커밋의 기존 시험이 A·B·C 검증기의 거부 갈래 여럿을
  부르지 않아, `grounding.py` 사유 코드 리터럴 91곳 가운데 17곳을 바꿔도 특성 시험이 잡지 못했다(4.2절 둘째 표의 반영 전
  열). 놓친 리터럴 17곳은 다음과 같다(줄은 기준 제품 코드): `_list_ok` 23행 `OTHER:`, `check_answer` 63행
  `ITEM_KEY_MISSING:`·64행 `OTHER:`·65행 `FACTOR_OUT_OF_LIST`·74행 `NUMBER_NOT_NUMERIC`, `check_interpretation` 122행
  `NO_LIMITATION`, `check_factor_proposals` 131행 `UNKNOWN_FACTOR`·133행 `UNKNOWN_OR_EMPTY_BUNDLE`·135행
  `NUMBER_IN_RATIONALE`, `check_agent2` 147행 `UNKNOWN_CONDITION`(수정안)·155행 `NO_CHANGE`·160행
  `UNKNOWN_CONDITION`(예상)·164행 `UNKNOWN_EVIDENCE`, `check_judgments` 182행 `UNKNOWN_OR_DUPLICATE_CONDITION`·186행
  `UNKNOWN_ID`·190행 `COUNTER_EVIDENCE_NOT_STATED`·198행 `CAUSAL_CLAIM`. D 단계 경계 셋(돌연변이 c3 `NONE_MAX_PCT`, c7
  "계속 탐색", c11 `_strip_ids` 정렬 방향)도 잡지 못했다. 이제는 갈래 시험 파일(`tests/test_llm_validator_branches.py`)의
  입력을 고정 사례로 담아 91곳과 D 경계 셋을 모두 잡는다(4.6절). 그래도 남는 것: 같은 출력 모양 안의 값에만 따라
  달라지는 변화(예: 다른 수정안 값)와 고정 사례 밖의 입력에만 나타나는 변화는 담은 사례에 따라 잡히거나 잡히지 않는다.
  리터럴 탐침은 대문자 사유 코드만 바꿨으므로 비교 연산자·조건식 같은 다른 변화의 탐지율은 4.6절 표의 돌연변이만큼만
  확인했다.
- **텍스트 규칙 경계**(2회차 지적, 4.7절). 1회차 반영 뒤에도 숫자 대조에서 빼는 ID 토큰 정규식의 갈래(B·C `_ID_TOKEN`의
  `\d+번`·`[-_]?`, D `_D_ID_TOKEN`의 `[CMX]\d+`·`N` 접두어·`\s*`), `_code_in`의 밑줄 경계, `_mod_problem` NO_CHANGE의
  `<`, `_GRID_TOL` 값, 해석문 버린 비율 기본값은 전체 시험 444개 어디에서도 지켜지지 않았다. 이제는 갈래 시험의 경계 입력을
  고정 사례로 담아 특성 시험 하나로 경계·단어 목록 돌연변이 48개 가운데 46개를 잡는다. 남은 둘은 동작이 같은
  돌연변이다(`EFF-D|` 삭제는 `EFF` 갈래가 `-D:…`까지 같은 글자를 지우고, `차수|` 삭제는 `차` 갈래가 숫자를 지워 `수`만
  남긴다). `grounding.py`의 docstring이 아닌 한 줄 문자열 리터럴 292개를 하나씩 바꾸는 탐침(특성 시험만)은 224개 → 235개를
  잡는다. 놓친 57개 가운데 39개는 시험·문서용 목록 `ROUND_AGENT2_CODES`·`ROUND_JUDGMENT_CODES`의 원소이고(검증 함수가
  읽지 않는다), 나머지 18개는 치환에 쓰는 공백·빈 문자열(바꿔도 숫자 대조 결과가 같은 경우가 많다), `E4`, `compounds`,
  `LOCKED_ROLES`의 `CONTROL`·`INCUMBENT`, `"locked"` 키, `_number_owner_ok`의 `:`·`_`, 알려진 ID를 모으는 키 이름
  (`setpoint_key`, `treatment_id`) 등이다. 여러 줄에 걸친 문자열(`_D_ID_TOKEN`)은 이 탐침 밖이라 정규식 갈래 탐침으로 따로
  봤다. 같은 출력 모양 안의 값에만 따라 달라지는 변화는 여전히 담은 사례에 따라 잡히거나 잡히지 않는다.
- 크기 상한으로 뺀 사례(상한으로 뺀 것 열)는 출력 모양이 이미 담긴 것뿐이다.
- 재생은 `model_construct`로 값을 되살리므로 모델 검증기(`model_validator`)가 바뀌는 변화는 재생에서 돌지 않는다
  (검증기는 수집 때 입력을 만든 쪽에서 이미 돌았다). 호출 객체 인자는 기록한 인자로만 답한다.
- 검증 설정 해시는 출력 스키마(`SCHEMAS`)에서 필드 주석으로 닿는 모델만 본다. 검증 함수 안의 값 검사(`_finite`
  등)는 특성 시험과 갈래 시험이 지킨다. pydantic 버전이 기준과 다르면 스키마 해시와 함께 건너뛴다.
- 이음매 시험은 `getattr(모듈, "이름")` 같은 문자열 찾기와 자료 구조(dict 값 등)에 넣어 둔 함수 객체를 거치는 붙잡기를
  보지 못한다. 읽는 곳 검사는 읽는 곳이 하나라도 남으면 통과한다. 그래서 다른 모듈에서 가져온 이음매는 그 모듈 안의
  우회 검사가 함께 지키지만(돌연변이 e13c·e13d), 그 모듈에서 정의한 이음매(`_get` 등)를 읽는 함수 가운데 일부만
  다른 모듈로 옮겨 원래 대상을 직접 부르게 하는 것과, 가져온 이음매를 쓰던 함수를 다른 모듈로 옮겨 원래 대상을 직접
  import하는 것(`cholesky_jitter`처럼 원래 대상을 다른 모듈도 정당하게 읽는다)은 막지 못한다. 함수 본문의 지역 변수가
  이음매와 이름이 같으면 읽는 곳으로 센다. 이런 변화는 그 이음매를 바꿔 끼우는 시험(실패 경로가 돌지 않아 실패한다)과
  골든·전체 시험에 맡긴다.
- 해석 지도는 소스 AST만 본다. 같은 AST라도 import한 이름이 가리키는 대상이 바뀌면(옮긴 모듈에서 다른 함수를 가져오는
  경우) 같음으로 보인다. 모듈 수준 `if`·`try` 안의 문장(지금은 `if __name__ == "__main__":` 다섯 곳뿐)과 실행 시점에
  만들어지는 값은 보지 않는다. 그 변화는 골든과 전체 시험이 지킨다. 함수는 이름이 AST 해시에 들어가므로 이름을 바꿔
  옮기면 "옮김"으로 묶이지 않고 "없어짐"·"새로 생김"으로만 나온다(값 정의만 "옮김(이름 바뀜, 값 같음)"으로 묶는다).
  그래서 SP-28처럼 이름이 바뀌는 함수(`_strip_ids` → `strip_known_ids`, `_code_in` → `code_in`) 안의 인라인 정규식과
  `_mod_problem` 안의 비교는 해석 지도가 지키지 못한다. 이것은 갈래 시험의 경계 입력과 그 고정 사례(4.7절), 예외 동등성
  확인(계획 6장 SP-28 끝 조건)이 지킨다.

### 4.5 확인에 쓴 저장소 밖 작업 폴더

`/tmp/claude-0/s/016891544534/scratchpad/simplify/run/sp01b/`: `h1.json`·`h1.log`(크기 상한 전 수집, 512KB),
`harvest_final.log`(기본 파일 수집 로그), `harvest_seed2.json`·`harvest_seed2.log`(해시 시드 2 수집), `resolve1.json`·
`resolve2.json`(해석 지도 두 번), `mut/`(돌연변이 사본을 만드는 `mutate.py`와 결과 `results.json`), `report.md`·
`report.json`(점검 보고서), `final/`(마무리 확인 로그). 임시 폴더라 지워질 수 있으므로 결론은 이 기록에 옮겼다.

검증 지적 반영(4.6절)은 `/tmp/claude-0/s/016891544534/scratchpad/simplify/run/sp01b-fix/`에서 확인했다:
`harvest_final.log`(기본 파일 수집, 해시 시드 1), `harvest_seed2.json`·`harvest_seed2.log`(해시 시드 2 수집),
`harvest_nopin.json`(고정 사례 없이 모은 비교용), `probe/netprobe.py`와 `netprobe*.tsv`(네트워크 호출 탐침),
`base/`·`mut/`(돌연변이 사본), `tools/`(검증 결과의 `mutate.py`·`mut_codes.py`를 이 폴더용으로 옮긴 것과 `mut_resolve.py`),
`spec_fix*.py`·`res_fix*.json`(갈래·이음매·검증 설정 돌연변이), `res_codes_char.json`(사유 코드 리터럴 탐침),
`res_resolve.json`(해석 지도 탐침), `pytest_full.log`, `golden_check.log`, `resolve_*.json`, `report.md`·`report.json`.

2회차 검증 지적 반영(4.7절)은 `/tmp/claude-0/s/016891544534/scratchpad/simplify/run/sp01b-minor/`에서 확인했다:
`base/`(작업 트리 사본)·`mut/`(돌연변이 사본), `tools/`(`mutate.py`와 생성기 `gen_bound.py`(텍스트 규칙 경계)·`gen_words.py`
(판정 단어 목록)·`gen_sweep2.py`(문자열 리터럴), 앞 둘은 이번에 만들고 뒤 둘은 검증 결과에서 옮김), `res_bound_branch.json`·
`res_words_branch.json`(갈래 시험만), `res_char_all.json`(다시 모은 사례로 특성 시험만), `res_s2.json`(중간 사례)·`res_s2b.json`
(최종 사례, 문자열 리터럴 탐침), `harvest_final.log`(기본 파일 수집, 해시 시드 1), `harvest_seed2.json`·`harvest_seed2.log`
(사본에서 해시 시드 2 수집), `partial_out.json`(일부 실행에 `GOLDEN_LLM_OUT`을 준 수집), `pytest_full.log`, `golden_check.log`,
`cli_check.log`, `sheets_check.log`, `resolve.json`, `report.md`·`report.json`.

### 4.6 검증 지적 반영 (SP-01b 검증 1회차)

지적 6건(major 2, minor 4)을 모두 받아들였다. 제품 코드는 그대로다(`git diff -- herb_ai virtual_farm tools` 비어 있음).
LLM 특성 사례는 기준 제품 코드에서 다시 모았다(제품 코드가 기준과 같으므로 다시 쓰는 것이 허용된다, 계획 4.1 갱신 규칙).

| 지적 | 처리 | 확인 |
|---|---|---|
| (major) A·B·C 검증기 거부 갈래 17곳을 특성 시험이 지키지 못하고, 기록이 빈틈을 "경계값 3개"로 작게 적었다 | 고침(지적의 가안). `tests/test_llm_validator_branches.py`(시험 17개)를 더해 갈래마다 최소 입력으로 검증 함수를 직접 부르고 사유 코드를 단언했다. 우선순위·경계값·단어 목록과 D 경계 셋(c3·c7·c11)도 넣었다. 수집기에 고정 사례(`HARVEST_PIN`)를 더해 이 입력이 출력 모양과 무관하게 늘 담기게 했다(`OTHER:` 접두어의 유효 답처럼 출력 모양이 이미 있는 입력은 고정 없이 모으면 30건 상한에 밀렸다. 고정 없이 모은 비교 파일에서 `check_answer`는 모양 15개, 담은 사례 30건이었다). 기준 제품 코드에서 다시 모았다(사례 129 → 165건). 기록 1절 표·4.2·4.4절과 계획 4.1-4·4.2·5.1·6장을 실제 범위에 맞게 고쳤다 | 사유 코드 리터럴 탐침 91곳 모두 탐지(반영 전 74곳, A·B·C 28/45 → 45/45, 4.2절 둘째 표). 아래 돌연변이 표 a1~a6, c3·c7·c11~c13 |
| (major) 계획 4.2·5.1에 기록이 가리킨 대책(SP-28·SP-29의 경계 입력 비교)이 없다 | 고침. 갈래를 시험으로 덮었으므로 기록 4.4의 그 문장을 지우고, 계획 4.2 LLM 계약·특성 줄에 갈래 시험을, 5.1 SP-28 끝 조건에 갈래 시험과 해석 지도(옮긴 상수·단어 목록이 "옮김"으로만 나옴)를, 6장 SP-29 끝 조건에 허용 오차 상수의 "옮김(이름 바뀜, 값 같음)"을 적었다. 갈래 시험은 단어 목록을 값으로 적어 SP-28이 목록을 옮겨도 고치지 않는다 | 계획 4.2·5.1·6장 문구 |
| (minor) 이음매 시험이 함수 본문의 다른 경로 호출(e13)과 이음매 밖으로 옮긴 정의(e11)를 못 잡는다 | 고침. 읽는 곳 검사(점 없는 이음매마다 제품 함수 본문 어딘가가 그 경로로 읽는다), 우회 검사(가져온 이음매의 원래 대상을 그 모듈 함수 본문이 다른 경로로 읽지 않는다), 정의 위치 검사(`DEFINED_HERE` 4개는 최상위 정의가 그 모듈에 남는다)를 더했다(시험 12 → 18개). 남는 한계는 시험 docstring과 4.4절에 적었다 | e13·e13b·e19·e20(읽는 곳), e13(우회 검사만), e13d(읽는 곳은 남기고 한 곳만 우회: 우회 검사가 잡음. 읽는 곳 검사만으로는 통과 = e13c, 한계), e11(정의 위치) |
| (minor) 해석 지도가 모듈 수준 상수를 보지 않는다(f6 `NONE_MAX_PCT`) | 고침. 모듈 수준과 클래스 본문의 대입문을 `=이름` 키로 값 식의 해시와 함께 낸다. `--compare`는 이름이 다르고 값 해시가 같은 새 값 정의를 "옮김(이름 바뀜, 값 같음)"으로 묶는다 | f6·f7·f8·f9·f10 탐지, f11(주석만) 같음 |
| (minor) 스키마 계약 해시가 JSON 스키마 밖 검증 설정(strict, allow_inf_nan)을 보지 못하는데 docstring이 넓게 말한다 | 고침. 검증 설정 해시 시험(`test_validation_settings_contracts`)을 더하고, docstring에 실제 API 재검증 기준은 프롬프트와 JSON 스키마이고 검증 설정은 응답 쪽 검사(F08·F11도 지킴)라고 적었다 | c5·c6 탐지, c8(주석만) 같음 |
| (minor) 수집기가 네트워크를 막지 않는다 | 고침. 수집기가 `search._get`을 `SearchUnavailable`을 올리는 함수로 바꿔 끼운다(docstring, 계획 4.1-4). 다만 이번 확인에서는 기준 커밋의 전체 시험(일반 실행과 고정 사례 없는 수집 실행)을 네트워크 탐침 플러그인과 함께 돌렸을 때 네트워크 호출이 0건이었다. 지적의 프록시 기록(api.openalex.org 403)은 같은 시각에 돈 다른 실행(예: `_get`을 옮긴 돌연변이 사본 e11)에서 왔을 수 있다. 그래도 다시 모으는 환경이 달라질 때를 막으려고 넣었다 | 시드 1·2 수집 바이트 같음, 탐침 0건 |

**돌연변이 탐침**(저장소 밖 사본 `sp01b-fix/mut`, 한 곳씩 바꾸고 표의 시험만 돌렸다)

| 돌연변이 | 바꾼 곳 | 돌린 시험 | 결과 |
|---|---|---|---|
| a1 | `check_factor_proposals`의 `NUMBER_IN_RATIONALE` 갈래 삭제(검증 지적의 사본과 같음) | 특성 + 갈래 | 탐지(특성 `check_factor_proposals`) |
| a2 | `check_agent2`의 `NO_CHANGE` 갈래 삭제(같음) | 특성 + 갈래 | 탐지(특성 `check_agent2`) |
| a1c·a2c | a1·a2를 특성 시험만으로 | 특성 | 둘 다 탐지 |
| a3 | `check_judgments` 중복 판정을 남긴 뒤가 아니라 늘 | 특성 | 탐지 |
| a4 | `check_interpretation` 버린 비율 `<=` → `<` | 특성 | 탐지 |
| a5 | `check_agent2` 범위 하한 `<=` → `<` | 특성 | 탐지 |
| a6 | `check_factor_proposals` 묶음 검사와 숫자 검사 순서 바꾸기 | 특성 | 탐지 |
| c3 | `NONE_MAX_PCT` 5.0 → 6.0 | 특성 | 탐지(`check_round_agent2`. 반영 전 같음) |
| c7 | 다음 행동 표현 "계속 탐색" 삭제 | 특성 | 탐지(`check_round_judgments`. 반영 전 같음) |
| c11 | `_strip_ids`의 알려진 ID 정렬 방향 뒤집기 | 특성 | 탐지(`check_round_agent2`. 반영 전 같음) |
| c12 | 인과 표현 "유발" 삭제 | 특성 | 탐지 |
| c13 | D 판정 코드 "WORSE" 삭제 | 특성 | 탐지 |
| e13 | `virtual_farm.run`이 `import herb_ai.stage_a.cli as _cli` 뒤 `_cli.make_client` 호출 | 이음매 / 우회 검사만 | 탐지(읽는 곳) / 탐지(우회) |
| e13b | 같은 자리에서 `from herb_ai.stage_a.cli import make_client as _mk` 뒤 `_mk` 호출 | 이음매 | 탐지(읽는 곳) |
| e13c·e13d | 맨 이름 `make_client`를 한 번 읽어 두고 호출은 `_cli.make_client` | 읽는 곳 검사만 / 우회 검사만 | 같음(한계) / 탐지 |
| e11 | `_get` 정의를 새 모듈로 옮기고 search는 `from … import _get, _get_json` | 이음매 | 탐지(정의 위치) |
| e19 | `StageC.propose`가 `herb_ai.stage_c.select.select_conditions`를 모듈 속성으로 호출 | 이음매 | 탐지(읽는 곳) |
| e20 | `surrogate`가 `stats.cholesky_jitter`를 모듈 속성으로 호출 | 이음매 | 탐지(읽는 곳) |
| c5 | `StrictNumber`의 `strict=True` → `False` | 계약 | 탐지(검증 설정 해시) |
| c6 | `_StrictNum`의 `allow_inf_nan=False` → `True` | 계약 | 탐지(검증 설정 해시) |
| c8 | `StrictNumber` 줄 끝에 주석(오탐 확인) | 계약 | 같음 |
| f6 | `NONE_MAX_PCT` 5.0 → 6.0 | `resolve --compare` | "바뀜 …grounding:=NONE_MAX_PCT", 종료 1 |
| f7 | `_GRID_TOL` 1e-6 → 1e-7 | `resolve --compare` | "바뀜 …grounding:=_GRID_TOL", 종료 1 |
| f8 | SP-29 흉내: `_GRID_TOL`을 `core/grid.py`의 `STEP_TOL`(같은 값)에서 가져옴 | `resolve --compare` | "옮김(이름 바뀜, 값 같음) …grounding:=_GRID_TOL → …core.grid:=STEP_TOL", 종료 1 |
| f9 | f8과 같되 새 값이 1e-5 | `resolve --compare` | "없어짐 …:=_GRID_TOL", "새로 생김 …:=STEP_TOL", 종료 1 |
| f10 | `FactorProposalOut.rationale` 주석 `str` → `str \| None` | `resolve --compare` | "바뀜 …schemas:FactorProposalOut.=rationale", 종료 1 |
| f11 | `NONE_MAX_PCT` 줄 끝에 주석(오탐 확인) | `resolve --compare` | "같음", 종료 0 |

다시 돌린 확인: 전체 시험 444개 통과·4개 건너뜀, `python -m tests.golden check` 기본 4개 같음(종료 0), 수집 두 번
바이트 같음, 새 시험 59개가 해시 시드 1·2에서 통과, `resolve` 세 번 바이트 같음, 옛 개념 표현 0건, `inspect_code
--strict` 경계 위반 0·순환 0·위험 호출 6건(허용 목록 밖 0건)·하드코딩 후보 0건. 명령줄·검수지·변조 행렬은 그 기록기와
기록기가 부르는 모듈(`tests/golden/{tamper,sheets,cli_matrix,scenarios,manifest,clock}.py`)과 제품 코드가 그대로라 다시
돌리지 않았다(`__main__.py`는 `resolve` 도움말 문구만 바뀌었다).

### 4.7 검증 지적 반영 (SP-01b 검증 2회차)

지적 7건이 모두 minor였다. 적은 비용으로 고칠 수 있는 것은 고쳤고, 커밋 뒤에만 할 수 있는 것과 저장소 관례에 걸린 것은
이유를 적었다. 제품 코드는 그대로다(`git diff -- herb_ai virtual_farm tools` 비어 있음). LLM 특성 사례는 기준 제품 코드에서
다시 모았다(제품 코드가 기준과 같으므로 다시 쓰는 것이 허용된다, 계획 4.1 갱신 규칙). 실제 Claude API는 부르지 않았다.

| 지적 | 처리 | 확인 |
|---|---|---|
| 텍스트 규칙 경계(B·C `_ID_TOKEN`의 `\d+번`·`[-_]?`, D `_D_ID_TOKEN`의 `[CMX]\d+`·`N`·`\s*`, `_code_in`의 밑줄, `_mod_problem` NO_CHANGE의 `<`, `_GRID_TOL`, 해석문 버린 비율 기본값)를 전체 시험 어디에서도 지키지 않는다. SP-28이 바로 이것을 옮기는데 해석 지도는 이름이 바뀐 함수를 "옮김"으로 묶지 못한다 | 고침(지적의 가안). 갈래 시험 파일에 4개를 더했다. `test_b_c_id_tokens_are_not_numbers`: B 해석문과 C 판정 기록에 `_ID_TOKEN` 갈래마다 한 토큰(`BND-0001`, `BND_0001`, `EC2.4`, `PPFD350`, `3차`, `3번`)과 대조(`2배`, 띄어 쓴 `2 차`). `test_round_agent2_grid_half_step_and_id_shapes`: D 수정안·예상 근거 문장에 `_D_ID_TOKEN` 갈래마다 한 토큰(접두어 11개, `TRT009`, 처리 역할 5개, `C3`·`M0`·`X1`, `2차수`·`2 차수`·`2차`·`2번`·`2작기`)과 대조 셋(`2배`, `EC2.4`, `xC3`), 정확히 반 칸(205 → 210, 205 → 200)과 0.3칸(207 → 210), 격자 어긋남 1e-5·1e-7 칸과 정확히 1e-6 칸. `test_round_judgment_id_shapes_and_code_boundaries`: D 판정 문장에 같은 토큰, `C2.5`(숫자 2.5), 코드 경계 `X_FAILS`·`FAILS_X`·`XFAILS`·`FAILSX`·`X_STOP`·`STOP_X`. `test_interpretation_default_share_just_above`: 23개 가운데 7개. 탐침 항목은 뒤 규칙의 사유 코드(CAUSAL_CLAIM, SAFETY_RULE, DUPLICATE_EXPECTATION)로 버려지게 만들어, 경계가 바뀌면 앞 규칙의 코드로 바뀌어 드러난다. 문자열 리터럴 탐침을 다시 돌리다 판정 코드·표현 단어 목록 가운데 문장이 없던 값(B `VERDICT_LABELS`의 코드·표현, D 판정 코드 가운데 기존 시험의 자기 값이던 POSITIVE·MEETS·BETTER)을 찾아 2개를 더했다(`test_interpretation_verdict_codes_and_labels_each`, `test_round_judgment_own_codes_of_other_values`). 고정 사례로 다시 모았다(사례 165 → 173건). 계획 4.1-4, 4.2 예외 동등성 줄(SP-28의 텍스트 규칙 함수), 5.1 SP-28 줄, 6장 SP-28 끝 조건에 이 경계를 적었고 4.4절에 남은 한계를 적었다 | 아래 돌연변이 표: 48개 가운데 갈래 시험만으로 46개, 특성 시험만으로 46개 탐지(남은 둘은 동작이 같은 돌연변이). 지적이 전체 시험으로도 놓쳤다고 한 9개(`\d+번`, `[-_]?`, `[CMX]\d+`, `N`, `\s*`, `_code_in` 밑줄, NO_CHANGE `<=`, `_GRID_TOL` 1e-3, 비율 0.31)는 모두 특성 시험만으로 잡는다. 문자열 리터럴 탐침 224 → 235개(4.4절) |
| 수집기가 시험 일부만 돈 실행에서도 기본 사례 파일을 덮어쓴다 | 고침(지적의 가안). `pytest_sessionfinish`가 기본 파일에 쓰기 전에 일부 실행인지 본다: 시험 인자가 `testpaths`와 다름(경로를 풀어 비교, 노드 ID가 있으면 다름), `-k`·`-m`, `--collect-only`, `--ignore`, 특성 시험(`HARVEST_SKIP`) 밖에서 뺀 시험(`pytest_deselected` 고리로 센다: `--deselect`, `--lf` 등). 그렇다면 이유를 표준 오류에 쓰고 쓰지 않는다(강행 없음. 일부 실행은 `GOLDEN_LLM_OUT`으로 다른 파일에 쓴다). 수집기 docstring과 계획 4.1-4에 적었다 | 저장소 밖 사본에서 시험 파일 하나, 노드 하나, `-k branches`, `-m live_api`, `--deselect tests/test_seams.py`, `--collect-only`로 돌리니 모두 쓰지 않았고 기본 파일 sha256이 그대로였다. 같은 파일 하나 실행에 `GOLDEN_LLM_OUT`을 주면 그 파일에 썼다(125,997바이트). 판정 함수는 `testpaths` 원천, `tests` 명시, 하위 폴더에서 `../tests`를 전체 실행으로, 파일 하나·`tests`와 그 안의 파일·`--ignore`를 일부 실행으로 본다(`tests`와 그 안의 파일을 함께 주는 경우는 보수적으로 거부한다). 인자 없는 전체 수집 두 번은 썼다 |
| ruff 형식 지적(긴 줄, import 정렬). 두 지적(7건, 12건)이 같은 내용이다 | 고침(일부). 긴 줄: `__main__.py` docstring 41행과 47~48행(resolve 설명), `resolve.py` 153행, 갈래 시험 docstring을 120 너비(한글은 두 칸) 안으로 접었다. import: `harvest_llm.py`의 `urllib.parse`를 표준 라이브러리 묶음에 넣었다. 남긴 것: `__main__.py`(manifest import)와 갈래 시험(schemas import)의 I001은 여러 이름을 몇 줄에 묶고 꼬리 쉼표를 두는 저장소 관례 때문이다(ruff 기본 isort는 꼬리 쉼표가 있으면 한 줄에 하나씩을 요구하고, 꼬리 쉼표를 빼도 같다. 저장소 전체의 I001 37건이 모두 이 관례다). `__init__.py` 10·14행과 `test_golden_outputs.py` 43·104·105행의 E501은 SP-00·SP-01a에서 커밋된 줄이라 그대로 두었다. 동작과는 무관하다 | SP-01b 새 파일·고친 파일 8개에서 `ruff check --select E,F,W --line-length 120` 0건, `--select I`는 위 관례 2건 |
| 작업 지시의 구현 요약이 작업 트리와 다르다(수치, `tests/test_llm_validator_branches.py` 누락) | 고칠 것 없음(작업 트리가 기준). 커밋하는 에이전트는 요약이 아니라 작업 트리로 커밋 대상과 메시지를 정한다. 이번 반영 뒤 작업 트리: 새 파일 8개(`tests/golden/{harvest_llm,resolve}.py`, `tests/golden/llm_cases.json`, `tests/test_llm_{contracts,characterization,validator_branches,failure_contract}.py`, `tests/test_seams.py`), 고친 시험 파일 3개(`tests/golden/{__init__,__main__}.py`, `tests/test_golden_outputs.py`), 고친 문서 3개(계획, `docs/STATUS.md`, 이 기록). 수치는 전체 450개 통과·4개 건너뜀, 사례 173건, 352,150바이트, blob 90개, 갈래 시험 23개 | `git status`, 아래 다시 돌린 확인 |
| 계획 4.3이 요구하는 "골든 바이트 동일"이 STATUS 줄과 기록 1절 표 줄에 없다 | 고침. STATUS의 SP-01b 줄에 "골든 바이트 동일(`python -m tests.golden check` 기본 4개 같음, `cli --check`·`sheets --check` 같음)"을, 기록 1절 표의 확인 결과 칸 첫머리에 같은 구절을 더했다 | 아래 다시 돌린 확인 |
| SP-01 끝 조건 "이 커밋 해시를 기대값 기준으로 기록에 적는다"가 비어 있다 | 일부 고침. 기록 머리에 SP-00 `fb7a3fc`(골든 기대값)와 SP-01a `bd8e3d5`(기록기 기대값 셋)를 기대값 기준 커밋으로 적었다. SP-01b 커밋 해시는 그 커밋 안에 적을 수 없으므로(내용이 해시를 정한다) 커밋 뒤 다음 기록(SP-02 조각 기록이나 단계 0 끝 PR 기록)에 적는다고 남겼다. 사례 파일 머리의 `product_code.head`(지금 `bd8e3d5`)는 정보 필드이고 판정은 `matches_baseline`으로 한다 | 기록 머리 |

**돌연변이 탐침**(저장소 밖 사본 `sp01b-minor/base`. 한 곳씩 바꾸고 갈래 시험만, 또는 다시 모은 사례로 특성 시험만
돌렸다. 생성기 `tools/gen_bound.py`·`tools/gen_words.py`)

| 묶음 | 돌연변이 | 갈래 시험만 | 특성 시험만 |
|---|---|---|---|
| B·C `_ID_TOKEN` | 갈래 삭제 넷(글자+숫자, `\d+차`, `\d+번`, `[-_]?`)과 꼬리 `[\w.-]*` 삭제 | 5/5 | 5/5 |
| D `_D_ID_TOKEN` 첫 줄 | 접두어 11개를 하나씩 삭제, 앞 경계 `(?<![A-Za-z0-9_])` 삭제 | 11/12 | 11/12(`EFF-D` 삭제는 같은 동작) |
| D `_D_ID_TOKEN` 둘째 줄 | `TRT\d+`, `CTL`, `INC`, `CFM`, `CAN\d*`, `[CMX]\d+(…)`, `\|\.\d` 삭제 | 7/7 | 7/7 |
| D `_D_ID_TOKEN` 셋째 줄 | `차수`, `번`, `작기`, `\s*` 삭제 | 3/4 | 3/4(`차수` 삭제는 같은 동작) |
| `_code_in` 경계 | 앞뒤 밑줄 삭제, 앞만, 뒤만, 글자 삭제(밑줄만 남김) | 4/4 | 4/4 |
| `_mod_problem` | NO_CHANGE `<` → `<=`, RESOLUTION `>` → `>=`, `_GRID_TOL` 1e-6 → 1e-3, 1e-6 → 1e-8 | 4/4 | 4/4 |
| 해석문 버린 비율 | 기본값 0.3 → 0.31, `<=` → `<` | 2/2 | 2/2 |
| 판정 단어 목록 | D `_VERDICT_CODES`에서 MEETS·BETTER·POSITIVE 삭제, B `VERDICT_LABELS`의 코드 넷·표현 셋 글자 바꾸기 | 10/10 | 10/10 |
| 합계 | 48 | 46 | 46 |

다시 돌린 확인: 전체 시험 450개 통과·4개 건너뜀(179.4초, 키 환경 변수를 지우고), `python -m tests.golden check` 기본
4개 같음(종료 0), `cli --check` 같음(행 75개, 15.6초), `sheets --check` 같음(행 838개, 46.0초. `__main__.py`의 docstring을
고쳤으므로 다시 돌렸다), 새 시험 65개가 해시 시드 1·2에서 통과, LLM 특성 사례 수집 두 번(저장소에서 해시 시드 1로 기본
파일, 저장소 밖 사본에서 해시 시드 2로 다른 파일)이 머리의 정보 필드 `product_code.head`만 다르고(사본에는 `.git`이 없어
`unknown`) 나머지 바이트가 같음, `resolve --out`이 1회차 출력과 바이트 같음(302,776바이트, `--compare` "같음"), 옛 개념
표현 0건, `inspect_code --strict` 경계 위반 0·순환 0·위험 호출 6건(허용 목록 밖 0건)·하드코딩 후보 0건. 변조 행렬은
`tamper.py`·기대값과 그 기록기가 쓰는 모듈이 그대로라 다시 돌리지 않았다.

### 4.8 검증 회차 요약

조각을 만든 뒤 반박 검증을 두 회차 받았다. 검증자는 회차마다 둘이다. 돌연변이는 모두 저장소 밖 사본에서 제품 코드를
한 곳씩 바꿔 표에 적은 시험만 돌린 것이다. 회차별 처리의 자세한 내용은 4.6·4.7절에 있다. 검증 전 구현 단계의 돌연변이
21개(4.2절 첫 표)는 18개를 잡고 D 단계 경계 셋(c3 `NONE_MAX_PCT`, c7 "계속 탐색", c11 `_strip_ids` 정렬 방향)을 놓쳤다.

| 회차 | 검증자 통과 | 막는 지적 | minor | 주요 지적과 처리 | 돌연변이·탐침 결과 |
|---|---|---|---|---|---|
| 1 | 0/2 | 2 | 4 | 막는 지적 2건: (1) A·B·C 검증기 거부 갈래 17곳을 특성 시험이 지키지 못하고 기록이 빈틈을 작게 적었다 → 갈래 시험 파일(`tests/test_llm_validator_branches.py`, 시험 17개)과 수집기의 고정 사례(`HARVEST_PIN`)를 더해 다시 모았다(사례 129 → 165건). (2) 계획 4.2·5.1에 SP-28·SP-29의 경계 입력 대책이 없다 → 계획 4.2·5.1·6장에 갈래 시험과 해석 지도의 "옮김" 조건을 적었다. minor 4건(이음매 읽는 곳·우회·정의 위치 검사, 해석 지도의 값 정의, 검증 설정 해시, 수집 중 네트워크 차단)도 같은 회차에 반영했다 | 사유 코드 리터럴 탐침 91곳 가운데 반영 전 74곳 → 반영 뒤 91곳 탐지(A·B·C 28/45 → 45/45). 반영 전에 놓친 c3·c7·c11을 포함해 갈래(a1~a6, c12·c13), 이음매(e11·e13·e13b·e13d·e19·e20), 검증 설정(c5·c6), 해석 지도(f6~f10) 돌연변이를 모두 잡았다. 읽는 곳 검사만으로는 e13c가 같음이지만 같은 변화를 우회 검사가 잡는다(e13d). 주석만 바꾼 오탐 확인 c8·f11은 같음 |
| 2 | 2/2 | 0 | 7 | minor 7건: 텍스트 규칙 경계(ID 토큰 정규식 갈래, `_code_in` 밑줄 경계, NO_CHANGE의 `<`, `_GRID_TOL`, 버린 비율 기본값)를 갈래 시험 4개와 판정 코드·표현 단어 목록 시험 2개로 고정 입력에 넣었다(사례 165 → 173건, 갈래 시험 23개). 일부만 도는 수집 실행은 기본 사례 파일을 쓰지 않게 했다. ruff 형식 정리(저장소 관례에 걸린 I001 2건과 앞 조각의 E501은 남김). 작업 지시 요약과 작업 트리의 차이는 작업 트리를 기준으로 했다. 계획 4.3의 "골든 바이트 동일"을 STATUS 줄과 1절 표 줄에 더했다. 기대값 기준 커밋을 기록 머리에 적었다(SP-01b 커밋 해시는 다음 기록에) | 텍스트 규칙 경계·단어 목록 돌연변이 48개 가운데 갈래 시험만으로 46개, 특성 시험만으로 46개 탐지. 남은 둘(`EFF-D` 삭제, `차수` 삭제)은 동작이 같은 돌연변이다. 검증자가 전체 시험으로도 놓쳤다고 한 9개는 모두 특성 시험만으로 잡는다. `grounding.py` 한 줄 문자열 리터럴 292개 탐침은 224 → 235개(놓친 57개의 내역은 4.4절). 일부 실행 탐침 6가지(파일 하나, 노드 하나, `-k`, `-m`, `--deselect`, `--collect-only`)는 모두 기본 파일을 쓰지 않았다 |

끝까지 잡지 못한 변화는 동작이 같은 돌연변이 둘과 4.4절의 남은 한계(같은 출력 모양 안의 값 차이, 고정 사례 밖 입력,
이음매 읽는 곳 일부만 옮기기, 해석 지도가 보지 않는 모듈 수준 `if`·`try` 안 문장과 이름을 바꿔 옮긴 함수)다. 이름이
바뀌는 함수의 내부 경계는 갈래 시험의 경계 입력과 그 고정 사례, 계획 6장 SP-28 끝 조건의 예외 동등성 확인이 지킨다.

### 4.9 마무리 확인 (커밋 직전)

키 환경 변수 두 개를 지운 모의 모드에서 돌렸다. 실제 Claude API는 부르지 않았다. 로그와 보고서는 저장소 밖
`/tmp/claude-0/s/016891544534/scratchpad/simplify/run/SP-01b-final/`(`pytest_full.log`, `golden_check.log`, `concept.log`,
`inspect.log`, `report.md`, `report.json`)에 있다.

| 확인 | 결과 |
|---|---|
| `git diff -- herb_ai virtual_farm tools` | 비어 있음(추적하지 않는 제품 파일도 0개) |
| `python -m pytest -q` | 450개 통과, 4개 건너뜀(실제 API 시험), 178.4초(골든 `check`와 함께 돌림) |
| `python -m tests.golden check` | 기본 4개 같음, 종료 0 |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 |
| `python tools/inspect_code.py --strict` | 경계 위반 0건, 순환 0개, 위험 호출 6건(허용 목록 밖 0건), 하드코딩 후보 0건 |
| 환경 | Python 3.13.18, numpy 2.5.3, pydantic 2.13.5, pydantic_core 2.46.5(계약 시험의 스키마 해시·검증 설정 해시가 건너뛰지 않고 돈다) |
| 사례 파일 | `tests/golden/llm_cases.json` 352,150바이트, 머리 `matches_baseline: true`·`changed: []`. 위 실행 뒤에도 그대로다(수집기는 `-p tests.golden.harvest_llm`으로 부를 때만 돈다) |
