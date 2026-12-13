# 공개 원문 받기 대체 경로 (2026-12-13)

## 범위와 근거

- 기준 버전: `main` 4655255(PR #11 병합 뒤).
- 계기: 사용자가 Windows PC에서 A 단계를 실제로 실행했다. `fetch-oa` 결과 포함 논문 9편 가운데 1편만 받았다(논문 키와 결과 문구만 받았고, 원문은 받지 않았다).

  | 결과 문구 | 편수 | 학술지 예 |
  |---|---|---|
  | 받음 | 1 | MDPI |
  | 오픈 액세스 PDF 링크 없음 | 4 | Wiley 1, Elsevier 2, MDPI 1 |
  | 받지 못함: europepmc.org: HTTPError | 3 | MDPI 2, Wiley 오픈 액세스 학술지 1 |
  | 받지 못함: PDF가 아닌 응답 | 1 | MDPI |

- 원인 분석(코드 확인):
  1. 유료 학술지 논문은 공개 원문이 없다. 코드로 해결할 수 없다.
  2. 공개 PDF 링크는 검색 DB가 준 값 하나만 썼다(OpenAlex 대표 위치 하나, Europe PMC OA PDF 하나, PubMed는 링크 없음). 공개 논문인데도 링크가 비었거나 소개 페이지로 연결될 수 있다.
  3. Europe PMC 내려받기 서버의 HTTP 오류가 일시적인지 확인하지 않고 바로 실패로 끝냈다. 같은 날 Europe PMC 검색 시간 초과도 있었다. 일시 오류라는 점은 확인하지 않은 가설이다.
  4. 링크 하나가 실패하면 다른 공개 위치를 시도하지 않았다.
- 사용자 결정(2026-12-13): 2·3·4번을 코드로 줄인다. 1번은 사람이 구하거나 선별에서 제외한다.

## 바꾼 것

| 파일 | 변경 |
|---|---|
| `herb_ai/knowledge/search.py` | `_fetch`: 응답 본문과 최종 주소를 돌려준다. HTTP 오류 코드를 메시지에 넣고, 일시 오류(시간 초과, 연결 오류, 429, 5xx)를 `transient`로 표시한다. `_get`은 이것을 감싼다(동작 같음) |
| 〃 | `download`: PDF 요청 헤더를 쓴다. PDF가 아니면 `NotPdf`(본문, 최종 주소 포함)를 올린다. `NotPdf`는 `SearchUnavailable`의 하위 형식이라 기존 처리와 맞는다 |
| 〃 | `lookup_pdf_locations(doi)`: DOI로 공개 위치를 모은다. OpenAlex의 공개 위치 전체(`best_oa_location`, `locations` 중 `is_oa`), Europe PMC의 OA PDF와 PubMed Central·Europe PMC PDF 주소(PMCID가 있고 공개일 때), Unpaywall(환경 변수 `HERB_UNPAYWALL_EMAIL`을 설정했을 때만), DOI 소개 페이지. 조회 실패는 `errors`에 남기고 계속한다. `is_oa`는 하나라도 공개면 참, 조회된 곳이 모두 아니면 거짓, 모르면 없음 |
| 〃 | `pdf_url_from_html`: 소개 페이지의 `citation_pdf_url` 메타 태그(학술지 공통 서지 태그)에서 PDF 주소를 찾는다. 속성 순서, 상대 주소, HTML 문자 참조를 처리한다 |
| 〃 | `fetch_open_pdf(pub, dest)`: 검색 DB 링크 → 조회한 PDF 위치 → 소개 페이지 PDF 링크 순서로 시도한다. PDF 대신 소개 페이지가 오면 그 페이지의 PDF 링크를 따라간다. 같은 주소는 한 번만 시도한다. 일시 오류는 같은 주소를 `DOWNLOAD_ATTEMPTS`(2)회까지 `RETRY_DELAY`(2초) 간격으로 시도한다. 한 편에 PDF 주소는 `MAX_PDF_URLS`(8)곳까지다. 수치는 예시값이다 |
| `herb_ai/stage_a/pipeline.py` `_fetch_oa_one` | `fetch_open_pdf`를 쓴다. 성공 문구는 `받음(출처)`다. 실패는 원인별 세 문구로 나눈다: 공개 원문 없음(유료로 보임) / 공개 위치는 있으나 자동으로 받지 못함(시도한 곳과 결과 4곳까지) / 공개 원문 위치를 찾지 못함. 감사 기록 `SOURCE_FETCH`에 시도한 주소, 결과, 공개 여부, 조회 실패를 남긴다 |
| 〃 `pick_chemotype` | 성공 판단을 `== "받음"`에서 `startswith("받음")`으로 바꿨다(성공 문구에 출처가 붙기 때문) |
| `tests/test_chemotype_search.py` | `net` 고정 장치에서 `lookup_pdf_locations`를 빈 결과로 바꾸고 `RETRY_DELAY`를 0으로 둔다. 시험이 네트워크에 나가지 않게 하기 위해서다. 기대값은 바꾸지 않았다 |
| `tests/test_oa_fetch.py`(새 파일) | 시험 10개(아래) |
| 문서 | `docs/windows_anaconda_guide.md` 7.2 ④(대체 경로, 출력 문구 표, Unpaywall 설정, 원문을 못 구한 논문 제외 방법), `docs/STATUS.md` 행 |

지키는 원칙:

- 공개 원문만 찾는다. 유료 원문을 우회하지 않는다. 소개 페이지의 PDF 링크가 로그인 페이지를 돌려주면 실패로 남긴다.
- 요청에 사용자 정보를 넣지 않는다. Unpaywall은 연락용 이메일을 요구해서, 사용자가 환경 변수로 직접 설정한 경우에만 그 요청에 쓴다. 출력·감사 기록에는 남기지 않는다(조회 실패 기록은 호스트와 오류 종류만 남긴다).
- 응답 내용은 데이터로만 다룬다. 소개 페이지에서는 `citation_pdf_url` 값 하나만 읽는다.

## 검증

모두 Linux(Python 3.13)에서 네트워크 응답을 바꿔 끼워 했다.

| 시험(`tests/test_oa_fetch.py`) | 확인한 것 |
|---|---|
| `test_html_meta_pdf_link_any_attribute_order_and_relative` | 메타 태그 속성 순서, 상대 주소, `&amp;` 처리, 태그 없음 |
| `test_stored_link_works_without_lookup` | 검색 DB 링크가 되면 추가 조회를 하지 않는다 |
| `test_transient_error_is_retried_but_permanent_is_not` | 503은 다시 시도해 받는다. 403은 다시 시도하지 않는다 |
| `test_falls_back_to_other_open_locations` | 검색 DB 링크 실패 → OpenAlex 위치 실패 → PubMed Central에서 받음, 시도 순서 |
| `test_landing_page_instead_of_pdf_follows_citation_pdf_url` | "PDF가 아닌 응답"이던 경우: 소개 페이지의 PDF 링크로 받음 |
| `test_no_link_uses_doi_landing_page` | "링크 없음"이던 경우: DOI 소개 페이지에서 PDF 링크를 찾아 받음 |
| `test_url_limit_and_no_duplicate_attempts` | 같은 주소 한 번, 주소 상한 |
| `test_lookup_collects_openalex_europepmc_and_unpaywall_only_with_email` | 비공개 위치 제외, PMC 주소, DOI 소개 페이지, 이메일 없으면 Unpaywall 조회 안 함 |
| `test_lookup_failure_is_recorded_not_raised` | 조회 실패는 기록하고 계속, DOI 없으면 조회 없음 |
| `test_stage_messages_classify_failure_and_audit` | 세 실패 문구, 조회 실패 안내, `받음(OpenAlex)`, 원문 등록, 임시 파일 삭제, 감사 기록 |

- `tests/test_chemotype_search.py` 9개는 그대로 통과했다.
- 미실행: 실제 OpenAlex·Europe PMC·PubMed Central·Unpaywall·출판사 사이트에서 받는지. 이 클라우드 환경은 해당 호스트가 막혀 있다. 사용자 PC에서 같은 프로젝트로 `fetch-oa`를 다시 실행해 확인해야 한다.

## 남은 한계

- 출판사가 자동 요청(브라우저가 아닌 요청)을 막으면 공개 논문이어도 받지 못한다. 이때는 "공개 위치는 있으나 자동으로 받지 못함"으로 나오고, 브라우저로 받아 `add-source`로 넣는다. 브라우저인 척하는 요청은 하지 않는다.
- 공개 여부 판단은 OpenAlex·Europe PMC·Unpaywall 색인을 따른다. 색인이 틀리면 분류도 틀릴 수 있다.
- 논문 한 편에 조회 2~3회와 주소 여러 곳을 시도하므로, 실패하는 논문이 많으면 전보다 오래 걸린다(일시 오류 재시도에 2초씩).
- `pick-chemotype --top`도 같은 대체 경로를 쓴다. 후보마다 조회가 늘어난다.

## 최종 확인

- `python -m pytest -q`: 396 passed, 4 skipped. 기준 386개에 새 시험 10개를 더한 수다.
- `python tools/check_concept_terms.py`: 옛 개념 표현 0건.
- 이 클라우드 환경에서 실제 주소로 `fetch_open_pdf`를 한 번 불렀다. 모든 호스트가 막혀(URLError) 받지 못했고, 출력은
  "받지 못함: 공개 PDF 주소 1곳을 시도했으나 자동으로 받지 못함[…] (공개 원문 조회 실패: OpenAlex, Europe PMC. …)"였다.
  이 결과를 보고 조회 실패 안내를 문구에 더하고, 주소 수는 PDF 주소만 세도록 고쳤다. 고친 뒤 위 시험을 다시 돌렸다.
