"""E 단계(확인 재배, 합격 판정과 생장 가이드·보고서, 지식 DB). 구현 결정 docs/decisions/stage_e_paired.md.

결정론 모듈(judge, sensory, verdict, guide, slot_table)은 `herb_ai.llm`·`herb_ai.agents`·`anthropic`을
import하지 않는다. 에이전트 호출은 `slots.py` 한 곳에서만 한다.
"""
