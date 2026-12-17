# 허브 생장 가이드 연구실 자동화: AI 전반 정리 (발표 첨부 자료)

| 항목 | 내용 |
|---|---|
| 작성일 | 2026-12-17 |
| 기준 브랜치 | `claude/d-paired-combo`의 커밋 `c165b7b`에서 갈라진 `claude/presentation-ai-overview` |
| 근거 | 저장소 문서와 코드. 문장마다 출처 파일을 괄호로 달았다 |
| 범위 | AI 구성, 신뢰성 장치, 통계·실험 설계, 검증 현황, 남은 일 |
| 수치 | 계수·임계값·인원·횟수는 모두 **예시값**이다(`CLAUDE.md`, `docs/decisions/stage_e_paired.md` 머리말) |

읽는 순서: 1부 한 장 요약 → 2부 슬라이드 개요 → 3부 자세한 설명 부록.

---

# 1부. 발표용 한 장 요약

**무엇을 만드는가.** 연구실이 자체 시험 시설에서 허브(첫 대상 스위트바질)를 자동화된 반복 실험으로 연구해 **최적 생장 가이드**를 만들고, 농장 시설에 맞춘 맞춤판을 농장주에게 준다(`docs/source/04_컨셉_전환.md`, `docs/HANDOFF.md` 1장). 실험을 이끄는 주 목적은 향 근접·수량 바람직도다: 종합 = 향 점수^0.6 × 수량 점수^0.4, 수량 하한 미달이면 0(`docs/HANDOFF.md` 4장, `docs/ARCHITECTURE.md` 0.2 B21).

**연구원이 정한 흐름이 그대로 단계 A~E가 된다.** 논문 읽기·검색 → 승인 → 우선순위 선별 → 승인 → 제어 방식 토의·결정 → 트레이 두 개(비교군·대조군)로 요인별 실행과 자료 수집 → 조합 찾기·토의·반복 → 최적 방식 도출(`docs/decisions/lab_workflow_stages.md` 부록 B). 이것이 A 준비 → B 기준 재배 → C 요인 선별(짝 배치) → D 조합 토의 반복 → E 확인 재배·가이드로 이어진다.

**AI는 셋, 계산과 실행은 Python.**

| 주체 | 하는 일 | 하지 않는 일 |
|---|---|---|
| 에이전트1 | 논문 질문표에 답하고 인용을 붙임, 요인 후보 제안 | 포함·제외·확실성 판정(규칙표가 함) |
| 에이전트2 | 처리 조건 수정안·조합 쌍 초안과 예상 결과 | 결과 판정, 장비 실행 |
| 에이전트3 | 해석·판정 기록 초안, 보고서·가이드 설명문 초안 | 조건 결정, 합격 판정(Python이 함) |
| Python | 규칙표·통계·판정·정지 규칙·범위 검사·실행·기록 | — |
| 연구원 | 단계마다 검수·승인, 다음 행동 결정 | — |

(`docs/decisions/lab_workflow_stages.md` 2장·6장, `docs/ARCHITECTURE.md` 0.4.1)

**원칙 두 가지.** 판단은 에이전트2, 실행은 Python이다. AI가 만든 문자열은 코드나 장비 명령으로 실행하지 않는다(`CLAUDE.md`, `docs/decisions/lab_workflow_stages.md` 4장 2번).

**신뢰성 장치 일곱 가지.** ① 근거 ID와 근거 부족 시 보류 ② 단계마다 연구원 승인(승인 뒤 내용이 바뀌면 무효) ③ 결과 문서의 숫자는 Python 슬롯에서만, 8규칙 슬롯 검사 ④ 실행 전 예측을 해시 사슬 원장에 등록 ⑤ 조건이 모두 참일 때만 생장 가이드, 연구원은 낮추기만 ⑥ 해시 사슬 지식 DB ⑦ 예시값·가상 자료가 섞이면 "농장 제공 불가(완성본 아님)" 표시.

**검증 현황(2026-12-17).** 전체 모의 시험 **642 통과, 실제 API 시험 7 건너뜀**(`python -m pytest -q`, 이번 확인). 실제 Claude API로는 A~E 각 단계의 에이전트 호출을 시험해 통과했다. 입력은 가짜 논문·가상 재배 시설·모의 연구원이다(`docs/STATUS.md` "실제 Claude API 검증 기록"). 실제 API 시험에서 모의 시험이 놓친 빈틈 두 건을 찾아 고쳤다(D 에이전트2의 "다시 재배" 해석, E 설명문의 변수 이름 슬롯).

**아직 아닌 것.** 실제 장비 작동 대상 미확정(가상 재배 시설만), 실제 논문·실제 연구원 검수·실제 GC-MS 자료로는 아직 돌리지 않음, 만든 생장 가이드는 모두 TEST_ONLY("농장 제공 불가(완성본 아님)") (`docs/STATUS.md` E 절·"다음 할 일").

---

# 2부. 슬라이드 단위 개요

슬라이드 16장. 각 슬라이드에 제목, 핵심 문장, 넣을 그림·표를 적었다. 그림 번호는 3부 부록의 Mermaid 그림을 가리킨다.

### 슬라이드 1. 표지: 허브 생장 가이드를 만드는 연구실 자동화의 AI

- 연구실이 자체 시험 시설에서 허브를 반복 실험으로 연구해 최적 생장 가이드를 만든다(`docs/source/04_컨셉_전환.md`).
- 첫 대상 작물은 스위트바질이며, 작물은 코드가 아니라 데이터(작물 프로파일)로 받는다(`CLAUDE.md`, `docs/ARCHITECTURE.md` 0.1 C6).
- AI 산출물은 모두 초안이고, 연구원 승인을 거쳐야 쓰인다(`CLAUDE.md`).
- 그림: 원천 그림 `docs/source/04_시나리오_그림.png`를 작게 넣는다.

### 슬라이드 2. 문제와 목적

- 품질 목표가 연구 업무량을 키우는데 연구 인력은 부족하다(`docs/source/04_컨셉_전환.md` "이전 원천 문서와의 관계").
- 최종 목적은 최고 품질의 생장 가이드다. 생육 자료 없이 논문 근거로 출발해 여러 조건을 차수별로 시도하며 좁혀 간다(`docs/HANDOFF.md` 4장).
- 품질 = 목표 향 근접과 수량: 종합 D = 향 점수^0.6 × 수량 점수^0.4, 수량 하한 미달이면 D = 0(`docs/ARCHITECTURE.md` 0.2 B21).
- 표: 결과물 목록(생장 가이드 JSON + 농장주용 설명문 + 농장 제어기용 설정 파일 내보내기만, `docs/HANDOFF.md` 4장).

### 슬라이드 3. 연구원이 정한 진행 흐름

- 논문 읽기·검색 → 승인 → 우선순위 선별 → 승인 → 제어 방식 토의·결정 → 트레이 두 개로 요인별 실행·자료 수집 → 조합 찾기·토의·반복 → 최적 방식 도출(`docs/decisions/lab_workflow_stages.md` 부록 B).
- 생육 조건은 작기 안에서 바꾸지 않고 작기 사이에 바꾼다(B1).
- 두 트레이는 독립 공간이고, 작기 사이 변동과 공간 차이는 보정하지 않는다(사용자 가정, B5·B6).
- 그림: 그림 1(연구원 흐름과 단계 A~E 대응).

### 슬라이드 4. 단계 A~E 한눈에

- A 준비: 목적 양식, 논문 검색·선별·추출, 실현 가능성 1·2차 판정(재배 없음).
- B 0차수: 기준 재배로 잡음과 필요 반복 수를 잰다(작기 1회).
- C 1차수: 근거로 고른 요인 N개를 짝 배치로 시험한다(작기 1 + ⌈(N−1)/2⌉회).
- D 2차수~: 조합을 토의하며 차수마다 작기 하나씩 반복, E 확인 재배(작기 1회)로 마무리(`docs/decisions/lab_workflow_stages.md` 3장·7장).
- 표: 단계별 담당·결과물·승인(3부 부록 A.2 표).

### 슬라이드 5. AI 구성: 에이전트 셋과 Python

- 에이전트1은 문헌, 에이전트2는 판단·제안, 에이전트3은 해석·문서를 맡는다(`docs/ARCHITECTURE.md` 0.4.1 AG19~AG21).
- 에이전트끼리 직접 통신하지 않고, 도구가 없으며, 구조화 출력만 낸다(`docs/ARCHITECTURE.md` 0.3.1 AG1, 0.4.2).
- Python이 계산·판정·실행을, 연구원이 승인을 맡는다(`docs/decisions/lab_workflow_stages.md` 2장).
- 그림: 그림 2(에이전트와 Python 역할 분담).

### 슬라이드 6. 판단은 에이전트2, 실행은 Python

- 에이전트2의 수치는 Python 범위 검사와 연구원 승인을 모두 통과해야 실행한다(`docs/ARCHITECTURE.md` 0.4.1 AG27).
- 실험 처리 조건은 Python 결과가 기본이고 에이전트2는 수정안만 낸다. 수정안은 연구원이 고를 때만 반영된다(`docs/decisions/stage_c_design.md` 7장 #5).
- 실행 명령은 Python이 정해진 값과 검사된 시각으로만 만든다. 에이전트 문자열은 명령에 들어가지 않는다(`docs/ARCHITECTURE.md` 0.4.5).
- 코드 구조 시험이 `eval`·`exec`·`subprocess` 사용과 결정론 모듈의 LLM import를 막는다(`tests/test_architecture.py`).
- 그림: 에이전트2 초안 → Python 검증 → 연구원 승인 → Python 실행의 4칸 화살표.

### 슬라이드 7. 문헌 근거: 에이전트1은 답만 한다

- 에이전트1은 질문표의 질문에 답만 하고 답마다 원문 인용문과 쪽수를 붙인다(`docs/ARCHITECTURE.md` 0.5.1 AG28).
- 포함·제외, 확실성, 근거 거리는 Python 규칙표가 계산하고 연구원이 검수한다(같은 곳, `herb_ai/knowledge/criteria.py`).
- 인용문을 원문과 대조해 맞지 않으면 그 답을 버리고 한 번 다시 추출한다(`docs/decisions/lab_workflow_stages.md` 3장 A 4번, `herb_ai/agents/agent1_research.py`).
- "출처 2곳"은 서로 다른 연구 그룹 2곳으로 센다(`docs/ARCHITECTURE.md` 0.5.1 AG32).
- 표: 질문 → 답·인용 → 인용 대조 → 규칙표 → 연구원 검수의 흐름.

### 슬라이드 8. 신뢰성 장치 ①: 근거 ID, 보류, 승인

- 측정값·추정값·설정값·파생값을 구분하고 근거 ID를 남기며, 근거가 부족하면 보류한다(`CLAUDE.md`).
- 단계마다 연구원 승인이 있고, 승인 뒤 산출물이나 앞 승인이 바뀌면 그 승인은 무효(STALE)다(`docs/STATUS.md` C 절 승인 사슬).
- 명세는 위험 등급 R0~R4를 두고, 연구 결정(R3)은 해당 종류 승인, 금지 행동(R4)은 누구도 실행할 수 없다(`docs/ARCHITECTURE.md` 5.1).
- 그림: 그림 3(승인 사슬).

### 슬라이드 9. 신뢰성 장치 ②: 숫자는 Python 슬롯에서만

- 결과 문서의 숫자는 Python 슬롯 값 표에서만 나오고, 문장은 `{{q:키}}`·`{{v:키}}`·`{{c:키}}`로 슬롯만 참조한다(`docs/decisions/stage_e_paired.md` 7장).
- 채우기는 정규식 치환(`re.sub`) 한 번이며 템플릿 엔진과 `.format`을 쓰지 않는다(`herb_ai/reporting/render.py`).
- 슬롯 검사 8규칙: 슬롯 키 허용 목록, 슬롯 밖 숫자 금지, 필수 절, 인과 표현 금지, 보고서만일 때 확정·권장 단어 금지, 근거 ID 허용 집합, TEST_ONLY 표시, 작기·선반 경고 문구 금지(`herb_ai/reporting/slotcheck.py` `RULES`).
- 검사를 통과하지 못한 절은 버리고, 필수 절이 빠지면 연구원이 직접 쓴다(`docs/decisions/stage_e_paired.md` 7장).
- 그림: 에이전트3 초안(슬롯 참조) → 슬롯 검사 → Python 값 채우기 → 렌더링 문서.

### 슬라이드 10. 신뢰성 장치 ③: 예측 사전 등록과 거짓 확정 방지

- 실행 전에 예측을 해시 사슬 원장(`d/ledger.jsonl`)에 등록하고, 결과를 HIT·MISS·SURPRISE로 채점한다(`herb_ai/stage_d/ledger.py`, `docs/decisions/lab_workflow_stages.md` 4장 5번).
- 생장 가이드는 일곱 조건이 **모두** 참일 때만 만든다. 하나라도 거짓이면 보고서만이고 조건부 가이드는 없다(`docs/decisions/stage_e_paired.md` 5장).
- 연구원은 판정을 낮추기만 할 수 있고, 사유나 확인 표시로 조건을 우회할 길은 없다(같은 곳).
- 표: 종합 판정 일곱 조건(3부 부록 C.4 표).

### 슬라이드 11. 신뢰성 장치 ④: 지식 DB와 "농장 제공 불가" 표시

- 지식 DB는 앞 줄 해시를 잇는 해시 사슬로 저장하고 `knowledge-verify`가 다시 계산해 변조를 찾는다(`herb_ai/knowledge/store.py`, `docs/decisions/stage_e_paired.md` 8장).
- 가상 재배 자료나 예시값이 들어가면 가이드는 늘 TEST_ONLY이고 문서 맨 위에 "농장 제공 불가(완성본 아님, TEST_ONLY)"를 붙인다(`docs/decisions/stage_e_paired.md` 6장, 결정 E4-a).
- 지금 템플릿은 모두 예시값이라 지금 만드는 가이드는 모두 TEST_ONLY다(`docs/STATUS.md` E 절).
- 그림: 해시 사슬 그림(항목 n의 prev = 항목 n−1의 해시).

### 슬라이드 12. 실험 설계 ①: C 짝 배치와 합친 기준 자료

- 작기 1은 {대조, 조건 1}, 이후 작기마다 두 트레이에 조건 두 개씩, 홀수로 남으면 마지막은 {대조, 그 조건}(`docs/decisions/lab_workflow_stages.md` 부록 B2).
- 작기 수 = 1 + ⌈(N−1)/2⌉이고, 요인 수 N은 근거와 선별로 정해지는 변수다. 작기 상한은 기본 없음(B3, `herb_ai/stage_c/select.py`).
- 처리 트레이는 합친 기준 자료(0차수 두 트레이 + C의 모든 대조 트레이)와 식물 단위 두 집단 log 비교, 95% 구간으로 본다(B4).
- 재현되면 근거 확실성을 한 단계 올리고, 반대면 내린다(별도 층)(`docs/decisions/stage_c_design.md` 5.3).
- 그림: 작기별 트레이 배치 표(작기 1: 대조|조건1, 작기 2: 조건2|조건3, …).

### 슬라이드 13. 실험 설계 ②: D 조합 토의 반복

- 차수 하나 = 작기 하나(트레이 두 개). 기본은 새 조합 두 개다([결정 P1] `TWO_NEW`) (`docs/decisions/stage_d_paired_combo.md` 2장).
- 판정은 식물 단위 모형 M_P(log y = μ_기준 + θ_집단 + e), 조합 예측은 주효과 가법 모형 M_A다(같은 문서 4·5장).
- 연구원 메모 → 에이전트2 재초안을 횟수 제한 없이 반복하는 토의 회차를 둔다(같은 문서 6장).
- 확정 전에 같은 조합을 예측을 미리 등록하고 한 번 더 기른다([결정 P2]). 결과가 이상하면 재실험 여부를 연구원이 정한다(같은 문서 8장).
- 그림: 토의 회차 반복 그림(Python 순위표 → 에이전트2 초안 → 연구원 메모 → 재계산).

### 슬라이드 14. 실험 설계 ③: E 확인 재배와 관능 관문

- 작기 1회 {확정 조합, 관행 대조}([결정 E1]). 확정 판정은 확정 조합 대 합친 기준 자료(M_P)다(`docs/decisions/stage_e_paired.md` 2·3장).
- 관능평가는 늘 실시하고, 목적 양식이 요구하면 관문이 된다. 패널원 짝 차이 비열등으로 본다([결정 E2]) (같은 문서 4장).
- 판정이 보류(HELD)면 연구원이 "보고서만" 또는 "다시 기름"을 고르고, 다시 기르면 E 작기들을 합쳐 판정한다([결정 E1-b]) (같은 문서 13장).
- 그림: E 승인 사슬과 REGROW 분기(그림 3 아래쪽).

### 슬라이드 15. 검증 현황

- 모의 시험 642 통과, 실제 API 시험 7개는 기본 실행에서 건너뜀(이번 확인, 3부 부록 E.1).
- 실제 Claude API로 A~E 에이전트 호출을 시험해 통과했다. 입력은 가짜 논문·가상 재배 시설, 연구원은 모의다(`docs/STATUS.md`).
- 실제 API에서만 드러난 빈틈을 고쳤다: D 에이전트2가 "현 최적 다시 재배"를 설정값으로 적어 DUPLICATE로 막힘 → 트레이 역할을 설정값으로 해석, E 설명문이 변수 키 속 숫자로 버려짐 → 변수 이름 슬롯 추가(`docs/reviews/2026-12-14-d-paired-combo-fix.md` 1절, `docs/STATUS.md` E 절).
- 표: 단계별 상태(MOCK_TESTED / REAL_TESTED) 표(3부 부록 E.2).

### 슬라이드 16. 남은 일과 한계

- 실제 장비 작동 대상은 미확정이라 가상 재배 시설과 설정 파일 내보내기만 쓴다(`docs/ARCHITECTURE.md` 0.4.1 AG23).
- 계수·임계값은 모두 예시값이고, 남은 임시 결정은 E1-b-cap(최대 E 작기 수, 예시 3)이다(`docs/reviews/2026-12-14-연구원-답-반영.md`).
- 실제 논문 검색·실제 연구원 검수·실제 GC-MS 자료로는 아직 돌리지 않았다(`docs/STATUS.md` "다음 할 일").
- 명세의 오케스트레이터·전이표, 근거 영향 검사, 농장 맞춤판은 아직 구현하지 않았다(`docs/STATUS.md` "범위").
- 표: 남은 일 목록(3부 부록 F).

---

# 3부. 자세한 설명 부록

## A. 전체 그림

### A.1 연구원 흐름과 단계 A~E의 대응

그림 1. 연구원이 정한 흐름(왼쪽)과 구현한 단계(오른쪽). 근거: `docs/decisions/lab_workflow_stages.md` 3장·부록 B, `docs/decisions/stage_d_paired_combo.md` 0장.

```mermaid
flowchart LR
    subgraph R["연구원이 정한 흐름 (부록 B)"]
        r1["논문 읽기·검색"] --> r2["승인"] --> r3["우선순위 선별"] --> r4["승인"]
        r4 --> r5["제어 방식 토의·결정"]
        r5 --> r6["트레이 두 개(비교군·대조군)로<br/>요인별 제어 실행·자료 수집"]
        r6 --> r7["조합 찾기·토의·반복"] --> r8["최적 방식 도출"]
    end
    subgraph S["구현한 단계"]
        A["A 준비<br/>목적 양식·검색·선별·추출<br/>실현 가능성 1·2차"]
        B["B 0차수 기준 재배<br/>작기 1회, 3차 판정"]
        C["C 1차수 요인 선별<br/>짝 배치, 작기 1 + ⌈(N−1)/2⌉"]
        D["D 2차수~ 조합 최적화<br/>차수 = 작기 1회, 토의 반복"]
        E["E 확인 재배·마무리<br/>작기 1회, 생장 가이드·지식 DB"]
        A --> B --> C --> D
        D -- "정지 규칙 FINALIZE<br/>+ 연구원 확정" --> E
        D -- "CONTINUE·CONFIRM_ROUND" --> D
    end
    r1 -.-> A
    r3 -.-> A
    r5 -.-> C
    r6 -.-> C
    r7 -.-> D
    r8 -.-> E
```

대응 설명:

| 연구원 흐름 | 단계 | 구현 내용(출처) |
|---|---|---|
| 논문 읽기·검색 → 승인 | A 3번 | 에이전트1 선별 답(S1~S9) → 규칙표 포함·제외 → SCREENING 승인(`docs/decisions/lab_workflow_stages.md` 3장 A) |
| 우선순위 선별 → 승인 | A 4번, C 9번 | 원문 추출·인용 대조·확실성 계산 → EVIDENCE_TABLE 승인. 요인은 확실성 높음·중간, 서로 다른 연구 그룹 2곳 이상, 조절 가능한 것만 남기고 간극을 줄이는 효과 크기 순으로 줄 세운다(`docs/decisions/stage_c_design.md` 5.1) |
| 제어 방식 토의·결정 | C 9번 | Python이 짝 배치를 설계하고 에이전트2가 수정안·예상 결과를 내며 연구원이 DESIGN을 승인한다(`docs/decisions/lab_workflow_stages.md` 3장 C) |
| 트레이 두 개로 요인별 실행·자료 수집 | C 10~12번 | 작기별 실행·감시·잠금, 합친 기준 자료와 비교, 근거 비중 갱신(같은 곳) |
| 조합 찾기·토의·반복 | D 13~15번 | 주효과 가법 모형 순위표, NEXT_ROUND 토의 회차, 차수 = 작기 하나(`docs/decisions/stage_d_paired_combo.md` 0장) |
| 최적 방식 도출 | D 15번 → E | 정지 규칙 FINALIZE 권고와 연구원 확정 뒤 E 확인 재배(같은 문서 0장, `docs/decisions/stage_e_paired.md`) |

B(기준 재배)와 E(확인 재배)는 원래 흐름에는 없던 단계이고, 연구원이 유지를 확인했다(부록 B7).

### A.2 단계별 담당과 결과물

| 단계 | 번호 | 담당 순서 | 주요 결과물 | 주요 승인 |
|---|---|---|---|---|
| A 준비 | 1~4 | 연구원 → 에이전트1 → Python → 연구원 | 목적 양식, 선별 목록, 근거 표·근거 DB, 실현 가능성 1·2차 판정 | REQUIREMENTS, SCREENING, EVIDENCE_TABLE, TARGET v1·v2 |
| B 0차수 | 5~8 | Python → 에이전트3 → 연구원 | 0차수 계획서, 기준 데이터, 필요 반복 수, 3차 판정 | DESIGN, OPERATION_EVENT(이상 보정), DATA_LOCK, TARGET v3 |
| C 1차수 | 9~12 | 에이전트1 → Python → 에이전트2 → 연구원 → Python → 에이전트3 → 연구원 | 1차수 계획서, 예상 결과, 판정 기록, 근거 표 v2 | DESIGN v2, 작기별 DATA_LOCK, INTERPRETATION, EVIDENCE_TABLE v2 |
| D 2차수~ | 13~15 | Python → 에이전트2 → 연구원(토의 반복) → Python → 에이전트3 → 연구원 | 차수 계획서, 원장 예측, 판정 기록, 다음 행동 | NEXT_ROUND, DESIGN, DATA_LOCK, INTERPRETATION |
| E 마무리 | 16~18 | Python → 에이전트3 → 연구원 → Python | 확인 데이터, 종합 판정, 생장 가이드 또는 보고서만, 지식 DB | DESIGN, DATA_LOCK, INTERPRETATION, GUIDE_RELEASE |

출처: `docs/decisions/lab_workflow_stages.md` 3장, `docs/STATUS.md` A~E 절, `docs/decisions/stage_e_paired.md` 9장.

## B. AI 구성

### B.1 에이전트와 Python의 역할 분담

그림 2. 에이전트 셋, Python, 연구원의 관계. 에이전트끼리 직접 잇는 선은 없다. 근거: `docs/ARCHITECTURE.md` 0.4.2, `docs/decisions/lab_workflow_stages.md` 2장·6장, `docs/decisions/stage_c_design.md` 7장 #5.

```mermaid
flowchart TB
    subgraph AI["LLM 에이전트 (도구 없음, 구조화 출력만, 초안만)"]
        A1["에이전트1 · 문헌<br/>질문표 답 + 인용·쪽수<br/>요인 후보(수치 없음)"]
        A2["에이전트2 · 판단·제안<br/>처리 조건 수정안<br/>조합 쌍 초안·예상 결과"]
        A3["에이전트3 · 해석·문서<br/>판정 기록 초안<br/>보고서(S14)·가이드 설명문(S15)"]
    end
    subgraph PY["Python (결정론)"]
        V["검증기<br/>인용 대조·근거 ID·숫자 대조<br/>스키마·금지 필드"]
        K["계산·판정<br/>규칙표·통계 모형·합격 판정<br/>정지 규칙·종합 판정"]
        X["실행·기록<br/>범위 검사·설정 파일 내보내기<br/>가상 재배 시설·원장·지식 DB"]
    end
    H["연구원<br/>검수·승인·다음 행동 결정<br/>낮추기만(가이드 발행)"]

    A1 --> V
    A2 --> V
    A3 --> V
    V -- "통과한 초안만" --> H
    K -- "계산 결과·숫자 표·권고" --> H
    K -- "숫자 표·Python 판정(데이터로)" --> A3
    K -- "순위표·후보(데이터로)" --> A2
    H -- "승인된 근거·판단(데이터로)" --> A2
    H -- "승인" --> X
    X -- "잠긴 측정 자료" --> K
```

| 주체 | 맡는 작업(구현) | 하지 않는 것 | 출처 |
|---|---|---|---|
| 에이전트1 | 화학형 질문 답, 선별 답(S1~S9), 원문 추출 답(E·V·O·R·Y), 요인 후보(수치 없음) | 포함·제외 판정, 확실성 계산, D·E 참여 | `herb_ai/agents/agent1_research.py`, `docs/decisions/lab_workflow_stages.md` 6장·8.3 #29 |
| 에이전트2 | C 처리 조건 수정안과 예상 결과, D 수정안·예상 결과(S18), D 새 경로 조합 쌍 초안과 메모 답(`propose_combo_pairs`) | 결과 판정, 장비 실행, 트레이 배치·처리 고정을 깨는 수정 | `herb_ai/agents/agent2_decision.py`, `docs/decisions/stage_c_design.md` 7장 #5 |
| 에이전트3 | B 해석문(B8), C·D 판정 기록(`JudgmentRecord`), E 보고서(S14)·가이드 설명문(S15) | 조건 결정, 합격 판정 | `herb_ai/agents/agent3_analysis.py`, `docs/decisions/lab_workflow_stages.md` 6장 |
| Python | 규칙표·인용 대조·실현 가능성 판정, 설계·배치, 통계 모형·합격 판정, 정지 규칙, 범위 검사, 설정 파일 내보내기, 원장·지식 DB, 감사 기록 | — | `herb_ai/knowledge/`, `feasibility/`, `stage_a`~`stage_e/`, `reporting/` |
| 연구원 | 단계마다 검수·승인, NEXT_ROUND 다음 행동 선택, 토의 메모, GUIDE_RELEASE | — | `docs/decisions/lab_workflow_stages.md` 2장 |

처음 구상안의 에이전트4(수확 결과 부합도 판정)는 에이전트3과 Python으로 합쳤다. 합격 여부는 Python이 정하고 에이전트3은 설명을 쓴다(`docs/decisions/lab_workflow_stages.md` 6장).

### B.2 LLM 호출 경계

- 모든 호출은 `client.structured(task=…, schema=…)` 하나로 가고, 실제 모드는 `beta.messages.parse` + Pydantic 구조화 출력 + 서버 측 대체 모델(기본 켬)이다(`herb_ai/llm/claude_client.py`, `herb_ai/llm/client.py`).
- 키는 `SMARTFARM_ANTHROPIC_API_KEY` → `ANTHROPIC_API_KEY` 순으로 찾고, 둘 다 없으면 모의(규칙 기반) 모드다(`CLAUDE.md`, `herb_ai/llm/client.py`). 키 값은 마스킹하고 시험으로 확인한다(`tests/test_architecture.py::test_api_key_masked`).
- 응답 모델과 서버 측 대체 사용 여부를 호출마다 기록한다(`docs/HANDOFF.md` 4장, `herb_ai/agents/common.py` provenance).
- D·E 단계에서 에이전트를 import하는 파일은 각각 `slots.py` 하나뿐이고, 결정론 모듈은 LLM을 간접 import하지도 않는다(`tests/test_architecture.py`의 D·E 구조 시험).
- LLM 출력 스키마에는 금지 필드가 없어야 하고 남는 키는 거부한다. 예: 에이전트1 출력에 `include`, `certainty`, `group_id`, `decision` 같은 판정 필드를 둘 수 없다(`docs/decisions/lab_workflow_stages.md` 8.1 #14, `tests/test_architecture.py::test_llm_schemas_have_no_forbidden_fields`).

### B.3 "판단은 에이전트2, 실행은 Python"과 "AI 문자열은 실행하지 않는다"

| 원칙 | 구현에서의 모습 | 출처 |
|---|---|---|
| 판단은 에이전트2 | 에이전트2는 수정안·조합 쌍 초안과 예상 결과를 낸다. 연구원이 고를 때만 반영된다 | `docs/decisions/stage_c_design.md` 7장 #5, `docs/decisions/stage_d_paired_combo.md` 5·6장 |
| 실행은 Python | 범위 검사·하드 필터(RANGE·SAFETY·SETPOINTS·DUPLICATE)를 Python이 다시 하고, 수치 예측도 Python이 다시 계산한다 | `docs/decisions/stage_d_paired_combo.md` 5장 |
| 트레이 역할은 Python이 정한다 | 에이전트2 스키마에는 트레이 역할이 없다. Python이 설정값을 보고 REGROW·대조·새 조합을 정한다 | 같은 문서 6장 5번 |
| 메모는 지시가 아니다 | 연구원 메모와 이전 초안은 참고 데이터로만 넘긴다. 에이전트2 문자열은 실행하지 않고 검사만 한다 | 같은 문서 6장 4번 |
| 동적 실행 금지 | `herb_ai/` 코드에 `eval`·`exec`·`subprocess`가 없음을 시험으로 확인한다 | `tests/test_architecture.py::test_no_dynamic_execution` |
| 장비 명령 형식 | 실행 명령은 Python이 정해진 값과 검사된 시각으로만 만든다(명세). 현재 구현은 실제 장비 없이 설정 파일 내보내기만 한다 | `docs/ARCHITECTURE.md` 0.4.5, `docs/STATUS.md` B 절 |

## C. 신뢰성 장치

### C.1 근거 ID와 보류

- 측정값·추정값·설정값·파생값을 구분하고 근거 ID를 남긴다. 근거가 부족하면 보류한다(`CLAUDE.md`). 근거가 부족하면 현 조건 유지(보류)가 기본이다(`docs/decisions/lab_workflow_stages.md` 4장 4번).
- 에이전트 초안의 근거 ID가 허용 집합에 없으면 그 문장·제안을 버린다(`herb_ai/llm/grounding.py`의 `check_*` 함수들, 슬롯 검사 `EVIDENCE_ID`).
- 판정 보류의 예: 반복 수가 계획보다 모자라면 판단 보류(`docs/decisions/stage_c_design.md` 5.2), 합친 기준 자료가 모자라면 HOLD_REFERENCE(`docs/decisions/stage_d_paired_combo.md` 4장), 실현 가능성 판정의 "근거 부족"(`docs/decisions/lab_workflow_stages.md` 5장).
- 근거 부족인데 진행하려면 연구원이 강행 사유를 남겨야 한다(`docs/STATUS.md` A·B 절, TARGET v2·v3).

### C.2 위험 등급과 연구원 승인

명세의 위험 등급(`docs/ARCHITECTURE.md` 5.1):

| 등급 | 뜻 | 실행 조건 |
|---|---|---|
| R0 | 기록·알림 | 자동, 감사 기록 |
| R1 | 승인된 설정값으로 되돌리기 | 조건을 모두 만족할 때만 자동, 아니면 R2 |
| R2 | 운영 사건 조치(에이전트2 운영 조절 포함) | 연구원 1인 승인(OPERATION_EVENT) |
| R3 | 연구 결정(목표, 설계, 다음 차수, 데이터 잠금, 해석, 가이드) | 연구원 1인 승인(해당 종류) |
| R4 | 금지(작기 중 처리 변경, 확정되지 않은 실제 장비 제어 등) | 누구도 시스템으로 실행할 수 없다 |

구현에서 쓰는 승인 종류는 `REQUIREMENTS`, `TARGET`, `SCREENING`, `EVIDENCE_TABLE`, `DESIGN`, `OPERATION_EVENT`, `DATA_LOCK`, `INTERPRETATION`, `NEXT_ROUND`, `GUIDE_RELEASE` 10가지다(`herb_ai/domain/review.py` `ReviewKind`). 승인을 확인할 때마다 산출물을 다시 해시해, 승인 뒤 내용이나 앞 승인이 바뀌면 그 승인과 뒤 승인을 무효(STALE)로 본다(`docs/decisions/stage_e_paired.md` 9장, `docs/STATUS.md` C 절). 작기 중 보정안은 "승인 설정값으로 되돌리기"만 내고 처리 조건은 바꾸지 않는다(`docs/decisions/lab_workflow_stages.md` 8.2 #22). 연구원 검수는 지금까지 모두 모의(SIMULATED)다(`docs/STATUS.md`).

그림 3. 구현의 승인 사슬(D 새 경로와 E). 근거: `docs/STATUS.md` A~C 절, `docs/decisions/stage_d_paired_combo.md` 6·7장, `docs/decisions/stage_e_paired.md` 9장·13.1.

```mermaid
flowchart TB
    subgraph SA["A 준비"]
        RQ["REQUIREMENTS"] --> T1["TARGET v1<br/>(1차 판정)"] --> SC["SCREENING<br/>(사람 검수)"] --> ET["EVIDENCE_TABLE<br/>(사람 검수)"] --> T2["TARGET v2<br/>(2차 판정)"]
    end
    subgraph SB["B 0차수"]
        DB["DESIGN"] --> OE["OPERATION_EVENT<br/>(이상 보정, 있을 때)"] --> LB["DATA_LOCK"] --> T3["TARGET v3<br/>CONFIRM / ADJUST_TARGET / STOP"]
    end
    subgraph SCC["C 1차수"]
        DC["DESIGN v2"] --> LC["작기별 DATA_LOCK"] --> IC["INTERPRETATION"] --> EC["EVIDENCE_TABLE v2<br/>(근거 비중 갱신)"]
    end
    subgraph SD["D 차수 k (반복)"]
        NR["NEXT_ROUND vk<br/>(토의 회차 → 다음 행동 선택)"] --> DD["DESIGN v(k+1)<br/>(원장 예측 등록)"] --> LD["DATA_LOCK"] --> ID["INTERPRETATION"]
        ID --> NR
    end
    subgraph SE["E 마무리"]
        DE["DESIGN v(K+1)"] --> LE["DATA_LOCK"] --> IE["INTERPRETATION vK<br/>(종합 판정)"] --> GR["GUIDE_RELEASE<br/>(낮추기만)"]
        GR -- "판정 HELD + 연구원 REGROW" --> DE2["DESIGN v(K+2)<br/>같은 구성으로 다시 기름"] --> LE
        GR -- "RELEASE / REPORT_ONLY" --> KD["e/final.json + 지식 DB"]
    end
    T2 --> DB
    T3 -- "CONFIRM" --> DC
    EC --> NR
    NR -- "FINALIZE + handoff" --> DE
```

### C.3 결과 문서 수치는 Python 슬롯에서만

| 단계 | 하는 일 | 출처 |
|---|---|---|
| 1 | Python이 슬롯 값 표(숫자·판정·근거 ID)를 만든다 | `herb_ai/stage_e/slot_table.py` |
| 2 | 에이전트3은 `{{q:키}}`(숫자), `{{v:키}}`(값), `{{c:키}}`(근거 ID 목록)로 슬롯만 참조하는 문장을 쓴다 | `docs/decisions/stage_e_paired.md` 7장 |
| 3 | 슬롯 검사 8규칙으로 절마다 검사하고, 통과하지 못한 절은 버린다. 필수 절이 빠지면 초안 없음(NO_DRAFT) | `herb_ai/reporting/slotcheck.py` |
| 4 | Python이 `re.sub` 한 번으로 값을 채운다(채운 값은 다시 해석하지 않는다) | `herb_ai/reporting/render.py` |
| 5 | 한계 절은 LLM이 아니라 Python이 사실 문장으로 붙인다 | `docs/decisions/stage_e_paired.md` 7장·11장 |
| 6 | 초안이 없으면 연구원이 틀(`doc-template`)을 받아 직접 쓰고 같은 검사를 거쳐 제출한다(`self_authored`) | 같은 문서 7장 |

검사 8규칙: `SLOT_KEY`, `LITERAL_NUMBER`, `REQUIRED_SECTION`, `CAUSAL`, `REPORT_ONLY_WORDS`, `EVIDENCE_ID`, `TEST_ONLY_BANNER`, `SPACE_TIME_PHRASE`(`herb_ai/reporting/slotcheck.py` `RULES`). B·C·D 판정 기록과 해석문도 같은 취지로, 문장의 숫자는 숫자 표에 있고 인용한 숫자 ID와 맞아야 하며, 판정 값은 Python 판정과 같아야 한다(`docs/STATUS.md` B·C·D 절, `herb_ai/llm/grounding.py`).

### C.4 원장 예측 사전 등록과 거짓 확정 방지

**원장.** 실행 전에 예상 결과를 등록한다. 결과를 본 뒤 끼워 맞추는 해석을 막기 위해서다(`docs/decisions/lab_workflow_stages.md` 4장 5번). D 원장(`d/ledger.jsonl`)은 항목마다 `prev_hash`·`entry_hash`(SHA-256)를 두는 해시 사슬이고, 채점 등급은 HIT(80% 구간 안)·MISS·SURPRISE(|z| > 2.5, 예시)·UNOBSERVABLE이다(`herb_ai/stage_d/ledger.py`). 작기 시작 전 원장 검사(G-LEDGER)를 거친다(`docs/decisions/stage_e_paired.md` 13.2). 다시 기르는 REGROW 트레이는 원장 예측을 등록할 수 없으면 설계를 거부한다(`docs/decisions/stage_d_paired_combo.md` 7장).

**거짓 확정 방지.** E 종합 판정은 아래가 모두 참일 때만 E_CONFIRMED이고, 하나라도 거짓이면 보고서만(REPORT_ONLY)이다. 조건부 가이드는 없다(`docs/decisions/stage_e_paired.md` 5장, `herb_ai/stage_e/verdict.py`).

| 조건 | 내용 |
|---|---|
| E_RUN_MEETS | E 작기 판정에서 확정 조합 MEETS |
| CUMULATIVE_MEETS | 최종 규칙이 `E_RUN_AND_CUMULATIVE`일 때만: 누적 판정도 MEETS(확정값은 `E_RUN_ONLY`라 지금은 적용하지 않음) |
| REFERENCE_OK | 기준 자료 보류 없음 + 기준 자료 구성 해시 = 설계 때 동결한 값 |
| SENSORY_GATE | 관능이 관문이면 PASS |
| CHAIN_VALID | 설계·데이터 잠금 승인 유효, 관능 자료·E 입력·인계 파일이 등록 해시와 같음 |
| SETPOINT_HASH | 내보낸 설정 파일의 확정 조합 설정값 해시 = D 인계 해시 |
| MEETS_COUNT | 충족 작기 수(D 작기별 MEETS + E 1) ≥ 목적 양식 `rounds_meeting_required`(기본 2) |

GUIDE_RELEASE에서 연구원은 낮추기만 할 수 있다: E_CONFIRMED면 RELEASE 또는 REPORT_ONLY(사유 필수), REPORT_ONLY면 REPORT_ONLY만이다. 거부는 늘 된다. 사유나 확인 표시(`flag_acks`)로 조건을 우회하는 길은 없다. 예외는 판정 HELD일 때의 REGROW 하나이고, REGROW는 판정을 올리지 않는다(`docs/decisions/stage_e_paired.md` 5장).

D 단계의 확정 자격도 같은 취지다: 확정은 그 작기 자료만으로 하고 누적 판정은 정보용이다. MEETS가 서로 다른 작기에서 정해진 횟수 이상이고, 첫 충족 뒤의 충족은 예측을 미리 등록한 REGROW 트레이여야 한다(`docs/decisions/stage_d_paired_combo.md` 4·8장). 여러 조합 가운데 가장 좋게 나온 것이 우연일 수 있기 때문이다(선택 효과, `docs/reviews/2026-12-14-의사결정-필요.md` P2).

### C.5 해시 사슬 지식 DB

- 위치 `<projects-dir>/_knowledge/`. `objects/<해시>.json`과 `manifest.jsonl`(앞 줄 해시를 잇는 해시 사슬, 시작값은 0으로 채운 SHA-256)로 저장한다(`herb_ai/knowledge/store.py`, `docs/decisions/stage_e_paired.md` 8장).
- GUIDE_RELEASE 승인 때 EXPERIMENT·VERDICT와, RELEASE면 GUIDE, REPORT_ONLY면 REPORT를 넣는다. REJECTED면 넣지 않는다(같은 곳).
- `knowledge-verify`가 사슬과 객체 해시를 다시 계산한다. TEST_ONLY 항목은 표시되고 가이드 찾기에서 기본으로 빠진다(같은 곳).
- 한계: 동시 쓰기 잠금이 아직 없다(한 연구실 한 프로세스 가정)(같은 곳).

### C.6 "농장 제공 불가(완성본 아님)" 표시

- 규칙([결정 E4-a] `CSV_ONLY_DELIVERABLE`): 측정 자료에 가상 재배 시설 자료가 섞이거나 예시값이 들어가면 늘 TEST_ONLY. 실측 CSV만이고 예시값이 없을 때만 DELIVERABLE 후보다(`docs/decisions/stage_e_paired.md` 2장).
- 표시 문구: "> 농장 제공 불가(완성본 아님, TEST_ONLY): 가상 재배 자료나 예시값으로 만든 문서다." 연구원 요청으로 "시험용"에서 이름을 바꿨고 내부 값은 그대로다(`docs/reviews/2026-12-14-연구원-답-반영.md` "추가 반영").
- 슬롯 검사 `TEST_ONLY_BANNER`가 표시 문장을 확인한다(`herb_ai/reporting/slotcheck.py`).

## D. 통계·실험 설계 요지

### D.1 공통

- 결과 지표는 목표 성분 log 상대 조성, log 생체중, log 강도다(`docs/decisions/stage_d_paired_combo.md` 4장).
- 바람직도: 향 점수 a = clip(1 − d / (2 × 대조군 향 거리), 0, 1), 수량 점수 q = clip((생체중 − 수량 하한) / (대조군 생체중 × 1.2 − 수량 하한), 0, 1), 종합 = a^0.6 × q^0.4. 기준점 2와 1.2는 예시값이다(`docs/decisions/stage_c_design.md` 6장·9장 #3, `docs/ARCHITECTURE.md` 0.2 B21).
- 미검출 성분은 "검출된 성분은 측정값 그대로, 미검출은 고정 대체값" 규칙 하나를 C·D 전체가 쓴다(`docs/STATUS.md` "D 재검수 병합과 미검출 대체 규칙 통일").
- 작기 사이 변동과 공간 차이는 보정하지 않고 경고도 내지 않는다(사용자 가정 B6). 그래서 설계·보고서에 무작위·교대 배치 문구를 넣지 않고, 슬롯 검사가 그런 문구를 거부한다(`docs/decisions/lab_workflow_stages.md` 부록 B6, `docs/decisions/stage_e_paired.md` 1장).

### D.2 C 짝 배치(PAIRED_SCREEN)

| 항목 | 내용 | 출처 |
|---|---|---|
| 배치 | 작기 1 {대조, 조건 1}, 이후 작기마다 두 트레이에 조건 두 개씩, 홀수로 남으면 마지막은 {대조, 그 조건} | `docs/decisions/lab_workflow_stages.md` 부록 B2 |
| 작기 수 | 1 + ⌈(N−1)/2⌉, N = 0이면 0. 상한을 두면 요인은 2·상한 − 1개까지 | `herb_ai/stage_c/select.py` |
| 요인 수 N | 근거와 선별로 정하는 변수. 예시 개수를 프로젝트 값으로 쓰지 않는다 | 부록 B3 |
| 요인 후보 | 근거 표의 모든 요인을 Python이 기본 후보로 넣고 에이전트1 후보를 더한다. 필터: 확실성 높음·중간, 서로 다른 연구 그룹 2곳 이상, 연구실에서 조절 가능, 방 단위 요인은 두 트레이가 다른 방일 때만 | `docs/decisions/stage_c_design.md` 5.1·9장 #1 |
| 처리 수준 | 근거 묶음 처리 수준의 중앙값을 연구실 범위로 자름. 논문에 없는 조건은 0차수 설정값으로 채우고 기록 | 같은 문서 5.1 |
| 비교 기준 | 합친 기준 자료 = 0차수 두 트레이 + C의 모든 대조 트레이. 식물 단위 두 집단 log 비교, lnRR와 95% 구간 | 부록 B4 |
| 재현 판정 | REPRODUCED(구간이 0을 포함하지 않고 방향 같음) / CONTRADICTED(방향 반대) / UNDETERMINED(구간이 0 포함) | `docs/decisions/stage_c_design.md` 5.2 |
| 근거 비중 갱신 | 재현이면 확실성 한 단계 올림, 반대면 한 단계 내림, 미확정이면 그대로. 문헌 규칙표 결과는 그대로 두고 별도 층으로 근거 표 v2 | 같은 문서 5.3 |

옛 교차 설계(CROSSOVER, 요인마다 2작기·선반 교대)는 이름을 남겨 두었고 옛 D 경로가 쓴다(`docs/decisions/stage_c_design.md` 7장 추가).

### D.3 D 조합 토의 반복(PAIRED_COMBO)

| 항목 | 내용 | 출처 |
|---|---|---|
| 진입 게이트 | C 짝 배치의 모든 작기 잠금, C INTERPRETATION, EVIDENCE_TABLE v2 승인 | `docs/decisions/stage_d_paired_combo.md` 0장 |
| 차수 구조 | 차수 k = 작기 하나 = 트레이 두 개. 선반 배정은 정렬된 선반 순서로 고정 | 같은 문서 2장 |
| 트레이 기본 | [결정 P1] `TWO_NEW`: 탐색 작기 {새 조합 a, 새 조합 b}, 확정 후보가 생기면 {확정 후보 다시 재배(REGROW), 새 조합} | 같은 곳 |
| 판정 모형 M_P | 식물 단위: log y = μ_기준 + θ_집단 + e. 트레이 충분 통계로 계수와 ψ²를 계산하고, 자유도 = 식물 수 − 집단 수, 정확한 t 구간 | 같은 문서 4장 |
| 확정 판정 | 그 작기 자료만으로 한다. 누적 판정(모든 작기 합침)은 정보용 | 같은 곳 |
| 조합 예측 M_A | log y = μ_기준 + Σ β_f x_f [+ 연구원이 승인한 상호작용]. C만 있을 때 β_f = C 단일 요인 θ_f | 같은 문서 5장 |
| 요인·수준 | POSITIVE 요인([결정 P3] UNDETERMINED는 연구원이 더할 때만), 수준은 {0차수 값, C 시험 값}([결정 P4] `C_TESTED`) | 같은 곳 |
| 후보 점수 | 결합 충족 확률 p_meet, 현 최적 대비 예측 ΔD, P(ΔD > 0), 예측 sd. 순위표를 "확정 쪽"·"정보 쪽" 두 정렬로 보인다 | 같은 곳 |
| 가법 벗어남 | L = θ_조합 − Σ θ_요인의 구간이 0을 벗어나면 다음 토의 검수지에 올린다 | 같은 문서 4장 |
| 토의 회차 | 연구원 메모·요인 포함·고정·상호작용 입력 → `next-round --revise` → Python 재계산 → 에이전트2 재초안. 회차 수 상한 없음 | 같은 문서 6장 |
| 정지 규칙 권고 순서 | BLOCKED → ADJUST_TARGET → FINALIZE → CONFIRM_ROUND → CONTINUE → STOP. 권고는 기본값이고 연구원이 다르게 고르면 사유가 남는다 | 같은 문서 8장 |
| 확정 전 다시 재배 | [결정 P2] 확정 전 같은 조합을 예측을 미리 등록하고 한 번 더 기른다. 다시 기른 결과가 깨끗한 MEETS가 아니면 재실험 여부를 연구원이 정하고 사유를 남긴다 | 같은 문서 8장, `docs/reviews/2026-12-14-연구원-답-반영.md` |

### D.4 E 확인 재배와 관능 관문

| 항목 | 내용 | 출처 |
|---|---|---|
| 작기 구성 | [결정 E1] `CFM_PLUS_CTL`: 작기 1회 {확정 조합, 관행 대조} | `docs/decisions/stage_e_paired.md` 2장 |
| 판정 | 확정 조합 대 합친 기준 자료, 식물 단위 모형 M_P(D 새 경로의 `combo.judge_run`을 그대로 부름). E 대조 트레이는 기준 자료에 넣지 않고 숫자만 보고([결정 E1-a]) | 같은 문서 2·3장 |
| 관능 | 늘 실시·기록. 목적 양식 `sensory_required`가 참이면 관문([결정 E2] `FOLLOW_FORM`). 패널원별 (확정 조합 − 대조) 짝 차이: 품질 차 구간 하한 ≥ −1.0, 이취 차 구간 상한 ≤ +1.0, 패널원 ≥ 5(모두 예시값). 맹검 부호는 운영체제 난수 | 같은 문서 2·4장 |
| 최종 규칙 | [결정 E3] `E_RUN_ONLY`: E 작기 판정만으로 확정. [결정 E3-a] D 작기별 MEETS 수 + E 1을 충족 횟수로 센다 | 같은 문서 2장 |
| 보류 뒤 다시 기르기 | [결정 E1-b] 판정 HELD면 연구원이 "보고서만" 또는 "다시 기름"(사유 필수). 다시 기르면 같은 구성으로 E 작기를 더 기르고 모든 E 작기의 확정 조합 트레이를 한 집단으로 합쳐 판정. 관능은 패널원별 작기 평균 짝 차이. 맹검 부호는 작기마다 새로 만든다 | 같은 문서 13장 |
| 상한 | [임시 결정 E1-b-cap] 최대 E 작기 수 3(예시값, 연구원 확인 전) | 같은 문서 2장 |
| 생장 가이드 | 목적별 변형 1개, 단계 WHOLE_CYCLE 1개, 설정값·예측(ESTIMATED)·실측, 유효 범위, 농장주 점검 규칙(정보용, 제어 명령 아님). `guide_id = "GG-" + 내용 해시` | 같은 문서 6장 |

## E. 검증 현황

### E.1 이번 확인 (2026-12-17)

- 명령: 저장소 루트에서 `python -m pytest -q`
- 결과: **642 통과, 7 건너뜀**(건너뛴 7개는 `HERB_LIVE_API=1`일 때만 도는 실제 API 시험, `tests/live_api/` 7개 파일). 이 발표 자료는 문서만 더했으므로 직전 기록(`docs/reviews/2026-12-14-연구원-답-반영.md` "추가 반영": 642 통과, 7 건너뜀)과 같다.
- 이번 확인에서는 실제 Claude API를 부르지 않았다. 아래 실제 API 결과는 기존 기록을 옮긴 것이다.

### E.2 단계별 상태 (`docs/STATUS.md` 기준)

상태 단계: NOT_STARTED → IMPLEMENTED → MOCK_TESTED → REAL_TESTED. 코드를 썼다는 것만으로 완료라고 하지 않는다(`CLAUDE.md`).

| 단계 | 에이전트 호출 | 실제 API 상태 | 입력 조건 |
|---|---|---|---|
| A | 에이전트1 화학형·선별·추출 | REAL_TESTED(2026-12-11, 2026-12-12 재확인) | 가짜 논문 5편, 모의 연구원 |
| B | 에이전트3 해석문(B8) | REAL_TESTED(2026-12-12) | 가상 재배 시설, 가짜 논문 근거 |
| C 교차 설계(옛 경로) | 에이전트1 요인 후보, 에이전트2 수정안, 에이전트3 판정 기록 | REAL_TESTED(2026-12-12, 2026-12-14) | 같음 |
| C 짝 배치 | 에이전트2·에이전트3 | REAL_TESTED(2026-12-14) | 같음 |
| D 옛 경로 | 에이전트2 수정안(S18), 에이전트3 판정 기록(S11) | REAL_TESTED(2026-12-12, 4회) | 가상 시설 V1 |
| D 새 경로 | 에이전트2 조합 쌍 초안, 에이전트3 판정 기록 | REAL_TESTED(2026-12-14, 수정 뒤 통과) | 가상 시설 V4 |
| E 작기 1회 경로 | 에이전트3 S14 보고서·S15 설명문 | REAL_TESTED(2026-12-14, E1-b 구현 뒤 재실행 통과) | 가상 시설 V4, 가상 관능 패널 |
| E 다시 기르기(E1-b) | 에이전트3 S14·S15(합친 판정) | MOCK_TESTED만 | 모의 에이전트3 |

응답 모델을 적은 실제 API 기록에서는 모두 `claude-opus-5-5`가 답했고 서버 측 대체 모델 사용은 0회였다. C 짝 배치·D 새 경로 기록에는 응답 모델이 따로 적혀 있지 않다(`docs/STATUS.md` "실제 Claude API 검증 기록"). Python 결정론 부분(규칙표, 통계, 판정, 정지 규칙, 원장, 지식 DB)은 MOCK_TESTED다.

### E.3 실제 API 시험에서 찾아 고친 사례

| 사례 | 무엇이 일어났나 | 원인 | 고친 것 | 출처 |
|---|---|---|---|---|
| D 새 경로 에이전트2의 "다시 재배" 해석 | 1회째에 쌍 하나가 "현 최적 다시 재배"를 켠 요인 목록(설정값)으로 적었고, Python 하드 필터가 이미 잰 조합으로 보고 DUPLICATE로 막았다 | 에이전트2 스키마에 트레이 역할이 없어 다시 재배를 요인 목록으로밖에 적을 수 없었다. 모의 시험에서 보이지 않던 설계 빈틈 | Python이 트레이 설정값으로 역할을 정한다: 현 최적·확정 대상과 같으면 REGROW, 대조와 같으면 대조, 그 밖은 새 조합. 프롬프트 규칙 3도 고침. 재시험에서 쓸 수 있는 쌍 2/2, 에이전트3 판정 기록 VALIDATED | `docs/reviews/2026-12-14-d-paired-combo-fix.md` 1절, `docs/decisions/stage_d_paired_combo.md` 6장 5번, 커밋 `694b2a8`, `docs/STATUS.md` |
| E 가이드 설명문(S15)의 변수 이름 | 1회째에 설정값 절이 변수 키·단위 속 숫자 때문에 슬롯 밖 숫자로 걸려 버려졌다 | 변수 이름을 쓸 슬롯이 없어 문장에 키를 그대로 적었다 | 변수 이름 슬롯(`v:setpoint_<키>_label`)과 프롬프트 규칙을 더함. 재시험에서 S14·S15 모두 슬롯 검사 통과(E_CONFIRMED, TEST_ONLY) | `docs/STATUS.md` E 절, 커밋 `29653c3` |

그 밖의 기존 사례(`docs/STATUS.md`): A 단계 첫 실행에서 모델이 선택 키를 빼먹어 효과 셀이 0개 → 스키마 키를 "필수, null 허용"으로 바꿈. C 단계 첫 실행에서 에이전트1이 효과 있는 요인을 빠뜨림 → 근거 표 요인을 Python이 늘 기본 후보로 넣음. D 옛 경로에서 에이전트3 판정 기록이 반대 근거 누락·숫자 표 밖 숫자로 버려짐 → 프롬프트 규칙을 고치고 검증기는 그대로 둠. 공통점: **검증기는 느슨하게 하지 않고**, 스키마·프롬프트·Python 해석을 고쳤다.

## F. 남은 일과 한계

| 구분 | 내용 | 출처 |
|---|---|---|
| 실제 장비 | 작동 대상 미확정(명세 AG23). 가상 재배 시설 어댑터와 설정 파일 내보내기만 쓴다. 실제 장비를 쓰게 되더라도 Python 범위 검사, 연구원 승인, 기본 드라이런을 모두 거쳐야 한다 | `CLAUDE.md`, `docs/ARCHITECTURE.md` 0.4.1·0.4.5 |
| 예시값 | 규칙표 수치, 통계 문턱, 관능 기준, 상한 등 계수·임계값은 모두 예시값이다. 그래서 지금 만드는 가이드는 모두 TEST_ONLY다 | `docs/STATUS.md` "알려진 한계", E 절 |
| 남은 임시 결정 | E1-b-cap(최대 E 작기 수, 예시 3)만 남았다. D 옛 경로의 잠정 결정 28개(`docs/decisions/stage_d_design.md` 11장)도 사용자가 아직 확인하지 않았다 | `docs/reviews/2026-12-14-연구원-답-반영.md`, `docs/STATUS.md` |
| 연구원 확인 대기 | 에이전트2 호출 시점(잠정: 매 차수 1회), INCUMBENT 트레이를 확정 자격에 셀지(`INCUMBENT_PLUS_NEW`를 쓰게 되면 다시 물음) | `docs/HANDOFF.md` 5장, `docs/reviews/2026-12-14-의사결정-필요.md` 연구원 답 표 |
| 실제 자료 | 실제 논문 검색·원문 받기(이 클라우드 환경에서 호스트 차단), 실제 연구원 검수, 실제 GC-MS 파일로는 아직 돌리지 않음. "추출 → 결정" 종단 시험과 질문표 시범 운영 30편은 NOT_RUN(원문 없음) | `docs/STATUS.md` |
| 실제 API 미시험 경로 | E 다시 기르기(합친 판정 S14·S15) | `docs/STATUS.md` E 절, `docs/HANDOFF.md` 5장 |
| 미구현(명세) | 오케스트레이터·전이표, 슬롯 18개 가운데 S14·S15 밖의 슬롯 문서, 근거 영향 검사, 공백 조사, 승인 12종 상태 기계, 명세 9장 전체 시뮬레이터, 농장 맞춤판 | `docs/STATUS.md` "범위" |
| E에서 미룬 것 | 교차 2작기, 검출력 표, 관능 삼점 검사, 슬롯 검사 나머지 규칙, PDF, 장비 되읽기 대조, 근거 표 v3, 지식 DB 동시 쓰기 잠금, 승인자 2인 이상 | `docs/decisions/stage_e_paired.md` 12장 |
| 알려진 통계 한계 | 가상 재배 시설 반응 계수는 가정값이라 "재현"은 계수를 그렇게 넣었기 때문이다. D 옛 경로는 운영 특성에서 거짓 STOP이 높다. 에이전트3 문장 검사는 숫자·코드·인과 표현만 보고 숫자 없는 서술의 참거짓은 확인하지 않는다 | `docs/STATUS.md` "알려진 한계와 미확정 사항" |

## G. 근거가 부족해 비워 둔 곳

- **작기 일수·전체 기간 실측.** 단계안은 바질 작기 약 50일, 순차 진행 시 약 1년을 **가정**으로 적었다(`docs/decisions/lab_workflow_stages.md` 7장). 실측 일정이 없어 발표 수치로 쓰지 않았다.
- **연구원 검수 시간·업무량 절감 효과.** 명세는 측정 항목(AG18)을 정했지만 실제 연구원 실행이 없어 "측정 불가"다(`docs/ARCHITECTURE.md` 0.3.1 AG18, `docs/STATUS.md`). 절감 수치를 쓰지 않았다.
- **실제 바질 결과.** 가상 재배 시설 결과는 실제 품종 특성이 아니므로(`docs/STATUS.md` "알려진 한계") 효과 크기·향 수치를 슬라이드에 넣지 않았다.
- **실제 API 호출 비용·지연의 전체 합계.** 단계별 호출 기록은 있으나(`docs/STATUS.md`) 새 경로 시험의 토큰·시간 합계는 기록에 없다.
