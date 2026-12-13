"""미검출 성분의 상대 조성 대체 규칙(C·D 공통, 한 곳에서만 정한다).

규칙(2026-12-13, 사용자 결정 "검출 여부로 나눈다"):
- 검출된 성분: 측정한 상대 조성을 그대로 쓴다(검출 한계 근처의 미량값도 하한을 다시 씌우지 않는다).
- 미검출 성분: 식물 총함량과 무관한 고정 상대 대체값을 쓴다.
  대체값 = 작물 규칙표 `below_lod_relative_pct × lod_replacement_factor`(예시값, 지금 0.1% × 0.5 = 0.05%).
- 검출 정보가 없는 구형 행: 예전 규칙(상대 조성과 대체값 가운데 큰 값)을 유지한다.

농도 단계의 미검출 대체(검출 한계 × 대체 계수)는 절대 함량(강도) 계산에만 쓰인다. 그 값을 총함량으로
나눈 상대 조성은 총함량에 따라 움직이므로, 상대 조성 판정에 쓰면 측정하지 못한 성분에 가짜 효과가 생긴다
(D 재검수 검토 RNM-01). 목표 도달 기준값(d_floor), 대리 모델 대조군 기준값, 운영 특성 도구의 참값도 같은
대체값을 쓴다(RNM-02).

대체값은 측정값이 아니라 가정값(ASSUMED)이다. 검출된 미량값이 대체값보다 작을 수도 있다(한계).
"""
from __future__ import annotations

from typing import Iterable


def is_detected(conc: float | None, lod: float | None) -> bool:
    """GC-MS 한 행이 검출인가: 농도가 양수이고 검출 한계(없으면 0) 이상이다(B·C·D 공통 정의)."""
    return conc is not None and conc > 0 and conc >= (lod or 0.0)


def substituted_rel(rel: dict[str, float], compound: str, detected: Iterable[str] | None, lod_sub: float) -> float:
    """성분 하나의 판정용 상대 조성(%). detected가 None이면 검출 정보가 없는 구형 행이다."""
    if not lod_sub > 0:
        raise ValueError("미검출 대체값은 0보다 커야 한다")
    v = float(rel.get(compound, 0.0) or 0.0)
    if detected is None:
        return max(v, lod_sub)
    if compound in set(detected) and v > 0:
        return v
    return float(lod_sub)
