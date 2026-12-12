# B 단계(0차수: 기준 재배) 사용법

A 단계가 끝나 TARGET 버전 2가 승인된 프로젝트에서 시작한다. 같은 프로젝트 폴더(`projects/<ID>/`)를 쓴다.
명령: `python -m herb_ai.stage_b.cli <명령> --project <ID>`. 가상 재배는 `python -m virtual_farm.run --project <ID>`.
연구원 검수 방법(검수지 JSON + `review-apply`)은 A 단계와 같다(`docs/stage_a_guide.md`).

## 순서

| 단계안 | 명령 | 검수 |
|---|---|---|
| 5 계획 | `round0-template --crop OCIMUM_BASILICUM__GENOVESE` → 입력(설정값, 시설 배치, 측정 절차서, 감시 허용 폭)을 고친다 → `submit-round0 --file …` | `review-apply --kind DESIGN` |
| 5 설정 파일 | `export-config` (내보내기 전용. 연구원이 제어기에 직접 입력한다) | |
| 6 재배 | 가상: `python -m virtual_farm.run --project <ID> [--fault HVAC_FAILURE:10:4.0]` | 이상이 생기면 멈추고 `reviews/OPERATION_EVENT_v<n>.json`이 생긴다 → `review-apply --kind OPERATION_EVENT --version <n>` → 같은 명령으로 이어 간다 |
| 6~7 실측 | 실제 재배를 했으면 `import-measurements --harvest harvest.csv --gcms gcms.csv` | |
| 7 잠금 | `lock-data` | `review-apply --kind DATA_LOCK` (미등록 성분명 매핑, 제외할 시료·식물) |
| 7~8 분석 | `analyze` (기준 데이터 → 3차 판정 → 에이전트3 해석문 초안) | `review-apply --kind TARGET --version 3` (`cultivar_decision`: CONFIRM / ADJUST_TARGET / STOP) |

`status`로 어디까지 왔는지 본다.

## CSV 형식

- `harvest.csv`: `plant_id, shelf_id, fresh_weight_g, dry_weight_g, note` (plant_id는 계획서의 `S1-r1c1` 형식)
- `gcms.csv`: `sample_id, plant_id, compound_raw, conc, unit, lod, batch_id, method_id` (검출 한계 미만은 `conc`를 비운다)

## 결과 읽는 법

- `baseline_report.json`: 성분별 상대 조성(기하평균), 검출 비율, 식물·선반 분산(log 척도), 선반·가장자리 효과, 처리당 필요한 선반 수(예시 기준: 핵심 성분 20% 차이, 검정력 0.8, 유의수준 0.05).
- 선반이 2개면 선반 분산의 자유도가 1이라 필요 반복 수는 대략값이다(보고서 경고).
- `feasibility_3.json`: 품종 기준 향을 0차수 실측값으로 바꾼 3차 판정. 규칙은 2차와 같다.
- `interpretation.json`: 에이전트3 해석문 초안. 검증을 통과한 문장만 남고, 통과하지 못하면 "초안 없음"이다. 판정과 결정은 초안이 아니라 Python 판정과 연구원 검수가 정한다.
