"""가상 연구실 시험 시설: 하루 단위 진행(명세 9장 축소판, 계수는 모두 ASSUMED).

- 센서: 설정값 + 잡음, EC·pH는 하루씩 표류하고 양액 교체 주기에 초기화된다.
- 고장 주입: {"kind": "HVAC_FAILURE", "start_day": d, "delta": +4.0} 등. 보정이 승인·적용될 때까지 이어진다.
- 수확: 생체중과 향 성분 함량은 품종 기준값 × 선반·가장자리·개체 효과 × 스트레스 효과.
- GC-MS: 기술 변이, 배치 편향, 검출 한계 미만은 빈 값.
- C 단계(1차수) 작기: 선반별 처리 설정값(plan.shelf_setpoints)에 대한 처리 반응(설정값 변화당 log 효과, ASSUMED),
  작기 효과, 선반×작기 효과. 선반 고유 효과는 facility_seed로 작기가 바뀌어도 같게 둔다. 선반마다 양액 탱크가
  따로면(layout.tank_per_shelf) EC·pH를 선반마다 재고 양액 고장도 선반마다 생기고 고친다.
  facility_seed를 주지 않으면(0차수) 검수(2026-12-12)된 계산 순서를 그대로 쓴다.
같은 시드와 같은 보정 기록이면 같은 결과가 나온다(상태는 JSON으로 저장해 다시 이어 간다).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from herb_ai.domain.round0 import CorrectionProposal, GcmsRow, HarvestRow, Reading, Round0Plan

TRUTH_DIR = Path(__file__).resolve().parent / "truth"

FAULT_VAR = {"HVAC_FAILURE": "air_temp_day_c", "EC_DRIFT": "ec_ms_cm", "LIGHT_DIM": "ppfd_umol_m2_s"}


class VirtualLab:
    def __init__(self, crop_profile_id: str, seed: int = 0, faults: list[dict] | None = None,
                 state_path: Path | None = None, facility_seed: int | None = None,
                 anchor_setpoints: dict | None = None):
        """seed: 작기마다 다른 난수. facility_seed: 작기가 바뀌어도 같은 선반 고유 효과(1차수만).
        anchor_setpoints: 처리 반응의 기준점(0차수 설정값). 없으면 계획서 기본 설정값."""
        self.facility_seed = facility_seed
        self.anchor = anchor_setpoints
        self.truth = json.loads((TRUTH_DIR / f"{crop_profile_id}.json").read_text(encoding="utf-8"))
        self.seed = seed
        self.faults = faults or []
        self.state_path = Path(state_path) if state_path else None
        self.state = {"day": 0, "resolved": [], "stress_days": {}, "temp_excess": {}}
        if self.state_path and self.state_path.exists():
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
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
        for _, f in self._active_faults(day):
            var = FAULT_VAR[f["kind"]]
            actual[var] += f["delta"]
        out = []
        room = plan.layout.shelves[0].room_id
        tank = plan.layout.tank_per_shelf
        room_vars = ("air_temp_day_c", "air_temp_night_c", "rh_pct", "co2_ppm") + (() if tank else ("ec_ms_cm", "ph"))
        for var in room_vars:
            sig = t["sensor_sigma"][var]
            out.append(Reading(day=day, room_id=room, variable=var, value=round(actual[var] + rng.normal(0, sig), 3),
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
            leaf_t = actual["air_temp_day_c"] + t["layer_temp_offset_c"] * (sh.layer - 1)
            excess = max(0.0, leaf_t - t["temp_opt_c"] - 2.0)
            self.state["temp_excess"][sh.shelf_id] = self.state["temp_excess"].get(sh.shelf_id, 0.0) + excess
            if excess > 0:
                self.state["stress_days"][sh.shelf_id] = self.state["stress_days"].get(sh.shelf_id, 0) + 1
        self.state["day"] = day
        self._save()
        return out

    def apply_correction(self, proposal: CorrectionProposal) -> None:
        """가상 시설에서만: 해당 변수의 고장을 수리한 것으로 본다(설정값 복귀)."""
        shelf_vars = {FAULT_VAR[k] for k in self._shelf_kinds()}
        shelf = proposal.scope if proposal.variable in shelf_vars else None
        for key, fault in self._active_faults(self.state["day"], shelf):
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

        def response(shelf_id: str, outcome: str) -> float:
            """처리 반응(가정값): 기준점 대비 선반 설정값 차이 × 단위당 log 효과. 0차수는 0이다."""
            eff = 0.0
            for var, per in t.get("treatment_response", {}).items():
                delta = plan.setpoint_for(var, shelf_id) - anchor[var]
                if delta and outcome in per:
                    eff += per[outcome] * delta
            return eff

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
                v = math.exp(math.log(base) + plant_scale[pid] + rng.normal(0, t["sigma_plant_aroma"])
                             + bias[(b, name)] + rng.normal(0, t["gcms_cv"]) + response(shelf_of[pid], name))
                rows.append(GcmsRow(sample_id=f"GC-{i + 1:03d}", plant_id=pid, compound_raw=name,
                                    conc=round(v, 3) if v >= lod else None, unit="ug_per_g_fw", lod=lod, batch_id=b,
                                    method_id="SD-GCMS-IS"))
        return harvest, rows
