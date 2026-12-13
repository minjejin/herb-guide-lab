# A 단계 화학형 문헌 자동 검색 (2026-12-13)

## 범위와 근거

- 기준 버전: `claude/windows-guide` 24b7d28(Windows 가이드).
- 요청: 사용자가 "A 단계에서 AI가 직접 논문을 찾도록 할 수 없는가, 지금은 직접 넣어야 한다"고 물었다.
- 확인한 현재 상태:
  - 후보 논문 검색(`search`)은 이미 자동(Python, 세 DB)이다. 다만 TARGET v1 승인 뒤에만 돈다.
  - TARGET v1을 만드는 `chemotype`에는 화학형 문헌이 필요하다. 이것은 연구원이 서지 JSON과 PDF를 직접 넣어야 했다.
- 사용자 결정(2026-12-13): 화학형 문헌도 자동 검색한다. 방식은 Python 검색과 Python 순위다. 에이전트1 판단과 연구원 승인은 그대로 둔다.
  고르지 않은 방식은 둘이다.
  - 에이전트1이 검색어를 제안하는 방식
  - Claude 웹 검색 방식(검색 기록 재현이 어렵고 비용이 크다)

## 바꾼 것

| 파일 | 변경 |
|---|---|
| `herb_ai/knowledge/criteria/basil-screening-2.2.json` | `search_terms.chemotype` 검색어 5개 추가(예시값, 데이터) |
| `herb_ai/knowledge/search.py` | `build_chemotype_query`: (작물 검색어) AND (목적 양식 품종명) AND (화학형 검색어). 여러 단어 검색어는 따옴표로 묶는다. `rank_chemotype_candidates`: 결정론 순위(점수 예시값, 사유 문자열, 동점은 연도 내림차순 → 키) |
| `herb_ai/stage_a/pipeline.py` | `search_chemotype`: REQUIREMENTS 승인 필요. DB별 실패는 `errors`. `chemotype_search.json`과 `reviews/CHEMOTYPE_candidates.csv`를 남긴다. 등록은 하지 않는다. 감사 `CHEMOTYPE_SEARCH`. `pick_chemotype`: `--top`(공개 PDF를 받은 문헌만 순위대로 N편)과 `--keys`(지정 문헌 모두 등록, 못 받은 원문은 add-source 안내). 감사 `CHEMOTYPE_PICKED`. `status`에는 항목을 더하지 않았다(아래) |
| `herb_ai/stage_a/pipeline.py` `_fetch_oa_one` | `fetch_open_access`의 한 편 처리를 빼서 함께 쓴다 |
| `herb_ai/stage_a/cli.py` | 명령 `search-chemotype`(`-n`, 기본 10), `pick-chemotype`(`--top` 기본 3, `--keys`). 결과가 0건이면 원인별 안내. `search`의 `-n` 기본 25는 그대로 |
| `herb_ai/agents/agent1_research.py` | 선별 입력의 `search_terms`에서 `chemotype`을 뺀다. 선별 입력이 이전과 같게 유지된다(실제 API로 시험한 선별 입력을 바꾸지 않기 위함) |
| 문서 | `docs/windows_anaconda_guide.md` 7.2 ②(자동 경로 기본, 역할 표, 수동 경로, 문제 해결 행), `docs/stage_a_guide.md` 순서 표 2번 행, `docs/STATUS.md` 행 |

`fetch_open_access`의 동작은 두 가지가 달라졌다.

- **PDF 처리 실패:** 받은 파일이 PDF로 읽히지 않으면 이전에는 예외로 명령 전체가 멈췄다. 이제는 그 문헌만 "받지 못함: PDF를 읽지 못함"으로 남기고 다음 문헌으로 간다.
- **임시 파일:** 임시 `download.pdf`는 이제 실패해도 지운다.

나머지 동작(대상 문헌, "받음" 문구, 공개 PDF 링크 없음 안내)은 같다.

## 검증

| 시험 | 결과 |
|---|---|
| `tests/test_chemotype_search.py` 9개(네트워크 없음, 검색·내려받기 바꿔 끼움) | 통과 |
| 검색어에 작물·품종·화학형 검색어 포함 | 확인 |
| 선별 입력에 화학형 검색어가 들어가지 않음 | 확인 |
| 순위 점수 [5,5,4,3,1], 동점 연도 순, 입력 순서와 무관 | 확인 |
| REQUIREMENTS 승인 전 검색·등록 거부 | 확인 |
| DB 하나 실패 → `errors`, 등록 없음, CSV 생성 | 확인 |
| `--top 3`: PDF 없음·PDF 아님을 건너뛰고 받은 3편만 등록, 임시 파일 없음 → 이어서 `run_chemotype`이 TARGET v1 검수지 생성(모의 LLM) | 확인 |
| `--keys`: 원문 없는 문헌 add-source 안내, 원문 넣기 전 `chemotype` 거부, 없는 키 거부 | 확인 |
| 받을 수 있는 원문이 하나도 없을 때 안내 | 확인 |
| 명령줄 `search-chemotype`, `pick-chemotype --keys`, `--top 0` 사용법 오류(2) | 확인 |
| 이 클라우드 환경에서 명령줄 실제 실행 | 세 DB 모두 호스트 차단(URLError)이 `errors`에 남고 0건, 종료 0. 연결 실패 안내 출력 |

처음에는 `status`에 `2_chemotype_search` 항목을 더했다. 그러자 기존 시험 2개(`tests/test_stage_a_e2e.py`의 `test_full_stage_a_flow`, `test_changed_form_invalidates_completed_approvals`)가 실패했다. 이 시험들은 A 단계를 끝낸 뒤 `status`의 모든 값이 참인지 본다. 화학형 자동 검색은 선택 경로라 수동으로 넣으면 이 값이 거짓이다. 그래서 항목을 빼고 시험은 고치지 않았다. 검색 여부는 `chemotype_search.json`과 감사 기록으로 확인한다.

전체 시험, 옛 개념 검사 결과는 아래 "최종 확인"에 적는다.

미실행 항목은 다음과 같다.

- 실제 OpenAlex·Europe PMC·PubMed 검색과 실제 공개 PDF 내려받기. 이 클라우드 환경에서는 검색 호스트가 막혀 있다. 사용자 PC에서 확인해야 한다.
- 실제 검색 결과에서 순위가 적절한지 아직 모른다(점수는 예시값).

## 남은 한계

- 순위는 제목·초록의 낱말 일치뿐이다. 품종명이 초록에 없는 좋은 논문은 뒤로 밀릴 수 있다. 연구원은 CSV를 보고 `--keys`로 고를 수 있다.
- 잘못 등록한 화학형 문헌을 빼는 명령은 없다. 기존 `add-publication`도 같다. 관련 없는 문헌은 에이전트1 답이 비거나 불명확으로 나와 판정에 쓰이지 않는다. 그래도 목록에는 남는다.
- 유료 논문 원문은 여전히 사람이 구해 `add-source`로 넣는다.

## 최종 확인

- `python -m pytest -q`: 386 passed, 4 skipped, 138초. 기준 377개에 새 시험 9개를 더한 수다.
- `python tools/check_concept_terms.py`: 옛 개념 표현 0건.
