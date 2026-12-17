# E 단계(확인 재배, 합격 판정과 생장 가이드·보고서, 지식 DB) 사용법

D 단계 새 경로(PAIRED_COMBO)를 마친 프로젝트에서 시작한다. 조건은 두 가지다.
- NEXT_ROUND vK를 FINALIZE로 승인했다(K = D 마지막 차수).
- D 명령줄 `handoff`로 `d/handoff_e.json`을 만들었다. 옛 경로(CROSSOVER) 인계 파일은 받지 않는다.

명령은 `python -m herb_ai.stage_e.cli <명령> --project <ID>`이다. 가상 재배는 `python -m virtual_farm.run --project <ID> --run <n>`,
가상 관능 패널은 `python -m virtual_farm.run --project <ID> --sensory`이다. 구현 결정은 `docs/decisions/stage_e_paired.md`에 있다.
이 안내서는 **초안**이다. 운영 결정 E1~E5는 2026-12-14에 연구원이 확정했고, 가이드 상태 규칙(E4-a)도 확정했다.
판정 보류 뒤 다시 기르기(E1-b, 연구원 선택·작기 합쳐 판정)는 아래 "판정 보류 뒤 다시 기르기" 절에 따라 한다. 다시 기르는 최대 E 작기 수(E1-b-cap)는
임시 결정이다(`docs/reviews/2026-12-14-의사결정-필요.md`, `docs/reviews/2026-12-14-e1b-보류-뒤-다시-기르기.md`).

E 단계에서 Python과 에이전트의 몫은 다음과 같다.
- **Python:** E 작기 계측 판정, 관능 분석, 종합 판정, 생장 가이드 조립, 문서의 모든 숫자를 정한다.
- **에이전트3:** S14 보고서와 S15 가이드 설명문 초안만 쓴다. 숫자는 슬롯 참조로만 쓰고 Python이 채운다.
- **연구원:** 모든 승인을 검수지로 한다. 종합 판정을 **낮추기만** 할 수 있다(올릴 수는 없다).

실제 장비는 작동시키지 않는다. 설정 파일은 내보내기만 하고, 가상 재배 시설로만 재배를 돌린다.

## 순서

| 단계안 | 명령 | 검수 |
|---|---|---|
| 16 입력 | `e-template --crop <작물 프로파일>` → `<프로젝트>/e_input.draft.json`을 고친다. **`cultivation_method`(재배 방식)는 꼭 쓴다.** 패널원 ID(`panel`), 관능 척도(`sensory`), 임시 결정(`provisional`)을 확인한다 | — |
| 16 설계 | `design --file e_input.draft.json`(이미 승인된 설계가 그대로면 그 검수지를 돌려준다. 다시 만들려면 `--redo`) | `review-apply --kind DESIGN --version <K+1>`. 승인하면 원장 예측이 등록되고 합친 기준 자료 구성이 동결된다 |
| 16 작기 n | 설정 파일 `export-config --run n`(내보내기 전용) → 가상 재배 `python -m virtual_farm.run --project <ID> --run n` 또는 실제 측정 `import-measurements --run n --harvest … --gcms …` | 이상 사건 `review-apply --kind OPERATION_EVENT --version <v>`. 잠금 `lock-data --run n` → `review-apply --kind DATA_LOCK --version <v>` |
| 16 관능 | `sensory-sheet`(부호 → 시료 식물 표 `e/sensory_codes.csv`, 점수 양식 `e/sensory_scores_template.csv`) → 패널 평가 → `import-sensory --file <점수 CSV>`. 가상 패널: `python -m virtual_farm.run --project <ID> --sensory` | — |
| 17 분석 | `analyze`(E 작기 판정 → 관능 분석 → 원장 채점 → 종합 판정 → 에이전트3 S14 초안) | `review-apply --kind INTERPRETATION --version <K>`. 수정 항목은 없다 |
| 17 문서(필요할 때) | 초안이 없거나 직접 쓰려면 `doc-template --slot S14`(또는 S15) → 틀의 `author`와 각 절 `body`를 쓴다 → `doc-submit --slot S14 --file <파일>` | — |
| 17 가이드 | `guide-build`(E_CONFIRMED면 생장 가이드 JSON·Markdown + S15 초안, 아니면 보고서만 요약) | `review-apply --kind GUIDE_RELEASE --version 1` |
| 18 지식 DB | GUIDE_RELEASE 승인 때 자동으로 넣는다. `knowledge-verify`로 해시 사슬을 확인한다 | — |

그 밖의 명령: `status`(E 상태: 차수, 승인, 종합 판정, 최종 결과), `lock-data --run n --force --reason <사유>`(E 작기
다시 잠그기. GUIDE_RELEASE 전까지만. INTERPRETATION이 STALE이 된다). 에이전트를 부르는 명령(`analyze`, `guide-build`)은
`--mode AUTO|MOCK|CLAUDE`를 받는다(기본 AUTO: API 키가 있으면 실제 Claude, 없으면 모의).

종료 코드는 0이 정상, 1이 거부·오류(표준 오류에 사유), 2가 사용법 오류다.

## E 작기 구성 (결정 E1)

- `CFM_PLUS_CTL`(기본): 작기 1회, 트레이 두 개 {확정 조합, 관행 대조}. 선반에는 정렬 순서대로 고정 배정한다.
- `CFM_TWO_TRAYS`: 작기 1회, 확정 조합 두 트레이. 같은 작기 대조 시료가 없어 관능 자료는 늘 없음(MISSING)이다.
- 판정은 확정 조합 트레이를 D 인계 때 동결한 합친 기준 자료(0차수 트레이와 C 대조 트레이, D 인계 구성 그대로)와 비교한다(식물 단위 모형).
  E 대조 트레이는 판정에 넣지 않고 숫자만 보고한다(E1-a). 작기·선반 차이는 보정하지 않는다(B6).

## 판정 보류 뒤 다시 기르기 (결정 E1-b)

E 작기 판정(`e_acceptance`)이 보류(HELD)이면 연구원이 **보고서만** 또는 **다시 기르기**를 고른다. 미충족(FAILS)이나
충족(MEETS)에서는 다시 기를 수 없다. E 입력 `provisional.regrow_on_hold`가 `RESEARCHER_CHOICE`(기본)일 때만 열리고,
`NONE`이면 늘 보고서만이다. 합친 E 작기 수가 `regrow_max_e_runs`(예시값 3, 임시 결정 E1-b-cap, 연구원 확인 전)에 이르면
더 다시 기를 수 없다. `status`의 `regrow.allowed`와 `regrow.why`에 지금 가능한지와 이유가 있다.

1. `guide-build` 뒤 GUIDE_RELEASE 검수지(`--version i`, i = 지금 시도 번호)의 `allowed_options`에 `REGROW`가 있으면
   `meta_option: "REGROW"`와 사유 `reason`(필수)을 쓰고 `review-apply --kind GUIDE_RELEASE --version i`로 승인한다.
   이때 `e/final.json`과 지식 DB 가이드·보고서는 만들지 않고, 선택은 `e/regrows.json`에 남는다.
2. `regrow-design`으로 같은 조성(같은 처리군·설정값·동결 기준 자료)의 다음 E 작기 설계를 만든다 →
   `review-apply --kind DESIGN --version <다음 차수>`. 이 설계 승인의 부모는 1의 REGROW 승인이다.
3. 작기 n: `export-config --run n`(작기마다 설정값 해시를 남긴다) → 가상 재배 또는 실측 넣기 → `lock-data --run n` →
   DATA_LOCK 승인. 순서는 첫 E 작기와 같다.
4. `sensory-sheet`로 이 작기의 맹검 부호를 **새로** 만든다(작기마다 부호가 다르다. 패널원 ID는 같은 등록부를 쓴다) →
   `import-sensory --file …`. 가상 패널은 `python -m virtual_farm.run --project <ID> --sensory`.
5. `analyze` → `review-apply --kind INTERPRETATION --version <K + 시도 번호 − 1>`. 판정은 모든 E 작기의 확정 조합 트레이를
   합쳐 동결 기준 자료와 비교하고(식물 단위 모형), 관능은 패널원마다 작기별 짝 차이의 평균 하나로 관문을 본다. 합친 판정은
   충족 작기 하나로 센다(E3-a). 승인 사슬·설정값 조건은 모든 E 작기에 대해 본다.
6. `guide-build` → `review-apply --kind GUIDE_RELEASE --version <i + 1>`. 또 보류면 1부터 같은 방법으로 고른다.

시도 2 이후 파일은 `e/attempt<i>/` 아래에 따로 쓴다(첫 시도 파일은 그대로 남는다). 보고서와 가이드에는 합친 E 작기 수와
앞 시도가 보류(사유)여서 연구원이 다시 기르기를 골랐다는 문장이 들어가며, 숫자는 모두 Python 슬롯에서 온다.

## 관능 점수 CSV 형식

첫 줄은 열 이름이다. 열은 정확히 다음 다섯 개다.

```
panelist_id,sample_code,quality_score,offflavor_score,session_date
P01,AB3K,7,2,2026-12-20
P01,QW7M,6,2,2026-12-20
```

- `panelist_id`: E 입력 `panel`에 등록한 ID만(이름은 쓰지 않는다).
- `sample_code`: `sensory-sheet`가 만든 맹검 부호만. 어떤 부호가 어떤 처리인지는 `e/sensory_key.json`에 있다. 패널원에게
  보이지 않게 한다.
- `quality_score`(높을수록 좋음), `offflavor_score`(높을수록 이취가 강함): E 입력 `sensory.score_min~score_max`(예시 1~9).
- 패널원마다 모든 부호에 한 줄씩 쓴다. 관문 판정은 패널원별 (확정 조합 − 대조) 짝 차이 구간으로 한다:
  품질 차 하한 ≥ −1.0, 이취 차 상한 ≤ +1.0, 패널원 ≥ 5(모두 예시값, E2).
- INTERPRETATION을 승인한 뒤 다시 넣으려면 `import-sensory --file … --force --reason <사유>`. 그 승인은 STALE이 되므로
  `analyze`부터 다시 한다.

## 종합 판정과 낮추기만

`analyze` 검수지의 `summary.verdict`에 조건별 참·거짓(`conditions`)과 사유가 있다. E_CONFIRMED는 조건이 **모두** 참일 때만이다:
E 작기 판정 MEETS, 기준 자료 정상(보류 없음, 동결 해시와 같음), 관능 관문 통과(관문일 때), 승인 사슬 유효, 내보낸 설정 파일의
확정 조합 설정값이 인계 값과 같음, 충족 작기 수 ≥ 목적 양식 `rounds_meeting_required`(E3-a).

`e-design`은 기른 뒤 보고서 전용(REPORT_ONLY)으로만 끝날 설정을 미리 거부한다(2026-12-17).
- E가 MEETS여도 충족 작기 수가 목적 횟수에 못 미치는 경우(`count_d_runs_toward_required`와 D 충족 수)
- 관능이 관문인데 다음 가운데 하나에 해당하는 경우
  - 관행 대조 트레이가 없다(CFM_TWO_TRAYS).
  - 패널원이 `sensory_min_panelists`보다 적다.
  - 선반마다 GC-MS가 아닌 식물이 관능 시료 식물 수보다 적다.
- 오류 문장의 항목을 `e/e_input.json`이나 목적 양식에서 고친다.

GUIDE_RELEASE 검수지의 `allowed_options`가 고를 수 있는 값이다. 검수지에 쓰는 것:
- `meta_option`: E_CONFIRMED면 `RELEASE` 또는 `REPORT_ONLY`(이때 사유 `reason` 필수), 아니면 `REPORT_ONLY`만.
  E 작기 판정이 보류이고 다시 기르기가 열려 있으면 `REGROW`(사유 필수)도 고를 수 있다(위 절).
  판정이 보고서만인데 `RELEASE`를 고르면 거부한다(올리기 금지). 거부(`REJECTED`)는 늘 할 수 있고 지식 DB에 넣지 않는다.
- `flag_acks`: `requires_ack`에 있는 항목(지금은 `TEST_ONLY`)마다 `{"flag": "TEST_ONLY", "reason": "…"}`.

## TEST_ONLY의 뜻

가이드 상태(결정 E4-a)는 측정 자료가 모두 실측 CSV이고 예시값이 하나도 없을 때만 DELIVERABLE 후보가 된다. 가상 재배
시설 자료가 섞이거나 목적 양식·D 입력·E 입력에 예시값이 있으면 늘 **TEST_ONLY**다. 지금 템플릿은 모두 예시값이라
실제로는 늘 TEST_ONLY다. TEST_ONLY 가이드와 문서는 맨 위에 "> 농장 제공 불가(완성본 아님, TEST_ONLY): 가상 재배 자료나 예시값으로 만든 문서다."(생장 가이드는 끝말이 "생장 가이드다")가 붙고,
지식 DB에도 `test_only`로 표시되어 가이드 찾기에서 기본으로 빠진다. **농장주에게 주지 않는다.**

## 만들어지는 파일 (`<프로젝트>/`)

| 파일 | 내용 |
|---|---|
| `e/e_input.json`, `e/e_design.json` | E 입력, E 설계 부속(기준 자료 구성·해시, 맹검 부호 해시, 임시 결정 스냅숏) |
| `d/round<K>/design.json` | E 작기 설계(kind CONFIRM, 원장 예측) |
| `e/sensory_key.json`, `e/sensory_codes.csv`, `e/sensory_scores_template.csv`, `e/sensory/scores.csv` | 맹검 부호, 시료 표, 점수 양식, 등록한 점수 |
| `e/gate.json`, `e/sensory_result.json`, `e/verdict.json`, `e/scoring.json` | E 작기 판정, 관능 분석, 종합 판정, 원장 채점(정보) |
| `e/guide/guide.json`, `e/guide/guide.md` 또는 `e/guide/report_only.json` | 생장 가이드(JSON 원본, Markdown 표) 또는 보고서만 요약 |
| `e/docs/S14.md`, `e/docs/S15.md` | 보고서, 가이드 설명문(렌더링 결과). `*_check.json`은 검사 결과. S14 끝에는 D 토의 기록(차수마다 회차 메모·에이전트2 답변·승인 결정)을 Python이 부록으로 붙인다 |
| `e/regrows.json`, `e/attempt<i>/…` | 다시 기르기 선택 기록, 시도 2 이후의 맹검 부호·판정·문서·가이드 |
| `e/final.json` | GUIDE_RELEASE 결과. 있으면 E 단계가 끝난 것이고 E 명령을 다시 받지 않는다 |
| `<projects-dir>/_knowledge/` | 지식 DB(여러 프로젝트가 같이 쓴다) |
