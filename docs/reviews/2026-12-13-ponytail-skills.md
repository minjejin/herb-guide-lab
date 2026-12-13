# 2026-12-13 포니테일 스킬 추가 검수 기록

## 요청과 범위
- 요청: 포니테일(ponytail) 스킬을 이 저장소의 `.claude/skills/` 아래에 두고, `claude/ponytail-skills` 브랜치에서 PR로 올린다.
- 범위: 스킬 파일 7개 추가와 이 기록 파일. 애플리케이션 코드(`herb_ai/`)와 테스트는 바꾸지 않았다.
- 출처: https://github.com/dietrichgebert/ponytail , 커밋 `5cc61361772831d090f2f4c37129580d3be692ff` , 라이선스 MIT.
- 가져온 스킬: `ponytail`, `ponytail-review`, `ponytail-audit`, `ponytail-task-to-pr`, `ponytail-help`, `ponytail-debt`, `ponytail-gain`. 원본 `skills/<이름>/` 폴더를 그대로 복사했다. 파일 내용은 수정하지 않았다.
- 가져오지 않은 것: 원본 저장소의 플러그인 훅(`hooks/`), 상태 표시줄, 상태 밴드, 다른 에이전트용 설정 파일. 이 저장소에는 스킬만 필요하다.

## 확인 결과
- `python -m pytest -q`: 424 통과, 4 건너뜀 (모의 모드 시험, 실제 Claude API 호출 없음).
- `python tools/check_concept_terms.py`: 옛 개념 표현 0건.
- 스킬 파일 내용은 Python 코드가 아니므로 시험 대상이 아니다. 실제 스킬 인식은 새 세션에서 `/ponytail-help` 등을 호출해 확인해야 한다. 이 기록을 쓴 시점에는 확인하지 않았다.

## 남은 한계
- 스킬 인식 여부는 PR이 병합된 뒤 그 브랜치를 쓰는 새 세션에서 확인해야 한다.
- 원본 저장소가 바뀌면 이 복사본은 자동으로 따라가지 않는다. 갱신하려면 다시 복사하고 이 기록을 추가한다.
