# A 단계(준비) 사용법

저장소 루트에서 `python -m herb_ai.stage_a.cli <명령> --project <프로젝트 ID>`로 쓴다.
산출물은 `projects/<ID>/`, 원문은 `corpus/<ID>/`(커밋하지 않는다)에 생긴다.
LLM 모드는 `--mode AUTO|MOCK|CLAUDE`(기본 AUTO: API 키와 `anthropic` 패키지가 있으면 실제 Claude API).

## 연구원 검수

각 단계가 끝나면 `projects/<ID>/reviews/<종류>_v<버전>.json` 검수지가 생긴다.
1. `summary`를 읽는다(답, 인용문, 쪽, 인용 대조 결과, 논문 링크, 규칙표 계산 결과).
2. `decision`(APPROVED / APPROVED_WITH_EDITS / REJECTED), `reviewer`, `reason`을 쓴다. 거부·수정·판정 강행에는 사유가 필요하다.
3. 고칠 것이 있으면 `edits`에 쓴다(형식은 `edits_example`). 선별은 `decision_overrides`, 근거 표는 `answer_edits`·`duplicates`·`group_merges`.
4. `review-apply --kind <종류> --version <버전>`을 실행한다. 검수지를 만든 뒤 산출물이 바뀌었으면 거부된다.

선별 목록은 엑셀용 `reviews/SCREENING_list.csv`로도 나온다.

목표 상대 함량은 성분마다 0~100%이고 합은 100% 이하다. 같은 성분 ID는 한 번만 쓴다.
연구원 수정에도 질문·선택지·수치·인용문 검증을 적용한다. 항목마다 수정 사유를 적는다.
연구 유형(S5)이 불명확하면 원문 검토로 넘긴다. 처리 실험으로 확인된 경우만 근거 묶음에 넣는다.
원문에서 확인한 S5를 직접 수정할 때는 `answer_edits`에 논문 단위 ID(`<문헌 키>#P`)와 원문 인용을 쓴다.

## 순서

| 단계안 | 명령 | 검수 |
|---|---|---|
| 1 목적 입력 | `form-template --crop OCIMUM_BASILICUM__GENOVESE` → 양식을 고친다 → `submit-form --file …` | `review-apply --kind REQUIREMENTS` |
| 2 화학형·1차 판정 | 자동: `search-chemotype [-n 10]` → `pick-chemotype --top 3`(또는 `--keys 키1,키2`) → `chemotype`. 수동: `add-publication --role CHEMOTYPE --file pub.json` → `add-source --key <키> --pdf <파일>` → `chemotype` | `review-apply --kind TARGET --version 1` |
| 3 검색·선별 | `search`(또는 `add-publication --role CANDIDATE`) → `screen` | `review-apply --kind SCREENING` |
| 4 추출·근거 표 | `retractions` → `fetch-oa`(받지 못한 원문은 `add-source`) → `extract` | `review-apply --kind EVIDENCE_TABLE` |
| 4 근거 DB·2차 판정 | `save-evidence-db` → `feasibility2` | `review-apply --kind TARGET --version 2` |
| 원문 삭제 | `purge-sources` (근거 DB 저장 뒤에만 됨) | |

`status`로 어디까지 왔는지 본다. 앞 단계 승인이 없으면 다음 명령은 멈춘다.

근거 표 검수지(EVIDENCE_TABLE)의 `summary.cell_gaps`를 먼저 본다(2026-12-17).
- 포함 논문인데 근거 칸이 하나도 없는 곳이 여기에 나온다. 종류는 실험 없음, 빠진 답, 대조구 행 없음, 선별에서 조작했다고 답한 요인에 칸 없음이다.
- `extract`는 빠진 칸 답을 한 번 더 묻지만, 그래도 비면 이 목록에 남는다.
- 보완하려면 `edits.answer_edits`에 답을 쓴다. 근거가 정말 없으면 사유를 남기고 승인한다.
- 비워 둔 채 넘어가면 1차수(C)에서 시험할 요인이 없을 수 있다.

화학형 문헌 자동 검색(`search-chemotype`)은 목적 양식의 품종명과 카탈로그의 `search_terms.chemotype` 검색어로 세 DB를 찾고, Python 규칙(예시값)으로 순위를 매긴다. 목록은 `reviews/CHEMOTYPE_candidates.csv`에 남는다. `pick-chemotype --top N`은 공개 PDF를 받은 문헌만 순위대로 N편 등록한다. 적합성은 에이전트1 답과 TARGET v1 검수에서 확인한다. 유료 논문 원문은 `add-source`로 넣는다.

## 변경과 재검수

- `status`에서 단계별 산출물은 파일 존재 여부를, 승인과 `evidence_db`는 현재 입력에 대해 유효한지를 표시한다. 이전 승인 기록은 `reviews.json`에 남는다.
- 목적 양식을 바꾸면 목적부터 다시 승인한다. 앞 단계를 재승인하면 뒤 검수지를 다시 만든다. 원문을 교체하면 해당 문헌의 `chemotype` 또는 `extract`부터 다시 실행한다. 철회 상태가 바뀌면 근거 표부터 다시 검수한다.
- 규칙표 2.2.1에서 검수 해시에 앞 승인과 추출 답, 원문 해시를 반영한다. 이전 형식의 프로젝트는 목적 승인이 유효하면 `chemotype`부터 새 검수지를 만든다. 원문을 이미 지웠다면 등록한 링크에서 다시 확보해야 한다.
- `purge-sources`는 승인 후 저장한 DB와 원문 해시가 일치하는 사본만 지운다. 화학형과 포함 문헌은 해당 단계의 검증된 원문 인용이 있어야 한다. 제외 문헌에는 검증된 선별 인용이 필요하다. DB에는 서지, 해시, 화학형·선별·추출 답과 인용이 남는다.
- 기본 `MOCK` 모드에서는 시험용 답을 등록하지 않으면 화학형과 원문 추출 결과가 비어 있다. 이 상태로도 명령 순서를 시험할 수 있다. 이때 원문 추출 답이 없는 포함 문헌은 삭제 대상에서 빠진다.

`add-publication --file`에는 `Publication` 형식 JSON(하나 또는 목록)을 준다. 필수는 `publication_key`(DOI면 `doi:10.…`), `title`이고, 연구 그룹 판정에 `authors`·`affiliations`, 근거 DB의 링크에 `url`을 넣는다.

## 판정을 읽는 법

- 1차 판정은 잠정이다. `DIFFICULT`는 "품종 변경 후보"이고, `NOT_ASSESSED`는 R-F1에 해당하지 않아 2차에서 판정한다는 뜻이다.
- 2차 판정이 `DIFFICULT`·`INSUFFICIENT_EVIDENCE`이면 TARGET v2 승인에 `override_feasibility: true`와 사유가 필요하다.
- 모든 기준 수치는 예시값이다(`rule_values`에 판정에 쓴 값이 남는다).

## 실제 API 시험

`HERB_LIVE_API=1 python -m pytest -q -s tests/live_api` (비용이 든다. 가짜 논문 5편, 호출 약 11회).
