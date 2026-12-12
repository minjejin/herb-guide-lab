"""D 단계 에이전트·LLM 조각 시험(설계 docs/decisions/stage_d_design.md 7장, 12.5절, 12.7절 13·14번).

- 에이전트2 검증 `check_round_agent2`: 7.1절 사유 코드 각각, 대조군·현 최적 수정 불가, 반올림하지 않음,
  6.2절 필터와 같은 함수(`slots.point_checker`)로 검사, 채택 집합과 전제가 다르면 미채점.
- 에이전트3 검증 `check_round_judgments`: 판정·합격·비교 불일치, 다른 처리의 효과 ID, ATTRIBUTION_IN_COMBINATION,
  모르는 숫자 ID, 표에 없는 숫자, 인과 표현, 반대 근거 미기재.
- 모의 분기 두 개가 검증을 통과하고, 같은 입력이면 같은 결과를 낸다. 실패하면 "초안 없음"으로 진행한다.
모의 LLM만 쓴다. 성분 ID는 일반 이름(CMP_A)을 쓴다.
"""
import json
import math

import pytest
from pydantic import ValidationError

from herb_ai.domain.round1 import Round1Input
from herb_ai.domain.round_d import (
    ArmRoundResult, RoundArm, RoundComparison, RoundEffect, RoundExpectation, RoundReport,
)
from herb_ai.llm.client import LLMFailure
from herb_ai.llm.grounding import (
    FILTER_REASON, ROUND_AGENT2_CODES, ROUND_JUDGMENT_CODES, check_round_agent2, check_round_judgments,
)
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.llm.prompts import SYSTEM_PROMPTS, prompt_hash
from herb_ai.llm.schemas import (
    RoundAgent2Draft, RoundExpectationOut, RoundJudgmentDraft, RoundModificationOut,
)
from herb_ai.stage_d import slots as S
from herb_ai.stage_d.space import FILTERS, trust_box
from tests.test_stage_d_space import BASE, C2, C3, FORM, R1, _d_input, _space

KEYS = {"CMP_A", "FRESH_WEIGHT", "INTENSITY"}
EC, PPFD = "EC_NUTRIENT_CONC", "LIGHT_INTENSITY"
SPACE = _space(C2, C3)          # EC 1.45~2.5(간격 0.1, 원점 1.6), PPFD 225~375(간격 10, 원점 250)
BOX = trust_box(SPACE, {"ec_ms_cm": [1.6, 2.3], "ppfd_umol_m2_s": [250.0, 325.0]}, 0.1)   # EC ≤ 2.45, PPFD ≤ 350
MEASURED = [{}, {"ec_ms_cm": 2.3}, {"ppfd_umol_m2_s": 325.0}]    # 대조군, C EC 처리, C PPFD 처리
D_INPUT = _d_input()
FACTOR_MAP = Round1Input.model_validate(R1).factor_map


def _arms():
    def sp(**kw):
        return {**BASE, **kw}
    return [RoundArm(arm_id="R2-CTL", role="CONTROL", treatment_id="TRT001", setpoints=sp()),
            RoundArm(arm_id="R2-INC", role="INCUMBENT", treatment_id="TRT002", setpoints=sp(ec_ms_cm=2.3)),
            RoundArm(arm_id="R2-CAN", role="CANDIDATE", treatment_id="TRT004",
                     setpoints=sp(ec_ms_cm=2.3, ppfd_umol_m2_s=300.0)),
            RoundArm(arm_id="R2-CAN2", role="CANDIDATE", treatment_id=None,
                     setpoints=sp(ec_ms_cm=2.4, ppfd_umol_m2_s=340.0))]


def _slots(preds=None):
    return S.slot_table(_arms(), SPACE, BOX, evidence_by_factor={EC: ["B1"], PPFD: []},
                        room_factors=S.room_factor_codes(FACTOR_MAP, FORM), preds=preds)


def _check(measured=MEASURED):
    return S.point_checker(SPACE, BOX, measured, D_INPUT, BASE, FORM, tank_per_shelf=True)


def _mod(arm="R2-CAN", factor=PPFD, value=310.0, unit="umol_m2_s", ev=("B1",), why="근거 묶음 방향을 따른다."):
    return {"arm_id": arm, "factor_code": factor, "value": value, "unit": unit,
            "evidence_ids": None if ev is None else list(ev), "rationale": why}


def _exp(arm="R2-CAN", outcome="FRESH_WEIGHT", direction="UP", pct=10.0, ev=("B1",), premise=(), why="근거 방향."):
    return {"arm_id": arm, "outcome": outcome, "direction": direction, "magnitude_pct": pct,
            "evidence_ids": None if ev is None else list(ev), "rationale": why,
            "for_modifications": None if premise is None else list(premise)}


def _agent2(mods, exps=()):
    return RoundAgent2Draft.model_validate({"modifications": list(mods), "expected": list(exps)})


# ------------------------------------------------------------------ 스키마·프롬프트

def test_round_schemas_require_every_key_allow_null_and_reject_non_finite():
    full = _mod()
    RoundModificationOut.model_validate({k: None for k in full})          # 모든 키 null 허용
    for k in full:                                                          # 키는 모두 필수
        with pytest.raises(ValidationError):
            RoundModificationOut.model_validate({x: v for x, v in full.items() if x != k})
    for bad in (math.nan, math.inf, -math.inf):                             # NaN·무한대는 스키마에서 먼저 막는다
        with pytest.raises(ValidationError):
            RoundModificationOut.model_validate({**full, "value": bad})
        with pytest.raises(ValidationError):
            RoundExpectationOut.model_validate({**_exp(), "magnitude_pct": bad})
    with pytest.raises(ValidationError):
        RoundModificationOut.model_validate({**full, "setpoint_key": "ec_ms_cm"})   # 모르는 키
    rec = {"arm_id": "R2-CAN", "judgment": None, "acceptance_status": None, "comparison": None, "evidence": None,
           "counter_evidence": None, "feedback_to_agent2": None, "statement": None, "cited_numbers": None}
    RoundJudgmentDraft.model_validate({"records": [rec]})
    with pytest.raises(ValidationError):
        RoundJudgmentDraft.model_validate({"records": [{k: v for k, v in rec.items() if k != "comparison"}]})
    with pytest.raises(ValidationError):
        RoundJudgmentDraft.model_validate({"records": [{**rec, "decision": "STOP"}]})


def test_round_prompts_speak_of_nth_round_and_combinations():
    for task in ("propose_round_modification", "draft_round_judgment"):
        text = SYSTEM_PROMPTS[task]
        assert all(w in text for w in ("n차수", "현 최적", "조합")), task
        assert "1차수" not in text and "교차 배치" not in text, task
        assert prompt_hash(task).startswith("sha256:")
    assert "숫자 필드로만" in SYSTEM_PROMPTS["propose_round_modification"]
    assert "반올림해 주지 않고" in SYSTEM_PROMPTS["propose_round_modification"]


# ------------------------------------------------------------------ 12.7 #13 에이전트2 검증

def test_filter_names_map_to_agent2_reason_codes():
    assert set(FILTER_REASON) == set(FILTERS)
    slots = _slots()
    for name in FILTERS:
        _, _, removed = check_round_agent2(_agent2([_mod()]), slots, {"B1"}, KEYS, lambda p, n=name: [n])
        assert removed == [("M0", FILTER_REASON[name])], name
    # 걸린 필터가 여럿이면 첫 필터(6.2절 표 순서)의 사유를 남긴다
    _, _, removed = check_round_agent2(_agent2([_mod()]), slots, {"B1"}, KEYS, lambda p: ["TRUST", "SAFETY"])
    assert removed == [("M0", "OUT_OF_TRUST_REGION")]


def test_agent2_check_reason_codes_each():
    seen: set[str] = set()
    slots = _slots()
    # ---- 수정안 하나씩의 규칙(실제 6.2절 필터와 같은 함수로 검사)
    mods = [
        _mod(factor=EC, value=2.4, unit="mS_per_cm"),                        # M0 통과
        _mod(arm="R2-CTL", factor=EC, value=1.7, unit="mS_per_cm"),          # M1 대조군
        _mod(arm="R2-INC", factor=EC, value=2.2, unit="mS_per_cm"),          # M2 현 최적
        _mod(arm="R2-XYZ"),                                                  # M3
        _mod(factor="TEMPERATURE", value=24.0, unit="C"),                     # M4 방 단위
        _mod(factor="UV_DOSE", value=1.0, unit="kJ"),                         # M5
        _mod(unit="W_m2"),                                                   # M6
        _mod(value=None),                                                    # M7
        _mod(ev=()),                                                         # M8 근거 없음
        _mod(ev=("B999",)),                                                  # M9 허용 밖 근거
        _mod(why="광량을 310으로 올린다."),                                   # M10
        _mod(value=305.0),                                                   # M11 간격 격자 밖
        _mod(value=300.0),                                                   # M12 후보 값 그대로
        _mod(arm="R2-CAN2", value=330.0),                                    # M13 같은 요인 두 번
        _mod(arm="R2-CAN2", value=320.0),                                    # M14
        _mod(arm="R2-CAN2", factor=EC, value=2.3, unit="mS_per_cm"),         # M15 상한 초과(max_mods=1)
    ]
    exps = [
        _exp(),                                                              # X0 통과(전제 없음)
        _exp(pct=12.0, premise=("M0",)),                                     # X1 통과(M0 전제)
        _exp(pct=12.0, premise=("M0",)),                                     # X2 같은 (처리, 결과, 전제)
        _exp(arm="R2-CTL"),                                                  # X3 대조군 자신
        _exp(outcome="AROMA_DISTANCE"),                                      # X4 모형화 결과가 아님
        _exp(direction=None),                                                # X5
        _exp(pct=350.0),                                                     # X6 크기 상한 300 %(예시)
        _exp(ev=()),                                                         # X7
        _exp(ev=("B999",)),                                                  # X8
        _exp(premise=("M1",)),                                               # X9 버린 수정안 전제
        _exp(premise=("M99",)),                                              # X10 없는 수정안
        _exp(arm="R2-INC", premise=("M0",)),                                 # X11 현 최적은 전제 없음만
        _exp(why="생체중이 12 % 늘 것이다."),                                 # X12
        _exp(arm="R2-INC", outcome="INTENSITY", direction="NONE", pct=None, premise=None),   # X13 통과
        _exp(arm="R2-CAN2", premise=("M15",)),                               # X14 상한으로 버린 수정안
        _exp(outcome="CMP_A", why="R2-CAN과 B1 같은 ID 글자는 숫자로 세지 않는다."),   # X15 통과(알려진 ID)
    ]
    kept_m, kept_x, removed = check_round_agent2(_agent2(mods, exps), slots, {"B1"}, KEYS, _check(), max_mods=1)
    got = dict(removed)
    assert got == {
        "M1": "ARM_LOCKED", "M2": "ARM_LOCKED", "M3": "UNKNOWN_ARM", "M4": "ROOM_FACTOR", "M5": "UNKNOWN_FACTOR",
        "M6": "UNIT_MISMATCH", "M7": "MISSING_FIELD", "M8": "UNGROUNDED_SETPOINT", "M9": "UNGROUNDED_SETPOINT",
        "M10": "NUMBER_IN_RATIONALE", "M11": "RESOLUTION", "M12": "NO_CHANGE", "M13": "DUPLICATE_FACTOR_EDIT",
        "M14": "DUPLICATE_FACTOR_EDIT", "M15": "TOO_MANY_MODIFICATIONS",
        "X2": "DUPLICATE_EXPECTATION", "X3": "UNKNOWN_ARM", "X4": "UNKNOWN_OUTCOME", "X5": "MISSING_FIELD",
        "X6": "MAGNITUDE_OUT_OF_BOUNDS", "X7": "EXPECTATION_NO_EVIDENCE", "X8": "UNKNOWN_EVIDENCE",
        "X9": "UNKNOWN_MODIFICATION", "X10": "UNKNOWN_MODIFICATION", "X11": "UNKNOWN_MODIFICATION",
        "X12": "NUMBER_IN_RATIONALE", "X14": "UNKNOWN_MODIFICATION"}
    assert [r for r, _ in removed] == [f"M{i}" for i in range(1, 16)] + [
        f"X{i}" for i in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14)]        # 초안 순서
    assert [m["ref"] for m in kept_m] == ["M0"]
    assert kept_m[0] == {"ref": "M0", "arm_id": "R2-CAN", "factor_code": EC, "setpoint_key": "ec_ms_cm",
                         "value": 2.4, "unit": "mS_per_cm", "evidence_ids": ["B1"],
                         "rationale": "근거 묶음 방향을 따른다."}
    assert [(x["ref"], x["for_modifications"]) for x in kept_x] == [
        ("X0", []), ("X1", ["M0"]), ("X13", []), ("X15", [])]
    seen |= set(got.values())
    # 반올림하지 않는다: 격자 밖 값(305)은 가까운 격자점(300·310)으로 바꿔 남기지 않고 버린다
    assert all(m["value"] != 305.0 for m in kept_m)
    # ---- 6.2절 필터(같은 함수)
    geo = [_mod(value=380.0),                                                # G0 허용 범위 밖(375)
           _mod(value=360.0),                                                # G1 신뢰 영역 밖(350)
           _mod(value=250.0),                                                # G2 측정한 C EC 처리(2.3, 250)와 같다
           _mod(arm="R2-CAN2", value=350.0)]                                 # G3 EC 2.4 ∧ PPFD 350: SE-TIPBURN
    _, _, removed = check_round_agent2(_agent2(geo), slots, {"B1"}, KEYS, _check())
    assert removed == [("M0", "OUT_OF_RANGE"), ("M1", "OUT_OF_TRUST_REGION"), ("M2", "TOO_CLOSE_TO_MEASURED"),
                       ("M3", "SAFETY_RULE")]
    seen |= {c for _, c in removed}
    # 측정 설정이 대조군뿐이면 (2.4, 300)은 대조군에서 정규화 거리 약 0.57 > 0.5(예시)
    one = [_mod(factor=EC, value=2.4, unit="mS_per_cm")]
    _, _, removed = check_round_agent2(_agent2(one), slots, {"B1"}, KEYS, _check(measured=[]))
    assert removed == [("M0", "EXTRAPOLATION_LIMIT")]
    seen |= {c for _, c in removed}
    # ---- NaN·무한대: 스키마가 먼저 막지만, 검증 단계도 다시 막는다(스키마를 거치지 않은 초안)
    raw = RoundAgent2Draft.model_construct(
        modifications=[RoundModificationOut.model_construct(**_mod(value=math.nan))],
        expected=[RoundExpectationOut.model_construct(**_exp(pct=math.inf))])
    _, _, removed = check_round_agent2(raw, slots, {"B1"}, KEYS, _check())
    assert removed == [("M0", "NON_FINITE"), ("X0", "NON_FINITE")]
    seen |= {c for _, c in removed}
    # ---- 예상 방향과 크기 부호가 어긋나면 버린다(D 검수 2026-12-12). NONE은 크기가 없거나 5 % 이하(예시)
    mism = [_exp(direction="UP", pct=-95.0), _exp(outcome="INTENSITY", direction="NONE", pct=250.0),
            _exp(outcome="CMP_A", direction="DOWN", pct=-5.0)]
    _, kept_x, removed = check_round_agent2(_agent2([], mism), slots, {"B1"}, KEYS, _check())
    assert removed == [("X0", "DIRECTION_MAGNITUDE_MISMATCH"), ("X1", "DIRECTION_MAGNITUDE_MISMATCH")]
    assert [x["ref"] for x in kept_x] == ["X2"]
    seen |= {c for _, c in removed}
    assert seen == set(ROUND_AGENT2_CODES)


def test_agent2_cannot_touch_locked_arms_even_with_valid_values():
    slots = _slots()
    for arm in ("R2-CTL", "R2-INC"):
        draft = _agent2([_mod(arm=arm, factor=PPFD, value=260.0)])
        mods, _, removed = check_round_agent2(draft, slots, {"B1"}, KEYS, lambda p: [])
        assert mods == [] and removed == [("M0", "ARM_LOCKED")]
    # 확인 차수의 확인 대상도 잠금이다(역할로 판단, locked 표시가 없어도)
    confirm = {"arms": {"R3-CFM": {"role": "CONFIRM_TARGET", "point": {"ppfd_umol_m2_s": 300.0}}},
               "factors": slots["factors"], "room_factors": []}
    _, _, removed = check_round_agent2(_agent2([_mod(arm="R3-CFM")]), confirm, {"B1"}, KEYS, lambda p: [])
    assert removed == [("M0", "ARM_LOCKED")]


def test_expectation_registration_needs_exact_premise():
    """DESIGN 등록: 전제가 채택 집합과 정확히 같으면 REGISTERED, 다르면 등록만 하고 채점하지 않는다."""
    def e(arm, premise, tid=None):
        return RoundExpectation(expectation_id=f"EXP-A-{arm}-FRESH_WEIGHT{'-' + premise[0] if premise else ''}",
                                treatment_id=tid, arm_id=arm, outcome="FRESH_WEIGHT", direction="UP",
                                magnitude_pct=10.0, evidence_ids=["B1"], for_modifications=list(premise))
    exps = [e("R2-CAN", [], "TRT004"), e("R2-CAN", ["MOD-R2-001"]), e("R2-INC", [], "TRT002"), e("R2-CAN2", [])]
    out = S.register_expectations(exps, {}, (), {"R2-INC": "TRT002", "R2-CAN": "TRT004", "R2-CAN2": "TRT005"})
    assert [x.status for x in out] == ["REGISTERED", "NOT_SCORED_CONDITION_MISMATCH", "REGISTERED", "REGISTERED"]
    assert [x.treatment_id for x in out] == ["TRT004", "TRT004", "TRT002", "TRT005"]
    # 수정안 채택: 채택 수정안을 전제한 예상만 채점한다. 처리 ID는 새 처리로 바뀐다
    out = S.register_expectations(exps, {"R2-CAN": ["MOD-R2-001"]}, (), {"R2-INC": "TRT002", "R2-CAN": "TRT006"})
    assert [x.status for x in out] == ["NOT_SCORED_CONDITION_MISMATCH", "REGISTERED", "REGISTERED",
                                       "NOT_SCORED_CONDITION_MISMATCH"]       # CAN2는 최종 설계에 없다
    assert out[1].treatment_id == "TRT006"
    # 연구원이 직접 값을 바꾼 처리의 예상은 모두 미채점
    out = S.register_expectations([x.model_dump() for x in exps], {}, {"R2-CAN"},
                                  {"R2-INC": "TRT002", "R2-CAN": "TRT007"})
    assert [x.status for x in out][:3] == ["NOT_SCORED_CONDITION_MISMATCH"] * 2 + ["REGISTERED"]
    assert exps[0].status is None                                             # 입력은 바꾸지 않는다


# ------------------------------------------------------------------ 12.7 #14 에이전트3 검증

PY = {
    "R2-INC": {"treatment_id": "TRT002", "judgment": "POSITIVE", "acceptance_status": "BORDERLINE",
               "comparison": "UNDETERMINED", "combination": False, "attribution_ids": ["EFF:C1:FRESH_WEIGHT"],
               "evidence_ids": ["EFF-D:R2:TRT002:FRESH_WEIGHT", "CMP-D:R2:TRT002:TRT001", "CMP-D:R2:TRT004:TRT002",
                                "PRD-R2-TRT002-FRESH_WEIGHT", "B1"]},
    "R2-CAN": {"treatment_id": "TRT004", "judgment": "UNDETERMINED", "acceptance_status": "MEETS",
               "comparison": "BETTER", "combination": True, "attribution_ids": ["EFF:C1:FRESH_WEIGHT"],
               "evidence_ids": ["EFF-D:R2:TRT004:FRESH_WEIGHT", "CMP-D:R2:TRT004:TRT002",
                                "PRD-R2-TRT004-FRESH_WEIGHT", "B1"]},
}
ALLOWED = {i for p in PY.values() for i in p["evidence_ids"]} | {"EFF:C1:FRESH_WEIGHT"}
NUMBERS = {"N:R2:TRT004:dist_hi": 0.607, "N:R2:TRT004:fw_lo": 55.2, "N:R2:TRT002:fw_lo": 50.1}


def _rec(arm="R2-CAN", **kw):
    p = PY.get(arm, PY["R2-CAN"])
    base = {"arm_id": arm, "judgment": p["judgment"], "acceptance_status": p["acceptance_status"],
            "comparison": p["comparison"], "evidence": [], "counter_evidence": [], "feedback_to_agent2": "CHECK_MORE",
            "statement": "Python 값을 옮겼다. 반대 근거 없음.", "cited_numbers": []}
    return {**base, **kw}


def test_judgment_check_reason_codes_each():
    inc_ok = _rec("R2-INC", evidence=["EFF-D:R2:TRT002:FRESH_WEIGHT"], feedback_to_agent2="KEEP",
                  statement="R2-INC 처리의 하한은 50.1 g이다. 반대 근거 없음.", cited_numbers=["N:R2:TRT002:fw_lo"])
    records = [
        _rec("R2-INC"),                                                      # 0 POSITIVE인데 근거 없음
        _rec("R2-INC", evidence=["EFF:C1:FRESH_WEIGHT"]),                    # 1 단일 요인 처리에도 C 효과는 그 처리 것이 아님
        inc_ok,                                                              # 2 통과
        inc_ok,                                                              # 3 같은 처리 두 번째
        _rec("R2-CTL"),                                                      # 4 대조군은 기록 대상이 아님
        _rec(judgment="POSITIVE"),                                           # 5 판정 불일치
        _rec(acceptance_status="BORDERLINE"),                                # 6 합격 불일치
        _rec(comparison="WORSE"),                                            # 7 비교 불일치
        _rec(statement=None),                                                # 8
        _rec(evidence=["EFF:C1:FRESH_WEIGHT"]),                              # 9 조합 처리에 개별 요인 C 효과
        _rec(counter_evidence=["EFF:C1:FRESH_WEIGHT"]),                      # 10 반대 근거로도 같다
        _rec(evidence=["EFF-D:R2:TRT999:FRESH_WEIGHT"]),                     # 11 지어낸 ID
        _rec(evidence=["EFF-D:R2:TRT002:FRESH_WEIGHT"]),                     # 12 다른 처리의 효과 ID
        _rec(statement="Python 값을 옮겼다."),                                # 13 반대 근거 미기재
        _rec(cited_numbers=["N:R2:TRT004:zzz"]),                             # 14
        _rec(statement="향 거리 상한은 0.61이다. 반대 근거 없음.", cited_numbers=["N:R2:TRT004:dist_hi"]),  # 15 반올림 바꿈
        _rec(statement="생체중 하한은 55.2 g이다. 반대 근거 없음."),           # 16 표에 있어도 인용하지 않음
        _rec(statement="생체중 하한은 50.1 g이다. 반대 근거 없음.",
             cited_numbers=["N:R2:TRT002:fw_lo"]),                           # 다른 처리 숫자를 밝히지 않고 인용
        _rec(statement="합격 판정은 FAILS이다. 반대 근거 없음."),             # Python 값(MEETS)과 다른 코드
        _rec(statement="이 처리는 확정 가능하다. 반대 근거 없음."),           # 다음 행동 결정
        _rec(statement="두 요인 조합 때문에 좋아졌다. 반대 근거 없음."),       # 17 인과 표현
        _rec(statement="R2-CAN 처리의 향 거리 상한은 0.607이다(예시 기준). 반대 근거 없음.",
             cited_numbers=["N:R2:TRT004:dist_hi"]),                         # 18 통과
    ]
    kept, removed = check_round_judgments(RoundJudgmentDraft.model_validate({"records": records}), PY, ALLOWED,
                                          NUMBERS)
    assert [c for _, c in removed] == [
        "NO_EVIDENCE", "NOT_OWN_EVIDENCE", "UNKNOWN_OR_DUPLICATE_ARM", "UNKNOWN_OR_DUPLICATE_ARM",
        "JUDGMENT_MISMATCH", "JUDGMENT_MISMATCH", "JUDGMENT_MISMATCH", "MISSING_FIELD",
        "ATTRIBUTION_IN_COMBINATION", "ATTRIBUTION_IN_COMBINATION", "UNKNOWN_ID", "NOT_OWN_EVIDENCE",
        "COUNTER_EVIDENCE_NOT_STATED", "UNKNOWN_NUMBER_ID", "NUMBER_NOT_IN_TABLE", "NUMBER_NOT_IN_TABLE",
        "NOT_OWN_NUMBER", "VERDICT_MISMATCH", "NEXT_ACTION_CLAIM", "CAUSAL_CLAIM"]
    assert {c for _, c in removed} == set(ROUND_JUDGMENT_CODES)
    assert [(k.arm_id, k.cited_numbers) for k in kept] == [("R2-INC", ["N:R2:TRT002:fw_lo"]),
                                                          ("R2-CAN", ["N:R2:TRT004:dist_hi"])]
    # ATTRIBUTION 규칙은 allowed_ids에 C 효과 ID가 없어도 먼저 걸린다(조합 처리)
    _, removed = check_round_judgments(RoundJudgmentDraft.model_validate({"records": [records[9]]}), PY,
                                       ALLOWED - {"EFF:C1:FRESH_WEIGHT"}, NUMBERS)
    assert removed == [("R2-CAN", "ATTRIBUTION_IN_COMBINATION")]


# ------------------------------------------------------------------ 모의 분기와 slots

def test_mock_agent2_branch_passes_validation_deterministically():
    preds = {"R2-CAN": {"FRESH_WEIGHT": {"mean": 0.08}, "INTENSITY": {"mean": -0.002}},
             "R2-INC": {"FRESH_WEIGHT": {"mean": -0.05}}}
    slots = _slots(preds)
    ctx = {"search_space": SPACE, "trust_box": BOX, "safety_rules": D_INPUT.safety_rules,
           "candidates_top": [], "feedback_to_agent2": None, "previous_scoring": []}
    outs = []
    for _ in range(2):
        client = MockLLMClient()
        mods, exps, check, prov = S.agent2_round(ctx, slots, {"B1"}, KEYS, _check(), client, 2, max_mods=3)
        assert client.calls == [("propose_round_modification", "round2:agent2")]
        outs.append(json.dumps([[m.model_dump() for m in mods], [e.model_dump() for e in exps], check],
                               sort_keys=True))
    assert outs[0] == outs[1]                                                 # 같은 입력이면 같은 결과
    assert check["status"] == "VALIDATED" and check["removed"] == [] and check["reason"] is None
    assert check["slot_id"] == "S18" and check["source_key"] == "round2:agent2"
    assert prov.slot_id == "S18" and prov.task == "propose_round_modification" and prov.llm_mode == "MOCK"
    # 근거 ID가 있는 첫 후보 처리(R2-CAN)의 첫 요인(EC)에 간격 한 칸(2.3 → 2.4) 수정안 하나
    assert len(mods) == 1
    m = mods[0]
    assert (m.modification_id, m.arm_id, m.factor_code, m.setpoint_key, m.unit) == (
        "MOD-R2-001", "R2-CAN", EC, "ec_ms_cm", "mS_per_cm")
    assert math.isclose(m.proposed_value - 2.3, 0.1) and m.evidence_ids == ["B1"]
    # 예상: 대조군이 아닌 처리 3개 × 결과 3개 + 수정안 전제 예상 3개
    assert len(exps) == 12 and all(e.status is None and e.source == "AGENT2" for e in exps)
    can_fw = [e for e in exps if e.arm_id == "R2-CAN" and e.outcome == "FRESH_WEIGHT"]
    assert [(e.for_modifications, e.treatment_id, e.direction) for e in can_fw] == [
        ([], "TRT004", "UP"), (["MOD-R2-001"], None, "UP")]
    assert can_fw[0].magnitude_pct == round((math.exp(0.08) - 1) * 100, 1)
    assert can_fw[1].expectation_id == "EXP-A-R2-CAN-FRESH_WEIGHT-M001"
    assert {e.direction for e in exps if e.outcome == "INTENSITY" and e.arm_id == "R2-CAN"} == {"NONE"}
    assert all(not e.for_modifications for e in exps if e.arm_id != "R2-CAN")
    assert len({e.expectation_id for e in exps}) == len(exps)


def test_mock_agent2_steps_down_at_trust_edge():
    slots = _slots()
    slots["arms"]["R2-CAN"]["point"]["ec_ms_cm"] = 2.4          # 한 칸 위(2.5)는 신뢰 영역 상한 2.45 밖
    mods, _, check, _ = S.agent2_round({}, slots, {"B1"}, KEYS, _check(), MockLLMClient(), 2)
    assert [(m.arm_id, m.factor_code, round(m.proposed_value, 10)) for m in mods] == [("R2-CAN", EC, 2.3)]
    assert check["status"] == "VALIDATED"
    # 근거 ID가 있는 요인이 없으면 수정안을 내지 않는다(예상도 근거가 없으면 내지 않는다)
    mods, exps, check, _ = S.agent2_round({}, _slots(), set(), KEYS, _check(), MockLLMClient(), 2)
    assert (mods, exps) == ([], []) and check["reason"] == "EMPTY_DRAFT"


def test_agent2_round_no_draft_paths():
    slots = _slots()

    class Broken:
        mode = "MOCK"

        def structured(self, **kw):
            raise LLMFailure("API_ERROR", "시험")

    mods, exps, check, prov = S.agent2_round({}, slots, {"B1"}, KEYS, _check(), Broken(), 2)
    assert (mods, exps, prov) == ([], [], None)
    assert check["status"] == "NO_DRAFT" and check["reason"] == "H10:API_ERROR"
    # 검증에서 모두 버려지면 초안 없음(결정론 후보 그대로 진행)
    client = MockLLMClient()
    client.register("propose_round_modification", "round2:agent2",
                    {"modifications": [_mod(arm="R2-INC")], "expected": [_exp(ev=())]})
    mods, exps, check, prov = S.agent2_round({}, slots, {"B1"}, KEYS, _check(), client, 2)
    assert (mods, exps) == ([], []) and prov is not None
    assert check["status"] == "NO_DRAFT" and check["reason"] == "ALL_REMOVED"
    assert check["rejected"] == [{"ref": "M0", "arm_id": "R2-INC", "factor_code": PPFD, "value": 310.0,
                                  "unit": "umol_m2_s", "code": "ARM_LOCKED"}]
    client.register("propose_round_modification", "round3:agent2", {"modifications": [], "expected": []})
    *_, check, _ = S.agent2_round({}, slots, {"B1"}, KEYS, _check(), client, 3)
    assert check["status"] == "NO_DRAFT" and check["reason"] == "EMPTY_DRAFT"


def _report():
    def arm(arm_id, tid, role, acc, judgment):
        return ArmRoundResult(arm_id=arm_id, treatment_id=tid, role=role, units_valid=2, shelves=["S1", "S2"],
                              n_gcms=12, n_gcms_planned=12, ls={}, contrast_vs_control={}, plant_level={},
                              aroma_distance=None, fresh_weight=None, intensity_ratio=None, desirability=0.5,
                              acceptance=acc, acceptance_trace=[], effect_judgment=judgment, effect_trace=[])
    effects = [RoundEffect(effect_id="EFF-D:R2:TRT002:FRESH_WEIGHT", treatment_id="TRT002", outcome="FRESH_WEIGHT",
                           lnrr=0.1, ci95=(0.05, 0.2), df=4),
               RoundEffect(effect_id="EFF-D:R2:TRT004:FRESH_WEIGHT", treatment_id="TRT004", outcome="FRESH_WEIGHT",
                           lnrr=0.02, ci95=(-0.05, 0.1), df=4)]
    comps = [RoundComparison(comparison_id="CMP-D:R2:TRT004:TRT002", a_treatment="TRT004", b_treatment="TRT002",
                             prob_a_better=0.95, mean_delta=0.03, result="BETTER", draws=2000),
             RoundComparison(comparison_id="CMP-D:R2:TRT004:TRT001", a_treatment="TRT004", b_treatment="TRT001",
                             prob_a_better=0.99, mean_delta=0.08, result="BETTER", draws=2000),
             RoundComparison(comparison_id="CMP-D:R2:TRT002:TRT001", a_treatment="TRT002", b_treatment="TRT001",
                             prob_a_better=0.7, mean_delta=0.05, result="UNDETERMINED", draws=2000)]
    ledger = [{"prediction_id": "PRD-R2-TRT004-FRESH_WEIGHT", "treatment_id": "TRT004", "grade": "HIT"},
              {"prediction_id": "PRD-R2-TRT002-FRESH_WEIGHT", "treatment_id": "TRT002", "grade": "MISS"}]
    return RoundReport(report_id="RPT-R2-001", round_no=2, design_id="DSN-R2-001", units=[], variance={},
                       arms=[arm("R2-CTL", "TRT001", "CONTROL", "FAILS", None),
                             arm("R2-INC", "TRT002", "INCUMBENT", "BORDERLINE", "POSITIVE"),
                             arm("R2-CAN", "TRT004", "CANDIDATE", "MEETS", None)],
                       effects=effects, comparison=comps, round_outcome="IMPROVED", ledger_scoring=ledger,
                       expectation_scoring=[], interaction_check=None, distance_dominance=None, data_lock_ids=[],
                       ledger_check={"ok": True}, warnings=[], method_trace=[])


def test_judgment_inputs_from_report_object_or_dict():
    report = _report()
    py, allowed = S.judgment_inputs(report, bundle_ids={"B1"}, c_effect_ids={"EFF:C1:FRESH_WEIGHT"},
                                    combination={"TRT004"})
    assert set(py) == {"R2-INC", "R2-CAN"}                                    # 대조군은 기록 대상이 아니다
    assert py["R2-CAN"]["comparison"] == "BETTER" and py["R2-INC"]["comparison"] == "UNDETERMINED"
    assert py["R2-CAN"]["judgment"] == "UNDETERMINED"                         # 효과 판정 없음 → UNDETERMINED
    assert py["R2-CAN"]["combination"] and not py["R2-INC"]["combination"]
    assert py["R2-CAN"]["evidence_ids"] == sorted({
        "EFF-D:R2:TRT004:FRESH_WEIGHT", "CMP-D:R2:TRT004:TRT002", "CMP-D:R2:TRT004:TRT001",
        "PRD-R2-TRT004-FRESH_WEIGHT", "B1"})
    assert "CMP-D:R2:TRT004:TRT002" in py["R2-INC"]["evidence_ids"]           # 비교는 두 처리 모두의 근거
    assert "EFF:C1:FRESH_WEIGHT" in allowed and "EFF-D:R2:TRT002:FRESH_WEIGHT" in allowed
    assert S.judgment_inputs(json.loads(report.model_dump_json()), bundle_ids={"B1"},
                             c_effect_ids={"EFF:C1:FRESH_WEIGHT"}, combination={"TRT004"}) == (py, allowed)


def test_mock_agent3_branch_passes_validation():
    report = _report()
    py, allowed = S.judgment_inputs(report, bundle_ids={"B1"}, c_effect_ids={"EFF:C1:FRESH_WEIGHT"},
                                    combination={"TRT004"})
    # 모의는 그 처리의 숫자 ID 가운데 정렬 첫 번째를 인용한다(음수와 아주 작은 값도 지수 표기 없이 같은 수로 쓴다)
    numbers = {"N:R2:TRT004:a_small": 1e-05, "N:R2:TRT004:fw_lo": 55.2, "N:R2:TRT002:fw_lo": 50.1,
               "N:R2:TRT002:dfw_pct": -3.25, "N:R2:TRT001:fw_lo": 48.0}
    outs = []
    for rep in (report, json.loads(report.model_dump_json())):               # 도메인 객체와 dict 모두
        client = MockLLMClient()
        recs, check, prov = S.agent3_round(rep, allowed, numbers, py, client,
                                           reference={"stop_recommendation": "CONTINUE"})
        assert client.calls == [("draft_round_judgment", "RPT-R2-001")]
        outs.append(json.dumps([[r.model_dump() for r in recs], check], sort_keys=True))
    assert outs[0] == outs[1]
    assert check["status"] == "VALIDATED" and check["removed"] == [] and check["slot_id"] == "S11"
    assert prov.task == "draft_round_judgment" and prov.slot_id == "S11"
    by = {r.arm_id: r for r in recs}
    assert set(by) == {"R2-INC", "R2-CAN"}
    inc, can = by["R2-INC"], by["R2-CAN"]
    assert (inc.treatment_id, inc.judgment, inc.acceptance_status, inc.comparison) == (
        "TRT002", "POSITIVE", "BORDERLINE", "UNDETERMINED")
    assert inc.evidence == ["EFF-D:R2:TRT002:FRESH_WEIGHT"] and inc.feedback_to_agent2 == "KEEP"
    assert (can.judgment, can.acceptance_status, can.comparison, can.evidence) == (
        "UNDETERMINED", "MEETS", "BETTER", [])
    for r in recs:                                                            # 숫자는 인용한 값 그대로
        assert r.cited_numbers and all(i in numbers for i in r.cited_numbers)
    assert "-3.25" in inc.statement and inc.cited_numbers == ["N:R2:TRT002:dfw_pct"]
    assert "0.00001" in can.statement and can.cited_numbers == ["N:R2:TRT004:a_small"]


def test_agent3_round_no_draft_paths():
    report = _report()
    py, allowed = S.judgment_inputs(report, bundle_ids={"B1"}, c_effect_ids=(), combination=())

    class Broken:
        mode = "MOCK"

        def structured(self, **kw):
            raise LLMFailure("TIMEOUT")

    recs, check, prov = S.agent3_round(report, allowed, {}, py, Broken())
    assert (recs, prov) == ([], None) and check["status"] == "NO_DRAFT" and check["reason"] == "H10:TIMEOUT"
    client = MockLLMClient()
    client.register("draft_round_judgment", "RPT-R2-001",
                    {"records": [_rec("R2-CAN", judgment="POSITIVE", evidence=["EFF-D:R2:TRT004:FRESH_WEIGHT"])]})
    recs, check, prov = S.agent3_round(report, allowed, {}, py, client)
    assert recs == [] and check["status"] == "NO_DRAFT" and check["reason"] == "ALL_REMOVED"
    assert check["removed"] == [("R2-CAN", "JUDGMENT_MISMATCH")]


def test_point_checker_is_the_same_filter_function():
    from herb_ai.stage_d.space import point_blocks
    check = _check()
    for p in ({"ec_ms_cm": 2.4, "ppfd_umol_m2_s": 350.0}, {"ec_ms_cm": 2.0, "ppfd_umol_m2_s": 380.0},
              {"ec_ms_cm": 2.4, "ppfd_umol_m2_s": 300.0}):
        assert check(p) == point_blocks(p, SPACE, BOX, MEASURED, D_INPUT, BASE, FORM, tank_per_shelf=True)
    rooms = S.room_factor_codes(FACTOR_MAP, FORM)
    assert "air_temp_day_c" in rooms and "co2_ppm" in rooms
    table = _slots()
    assert table["arms"]["R2-INC"]["locked"] and table["arms"]["R2-CTL"]["locked"]
    assert not table["arms"]["R2-CAN"]["locked"]
    assert table["factors"][EC]["trust"] == list(BOX.bounds["ec_ms_cm"]) and table["factors"][EC]["origin"] == 1.6
