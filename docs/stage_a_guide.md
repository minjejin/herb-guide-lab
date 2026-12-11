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

## 순서

| 단계안 | 명령 | 검수 |
|---|---|---|
| 1 목적 입력 | `form-template --crop OCIMUM_BASILICUM__GENOVESE` → 양식을 고친다 → `submit-form --file …` | `review-apply --kind REQUIREMENTS` |
| 2 화학형·1차 판정 | `add-publication --role CHEMOTYPE --file pub.json` → `add-source --key <키> --pdf <파일>` → `chemotype` | `review-apply --kind TARGET --version 1` |
| 3 검색·선별 | `search`(또는 `add-publication --role CANDIDATE`) → `screen` | `review-apply --kind SCREENING` |
| 4 추출·근거 표 | `retractions` → `fetch-oa`(받지 못한 원문은 `add-source`) → `extract` | `review-apply --kind EVIDENCE_TABLE` |
| 4 근거 DB·2차 판정 | `save-evidence-db` → `feasibility2` | `review-apply --kind TARGET --version 2` |
| 원문 삭제 | `purge-sources` (근거 DB 저장 뒤에만 됨) | |

`status`로 어디까지 왔는지 본다. 앞 단계 승인이 없으면 다음 명령은 멈춘다.

`add-publication --file`에는 `Publication` 형식 JSON(하나 또는 목록)을 준다. 필수는 `publication_key`(DOI면 `doi:10.…`), `title`이고, 연구 그룹 판정에 `authors`·`affiliations`, 근거 DB의 링크에 `url`을 넣는다.

## 판정을 읽는 법

- 1차 판정은 잠정이다. `DIFFICULT`는 "품종 변경 후보"이고, `NOT_ASSESSED`는 R-F1에 해당하지 않아 2차에서 판정한다는 뜻이다.
- 2차 판정이 `DIFFICULT`·`INSUFFICIENT_EVIDENCE`이면 TARGET v2 승인에 `override_feasibility: true`와 사유가 필요하다.
- 모든 기준 수치는 예시값이다(`rule_values`에 판정에 쓴 값이 남는다).

## 실제 API 시험

`HERB_LIVE_API=1 python -m pytest -q -s tests/live_api` (비용이 든다. 가짜 논문 5편, 호출 약 11회).
