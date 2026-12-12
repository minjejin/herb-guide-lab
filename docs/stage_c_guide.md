# C 단계(1차수: 대표 논문 조건 재현) 사용법

B 단계가 끝나 TARGET 버전 3이 `cultivar_decision: CONFIRM`으로 승인된 프로젝트에서 시작한다.
명령: `python -m herb_ai.stage_c.cli <명령> --project <ID>`. 가상 재배: `python -m virtual_farm.run --project <ID> --run <K>`.
설계와 결정은 `docs/decisions/stage_c_design.md`에 있다.

## 순서

| 단계안 | 명령 | 검수 |
|---|---|---|
| 9 설계 | `round1-template --crop OCIMUM_BASILICUM__GENOVESE` → 입력(작기 상한, 요인 → 설정값 대응표)을 고친다 → `propose --file …` | `review-apply --kind DESIGN --version 2`. 에이전트2 수정안을 쓰려면 `edits.accept_modifications`에 ID와 사유를 쓴다 |
| 10 작기 K | 가상: `python -m virtual_farm.run --project <ID> --run K`. 실제 재배: `import-measurements --run K --harvest … --gcms …` | 이상: `review-apply --run K --kind OPERATION_EVENT --version <n>` / 잠금: `lock-data --run K` → `review-apply --run K --kind DATA_LOCK --version <n>` |
| 11 분석 | `analyze` (모든 작기 잠금 뒤) | `review-apply --kind INTERPRETATION` |
| 12 근거 갱신 | `update-evidence` → 승인 → `save-evidence-v2` | `review-apply --kind EVIDENCE_TABLE --version 2` |

`status`에서 작기별 진행(`10_runs`)을 본다. 검수지의 버전 번호는 검수지 파일 이름(`reviews/<종류>_v<버전>.json`)에 있다.

## 결과 읽는 법

- `round1_design.json`: 시험 조건(처리 수준과 근거), 시험하지 않는 후보와 사유, 교차 배치, 등록된 예상 결과(결정론·에이전트2).
- `round1_report.json`: 조건마다 성분·생체중 효과(lnRR, 95% 신뢰구간), 재현 판정(REPRODUCED / CONTRADICTED / UNDETERMINED / NO_LITERATURE), 바람직도(대조군·처리), Python 판정(POSITIVE / NEGATIVE / UNDETERMINED), 예상 결과 채점.
- `round1_judgments.json`: 에이전트3 판정 기록 초안(설명). 판정 값은 Python 판정과 같아야 남는다.
- `evidence_db.v2.json`: 연구실 재현 결과를 별도 층으로 얹은 근거 DB. v1은 그대로 남는다.
