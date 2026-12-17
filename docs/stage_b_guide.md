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

누락·늦은 발견을 막는 검사(2026-12-17):
- `submit-round0`은 C 1차수 필터를 미리 돌린다.
  - 연구실에서 1차수로 시험할 수 있는 요인이 0개면 계획을 만들지 않는다. 요인별 사유를 보여 준다.
  - 근거 표 검수(`answer_edits`)나 1차수 입력·목적 양식 범위를 먼저 고친다.
  - 통과 요인이 있으면 DESIGN·TARGET 검수지의 `lab_testable_factors`에 목록과 사유가 있다.
  - 실현 가능성 판정은 그 요인의 근거만 쓴다.
- `lock-data` 검수지의 `target_row_gaps`는 목표 성분 행이 하나도 없는 선반이다. 그 성분은 미검출로 처리된다.
  - 실제 미검출이면 `reason`에 적고 승인한다.
  - 이름 매핑이 빠졌으면 `edits.compound_mappings`로 고친다.
  - 둘 다 없으면 승인되지 않는다.

`status`로 어디까지 왔는지 본다.

## 재배 중 검수와 데이터 재잠금

- 계획을 바꾸면 `DESIGN` 재승인이 필요하다. 재배를 시작한 뒤에는 같은 작기의 계획을 바꿀 수 없다. A 단계의 2차 승인이 유효해야 설정 파일을 내보내고 재배를 진행할 수 있다.
- 같은 날 여러 이상이 발생하면 검수지에 표시된 사건을 하나씩 처리하고 가상 재배 명령을 다시 실행한다. 다음 검수지가 같은 날짜에 나올 수 있다. 보정을 거부한 선반은 해당 보정을 적용하지 않는다.
- `lock-data`를 실행할 때마다 출력된 검수지의 버전을 확인한다. 예를 들어 `DATA_LOCK_v2.json`을 작성했다면 `review-apply --kind DATA_LOCK --version 2`로 승인한다. 승인 사본은 `data/locks/v2.json`에 남는다.
- 동일한 CSV도 다시 등록하면 재검수한다. 새 잠금을 승인하기 전에는 분석할 수 없다. 승인 후 `analyze`를 다시 실행하고 `TARGET` 버전 3을 검수한다. `status`에서 파일이 존재해도 승인 표시가 꺼져 있으면 해당 승인은 현재 자료에 사용할 수 없다.
- 이번 변경 전에 만든 프로젝트는 원본 CSV와 승인 이력을 보존한다. 이전 형식의 검수지와 잠금 사본은 자동 변환되지 않는다. 이미 시작한 작기의 기록은 그대로 두고, 재분석이 필요하면 별도 프로젝트에서 A 단계와 동일한 계획을 확인·승인한 뒤 원본 CSV를 등록한다.

## CSV 형식

- `harvest.csv`: `plant_id, shelf_id, fresh_weight_g, dry_weight_g, note` (plant_id는 계획서의 `S1-r1c1` 형식)
- `gcms.csv`: `sample_id, plant_id, compound_raw, conc, unit, lod, batch_id, method_id` (검출 한계 미만은 `conc`를 비운다)

열 이름과 식물별 수확 행은 중복될 수 없다. 시료 ID 하나는 식물 한 주에만 연결한다. 계획서의 선반·채취 대상과 수확 기록을 확인한다. 매핑 후 식물별로 같은 성분이 중복되거나 함량 단위가 섞이면 입력 자료를 확인해 다시 등록한다.

성분 행이 없으면 측정 여부를 알 수 없다. 미검출은 해당 행을 남기고 `conc`를 비운다. 양의 `lod`가 없으면 대체 농도를 계산하지 않고 검출 비율에만 반영한다. 등록된 시료가 전부 제외되거나 모두 성분명 매핑을 기다리는 상태에서는 잠금을 승인할 수 없다.

## 결과 읽는 법

- `baseline_report.json`: 성분별 상대 조성(기하평균), 검출 비율, 식물·선반 분산(log 척도), 선반·가장자리 효과, 처리당 필요한 선반 수(예시 기준: 핵심 성분 20% 차이, 검정력 0.8, 유의수준 0.05).
- 선반이 2개면 선반 분산의 자유도가 1이라 필요 반복 수는 대략값이다(보고서 경고).
- `feasibility_3.json`: 품종 기준 향을 0차수 실측값으로 바꾼 3차 판정. 규칙은 2차와 같다.
- `interpretation.json`: 에이전트3 해석문 초안. 검증을 통과한 문장만 남고, 통과하지 못하면 "초안 없음"이다. 판정과 결정은 초안이 아니라 Python 판정과 연구원 검수가 정한다.

변경 배경과 시험 근거는 [B 단계 1차 검수 및 수정 기록](reviews/2026-12-12-stage-b.md)에서 확인한다.
