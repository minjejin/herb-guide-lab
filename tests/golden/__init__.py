"""골든 출력 비교 장치(간결화 계획 docs/decisions/simplification_plan.md 4.1, SP-00).

동작을 바꾸지 않는 간결화 조각마다 고정 시계에서 A→D 흐름을 돌려 산출 파일 바이트·승인·status·거부 문구가
기준 커밋(58d9997) 제품 코드로 만든 기대값과 같은지 본다.

- `clock.py`: 공유 1초 계수기 고정 시계(`frozen_clock`), 모의 클라이언트 감싸개(`ticking_client`)
- `scenarios.py`: 자립 시나리오(b_only, c_only, d_finalize, d_stop_example, edits). 입력은 `inputs/*.json`
- `manifest.py`: 끝 상태 기록(`run_scenario`, `snapshot`)과 비교(`compare`), 환경 버전 비교, 제품 코드 확인
  (`product_state`)
- `__main__.py`: `python -m tests.golden write (--update-expected | --out 폴더)|check [--all] [--scenario X] [--keep 폴더]`,
  보조 기록기 `python -m tests.golden tamper|sheets|cli (--check | --write) [...]`
- 보조 기록기(SP-01, 기본 pytest에 넣지 않는다. 느리다): `tamper.py` 변조 행렬(d_finalize·c_only 끝 상태의 파일을 하나씩
  바꾼 사본에서 승인 유효성·잠금·status 관찰), `sheets.py` 검수지 변조 행렬(검수 반영 직전 사본의 검수지를 바꿔
  `apply_review`의 예외 형·문구·바뀐 파일), `cli_matrix.py` 명령줄 행렬(단계 명령줄과 가상 시설 명령을 이 프로세스 안에서
  불러 종료 코드·표준 출력·표준 오류). 기대값은 `expected/{tamper,sheets,cli}.json`
- SP-01b: `harvest_llm.py` LLM 검증기·입력 렌더링 특성 사례 수집기(기준 제품 코드에서 한 번만
  `python -m pytest -q -p tests.golden.harvest_llm`로 시험을 돌려 `llm_cases.json`을 쓴다)와 재생 도구(`replay`,
  `tests/test_llm_characterization.py`가 쓴다), `resolve.py` 해석 지도(`python -m tests.golden resolve --out 파일`,
  옮기기만 하는 조각에서 앞 커밋 출력과 `--compare`로 비교한다. 기대값 파일은 없다)
- `expected/<시나리오>.json`: 기대 manifest. `constraints.txt`: 간결화 기간의 환경 버전 고정.
  `baseline_product.json`: 기준 커밋 제품 코드의 파일별 sha256(`write`가 제품 코드가 기준과 같은지 본다)

이 패키지 안의 import는 herb_ai, virtual_farm, tests.golden, 표준 라이브러리, numpy, pydantic만 쓴다
(`tests/test_golden_outputs.py::test_golden_is_self_contained`). 실제 Claude API는 부르지 않는다.
"""
