# 검수 기록: C 단계 짝 배치(PAIRED_SCREEN)와 독립 공간 두 개 (2026-12-13)

브랜치 `claude/c-paired-screen`(기점 `claude/auto-literature-search`, da0342e). 근거: 연구원이 정한 진행 방식(`docs/decisions/lab_workflow_stages.md` 부록 B), 승인된 구현 계획.

## 1. 바뀐 것

| 영역 | 파일 | 바뀐 점 |
|---|---|---|
| 설계 입력·기록 | `herb_ai/domain/round1.py` | `Round1Input.layout`(기본 `PAIRED_SCREEN`, 옛 방식 `CROSSOVER`), `max_runs`(None = 제한 없음), `CrossoverRun.shelf_arms`(옛 필드는 읽을 때 채움), `ConditionResult.control_sources`. 옛 설계 파일(layout 키 없음)은 `CROSSOVER`로 읽는다 |
| 배치 | `herb_ai/stage_c/select.py` | `paired_screen_runs`, `paired_run_count`, `run_cap`(배치별 상한), 방 단위 요인은 두 트레이가 다른 방일 때만 통과 |
| 분석 | `herb_ai/stage_c/analysis.py` | `fit_two_group`(공통 분산 t 근사 95% 구간), `analyze_paired_condition`(처리 대 합친 기준). 판정·재현·바람직도 규칙은 `judge`, `reproduce`, `arm_summary`로 빼서 두 경로가 같이 쓴다. 옛 교차 설계 계산은 그대로 |
| 파이프라인 | `herb_ai/stage_c/pipeline.py` | 작기 설정은 `shelf_arms`로 만든다(라벨은 옛 교차 설계 형식 유지). 분석은 `_paired_results`(0차수 두 트레이 + 모든 대조 트레이를 합친 기준)와 `_crossover_results`로 나눔 |
| 가상 연구실 | `virtual_farm/lab.py` | 방마다 측정값을 낸다. 방의 설정값은 그 방 선반의 처리 설정값을 따른다. 방 단위 고장은 `room_id`로 방을 고른다(없으면 첫 방). 방 보정은 그 방 고장만 고친다 |
| 감시 | `herb_ai/stage_b/monitor.py` | 방 측정값은 그 방 선반의 설정값과 비교한다 |
| D 단계 | `herb_ai/stage_d/pipeline.py` | `next-round`는 짝 배치 C 설계를 "D 단계는 새 C 배치를 아직 받지 않는다(다음 작업에서 사용자와 설계)"로 멈춘다 |
| 템플릿 | `herb_ai/knowledge/templates/round1.*.json`, `round0.*.json` | C 기본 `layout: PAIRED_SCREEN`, `max_runs: null`. 0차수 S2를 방 R2에 둔다(방 두 개) |
| 도구 | `tools/make_stage_start.py` | `--until D`(C를 실제로 돌리는 경로)는 옛 교차 설계를 명시한다(`layout CROSSOVER`, `max_runs 4`) |
| 시험 | `tests/test_stage_c_paired.py`(새 파일, 38개), `tests/test_stage_c.py`·`test_stage_d.py`·`test_stage_d_space.py`·`tools/oc_stage_d.py`(교차 설계 명시) | 아래 3절 |
| 문서 | `docs/decisions/lab_workflow_stages.md`(C 9·11번 + 부록 B), `docs/decisions/stage_c_design.md`(7장 6~10번), `docs/stage_c_guide.md`, `docs/windows_anaconda_guide.md` 7.4, `docs/STATUS.md` | |

## 2. 사용자 가정과 결정 (2026-12-13)

- 작기 1은 {대조, 조건 1}, 이후 작기마다 두 트레이에 조건 두 개씩, 홀수로 남으면 {대조, 그 조건}. 작기 수 = 1 + ⌈(N−1)/2⌉. 요인 수 N은 근거와 선별로 정한다. 요인 수의 예시 숫자는 코드·문서·예시값 어디에도 쓰지 않았다.
- 처리 트레이는 합친 기준 자료와 비교한다. 합친 기준 자료는 0차수 두 트레이와 C의 모든 대조 트레이다.
- 작기 사이 통제하지 못하는 변동과 공간 차이는 고려하지 않는다. 보정과 경고를 두지 않는다. 시험은 경고가 없는지도 확인한다.
- 트레이 두 개는 독립 공간이다. 두 트레이가 다른 방에 있으면 온도·이산화탄소·습도 처리를 허용한다.
- D 단계는 짝 배치를 받지 않는다. 조합 찾기 방식은 다음 작업에서 정한다.

## 3. 기존 시험의 바뀐 기대값(이유 기록)

| 시험 | 바뀐 것 | 이유 |
|---|---|---|
| `tests/test_stage_b_review.py` | 날마다 측정값 8개 → 14개(방 2 × 방 측정 6 + 선반 2 × 광량 1) | 독립 공간에서 방마다 측정값을 낸다. 기대값 식에 이유를 적었다 |
| `tests/test_virtual_farm_variants.py` (바이트 단위 기준) | 0차수 계획을 방 하나짜리 배치로 고정 | 기준 해시는 방 하나짜리 엔진 출력이다. 엔진이 옛 출력과 같은지 계속 본다(통과) |
| `tests/test_stage_d_stats.py` (`_plant_rows` 기준 구현) | 기준 행에 `arm`을 추가 | 식물 행에 트레이 배정을 더했다 |
| `tests/test_stage_c.py`, `test_stage_d.py`, `test_stage_d_space.py`, `tools/oc_stage_d.py` | `R1 = {**R1, "layout": "CROSSOVER", "max_runs": 4}` | 교차 설계를 전제로 한 시험이다. 템플릿이 새 기본으로 바뀌었다 |
| `tests/test_make_stage_start.py` | 통과(변경 없음) | `--until D`가 교차 설계를 쓰므로 D 경로가 그대로 돈다 |

## 4. 검증

- 전체 시험: `python -m pytest -q` → **424 통과, 4 건너뜀**(2026-12-13, 코드 변경 뒤 실행, 모의 모드·가상 재배 시설).
- 새 시험 `tests/test_stage_c_paired.py` 38개: 작기 수 공식(0~7), 배치(조건마다 처리 트레이 한 번, 첫 작기 대조, 홀수 끝 대조), 상한(짝 None·7, 교차 4 → 2), 옛 기록 읽기, 방 필터(다른 방 통과, 같은 방·정보 없음 제외), 상한 초과 기록, 두 집단 손계산(평균 차 1, 제곱합 4, 자유도 4), 판정 규칙, 합친 기준 자료 구성(식물 3 + 11, 자유도 12), 방별 설정값·방 고장·알 수 없는 방 거부, 방별 감시, 전체 흐름(설계 → 작기 → 잠금 → 분석 → 해석 승인), D 거부.
- 명령줄 경로(깨끗한 사본, 모의 모드): `make_stage_start --until C` → `round1-template` → `propose` → `review-apply DESIGN` → `virtual_farm.run --run 1` → `lock-data` → `review-apply DATA_LOCK` → `analyze` → `review-apply INTERPRETATION`. 모든 단계 종료 코드 0. 기준 자료는 0차수 S1·S2(각 12)와 작기 1 S1(12). 경고 없음. D `next-round`는 "D 단계는 새 C 배치를 아직 받지 않는다"로 멈춤(종료 코드 1).
- 개념어 검사: `python tools/check_concept_terms.py` → 0건.
- 실제 Claude API 시험: 하지 않았다. 이 기록의 결과는 모두 모의 모드다(`docs/STATUS.md`에 MOCK_TESTED로 적음).

## 5. 한계와 열린 사항

- 이 명령줄 시연 자료는 문헌 근거가 빛 품질 요인 하나뿐이라 조건이 1개다. 여러 작기 흐름은 `paired_c` 시험 픽스처가 덮는다.
- 목적 양식 템플릿에 이산화탄소·습도의 연구실 조절 범위가 없다. 두 요인은 "조절 범위가 없음"으로 거부된다. 값은 연구원이 정해야 하므로 임의로 넣지 않았다.
- 기존 t 분위수 `t_quantile`은 Cornish-Fisher 근사다. 자유도 4에서 2.7694로 정확값 2.7764와 약 0.3% 차이가 난다. 교차 설계 결과에도 쓰이므로 바꾸지 않았다. 정확 분위수로 바꿀지는 따로 정한다.
- 가상 재배 시설의 정답 파일에 온도 반응 계수가 없으면 온도 효과는 0이다(가정값). 실제 연구에서는 정답이 없다.
- D 단계는 짝 배치를 받지 않는다. 조합 찾기·토의·반복을 이 방식으로 D에 반영하는 설계는 다음 작업이다.
