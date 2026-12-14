# herb-guide-lab

허브류 최적 생장 가이드를 만드는 **연구실 자동화 8단계 의사결정 AI**.

연구실이 자체 시험 시설에서 허브(첫 대상: 스위트바질)를 반복 실험해 **생장 가이드**(생육 단계별 환경 설정, 기대 범위, 적용 조건, 이탈 점검 규칙, 현장 검증 절차)를 만들고, 농장주의 시설에 맞춘 **맞춤판**과 농장 제어기용 설정 파일을 제공한다.

- 의사결정 흐름: 01 목표 확인 → 02 현재 상태 인식 → 03 상태 평가 → 04 원인 추론 → 05 대응 방안 생성 → 06 비교·검증 → 07 결정·실행 → 08 결과 관찰·재평가
- 판단·계산·실행은 결정론 Python, Claude는 근거 ID가 달린 초안만, 확정은 연구원 승인
- 실제 장비 작동 대상은 미확정이다. 확정 전까지는 가상 재배 시설 시뮬레이터와 설정 파일 내보내기만 쓴다.

## 상태 (2026-12-14)

A~D 단계(단계안 1~15번)를 구현했고 모의 모드·가상 재배 시설로 시험했다. E 단계(16~18번: 확인 재배, 합격 판정과
생장 가이드·보고서, 지식 DB)는 D 새 경로(PAIRED_COMBO) 뒤에 이어지게 구현했고 모의 모드·가상 재배 시설로만 시험했다
(MOCK_TESTED, 실제 Claude API 시험은 아직). 지금 만드는 생장 가이드는 모두 시험용(TEST_ONLY)이다.
단계별 구현·검증 상태는 [`docs/STATUS.md`](docs/STATUS.md)에 있다. 실제 장비는 작동시키지 않는다.

## 실행해 보기

- Windows PC(Anaconda Prompt)에서 zip으로 받아 단계별로 실행: [`docs/windows_anaconda_guide.md`](docs/windows_anaconda_guide.md)
- 단계별 사용법: [A](docs/stage_a_guide.md) · [B](docs/stage_b_guide.md) · [C](docs/stage_c_guide.md) · [D](docs/stage_d_guide.md) · [E](docs/stage_e_guide.md)
- B·C·D를 따로 연습할 시연용 시작점: `python tools/make_stage_start.py --until B|C|D --project <ID>`
- 시험: 저장소 루트에서 `python -m pytest -q`

## 문서

| 문서 | 내용 |
|---|---|
| [`docs/HANDOFF.md`](docs/HANDOFF.md) | 현재 상태와 다음 할 일 |
| [`docs/decisions/lab_workflow_stages.md`](docs/decisions/lab_workflow_stages.md) | 전체 단계안 A~E(1~18번)와 역할 |
| [`docs/decisions/stage_e_paired.md`](docs/decisions/stage_e_paired.md) | E 단계 구현 결정(B6 아래 개정, 임시 결정 E1~E5) |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | 아키텍처 명세 v1.4 |
| [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) | 구현 계획 v0.6 (M0~M6) |
| [`docs/source/`](docs/source/README.md) | 사용자 원천 문서와 우선순위 |
