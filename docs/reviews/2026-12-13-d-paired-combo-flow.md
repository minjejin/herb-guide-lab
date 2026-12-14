# 검수 기록: D 단계 새 경로(PAIRED_COMBO) 2·3단계: 파이프라인·명령줄·에이전트 (2026-12-13)

브랜치 `claude/d-paired-combo`(기점 21da1cc, 1단계: 조합 계산 모듈과 도메인 모델). 근거: 명세
`docs/decisions/stage_d_paired_combo.md`, 연구원 결정 필요 목록의 [임시 결정 P1~P4](연구원 확인 전).
모든 계수·임계값·상한·설정값은 예시값이고, 재배는 가상 재배 시설(정답 변형 V4, 가정값), 연구원은 SIMULATED, LLM은 모의다.
실제 API로는 아직 돌리지 않았다(MOCK_TESTED).

## 1. 바뀐 것

| 영역 | 파일 | 바뀐 점 |
|---|---|---|
| 새 경로 흐름 | `herb_ai/stage_d/combo_flow.py`(새 파일) | `ComboFlowMixin`(StageD가 상속). NEXT_ROUND v(k)·토의 회차·트레이 배정·DESIGN·분석·인계·중단 보고·상태. 메서드 이름은 `_combo_*`·`_paired`만 쓴다(StageD·StageC 메서드를 가리지 않게) |
| 분기 | `herb_ai/stage_d/pipeline.py` | C 설계 layout이 PAIRED_SCREEN이면 공개 메서드와 검수 고리가 `_combo_*`로 넘긴다. 예전의 "짝 배치 거부"는 없앴다. 옛 경로에서 `POOLED_REFERENCE`는 G0-6으로 거부한다. `status()["D"]["combo"]` |
| 도메인 | `herb_ai/domain/round_d.py` | `ComboRoundProposal`, `RoundReport.combo`(기본값이면 직렬화에서 빠져 옛 해시가 같다), `max_runs`·`max_rounds` None 허용(새 경로는 `combo.max_runs`를 쓴다) |
| 정지·분석 | `stop_rule.py`, `analysis.py` | 옛 경로 예산 계산은 None 상한을 거부한다. REGROW 칸은 미리 등록된 예측으로 본다 |
| 에이전트2 | `agents/agent2_decision.py`, `llm/schemas.py`, `llm/prompts.py`, `llm/mock_client.py`, `llm/grounding.py`, `stage_d/slots.py` | `propose_combo_pairs`(S18): 트레이 쌍 초안 + 연구원 메모 답. Python 검증 `check_combo_pairs`(후보 ID·설정값·하드 필터·방 규칙·근거 ID·예상 결과 범위)를 통과한 쌍만 남긴다. 모의 규칙 `_rule_combo_pairs`. REGROW를 잠긴 역할에 더했다 |
| 명령줄 | `herb_ai/stage_d/cli.py` | `next-round --revise`(새 경로 토의 회차). 다른 명령과 옛 경로에서는 거부 |
| 도구 | `tools/make_stage_start.py` | `--until D` 기본은 C 짝 배치 → D 새 경로. `--d-layout crossover`는 옛 교차 설계 → 옛 D 경로. `tools/oc_stage_d.py`와 기존 시험은 CROSSOVER를 그대로 명시한다 |
| 시험 | `tests/test_stage_d_combo_flow.py`(34개), `tests/test_stage_d_combo_e2e.py`(3개), `tests/test_make_stage_start.py`(배치 두 경우), `tests/test_stage_c_paired.py`(거부 시험 → 새 경로 진입 시험), `tests/live_api/test_stage_d_combo_live.py`, `tests/live_api/test_stage_c_paired_live.py`(실행하지 않음) | 아래 3절 |

## 2. 명세와 다르게 한 것(이유)

| 항목 | 구현 | 이유 |
|---|---|---|
| 현 최적 갱신 규칙 2 | 갱신 후보의 작기별 판정 등급이 현 최적 등급 이상이어야 한다는 조건을 더했다 | 더 나쁜 판정으로 현 최적이 바뀌는 것을 막는다 |
| 작기·차수 상한 | 새 경로는 `StageDInput.max_runs`·`max_rounds`를 쓰지 않고 `combo.max_runs`만 쓴다 | 새 경로는 차수 하나 = 작기 하나다 |
| INCUMBENT 트레이 | 예측은 미리 등록하지만 확정 자격(qualifying)에는 REGROW만 센다 | [임시 결정 P2] 문구 그대로 |
| 납기·GC-MS 예산 | `combo_stop_evaluate` 뒤에 적용한다(넘으면 CONTINUE·CONFIRM_ROUND를 빼고 권고를 STOP/BUDGET으로). 검수지·설계·작기 시작 때 다시 본다 | 계산 모듈은 예산을 모른다 |
| 강도 기준점 | D 입력이 SAME_ROUND_CONTROL이면 POOLED_REFERENCE로 바꿔 저장하고 trace에 남긴다. REFERENCE_SAMPLE은 거부 | 양식 기본값이 옛 경로 값이다. 새 경로에는 같은 차수 대조군이 없을 수 있다 |
| 비교 | 이번 차수 COMBO 대 현 최적(없으면 기준 자료) 비교는 누적 M_P로 한다 | 작기별 판정은 확정 자격에만 쓰고, 처리 사이 비교는 모든 작기의 기준 자료를 쓰는 누적 판정 쪽이 안정적이라고 보았다(명세 확인 필요). 2026-12-14 명세 7장에 적었다([수정 기록](2026-12-14-d-paired-combo-fix.md)) |
| 정체 판정 | 명세 8장("연속 작기 BETTER 없음")에 없는 "남은 후보 예측 ΔD 최대 < `stop.delta_min`" 조건을 함께 본다. REGROW·대조만 기른 작기도 정체 작기로 셌다 | 옛 경로 정체 규칙을 따랐다. 2026-12-14 명세 8장 문구를 구현대로 고치고, 새 조합이 없는 작기는 정체 작기 수에서 빼도록 코드를 고쳤다([수정 기록](2026-12-14-d-paired-combo-fix.md) 지적 6) |
| AGENT2 트레이 ref | 트레이 ID 또는 쌍 ID(같은 쌍을 두 줄 쓰면 순서대로 T1·T2) | 검수지에 쓰기 쉽게 |
| 에이전트2 쌍 수 상한 | `max_modifications`(예시값)를 쓴다 | 새 입력 항목을 만들지 않았다 |
| NEXT_ROUND 검수 대상 | 0차수 잠금 ID와 토의 회차 기록(마지막 회차 + 회차 목록 해시)을 넣었다 | 합친 기준 자료가 0차수를 쓰고, `--revise`가 승인을 STALE로 만들어야 한다 |
| 하드 필터 중복 검사 | 새 경로 기본 쌍·트레이 해석에서는 DUPLICATE·TRUST·EXTRAP을 빼고, 이미 잰 조합은 처리 등록부로 따로 막는다(다시 기르려면 REGROW) | 점 하드 필터의 중복 검사는 측정 목록이 비어도 대조 설정값과 비교해 REGROW·CTL 트레이를 막았다 |

## 3. 시험

- `tests/test_stage_d_combo_flow.py`: 0차수부터 C 짝 배치를 끝까지 돌린 프로젝트(정답 변형 V4)를 요인 2개·3개 두 경우로 만든다
  (요인 수는 매개변수다). NEXT_ROUND v2 검수지(트레이 배정 수정 항목, 옛 경로 산출물 없음, 보정·교대·무작위 문구 없음),
  요인 표와 순위표 두 개, 합친 기준 자료 구성과 해시(다시 계산해 대조), C 작기별 판정 이력, 토의 회차(번호 증가, 입력 재사용,
  잘못된 입력 거부, fix_factors), `--revise` 뒤 승인 STALE, 트레이 배정 승인과 설계 반영, 잘못된 배정 다섯 가지의 기록 전 거부,
  종료 선택에서 배정 거부, DESIGN(기본 쌍, 고정 배치, 예측 등록, 원장 게이트), 기준 자료 해시가 바뀌면 설계 거부.
- `tests/test_stage_d_combo_e2e.py`: NEXT_ROUND v2 → `--revise` 한 번 → REGROW + 에이전트2 트레이로 승인 → DESIGN → 가상 작기 →
  잠금 → 분석 → INTERPRETATION → … → FINALIZE → 인계 파일 검사. [임시 결정 P2]를 끄면 2차수에서 바로 FINALIZE.
  명령줄 경로(`next-round --file`, `--revise`, `review-apply`, `design`, `status`).
- 전체: `python -m pytest -q -p no:cacheprovider` → 517 통과, 6 건너뜀(실제 API 시험). `python tools/check_concept_terms.py` → 0건.
- 명령줄 연기 시험(시연 프로젝트, 요인 1개): `make_stage_start --until D --variant V4` → d-template → next-round → review-apply →
  design → review-apply → export-config → `virtual_farm.run --run 2` → lock-data → review-apply → analyze → review-apply →
  next-round(3차수 권고 FINALIZE).

## 4. 남은 것

- 실제 API 시험(`HERB_LIVE_API=1`)은 돌리지 않았다. 결과는 `runs/live_stage_d_combo.json`, `runs/live_stage_c_paired.json`에 남는다.
- [임시 결정 P1~P4]는 연구원 확인 전이다. 값은 `StageDInput.combo`에서만 읽는다.
- 연구원 안내(`docs/stage_d_guide.md`)와 Windows 안내에 새 경로 명령 순서를 아직 쓰지 않았다.
