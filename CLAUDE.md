# CLAUDE.md — basil-decision-ai (독립 프로젝트)

이 디렉터리는 **허브(스위트바질) 수직농장 위탁 연구의 8단계 의사결정 AI 아키텍처** 구현이다.
저장소 루트의 다른 디렉터리(`smartfarm-ai-demo/`, `docs/smartfarm-ai/`, `final-check/`, `review/`)와 `main` 브랜치 내용은
**이전 프로젝트이므로 참고하지 않는다.** 루트 `CLAUDE.md`의 이전 프로젝트 지시(PROJECT_SPEC·TEAM_PLAN·MEMO 읽기,
`smartfarm-demo-completion` 브랜치 규칙 등)는 이 디렉터리 작업에 적용하지 않는다.

## 먼저 읽을 문서 (순서대로)
1. `docs/source/01_시나리오.md`, `docs/source/02_AI_활용_구체화.md`, `docs/source/03_관제_UI_화면구성.md` — 사용자가 준 원천 문서
2. `docs/ARCHITECTURE.md` — 8단계 의사결정 아키텍처 명세 (구현 기준)
3. `README.md` — 실행 방법, 데모 시나리오, 현재 상태
4. `docs/STATUS.md` — 구현·검증 상태와 미확정 사항

## 작업 원칙
- 사용자와는 한국어로 소통한다.
- 모든 AI 산출물은 **초안**이며 위험 등급에 따라 연구원 승인을 거친다. 실제 장비 제어는 하지 않는다(가상 농장 어댑터만).
- 측정값·추정값·설정값·파생값을 구분하고 근거 ID를 남긴다. 근거가 부족하면 보류(hold)한다.
- 계수·임계값은 예시값임을 코드와 문서에 명시한다.
- 실제 Claude API로 검증한 것과 모의 모드로만 검증한 것을 구분해 `docs/STATUS.md`에 적는다.
- 테스트: `cd basil-decision-ai && python -m pytest -q`

## Claude API 키
- 환경 변수 `SMARTFARM_ANTHROPIC_API_KEY`(클라우드 세션) → 없으면 `ANTHROPIC_API_KEY`. 둘 다 없으면 모의(규칙 기반) 모드.
- 키 값은 로그·출력·커밋에 남기지 않는다.

## Git
- 작업 브랜치: `claude/basil-decision-ai`. `main`에 직접 push하지 않는다.
