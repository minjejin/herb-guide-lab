"""E 단계 파이프라인(단계안 16~18번: 확인 재배, 합격 판정과 생장 가이드·보고서, 지식 DB).
구현 결정 docs/decisions/stage_e_paired.md, 연구원 안내 docs/stage_e_guide.md.

D 새 경로(PAIRED_COMBO)가 차수 K에서 FINALIZE로 끝나고 `d/handoff_e.json`을 남긴 프로젝트에서 쓴다.
- E 차수 = K(D가 FINALIZE한 차수 번호를 그대로 쓴다. 그 차수에는 D 설계가 없다). 설계 파일은 `d/round{K}/design.json`
  (종류 CONFIRM), 작기는 `d/run{n}/`이라 D의 작기 찾기·잠금·원장 코드를 그대로 쓴다. E 전용 파일은 `e/` 아래다.
- 승인 사슬: NEXT_ROUND vK(FINALIZE) → DESIGN v(K+1) → DATA_LOCK(E 작기) → INTERPRETATION vK → GUIDE_RELEASE v1 → 지식 DB.
- [결정 E1-b] 연구원 확정(2026-12-14) 보류 뒤 다시 기르기: i번째 E 작기의 E 판정이 보류(HELD)이고 regrow_on_hold가
  RESEARCHER_CHOICE면 GUIDE_RELEASE vi에서 REGROW(사유 필수)를 고를 수 있다. 그때는 e/final.json·지식 DB를 쓰지 않고
  `e/regrows.json`에 기록만 남긴다. `regrow-design`이 같은 구성(처리 칸·설정값·동결 기준 자료)으로 (i+1)번째 E 작기를
  E 차수 K+i(`d/round{K+i}/design.json`)에 만들고, 사슬은 GUIDE_RELEASE vi(REGROW) → DESIGN v(K+i+1) → DATA_LOCK →
  INTERPRETATION v(K+i)(모든 E 작기를 합친 판정) → GUIDE_RELEASE v(i+1)다. i번째(2 이상) E 작기 전용 파일은
  `e/attempt{i}/` 아래에 같은 이름으로 둔다(첫 작기는 지금 위치 그대로).
- 운영 결정 E1~E5는 `StageEInput.provisional`(`EProvisional`) 한 곳에서만 읽는다([결정 En] 연구원 확정, E1-b-cap만 [임시 결정]).
- 거짓 확정 방지: 종합 판정(Python)의 조건이 모두 참일 때만 E_CONFIRMED이고, 연구원은 GUIDE_RELEASE에서 낮추기만 한다.
  가상 재배 시설 자료가 섞이거나 예시값이 들어가면 생장 가이드는 늘 TEST_ONLY다.
- 작기·선반 차이는 보정하지 않고 그에 관한 경고도 내지 않는다(사용자 가정 B6).
- 에이전트 호출은 `slots.py`를 거친다. 결과 문서 숫자는 Python 슬롯 값 표에서만 온다. 실제 장비는 작동시키지 않는다
  (설정 파일 내보내기만 한다).
"""
from __future__ import annotations

import csv
import io
import json
import math
from datetime import date, timedelta
from pathlib import Path

from herb_ai.core.hashing import content_hash, file_sha256
from herb_ai.domain.documents import DocSection, SlotDocument
from herb_ai.domain.review import REGROW_OPTION
from herb_ai.domain.round_d import (
    AROMA_DISTANCE,
    DESIRABILITY,
    DRun,
    HandoffE,
    LedgerPrediction,
    RoundArm,
    RoundDesign,
)
from herb_ai.domain.round_e import (
    EDesignExtra,
    EGateResult,
    EVerdict,
    GuideReleaseBundle,
    SensoryKey,
    SensoryResult,
    StageEInput,
)
from herb_ai.knowledge.catalogs import DATA_DIR
from herb_ai.knowledge.store import KnowledgeStore
from herb_ai.reporting import slotcheck
from herb_ai.reporting.render import render
from herb_ai.reporting.templates import sections_for
from herb_ai.stage_a.pipeline import StageError, _dump
from herb_ai.stage_d import layout
from herb_ai.stage_d.ledger import predictions_hash
from herb_ai.stage_d.ledger import score as ledger_score
from herb_ai.stage_d.pipeline import (
    APPROVED_DECISIONS,
    CONTROL_ID,
    DRunScope,
    StageD,
    _command,
    _rp,
    _same_setpoints,
)
from herb_ai.stage_e import guide as gd
from herb_ai.stage_e import judge as jd
from herb_ai.stage_e import sensory as sn
from herb_ai.stage_e import slots
from herb_ai.stage_e import verdict as vd
from herb_ai.stage_e.slot_table import allowed_evidence, slot_values

HANDOFF = "d/handoff_e.json"
E_INPUT = "e/e_input.json"
E_DESIGN = "e/e_design.json"
SENSORY_KEY = "e/sensory_key.json"
SENSORY_PLAN = "e/sensory_plan.json"
SENSORY_CODES = "e/sensory_codes.csv"
SENSORY_TEMPLATE = "e/sensory_scores_template.csv"
SENSORY_SCORES = "e/sensory/scores.csv"
SENSORY_META = "e/sensory/meta.json"
EXPORT_HASHES = "e/export_hashes.json"
GATE = "e/gate.json"
SENSORY_RESULT = "e/sensory_result.json"
VERDICT = "e/verdict.json"
SCORING = "e/scoring.json"
GUIDE = "e/guide/guide.json"
GUIDE_MD = "e/guide/guide.md"
REPORT_ONLY = "e/guide/report_only.json"
BUNDLE = "e/guide/bundle.json"
FINAL = "e/final.json"
REGROWS = "e/regrows.json"                 # [결정 E1-b] 다시 기르기 기록(GUIDE_RELEASE REGROW 승인마다 한 줄)
SLOT_IDS = ("S14", "S15")
CFM_SUFFIX, CTL_SUFFIX = "CFM", "CTL"
E_KINDS = ("GUIDE_RELEASE",)


def _af(name: str, attempt: int) -> str:
    """i번째 E 작기의 파일 이름. 첫 작기는 그대로, 2번째부터는 `e/attempt{i}/` 아래([결정 E1-b])."""
    return name if attempt <= 1 else name.replace("e/", f"e/attempt{attempt}/", 1)


def _doc(slot: str) -> str:
    return f"e/docs/{slot}.json"


def _doc_md(slot: str) -> str:
    return f"e/docs/{slot}.md"


def _doc_check(slot: str) -> str:
    return f"e/docs/{slot}_check.json"


def _slots_file(slot: str) -> str:
    return f"e/slots_{slot}.json"


def _sp_hash(sp: dict) -> str:
    """설정값 해시(키 정렬, 부동소수 잡음 제거)."""
    return content_hash({k: round(float(v), 9) for k, v in sorted(sp.items())})


# ---------------------------------------------------------------- 작기 실행 범위

class ERunScope(DRunScope):
    """E 확인 재배 작기. D 작기 실행 범위 그대로이고, 설정 파일을 내보낼 때 확정 조합 설정값 해시와 파일 해시를
    `e/export_hashes.json`에 남긴다(종합 판정 조건 SETPOINT_HASH). 실제 장비에는 적용하지 않는다."""

    def export_config(self) -> Path:
        with self.parent._memo_scope():
            p = super().export_config()
            cfg = json.loads(p.read_text(encoding="utf-8"))
            if not cfg["note"].startswith("E 확인 재배"):
                cfg["note"] = "E 확인 재배 작기. " + cfg["note"]
                self._write(self._r("controller_config.json"), cfg)
            self.parent._record_export(self.d_run, p)
            return p


# ---------------------------------------------------------------- E 단계

class StageE(StageD):
    # ------------------------------------------------------------ 판별·읽기
    def _e_k(self) -> int | None:
        """E 차수 K(D가 FINALIZE한 NEXT_ROUND 버전). E 입력과 인계 파일이 없으면 None."""
        def f():
            if not self._p(E_INPUT).exists() or not self._p(HANDOFF).exists():
                return None
            try:
                rid = (self._read(HANDOFF).get("validity_inputs") or {}).get("next_round_review_id")
            except (ValueError, OSError, AttributeError):
                return None
            rec = next((r for r in self.reviews() if r.review_id == rid and r.kind == "NEXT_ROUND"), None)
            return rec.version if rec is not None else None
        return self._memo_get(("E_K",), f)

    def e_round(self) -> int:
        k = self._e_k()
        if k is None:
            raise StageError("E 입력(e/e_input.json)이나 D 인계 파일(d/handoff_e.json)이 없거나 인계 파일의 NEXT_ROUND "
                             "승인 기록을 찾을 수 없다")
        return k

    def e_input(self) -> StageEInput:
        d = self._read(E_INPUT)
        if d is None:
            raise StageError("E 입력(e/e_input.json)이 없다. e-template로 초안을 만들어 고친 뒤 design --file로 넣는다")
        return StageEInput.model_validate(d)

    def handoff_data(self) -> HandoffE:
        """D 새 경로 인계 파일을 읽고 계약을 검사한다(없거나 옛 경로 파일이면 멈춘다)."""
        d = self._read(HANDOFF)
        if d is None:
            raise StageError("D 인계 파일(d/handoff_e.json)이 없다. D에서 FINALIZE 승인 뒤 handoff를 실행한다")
        h = HandoffE.model_validate(d)
        v = h.validity_inputs
        need = ("path", "reference_composition", "intensity_reference", "next_round_review_id", "measured_runs",
                "tested_levels_range", "fixed_conditions", "cultivar", "rounds_meeting_required")
        missing = [x for x in need if x not in v]
        if missing or v.get("path") != "PAIRED_COMBO":
            raise StageError(f"D 새 경로(PAIRED_COMBO) 인계 파일이 아니다(빠진 항목 {missing}, path {v.get('path')})")
        if v.get("intensity_reference") != "POOLED_REFERENCE":
            raise StageError("인계 파일의 강도 기준점이 합친 기준 자료(POOLED_REFERENCE)가 아니다")
        comp = v["reference_composition"] or {}
        if not comp.get("entries") or not comp.get("hash"):
            raise StageError("인계 파일에 합친 기준 자료 구성(entries·hash)이 없다")
        if not h.finalist_setpoints or not h.control_setpoints:
            raise StageError("인계 파일에 확정 조합·관행 대조 설정값이 없다")
        return h

    # ------------------------------------------------------------ E 작기 순번([결정 E1-b])
    def _e_rounds(self) -> list[int]:
        """E 작기 차수 목록 [K, K+1, …]. K 다음 차수는 다시 기르기로 만든 E 설계(preregistration.path PAIRED_COMBO_E)가
        있을 때만 더한다. E 입력·인계 파일이 없으면 빈 목록."""
        def f():
            k = self._e_k()
            if k is None:
                return []
            out, j = [k], k + 1
            while self._p(_rp(j, "design")).exists():
                d = self._read(_rp(j, "design")) or {}
                if (d.get("preregistration") or {}).get("path") != "PAIRED_COMBO_E":
                    break
                out.append(j)
                j += 1
            return out
        return self._memo_get(("E_ROUNDS",), f)

    def _attempt(self) -> int:
        """지금 E 작기 순번(1 = 첫 E 작기). 다시 기르기 설계를 만들면 하나 늘어난다."""
        return max(1, len(self._e_rounds()))

    def _attempt_of_round(self, j: int) -> int | None:
        rounds = self._e_rounds()
        return j - rounds[0] + 1 if j in rounds else None

    def _f(self, name: str, attempt: int | None = None) -> str:
        return _af(name, self._attempt() if attempt is None else attempt)

    def _e_design(self, attempt: int | None = None) -> EDesignExtra:
        d = self._read(self._f(E_DESIGN, attempt))
        if d is None:
            raise StageError("E 설계 부속(e/e_design.json)이 없다. design을 먼저 실행한다")
        return EDesignExtra.model_validate(d)

    def _e_run(self, attempt: int | None = None) -> DRun:
        i = self._attempt() if attempt is None else attempt
        return self._design_d(self.e_round() + i - 1).runs[0]

    def _e_runs(self, upto: int | None = None) -> list[DRun]:
        """E 작기 1..upto(기본 지금 순번)의 작기."""
        n = self._attempt() if upto is None else upto
        return [self._e_run(a) for a in range(1, n + 1)]

    def _regrow_rows(self, upto: int | None = None) -> list[dict]:
        """앞 E 작기(1..upto−1)마다 지금 유효한 GUIDE_RELEASE REGROW 승인과 그 작기의 판정(보류 사유)."""
        n = self._attempt() if upto is None else upto
        out = []
        for a in range(1, n):
            rec = self.approved("GUIDE_RELEASE", a)
            v = self._read(self._f(VERDICT, a)) or {}
            g = self._read(self._f(GATE, a)) or {}
            out.append({"attempt": a, "run_no": self._e_run(a).run_no, "e_acceptance": v.get("e_acceptance"),
                        "hold_reason": (g.get("cfm") or {}).get("hold_reason"),
                        "review_id": rec.review_id if rec is not None and rec.meta_option == REGROW_OPTION else None,
                        "reason": rec.reason if rec is not None else None})
        return out

    def _run_lines(self, upto: int | None = None) -> list[str]:
        """E 작기 수에 관한 한계 문장(Python, 사실만). 작기 하나면 지금까지와 같은 문장."""
        n = self._attempt() if upto is None else upto
        if n <= 1:
            return [gd.ONE_RUN_LINE]
        runs = ", ".join(str(r.run_no) for r in self._e_runs(n))
        out = [f"E 확인 재배 작기 {n}개(작기 {runs})의 확정 조합 트레이를 한 집단으로 합쳐 판정한 결과다([결정 E1-b])"]
        for r in self._regrow_rows(n):
            hold = f", 사유: {r['hold_reason']}" if r["hold_reason"] else ""
            out.append(f"{r['attempt']}번째 E 작기(작기 {r['run_no']})는 판정 보류({r['e_acceptance']}{hold})였고 연구원이 "
                       f"GUIDE_RELEASE v{r['attempt']}에서 다시 기르기를 골랐다(승인 {r['review_id']}, 사유: {r['reason']})")
        return out

    def _regrow_status(self, verdict: EVerdict) -> tuple[bool, str]:
        return vd.regrow_allowed(verdict, self.e_input().provisional, n_e_runs=self._attempt(),
                                 final=self._p(FINAL).exists())

    def _check_e_input(self, inp: StageEInput) -> None:
        p = inp.provisional
        if inp.project_id != self.form.project_id:
            raise StageError(f"E 입력의 project_id({inp.project_id})가 목적 양식({self.form.project_id})과 다르다")
        if not (inp.cultivation_method or "").strip():
            raise StageError("재배 방식(cultivation_method)은 연구원 필수 입력이다([결정 E5]). e/e_input.json에 쓴다")
        if p.e_run_layout == "CROSSOVER_2":                  # [결정 E1] 연구원 확정(2026-12-14)
            raise StageError("e_run_layout CROSSOVER_2(교차 2작기)는 구현하지 않았다(미룸)")
        if p.final_rule == "CUMULATIVE":                     # [결정 E3] 연구원 확정(2026-12-14)
            raise StageError("final_rule CUMULATIVE는 E 작기 자료만으로 확정한다는 원칙과 맞지 않아 쓰지 않는다")
        if p.guide_release_approvers != 1:                   # [결정 E5] 연구원 확정(2026-12-14)
            raise StageError("GUIDE_RELEASE 승인자 수는 1만 구현했다")

    def _e_report_only_risks(self, e_inp: StageEInput, h, protocol) -> list[str]:
        """기르기 전에 알 수 있는, E 결과를 확정할 수 없게 만드는 설정(작기를 다 기른 뒤에야 막히지 않게)."""
        p, acc = e_inp.provisional, self.form.acceptance
        out = []
        d_meets = len(h.validity_inputs.get("meet_rounds") or [])
        reach = vd.meets_count(True, d_meets, p)
        if reach < acc.rounds_meeting_required:
            out.append(f"E가 MEETS여도 충족 횟수 {reach}회 < 목적 양식 rounds_meeting_required "
                       f"{acc.rounds_meeting_required}회(D 충족 {d_meets}회, count_d_runs_toward_required "
                       f"{p.count_d_runs_toward_required}, [결정 E3-a])")
        if sn.sensory_gate(p.sensory_role, acc.sensory_required):
            if p.e_run_layout != "CFM_PLUS_CTL":
                out.append(f"관능이 관문인데 e_run_layout {p.e_run_layout}에는 관행 대조 트레이가 없어 관능 비교를 할 수 없다")
            if len(e_inp.panel) < p.sensory_min_panelists:
                out.append(f"관능이 관문인데 등록한 패널원 {len(e_inp.panel)}명 < sensory_min_panelists "
                           f"{p.sensory_min_panelists}명(예시)")
            free = self.plan.layout.plants_per_shelf - protocol.gcms_plants_per_shelf
            if free < e_inp.sensory.plants_per_sample:
                out.append(f"관능이 관문인데 선반마다 GC-MS 시료가 아닌 식물 {free}개 < 관능 시료 plants_per_sample "
                           f"{e_inp.sensory.plants_per_sample}개")
        return out

    def _guard_final(self, what: str) -> None:
        if self._p(FINAL).exists():
            raise StageError(f"GUIDE_RELEASE를 승인해 E 단계가 끝났다. {what}를 다시 하지 않는다")

    def _guard_open(self, what: str) -> None:
        """지금 E 작기가 끝나지 않았는가: E 단계 종료, 또는 지금 E 작기에서 다시 기르기(REGROW)를 승인했으면 거부한다."""
        self._guard_final(what)
        i = self._attempt()
        rec = self.approved("GUIDE_RELEASE", i) if self._p("reviews.json").exists() else None
        if rec is not None and rec.meta_option == REGROW_OPTION:
            raise StageError(f"GUIDE_RELEASE v{i}에서 다시 기르기(REGROW)를 승인해 {i}번째 E 작기는 닫혔다. {what}를 하지 "
                             "않는다. regrow-design으로 다음 E 작기 설계를 만든다")

    def _guard_d_chain(self, k: int):
        """NEXT_ROUND vK(FINALIZE) 승인이 지금도 유효하고 인계 파일이 그 승인으로 만든 것인지."""
        nr = self._require("NEXT_ROUND", k)
        if nr.meta_option != "FINALIZE":
            raise StageError(f"NEXT_ROUND v{k}가 FINALIZE가 아니다")
        ok = self.verify_terminal().get(HANDOFF)
        if not ok:
            raise StageError("D 인계 파일이 지금 유효한 NEXT_ROUND 승인과 맞지 않는다(STALE). D에서 handoff를 다시 실행한다")
        return nr

    # ------------------------------------------------------------ 16. 확인 재배 설계(DESIGN v(K+1))
    @_command
    def e_design(self, inp: StageEInput | dict | None = None, redo: bool = False) -> Path:
        """E 작기 설계와 DESIGN v(K+1) 검수지. inp가 있으면 E 입력으로 저장한다(작기 시작 전만)."""
        self._guard_final("E 설계")
        if self._attempt() > 1 or (self._p("reviews.json").exists() and self._ever_approved("GUIDE_RELEASE", 1)):
            raise StageError("첫 E 작기 결과로 GUIDE_RELEASE를 승인한 뒤에는 첫 E 설계를 바꾸지 않는다"
                             "(다시 기르기 설계는 regrow-design)")
        if inp is not None:
            if not self._p(HANDOFF).exists():
                raise StageError("D 인계 파일(d/handoff_e.json)이 없다. D에서 FINALIZE 승인 뒤 handoff를 실행한다")
            new = StageEInput.model_validate(_dump(inp))
            self._check_e_input(new)
            k0 = self._e_k()
            if k0 is not None and self._p(_rp(k0, "design")).exists() and self._started_runs_d(k0):
                raise StageError("E 작기를 시작한 뒤에는 E 입력을 바꿀 수 없다")
            self._write(E_INPUT, new)
        k = self.e_round()
        nr = self._guard_d_chain(k)
        h = self.handoff_data()
        if h.validity_inputs["next_round_review_id"] != nr.review_id or h.finalist_id != nr.meta_target:
            raise StageError("인계 파일의 승인 ID·확정 처리가 NEXT_ROUND 승인과 다르다")
        e_inp = self.e_input()
        self._check_e_input(e_inp)
        if self._started_runs_d(k):
            raise StageError("E 작기를 시작한 뒤에는 E 설계를 바꿀 수 없다")
        if not redo and self.approved("DESIGN", k + 1) is not None and self.sheet_path("DESIGN", k + 1).exists():
            return self.sheet_path("DESIGN", k + 1)
        form, d_inp = self.form, self.d_input()
        p = e_inp.provisional
        regm = self._reg_map()
        fid = h.finalist_id
        if fid not in regm or not _same_setpoints(regm[fid].setpoints, h.finalist_setpoints):
            raise StageError(f"확정 처리 {fid}의 처리 등록부 설정값이 인계 파일과 다르다")
        if not _same_setpoints(regm[CONTROL_ID].setpoints, h.control_setpoints):
            raise StageError("관행 대조 설정값이 처리 등록부와 다르다")
        cfm = RoundArm(arm_id=f"R{k}-{CFM_SUFFIX}", role="CONFIRM_TARGET", treatment_id=fid,
                       setpoints=dict(h.finalist_setpoints))
        ctl = RoundArm(arm_id=f"R{k}-{CTL_SUFFIX}", role="CONTROL", treatment_id=CONTROL_ID,
                       setpoints=dict(h.control_setpoints))
        # [결정 E1] 연구원 확정(2026-12-14): CFM_PLUS_CTL = {확정 조합, 관행 대조}, CFM_TWO_TRAYS = 확정 조합 두 트레이
        tray_arms = [cfm, ctl] if p.e_run_layout == "CFM_PLUS_CTL" else [cfm, cfm]
        arms = list({a.arm_id: a for a in tray_arms}.values())
        space = self._proposal(k).search_space
        base = self._base_setpoints()
        duration, protocol, phash, tank = self._d_base()
        problems = self._e_report_only_risks(e_inp, h, protocol)
        if problems:
            raise StageError("이 설정으로는 E 결과가 기른 뒤에도 보고서 전용(REPORT_ONLY)으로만 끝난다. e/e_input.json 또는 "
                             f"목적 양식을 고친다: {problems}")
        for a in arms:
            self._combo_check_point(a.setpoints, space, d_inp, base, tank, a.arm_id)
        shelves = self._combo_shelves()
        run_no = self._run_start(k)
        try:
            runs, rand = layout.combo_run([a.arm_id for a in tray_arms], shelves, run_no, k)
            splan = layout.sample_plan(runs, protocol.gcms_plants_per_shelf)
        except ValueError as e:
            raise StageError(f"E 작기 배치를 만들 수 없다: {e}") from None
        rand = {**rand, "rule": "정렬된 선반 순서로 고정 배정한다(사용자 가정 B6)"}
        splan = {**splan, "rule": "한 작기의 GC-MS 시료는 같은 분석 배치에서 분석한다(분석 순서는 작기 계획이 정한다)"}
        comp = h.validity_inputs["reference_composition"]
        t3 = self._require("TARGET", 3)
        seq = self._design_seq(k)
        design_id = f"DSN-R{k}-{seq:03d}"
        metrics = sorted({str(x["metric"]) for x in h.predictions_draft if x.get("treatment_id") == fid})
        prereg = {"kind": "CONFIRM", "path": "PAIRED_COMBO_E",
                  "arms": [{"arm_id": a.arm_id, "role": a.role, "treatment_id": a.treatment_id} for a in arms],
                  "acceptance": _dump(form.acceptance), "target3_review_id": t3.review_id, "metrics": metrics,
                  "model_version": h.model_version, "reference": comp, "reference_hash": comp["hash"],
                  "final_rule": p.final_rule, "duration_days": duration, "protocol_hash": phash,
                  "rules": "E 작기 판정은 식물 단위 모형 M_P(이 작기 트레이와 DESIGN 승인 때 동결한 합친 기준 자료). "
                           "판정 구간은 양측 정확한 t(예시 수준). 작기·선반 차이는 보정하지 않는다(사용자 가정 B6)",
                  "is_example": True}
        plan_obj = {"design_id": design_id, "arms": _dump(arms), "runs": _dump(runs), "randomization": rand,
                    "sample_plan": splan, "preregistration": prereg}
        p_hash = layout.plan_hash(plan_obj)
        observe_by = (date.today() + timedelta(days=d_inp.e_stage_days)).isoformat()
        preds = []
        for x in sorted(h.predictions_draft, key=lambda x: str(x.get("metric"))):
            if x.get("treatment_id") != fid:
                continue
            pid = f"PRD-R{k}-{fid}-{x['metric']}" + (f"-{seq}" if seq > 1 else "")
            preds.append(LedgerPrediction(
                prediction_id=pid, round_no=k, treatment_id=fid, arm_id=cfm.arm_id, metric=str(x["metric"]),
                scale=x["scale"], reference_basis="POOLED_REFERENCE", mean=x["mean"], sd=x["sd"], lo80=x["lo80"],
                hi80=x["hi80"], observe_by=observe_by, model_version=str(x.get("model_version") or h.model_version),
                target_review_id=t3.review_id, design_id=design_id, plan_hash=p_hash))
        design = RoundDesign(
            design_id=design_id, round_no=k, kind="CONFIRM", next_round_review_id=nr.review_id, arms=arms, runs=runs,
            randomization=rand, sample_plan=splan, preregistration=prereg, plan_hash=p_hash, predictions=preds,
            predictions_hash=predictions_hash(preds), expected=[],
            trace=[f"E 확인 재배 작기 {run_no}: " + ", ".join(f"{s}={a}" for s, a in runs[0].shelf_arms.items())
                   + f"(정렬된 선반 순서로 고정 배정, [결정 E1] {p.e_run_layout})",
                   f"원장 예측 {len(preds)}개(D 인계 초안, 합친 기준 자료 대비, 예시)"])
        # 맹검 부호(운영체제 난수). 처리 칸이 같으면 있던 부호를 그대로 쓴다(설계를 다시 만들어도 부호는 그대로)
        key_d = self._read(SENSORY_KEY)
        want = sorted({a.arm_id for a in arms})
        if key_d is None or sorted(set(key_d["codes"].values())) != want:
            key = sn.new_key(want)
            self._write(SENSORY_KEY, key)
        else:
            key = SensoryKey.model_validate(key_d)
        self._write(_rp(k, "design"), design)
        gate = sn.sensory_gate(p.sensory_role, form.acceptance.sensory_required)   # [결정 E2] 연구원 확정(2026-12-14)
        vin = h.validity_inputs
        extra = EDesignExtra(
            round_no=k, design_id=design_id, run_no=run_no, shelf_arms=dict(runs[0].shelf_arms), cfm_arm=cfm.arm_id,
            ctl_arm=ctl.arm_id if p.e_run_layout == "CFM_PLUS_CTL" else None, finalist_id=fid,
            finalist_setpoints_hash=_sp_hash(h.finalist_setpoints), handoff_hash=content_hash(self._read(HANDOFF)),
            e_input_hash=content_hash(e_inp), reference_composition=comp, reference_hash=comp["hash"],
            reference_includes_e_control=p.reference_includes_e_control,
            sensory_key_hash=content_hash(key), sensory_codes=sorted(key.codes), sensory_gate=gate,
            provisional=p.model_dump(mode="json"), cultivation_method=str(e_inp.cultivation_method),
            d_meet_rounds=[int(x) for x in (vin.get("meet_rounds") or [])],
            rounds_meeting_required=int(form.acceptance.rounds_meeting_required),
            e_stage_days=d_inp.e_stage_days, report_days=d_inp.report_days, design_hash=content_hash(design))
        self._write(E_DESIGN, extra)
        self.audit.append("E_DESIGN_PROPOSED", "DETERMINISTIC", round_no=k, design_id=design_id,
                          hash=content_hash(design), e_design_hash=content_hash(extra))
        return self._sheet("DESIGN", k + 1, None, {
            "design": _dump(design), "e_design": _dump(extra), "e_input": _dump(e_inp),
            "note": "E 확인 재배 작기 하나의 설계다. 승인하면 원장 예측(D 인계 초안)이 등록되고 합친 기준 자료 구성이 "
                    "동결된다. 맹검 부호는 e/sensory_key.json에 있고 검수지에는 부호 목록과 해시만 둔다. 고칠 것이 있으면 "
                    "거부하고 e/e_input.json을 고친 뒤 design --redo를 실행한다(수정 항목 없음). 작기를 시작하면 다시 "
                    "승인할 수 없다"})

    # ------------------------------------------------------------ [결정 E1-b] 다시 기르기 설계(DESIGN v(K+i+1))
    @_command
    def regrow_design(self, redo: bool = False) -> Path:
        """[결정 E1-b] 연구원 확정(2026-12-14): GUIDE_RELEASE vi에서 다시 기르기(REGROW)를 승인한 뒤 (i+1)번째 E 작기 설계와
        DESIGN v(K+i+1) 검수지. 같은 구성(확정 조합·관행 대조 처리와 설정값, 동결 기준 자료 구성·해시, E 입력)으로 E 차수
        K+i(`d/round{K+i}/design.json`)에 작기 하나를 만든다. 원장 예측은 D 인계 초안을 이 설계 ID로 다시 등록한다.
        맹검 부호는 새로 만든다(앞 작기 부호를 기억한 패널원이 시료를 알아보지 않게). 작기를 시작하기 전에는 redo로
        다시 만들 수 있다."""
        self._guard_final("다시 기르기 설계")
        k = self.e_round()
        cur = self._attempt()
        rec = self.approved("GUIDE_RELEASE", cur)
        if rec is not None and rec.meta_option == REGROW_OPTION:
            target = cur + 1
        elif cur > 1:
            target = cur                                    # 이미 만든 다시 기르기 설계(작기 시작 전이면 다시 만든다)
        else:
            raise StageError(f"GUIDE_RELEASE v{cur}에서 다시 기르기(REGROW)를 승인한 기록이 없다. E 판정이 보류(HELD)일 때 "
                             "GUIDE_RELEASE 검수지 meta_option에 REGROW와 사유를 쓰고 review-apply를 실행한다")
        prev = self.approved("GUIDE_RELEASE", target - 1)
        if prev is None or prev.meta_option != REGROW_OPTION:
            raise StageError(f"GUIDE_RELEASE v{target - 1} 다시 기르기(REGROW) 승인이 지금 유효하지 않다(STALE)")
        j = k + target - 1
        if self._started_runs_d(j):
            raise StageError(f"{target}번째 E 작기를 시작한 뒤에는 그 설계를 바꿀 수 없다")
        if (target == cur and not redo and self.approved("DESIGN", j + 1) is not None
                and self.sheet_path("DESIGN", j + 1).exists()):
            return self.sheet_path("DESIGN", j + 1)
        nr = self._guard_d_chain(k)
        h = self.handoff_data()
        e_inp = self.e_input()
        self._check_e_input(e_inp)
        first, extra1 = self._design_d(k), self._e_design(1)
        if extra1.e_input_hash != content_hash(e_inp) or extra1.handoff_hash != content_hash(self._read(HANDOFF)):
            raise StageError("E 입력 또는 인계 파일이 첫 E 설계 뒤 바뀌었다. 다시 기르기는 같은 구성으로만 한다")
        p = e_inp.provisional
        if target > p.regrow_max_e_runs:
            raise StageError(f"E 작기 수 상한 {p.regrow_max_e_runs}([임시 결정 E1-b-cap], 예시값)을 넘는다")
        d_inp = self.d_input()
        by_role = {a.role: a for a in first.arms}
        cfm = by_role["CONFIRM_TARGET"].model_copy(update={"arm_id": f"R{j}-{CFM_SUFFIX}"})
        ctl0 = by_role.get("CONTROL")
        ctl = ctl0.model_copy(update={"arm_id": f"R{j}-{CTL_SUFFIX}"}) if ctl0 is not None else None
        if not _same_setpoints(cfm.setpoints, h.finalist_setpoints) or cfm.treatment_id != h.finalist_id:
            raise StageError("첫 E 설계의 확정 조합이 인계 파일과 다르다")
        regm = self._reg_map()
        if h.finalist_id not in regm or not _same_setpoints(regm[h.finalist_id].setpoints, h.finalist_setpoints):
            raise StageError(f"확정 처리 {h.finalist_id}의 처리 등록부 설정값이 인계 파일과 다르다")
        # [결정 E1] 첫 E 작기와 같은 트레이 구성
        tray_arms = [cfm, ctl] if (p.e_run_layout == "CFM_PLUS_CTL" and ctl is not None) else [cfm, cfm]
        arms = list({a.arm_id: a for a in tray_arms}.values())
        space = self._proposal(k).search_space
        base = self._base_setpoints()
        _, protocol, _, tank = self._d_base()
        for a in arms:
            self._combo_check_point(a.setpoints, space, d_inp, base, tank, a.arm_id)
        run_no = self._run_start(j)
        try:
            runs, rand = layout.combo_run([a.arm_id for a in tray_arms], self._combo_shelves(), run_no, j)
            splan = layout.sample_plan(runs, protocol.gcms_plants_per_shelf)
        except ValueError as e:
            raise StageError(f"E 작기 배치를 만들 수 없다: {e}") from None
        rand = {**rand, "rule": "정렬된 선반 순서로 고정 배정한다(사용자 가정 B6)"}
        splan = {**splan, "rule": "한 작기의 GC-MS 시료는 같은 분석 배치에서 분석한다(분석 순서는 작기 계획이 정한다)"}
        prev_runs = [r.run_no for r in self._e_runs(target - 1)]
        prev_designs = [self._design_d(k + a - 1).design_id for a in range(1, target)]
        seq = self._design_seq(j)
        design_id = f"DSN-R{j}-{seq:03d}"
        prereg = {**first.preregistration,
                  "arms": [{"arm_id": a.arm_id, "role": a.role, "treatment_id": a.treatment_id} for a in arms],
                  "attempt": target, "regrow_review_id": prev.review_id, "previous_runs": prev_runs,
                  "previous_design_ids": prev_designs,
                  "rules": "다시 기른 E 작기다([결정 E1-b] 연구원 확정 2026-12-14). 판정은 식물 단위 모형 M_P로, 모든 E 작기"
                           f"(작기 {prev_runs} + 이 작기)의 확정 조합 트레이를 한 집단으로 합치고 DESIGN 승인 때 동결한 합친 "
                           "기준 자료와 비교한다. 판정 구간은 양측 정확한 t(예시 수준). 작기·선반 차이는 보정하지 않는다"
                           "(사용자 가정 B6)"}
        plan_obj = {"design_id": design_id, "arms": _dump(arms), "runs": _dump(runs), "randomization": rand,
                    "sample_plan": splan, "preregistration": prereg}
        p_hash = layout.plan_hash(plan_obj)
        observe_by = (date.today() + timedelta(days=d_inp.e_stage_days)).isoformat()
        t3 = self._require("TARGET", 3)
        preds = []
        for x in sorted(h.predictions_draft, key=lambda x: str(x.get("metric"))):
            if x.get("treatment_id") != h.finalist_id:
                continue
            pid = f"PRD-R{j}-{h.finalist_id}-{x['metric']}" + (f"-{seq}" if seq > 1 else "")
            preds.append(LedgerPrediction(
                prediction_id=pid, round_no=j, treatment_id=h.finalist_id, arm_id=cfm.arm_id, metric=str(x["metric"]),
                scale=x["scale"], reference_basis="POOLED_REFERENCE", mean=x["mean"], sd=x["sd"], lo80=x["lo80"],
                hi80=x["hi80"], observe_by=observe_by, model_version=str(x.get("model_version") or h.model_version),
                target_review_id=t3.review_id, design_id=design_id, plan_hash=p_hash))
        design = RoundDesign(
            design_id=design_id, round_no=j, kind="CONFIRM", next_round_review_id=nr.review_id, arms=arms, runs=runs,
            randomization=rand, sample_plan=splan, preregistration=prereg, plan_hash=p_hash, predictions=preds,
            predictions_hash=predictions_hash(preds), expected=[],
            trace=[f"다시 기른 E 확인 재배 작기 {run_no}({target}번째 E 작기, GUIDE_RELEASE v{target - 1} REGROW 승인 "
                   f"{prev.review_id}): " + ", ".join(f"{s}={a}" for s, a in runs[0].shelf_arms.items())
                   + f"(정렬된 선반 순서로 고정 배정, [결정 E1] {p.e_run_layout})",
                   f"원장 예측 {len(preds)}개(D 인계 초안, 합친 기준 자료 대비, 예시)"])
        key_name = self._f(SENSORY_KEY, target)
        key_d = self._read(key_name)
        want = sorted({a.arm_id for a in arms})
        if key_d is None or sorted(set(key_d["codes"].values())) != want:
            key = sn.new_key(want)
            self._write(key_name, key)
        else:
            key = SensoryKey.model_validate(key_d)
        self._write(_rp(j, "design"), design)
        extra = extra1.model_copy(update={
            "round_no": j, "design_id": design_id, "run_no": run_no, "shelf_arms": dict(runs[0].shelf_arms),
            "cfm_arm": cfm.arm_id, "ctl_arm": ctl.arm_id if (ctl is not None and ctl in tray_arms) else None,
            "sensory_key_hash": content_hash(key), "sensory_codes": sorted(key.codes), "design_hash": content_hash(design),
            "attempt": target, "regrow_review_id": prev.review_id, "previous_runs": prev_runs})
        self._write(self._f(E_DESIGN, target), EDesignExtra.model_validate(extra.model_dump(mode="json")))
        self.audit.append("E_REGROW_DESIGN_PROPOSED", "DETERMINISTIC", round_no=j, attempt=target, design_id=design_id,
                          regrow_review_id=prev.review_id, hash=content_hash(design))
        return self._sheet("DESIGN", j + 1, None, {
            "design": _dump(design), "e_design": _dump(extra), "e_input": _dump(e_inp),
            "regrow_review_id": prev.review_id, "previous_runs": prev_runs,
            "note": f"[결정 E1-b] 다시 기른 {target}번째 E 작기의 설계다. 첫 E 작기와 같은 처리·설정값·동결 기준 자료다. "
                    "승인하면 원장 예측이 이 설계 ID로 등록된다. 판정은 모든 E 작기를 합쳐 한다. 맹검 부호는 새로 만들었고 "
                    "검수지에는 부호 목록과 해시만 둔다. 고칠 것이 있으면 거부한다(수정 항목 없음)"})

    # ------------------------------------------------------------ 작기 찾기
    def run_scope(self, run_no: int):
        scope = super().run_scope(run_no)
        if isinstance(scope, DRunScope) and scope.d_run.round_no in self._e_rounds():
            return ERunScope(self, scope.d_run)
        return scope

    def _round_deadline_problem(self, k: int) -> str | None:
        """다시 기르기로 연 E 작기 차수(K+1 이상)에는 NEXT_ROUND가 없고 납기 조건도 다시 보지 않는다(K의 FINALIZE와 같음)."""
        rounds = self._e_rounds()
        if k in rounds[1:]:
            return None
        return super()._round_deadline_problem(k)

    def _round_space(self, k: int):
        """E 작기 차수의 하드 필터 재검사는 D가 FINALIZE한 차수 K의 탐색 공간으로 한다."""
        if k in self._e_rounds():
            return super()._round_space(self.e_round())
        return super()._round_space(k)

    def _record_export(self, run: DRun, path: Path) -> None:
        """설정 파일 내보내기 기록: 확정 조합 선반의 설정값 해시와 파일 해시(E 작기마다)."""
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
        extra = self._e_design(self._attempt_of_round(run.round_no))
        rows = self._read(EXPORT_HASHES, {})
        rows[str(run.run_no)] = {"file_hash": file_sha256(path), "cfm_setpoints_hash": self._cfg_cfm_hash(cfg, extra),
                                 "design_id": extra.design_id}
        self._write(EXPORT_HASHES, rows)
        self.audit.append("E_CONFIG_EXPORTED", "DETERMINISTIC", run_no=run.run_no, **rows[str(run.run_no)])

    @staticmethod
    def _cfg_cfm_hash(cfg: dict, extra: EDesignExtra) -> str | None:
        shelves = [s for s, a in extra.shelf_arms.items() if a == extra.cfm_arm]
        hashes = {_sp_hash({**(cfg.get("setpoints") or {}), **((cfg.get("shelf_setpoints") or {}).get(s) or {})})
                  for s in shelves}
        return hashes.pop() if len(hashes) == 1 else None

    def _setpoint_check(self, run: DRun, extra: EDesignExtra) -> tuple[bool, list[str]]:
        """종합 판정 조건 SETPOINT_HASH: 내보낸 설정 파일(지금 내용)의 확정 조합 설정값 해시 = 인계 설정값 해시, 그리고
        지금 파일 해시 = 내보낼 때 기록한 해시."""
        rec = (self._read(EXPORT_HASHES, {}) or {}).get(str(run.run_no))
        p = self._p(f"{run.run_dir}controller_config.json")
        if rec is None or not p.exists():
            return False, ["E 작기 설정 파일을 내보낸 기록이 없다(export-config 또는 가상 시설 시작)"]
        problems = []
        if file_sha256(p) != rec["file_hash"]:
            problems.append("설정 파일이 내보낸 뒤 바뀌었다")
        cfg = json.loads(p.read_text(encoding="utf-8"))
        if self._cfg_cfm_hash(cfg, extra) != extra.finalist_setpoints_hash:
            problems.append("설정 파일의 확정 조합 설정값이 D 인계 설정값과 다르다")
        return not problems, problems

    def _setpoint_checks(self, upto: int) -> tuple[bool, list[str]]:
        """모든 E 작기(1..upto)의 SETPOINT_HASH. 작기가 여럿이면 문제마다 작기 번호를 붙인다."""
        ok_all, out = True, []
        for a in range(1, upto + 1):
            run = self._e_run(a)
            ok, problems = self._setpoint_check(run, self._e_design(a))
            ok_all = ok_all and ok
            out += problems if upto == 1 else [f"작기 {run.run_no}: {x}" for x in problems]
        return ok_all, out

    # ------------------------------------------------------------ 관능평가
    @_command
    def sensory_sheet(self) -> Path:
        """관능 시료 표(부호 → 시료 식물 ID, e/sensory_codes.csv)와 점수 기록 양식(e/sensory_scores_template.csv).
        패널원에게는 부호만 보인다. 시료 식물은 GC-MS 시료가 아닌 식물에서 정렬 순서로 고른다.
        다시 기른 E 작기([결정 E1-b])는 `e/attempt{i}/` 아래에 그 작기 시료·새 부호로 만든다."""
        self._guard_open("관능 시료 표")
        k = self.e_round()
        i = self._attempt()
        self._require("DESIGN", k + i)
        extra = self._e_design()
        e_inp = self.e_input()
        run = self._e_run()
        plan = self.run_plan(run.run_no)
        assign = sn.sample_assignment([(x.plant_id, x.shelf_id) for x in plan.plants], plan.gcms_samples,
                                      run.shelf_arms, e_inp.sensory.plants_per_sample)
        key = SensoryKey.model_validate(self._read(self._f(SENSORY_KEY)))
        if content_hash(key) != extra.sensory_key_hash:
            raise StageError("맹검 부호 파일이 DESIGN 승인 때와 다르다")
        rows = [{"sample_code": c, "plant_ids": " ".join(assign[a])} for c, a in sorted(key.codes.items())]
        self._write(self._f(SENSORY_PLAN), {"run_no": run.run_no, "codes": rows,
                                            "plants_per_sample": e_inp.sensory.plants_per_sample,
                                            "rule": "GC-MS 시료가 아닌 식물에서 식물 ID 정렬 순서로 고른다"})
        self._write_sensory_csv(self._f(SENSORY_CODES), ["sample_code", "plant_ids"],
                                [[r["sample_code"], r["plant_ids"]] for r in rows])
        self._write_sensory_csv(self._f(SENSORY_TEMPLATE), sn.CSV_COLUMNS,
                                [[pnl.panelist_id, c, "", "", ""] for pnl in e_inp.panel for c in sorted(key.codes)])
        self.audit.append("E_SENSORY_SHEET", "DETERMINISTIC", run_no=run.run_no, n_codes=len(rows), attempt=i)
        return self._p(self._f(SENSORY_CODES))

    def _write_sensory_csv(self, name: str, header, rows) -> None:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(list(header))
        w.writerows(rows)
        self._p(name).parent.mkdir(parents=True, exist_ok=True)
        self._p(name).write_text(buf.getvalue(), encoding="utf-8")

    def _sensory_rows(self, attempt: int | None = None) -> list | None:
        p = self._p(self._f(SENSORY_SCORES, attempt))
        if not p.exists():
            return None
        return sn.parse_csv(p.read_text(encoding="utf-8"))

    def _sensory_data_hash(self, attempt: int | None = None) -> str | None:
        rows = self._sensory_rows(attempt)
        if rows is None:
            return None
        return content_hash([r.model_dump(mode="json") for r in sorted(rows, key=lambda r: (r.panelist_id,
                                                                                             r.sample_code))])

    @_command
    def import_sensory(self, path, force: bool = False, reason: str | None = None) -> dict:
        """관능 점수 CSV 등록(지금 E 작기). INTERPRETATION 승인 기록이 있으면 force와 사유가 필요하고 그 승인은 STALE이 된다."""
        self._guard_open("관능 자료 등록")
        k = self.e_round()
        i = self._attempt()
        j = k + i - 1
        self._require("DESIGN", j + 1)
        key = SensoryKey.model_validate(self._read(self._f(SENSORY_KEY)))
        try:
            text = Path(path).read_text(encoding="utf-8")
            rows = sn.parse_csv(text)
        except (OSError, sn.SensoryError) as e:
            raise StageError(f"관능 점수 자료를 읽을 수 없다: {e}") from None
        e_inp = self.e_input()
        problems = sn.check_rows(rows, key, e_inp.sensory, [p.panelist_id for p in e_inp.panel])
        if problems:
            raise StageError("관능 점수 자료 문제: " + "; ".join(problems))
        if self._ever_approved("INTERPRETATION", j):
            if not force or not (reason or "").strip():
                raise StageError(f"INTERPRETATION v{j} 승인 뒤 관능 자료 재등록은 --force와 사유가 필요하다. "
                                 f"INTERPRETATION v{j} 승인은 STALE이 된다")
            self.audit.append("E_SENSORY_REIMPORTED", self.actor, reason=reason, attempt=i)
        self._p(self._f(SENSORY_SCORES)).parent.mkdir(parents=True, exist_ok=True)
        self._write_sensory_csv(self._f(SENSORY_SCORES), sn.CSV_COLUMNS,
                                [[r.panelist_id, r.sample_code, f"{r.quality_score:g}", f"{r.offflavor_score:g}",
                                  r.session_date] for r in rows])
        h = self._sensory_data_hash()
        self._write(self._f(SENSORY_META), {"data_hash": h, "rows": len(rows), "source_file": Path(path).name})
        self.audit.append("E_SENSORY_IMPORTED", self.actor, data_hash=h, rows=len(rows), attempt=i)
        return {"rows": len(rows), "data_hash": h}

    # ------------------------------------------------------------ 17. 분석·종합 판정(INTERPRETATION v(K+i−1))
    def _origins_and_examples(self, runs: list[DRun]) -> tuple[list[str], list[str]]:
        """E 작기 측정 자료 출처와 예시값 사유([결정 E4-a] 판단 재료). 합친 판정이면 모든 E 작기."""
        origins = []
        for run in runs:
            scope = self.run_scope(run.run_no)
            snap = scope._snapshot(scope.data_lock())
            origins.append(str(snap["bundle"].get("origin") or "UNKNOWN"))
        reasons = []
        if self.form.example_values:
            reasons.append("목적 양식이 예시값이다(example_values)")
        if self.d_input().is_example:
            reasons.append("D 입력이 예시값이다")
        e_inp = self.e_input()
        if e_inp.is_example or e_inp.provisional.is_example:
            reasons.append("E 입력·운영 결정에 예시값이 있다")
        return origins, reasons

    def _delivery(self, runs: list[DRun]) -> str:
        origins, reasons = self._origins_and_examples(runs)
        return gd.delivery_status(origins, reasons, self.e_input().provisional)

    def _chain(self, k: int, upto: int) -> tuple[bool, list[str]]:
        """CHAIN_VALID: 모든 E 작기(1..upto)의 DESIGN·DATA_LOCK 승인, 관능 자료 해시, E 입력·인계 파일, 그리고 앞 E 작기의
        INTERPRETATION과 GUIDE_RELEASE 다시 기르기(REGROW) 승인이 지금 유효한가."""
        problems = []
        for a in range(1, upto + 1):
            j = k + a - 1
            if self.approved("DESIGN", j + 1) is None:
                problems.append(f"DESIGN v{j + 1} 승인이 유효하지 않다")
            run = self._e_run(a)
            try:
                self.run_scope(run.run_no).data_lock()
            except StageError:
                problems.append(f"작기 {run.run_no} 잠금 승인이 없다")
            meta = self._read(self._f(SENSORY_META, a))
            if (meta or {}).get("data_hash") != self._sensory_data_hash(a):
                problems.append("관능 자료가 등록 기록과 다르다" + (f"(작기 {run.run_no})" if upto > 1 else ""))
            extra = self._e_design(a)
            if (extra.e_input_hash != content_hash(self.e_input())
                    or extra.handoff_hash != content_hash(self._read(HANDOFF))):
                problems.append("E 입력 또는 인계 파일이 설계 뒤 바뀌었다")
            if a < upto:
                if self.approved("INTERPRETATION", j) is None:
                    problems.append(f"INTERPRETATION v{j} 승인이 유효하지 않다")
                rec = self.approved("GUIDE_RELEASE", a)
                if rec is None or rec.meta_option != REGROW_OPTION:
                    problems.append(f"GUIDE_RELEASE v{a} 다시 기르기(REGROW) 승인이 유효하지 않다")
        return not problems, list(dict.fromkeys(problems))

    @_command
    def analyze(self) -> Path:
        """E 판정 → 관능 분석 → 원장 채점 → 종합 판정 → 에이전트3 S14 초안 → INTERPRETATION v(K+i−1) 검수지.
        [결정 E1-b] 다시 기른 경우(i ≥ 2) 판정·관능은 모든 E 작기를 합친다."""
        self._guard_open("분석")
        k = self.e_round()
        self._guard_d_chain(k)
        i = self._attempt()
        j = k + i - 1
        self._require("DESIGN", j + 1)
        extras = [self._e_design(a) for a in range(1, i + 1)]
        designs = [self._design_d(k + a - 1) for a in range(1, i + 1)]
        runs = [d.runs[0] for d in designs]
        locks = []
        for run in runs:
            scope = self.run_scope(run.run_no)
            if scope._cult().get("pending"):
                raise StageError(f"작기 {run.run_no}: 처리하지 않은 이상 사건이 있다")
            try:
                locks.append(scope.data_lock().review_id)
            except StageError:
                raise StageError(f"작기 {run.run_no}: 잠금 승인이 없다") from None
        for a in range(1, i + 1):
            gate_l = self._round_gate(k + a - 1)
            if not gate_l["ok"]:
                raise StageError(f"LEDGER_TAMPERED: 원장 검증에 실패해 분석하지 않는다: {gate_l['problems']}")
        form, d_inp, e_inp = self.form, self.d_input(), self.e_input()
        p = e_inp.provisional
        h = self.handoff_data()
        e_nos = [r.run_no for r in runs]
        trays, planned = self._combo_trays(self._rounds_runs(k) + e_nos)
        for design, run in zip(designs, runs):
            arms = {a.arm_id: a for a in design.arms}
            for t in trays:
                if t.run_no == run.run_no and arms[run.shelf_arms[t.shelf_id]].treatment_id != t.treatment_id:
                    raise StageError(f"작기 {t.run_no} 선반 {t.shelf_id}: 트레이 처리가 설계 배치와 다르다")

        def shelves(run, extra):
            return ([s for s, a in run.shelf_arms.items() if a == extra.cfm_arm],
                    [s for s, a in run.shelf_arms.items() if extra.ctl_arm and a == extra.ctl_arm])
        run, extra, design = runs[-1], extras[-1], designs[-1]
        cfm_sh, ctl_sh = shelves(run, extra)
        more = [(r.run_no, *shelves(r, x)) for r, x in zip(runs[:-1], extras[:-1])]
        fin = [(t.run_no, t.shelf_id) for t in trays if t.treatment_id == h.finalist_id and t.run_no not in e_nos]
        try:
            gate = jd.judge_e(trays, e_run_no=run.run_no, round_no=j, cfm_shelves=cfm_sh, ctl_shelves=ctl_sh,
                              cfm_id=h.finalist_id, ctl_id=CONTROL_ID if any(m[2] for m in more) or ctl_sh else None,
                              composition=extra.reference_composition, form=form, d_input=d_inp, provisional=p,
                              planned=planned, finalist_trays=fin, more_runs=more)
        except jd.JudgeError as e:
            raise StageError(str(e)) from None
        try:
            sens = sn.analyze_runs(
                [sn.SensoryRun(rows=self._sensory_rows(a), key=SensoryKey.model_validate(self._read(self._f(SENSORY_KEY, a))),
                               cfm_arm=x.cfm_arm, ctl_arm=x.ctl_arm, run_no=r.run_no)
                 for a, (r, x) in enumerate(zip(runs, extras), start=1)],
                protocol=e_inp.sensory, provisional=p, gate=extra.sensory_gate,
                panel_ids=[x.panelist_id for x in e_inp.panel])
        except sn.SensoryError as e:
            raise StageError(str(e)) from None
        sp_ok, sp_problems = self._setpoint_checks(i)
        chain_ok, chain_problems = self._chain(k, i)
        try:
            verdict = vd.decide(gate, sens, frozen_reference_hash=extra.reference_hash, chain_ok=chain_ok,
                                chain_problems=chain_problems, setpoint_hash_ok=sp_ok,
                                d_meets_count=len(extra.d_meet_rounds),
                                rounds_meeting_required=extra.rounds_meeting_required, provisional=p, n_e_runs=i)
        except vd.VerdictError as e:
            raise StageError(str(e)) from None
        if sp_problems:
            verdict = verdict.model_copy(update={"reasons": verdict.reasons + sp_problems})
        scoring = self._score(design, gate, d_inp)
        self._write(self._f(GATE), gate)
        self._write(self._f(SENSORY_RESULT), sens)
        self._write(self._f(VERDICT), verdict)
        self._write(self._f(SCORING), scoring)
        mode = "GUIDE" if verdict.outcome == "E_CONFIRMED" else "REPORT_ONLY"
        values = slot_values(verdict=verdict, gate=gate, sensory=sens, form=form, handoff=h.model_dump(mode="json"),
                             guide=None, mode=mode, lock_ids=locks, design_id=design.design_id,
                             design_ids=[d.design_id for d in designs], regrows=self._regrow_rows(i))
        self._write(self._f(_slots_file("S14")), {"mode": mode, "values": values})
        status = self._draft_doc("S14", mode, values, self._report_limitations(sens, verdict, self._run_lines(i)),
                                 runs)
        self.audit.append("E_ANALYZED", "DETERMINISTIC", round_no=j, outcome=verdict.outcome,
                          e_acceptance=verdict.e_acceptance, sensory=sens.status, s14=status, attempt=i, e_runs=e_nos)
        regrow_ok, regrow_why = self._regrow_status(verdict)
        note = ("E 작기 판정·관능 분석·종합 판정은 Python이 계산했고 승인과 함께 동결된다. 종합 판정은 조건이 모두 "
                "참일 때만 E_CONFIRMED다. S14 보고서는 에이전트3 초안이며 GUIDE_RELEASE에서 검수한다(초안이 없으면 "
                "doc-template --slot S14로 직접 쓴다). 고칠 것이 있으면 거부하고 사유를 남긴다(수정 항목 없음)")
        if i > 1:
            note = (f"[결정 E1-b] E 작기 {i}개(작기 {e_nos})를 합친 판정이다. " + note)
        summary = {"verdict": _dump(verdict), "gate": _dump(gate), "sensory": _dump(sens), "ledger_scoring": scoring,
                   "s14_draft": status, "note": note}
        if i > 1 or regrow_ok:
            summary["regrow"] = {"allowed_next": regrow_ok, "why": regrow_why, "previous": self._regrow_rows(i)}
        return self._sheet("INTERPRETATION", j, None, summary)

    def _score(self, design: RoundDesign, gate: EGateResult, d_inp) -> list[dict]:
        """원장 채점(E 작기 확정 조합, 합친 기준 자료 대비). 정보용이며 종합 판정에 쓰지 않는다."""
        t3 = self._require("TARGET", 3)
        cfm = gate.cfm or {}
        ref = gate.reference or {}
        d_ref = (ref.get("aroma_distance") or {}).get("mean")
        out = []
        for pr in sorted(self._ledger().for_design(design.design_id), key=lambda x: x.prediction_id):
            obs, se = None, None
            if cfm.get("acceptance") != "HELD":
                if pr.metric == AROMA_DISTANCE:
                    d = (cfm.get("aroma_distance") or {}).get("mean")
                    if d and d > 0 and d_ref and d_ref > 0:
                        obs = math.log(d) - math.log(d_ref)
                elif pr.metric == DESIRABILITY:
                    obs = cfm.get("desirability")
                elif pr.metric in (cfm.get("contrast_vs_control") or {}):
                    iv = cfm["contrast_vs_control"][pr.metric]
                    obs, se = iv.get("mean"), iv.get("se")
            try:
                out.append(ledger_score(pr, obs, se, d_inp.stop.surprise_z, current_target_review_id=t3.review_id))
            except ValueError as e:
                raise StageError(f"원장 채점 실패({pr.prediction_id}): {e}") from None
        return out

    @staticmethod
    def _report_limitations(sens: SensoryResult, verdict: EVerdict, run_lines: list[str] | None = None) -> list[str]:
        out = list(run_lines or [gd.ONE_RUN_LINE]) + [
               "기준 자료는 과거 작기 대조 트레이를 합친 것이며 작기·선반 차이를 보정하지 않는다(사용자 가정 B6)",
               "판정 기준·관능 기준·예측 구간 수준은 예시값이다"]
        if sens.status == "MISSING":
            out.append("관능 자료 없음")
        if verdict.outcome != "E_CONFIRMED":
            out.append("생장 가이드를 만들지 않았다(보고서만)")
        return out

    # ------------------------------------------------------------ 결과 문서(S14·S15)
    def _draft_doc(self, slot: str, mode: str, values: dict, limitations: list[str], runs: list[DRun]) -> dict:
        """에이전트3 초안을 받아 검사·렌더링한다. 실패하면 초안 없음 상태를 남긴다."""
        allowed = allowed_evidence(values)
        ctx = {"limitations": limitations, "delivery_status": self._delivery(runs)}
        key = f"E-{slot}-" + "-".join(str(r.run_no) for r in runs)
        if self.client is None:
            doc, check, prov = None, {"ok": False, "error": "NO_CLIENT", "problems": ["LLM 클라이언트 없음"]}, None
        elif slot == "S14":
            doc, check, prov = slots.agent3_report(mode=mode, values=values, allowed_ids=allowed, context=ctx,
                                                   client=self.client, source_key=key)
        else:
            doc, check, prov = slots.agent3_guide_text(values=values, allowed_ids=allowed, context=ctx,
                                                       client=self.client, source_key=key)
        if prov:
            self._log_prov([prov])
        self._write(self._f(_doc_check(slot)), check)
        if doc is None:
            for name in (_doc(slot), _doc_md(slot)):
                if self._p(self._f(name)).exists():
                    self._p(self._f(name)).unlink()
            return {"status": "NO_DRAFT", "problems": check.get("problems"),
                    "next": f"doc-template --slot {slot} → doc-submit --slot {slot} --file <파일>"}
        self._save_doc(doc, values, limitations, runs)
        return {"status": "DRAFTED", "dropped": check.get("dropped")}

    def _save_doc(self, doc: SlotDocument, values: dict, limitations: list[str], runs: list[DRun]) -> None:
        status = self._delivery(runs)
        text = render(doc, values, delivery_status=status, limitations=limitations)
        if doc.slot_id == "S14":
            text += "\n".join(self._discussion_appendix())
        problems = slotcheck.check_rendered(text, delivery_status=status)
        if problems:
            raise StageError(f"{doc.slot_id} 렌더링 검사 실패: {problems}")
        self._write(self._f(_doc(doc.slot_id)), doc)
        self._p(self._f(_doc_md(doc.slot_id))).write_text(text, encoding="utf-8")

    def _discussion_appendix(self) -> list[str]:
        """S14 끝에 붙이는 D 토의 기록(인계 파일 discussion_log). Python이 옮긴 원문이며 에이전트3을 거치지 않는다."""
        log = self.handoff_data().validity_inputs.get("discussion_log")
        if not log:
            return []
        out = ["## 부록: D 단계 토의 기록", "",
               "D 토의 회차 기록과 NEXT_ROUND 승인에서 Python이 그대로 옮겼다. 연구원 메모와 에이전트2 답변은 참고 기록이며 "
               "판정에 쓰지 않았다.", ""]
        for r in log:
            d = r.get("decision") or {}
            target = f"({d['meta_target']})" if d.get("meta_target") else ""
            out += [f"### {r['round_no']}차수: Python 권고 {d.get('recommendation')}, 연구원 결정 "
                    f"{d.get('meta_option')}{target}", ""]
            if d.get("reason"):
                out.append(f"- 결정 사유: {d['reason']}")
            for v in r.get("revisions") or []:
                out.append(f"- 회차 {v.get('revision')}: 연구원 메모 「{v.get('notes') or '없음'}」, "
                           f"에이전트2 답변 「{v.get('note_reply') or '없음'}」")
            out.append("")
        return out

    def _slot_context(self, slot: str) -> tuple[str, dict, list[str]]:
        d = self._read(self._f(_slots_file(slot)))
        if d is None:
            raise StageError(f"{slot} 슬롯 값 표가 없다(" + ("analyze" if slot == "S14" else "guide-build")
                             + "를 먼저 실행한다)")
        if slot == "S14":
            lim = self._report_limitations(SensoryResult.model_validate(self._read(self._f(SENSORY_RESULT))),
                                           EVerdict.model_validate(self._read(self._f(VERDICT))), self._run_lines())
        else:
            lim = list(self._read(self._f(GUIDE))["limitations"])
        return d["mode"], d["values"], lim

    @_command
    def doc_template(self, slot: str) -> Path:
        """연구원 직접 작성용 문서 틀(e/docs/<슬롯>_template.json). 숫자는 슬롯 참조로만 쓴다."""
        if slot not in SLOT_IDS:
            raise StageError(f"슬롯은 {SLOT_IDS} 가운데 하나다")
        mode, values, lim = self._slot_context(slot)
        tpl = {"slot_id": slot, "mode": mode, "author": "",
               "sections": [{"section_id": sid, "title": title, "guidance": g, "body": "", "cited_ids": []}
                            for sid, title, g in sections_for(slot, mode)],
               "open_questions": [], "available_slots": values, "allowed_evidence_ids": sorted(allowed_evidence(values)),
               "limitations_added_by_python": lim,
               "how_to": "절마다 body를 쓴다. 숫자는 {{q:키}}, 상태·ID는 {{v:키}}, 근거 ID 목록은 {{c:키}}로만 쓴다"
                         "(available_slots의 키에서 앞 글자와 쌍점을 뺀 나머지). author에 이름을 쓰고 "
                         "doc-submit --slot " + slot + " --file <이 파일>을 실행한다"}
        name = self._f(f"e/docs/{slot}_template.json")
        self._write(name, tpl)
        return self._p(name)

    @_command
    def doc_submit(self, slot: str, path) -> Path:
        """연구원이 직접 쓴 문서를 같은 슬롯 검사로 받는다(self_authored). 기존 GUIDE_RELEASE 검수지는 STALE이 된다."""
        self._guard_open("문서 제출")
        if slot not in SLOT_IDS:
            raise StageError(f"슬롯은 {SLOT_IDS} 가운데 하나다")
        mode, values, lim = self._slot_context(slot)
        try:
            d = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise StageError(f"문서 파일을 읽을 수 없다: {e}") from None
        author = (d.get("author") or "").strip()
        if not author:
            raise StageError("author(작성 연구원 이름)가 비었다")
        draft = {"sections": [{"section_id": s.get("section_id"), "body": s.get("body") or "",
                               "cited_ids": list(s.get("cited_ids") or [])} for s in d.get("sections") or []],
                 "open_questions": list(d.get("open_questions") or [])}
        res = slotcheck.check_document(draft, slot_id=slot, mode=mode, values=values,
                                       allowed_ids=allowed_evidence(values))
        if not res.ok or res.dropped:
            raise StageError(f"슬롯 검사 실패: {res.problems} {res.dropped}")
        doc = SlotDocument(doc_id=f"DOC-{slot}-SELF", slot_id=slot, mode=mode, self_authored=True, author=author,
                           sections=[DocSection(**s) for s in draft["sections"]],
                           open_questions=draft["open_questions"])
        self._save_doc(doc, values, lim, self._e_runs())
        self._write(self._f(_doc_check(slot)), {"ok": True, "error": None, "problems": [], "dropped": [],
                                                "kept": res.kept, "self_authored": True})
        self.audit.append("E_DOC_SUBMITTED", author, slot=slot, hash=content_hash(doc), attempt=self._attempt())
        return self._p(self._f(_doc_md(slot)))

    # ------------------------------------------------------------ 18. 생장 가이드·발행 검수(GUIDE_RELEASE vi)
    @_command
    def guide_build(self) -> Path:
        """INTERPRETATION v(K+i−1) 승인 뒤: E_CONFIRMED면 생장 가이드(JSON + Markdown) + S15 초안, 아니면 보고서만 요약.
        그리고 GUIDE_RELEASE vi 검수지(i = 지금 E 작기 순번)."""
        self._guard_open("가이드 조립")
        k = self.e_round()
        i = self._attempt()
        j = k + i - 1
        interp = self._require("INTERPRETATION", j)
        verdict = EVerdict.model_validate(self._read(self._f(VERDICT)))
        gate = EGateResult.model_validate(self._read(self._f(GATE)))
        sens = SensoryResult.model_validate(self._read(self._f(SENSORY_RESULT)))
        extra = self._e_design()
        designs = [self._design_d(k + a - 1) for a in range(1, i + 1)]
        design = designs[-1]
        runs = [d.runs[0] for d in designs]
        run = runs[-1]
        h = self.handoff_data()
        locks = [self.run_scope(r.run_no).data_lock().review_id for r in runs]
        origins, reasons = self._origins_and_examples(runs)
        status = gd.delivery_status(origins, reasons, self.e_input().provisional)
        run_lines = self._run_lines(i)
        for name in (GUIDE, GUIDE_MD, REPORT_ONLY, _slots_file("S15")):
            if self._p(self._f(name)).exists():
                self._p(self._f(name)).unlink()
        guide = None
        if verdict.outcome == "E_CONFIRMED":
            dsn = self._require("DESIGN", j + 1)
            plan = self.run_plan(run.run_no)
            cfm_shelf = next(s for s, a in run.shelf_arms.items() if a == extra.cfm_arm)
            sp = {**plan.setpoints.model_dump(), **(plan.shelf_setpoints.get(cfm_shelf) or {})}
            try:
                guide = gd.build_guide(
                    project_id=self.form.project_id, form=self.form, handoff=h.model_dump(mode="json"),
                    verdict=verdict, gate=gate, sensory=sens, provisional=self.e_input().provisional,
                    cultivation_method=extra.cultivation_method, bands=plan.bands, setpoints=sp,
                    design_id=design.design_id, design_review_id=dsn.review_id, data_lock_ids=locks,
                    origins=origins, example_reasons=reasons, duration_days=plan.duration_days,
                    gcms_samples=self._d_base()[1].gcms_plants_per_shelf, acceptance_ci=self.d_input().acceptance_ci,
                    band_source=f"MonitorBand:{plan.plan_id}", run_lines=run_lines if i > 1 else None)
            except (gd.GuideError, ValueError) as e:
                raise StageError(f"생장 가이드를 만들 수 없다: {e}") from None
            self._write(self._f(GUIDE), guide)
            self._p(self._f(GUIDE_MD)).write_text(gd.render_guide_markdown(guide), encoding="utf-8")
            values = slot_values(verdict=verdict, gate=gate, sensory=sens, form=self.form,
                                 handoff=h.model_dump(mode="json"), guide=guide, mode="GUIDE",
                                 lock_ids=locks, design_id=design.design_id,
                                 design_ids=[d.design_id for d in designs], regrows=self._regrow_rows(i))
            self._write(self._f(_slots_file("S15")), {"mode": "GUIDE", "values": values})
            s15 = self._draft_doc("S15", "GUIDE", values, list(guide.limitations), runs)
        else:
            ro = gd.build_report_only(source="E_NOT_CONFIRMED", verdict=verdict, handoff=h.model_dump(mode="json"),
                                      gate=gate, sensory=sens, note="Python 종합 판정이 E_CONFIRMED가 아니라 보고서만 낸다",
                                      run_lines=run_lines if i > 1 else None)
            self._write(self._f(REPORT_ONLY), ro)
            s15 = None
        path = self._write_bundle(i, interp.review_id, verdict, status)
        self.audit.append("E_GUIDE_BUILT", "DETERMINISTIC", outcome=verdict.outcome, delivery_status=status,
                          guide_id=guide.guide_id if guide else None, s15=s15, attempt=i)
        return path

    def _doc_entry(self, slot: str, attempt: int | None = None) -> dict | None:
        d = self._read(self._f(_doc(slot), attempt))
        if d is None:
            return None
        doc = SlotDocument.model_validate(d)
        md = self._p(self._f(_doc_md(slot), attempt))
        return {"hash": content_hash(doc), "rendered_hash": file_sha256(md) if md.exists() else None,
                "self_authored": doc.self_authored, "author": doc.author, "mode": doc.mode,
                "check": self._read(self._f(_doc_check(slot), attempt))}

    def _write_bundle(self, i: int, interp_id: str, verdict: EVerdict, status: str) -> Path:
        guide = self._read(self._f(GUIDE, i))
        ro = self._read(self._f(REPORT_ONLY, i))
        docs = {s: e for s in SLOT_IDS if (e := self._doc_entry(s, i)) is not None}
        regrow_ok, regrow_why = self._regrow_status(verdict)
        allowed = vd.allowed_options(verdict, regrow=regrow_ok)
        acks = ["TEST_ONLY"] if (guide is not None and status == "TEST_ONLY") else []
        b = GuideReleaseBundle(
            mode="GUIDE" if guide is not None else "REPORT_ONLY", interpretation_review_id=interp_id,
            verdict_hash=content_hash(verdict), guide_hash=content_hash(guide) if guide else None,
            guide_markdown_hash=file_sha256(self._p(self._f(GUIDE_MD, i))) if guide else None,
            report_only_hash=content_hash(ro) if ro else None, documents=docs, delivery_status=status,
            allowed_options=allowed, requires_ack=acks, attempt=i)
        self._write(self._f(BUNDLE, i), b)
        missing = [s for s in (("S14", "S15") if guide is not None else ("S14",)) if s not in docs]
        note = ("meta_option에 RELEASE(생장 가이드 발행) 또는 REPORT_ONLY(보고서만)를 쓴다. 연구원은 Python 판정을 "
                "낮추기만 할 수 있다(E_CONFIRMED가 아니면 REPORT_ONLY만). TEST_ONLY 가이드를 발행하려면 flag_acks에 "
                "{flag: TEST_ONLY, reason}을 쓴다. 문서가 없으면 doc-template·doc-submit 뒤 guide-build를 다시 "
                "실행한다. 고칠 것이 있으면 거부한다(수정 항목 없음)")
        if regrow_ok:
            note = ("[결정 E1-b] E 판정이 보류(HELD)다. 보고서만(REPORT_ONLY) 또는 다시 기르기(REGROW)를 고른다. REGROW는 "
                    "reason(사유)이 필요하고, 승인하면 발행·지식 DB 기록 없이 이 작기 결과를 e/regrows.json에 남긴 뒤 "
                    "regrow-design으로 같은 구성의 E 작기를 하나 더 만든다(판정은 E 작기들을 합쳐 한다). " + note)
        return self._sheet("GUIDE_RELEASE", i, None, {
            "bundle": _dump(b), "verdict": _dump(verdict),
            "guide_markdown": self._p(self._f(GUIDE_MD, i)).read_text(encoding="utf-8") if guide else None,
            "report_only": ro, "missing_documents": missing,
            "documents": {s: self._p(self._f(_doc_md(s), i)).read_text(encoding="utf-8") for s in docs},
            "regrow": {"allowed": regrow_ok, "why": regrow_why, "e_runs": [r.run_no for r in self._e_runs(i)]},
            "note": note},
            extra_fields={"allowed_options": allowed, "requires_ack": acks, "meta_option": None, "flag_acks": []})

    # ------------------------------------------------------------ 검수 훅
    def _e_versions(self) -> set[tuple[str, int]]:
        """E 검수 대상(종류, 버전): 모든 E 작기의 DESIGN v(j+1)·INTERPRETATION vj와 GUIDE_RELEASE v1..n."""
        rounds = self._e_rounds()
        out = {("DESIGN", j + 1) for j in rounds} | {("INTERPRETATION", j) for j in rounds}
        return out | {("GUIDE_RELEASE", a) for a in range(1, len(rounds) + 1)}

    def _artifact(self, kind: str, version: int):
        k = self._e_k()
        if k is not None:
            rounds = self._e_rounds()
            if kind == "DESIGN" and version == k + 1:
                nr = self._require("NEXT_ROUND", k)
                if nr.meta_option != "FINALIZE":
                    raise StageError(f"NEXT_ROUND v{k}가 FINALIZE가 아니라 E 설계가 없다")
                design = self._read(_rp(k, "design"))
                if design is None or design.get("next_round_review_id") != nr.review_id:
                    raise StageError("E 설계가 지금 NEXT_ROUND 승인으로 만든 것이 아니다")
                return {"next_round_review_id": nr.review_id, "design": design, "e_design": self._read(E_DESIGN),
                        "e_input": self._read(E_INPUT), "handoff_hash": content_hash(self._read(HANDOFF)),
                        "sensory_key_hash": content_hash(self._read(SENSORY_KEY))}
            if kind == "DESIGN" and version - 1 in rounds[1:]:
                # [결정 E1-b] 다시 기른 E 작기 설계: 앞 E 작기 GUIDE_RELEASE REGROW 승인이 부모다
                a = self._attempt_of_round(version - 1)
                rr = self._require("GUIDE_RELEASE", a - 1)
                if rr.meta_option != REGROW_OPTION:
                    raise StageError(f"GUIDE_RELEASE v{a - 1}가 다시 기르기(REGROW)가 아니라 {a}번째 E 작기 설계가 없다")
                extra = self._read(self._f(E_DESIGN, a))
                if extra is None or extra.get("regrow_review_id") != rr.review_id:
                    raise StageError("다시 기르기 설계가 지금 GUIDE_RELEASE REGROW 승인으로 만든 것이 아니다")
                return {"regrow_review_id": rr.review_id, "design": self._read(_rp(version - 1, "design")),
                        "e_design": extra, "e_input": self._read(E_INPUT),
                        "handoff_hash": content_hash(self._read(HANDOFF)),
                        "sensory_key_hash": content_hash(self._read(self._f(SENSORY_KEY, a)))}
            if kind == "INTERPRETATION" and version in rounds:
                a = self._attempt_of_round(version)
                d = self._require("DESIGN", version + 1)
                run = self._e_run(a)
                if a == 1:
                    ok, problems = self._setpoint_check(run, self._e_design(1))
                    return {"design_review_id": d.review_id, "lock_review_id": self._lock_id(run.run_no),
                            "gate": self._read(GATE), "sensory": self._read(SENSORY_RESULT),
                            "verdict": self._read(VERDICT), "scoring": self._read(SCORING),
                            "sensory_data_hash": self._sensory_data_hash(1), "setpoint_check": [ok, problems]}
                ok, problems = self._setpoint_checks(a)
                return {"design_review_id": d.review_id, "lock_review_id": self._lock_id(run.run_no),
                        "gate": self._read(self._f(GATE, a)), "sensory": self._read(self._f(SENSORY_RESULT, a)),
                        "verdict": self._read(self._f(VERDICT, a)), "scoring": self._read(self._f(SCORING, a)),
                        "sensory_data_hash": self._sensory_data_hash(a), "setpoint_check": [ok, problems],
                        "previous": [{"attempt": b, "design_review_id": self._require("DESIGN", k + b).review_id,
                                      "lock_review_id": self._lock_id(self._e_run(b).run_no),
                                      "interpretation_review_id": self._require("INTERPRETATION", k + b - 1).review_id,
                                      "regrow_review_id": self._require("GUIDE_RELEASE", b).review_id,
                                      "sensory_data_hash": self._sensory_data_hash(b)} for b in range(1, a)]}
            if kind == "GUIDE_RELEASE" and 1 <= version <= len(rounds):
                interp = self._require("INTERPRETATION", k + version - 1)
                bundle = self._read(self._f(BUNDLE, version))
                if bundle is None or bundle.get("interpretation_review_id") != interp.review_id:
                    raise StageError("발행 묶음이 지금 INTERPRETATION 승인으로 만든 것이 아니다. guide-build를 다시 실행한다")
                md = self._p(self._f(GUIDE_MD, version))
                return {"bundle": bundle, "guide": self._read(self._f(GUIDE, version)),
                        "report_only": self._read(self._f(REPORT_ONLY, version)),
                        "guide_md_hash": file_sha256(md) if md.exists() else None,
                        "documents": {s: self._doc_entry(s, version) for s in SLOT_IDS}}
        if kind in E_KINDS:
            raise StageError(f"{kind} v{version} 검수 대상이 없다")
        return super()._artifact(kind, version)

    def _approved(self, kind: str, version: int | None):
        rec = super()._approved(kind, version)
        if not rec:
            return rec
        k = self._e_k()
        if k is None:
            return None if kind in E_KINDS else rec
        if (kind, rec.version) in self._e_versions() or kind in E_KINDS:
            try:
                if rec.artifact_hash != self._current_artifact_hash(kind, rec.version):
                    return None
            except (StageError, ValueError):
                return None
        return rec

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        k = self._e_k()
        edits = sheet.get("edits") or {}
        if kind in E_KINDS or (k is not None and (kind, version) in self._e_versions()):
            if any(edits.get(x) for x in edits):
                raise StageError(f"{kind}에는 수정 항목이 없다. 고칠 것이 있으면 거부하고 사유를 남긴다")
        if kind == "GUIDE_RELEASE":
            cur = self._attempt()
            if k is None or version != cur:
                raise StageError(f"GUIDE_RELEASE는 지금 E 작기 순번의 버전(v{cur})만 받는다")
            if self._p(FINAL).exists():
                raise StageError("이미 GUIDE_RELEASE를 승인해 발행을 마쳤다")
            if sheet.get("decision") != "REJECTED":
                verdict = EVerdict.model_validate(self._read(self._f(VERDICT)))
                regrow_ok, regrow_why = self._regrow_status(verdict)
                try:
                    opt = vd.downgrade_only(verdict, sheet.get("meta_option"), regrow=regrow_ok)
                except vd.VerdictError as e:
                    raise StageError(str(e) + (f"(지금: {regrow_why})" if sheet.get("meta_option") == REGROW_OPTION
                                               else "")) from None
                bundle = GuideReleaseBundle.model_validate(self._read(self._f(BUNDLE)))
                need = ("S14", "S15") if opt == "RELEASE" else ("S14",)
                miss = [s for s in need if s not in bundle.documents]
                if miss:
                    raise StageError(f"문서 {miss}가 없다. doc-template·doc-submit 뒤 guide-build를 다시 실행한다")
                if opt == "RELEASE":
                    if bundle.mode != "GUIDE":
                        raise StageError("생장 가이드가 없어 RELEASE를 고를 수 없다")
                    given = {a.get("flag"): a.get("reason") for a in sheet.get("flag_acks") or []}
                    lack = [f for f in bundle.requires_ack if not (isinstance(given.get(f), str) and given[f].strip())]
                    if lack:
                        raise StageError(f"flag_acks에 {lack} 확인과 사유가 필요하다")
                if opt == "REPORT_ONLY" and bundle.documents["S14"].get("mode") == "GUIDE" and not sheet.get("reason"):
                    raise StageError("E_CONFIRMED인데 보고서만 고르면 사유(reason)가 필요하다")
                if opt == REGROW_OPTION and not (isinstance(sheet.get("reason"), str) and sheet["reason"].strip()):
                    raise StageError("다시 기르기(REGROW)에는 사유(reason)가 필요하다([결정 E1-b])")
            return super()._check_sheet(kind, version, sheet)
        super()._check_sheet(kind, version, sheet)

    @_command
    def apply_review(self, kind: str, version: int):
        rec = super().apply_review(kind, version)
        if kind == "GUIDE_RELEASE" and rec.decision in APPROVED_DECISIONS:
            if rec.meta_option == REGROW_OPTION:
                self._record_regrow(rec)
            else:
                self._finalize(rec)
        return rec

    def _record_regrow(self, rec) -> None:
        """[결정 E1-b] GUIDE_RELEASE vi REGROW 승인 뒤: e/final.json·지식 DB는 쓰지 않고 이 E 작기의 보류 결과와 연구원 선택을
        `e/regrows.json`에 남긴다(판정·관능·묶음 파일은 그 작기 위치에 그대로 남아 승인 해시로 묶인다).
        지식 DB에는 E 단계를 마칠 때(마지막 GUIDE_RELEASE) 이 기록을 앞 E 작기 이력으로 함께 넣는다."""
        rows = self._read(REGROWS, [])
        if any(r.get("review_id") == rec.review_id for r in rows):
            return
        i = rec.version
        verdict = self._read(self._f(VERDICT, i)) or {}
        gate = self._read(self._f(GATE, i)) or {}
        rows.append({"attempt": i, "review_id": rec.review_id, "reviewer": rec.reviewer, "reason": rec.reason,
                     "decided_at": rec.decided_at, "run_no": self._e_run(i).run_no,
                     "e_acceptance": verdict.get("e_acceptance"), "hold_reason": (gate.get("cfm") or {}).get("hold_reason"),
                     "outcome": verdict.get("outcome"), "verdict_hash": content_hash(verdict),
                     "gate_hash": content_hash(gate), "bundle_hash": content_hash(self._read(self._f(BUNDLE, i)))})
        self._write(REGROWS, rows)
        self.audit.append("E_REGROW_CHOSEN", rec.reviewer, attempt=i, review_id=rec.review_id, reason=rec.reason,
                          run_no=rows[-1]["run_no"])

    def _finalize(self, rec) -> None:
        """GUIDE_RELEASE 승인 뒤: e/final.json과 지식 DB 축적(EXPERIMENT·VERDICT·GUIDE 또는 REPORT).
        [결정 E1-b] 다시 기른 경우 EXPERIMENT에 모든 E 작기 번호와 앞 E 작기 이력(보류 판정·다시 기르기 승인)을 넣는다."""
        old = self._read(FINAL)
        if old is not None and old.get("review_id") == rec.review_id:
            return
        k = self.e_round()
        i = rec.version
        verdict = EVerdict.model_validate(self._read(self._f(VERDICT, i)))
        bundle = GuideReleaseBundle.model_validate(self._read(self._f(BUNDLE, i)))
        h = self.handoff_data()
        runs = self._e_runs(i)
        run = runs[-1]
        origins, reasons = self._origins_and_examples(runs)
        test_only = bundle.delivery_status == "TEST_ONLY" or any(o != "CSV" for o in origins)
        store = KnowledgeStore(self.dir.parent / "_knowledge")
        pid = self.form.project_id
        exp = {"project_id": pid, "round_no": k, "run_no": run.run_no, "finalist_id": h.finalist_id,
               "finalist_setpoints": h.finalist_setpoints, "control_setpoints": h.control_setpoints,
               "cultivar": h.validity_inputs.get("cultivar"), "gate": self._read(self._f(GATE, i)),
               "sensory": self._read(self._f(SENSORY_RESULT, i)), "origins": origins, "example_reasons": reasons}
        meta = {"run_no": run.run_no}
        if i > 1:
            prev = [{**r, "verdict": self._read(self._f(VERDICT, r["attempt"])),
                     "gate": self._read(self._f(GATE, r["attempt"]))} for r in self._regrow_rows(i)]
            exp.update({"e_runs": [r.run_no for r in runs], "e_rounds": [k + a for a in range(i)],
                        "previous_attempts": prev})
            meta["e_runs"] = [r.run_no for r in runs]
        rows = [store.put("EXPERIMENT", pid, exp, test_only=test_only, meta=meta),
                store.put("VERDICT", pid, {"verdict": verdict.model_dump(mode="json"), "review_id": rec.review_id},
                          test_only=test_only, meta={"outcome": verdict.outcome})]
        if rec.meta_option == "RELEASE":
            guide = self._read(self._f(GUIDE, i))
            rows.append(store.put("GUIDE", pid, guide, test_only=test_only,
                                  meta={"guide_id": guide["guide_id"], "delivery_status": guide["delivery_status"]}))
            out_doc = {"guide_id": guide["guide_id"], "delivery_status": guide["delivery_status"]}
        else:
            ro = self._read(self._f(REPORT_ONLY, i))
            if ro is None:
                ro = gd.build_report_only(source="RESEARCHER_CHOICE", verdict=verdict, handoff=h.model_dump(mode="json"),
                                          gate=None, sensory=None,
                                          note=f"연구원이 보고서만 골랐다(사유: {rec.reason})",
                                          run_lines=self._run_lines(i) if i > 1 else None).model_dump(mode="json")
                self._write(self._f(REPORT_ONLY, i), ro)
            rows.append(store.put("REPORT", pid, {"report_only": ro, "s14": self._read(self._f(_doc("S14"), i))},
                                  test_only=test_only, meta={"source": ro["source"]}))
            out_doc = {"report_only_source": ro["source"]}
        final = {"review_id": rec.review_id, "option": rec.meta_option, "outcome": verdict.outcome,
                 "delivery_status": bundle.delivery_status, "test_only": test_only,
                 "knowledge_entries": [r["entry_hash"] for r in rows], **out_doc}
        if i > 1:
            final.update({"attempt": i, "e_runs": [r.run_no for r in runs],
                          "regrow_review_ids": [r["review_id"] for r in self._regrow_rows(i)]})
        self._write(FINAL, final)
        self.audit.append("E_RELEASED", rec.reviewer, option=rec.meta_option, review_id=rec.review_id,
                          test_only=test_only, attempt=i)

    def review_owner(self, kind: str, version: int):
        if kind in E_KINDS:
            return self
        return super().review_owner(kind, version)

    # ------------------------------------------------------------ 재잠금(E 작기)
    def _relock_downstream(self, run_no: int) -> list[str]:
        k = self._e_k()
        if k is not None:
            a = self._attempt_of_round(self._round_of_run(run_no))
            if a is not None:
                out = []
                for b in range(a, self._attempt() + 1):
                    if self._ever_approved("INTERPRETATION", k + b - 1):
                        out.append(f"INTERPRETATION v{k + b - 1}")
                    if self._ever_approved("GUIDE_RELEASE", b):
                        out.append(f"GUIDE_RELEASE v{b}")
                return out
        return super()._relock_downstream(run_no)

    def _relock_blocked(self, run_no: int) -> str | None:
        k = self._e_k()
        if k is not None:
            a = self._attempt_of_round(self._round_of_run(run_no))
            if a is not None:
                if self._p(FINAL).exists():
                    return "GUIDE_RELEASE를 승인해 E 단계가 끝났다"
                if self._ever_approved("GUIDE_RELEASE", a):
                    return (f"GUIDE_RELEASE v{a}에서 다시 기르기(REGROW)를 승인해 {a}번째 E 작기 결과로 다음 E 작기를 열었다"
                            "([결정 E1-b])")
                return None
        return super()._relock_blocked(run_no)

    # ------------------------------------------------------------ 지식 DB·상태
    def knowledge_verify(self) -> dict:
        return KnowledgeStore(self.dir.parent / "_knowledge").verify()

    def _next_step(self, has: bool) -> str | None:
        """다음 연구원 명령(안내용)."""
        if self._p(FINAL).exists():
            return None
        k, i = self.e_round(), self._attempt()
        j = k + i - 1
        rec = self.approved("GUIDE_RELEASE", i) if has else None
        if rec is not None and rec.meta_option == REGROW_OPTION:
            return "regrow-design"
        if not self._p(_rp(j, "design")).exists():
            return "design"
        if not (has and self.approved("DESIGN", j + 1)):
            return f"review-apply --kind DESIGN --version {j + 1}"
        run = self._e_run(i)
        if not self.run_scope(run.run_no)._has_lock():
            return f"export-config·import-measurements·lock-data --run {run.run_no}"
        if not self._p(self._f(SENSORY_SCORES)).exists():
            return "sensory-sheet → import-sensory"
        if not (has and self.approved("INTERPRETATION", j)):
            return "analyze → review-apply --kind INTERPRETATION --version " + str(j)
        return f"guide-build → review-apply --kind GUIDE_RELEASE --version {i}"

    @_command
    def status(self) -> dict:
        s = super().status()
        k = self._e_k()
        has = self._p("reviews.json").exists()
        e = {"e_input": self._p(E_INPUT).exists(), "round": k}
        if k is not None:
            i = self._attempt()
            j = k + i - 1
            verdict = self._read(self._f(VERDICT))
            e.update({"attempt": i, "e_round": j,
                      "DESIGN": bool(self.approved("DESIGN", j + 1)) if has else False,
                      "INTERPRETATION": bool(self.approved("INTERPRETATION", j)) if has else False,
                      "GUIDE_RELEASE": bool(self.approved("GUIDE_RELEASE", i)) if has else False,
                      "sensory_imported": self._p(self._f(SENSORY_SCORES)).exists(),
                      "verdict": (verdict or {}).get("outcome"),
                      "documents": {s_: self._p(self._f(_doc(s_))).exists() for s_ in SLOT_IDS},
                      "final": self._read(FINAL)})
            attempts = []
            for a in range(1, i + 1):
                ja = k + a - 1
                rec = self.approved("GUIDE_RELEASE", a) if has else None
                run = self._e_run(a) if self._p(_rp(ja, "design")).exists() else None
                attempts.append({"attempt": a, "round": ja, "run_no": run.run_no if run else None,
                                 "DESIGN": bool(has and self.approved("DESIGN", ja + 1)),
                                 "INTERPRETATION": bool(has and self.approved("INTERPRETATION", ja)),
                                 "GUIDE_RELEASE": rec.meta_option if rec else None,
                                 "e_acceptance": (self._read(self._f(VERDICT, a)) or {}).get("e_acceptance")})
            e["attempts"] = attempts
            if verdict is not None and self._p(E_INPUT).exists():
                ok, why = self._regrow_status(EVerdict.model_validate(verdict))
                e["regrow"] = {"allowed": ok, "why": why, "records": self._read(REGROWS, [])}
            try:
                e["next"] = self._next_step(has)
            except (StageError, ValueError):
                e["next"] = None
        s["E"] = e
        return s


def load_template(crop: str) -> dict:
    """E 입력 양식(예시값). 작물 값은 양식 데이터에만 있다."""
    src = DATA_DIR / "templates" / f"stage_e.{crop}.json"
    if not src.exists():
        raise StageError(f"이 작물 프로파일의 E 입력 양식이 없다: {src.name}")
    try:
        return json.loads(src.read_text(encoding="utf-8"))
    except ValueError as e:
        raise StageError(f"E 입력 양식을 읽을 수 없다: {e}") from None
