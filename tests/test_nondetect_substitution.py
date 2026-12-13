"""미검출 성분 대체 규칙 통일(2026-12-13) 회귀 시험.

규칙(`herb_ai.core.composition`): 검출된 성분은 측정 상대 조성 그대로, 미검출 성분은 총함량과 무관한 고정 대체값
(`below_lod_relative_pct × lod_replacement_factor`, 예시). C 분석, D 단위 요약, 목표 도달 기준값(d_floor),
대리 모델 대조군 기준값, 운영 특성 도구가 모두 이 규칙을 쓴다.

막는 결함(D 재검수 검토 기록 `docs/reviews/2026-12-13-stage-d-nondetect.md`):
- RNM-01: 미검출 성분의 상대 조성이 총함량을 따라 움직여 가짜 효과·거리 부풀림·순위 뒤집힘이 생겼다.
- RNM-02: 측정 경로만 다른 대체 규칙을 써서 G0-5·대리 모델 예측과 실측 거리가 어긋났다.
"""
import copy
import json
import math
import re
from pathlib import Path

import pytest

from herb_ai.core.composition import is_detected, substituted_rel
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d.stats import unit_summaries
from tests import test_stage_d as T
from tests.fixtures.stage_a import papers as F

ROOT = Path(__file__).resolve().parents[1]
LOD_SUB = 0.05     # 예시 대체값(%): 0.1 × 0.5


def test_core_rule_splits_by_detection():
    rel = {"a": 0.01, "b": 0.0009, "c": 40.0}
    assert substituted_rel(rel, "a", ["a", "c"], LOD_SUB) == 0.01          # 검출된 미량값은 그대로
    assert substituted_rel(rel, "b", ["a", "c"], LOD_SUB) == LOD_SUB        # 미검출은 총함량과 무관한 고정값
    assert substituted_rel(rel, "d", ["a", "c"], LOD_SUB) == LOD_SUB        # 기록이 0이거나 없어도 같다
    assert substituted_rel(rel, "a", None, LOD_SUB) == LOD_SUB              # 검출 정보 없는 구형 행: max
    assert substituted_rel(rel, "c", None, LOD_SUB) == 40.0
    with pytest.raises(ValueError):
        substituted_rel(rel, "a", [], 0.0)
    assert is_detected(0.2, 0.05) and is_detected(0.05, 0.05) and is_detected(0.2, None)
    assert not is_detected(0.04, 0.05) and not is_detected(0.0, None) and not is_detected(None, 0.05)


def _row(plant, total_scale, k4_rel):
    """검출 성분 k1~k3의 비율은 같고, 미검출 k4는 '검출 한계 × 대체 계수 ÷ 총함량'에서 나온 값(총함량에 따라 바뀜)."""
    return dict(run_no=3, shelf_id="S1", round_no=2, treatment_id="TRT003", plant_id=plant, fw=50.0,
                rel={"k1": 60.0, "k2": 25.0, "k3": 15.0 - k4_rel, "k4": k4_rel}, abs_total=10.0 * total_scale,
                measured=["k1", "k2", "k3", "k4"], detected=["k1", "k2", "k3"])


def test_nondetect_does_not_follow_total_content():
    outcomes = ["k1", "k2", "k3", "k4", "FRESH_WEIGHT", "INTENSITY"]
    low = unit_summaries([_row("p1", 1.0, 0.0009)], outcomes, LOD_SUB, planned={(3, "S1"): 1})[0]
    high = unit_summaries([_row("p1", 1.3, 0.0009 / 1.3)], outcomes, LOD_SUB, planned={(3, "S1"): 1})[0]
    assert low.y["k4"] == high.y["k4"] == pytest.approx(math.log(LOD_SUB))    # 수정 전: −Δlog 총함량만큼 달랐다
    assert high.y["INTENSITY"] - low.y["INTENSITY"] == pytest.approx(math.log(1.3))   # 강도는 절대 함량으로 바뀐다


@pytest.fixture(scope="module")
def example_c(tmp_path_factory):
    """예시 목적 양식(목표 미량 성분이 가상 시설에서 검출 한계 미만)으로 C를 끝내고 NEXT_ROUND v2를 만든다."""
    st = T._build_c(tmp_path_factory.mktemp("nd_example"), F.FORM)
    T._finish_c(st)
    st.next_round(T.DIN)
    return st


def test_d_retro_matches_c_report_and_nondetect_has_no_effect(example_c):
    st = example_c
    c = json.loads(st._p("round1_report.json").read_text(encoding="utf-8"))["results"][0]
    r = st._read("d/round2/retro.json")
    ctl, trt = r["arms"]["TRT001"], r["arms"]["TRT002"]
    # C와 D가 같은 대체 규칙을 쓰므로 같은 C 자료의 향 거리·바람직도가 같다(수정 전: 대조군 2.10 → 5.52)
    assert ctl["aroma_distance"]["mean"] == pytest.approx(c["aroma_distance_control"], abs=1e-4)
    assert trt["aroma_distance"]["mean"] == pytest.approx(c["aroma_distance_treatment"], abs=1e-4)
    assert r["desirability"]["TRT002"] == pytest.approx(c["desirability_treatment"], abs=1e-6)
    lod = set(json.loads(st._p("d/round2/next_round.json").read_text(encoding="utf-8"))
              ["stop_eval"]["gates"]["lod_bound"])
    assert lod, "시험 전제: 예시 양식에는 늘 미검출인 목표 성분이 있다"
    effects = r["effects"] if isinstance(r["effects"], list) else list(r["effects"].values())
    for e in effects:
        if e["outcome"] in lod and e["treatment_id"] == "TRT002":
            assert abs(e["lnrr"]) < 1e-9                         # 측정하지 못한 성분에는 효과가 없다
            assert e["ci95"][0] <= 0 <= e["ci95"][1]


@pytest.fixture(scope="module")
def trace_c(tmp_path_factory):
    """미량 목표 양식(가정): 늘 미검출인 목표 성분 0.08%, 향 거리 상한 0.75(예시)."""
    form = copy.deepcopy(F.FORM)
    for c in form["target_aroma"]["compounds"]:
        if c["compound_id"] == "estragole":
            c["target_pct"] = 0.08
    form["acceptance"] = {**form["acceptance"], "aroma_distance_max": 0.75}
    st = T._build_c(tmp_path_factory.mktemp("nd_trace"), form)
    T._finish_c(st)
    st.next_round(T.DIN)
    return st, form


def test_gate_surrogate_and_measurement_use_one_substitute(trace_c):
    st, form = trace_c
    targets = {c["compound_id"]: c["target_pct"] for c in form["target_aroma"]["compounds"]}
    nr = json.loads(st._p("d/round2/next_round.json").read_text(encoding="utf-8"))
    gates = nr["stop_eval"]["gates"]
    lod = set(gates["lod_bound"])
    assert lod and gates["G0-5"] is True
    assert gates["d_floor"] == pytest.approx(acc.d_floor(targets, lod, st._lod_sub()))
    snap = st._read("d/round2/surrogate.json")
    base = snap["control_baseline"]["composition"]
    assert all(base[k] == pytest.approx(st._lod_sub()) for k in lod)       # 대리 모델 기준값도 같은 대체값
    retro = st._read("d/round2/retro.json")
    # 대리 모델 대조군 기준 거리와 실측 대조군 거리가 같다(수정 전: 예측 0.41, 실측 3.9)
    assert acc.aitchison(base, targets) == pytest.approx(retro["arms"]["TRT001"]["aroma_distance"]["mean"], abs=1e-6)
    assert retro["arms"]["TRT001"]["acceptance"] != "FAILS"                # 수정 전: 구조적으로 FAILS


def test_no_second_substitution_rule_in_measured_paths():
    """측정 상대 조성 경로(C·D 분석, 운영 특성 도구)에 대체 규칙을 따로 쓰지 않는다. 규칙은 core.composition 한 곳."""
    pattern = re.compile(r"max\(.*lod_sub")
    offenders = []
    for base in ("herb_ai/stage_c", "herb_ai/stage_d", "tools"):
        for p in sorted((ROOT / base).rglob("*.py")):
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0]
                if pattern.search(code) and "구형 행" not in line:
                    offenders.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()}")
    assert not offenders, offenders
