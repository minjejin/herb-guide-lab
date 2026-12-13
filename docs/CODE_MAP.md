# 코드 구성 지도 (CODE_MAP)

| 항목 | 내용 |
|---|---|
| 기준 커밋 | 점검은 `a193511`(E 설계 초안) 기준이다. 문서를 넣을 때 main `a9055e6`(PR #9: D 재검수 `7e2f1fb` 병합과 미검출 대체 규칙 통일 `09f3cbb`)으로 9장 상태 표시만 갱신했다 |
| 작성일 | 2026-12-13 |
| 함께 넣은 파일 | 자동 점검 도구 `tools/inspect_code.py`와 시험 `tests/test_inspect_code.py` |
| 주의 | 이 문서의 파일:줄은 모두 `a193511` 기준이다. 그 뒤 D 재검수 병합과 미검출 규칙 통일로 `herb_ai/stage_d/*`, `herb_ai/stage_c/*`의 줄 번호가 조금 밀렸다. 줄을 찾을 때는 함수 이름으로 찾는다 |
| 반영된 수정 | 검출 여부·미검출 대체 묶음은 `09f3cbb`에서 검출 여부로 나누는 규칙(`herb_ai/core/composition.py`)으로 고쳤다. 9장 표의 상태 표시를 보라 |
| 자세한 결함 기록 | `docs/reviews/2026-12-13-code-inspection.md` (9장은 색인만 둔다) |

이 문서는 사람이 이 문서 하나만 들고 전체 코드를 처음부터 끝까지 점검할 수 있게 만든 지도다. 모든 계수와 임계값은 예시값이고, 판정은 Python이 결정론으로 하며, 에이전트(LLM)는 초안만 만들고, 연구원이 승인한다.

---

## 1. 이 문서를 쓰는 법

### 1.1 권장 점검 순서

| 순서 | 읽을 절 | 대상 | 하는 일 |
|---|---|---|---|
| 1 | 1.2, 1.3 | 자동 점검, 시험 | 도구 세 가지(`inspect_code`, `pytest`, `check_concept_terms`)를 먼저 돌려 기준선을 남긴다 |
| 2 | 2장 | 폴더, 의존, 경계 | 패키지 사이 import 방향과 에이전트 호출 위치를 2.2·2.3 표와 대조한다 |
| 3 | 4장 | 승인 사슬 | 승인 종류마다 무엇을 해시하는지, 앞 승인이 무엇인지 확인한다. 가장 중요한 안전장치다 |
| 4 | 3장 | 단계 흐름 A→B→C→D | 명령 하나씩 따라가며 산출 파일과 승인을 확인한다 |
| 5 | 6장 | 에이전트·LLM | 작업마다 스키마, 프롬프트, 검증 함수, 실패 처리를 대조한다 |
| 6 | 5장 | 모듈별 참조 | 모듈 단위로 세부를 읽는다(결정론 모듈 → 파이프라인 → 명령줄 순서를 권장) |
| 7 | 8장 | 체크리스트 | 영역별 항목을 하나씩 지운다 |
| 8 | 9장 | 알려진 결함 | 이미 알려진 결함을 다시 보고하지 않도록 대조한다 |
| 9 | 7장 | 시험 지도 | 고친 곳마다 해당 시험이 있는지 확인한다 |

### 1.2 자동 점검 도구 `tools/inspect_code.py`

대상 코드를 import하거나 실행하지 않는다. 표준 라이브러리의 `ast`와 `tokenize`로 읽기만 하는 정적 분석 도구다. 경계 규칙 값은 `tests/test_architecture.py`를 구문 트리로 읽어 가져온다. 도구 안 기준값(길이, 줄 수 등)은 모두 예시값이다.

| 명령(저장소 루트) | 하는 일 |
|---|---|
| `python tools/inspect_code.py` | 표준 출력에 한국어 마크다운 보고서를 낸다 |
| `python tools/inspect_code.py --out 보고서.md --json 보고서.json` | 파일로 저장하고 표준 출력에는 요약만 낸다 |
| `python tools/inspect_code.py --strict` | 경계 위반, 순환, 허용 목록 밖 위험 호출이 있으면 종료 코드 1 |
| `python tools/inspect_code.py --root <경로>` | 다른 저장소 사본을 점검한다(결함을 넣어 본 재현용) |

보고서 절은 다음과 같다: 1 패키지·모듈 목록, 2 import 그래프와 순환, 3 경계 규칙, 4 LLM·에이전트 호출 위치, 5 위험 호출, 6 작물명·성분명 하드코딩 후보, 7 예시값 표시(휴리스틱), 8 시험 대응, 9 할 일 표시, 10 요약.

기준 커밋에서 낸 결과(작업 트리 포함):

| 항목 | 값 |
|---|---|
| 점검한 모듈 / 줄 수 | 99 / 26171 |
| 저장소 안 import 간선(함수 안 import 포함) | 445 |
| 경계 위반(B1~B7, 시험이 강제) | **0** |
| 확장 점검 지적(X1~X4, 정보용) | 3 (X2: `virtual_farm/run.py:26-28`이 명세 D5를 어김. 9장 CON-08, STR-08) |
| 순환 import(모듈, import 시점, 패키지) | 0 / 0 / 0 |
| 위험 호출 / 허용 목록 밖 | 6 / **0** (모두 `tools/oc_stage_d.py`: importlib 58, subprocess 66, 픽스처 적재 124~126, `_git` 595) |
| 작물명·성분명 하드코딩 후보 / docstring 안 일치 | 0 / 0 |
| 예시값 표시가 없는 숫자(정보용) | 27 (예: `knowledge/search.py` `TIMEOUT=30`·`n=25`, `llm/claude_client.py` `max_tokens=32000`, `agents/agent2_decision.py` `max_mods=3`·`max_pct=300`) |
| 시험이 직접 import하지 않는 모듈 | 7: `agents.agent2_decision`, `core.audit`, `core.quantity`, `domain.catalog`, `knowledge.corpus`, `stage_a.cli`, `stage_c.evidence_update` (모두 간접으로는 닿는다) |
| TODO·FIXME·XXX | 0 |

주의: 이 도구와 그 시험은 아직 커밋되지 않았다. 구조 규칙(`tests/test_architecture.py`)을 고칠 때는 두 파일이 함께 맞는지 확인한다.

### 1.3 시험과 옛 개념 검사

| 명령 | 기준 커밋 결과 | 비고 |
|---|---|---|
| `python -m pytest -q` | 수집 329 = 추적 시험 323(기본 319 + 실제 API 4) + 새 파일 6. 작업 트리 기준 325 통과, 4 건너뜀 | 실제 API 시험은 `HERB_LIVE_API=1`과 키가 있을 때만 돈다 |
| `HERB_LIVE_API=1 python -m pytest -q tests/live_api` | 실제 Claude API 호출(키 필요) | 결과를 `docs/STATUS.md`에 REAL_TESTED로 따로 적는다 |
| `python tools/check_concept_terms.py` | 옛 개념 표현 0건 | pytest와 CI에 들어 있지 않다. 면제 표시가 넓다(8장 S-14) |
| `python tools/inspect_code.py --strict` | 종료 코드 0 | 1.2 참고 |
| `python tools/oc_stage_d.py --reps N --variants V0,V1 --form reachable` | D 운영 특성(수동) | pytest 밖. 결과 JSON의 `n_error`를 먼저 본다 |

API 키는 `SMARTFARM_ANTHROPIC_API_KEY`, 없으면 `ANTHROPIC_API_KEY`에서 읽는다(`herb_ai/llm/client.py:52`). 둘 다 없으면 모의 모드다. 키 값은 로그와 출력에 남기지 않는다.

---

## 2. 전체 그림

### 2.1 폴더 구조

```
herb-guide-lab/
├─ herb_ai/                      # 의사결정 AI(작물명·성분명 상수 금지, 작물은 데이터)
│  ├─ core/        audit.py hashing.py quantity.py           # 감사 기록, 내용 해시, 값 구분
│  ├─ domain/      catalog.py feasibility.py literature.py purpose.py review.py
│  │               round0.py round1.py round_d.py             # 데이터 계약(pydantic)
│  ├─ knowledge/   catalogs.py citation.py corpus.py criteria.py groups.py search.py
│  │               criteria/*.json crops/*.json templates/*.json   # 규칙표 엔진과 데이터
│  ├─ feasibility/ assess.py                                  # 실현 가능성 1·2·3차 판정
│  ├─ llm/         client.py claude_client.py mock_client.py schemas.py prompts.py grounding.py
│  ├─ agents/      common.py agent1_research.py agent2_decision.py agent3_analysis.py
│  ├─ stage_a/     pipeline.py cli.py                         # A 준비
│  ├─ stage_b/     pipeline.py design.py monitor.py analysis.py cli.py   # B 0차수
│  ├─ stage_c/     pipeline.py select.py analysis.py evidence_update.py cli.py   # C 1차수
│  └─ stage_d/     pipeline.py cli.py slots.py + 결정론 9개(space layout stats acceptance
│                  surrogate acquire stop_rule ledger analysis)   # D 2차수~
├─ virtual_farm/   lab.py run.py truth/*.json truth/variants/*.json   # 가상 재배 시설(가정값)
├─ tools/          check_concept_terms.py oc_stage_d.py inspect_code.py(새 파일)
├─ tests/          test_*.py fixtures/ live_api/
├─ docs/           ARCHITECTURE.md HANDOFF.md STATUS.md decisions/ reviews/ stage_*_guide.md source/
├─ projects/<ID>/  # 프로젝트 폴더(명령줄 기본 --projects-dir projects). 3.6 참고
└─ corpus/<ID>/    # 원문 저장소(git 무시)
```

주의: 기본 프로젝트 폴더 `projects/`는 `.gitignore`에 없다(`runs/`와 `corpus/`만 무시한다). 실제 프로젝트를 저장소 안에서 돌릴 때는 `--projects-dir runs/...`를 쓰거나 무시 규칙을 정해야 한다(8장 S-15).

### 2.2 패키지 사이 의존 표

행 패키지가 열 패키지를 import하면 표시한다("함수 안"은 지연 import).

| 행이 import → | core | domain | knowledge | feasibility | llm | agents | stage_a | stage_b | stage_c | stage_d | virtual_farm |
|---|---|---|---|---|---|---|---|---|---|---|---|
| core | | | | | | | | | | | |
| domain | ● (`feasibility.py`→`quantity`) | 안쪽 | | | | | | | | | |
| knowledge | ● (`corpus`→`hashing`) | ● | 안쪽 | | | | | | | | |
| feasibility | ● | ● | ● (`criteria`) | | | | | | | | |
| llm | | ● (`catalog`, `literature`, `round_d`) | ● (`citation`) | | 안쪽 | | | | | | |
| agents | ● (`hashing`) | ● | ● (`criteria`) | | ● | 안쪽 | | | | | |
| stage_a | ● | ● | ● | ● | ● (`grounding`, `schemas`; cli는 `client`·클라이언트) | ● (에이전트1) | | | | | |
| stage_b | ● | ● | (stage_a 경유) | ● | (cli: `stage_a.cli.make_client`) | ● (에이전트3) | ● | | | | |
| stage_c | ● | ● | ● (`criteria`) | | (cli 경유) | ● (에이전트1·2·3) | ● | ● | | | |
| stage_d | ● | ● | ● (`catalogs`) | | **`slots.py`만** (`grounding`) | **`slots.py`만** | ● | ● | ● | | |
| virtual_farm | | ● (`lab`→`round0`) | | | | | ● (`run`→`cli`, `pipeline`) | | | ● (`run`→`pipeline`) | |
| tools | `oc_stage_d`가 domain·knowledge·llm.mock_client·stage_a~d·virtual_farm.lab을 import. `check_concept_terms`, `inspect_code`는 표준 라이브러리만 | | | | | | | | | | |

- 순환 import는 없다(1.2).
- 금지 방향: `herb_ai` → `virtual_farm`(시험 `test_architecture.py:168`이 강제, 위반 0).
- **작업 지시 문구 정정**: "virtual_farm은 herb_ai를 import하지 않는다"는 방향이 반대다. 실제로는 virtual_farm이 herb_ai를 import한다. 명세 ARCHITECTURE.md 8장 D5는 virtual_farm이 `herb_ai.core`, `herb_ai.domain`, `herb_ai.ports`만 import하도록 정했지만, `virtual_farm/run.py:26-28`이 이를 어기고, 이를 잡는 시험은 없다(9장 CON-08, STR-08).

### 2.3 결정론 영역과 LLM 영역의 경계

**결정론 영역**(LLM, 에이전트, anthropic을 import하지 않음): `core/*`, `domain/*`, `knowledge/*`, `feasibility/*`, `stage_b/{design,monitor,analysis}`, `stage_c/{select,analysis,evidence_update}`, `stage_d/` 결정론 9개(space, layout, stats, acceptance, surrogate, acquire, stop_rule, ledger, analysis), `virtual_farm/lab.py`.
- 시험이 강제하는 범위: knowledge(criteria, groups, citation)와 feasibility는 직접 import만(`test_architecture.py:41`), B·C 결정론 6개도 직접 import만(`:168`), D 결정론 9개는 전이 닫힘까지(`:106`), stage_d 안에서는 `slots.py`만 에이전트를 import한다(`:117`).
- `inspect_code` X1이 A·B·C 결정론 모듈의 전이 import도 0건임을 확인했다(시험은 아님).

**에이전트를 부르는 곳**(이 표 밖에서는 에이전트가 불리지 않는다):

| 호출 위치 | 에이전트·작업 | 거치는 함수 | 실패 처리(H10) |
|---|---|---|---|
| `stage_a/pipeline.py:203` `run_chemotype` | 에이전트1 `extract`(CHEMOTYPE, 슬롯 S02) | `agents/agent1_research.py:54` `extract_publication` → `client.structured`를 직접 부름(61, 77) | **없음**(LLMFailure가 명령을 끝냄, 9장 AIB-02) |
| `stage_a/pipeline.py:264` `screen` | 에이전트1 `screen`(S01) | `agent1_research.py:38` `screen_publication`(45) | **없음** |
| `stage_a/pipeline.py:344` `extract` | 에이전트1 `extract`(EXTRACT, S02) | `extract_publication`(무효 답이면 1회 재요청) | **없음** |
| `stage_b/pipeline.py:316` `analyze` | 에이전트3 `draft_interpretation`(B8) | `agents/agent3_analysis.py:44` `draft_baseline_interpretation`(자체 try 58) | LLMFailure만 잡아 NO_DRAFT |
| `stage_c/pipeline.py:140` `propose_round1` | 에이전트1 `propose_factors`(S03) | `agent1_research.py:130` → `agents/common.py:10` `call` | LLMFailure만 잡음 |
| `stage_c/pipeline.py:149-150` | 에이전트2 `propose_modification`(S18) | `agents/agent2_decision.py:21` → `common.call` | LLMFailure만 잡음 |
| `stage_c/pipeline.py:208` `analyze_round1` | 에이전트3 `draft_judgment`(S11) | `agent3_analysis.py:75` → `common.call` | LLMFailure만 잡음 |
| `stage_d/pipeline.py:1107` `_agent2` | 에이전트2 `propose_round_modification`(S18) | `stage_d/slots.py:41` `agent2_round` → `agent2_decision.py:66` → `common.call` | LLMFailure만 잡음 → NO_DRAFT |
| `stage_d/pipeline.py:1473` `analyze_round` | 에이전트3 `draft_round_judgment`(S11) | `slots.py:59` `agent3_round` → `agent3_analysis.py:118` → `common.call` | LLMFailure만 잡음 → NO_DRAFT |

클라이언트를 만드는 곳은 `stage_a/cli.py:19` `make_client` 하나뿐이다. B·C·D 명령줄과 `virtual_farm/run.py:124`가 이 함수를 import해서 쓴다.

| 명령줄 | 클라이언트를 만드는 명령 | 위치 |
|---|---|---|
| A | chemotype, screen, extract | `stage_a/cli.py:62` (try 밖) |
| B | analyze | `stage_b/cli.py:50` |
| C | propose, analyze | `stage_c/cli.py:55` |
| D | next-round, analyze (`LLM_COMMANDS`) | `stage_d/cli.py:140` |
| 가상 시설 | 늘 만든다(기본 MOCK, LLM 호출 없음) | `virtual_farm/run.py:124` (try 밖) |

주의: StageD는 StageA·B·C를 상속하므로 상속 메서드(run_chemotype, screen, extract, propose_round1 등)로 에이전트1·C 에이전트2·에이전트3 경로를 가진다. "stage_d에서 에이전트를 부르는 파일은 slots뿐"이라는 말은 직접 import 기준이다(8장 B-12).

AI 문자열을 실행하지 않는다는 규칙: `herb_ai/` 안 eval·exec·subprocess·os.system·pickle.loads 금지(`test_architecture.py:126`). 하지만 이 정규식은 importlib, `__import__`, os.popen을 보지 않는다. 에이전트 출력은 스키마(`llm/schemas.py`, extra=forbid) → 결정론 검증(`llm/grounding.py`) → 도메인 객체 순서로만 들어가고, ID는 Python이 붙인다.

### 2.4 가상 시설 분리

| 항목 | 내용 |
|---|---|
| 포트 | `stage_b/pipeline.py:30` `CultivationAdapter`(start, step_day, apply_correction, harvest). herb_ai는 구현을 import하지 않는다 |
| 구현 | `virtual_farm/lab.py:168` `VirtualLab`(가정값 정답, 시드 고정) |
| 정답 | `virtual_farm/truth/<작물 프로파일 ID>.json`(ASSUMED), 변형 `truth/variants/<ID>.<V0~V3>.json`. 프로젝트에 정답 해시를 고정한다(`virtual_farm_variant.json`) |
| 밖으로 드러나는 것 | `Reading`, `HarvestRow`, `GcmsRow`(원래 성분 표기 이름)뿐. herb_ai는 `stage_b/analysis.py:21` `map_compounds`로 카탈로그 ID에 대응시키고 모르는 이름은 격리한다 |
| 실제 장비 | 작동 경로 없음. `export-config`는 `export_only: true` 설정 파일만 쓰고 연구원이 제어기에 직접 입력한다 |
| 명령 | `python -m virtual_farm.run --project <ID> [--run K] [--days N] [--fault 종류:시작일:크기] [--truth-variant V] [--mode]` |

---

## 3. 단계별 흐름

공통 규칙:
- 모든 단계 객체는 `StageA`를 상속한다: `StageB(StageA)`, `StageC(StageB)`, `StageD(StageC)`.
- `reviews.json`(승인 기록 `ReviewRecord`, `domain/review.py:43`), `audit.jsonl`(`core/audit.py:14`), `provenance.jsonl`(에이전트 호출 출처, `stage_a/pipeline.py:102` `_log_prov`)을 공유한다.
- 승인 절차: 단계 메서드가 `reviews/<종류>_v<버전>.json` 검수지를 만든다(`stage_a/pipeline.py:515` `_sheet`). 연구원이 decision, reviewer, reason(필요하면 edits 등)을 채운다. `review-apply --kind K --version V`를 실행하면 `apply_review`(`:573`)가 해시를 대조하고 `APR-nnnnnn` 기록을 추가한다.
- 승인의 유효성(`approved`, `:131`)은 매번 현재 산출물 해시와 다시 대조한다. 앞 산출물이 바뀌면 뒤 승인이 연쇄로 무효가 된다(실패하면 닫힌다).

### 3.1 A 준비 (`python -m herb_ai.stage_a.cli <명령> --project <ID>`)

| 명령 | 함수(파일:줄) | 산출 파일 | 승인 종류·버전 | 다음 입력 |
|---|---|---|---|---|
| form-template --crop | `stage_a/cli.py:49` | `purpose_form.draft.json` (틀: `knowledge/templates/purpose_form.<작물>.json`) | 없음 | 연구원 편집 |
| submit-form --file | `StageA.submit_form` `stage_a/pipeline.py:153` | `purpose_form.json`, 감사 PURPOSE_FORM_SUBMITTED | **REQUIREMENTS v1** | B~E 전 단계가 읽음 |
| add-publication --role, add-source | `:165`, `:180`/`:185` → `Corpus.add_pdf/add_text` (`knowledge/corpus.py:42·58`) | `publications.json`, `roles.json`, `sources.json`, `corpus/<ID>/key=<sha256>/pages.json`(+original.pdf) | 없음(TARGET v1·SCREENING 해시에 들어감) | |
| chemotype | `run_chemotype` `:191` → 에이전트1 → `feasibility_stage1` `:219` (`feasibility/assess.py:35·134`) | `chemotype.json`, `feasibility_1.json`, provenance | **TARGET v1** | |
| search -n | `search` `:235` → `knowledge/search.py` | `publications.json`(CANDIDATE) | 없음 | |
| screen | `screen` `:254` → 에이전트1 → `criteria.screen_decision` (`knowledge/criteria.py:59`) | `screening.json`, `reviews/SCREENING_list.csv` | **SCREENING v1** (edits: decision_overrides) | |
| fetch-oa, retractions | `:303`, `check_retractions` `:322` (SCREENING 필요) | corpus, `publications.json` retraction_status, 감사 RETRACTION_CHECK | 없음(EVIDENCE_TABLE v1 해시에 들어감) | |
| extract | `extract` `:335` → 에이전트1 → `rebuild_evidence_table` `:362` → `build_evidence_table` (`criteria.py:426`) | `extraction.json`, `evidence_table.json` | **EVIDENCE_TABLE v1** (edits: answer_edits, duplicates, group_merges) | |
| save-evidence-db | `save_evidence_db` `:403` | `evidence_db.json`, 감사 EVIDENCE_DB_SAVED(해시) | (근거 DB, 감사 해시로 보호) | B·C·D |
| feasibility2 | `feasibility_stage2` `:442` → `assess_stage2` (`assess.py:209`) | `feasibility_2.json` | **TARGET v2** (어려움·근거 부족이면 override_feasibility와 사유) | B |
| purge-sources | `purge_sources` `:457` → `Corpus.purge` (`corpus.py:76`) | 원문 삭제, 감사 SOURCES_PURGED | 없음 | |
| review-apply, status | `apply_review` `:573`, `status` `:733` | `reviews.json` | | |

### 3.2 B 0차수 기준 재배 (`python -m herb_ai.stage_b.cli`, 재배는 `python -m virtual_farm.run`)

| 명령 | 함수(파일:줄) | 산출 파일 | 승인 종류·버전 | 다음 입력 |
|---|---|---|---|---|
| round0-template --crop | `stage_b/cli.py:46` | `round0_input.draft.json` | 없음 | |
| submit-round0 --file | `StageB.submit_round0` `stage_b/pipeline.py:83` (TARGET v2 필요) → `design.make_plan` `stage_b/design.py:43` (`check_ranges` `:20`) | `round0_plan.json`, 감사 ROUND0_PLAN | **DESIGN v1** | |
| export-config | `export_config` `:103` | `controller_config.json`(export_only), 감사 CONFIG_EXPORTED | 없음 | 연구원이 제어기에 입력 |
| (가상) virtual_farm.run | `run.main` `virtual_farm/run.py:111` → `start_cultivation` `:115` → `run_days` `:139` → `Monitor.check` (`monitor.py:33`) → `_open_event` `:125` | `cultivation.json`, `readings.jsonl`, `virtual_farm_state.json`·`_config.json`·`_variant.json` | **OPERATION_EVENT v1~99** (설정값 복귀만 허용) | |
| (가상) 수확 | `harvest` `:192` → `import_measurements` `:205` | `data/harvest.csv`, `data/gcms.csv`, `data/lock_edits.json` | | |
| import-measurements --harvest --gcms | `import_measurements` `:205` (origin CSV) | 같음 | | |
| lock-data | `lock_data` `:263` → `_lock_bundle` `:242` | `data/lock_bundle.json` | **DATA_LOCK v m** (프로젝트 전역 순번, edits: compound_mappings, exclusions) → 승인하면 `data/locks/v<m>.json` 사본(`:366`) | 분석은 사본만 읽는다 |
| analyze | `analyze` `:297` → `analysis.baseline_report` (`stage_b/analysis.py:150`) → `_measured_baseline` `:330` → `assess_stage2(stage=3)` → 에이전트3 | `baseline_report.json`, `feasibility_3.json`, `interpretation.json` | **TARGET v3** (cultivar_decision CONFIRM / ADJUST_TARGET / STOP) | C DESIGN v2의 앞 승인 |

D 프로젝트(`d/d_input.json` 있음)에서는 B 명령줄이 `REBUILD_COMMANDS`(`stage_b/cli.py:22`: submit-round0, import-measurements, lock-data, analyze)를 종료 코드 2로 거부한다.

### 3.3 C 1차수 대표 논문 조건 재현 (`python -m herb_ai.stage_c.cli`)

| 명령 | 함수(파일:줄) | 산출 파일 | 승인 종류·버전 | 다음 입력 |
|---|---|---|---|---|
| round1-template --crop | `stage_c/cli.py:46-54` (덮어쓰기 보호 없음) | `round1_input.draft.json` | 없음 | |
| propose --file | `StageC.propose_round1` `stage_c/pipeline.py:127` → 에이전트1 S03 → `select.select_conditions` `select.py:57` → `crossover_runs` `:156` → `deterministic_expectations` `:173` → 에이전트2 S18 | `round1_design.json`, 감사 ROUND1_DESIGN | **DESIGN v2** (edits: accept_modifications와 사유, `_apply_edits` `:357`) | |
| 작기 명령 --run K, virtual_farm.run --run K | `run_scope` `:82` → `RunScope` `:41` (`c/run<k>/`, 이상 사건 번호 k×100+n) | `c/run<k>/` 아래 B와 같은 작기 파일 + `round0_plan.json` 참고 사본 | **OPERATION_EVENT v(k×100+n)**, **DATA_LOCK v m** | |
| analyze | `analyze_round1` `:170` → `analysis.analyze_condition` (`stage_c/analysis.py:83`) → 에이전트3 S11 | `round1_report.json`, `round1_judgments.json` | **INTERPRETATION v1** (수정 항목 없음) | |
| update-evidence | `update_evidence` `:255` → `apply_lab_layer` (`evidence_update.py:16`) | `evidence_table.v2.json` | **EVIDENCE_TABLE v2** | |
| save-evidence-v2 | `save_evidence_db_v2` `:263` | `evidence_db.v2.json`, 감사 EVIDENCE_DB_V2_SAVED | (`approved_db_v2` `:276`) | D G0-1 |

D 프로젝트에서는 C 명령줄이 propose, analyze, update-evidence와 작기 명령을 거부한다(`stage_c/cli.py:60-71`). D 프로젝트의 C 작기 명령은 D 명령줄로 한다.

### 3.4 D 2차수 이후 조합 최적화 (`python -m herb_ai.stage_d.cli`)

| 명령 | 함수(파일:줄) | 산출 파일 | 승인 종류·버전 | 다음 입력 |
|---|---|---|---|---|
| d-template --crop [--overwrite] | `stage_d/cli.py:74` | `d_input.draft.json`(프로젝트 루트) | 없음 | |
| next-round [--file] | `StageD.next_round` `stage_d/pipeline.py:710`: G0 게이트 → 탐색 공간(`space.eligible_factors` `:84`, `build_search_space` `:160`) → 등록부(`space.register` `:238`) → 단위·분산(`stats.unit_summaries` `:200`, `pooled_variance` `:266`) → LOD(`acceptance.lod_bound` `:23`, `d_floor` `:28`) → 판정 이력(`analysis.retro_round1` `:810` 또는 `_history` `:974`) → 현 최적(`stop_rule.initial_incumbent` `:135`/`next_incumbent` `:160`) → 대리 모델(`surrogate.fit_surrogate` `:326`) → 후보(`acquire.propose_candidates` `:451`) → 정지 평가(`stop_rule.evaluate` `:285`) → 에이전트2(`_agent2` `:1082`) | `d/d_input.json`(k=2, 803줄에서 기록), `d/treatments.json`, `d/round<k>/surrogate.json`·`retro.json`(k=2)·`next_round.json` | **NEXT_ROUND v k** (meta_option, meta_target, flag_acks, edits; `stop_rule.check_choice` `:516`) | |
| design [--redo] | `propose_design` `:1264` → `layout.youden_runs` (`layout.py:50`) 또는 `confirm_runs` `:72` → `sample_plan` `:90` → `surrogate.predict_point` `:551` | `d/round<k>/design.json` | **DESIGN v k+1** → 승인 뒤 `_register_predictions` `:1408` → `d/ledger.jsonl`(감사 D_LEDGER_REGISTERED) | |
| export-config / import-measurements / lock-data --run n [--force-relock --reason] | `run_scope` `:530` → `DRunScope` `:183` (`_mark_started` `:197`, G-LEDGER) / `_RelockMixin` `:115` | `d/run<n>/` 작기 파일, 감사 D_RUN_STARTED, D_FORCE_RELOCK | **OPERATION_EVENT v(n×100+i)**, **DATA_LOCK v m** | |
| (가상) virtual_farm.run --run n | `DRunScope.start_cultivation` `:236` → `run_plan` `:544` | 같음 | 같음 | |
| analyze | `analyze_round` `:1421` → `Ledger.verify`·`check_gate` (`ledger.py:99·188`) → `analysis.analyze_round` (`stage_d/analysis.py:633`) → 에이전트3 S11 | `d/round<k>/report.json`(에이전트 호출 전에 기록), `judgments.json` | **INTERPRETATION v k** (수정 항목 없음, 다음 차수에 `acceptance_entries` `:783`로 동결) | 다음 next-round |
| handoff | `handoff` `:1537` (`_terminal` `:1484`) | `d/handoff_e.json`(HandoffE), 감사 D_HANDOFF_SAVED | (FINALIZE 승인이 전제) | E |
| stop-report | `stop_report` `:1596` | `d/stop_report.json` 또는 `d/adjust_target.json`, 감사 D_STOP_SAVED | (STOP 또는 ADJUST_TARGET 승인이 전제) | A 절차(목표 조정) |
| ledger-verify, status | `:1629`, `:1866` | 읽기만 | | |

D 명령줄 오류는 `(StageError, ValueError, OSError, ArithmeticError)`를 잡아 종료 코드 1을 낸다(`stage_d/cli.py:171-173`). LLMFailure는 잡지 않는다.

### 3.5 E 확인 재배와 마무리 (설계 초안만)

- 문서: `docs/decisions/stage_e_design.md`, 검수 기록 `docs/reviews/2026-12-13-stage-e-design.md`. 코드는 없다.
- E가 기대는 [D 안정] 접점: `HandoffE`(`domain/round_d.py:726`, validity_inputs의 next_round_review_id·tested_levels_range 키), `AcceptanceEntry`(`:498`), `StopEvaluation`(`:521`), `StageD.verify_terminal`(`stage_d/pipeline.py:1907`, 명령줄 없음), `core/quantity.derive`(E 구현 때 처음 호출), `knowledge/citation.numbers_in`, `agents/common.call`(H10 계약).
- E가 더할 예정인 것: `ReviewRecord`의 GUIDE_RELEASE 종류와 self_authored·second_reviewer 필드(설계 1278·1384줄), `e/e_gate.json` 시작 표시, `virtual_farm/run.py`의 StageE 선택과 `--sensory`(설계 1207줄), 작업별 프롬프트 버전 상수(설계 1387줄).
- 목적 양식 직렬화는 바꾸지 않는다(바꾸면 A~D 승인이 무효가 된다. 설계 136줄).

### 3.6 프로젝트 폴더 파일 지도 (`projects/<ID>/`, 원문은 `corpus/<ID>/`)

| 파일 | 만드는 곳 | 읽는 곳 | 들어가는 검수 해시 |
|---|---|---|---|
| `purpose_form.draft.json` | A form-template | 연구원 | — |
| `purpose_form.json` | `StageA.submit_form` | 모든 단계(`StageA.form` `:108`) | REQUIREMENTS v1, TARGET v3 |
| `publications.json`, `roles.json`, `sources.json` | `add_publication`, `add_source_*`, `search`, `check_retractions` | A | TARGET v1(url), SCREENING v1(후보 서지), EVIDENCE_TABLE v1(철회 상태) |
| `chemotype.json`, `feasibility_1.json` | `run_chemotype`, `feasibility_stage1` | A | TARGET v1 |
| `screening.json`, `reviews/SCREENING_list.csv` | `screen` | A | SCREENING v1 |
| `extraction.json`, `evidence_table.json` | `extract`, `rebuild_evidence_table` | A | EVIDENCE_TABLE v1 |
| `evidence_db.json` | `save_evidence_db` | B·C·D(`_approved_db` `:434`) | TARGET v2(근거 DB 승인 ID), EVIDENCE_TABLE v2 |
| `feasibility_2.json` | `feasibility_stage2` | B | TARGET v2 |
| `round0_input.draft.json` | B round0-template | 연구원 | — |
| `round0_plan.json` | `submit_round0` | B, C·D 작기 계획 | DESIGN v1 |
| `controller_config.json` | `export_config` | 연구원 | (D 작기는 source_approval 기록) |
| `cultivation.json`, `readings.jsonl` | `start_cultivation`, `run_days` | B 감시, C·D 시작 판단 | OPERATION_EVENT(대기 사건) |
| `virtual_farm_state.json`, `virtual_farm_config.json`, `virtual_farm_variant.json` | `VirtualLab`, `virtual_farm/run.py` | 가상 시설 | — |
| `data/harvest.csv`, `data/gcms.csv`, `data/lock_edits.json`, `data/lock_bundle.json` | `import_measurements`, `lock_data`, `_apply_edits` | 잠금 | DATA_LOCK |
| `data/locks/v<m>.json` | `StageB.apply_review`(DATA_LOCK 승인) | B·C·D 분석(사본만) | (`_snapshot` `:288`으로 대조) |
| `baseline_report.json`, `feasibility_3.json`, `interpretation.json` | B analyze | C·D | TARGET v3 |
| `round1_input.draft.json` | C round1-template | 연구원 | — |
| `round1_design.json` | `propose_round1`, `_apply_edits` | C 작기, D | DESIGN v2 |
| `c/run<k>/…` | RunScope(B와 같은 파일 구성) | C·D 분석 | OPERATION_EVENT, DATA_LOCK |
| `round1_report.json`, `round1_judgments.json` | `analyze_round1` | C 근거 갱신, D 소급 | INTERPRETATION v1 |
| `evidence_table.v2.json`, `evidence_db.v2.json` | `update_evidence`, `save_evidence_db_v2` | D(`approved_db_v2`) | EVIDENCE_TABLE v2, NEXT_ROUND(근거 DB v2 내용 해시) |
| `d_input.draft.json` | D d-template | 연구원 | — |
| `d/d_input.json` | `next_round`(k=2) | D 전체. **D 시작 표시**(4곳에서 따로 확인) | NEXT_ROUND |
| `d/treatments.json` | `next_round`, `_apply_next_round_edits` | D | NEXT_ROUND(first_round ≤ k 행) |
| `d/round<k>/surrogate.json`, `retro.json`, `next_round.json` | `next_round` | D | NEXT_ROUND v k |
| `d/round<k>/design.json` | `propose_design` | D 작기 | DESIGN v k+1 |
| `d/ledger.jsonl` | `Ledger.append`(DESIGN 승인 뒤) | G-LEDGER, 채점 | INTERPRETATION(ledger_check) |
| `d/run<n>/…` | DRunScope | D 분석 | OPERATION_EVENT, DATA_LOCK |
| `d/round<k>/report.json`, `judgments.json` | `analyze_round` | 다음 차수 | INTERPRETATION v k |
| `d/handoff_e.json`, `d/stop_report.json`, `d/adjust_target.json` | `handoff`, `stop_report` | E, 연구원 | (`verify_terminal`) |
| `reviews.json` | `apply_review` | 모든 승인 판단 | **무결성 검사 없음**(9장 CHN-06) |
| `reviews/<종류>_v<버전>.json` | `_sheet` | 연구원, `apply_review` | — |
| `audit.jsonl` | `AuditLog.append` | 근거 DB 해시 대조 등 | — |
| `provenance.jsonl` | `_log_prov` | 기록용 | — |
| `corpus/<ID>/key=<sha256>/pages.json`, `original.pdf` | `Corpus` | 인용 대조 | TARGET v1·EVIDENCE_TABLE v1(원문 해시 `_check_sources` `:481`) |

---

## 4. 승인 사슬 표

해시 함수는 모두 `core/hashing.py:17` `content_hash`(정규 JSON의 sha256)다. 검수지의 `artifact_hash`와 지금 계산한 해시가 다르면 승인이 무효가 된다.

| 승인(종류 vN) | 검수 대상(해시하는 것) | 앞 승인 | 무효가 되는 조건 | 구현 위치 |
|---|---|---|---|---|
| REQUIREMENTS v1 | `purpose_form.json`(`_dump(form)`) | 없음 | 목적 양식 변경 | `stage_a/pipeline.py:545-546` |
| TARGET v1 | [REQUIREMENTS ID, 규칙 버전, `chemotype.json`, `feasibility_1.json`, 화학형 문헌 url] + 원문 해시 확인 | REQUIREMENTS v1 | 화학형 답·판정·규칙표 버전·url·원문 변경 | `:568-570`, `_PREVIOUS` `:37` |
| SCREENING v1 | [TARGET v1 ID, 후보 서지(retraction_status 제외), `screening.json`] | TARGET v1 | 후보 추가(`add_publication`, `search`), 선별 변경 | `:564-567` |
| EVIDENCE_TABLE v1 | [SCREENING ID, `extraction.json`, `evidence_table.json`, 철회 상태] + 원문 해시 | SCREENING v1 | 추출·표·철회 상태 변경(NOT_CHECKED↔NONE 포함, 9장 CHN-04) | `:558-562` |
| (근거 DB v1) | `evidence_db.json` 내용 해시를 감사 EVIDENCE_DB_SAVED와 대조 | EVIDENCE_TABLE v1 | 근거 DB 파일 변경, 표 승인 변경 | `save_evidence_db` `:403`, `_approved_db` `:434` |
| TARGET v2 | [근거 DB 승인 ID, DB의 근거 표, `feasibility_2.json`] | 근거 DB(EVIDENCE_TABLE v1) | 판정·근거 DB 변경 | `:552-554` |
| DESIGN v1 | {TARGET v2 ID, 계획} + 시작한 설계와 같은지 | TARGET v2 | 계획 변경. 재배 시작 뒤 재승인 거부(가상 시설 `started` 기준만, CHN-01) | `stage_b/pipeline.py:376-378`, `approved` `:350`, `_check_sheet` `:395` |
| OPERATION_EVENT vN (B 1~99, C k×100+n, D n×100+i) | 열린 대기 사건(이상, 보정안) | 작기 범위의 DESIGN | 사건이 닫히거나 바뀜. 보정안은 승인 설정값 복귀만 | `stage_b/pipeline.py:379-384`, `_check_sheet` `:395`, 범위 `stage_c/pipeline.py:62`, `StageD.review_owner` `:1730` |
| DATA_LOCK vM (전역 순번) | 잠금 묶음(`_lock_bundle` 재계산 == `data/lock_bundle.json`) | 작기 DESIGN(design_review_id) | 자료·수정·**지금 성분 사전**이 바뀜(CHN-05) | `stage_b/pipeline.py:385-389`, `_lock_bundle` `:242`, `_snapshot` `:288` |
| TARGET v3 | {잠금 승인 ID, 목적 양식, `baseline_report.json`, `feasibility_3.json`, `interpretation.json`(provenance.started_at 포함)} | DATA_LOCK(0차수) | 재분석(LLM 호출 시각이 바뀜, CHN-03), 재잠금 | `stage_b/pipeline.py:344-347` |
| DESIGN v2 | {TARGET v3 ID(CONFIRM이어야 함), `round1_design.json`} + 시작 작기의 승인 ID 일치 | TARGET v3 | 설계 변경, TARGET v3 재결정, 작기 시작 뒤 재승인 | `stage_c/pipeline.py:287-291`, `approved` `:306-317`, `_check_sheet` `:342` |
| INTERPRETATION v1 | {DESIGN v2 ID, 작기별 잠금 승인 ID, `round1_report.json`, `round1_judgments.json`} | DESIGN v2, 각 DATA_LOCK | 재분석·재잠금 | `stage_c/pipeline.py:292-296` |
| EVIDENCE_TABLE v2 | {INTERPRETATION v1 ID, 근거 DB v1 승인 ID, `evidence_table.v2.json`} | INTERPRETATION v1 | 근거 갱신 | `stage_c/pipeline.py:297-301` |
| (근거 DB v2) | `evidence_db.v2.json`, 감사 EVIDENCE_DB_V2_SAVED, v1 해시 | EVIDENCE_TABLE v2 | 파일 변경 | `stage_c/pipeline.py:263·276` |
| NEXT_ROUND v k (k≥2) | {앞 INTERPRETATION ID(k=2면 v1), EVIDENCE_TABLE v2 ID, 근거 DB v2 내용 해시(saved_at·supersedes.hash 제외), TARGET v3 ID, `d/d_input.json`, 잠금 승인 ID, 등록부(first_round ≤ k), `next_round.json`, `surrogate.json`, k=2면 `retro.json`, k≥3면 DESIGN v k ID} | INTERPRETATION v(k-1) 또는 v1, NEXT_ROUND v(k-1)이 CONTINUE 계열 | 위 항목 변경. D 입력 변경(d_input_hash) | `stage_d/pipeline.py:1641-1643`, `_db_v2_hash` `:1668`, `_next_round_artifact` `:1677`, `_check_sheet` `:1766` |
| DESIGN v k+1 (≥3) | {NEXT_ROUND v k ID, `design.json`(next_round_review_id 일치)} + 시작 작기 승인 ID | NEXT_ROUND v k(CONTINUE·CONFIRM_ROUND) | 설계 변경, 작기 시작 뒤 재승인. 승인 뒤 원장 등록(실패해도 승인은 남음, CHN-07) | `:1644-1654`, `_approved` `:1720-1722`, `apply_review` `:1744`, `_precheck_ledger` `:1820` |
| INTERPRETATION v k (≥2) | {DESIGN v k+1 ID, 잠금 승인 ID, `report.json`, `judgments.json`, 원장 게이트 결과} | DESIGN v k+1 | 재분석·재잠금·원장 변조 | `:1655-1662` |
| 없는 승인 | NEXT_ROUND v1, EVIDENCE_TABLE v≥3, TARGET v≥4 | — | 늘 무효 | `:1663-1664`, `:1723` |

사슬 요약: REQUIREMENTS v1 → TARGET v1 → SCREENING v1 → EVIDENCE_TABLE v1 → 근거 DB → TARGET v2 → DESIGN v1 → (OPERATION_EVENT, DATA_LOCK) → TARGET v3 → DESIGN v2 → (작기별 OPERATION_EVENT, DATA_LOCK) → INTERPRETATION v1 → EVIDENCE_TABLE v2 → 근거 DB v2 → NEXT_ROUND v2 → DESIGN v3 → (D 작기) → INTERPRETATION v2 → NEXT_ROUND v3 → … → 종료 산출물.

재생성·재반영을 막는 장치와 그 범위:

| 장치 | 위치 | 켜지는 조건 | 빈틈 |
|---|---|---|---|
| 같은 검수지 재반영 멱등 처리 | `stage_a/pipeline.py:654-671` (`_same_decision`) | `d/d_input.json`이 있을 때만(`:661`) | B·C 프로젝트에서는 꺼져 있다(CHN-02) |
| B 명령줄 재생성 거부 | `stage_b/cli.py:22·55` | D 시작 표시 | review-apply, export-config는 막지 않는다 |
| C 명령줄 재생성 거부 | `stage_c/cli.py:26·60-71` | D 시작 표시 | save-evidence-v2, review-apply는 막지 않는다 |
| A 명령줄 | — | **없음** | ROB-02 |
| `StageD._guard_upstream` | `stage_d/pipeline.py:490` (감싸는 곳 `:505-527`) | D 프로젝트 | submit_round0, propose_round1, run_chemotype, screen, extract, check_retractions를 덮지 않는다 |
| `StageD._guard_later`, `_relock_policy`, `_relock_blocked` | `:480`, `:121`, `:1856` | 뒤 차수 활동, 해석 승인 | 결정이 다른 앞 단계 검수 재반영은 막지 않는다(STR-02) |
| D 작기 시작 기록 | `DRunScope._mark_started` `:197` | D 작기 | B·C는 가상 시설 `started`만 본다(CHN-01, STR-03) |

---

## 5. 모듈별 참조

줄 수는 기준 커밋 기준이다. "시험"은 직접 시험 파일이고, 괄호 안은 간접 시험이다.

### 5.1 core

| 모듈(줄) | 역할 | 핵심 함수·클래스(줄) | 읽고 쓰는 파일 | 시험 |
|---|---|---|---|---|
| `core/audit.py` (28) | 감사 기록 jsonl | `utcnow` 10, `AuditLog` 14, `.append` 19(default=str), `.read` 25(깨진 줄이면 전체 실패) | `audit.jsonl` | 직접 없음 (`test_stage_a_e2e`, `test_stage_d_more`) |
| `core/hashing.py` (26) | 정규 JSON과 sha256 | `canonical_json` 11(최상위 BaseModel만 dump, 나머지 default=str), `content_hash` 17, `file_sha256` 21 | 임의 파일 읽기 | `test_stage_c`, `test_stage_d`, `test_stage_d_review_fixes_b` |
| `core/quantity.py` (73) | 값 구분 7종과 파생 규칙 | `ValueKind` 13, `KIND_STRENGTH` 23, `_REQUIRED_PREFIX` 33, `Quantity` 40(근거 ID 접두어 검사 50, allow_inf_nan 없음), `derive` 59 | — | 직접 없음. `derive` 호출처 0곳 |

### 5.2 domain

| 모듈(줄) | 역할 | 핵심(줄) | 직렬화 대상 | 시험 |
|---|---|---|---|---|
| `domain/catalog.py` (154) | 질문 카탈로그·작물 프로파일 모양 | `Question` 18, `CompoundEntry` 33, `CautionCompound` 40, `TransferRule` 46, `FeasibilityRules` 53, `CertaintyRules` 64, `RuleTable` 72, `CriteriaCatalog` 94(`_check` 113, `question` 128, `questions_for` 131, `compound_by_name` 134, `aroma_outcomes` 141), `CropProfile` 145 | `knowledge/criteria/*.json`, `crops/*.json` | `test_rules_feasibility`, `test_architecture` |
| `domain/feasibility.py` (46) | 실현 가능성 판정 계약 | `Verdict` 14, `CompoundFeasibility` 17, `FeasibilityAssessment` 31 | `feasibility_1/2/3.json` | `test_rules_feasibility`, `test_stage_b_review` |
| `domain/literature.py` (175) | 문헌 계약 | `QuoteStatus` 17, `AnswerItem` 24, `CriterionAnswer` 37(value: float\|str), `Publication` 57, `ScreeningDecision` 74, `ScreeningResult` 81, `ExperimentRecord` 91, `DataLayer` 102, `Certainty` 109, `CERTAINTY_ORDER` 116, `ExperimentAssessment` 119, `EvidenceCell` 137, `EvidenceBundle` 158 | `publications.json` 등 A 산출물, `evidence_*.json` | `test_rules_feasibility`, `test_citation_grounding`, `test_search_parse`, `test_stage_a_e2e`, `test_stage_c` |
| `domain/purpose.py` (91) | 목적 양식(REQUIREMENTS 대상) | `TargetCompound` 14(가중치만 allow_inf_nan=False), `TargetAroma` 21(`_composition` 30), `ObjectiveWeights` 38, `ControlRange` 51(`_order` 60, variable 검사 없음), `AcceptanceCriteria` 66, `PurposeForm` 79 | `purpose_form.json` | `test_rules_feasibility` 외 B·C·D 시험 다수 |
| `domain/review.py` (71) | 승인 기록 | `ReviewKind` 32, `Decision` 34, `MetaOption` 35, `META_OPTIONS` 36, `_NEXT_ROUND_DEFAULTS` 40, `ReviewRecord` 43(actor HUMAN·SIMULATED 같은 효력), `_omit_default_next_round_fields` 65 | `reviews.json` | `test_stage_d_stats` |
| `domain/round0.py` (245) | B 계약 | `_M` 14(allow_inf_nan=False), `ShelfSpec` 18, `FacilityLayout` 24, `Setpoints` 46, `VARIABLES` 59, `RANGE_KEYS` 62, `MonitorBand` 66, `MeasurementProtocol` 80(quant_basis를 읽는 코드 없음), `Round0Input` 93, `PlantSlot` 115, `Round0Plan` 123(`setpoint_for` 154), `Reading` 160, `Anomaly` 169, `CorrectionProposal` 180(`_only_restore` 190은 사유만 검사), `HarvestRow` 196, `GcmsRow` 204, `CompoundStats` 215, `BaselineReport` 230 | 0차수 입력·계획·잠금·보고서 | `test_stage_b`, `test_stage_b_review`, C·D 시험 |
| `domain/round1.py` (171) | C 계약 | `_M` 16(allow_inf_nan 없음), `FactorVariable` 20, `Round1Input` 36(desirability 형 없는 dict), `FactorCandidate` 52, `SelectedCondition` 62, `CrossoverRun` 77, `Modification` 85, `ExpectedOutcome` 97, `Round1Design` 108, `EffectEstimate` 124, `ConditionResult` 137, `Round1Report` 152, `JudgmentRecord` 163 | `round1_*.json` | `test_stage_c`, D 시험 |
| `domain/round_d.py` (739) | D 계약(모든 계수 예시값) | 결과 이름 20, `VARIANCE_CLASSES` 26, `variance_class` 34, `_M` 43, `TrustRegionSpec` 55, `SurrogatePriorSpec` 72, `VariancePriorSpec` 83, `StopRuleSpec` 107, `SafetyCondition` 130(`holds` 142), `SafetyRule` 155, `StageDInput` 168(검사 213·223·229), `TreatmentRecord` 247, `SearchDimension` 268, `SearchSpace` 303, `TrustBox` 325, `UnitSummary` 340, `VarianceEstimate` 363, `Interval` 386, `OutcomePosterior` 403, `ControlBaseline` 420, `SurrogateSnapshot` 426, `CandidateScore` 445, `RoundModification` 465, `RoundExpectation` 480, `AcceptanceEntry` 498, `StopRuleCheck` 514, `StopEvaluation` 521, `RoundArm` 546, `DRun` 563, `NextRoundProposal` 570, `LedgerPrediction` 597, `RoundDesign` 622, `RoundEffect` 643, `RoundComparison` 655, `ArmRoundResult` 668, `RoundReport` 690, `RoundJudgmentRecord` 712, `HandoffE` 726 | `d/` 아래 모든 JSON | D 시험 11개 파일 |

### 5.3 knowledge, feasibility

| 모듈(줄) | 역할 | 핵심(줄) | 파일·네트워크 | 시험 |
|---|---|---|---|---|
| `knowledge/catalogs.py` (28) | 카탈로그·프로파일 적재(lru_cache) | `DATA_DIR` 10, `load_catalog` 14, `load_crop_profile` 20, `list_crop_profiles` 27 | `criteria/<id>.json`, `crops/<id>.json` | `test_rules_feasibility`, `test_architecture` 외 |
| `knowledge/criteria/` (1137줄 데이터) | 카탈로그 `basil-screening-2.2`(rule_version basil-rules-2.2.1) | 53문항, 용어, 성분 사전 14(정유 함량 eo_total 포함), 규칙 18키 | 읽기 전용 | `test_rules_feasibility` |
| `knowledge/crops/` (7) | 작물 프로파일 하나 | `OCIMUM_BASILICUM__GENOVESE.json` | 읽기 전용 | `test_architecture` |
| `knowledge/templates/` (124) | 입력 양식 틀 4개 | purpose_form, round0, round1, stage_d(`stage_d/pipeline.py:349`가 부작용 규칙 기준으로 다시 읽음) | 복사 원본 | B·C·D 시험 |
| `knowledge/citation.py` (91) | 인용 대조·숫자 추출 | `_symbols` 22, `normalize` 29, `parse_page` 38, `find_pages` 45, `verify_quote` 64, `_NUM` 73, `numbers_in` 76(쉼표→소수점 80), `value_in_quote` 86(상대오차 1%, 예시) | — | `test_citation_grounding` |
| `knowledge/corpus.py` (91) | 원문 저장소 | `SourceText` 18, `Corpus` 27(`dir_for` 31, `add_pdf` 42, `add_text` 58, `get` 69, `purge` 76) | `corpus/<ID>/key=<sha256>/` | `test_stage_a_e2e` |
| `knowledge/criteria.py` (553) | 규칙표 엔진 | `RISK_ORDER` 23, `publication_experiment_id` 26, `AnswerIndex` 33(`all` 42, `first` 48, `answer` 52), `screen_decision` 59, `classify_species` 98, `compute_chemotype` 112, `chemotype_from_values` 135, `data_layer` 150, `experiment_risk` 161, `transfer_weight` 184, `stage_label` 191, `assess_experiment` 203, `_level_value` 253, `build_cells` 262, `evidence_distance` 349, `EvidenceTable` 367, `_pool` 381, `build_evidence_table` 426, `_certainty` 485, `_flags` 518 | — | `test_rules_feasibility`, `test_stage_a_e2e`, `test_stage_c` |
| `knowledge/groups.py` (79) | 연구 그룹 판정 | `author_key` 17, `_UF` 32, `assign_groups` 48 | — | `test_search_parse` |
| `knowledge/search.py` (208) | 검색·병합·철회·OA | `USER_AGENT`/`TIMEOUT` 20, `SearchUnavailable` 24, `_get` 28, `normalize_doi` 37, `publication_key` 44, `build_query` 53, `parse_openalex` 70, `search_openalex` 89, `parse_europepmc` 97, `search_europepmc` 115, `parse_pubmed_xml` 123, `search_pubmed` 148, `merge_results` 160, `crossref_status` 189, `download` 203 | 네트워크: OpenAlex, Europe PMC, PubMed, Crossref, OA PDF | `test_search_parse` (실제 네트워크 시험 없음) |
| `feasibility/assess.py` (274) | 1·2·3차 판정 | `CultivarBaseline` 23, `build_cultivar_baseline` 35, `_rule_values` 83, `_per_compound` 90, `_induction_evidence` 107, `_rf1` 120, `assess_stage1` 134, `_clr` 154, `movable_shifts` 160, `_mean_shift` 187, `assess_stage2` 209 | — | `test_rules_feasibility`, `test_stage_b_review` |

### 5.4 llm, agents (6장에 대응표)

| 모듈(줄) | 역할 | 핵심(줄) | 시험 |
|---|---|---|---|
| `llm/client.py` (74) | 모드·키·실패 예외·출처 | `LLMMode` 14, `MODEL_ID` 15, `EFFORT_BY_TASK` 16, `LLMFailure` 19(Exception 직계), `Provenance` 25, `LLMClient` 45, `resolve_api_key` 52, `anthropic_available` 56, `select_mode` 64, `now` 73 | `test_architecture::test_mode_selection`, `test_api_key_masked` |
| `llm/claude_client.py` (75) | 실제 API | `ClaudeClient` 15(`__init__` 18, `__repr__` 29 키 가림, `_call` 32, `structured` 41) | `test_architecture`(repr만), `tests/live_api/*` |
| `llm/mock_client.py` (295) | 규칙 기반 모의 | `MockLLMClient` 21(`register` 29, `structured` 32), `_keyword_screen` 81, `_template_interpretation` 112, `_rule_factors` 147, `_rule_agent2` 165, `_template_judgment` 175, `_rule_round_agent2` 201, `_template_round_judgment` 275 | 모의를 쓰는 모든 시험 |
| `llm/schemas.py` (218) | 출력 스키마 | `FORBIDDEN_FIELD_NAMES` 12, `_Strict` 22, `AnswerItemOut` 28, `AnswerOut` 37, `complete_draft` 52, 작업별 스키마(6장), `_StrictNum` 148, `StrictNumber` 154, `SCHEMAS` 201, `schema_field_names` 207 | `test_architecture`, `test_stage_d_agents` |
| `llm/prompts.py` (160) | 시스템 프롬프트 | `PROMPT_VERSION` 13("stage-a-1.1" 공용), `_COMMON` 15, `SYSTEM_PROMPTS` 30, `prompt_hash` 120, `catalog_payload` 124, `render_input` 154, `render_pages` 159 | `test_stage_d_agents::test_round_prompts_speak_of_nth_round_and_combinations` |
| `llm/grounding.py` (526) | 결정론 검증기 | 6장 표 | `test_citation_grounding`, `test_stage_b(_review)`, `test_stage_c`, `test_stage_d_agents`, `test_stage_d_review_fixes_b` |
| `agents/common.py` (23) | C·D 공용 호출 | `call` 10 | `test_stage_d_agents`, `test_stage_d_review_fixes_b` |
| `agents/agent1_research.py` (150) | 에이전트1 | `RETRY_REASONS` 21, `_retryable` 25, `_prov` 29, `screen_publication` 38, `extract_publication` 54, `_check_draft` 85, `_key` 106, `_merge_retry` 110, `propose_factor_candidates` 130 | `test_citation_grounding` (A·C 흐름) |
| `agents/agent2_decision.py` (109) | 에이전트2 | `propose_modifications` 21, `_mod_id` 55, `_exp_id` 60, `propose_round_modifications` 66 | 직접 import 없음(`test_stage_c`, `test_stage_d_agents` 경유) |
| `agents/agent3_analysis.py` (167) | 에이전트3 | `EFFORT` 18, `number_table` 21, `draft_baseline_interpretation` 44, `draft_judgments` 75, `_get` 107, `_significant` 114, `draft_round_judgments` 118 | `test_stage_b`, `test_stage_c`, `test_stage_d_agents` |

### 5.5 stage_a, stage_b

| 모듈(줄) | 역할 | 핵심(줄) | 읽고 쓰는 파일 | 시험 |
|---|---|---|---|---|
| `stage_a/pipeline.py` (802) | A 흐름, 승인 기반 클래스 | `_PREVIOUS` 37, `_EDIT_KEYS` 43, `_D_STARTED_MARK` 48, `StageError` 51, `_dump` 55, `table_to_json` 65, `table_from_json` 71, `StageA` 81(`__init__` 82 폴더 생성, `_write` 99 직접 덮어쓰기, `_log_prov` 102, `approved` 131, `_require` 145, 메서드는 3.1, `_sheet` 515, `_artifact` 538, `_current_artifact_hash` 542, `apply_review` 573, `_review_extra` 650, `_same_decision` 654, `_check_sheet` 673, `_apply_edits` 676, `status` 733), `_next_round_fields` 762, `fill_sheet` 784 | 3.6의 A 파일, corpus, 네트워크 | `test_stage_a_e2e`, B·C·D 시험 |
| `stage_a/cli.py` (105) | A 명령줄 | `make_client` 19, `main` 28(except StageError, ValueError → 2) | 틀 복사 | 직접 없음 |
| `stage_b/pipeline.py` (467) | B 흐름, 작기 실행 일반화 | `CultivationAdapter` 30, `HARVEST_FIELDS` 42, `_write_rows` 46, `_read_rows` 54, `StageB` 68(`_r` 75, `submit_round0` 83, `plan` 97, `export_config` 103, `_cult` 111, `start_cultivation` 115, `_open_event` 125, `run_days` 139, `_decision` 186, `harvest` 192, `import_measurements` 205, `_lock_bundle` 242, `lock_data` 263, `data_lock` 281, `_snapshot` 288, `analyze` 297, `_measured_baseline` 330, `_target3_artifact` 344, `approved` 350, `apply_review` 366, `_artifact` 375, `_check_sheet` 395, `_apply_edits` 427, `status` 457) | 3.6의 B 파일 | `test_stage_b`, `test_stage_b_review` |
| `stage_b/design.py` (107) | 계획(결정론) | `DesignError` 16, `check_ranges` 20, `make_plan` 43, `controller_config` 93 | — | `test_stage_b`, `test_stage_d_space` |
| `stage_b/monitor.py` (69) | 이상 감시 | `_tol` 14, `Monitor` 20(`state` 30, `check` 33), `propose_correction` 64 | — | `test_stage_b_review`, `test_stage_c` |
| `stage_b/analysis.py` (210) | 기준 데이터 계산 | `map_compounds` 21, `validate_measurements` 38, `completeness` 67, `_anova` 86, `_edge_effect` 106, `shelves_needed` 115, `_stats` 126, `baseline_report` 150(검출 판정 165) | — | `test_stage_b`, `test_stage_b_review`, `test_stage_d_stats` |
| `stage_b/cli.py` (85) | B 명령줄 | `KINDS` 21, `REBUILD_COMMANDS` 22, `main` 25(→ 2) | 틀 복사 | `test_stage_d_review_fixes_b`(D 거부만) |

### 5.6 stage_c

| 모듈(줄) | 역할 | 핵심(줄) | 시험 |
|---|---|---|---|
| `stage_c/analysis.py` (163) | C 효과·재현·판정 | `MIN_SAMPLE_SHARE` 23, `t_quantile` 26, `fit_treatment` 35, `_aitchison` 55, `_geo` 65, `desirability` 70, `analyze_condition` 83(대체값 100, 재현 103-113), `score_expectations` 146 | `test_stage_c`, `test_stage_d_stats`, `test_stage_d_model`, `test_stage_d_rules` |
| `stage_c/select.py` (190) | 조건 선택 | `MIN_GROUPS` 30, `_num` 33, `lab_range` 40, `TANK_KEYS` 48, `convert` 51, `select_conditions` 57(상한 문장 151), `crossover_runs` 156, `deterministic_expectations` 173 | `test_stage_c` |
| `stage_c/evidence_update.py` (45) | 연구실 층 근거 갱신 | `apply_lab_layer` 16 | `test_stage_c`(REPRODUCED만) |
| `stage_c/pipeline.py` (406) | C 흐름 | `DB_V2` 38, `RunScope` 41(`plan` 53, `approved` 56, `_check_sheet` 62, `export_config` 67), `StageC` 73(`design` 76, `run_scope` 82, `_started_runs` 88, `run_plan` 99, `propose_round1` 127, `analyze_round1` 170, `_plant_conc` 218(검출 판정 230), `_plant_rows` 235, `update_evidence` 255, `save_evidence_db_v2` 263, `approved_db_v2` 276, `_artifact` 286, `approved` 306, `review_owner` 322, `apply_review` 335, `_check_sheet` 342, `_apply_edits` 357, `status` 381), `expected_pct` 405(사용처 없음) | `test_stage_c`, D 시험 |
| `stage_c/cli.py` (104) | C 명령줄 | `KINDS` 23, `RUN_COMMANDS` 25, `REBUILD_COMMANDS` 26, `main` 29(→ 2) | `test_stage_d_review_fixes_b` |

### 5.7 stage_d (D 재검수로 바뀔 수 있음)

| 모듈(줄) | 역할 | 핵심(줄) | 시험 |
|---|---|---|---|
| `stage_d/space.py` (531) | 요인 공간·등록부·하드 필터 | `FILTERS` 36, `DEFAULT_ROOM_KEYS` 40, `on_step` 49, `snap` 57, `room_keys` 72, `eligible_factors` 84(문장 의존 147), `build_search_space` 160, `to_z`/`from_z` 201/209, `full_setpoints` 217, `setting_key` 224, `round_setpoints` 233, `register` 238, `in_space_ids` 278, `levels_for_trust` 294, `update_radius` 309, `trust_box` 323, `grid` 364, `setpoint_problems` 394, `extrapolation` 415, `changed_factors` 428, `near_boundary` 438, `point_blocks` 449 | `test_stage_d_space`, `test_stage_d_rules`, `test_stage_d_model`, `test_stage_d_agents` |
| `stage_d/layout.py` (117) | 배치 | `LAYOUT_SEED_STRIDE` 21, `layout_seed` 24, `_check` 29, `youden_layout` 40, `youden_runs` 50, `confirm_runs` 72, `sample_plan` 90, `planned_counts` 110, `plan_hash` 115 | `test_stage_d_space`, `test_stage_d_rules` |
| `stage_d/stats.py` (501) | 통계 도구 | `betainc_regularized` 54, `t_cdf` 68, `t_quantile_exact` 83, `t_interval` 108, `OlsFit` 117, `design_matrix` 134, `fit_ols` 146, `contrast` 181, `cell_multiplier` 189, `unit_summaries` 200(대체 236), `_unit_design` 248, `pooled_variance` 266, `OutcomeRoundFit` 343, `RoundFit` 363, `shelf_effects` 388, `round_fit` 402, `cholesky_jitter` 469, `draw_mvt` 489 | `test_stage_d_stats`, `test_stage_d_model` |
| `stage_d/acceptance.py` (138) | 합격 판정 | `aitchison` 20, `lod_bound` 23, `d_floor` 28, `d_floor_infimum` 42, `_clr_sq_terms` 60, `distance_dominance` 70, `hold_reason` 82, `control_intensity` 101, `acceptance_status` 106 | `test_stage_d_stats`, `test_stage_d_review_fixes_a` |
| `stage_d/surrogate.py` (713) | 대리 모델(판정에 쓰지 않음) | `basis_names` 53, `phi` 61, `build_cells` 81, `_projected_weights` 160, `_posterior` 179, `fit_outcome` 206, `literature_prior` 226, `pooled_control_baseline` 274, `fit_surrogate` 326, `refit` 406, `draw_coefficients` 417, `desirability_array` 478, `metrics_from` 488, `predict_point` 551, `loso` 613, `condition_on` 679 | `test_stage_d_model` |
| `stage_d/acquire.py` (551) | 후보 채점·선택 | 상수 36-42, `base_setpoints` 49, `summarize_samples` 94, `score_points` 118, `choose` 246, `ranking` 285, `second_candidate` 300, `sensitivity` 333, `mde_report` 394, `propose_candidates` 451(LinAlgError만 MODEL_FAILED 498-506) | `test_stage_d_model` |
| `stage_d/stop_rule.py` (567) | 현 최적·정지 규칙 0~6 | 상수 26-38, `setting_summary` 56, `incumbent_status` 102, `initial_incumbent` 135, `next_incumbent` 160, `measured_meets` 225, `budget_inputs` 231, `_budget` 241, `evaluate` 285(AssertionError 471), `allowed_options` 476, `check_choice` 516 | `test_stage_d_rules`, `test_stage_d_review_fixes_a` |
| `stage_d/ledger.py` (289) | 예측 원장 | 상수 28-33, `predictions_hash` 36, `Ledger` 64(`verify` 99, `append` 142, 추가 쓰기 182-184, `check_gate` 188), `score` 219, `calibration` 266 | `test_stage_d_space`, `test_stage_d_review_fixes_a` |
| `stage_d/analysis.py` (1007) | 차수 판정 측정 모형 | 상수 50-59, `_targets` 64(목표 > 0만), `distance_interval` 116, `_block` 197, `_compare` 487, `interaction_check` 563, `analyze_round` 633, `acceptance_entries` 783, `retro_round1` 810, `pooled_desirability` 910, `number_table` 974 | `test_stage_d_rules`, `test_stage_d_review_fixes_a` |
| `stage_d/slots.py` (165) | stage_d 안 유일한 에이전트 접점 | `register_expectations` 29, `_status` 32, `agent2_round` 41, `agent3_round` 59, `room_factor_codes` 75, `slot_table` 82, `point_checker` 111, `judgment_inputs` 131 | `test_stage_d_agents`, `test_stage_d_rules` |
| `stage_d/pipeline.py` (1910) | D 흐름과 승인 | 상수 49-67, `_now_us` 80, `_command` 85, `_unique_registry` 98, `_RelockMixin` 115, `CRunScope` 175, `DRunScope` 183(`_mark_started` 197, `start_cultivation` 236, `export_config` 242), `StageD` 263: `d_input` 296, `_safety_rules_vs_template` 344, `_current_round` 397, `_run_starts` 406, `_round_gate` 433, `_guard_later` 480, `_guard_upstream` 490, `run_scope` 530, `run_plan` 544, `_check_point` 594, `_unit_rows_raw` 633(검출 판정 653), `_detect_share` 696, `next_round` 710, `_history` 974, `_continue_arms` 1046, `_agent2` 1082, `_apply_next_round_edits` 1123, `propose_design` 1264, `_register_predictions` 1408, `analyze_round` 1421, `_terminal` 1484, `handoff` 1537, `stop_report` 1596, `ledger_verify` 1629, `_artifact` 1641, `approved` 1706, `apply_review` 1744, `_check_sheet` 1766, `_relock_downstream` 1837, `status` 1866, `verify_terminal` 1907 | `test_stage_d`, `test_stage_d_more`, `test_stage_d_integration`, `test_stage_d_review_fixes_a/b` |
| `stage_d/cli.py` (178) | D 명령줄 | `KINDS` 35, `RUN_COMMANDS` 37, `LLM_COMMANDS` 38, `COMMANDS` 39, `_parser` 51, `_template` 74, `_run_command` 93, `_review` 120, `main` 131(없는 프로젝트 거부, → 1) | `test_stage_d_more`, `test_stage_d_integration`, `test_stage_d_review_fixes_b` |

### 5.8 virtual_farm, tools

| 모듈(줄) | 역할 | 핵심(줄) | 파일 | 시험 |
|---|---|---|---|---|
| `virtual_farm/lab.py` (363) | 가상 시설 | `TRUTH_DIR` 29, `FAULT_VAR` 32, `EXTENSION_KEYS` 35, `TruthVariantError` 42, `_deep_merge` 46, `_check_extensions` 63, `variant_path` 118, `list_variants` 124, `load_truth` 130, `truth_hash` 157, `VirtualLab` 168(`start` 198, `step_day` 218, `apply_correction` 263, `harvest` 272) | `truth/`, `virtual_farm_state.json` | `test_virtual_farm_variants` 외 |
| `virtual_farm/run.py` (173) | 가상 재배 명령 | `VARIANT_FILE`/`CONFIG_FILE` 31, `check_truth_variant` 45, `check_facility_seed` 77, `record_truth_variant` 98, `main` 111 | `virtual_farm_*.json` | `test_virtual_farm_variants`(0차수는 `_FakeStage`), D 시험(--run) |
| `virtual_farm/truth/*.json` (65 + 변형 4개 69) | 숨은 정답(가정값) | treatment_response, 변형 V0~V3 | 읽기 전용 | `test_virtual_farm_variants` |
| `tools/check_concept_terms.py` (75) | 옛 개념 표현 검사 | `OLD_TERMS` 16, `HISTORY_MARKERS` 24, `SKIP_DIRS` 26, `frozen_ranges` 31, `scan` 43, `main` 66 | 저장소 읽기 | 없음 |
| `tools/oc_stage_d.py` (729) | D 운영 특성 시뮬레이션 | `make_form` 133, `build_base` 182, `Truth` 220, `arm_coverage` 332, `run_rep` 391, `wilson` 496, `summarize` 510, `main` 631 | 임시 폴더, `--out` | 없음 |
| `tools/inspect_code.py` (새 파일) | 정적 점검 도구 | 1.2 | 저장소 읽기 | `tests/test_inspect_code.py` |

---

## 6. 에이전트·LLM

### 6.1 작업 대응표

| 작업(task) | 슬롯 | 에이전트·단계 | 스키마(`llm/schemas.py`) | 프롬프트(`llm/prompts.py`) | 호출 함수 | 검증 함수(`llm/grounding.py`) | 사유 코드 | effort |
|---|---|---|---|---|---|---|---|---|
| screen | S01 | 에이전트1, A | `ScreeningDraft` 69(`AnswerOut` 37) | 31 | `agent1_research.screen_publication` 38 | `check_answer` 30 | UNKNOWN_QUESTION, RULE_COMPUTED_QUESTION, CHOICE_OUT_OF_RANGE, TERM_OUT_OF_LIST, FACTOR_OUT_OF_LIST, ITEM_MISSING, ITEM_KEY_MISSING, UNCLEAR_WITHOUT_KIND, UNCLEAR_WITH_VALUE, QUOTE_NOT_FOUND, NUMBER_NOT_NUMERIC, NUMBER_NOT_IN_QUOTE | low |
| extract | S02 | 에이전트1, A(CHEMOTYPE·EXTRACT) | `ExtractionDraft` 78(`ExperimentOut` 73) | 34 | `extract_publication` 54(재추출 1회, `RETRY_REASONS` 21) | `check_answer` 30 | 위와 같음 | medium |
| draft_interpretation | B8 | 에이전트3, B | `InterpretationDraft` 89 | 42 | `agent3_analysis.draft_baseline_interpretation` 44 | `check_interpretation` 92 | INVALID_SENTENCE_ID, UNKNOWN_ID, NUMBER_NOT_IN_TABLE, VERDICT_MISMATCH, CAUSAL_CLAIM, TOO_MANY_REMOVED(> 0.3, 예시), NO_LIMITATION | medium |
| propose_factors | S03 | 에이전트1, C | `FactorProposalDraft` 103 | 56 | `propose_factor_candidates` 130 | `check_factor_proposals` 127 | UNKNOWN_FACTOR, UNKNOWN_OR_EMPTY_BUNDLE, NUMBER_IN_RATIONALE | medium |
| propose_modification | S18 | 에이전트2, C | `Agent2Draft` 125(`ModificationOut` 107, `ExpectationOut` 116; 느슨한 수) | 67 | `agent2_decision.propose_modifications` 21 | `check_agent2` 141 | UNKNOWN_CONDITION, UNIT_MISMATCH, UNGROUNDED_SETPOINT, UNKNOWN_EVIDENCE, OUT_OF_RANGE_SETPOINT, NO_CHANGE, UNKNOWN_OUTCOME | medium |
| draft_judgment | S11 | 에이전트3, C | `JudgmentDraft` 140(`JudgmentOut` 130) | 78 | `draft_judgments` 75 | `check_judgments` 177 | UNKNOWN_OR_DUPLICATE_CONDITION, JUDGMENT_MISMATCH, UNKNOWN_ID, NO_EVIDENCE, COUNTER_EVIDENCE_NOT_STATED, UNKNOWN_NUMBER_ID, NUMBER_NOT_IN_TABLE, CAUSAL_CLAIM | medium |
| propose_round_modification | S18 | 에이전트2, D | `RoundAgent2Draft` 179(`RoundModificationOut` 157, `RoundExpectationOut` 168; `_StrictNum` 148) | 93 | `propose_round_modifications` 66 ← `slots.agent2_round` 41 | `check_round_agent2` 339(`_mod_problem` 295), 등록 `register_round_expectations` 432 | `ROUND_AGENT2_CODES` 225(25개), 필터 대응 `FILTER_REASON` 219, 등록 REGISTERED / NOT_SCORED_CONDITION_MISMATCH | medium |
| draft_round_judgment | S11 | 에이전트3, D | `RoundJudgmentDraft` 197(`RoundJudgmentOut` 184) | 107 | `draft_round_judgments` 118 ← `slots.agent3_round` 59 | `check_round_judgments` 467(`_number_owner_ok` 454) | `ROUND_JUDGMENT_CODES` 237(14개) | medium |

공통 사항:
- `SCHEMAS`(`schemas.py:201`)가 작업 이름과 스키마를 잇는다. 금지 필드(`FORBIDDEN_FIELD_NAMES` 12: approved, execute, command, setpoint, verdict, include, certainty 등)는 시험이 강제한다.
- 입력은 `render_input`(`prompts.py:154`)이 `<data>JSON</data>`로 감싼다. `</data>`를 이스케이프하지 않는다(9장 AIB-11).
- 규칙표가 계산하는 질문(`COMPUTED_BY_RULES` = V3, E4, `grounding.py:17`)에 에이전트가 답하면 무효가 된다.
- 연구원이 고친 답(EVIDENCE_TABLE answer_edits)도 `AnswerOut` + `complete_draft` → `check_answer`로 같은 검증을 거친다(`stage_a/pipeline.py:705-708`).
- 출처 기록 `Provenance`(`client.py:25`)를 만드는 코드가 세 벌이다: `agent1_research._prov` 29, `common.call`, `agent3_analysis` B 경로 61. `started_at`에는 호출이 끝난 뒤의 시각이 들어간다.

### 6.2 모의 클라이언트와 실제 클라이언트

| 항목 | 모의 `MockLLMClient`(`mock_client.py:21`) | 실제 `ClaudeClient`(`claude_client.py:15`) |
|---|---|---|
| 선택 | `select_mode`(`client.py:64`): MOCK이거나, AUTO인데 키·패키지가 없을 때 | CLAUDE이거나, AUTO인데 키와 anthropic이 있을 때. CLAUDE 요청에 키가 없으면 LLMFailure(CONFIG) |
| 응답 | 등록 초안(`register` 29, (task, source_key)) 또는 작업별 규칙 함수 | `beta.messages.parse`, 구조화 출력, 서버 측 대체 모델(fallbacks="default"), `MODEL_ID` "claude-opus-5-5", max_tokens 32000, 2회 시도 |
| 스키마 위반 | LLMFailure(SCHEMA) | **SDK 안 pydantic ValidationError가 그대로 올라온다**. TRUNCATED·REFUSAL·SCHEMA 분기(53-66)는 text 블록이 없을 때만 실행된다(9장 AIB-01) |
| 대체 모델 판정 | — | content의 fallback 블록만 본다(sticky 대체는 못 잡는다, AIB-12) |
| 시험 | 모든 기본 시험 | `tests/live_api/*`(HERB_LIVE_API=1). 오류 경로 시험은 없다 |
| 기본 모드 | 가상 시설 명령 MOCK | A·B·C·D 명령줄 AUTO(키가 있으면 실제 API를 부른다) |

H10("초안 없음"으로 계속하기) 계약: `common.call`(15)과 B 경로(58)는 LLMFailure만 잡아 `(None, None, "H10:kind")`를 돌려준다. 그러면 슬롯 상태가 NO_DRAFT가 되고 검수지는 그대로 열린다. A의 에이전트1에는 이 처리가 없다. 실제 모드의 ValidationError는 ValueError 하위라 B·C 명령줄은 "중단"(종료 코드 2)으로, D 명령줄은 1로 끝난다. D `analyze`는 `report.json`과 감사 기록을 쓴 뒤(1459-1460) 에이전트를 부르므로(1473) judgments.json과 검수지 없이 멈춘다.

---

## 7. 시험 지도

### 7.1 시험 파일별 대상과 수(수집 기준)

| 시험 파일 | 수 | 주 대상 | 비고 |
|---|---|---|---|
| `test_architecture.py` | 11 | 구조 규칙(작물명, LLM import, 동적 실행, 스키마, 키 가림, 모드, virtual_farm 방향) | 8장 S 항목에 빈틈 |
| `test_citation_grounding.py` | 8 | `citation`, `check_answer`, 재추출 | 천 단위 쉼표 시험 없음 |
| `test_rules_feasibility.py` | 9 | `criteria` 선별·V3, `assess` 1·2차, 목적 조성 | |
| `test_search_parse.py` | 5 | 검색 파서·병합·그룹 | 네트워크 없음 |
| `test_stage_a_e2e.py` | 20 | A 종단, 승인 무효화, 원문 삭제 | 도우미 `run_to_evidence`(28)를 B·C·D가 씀 |
| `test_stage_b.py` | 5 | 계획, 분산, 0차수 종단, 가상 시설 재현성 | `CROP`·`INPUT`(21)을 D 시험 전체가 import |
| `test_stage_b_review.py` | 45 | B 검수 회귀 | |
| `test_stage_c.py` | 16 | C 선택·교차·검증·종단 | `apply_lab_layer`는 REPRODUCED만 |
| `test_stage_d.py` | 13 | D 종단(FINALIZE, ADJUST_TARGET, STOP, 변조) | 모듈 범위 고정 장치 `flow`(154)를 다른 모듈이 다시 만든다 |
| `test_stage_d_agents.py` | 14 | D 슬롯·사유 코드·H10 | H10은 LLMFailure 가짜 클라이언트만(377, 479) |
| `test_stage_d_integration.py` | 4 | 12.7 대응표(이름만), V3 종단 | |
| `test_stage_d_model.py` | 28 | 대리 모델·획득 | |
| `test_stage_d_more.py` | 10 | D 확장 종단, 명령줄 흐름 | |
| `test_stage_d_review_fixes_a.py` | 20 | D 검수 수정 회귀 A(통계·정지·안전) | |
| `test_stage_d_review_fixes_b.py` | 32 | D 검수 수정 회귀 B(사슬·견고성·AI 경계) | A 명령줄 재생성 거부는 시험하지 않음(627은 B·C만) |
| `test_stage_d_rules.py` | 26 | D 판정·정지 규칙 진리표 | |
| `test_stage_d_space.py` | 18 | 공간·배치·원장 | |
| `test_stage_d_stats.py` | 22 | D 통계·형식 | `test_unit_summaries_format_and_lod_substitution`(389)과 `_plant_rows_reference`(54-60)가 지금의 검출 규칙을 정답으로 굳힌다(STR-05). **검출 여부 분기로 고치면 함께 고칠 시험** |
| `test_virtual_farm_variants.py` | 13 | 정답 변형, 명령 변형 고정 | 0차수 명령 경로는 `_FakeStage`(332) |
| `test_inspect_code.py` (추적 안 됨) | 6 | `tools/inspect_code.py` | |
| `tests/live_api/test_stage_a_live.py` | 1 | 에이전트1 실제 API | 기본 실행에서 건너뜀 |
| `tests/live_api/test_stage_b_live.py` | 1 | 에이전트3 B8 실제 API | 〃 |
| `tests/live_api/test_stage_c_live.py` | 1 | C 에이전트1·2·3 실제 API | 〃 |
| `tests/live_api/test_stage_d_live.py` | 1 | D 에이전트2 S18·에이전트3 S11 실제 API(나머지 모의) | `runs/live_stage_d.json` 기록, REAL_TESTED 근거 |
| 합계 | 329 | 추적 323(기본 319 + 실제 API 4) + 새 파일 6 | |

고정 장치: `tests/fixtures/stage_a/papers.py`(가짜 논문, 모의 답, `FORM` 293), `tests/fixtures/stage_d_forms.py`(도달 가능 양식. `tools/oc_stage_d.py:112-113`이 값을 복제하므로 함께 고친다).

### 7.2 시험이 없거나 약한 곳

| 대상 | 상태 |
|---|---|
| 시험이 직접 import하지 않는 모듈(도구 결과) | `agents.agent2_decision`, `core.audit`, `core.quantity`(호출처 0), `domain.catalog`, `knowledge.corpus`, `stage_a.cli`(main을 부르는 시험 없음), `stage_c.evidence_update` |
| 시험이 없는 도구 | `tools/check_concept_terms.py`, `tools/oc_stage_d.py` |
| 오류 경로 | 실제 클라이언트 오류 계약, A 에이전트1 실패, `ledger` 반쪽 줄 복구, `run_days` 중간 실패 |
| 경로 | `virtual_farm.run` 0차수를 실제 StageD로 끝까지 도는 경로, C 실제 재배 경로(CSV)의 작기 시작, C CONTRADICTED·UNDETERMINED 경로, 목표 0% 성분, 천 단위 쉼표 |
| 운영 코드에서 쓰지 않는 함수(시험만 씀) | `stage_c/pipeline.py:405` `expected_pct`, `stage_d/stats.py:108·189·489`, `surrogate.py:456`, `acquire.py:421·430`, `space.py:209·428` |

---

## 8. 점검 체크리스트

각 줄을 확인하면 지운다. "관련"은 9장 결함 ID다(없으면 지도 지적 항목).

### 8.1 승인 사슬 (A)

| 번호 | 위치 | 확인할 것 | 관련 |
|---|---|---|---|
| A-01 | `stage_a/pipeline.py:131-143`, 4장 표 | 승인 종류·버전마다 검수 대상이 4장 표와 같은지, 앞 승인 ID가 해시에 들어가는지 | |
| A-02 | `stage_c/pipeline.py:88-97`, `stage_b/pipeline.py:83·395` | 실제 재배 경로(설정 파일 → CSV)에서도 작기 시작이 기록되어 설계 재승인이 막히는지 | CHN-01, STR-03 |
| A-03 | `stage_a/pipeline.py:654-671` | 같은 검수지 재반영 멱등 처리가 B·C 프로젝트에서도 필요한지 | CHN-02 |
| A-04 | `stage_d/pipeline.py:490-527`, `stage_b/cli.py:22`, `stage_c/cli.py:26` | 재생성 거부가 C 작기 시작 시점부터 필요한지, StageD Python 경로(submit_round0, propose_round1, check_retractions)도 덮는지 | CHN-03 |
| A-05 | `stage_a/cli.py:62-97` | A 명령줄이 D 프로젝트에서 사슬을 무효로 만드는지(add-publication, search, chemotype 등) | ROB-02 |
| A-06 | `stage_d/pipeline.py:1766`, `stage_b/cli.py`, `stage_c/cli.py` | 결정이 다른 앞 단계 검수 재반영(TARGET v3 CONFIRM→STOP 등)을 막을지 정책 결정 | STR-02 |
| A-07 | `stage_a/pipeline.py:322-333·561` | 철회 조회 실패(NOT_CHECKED)가 기존 결과를 덮어써 사슬을 무효로 만드는지 | CHN-04 |
| A-08 | `stage_b/pipeline.py:242-262·385-389` | 잠금 승인 확인이 지금 성분 사전에 묶이는지(사전 판본 기록) | CHN-05 |
| A-09 | `stage_a/pipeline.py:644`, `reviews.json` | 승인 기록 무결성, 감사에 cultivar_decision·override_feasibility·reason이 남는지 | CHN-06 |
| A-10 | `stage_d/pipeline.py:1744-1757·1408·1279-1280` | DESIGN 승인 뒤 원장 등록이 실패하면 복구 길(`design --redo`)이 있는지 | CHN-07, ROB-05 |
| A-11 | `stage_b/pipeline.py:230`, CONFIG_EXPORTED·MEASUREMENTS_IMPORTED | 작기 번호, 계획 ID, 승인 ID, 자료 해시가 감사에 남는지, add_publication 감사 | CHN-08 |
| A-12 | `stage_a/pipeline.py:729` → `:515` | EVIDENCE_TABLE 수정 승인이 반영 중 검수지를 빈 새 검수지로 덮어쓰는 것이 의도인지 | 지도 지적 |
| A-13 | `stage_d/pipeline.py:1190·1804·1746-1747` | `_pending_acks` 숨은 상태가 apply_review의 호출 순서(`stage_a/pipeline.py:617`→`635`)에 기대는지 | 지도 지적 |
| A-14 | `stage_d/pipeline.py:1907-1910·1497-1500` | `verify_terminal`이 명령줄에 없고, handoff 재실행이 파일을 다시 계산하는 것이 E 설계(278·1472줄)와 맞는지 | 지도 지적 |
| A-15 | `stage_d/pipeline.py:284-293·941-942·1415` | 승인 메모가 `_write`를 거치지 않는 쓰기 뒤에도 비워지는지 | 지도 지적(위험 표시) |
| A-16 | `core/hashing.py:14`, `core/audit.py:22·28` | 안쪽 모델·set이 repr로 해시되지 않는지(새 호출처는 `_dump`를 거치는지), 깨진 감사 줄 하나로 대조가 멈추는지 | 지도 지적 |
| A-17 | `stage_d/pipeline.py:802-804` | `d/d_input.json`(D 시작 표시)을 쓴 뒤 next_round 계산이 실패하면 프로젝트가 D 모드로 남는지(C 명령 잠김) | 지도 지적(STR-04는 반박됨) |
| A-18 | `stage_d/pipeline.py:796-799`, `space.py:238-275` | 보류 결함 robust-D-ROB-07(모든 C 조건을 격자로 반올림 등록) 결정 대기 | ROB-07(D 검수, 보류) |

### 8.2 AI 경계 (B)

| 번호 | 위치 | 확인할 것 | 관련 |
|---|---|---|---|
| B-01 | `llm/claude_client.py:41-66` | SDK ValidationError가 LLMFailure로 바뀌는지 | AIB-01 |
| B-02 | `agents/common.py:15`, `agent3_analysis.py:58`, `mock_client.py:43-45` | 실제와 모의의 실패 계약이 같은지, H10 시험이 실제 예외 형을 쓰는지 | AIB-01 |
| B-03 | `agent1_research.py:45·61·77`, `stage_a/pipeline.py:203·264·344` | A 에이전트1 실패 시 슬롯만 연구원 직접 작성을 기다리는지(명세 AG11) | AIB-02 |
| B-04 | `stage_c/select.py:33-37·110-118`, `criteria.py:315` | AI 자유 문자열(item.level)이 설정값이 되지 않는지 | AIB-03, NUM-03 |
| B-05 | `grounding.py:72`, `citation.py:86` | 인용문 최소 구성, 1% 허용 오차로 다른 값이 저장되는지 | AIB-04 |
| B-06 | `grounding.py:177-215·89·105·194` | C 판정 기록에 D 규칙(VERDICT_MISMATCH, NEXT_ACTION_CLAIM, NOT_OWN_EVIDENCE, 글자에 붙은 숫자)이 있는지 | AIB-05, AIB-09 |
| B-07 | `grounding.py:141-169`, `schemas.py:107-122` | C 에이전트2 검증(대조군과 같은 값, 다른 조건 근거, 빈 근거, 부호, NaN, 느슨한 수) | AIB-06, AIB-08 |
| B-08 | `stage_c/pipeline.py:357-371` | 같은 조건 수정안 둘 채택, C 예상과 채택 수정안 전제 연결 | AIB-07, AIB-06 |
| B-09 | `grounding.py:92-126` | B 해석문의 한국어 판정 표현, 글자에 붙은 숫자 | AIB-09 |
| B-10 | `slots.py:155`, `grounding.py:187` | POSITIVE·NEGATIVE 근거에 결정론 효과 ID가 있는지(명세 1518줄) | AIB-10 |
| B-11 | `prompts.py:154-156·27` | `</data>` 경계 주입 방어 | AIB-11 |
| B-12 | `slots.py:1-4`, `test_architecture.py:117-123` | StageD 상속 메서드로 A·B·C 에이전트를 부를 수 있는 범위 | 지도 지적 |
| B-13 | `grounding.py:189·503`, `prompts.py:113·115` | "없음" 부분 문자열만으로 반대 근거를 통과시키는지, 프롬프트 문구와 검증이 맞는지 | 지도 지적 |
| B-14 | `prompts.py:103` ↔ `stage_d/pipeline.py:1105` ↔ `test_stage_d_agents.py:329` | payload 키 previous_scoring과 past_expectation_scoring 불일치 | 지도 지적 |
| B-15 | `prompts.py:13·120` | PROMPT_VERSION이 모든 작업에 같고 프롬프트 해시에 스키마가 없는지 | 지도 지적 |
| B-16 | `claude_client.py:68`, `common.py:16·22`, `agent1_research.py:35`, `agent3_analysis.py:66` | provenance 정확도(sticky 대체, started_at, 실패 호출, 재시도 토큰) | AIB-12 |
| B-17 | `criteria.py:53`(`AnswerIndex.first`) | 단일 선택 질문의 충돌 답 표시 | AIB-13 |
| B-18 | `stage_d/cli.py:57·140`, `virtual_farm/run.py` | 기본 모드 AUTO와 MOCK 차이를 MOCK_TESTED·REAL_TESTED 기록에 반영 | 지도 지적 |
| B-19 | `agent2_decision.py:42-49`, `stage_d/pipeline.py:1107-1108` | D max_pct(300, 예시)가 입력 양식에 없이 기본값으로만 정해지는지 | 지도 지적 |

### 8.3 수치 (N)

| 번호 | 위치 | 확인할 것 | 관련 |
|---|---|---|---|
| N-01 | `stage_b/analysis.py:165`, `stage_c/pipeline.py:230`, `stage_d/pipeline.py:653`, `stage_c/analysis.py:100·125`, `stage_d/stats.py:236` | **검출 여부 판정을 한 규칙으로 정하고, 대체는 미검출 행에만 적용하는지(사용자 요청 수정 대상)** | STR-01, CON-04, CON-05, NUM-10 |
| N-02 | `stage_c/analysis.py` r["rel"].get(o, 0.0), `stats.py:236`, `pipeline.py:696` | 성분 행 누락을 미검출로 바꾸지 않는지(B는 고침) | CON-03 |
| N-03 | `stage_b/pipeline.py:330-343`, `feasibility/assess.py:90` | 대체값만으로 만든 기준 향이 MEASURED로 표시되는지, 표시값과 판정값이 다른지 | CON-02, NUM-11 |
| N-04 | `feasibility/assess.py:120-133` | 3차 판정 R-F1이 실측 검출 한계를 쓰는지 | CON-01 |
| N-05 | `stage_c/analysis.py:103-113`, `evidence_update.py:19-40` | 재현 판정을 묶음마다 내리는지, 동률·NONE 처리 | NUM-01 |
| N-06 | `stage_c/analysis.py:93-95·131-138`, `evidence_update.py` | 판단 보류 조건의 재현 판정이 근거 갱신에 쓰이는지(D는 C_HELD로 뺌) | 지도 지적 |
| N-07 | `stage_c/analysis.py:56·88-90`, `stage_d/analysis.py:64-70·886-897` | 목표 0% 성분 처리(C·D 거리, PLANT_LEVEL_DEPENDENT 오분류) | NUM-02 |
| N-08 | `stage_c/select.py:117·178-189` | 연구실 조작 방향과 문헌 처리 방향 일치 확인 | NUM-04 |
| N-09 | `feasibility/assess.py:171`, `select.py:128·185` | 주당 총량 묶음 lnRR을 상대 조성 이동에 섞는지 | NUM-05 |
| N-10 | `select.py:187` | 예상 ID 중복 | NUM-06 |
| N-11 | `assess.py:187-208` | 근거 없는 성분이 있을 때 공통 평균 이동 m 계산 | NUM-07 |
| N-12 | `assess.py:48·51`, `criteria.py:124·130` | O3 UNCLEAR 값을 %로 쓰는지, 품종 부분 문자열 일치 방향, 기준 섞인 화학형 | NUM-08 |
| N-13 | `stage_b/analysis.py:179`, `shelves_needed` 115 | 분산·필요 선반 수의 척도(절대 함량과 상대 조성) | NUM-09 |
| N-14 | `knowledge/citation.py:73·80·86` | 천 단위 쉼표를 소수점으로 읽는지, 위 첨자 지수(m⁻²)를 숫자로 세는지(A 수치 접지, B·C·D 문장 숫자 검사 `grounding.py:106·134·174·194·281`) | 지도 지적(NUM-03과 같은 뿌리) |
| N-15 | `criteria.py:301·323` | 대조군 0(미검출)이면 NONE 셀이 Y4 INCREASE를 막아 유도 근거가 사라지는지, 확실성 비일관성에 세는지 | 지도 지적 |
| N-16 | `criteria.py:287-288` | 같은 그룹에 CONTROL 답이 여럿이면 마지막 답이 조용히 대조군이 되는지 | 지도 지적 |
| N-17 | `assess.py:107-117·160-184`, `criteria.py:469` | 유도 근거(VERIFIED만)와 이동 폭(인용 상태 무시)의 비대칭, 종 불명확을 거리 2로 넣는 것이 명세 0.5와 맞는지 | 지도 지적 |
| N-18 | `knowledge/groups.py:17-29·59-66` | 저자 키 충돌로 다른 그룹이 합쳐지는지, 연구원이 분리할 수 없는지 | 지도 지적 |
| N-19 | `stage_b/analysis.py:182·189·123`, `stage_b/pipeline.py:336` | 검출 비율 0.5와 최소 선반 수 2가 여러 곳에 있고 예시 표시가 빠졌는지 | 지도 지적 |
| N-20 | `stage_b/analysis.py:172-174`, 정답 파일 31줄 | 상대 조성 분모(매핑 성분 합)가 문헌 목표의 분모(정유 전체)와 다를 수 있다는 것이 검수지에 보이는지 | 지도 지적(CON-07) |
| N-21 | `select.py:156-170`, `stage_c/pipeline.py:249-251`, `stage_c/analysis.py:35-52` | 작기 효과 R을 숫자 열 하나로 두는 가정(조건당 2작기만 맞음), `runs_per_condition` 상한 없음 | 지도 지적 |
| N-22 | `stage_d/analysis.py:191`, `layout.py:90-112` ↔ `stage_d/pipeline.py:673-680` | 계획 GC-MS 수의 두 출처 | 지도 지적 |
| N-23 | `stage_d/pipeline.py:858·873`, `space.py:415-425·449`, `surrogate.py:108-110` | HELD·FAILS 설정의 외삽 지지점·DUPLICATE 취급 | 지도 지적 |
| N-24 | `stage_d/analysis.py:41·384`, `acceptance.py:18`, `round_d.py:203` | C와 D 바람직도 기준점(k, r)을 서로 대조하는지 | 지도 지적 |
| N-25 | `space.py:238-275`, `surrogate.py:120` | 반올림 등록값과 실제 재배값의 어긋남(ROB-07과 함께) | 지도 지적 |
| N-26 | `core/quantity.py:59-73` | derive가 SETPOINT·USER_INPUT 입력을 DERIVED로 올리는 것이 명세 P7(ARCHITECTURE.md 856줄)·E 설계(130·696·746줄)와 다름. E 구현 전에 확정 | 지도 지적 |

### 8.4 데이터 계약 (K)

| 번호 | 위치 | 확인할 것 | 관련 |
|---|---|---|---|
| K-01 | `domain/purpose.py:51-91` | 무한대·NaN(합격 기준, 수량 하한, 범위), ControlRange.variable 이름과 중복 검사 | 지도 지적 |
| K-02 | `domain/round1.py:16-17·39·42` | allow_inf_nan, desirability 형, aroma_ref_multiple 0 나눗셈(`stage_c/analysis.py:74-77`) | 지도 지적 |
| K-03 | `core/quantity.py:41`, `domain/literature.py` | Quantity·CriterionAnswer의 NaN, value가 float\|str라 true가 1.0이 되는지 | 지도 지적 |
| K-04 | `domain/round0.py:86` | quant_basis(RELATIVE)를 읽는 코드가 없고 D가 conc 합을 절대 함량으로 쓰는지 | CON-06 |
| K-05 | `knowledge/criteria/basil-screening-2.2.json`, `stage_b/analysis.py:21` | 정유 함량 eo_total이 성분 사전에 있어 GC-MS 성분으로 매핑되는지, 목표 조성에 넣어도 통과하는지 | CON-07 |
| K-06 | `domain/round0.py:180-193` | CorrectionProposal 이름과 보장(복귀 검사는 B 승인 처리에만 있다) | 지도 지적 |
| K-07 | `domain/round_d.py:34-40·509·535-538·735` | variance_class 오타가 aroma로 떨어짐, counts_toward_meeting 기본 True, recommendation이 허용 옵션 안인지, HandoffE 형 없는 dict | 지도 지적 |
| K-08 | `purpose.py:57`, `round1.py:24`, round1 틀, `space.py:70-81` | 세분도(tank_group, shelf, room) 출처 세 곳의 일치 | 지도 지적 |
| K-09 | `stage_b/design.py:24-35`, `space.py:392` | 목적 양식 범위가 없는 설정값(rh, co2, ph)을 검사도 기록도 하지 않는지 | 지도 지적 |
| K-10 | `knowledge/catalogs.py:13-24` | 캐시 객체 변경 가능, 파일 이름과 ID, 프로파일 종과 카탈로그 기준 종 일치 | 지도 지적 |
| K-11 | `domain/catalog.py:82·112-126` | 규칙표 질문 ID 참조 검증, r1_mitigation 주석의 'from' 키 | 지도 지적 |

### 8.5 견고성 (R)

| 번호 | 위치 | 확인할 것 | 관련 |
|---|---|---|---|
| R-01 | `stage_a/pipeline.py:99` | 상태 JSON 원자적 쓰기 | ROB-01 |
| R-02 | `stage_b/pipeline.py:170-183`, `virtual_farm/lab.py:259-260` | run_days 중간 실패 뒤 날짜 어긋남 | ROB-03 |
| R-03 | `virtual_farm/run.py:144·155-166`, `lab.py:228` | --fault 형식·종류 검사 전 작기 시작 기록, LIGHT_DIM delta 뜻 | ROB-04 |
| R-04 | `stage_d/ledger.py:182-184` | 반쪽 줄 복구 절차 | ROB-06 |
| R-05 | `knowledge/search.py:28-34·151·189-209` | JSON 해석 보호, URL 스킴·크기 제한, 철회 공지 유형(withdrawal 등) | ROB-07(이 문서의 점검 ID) |
| R-06 | `stage_a/cli.py:62·98`, `virtual_farm/run.py:124·133`, 각 명령줄 except | 트레이스백, 종료 코드(B·C 거부 2 = 사용법 오류 2), 없는 프로젝트 폴더 생성 | ROB-08, STR-07 |
| R-07 | `stage_a/cli.py:50` | 프로젝트 ID 경로 검사(`../`) | ROB-09 |
| R-08 | `stage_a/cli.py:56`, `stage_b/cli.py:47`, `stage_c/cli.py:52` | 초안 덮어쓰기 보호, --crop 대조 | STR-06 |
| R-09 | `stage_d/acquire.py:498-506`, `stop_rule.py:471` | ValueError·AssertionError가 next_round 밖으로 나갈 때 이미 쓴 파일 | 지도 지적 |
| R-10 | `stage_c/select.py:184-185` | 없는 실험 ID KeyError, 0 나눗셈 | 지도 지적 |
| R-11 | `stage_b/pipeline.py:266` | `DATA_LOCK_v*.json` 사본 파일로 int() 실패 | 지도 지적 |
| R-12 | `virtual_farm/lab.py:149-154·293-294·318-321` | 정답 기본 키 검사가 수확 때에야 드러나는지 | 지도 지적 |
| R-13 | `stop_rule.py:241-268`, `stage_d/pipeline.py:891·1341·1524` | date.today()(지역 날짜)와 UTC 혼용, 재계산 재현성 | 지도 지적 |
| R-14 | `stage_a/pipeline.py:83-85` | 생성자가 폴더를 만드는 부작용(status 포함) | 지도 지적 |

### 8.6 구조 (S)

| 번호 | 위치 | 확인할 것 | 관련 |
|---|---|---|---|
| S-01 | `virtual_farm/run.py:26-28`, ARCHITECTURE.md 8장 D5 | virtual_farm import 범위를 명세와 시험으로 고정 | CON-08, STR-08 |
| S-02 | `stage_a/pipeline.py:48`, `stage_b/cli.py:55`, `stage_c/cli.py:60·68`, `stage_d/pipeline.py:54` | D 시작 표시 경로가 네 곳에 따로 있음(E의 `e/e_gate.json`과 함께 한 곳으로) | 지도 지적 |
| S-03 | `knowledge/criteria.py:80·223·396-401`, `grounding.py:17`, `prompts.py:16·37`, `mock_client.py:100-108` | 카탈로그 질문 ID·답 코드를 코드에 직접 씀(다른 작물 카탈로그에서 조용히 어긋남) | 지도 지적 |
| S-04 | `space.py:147` ↔ `select.py:151` | 한국어 문장 부분 문자열("작기 상한 초과")로 분류 | 지도 지적 |
| S-05 | 7.2의 사용처 없는 함수, `acquire.py:167`, `stage_d/pipeline.py:50-51` | 죽은 코드와 중복 계산(바뀐 요인 수, 대비 분산 배수 4/3·1) | 지도 지적 |
| S-06 | `agent3_analysis.py:21` ↔ `stage_d/analysis.py:974` | 같은 이름 `number_table`이 에이전트 패키지와 결정론 모듈에 따로 있음 | 지도 지적 |
| S-07 | `stage_b/cli.py:22` | review-apply·export-config가 D 프로젝트에서 StageB로 돈다 | 지도 지적 |
| S-08 | `virtual_farm/run.py:124-165` | 0차수 재배가 StageD로 도는데 종단 시험이 없음, 비공개 메서드(`_r`, `_cult`) 의존 | 지도 지적 |
| S-09 | `virtual_farm/truth/*.json:9-10`, `lab.py:254-258` | 읽지 않는 키(fw_per_degc_above_opt 등)와 쌓기만 하는 temp_excess | 지도 지적 |
| S-10 | `tools/oc_stage_d.py:111-113·233-258·434-457·485` | 비공개 메서드·내부 속성 의존, 양식 값 복제, 시험 없음 | 지도 지적 |
| S-11 | `tests/test_stage_d_review_fixes_b.py:31-33` 외 | 모듈 범위 고정 장치 재생성(시간), 시험 모듈끼리 도우미 import | 지도 지적 |
| S-12 | `tests/test_stage_d_integration.py:34-140` | 12.7 대응표가 이름만 확인함(내용은 사람이 본다) | 지도 지적 |
| S-13 | `tests/test_architecture.py:14-29·41-45·126-129·151-165·168-174` | 작물명 검사(카탈로그·프로파일 하나, 효과 없는 discard), A·B·C 전이 검사 없음, 동적 실행 정규식 범위, 키 가림 시험이 anthropic 없으면 통과, CONFIG 모드 시험 없음 | 지도 지적 |
| S-14 | `tools/check_concept_terms.py:16-24` | 면제 표시('→', '대응', '대체', '전제', 낡은 날짜 '2026-12-0')가 넓음, 대소문자 구분, pytest 밖 | 지도 지적 |
| S-15 | `.gitignore`, `stage_a/cli.py:35` | 기본 `projects/`가 무시되지 않음 | 이 문서 지적 |
| S-16 | 작업 트리 | `tools/inspect_code.py`, `tests/test_inspect_code.py` 커밋 여부와 `test_architecture.py`와의 정합 | 지도 지적 |

---

## 9. 알려진 결함 색인

전체 점검에서 반박 검증을 거친 결과 가운데 CONFIRMED와 PLAUSIBLE만 싣는다. 자세한 근거, 재현, 수정안은 `docs/reviews/2026-12-13-code-inspection.md`에 둔다. 반박된 STR-04(C 재잠금 뒤 복구 명령 없음)는 싣지 않는다. 이전 검수 기록(A, B, A·B 재확인, C, D)에서 고쳤다고 적은 결함은 다시 싣지 않는다. D 검수에서 보류한 robust-D-ROB-07은 8장 A-18로만 둔다. 이 문서의 ROB-07(검색 JSON 해석)은 그것과 다른 항목이다.

### 9.1 승인 사슬 (CHN)

| ID | 판정 | 심각도 | 파일:줄 | 한 줄 요약 |
|---|---|---|---|---|
| CHN-01 | CONFIRMED | major | `herb_ai/stage_c/pipeline.py:95` | 실제 재배 경로에서는 0차수·C 작기 시작이 기록되지 않아, 자료를 잠근 뒤에도 DESIGN v1·v2를 다시 승인할 수 있다 |
| CHN-02 | CONFIRMED | major | `herb_ai/stage_a/pipeline.py:661` | 같은 검수지 재반영 멱등 처리가 D 프로젝트에서만 켜져, B·C에서 review-apply를 한 번 더 하면 프로젝트가 멈춘다 |
| CHN-03 | CONFIRMED | major | `herb_ai/stage_d/pipeline.py:497` | 0차수 재생성 거부가 D 시작 뒤에만 켜져, C 작기 시작 뒤 같은 CSV 재등록이나 재분석만으로 C가 멈춘다 |
| CHN-04 | CONFIRMED | major | `herb_ai/stage_a/pipeline.py:329` | 철회 조회 실패(NOT_CHECKED)가 기존 결과를 덮어써 A~D 사슬 전체를 무효로 만든다 |
| CHN-05 | CONFIRMED | minor | `herb_ai/stage_b/pipeline.py:249` | 잠금 승인 확인이 지금 성분 사전으로 매핑을 다시 계산해, 사전 동의어 하나로 모든 잠금이 무효가 된다 |
| CHN-06 | CONFIRMED | minor | `herb_ai/stage_a/pipeline.py:644` | `reviews.json` 무결성 검사가 없고, 감사에 cultivar_decision·override·reason이 남지 않는다 |
| CHN-07 | CONFIRMED | minor | `herb_ai/stage_d/pipeline.py:1753` | DESIGN 승인 뒤 원장 등록이 실패하면 재반영·`--redo`가 멱등으로 끝나 그 날 작기를 시작할 수 없다 — **해결(`7e2f1fb`)**: 같은 검수지 재반영 때 미등록 예측을 등록 |
| CHN-08 | CONFIRMED | minor | `herb_ai/stage_b/pipeline.py:230` | 작기 단위 감사 사건에 작기 번호·승인 ID·자료 해시가 없고, add_publication은 감사를 남기지 않는다 |

### 9.2 AI 경계 (AIB)

| ID | 판정 | 심각도 | 파일:줄 | 한 줄 요약 |
|---|---|---|---|---|
| AIB-01 | CONFIRMED | major | `herb_ai/llm/claude_client.py:48` | SDK 안 ValidationError가 그대로 올라와 TRUNCATED·REFUSAL·SCHEMA 처리와 H10에 닿지 못한다 |
| AIB-02 | CONFIRMED | major | `herb_ai/stage_a/pipeline.py:264` | A 에이전트1 호출이 LLMFailure를 처리하지 않아 한 편 실패로 반복 전체가 끝난다(명세 AG11 미구현) |
| AIB-03 | CONFIRMED | major | `herb_ai/stage_c/select.py:110` | C 처리 설정값이 에이전트1의 검증되지 않은 item.level 문자열에서 정규식으로 읽힌다 |
| AIB-04 | PLAUSIBLE | minor | `herb_ai/llm/grounding.py:72` | 숫자 하나만 인용해도 통과하고, 1% 허용 오차로 인용문과 다른 값이 저장된다 |
| AIB-05 | CONFIRMED | minor | `herb_ai/llm/grounding.py:177` | C 판정 기록 검증에 D에서 고친 규칙(다른 판정, 다음 행동, 다른 조건 ID, 글자에 붙은 숫자)이 없다 |
| AIB-06 | CONFIRMED | minor | `herb_ai/llm/grounding.py:154` | C 수정안이 대조군 값과 같아도 통과하고, 채택 뒤에도 원래 값 기준 예상이 채점된다 |
| AIB-07 | CONFIRMED | minor | `herb_ai/stage_c/pipeline.py:363` | 같은 조건 수정안 둘을 채택할 수 있고, 마지막 것만 적용되는데 둘 다 채택으로 남는다 |
| AIB-08 | CONFIRMED | minor | `herb_ai/llm/grounding.py:141` | C 에이전트2 검증에 D 규칙(다른 조건 근거, 빈 근거, 부호·크기, 엄격 수)이 없다 |
| AIB-09 | CONFIRMED | minor | `herb_ai/llm/grounding.py:111` | B 해석문(TARGET v3에 들어감)의 한국어 판정 표현과 글자에 붙은 숫자가 검사를 피한다 |
| AIB-10 | CONFIRMED | minor | `herb_ai/stage_d/slots.py:155` | POSITIVE·NEGATIVE 근거가 문헌 묶음이나 원장 예측 ID뿐이어도 통과한다 |
| AIB-11 | PLAUSIBLE | minor | `herb_ai/llm/prompts.py:154` | 외부 글의 `</data>`가 프롬프트 경계 태그로 그대로 나타난다 |
| AIB-12 | CONFIRMED | minor | `herb_ai/llm/claude_client.py:68` | 처음부터 대체 모델이 답한 턴은 fallback_used=False로 남는다 |
| AIB-13 | PLAUSIBLE | minor | `herb_ai/knowledge/criteria.py:53` | 단일 선택 질문의 서로 다른 답이 모두 유효로 남고 순서에 따라 결과가 바뀐다 |

### 9.3 수치 (NUM)

| ID | 판정 | 심각도 | 파일:줄 | 한 줄 요약 |
|---|---|---|---|---|
| NUM-01 | CONFIRMED | major | `herb_ai/stage_c/analysis.py:106` | 재현 판정 하나를 방향이 다른 모든 묶음에 적용해 반대 방향 묶음의 확실성이 올라간다 |
| NUM-02 | CONFIRMED | major | `herb_ai/stage_c/analysis.py:56` | 목표 0% 성분을 C·D 거리와 합격 판정에서 빼서, 늘어나도 반영되지 않는다 |
| NUM-03 | CONFIRMED | major | `herb_ai/stage_c/select.py:33` | 처리 수준 이름에서 첫 숫자를 읽어 쉼표·처리 번호를 잘못 읽는다(V9 수치 수준을 쓰지 않음) |
| NUM-04 | CONFIRMED | major | `herb_ai/stage_c/select.py:117` | 연구실 조작 방향과 문헌 처리 방향의 일치를 확인하지 않는다 |
| NUM-05 | CONFIRMED | major | `herb_ai/feasibility/assess.py:171` | 주당 총량 묶음 lnRR을 상대 조성 이동과 예상 크기에 섞는다 |
| NUM-06 | CONFIRMED | minor | `herb_ai/stage_c/select.py:187` | 같은 조건·성분에 묶음이 여럿이면 같은 ID의 예상이 여러 개 생긴다 |
| NUM-07 | CONFIRMED | major | `herb_ai/feasibility/assess.py:194` | 근거 없는 성분이 있을 때 공통 평균 이동 m을 잘못 골라 함께는 닿지 못하는 경우를 '도달'로 판정한다 |
| NUM-08 | CONFIRMED | major | `herb_ai/feasibility/assess.py:51` | O3가 UNCLEAR(답 없음 포함)인 논문의 V2 값을 단위 확인 없이 상대 함량으로 쓴다 |
| NUM-09 | CONFIRMED | minor | `herb_ai/stage_b/analysis.py:179` | B 분산·필요 선반 수를 절대 함량 척도로 계산해 C·D 분석 척도(상대 조성)와 맞지 않는다 |
| NUM-10 | CONFIRMED | minor | `herb_ai/stage_d/pipeline.py:653` | 미검출 판정과 대체값이 B·C·D에서 다르다(대체값 약 53배 차이) — **일부 해결(`09f3cbb`)**: C·D는 통일, B 기준 데이터 대체값은 다름 |
| NUM-11 | PLAUSIBLE | minor | `herb_ai/stage_b/pipeline.py:331` | 파생값인 품종 기준 향이 MEASURED로 표시되고, 표시값과 판정값이 다르다 |

### 9.4 데이터 계약 (CON)

| ID | 판정 | 심각도 | 파일:줄 | 한 줄 요약 |
|---|---|---|---|---|
| CON-01 | CONFIRMED | major | `herb_ai/feasibility/assess.py:125` | 3차 판정 R-F1이 실측 검출 한계 대신 문헌용 대리값을 써서 미검출 목표 성분을 B에서 거르지 못한다 |
| CON-02 | CONFIRMED | minor | `herb_ai/stage_b/pipeline.py:334` | 전 시료 미검출 성분의 대체값이 검수지에 실측값(MEASURED)으로 표시된다 |
| CON-03 | CONFIRMED | major | `herb_ai/stage_d/stats.py:236` | 성분 행 누락을 C·D가 미검출로 바꾼다(B에서 고친 계약이 C·D에 없다) — **일부 해결(`7e2f1fb`)**: D는 측정 누락 식물을 GC-MS에서 뺀다. C는 남음 |
| CON-04 | CONFIRMED | major | `herb_ai/stage_d/pipeline.py:653` | conc=0이고 검출 한계가 빈 행을 B는 미검출, D는 검출, C는 함량 0으로 본다 — **해결(`09f3cbb`)**: `is_detected`(conc > 0) 공통 |
| CON-05 | CONFIRMED | major | `herb_ai/stage_d/stats.py:236` | `max(rel, lod_sub)`가 실측 검출된 0.05% 미만 값까지 끌어올린다 — **해결(`09f3cbb`)**: 검출값은 하한 없이 그대로 |
| CON-06 | PLAUSIBLE | major | `herb_ai/domain/round0.py:86` | quant_basis(RELATIVE)를 읽지 않고 D가 conc 합을 절대 함량으로 판정한다 |
| CON-07 | CONFIRMED | minor | `herb_ai/knowledge/criteria/basil-screening-2.2.json:1` | 성분 사전의 정유 함량 항목이 GC-MS 성분으로 매핑되고 뺄 경로가 없다 |
| CON-08 | CONFIRMED | minor | `virtual_farm/run.py:26` | virtual_farm이 명세 D5의 import 범위를 어기고 시험이 없다 |

### 9.5 견고성 (ROB, 이 점검의 ID)

| ID | 판정 | 심각도 | 파일:줄 | 한 줄 요약 |
|---|---|---|---|---|
| ROB-01 | CONFIRMED | major | `herb_ai/stage_a/pipeline.py:99` | 상태 JSON(승인 기록 포함)을 원자적으로 쓰지 않는다 |
| ROB-02 | CONFIRMED | major | `herb_ai/stage_a/cli.py:63` | A 명령줄에 D 프로젝트 보호가 없어 한 번의 실행으로 D 사슬이 복구할 수 없게 무효가 된다 |
| ROB-03 | CONFIRMED | major | `herb_ai/stage_b/pipeline.py:170` | run_days 중간 실패 뒤 가상 시설과 cultivation.json의 날짜가 어긋나 영구히 거부된다 |
| ROB-04 | CONFIRMED | major | `virtual_farm/run.py:155` | --fault를 검사하기 전에 작기 시작을 기록해 모르는 고장 종류가 작기를 영구히 망가뜨린다 |
| ROB-05 | CONFIRMED | minor | `herb_ai/stage_d/pipeline.py:1753` | 원장 등록 실패 뒤 명령은 성공처럼 끝나지만 작기는 G-LEDGER로 계속 막힌다 — **해결(`7e2f1fb`)**: CHN-07과 같음 |
| ROB-06 | CONFIRMED | major | `herb_ai/stage_d/ledger.py:183` | 원장 반쪽 줄을 변조와 같은 사슬 깨짐으로 보고 복구 절차가 없다 |
| ROB-07 | CONFIRMED | minor | `herb_ai/knowledge/search.py:151` | 검색 응답 JSON 해석이 보호 밖이라 오류 페이지 하나로 명령 전체가 중단된다 |
| ROB-08 | CONFIRMED | minor | `herb_ai/stage_a/cli.py:98` | 명령줄 오류 처리가 단계마다 달라 트레이스백과 빈 폴더가 생긴다 |
| ROB-09 | CONFIRMED | minor | `herb_ai/stage_a/cli.py:50` | 프로젝트 ID를 검사하지 않아 `../`로 프로젝트 폴더 밖에 쓴다 |

### 9.6 구조 (STR)

| ID | 판정 | 심각도 | 파일:줄 | 한 줄 요약 |
|---|---|---|---|---|
| STR-01 | CONFIRMED | major | `herb_ai/stage_d/pipeline.py:653` | 검출 여부로 나누지 않고 값 크기로 잘라, 검출 판정과 대체 규칙이 B·C·D에서 다르다 — **대부분 해결(`09f3cbb`)**: C·D 검출 정의와 대체 규칙 통일. B 기준 데이터의 대체값은 남음 |
| STR-02 | CONFIRMED | major | `herb_ai/stage_d/pipeline.py:1766` | D 작기 시작 뒤에도 결정이 다른 앞 단계 검수 재반영을 막지 않는다 |
| STR-03 | CONFIRMED | major | `herb_ai/stage_c/pipeline.py:88` | B·C가 작기 시작을 가상 시설 `started`로만 판단한다(D는 고침) |
| STR-05 | PLAUSIBLE | minor | `tests/test_stage_d_stats.py:389` | 시험이 검출값을 대체값으로 바꾸는 지금 동작을 정답으로 굳힌다 — **일부 해결(`09f3cbb`)**: 기준 구현에 검출 목록 추가. 검출 정보 없는 구형 행 단언은 의도로 남김 |
| STR-06 | CONFIRMED | minor | `herb_ai/stage_c/cli.py:52` | A·B·C 초안 명령이 고친 초안을 덮어쓰고 없는 프로젝트 폴더를 만든다 |
| STR-07 | CONFIRMED | minor | `virtual_farm/run.py:133` | 명령줄마다 오류 처리와 종료 코드가 다르다(B·C 거부 2 = 사용법 오류 2) |
| STR-08 | CONFIRMED | minor | `tests/test_architecture.py:126` | 명세 D5 시험이 없고, 금지 실행 검사가 virtual_farm을 보지 않는다 |

### 9.7 같은 뿌리 묶음(고칠 때 함께 본다)

| 묶음 | ID | 비고 |
|---|---|---|
| **검출 여부·미검출 대체** | STR-01, CON-04, CON-05, NUM-10, CON-03, STR-05, CON-02, NUM-11, CON-01 | **`09f3cbb`에서 C·D 부분을 고쳤다(검출 여부로 나눔, `herb_ai/core/composition.py`).** 남은 것: B 기준 데이터 대체값(CON-02·NUM-10 일부), C의 측정 누락 처리(CON-03 일부), 3차 판정 값 구분(NUM-11), R-F1 검출 한계(CON-01). 아래는 점검 당시 권고다. 한 곳에서 "검출됨"을 정의하고(B 규칙 `conc is not None and conc >= lod and conc > 0` 기준 검토), 대체값은 미검출 행에만, 행 누락은 미검출이 아니게 한다. 고친 뒤 `tests/test_stage_d_stats.py:54-60·389`를 같이 고치고 B·C·D 회귀 시험을 다시 돌린다. D 부분이라 진행 중인 D 재검수와 겹칠 수 있다 |
| 작기 시작 기록 | CHN-01, STR-03 | D `_mark_started` 방식을 B·C로 |
| 앞 단계 재반영·재생성 | CHN-02, CHN-03, CHN-04, STR-02, ROB-02 | 시작 표시 확인을 한 곳으로 모은다(8장 S-02) |
| 원장·쓰기 원자성 | CHN-07, ROB-05, ROB-06, ROB-01 | |
| LLM 실패 계약 | AIB-01, AIB-02, ROB-08 | H10을 실제 예외 형으로 시험 |
| C 검증기의 D 규칙 누락 | AIB-05, AIB-06, AIB-07, AIB-08, AIB-09, AIB-10 | |
| 수준 문자열 해석 | AIB-03, NUM-03, NUM-04 | |
| 성분 기준 섞임 | NUM-05, NUM-08, CON-06, CON-07 | |
| virtual_farm 경계 | CON-08, STR-08, ROB-03, ROB-04 | |