"""슬롯 문서 틀. 절 ID·제목·안내 문구와 머리 문구는 코드 상수이고 숫자를 담지 않는다.
한계 절은 에이전트3이 쓰지 않고 Python이 생장 가이드·보고서 요약의 한계 문장으로 붙인다(`render.render`)."""
from __future__ import annotations

# (슬롯, 모드) → [(절 ID, 제목, 쓸 내용 안내)]
SECTIONS: dict[tuple[str, str], list[tuple[str, str, str]]] = {
    ("S14", "GUIDE"): [
        ("summary", "요약", "확정 대상 처리, E 작기 판정, 종합 판정을 슬롯으로 적는다"),
        ("judgment", "E 작기 판정", "판정 지표 세 가지의 구간과 합격 기준을 슬롯으로 적는다"),
        ("sensory", "관능평가", "관능 역할·상태와 점수 차 구간을 슬롯으로 적는다(자료가 없으면 없다고 적는다)"),
        ("reference", "기준 자료와 대조 트레이", "합친 기준 자료 보류 여부와 E 대조 대 기준 자료 차이를 숫자 슬롯으로만 적는다"),
    ],
    ("S14", "REPORT_ONLY"): [
        ("summary", "요약", "확정 대상 처리와 종합 판정(보고서만)을 슬롯으로 적는다"),
        ("judgment", "E 작기 판정", "판정 지표 세 가지의 구간과 합격 기준을 슬롯으로 적는다"),
        ("conditions", "충족하지 못한 조건", "조건별 충족 여부 슬롯을 적는다"),
        ("sensory", "관능평가", "관능 역할·상태를 슬롯으로 적는다"),
    ],
    ("S15", "GUIDE"): [
        ("overview", "생장 가이드 개요", "가이드 ID, 품종, 재배 방식, 제공 상태를 슬롯으로 적는다"),
        ("setpoints", "설정값", "설정값 슬롯을 적는다"),
        ("expected", "기대 범위", "다음 작기 예측 구간 슬롯을 적는다(예측이며 보장이 아니다)"),
        ("field", "현장 확인 작기", "현장 확인 작기 수와 GC-MS 시료 수 슬롯을 적는다"),
    ],
}
TITLES = {"S14": "확인 재배 결과 보고서", "S15": "생장 가이드 설명문"}
TEST_ONLY_BANNER = "> 농장 제공 불가(완성본 아님, TEST_ONLY): 가상 재배 자료나 예시값으로 만든 문서다."
REPORT_ONLY_BANNER = "> 보고서만 발행한다. 생장 가이드가 아니다."
SELF_AUTHORED_NOTE = "> 연구원이 직접 작성한 문서다."


def sections_for(slot_id: str, mode: str) -> list[tuple[str, str, str]]:
    key = (slot_id, mode)
    if key not in SECTIONS:
        raise ValueError(f"{slot_id}는 {mode} 모드에서 쓰지 않는다")
    return SECTIONS[key]


def required_ids(slot_id: str, mode: str) -> list[str]:
    return [s[0] for s in sections_for(slot_id, mode)]
