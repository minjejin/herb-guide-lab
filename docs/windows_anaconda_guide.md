# Windows Anaconda Prompt 실행 가이드 (zip 내려받기, 단계별 따로 실행)

이 문서는 GitHub에서 저장소를 zip으로 내려받아 Windows PC의 **Anaconda Prompt**에서 A·B·C·D 단계를 하나씩 따로 실행해 보는 방법이다.
E 단계는 아직 코드가 없다(설계 문서만 있다, 아래 "E 단계" 절).

- A 단계는 실제 Claude API와 실제 논문 검색으로 돌린다(API 키 필요, 비용 발생).
- B·C·D 단계는 `tools/make_stage_start.py`로 그 단계 직전까지 끝난 **시연용 프로젝트**를 만든 뒤 시작한다.
  시연용 프로젝트는 가짜 논문 5편, 모의 LLM, 모의 연구원(모든 검수지 승인), 가상 재배 시설로 만든다. 실제 결과가 아니다.
- 실제 장비는 어떤 단계에서도 작동시키지 않는다. 재배는 가상 재배 시설로만 돌리고, 설정 파일은 내보내기만 한다.

단계 순서와 역할은 `docs/decisions/lab_workflow_stages.md`, 단계별 자세한 설명은 `docs/stage_a_guide.md`~`docs/stage_d_guide.md`에 있다.
이 문서는 그 명령을 Windows에서 그대로 칠 수 있게 옮긴 것이다.

> 이 가이드의 명령은 Linux에서 같은 내용으로 검증했다. Windows PC 자체에서는 아직 실행해 보지 않았다.
> 경로 구분자(`\`)와 환경 변수 설정(`set`)만 Windows 형식으로 바꿨다. 문제가 생기면 "9. 문제 해결"을 먼저 본다.

---

## 1. 준비물

| 항목 | 설명 |
|---|---|
| Anaconda(또는 Miniconda) | 시작 메뉴에서 "Anaconda Prompt"를 연다 |
| 저장소 zip | GitHub 저장소 화면 → 초록색 **Code** 버튼 → **Download ZIP** |
| Claude API 키 | A 단계 실제 실행용. Claude Console에서 발급한다. B·C·D 시연에는 필요 없다 |
| 텍스트 편집기 | 검수지 JSON을 고칠 때 쓴다. VS Code를 권장한다. 메모장을 쓰면 "UTF-8"(BOM 없음)로 저장한다 |
| 인터넷 | A 단계의 논문 검색(OpenAlex, Europe PMC, PubMed), 철회 확인(Crossref), 공개 원문 내려받기 |

## 2. 내려받기와 압축 풀기

1. GitHub에서 **Code → Download ZIP**을 누른다. `main` 브랜치 zip은 `herb-guide-lab-main.zip`이다.
   - 다른 브랜치를 받으려면 브랜치를 고른 뒤 Download ZIP을 누른다.
     주소 형식은 `https://github.com/minjejin/herb-guide-lab/archive/refs/heads/<브랜치 이름>.zip`이다.
     압축을 풀면 폴더 이름이 `herb-guide-lab-<브랜치 이름에서 / 를 - 로 바꾼 것>`이 된다.
2. 짧고 공백이 없는 경로에 푼다. 예: `C:\herb\herb-guide-lab-main`
   - 바탕 화면, OneDrive 폴더, 한글·공백이 들어간 경로는 피한다(동기화가 파일을 잠그거나 경로가 길어질 수 있다).
   - `docs\source` 아래 한글 파일 이름이 깨져 보이면 7-Zip이나 반디집으로 다시 푼다. 코드 실행에는 영향이 없다.
3. 압축을 푼 폴더 바로 아래에 `herb_ai`, `virtual_farm`, `tools`, `tests`, `pyproject.toml`이 보여야 한다.
   이 폴더를 **저장소 루트**라고 부른다. 모든 명령은 저장소 루트에서 실행한다.

## 3. 환경 만들기 (처음 한 번)

Anaconda Prompt에서:

```bat
conda create -n herb python=3.12 -y
conda activate herb
cd /d C:\herb\herb-guide-lab-main
pip install "pydantic>=2.11" "pdfplumber>=0.11" "numpy>=1.24" "anthropic>=2.16" "pytest>=8"
```

- Python은 3.11 이상이어야 한다(3.12 권장).
- `pip install -e .`는 쓰지 않는다. 이 저장소는 설치용 패키지 설정이 없어 실패한다(최상위 폴더 여러 개를 패키지로 자동 인식하지 못한다).
  설치 없이 저장소 루트에서 `python -m ...`으로 실행하면 된다.
- `cd /d`의 `/d`는 드라이브가 다를 때(예: D 드라이브) 함께 옮겨 가게 한다.

### 매번 창을 열 때

```bat
conda activate herb
cd /d C:\herb\herb-guide-lab-main
set PYTHONUTF8=1
```

`PYTHONUTF8=1`은 출력과 파일을 UTF-8로 다루게 한다. 한글이 든 출력을 파일로 저장할 때 깨지지 않게 한다.

## 4. 설치 확인

```bat
python -m pytest -q
python tools\check_concept_terms.py
```

- 시험은 370개쯤이고 2~5분 걸린다(PC 성능에 따라 다르다). 끝에 `passed`가 나오고 `failed`가 없으면 된다. `skipped`는 실제 API 시험이라 기본으로 건너뛴다.
- 옛 개념 검사는 `0건`이 나와야 한다.

## 5. Claude API 키 (A 단계 실제 실행용)

### 그 창에서만 쓰기 (권장)

```bat
set ANTHROPIC_API_KEY=sk-ant-여기에_키
```

- `=` 앞뒤에 공백을 넣지 않고, 따옴표도 넣지 않는다.
- 창을 닫으면 사라진다. 새 창에서는 다시 설정한다.
- 키가 들어갔는지는 값을 출력하지 않고 확인한다.

```bat
python -c "import os; print('키 있음' if os.environ.get('ANTHROPIC_API_KEY') else '키 없음')"
```

### 계속 쓰기 (선택)

`setx ANTHROPIC_API_KEY sk-ant-여기에_키`는 사용자 환경 변수에 저장한다. **새로 연 창부터** 적용된다.
이렇게 하면 모든 프로그램이 키를 볼 수 있다. 공용 PC에서는 쓰지 않는다. 지우려면 Windows "시스템 환경 변수 편집"에서 삭제한다.

### 키를 다룰 때 지킬 것

- 키를 파일(`.env`, 메모, 배치 파일)에 적어 저장소 폴더에 두지 않는다. zip 폴더를 다시 공유하거나 GitHub에 올릴 때 함께 나갈 수 있다.
- 키를 채팅, 스크린숏, 출력 로그에 붙이지 않는다. 코드도 키 값을 출력하거나 기록하지 않는다.

### LLM 모드(`--mode`)

| 값 | 뜻 |
|---|---|
| `AUTO`(기본) | API 키와 `anthropic` 패키지가 있으면 실제 Claude API, 없으면 모의 모드 |
| `CLAUDE` | 실제 Claude API만 쓴다. 키가 없거나 호출이 실패하면 멈춘다(모의로 몰래 바꾸지 않는다) |
| `MOCK` | 모의(규칙 기반) 모드. 비용이 없다 |

키를 설정한 창에서는 `AUTO`가 곧 실제 API다. B·C·D 시연을 비용 없이 하려면 LLM 명령에 `--mode MOCK`을 붙이거나, 키를 설정하지 않은 새 창에서 한다.
실제 API는 호출마다 비용이 든다. 처음에는 논문 수를 줄여(`search -n 5`) 돌려 보고 Claude Console에서 사용량을 확인한다.

## 6. 공통: 연구원 검수 방법

단계마다 AI 초안과 Python 계산이 끝나면 검수지가 생긴다: `projects\<프로젝트 ID>\reviews\<종류>_v<버전>.json`
명령 출력 마지막 줄에 검수지 경로가 나온다.

1. 편집기로 검수지를 연다. `summary`를 읽는다(답, 인용문, 쪽, 인용 대조 결과, 계산 결과).
2. 맨 위 필드를 채운다.

   ```json
   "decision": "APPROVED",
   "reviewer": "홍길동",
   "reason": "확인함",
   ```

   - `decision`: `APPROVED` / `APPROVED_WITH_EDITS`(고칠 것이 있을 때, `edits`에 쓴다) / `REJECTED`
   - 거부, 수정, 판정 강행(`override_feasibility: true`)에는 `reason`이 꼭 있어야 한다.
   - 고칠 것의 형식은 검수지의 `edits_example`에 있다.
3. UTF-8로 저장하고, 그 단계 명령줄의 `review-apply`를 실행한다.

   ```bat
   python -m herb_ai.stage_a.cli review-apply --kind REQUIREMENTS --version 1 --project MY_BASIL
   ```

4. `status`로 승인이 반영됐는지 본다. 검수지를 만든 뒤 산출물이 바뀌었으면 반영이 거부된다(다시 만들어 검수한다).

- 앞 단계 승인이 없거나 무효(STALE)가 되면 다음 명령은 "중단: …"을 내고 멈춘다.
- JSON 문법이 틀리면(쉼표 빠짐 등) 반영이 실패한다. VS Code는 문법 오류를 빨간 줄로 보여 준다.

## 7. 단계별 실행

각 단계 명령은 `python -m herb_ai.stage_<a|b|c|d>.cli <명령> --project <ID>` 형식이다.
산출물은 `projects\<ID>\`, 논문 원문은 `corpus\<ID>\`(공유·커밋하지 않는다)에 생긴다.
작물 프로파일 ID는 지금 `OCIMUM_BASILICUM__GENOVESE`(스위트바질 Genovese) 하나다.

### 7.1 시작점 만들기 (B·C·D를 따로 해 볼 때)

```bat
python tools\make_stage_start.py --until B --project DEMO_B
python tools\make_stage_start.py --until C --project DEMO_C
python tools\make_stage_start.py --until D --project DEMO_D
```

| `--until` | 만들어지는 상태 | 그 단계 첫 명령 |
|---|---|---|
| `B` | A 단계 완료(TARGET v2 승인) | `stage_b.cli round0-template` |
| `C` | B 단계 완료(0차수 재배·분석, TARGET v3 품종 확정 승인) | `stage_c.cli round1-template` |
| `D` | C 단계 완료(1차수 재배·해석, 근거 DB v2 저장) | `stage_d.cli d-template` |

- 몇 초 안에 끝난다. 끝나면 다음에 칠 명령을 출력한다.
- 같은 이름의 프로젝트가 있으면 멈춘다. 다른 이름을 쓰거나 `--force`로 지우고 다시 만든다.
- 시연용 프로젝트에는 `DEMO_README.txt`가 생긴다. 목적 양식은 시험용 "도달 가능 양식"(가정값)이다.
  예시 양식을 쓰면 D 단계가 곧바로 목표 조정(ADJUST_TARGET)으로 끝나서 D 흐름을 볼 수 없기 때문이다.
- 가상 재배 시설의 정답 변형은 `--variant`(기본 `V1`, 가정값), 시드는 `--seed`(기본 7)다.
  `--until C`·`D`로 만든 프로젝트에는 이 값이 이미 고정돼 있다. 이후 `virtual_farm.run`에서는 `--truth-variant`와 `--seed`를 생략하면 된다(생략하면 고정값을 쓴다).
  `--until B`로 만든 프로젝트는 아직 재배 전이라, B 단계의 첫 가상 재배에서 준 `--truth-variant` 값(생략하면 기본 정답)으로 고정된다.

A 단계에서 직접 만든 실제 프로젝트도 B·C·D를 같은 명령으로 이어 간다. 시작점 스크립트는 단계를 따로 연습할 때만 쓴다.

### 7.2 A 단계: 준비 (실제 API, 실제 논문)

여기서는 프로젝트 ID를 `MY_BASIL`로 쓴다. API 키를 설정한 창에서 한다(5절).

**① 목적 입력**

```bat
python -m herb_ai.stage_a.cli form-template --crop OCIMUM_BASILICUM__GENOVESE --project MY_BASIL
```

`projects\MY_BASIL\purpose_form.draft.json`을 편집기로 고친다(목표 향 조성, 수량 하한, 연구실 조절 범위, 합격 기준). 모든 기본값은 예시값이다.

```bat
python -m herb_ai.stage_a.cli submit-form --file projects\MY_BASIL\purpose_form.draft.json --project MY_BASIL
python -m herb_ai.stage_a.cli review-apply --kind REQUIREMENTS --version 1 --project MY_BASIL
```

(각 `review-apply` 전에 6절처럼 검수지를 채운다.)

**② 품종 화학형 문헌과 1차 실현 가능성 판정**

품종의 기준 향 조성을 보고한 논문(화학형 문헌)이 1편 이상 필요하다. 자동으로 찾는 것이 기본이다.

```bat
python -m herb_ai.stage_a.cli search-chemotype -n 10 --project MY_BASIL
python -m herb_ai.stage_a.cli pick-chemotype --top 3 --project MY_BASIL
python -m herb_ai.stage_a.cli chemotype --project MY_BASIL
python -m herb_ai.stage_a.cli review-apply --kind TARGET --version 1 --project MY_BASIL
```

- `search-chemotype`: 목적 양식의 품종명(`candidate_cultivars`)과 화학형 검색어(정유 조성, chemotype, GC-MS 등)로 OpenAlex, Europe PMC, PubMed를 검색한다.
  Python이 정해진 규칙으로 순위를 매긴다(예시값): 품종명이 있으면 +2, 화학형 검색어는 하나당 +1(최대 2), 공개 PDF가 있으면 +1, 초록이 없으면 −1.
  - 전체 목록은 `projects\MY_BASIL\reviews\CHEMOTYPE_candidates.csv`(엑셀)와 `chemotype_search.json`에 남는다.
  - 이 단계에서는 아직 아무 논문도 등록하지 않는다.
- `pick-chemotype --top 3`: 순위대로 내려가며 공개 PDF를 내려받는다. 받은 논문만 화학형 문헌으로 등록하고, 3편을 채우면 멈춘다. PDF가 없거나 받지 못한 논문은 "건너뜀"과 사유를 출력한다.
  - 목록을 보고 직접 고르려면 `pick-chemotype --keys doi:10.xxxx/aaa,doi:10.xxxx/bbb`를 쓴다(쉼표로 구분, 공백 없이). 지정한 논문은 모두 등록한다. 공개 PDF를 받지 못한 논문은 직접 구한 PDF를 `add-source --key <키> --pdf <파일>`로 넣은 뒤 `chemotype`을 실행한다.
- `chemotype`: 에이전트1이 등록된 논문 원문을 읽고 질문표에 원문 인용으로 답한다. Python은 그 답으로 1차 판정(R-F1)을 한다.
  관련 없는 논문이 섞이면 그 논문은 답이 비거나 "불명확"으로 나온다. 연구원이 TARGET v1 검수지에서 확인한다.
- 스캔 이미지 PDF는 글자를 뽑을 수 없어 답이 비게 된다. 글자를 선택할 수 있는 PDF를 쓴다.

**누가 무엇을 하는가:**

| 일 | 맡는 쪽 |
|---|---|
| 논문 검색과 순위 매기기 | Python. 정해진 검색어와 규칙을 쓰고, 검색 기록이 남아 다시 할 수 있다 |
| 원문을 읽고 화학형 질문에 답하기 | 에이전트1 |
| 목표와 판정 승인 | 연구원 |
| 공개되지 않은 유료 논문 PDF 구하기 | 사람(기관 구독 등). 자동으로 받을 수 없다 |

**수동으로 넣기**(자동 검색으로 찾지 못했거나, 이미 갖고 있는 논문을 쓸 때): 서지 JSON을 만든다(예: `C:\herb\pubs\chem.json`).

```json
{
 "publication_key": "doi:10.1234/example.2020.001",
 "title": "논문 제목",
 "doi": "10.1234/example.2020.001",
 "year": 2020,
 "authors": ["저자1", "저자2"],
 "affiliations": ["소속"],
 "url": "https://doi.org/10.1234/example.2020.001"
}
```

```bat
python -m herb_ai.stage_a.cli add-publication --role CHEMOTYPE --file C:\herb\pubs\chem.json --project MY_BASIL
python -m herb_ai.stage_a.cli add-source --key doi:10.1234/example.2020.001 --pdf C:\herb\pdf\chem.pdf --project MY_BASIL
```

그 뒤 `chemotype` → `review-apply --kind TARGET --version 1`은 같다. 자동과 수동을 섞어 써도 된다.

**③ 논문 검색과 선별**

```bat
python -m herb_ai.stage_a.cli search -n 5 --project MY_BASIL
python -m herb_ai.stage_a.cli screen --project MY_BASIL
python -m herb_ai.stage_a.cli review-apply --kind SCREENING --version 1 --project MY_BASIL
```

- `search`는 OpenAlex, Europe PMC, PubMed에서 DB마다 `-n`편(기본 25)을 찾아 합친다. 처음에는 `-n 5`로 작게 시작한다.
  DB 하나가 실패해도 나머지 결과로 진행하고 출력의 `errors`에 남긴다.
- `screen`은 찾은 논문마다 에이전트1을 한 번씩 부른다(논문 수만큼 비용).
- 선별 목록은 엑셀용 `reviews\SCREENING_list.csv`로도 나온다. **엑셀에서 연 채로 다음 명령을 돌리면 파일이 잠겨 실패할 수 있다.** 닫고 실행한다.
- 직접 고른 논문을 넣으려면 `add-publication --role CANDIDATE --file …`을 쓴다(목록 JSON도 된다).

**④ 원문 확보, 추출, 근거 표**

```bat
python -m herb_ai.stage_a.cli retractions --project MY_BASIL
python -m herb_ai.stage_a.cli fetch-oa --project MY_BASIL
```

- `retractions`는 Crossref에서 철회·정정 여부를 확인한다.
- `fetch-oa`는 포함 논문 가운데 원문이 없는 것의 공개 원문 PDF를 내려받는다. 공개(오픈 액세스) 원문만 받는다.
  - 검색 DB가 준 링크가 실패하거나 비어 있으면 다른 공개 위치를 차례로 시도한다:
    DOI로 찾은 OpenAlex 공개 위치 전체 → Europe PMC·PubMed Central → (설정했으면) Unpaywall → 논문 소개 페이지의 PDF 링크(`citation_pdf_url`).
  - 시간 초과나 서버 오류(5xx) 같은 일시 오류는 같은 주소를 한 번 더 시도한다(예시값: 2회, 2초 간격). 논문 한 편에 PDF 주소는 8곳까지 시도한다.
  - 출력 문구의 뜻:

    | 문구 | 뜻과 할 일 |
    |---|---|
    | `받음(출처)` | 받았다. 괄호는 받은 곳 |
    | `공개 원문 없음(…유료로 보임)` | 공개 원문 색인에 공개본이 없다. 구독 등으로 구해 `add-source`로 넣거나 선별에서 제외한다 |
    | `받지 못함: 공개 PDF 주소 N곳을 시도했으나 자동으로 받지 못함[…]` | 공개본은 있지만 사이트가 자동 내려받기를 막았을 수 있다. 브라우저로 받아 `add-source`로 넣는다 |
    | `받지 못함: 공개 원문 위치를 찾지 못함(유료일 수 있음)[…]` | 어디서도 공개 위치를 찾지 못했다. 구하거나 제외한다 |

  - 시도한 주소와 결과는 `projects\MY_BASIL\audit.jsonl`의 `SOURCE_FETCH` 기록에 남는다.
  - Unpaywall(공개 원문 색인)은 연락용 이메일을 요구해서 기본으로는 쓰지 않는다. 쓰려면 그 창에서 `set HERB_UNPAYWALL_EMAIL=연구실_이메일`을 한다. 이 값은 Unpaywall 요청에만 쓰이고 출력하지 않는다.
  - 받지 못한 논문은 직접 구한 PDF를 `add-source --key <키> --pdf <파일>`로 넣는다.
    키는 `fetch-oa` 출력, `projects\MY_BASIL\reviews\SCREENING_v1.json` 또는 `status`에서 확인한다.
  - 원문을 끝내 구할 수 없는 논문은 `SCREENING_v1.json`을 `APPROVED_WITH_EDITS`로 고쳐 `edits.decision_overrides`에 `EXCLUDE`와 사유를 적고 다시 `review-apply --kind SCREENING --version 1`을 한다. `extract`는 포함 논문 가운데 원문이 없는 것이 하나라도 있으면 멈춘다.

```bat
python -m herb_ai.stage_a.cli extract --project MY_BASIL
python -m herb_ai.stage_a.cli review-apply --kind EVIDENCE_TABLE --version 1 --project MY_BASIL
```

`extract`는 포함된 논문마다 에이전트1이 원문에서 실험 조건과 결과를 인용과 함께 뽑는다. 원문 길이에 따라 비용이 가장 많이 드는 단계다.

**⑤ 근거 DB와 2차 실현 가능성 판정**

```bat
python -m herb_ai.stage_a.cli save-evidence-db --project MY_BASIL
python -m herb_ai.stage_a.cli feasibility2 --project MY_BASIL
python -m herb_ai.stage_a.cli review-apply --kind TARGET --version 2 --project MY_BASIL
```

2차 판정이 `DIFFICULT` 또는 `INSUFFICIENT_EVIDENCE`면 검수지에 `"override_feasibility": true`와 `reason`을 써야 승인할 수 있다.

**⑥ 원문 정리와 상태 확인**

```bat
python -m herb_ai.stage_a.cli purge-sources --project MY_BASIL
python -m herb_ai.stage_a.cli status --project MY_BASIL
```

`purge-sources`는 근거 DB에 인용과 해시가 남은 원문 사본만 `corpus\MY_BASIL\`에서 지운다. 원문 PDF는 저작권이 있으니 공유하지 않는다.

**비용 없이 A 단계 순서만 익히려면:** 키를 설정하지 않은 창에서 같은 명령을 친다(모의 모드). 이때 화학형과 추출 답은 비어 있어 근거 표가 비고, 그 프로젝트로는 C·D까지 의미 있게 가지 못한다. B·C·D 연습은 7.1의 시작점을 쓴다.

**실제 API 연결만 빠르게 확인하려면**(A 단계, 가짜 논문 5편, 호출 약 11회):

```bat
set HERB_LIVE_API=1
python -m pytest -q -s tests\live_api\test_stage_a_live.py
set HERB_LIVE_API=
```

`tests\live_api` 폴더 전체를 돌리면 B·C·D 에이전트 시험(호출 1회, 3회 안팎, 2회 안팎)까지 함께 돈다. 결과 요약은 `runs\`에 남는다.

### 7.3 B 단계: 0차수 기준 재배

```bat
python tools\make_stage_start.py --until B --project DEMO_B
python -m herb_ai.stage_b.cli status --project DEMO_B
```

**계획**

```bat
python -m herb_ai.stage_b.cli round0-template --crop OCIMUM_BASILICUM__GENOVESE --project DEMO_B
```

`projects\DEMO_B\round0_input.draft.json`을 확인한다(설정값, 선반 배치, 측정 절차, 감시 허용 폭. 모두 예시값).

```bat
python -m herb_ai.stage_b.cli submit-round0 --file projects\DEMO_B\round0_input.draft.json --project DEMO_B
python -m herb_ai.stage_b.cli review-apply --kind DESIGN --version 1 --project DEMO_B
python -m herb_ai.stage_b.cli export-config --project DEMO_B
```

`export-config`는 제어기 설정 파일(`controller_config.json`)을 **내보내기만** 한다. 장비를 작동시키지 않는다.

**가상 재배**

```bat
python -m virtual_farm.run --project DEMO_B --fault HVAC_FAILURE:10:4.0
```

- `--fault 종류:시작일:크기`는 이상 사건을 일부러 넣는 시험 옵션이다(예: 10일째 냉난방 고장으로 기온 +4℃). 빼도 된다.
- 이상이 감지되면 `"status": "ANOMALY"`와 함께 `reviews\OPERATION_EVENT_v<n>.json`이 생기고 멈춘다. 검수한 뒤 같은 명령으로 이어 간다.

```bat
python -m herb_ai.stage_b.cli review-apply --kind OPERATION_EVENT --version 1 --project DEMO_B
python -m virtual_farm.run --project DEMO_B
```

`"status": "DONE"`과 수확 행 수가 나오면 재배가 끝난 것이다.

**자료 잠금과 분석**

```bat
python -m herb_ai.stage_b.cli lock-data --project DEMO_B
python -m herb_ai.stage_b.cli review-apply --kind DATA_LOCK --version 1 --project DEMO_B
python -m herb_ai.stage_b.cli analyze --mode MOCK --project DEMO_B
python -m herb_ai.stage_b.cli review-apply --kind TARGET --version 3 --project DEMO_B
```

- `lock-data`가 출력한 검수지 이름의 버전(`DATA_LOCK_v1`)을 `--version`에 쓴다.
- TARGET v3 검수지에는 `"cultivar_decision"`(`CONFIRM` / `ADJUST_TARGET` / `STOP`)을 쓴다. C로 가려면 `CONFIRM`이다.
- 시연용 목적 양식은 3차 실현 가능성 판정이 "어려움"으로 나올 수 있다. 그때는 `"override_feasibility": true`와 `reason`도 쓴다.
- 결과: `baseline_report.json`(기준 조성, 분산, 필요 선반 수), `feasibility_3.json`, `interpretation.json`(에이전트3 해석 초안).
- 실제로 재배했다면 가상 재배 대신 `import-measurements --harvest harvest.csv --gcms gcms.csv`로 측정값을 넣는다(CSV 형식은 `docs/stage_b_guide.md`).

### 7.4 C 단계: 1차수 대표 논문 조건 재현

```bat
python tools\make_stage_start.py --until C --project DEMO_C
python -m herb_ai.stage_c.cli round1-template --crop OCIMUM_BASILICUM__GENOVESE --project DEMO_C
python -m herb_ai.stage_c.cli propose --file projects\DEMO_C\round1_input.draft.json --mode MOCK --project DEMO_C
python -m herb_ai.stage_c.cli review-apply --kind DESIGN --version 2 --project DEMO_C
```

`round1_design.json`에서 시험 조건과 등록된 예상 결과(에이전트2)를 본다. 에이전트2 수정안을 쓰려면 검수지 `edits.accept_modifications`에 ID와 사유를 쓴다.

**작기 1, 2 (작기마다 되풀이)**

```bat
python -m herb_ai.stage_c.cli export-config --run 1 --project DEMO_C
python -m virtual_farm.run --project DEMO_C --run 1
python -m herb_ai.stage_c.cli lock-data --run 1 --project DEMO_C
python -m herb_ai.stage_c.cli review-apply --kind DATA_LOCK --version 2 --project DEMO_C
```

- 잠금 버전은 프로젝트 전체 순번이다. 시연용 프로젝트에서는 0차수가 v1이라 작기 1은 v2, 작기 2는 v3이다. `lock-data` 출력의 파일 이름을 따른다.
- 이상 사건이 생기면 B와 같이 `review-apply --kind OPERATION_EVENT --version <n>` 뒤 같은 `virtual_farm.run` 명령으로 이어 간다(작기 K의 사건 번호는 K×100+1부터).

**분석과 근거 갱신**

```bat
python -m herb_ai.stage_c.cli analyze --mode MOCK --project DEMO_C
python -m herb_ai.stage_c.cli review-apply --kind INTERPRETATION --version 1 --project DEMO_C
python -m herb_ai.stage_c.cli update-evidence --project DEMO_C
python -m herb_ai.stage_c.cli review-apply --kind EVIDENCE_TABLE --version 2 --project DEMO_C
python -m herb_ai.stage_c.cli save-evidence-v2 --project DEMO_C
```

결과: `round1_report.json`(조건별 효과와 95% 구간, 재현 판정, Python 판정 POSITIVE / NEGATIVE / UNDETERMINED), `evidence_db.v2.json`.

### 7.5 D 단계: 조합 최적화

```bat
python tools\make_stage_start.py --until D --project DEMO_D
python -m herb_ai.stage_d.cli d-template --crop OCIMUM_BASILICUM__GENOVESE --project DEMO_D
python -m herb_ai.stage_d.cli next-round --file projects\DEMO_D\d_input.draft.json --mode MOCK --project DEMO_D
```

`d_input.draft.json`에서 작기·차수 상한, 설정 간격, 부작용 규칙, 납기를 고칠 수 있다(모두 예시값).

**다음 행동 검수지(NEXT_ROUND)**: `reviews\NEXT_ROUND_v2.json`에서 `recommendation`(Python 권고), `allowed_options`, `requires_ack`를 본다. 예를 들어 권고가 `CONTINUE`이고 확인할 플래그가 두 개면:

```json
"decision": "APPROVED",
"reviewer": "홍길동",
"reason": "권고대로 탐색 차수 진행",
"meta_option": "CONTINUE",
"flag_acks": [
  {"flag": "PLANT_LEVEL_DEPENDENT", "reason": "식물 단위 판정 의존을 확인함"},
  {"flag": "SENSITIVE_CHOICE", "reason": "후보 선택 민감도를 확인함"}
],
```

```bat
python -m herb_ai.stage_d.cli review-apply --kind NEXT_ROUND --version 2 --project DEMO_D
python -m herb_ai.stage_d.cli design --mode MOCK --project DEMO_D
python -m herb_ai.stage_d.cli review-apply --kind DESIGN --version 3 --project DEMO_D
```

DESIGN을 승인하면 예상 결과가 원장(`d\ledger.jsonl`)에 등록된다. 작기를 시작한 뒤에는 그 차수의 NEXT_ROUND·DESIGN을 다시 만들 수 없다.

**작기 3, 4, 5 (작기마다 되풀이)**

```bat
python -m virtual_farm.run --project DEMO_D --run 3
python -m herb_ai.stage_d.cli lock-data --run 3 --project DEMO_D
python -m herb_ai.stage_d.cli review-apply --kind DATA_LOCK --version 4 --project DEMO_D
```

시연용 프로젝트에서는 잠금 버전이 작기 3·4·5에 v4·v5·v6이다. `lock-data` 출력을 따른다. 이상 사건 번호는 작기 n × 100 + i다.

**차수 해석과 다음 결정**

```bat
python -m herb_ai.stage_d.cli analyze --mode MOCK --project DEMO_D
python -m herb_ai.stage_d.cli review-apply --kind INTERPRETATION --version 2 --project DEMO_D
python -m herb_ai.stage_d.cli next-round --mode MOCK --project DEMO_D
```

`NEXT_ROUND_v3.json`의 권고를 보고 고른다.

| 고른 옵션 | 다음 명령 |
|---|---|
| `CONTINUE` / `CONFIRM_ROUND` | `review-apply --kind NEXT_ROUND --version 3` → `design` → DESIGN v4 검수 → 작기 6부터 반복 |
| `FINALIZE`(`meta_target`에 처리 ID) | `review-apply …` → `handoff` → `d\handoff_e.json`(E 단계 입력) |
| `STOP` / `ADJUST_TARGET` | `review-apply …` → `stop-report` → `d\stop_report.json` 또는 `d\adjust_target.json` |

```bat
python -m herb_ai.stage_d.cli status --project DEMO_D
python -m herb_ai.stage_d.cli ledger-verify --project DEMO_D
```

- 권고와 다른 옵션을 고르면 `reason`이 꼭 있어야 하고 기록에 "권고 무시"로 남는다.
- 시연용 프로젝트에서는 2차수 뒤 권고가 `STOP`으로 나오는 경우가 많다. 알려진 특성이다(아래 "10. 알려진 한계").

### 7.6 E 단계: 생장 가이드 작성 (아직 코드 없음)

E 단계는 설계 문서(`docs\decisions\stage_e_design.md`)만 있고 명령줄이 없다(`docs\STATUS.md`: NOT_STARTED).
D 단계가 `FINALIZE`로 끝나면 생기는 `projects\<ID>\d\handoff_e.json`(확정 처리 설정값, 판정 이력, 적용 범위, 한계)이 E 단계의 입력이 될 예정이다.

## 8. 산출물 위치 요약

| 위치 | 내용 |
|---|---|
| `projects\<ID>\reviews\` | 검수지(`<종류>_v<버전>.json`), 선별 목록 CSV |
| `projects\<ID>\reviews.json`, `audit.jsonl` | 승인 기록, 감사 기록 |
| `projects\<ID>\` | A·B 산출물(근거 표, 근거 DB, 실현 가능성 판정, 0차수 보고서) |
| `projects\<ID>\c\run<K>\` | C 작기별 설정·재배·측정·잠금 |
| `projects\<ID>\d\` | D 입력, 처리 등록부, 원장, 차수별 폴더, 종료 산출물 |
| `corpus\<ID>\` | 논문 원문 사본(공유하지 않는다) |

프로젝트를 처음부터 다시 하려면 두 폴더를 지운다.

```bat
rmdir /s /q projects\DEMO_B
rmdir /s /q corpus\DEMO_B
```

## 9. 문제 해결

| 증상 | 원인과 해결 |
|---|---|
| `No module named 'herb_ai'` 또는 `'tests'` | 저장소 루트가 아닌 곳에서 실행했다. `cd /d C:\herb\herb-guide-lab-main` 뒤 다시 실행한다 |
| `No module named 'pydantic'` 등 | `conda activate herb`를 하지 않았거나 3절 `pip install`을 빠뜨렸다 |
| 한글이 깨져 보인다 | `set PYTHONUTF8=1`을 한다. 그래도 깨지면 `chcp 65001` 뒤 다시 실행한다 |
| `중단: …` | 단계가 거부됐다. 사유를 읽는다. 대개 앞 단계 승인이 없거나, 검수지 작성 뒤 산출물이 바뀌었거나, 필요한 필드(`reason`, `override_feasibility`, `cultivar_decision`, `flag_acks`)가 빠진 경우다. `status`로 확인한다 |
| 종료 코드 | 0이 정상이다. 거부는 A·B·C 명령줄이 2, D 명령줄과 가상 재배 명령이 1이다(D의 2는 사용법 오류). 가상 재배 명령은 정답 변형·시드가 프로젝트 기록과 다르면 2 |
| `거부: 요청한 정답 변형 …` | 프로젝트의 첫 작기에서 정해진 정답 변형과 다른 `--truth-variant`를 줬다. 옵션을 빼고 다시 실행한다 |
| 검수지 반영 때 JSON 오류(`Expecting ','`, `Unexpected UTF-8 BOM`) | 문법 오류이거나 "BOM 있는 UTF-8"로 저장했다. VS Code에서 고치거나 메모장에서 인코딩을 "UTF-8"로 저장한다 |
| `PermissionError` | 엑셀 등에서 그 파일(CSV·JSON)을 연 채로 실행했다. 닫고 다시 실행한다. OneDrive 폴더라면 다른 경로로 옮긴다 |
| `LLMFailure` / 인증 오류 | API 키가 없거나 틀렸다. 5절의 확인 명령으로 키가 설정됐는지 본다. `--mode CLAUDE`는 실패하면 모의로 바꾸지 않고 멈춘다 |
| `search` 결과 `errors`에 DB 이름 | 그 DB에 연결하지 못했다(네트워크, 방화벽, 시간 초과). 다른 DB 결과로 진행되며, 다시 실행하거나 `add-publication`으로 직접 넣는다 |
| `search-chemotype`가 0건이다 | 모든 DB 연결이 실패했으면 출력에 그 안내가 나온다(네트워크·방화벽 확인). 연결은 됐는데 0건이면 `-n`을 늘리거나 목적 양식의 품종명 철자를 확인한다. 안 되면 수동으로 넣는다 |
| PDF 답이 비었다 | 스캔 이미지 PDF라 글자를 뽑지 못했다. 글자를 선택할 수 있는 PDF를 구한다 |
| `pip install -e .` 실패 | 정상이다. 쓰지 않는다(3절) |

## 10. 알려진 한계

- 시연용 프로젝트(7.1)의 결과는 가짜 논문과 가정값 정답으로 만든 것이다. 실제 바질 재배 결과가 아니다.
- 모의 연구원 승인은 연습용이다. 실제 연구원 검수를 대신하지 않는다.
- D 단계 운영 특성 시뮬레이션에서 "거짓 STOP"이 높게 나왔다(정답 변형별 0.55~0.95). 후보가 C 수준을 넘지 못하는 경향이 있고, 대리 모델·후보 선택 방식은 검토 중이다(`docs\reviews\2026-12-12-stage-d.md` 5.2절).
- 실제 Claude API로 검증한 것은 A 단계(가짜 논문 5편)와 일부 에이전트 슬롯뿐이다. 실제 논문으로 A 단계 전체를 돌린 기록은 아직 없다(`docs\STATUS.md`).
- 실제 장비 작동 대상은 미확정이다. 어떤 명령도 장비를 움직이지 않는다.
