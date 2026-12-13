"""D 단계(2차수~: 조합 최적화). 설계 docs/decisions/stage_d_design.md.

결정론 모듈(space, layout, stats, acceptance, surrogate, acquire, stop_rule, ledger, analysis)은
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다. 에이전트 호출은 `slots.py` 한 곳에서만 한다.
"""
