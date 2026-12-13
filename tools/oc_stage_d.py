"""D 단계 운영 특성 시뮬레이션(설계 docs/decisions/stage_d_design.md 12.7절 #26). 기본 pytest 밖의 독립 스크립트다.

정답 변형(가상 재배 시설 V0~V3, 모두 가정값)마다 임시 프로젝트(tempfile)에서 C 작기부터 D 끝(FINALIZE·STOP·
ADJUST_TARGET)까지 전체 흐름을 모의 LLM, SIMULATED 연구원, 가상 재배 시설로 돌린다. SIMULATED 연구원은 모든 검수지를
승인하고, NEXT_ROUND에서는 Python 정지 규칙 권고(meta_option·대상)를 그대로 고르며 요구된 플래그(requires_ack,
확정 대상의 SURPRISE 확인)를 모두 확인한다. 에이전트2 수정안은 채택하지 않는다. 그리고 정답 파일로 계산한
"참 충족 여부"와 비교해 다음을 추정한다.

- 거짓 FINALIZE 확률: FINALIZE로 끝났는데 확정 처리가 참으로는 합격 기준을 충족하지 않는 반복의 비율
  (FINALIZE로 끝난 반복 가운데 비율도 함께 낸다)
- 거짓 STOP 확률: STOP으로 끝났는데 측정한 비대조군 처리 가운데 참으로 합격 기준을 충족하는 처리가 있던 반복의 비율.
  ADJUST_TARGET을 더한 "가이드 없음" 기준과, 측정하지 않았어도 허용 범위 격자에 참 충족 점이 있던 기준도 함께 낸다
- 기대 D 작기 수(시작한 D 작기 수의 평균), 최종 행동·사유 코드·경로 분포
- 단위 기준 95% 구간 포함률(가능한 범위): D 차수 보고서의 처리별 향 거리·생체중·강도비와 대조군 대비 lnRR(생체중,
  목표 성분, 강도). 단위 구간은 보고서의 단위 표준오차·자유도로 다시 만든다(향 거리는 같은 함수
  `analysis.distance_interval`로 다시 뽑는다). 판정 구간(단위·식물 구간을 모두 덮는 구간)의 포함률도 함께 낸다.
  C 1차수 소급 판정은 보고서에 구간을 남기지 않아 포함률에서 뺀다.

참값(잡음 없는 정답 반응): 가상 시설 코드(`virtual_farm.lab.VirtualLab.harvest`)를 정답의 잡음 표준편차를 모두 0으로 두고
(식물·선반·작기·선반×작기·성분별 잡음, GC-MS 변이와 배치 편향 0, 가장자리 효과는 그대로, 이상 사건 없음) 그 처리의
설정값을 두 선반에 모두 넣어 돌린 값이다. 성분 매핑·미검출 대체·상대 조성·목표 성분 절대 함량 합은 파이프라인과 같은
규칙으로 계산하고, 합격 기준은 `herb_ai.stage_d.acceptance`와 같은 부등식(거리 ≤ 상한, 생체중 ≥ 하한, 강도비 ≥ 비율,
강도비 기준은 같은 정답의 대조군)을 쓴다. 생체중 절대 수준의 포함률은 이 시설의 고정 선반 효과 평균을 더한 "시설 참값"
기준도 함께 낸다(측정 모형에서 선반 효과는 분산 성분이 아니라 고정 효과라 구간이 덮는 대상은 시설 참값이다).
생체중 참값은 가상 시설이 0.1 g 단위로 반올림한 식물 값의 기하평균이다(오차 0.1% 안팎).

재현 조건(모두 시험 고정, 예시값):
- A·B 단계, 0차수(가상 시설 시드 7, 5일째 냉난방 고장), C 설계(DESIGN v2)는 양식마다 한 번 만들고 반복마다 복사한다.
  0차수 출력은 정답 변형과 무관하고(변형은 기준점에서 같다) C 설계는 C 작기 결과에 기대지 않는다. 그래서 이 결과는
  0차수 결과와 C 설계를 고정한 조건부 운영 특성이다.
- 반복 r의 시드 s_r = --seed + 1009·r. C·D 작기 n의 가상 시설 시드는 s_r + 101·n, 선반 고유 효과 시드는 s_r,
  D 입력(d_input)의 seed는 s_r다. 변형 사이에는 같은 시드를 쓴다(공통 난수).
- 실제 흐름에서는 근거 표에 EC 묶음이 없어 D 요인이 원적색 비율 하나다. 그래서 V2(원적색×EC 상호작용 + 성분별
  선반×작기 잡음)는 이 스크립트에서 1요인으로 돌고 상호작용 항은 0이다(EC가 늘 기준점). V2에서 V1과 다른 것은 향 쪽
  단위 분산(성분별 선반×작기 잡음 0.05)뿐이다. 2요인 조합 경로는 tests/test_stage_d_more.py의 시험 장치가 본다.
- 가짜 논문 픽스처(데이터만 있는 모듈 tests/fixtures/stage_a/papers.py: 논문·원문·모의 에이전트1 답, 예시 목적 양식)는
  파일 경로로 읽는다. tests 패키지와 시험 모듈은 import하지 않는다. 도달 가능 시험 양식의 값은
  tests/fixtures/stage_d_forms.py에서 이 파일로 복제했다(둘을 함께 고친다).
- 반복 횟수 기본 20은 예시값이다(설계는 100회 예시). 비율의 95% 구간은 Wilson 구간이다.
- 이 스크립트는 연구원 승인을 대신하지 않는다. SIMULATED 연구원 승인은 시험용이고, 실제 장비는 쓰지 않는다.
  모든 계수·문턱·정답은 예시값·가정값이다.

사용(저장소 루트):
  python tools/oc_stage_d.py --reps 20 --variants V0,V1,V2,V3 --form reachable --out runs/oc_stage_d.json
  python tools/oc_stage_d.py --reps 5 --variants V1 --form example
"""
from __future__ import annotations

import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):   # 작은 행렬뿐이라 프로세스당 1스레드
    os.environ.setdefault(_v, "1")

import argparse  # noqa: E402
import contextlib  # noqa: E402
import copy  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import io  # noqa: E402
import itertools  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import platform  # noqa: E402
import shutil  # noqa: E402
import statistics  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
from collections import Counter  # noqa: E402
from concurrent.futures import ProcessPoolExecutor, as_completed  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from herb_ai.core.composition import is_detected, substituted_rel  # noqa: E402
from herb_ai.domain.literature import Publication  # noqa: E402
from herb_ai.domain.round_d import FRESH_WEIGHT, INTENSITY, StageDInput  # noqa: E402
from herb_ai.knowledge.catalogs import DATA_DIR  # noqa: E402
from herb_ai.llm.mock_client import MockLLMClient  # noqa: E402
from herb_ai.stage_a.pipeline import StageError, fill_sheet  # noqa: E402
from herb_ai.stage_b.analysis import map_compounds  # noqa: E402
from herb_ai.stage_c.analysis import desirability  # noqa: E402
from herb_ai.stage_d import acceptance as acc  # noqa: E402
from herb_ai.stage_d.analysis import CONTROL_ID, distance_interval  # noqa: E402
from herb_ai.stage_d.pipeline import StageD  # noqa: E402
from herb_ai.stage_d.stats import t_quantile_exact  # noqa: E402
from herb_ai.stage_d.stop_rule import SURPRISE_ON_FINALIST  # noqa: E402
from virtual_farm.lab import VirtualLab, load_truth  # noqa: E402

# ---------------------------------------------------------------- 시험 고정 값(모두 예시값·가정값)

CROP = "OCIMUM_BASILICUM__GENOVESE"          # 시험 작물 프로파일(데이터 이름, 코드 분기에 쓰지 않는다)
INPUT = json.loads((DATA_DIR / "templates" / f"round0.{CROP}.json").read_text(encoding="utf-8"))
R1 = json.loads((DATA_DIR / "templates" / f"round1.{CROP}.json").read_text(encoding="utf-8"))
R1 = {**R1, "layout": "CROSSOVER", "max_runs": 4}   # 옛 교차 설계 시험(새 기본은 PAIRED_SCREEN)
DIN = json.loads((DATA_DIR / "templates" / f"stage_d.{CROP}.json").read_text(encoding="utf-8"))
VARIANTS = ("V0", "V1", "V2", "V3")
ROUND0_SEED = 7                              # 0차수 가상 시설 시드(시험 고정)
ROUND0_FAULTS = [dict(kind="HVAC_FAILURE", start_day=5, delta=4.0)]
SEED_STRIDE = 1009                           # 반복 사이 시드 간격
RUN_STRIDE = 101                             # 작기 n의 가상 시설 시드 = s_r + 101·n(설계 9.4절과 같은 모양)
SIM = "sim"                                  # SIMULATED 연구원 이름
ACK_REASON = "SIMULATED 연구원 확인(운영 특성 시뮬레이션)"
LEVEL = 0.95                                 # 포함률을 볼 구간 수준(설계 예시값과 같다)
DIST_DRAWS = 2000                            # 단위 향 거리 구간을 다시 뽑는 횟수(설계 예시값과 같다)

# tests/fixtures/stage_d_forms.py에서 복제(가정값, 시험용). 둘을 함께 고친다.
REACHABLE_TARGET = {"linalool": 60.6, "eugenol": 12.95, "eucalyptol": 8.39}
REACHABLE_ACCEPTANCE = {"aroma_distance_max": 0.75, "intensity_min_ratio": 0.7, "yield_min_g_per_plant": 46.5}

# 정답에서 0으로 둘 잡음 키(가장자리 효과·처리 반응·스트레스 계수는 그대로 둔다)
NOISE_KEYS = ("sigma_plant_fw", "sigma_shelf_fw", "sigma_plant_aroma", "sigma_shelf_aroma", "gcms_cv",
              "gcms_batch_bias_sd", "sigma_run_fw", "sigma_run_aroma", "sigma_shelf_x_run", "sigma_run_compound",
              "sigma_sxr_compound")


def _load_fixture():
    """가짜 논문 픽스처(데이터만 있는 모듈)를 파일 경로로 읽는다. tests 패키지는 import하지 않는다."""
    path = ROOT / "tests" / "fixtures" / "stage_a" / "papers.py"
    spec = importlib.util.spec_from_file_location("_oc_fixture_papers", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FX = _load_fixture()


def make_form(name: str) -> dict:
    """example: 예시 목적 양식 그대로(G0-5에 걸린다). reachable: 도달 가능 시험 양식(stage_d_forms.py 복제)."""
    base = copy.deepcopy(FX.FORM)
    if name == "example":
        return base
    if name != "reachable":
        raise ValueError(f"모르는 양식 {name!r}")
    return {**base, "project_id": "PRJ-FIXTURE-D",
            "target_aroma": {"target_type": "COMPONENT_SPEC", "basis": "RELATIVE", "compounds": [
                {"compound_id": k, "target_pct": v} for k, v in REACHABLE_TARGET.items()]},
            "acceptance": dict(REACHABLE_ACCEPTANCE),
            "notes": "D 단계 종단 시험용 변형(가정값): 미량 목표 성분을 빼고 목표 조성·합격 기준을 도달 가능하게 바꿨다"}


# ---------------------------------------------------------------- 흐름 도우미(tests/test_stage_d*.py와 같은 흐름)

def _open(root: Path) -> StageD:
    return StageD(root / "p", root / "c", MockLLMClient(FX.registry()), actor="SIMULATED")


def _version(sheet) -> int:
    return int(Path(sheet).stem.split("_v")[-1])


def _sheet(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _cultivate(st: StageD, scope, seed: int, variant: str | None, facility_seed: int | None, faults=()) -> int:
    """한 작기를 끝까지 돌리고 잠근다(이상 사건 검수·잠금 검수는 SIMULATED 승인). 돌려주는 값: 승인한 이상 사건 수."""
    run = scope is not st
    lab = VirtualLab(CROP, seed, list(faults), scope._p(scope._r("vf.json")),
                     facility_seed=facility_seed if run else None,
                     anchor_setpoints=dict(INPUT["setpoints"]) if run else None, truth_variant=variant)
    scope.start_cultivation(lab)
    r = scope.run_days(lab)
    events = 0
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", SIM)
        st.apply_review("OPERATION_EVENT", _version(r["sheet"]))
        events += 1
        r = scope.run_days(lab)
    scope.harvest(lab)
    sheet = scope.lock_data()
    fill_sheet(sheet, "APPROVED", SIM)
    st.apply_review("DATA_LOCK", _version(sheet))
    return events


def build_base(root: Path, form: dict) -> None:
    """A·B 단계, 0차수, TARGET v3(CONFIRM), C 설계(DESIGN v2) 승인까지. 양식마다 한 번 만들고 반복마다 복사한다."""
    st = _open(root)
    fill_sheet(st.submit_form(form), "APPROVED", SIM); st.apply_review("REQUIREMENTS", 1)
    for k, p in FX.PUBLICATIONS.items():
        st.add_publication(Publication.model_validate(p), role=FX.ROLES[k])
        st.add_source_text(k, FX.SOURCES[k], "fixture")
    fill_sheet(st.run_chemotype(), "APPROVED", SIM); st.apply_review("TARGET", 1)
    fill_sheet(st.screen(), "APPROVED", SIM); st.apply_review("SCREENING", 1)
    fill_sheet(st.extract(), "APPROVED", SIM); st.apply_review("EVIDENCE_TABLE", 1)
    st.save_evidence_db()
    fill_sheet(st.feasibility_stage2(), "APPROVED", SIM, "0차수 실측까지 미룸", override_feasibility=True)
    st.apply_review("TARGET", 2)
    fill_sheet(st.submit_round0(INPUT), "APPROVED", SIM); st.apply_review("DESIGN", 1)
    _cultivate(st, st, ROUND0_SEED, None, None, ROUND0_FAULTS)
    fill_sheet(st.analyze(), "APPROVED", SIM, "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    st.apply_review("TARGET", 3)
    fill_sheet(st.propose_round1(R1), "APPROVED", SIM); st.apply_review("DESIGN", 2)


def _finish_c(st: StageD) -> None:
    fill_sheet(st.analyze_round1(), "APPROVED", SIM); st.apply_review("INTERPRETATION", 1)
    fill_sheet(st.update_evidence(), "APPROVED", SIM); st.apply_review("EVIDENCE_TABLE", 2)
    st.save_evidence_db_v2()


def _acks(sheet: dict, option: str, target: str | None) -> list[dict]:
    """SIMULATED 연구원의 플래그 확인: requires_ack 전부와, 확정 대상에 SURPRISE 확인 대기가 있으면 그것도."""
    flags = list(sheet.get("requires_ack") or [])
    if option == "FINALIZE" and target:
        ev = sheet["summary"]["proposal"]["stop_eval"]
        if (ev.get("settings", {}).get(target) or {}).get("surprise_pending") and SURPRISE_ON_FINALIST not in flags:
            flags.append(SURPRISE_ON_FINALIST)
    return [{"flag": f, "reason": ACK_REASON} for f in flags]


# ---------------------------------------------------------------- 참값(잡음 없는 정답 반응)

class Truth:
    """한 정답 변형·한 프로젝트의 참값 계산기. 처리 설정값 → {comp, d, fw, abs, I, D, meets}."""

    def __init__(self, st: StageD, variant: str, d_input: StageDInput | None = None):
        self.variant = variant
        self.form = st.form
        self.crit = self.form.acceptance
        self.d_input = d_input or StageDInput.model_validate(DIN)     # 바람직도 기준점(desirability)만 쓴다
        self.targets = {c.compound_id: float(c.target_pct) for c in self.form.target_aroma.compounds
                        if c.target_pct > 0}
        self.lod_sub_rel = st._lod_sub()
        self.lod_rep = st.catalog.rules.feasibility.lod_replacement_factor
        self.catalog = st.catalog
        c_run = st.design.runs[0].run_no
        self.plan = st.run_plan(c_run)
        bundle = st._read(f"c/run{c_run}/data/lock_bundle.json") or {}
        self.manual = dict(bundle.get("compound_mapping") or {})
        self.base_truth = load_truth(CROP, variant)
        self._cache: dict = {}
        self.control = self.raw(dict(INPUT["setpoints"]))

    def _lab(self, keep_shelf: bool, facility_seed: int | None) -> VirtualLab:
        lab = VirtualLab(CROP, 0, [], None, facility_seed=facility_seed if facility_seed is not None else 1,
                         anchor_setpoints=dict(INPUT["setpoints"]), truth_variant=self.variant)
        t = copy.deepcopy(self.base_truth)
        for k in NOISE_KEYS:
            if k in t and not (keep_shelf and k == "sigma_shelf_fw"):
                t[k] = 0.0
        lab.truth = t
        return lab

    def raw(self, setpoints: dict, facility_seed: int | None = None) -> dict:
        """처리 설정값(두 선반에 같이 둔다)의 잡음 없는 수확 요약. facility_seed를 주면 그 시설의 선반 생체중 효과만 더한다."""
        key = (tuple(sorted((k, float(v)) for k, v in setpoints.items())), facility_seed)
        if key in self._cache:
            return self._cache[key]
        lab = self._lab(facility_seed is not None, facility_seed)
        shelves = [s.shelf_id for s in self.plan.layout.shelves]
        lab.plan = self.plan.model_copy(update={"shelf_setpoints": {s: {k: float(v) for k, v in setpoints.items()}
                                                                    for s in shelves}})
        harvest, gcms = lab.harvest()
        fw = math.exp(float(np.mean([math.log(h.fresh_weight_g) for h in harvest])))
        mapping, _ = map_compounds(gcms, self.catalog, self.manual)
        conc: dict[str, dict[str, float]] = {}
        det: dict[str, set] = {}
        for g in gcms:
            if g.compound_raw not in mapping:
                continue
            lod = g.lod or 0.0
            v = g.conc if (g.conc is not None and g.conc >= lod) else lod * self.lod_rep
            conc.setdefault(g.plant_id, {}).setdefault(mapping[g.compound_raw], 0.0)
            conc[g.plant_id][mapping[g.compound_raw]] += v
            if is_detected(g.conc, g.lod):
                det.setdefault(g.plant_id, set()).add(mapping[g.compound_raw])
        log_rel: dict[str, list[float]] = {}
        log_abs = []
        for pid, c in conc.items():
            tot = sum(c.values())
            rel = {k: v / tot * 100 for k, v in c.items()}
            for k in self.targets:   # 파이프라인과 같은 미검출 대체 규칙(herb_ai.core.composition)
                log_rel.setdefault(k, []).append(math.log(substituted_rel(rel, k, det.get(pid, set()),
                                                                          self.lod_sub_rel)))
            log_abs.append(math.log(sum(c.get(k, 0.0) for k in self.targets)))
        comp = {k: math.exp(float(np.mean(v))) for k, v in log_rel.items()}
        out = {"fw": fw, "comp": comp, "abs": math.exp(float(np.mean(log_abs))),
               "d": acc.aitchison(comp, self.targets)}
        self._cache[key] = out
        return out

    def eval(self, setpoints: dict, facility_seed: int | None = None) -> dict:
        """참값과 참 충족 여부(합격 기준 부등식, 강도비 기준은 같은 정답의 대조군)."""
        r = self.raw(setpoints, facility_seed)
        ctl = self.control
        ratio = r["abs"] / ctl["abs"]
        d = r["d"]
        meets = bool(d is not None and d <= self.crit.aroma_distance_max and r["fw"] >= self.crit.yield_min_g_per_plant
                     and ratio >= self.crit.intensity_min_ratio)
        D = desirability(d, ctl["d"], r["fw"], ctl["fw"], self.form, self.d_input)
        return {"d": d, "fw": r["fw"], "I": ratio, "D": D, "meets": meets,
                "lnrr": {**{k: math.log(r["comp"][k] / ctl["comp"][k]) for k in self.targets},
                         FRESH_WEIGHT: math.log(r["fw"] / ctl["fw"]), INTENSITY: math.log(ratio)}}

    def grid(self, space) -> list[dict]:
        """허용 범위 격자(탐색 차원의 lo~hi, 설정 간격)의 참값. 하드 필터(신뢰 영역·부작용 규칙 등)는 적용하지 않는다."""
        if space is None or not space.dimensions:
            return []
        axes = []
        for d in space.dimensions:
            n = int(math.floor((d.hi - d.lo) / d.step + 1e-9))
            decimals = max(0, -int(math.floor(math.log10(d.step)))) + 2
            axes.append([(d.setpoint_key, round(d.lo + i * d.step, decimals)) for i in range(n + 1)])
        out = []
        for combo in itertools.product(*axes):
            pt = {**dict(INPUT["setpoints"]), **{k: float(v) for k, v in space.fixed_setpoints.items()}, **dict(combo)}
            out.append({"point": dict(combo), **self.eval(pt)})
        return out


# ---------------------------------------------------------------- 포함률(단위 기준 95% 구간)

def _t(df: int | None) -> float | None:
    return None if not df or df < 1 else t_quantile_exact(0.5 + LEVEL / 2.0, int(df))


def _cov(lo, hi, truth) -> bool | None:
    if lo is None or hi is None or truth is None:
        return None
    return bool(lo <= truth <= hi)


def _z(est, truth, se) -> float | None:
    """표준화 오차 (추정 − 참값)/단위 표준오차. 단위 표준오차가 맞으면 대략 t(ν) 분포다(진단용)."""
    if est is None or truth is None or not se or se <= 0:
        return None
    return round((est - truth) / se, 4)


def arm_coverage(report, design, truth: Truth, facility_seed: int, rng: np.random.Generator) -> list[dict]:
    """차수 보고서의 처리별 구간이 참값을 덮는가. 단위 구간은 보고서의 단위 표준오차·자유도로 다시 만든다.
    z에는 log 척도 표준화 오차(생체중 절대 수준은 시설 참값 기준)를 남긴다."""
    setpoints = {a.arm_id: {**dict(INPUT["setpoints"]), **a.setpoints} for a in design.arms}
    tkeys = sorted(truth.targets)
    log_target = np.log(np.array([truth.targets[k] for k in tkeys]))
    rows = []
    for a in report.arms:
        if a.acceptance == "HELD":
            continue
        tv = truth.eval(setpoints[a.arm_id])
        fac = truth.raw(setpoints[a.arm_id], facility_seed)["fw"]
        row = {"round_no": report.round_no, "arm_id": a.arm_id, "treatment_id": a.treatment_id, "role": a.role,
               "acceptance": a.acceptance, "true_meets": tv["meets"], "cov": {}, "z": {}, "df": {}}
        c, z, dfs = row["cov"], row["z"], row["df"]
        # 생체중 절대 수준(원척도 g): 단위 = ls[FRESH_WEIGHT](log) 구간, 판정 = fresh_weight 구간
        ls_fw = a.ls.get(FRESH_WEIGHT)
        if ls_fw is not None and ls_fw.lo is not None:
            lo, hi = math.exp(ls_fw.lo), math.exp(ls_fw.hi)
            c["fw_unit_pop"] = _cov(lo, hi, tv["fw"])
            c["fw_unit_facility"] = _cov(lo, hi, fac)
            z["fw_abs_facility"] = _z(ls_fw.mean, math.log(fac), ls_fw.se)
            dfs["fw_abs"] = ls_fw.df
        if a.fresh_weight is not None:
            c["fw_judgment_pop"] = _cov(a.fresh_weight.lo, a.fresh_weight.hi, tv["fw"])
            c["fw_judgment_facility"] = _cov(a.fresh_weight.lo, a.fresh_weight.hi, fac)
        # 향 거리: 단위 = 성분별 ls(단위 분산)로 같은 함수로 다시 뽑은 구간, 판정 = aroma_distance 구간
        ls_c = [a.ls.get(k) for k in tkeys]
        if all(x is not None and x.se is not None and x.df for x in ls_c):
            lo, hi = distance_interval([x.mean for x in ls_c], [x.se ** 2 for x in ls_c], min(x.df for x in ls_c),
                                       log_target, DIST_DRAWS, rng, LEVEL)
            c["dist_unit"] = _cov(lo, hi, tv["d"])
        if a.aroma_distance is not None:
            c["dist_judgment"] = _cov(a.aroma_distance.lo, a.aroma_distance.hi, tv["d"])
        if a.role != "CONTROL":
            # 강도비: 단위 = exp(log 대비 ± t·se), 판정 = intensity_ratio 구간
            iv = a.intensity_ratio
            if iv is not None and iv.mean and iv.se is not None and _t(iv.df):
                q = _t(iv.df)
                c["int_unit"] = _cov(math.exp(math.log(iv.mean) - q * iv.se), math.exp(math.log(iv.mean) + q * iv.se),
                                     tv["I"])
                c["int_judgment"] = _cov(iv.lo, iv.hi, tv["I"])
                z["int"] = _z(math.log(iv.mean), math.log(tv["I"]), iv.se)
                dfs["int"] = iv.df
            # 대조군 대비 lnRR(단위 = 평균 ± t·se, 판정 = 보고서 구간)
            for o, x in a.contrast_vs_control.items():
                if o not in tv["lnrr"] or x.mean is None or x.se is None or not _t(x.df):
                    continue
                q = _t(x.df)
                name = "fw" if o == FRESH_WEIGHT else ("int" if o == INTENSITY else "comp")
                c.setdefault(f"lnrr_{name}_unit", []).append(_cov(x.mean - q * x.se, x.mean + q * x.se, tv["lnrr"][o]))
                c.setdefault(f"lnrr_{name}_judgment", []).append(_cov(x.lo, x.hi, tv["lnrr"][o]))
                z.setdefault(f"lnrr_{name}", []).append(_z(x.mean, tv["lnrr"][o], x.se))
        rows.append(row)
    return rows


# ---------------------------------------------------------------- 반복 하나

def run_rep(task: dict) -> dict:
    """한 반복: 바탕 프로젝트 복사 → C 작기·C 해석 → NEXT_ROUND v2 → (DESIGN → 작기 → INTERPRETATION → NEXT_ROUND)…
    → FINALIZE(handoff)·STOP·ADJUST_TARGET(stop-report). 예외는 ERROR로 기록하고 다음 반복으로 간다."""
    t0 = time.perf_counter()
    variant, rep, seed = task["variant"], task["rep"], task["seed"]
    out = {"variant": variant, "rep": rep, "seed": seed, "facility_seed": seed, "trail": [], "acks": [],
           "anomaly_events": 0}
    work = Path(tempfile.mkdtemp(prefix=f"oc_{variant}_{rep}_", dir=task.get("tmp_dir")))
    k = 2
    try:
        root = work / "x"
        shutil.copytree(task["base"], root)
        st = _open(root)
        for run in st.design.runs:
            out["anomaly_events"] += _cultivate(st, st.run_scope(run.run_no), seed + RUN_STRIDE * run.run_no, variant,
                                                seed)
        _finish_c(st)
        din = {**copy.deepcopy(DIN), "seed": int(seed)}
        path = st.next_round(din)
        truth = Truth(st, variant, st.d_input())
        coverage = []
        rng = np.random.default_rng([int(seed), 77])
        max_k = 2 + int(din["max_rounds"]) + 1
        while True:
            s = _sheet(path)
            prop_d = s["summary"]["proposal"]
            ev = prop_d["stop_eval"]
            rec, tgt = s["recommendation"], s["recommended_target"]
            out["trail"].append({"k": k, "recommendation": rec, "target": tgt, "reason_code": ev.get("reason_code"),
                                 "allowed": s.get("allowed_options"), "incumbent": ev.get("incumbent_id"),
                                 "incumbent_status": ev.get("incumbent_status"), "eligible": ev.get("eligible"),
                                 "B_rem": (ev.get("budget") or {}).get("B_rem"),
                                 "R_rem": (ev.get("budget") or {}).get("R_rem"),
                                 "selection_mode": prop_d.get("selection_mode"),
                                 "chosen": [c.get("point") for c in prop_d.get("chosen") or []]})
            target = tgt if rec in ("FINALIZE", "CONFIRM_ROUND") else None
            acks = _acks(s, rec, target)
            out["acks"] += [a["flag"] for a in acks]
            fill_sheet(path, "APPROVED", SIM, None, meta_option=rec, meta_target=target, flag_acks=acks or None)
            st.apply_review("NEXT_ROUND", k)
            if rec in ("CONTINUE", "CONFIRM_ROUND"):
                fill_sheet(st.propose_design(), "APPROVED", SIM)
                st.apply_review("DESIGN", k + 1)
                design = st._design_d(k)
                for r in design.runs:
                    out["anomaly_events"] += _cultivate(st, st.run_scope(r.run_no), seed + RUN_STRIDE * r.run_no,
                                                        variant, seed)
                p = st.analyze_round()
                fill_sheet(p, "APPROVED", SIM)
                st.apply_review("INTERPRETATION", k)
                report = st._report_d(k)
                coverage += arm_coverage(report, design, truth, seed, rng)
                k += 1
                if k > max_k:
                    raise RuntimeError(f"차수 상한({din['max_rounds']})을 넘어 계속됐다: {out['trail']}")
                path = st.next_round()
                continue
            if rec == "FINALIZE":
                st.handoff()
            elif rec in ("STOP", "ADJUST_TARGET"):
                st.stop_report()
            else:
                raise RuntimeError(f"모르는 권고 {rec!r}")
            break
        prop = st._proposal(k)
        regm = st._reg_map()
        measured = sorted({e.treatment_id for e in prop.acceptance_history})
        meas_truth = {t: truth.eval(regm[t].setpoints) for t in measured if t in regm}
        grid = truth.grid(st._space())
        last = out["trail"][-1]
        final = last["recommendation"]
        fin = last["target"] if final == "FINALIZE" else None
        ctl_id = CONTROL_ID
        noncontrol_meet = sorted(t for t, v in meas_truth.items() if t != ctl_id and v["meets"])
        ctl_D = (meas_truth.get(ctl_id) or {}).get("D")
        noncontrol_better = sorted(t for t in noncontrol_meet if ctl_D is not None and meas_truth[t]["D"] is not None
                                   and meas_truth[t]["D"] > ctl_D)
        best_grid = max((g["D"] for g in grid if g["D"] is not None), default=None)
        out.update({
            "final_action": final, "reason_code": last["reason_code"], "finalist": fin,
            "path": ">".join(x["recommendation"] or "NONE" for x in out["trail"]),
            "d_runs": len(st.d_runs()), "d_rounds": k - 2,
            "measured": {t: {"setpoints": {kk: regm[t].setpoints[kk] for kk in regm[t].d_values},
                             **{x: meas_truth[t][x] for x in ("d", "fw", "I", "D", "meets")}} for t in meas_truth},
            "history": [[e.treatment_id, e.round_no, e.role, e.status] for e in prop.acceptance_history],
            "noncontrol_true_meet": noncontrol_meet,
            "noncontrol_true_meet_better": noncontrol_better,
            "control_true_meets": bool(meas_truth.get(ctl_id, {}).get("meets")),
            "grid_points": len(grid), "grid_true_meet": sum(1 for g in grid if g["meets"]),
            "grid_best_true_D": best_grid,
            "finalist_true": meas_truth.get(fin) if fin else None,
            "finalist_true_meets": bool(meas_truth[fin]["meets"]) if fin in meas_truth else None,
            "coverage": coverage,
        })
    except Exception as e:   # noqa: BLE001 - 반복 하나의 실패는 기록하고 다음 반복으로 간다
        out.update({"final_action": "ERROR", "error": f"{type(e).__name__}: {e}"[:800], "d_rounds": k - 2})
    finally:
        if not task.get("keep"):
            shutil.rmtree(work, ignore_errors=True)
    out["seconds"] = round(time.perf_counter() - t0, 2)
    return out


# ---------------------------------------------------------------- 요약

def wilson(x: int, n: int, z: float = 1.959963984540054) -> list[float] | None:
    if n == 0:
        return None
    p = x / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def _rate(x: int, n: int) -> dict:
    return {"count": x, "n": n, "rate": round(x / n, 4) if n else None, "wilson95": wilson(x, n)}


def summarize(reps: list[dict]) -> dict:
    ok = [r for r in reps if r["final_action"] != "ERROR"]
    n = len(ok)
    fin = [r for r in ok if r["final_action"] == "FINALIZE"]
    false_fin = [r for r in fin if not r["finalist_true_meets"]]
    stop = [r for r in ok if r["final_action"] == "STOP"]
    no_guide = [r for r in ok if r["final_action"] in ("STOP", "ADJUST_TARGET")]
    cov: dict[str, list[bool]] = {}
    zs: dict[str, list[float]] = {}
    dfc: dict[str, Counter] = {}
    for r in ok:
        for row in r["coverage"]:
            for key, v in row["cov"].items():
                vals = v if isinstance(v, list) else [v]
                cov.setdefault(key, []).extend(x for x in vals if x is not None)
            for key, v in row.get("z", {}).items():
                vals = v if isinstance(v, list) else [v]
                zs.setdefault(key, []).extend(x for x in vals if x is not None)
            for key, v in row.get("df", {}).items():
                dfc.setdefault(key, Counter())[v] += 1
    runs = [r["d_runs"] for r in ok]
    regret = [r["grid_best_true_D"] - r["finalist_true"]["D"] for r in fin
              if r.get("grid_best_true_D") is not None and r["finalist_true"] and r["finalist_true"]["D"] is not None]
    return {
        "n_reps": len(reps), "n_ok": n, "n_error": len(reps) - n,
        "errors": [r.get("error") for r in reps if r["final_action"] == "ERROR"][:5],
        "final_action": dict(Counter(r["final_action"] for r in reps)),
        "reason_code": dict(Counter(f"{r['final_action']}:{r.get('reason_code')}" for r in ok)),
        "path": dict(Counter(r["path"] for r in ok)),
        "finalist": dict(Counter(r["finalist"] for r in fin)),
        "false_finalize": _rate(len(false_fin), n),
        "false_finalize_given_finalize": _rate(len(false_fin), len(fin)),
        "false_stop": _rate(sum(1 for r in stop if r["noncontrol_true_meet"]), n),
        "false_stop_better_than_control": _rate(sum(1 for r in stop if r["noncontrol_true_meet_better"]), n),
        "false_no_guide_measured": _rate(sum(1 for r in no_guide if r["noncontrol_true_meet"]), n),
        "false_no_guide_grid": _rate(sum(1 for r in no_guide if r.get("grid_true_meet")), n),
        "truth_any_measured_noncontrol_meets": _rate(sum(1 for r in ok if r["noncontrol_true_meet"]), n),
        "truth_control_meets": _rate(sum(1 for r in ok if r["control_true_meets"]), n),
        "d_runs": {"mean": round(statistics.fmean(runs), 3) if runs else None,
                   "sd": round(statistics.stdev(runs), 3) if len(runs) > 1 else None,
                   "min": min(runs) if runs else None, "max": max(runs) if runs else None,
                   "dist": dict(sorted(Counter(runs).items()))},
        "finalist_regret_D": {"mean": round(statistics.fmean(regret), 4) if regret else None,
                              "max": round(max(regret), 4) if regret else None,
                              "note": "격자(허용 범위) 참 바람직도 최댓값 − 확정 처리 참 바람직도(참고)"},
        "coverage": {k: {"covered": sum(v), "n": len(v), "rate": round(sum(v) / len(v), 4) if v else None,
                         "wilson95": wilson(sum(v), len(v))} for k, v in sorted(cov.items())},
        "standardized_error": {k: {"n": len(v), "mean": round(statistics.fmean(v), 3) if v else None,
                                   "sd": round(statistics.stdev(v), 3) if len(v) > 1 else None,
                                   "max_abs": round(max(abs(x) for x in v), 3) if v else None}
                               for k, v in sorted(zs.items())},
        "unit_df": {k: dict(sorted(v.items())) for k, v in sorted(dfc.items())},
        "chosen_round2": dict(Counter(json.dumps(p, sort_keys=True) for r in ok for t in r["trail"][:1]
                                      for p in t.get("chosen") or [])),
        "history_status": dict(sorted(Counter(f"R{h[1]}:{h[2]}:{h[3]}" for r in ok
                                              for h in r.get("history") or []).items())),
        "seconds_per_rep": round(statistics.fmean(r["seconds"] for r in reps), 2) if reps else None,
    }


def truth_table(base: Path, variants: list[str]) -> dict:
    """변형마다 대조군·C 처리 수준·격자 참값 요약(반복과 무관, 정보용). C 작기를 돌리지 않으므로 search_space 없이
    원적색 비율 격자(0~0.3, 0.01)를 본다(가상 시설 확장 반응의 대상 키, 예시)."""
    out = {}
    for v in variants:
        with tempfile.TemporaryDirectory(prefix="oc_truth_") as d:
            root = Path(d) / "x"
            shutil.copytree(base, root)
            tr = Truth(_open(root), v)
            rows = []
            for i in range(31):
                pt = {**dict(INPUT["setpoints"]), "far_red_ratio": round(0.01 * i, 2)}
                e = tr.eval(pt)
                rows.append({"far_red_ratio": pt["far_red_ratio"], "d": round(e["d"], 4), "fw": round(e["fw"], 2),
                             "I": round(e["I"], 4), "D": None if e["D"] is None else round(e["D"], 4),
                             "meets": e["meets"]})
            out[v] = {"control": rows[0], "meets_points": [r["far_red_ratio"] for r in rows if r["meets"]],
                      "best_D": max(rows, key=lambda r: -1 if r["D"] is None else r["D"]), "grid": rows}
    return out


# ---------------------------------------------------------------- 실행

def _git(*args) -> str | None:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _line(r: dict, total: int) -> str:
    if r["final_action"] == "ERROR":
        return f"[{r['variant']} {r['rep'] + 1}/{total}] ERROR {r['error'][:160]} ({r['seconds']}s)"
    fin = r.get("finalist")
    tm = r.get("finalist_true_meets")
    return (f"[{r['variant']} {r['rep'] + 1}/{total}] {r['path']} → {r['final_action']}"
            f"{f'({fin}, 참 충족 {tm})' if fin else ''} 사유 {r['reason_code']} D 작기 {r['d_runs']} ({r['seconds']}s)")


def _table(results: dict) -> str:
    head = ("변형 | n | FINALIZE | STOP | ADJ | ERR | 거짓 FINALIZE | 거짓 STOP | 가이드 없음(측정 참 충족) | "
            "D 작기 평균 | 단위 포함률(거리·생체중 시설·강도비·lnRR 생체중) | 표준화 오차 sd(lnRR 생체중·성분)")
    lines = [head]
    for v, res in results.items():
        s = res["summary"]
        fa = s["final_action"]
        c = s["coverage"]

        def cr(key):
            x = c.get(key)
            return "-" if not x or x["rate"] is None else f"{x['rate']:.2f}({x['n']})"
        lines.append(
            f"{v} | {s['n_reps']} | {fa.get('FINALIZE', 0)} | {fa.get('STOP', 0)} | {fa.get('ADJUST_TARGET', 0)} | "
            f"{fa.get('ERROR', 0)} | {s['false_finalize']['rate']} | {s['false_stop']['rate']} | "
            f"{s['false_no_guide_measured']['rate']} | {s['d_runs']['mean']} | "
            f"{cr('dist_unit')} {cr('fw_unit_facility')} {cr('int_unit')} {cr('lnrr_fw_unit')} | "
            f"{(s['standardized_error'].get('lnrr_fw') or {}).get('sd', '-')} "
            f"{(s['standardized_error'].get('lnrr_comp') or {}).get('sd', '-')}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="D 단계 운영 특성 시뮬레이션(설계 12.7 #26, 모의 LLM·SIMULATED 연구원·가상 시설)")
    ap.add_argument("--reps", type=int, default=20, help="변형마다 반복 수(기본 20, 예시값)")
    ap.add_argument("--variants", default=",".join(VARIANTS), help="쉼표로 구분한 정답 변형(기본 V0,V1,V2,V3)")
    ap.add_argument("--form", choices=("example", "reachable"), default="reachable",
                    help="목적 양식: example(예시 양식 그대로) 또는 reachable(도달 가능 시험 양식, 기본)")
    ap.add_argument("--seed", type=int, default=20261212, help="기본 시드(반복 r의 시드 = 이 값 + 1009·r)")
    ap.add_argument("--out", type=Path, default=None, help="결과 JSON 경로(없으면 쓰지 않는다)")
    ap.add_argument("--workers", type=int, default=1, help="동시에 돌릴 프로세스 수(기본 1)")
    ap.add_argument("--keep", action="store_true", help="반복 프로젝트 임시 폴더를 지우지 않는다(디버그)")
    ap.add_argument("--no-truth-table", action="store_true", help="변형별 참값 격자 표를 만들지 않는다")
    args = ap.parse_args(argv)
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]
    if args.reps < 1 or not variants:
        ap.error("--reps는 1 이상, --variants는 하나 이상이어야 한다")
    for v in variants:
        load_truth(CROP, v)                          # 없는 변형이면 여기서 멈춘다
    t_all = time.perf_counter()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"D 운영 특성 시뮬레이션: 양식 {args.form}, 변형 {variants}, 반복 {args.reps}, 기본 시드 {args.seed}, "
          f"프로세스 {args.workers} (모의 LLM, SIMULATED 연구원, 가상 시설, 모두 예시값)", flush=True)
    with tempfile.TemporaryDirectory(prefix="oc_stage_d_") as tmp:
        tmp = Path(tmp)
        base = tmp / "base"
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            build_base(base, make_form(args.form))
        base_seconds = round(time.perf_counter() - t0, 2)
        print(f"바탕 프로젝트(A·B·0차수·C 설계) {base_seconds}s", flush=True)
        truth = None if args.no_truth_table else truth_table(base, variants)
        results: dict[str, dict] = {}
        for v in variants:
            tv = time.perf_counter()
            tasks = [{"variant": v, "rep": r, "seed": args.seed + SEED_STRIDE * r, "base": str(base),
                      "tmp_dir": str(tmp), "keep": args.keep} for r in range(args.reps)]
            reps = []
            if args.workers > 1:
                with ProcessPoolExecutor(max_workers=args.workers) as ex:
                    futs = [ex.submit(run_rep, t) for t in tasks]
                    for f in as_completed(futs):
                        r = f.result()
                        reps.append(r)
                        print(_line(r, args.reps), flush=True)
            else:
                for t in tasks:
                    r = run_rep(t)
                    reps.append(r)
                    print(_line(r, args.reps), flush=True)
            reps.sort(key=lambda r: r["rep"])
            results[v] = {"summary": summarize(reps), "seconds": round(time.perf_counter() - tv, 1), "reps": reps}
            s = results[v]["summary"]
            print(f"== {v}: {s['final_action']} 거짓 FINALIZE {s['false_finalize']['rate']} 거짓 STOP "
                  f"{s['false_stop']['rate']} D 작기 평균 {s['d_runs']['mean']} ({results[v]['seconds']}s)", flush=True)
    elapsed = round(time.perf_counter() - t_all, 1)
    diff = _git("diff", "HEAD")
    doc = {
        "meta": {"tool": "tools/oc_stage_d.py", "design_item": "docs/decisions/stage_d_design.md 12.7 #26",
                 "started_at": started, "elapsed_seconds": elapsed, "base_project_seconds": base_seconds,
                 "form": args.form, "variants": variants, "reps": args.reps, "seed": args.seed,
                 "seed_rule": "반복 r: s_r = seed + 1009·r. 작기 n의 가상 시설 시드 s_r + 101·n, 선반 고유 효과 시드 s_r, "
                              "d_input.seed = s_r. 변형 사이 공통 난수",
                 "workers": args.workers, "git_head": _git("rev-parse", "HEAD"),
                 "git_dirty_diff_sha256": hashlib.sha256(diff.encode()).hexdigest() if diff else None,
                 "python": platform.python_version(), "numpy": np.__version__,
                 "researcher": "SIMULATED(권고를 그대로 고르고 요구 플래그를 모두 확인, 에이전트2 수정안 채택 없음)",
                 "llm": "MOCK", "facility": "가상 재배 시설(정답 변형, 가정값)",
                 "definitions": {
                     "true_meets": "잡음 없는 정답 반응(잡음 표준편차 0, 가장자리 효과 유지)으로 d ≤ aroma_distance_max, "
                                   "생체중 ≥ yield_min_g_per_plant, 강도비(같은 정답 대조군 기준) ≥ intensity_min_ratio",
                     "false_finalize": "FINALIZE ∧ 확정 처리 참 충족 아님(분모: 오류 없는 반복 전체)",
                     "false_stop": "STOP ∧ 측정한 비대조군 처리 가운데 참 충족 처리가 있음",
                     "false_stop_better_than_control": "STOP ∧ 측정한 비대조군 처리 가운데 참 충족이고 참 바람직도가 "
                                                       "대조군보다 높은 처리가 있음",
                     "false_no_guide_measured": "(STOP ∨ ADJUST_TARGET) ∧ 측정한 비대조군 처리 가운데 참 충족 처리가 있음",
                     "false_no_guide_grid": "(STOP ∨ ADJUST_TARGET) ∧ 허용 범위 격자(하드 필터 미적용)에 참 충족 점이 있음. "
                                            "탐색 공간이 없는 반복(NO_CONFIRMED_FACTOR)은 격자가 없어 세지 않는다",
                     "d_runs": "시작한(승인된 설계의) D 작기 수",
                     "coverage": "D 차수 보고서의 HELD 아닌 처리. *_unit = 단위 기준 95% 구간(보고서 단위 se·df로 다시 만듦), "
                                 "*_judgment = 판정 구간(단위·식물 구간을 모두 덮음). fw_*_pop = 잡음 없는 참값, "
                                 "fw_*_facility = 그 시설의 고정 선반 효과 평균을 더한 참값. lnrr_comp = 목표 성분 상대 조성",
                     "standardized_error": "(추정 − 참값)/단위 표준오차(log 척도). 단위 표준오차가 맞으면 sd가 대략 "
                                           "√(ν/(ν−2))(ν = unit_df, ν ≤ 2면 정의되지 않음)이고, 1보다 훨씬 작으면 구간이 "
                                           "보수적(넓음)이다",
                 },
                 "is_example": True},
        "truth_table": truth,
        "variants": results,
    }
    print("\n" + _table(results))
    print(f"전체 {elapsed}s")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"결과: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
