"""C 단계(1차수: 요인 선별 = 대표 논문 조건 재현) 흐름. 단계안 3장 C 9~12번, 설계 docs/decisions/stage_c_design.md.

9.  에이전트1 요인 후보 → Python 필터·순위·처리 수준·짝 배치(기본) 또는 교차 배치 → 에이전트2 수정안·예상 결과 → [DESIGN v2]
10. 작기마다 `run_scope(k)`로 B 단계와 같은 실행·감시·수확·[DATA_LOCK]. 선반별 처리 설정값만 다르다
11. Python 효과·재현·바람직도·예상 채점 → 에이전트3 판정 기록 초안 → [INTERPRETATION]
12. Python 근거 비중 갱신(별도 층) → [EVIDENCE_TABLE v2] → 근거 DB v2

승인 사슬(A·B 단계 검수 2026-12-12와 같은 원칙): 각 승인의 검수 대상에는 앞 승인 ID가 들어가고,
승인 뒤 내용이나 앞 승인이 바뀌면 그 승인은 유효하지 않다.
- DESIGN v2 = 앞 승인 TARGET v3(품종 확정 CONFIRM) + 1차수 설계(입력·조건·짝 배치(기본) 또는 교차 배치·등록한 예상 결과)
- 작기 k의 OPERATION_EVENT(버전 k×100+n)·DATA_LOCK = 작기 실행 범위의 B 단계 규칙 그대로(앞 승인 DESIGN v2)
- INTERPRETATION v1 = DESIGN v2 + 모든 작기의 잠금 승인 ID + 분석 보고서 + 판정 기록 초안
- EVIDENCE_TABLE v2 = INTERPRETATION + 근거 DB v1 승인 ID + 갱신한 근거 표
작기 실행 범위(`RunScope`)는 재배·측정·잠금 파일만 `c/run<k>/` 아래에 두고, 승인 기록과 감사는 프로젝트 공통이다.
0차수(B 단계) 파일과 승인은 건드리지 않는다.
"""
from __future__ import annotations

import math
from pathlib import Path

from herb_ai.agents.agent1_research import propose_factor_candidates
from herb_ai.agents.agent2_decision import propose_modifications
from herb_ai.agents.agent3_analysis import draft_judgments
from herb_ai.core.composition import is_detected
from herb_ai.core.audit import utcnow
from herb_ai.core.hashing import content_hash
from herb_ai.domain.feasibility import FeasibilityAssessment
from herb_ai.domain.round0 import GcmsRow, HarvestRow, Round0Input, Round0Plan
from herb_ai.domain.round1 import CONTROL_ARM, CrossoverRun, Round1Design, Round1Input, Round1Report
from herb_ai.stage_a.pipeline import StageError, _dump, table_from_json, table_to_json
from herb_ai.stage_b.analysis import map_compounds
from herb_ai.stage_b.design import DesignError, make_plan
from herb_ai.stage_b.pipeline import StageB
from herb_ai.stage_c.analysis import analyze_condition, analyze_paired_condition
from herb_ai.stage_c.evidence_update import apply_lab_layer
from herb_ai.stage_c.select import (crossover_runs, deterministic_expectations, lab_range, paired_run_count,
                                    paired_screen_runs, select_conditions)

DB_V2 = "evidence_db.v2.json"


class RunScope(StageB):
    """1차수 작기 하나의 실행 범위. B 단계 실행·감시·수확·잠금 코드를 그대로 쓰고 파일 위치와 번호만 다르다."""
    design_version = 2

    def __init__(self, parent: "StageC", run: CrossoverRun):
        super().__init__(parent.dir, parent.corpus.root, parent.client, actor=parent.actor)
        self.parent = parent
        self.crossover = run
        self.run_dir = run.run_dir
        self.event_base = run.run_no * 100   # 이상 사건 검수지 번호가 0차수·다른 작기와 겹치지 않게

    @property
    def plan(self) -> Round0Plan:
        return self.parent.run_plan(self.crossover.run_no)

    def approved(self, kind: str, version: int | None = None):
        # 이 작기의 이상 사건과 잠금만 여기서 판단하고, 설계 이상의 승인은 프로젝트(부모)가 판단한다
        if kind in ("OPERATION_EVENT", "DATA_LOCK"):
            return super().approved(kind, version)
        return self.parent.approved(kind, version)

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        if kind == "OPERATION_EVENT" and not self.event_base < version < self.event_base + 100:
            raise StageError(f"작기 {self.crossover.run_no}의 이상 사건 번호가 아니다")
        super()._check_sheet(kind, version, sheet)

    def export_config(self) -> Path:
        # 작기 계획은 승인된 설계에서 다시 만든다. 내보낼 때 연구원이 볼 수 있게 사본을 남긴다(참고용)
        self._write(self._r("round0_plan.json"), self.plan)
        return super().export_config()


class StageC(StageB):
    # ------------------------------------------------------------ 공통
    @property
    def design(self) -> Round1Design:
        d = self._read("round1_design.json")
        if d is None:
            raise StageError("1차수 설계가 없다")
        return Round1Design.model_validate(d)

    def run_scope(self, run_no: int) -> RunScope:
        run = next((r for r in self.design.runs if r.run_no == run_no), None)
        if run is None:
            raise StageError(f"작기 {run_no}가 1차수 설계에 없다")
        return RunScope(self, run)

    def _started_runs(self) -> dict[int, str | None]:
        """시작한 작기와 그 작기를 연 DESIGN v2 승인 ID(작기 파일을 직접 읽는다)."""
        if self._read("round1_design.json") is None:
            return {}
        out = {}
        for r in self.design.runs:
            c = self._read(f"{r.run_dir}cultivation.json") or {}
            if c.get("started"):
                out[r.run_no] = c.get("design_review_id")
        return out

    def run_plan(self, run_no: int) -> Round0Plan:
        """작기 계획은 승인된 1차수 설계와 0차수 계획에서 결정론으로 다시 만든다(저장 사본은 참고용)."""
        self._require("DESIGN", 2)
        design = self.design
        run = next((r for r in design.runs if r.run_no == run_no), None)
        if run is None:
            raise StageError(f"작기 {run_no}가 1차수 설계에 없다")
        r0, inp = self.plan, design.round1_input
        base = Round0Input(
            cultivar=r0.cultivar, duration_days=inp.duration_days or r0.duration_days, setpoints=r0.setpoints,
            layout=r0.layout.model_copy(update={"tank_per_shelf": inp.tank_per_shelf}),
            protocol=inp.protocol or r0.protocol, bands=r0.bands, replicate_target=r0.replicate_target,
            seed=design.seed + run_no)
        try:
            plan = make_plan(f"PLAN-R1-RUN{run_no}", self.form, base)
        except DesignError as e:
            raise StageError(f"작기 {run_no} 계획을 만들 수 없다: {e}") from None
        conds = {c.condition_id: c for c in design.conditions}
        overrides: dict[str, dict[str, float]] = {}
        parts = []
        for shelf in sorted(run.shelf_arms):
            arm = run.shelf_arms[shelf]
            if arm == CONTROL_ARM:
                parts.append(f"{shelf}=대조")
                continue
            cond = conds[arm]
            overrides[shelf] = {cond.setpoint_key: cond.treatment_value}
            parts.append(f"{shelf}={cond.condition_id}({cond.factor_code})")
        if inp.layout == "CROSSOVER":      # 옛 교차 설계의 라벨 형식은 그대로 둔다
            cond = conds[run.condition_id]
            label = (f"1차수 작기 {run_no}: {cond.condition_id}({cond.factor_code}) 처리={run.treatment_shelf}, "
                     f"대조={run.control_shelf}")
        else:
            label = f"1차수 작기 {run_no}: " + ", ".join(parts)
        try:
            return Round0Plan.model_validate({
                **plan.model_dump(), "run_label": label, "design_trace": plan.design_trace + [label],
                "shelf_setpoints": overrides})
        except ValueError as e:
            raise StageError(f"작기 {run_no}의 처리 설정값을 확인한다: {e}") from None

    # ------------------------------------------------------------ 9. 설계
    def propose_round1(self, inp: Round1Input | dict) -> Path:
        t3 = self._require("TARGET", 3)
        if t3.cultivar_decision != "CONFIRM":
            raise StageError(f"0차수 결정이 {t3.cultivar_decision}이라 1차수를 진행하지 않는다")
        if self._started_runs():
            raise StageError("1차수 작기를 시작한 뒤에는 설계를 바꿀 수 없다")
        inp = Round1Input.model_validate(_dump(inp))
        r0 = self.plan
        if len(r0.layout.shelves) != 2:
            raise StageError("1차수 설계는 선반(트레이) 2개를 가정한다")
        db = self._approved_db()
        table = table_from_json(db["evidence_table"])
        feas = FeasibilityAssessment.model_validate(self._read("feasibility_3.json")[0])
        cands, cand_check, prov1 = propose_factor_candidates(table, feas, self.client)
        shelves = [s.shelf_id for s in r0.layout.shelves]
        shelf_rooms = {s.shelf_id: s.room_id for s in r0.layout.shelves}
        conds, not_tested = select_conditions(cands, table, self.catalog, self.form, r0.setpoints, feas, inp,
                                              shelf_rooms=shelf_rooms)
        if not conds:
            # 사유를 명령줄 오류 문구로만 남기지 않는다(검수·관제 화면에서 볼 수 있게 파일·감사 기록에 남긴다)
            self._write("round1_not_tested.json", {"not_tested": not_tested, "candidate_check": cand_check})
            self.audit.append("ROUND1_NO_CONDITION", "DETERMINISTIC", not_tested=not_tested)
            raise StageError(f"시험할 수 있는 조건이 없다(round1_not_tested.json): {not_tested}")
        runs = (paired_screen_runs(conds, shelves, inp) if inp.layout == "PAIRED_SCREEN"
                else crossover_runs(conds, shelves, inp))
        days = inp.duration_days or r0.duration_days
        if inp.layout == "PAIRED_SCREEN":
            layout_trace = (f"짝 설계(PAIRED_SCREEN): 조건 {len(conds)}개 → 작기 {len(runs)}개"
                            f"(상한 {inp.max_runs if inp.max_runs is not None else '없음'}), "
                            f"예상 기간 {len(runs) * days}일(작기당 {days}일). 작기 수 = 1 + ⌈(조건 수 − 1)/2⌉")
        else:
            layout_trace = (f"교차 설계(CROSSOVER): 조건 {len(conds)}개 × {inp.runs_per_condition}작기 = {len(runs)}작기"
                            f"(상한 {inp.max_runs})")
        keys = [c.compound_id for c in self.form.target_aroma.compounds] + ["FRESH_WEIGHT"]
        ref = deterministic_expectations(conds, table, keys)
        ranges = {c.condition_id: (lab_range(self.form, c.setpoint_key).lo, lab_range(self.form, c.setpoint_key).hi)
                  for c in conds}
        mods, exps, a2_check, prov2 = propose_modifications(conds, ranges, ref, keys,
                                                            {b.bundle_id: b for b in table.bundles}, self.client)
        self._log_prov([p for p in (prov1, prov2) if p])
        design = Round1Design(
            design_id="DSN-R1-001", project_id=self.form.project_id, round1_input=inp, conditions=conds, runs=runs,
            not_tested=not_tested + [{"candidate_check": cand_check}], candidates=cands, modifications=mods,
            expected=ref + exps, seed=inp.seed,
            trace=[layout_trace,
                   f"에이전트2 수정안 {len(mods)}개(검증에서 버린 것 {len(a2_check['removed'])}개), "
                   f"예상 결과 결정론 {len(ref)}개 + 에이전트2 {len(exps)}개. 실행 전 등록",
                   "선반×작기 상호작용은 없다고 가정한다(설계안 3장)" if inp.layout == "CROSSOVER" else
                   "합친 기준 자료: 0차수 두 트레이와 C의 모든 대조 트레이. 작기 사이 차이는 보정하지 않는다(사용자 가정)"])
        self._write("round1_design.json", design)
        self.audit.append("ROUND1_DESIGN", "DETERMINISTIC", hash=content_hash(design),
                          expected_hash=content_hash(_dump(design.expected)))
        return self._sheet("DESIGN", 2, None, {
            "design": _dump(design), "agent2_check": a2_check,
            "note": "에이전트2 수정안을 쓰려면 edits.accept_modifications에 수정안 ID와 사유를 쓴다(기본은 쓰지 않음). "
                    "예상 결과는 이 승인과 함께 등록되어 결과를 본 뒤 바꿀 수 없다. 작기를 시작하면 설계를 바꿀 수 없다"},
            edits_template={"accept_modifications": [{"modification_id": "", "reason": ""}]})

    # ------------------------------------------------------------ 11. 분석·판정
    def analyze_round1(self) -> Path:
        design = self.design
        self._require("DESIGN", 2)
        table = table_from_json(self._approved_db()["evidence_table"])
        f = self.catalog.rules.feasibility
        lod_sub = f.below_lod_relative_pct * f.lod_replacement_factor   # 상대 조성(%)의 미검출 대체값(예시)
        inp = design.round1_input
        if inp.layout == "PAIRED_SCREEN":
            results, locks, warnings, method = self._paired_results(design, table, lod_sub)
        else:
            results, locks, warnings, method = self._crossover_results(design, table, lod_sub)
        d = inp.desirability
        report = Round1Report(report_id="RPT-R1-001", project_id=self.form.project_id, design_id=design.design_id,
                              results=results, data_lock_ids=locks, warnings=warnings,
                              method_trace=method + [f"바람직도: 향 점수 0 = 대조군 거리 × {d['aroma_ref_multiple']}, "
                                                     f"수량 점수 1 = 대조군 × {d['yield_ref_ratio']}(예시)"])
        self._write("round1_report.json", report)
        self.audit.append("ROUND1_REPORT", "DETERMINISTIC", hash=content_hash(report),
                          judgments={r.condition_id: r.judgment for r in results})
        recs, check, prov = draft_judgments(report, {b for c in design.conditions for b in c.bundle_ids}, self.client)
        if prov:
            self._log_prov([prov])
        self._write("round1_judgments.json", {"records": _dump(recs), "validation": check,
                                              "provenance": _dump(prov) if prov else None,
                                              "status": ("NO_DRAFT" if not recs else "PARTIAL"
                                                         if check.get("removed") or check.get("missing")
                                                         else "VALIDATED")})
        return self._sheet("INTERPRETATION", 1, None, {
            "report": _dump(report), "judgments": self._read("round1_judgments.json"),
            "note": "판정(POSITIVE/NEGATIVE/UNDETERMINED)은 Python이 계산했다. 에이전트3 기록은 설명 초안이다"})

    def _paired_results(self, design: Round1Design, table, lod_sub: float):
        """PAIRED_SCREEN: 조건의 처리 트레이 대 합친 기준 자료(0차수 두 트레이 + C의 모든 대조 트레이).
        작기 사이 차이는 보정하지 않는다(사용자 가정 2026-12-13). 기준 자료의 출처는 결과에 남긴다."""
        r0, inp = self.plan, design.round1_input
        locks: list[str] = []
        base = self.data_lock()                                  # 0차수 자료(승인한 잠금 사본)
        locks.append(f"LOCK-{base.version:06d}@v{base.version}")
        bsnap = self._snapshot(base)
        ctl = self._plant_rows(r0, [HarvestRow.model_validate(x) for x in bsnap["rows"]["h"]],
                               [GcmsRow.model_validate(x) for x in bsnap["rows"]["g"]], bsnap["bundle"], None, 0)
        treat: dict[str, list[dict]] = {c.condition_id: [] for c in design.conditions}
        planned = {c.condition_id: len(r0.gcms_samples) for c in design.conditions}   # 0차수 시료는 모두 기준
        planned_treat = {c.condition_id: 0 for c in design.conditions}
        for idx, run in enumerate(design.runs):
            scope = self.run_scope(run.run_no)
            try:
                rec = scope.data_lock()
                snap = scope._snapshot(rec)
            except StageError as e:
                raise StageError(f"작기 {run.run_no}: {e}") from None
            locks.append(f"LOCK-{rec.version:06d}@v{rec.version}")
            plan = scope.plan
            rows = self._plant_rows(plan, [HarvestRow.model_validate(x) for x in snap["rows"]["h"]],
                                    [GcmsRow.model_validate(x) for x in snap["rows"]["g"]], snap["bundle"], run, idx)
            for row in rows:
                if row["arm"] == CONTROL_ARM:
                    ctl.append(row)
                else:
                    treat[row["arm"]].append(row)
            shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
            for cond in design.conditions:
                used = {sh for sh, arm in run.shelf_arms.items() if arm in (cond.condition_id, CONTROL_ARM)}
                planned[cond.condition_id] += sum(1 for pid in plan.gcms_samples if shelf_of[pid] in used)
                planned_treat[cond.condition_id] += sum(
                    1 for pid in plan.gcms_samples if run.shelf_arms.get(shelf_of[pid]) == cond.condition_id)
        counts: dict[tuple[int, str], int] = {}
        for row in ctl:
            counts[(row["run"], row["shelf"])] = counts.get((row["run"], row["shelf"]), 0) + 1
        sources = [(f"0차수 {sh} 대조 식물 {n}개" if run_no == 0 else f"작기 {run_no} {sh} 대조 식물 {n}개")
                   for (run_no, sh), n in sorted(counts.items())]
        results = [analyze_paired_condition(c.condition_id, treat[c.condition_id], ctl, sources, design, table,
                                            self.form, inp, planned[c.condition_id], lod_sub,
                                            planned_treat=planned_treat[c.condition_id])
                   for c in design.conditions]
        warnings = ["시료가 모자라 판단을 보류한 조건이 있다"] if any(r.hold_reason for r in results) else []
        method = ["효과: 식물 단위 log, 처리 트레이 대 합친 기준 자료(0차수 두 트레이와 C의 모든 대조 트레이), "
                  "두 집단 t 근사 95% 신뢰구간",
                  "합친 기준 자료는 작기 사이 차이를 보정하지 않는다(사용자 가정, 2026-12-13)",
                  "핵심 성분은 상대 조성(%), 생체중은 주당 g. 승인한 잠금 사본만 쓴다"]
        return results, locks, warnings, method

    def _crossover_results(self, design: Round1Design, table, lod_sub: float):
        """CROSSOVER(옛 교차 설계): 조건마다 두 작기의 자료를 처리·선반·작기 최소제곱으로 추정한다."""
        inp = design.round1_input
        results, locks = [], []
        for cond in design.conditions:
            rows, planned = [], 0
            runs = [r for r in design.runs if r.condition_id == cond.condition_id]
            for idx, run in enumerate(runs):
                scope = self.run_scope(run.run_no)
                try:
                    rec = scope.data_lock()
                    snap = scope._snapshot(rec)
                except StageError as e:
                    raise StageError(f"작기 {run.run_no}: {e}") from None
                locks.append(f"LOCK-{rec.version:06d}@v{rec.version}")
                plan = scope.plan
                planned += len(plan.gcms_samples)
                h = [HarvestRow.model_validate(x) for x in snap["rows"]["h"]]
                g = [GcmsRow.model_validate(x) for x in snap["rows"]["g"]]
                rows += self._plant_rows(plan, h, g, snap["bundle"], run, idx)
            results.append(analyze_condition(cond.condition_id, rows, design, table, self.form, inp, planned, lod_sub))
        warnings = []
        if any(r.hold_reason for r in results):
            warnings.append("시료가 모자라 판단을 보류한 조건이 있다")
        warnings.append("교차 2작기: 선반×작기 상호작용이 없다고 가정한 추정이다(설계안 3·4장)")
        method = ["효과: 식물 단위 log, 처리+선반+작기 최소제곱, 95% 신뢰구간(t 근사)",
                  "핵심 성분은 상대 조성(%), 생체중은 주당 g. 승인한 잠금 사본만 쓴다"]
        return results, locks, warnings, method

    def _plant_conc(self, plan: Round0Plan, g: list[GcmsRow], bundle: dict) -> dict[str, dict[str, float]]:
        """식물 ID → {성분 ID: 함량}. 승인한 잠금 묶음의 성분명 매핑과 제외를 적용하고, 미검출은
        검출 한계 × 대체 계수(예시)로 둔다. D 단계가 절대 함량(강도)을 다시 계산할 때도 쓴다.
        `plan`은 지금 쓰지 않지만 D 단계와 같은 호출 모양을 유지하려고 받는다."""
        mapping, _ = map_compounds(g, self.catalog, bundle["compound_mapping"])
        excl = set(bundle["exclusions"])
        rep = self.catalog.rules.feasibility.lod_replacement_factor
        conc: dict[str, dict[str, float]] = {}
        for x in g:
            if x.plant_id in excl or x.sample_id in excl or x.compound_raw not in mapping:
                continue
            lod = x.lod or 0.0
            v = x.conc if (x.conc is not None and x.conc >= lod) else lod * rep
            conc.setdefault(x.plant_id, {}).setdefault(mapping[x.compound_raw], 0.0)
            conc[x.plant_id][mapping[x.compound_raw]] += v
        return conc

    def _plant_rows(self, plan: Round0Plan, h: list[HarvestRow], g: list[GcmsRow], bundle: dict,
                    run: CrossoverRun | None, idx: int) -> list[dict]:
        """식물 한 줄 자료. arm: 그 식물의 트레이 배정(조건 ID 또는 CONTROL_ARM). run이 None이면 0차수 자료다(전부 대조).
        T·S·R은 옛 교차 설계 분석용이다."""
        excl = set(bundle["exclusions"])
        conc = self._plant_conc(plan, g, bundle)
        detected = self._plant_detected(g, bundle)
        shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
        first_shelf = plan.layout.shelves[0].shelf_id
        arms = run.shelf_arms if run is not None else {}
        run_no = run.run_no if run is not None else 0
        rows = []
        for x in h:
            if x.plant_id in excl:
                continue
            c = conc.get(x.plant_id, {})
            tot = sum(c.values())
            rel = {k: v / tot * 100 for k, v in c.items()} if tot > 0 else {}
            sh = shelf_of[x.plant_id]
            rows.append({"run": run_no, "plant_id": x.plant_id, "shelf": sh, "arm": arms.get(sh, CONTROL_ARM),
                         "T": 1 if run is not None and run.treatment_shelf == sh else 0, "S": 0 if sh == first_shelf else 1,
                         "R": idx, "fw": x.fresh_weight_g, "rel": rel,
                         "detected": sorted(detected.get(x.plant_id, ()))})
        return rows

    def _plant_detected(self, g: list[GcmsRow], bundle: dict) -> dict[str, set]:
        """식물 ID → 검출된 성분 ID 집합. `_plant_conc`와 같은 매핑·제외를 쓰고, 검출 정의는
        `herb_ai.core.composition.is_detected`다(C·D 공통 미검출 대체 규칙의 재료)."""
        mapping, _ = map_compounds(g, self.catalog, bundle["compound_mapping"])
        excl = set(bundle["exclusions"])
        out: dict[str, set] = {}
        for x in g:
            if x.plant_id in excl or x.sample_id in excl or x.compound_raw not in mapping:
                continue
            if is_detected(x.conc, x.lod):
                out.setdefault(x.plant_id, set()).add(mapping[x.compound_raw])
        return out

    # ------------------------------------------------------------ 12. 근거 비중 갱신
    def update_evidence(self) -> Path:
        self._require("INTERPRETATION", 1)
        report = Round1Report.model_validate(self._read("round1_report.json"))
        new, layer = apply_lab_layer(table_from_json(self._approved_db()["evidence_table"]), report)
        self._write("evidence_table.v2.json", {"table": table_to_json(new), "lab_layer": layer})
        return self._sheet("EVIDENCE_TABLE", 2, None, {
            "lab_layer": layer, "note": "문헌 규칙표 결과는 그대로 두고 연구실 재현 결과를 별도 층으로 얹었다"})

    def save_evidence_db_v2(self) -> Path:
        approval = self._require("EVIDENCE_TABLE", 2)
        v1 = self._approved_db()
        v2 = self._read("evidence_table.v2.json")
        db = {"saved_at": utcnow(), "version": 2, "supersedes": {"file": "evidence_db.json", "hash": content_hash(v1)},
              "catalog_version": v1["catalog_version"], "rule_version": v1["rule_version"],
              "publications": v1["publications"], "evidence_table": v2["table"], "lab_layer": v2["lab_layer"],
              "approval": _dump(approval)}
        self._write(DB_V2, db)
        # A 단계 근거 DB 확인(EVIDENCE_DB_SAVED)과 섞이지 않게 사건 이름을 따로 둔다
        self.audit.append("EVIDENCE_DB_V2_SAVED", "DETERMINISTIC", hash=content_hash(db))
        return self._p(DB_V2)

    def approved_db_v2(self) -> dict:
        approval = self._require("EVIDENCE_TABLE", 2)
        db = self._read(DB_V2)
        saved = next((e for e in reversed(self.audit.read()) if e["event"] == "EVIDENCE_DB_V2_SAVED"), None)
        if (not db or not saved or content_hash(db) != saved["hash"] or db["approval"] != _dump(approval)
                or db["supersedes"]["hash"] != content_hash(self._approved_db())):
            raise StageError("현재 승인에 맞는 근거 DB v2가 없다(save-evidence-v2)")
        return db

    # ------------------------------------------------------------ 검수 훅
    def _artifact(self, kind: str, version: int):
        if (kind, version) == ("DESIGN", 2):
            t3 = self._require("TARGET", 3)
            if t3.cultivar_decision != "CONFIRM":
                raise StageError("0차수 결정이 CONFIRM이 아니다")
            return {"target3_review_id": t3.review_id, "design": self._read("round1_design.json")}
        if (kind, version) == ("INTERPRETATION", 1):
            d2 = self._require("DESIGN", 2)
            locks = {str(r.run_no): self.run_scope(r.run_no).data_lock().review_id for r in self.design.runs}
            return {"design_review_id": d2.review_id, "lock_review_ids": locks,
                    "report": self._read("round1_report.json"), "judgments": self._read("round1_judgments.json")}
        if (kind, version) == ("EVIDENCE_TABLE", 2):
            interp = self._require("INTERPRETATION", 1)
            return {"interpretation_review_id": interp.review_id,
                    "evidence_db_review_id": self._approved_db()["approval"]["review_id"],
                    **(self._read("evidence_table.v2.json") or {})}
        if kind == "INTERPRETATION":
            raise StageError(f"지원하지 않는 검수 버전: {kind} v{version}")
        return super()._artifact(kind, version)

    def approved(self, kind: str, version: int | None = None):
        rec = super().approved(kind, version)
        if not rec:
            return rec
        key = (kind, rec.version)
        try:
            if key in (("INTERPRETATION", 1), ("EVIDENCE_TABLE", 2)):
                if rec.artifact_hash != self._current_artifact_hash(kind, rec.version):
                    return None
            if key == ("DESIGN", 2):
                if any(rid != rec.review_id for rid in self._started_runs().values()):
                    return None
        except (StageError, ValueError):
            return None
        return rec

    def review_owner(self, kind: str, version: int) -> StageB:
        """작기 단위 검수(이상 사건·데이터 잠금)를 맡은 실행 범위. 1차수 작기 것이 아니면 프로젝트(0차수) 자신."""
        if self._read("round1_design.json") is None:
            return self
        if kind == "OPERATION_EVENT" and version > 100:
            return self.run_scope(version // 100)
        if kind == "DATA_LOCK":
            for r in self.design.runs:
                scope = RunScope(self, r)
                if scope.lock_version() == version:
                    return scope
        return self

    def apply_review(self, kind: str, version: int):
        owner = self.review_owner(kind, version)
        if owner is not self:
            return owner.apply_review(kind, version)
        self._cur_version = version
        return super().apply_review(kind, version)

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        edits = sheet.get("edits") or {}
        if (kind, version) == ("DESIGN", 2):
            if self._started_runs():
                raise StageError("1차수 작기를 시작한 뒤에는 설계를 다시 승인할 수 없다")
            if set(edits) - {"accept_modifications"}:
                raise StageError("1차수 설계에서 고칠 수 있는 항목은 accept_modifications뿐이다")
            for row in edits.get("accept_modifications") or []:
                reason = row.get("reason") if isinstance(row, dict) else None
                if not isinstance(reason, str) or not reason.strip():
                    raise StageError("수정안을 고를 때마다 사유가 필요하다")
        if (kind, version) in (("INTERPRETATION", 1), ("EVIDENCE_TABLE", 2)) and any(edits.get(k) for k in edits):
            raise StageError(f"{kind}에는 수정 항목이 없다. 고칠 것이 있으면 거부하고 사유를 남긴다")
        super()._check_sheet(kind, version, sheet)

    def _apply_edits(self, kind: str, edits: dict, reviewer: str) -> str:
        if (kind, getattr(self, "_cur_version", 1)) == ("DESIGN", 2):
            d = self.design
            mods = {m.modification_id: m for m in d.modifications}
            conds = {c.condition_id: c for c in d.conditions}
            accepted = []
            for a in edits.get("accept_modifications", []):
                m = mods.get(a.get("modification_id"))
                if m is None or m.modification_id in accepted:
                    raise StageError(f"수정안 선택이 잘못되었다(없는 ID이거나 중복): {a}")
                c = conds[m.condition_id]
                r = lab_range(self.form, c.setpoint_key)
                if r is None or not (r.lo <= m.proposed_value <= r.hi) or m.unit != c.unit:
                    raise StageError("수정안이 연구실 범위나 단위를 벗어난다")   # 수정 승인 재검증
                conds[m.condition_id] = c.model_copy(update={
                    "treatment_value": m.proposed_value, "modified_by": m.modification_id,
                    "trace": c.trace + [f"에이전트2 수정안 {m.modification_id} 채택({reviewer}): {a['reason']}"]})
                accepted.append(m.modification_id)
            d = d.model_copy(update={"conditions": [conds[c.condition_id] for c in d.conditions],
                                     "accepted_modifications": accepted})
            self._write("round1_design.json", Round1Design.model_validate(d.model_dump()))
            return self._current_artifact_hash("DESIGN", 2)
        return super()._apply_edits(kind, edits, reviewer)

    def status(self) -> dict:
        s = super().status()
        has = self._p("reviews.json").exists()
        try:
            db2 = bool(self.approved_db_v2())
        except StageError:
            db2 = False
        s.update({"9_round1_design": self._p("round1_design.json").exists(),
                  "DESIGN_v2": bool(self.approved("DESIGN", 2)) if has else False,
                  "11_round1_report": self._p("round1_report.json").exists(),
                  "INTERPRETATION": bool(self.approved("INTERPRETATION", 1)) if has else False,
                  "EVIDENCE_TABLE_v2": bool(self.approved("EVIDENCE_TABLE", 2)) if has else False,
                  "evidence_db_v2": db2})
        if self._p("round1_design.json").exists():
            runs = {}
            for r in self.design.runs:
                c = self._read(f"{r.run_dir}cultivation.json") or {}
                scope = RunScope(self, r)
                runs[r.run_no] = {"day": c.get("day", 0), "harvested": c.get("harvested", False),
                                  "pending_event": bool(c.get("pending")), "locked": scope._has_lock()}
            s["10_runs"] = runs
        return s


def expected_pct(lnrr: float) -> float:
    return round((math.exp(lnrr) - 1) * 100, 1)
