"""결과 문서(슬롯 문서) 조립·검사(결정론). 구현 결정 docs/decisions/stage_e_paired.md 7장.

- templates: 슬롯(S14 보고서, S15 생장 가이드 설명문)별 필수 절과 머리 문구
- render: 슬롯 채우기(`re.sub`만 쓴다. 문자열 서식 함수로 AI 문자열을 해석하지 않는다)
- slotcheck: 슬롯 검사 규칙
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다. AI가 만든 문자열을 실행하지 않는다.
"""
