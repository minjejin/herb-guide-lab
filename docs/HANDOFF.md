# 인수인계 (2026-12-10)

새 세션은 이 문서부터 읽는다. 이 저장소 밖의 대화·저장소 내용은 필요 없다.

## 1. 프로젝트 한 줄

연구실이 자체 시험 시설에서 허브류(첫 대상: 스위트바질)를 자동화된 반복 실험으로 연구해 **최적 생장 가이드**를 만들고, 농장주에게 **농장 시설에 맞춘 맞춤판**으로 제공한다. 사용자가 정한 8단계 의사결정 흐름(01 목표 확인 ~ 08 결과 관찰·재평가)이 골격이다.

## 2. 지금 상태

| 항목 | 상태 |
|---|---|
| 아키텍처 명세 `docs/ARCHITECTURE.md` | v1.4 설계안. 0.1절 컨셉 전환, 0.2절 보완 결정(B1~B21), 0.3절 에이전트 구성 결정(AG1~AG18: 도구 없는 LLM, 결정론 전이표), 0.4절 에이전트 3개 구성과 실제 LED 작동(AG19~AG27: 작업 14개·슬롯 18개), 0.5절 에이전트1 문헌 선별 기준(AG28~AG35: 질문표 답만, 결정론 규칙표 `knowledge/criteria.py`, 실험·연구 그룹 단위 세기, 확실성·근거 거리). 사람이 읽는 질문표 원본은 `docs/criteria/basil_screening_v2.md`(v2.1) |
| 구현 계획 `docs/IMPLEMENTATION_PLAN.md` | v0.6(명세 v1.4 기준). 마일스톤 M0~M6. 에이전트2 스키마·프롬프트·모의는 M3a, 실제 API 확인은 M4, LED 범위 검사·어댑터는 M5. 문헌 답 레코드 계약은 M0, 규칙표 엔진은 M3a, 질문표 시범 운영 측정은 M4 |
| 에이전트 구성 비교 보고서 `docs/decisions/agent_composition_options.md` | 방안 A·B·C 비교 자료. 결정과 그 뒤의 보완은 명세 0.3절이 기준이다 |
| 코드 | A 단계(준비 1~4번)만 구현(브랜치 `claude/stage-a-preparation`). 상태는 `docs/STATUS.md`, 사용법은 `docs/stage_a_guide.md`, 명세와 다른 점은 `docs/decisions/lab_workflow_stages.md` 8.1. 그 밖은 NOT_STARTED |
| 실제 Claude API | 호출 경로만 확인함(`beta.messages.parse` + `fallbacks="default"` + Pydantic 구조화 출력, `claude-opus-5-5` 응답). 기능 검증은 아직 없음 |

## 3. 다음 할 일

**M0(기반 계약)부터 구현한다.** 범위·완료 기준은 계획서 4.1절. 요약:
1. `herb_ai/core`(값 래퍼·단위·ID·근거·산출물·설정·오류) → `tests/test_architecture.py`(D1~D12) 골격
2. `herb_ai/domain`(0.1·0.2 신규 자료구조와 명세 0.3.12의 M0 고정 계약 포함) + `herb_ai/ports.py`
3. `herb_ai/store` ∥ `herb_ai/governance`(가드레일·위험 등급·보류 H01~H14·승인 12종·감사)
4. `docs/STATUS.md`, `pyproject.toml`(이름 `herb-guide-lab`), `.gitignore`에 `runs/`·`.env` 추가

**M0에 들어가는 v1.2 변경(명세 0.3.12, 계획서 4.1).**
- 아키텍처 검사 D12(`stages`·`guide`·`reporting`·`orchestrator/evidence_audit.py`는 `agents`·`llm` import 금지, `LLMClient.structured` 호출은 `orchestrator/llm_slots.py`에만)와 D6 확장(템플릿 엔진 금지).
- M0 고정 계약 변경: `StageResult.approval_needed`(승인 요청은 오케스트레이터가 연다), `ApprovalRecord`의 `session_id`·`bundle_hash`·`summary_hash`·`flag_acks`·`source_acks`·`self_authored`, `AuditEvent`의 `stage`·`slot_id`·`session_id`·`graph_hash`·`trace_hash`, H01 확장, `SearchDimension.origin`·`added_in_round`·`category_origins`, `SearchSpace`, (v1.4에서 대체) `EvidenceCell`의 `study_key` 등, `DataRights.allow_external_llm`, `DraftLink`·`StageTrace`·`ReviewSession`, `FORBIDDEN_FIELD_NAMES` 확장, `CritiqueFlag` 저장 타입과 LLM 스키마 분리, `LlmConfig.effort_by_task`와 provenance `slot_id`.
- 바꾸지 않는 것: `ApprovalKind` 12종, `Artifact.created_by`·`AuditEvent.actor` 값. `CropProfile`은 v1.4에서 `criteria_catalog_id`가 더해진다(아래).
- v1.3(명세 0.4.6, 계획서 4.1): `ExampleConfig`에 예시값 키 `led.photoperiod_h`, `led.max_step_h`, `led.max_switches_per_day`, `led.dry_run`(기본 `True`), `review.min_replicates`를 더한다.
- v1.4(명세 0.5.4, 계획서 4.1): v1.2의 `EvidenceCell` 확장을 범용 답 레코드 `CriterionAnswer`, `ExperimentRecord`(`publication_key`=`study_key`, `group_id`, `duplicate_of`), `CropProfile.criteria_catalog_id`와 질문 카탈로그 모델로 대체한다. 예시값 키는 `evidence.factor_min_groups`·`evidence.gap_min_groups`(2)·`evidence.reference_chemotype`(기본 없음). `SourceAck` 실험·연구 그룹 단위와 `CritiqueFlag`의 `CAUTION_COMPOUND`는 잠정이며 M0에서 확정한다.

마일스톤마다 구현 → 검토 → 전체 테스트 → `python tools/check_concept_terms.py` → 커밋·PR.

## 4. 이미 내린 결정 (다시 논의하지 않는다)

- 컨셉: 옛 전제(위탁 연구, 고객 시설 조건 재현)가 아니라 **연구실 자동화 + 생장 가이드 제공**(사용자 지시, `docs/source/04_컨셉_전환.md`)
- 결과물: 생장 가이드(JSON + 농장주용 설명문) + 농장 맞춤판 + 농장 제어기용 설정 파일(내보내기만) + 현장 검증 1작기. 농장용 AI 제어기는 다음 단계
- 실제 장비 작동 대상은 미확정이다(명세 0.4 AG23 보류). 확정 전까지 실제 장비는 작동시키지 않고 가상 재배 시설 어댑터·설정 파일 내보내기만 쓴다
- **최종 목적은 최고 품질 = 목표 향에 가장 가깝게**(사용자 확인, 명세 0.2 B21). 생육 데이터 없이 논문 근거로 출발해 여러 조건을 차수별로 시도하고 좁혀 간다. 수량·향 강도는 하한 조건. 전력 최소·수량 최대·이익 최대는 가이드의 추가 변형(향 허용 범위 제약). 이익은 농장주가 단가·요금을 입력했을 때만
- GC-MS가 정답, BME688은 검증 대상 보조 지표(PoC)
- Claude 호출은 서버 측 대체 모델 기본 켬, 응답 모델 기록
- 범위: 시나리오 A~F·I + 작물 일반성 테스트(HERB-X) + 효과 3 벤치마크 필수, G·H 선택. 관제 UI는 화면별 JSON만
- 에이전트 구성: **혼합안**(사용자 결정 2026-12-10, 명세 0.3). 도구 없는 LLM 에이전트를 둔다(명세 0.4 이후 3개: 에이전트1 근거·설계 작업 8개, 에이전트2 환경 조절 판단 1개, 에이전트3 분석·문서 작업 5개). 다음 단계는 결정론 전이표가 정하고, LLM은 슬롯 표의 18곳에서만 부른다. 비교 자료는 `docs/decisions/agent_composition_options.md`
- 질문 1 = (가): 승인 12종 구조는 그대로 둔다. 검토 시간은 승인 세션 묶음과 검토 요약지로만 줄인다
- 질문 2 = (가): 0차부터 에이전트1이 문헌에서 새 요인·수확 전 처리 후보를 제안한다. 결정론 필터와 연구원 채택(기본 미채택)을 통과한 것만 반영한다
- 질문 3 = 동의: LLM 도구(방안 B)·LLM 플래너(방안 C)는 M4 실제 API 측정 뒤로 미룬다. 재검토 조건(명세 0.3.11)과 측정 항목(AG18)은 처음부터 기록한다

- 에이전트 3개(사용자 결정 2026-12-10, 명세 0.4): 에이전트1 논문·근거(사람 검수), 에이전트2 환경 조절 판단(운영 조절은 최종 판단, 처리 조건은 수정안만, 실행은 Python), 에이전트3 해석·문서(이전 Agent 2, 판단 형식 `JudgmentRecord`). 실제 장비 작동 대상은 미확정(AG23)이며 확정 전까지 가상 어댑터와 내보내기만 쓴다. 계획서는 v0.5로 반영했다
- 문헌 선별 기준(사용자 결정 2026-12-10, 명세 0.5): 바질 논문 선별 질문표 v2.1을 에이전트1의 판단 기준으로 쓴다. 에이전트1은 질문에 답만 하고(답마다 인용문·위치), 포함·제외·데이터 층·위험·확실성·근거 거리는 결정론 규칙표가 계산하며, 연구원이 검수한다. "출처 2곳"은 서로 다른 연구 그룹 2곳으로 센다. 확실성 높음·중간 묶음만 근거 범위에 쓴다. 성분명·화학형·질문표는 작물 프로파일 데이터다. 계획서는 v0.6으로 반영했다

## 5. 사용자 확인 대기

- 에이전트2 호출 시점(명세 AG26): 잠정 (a) 매 차수 1회. 사용자 결정 대기 (기본값으로 진행 중)
- LED 장비 구성(드라이버, 통신 방식)과 광량(PPFD) 실제 작동 여부(명세 0.4.6): 범위 밖·넣지 않음으로 진행(계획서 10장 #13·#14)
- Crossref 하나로 철회·정정 정보를 모두 받을 수 있는지(명세 0.5.4): Crossref만 조회, 조회할 수 없으면 "조회 안 됨" 표시로 진행(계획서 10장 #15). 실제 조회에는 클라우드 환경의 네트워크 허용 주소에 Crossref 호스트가 필요하다(계획서 7장 #14)
- 연구 그룹 자동 판정 규칙의 세부: 저자·기관·시설 규칙 + 연구원 병합으로 진행(계획서 10장 #16)
- 질문표 시범 운영 30편의 선정: 원문이 없으면 `NOT_RUN(원문 없음)`(계획서 10장 #17)
- 연구실 에이전트 자동화 전체 단계안(`docs/decisions/lab_workflow_stages.md`): 사용자 검토 중인 초안. 명세·계획서에는 아직 반영하지 않았다. 명세와 다른 점(0차수 품종 점검·기준 재배, 1차수 대표 논문 조건 재현, 근거 비중 갱신, 에이전트2 역할 범위, 실현 가능성 3단계 판정)은 그 문서 8장에 있다

명세 12.6 미결 질문과 계획서 10장. 주요 기본값: 첫 작물 바질, 미확정 수치는 예시값 표시, 단일 가이드 프로젝트, 시나리오 D가 확정에 못 이르면 예시 임계값 조정 후 그래도 안 되면 사용자에게 질문. 명세 0.3.12의 새 질문 기본값: 농장주 데이터는 외부 LLM에 넣지 않음(데모 프리셋만 허용), 현장 검증 보고서 초안(S17)은 농장주에게 전하지 않음, 종단 시험 원문은 사용자가 넣은 것만 쓰고 커밋하지 않음.

## 6. 이력

- 2026-12-09: 설계(명세 v1.0)와 구현 계획(v0.2), 독립 검토 반영
- 2026-12-10: 사용자 컨셉 전환 → 명세 v1.1·계획 v0.3. 다른 프로젝트와 섞인 저장소에서 이 저장소로 분리(이 프로젝트의 커밋 이력만 가져옴)
- 2026-12-10: 에이전트 구성 3가지 방안 비교(`docs/decisions/agent_composition_options.md`) → 사용자가 혼합안과 질문 1-(가)·2-(가)·3 동의를 결정 → 명세 v1.2(0.3절 AG1~AG18)·계획 v0.4
- 2026-12-10: 사용자가 에이전트 3개 구성을 결정하고, 실제 장비 작동은 LED ON/OFF 수준으로 허용하는 방향을 제시(2026-12-11 확인: 실제 작동 장비는 여러 개일 수 있으며 아직 확정되지 않았다) → 명세 v1.3(0.4절 AG19~AG27)·계획 v0.5
- 2026-12-10: 사용자가 바질 논문 선별 질문표 v2.1을 에이전트1의 판단 기준으로 정함 → 명세 v1.4(0.5절 AG28~AG35)·계획 v0.6
- 2026-12-11: A 단계(준비) 구현. 목적 양식(주 목적 가중치 향 근접 0.6·수량 0.4), 질문 카탈로그 v2.2, 규칙표, 실현 가능성 1·2차, 검수지, 근거 DB, 원문 삭제. 모의 시험 통과, 실제 Claude API로 가짜 논문 5편 통과. 실제 논문 검색은 네트워크 차단으로 아직 안 함
- 2026-12-11: 사용자 처음 구상안(13단계) 검토 → 작기 안 조건 변경 대신 차수 단위 반복, 대표 논문 조건 재현 차수, 전문가 순서(품종 점검 → 기준 재배 → 요인 선별 → 조합 최적화 → 확인 재배)로 전체 단계안 초안 작성(명세 미반영)
