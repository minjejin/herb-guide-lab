# Windows 실행 가이드와 단계 시작점 도구 (2026-12-13)

## 범위와 근거

- 기준 버전: `main` a9055e6(PR #9 병합 뒤).
- 요청: 사용자가 GitHub zip을 내려받아 Windows PC의 Anaconda Prompt에서 A·B·C·D·E 단계를 따로 실행해 보려 한다. 가이드를 만든다.
- 사용자 선택(2026-12-13):
  1. B·C·D 시작점을 만드는 스크립트를 추가한다.
  2. A 단계는 API 키로 실제 실행하는 방법을 안내한다.
- 바꾼 파일:
  - `tools/make_stage_start.py`(새 파일)
  - `tests/test_make_stage_start.py`(새 파일)
  - `docs/windows_anaconda_guide.md`(새 파일)
  - `README.md`: 상태 문장 "설계 단계, 코드 없음"이 낡아 고쳤고, 실행 안내 링크를 넣었다.
  - `docs/STATUS.md`: 도구 행을 추가했다.

## 확인한 문제

| 문제 | 확인 방법 | 결과 |
|---|---|---|
| 단계는 같은 프로젝트의 앞 단계 승인이 있어야 돈다. 그래서 C·D만 따로 해 볼 수 없다 | 각 단계 명령줄의 `_require` 검사 | 시작점 도구로 해결했다 |
| 명령줄 모의 모드에는 가짜 논문 답이 등록되지 않는다(`MockLLMClient()`) | `herb_ai/stage_a/cli.py` `make_client` | 키 없이 A를 돌리면 근거 표가 빈다. 시작점 도구는 `MockLLMClient(F.registry())`를 쓴다 |
| 예시 목적 양식은 D에서 G0-5에 걸린다 | `tests/fixtures/stage_d_forms.py` 설명, `docs/stage_d_guide.md` | 곧바로 ADJUST_TARGET이 된다. 시작점 도구는 도달 가능 시험 양식을 쓴다 |
| 정답 변형은 첫 작기(0차수)에서 프로젝트에 고정된다 | 첫 구현이 0차수를 `--truth-variant` 없이 돌렸다 | C 작기에서 `거부: 요청한 정답 변형: 'V1' … None`(종료 2)이 났다. 0차수부터 `--truth-variant`를 넘기게 고쳤다. 변형들은 0차수 기준점에서 같다 |
| `pip install -e .`가 실패한다 | 새 가상환경에서 `pip install --no-deps -e .` | setuptools 자동 발견 오류가 났다(최상위 패키지 여러 개). 가이드에서 의존 패키지만 설치하게 안내한다 |
| 원문 폴더 이름에 `:`가 들어가는지(Windows 금지 문자) | `herb_ai/knowledge/corpus.py` `dir_for` | `key=<해시>` 형식이라 문제없다 |

## 시작점 도구 설계

- `--until B|C|D`: 그 단계 첫 명령 직전까지 만든다. 앞 단계는 다음으로 끝낸다.
  - 가짜 논문 5편
  - 모의 LLM
  - SIMULATED 연구원(모든 검수지 승인, `override_feasibility`는 판정 강행 사유와 함께)
  - 가상 재배 시설
- 작기는 명령줄과 같은 `virtual_farm.run.main`으로 돌린다. 그래서 작기 설정, 정답 변형 기록, 시설 시드가 사용자가 이어서 칠 명령과 맞는다.
  이상 사건은 `cultivation.json`의 `pending`을 보고 승인한 뒤 이어 간다.
- 시험 모듈은 가져오지 않는다. 데이터만 있는 시험 자료 모듈(`tests/fixtures/stage_a/papers.py`, `tests/fixtures/stage_d_forms.py`)만 가져온다.
- 같은 이름의 프로젝트가 있으면 `--force` 없이 멈춘다(종료 2).
- 프로젝트 폴더에 `DEMO_README.txt`를 남긴다(시연용, 실제 결과 아님).

## 검증

모두 Linux(Python 3.13)에서 했다. **Windows PC에서는 실행하지 않았다.**

1. zip과 같은 상태의 사본에서 가이드 명령을 따라 했다. 사본은 저장소 추적 파일과 새 도구로 만들었고 `.git`은 없다.
   - 시작점 B·C·D: 각각 1초 안에 만들어졌다.
   - B(DEMO_B), 모두 종료 0이었다:
     - `round0-template`, `submit-round0`, DESIGN v1 승인, `export-config`
     - `virtual_farm.run --fault HVAC_FAILURE:10:4.0`: 10일째 ANOMALY → OPERATION_EVENT v1 승인 → 재개 → DONE(수확 24행, GC-MS 132행)
     - `lock-data`, DATA_LOCK v1 승인, `analyze --mode MOCK`
     - TARGET v3: `cultivar_decision: CONFIRM`만 쓰면 "판정이 어려움·근거 부족 … override_feasibility와 사유가 필요"로 거부됐다. `override_feasibility: true`를 더하니 승인됐다. 가이드에 적었다.
   - C(DEMO_C), 모두 종료 0이었다:
     - `round1-template`, `propose --mode MOCK`, DESIGN v2 승인
     - 작기 1·2: `export-config`, `virtual_farm.run`, `lock-data`(잠금 v2·v3), 승인
     - `analyze`, INTERPRETATION v1, `update-evidence`, EVIDENCE_TABLE v2, `save-evidence-v2`
     - 판정은 C1 POSITIVE였다.
   - D(DEMO_D):
     - `d-template`, `next-round --file`: 권고 CONTINUE, 확인 플래그 PLANT_LEVEL_DEPENDENT·SENSITIVE_CHOICE
     - NEXT_ROUND v2 승인(`flag_acks`), `design`, DESIGN v3 승인
     - 작기 3·4·5: 잠금 v4·v5·v6
     - `analyze`, INTERPRETATION v2, `next-round`: NEXT_ROUND v3의 권고는 STOP이었다.
     - STOP 승인, `stop-report`, `ledger-verify` 모두 종료 0이었다.
     - STOP 권고는 알려진 거짓 STOP 경향(`2026-12-12-stage-d.md` 5.2절)과 맞는다. 가이드 10절에 적었다.
2. 새 가상환경에 `pip install "pydantic>=2.11" "pdfplumber>=0.11" "numpy>=1.24" "anthropic>=2.16" "pytest>=8"`로 설치했다(anthropic 2.20.0, pydantic 2.14.4, numpy 2.5.5, pdfplumber 0.11.11, pytest 9.2.0).
   그 사본에서 `python -m pytest -q`를 돌렸다: 369 passed, 4 skipped, 147초. 이 실행에는 새 시험 파일이 없었다.
3. 저장소에서 `python -m pytest -q tests/test_make_stage_start.py`: 8 passed.
   - B·C·D 시작점에서 status, 첫 명령, 다음 명령 출력
   - 이미 있는 프로젝트 거부와 `--force`
   - 없는 정답 변형 거부
4. 전체 시험, 옛 개념 검사, 줄임말 검사 결과는 아래 "최종 확인"에 적는다.

미실행 항목:

- Windows 자체 실행: 이 작업 환경이 Linux라 하지 못했다. 경로 구분자, `set`/`setx`, 콘솔 인코딩은 문서로만 안내했다.
- A 단계 실제 논문 검색·원문 내려받기·실제 API 호출: 이 클라우드 환경은 검색 API 호스트가 막혀 있고, 이 작업은 비용이 드는 호출을 하지 않았다.
  명령 순서는 `docs/stage_a_guide.md`와 코드(`herb_ai/stage_a/cli.py`, `herb_ai/knowledge/search.py`)로 확인했다.

## 남은 한계

- 가이드의 Windows 특이 사항은 코드를 읽고 정했다. 확인하지 않은 가설이다:
  - BOM 있는 UTF-8 JSON은 읽기에 실패한다.
  - 엑셀이 CSV를 잠근다.
  - OneDrive 동기화가 문제를 일으킨다.
- `projects/`는 `.gitignore`에 없다. zip으로 쓰면 문제가 없지만, 저장소에서 시연용 프로젝트를 만든 뒤 `git add .`를 하면 함께 올라간다.

## 최종 확인

- `python -m pytest -q`(저장소): 377 passed, 4 skipped, 144초. 기준 369개와 새 시험 8개다.
- `python tools/check_concept_terms.py`: 옛 개념 표현 0건.
- 줄임말(연구원·에이전트·Python의 줄임) 검색: 새 문서와 코드에 0건. 걸린 세 줄은 동사 "열다"의 "연"(예: "새로 연 창", "연 채로")이다.
- 시작점 도구를 고친 뒤 다시 확인했다(`--until B` 안내문의 정답 변형 표기): `tests/test_make_stage_start.py` 8 passed.
