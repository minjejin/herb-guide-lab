"""B 단계(0차수: 품종 점검 + 기준 재배) 흐름. 단계안 3장 B 5~8번.

5. Python 0차수 계획서·측정 절차서 → [DESIGN] → 제어기 설정 파일 내보내기(내보내기 전용)
6. 재배 실행: 재배 시설 어댑터에서 하루씩 측정값을 받아 이상 감시. 이상이면 보정안(설정값 복귀) → [OPERATION_EVENT]
   실제 장비는 작동시키지 않는다(CLAUDE.md, 명세 0.4 AG23). 어댑터는 가상 재배 시설뿐이다.
7. 수확·GC-MS 결과(CSV) → 완결성·성분명 매핑 → [DATA_LOCK] → 기준 데이터(향 프로파일, 편차, 위치 효과, 필요 반복 수)
8. Python 3차 판정(실측 기준 향) → 에이전트3 해석문 초안 → [TARGET v3: 품종 확정 / 목표 조정 / 중단]
A 단계와 같은 프로젝트 폴더를 쓴다. 3차 판정에는 A 단계 근거 DB가 필요하다.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Protocol

from herb_ai.agents.agent3_analysis import draft_baseline_interpretation
from herb_ai.core.audit import utcnow
from herb_ai.core.hashing import content_hash
from herb_ai.core.quantity import ValueKind
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.round0 import (
    BaselineReport, CorrectionProposal, GcmsRow, HarvestRow, Reading, Round0Input, Round0Plan,
)
from herb_ai.feasibility.assess import CultivarBaseline, assess_stage2
from herb_ai.stage_a.pipeline import StageA, StageError, _dump, table_from_json
from herb_ai.stage_b.analysis import baseline_report, completeness, map_compounds
from herb_ai.stage_b.design import DesignError, controller_config, make_plan
from herb_ai.stage_b.monitor import Monitor, propose_correction


class CultivationAdapter(Protocol):
    """재배 시설 포트. herb_ai는 구현(가상 재배 시설)을 import하지 않는다."""

    def start(self, plan: Round0Plan) -> None: ...

    def step_day(self) -> list[Reading]: ...

    def apply_correction(self, proposal: CorrectionProposal) -> None: ...

    def harvest(self) -> tuple[list[HarvestRow], list[GcmsRow]]: ...


HARVEST_FIELDS = ["plant_id", "shelf_id", "fresh_weight_g", "dry_weight_g", "note"]
GCMS_FIELDS = ["sample_id", "plant_id", "compound_raw", "conc", "unit", "lod", "batch_id", "method_id"]


def _write_rows(path: Path, fields: list[str], rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if v is None else v) for k, v in r.model_dump().items()})


def _read_rows(path: Path, model):
    out = []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            out.append(model.model_validate({k: (None if v == "" else v) for k, v in r.items()}))
    return out


class StageB(StageA):
    # 재배 실행 범위. 0차수는 프로젝트 폴더 바로 아래, C 단계 작기는 "c/run<k>/" 아래에 둔다.
    run: str = ""
    design_version: int = 1          # 이 재배를 승인한 DESIGN 버전
    event_base: int = 0              # OPERATION_EVENT 버전 번호의 시작값(작기마다 다르게)

    def _r(self, name: str) -> str:
        return f"{self.run}{name}"

    def _write(self, name: str, data) -> None:
        self._p(name).parent.mkdir(parents=True, exist_ok=True)
        super()._write(name, data)

    # ------------------------------------------------------------ 5. 설계
    def submit_round0(self, inp: Round0Input | dict) -> Path:
        self._require("TARGET", 2)
        inp = Round0Input.model_validate(_dump(inp))
        try:
            plan = make_plan("PLAN-R0-001", self.form, inp)
        except DesignError as e:
            raise StageError(f"0차수 계획을 만들 수 없다: {e}") from None
        self._write(self._r("round0_plan.json"), plan)
        self.audit.append("ROUND0_PLAN", "DETERMINISTIC", hash=content_hash(plan))
        return self._sheet("DESIGN", 1, plan, {"plan": _dump(plan), "design_trace": plan.design_trace})

    @property
    def plan(self) -> Round0Plan:
        d = self._read(self._r("round0_plan.json"))
        if d is None:
            raise StageError("0차수 계획서가 없다")
        return Round0Plan.model_validate(d)

    def export_config(self) -> Path:
        self._require("DESIGN", self.design_version)
        p = self._p(self._r("controller_config.json"))
        self._write(self._r("controller_config.json"), controller_config(self.plan))
        self.audit.append("CONFIG_EXPORTED", "DETERMINISTIC", export_only=True)
        return p

    # ------------------------------------------------------------ 6. 실행·감시
    def _cult(self) -> dict:
        return self._read(self._r("cultivation.json"), {"day": 0, "monitor": {}, "events": [], "pending": None,
                                               "started": False, "harvested": False})

    def start_cultivation(self, adapter: CultivationAdapter) -> None:
        self._require("DESIGN", self.design_version)
        c = self._cult()
        if not c["started"]:
            self.export_config()
            c["started"] = True
            self._write(self._r("cultivation.json"), c)
            self.audit.append("CULTIVATION_STARTED", self.actor, plan_id=self.plan.plan_id)
        adapter.start(self.plan)

    def run_days(self, adapter: CultivationAdapter, days: int | None = None) -> dict:
        """하루씩 진행한다. 이상이 생기면 OPERATION_EVENT 검수지를 만들고 멈춘다.
        승인된 보정안은 다음 진행 전에 어댑터에 적용한다(가상 시설만)."""
        plan, c = self.plan, self._cult()
        if not c["started"]:
            raise StageError("재배를 시작하지 않았다(start)")
        if c["pending"]:
            ev = c["pending"]
            rec = self._decision("OPERATION_EVENT", ev["version"])
            if rec is None:
                return {"status": "WAITING_REVIEW", "sheet": str(self.sheet_path("OPERATION_EVENT", ev["version"]))}
            if rec.decision in ("APPROVED", "APPROVED_WITH_EDITS"):
                adapter.apply_correction(CorrectionProposal.model_validate(ev["proposal"]))
                ev["applied_day"] = c["day"]
            ev["decision"] = rec.decision
            c["events"].append(ev)
            c["pending"] = None
            self.audit.append("CORRECTION_" + ("APPLIED" if rec.decision != "REJECTED" else "REJECTED"),
                              "DETERMINISTIC", anomaly_id=ev["anomaly"]["anomaly_id"], day=c["day"])
        mon = Monitor(plan, c["monitor"])
        end = plan.duration_days if days is None else min(plan.duration_days, c["day"] + days)
        seq = self.event_base + len(c["events"]) + (1 if c["pending"] else 0)
        while c["day"] < end:
            readings = adapter.step_day()
            c["day"] += 1
            with self._p(self._r("readings.jsonl")).open("a", encoding="utf-8") as f:
                for r in readings:
                    f.write(r.model_dump_json() + "\n")
            anomalies = mon.check(readings, lambda: f"ANO-{seq + 1:04d}")
            if anomalies:
                a = anomalies[0]
                seq += 1
                prop = propose_correction(a, f"COR-{seq:04d}")
                ev = {"version": seq, "anomaly": _dump(a), "proposal": _dump(prop),
                      "other_anomalies": _dump(anomalies[1:])}
                c["pending"] = ev
                c["monitor"] = mon.state()
                self._write(self._r("cultivation.json"), c)
                self.audit.append("ANOMALY", "DETERMINISTIC", **_dump(a))
                sheet = self._sheet("OPERATION_EVENT", seq, ev, {
                    "anomaly": _dump(a), "proposal": _dump(prop), "other_anomalies": _dump(anomalies[1:]),
                    "note": "보정안은 승인된 설정값으로 되돌리는 것뿐이다. 처리 조건은 바꾸지 않는다. "
                            "거부하면 보정 없이 계속하고, 그 사실이 데이터에 남는다"})
                return {"status": "ANOMALY", "day": c["day"], "sheet": str(sheet)}
        c["monitor"] = mon.state()
        self._write(self._r("cultivation.json"), c)
        return {"status": "DONE" if c["day"] >= plan.duration_days else "RUNNING", "day": c["day"]}

    def _decision(self, kind: str, version: int):
        for r in reversed(self.reviews()):
            if r.kind == kind and r.version == version:
                return r
        return None

    def harvest(self, adapter: CultivationAdapter) -> dict:
        c = self._cult()
        if c["day"] < self.plan.duration_days or c["pending"]:
            raise StageError("작기가 끝나지 않았거나 처리하지 않은 이상이 있다")
        h, g = adapter.harvest()
        c["harvested"] = True
        self._write(self._r("cultivation.json"), c)
        return self.import_measurements(h, g, origin="VIRTUAL_FARM")

    def import_measurements(self, harvest, gcms, origin: str = "CSV") -> dict:
        """실제 재배를 하면 같은 CSV 형식으로 실측값을 넣는다."""
        self._require("DESIGN", self.design_version)
        if isinstance(harvest, (str, Path)):
            harvest = _read_rows(Path(harvest), HarvestRow)
        if isinstance(gcms, (str, Path)):
            gcms = _read_rows(Path(gcms), GcmsRow)
        self._p(self._r("data")).mkdir(parents=True, exist_ok=True)
        _write_rows(self._p(self._r("data/harvest.csv")), HARVEST_FIELDS, harvest)
        _write_rows(self._p(self._r("data/gcms.csv")), GCMS_FIELDS, gcms)
        self._write(self._r("data/lock_edits.json"), {"compound_mappings": {}, "exclusions": {}, "origin": origin})
        self.audit.append("MEASUREMENTS_IMPORTED", self.actor, origin=origin, harvest_rows=len(harvest),
                          gcms_rows=len(gcms))
        return {"harvest_rows": len(harvest), "gcms_rows": len(gcms), "origin": origin}

    # ------------------------------------------------------------ 7. 데이터 잠금
    def _measurements(self):
        if not self._p(self._r("data/harvest.csv")).exists():
            raise StageError("수확·GC-MS 데이터가 없다")
        return (_read_rows(self._p(self._r("data/harvest.csv")), HarvestRow), _read_rows(self._p(self._r("data/gcms.csv")), GcmsRow),
                self._read(self._r("data/lock_edits.json")))

    def _lock_bundle(self) -> dict:
        h, g, edits = self._measurements()
        mapping, unknown = map_compounds(g, self.catalog, edits["compound_mappings"])
        excluded = set(edits["exclusions"])
        comp = completeness(self.plan, h, g, excluded)
        events = self._cult()["events"]
        return {"data_hash": content_hash({"h": _dump(h), "g": _dump(g)}), "origin": edits.get("origin"),
                "completeness": comp, "compound_mapping": mapping, "unmapped_names": unknown,
                "exclusions": edits["exclusions"], "operation_events": events}

    def lock_data(self) -> Path:
        bundle = self._lock_bundle()
        n = len([r for r in self.reviews() if r.kind == "DATA_LOCK"]) + 1
        self._write(self._r("data/lock_bundle.json"), bundle)
        self._write(self._r("data/lock_version.json"), {"version": n})
        return self._sheet("DATA_LOCK", n, bundle, {
            **bundle, "note": "unmapped_names(미등록 성분명)는 격리되어 분석에서 빠진다. 매핑하려면 "
                              "edits.compound_mappings에 {원래 이름: 성분 ID}를 쓴다. 시료·식물을 빼려면 "
                              "edits.exclusions에 {ID: 사유}를 쓴다"},
            edits_template={"compound_mappings": [{"raw": "", "compound_id": "", "reason": ""}],
                            "exclusions": [{"id": "", "reason": ""}]})

    def lock_version(self) -> int:
        d = self._read(self._r("data/lock_version.json"))
        if d is None:
            raise StageError("데이터 잠금 요청이 없다(lock-data)")
        return d["version"]

    def data_lock(self):
        rec = self.approved("DATA_LOCK", self.lock_version())
        if rec is None:
            raise StageError("DATA_LOCK 승인이 없다")
        return rec

    # ------------------------------------------------------------ 7·8. 기준 데이터·3차 판정·해석
    def analyze(self) -> Path:
        rec = self.data_lock()
        h, g, edits = self._measurements()
        bundle = self._read(self._r("data/lock_bundle.json"))
        if content_hash({"h": _dump(h), "g": _dump(g)}) != bundle["data_hash"]:
            raise StageError("잠근 뒤 데이터가 바뀌었다. 다시 잠근다")
        lock_id = f"LOCK-{rec.version:06d}@v{rec.version}"
        keys = [c.compound_id for c in self.form.target_aroma.compounds]
        report = baseline_report("BASE-R0-001", self.plan, h, g, bundle["compound_mapping"],
                                 set(bundle["exclusions"]), self.catalog, keys, lock_id)
        self._write("baseline_report.json", report)
        self.audit.append("BASELINE_REPORT", "DETERMINISTIC", hash=content_hash(report))

        if not self._p("evidence_db.json").exists():
            raise StageError("3차 판정에는 A 단계 근거 DB가 필요하다")
        table = table_from_json(self._read("evidence_db.json")["evidence_table"])
        feas = assess_stage2("FEA3-001", self.form, self._measured_baseline(report), table, self.catalog, stage=3)
        self._write("feasibility_3.json", [feas])
        self.audit.append("FEASIBILITY_3", "DETERMINISTIC", verdict=feas.verdict)

        draft, check, prov = draft_baseline_interpretation(report, feas, self.client)
        if prov:
            self._log_prov([prov])
        self._write("interpretation.json", {"draft": _dump(draft) if draft else None, "validation": check,
                                            "provenance": _dump(prov) if prov else None,
                                            "status": "VALIDATED" if draft else "NO_DRAFT"})
        return self._sheet("TARGET", 3, self._target3_artifact(), {
            "purpose_form": _dump(self.form), "baseline_report": _dump(report),
            "feasibility_2": self._read("feasibility_2.json"), "feasibility_3": _dump([feas]),
            "interpretation": self._read("interpretation.json"),
            "how_to_decide": "cultivar_decision에 CONFIRM(이 품종으로 진행) / ADJUST_TARGET(목표 조정) / "
                             "STOP(중단)을 쓴다. 판정이 어려움·근거 부족인데 CONFIRM이면 override_feasibility와 "
                             "사유가 필요하다"})

    def _measured_baseline(self, report: BaselineReport) -> CultivarBaseline:
        b = CultivarBaseline(cultivar=report.cultivar, chemotype=report.chemotype, chemotype_estimated=False,
                             kind=ValueKind.MEASURED)
        for c in report.compounds:
            if c.rel_pct_geomean is None:
                continue
            b.values[c.compound_id] = c.rel_pct_geomean
            b.below_lod[c.compound_id] = c.detected_share < 0.5     # 예시: 시료 절반 미만에서 검출
            b.evidence[c.compound_id] = [f"GCMS:{report.data_lock_id}:{c.compound_id}"]
        for k in report.key_compounds:
            if k not in b.values:
                b.trace.append(f"{k}: 0차수 GC-MS에 없음 → 미검출로 본다")
                b.below_lod[k] = True
                b.evidence[k] = [f"GCMS:{report.data_lock_id}:{k}"]
        b.sources = [report.data_lock_id]
        return b

    def _target3_artifact(self) -> dict:
        return {"purpose_form": _dump(self.form), "baseline_report": self._read("baseline_report.json"),
                "feasibility_3": self._read("feasibility_3.json"), "interpretation": self._read("interpretation.json")}

    # ------------------------------------------------------------ 검수 훅
    def _artifact(self, kind: str, version: int):
        if kind == "DESIGN" and version == 1:
            saved, self.run = self.run, ""
            try:
                return _dump(self.plan)
            finally:
                self.run = saved
        if kind == "OPERATION_EVENT":
            c = self._cult()
            ev = c["pending"] if c["pending"] and c["pending"]["version"] == version else None
            if ev is None:
                raise StageError("열린 이상 사건이 아니다")
            return ev
        if kind == "DATA_LOCK":
            if version != self.lock_version():
                raise StageError(f"이 작기의 데이터 잠금 버전은 {self.lock_version()}이다")
            return self._read(self._r("data/lock_bundle.json"))
        if kind == "TARGET" and version == 3:
            return self._target3_artifact()
        return None

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        if kind == "TARGET" and version == 3 and sheet.get("decision") != "REJECTED":
            if sheet.get("cultivar_decision") not in ("CONFIRM", "ADJUST_TARGET", "STOP"):
                raise StageError("cultivar_decision(CONFIRM / ADJUST_TARGET / STOP)이 필요하다")
            if sheet.get("cultivar_decision") != "CONFIRM" and not sheet.get("reason"):
                raise StageError("목표 조정·중단에는 사유가 필요하다")

    def _apply_edits(self, kind: str, edits: dict, reviewer: str) -> str:
        if kind == "DATA_LOCK":
            e = self._read(self._r("data/lock_edits.json"))
            for m in edits.get("compound_mappings", []):
                if not m.get("reason") or not self.catalog.compound_by_name(m["compound_id"]):
                    raise StageError(f"성분명 매핑이 잘못되었다(사전에 있는 성분 ID와 사유 필요): {m}")
                e["compound_mappings"][m["raw"]] = self.catalog.compound_by_name(m["compound_id"]).id
            for x in edits.get("exclusions", []):
                if not x.get("reason"):
                    raise StageError(f"제외에는 사유가 필요하다: {x}")
                e["exclusions"][x["id"]] = f"{x['reason']} ({reviewer})"
            self._write(self._r("data/lock_edits.json"), e)
            bundle = self._lock_bundle()
            self._write(self._r("data/lock_bundle.json"), bundle)
            return content_hash(_dump(bundle))
        return super()._apply_edits(kind, edits, reviewer)

    def status(self) -> dict:
        s = super().status()
        c = self._cult()
        s.update({"5_round0_plan": self._p(self._r("round0_plan.json")).exists(),
                  "DESIGN": bool(self.approved("DESIGN", 1)) if self._p("reviews.json").exists() else False,
                  "6_day": c["day"], "6_pending_event": bool(c["pending"]),
                  "7_data": self._p(self._r("data/harvest.csv")).exists(),
                  "DATA_LOCK": bool(self.approved("DATA_LOCK", 1)) if self._p("reviews.json").exists() else False,
                  "8_baseline_report": self._p("baseline_report.json").exists(),
                  "TARGET_v3": bool(self.approved("TARGET", 3)) if self._p("reviews.json").exists() else False})
        return s
