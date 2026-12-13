"""골든 출력 비교 장치(간결화 계획 docs/decisions/simplification_plan.md 4.1, SP-00).

동작을 바꾸지 않는 간결화 조각마다 고정 시계에서 A→D 흐름을 돌려 산출 파일 바이트·승인·status·거부 문구가
기준 커밋(58d9997) 제품 코드로 만든 기대값과 같은지 본다.

- `clock.py`: 공유 1초 계수기 고정 시계(`frozen_clock`), 모의 클라이언트 감싸개(`ticking_client`)
- `scenarios.py`: 자립 시나리오(b_only, c_only, d_finalize, d_stop_example, edits). 입력은 `inputs/*.json`
- `manifest.py`: 끝 상태 기록(`run_scenario`, `snapshot`)과 비교(`compare`), 환경 버전 비교, 제품 코드 확인
  (`product_state`)
- `__main__.py`: `python -m tests.golden write (--update-expected | --out 폴더)|check [--all] [--scenario X] [--keep 폴더]`
- `expected/<시나리오>.json`: 기대 manifest. `constraints.txt`: 간결화 기간의 환경 버전 고정.
  `baseline_product.json`: 기준 커밋 제품 코드의 파일별 sha256(`write`가 제품 코드가 기준과 같은지 본다)

이 패키지 안의 import는 herb_ai, virtual_farm, tests.golden, 표준 라이브러리, numpy, pydantic만 쓴다
(`tests/test_golden_outputs.py::test_golden_is_self_contained`). 실제 Claude API는 부르지 않는다.
"""
