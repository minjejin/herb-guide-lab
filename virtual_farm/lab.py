"""가상 연구실 시험 시설: 하루 단위 진행(명세 9장 축소판, 계수는 모두 ASSUMED).

- 센서: 설정값 + 잡음, EC·pH는 하루씩 표류하고 양액 교체 주기에 초기화된다.
- 고장 주입: {"kind": "HVAC_FAILURE", "start_day": d, "delta": +4.0} 등. 보정이 승인·적용될 때까지 이어진다.
  방 단위 고장(HVAC_FAILURE, 방 단위 EC_DRIFT)은 "room_id"로 방을 고른다. 없으면 첫 번째 방이다(사용자 확인 2026-12-13:
  트레이마다 독립 공간이라 방 두 개를 쓸 수 있다). 방마다 측정값을 따로 내고, 방의 설정값은 그 방 선반의 처리 설정값을 따른다.
- 수확: 생체중과 향 성분 함량은 품종 기준값 × 선반·가장자리·개체 효과 × 스트레스 효과.
- GC-MS: 기술 변이, 배치 편향, 검출 한계 미만은 빈 값.
- C 단계(1차수) 작기: 선반별 처리 설정값(plan.shelf_setpoints)에 대한 처리 반응(설정값 변화당 log 효과, ASSUMED),
  작기 효과, 선반×작기 효과. 선반 고유 효과는 facility_seed로 작기가 바뀌어도 같게 둔다. 선반마다 양액 탱크가
  따로면(layout.tank_per_shelf) EC·pH를 선반마다 재고 양액 고장도 선반마다 생기고 고친다.
  facility_seed를 주지 않으면(0차수) 검수(2026-12-12)된 계산 순서를 그대로 쓴다.
- 정답 변형(D 단계 설계 10장): truth/variants/<작물 프로파일>.<변형>.json의 overrides를 기본 정답 위에 덮어쓴다.
  확장 반응(이차항, 상호작용, 포화)과 성분별 작기·선반×작기 잡음을 더할 수 있다. 모든 값은 가정값이다.
  변형을 주지 않으면 기본 정답과 기존 계산 순서를 그대로 써서 출력이 바이트 단위로 같다.
같은 시드와 같은 보정 기록이면 같은 결과가 나온다(상태는 JSON으로 저장해 다시 이어 간다).
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from pathlib import Path

import numpy as np

from herb_ai.domain.round0 import CorrectionProposal, GcmsRow, HarvestRow, Reading, Round0Plan

TRUTH_DIR = Path(__file__).resolve().parent / "truth"
VARIANT_DIR = TRUTH_DIR / "variants"

FAULT_VAR = {"HVAC_FAILURE": "air_temp_day_c", "EC_DRIFT": "ec_ms_cm", "LIGHT_DIM": "ppfd_umol_m2_s"}

# 변형 정답만 쓰는 선택 키(기본 정답에는 없다. 없으면 효과 0)
EXTENSION_KEYS = ("treatment_response_quadratic", "treatment_response_interaction",
                  "treatment_response_saturation", "sigma_run_compound", "sigma_sxr_compound")
VARIANT_FIELDS = {"variant", "crop_profile_id", "source", "is_example", "description", "notes", "overrides"}
_VARIANT_NAME = re.compile(r"[A-Za-z0-9_-]{1,32}")
FRESH_WEIGHT = "FRESH_WEIGHT"      # 정답 파일의 생체중 반응 키(성분 반응 키는 정답 파일의 성분 이름)


class TruthVariantError(ValueError):
    """정답 변형 파일이 없거나 형식이 틀렸거나, 이미 고정된 변형과 다르다."""


def _deep_merge(base: dict, over: dict) -> dict:
    """dict는 키마다 재귀로 덮어쓰고, 그 밖의 값(수, 문자열, 목록)은 통째로 바꾼다."""
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _num(x, where: str, *, nonneg: bool = False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or (nonneg and x < 0):
        raise TruthVariantError(f"{where}: 유한한 수{'(0 이상)' if nonneg else ''}여야 한다")
    return float(x)


def _check_extensions(t: dict) -> None:
    """확장 키의 형식을 검사한다. 반응 결과 이름은 생체중 또는 정답 파일의 성분 이름이어야 한다."""
    compounds = set(t["compounds_ug_per_g_fw"])
    outcomes = compounds | {FRESH_WEIGHT}

    def outcome(name, where):
        if name not in outcomes:
            raise TruthVariantError(f"{where}: 모르는 결과 이름 {name!r}")

    quad = t.get("treatment_response_quadratic", {})
    if not isinstance(quad, dict):
        raise TruthVariantError("treatment_response_quadratic은 {설정값 키: {결과: 계수}}여야 한다")
    for var, per in quad.items():
        if not isinstance(per, dict):
            raise TruthVariantError(f"treatment_response_quadratic.{var}은 {{결과: 계수}}여야 한다")
        for o, c in per.items():
            outcome(o, f"treatment_response_quadratic.{var}")
            _num(c, f"treatment_response_quadratic.{var}.{o}")
    inter = t.get("treatment_response_interaction", [])
    if not isinstance(inter, list):
        raise TruthVariantError("treatment_response_interaction은 [{vars, outcome, coef}] 목록이어야 한다")
    for i, term in enumerate(inter):
        where = f"treatment_response_interaction[{i}]"
        if not isinstance(term, dict) or set(term) - {"vars", "outcome", "coef", "note"} \
                or not {"vars", "outcome", "coef"} <= set(term):
            raise TruthVariantError(f"{where}: 키는 vars, outcome, coef(그리고 note)여야 한다")
        vs = term["vars"]
        if not isinstance(vs, list) or len(vs) != 2 or vs[0] == vs[1] or not all(isinstance(v, str) for v in vs):
            raise TruthVariantError(f"{where}.vars: 서로 다른 설정값 키 2개여야 한다")
        outcome(term["outcome"], where)
        _num(term["coef"], f"{where}.coef")
    sat = t.get("treatment_response_saturation", {})
    if not isinstance(sat, dict):
        raise TruthVariantError("treatment_response_saturation은 {설정값 키: {delta_sat, 결과: 계수}}여야 한다")
    for var, spec in sat.items():
        if not isinstance(spec, dict) or "delta_sat" not in spec:
            raise TruthVariantError(f"treatment_response_saturation.{var}에 delta_sat이 없다")
        _num(spec["delta_sat"], f"treatment_response_saturation.{var}.delta_sat", nonneg=True)
        for o, c in spec.items():
            if o != "delta_sat":
                outcome(o, f"treatment_response_saturation.{var}")
                _num(c, f"treatment_response_saturation.{var}.{o}", nonneg=True)   # 포화는 늘 깎는 쪽
    for key in ("sigma_run_compound", "sigma_sxr_compound"):
        if key not in t:
            continue
        v = t[key]
        if isinstance(v, dict):
            for c, s in v.items():
                if c not in compounds:
                    raise TruthVariantError(f"{key}: 모르는 성분 이름 {c!r}")
                _num(s, f"{key}.{c}", nonneg=True)
        else:
            _num(v, key, nonneg=True)


def variant_path(crop_profile_id: str, variant: str) -> Path:
    if not isinstance(variant, str) or not _VARIANT_NAME.fullmatch(variant):
        raise TruthVariantError(f"정답 변형 이름 {variant!r}: 영문·숫자·_·- 1~32자여야 한다")
    return VARIANT_DIR / f"{crop_profile_id}.{variant}.json"


def list_variants(crop_profile_id: str) -> list[str]:
    """그 작물 프로파일에 있는 정답 변형 이름(정렬)."""
    prefix = f"{crop_profile_id}."
    return sorted(p.name[len(prefix):-len(".json")] for p in VARIANT_DIR.glob(f"{prefix}*.json"))


def load_truth(crop_profile_id: str, variant: str | None = None) -> dict:
    """기본 정답(truth/<작물 프로파일>.json)에 변형 overrides를 덮어쓴 정답. variant가 None이면 기본 정답 그대로다.
    overrides에는 기본 정답에 있는 키나 EXTENSION_KEYS만 쓸 수 있다(오타가 조용히 무시되지 않게)."""
    base = json.loads((TRUTH_DIR / f"{crop_profile_id}.json").read_text(encoding="utf-8"))
    if variant is None:
        return base
    path = variant_path(crop_profile_id, variant)
    if not path.is_file():
        raise TruthVariantError(f"정답 변형 파일이 없다: {path.name} (있는 변형: {list_variants(crop_profile_id)})")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or set(doc) - VARIANT_FIELDS or "overrides" not in doc:
        raise TruthVariantError(f"{path.name}: 최상위 키는 {sorted(VARIANT_FIELDS)} 안이고 overrides가 있어야 한다")
    if doc.get("variant") != variant or doc.get("crop_profile_id") != crop_profile_id:
        raise TruthVariantError(f"{path.name}: variant·crop_profile_id가 파일 이름과 다르다")
    if doc.get("is_example") is not True:
        raise TruthVariantError(f"{path.name}: 정답 변형은 가정값이므로 is_example이 true여야 한다")
    over = doc["overrides"]
    if not isinstance(over, dict):
        raise TruthVariantError(f"{path.name}: overrides는 dict여야 한다")
    unknown = set(over) - set(base) - set(EXTENSION_KEYS)
    if unknown:
        raise TruthVariantError(f"{path.name}: 모르는 정답 키 {sorted(unknown)}")
    truth = _deep_merge(base, over)
    _check_extensions(truth)
    return truth


def truth_hash(truth: dict) -> str:
    """정답 내용의 해시(키 정렬 JSON의 SHA-256). 같은 정답인지 작기 사이에 비교할 때 쓴다."""
    raw = json.dumps(truth, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _compound_sigma(t: dict, key: str, name: str) -> float:
    v = t.get(key, 0.0)
    return float(v.get(name, 0.0)) if isinstance(v, dict) else float(v)


class VirtualLab:
    def __init__(self, crop_profile_id: str, seed: int = 0, faults: list[dict] | None = None,
                 state_path: Path | None = None, facility_seed: int | None = None,
                 anchor_setpoints: dict | None = None, truth_variant: str | None = None):
        """seed: 작기마다 다른 난수. facility_seed: 작기가 바뀌어도 같은 선반 고유 효과(1차수만).
        anchor_setpoints: 처리 반응의 기준점(0차수 설정값). 없으면 계획서 기본 설정값.
        truth_variant: 정답 변형 이름(예: "V1"). None이면 기본 정답. 저장된 상태와 변형이 다르면 TruthVariantError."""
        self.facility_seed = facility_seed
        self.anchor = anchor_setpoints
        self.truth_variant = truth_variant
        self.truth = load_truth(crop_profile_id, truth_variant)
        self.seed = seed
        self.faults = faults or []
        self.state_path = Path(state_path) if state_path else None
        self.state = {"day": 0, "resolved": [], "stress_days": {}, "temp_excess": {}}
        if truth_variant is not None:              # 변형이 없으면 상태 파일 형식도 그대로 둔다
            self.state["truth_variant"] = truth_variant
        if self.state_path and self.state_path.exists():
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
            if self.state.get("truth_variant") != truth_variant:
                raise TruthVariantError(f"이 작기 상태는 정답 변형 {self.state.get('truth_variant')!r}로 시작했다 "
                                        f"(요청: {truth_variant!r})")
        self.plan: Round0Plan | None = None

    def _save(self):
        if self.state_path:
            self.state_path.parent.mkdir(parents=True, exist_ok=True)   # 1차수 작기 폴더(c/run<k>/)가 아직 없을 수 있다
            self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    # ---------------------------------------------------------------- 포트
    def start(self, plan: Round0Plan) -> None:
        self.plan = plan
        self._save()

    def _shelf_kinds(self) -> set[str]:
        """선반마다 생기고 선반마다 고치는 고장 종류. 양액 탱크가 선반마다 따로면 양액 고장도 선반 단위다."""
        tank = bool(self.plan and self.plan.layout.tank_per_shelf)
        return {"LIGHT_DIM"} | ({"EC_DRIFT"} if tank else set())

    def _active_faults(self, day: int, shelf_id: str | None = None):
        shelf_kinds = self._shelf_kinds()
        for i, fault in enumerate(self.faults):
            if fault["start_day"] > day or str(i) in self.state["resolved"]:
                continue
            if (fault["kind"] in shelf_kinds) != (shelf_id is not None):
                continue
            key = str(i) if shelf_id is None else f"{i}@{shelf_id}"
            if key not in self.state["resolved"]:
                yield key, fault

    def step_day(self) -> list[Reading]:
        plan, t = self.plan, self.truth
        day = self.state["day"] + 1
        sp = plan.setpoints.model_dump()
        rng = np.random.default_rng([self.seed, 1000 + day])
        actual = dict(sp)
        cyc = (day - 1) % t["nutrient_reset_days"]
        actual["ec_ms_cm"] += t["ec_drift_per_day"] * cyc
        actual["ph"] += t["ph_drift_per_day"] * cyc
        out = []
        tank = plan.layout.tank_per_shelf
        room_vars = ("air_temp_day_c", "air_temp_night_c", "rh_pct", "co2_ppm") + (() if tank else ("ec_ms_cm", "ph"))
        rooms = list(dict.fromkeys(s.room_id for s in plan.layout.shelves))
        room_act = {}
        for room in rooms:       # 방마다: 그 방 선반의 설정값 + 공통 표류 + 그 방의 고장(방 단위 고장만)
            ref = next(s.shelf_id for s in plan.layout.shelves if s.room_id == room)
            cur = {}
            for var in room_vars:
                base = plan.setpoint_for(var, ref)
                cur[var] = actual[var] if base == sp[var] else base + (actual[var] - sp[var])
            room_act[room] = cur
        for room, faults in self._room_faults(day, rooms).items():
            for var, delta in faults:
                room_act[room][var] += delta
        for room in rooms:
            for var in room_vars:
                sig = t["sensor_sigma"][var]
                out.append(Reading(day=day, room_id=room, variable=var,
                                   value=round(room_act[room][var] + rng.normal(0, sig), 3),
                                   sensor_id=f"{room}-{var}"))
        for sh in plan.layout.shelves:
            if tank:   # 선반마다 탱크: 선반 설정값 + 공통 표류 + 그 선반의 양액 고장
                shelf_faults = list(self._active_faults(day, sh.shelf_id))
                for var in ("ec_ms_cm", "ph"):
                    v = plan.setpoint_for(var, sh.shelf_id) + (actual[var] - sp[var])
                    v += sum(f["delta"] for _, f in shelf_faults if FAULT_VAR[f["kind"]] == var)
                    out.append(Reading(day=day, room_id=sh.room_id, shelf_id=sh.shelf_id, variable=var,
                                       value=round(v + rng.normal(0, t["sensor_sigma"][var]), 3),
                                       sensor_id=f"{sh.shelf_id}-{var}"))
            light = plan.setpoint_for("ppfd_umol_m2_s", sh.shelf_id)
            for _, f in self._active_faults(day, sh.shelf_id):
                if f["kind"] == "LIGHT_DIM":
                    light *= 1 + f["delta"]
            v = light * (1 + rng.normal(0, t["sensor_sigma"]["ppfd_umol_m2_s"]))
            out.append(Reading(day=day, room_id=sh.room_id, shelf_id=sh.shelf_id, variable="ppfd_umol_m2_s",
                               value=round(v, 1), sensor_id=f"{sh.shelf_id}-ppfd"))
            leaf_t = room_act[sh.room_id]["air_temp_day_c"] + t["layer_temp_offset_c"] * (sh.layer - 1)
            excess = max(0.0, leaf_t - t["temp_opt_c"] - 2.0)
            self.state["temp_excess"][sh.shelf_id] = self.state["temp_excess"].get(sh.shelf_id, 0.0) + excess
            if excess > 0:
                self.state["stress_days"][sh.shelf_id] = self.state["stress_days"].get(sh.shelf_id, 0) + 1
        self.state["day"] = day
        self._save()
        return out

    def _room_faults(self, day: int, rooms: list[str]) -> dict[str, list[tuple[str, float]]]:
        """방마다 그날의 방 단위 고장(변수, 변화량), 주입 순서대로. 고장의 room_id가 없으면 첫 번째 방이다."""
        out: dict[str, list[tuple[str, float]]] = {r: [] for r in rooms}
        for _, f in self._active_faults(day):
            room = f.get("room_id", rooms[0])
            if room not in out:
                raise ValueError(f"고장 대상 방 {room!r}이 계획서에 없다")
            out[room].append((FAULT_VAR[f["kind"]], f["delta"]))
        return out

    def apply_correction(self, proposal: CorrectionProposal) -> None:
        """가상 시설에서만: 해당 변수의 고장을 수리한 것으로 본다(설정값 복귀). 방 단위 보정은 그 방의 고장만 고친다."""
        shelf_vars = {FAULT_VAR[k] for k in self._shelf_kinds()}
        shelf = proposal.scope if proposal.variable in shelf_vars else None
        rooms = list(dict.fromkeys(s.room_id for s in self.plan.layout.shelves)) if self.plan else []
        for key, fault in self._active_faults(self.state["day"], shelf):
            if shelf is None and rooms and fault.get("room_id", rooms[0]) != proposal.scope:
                continue
            if FAULT_VAR[fault["kind"]] == proposal.variable:
                self.state["resolved"].append(key)
        self._save()

    def harvest(self) -> tuple[list[HarvestRow], list[GcmsRow]]:
        plan, t = self.plan, self.truth
        rng = np.random.default_rng([self.seed, 7])
        shelves = [s.shelf_id for s in plan.layout.shelves]
        if self.facility_seed is None:          # 0차수: 검수된 계산 순서 그대로
            shelf_fw = {s: rng.normal(0, t["sigma_shelf_fw"]) for s in shelves}
            shelf_ar = {s: rng.normal(0, t["sigma_shelf_aroma"]) for s in shelves}
            run_fw = run_ar = 0.0
            sxr = {s: 0.0 for s in shelves}
        else:                                   # 1차수 작기: 선반 고유 효과는 작기와 무관, 작기·선반×작기 효과 추가
            frng = np.random.default_rng([self.facility_seed, 11])
            shelf_fw = {s: frng.normal(0, t["sigma_shelf_fw"]) for s in shelves}
            shelf_ar = {s: frng.normal(0, t["sigma_shelf_aroma"]) for s in shelves}
            run_fw = rng.normal(0, t.get("sigma_run_fw", 0.0))
            run_ar = rng.normal(0, t.get("sigma_run_aroma", 0.0))
            sxr = {s: rng.normal(0, t.get("sigma_shelf_x_run", 0.0)) for s in shelves}
        anchor = self.anchor or plan.setpoints.model_dump()
        quad = t.get("treatment_response_quadratic", {})
        inter = t.get("treatment_response_interaction", [])
        sat = t.get("treatment_response_saturation", {})
        ext_vars = set(quad) | set(sat) | {v for term in inter for v in term["vars"]}
        if ext_vars - set(anchor):
            raise TruthVariantError(f"정답 변형의 설정값 키 {sorted(ext_vars - set(anchor))}가 계획서에 없다")

        def extended(shelf_id: str, outcome: str) -> float:
            """변형 정답의 확장 반응(가정값, δ = 선반 설정값 − 기준점):
            이차항 Σ quad·δ², 상호작용 Σ coef·δ_a·δ_b, 포화 −Σ coef·max(0, |δ| − delta_sat)²."""
            def d(var):
                return plan.setpoint_for(var, shelf_id) - anchor[var]
            eff = 0.0
            for var, per in quad.items():
                if outcome in per:
                    eff += per[outcome] * d(var) ** 2
            for term in inter:
                if term["outcome"] == outcome:
                    a, b = term["vars"]
                    eff += term["coef"] * d(a) * d(b)
            for var, spec in sat.items():
                over = abs(d(var)) - spec["delta_sat"]
                if outcome in spec and over > 0:          # delta_sat 안쪽은 효과 0(기본 정답과 같은 값)
                    eff -= spec[outcome] * over ** 2
            return eff

        def response(shelf_id: str, outcome: str) -> float:
            """처리 반응(가정값): 기준점 대비 선반 설정값 차이 × 단위당 log 효과. 0차수는 0이다."""
            eff = 0.0
            for var, per in t.get("treatment_response", {}).items():
                delta = plan.setpoint_for(var, shelf_id) - anchor[var]
                if delta and outcome in per:
                    eff += per[outcome] * delta
            if ext_vars:                       # 확장 키가 없으면 기존 계산 그대로(바이트 단위로 같은 출력)
                eff += extended(shelf_id, outcome)
            return eff

        # 성분별 작기·선반×작기 효과(변형 정답만, 기본 0). 별도 난수 흐름이라 기존 난수 순서를 바꾸지 않는다.
        # 0차수(facility_seed 없음)에는 작기 효과를 두지 않으므로 이 잡음도 두지 않는다.
        compound_noise = None
        if self.facility_seed is not None and ("sigma_run_compound" in t or "sigma_sxr_compound" in t):
            crng = np.random.default_rng([self.seed, 13])
            names = list(t["compounds_ug_per_g_fw"])
            run_c = {c: crng.normal(0, _compound_sigma(t, "sigma_run_compound", c)) for c in names}
            sxr_c = {(s, c): crng.normal(0, _compound_sigma(t, "sigma_sxr_compound", c)) for s in shelves for c in names}
            compound_noise = {(s, c): run_c[c] + sxr_c[(s, c)] for s in shelves for c in names}

        harvest, plant_scale = [], {}
        for p in plan.plants:
            stress = self.state["stress_days"].get(p.shelf_id, 0)
            log_fw = (math.log(t["fresh_weight_g"]) + shelf_fw[p.shelf_id] + (t["edge_effect_fw"] if p.edge else 0)
                      + t["stress_fw_per_day"] * stress + rng.normal(0, t["sigma_plant_fw"]))
            log_fw += run_fw + sxr[p.shelf_id] + response(p.shelf_id, "FRESH_WEIGHT")
            harvest.append(HarvestRow(plant_id=p.plant_id, shelf_id=p.shelf_id,
                                      fresh_weight_g=round(math.exp(log_fw), 1)))
            plant_scale[p.plant_id] = (shelf_ar[p.shelf_id] + (t["edge_effect_aroma"] if p.edge else 0)
                                       + t["stress_aroma_per_day"] * stress)
            plant_scale[p.plant_id] += run_ar + sxr[p.shelf_id]
        shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
        batch_of = {pid: b for b, ids in plan.gcms_batches.items() for pid in ids}
        bias = {(b, c): rng.normal(0, t["gcms_batch_bias_sd"]) for b in plan.gcms_batches
                for c in t["compounds_ug_per_g_fw"]}
        rows, lod = [], t["lod_ug_per_g"]
        for i, pid in enumerate(plan.gcms_run_order):
            b = batch_of[pid]
            for name, base in t["compounds_ug_per_g_fw"].items():
                log_v = (math.log(base) + plant_scale[pid] + rng.normal(0, t["sigma_plant_aroma"])
                         + bias[(b, name)] + rng.normal(0, t["gcms_cv"]) + response(shelf_of[pid], name))
                if compound_noise is not None:
                    log_v += compound_noise[(shelf_of[pid], name)]
                v = math.exp(log_v)
                rows.append(GcmsRow(sample_id=f"GC-{i + 1:03d}", plant_id=pid, compound_raw=name,
                                    conc=round(v, 3) if v >= lod else None, unit="ug_per_g_fw", lod=lod, batch_id=b,
                                    method_id="SD-GCMS-IS"))
        return harvest, rows
