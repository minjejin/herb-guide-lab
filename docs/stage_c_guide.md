# C 단계(1차수: 대표 논문 조건 재현) 사용법

B 단계가 끝나 TARGET 버전 3이 `cultivar_decision: CONFIRM`으로 승인된 프로젝트에서 시작한다.
명령: `python -m herb_ai.stage_c.cli <명령> --project <ID>`. 가상 재배: `python -m virtual_farm.run --project <ID> --run <K>`.
설계와 결정은 `docs/decisions/stage_c_design.md`에 있다.

## 순서

| 단계안 | 명령 | 검수 |
|---|---|---|
| 9 설계 | `round1-template --crop OCIMUM_BASILICUM__GENOVESE` → 입력(배치 방식 `layout`, 작기 상한, 요인 → 설정값 대응표)을 고친다 → `propose --file …`. 기본 배치는 짝 배치(`PAIRED_SCREEN`)다. 작기 수는 요인 수 N으로 정해진다: 1 + ⌈(N−1)/2⌉ | `review-apply --kind DESIGN --version 2`. 에이전트2 수정안을 쓰려면 `edits.accept_modifications`에 ID와 사유를 쓴다 |
| 10 작기 K | 설정 파일: `export-config --run K`(내보내기 전용). 가상: `python -m virtual_farm.run --project <ID> --run K`. 실제 재배: `import-measurements --run K --harvest … --gcms …` | 이상: `review-apply --kind OPERATION_EVENT --version <n>`(작기 K의 번호는 K×100+1부터) / 잠금: `lock-data --run K` → `review-apply --kind DATA_LOCK --version <n>`. 검수 반영은 번호로 작기를 찾는다 |
| 11 분석 | `analyze` (모든 작기 잠금 뒤, 승인한 잠금 사본만 쓴다) | `review-apply --kind INTERPRETATION`. 수정 항목은 없다(고칠 것이 있으면 거부하고 사유를 남긴다) |
| 12 근거 갱신 | `update-evidence` → 승인 → `save-evidence-v2` | `review-apply --kind EVIDENCE_TABLE --version 2` |

`status`에서 작기별 진행(`10_runs`)을 본다. 작기 K의 재배·측정·잠금 파일은 `c/runK/` 아래에 있고, 0차수 파일과 승인은 건드리지 않는다.

승인 사슬: DESIGN v2는 TARGET v3(CONFIRM)를, INTERPRETATION은 DESIGN v2와 작기별 잠금 승인을, EVIDENCE_TABLE v2는 INTERPRETATION과 근거 DB v1 승인을 앞 승인으로 담는다. 앞 승인이나 내용이 바뀌면 뒤 승인은 무효가 되어 다음 명령이 멈춘다. 작기를 하나라도 시작하면 1차수 설계는 다시 제안·승인할 수 없다.

양액 탱크: 1차수 입력의 `tank_per_shelf`(기본 true, 사용자 확인)가 true면 EC·pH를 선반마다 재고, 양액(EC) 요인도 처리로 고를 수 있다. false면 EC·pH 요인은 제외된다. 검수지의 버전 번호는 검수지 파일 이름(`reviews/<종류>_v<버전>.json`)에 있다.

## 결과 읽는 법

- `round1_design.json`: 시험 조건(처리 수준과 근거), 시험하지 않는 후보와 사유, 작기별 트레이 배정(`shelf_arms`: 선반마다 조건 ID 또는 CTL=대조), 등록된 예상 결과(결정론·에이전트2).
- 짝 배치에서 대조(CTL)는 작기마다 쌓인 기준 자료다. 분석은 처리 트레이를 0차수 두 트레이와 C의 모든 대조 트레이를 합친 기준 자료와 비교한다. 작기 사이 차이는 보정하지 않는다(사용자 가정, 부록 B).
- 짝 배치 설계로는 D 단계(`next-round`)를 진행할 수 없다. "D 단계는 새 C 배치를 아직 받지 않는다"로 멈춘다.
- `round1_report.json`: 조건마다 성분·생체중 효과(lnRR, 95% 신뢰구간), 재현 판정(REPRODUCED / CONTRADICTED / UNDETERMINED / NO_LITERATURE), 바람직도(대조군·처리), Python 판정(POSITIVE / NEGATIVE / UNDETERMINED), 예상 결과 채점.
- `round1_judgments.json`: 에이전트3 판정 기록 초안(설명). 판정 값은 Python 판정과 같아야 남는다.
- `evidence_db.v2.json`: 연구실 재현 결과를 별도 층으로 얹은 근거 DB. v1은 그대로 남는다.
