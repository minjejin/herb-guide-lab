"""가상 재배 시설 정답 변형 시험(D 단계 설계 10장). 정답과 변형 값은 모두 가정값이다.

- 변형이 없으면 출력이 기준 커밋(204a0b5)의 가상 시설과 바이트 단위로 같다(해시 비교).
- 확장 반응 키(이차항, 상호작용, 포화)와 성분별 잡음의 효과 방향과 크기.
- 명령(virtual_farm.run)의 변형 고정과 거부.
"""
import hashlib
import json
import math

import numpy as np
import pytest

import virtual_farm.lab as vlab
import virtual_farm.run as vrun
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import Round0Input, Round0Plan
from herb_ai.stage_b.design import make_plan
from tests.fixtures.stage_a import papers as F
from tests.test_stage_b import CROP, INPUT
from virtual_farm.lab import TruthVariantError, VirtualLab, list_variants, load_truth, truth_hash

FORM = PurposeForm.model_validate(F.FORM)
ANCHOR = dict(INPUT["setpoints"])
C_LEVEL = 0.122537            # C 종단 흐름(tests/test_stage_c.py)의 원적색 비율 처리 수준. 기준점은 0.0
LEAD = "Linalool"             # 정답 파일에서 첫 목표 성분에 대응하는 성분 이름(가상 시설 데이터)

# 기준 커밋 204a0b5의 virtual_farm/lab.py로 계산한 출력 해시(측정값, 상태 포함). 바뀌면 기존 C 기대값도 깨진다
GOLDEN = {
    "round0": "faad2b05827ebefd094b64b538260096cfe92e13dfca1f4d40227355f4459ad4",
    "c_far_red": "c3d583fcc75541d93ff95320711029849dc65e7fa46eb5469347053f07be8e4e",
    "c_multi": "a322c450bc8e790ce23827d2b98346dd1f8fdb34352eec97acd5daa7b495fe28",
}


def _plan(tank: bool, shelf_sp: dict) -> Round0Plan:
    # 바이트 단위 기준은 방 하나짜리 배치다(2026-12-13 템플릿은 방 두 개). 엔진이 이전과 같은 출력을 내는지 본다.
    one_room = [{"shelf_id": "S1", "room_id": "R1", "layer": 1}, {"shelf_id": "S2", "room_id": "R1", "layer": 2}]
    inp = Round0Input.model_validate({**INPUT, "layout": {**INPUT["layout"], "tank_per_shelf": tank,
                                                          "shelves": one_room}})
    p = make_plan("P", FORM, inp)
    return Round0Plan.model_validate({**p.model_dump(), "shelf_setpoints": shelf_sp})


def _outputs(lab: VirtualLab, plan: Round0Plan) -> dict:
    lab.start(plan)
    readings = []
    for _ in range(plan.duration_days):
        readings += [r.model_dump(mode="json") for r in lab.step_day()]
    h, g = lab.harvest()
    return {"readings": readings, "harvest": [r.model_dump(mode="json") for r in h],
            "gcms": [r.model_dump(mode="json") for r in g], "state": lab.state}


def _bytes(out: dict) -> bytes:
    return json.dumps(out, sort_keys=True, ensure_ascii=False).encode()


def _scenarios(tmp_path, variant=None):
    kw = {} if variant is None else {"truth_variant": variant}
    return {
        "round0": (VirtualLab(CROP, 7, [dict(kind="HVAC_FAILURE", start_day=5, delta=4.0)], tmp_path / "a.json", **kw),
                   _plan(False, {})),
        "c_far_red": (VirtualLab(CROP, 101, [], tmp_path / "b.json", facility_seed=7, anchor_setpoints=ANCHOR, **kw),
                      _plan(True, {"S1": {"far_red_ratio": C_LEVEL}})),
        "c_multi": (VirtualLab(CROP, 202, [dict(kind="EC_DRIFT", start_day=3, delta=0.5)], tmp_path / "c.json",
                               facility_seed=7, anchor_setpoints=ANCHOR, **kw),
                    _plan(True, {"S1": {"far_red_ratio": 0.25, "ec_ms_cm": 2.2}, "S2": {"ppfd_umol_m2_s": 300.0}})),
    }


def _c_run(variant, shelf_sp, seed=101):
    """C 작기 하나의 수확(선반 S1에 처리, S2는 기준점). 상태 파일 없이 메모리에서만 돈다."""
    lab = VirtualLab(CROP, seed, [], facility_seed=7, anchor_setpoints=ANCHOR, truth_variant=variant)
    out = _outputs(lab, _plan(True, shelf_sp))
    return out["harvest"], out["gcms"]


def _log_fw(harvest, shelf="S1"):
    return {r["plant_id"]: math.log(r["fresh_weight_g"]) for r in harvest if r["shelf_id"] == shelf}


def _log_conc(gcms, compound):
    return {r["plant_id"]: math.log(r["conc"]) for r in gcms
            if r["compound_raw"] == compound and r["conc"] is not None}


def _shift(a: dict, b: dict) -> np.ndarray:
    """같은 식물의 log 차이(b − a). 같은 시드라 개체 난수가 같으므로 반응 차이만 남는다(반올림 오차 약 1e-3)."""
    return np.array([b[k] - a[k] for k in sorted(a)])


# ------------------------------------------------------------------ 변형 없음 = 기존 출력

def test_no_variant_output_is_byte_identical(tmp_path):
    for name, (lab, plan) in _scenarios(tmp_path).items():
        assert hashlib.sha256(_bytes(_outputs(lab, plan))).hexdigest() == GOLDEN[name], name


def test_v0_equals_base_truth(tmp_path):
    assert load_truth(CROP, "V0") == load_truth(CROP)
    assert truth_hash(load_truth(CROP, "V0")) == truth_hash(load_truth(CROP))
    base = {k: _outputs(*v) for k, v in _scenarios(tmp_path / "b").items()}
    v0 = {k: _outputs(*v) for k, v in _scenarios(tmp_path / "v", "V0").items()}
    for k in base:
        assert v0[k]["state"].pop("truth_variant") == "V0"          # 변형을 쓴 상태에만 이름을 남긴다
        assert _bytes(v0[k]) == _bytes(base[k]), k


def test_variants_are_assumed_values_and_deterministic():
    assert list_variants(CROP) == ["V0", "V1", "V2", "V3", "V4"]
    for v in list_variants(CROP):
        doc = json.loads(vlab.variant_path(CROP, v).read_text(encoding="utf-8"))
        assert doc["is_example"] is True and doc["source"] == "ASSUMED" and doc["description"]
        assert load_truth(CROP, v) == load_truth(CROP, v)
    a = _c_run("V2", {"S1": {"far_red_ratio": 0.2, "ec_ms_cm": 2.1}})
    b = _c_run("V2", {"S1": {"far_red_ratio": 0.2, "ec_ms_cm": 2.1}})
    assert a == b                                                     # 같은 시드·변형이면 같은 결과
    v1 = json.loads(vlab.variant_path(CROP, "V1").read_text(encoding="utf-8"))["overrides"]
    v2 = json.loads(vlab.variant_path(CROP, "V2").read_text(encoding="utf-8"))["overrides"]
    assert all(v2[k] == v for k, v in v1.items())                    # V2 = V1 + 상호작용 + 성분별 잡음


# ------------------------------------------------------------------ 반응 확장 키

def test_saturation_leaves_c_level_and_makes_interior_optimum():
    sat = load_truth(CROP, "V1")["treatment_response_saturation"]["far_red_ratio"]
    assert sat["delta_sat"] >= C_LEVEL                                # C 시험 수준 밖에서만 작동
    # C 수준에서는 수확·GC-MS가 기본 정답과 같다(C 기대값이 바뀌지 않는다)
    assert _c_run("V1", {"S1": {"far_red_ratio": C_LEVEL}}) == _c_run(None, {"S1": {"far_red_ratio": C_LEVEL}})
    h0, g0 = _c_run("V1", {"S2": {"ppfd_umol_m2_s": 250.0}})        # S1은 기준점(δ = 0)
    total_fw, total_lead = {}, {}
    for d in (0.1, 0.19, 0.3):
        h, g = _c_run("V1", {"S1": {"far_red_ratio": d}})
        hb, gb = _c_run(None, {"S1": {"far_red_ratio": d}})
        over = max(0.0, d - sat["delta_sat"])
        # 기본 정답 대비: 생체중 −coef·(δ − delta_sat)², 첫 목표 성분도 같은 꼴
        assert _shift(_log_fw(hb), _log_fw(h)) == pytest.approx(-sat["FRESH_WEIGHT"] * over ** 2, abs=3e-3)
        s1 = set(_log_fw(h))
        lb, lv = _log_conc(gb, LEAD), _log_conc(g, LEAD)
        assert _shift({k: lb[k] for k in s1 & set(lb)}, lv) == pytest.approx(-sat[LEAD] * over ** 2, abs=3e-3)
        total_fw[d] = float(np.mean(_shift(_log_fw(h0), _log_fw(h))))
        l0 = _log_conc(g0, LEAD)
        total_lead[d] = float(np.mean(_shift({k: l0[k] for k in s1 & set(l0)}, lv)))
    # 기준점 대비 전체 반응은 조절 범위 안(0.19 근처)에서 가장 크다
    assert total_fw[0.19] > total_fw[0.1] and total_fw[0.19] > total_fw[0.3]
    assert total_lead[0.19] > total_lead[0.1] and total_lead[0.19] > total_lead[0.3]
    assert total_fw[0.19] == pytest.approx(0.8 * 0.19 - 10.0 * 0.04 ** 2, abs=3e-3)


def test_quadratic_peak_is_near_c_level():
    t = load_truth(CROP, "V3")
    quad, lin = t["treatment_response_quadratic"]["far_red_ratio"], t["treatment_response"]["far_red_ratio"]
    for o in ("FRESH_WEIGHT", LEAD):
        assert -lin[o] / (2 * quad[o]) == pytest.approx(C_LEVEL, abs=0.01)   # 정점이 C 수준 근처
    h0, _ = _c_run("V3", {"S2": {"ppfd_umol_m2_s": 250.0}})
    total = {}
    for d in (0.05, 0.125, 0.25):
        h, _ = _c_run("V3", {"S1": {"far_red_ratio": d}})
        total[d] = float(np.mean(_shift(_log_fw(h0), _log_fw(h))))
        assert total[d] == pytest.approx(lin["FRESH_WEIGHT"] * d + quad["FRESH_WEIGHT"] * d ** 2, abs=3e-3)
    assert total[0.125] > total[0.05] and total[0.125] > total[0.25]


def test_interaction_needs_both_factors():
    far_only = {"S1": {"far_red_ratio": 0.2}}
    both = {"S1": {"far_red_ratio": 0.2, "ec_ms_cm": 2.1}}               # δ_EC = +0.5
    # 한 요인만 바꾸면 상호작용이 0이고, 성분별 잡음은 생체중에 닿지 않으므로 생체중이 V1과 같다
    assert _c_run("V2", far_only)[0] == _c_run("V1", far_only)[0]
    terms = {x["outcome"]: x["coef"] for x in load_truth(CROP, "V2")["treatment_response_interaction"]}
    h1, g1 = _c_run("V1", both)
    h2, g2 = _c_run("V2", both)
    assert _shift(_log_fw(h1), _log_fw(h2)) == pytest.approx(terms["FRESH_WEIGHT"] * 0.2 * 0.5, abs=3e-3)
    assert terms["FRESH_WEIGHT"] < 0 < terms[LEAD]
    # 첫 목표 성분: 이중 차이로 성분별 잡음(같은 시드면 두 계획에서 같다)을 지운다
    _, g1f = _c_run("V1", far_only)
    _, g2f = _c_run("V2", far_only)
    s1 = set(_log_fw(h1))
    pick = lambda g: {k: v for k, v in _log_conc(g, LEAD).items() if k in s1}  # noqa: E731
    dd = _shift(pick(g2f), pick(g2)) - _shift(pick(g1f), pick(g1))
    assert dd == pytest.approx(terms[LEAD] * 0.2 * 0.5, abs=3e-3)


def test_compound_noise_uses_separate_stream():
    sp = {"S1": {"far_red_ratio": C_LEVEL}}
    h1, g1 = _c_run("V1", sp)
    h2, g2 = _c_run("V2", sp)
    assert h1 == h2                                                      # 기존 난수 순서가 그대로다
    assert [r["sample_id"] for r in g1] == [r["sample_id"] for r in g2]
    shelf = {r["plant_id"]: r["shelf_id"] for r in h1}
    shifts = {}
    for a, b in zip(g1, g2):
        if a["conc"] is not None and b["conc"] is not None:
            shifts.setdefault((shelf[a["plant_id"]], a["compound_raw"]), []).append(
                math.log(b["conc"]) - math.log(a["conc"]))
    for v in shifts.values():                                            # 선반×작기×성분마다 하나의 값
        assert np.ptp(v) < 3e-3
    per = {k: float(np.mean(v)) for k, v in shifts.items()}
    assert len({round(x, 3) for x in per.values()}) > 10                  # 성분마다 달라 상대 조성이 움직인다
    assert max(abs(x) for x in per.values()) < 4 * 0.05
    assert per[("S1", LEAD)] != pytest.approx(per[("S2", LEAD)], abs=1e-3)   # 선반마다 다르다
    # 다른 작기(시드)에서는 다른 값이 나온다
    _, g3 = _c_run("V2", sp, seed=202)
    _, g4 = _c_run("V1", sp, seed=202)
    assert g3 != g4 and g2 != g3
    # 0차수(facility_seed 없음)에는 성분별 잡음을 두지 않는다
    plan = _plan(False, {})
    assert _outputs(VirtualLab(CROP, 7, truth_variant="V2"), plan)["gcms"] == \
        _outputs(VirtualLab(CROP, 7), plan)["gcms"]


# ------------------------------------------------------------------ 변형 파일 검사

def _write_variant(dirpath, name, overrides, **extra):
    doc = {"variant": name, "crop_profile_id": CROP, "source": "ASSUMED", "is_example": True,
           "description": "시험", "overrides": overrides, **extra}
    (dirpath / f"{CROP}.{name}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_variant_files_are_validated(tmp_path, monkeypatch):
    monkeypatch.setattr(vlab, "VARIANT_DIR", tmp_path)
    for bad in ("../V1", "V 1", "", "a" * 33):
        with pytest.raises(TruthVariantError):
            load_truth(CROP, bad)
    with pytest.raises(TruthVariantError, match="파일이 없다"):
        load_truth(CROP, "V9")
    cases = {
        "TYPO": {"treatment_response_quadratc": {}},                                  # 오타는 조용히 무시하지 않는다
        "SATNEG": {"treatment_response_saturation": {"far_red_ratio": {"delta_sat": -0.1, "FRESH_WEIGHT": 1.0}}},
        "SATNOD": {"treatment_response_saturation": {"far_red_ratio": {"FRESH_WEIGHT": 1.0}}},
        "OUTC": {"treatment_response_quadratic": {"far_red_ratio": {"NOPE": -1.0}}},
        "INTER": {"treatment_response_interaction": [{"vars": ["far_red_ratio"], "outcome": LEAD, "coef": 0.1}]},
        "SIGMA": {"sigma_sxr_compound": -0.05},
        "SIGMAC": {"sigma_run_compound": {"NOPE": 0.05}},
        "NAN": {"treatment_response_quadratic": {"far_red_ratio": {LEAD: float("nan")}}},
    }
    for name, over in cases.items():
        _write_variant(tmp_path, name, over)
        with pytest.raises(TruthVariantError):
            load_truth(CROP, name)
    _write_variant(tmp_path, "EX", {}, is_example=False)
    with pytest.raises(TruthVariantError, match="is_example"):
        load_truth(CROP, "EX")
    _write_variant(tmp_path, "EXTRA", {}, hidden=1)
    with pytest.raises(TruthVariantError):
        load_truth(CROP, "EXTRA")
    # 기본 정답 키를 덮어쓰면 dict는 키마다 합친다
    _write_variant(tmp_path, "MERGE", {"treatment_response": {"far_red_ratio": {"FRESH_WEIGHT": 0.5}}})
    t = load_truth(CROP, "MERGE")
    assert t["treatment_response"]["far_red_ratio"] == {**load_truth(CROP)["treatment_response"]["far_red_ratio"],
                                                        "FRESH_WEIGHT": 0.5}
    # 계획서에 없는 설정값 키는 수확 전에 거부한다
    _write_variant(tmp_path, "NOKEY", {"treatment_response_quadratic": {"uv_dose": {LEAD: -1.0}}})
    lab = VirtualLab(CROP, 1, facility_seed=7, anchor_setpoints=ANCHOR, truth_variant="NOKEY")
    lab.start(_plan(True, {}))
    with pytest.raises(TruthVariantError, match="계획서에 없다"):
        lab.harvest()


def test_saved_state_keeps_its_variant(tmp_path):
    lab = VirtualLab(CROP, 3, [], tmp_path / "s.json", facility_seed=7, anchor_setpoints=ANCHOR, truth_variant="V1")
    lab.start(_plan(True, {}))
    lab.step_day()
    with pytest.raises(TruthVariantError):
        VirtualLab(CROP, 3, [], tmp_path / "s.json", facility_seed=7, anchor_setpoints=ANCHOR)
    with pytest.raises(TruthVariantError):
        VirtualLab(CROP, 3, [], tmp_path / "s.json", facility_seed=7, anchor_setpoints=ANCHOR, truth_variant="V2")
    again = VirtualLab(CROP, 3, [], tmp_path / "s.json", facility_seed=7, anchor_setpoints=ANCHOR, truth_variant="V1")
    assert again.state["day"] == 1
    # 기본 정답으로 시작한 상태는 변형으로 이어 갈 수 없다
    base = VirtualLab(CROP, 3, [], tmp_path / "t.json")
    base.start(_plan(False, {}))
    with pytest.raises(TruthVariantError):
        VirtualLab(CROP, 3, [], tmp_path / "t.json", truth_variant="V0")


# ------------------------------------------------------------------ 명령의 변형 고정

def test_project_variant_is_fixed_by_first_value(tmp_path):
    p = tmp_path / "p"
    assert vrun.check_truth_variant(p, CROP, "V1", None) == "V1"
    assert not (p / vrun.VARIANT_FILE).exists()                       # 검사만 하고 쓰지 않는다
    vrun.record_truth_variant(p, CROP, "V1", 1)
    lock = json.loads((p / vrun.VARIANT_FILE).read_text(encoding="utf-8"))
    assert lock["truth_variant"] == "V1" and lock["truth_hash"] == truth_hash(load_truth(CROP, "V1"))
    vrun.record_truth_variant(p, CROP, "V2", 2)                       # 이미 있으면 그대로 둔다
    assert json.loads((p / vrun.VARIANT_FILE).read_text(encoding="utf-8")) == lock
    assert vrun.check_truth_variant(p, CROP, None, None) == "V1"     # 주지 않으면 기록된 값
    assert vrun.check_truth_variant(p, CROP, "V1", None) == "V1"
    with pytest.raises(TruthVariantError, match="같은 정답"):
        vrun.check_truth_variant(p, CROP, "V2", None)
    # 재개: 작기 설정의 변형이 우선이고, 요청이 다르면 거부한다
    with pytest.raises(TruthVariantError):
        vrun.check_truth_variant(p, CROP, "V2", {"seed": 1, "faults": [], "truth_variant": "V1"})
    with pytest.raises(TruthVariantError):                             # 설정과 프로젝트 기록이 어긋남
        vrun.check_truth_variant(p, CROP, None, {"seed": 1, "faults": []})
    # 기록한 뒤 정답 내용이 바뀌면 거부한다
    (p / vrun.VARIANT_FILE).write_text(json.dumps({**lock, "truth_hash": "0" * 64}), encoding="utf-8")
    with pytest.raises(TruthVariantError, match="바뀌었다"):
        vrun.check_truth_variant(p, CROP, "V1", None)


def test_existing_configs_pin_the_variant(tmp_path):
    p = tmp_path / "p"
    (p / "c" / "run1").mkdir(parents=True)
    (p / vrun.CONFIG_FILE).write_text(json.dumps({"seed": 7, "faults": []}), encoding="utf-8")   # 이 기능 전 0차수 설정
    with pytest.raises(TruthVariantError, match="다른 작기 설정"):
        vrun.check_truth_variant(p, CROP, "V1", None)
    assert vrun.check_truth_variant(p, CROP, None, None) is None
    cfg = {"seed": 108, "faults": [], "facility_seed": 7, "truth_variant": "V3"}
    (p / "c" / "run1" / vrun.CONFIG_FILE).write_text(json.dumps(cfg), encoding="utf-8")
    with pytest.raises(TruthVariantError):
        vrun.check_truth_variant(p, CROP, None, None)
    with pytest.raises(TruthVariantError, match="파일이 없다"):
        vrun.check_truth_variant(tmp_path / "q", CROP, "V9", None)


class _FakeScope:
    def __init__(self, run_dir, started):
        self.run_dir, self.started = run_dir, started

    def _r(self, name):
        return f"{self.run_dir}{name}"

    def start_cultivation(self, lab):
        self.started.append((self.run_dir, lab.truth_variant, lab.facility_seed))

    def run_days(self, lab, days):
        return {"status": "RUNNING", "day": 0}

    def _cult(self):
        return {"harvested": False}


class _FakeStage(_FakeScope):
    """명령 연결만 시험하는 가짜 프로젝트(승인 사슬은 tests/test_stage_c.py가 시험한다)."""
    started: list = []

    def __init__(self, pdir, cdir, client):
        super().__init__("", _FakeStage.started)
        self.form = type("Form", (), {"crop_profile_id": CROP})()
        self.plan = type("Plan", (), {"setpoints": type("SP", (), {"model_dump": staticmethod(lambda: ANCHOR)})()})()

    def run_scope(self, k):
        return _FakeScope(f"c/run{k}/", _FakeStage.started)


def test_command_records_and_rejects_variant(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(vrun, "StageD", _FakeStage)
    monkeypatch.setattr(vrun, "make_client", lambda mode: None)
    monkeypatch.setattr(_FakeStage, "started", [])
    base = ["--project", "P", "--projects-dir", str(tmp_path)]
    pdir = tmp_path / "P"
    assert vrun.main(base + ["--run", "1", "--truth-variant", "V1"]) == 0
    cfg = json.loads((pdir / "c/run1" / vrun.CONFIG_FILE).read_text(encoding="utf-8"))
    assert cfg == {"seed": 7 + 101, "faults": [], "facility_seed": 7, "truth_variant": "V1"}
    assert json.loads((pdir / vrun.VARIANT_FILE).read_text(encoding="utf-8"))["truth_variant"] == "V1"
    assert _FakeStage.started == [("c/run1/", "V1", 7)]
    # 다른 작기에서 다른 변형을 요청하면 거부하고 아무것도 쓰지 않는다
    assert vrun.main(base + ["--run", "2", "--truth-variant", "V2"]) == 2
    assert "거부" in capsys.readouterr().err
    assert not (pdir / "c/run2" / vrun.CONFIG_FILE).exists() and len(_FakeStage.started) == 1
    # 주지 않으면 기록된 변형으로 시작하고, 재개 때도 같은 변형을 쓴다
    assert vrun.main(base + ["--run", "2"]) == 0
    assert json.loads((pdir / "c/run2" / vrun.CONFIG_FILE).read_text(encoding="utf-8"))["truth_variant"] == "V1"
    assert vrun.main(base + ["--run", "1"]) == 0
    assert [s[1] for s in _FakeStage.started] == ["V1", "V1", "V1"]


def test_command_without_variant_keeps_config_format(tmp_path, monkeypatch):
    monkeypatch.setattr(vrun, "StageD", _FakeStage)
    monkeypatch.setattr(vrun, "make_client", lambda mode: None)
    monkeypatch.setattr(_FakeStage, "started", [])
    assert vrun.main(["--project", "P", "--projects-dir", str(tmp_path)]) == 0
    pdir = tmp_path / "P"
    assert json.loads((pdir / vrun.CONFIG_FILE).read_text(encoding="utf-8")) == {"seed": 7, "faults": []}
    assert json.loads((pdir / vrun.VARIANT_FILE).read_text(encoding="utf-8"))["truth_variant"] is None
    assert _FakeStage.started == [("", None, None)]
    # 기본 정답으로 시작한 프로젝트에서 변형을 요청하면 거부한다
    assert vrun.main(["--project", "P", "--projects-dir", str(tmp_path), "--run", "1", "--truth-variant", "V1"]) == 2
