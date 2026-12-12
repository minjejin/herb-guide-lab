"""C 단계(1차수: 요인 선별 = 대표 논문 조건 재현) 흐름. 단계안 3장 C 9~12번, 설계 docs/decisions/stage_c_design.md.

9.  에이전트1 요인 후보 → Python 필터·순위·처리 수준·교차 배치 → 에이전트2 수정안·예상 결과 → [DESIGN v2]
10. 작기마다(use_run) B 단계와 같은 실행·감시·수확·[DATA_LOCK]. 선반별 처리 설정값만 다르다
11. Python 효과·재현·바람직도·예상 채점 → 에이전트3 판정 기록 초안 → [INTERPRETATION]
12. Python 근거 비중 갱신(별도 층) → [EVIDENCE_TABLE v2] → 근거 DB v2
"""
from __future__ import annotations

import json
from pathlib import Path

from herb_ai.agents.agent1_research import propose_factor_candidates
from herb_ai.agents.agent2_decision import propose_modifications
from herb_ai.agents.agent3_analysis import draft_judgments
from herb_ai.core.audit import utcnow
from herb_ai.core.hashing import content_hash
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.round0 import GcmsRow, HarvestRow, Round0Input
from herb_ai.domain.round1 import Round1Design, Round1Input, Round1Report
from herb_ai.stage_a.pipeline import StageError, _dump, table_from_json, table_to_json
from herb_ai.stage_b.analysis import map_compounds
from herb_ai.stage_b.design import make_plan
from herb_ai.stage_b.pipeline import StageB
from herb_ai.stage_c.analysis import analyze_condition
from herb_ai.stage_c.evidence_update import apply_lab_layer
from herb_ai.stage_c.select import crossover_runs, deterministic_expectations, lab_range, select_conditions


class StageC(StageB):
    # ------------------------------------------------------------ 9. 설계
    def _round0_plan(self):
        saved, self.run = self.run, ""
        try:
            return self.plan
        finally:
            self.run = saved

    def _evidence_table(self, version: int = 1):
        name = "evidence_db.json" if version == 1 else "evidence_db.v2.json"
        d = self._read(name)
        if d is None:
            raise StageError(f"근거 DB(버전 {version})가 없다")
        return table_from_json(d["evidence_table"])

    def propose_round1(self, inp: Round1Input | dict) -> Path:
        rec = self.approved("TARGET", 3)
        if rec is None:
            raise StageError("TARGET v3(0차수 판정과 품종 결정) 승인이 없다")
        if rec.cultivar_decision != "CONFIRM":
            raise StageError(f"0차수 결정이 {rec.cultivar_decision}이라 1차수를 진행하지 않는다")
        inp = Round1Input.model_validate(_dump(inp))
        self._write("round1_input.json", inp)
        r0 = self._round0_plan()
        table = self._evidence_table()
        feas = FeasibilityAssessment.model_validate(self._read("feasibility_3.json")[0])
        cands, cand_check, prov1 = propose_factor_candidates(table, feas, self.client)
        conds, not_tested = select_conditions(cands, table, self.catalog, self.form, r0.setpoints, feas, inp)
        if not conds:
            raise StageError(f"시험할 수 있는 조건이 없다: {not_tested}")
        runs = crossover_runs(conds, [s.shelf_id for s in r0.layout.shelves], inp)
        keys = [c.compound_id for c in self.form.target_aroma.compounds] + ["FRESH_WEIGHT"]
        ref = deterministic_expectations(conds, table, keys)
        ranges = {c.condition_id: (lab_range(self.form, c.setpoint_key).lo, lab_range(self.form, c.setpoint_key).hi)
                  for c in conds}
        mods, exps, a2_check, prov2 = propose_modifications(conds, ranges, ref, keys,
                                                            {b.bundle_id: b for b in table.bundles}, self.client)
        self._log_prov([p for p in (prov1, prov2) if p])
        design = Round1Design(
            design_id="DSN-R1-001", project_id=self.form.project_id, conditions=conds, runs=runs,
            not_tested=not_tested + [{"candidate_check": cand_check}], candidates=cands, modifications=mods,
            expected=ref + exps, seed=inp.seed,
            trace=[f"교차 설계: 조건 {len(conds)}개 × {inp.runs_per_condition}작기 = {len(runs)}작기(상한 {inp.max_runs})",
                   f"에이전트2 수정안 {len(mods)}개(검증에서 버린 것 {len(a2_check['removed'])}개), "
                   f"예상 결과 결정론 {len(ref)}개 + 에이전트2 {len(exps)}개. 실행 전 등록",
                   "선반×작기 상호작용은 없다고 가정한다(설계안 3장)"])
        self._write("round1_design.json", design)
        self.audit.append("ROUND1_DESIGN", "DETERMINISTIC", hash=content_hash(design),
                          expected_hash=content_hash(_dump(design.expected)))
        return self._sheet("DESIGN", 2, design, {
            "design": _dump(design), "agent2_check": a2_check,
            "note": "에이전트2 수정안을 쓰려면 edits.accept_modifications에 수정안 ID를 쓴다(기본은 쓰지 않음). "
                    "예상 결과는 이 승인과 함께 등록되어 결과를 본 뒤 바꿀 수 없다"},
            edits_template={"accept_modifications": [{"modification_id": "", "reason": ""}]})

    @property
    def design(self) -> Round1Design:
        d = self._read("round1_design.json")
        if d is None:
            raise StageError("1차수 설계가 없다")
        return Round1Design.model_validate(d)

    # ------------------------------------------------------------ 10. 작기 실행
    def use_run(self, run_no: int) -> None:
        """작기 k의 실행 범위로 바꾼다. 처음이면 그 작기의 계획서를 만든다."""
        self._require("DESIGN", 2)
        design = self.design
        run = next((r for r in design.runs if r.run_no == run_no), None)
        if run is None:
            raise StageError(f"작기 {run_no}가 설계에 없다")
        self.run, self.design_version, self.event_base = "", 2, run_no * 100
        r0 = self._round0_plan()
        self.run = run.run_dir
        if self._read(self._r("round0_plan.json")) is None:
            inp = self._read("round1_input.json")
            cond = next(c for c in design.conditions if c.condition_id == run.condition_id)
            base = Round0Input(cultivar=r0.cultivar, duration_days=inp.get("duration_days") or r0.duration_days,
                               setpoints=r0.setpoints, layout=r0.layout,
                               protocol=Round1Input.model_validate(inp).protocol or r0.protocol, bands=r0.bands,
                               replicate_target=r0.replicate_target, seed=design.seed + run_no)
            plan = make_plan(f"PLAN-R1-RUN{run_no}", self.form, base).model_copy(update={
                "shelf_setpoints": {run.treatment_shelf: {cond.setpoint_key: cond.treatment_value}},
                "run_label": f"1차수 작기 {run_no}: {cond.condition_id}({cond.factor_code}) 처리={run.treatment_shelf}, "
                             f"대조={run.control_shelf}"})
            plan.design_trace.append(plan.run_label)
            self._write(self._r("round0_plan.json"), plan)
            self.audit.append("RUN_PLAN", "DETERMINISTIC", run=run_no, hash=content_hash(plan))

    def _run_data(self, run_no: int):
        self.use_run(run_no)
        rec = self.data_lock()
        if rec is None:
            raise StageError(f"작기 {run_no}의 DATA_LOCK 승인이 없다")
        h, g, _ = self._measurements()
        bundle = self._read(self._r("data/lock_bundle.json"))
        return h, g, bundle, rec

    # ------------------------------------------------------------ 11. 분석·판정
    def analyze_round1(self) -> Path:
        design = self.design
        inp = Round1Input.model_validate(self._read("round1_input.json"))
        table = self._evidence_table()
        f = self.catalog.rules.feasibility
        lod_sub = f.below_lod_relative_pct * f.lod_replacement_factor
        results, locks, warnings = [], [], []
        for cond in design.conditions:
            rows, planned = [], 0
            runs = [r for r in design.runs if r.condition_id == cond.condition_id]
            for idx, run in enumerate(runs):
                try:
                    h, g, bundle, rec = self._run_data(run.run_no)
                except StageError as e:
                    raise StageError(f"작기 {run.run_no}: {e}") from None
                locks.append(f"LOCK-{rec.version:06d}@v{rec.version}")
                plan = self.plan
                planned += len(plan.gcms_samples)
                rows += self._plant_rows(plan, h, g, bundle, run, idx, lod_sub)
            self.run = ""
            results.append(analyze_condition(cond.condition_id, rows, design, table, self.form, inp, planned,
                                             lod_sub))
        self.run = ""
        if any(r.hold_reason for r in results):
            warnings.append("시료가 모자라 판단을 보류한 조건이 있다")
        warnings.append("교차 2작기: 선반×작기 상호작용이 없다고 가정한 추정이다(설계안 3·4장)")
        report = Round1Report(report_id="RPT-R1-001", project_id=self.form.project_id, design_id=design.design_id,
                              results=results, data_lock_ids=locks, warnings=warnings,
                              method_trace=["효과: 식물 단위 log, 처리+선반+작기 최소제곱, 95% 신뢰구간(t 근사)",
                                            "핵심 성분은 상대 조성(%), 생체중은 주당 g",
                                            "바람직도: 향 점수 0 = 대조군 거리 × "
                                            f"{inp.desirability['aroma_ref_multiple']}, 수량 점수 1 = 대조군 × "
                                            f"{inp.desirability['yield_ref_ratio']}(예시)"])
        self._write("round1_report.json", report)
        self.audit.append("ROUND1_REPORT", "DETERMINISTIC", hash=content_hash(report),
                          judgments={r.condition_id: r.judgment for r in results})
        recs, check, prov = draft_judgments(report, {b for c in design.conditions for b in c.bundle_ids}, self.client)
        if prov:
            self._log_prov([prov])
        self._write("round1_judgments.json", {"records": _dump(recs), "validation": check,
                                              "provenance": _dump(prov) if prov else None,
                                              "status": "VALIDATED" if recs else "NO_DRAFT"})
        return self._sheet("INTERPRETATION", 1, self._interp_artifact(), {
            "report": _dump(report), "judgments": self._read("round1_judgments.json"),
            "note": "판정(POSITIVE/NEGATIVE/UNDETERMINED)은 Python이 계산했다. 에이전트3 기록은 설명 초안이다"})

    def _plant_rows(self, plan, h: list[HarvestRow], g: list[GcmsRow], bundle, run, idx: int, lod_sub: float):
        mapping, _ = map_compounds(g, self.catalog, bundle["compound_mapping"])
        excl = set(bundle["exclusions"])
        conc: dict[str, dict[str, float]] = {}
        for x in g:
            if x.plant_id in excl or x.sample_id in excl or x.compound_raw not in mapping:
                continue
            lod = x.lod or 0.0
            v = x.conc if (x.conc is not None and x.conc >= lod) else lod * 0.5
            conc.setdefault(x.plant_id, {}).setdefault(mapping[x.compound_raw], 0.0)
            conc[x.plant_id][mapping[x.compound_raw]] += v
        shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
        first_shelf = plan.layout.shelves[0].shelf_id
        rows = []
        for x in h:
            if x.plant_id in excl:
                continue
            c = conc.get(x.plant_id, {})
            tot = sum(c.values())
            rel = {k: v / tot * 100 for k, v in c.items()} if tot > 0 else {}
            sh = shelf_of[x.plant_id]
            rows.append({"run": run.run_no, "plant_id": x.plant_id, "shelf": sh,
                         "T": 1 if sh == run.treatment_shelf else 0, "S": 0 if sh == first_shelf else 1,
                         "R": idx, "fw": x.fresh_weight_g, "rel": rel})
        return rows

    def _interp_artifact(self) -> dict:
        return {"report": self._read("round1_report.json"), "judgments": self._read("round1_judgments.json")}

    # ------------------------------------------------------------ 12. 근거 비중 갱신
    def update_evidence(self) -> Path:
        self._require("INTERPRETATION", 1)
        report = Round1Report.model_validate(self._read("round1_report.json"))
        new, layer = apply_lab_layer(self._evidence_table(), report)
        self._write("evidence_table.v2.json", {"table": table_to_json(new), "lab_layer": layer})
        return self._sheet("EVIDENCE_TABLE", 2, self._read("evidence_table.v2.json"), {
            "lab_layer": layer, "note": "문헌 규칙표 결과는 그대로 두고 연구실 재현 결과를 별도 층으로 얹었다"})

    def save_evidence_db_v2(self) -> Path:
        self._require("EVIDENCE_TABLE", 2)
        v1 = self._read("evidence_db.json")
        v2 = self._read("evidence_table.v2.json")
        db = dict(v1, saved_at=utcnow(), version=2, supersedes="evidence_db.json",
                  evidence_table=v2["table"], lab_layer=v2["lab_layer"],
                  approval=_dump(self.approved("EVIDENCE_TABLE", 2)))
        self._write("evidence_db.v2.json", db)
        self.audit.append("EVIDENCE_DB_SAVED", "DETERMINISTIC", version=2, hash=content_hash(db))
        return self._p("evidence_db.v2.json")

    # ------------------------------------------------------------ 검수 훅
    def apply_review(self, kind: str, version: int):
        self._cur_version = version
        return super().apply_review(kind, version)

    def _artifact(self, kind: str, version: int):
        if kind == "DESIGN" and version == 2:
            return _dump(self.design)
        if kind == "INTERPRETATION":
            return self._interp_artifact()
        if kind == "EVIDENCE_TABLE" and version == 2:
            return self._read("evidence_table.v2.json")
        return super()._artifact(kind, version)

    def _apply_edits(self, kind: str, edits: dict, reviewer: str) -> str:
        v = getattr(self, "_cur_version", 1)
        if kind == "DESIGN" and v == 2:
            d = self.design
            mods = {m.modification_id: m for m in d.modifications}
            conds = {c.condition_id: c for c in d.conditions}
            accepted = []
            for a in edits.get("accept_modifications", []):
                m = mods.get(a.get("modification_id"))
                if m is None or not a.get("reason"):
                    raise StageError(f"수정안 선택이 잘못되었다(ID와 사유 필요): {a}")
                c = conds[m.condition_id]
                r = lab_range(self.form, c.setpoint_key)
                if not (r.lo <= m.proposed_value <= r.hi):
                    raise StageError("수정안이 연구실 범위 밖이다")   # 수정 승인 재검증
                conds[m.condition_id] = c.model_copy(update={
                    "treatment_value": m.proposed_value, "modified_by": m.modification_id,
                    "trace": c.trace + [f"에이전트2 수정안 {m.modification_id} 채택({reviewer}): {a['reason']}"]})
                accepted.append(m.modification_id)
            d = d.model_copy(update={"conditions": [conds[c.condition_id] for c in d.conditions],
                                     "accepted_modifications": accepted})
            self._write("round1_design.json", d)
            return content_hash(_dump(d))
        if kind in ("INTERPRETATION",) or (kind == "EVIDENCE_TABLE" and v == 2):
            raise StageError(f"{kind}에는 수정 항목이 없다. 거부하고 사유를 남긴다")
        return super()._apply_edits(kind, edits, reviewer)

    def status(self) -> dict:
        s = super().status()
        has = self._p("reviews.json").exists()
        s.update({"9_round1_design": self._p("round1_design.json").exists(),
                  "DESIGN_v2": bool(self.approved("DESIGN", 2)) if has else False,
                  "11_round1_report": self._p("round1_report.json").exists(),
                  "INTERPRETATION": bool(self.approved("INTERPRETATION", 1)) if has else False,
                  "EVIDENCE_TABLE_v2": bool(self.approved("EVIDENCE_TABLE", 2)) if has else False,
                  "evidence_db_v2": self._p("evidence_db.v2.json").exists()})
        if self._p("round1_design.json").exists():
            runs = {}
            for r in self.design.runs:
                c = self._read(f"{r.run_dir}cultivation.json") or {}
                runs[r.run_no] = {"day": c.get("day", 0), "harvested": c.get("harvested", False),
                                  "locked": (self._read(f"{r.run_dir}data/lock_version.json") or {}).get("version")}
            s["10_runs"] = runs
        return s
