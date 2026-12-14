"""LLM 검증기의 거부 갈래·경계 시험(A·B·C 단계 검증기와 D 단계 경계 셋. 간결화 계획 4.1-4, SP-01b 검증 지적 반영).

LLM 특성 사례(`tests/golden/llm_cases.json`)는 기존 시험이 부른 입력에서만 모은다. 기준 커밋의 기존 시험은
`check_factor_proposals`, `check_agent2`, `check_judgments`, `check_interpretation`, `check_answer`의 거부 갈래 여럿
(UNKNOWN_FACTOR, UNKNOWN_OR_EMPTY_BUNDLE, NUMBER_IN_RATIONALE, UNKNOWN_CONDITION, NO_CHANGE, UNKNOWN_EVIDENCE,
UNKNOWN_OR_DUPLICATE_CONDITION, UNKNOWN_ID, COUNTER_EVIDENCE_NOT_STATED, CAUSAL_CLAIM, NO_LIMITATION,
NUMBER_NOT_NUMERIC, FACTOR_OUT_OF_LIST, ITEM_KEY_MISSING, "OTHER:" 접두어)을 한 번도 부르지 않아, 그 사유 코드
글자를 바꾸거나 갈래를 지워도 아무 시험도 실패하지 않았다. SP-28은 바로 이 검증기들을 문제 함수
(`_factor_problem`, `_c_mod_problem`, `_c_exp_problem`, `_judgment_problem`)로 다시 짜는 조각이다(바이트 동일).

그래서 이 파일은 갈래마다 최소 입력으로 검증 함수를 직접 부르고 사유 코드(와 남긴 항목)를 단언한다. 한 항목이 여러
규칙을 어길 때 어느 코드가 먼저 나오는지(우선순위)와 경계값(범위 양 끝, 비율 0.3, 같은 조건의 둘째 기록)도 함께 둔다.
문장 규칙의 단어 목록(인과 표현, B 판정 코드·표현, D 다음 행동 표현·코드, D 판정 코드)은 단어마다 한 문장씩 둔다.
SP-01b 돌연변이 탐침에서 특성 시험이 잡지 못한 D 단계 경계 셋(NONE 방향 크기 상한 `NONE_MAX_PCT`, 다음 행동 표현
"계속 탐색", 알려진 ID를 긴 것부터 지우는 순서)도 여기서 입력을 둔다. SP-01b 검증 2회차 지적으로 SP-28이 텍스트
규칙 모듈로 옮기는 경계도 둔다: 숫자 대조에서 빼는 ID 토큰 정규식의 갈래마다 한 토큰(B·C `_ID_TOKEN`, D
`_D_ID_TOKEN`), 판정·다음 행동 코드 앞뒤의 글자·밑줄 경계(`_code_in`), D 수정안의 정확히 반 칸(NO_CHANGE의 "미만")과
격자 허용 오차 양쪽(1e-5·1e-7 칸, 정확히 1e-6 칸), 해석문 버린 비율 기본값 바로 위(23개 가운데 7개). 지금 동작을
그대로 적은 것이다(옳고 그름의 판단이 아니다. 고칠 점은 결함 단계 LLM-15에서 다룬다).

모듈 전역 `HARVEST_PIN = True`: 특성 사례 수집기(`tests/golden/harvest_llm.py`)는 이 파일의 시험이 부른 입력을 모두
사례 파일에 담는다(출력 모양이 이미 있는 입력도 늘 담는다. 예: "OTHER:" 접두어의 유효 답, 우선순위 입력). 그래서 이
갈래는 이 파일과 특성 재생 시험 둘이 지킨다. 실제 Claude API는 부르지 않는다. 검증 함수는 모듈 속성(`G.check_…`)으로
부른다(수집기가 감싼 함수를 거치게).
"""
from herb_ai.knowledge.catalogs import load_catalog
from herb_ai.llm import grounding as G
from herb_ai.llm.schemas import (
    Agent2Draft, AnswerOut, FactorProposalDraft, InterpretationDraft, JudgmentDraft, RoundAgent2Draft,
    RoundJudgmentDraft, complete_draft,
)

HARVEST_PIN = True      # 수집기가 이 파일의 입력을 늘 사례로 담는다(위 docstring)

# 문장 규칙의 단어 목록(기준 제품 코드의 값과 순서를 그대로 적는다. 목록의 이름·위치가 바뀌어도(SP-28 텍스트 규칙
# 모듈) 이 시험은 고치지 않는다. 내용이 바뀌면 실패한다)
CAUSAL_WORDS = ("때문", "유발", "증가시킨", "감소시킨", "효과가 있")
NEXT_ACTION_WORDS = ("확정 가능", "확정해야", "확정한다", "확정하자", "확정할 수", "확정으로", "중단해야", "중단한다",
                     "중단하자", "목표 조정", "계속 탐색")
NEXT_ACTION_CODES = ("FINALIZE", "CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET")
VERDICT_CODES = ("MEETS", "BORDERLINE", "FAILS", "HELD", "BETTER", "WORSE", "UNDETERMINED", "POSITIVE", "NEGATIVE")
B_VERDICT_LABELS = {"REACHABLE": "가능", "PARTIAL": "부분", "DIFFICULT": "어려움", "INSUFFICIENT_EVIDENCE": "근거 부족",
                    "NOT_ASSESSED": "판정 안 함"}

CAT = load_catalog("basil-screening-2.2")
PAGES = ["Plants were grown at 22 °C under the lamps.", "Table 2. Linalool 0.80 ± 0.04 mg/g"]
QUOTE = "Plants were grown at 22 °C under the lamps."


def _codes(removed) -> list:
    return [list(r) for r in removed]


# ---------------------------------------------------------------- 요인 후보(C 단계, 에이전트1)

FACTORS = {"LIGHT_INTENSITY", "UV"}
BUNDLES = {"BND-A", "BND-B"}


def _proposals(*items) -> FactorProposalDraft:
    return FactorProposalDraft.model_validate({"proposals": [
        {"factor_code": f, "direction": "INCREASE", "bundle_ids": b, "rationale": r} for f, b, r in items]})


def test_factor_proposals_reject_branches():
    cases = [
        (("UNKNOWN_X", ["BND-A"], "광질 묶음 근거"), "UNKNOWN_FACTOR"),
        (("UV", [], "광질 묶음 근거"), "UNKNOWN_OR_EMPTY_BUNDLE"),
        (("UV", ["BND-A", "BND-Z"], "광질 묶음 근거"), "UNKNOWN_OR_EMPTY_BUNDLE"),
        (("UV", ["BND-A"], "광량을 2배로 높인 묶음"), "NUMBER_IN_RATIONALE"),
        # 요인 후보 근거 문장은 ID를 빼지 않고 숫자를 센다(날것): "CO2"의 2도 숫자다
        (("UV", ["BND-A"], "CO2 묶음과 함께 본 근거"), "NUMBER_IN_RATIONALE"),
    ]
    for item, code in cases:
        kept, removed = G.check_factor_proposals(_proposals(item), FACTORS, BUNDLES)
        assert kept == [] and _codes(removed) == [[0, code]], (item, removed)


def test_factor_proposals_priority_and_index():
    # 한 항목이 여러 규칙을 어기면 앞 규칙의 코드 하나만 남는다(요인 → 묶음 → 숫자)
    kept, removed = G.check_factor_proposals(_proposals(
        ("LIGHT_INTENSITY", ["BND-A"], "광량 묶음 근거"),
        ("UNKNOWN_X", [], "광량 2배"),
        ("UV", ["BND-Z"], "광량 2배"),
        ("UV", ["BND-B"], "자외선 묶음 근거")), FACTORS, BUNDLES)
    assert [p.factor_code for p in kept] == ["LIGHT_INTENSITY", "UV"]
    assert _codes(removed) == [[1, "UNKNOWN_FACTOR"], [2, "UNKNOWN_OR_EMPTY_BUNDLE"]]


# ---------------------------------------------------------------- 처리 조건 수정안(C 단계, 에이전트2)

CONDS = {"C1": {"unit": "ratio", "lo": 0.0, "hi": 0.3, "treatment_value": 0.12},
         "C2": {"unit": "umol", "lo": 100.0, "hi": 300.0, "treatment_value": 400.0}}
ALLOWED = {"B1", "B2"}
OUTCOMES = {"linalool", "FRESH_WEIGHT"}


def _mod(cond, value, unit="ratio", ev=("B1",)) -> dict:
    return {"condition_id": cond, "value": value, "unit": unit, "evidence_ids": list(ev), "rationale": "근거 묶음"}


def _exp(cond, outcome="linalool", ev=("B1",)) -> dict:
    return {"condition_id": cond, "outcome": outcome, "direction": "UP", "magnitude_pct": None,
            "evidence_ids": list(ev), "rationale": "근거 묶음"}


def _agent2(mods=(), exps=()):
    return G.check_agent2(Agent2Draft.model_validate({"modifications": list(mods), "expected": list(exps)}),
                          CONDS, ALLOWED, OUTCOMES)


def test_agent2_modification_reject_branches():
    for mod, code in [(_mod("C9", 0.2), "UNKNOWN_CONDITION"),
                      (_mod("C1", 0.12), "NO_CHANGE"),
                      (_mod("C1", 0.2, ev=("B1", "B9")), "UNGROUNDED_SETPOINT")]:
        mods, exps, removed = _agent2(mods=[mod])
        assert mods == [] and exps == [] and _codes(removed) == [["M0", code]], (mod, removed)


def test_agent2_expectation_reject_branches():
    for exp, code in [(_exp("C9"), "UNKNOWN_CONDITION"),
                      (_exp("C1", ev=("B1", "B9")), "UNKNOWN_EVIDENCE")]:
        mods, exps, removed = _agent2(exps=[exp])
        assert mods == [] and exps == [] and _codes(removed) == [["X0", code]], (exp, removed)


def test_agent2_bounds_and_empty_expectation_evidence():
    # 범위 양 끝은 받는다. C 예상 결과는 근거가 비어 있어도 받는다(D와 다르다)
    mods, exps, removed = _agent2(mods=[_mod("C1", 0.0), _mod("C1", 0.3)], exps=[_exp("C1", ev=())])
    assert [m.value for m in mods] == [0.0, 0.3] and len(exps) == 1 and removed == []


def test_agent2_priority():
    # 수정안: 조건 → 단위 → 근거 → 범위 → 그대로. 예상 결과: 조건 → 결과 → 근거
    mods, exps, removed = _agent2(
        mods=[_mod("C9", 0.12, unit="umol", ev=()),          # 모르는 조건 + 단위 + 근거 없음
              _mod("C1", 0.12, unit="umol", ev=()),          # 단위 + 근거 없음 + 그대로
              _mod("C1", 0.5, ev=()),                        # 근거 없음 + 범위 밖
              _mod("C2", 400.0, unit="umol")],               # 범위 밖이고 지금 처리값과 같음
        exps=[_exp("C9", outcome="zzz", ev=("B9",)),          # 모르는 조건 + 결과 + 근거
              _exp("C1", outcome="zzz", ev=("B9",))])         # 모르는 결과 + 근거
    assert mods == [] and exps == []
    assert _codes(removed) == [["M0", "UNKNOWN_CONDITION"], ["M1", "UNIT_MISMATCH"], ["M2", "UNGROUNDED_SETPOINT"],
                               ["M3", "OUT_OF_RANGE_SETPOINT"], ["X0", "UNKNOWN_CONDITION"],
                               ["X1", "UNKNOWN_OUTCOME"]]


# ---------------------------------------------------------------- 판정 기록(C 단계, 에이전트3)

PY_JUDGMENT = {"C1": "POSITIVE", "C2": "UNDETERMINED"}
J_ALLOWED = {"EFF:C1:linalool", "EFF:C2:linalool"}
NUMBERS = {"N:x": 11.9}


def _rec(cond="C1", judgment="POSITIVE", ev=("EFF:C1:linalool",), counter=(), statement="반대 근거 없음.",
         cited=()) -> dict:
    return {"condition_id": cond, "judgment": judgment, "evidence": list(ev), "counter_evidence": list(counter),
            "feedback_to_agent2": "KEEP", "statement": statement, "cited_numbers": list(cited)}


def _judge(*records):
    return G.check_judgments(JudgmentDraft.model_validate({"records": list(records)}), PY_JUDGMENT, J_ALLOWED,
                             NUMBERS)


def test_judgment_reject_branches():
    for rec, code in [(_rec(cond="C9"), "UNKNOWN_OR_DUPLICATE_CONDITION"),
                      (_rec(ev=("EFF:C9:linalool",)), "UNKNOWN_ID"),
                      (_rec(counter=("EFF:C9:linalool",)), "UNKNOWN_ID"),
                      (_rec(statement="효과가 있었다."), "COUNTER_EVIDENCE_NOT_STATED"),
                      (_rec(statement="광량 때문에 늘었다. 반대 근거 없음."), "CAUSAL_CLAIM")]:
        kept, removed = _judge(rec)
        assert kept == [] and _codes(removed) == [[rec["condition_id"], code]], (rec, removed)


def test_judgment_duplicate_only_after_kept():
    # 같은 조건의 둘째 기록은 첫 기록을 남겼을 때만 중복이다
    kept, removed = _judge(_rec(), _rec())
    assert len(kept) == 1 and _codes(removed) == [["C1", "UNKNOWN_OR_DUPLICATE_CONDITION"]]
    kept, removed = _judge(_rec(judgment="NEGATIVE"), _rec())
    assert len(kept) == 1 and _codes(removed) == [["C1", "JUDGMENT_MISMATCH"]]


def test_judgment_passes_and_priority():
    # 반대 근거가 있으면 "없음"을 쓰지 않아도 된다. UNDETERMINED는 근거가 없어도 된다.
    # B·C 판정 문장은 글자 바로 뒤 숫자 토큰(EC2.4, C1)을 ID로 보고 빼고 대조한다
    kept, removed = _judge(_rec(counter=("EFF:C1:linalool",), statement="EC2.4 조건 C1의 효과가 11.9였다.",
                                cited=("N:x",)),
                           _rec(cond="C2", judgment="UNDETERMINED", ev=()))
    assert [r.condition_id for r in kept] == ["C1", "C2"] and removed == []
    # 조건 → 판정 → ID → 근거 → 반대 근거 → 숫자 ID → 숫자 → 인과
    kept, removed = _judge(_rec(cond="C9", judgment="NEGATIVE"),
                           _rec(judgment="NEGATIVE", ev=("EFF:C9:linalool",)),
                           _rec(ev=("EFF:C9:linalool",), statement="때문"),
                           _rec(ev=(), statement="때문"),
                           _rec(statement="11.9 때문", cited=("N:zz",)),
                           _rec(statement="12.5 때문. 반대 근거 없음.", cited=("N:zz",)),
                           _rec(statement="12.5 때문. 반대 근거 없음.", cited=("N:x",)))
    assert kept == []
    assert _codes(removed) == [["C9", "UNKNOWN_OR_DUPLICATE_CONDITION"], ["C1", "JUDGMENT_MISMATCH"],
                               ["C1", "UNKNOWN_ID"], ["C1", "NO_EVIDENCE"], ["C1", "COUNTER_EVIDENCE_NOT_STATED"],
                               ["C1", "UNKNOWN_NUMBER_ID"], ["C1", "NUMBER_NOT_IN_TABLE"]]


# ---------------------------------------------------------------- 해석문(B 단계, 에이전트3)

def _interp(sentences, limitations):
    def sent(prefix, items):
        return [{"sentence_id": f"{prefix}{i}", "text": t, "cited_ids": list(c)} for i, (t, c) in enumerate(items)]
    return InterpretationDraft.model_validate({"sentences": sent("S", sentences),
                                               "limitations": sent("L", limitations)})


OK_SENT = ("측정값은 표와 같다.", ())
OK_LIMIT = ("표본이 적다.", ())


def test_interpretation_no_limitation():
    # 한계 문장이 없거나 모두 버려지면 NO_LIMITATION이다(버린 비율보다 먼저 본다). 문장이 하나도 없어도 같다
    for sentences, limitations in [([OK_SENT], []),
                                   ([OK_SENT] * 4, [("광량 때문이다.", ())]),
                                   ([("광량 때문이다.", ())] * 3, []),
                                   ([], [])]:
        out = G.check_interpretation(_interp(sentences, limitations), {"N:a": 1.0}, "PARTIAL")
        assert (out["passed"], out["reason"]) == (False, "NO_LIMITATION"), (sentences, limitations, out)


def test_interpretation_share_boundary_and_verdict_forms():
    # 버린 비율이 정확히 0.3이면 통과한다. 비율 상한은 인자로 바꿀 수 있다
    bad = ("광량 때문이다.", ())
    out = G.check_interpretation(_interp([OK_SENT] * 6 + [bad] * 3, [OK_LIMIT]), {}, "PARTIAL")
    assert (out["passed"], out["reason"], len(out["removed"])) == (True, None, 3)
    out = G.check_interpretation(_interp([OK_SENT] * 5 + [bad] * 4, [OK_LIMIT]), {}, "PARTIAL")
    assert (out["passed"], out["reason"]) == (False, "TOO_MANY_REMOVED")
    out = G.check_interpretation(_interp([OK_SENT] * 5 + [bad] * 4, [OK_LIMIT]), {}, "PARTIAL", 0.5)
    assert (out["passed"], out["reason"]) == (True, None)
    # 판정 표현: 다른 판정 코드, "판정은 <표현>", 따옴표 표현. 자기 판정 표현과 판정표 밖 판정 코드는 그대로 둔다
    out = G.check_interpretation(_interp([("판정은 REACHABLE이다.", ()), ("판정은 가능이다.", ()),
                                          ("'어려움'으로 본다.", ()), ("판정은 부분이다.", ())], [OK_LIMIT]),
                                 {}, "PARTIAL", 1.0)
    assert out["removed"] == [(f"S{i}", "VERDICT_MISMATCH") for i in range(3)] and out["kept"] == ["S3", "L0"]
    out = G.check_interpretation(_interp([("판정은 가능이다.", ())], [OK_LIMIT]), {}, "CUSTOM_VERDICT", 1.0)
    assert out["removed"] == [("S0", "VERDICT_MISMATCH")]
    out = G.check_interpretation(_interp([("CUSTOM_VERDICT 판정이다.", ())], [OK_LIMIT]), {}, "CUSTOM_VERDICT")
    assert out["kept"] == ["S0", "L0"] and out["passed"] is True
    # 인용 ID가 여럿 없으면 쉼표로 잇는다
    out = G.check_interpretation(_interp([("값이다.", ("N:a", "N:b"))], [OK_LIMIT]), {}, "PARTIAL", 1.0)
    assert out["removed"] == [("S0", "UNKNOWN_ID:N:a,N:b")]


def test_interpretation_verdict_codes_and_labels_each():
    # B 판정 코드·표현 목록의 값마다 문장을 둔다(코드 하나, "판정은 <표현>"과 따옴표 표현 둘). 자기 판정 PARTIAL에서
    # 다른 코드 넷·표현 넷을, 자기 판정 REACHABLE에서 PARTIAL·"부분"을 버린다. 자기 코드·표현 문장은 남긴다
    def sentences(code_list, label_list):
        return ([(f"{c} 판정이다.", ()) for c in code_list] + [(f"판정은 {lab}이다.", ()) for lab in label_list]
                + [(f"'{lab}'로 본다.", ()) for lab in label_list])

    for own in ("PARTIAL", "REACHABLE"):
        others = [c for c in B_VERDICT_LABELS if c != own] if own == "PARTIAL" else ["PARTIAL"]
        bad = sentences(others, [B_VERDICT_LABELS[c] for c in others])
        good = sentences([own], [B_VERDICT_LABELS[own]])
        out = G.check_interpretation(_interp(bad + good, [OK_LIMIT]), {}, own, 1.0)
        assert out["removed"] == [(f"S{i}", "VERDICT_MISMATCH") for i in range(len(bad))], (own, out)
        assert out["kept"] == [f"S{i}" for i in range(len(bad), len(bad) + len(good))] + ["L0"]


def test_interpretation_default_share_just_above():
    # 비율 상한 기본값(0.3, 예시값) 바로 위: 23개 가운데 7개(0.304)를 버리면 실패한다(기본값을 0.31로 바꾸면 달라진다)
    bad = ("광량 때문이다.", ())
    out = G.check_interpretation(_interp([OK_SENT] * 15 + [bad] * 7, [OK_LIMIT]), {}, "PARTIAL")
    assert (out["passed"], out["reason"], len(out["removed"])) == (False, "TOO_MANY_REMOVED", 7)


# ------------------------------------------------------------ B·C 문장의 ID 토큰(`_ID_TOKEN`, SP-28 strip_ids_legacy)
# 탐침 문장은 끝에 인과 표현을 붙여 지금은 CAUSAL_CLAIM으로 버려진다. ID 토큰을 숫자로 세게 바뀌면 앞 규칙
# NUMBER_NOT_IN_TABLE로 바뀐다. 갈래마다 한 문장: 글자+구분자(-, _)+숫자, 글자+숫자+꼬리, "숫자차", "숫자번".
# 대조 문장("2배", 띄어 쓴 "2 차")은 지금도 숫자로 센다(D의 `_D_ID_TOKEN`과 다른 점)

BC_ID_SHAPES = ("BND-0001", "BND_0001", "EC2.4", "PPFD350", "3차", "3번")
BC_NUMBERS = ("2배", "2 차")


def test_b_c_id_tokens_are_not_numbers():
    words = BC_ID_SHAPES + BC_NUMBERS
    expect = ["CAUSAL_CLAIM"] * len(BC_ID_SHAPES) + ["NUMBER_NOT_IN_TABLE"] * len(BC_NUMBERS)
    out = G.check_interpretation(_interp([(f"{w} 조건 때문이다.", ()) for w in words], [OK_LIMIT]), {}, "PARTIAL",
                                 1.0)
    assert out["removed"] == [(f"S{i}", code) for i, code in enumerate(expect)] and out["kept"] == ["L0"]
    kept, removed = _judge(*[_rec(statement=f"{w} 조건 반대 근거 없음. 광량 때문") for w in words])
    assert kept == [] and _codes(removed) == [["C1", code] for code in expect]


# ---------------------------------------------------------------- 문헌 답(A 단계, 에이전트1)

def _question(pred):
    """조건에 맞는 첫 질문(카탈로그 데이터에서 고른다)."""
    return next(q for q in CAT.questions if pred(q))


Q_NUMERIC = _question(lambda q: q.numeric and not q.multi_item and q.kind == "VALUE" and "EXTRACT" in q.phases)
Q_FACTOR = _question(lambda q: q.multi_item and "factor" in q.item_keys and q.numeric and "EXTRACT" in q.phases)
Q_ALL_KEYS = _question(lambda q: q.multi_item and "basis" in q.item_keys and len(q.item_keys) >= 4)
Q_TERMS = _question(lambda q: q.kind == "LIST" and q.term_list not in (None, "compounds"))


def _answer(q, phase="EXTRACT", **kw):
    out = AnswerOut.model_validate(complete_draft({"answers": [{"question_id": q.id, **kw}]})["answers"][0])
    return G.check_answer(out, experiment_id="x#E1", phase=phase, catalog=CAT, pages=PAGES)


def _item(q, **kw) -> dict:
    """그 질문의 항목 키를 모두 채운 항목(basis는 아래 값). kw로 값을 바꾸거나 None으로 뺀다."""
    base = {"factor": "UV", "level": "high", "outcome": "linalool", "role": "TREATMENT", "basis": "FW",
            "param": "p"}
    return {**{k: base[k] for k in q.item_keys}, **kw}


def test_answer_number_not_numeric():
    for value in ("22", None):
        a = _answer(Q_NUMERIC, value=value, quote=QUOTE, location="p.1")
        assert (a.valid, a.invalid_reason) == (False, "NUMBER_NOT_NUMERIC"), value
    a = _answer(Q_NUMERIC, value=22, quote=QUOTE, location="p.1")
    assert a.valid and a.invalid_reason is None


def test_answer_item_keys_and_factor_list():
    a = _answer(Q_FACTOR, value=22, quote=QUOTE, item=_item(Q_FACTOR, factor="WIND_SPEED"))
    assert (a.valid, a.invalid_reason) == (False, "FACTOR_OUT_OF_LIST")
    a = _answer(Q_FACTOR, value=22, quote=QUOTE, item=_item(Q_FACTOR, factor="OTHER:바람"))
    assert a.valid, a.invalid_reason
    # 빠진 항목 키는 질문의 키 순서로 쉼표로 잇는다. basis는 빠져도 된다
    missing = [k for k in Q_ALL_KEYS.item_keys if k not in ("factor", "basis")]
    a = _answer(Q_ALL_KEYS, value=22, quote=QUOTE, item=_item(Q_ALL_KEYS, **{k: None for k in missing}, basis=None))
    assert (a.valid, a.invalid_reason) == (False, "ITEM_KEY_MISSING:" + ",".join(missing))
    a = _answer(Q_ALL_KEYS, value=22, quote=QUOTE, item=_item(Q_ALL_KEYS, basis=None))
    assert a.valid, a.invalid_reason
    # 항목 키 검사가 요인 목록 검사보다 먼저다
    a = _answer(Q_ALL_KEYS, value=22, quote=QUOTE, item=_item(Q_ALL_KEYS, factor="WIND_SPEED", level=None))
    assert a.invalid_reason == "ITEM_KEY_MISSING:level"


def test_answer_term_list_other_prefix():
    phase = Q_TERMS.phases[0]
    term = CAT.terms[Q_TERMS.term_list][0]
    for answer, reason in [(term, None), ("OTHER:바람", None), ("WIND_SPEED", "TERM_OUT_OF_LIST"),
                           ("", "TERM_OUT_OF_LIST"), (None, "TERM_OUT_OF_LIST")]:
        a = _answer(Q_TERMS, phase=phase, answer=answer, quote=QUOTE, location="p.1")
        assert (a.valid, a.invalid_reason) == (reason is None, reason), answer


# ---------------------------------------------------------------- 단어 목록(문장 규칙)

def test_causal_words_each_rejected():
    # 인과 표현 목록의 단어마다 버린다(목록에서 단어 하나를 빼면 이 시험과 특성 사례가 달라진다)
    words = list(CAUSAL_WORDS)
    out = G.check_interpretation(_interp([(f"광량 {w} 늘었다.", ()) for w in words], [OK_LIMIT]), {}, "PARTIAL", 1.0)
    assert out["removed"] == [(f"S{i}", "CAUSAL_CLAIM") for i in range(len(words))]
    kept, removed = _judge(*[_rec(statement=f"광량 {w} 늘었다. 반대 근거 없음.") for w in words])
    assert kept == [] and _codes(removed) == [["C1", "CAUSAL_CLAIM"]] * len(words)


# ---------------------------------------------------------------- D 단계 경계(SP-01b 돌연변이 c3·c7·c11)

D_ARM = "R2-CAN1"
D_SLOTS = {"arms": {D_ARM: {"role": "CANDIDATE", "locked": False, "treatment_id": "TRT001",
                            "point": {"ppfd": 200.0}}},
           "factors": {"LIGHT_INTENSITY": {"setpoint_key": "ppfd", "unit": "umol", "step": 10.0, "origin": 200.0,
                                           "evidence_ids": ["B1", "B12"]}},
           "room_factors": []}


def _no_filter(point: dict) -> list:
    return []


def _round_agent2(mods=(), exps=()):
    draft = RoundAgent2Draft.model_validate({"modifications": list(mods), "expected": list(exps)})
    return G.check_round_agent2(draft, D_SLOTS, {"B1", "B12"}, {"linalool"}, _no_filter)


def _round_exp(direction, magnitude, premise=()) -> dict:
    return {"arm_id": D_ARM, "outcome": "linalool", "direction": direction, "magnitude_pct": magnitude,
            "evidence_ids": ["B1"], "rationale": "근거 묶음", "for_modifications": list(premise)}


def test_round_agent2_none_direction_bound_and_known_id_order():
    # NONE 방향 예상은 |크기| ≤ NONE_MAX_PCT(5%, 예시값)만 받는다(경계 5.0과 -5.0은 받고 5.5는 버린다).
    # 근거 문장의 숫자 검사는 알려진 ID를 긴 것부터 지운다: "B12"를 "B1"보다 먼저 지워 "2"가 남지 않는다
    mod = {"arm_id": D_ARM, "factor_code": "LIGHT_INTENSITY", "value": 250.0, "unit": "umol",
           "evidence_ids": ["B12"], "rationale": "B12 묶음 근거"}
    mods, exps, removed = _round_agent2(mods=[mod], exps=[_round_exp("NONE", 5.0), _round_exp("NONE", 5.5),
                                                         _round_exp("NONE", -5.0, premise=["M0"])])
    assert [m["ref"] for m in mods] == ["M0"] and [e["ref"] for e in exps] == ["X0", "X2"]
    assert _codes(removed) == [["X1", "DIRECTION_MAGNITUDE_MISMATCH"]]


D_PY = {D_ARM: {"treatment_id": "TRT001", "judgment": "POSITIVE", "acceptance_status": "MEETS",
                "comparison": "BETTER", "evidence_ids": ["EFF-D:R2:TRT001:linalool"], "combination": False,
                "attribution_ids": []}}


def _round_rec(statement: str) -> dict:
    return {"arm_id": D_ARM, "judgment": "POSITIVE", "acceptance_status": "MEETS", "comparison": "BETTER",
            "evidence": ["EFF-D:R2:TRT001:linalool"], "counter_evidence": [], "feedback_to_agent2": "KEEP",
            "statement": statement, "cited_numbers": []}


def test_round_judgment_word_lists_each_rejected():
    # 다음 행동 표현·코드, 다른 판정 코드, 인과 표현마다 버린다(목록에서 하나를 빼면 달라진다)
    own = {"POSITIVE", "MEETS", "BETTER"}
    cases = [(w, "NEXT_ACTION_CLAIM") for w in NEXT_ACTION_WORDS] + \
        [(c, "NEXT_ACTION_CLAIM") for c in NEXT_ACTION_CODES] + \
        [(c, "VERDICT_MISMATCH") for c in VERDICT_CODES if c not in own] + \
        [(w, "CAUSAL_CLAIM") for w in CAUSAL_WORDS]
    draft = RoundJudgmentDraft.model_validate({"records": [_round_rec(f"처리 {w} 반대 근거 없음.") for w, _ in cases]
                                               + [_round_rec("POSITIVE MEETS BETTER 반대 근거 없음.")]})
    kept, removed = G.check_round_judgments(draft, D_PY, {"EFF-D:R2:TRT001:linalool"}, {})
    assert _codes(removed) == [[D_ARM, code] for _, code in cases] and len(kept) == 1


# ------------------------------------------------------------ D 문장의 ID 모양(`_D_ID_TOKEN`, SP-28 strip_known_ids)
# 알려진 ID 모양의 갈래마다 한 토큰(접두어 11개, TRT, 처리 역할 4개(CAN 뒤 숫자 유무), C·M·X 순번,
# "숫자 차수·차·번·작기"와 숫자 뒤 공백). 근거 문장(수정안·예상)과 판정 문장 세 곳에 같은 토큰을 둔다. 지금은
# 숫자로 세지 않으므로 탐침 항목은 뒤 규칙의 코드(수정안 SAFETY_RULE, 예상 DUPLICATE_EXPECTATION, 판정
# CAUSAL_CLAIM)로 버려진다. 대조 토큰("2배", 글자에 붙은 숫자 "EC2.4", 앞에 글자가 붙은 "xC3")은 숫자로 센다

D_ID_SHAPES = ("EFF-D:R2:TRT009:linalool", "CMP-D:R2:x", "EFF:R2:x", "PRD:R2:x", "MOD:R2:x", "RES:R2:x", "EXP:R2:x",
               "DSN:R2:x", "RPT:R2:x", "NXT:R2:x", "N:R2:TRT009:linalool", "TRT009", "R2-CTL", "R2-INC", "R2-CAN",
               "R2-CAN3", "R2-CFM", "C3", "M0", "X1", "2차수", "2 차수", "2차", "2번", "2작기")
D_NUMBERS = ("2배", "EC2.4", "xC3")
D_GRID_SLOTS = {"arms": {"R2-CAN1": {"role": "CANDIDATE", "locked": False, "treatment_id": "TRT001",
                                     "point": {"ppfd": 205.0, "uv": 5.0}},
                         "R2-CAN2": {"role": "CANDIDATE", "locked": False, "treatment_id": "TRT002",
                                     "point": {"ppfd": 207.0, "uv": 5.0}}},
                "factors": {"LIGHT_INTENSITY": {"setpoint_key": "ppfd", "unit": "umol", "step": 10.0, "origin": 200.0,
                                                "evidence_ids": ["B1"]},
                            "UV": {"setpoint_key": "uv", "unit": "kJ", "step": 1.0, "origin": 0.0,
                                   "evidence_ids": ["B1"]}},
                "room_factors": []}


def _always_safety(point: dict) -> list:
    return ["SAFETY"]


def test_round_agent2_grid_half_step_and_id_shapes():
    # 격자 허용 오차(1e-6 칸, 예시값): 1e-5 칸 어긋나면 RESOLUTION, 1e-7 칸은 격자 위로 본다. 어긋남이 허용 오차와
    # 정확히 같으면(UV 0 + 1e-6, 간격 1) 격자 위로 본다("초과"일 때만 RESOLUTION).
    # 변화 없음(NO_CHANGE)은 지금 값과 차이가 간격의 절반 "미만"일 때다: 정확히 반 칸(205 → 210, 205 → 200)은
    # 변화로 보고 필터(여기서는 늘 SAFETY)까지 간다. 207 → 210(0.3칸)은 NO_CHANGE다
    def mod(value, rationale="근거 묶음", arm="R2-CAN1", factor="LIGHT_INTENSITY", unit="umol"):
        return {"arm_id": arm, "factor_code": factor, "value": value, "unit": unit, "evidence_ids": ["B1"],
                "rationale": rationale}

    def exp(rationale):
        return {"arm_id": "R2-CAN1", "outcome": "linalool", "direction": "UP", "magnitude_pct": 10.0,
                "evidence_ids": ["B1"], "rationale": rationale, "for_modifications": []}

    words = D_ID_SHAPES + D_NUMBERS
    draft = RoundAgent2Draft.model_validate({
        "modifications": [mod(210.0), mod(200.0), mod(210.0001), mod(210.000001), mod(210.0, arm="R2-CAN2"),
                          mod(1e-6, factor="UV", unit="kJ")]
        + [mod(220.0, f"{w} 근거") for w in words],
        "expected": [exp("근거 묶음")] + [exp(f"{w} 근거") for w in words]})
    mods, exps, removed = G.check_round_agent2(draft, D_GRID_SLOTS, {"B1"}, {"linalool"}, _always_safety)
    rationale = ["SAFETY_RULE"] * len(D_ID_SHAPES) + ["NUMBER_IN_RATIONALE"] * len(D_NUMBERS)
    expect_mods = ["SAFETY_RULE", "SAFETY_RULE", "RESOLUTION", "SAFETY_RULE", "NO_CHANGE", "SAFETY_RULE"] + rationale
    expect_exps = ["DUPLICATE_EXPECTATION"] * len(D_ID_SHAPES) + ["NUMBER_IN_RATIONALE"] * len(D_NUMBERS)
    assert mods == [] and [e["ref"] for e in exps] == ["X0"]
    assert _codes(removed) == ([[f"M{i}", c] for i, c in enumerate(expect_mods)]
                               + [[f"X{i + 1}", c] for i, c in enumerate(expect_exps)])


D_J_NUMBERS = {"N:v": 2.5}


def test_round_judgment_id_shapes_and_code_boundaries():
    # 판정 문장의 숫자 대조도 같은 D ID 모양을 뺀다. "C2.5"는 C 순번이 아니라 숫자 2.5다(인용한 2.5와 맞아 통과).
    # 판정·다음 행동 코드는 앞뒤가 글자나 밑줄이면 코드로 보지 않는다(X_FAILS, FAILS_X, XFAILS, FAILSX, X_STOP, STOP_X)
    boundary = ("X_FAILS", "FAILS_X", "XFAILS", "FAILSX", "X_STOP", "STOP_X")
    words = D_ID_SHAPES + boundary + D_NUMBERS
    records = [_round_rec(f"처리 {w} 반대 근거 없음. 광량 때문") for w in words]
    records.append({**_round_rec("처리 C2.5 반대 근거 없음. 광량 때문"), "cited_numbers": ["N:v"]})
    records.append(_round_rec("처리 결과 반대 근거 없음."))
    draft = RoundJudgmentDraft.model_validate({"records": records})
    kept, removed = G.check_round_judgments(draft, D_PY, {"EFF-D:R2:TRT001:linalool"}, D_J_NUMBERS)
    expect = (["CAUSAL_CLAIM"] * (len(D_ID_SHAPES) + len(boundary)) + ["NUMBER_NOT_IN_TABLE"] * len(D_NUMBERS)
              + ["CAUSAL_CLAIM"])
    assert _codes(removed) == [[D_ARM, code] for code in expect] and len(kept) == 1


def test_round_judgment_own_codes_of_other_values():
    # 위 단어 목록 시험에서 자기 값이라 빠진 판정 코드(POSITIVE, MEETS, BETTER)도 Python 값이 다르면 버린다
    py = {D_ARM: {**D_PY[D_ARM], "judgment": "NEGATIVE", "acceptance_status": "FAILS", "comparison": "WORSE"}}
    own = ("NEGATIVE", "FAILS", "WORSE")
    codes = [c for c in VERDICT_CODES if c in {"POSITIVE", "MEETS", "BETTER"}]
    records = [{**_round_rec(f"처리 {c} 반대 근거 없음."), "judgment": own[0], "acceptance_status": own[1],
                "comparison": own[2]} for c in codes + [" ".join(own)]]
    kept, removed = G.check_round_judgments(RoundJudgmentDraft.model_validate({"records": records}), py,
                                            {"EFF-D:R2:TRT001:linalool"}, {})
    assert _codes(removed) == [[D_ARM, "VERDICT_MISMATCH"]] * len(codes) and len(kept) == 1
