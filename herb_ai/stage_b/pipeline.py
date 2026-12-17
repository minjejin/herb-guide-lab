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
from itertools import count
from pathlib import Path
from typing import Protocol

from herb_ai.agents.agent3_analysis import draft_baseline_interpretation
from herb_ai.core.hashing import content_hash
from herb_ai.core.quantity import ValueKind
from herb_ai.domain.round0 import (
    Anomaly, BaselineReport, CorrectionProposal, GcmsRow, HarvestRow, Reading, Round0Input, Round0Plan,
)
from herb_ai.feasibility.assess import CultivarBaseline, assess_stage2
from herb_ai.stage_a.pipeline import StageA, StageError, _dump, table_from_json
from herb_ai.stage_b.analysis import (
    baseline_report, completeness, map_compounds, target_row_gaps, validate_measurements,
)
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
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        if not headers or len(set(headers)) != len(headers):
            raise ValueError(f"{path.name}의 열 이름이 없거나 중복되었다")
        for r in reader:
            if None in r or None in r.values():
                raise ValueError(f"{path.name}의 {reader.line_num}행 열 수가 맞지 않는다")
            out.append(model.model_validate({k: (None if v == "" else v) for k, v in r.items()}))
    return out


class StageB(StageA):
    # 재배 실행 범위(C 단계 이식, 2026-12-12). 0차수는 접두어 없이 프로젝트 폴더를 쓰고 DESIGN v1으로 승인한다.
    # C 단계 작기는 stage_c.pipeline.RunScope가 run_dir("c/run<k>/"), DESIGN v2, 이상 사건 번호 시작값을 바꾼다.
    run_dir: str = ""
    design_version: int = 1
    event_base: int = 0

    def _r(self, name: str) -> str:
        return f"{self.run_dir}{name}"

    def _write(self, name: str, data) -> None:
        self._p(name).parent.mkdir(parents=True, exist_ok=True)
        super()._write(name, data)

    # ------------------------------------------------------------ 5. 설계
    def submit_round0(self, inp: Round0Input | dict) -> Path:
        self._require("TARGET", 2)
        if self._cult()["started"]:
            raise StageError("시작한 작기의 계획은 변경할 수 없다")
        inp = Round0Input.model_validate(_dump(inp))
        try:
            plan = make_plan("PLAN-R0-001", self.form, inp)
        except DesignError as e:
            raise StageError(f"0차수 계획을 만들 수 없다: {e}") from None
        lab = None
        if self.run_dir == "":                 # 0차수(C 작기 범위는 이미 1차수 설계를 통과했다)
            lab = self._lab_testable(table_from_json(self._approved_db()["evidence_table"]), inp)
            if lab["checked"] and not lab["testable"]:
                # 2026-12-17 실제 운영 사례: 0차수 재배·잠금·3차 판정을 마친 뒤 1차수 설계에서야 막혔다
                self.audit.append("ROUND0_PLAN_REFUSED", "DETERMINISTIC", not_testable=lab["not_testable"])
                raise StageError("0차수 계획을 만들지 않는다: 1차수로 시험할 수 있는 요인이 없어 0차수 재배 뒤 1차수 "
                                 f"설계에서 막힌다. 요인별 사유: {lab['not_testable']}. {lab['note']}")
        self._write(self._r("round0_plan.json"), plan)
        self.audit.append("ROUND0_PLAN", "DETERMINISTIC", hash=content_hash(plan))
        summary = {"plan": _dump(plan), "design_trace": plan.design_trace}
        if lab is not None:
            summary["lab_testable_factors"] = lab
        return self._sheet("DESIGN", 1, None, summary)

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
        design = self._require("DESIGN", self.design_version)
        c = self._cult()
        adapter.start(self.plan)
        if not c["started"]:
            self.export_config()
            c.update(started=True, design_review_id=design.review_id)
            self._write(self._r("cultivation.json"), c)
            self.audit.append("CULTIVATION_STARTED", self.actor, plan_id=self.plan.plan_id)

    def _open_event(self, c: dict, anomaly: dict, remaining: list[dict]) -> dict:
        seq = self.event_base + len(c["events"]) + 1
        if seq >= self.event_base + 100:   # 번호 범위: 0차수 1~99, 1차수 작기 k는 k×100+1~k×100+99
            raise StageError("한 작기의 이상 사건이 99건을 넘었다. 재배를 멈추고 연구원이 시설을 점검한다")
        prop = propose_correction(Anomaly.model_validate(anomaly), f"COR-{seq:04d}")
        ev = {"version": seq, "anomaly": anomaly, "proposal": _dump(prop), "other_anomalies": remaining}
        c["pending"] = ev
        self._write(self._r("cultivation.json"), c)
        self.audit.append("ANOMALY", "DETERMINISTIC", **anomaly)
        sheet = self._sheet("OPERATION_EVENT", seq, ev, {
            **ev, "note": "현재 보정안만 검수한다. 같은 날 다른 이상은 이어서 검수한다. "
                          "거부하면 해당 보정 없이 계속하고 결정은 데이터에 남긴다"})
        return {"status": "ANOMALY", "day": c["day"], "sheet": str(sheet)}

    def run_days(self, adapter: CultivationAdapter, days: int | None = None) -> dict:
        """하루씩 진행한다. 이상이 생기면 OPERATION_EVENT 검수지를 만들고 멈춘다.
        승인된 보정안은 다음 진행 전에 어댑터에 적용한다(가상 시설만)."""
        self._require("DESIGN", self.design_version)
        if days is not None and days < 0:
            raise StageError("진행 일수는 음수일 수 없다")
        plan, c = self.plan, self._cult()
        if not c["started"]:
            raise StageError("재배를 시작하지 않았다(start)")
        if c["pending"]:
            ev = c["pending"]
            rec = self._decision("OPERATION_EVENT", ev["version"])
            if rec is None:
                return {"status": "WAITING_REVIEW", "sheet": str(self.sheet_path("OPERATION_EVENT", ev["version"]))}
            if rec.artifact_hash != content_hash(ev):
                raise StageError("검수 뒤 이상 사건이나 보정안이 바뀌었다")
            if rec.decision in ("APPROVED", "APPROVED_WITH_EDITS"):
                adapter.apply_correction(CorrectionProposal.model_validate(ev["proposal"]))
                ev["applied_day"] = c["day"]
            ev["decision"] = rec.decision
            remaining = ev.pop("other_anomalies", [])
            c["events"].append(ev)
            c["pending"] = None
            self.audit.append("CORRECTION_" + ("APPLIED" if rec.decision != "REJECTED" else "REJECTED"),
                              "DETERMINISTIC", anomaly_id=ev["anomaly"]["anomaly_id"], day=c["day"])
            if remaining:
                return self._open_event(c, remaining[0], remaining[1:])
            self._write(self._r("cultivation.json"), c)
        mon = Monitor(plan, c["monitor"])
        end = plan.duration_days if days is None else min(plan.duration_days, c["day"] + days)
        ids = count(self.event_base + len(c["events"]) + 1)
        while c["day"] < end:
            readings = adapter.step_day()
            if not readings or any(r.day != c["day"] + 1 for r in readings):
                raise StageError("가상 재배 시설과 프로젝트의 재배 날짜가 일치하지 않는다")
            c["day"] += 1
            with self._p(self._r("readings.jsonl")).open("a", encoding="utf-8") as f:
                for r in readings:
                    f.write(r.model_dump_json() + "\n")
            anomalies = mon.check(readings, lambda: f"ANO-{next(ids):04d}")
            if anomalies:
                c["monitor"] = mon.state()
                return self._open_event(c, _dump(anomalies[0]), _dump(anomalies[1:]))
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
        self._require("DESIGN", self.design_version)
        if c["harvested"]:
            raise StageError("이미 수확한 작기다")
        if not c["started"] or c["day"] < self.plan.duration_days or c["pending"]:
            raise StageError("작기가 끝나지 않았거나 처리하지 않은 이상이 있다")
        h, g = adapter.harvest()
        result = self.import_measurements(h, g, origin="VIRTUAL_FARM")
        c["harvested"] = True
        self._write(self._r("cultivation.json"), c)
        return result

    def import_measurements(self, harvest, gcms, origin: str = "CSV") -> dict:
        """실제 재배를 하면 같은 CSV 형식으로 실측값을 넣는다."""
        design = self._require("DESIGN", self.design_version)
        c = self._cult()
        if c["started"] and (c["pending"] or c["day"] < self.plan.duration_days):
            raise StageError("재배 중이거나 아직 검수하지 않은 이상이 있다")
        try:
            if isinstance(harvest, (str, Path)):
                harvest = _read_rows(Path(harvest), HarvestRow)
            else:
                harvest = [HarvestRow.model_validate(_dump(row)) for row in harvest]
            if isinstance(gcms, (str, Path)):
                gcms = _read_rows(Path(gcms), GcmsRow)
            else:
                gcms = [GcmsRow.model_validate(_dump(row)) for row in gcms]
            mapping, _ = map_compounds(gcms, self.catalog, {})
            validate_measurements(self.plan, harvest, gcms, mapping, set())
        except (ValueError, OSError, csv.Error) as exc:
            raise StageError(f"측정 자료를 등록할 수 없다: {exc}") from exc
        self._p(self._r("data")).mkdir(parents=True, exist_ok=True)
        _write_rows(self._p(self._r("data/harvest.csv")), HARVEST_FIELDS, harvest)
        _write_rows(self._p(self._r("data/gcms.csv")), GCMS_FIELDS, gcms)
        revision = self._read(self._r("data/lock_edits.json"), {}).get("revision", 0) + 1
        self._write(self._r("data/lock_edits.json"), {"compound_mappings": {}, "exclusions": {}, "origin": origin,
                                              "design_review_id": design.review_id, "revision": revision})
        self.audit.append("MEASUREMENTS_IMPORTED", self.actor, origin=origin, harvest_rows=len(harvest),
                          gcms_rows=len(gcms))
        return {"harvest_rows": len(harvest), "gcms_rows": len(gcms), "origin": origin}

    # ------------------------------------------------------------ 7. 데이터 잠금
    def _measurements(self):
        try:
            return (_read_rows(self._p(self._r("data/harvest.csv")), HarvestRow),
                    _read_rows(self._p(self._r("data/gcms.csv")), GcmsRow), self._read(self._r("data/lock_edits.json"), {}))
        except (OSError, ValueError, csv.Error) as exc:
            raise StageError(f"수확·GC-MS 결과 파일을 확인한다: {exc}") from exc

    def _lock_bundle(self, version: int, changes: dict | None = None) -> dict:
        design = self._require("DESIGN", self.design_version)
        h, g, edits = self._measurements()
        if changes is not None:
            edits = changes
        if edits.get("design_review_id") != design.review_id:
            raise StageError("현재 승인한 계획에 맞는 측정 자료를 등록한다")
        mapping, unknown = map_compounds(g, self.catalog, edits["compound_mappings"])
        excluded = set(edits["exclusions"])
        try:
            validate_measurements(self.plan, h, g, mapping, excluded)
        except ValueError as exc:
            raise StageError(str(exc)) from exc
        comp = completeness(self.plan, h, g, excluded)
        comp["mapped_samples"] = len({r.sample_id for r in g if r.plant_id not in excluded
                                      and r.sample_id not in excluded and r.compound_raw in mapping})
        gaps = target_row_gaps(self.plan, g, mapping, excluded,
                               [c.compound_id for c in self.form.target_aroma.compounds])
        return {"version": version, "design_review_id": design.review_id, "revision": edits["revision"],
                "data_hash": content_hash({"h": _dump(h), "g": _dump(g)}), "origin": edits.get("origin"),
                "completeness": comp, "compound_mapping": mapping, "unmapped_names": unknown,
                "target_row_gaps": gaps,
                "exclusions": edits["exclusions"], "operation_events": self._cult()["events"]}

    def lock_data(self) -> Path:
        previous = self._read(self._r("data/lock_bundle.json"), {}).get("version", 0)
        last_review = max((r.version for r in self.reviews() if r.kind == "DATA_LOCK"), default=0)
        opened = max((int(x.stem.rsplit("_v", 1)[1]) for x in self._p("reviews").glob("DATA_LOCK_v*.json")),
                     default=0)
        n = max(previous, last_review, opened) + 1
        bundle = self._lock_bundle(n)
        self._write(self._r("data/lock_bundle.json"), bundle)
        return self._sheet("DATA_LOCK", n, bundle, {
            **bundle, "note": "target_row_gaps(목표 성분 행이 하나도 없는 선반)가 있으면 그 성분은 미검출로 처리된다. "
                              "실제 미검출이면 reason에 그렇게 적고 승인하고, 이름 매핑이 빠졌으면 compound_mappings로 "
                              "고친다. unmapped_names(미등록 성분명)는 격리되어 분석에서 빠진다. 매핑하려면 "
                              "edits.compound_mappings에 {원래 이름: 성분 ID}를 쓴다. 시료·식물을 빼려면 "
                              "edits.exclusions에 {ID: 사유}를 쓴다"},
            edits_template={"compound_mappings": [{"raw": "", "compound_id": "", "reason": ""}],
                            "exclusions": [{"id": "", "reason": ""}]})

    def lock_version(self) -> int | None:
        return self._read(self._r("data/lock_bundle.json"), {}).get("version")

    def data_lock(self):
        version = self.lock_version()
        rec = self.approved("DATA_LOCK", version) if version else None
        if rec is None:
            raise StageError("DATA_LOCK 승인이 없다")
        return rec

    def _snapshot(self, rec) -> dict:
        snapshot = self._read(self._r(f"data/locks/v{rec.version}.json"))
        if not snapshot or content_hash(snapshot.get("bundle")) != rec.artifact_hash:
            raise StageError("승인한 잠금 버전의 기록이 없다")
        if content_hash(snapshot.get("rows")) != snapshot["bundle"]["data_hash"]:
            raise StageError("잠근 뒤 데이터가 바뀌었다. 다시 잠근다")
        return snapshot

    # ------------------------------------------------------------ 7·8. 기준 데이터·3차 판정·해석
    def analyze(self) -> Path:
        rec = self.data_lock()
        db = self._approved_db()
        snapshot = self._snapshot(rec)
        bundle = snapshot["bundle"]
        h = [HarvestRow.model_validate(row) for row in snapshot["rows"]["h"]]
        g = [GcmsRow.model_validate(row) for row in snapshot["rows"]["g"]]
        lock_id = f"LOCK-{rec.version:06d}@v{rec.version}"
        keys = [c.compound_id for c in self.form.target_aroma.compounds]
        report = baseline_report("BASE-R0-001", self.plan, h, g, bundle["compound_mapping"],
                                 set(bundle["exclusions"]), self.catalog, keys, lock_id)
        self._write("baseline_report.json", report)
        self.audit.append("BASELINE_REPORT", "DETERMINISTIC", hash=content_hash(report))

        table = table_from_json(db["evidence_table"])
        lab = self._lab_testable(table, self.plan)
        feas = assess_stage2("FEA3-001", self.form, self._measured_baseline(report), table, self.catalog, stage=3,
                             lab_factors=set(lab["testable"]) if lab["checked"] else None)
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
            "lab_testable_factors": lab, "interpretation": self._read("interpretation.json"),
            "how_to_decide": "cultivar_decision에 CONFIRM(이 품종으로 진행) / ADJUST_TARGET(목표 조정) / "
                             "STOP(중단)을 쓴다. 판정이 어려움·근거 부족인데 CONFIRM이면 override_feasibility와 "
                             "사유가 필요하다"})

    def _measured_baseline(self, report: BaselineReport) -> CultivarBaseline:
        b = CultivarBaseline(cultivar=report.cultivar, chemotype=report.chemotype, chemotype_estimated=False,
                             kind=ValueKind.MEASURED)
        for c in report.compounds:
            if c.rel_pct_geomean is not None:
                b.values[c.compound_id] = c.rel_pct_geomean
            b.below_lod[c.compound_id] = c.detected_share < 0.5  # 예시 기준
            b.evidence[c.compound_id] = [f"GCMS:{report.data_lock_id}:{c.compound_id}"]
        for k in report.key_compounds:
            if k not in b.below_lod:
                b.trace.append(f"{k}: 0차수 GC-MS 측정 기록 없음 → 미검출 여부 판단 보류")
        b.sources = [report.data_lock_id]
        return b

    def _target3_artifact(self) -> dict:
        return {"lock_review_id": self.data_lock().review_id,
                "purpose_form": _dump(self.form), "baseline_report": self._read("baseline_report.json"),
                "feasibility_3": self._read("feasibility_3.json"), "interpretation": self._read("interpretation.json")}

    # ------------------------------------------------------------ 검수 훅
    def approved(self, kind: str, version: int | None = None):
        rec = super().approved(kind, version)
        if not rec or (kind not in ("DESIGN", "DATA_LOCK") and (kind, rec.version) != ("TARGET", 3)):
            return rec
        try:
            if (kind == "DESIGN" and rec.version == self.design_version and self._cult()["started"]
                    and self._cult().get("design_review_id") != rec.review_id):
                return None
            if rec.artifact_hash != self._current_artifact_hash(kind, rec.version):
                return None
            if kind == "DATA_LOCK":
                self._snapshot(rec)
        except (StageError, ValueError):
            return None
        return rec

    def apply_review(self, kind: str, version: int):
        rec = super().apply_review(kind, version)
        if kind == "DATA_LOCK" and rec.decision != "REJECTED":
            h, g, _ = self._measurements()
            self._p(self._r("data/locks")).mkdir(parents=True, exist_ok=True)
            self._write(self._r(f"data/locks/v{version}.json"), {"bundle": self._read(self._r("data/lock_bundle.json")),
                                                       "rows": {"h": h, "g": g}})
        return rec

    def _artifact(self, kind: str, version: int):
        if kind == "DESIGN" and version == 1:
            target = self._require("TARGET", 2)
            return {"target_review_id": target.review_id, "plan": _dump(self.plan)}
        if kind == "OPERATION_EVENT":
            self._require("DESIGN", self.design_version)
            c = self._cult()
            ev = c["pending"] if c["pending"] and c["pending"]["version"] == version else None
            if ev is None:
                raise StageError("열린 이상 사건이 아니다")
            return ev
        if kind == "DATA_LOCK":
            bundle = self._lock_bundle(version)
            if bundle != self._read(self._r("data/lock_bundle.json")):
                raise StageError("잠금 검수지를 만든 뒤 데이터나 버전이 바뀌었다. 현재 자료로 다시 잠근다")
            return bundle
        if kind == "TARGET" and version == 3:
            return self._target3_artifact()
        return None

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        if kind == "DESIGN" and version == 1 and self._cult()["started"]:
            raise StageError("작기 중에는 계획을 다시 승인할 수 없다")
        if kind == "OPERATION_EVENT":
            ev = self._cult()["pending"]
            a = Anomaly.model_validate(ev["anomaly"])
            shelf = a.scope if a.scope in {s.shelf_id for s in self.plan.layout.shelves} else None
            if (self.plan.setpoint_for(a.variable, shelf) != a.setpoint
                    or ev["proposal"] != _dump(propose_correction(a, f"COR-{version:04d}"))):
                raise StageError("승인 설정값으로 되돌리는 보정안만 허용한다")
        if kind == "DATA_LOCK":
            if self._decision(kind, version):
                raise StageError("이미 검수한 잠금 버전이다. 수정하려면 다시 잠근다")
            comp = self._read(self._r("data/lock_bundle.json"))["completeness"]
            if sheet["decision"] == "APPROVED" and not comp["mapped_samples"]:
                raise StageError("분석 가능한 시료가 없다. 성분명 매핑과 제외 대상을 확인한다")
            gaps = self._read(self._r("data/lock_bundle.json")).get("target_row_gaps") or []
            if (sheet["decision"] in ("APPROVED", "APPROVED_WITH_EDITS") and gaps
                    and not any((sheet.get("edits") or {}).values())
                    and not (sheet.get("reason") or "").strip()):
                raise StageError(f"목표 성분 행이 하나도 없는 선반이 있다: {gaps}. 실제 미검출이면 reason에 적고 승인하고, "
                                 "이름 매핑이 빠졌으면 edits.compound_mappings로 고친다")
            edits = sheet.get("edits") or {}
            if set(edits) - {"compound_mappings", "exclusions"}:
                raise StageError("잠금 수정 항목을 확인한다")
            for rows in edits.values():
                if not isinstance(rows, list):
                    raise StageError("잠금 수정 항목은 목록으로 쓴다")
                for row in rows:
                    reason = row.get("reason") if isinstance(row, dict) else None
                    if not isinstance(reason, str) or not reason.strip():
                        raise StageError("잠금 수정 항목마다 사유가 필요하다")
        if kind == "TARGET" and version == 3 and sheet.get("decision") != "REJECTED":
            if sheet.get("cultivar_decision") not in ("CONFIRM", "ADJUST_TARGET", "STOP"):
                raise StageError("cultivar_decision(CONFIRM / ADJUST_TARGET / STOP)이 필요하다")
            if sheet.get("cultivar_decision") != "CONFIRM" and not sheet.get("reason"):
                raise StageError("목표 조정·중단에는 사유가 필요하다")

    def _apply_edits(self, kind: str, edits: dict, reviewer: str) -> str:
        if kind == "DATA_LOCK":
            h, g, e = self._measurements()
            raw_names = {r.compound_raw for r in g}
            ids = {r.plant_id for r in h} | {r.sample_id for r in g}
            for m in edits.get("compound_mappings", []):
                name = m.get("compound_id")
                compound = self.catalog.compound_by_name(name) if isinstance(name, str) else None
                if not compound or m.get("raw") not in raw_names:
                    raise StageError("측정 자료의 원래 이름과 사전에 있는 성분 ID가 필요하다")
                e["compound_mappings"][m["raw"]] = compound.id
            for x in edits.get("exclusions", []):
                if x.get("id") not in ids:
                    raise StageError("측정 자료에 없는 제외 대상이다")
                e["exclusions"][x["id"]] = f"{x['reason']} ({reviewer})"
            version = self._read(self._r("data/lock_bundle.json"))["version"]
            bundle = self._lock_bundle(version, e)
            if not bundle["completeness"]["mapped_samples"]:
                raise StageError("수정 후 분석 가능한 시료가 남지 않는다")
            self._write(self._r("data/lock_edits.json"), e)
            self._write(self._r("data/lock_bundle.json"), bundle)
            return content_hash(_dump(bundle))
        return super()._apply_edits(kind, edits, reviewer)

    def _has_lock(self) -> bool:
        try:
            return bool(self.data_lock())
        except StageError:
            return False

    def status(self) -> dict:
        s = super().status()
        c = self._cult()
        s.update({"5_round0_plan": self._p(self._r("round0_plan.json")).exists(),
                  "DESIGN": bool(self.approved("DESIGN", 1)) if self._p("reviews.json").exists() else False,
                  "6_day": c["day"], "6_pending_event": bool(c["pending"]),
                  "7_data": self._p(self._r("data/harvest.csv")).exists(),
                  "DATA_LOCK": self._has_lock() if self._p("reviews.json").exists() else False,
                  "8_baseline_report": self._p("baseline_report.json").exists(),
                  "TARGET_v3": bool(self.approved("TARGET", 3)) if self._p("reviews.json").exists() else False})
        return s
