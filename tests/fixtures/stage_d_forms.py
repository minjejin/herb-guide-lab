"""D 단계 종단 시험용 목적 양식 변형(시험 고정 장치, 모두 가정값). 설계 docs/decisions/stage_d_design.md 10장
'시험용 목적 양식'과 11장 #1.

예시 양식(`tests/fixtures/stage_a/papers.FORM`)은 목표 4성분 가운데 0.5% 성분이 가상 시설 정답에서 검출 한계 미만이라
G0-5(d_floor ≤ aroma_distance_max)에 걸린다(d_floor ≈ 1.99 > 0.5). 그래서 D의 계속·확정 경로를 시험할 수 없다.
`REACHABLE_FORM`은 다음을 바꾼 변형이다. 실제 프로젝트 값이 아니고 연구원이 정한 값도 아니다.

- 미량 목표 성분(검출 한계 미만)을 목표에서 뺐다. 그래서 LOD_BOUND 성분이 없고 d_floor = 0이다.
- 목표 조성은 가상 시설 정답 변형 V1에서 원적색 비율 0.15일 때의 계산 조성(상대 %)에 맞췄다
  (대조군 조성에서 거리 약 0.2. 정답 자체가 가정값이다).
- 합격 기준은 C 뒤 자유도 ν = 2(t₀.₉₇₅ = 4.30)에서도 충족 판정이 나올 수 있게 넓혔다. 향 거리 상한 0.75,
  강도비 하한 0.7, 생체중 하한 46.5 g. 종단 시험의 결정론 시드(C 작기 601·602, D 작기 500 + 101·n)에서 정해진 경로
  (소급 BORDERLINE → 2차수 현 최적 MEETS → 확인 차수 → FINALIZE)가 나오도록 고른 시험용 값이다.
  같은 ν = 2에서는 C 교차 쌍의 소급 구간이 유든 차수 구간보다 좁아 이 경로는 드물고, 다른 시드에서는 경로가 달라진다.
"""
from __future__ import annotations

from tests.fixtures.stage_a import papers as F

REACHABLE_TARGET = {"linalool": 60.6, "eugenol": 12.95, "eucalyptol": 8.39}   # 가정값(정답 V1, 원적색 0.15 계산 조성)
REACHABLE_ACCEPTANCE = {"aroma_distance_max": 0.75, "intensity_min_ratio": 0.7, "yield_min_g_per_plant": 46.5}   # 시험용

REACHABLE_FORM = {
    **F.FORM,
    "project_id": "PRJ-FIXTURE-D",
    "target_aroma": {"target_type": "COMPONENT_SPEC", "basis": "RELATIVE", "compounds": [
        {"compound_id": k, "target_pct": v} for k, v in REACHABLE_TARGET.items()]},
    "acceptance": dict(REACHABLE_ACCEPTANCE),
    "notes": "D 단계 종단 시험용 변형(가정값): 미량 목표 성분을 빼고 목표 조성·합격 기준을 도달 가능하게 바꿨다",
}
