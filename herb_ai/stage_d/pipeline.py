"""D 단계(2차수~: 조합 최적화) 흐름. 단계안 3장 D 13~15번, 설계 docs/decisions/stage_d_design.md 9장·12.4절.

13. Python 게이트(G0-1~G0-6, G-k) → 1차수 소급 판정(v2) → 합동 분산 → 현 최적 → 대리 모델 → 후보 → 정지 평가
    → (CONTINUE 허용 시) 에이전트2 수정안·예상 결과 → [NEXT_ROUND v(k)] → 배치·측정 계획·사전 등록·원장 예측
    → [DESIGN v(k+1)] → 원장 등록
14. 작기마다 `run_scope(n)`으로 B 단계와 같은 실행·감시·수확·[DATA_LOCK](작기 시작 전 G-LEDGER 게이트)
    → 원장 검증 → 측정 모형 판정·비교·채점 → 에이전트3 판정 기록 초안 → [INTERPRETATION v(k)]
15. 정지 규칙 권고는 다음 NEXT_ROUND 검수지의 기본값이다. FINALIZE면 `handoff`, STOP·ADJUST_TARGET이면 `stop_report`.

승인 사슬(9.1~9.3절): 각 승인의 검수 대상에는 앞 승인 ID가 들어가고, 승인 뒤 내용이나 앞 승인이 바뀌면 그 승인은
유효하지 않다(STALE). NEXT_ROUND v ≥ 2와 INTERPRETATION v ≥ 2는 늘 다시 해시하고, DESIGN v ≥ 3은 그 차수 작기 파일의
design_review_id까지 확인한다. D 범위에서 산출물을 계산할 수 없으면 승인은 없는 것으로 본다(실패하면 닫는다).
에이전트 호출은 `slots`를 거쳐서만 한다(11장 #27). 판정·수준·배치·정지 판단은 모두 Python이 한다.
0차수·C 파일과 A·B·C 승인은 건드리지 않는다. 계수·임계값·횟수·기간은 모두 예시값이다(`StageDInput`).

경로 선택(docs/decisions/stage_d_paired_combo.md 1장): C 설계 layout이 PAIRED_SCREEN이면 새 경로(PAIRED_COMBO,
작기 단위 조합 토의 반복)다. 새 경로 메서드는 `combo_flow.ComboFlowMixin`에 있고, 아래 공개 메서드와 검수 훅은
`_paired()`로 위임한다. CROSSOVER(또는 layout 키가 없는 옛 설계)면 이 파일의 옛 경로 그대로다.
"""
from __future__ import annotations

import functools
import json
import math
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from herb_ai.core.composition import is_detected
from herb_ai.core.hashing import canonical_json, content_hash
from herb_ai.domain.round0 import GcmsRow, HarvestRow, MeasurementProtocol, Round0Input, Round0Plan
from herb_ai.domain.round1 import CONTROL_ARM as C_CONTROL_ARM, Round1Report
from herb_ai.domain.round_d import (
    AROMA_DISTANCE, DESIRABILITY, FRESH_WEIGHT, INTENSITY, AcceptanceEntry, ComboRoundProposal, DRun, HandoffE,
    LedgerPrediction, NextRoundProposal, RoundArm, RoundDesign, RoundModification, RoundReport, SafetyRule,
    SearchSpace, StageDInput, SurrogateSnapshot, TreatmentRecord, UnitSummary,
)
from herb_ai.knowledge.catalogs import DATA_DIR
from herb_ai.stage_a.pipeline import StageError, _dump, table_from_json
from herb_ai.stage_b.analysis import map_compounds
from herb_ai.stage_b.design import DesignError, make_plan
from herb_ai.stage_c.pipeline import RunScope, StageC
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d import acquire
from herb_ai.stage_d import analysis as an
from herb_ai.stage_d import layout
from herb_ai.stage_d import slots
from herb_ai.stage_d import space as sp
from herb_ai.stage_d import stats
from herb_ai.stage_d import stop_rule as sr
from herb_ai.stage_d import surrogate as sg
from herb_ai.stage_d.combo_flow import ComboFlowMixin
from herb_ai.stage_d.ledger import Ledger, calibration, predictions_hash

CONTROL_ID = "TRT001"                         # 처리 등록부의 대조군 ID(설계 3.1절)
CONTINUE_OPTIONS = sr.CONTINUE_OPTIONS
TERMINAL_OPTIONS = sr.TERMINAL_OPTIONS
EXPLORE_MULTIPLIER = 4.0 / 3.0                # 유든 대비 분산 배수(예시 설계, 3.3절)
CONFIRM_MULTIPLIER = 1.0                      # 교차 대비 분산 배수
D_INPUT = "d/d_input.json"
TREATMENTS = "d/treatments.json"
LEDGER = "d/ledger.jsonl"
TERMINAL_FILES = {"d/handoff_e.json": "FINALIZE", "d/stop_report.json": "STOP",
                  "d/adjust_target.json": "ADJUST_TARGET"}   # D 종료 산출물(8.7절)
EDIT_KEYS = ("accept_modifications", "set_candidate_value")
APPROVED_DECISIONS = ("APPROVED", "APPROVED_WITH_EDITS")
NEXT_ROUND_NOTE = (
    "meta_option에 FINALIZE / CONTINUE / CONFIRM_ROUND / STOP / ADJUST_TARGET 가운데 하나를 쓴다(allowed_options 안). "
    "FINALIZE·CONFIRM_ROUND는 meta_target(처리 ID)이 필요하다. 권고(recommendation)와 다르게 고르면 reason이 필요하다. "
    "CONTINUE면 requires_ack의 플래그마다 flag_acks에 {flag, reason}을 쓴다. 에이전트2 수정안을 쓰려면 "
    "edits.accept_modifications에 {modification_id, reason}을, 후보 값을 직접 바꾸려면 edits.set_candidate_value에 "
    "{factor_code, value, reason}을 쓴다(CONTINUE일 때만, 사유 필수, AI 검증 전 연구원 수정으로 표시). "
    "응답하지 않으면 아무것도 진행하지 않는다(MAINTAIN)")
LIMITATIONS = [
    "탐색은 시험 범위 주변의 국소 개선 + 확인이다. 생장 가이드는 시험한 것 가운데 최선이다(설계 13.1 #1)",
    "한 차수로 검출할 수 있는 바람직도 차이가 크다(유든 대비 분산 4/3·v). 작은 개선은 실측으로 확인할 수 없다",
    "분산 사전(ν₀ = 2, ω₀², 작기 간 분산 사전)은 가정값이고 초기 판정을 좌우한다",
    "결과 사이 사후 상관 0, 대조군 기준값 점추정 고정, 비교에서 작기 간 분산 제외, ν 최솟값 공통 척도는 근사다",
    "바람직도 정규화(향 점수 0 = 대조군 거리 × 2)는 대조군 거리에 따라 불안정하다",
    "C 1차수 산입에는 선택 편향이 남는다. E 단계의 독립 확인 재배가 최종 방어선이다",
    "판정은 차수마다 동결하며 나중에 분산 추정이 좋아져도 고치지 않는다",
    "원적색 비율과 광주기는 가상 시설이 측정값을 내지 않아 감시하지 않는다",
    "가상 재배 시설 정답은 모두 가정값이다. 실제 장비 작동 경로는 없다",
]


def _now_us() -> str:
    """원장 등록·작기 시작 시각(시간대 있는 ISO, 마이크로초). 같은 초 안의 등록과 시작을 구분한다."""
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _command(fn):
    """공개 명령 1회 안에서만 승인 확인 메모를 쓴다(설계 9.3절 확인 비용). 파일을 쓰면 메모를 비운다."""
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        with self._memo_scope():
            return fn(self, *args, **kwargs)
    return wrapper


def _rp(k: int, name: str) -> str:
    return f"d/round{k}/{name}.json"


def _unique_registry(rows: list):
    """처리 등록부의 처리 ID는 유일해야 한다. 같은 ID가 둘 이상이면 어느 설정값이 맞는지 정할 수 없으므로 거부한다
    (뒤에 덧붙인 행이 앞 행을 덮어 승인 해시 밖에서 실행 설정값이 바뀌는 길을 막는다, D 검수 2026-12-12)."""
    ids = [r.treatment_id if isinstance(r, TreatmentRecord) else (r or {}).get("treatment_id") for r in rows]
    dup = sorted({i for i in ids if ids.count(i) > 1}, key=str)
    if dup:
        raise StageError(f"처리 등록부(d/treatments.json)에 같은 처리 ID가 둘 이상이다: {dup}")
    return rows


def _same_setpoints(a: dict, b: dict) -> bool:
    """설정값 전체가 같은가(키가 같고 값 차이가 부동소수 잡음 수준)."""
    return set(a) == set(b) and all(abs(float(a[k]) - float(b[k])) <= 1e-9 * max(1.0, abs(float(b[k]))) for k in a)


# ---------------------------------------------------------------- 작기 실행 범위

class _RelockMixin:
    """재잠금 정책(9.3절): 그 작기 차수(C면 1차수)의 INTERPRETATION이 한 번이라도 승인된 뒤 다시 잠그거나 측정 자료를
    다시 넣으려면 force와 사유가 필요하다. 하류 승인 목록을 먼저 보이고 감사에 D_FORCE_RELOCK을 남긴다.
    지금 유효한지가 아니라 승인 기록이 있었는지로 판단한다(먼저 잠금을 무효로 만들어 정책을 피하는 길을 막는다).
    다음 차수 작기를 시작했거나 D 종료 산출물이 있으면 force로도 받지 않는다(하류를 다시 만들 수 없어 D가 멈춘다)."""

    def _relock_policy(self, force: bool, reason: str | None, action: str) -> None:
        run_no = self.crossover.run_no
        stale = self.parent._relock_downstream(run_no)
        if not stale:
            return
        blocked = self.parent._relock_blocked(run_no)
        if blocked:
            raise StageError(f"작기 {run_no}: {blocked}. 다시 잠그면 STALE이 될 하류 승인 {stale}을 다시 만들 수 없어 D가 "
                             "멈춘다(복구 절차는 설계 결정이 필요하다)")
        if not force or not isinstance(reason, str) or not reason.strip():
            what = "재잠금" if action == "LOCK_DATA" else "측정 자료 재등록"
            raise StageError(f"작기 {run_no}: 해석 승인 뒤 {what}은 --force-relock과 사유가 필요하다. "
                             f"STALE이 될 하류 승인: {stale}")
        self.audit.append("D_FORCE_RELOCK", self.actor, run_no=run_no, reason=reason, stale=stale, action=action)

    def _before_data(self, origin: str) -> None:
        """측정 자료를 받기 전 검사(D 작기는 작기 시작 조건). C 작기는 없다."""

    def _after_data(self, origin: str) -> None:
        """측정 자료를 받은 뒤 기록(D 작기는 작기 시작 기록). C 작기는 없다."""

    def lock_data(self, force: bool = False, reason: str | None = None) -> Path:
        with self.parent._memo_scope():
            self._relock_policy(force, reason, "LOCK_DATA")
            return super().lock_data()

    def _write(self, name: str, data) -> None:
        self.parent._memo_clear()
        super()._write(name, data)

    def run_days(self, adapter, days: int | None = None) -> dict:
        with self.parent._memo_scope():
            return super().run_days(adapter, days)

    def harvest(self, adapter) -> dict:
        with self.parent._memo_scope():
            return super().harvest(adapter)

    def import_measurements(self, harvest, gcms, origin: str = "CSV", force: bool = False,
                            reason: str | None = None) -> dict:
        # 같은 자료를 다시 넣어도 잠금 수정 번호(revision)가 바뀌어 잠금과 그 아래 승인이 무효가 된다. 그래서 재잠금과
        # 같은 정책을 쓴다(D 검수 2026-12-12)
        with self.parent._memo_scope():
            self._relock_policy(force, reason, "IMPORT_MEASUREMENTS")
            self._before_data("IMPORT_MEASUREMENTS")
            out = super().import_measurements(harvest, gcms, origin)
            self._after_data("IMPORT_MEASUREMENTS")
            return out

    def export_config(self) -> Path:
        with self.parent._memo_scope():
            return super().export_config()


class CRunScope(_RelockMixin, RunScope):
    """C 1차수 작기 실행 범위. C `RunScope`에 재잠금 정책만 더한다."""

    def start_cultivation(self, adapter) -> None:
        with self.parent._memo_scope():
            super().start_cultivation(adapter)


class DRunScope(_RelockMixin, RunScope):
    """D 작기 하나의 실행 범위(12.4절). B 단계 실행·감시·수확·잠금 코드를 그대로 쓰고, 파일 위치(d/run<n>/),
    이상 사건 번호(n×100+i), 앞 승인 DESIGN v(k+1)만 다르다. 작기 시작 전에 G-LEDGER 게이트를 검사한다.

    작기 시작(9.3절): 가상 시설 시작(start_cultivation), 설정 파일 내보내기(export_config, 실제 재배 경로),
    측정 자료 등록(import_measurements) 가운데 처음 것이 이 작기의 시작이다. 처음 기록할 때 G-LEDGER를 통과해야 하고
    cultivation.json에 started_at·design_review_id·start_origin을 남긴다. B의 `started`(가상 재배 진행 표시)는
    가상 시설 시작 때만 켠다(켜면 B가 재배 중인 작기의 자료 등록을 막는다)."""

    def __init__(self, parent: "StageD", run: DRun):
        super().__init__(parent, run)          # run_no·run_dir는 덕 타이핑(RunScope는 CrossoverRun을 가정)
        self.d_run = run
        self.design_version = run.round_no + 1   # 인스턴스 속성(차수마다 다르다)

    def _lock_bundle(self, version: int, changes: dict | None = None) -> dict:
        bundle = super()._lock_bundle(version, changes)
        # 구판에서 이미 승인한 잠금은 원래 해시와 일치하고 다른 작기에 같은 버전이 없을 때만 읽는다.
        previous = self._read(self._r("data/lock_bundle.json"), {})
        if (previous.get("version") == version and "crossover_run" not in previous
                and any(r.kind == "DATA_LOCK" and r.version == version and r.decision in APPROVED_DECISIONS
                        and r.artifact_hash == content_hash(bundle) for r in self.reviews())):
            if any(r.run_no != self.d_run.run_no and
                   self._read(f"{r.run_dir}data/lock_bundle.json", {}).get("version") == version
                   for r in self.parent._design_d(self.d_run.round_no).runs):
                raise StageError("여러 작기에 같은 구판 DATA_LOCK 버전이 있다. 작기별 원본을 확인한다")
            return bundle
        # 전수 채취 시에는 서로 다른 작기의 식물 ID·채취 목록이 같다. 실제 선반 배치까지 잠근다.
        bundle["crossover_run"] = _dump(self.d_run)
        return bundle

    def _mark_started(self, origin: str, write: bool = True) -> dict:
        """작기 시작 기록. 이미 있으면 그 시각으로 G-LEDGER를 다시 검사하고 그대로 둔다(실패하면 닫는다).
        처음이면 DESIGN v(k+1) 승인, (차수 첫 작기이고 측정 자료 등록이 아니면) 납기 조건, G-LEDGER(등록 시각 < 지금)를
        검사한 뒤 기록한다.
        write=False면 검사만 한다(측정 자료 등록 전 검사. 등록에 성공한 뒤 기록한다)."""
        k = self.d_run.round_no
        design_rec = self.parent._require("DESIGN", k + 1)
        design = self.parent._design_d(k)
        c = self._cult()
        start = c.get("started_at")
        # 측정 등록 직후에는 방금 생긴 파일이 있다. 그 경우만 등록 전 검사 결과를 사용한다.
        if not start and not (write and origin == "IMPORT_MEASUREMENTS"):
            if self.d_run.run_no in self.parent._run_starts(k):
                raise StageError("G-LEDGER: NO_START_TIME: 기존 작기의 시작 시각을 확인할 수 없다")
        now = start or _now_us()
        gate = self.parent._ledger_gate(design, start_at=now)
        if not gate["ok"]:
            raise StageError(f"G-LEDGER: 원장 예측이 작기 시작 조건을 채우지 않는다: {gate['problems']}")
        if start:
            return {"started_at": start, "design_review_id": c.get("design_review_id"),
                    "start_origin": c.get("start_origin")}
        if origin != "IMPORT_MEASUREMENTS" and not self.parent._started_runs_d(k):
            # 납기 조건은 재배를 시작하는 때(설정 내보내기·가상 시설 시작)만 다시 검사한다. 측정 자료 등록은 이미 기른
            # 작기의 자료라, 그 사이 날짜가 지나 납기 조건을 넘었다고 자료를 받지 않으면 기른 작기를 잃는다(재확인 2026-12-12)
            problem = self.parent._round_deadline_problem(k)
            if problem:
                raise StageError(problem)
        mark = {"started_at": now, "design_review_id": design_rec.review_id, "start_origin": origin}
        if not write:
            return mark
        c.update(mark)
        self._write(self._r("cultivation.json"), c)
        self.audit.append("D_RUN_STARTED", self.actor, run_no=self.d_run.run_no, round_no=k, origin=origin,
                          design_review_id=design_rec.review_id)
        return mark

    def _before_data(self, origin: str) -> None:
        self._mark_started(origin, write=False)

    def _after_data(self, origin: str) -> None:
        self._mark_started(origin)

    def start_cultivation(self, adapter) -> None:
        with self.parent._memo_scope():
            self.plan                    # 작기 계획(설정값 하드 필터 재검사)을 먼저 만든다. 실패하면 시작 기록이 없다
            self._mark_started("VIRTUAL_FARM")
            super().start_cultivation(adapter)

    def export_config(self) -> Path:
        """설정 파일 내보내기(실제 재배 경로의 작기 시작). 출처 표시는 이 작기를 연 DESIGN v(k+1) 승인으로 고친다
        (B의 공통 함수는 C 작기 문구를 쓴다)."""
        with self.parent._memo_scope():
            self._mark_started("EXPORT_CONFIG", write=False)     # 검사만 하고, 파일을 쓴 뒤 시작을 기록한다
            p = super().export_config()
            mark = self._mark_started("EXPORT_CONFIG")
            k = self.d_run.round_no
            cfg = json.loads(p.read_text(encoding="utf-8"))
            cfg["note"] = ("내보내기 전용 파일이다. 실제 장비 작동 대상이 확정되지 않아 이 시스템은 장비에 적용하지 않는다. "
                           f"연구원이 제어기에 직접 입력한다. 모든 값은 승인된 {k}차수 설계(DESIGN v{k + 1}, "
                           f"승인 {mark['design_review_id']})로 만든 작기 계획의 설정값이다. 처리 선반은 "
                           "shelf_setpoints 값을 쓰고, 대조군 선반은 setpoints 값을 쓴다")
            cfg["source_approval"] = {"kind": "DESIGN", "version": k + 1, "review_id": mark["design_review_id"],
                                      "design_id": self.parent._design_d(k).design_id, "round_no": k}
            self._write(self._r("controller_config.json"), cfg)
            return p


# ---------------------------------------------------------------- D 단계

class StageD(ComboFlowMixin, StageC):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._memo: dict | None = None

    # ------------------------------------------------------------ 메모(명령 단위)
    @contextmanager
    def _memo_scope(self):
        outer = self._memo is not None
        if not outer:
            self._memo = {}
        try:
            yield
        finally:
            if not outer:
                self._memo = None

    def _memo_clear(self) -> None:
        if self._memo is not None:
            self._memo.clear()

    def _write(self, name: str, data) -> None:
        self._memo_clear()
        super()._write(name, data)

    def _memo_get(self, key, fn):
        if self._memo is None:
            return fn()
        if key not in self._memo:
            self._memo[key] = fn()
        return self._memo[key]

    # ------------------------------------------------------------ 공통 읽기
    def d_input(self) -> StageDInput:
        d = self._read(D_INPUT)
        if d is None:
            raise StageError("d/d_input.json이 없다. NEXT_ROUND v2를 만들 때 D 입력을 넣는다")
        return StageDInput.model_validate(d)

    def _registry(self) -> list[TreatmentRecord]:
        return _unique_registry([TreatmentRecord.model_validate(x) for x in self._read(TREATMENTS, [])])

    def _reg_map(self) -> dict[str, TreatmentRecord]:
        return {r.treatment_id: r for r in self._registry()}

    def _proposal(self, k: int):
        """차수 k의 다음 행동 제안. 옛 경로는 `NextRoundProposal`, 새 경로는 `ComboRoundProposal`."""
        d = self._read(_rp(k, "next_round"))
        if d is None:
            raise StageError(f"{k}차수 다음 행동 제안(next_round.json)이 없다")
        if self._paired():
            return ComboRoundProposal.model_validate(d)
        return NextRoundProposal.model_validate(d)

    def _snapshot_d(self, k: int) -> SurrogateSnapshot | None:
        d = self._read(_rp(k, "surrogate"))
        return SurrogateSnapshot.model_validate(d) if d else None

    def _design_d(self, k: int) -> RoundDesign:
        d = self._read(_rp(k, "design"))
        if d is None:
            raise StageError(f"{k}차수 설계(design.json)가 없다")
        return RoundDesign.model_validate(d)

    def _report_d(self, k: int) -> RoundReport:
        d = self._read(_rp(k, "report"))
        if d is None:
            raise StageError(f"{k}차수 보고서(report.json)가 없다")
        return RoundReport.model_validate(d)

    def _space(self) -> SearchSpace | None:
        """탐색 공간 v1(NEXT_ROUND v2에서 만들고 D 안에서는 바꾸지 않는다). 요인 0개면 None."""
        return self._proposal(2).search_space

    def _ledger(self) -> Ledger:
        return Ledger(self._p(LEDGER))

    def _targets(self) -> dict[str, float]:
        """향 거리와 강도에 쓰는 목표 성분(목표 상대 조성 > 0)."""
        return {c.compound_id: float(c.target_pct) for c in self.form.target_aroma.compounds if c.target_pct > 0}

    def _outcomes(self) -> list[str]:
        return sorted(self._targets()) + [FRESH_WEIGHT, INTENSITY]

    def _safety_rules_vs_template(self, inp: StageDInput) -> list[str]:
        """작물 프로파일의 D 입력 양식(`templates/stage_d.<작물 프로파일>.json`)에 있는 부작용 규칙 가운데 이 D 입력에서
        빠졌거나 조건이 바뀐 규칙 ID(양식이 없거나 읽을 수 없으면 빈 목록). 규칙 목록이 비지 않아도 양식의 규칙(예: 잎끝
        마름)을 지우거나 문턱을 바꾸면 SAFETY 필터가 그만큼 약해지므로, 정지 규칙이 작기를 여는 선택에 확인을 요구한다
        (검토 safety-F13 잔여, 재확인 2026-12-12). 규칙을 더하는 것은 보수적이라 묻지 않는다. 작물 값은 양식 데이터에서 읽는다."""
        path = DATA_DIR / "templates" / f"stage_d.{self.form.crop_profile_id}.json"
        try:
            tpl = [SafetyRule.model_validate(r) for r in json.loads(path.read_text(encoding="utf-8"))["safety_rules"]]
        except (OSError, ValueError, KeyError, TypeError):
            return []

        def conds(r: SafetyRule) -> list[tuple]:
            return sorted((c.key, c.op, float(c.value)) for c in r.conditions)
        mine = {r.rule_id: conds(r) for r in inp.safety_rules}
        return sorted(r.rule_id for r in tpl if mine.get(r.rule_id) != conds(r))

    def _lod_sub(self) -> float:
        f = self.catalog.rules.feasibility
        return f.below_lod_relative_pct * f.lod_replacement_factor    # 상대 조성(%)의 미검출 대체값(예시)

    def _base_setpoints(self) -> dict[str, float]:
        return {k: float(v) for k, v in self.plan.setpoints.model_dump().items()}

    def _d_base(self) -> tuple[int, MeasurementProtocol, str, bool]:
        """D 작기 공통 조건(C 입력 그대로): (재배 일수, 측정 절차서, 절차서 해시, 선반별 탱크)."""
        r0, inp = self.plan, self.design.round1_input
        protocol = inp.protocol or r0.protocol
        return (inp.duration_days or r0.duration_days, protocol, content_hash(_dump(protocol)),
                bool(inp.tank_per_shelf))

    def _gcms_per_run(self) -> int:
        """승인한 두 선반의 작기당 계획 시료 합계(3.5절)."""
        return 2 * self._d_base()[1].gcms_plants_per_shelf

    def _all_d_runs(self) -> list[DRun]:
        """설계 파일에 있는 모든 D 작기(승인 여부와 무관, 작기 찾기용). 차수 2부터 설계가 있는 데까지."""
        out, k = [], 2
        while self._p(_rp(k, "design")).exists():
            out += self._design_d(k).runs
            k += 1
        return out

    def d_runs(self) -> list[DRun]:
        """승인된 모든 D 설계의 작기."""
        out, k = [], 2
        while self._p(_rp(k, "design")).exists():
            if self.approved("DESIGN", k + 1):
                out += self._design_d(k).runs
            k += 1
        return out

    def _run_start(self, k: int) -> int:
        """차수 k의 첫 작기 번호: 2차수는 C 설계의 최대 작기 번호 + 1, 그 뒤는 직전 차수 다음."""
        if k == 2:
            return max(r.run_no for r in self.design.runs) + 1
        return max(r.run_no for r in self._design_d(k - 1).runs) + 1

    def _current_round(self) -> int:
        """지금 차수 k: NEXT_ROUND v(k)가 CONTINUE·CONFIRM_ROUND로 승인되고 INTERPRETATION v(k)도 승인되면 다음 차수."""
        k = 2
        while True:
            nr = self.approved("NEXT_ROUND", k)
            if nr is None or nr.meta_option not in CONTINUE_OPTIONS or self.approved("INTERPRETATION", k) is None:
                return k
            k += 1

    def _run_starts(self, k: int) -> dict[int, dict]:
        """차수 k에서 시작한 작기 → {design_review_id, started_at}(작기 파일을 직접 읽는다).
        시작 기록·감사 사건 또는 측정 자료·잠금 파일이 있으면 시작한 것으로 센다.
        시각이 유실되면 started_at None으로 두어 원장 게이트가 실패로 닫힌다."""
        if not self._p(_rp(k, "design")).exists():
            return {}
        out = {}
        for r in self._design_d(k).runs:
            c = self._read(f"{r.run_dir}cultivation.json") or {}
            if c.get("started") or c.get("started_at") or c.get("start_origin"):
                out[r.run_no] = {"design_review_id": c.get("design_review_id"), "started_at": c.get("started_at")}
                continue
            # 설정 내보내기 뒤 측정 전에는 감사 기록만 남을 수 있다. 감사 시각으로 원래 시각을 추정하지 않는다.
            starts = self._memo_get(("D_RUN_STARTED", k), lambda: {
                e["run_no"]: e for e in self.audit.read()
                if e.get("event") == "D_RUN_STARTED" and e.get("round_no") == k})
            if r.run_no in starts:
                out[r.run_no] = {"design_review_id": starts[r.run_no].get("design_review_id"), "started_at": None}
                continue
            for name in ("data/lock_edits.json", "data/lock_bundle.json", "data/harvest.csv", "data/gcms.csv"):
                if self._p(f"{r.run_dir}{name}").exists():
                    d = self._read(f"{r.run_dir}{name}") if name.endswith(".json") else {}
                    out[r.run_no] = {"design_review_id": (d or {}).get("design_review_id"), "started_at": None}
                    break
        return out

    def _started_runs_d(self, k: int) -> dict[int, str | None]:
        """차수 k에서 시작한 작기와 그 작기를 연 DESIGN v(k+1) 승인 ID."""
        return {n: v["design_review_id"] for n, v in self._run_starts(k).items()}

    def _round_start_time(self, k: int) -> str | None:
        times = [v["started_at"] for v in self._run_starts(k).values() if v["started_at"]]
        return min(times, key=lambda t: datetime.fromisoformat(t)) if times else None

    def _round_gate(self, k: int) -> dict:
        """차수 k의 원장 게이트(첫 작기 시작 시각 기준). 시작 기록 없이 자료가 있는 작기가 있으면 실패로 닫는다."""
        gate = self._ledger_gate(self._design_d(k), start_at=self._round_start_time(k))
        missing = sorted(n for n, v in self._run_starts(k).items() if not v["started_at"])
        if missing:
            gate = {**gate, "ok": False,
                    "problems": gate["problems"] + [f"NO_START_TIME: 시작 시각이 없는 작기 {missing}"]}
        return gate

    def _ever_approved(self, kind: str, version: int) -> bool:
        """그 (종류, 버전)에 승인 기록이 한 번이라도 있었는가(지금 유효한지와 무관)."""
        return any(r.kind == kind and r.version == version and r.decision in APPROVED_DECISIONS
                   for r in self.reviews())

    def _terminal_files(self) -> dict[str, str | None]:
        """있는 D 종료 산출물 → 그 산출물이 기록한 NEXT_ROUND 승인 ID."""
        out = {}
        for name in TERMINAL_FILES:
            if not self._p(name).exists():
                continue
            try:
                d = self._read(name)
            except (ValueError, OSError):
                d = None
            valid = d.get("validity_inputs") if isinstance(d, dict) else None
            rid = d.get("next_round_review_id") if isinstance(d, dict) else None
            out[name] = rid or (valid.get("next_round_review_id") if isinstance(valid, dict) else None)
        return out

    def _later_activity(self, k: int) -> list[str]:
        """차수 k 뒤에 이미 일어난 일(뒤 차수에서 시작한 작기, D 종료 산출물). 있으면 k차수 산출물을 다시 만들지 않는다
        (다시 만들면 뒤 차수 승인이 무효가 되는데, 시작한 차수의 NEXT_ROUND는 다시 만들 수 없어 D가 멈춘다)."""
        out, j = [], k + 1
        while self._p(_rp(j, "next_round")).exists() or self._p(_rp(j, "design")).exists():
            started = self._started_runs_d(j)
            if started:
                out.append(f"{j}차수 작기 {sorted(started)} 시작")
            j += 1
        out += [f"종료 산출물 {n}" for n in self._terminal_files()]
        return out

    def _invalid_chain(self) -> list[str]:
        """승인 기록은 있는데 지금 유효하지 않은 D 사슬 승인(앞 단계 C 해석·근거 표·TARGET v3 포함)."""
        out = [f"{kind} v{v}" for kind, v in (("TARGET", 3), ("INTERPRETATION", 1), ("EVIDENCE_TABLE", 2))
               if self._ever_approved(kind, v) and self.approved(kind, v) is None]
        k = 2
        while self._p(_rp(k, "next_round")).exists():
            out += [f"{kind} v{v}" for kind, v in (("NEXT_ROUND", k), ("DESIGN", k + 1), ("INTERPRETATION", k))
                    if self._ever_approved(kind, v) and self.approved(kind, v) is None]
            k += 1
        return out

    def _guard_later(self, k: int, what: str) -> None:
        """k차수 산출물을 (다시) 만들기 전 검사: 뒤 차수 활동이 있으면 거부한다(상위 승인 무효로 차수가 되돌아간 경우)."""
        later = self._later_activity(k)
        if later:
            bad = self._invalid_chain()
            raise StageError(f"상위 승인 무효: 지금 유효한 승인 사슬로는 {k}차수인데 뒤에 이미 {later}가 있어 "
                             f"{what}를 다시 만들지 않는다. 무효가 된 승인: {bad or '없음'}. 바뀐 파일을 되돌리거나 "
                             "연구원이 복구 방법을 정한다")

    # ------------------------------------------------------------ 앞 단계(0차수·C) 산출물 재생성 막기
    def _guard_upstream(self, what: str, *, round0: bool = False) -> None:
        """D 단계를 시작한 프로젝트에서 0차수·C 산출물을 다시 만들기 전 검사(재확인 2026-12-12).
        같은 자료여도 다시 만들면 산출물이 바뀌어(수정 번호·시각) 그 승인부터 D 승인 사슬이 조용히 무효가 된다.
        - C 해석·근거 표(round0=False): D 작기를 시작했거나 D 종료 산출물이 있으면 막는다. 시작한 차수의 NEXT_ROUND는
          다시 만들 수 없어 D가 멈추기 때문이다(D 작기 재잠금의 `_relock_blocked`와 같은 기준). 그 전에는 다시 승인해 복구한다.
        - 0차수 잠금·자료·분석(round0=True): D 프로젝트에서는 늘 막는다. TARGET v3가 무효가 되면 C 작기를 이미 시작해
          C 설계(DESIGN v2)를 다시 승인할 수 없기 때문이다."""
        if not self._p(D_INPUT).exists():
            return
        later = ["D 입력(d/d_input.json)과 C 작기 시작"] if round0 else self._later_activity(1)
        if later:
            raise StageError(f"D 활동 {later}이 있어 {what}를 다시 하지 않는다. 다시 하면 그 승인부터 D 승인 사슬이 "
                             "무효가 되어 D를 이어 갈 수 없다(복구 절차는 연구원이 정한다)")

    @_command
    def lock_data(self) -> Path:
        self._guard_upstream("0차수 데이터 잠금", round0=True)
        return super().lock_data()

    @_command
    def import_measurements(self, harvest, gcms, origin: str = "CSV") -> dict:
        self._guard_upstream("0차수 측정 자료 등록", round0=True)
        return super().import_measurements(harvest, gcms, origin)

    @_command
    def analyze(self) -> Path:
        self._guard_upstream("0차수 분석(TARGET v3)", round0=True)
        return super().analyze()

    @_command
    def analyze_round1(self) -> Path:
        self._guard_upstream("1차수(C) 분석(INTERPRETATION v1)")
        return super().analyze_round1()

    @_command
    def update_evidence(self) -> Path:
        self._guard_upstream("근거 표 갱신(EVIDENCE_TABLE v2)")
        return super().update_evidence()

    # ------------------------------------------------------------ 작기 찾기·계획
    def run_scope(self, run_no: int) -> RunScope:
        if self._read("round1_design.json") is not None:
            run = next((r for r in self.design.runs if r.run_no == run_no), None)
            if run is not None:
                return CRunScope(self, run)
        drun = next((r for r in self._all_d_runs() if r.run_no == run_no), None)
        if drun is None:
            raise StageError(f"작기 {run_no}가 C·D 설계에 없다")
        return DRunScope(self, drun)

    def _is_c_run(self, run_no: int) -> bool:
        return self._read("round1_design.json") is not None and any(r.run_no == run_no for r in self.design.runs)

    @_command
    def run_plan(self, run_no: int) -> Round0Plan:
        """작기 계획. C 작기면 C 규칙(super). D 작기면 승인된 DESIGN v(k+1)에서 결정론으로 다시 만든다(12.4절).
        기본은 0차수 계획, 측정 절차·재배 일수·선반별 탱크는 C 입력, 시드는 d_input.seed + n, 계획 ID는 PLAN-R{k}-RUN{n}.
        선반 설정값은 0차수와 다른 키만 넣고 대조군 선반은 뺀다. 만들기 전에 처리마다 하드 필터로 모든 키를 다시 검사한다
        (RANGE·SAFETY·GRANULARITY·SETPOINTS. 측정 설정에 기대는 TRUST·EXTRAP·DUPLICATE는 NEXT_ROUND에서 검사했다)."""
        if self._is_c_run(run_no):
            return super().run_plan(run_no)
        drun = next((r for r in self._all_d_runs() if r.run_no == run_no), None)
        if drun is None:
            raise StageError(f"작기 {run_no}가 C·D 설계에 없다")
        k = drun.round_no
        self._require("DESIGN", k + 1)
        design = self._design_d(k)
        inp = self.d_input()
        r0 = self.plan
        duration, protocol, _, tank = self._d_base()
        base = Round0Input(
            cultivar=r0.cultivar, duration_days=duration, setpoints=r0.setpoints,
            layout=r0.layout.model_copy(update={"tank_per_shelf": tank}), protocol=protocol, bands=r0.bands,
            replicate_target=r0.replicate_target, seed=inp.seed + run_no)
        try:
            plan = make_plan(f"PLAN-R{k}-RUN{run_no}", self.form, base)
        except DesignError as e:
            raise StageError(f"작기 {run_no} 계획을 만들 수 없다: {e}") from None
        arms = {a.arm_id: a for a in design.arms}
        reg = self._reg_map()
        base_sp = self._base_setpoints()
        space = self._round_space(k)
        shelf_sp, label = {}, []
        for shelf, arm_id in drun.shelf_arms.items():
            arm = arms[arm_id]
            rec = reg.get(arm.treatment_id)
            if rec is None:
                raise StageError(f"작기 {run_no}: 처리 등록부에 없는 처리 {arm.treatment_id}")
            # 실행 설정값은 승인된 설계(DESIGN v(k+1) 해시 대상)의 값을 쓴다. 등록부는 대조용이다(D 검수 2026-12-12)
            sp_ = {k_: float(v) for k_, v in arm.setpoints.items()}
            if not _same_setpoints(sp_, rec.setpoints):
                raise StageError(f"작기 {run_no} {arm_id}: 처리 등록부의 {arm.treatment_id} 설정값이 승인된 설계와 다르다")
            if self._paired():
                self._combo_check_point(sp_, space, inp, base_sp, tank, f"작기 {run_no} {arm_id}")
            else:
                self._check_point(sp_, space, inp, base_sp, tank, f"작기 {run_no} {arm_id}")
            diff = {k_: v for k_, v in sp_.items() if abs(v - base_sp[k_]) > 1e-9 * max(1.0, abs(base_sp[k_]))}
            if arm.role != "CONTROL" and diff:
                shelf_sp[shelf] = diff
            label.append(f"{shelf}={arm_id}({arm.treatment_id})")
        text = f"{k}차수 작기 {run_no}: " + ", ".join(label)
        try:
            return Round0Plan.model_validate({**plan.model_dump(), "run_label": text,
                                              "design_trace": plan.design_trace + [text], "shelf_setpoints": shelf_sp})
        except ValueError as e:
            raise StageError(f"작기 {run_no}의 처리 설정값을 확인한다: {e}") from None

    def _check_point(self, setpoints: dict, space: SearchSpace | None, inp: StageDInput, base: dict, tank: bool,
                     what: str) -> None:
        """하드 필터 재검사(RANGE·SAFETY·GRANULARITY·SETPOINTS). 걸리면 StageError."""
        if space is None:
            raise StageError("탐색 공간이 없어(요인 0개) D 작기를 만들 수 없다")
        details: list[str] = []
        hits = sp.point_blocks(setpoints, space, None, [], inp, base, self.form, tank_per_shelf=tank,
                               skip=("TRUST", "EXTRAP", "DUPLICATE"), details=details)
        if hits:
            raise StageError(f"{what}: 하드 필터 {hits}에 걸린다: {details}")

    def _shelf_treatments(self, run_no: int) -> dict[str, str]:
        """선반 ID → 처리 ID(C·D 작기 모두). C 작기는 `shelf_arms` 하나로 읽는다(교차·짝 배치 공통):
        대조(CTL) 트레이는 TRT001, 조건 ID 트레이는 처리 등록부의 그 C 조건(C_CONDITION) 처리다."""
        if self._is_c_run(run_no):
            run = next(r for r in self.design.runs if r.run_no == run_no)
            by_cond = {r.c_condition_id: r.treatment_id for r in self._registry() if r.c_condition_id}
            out = {}
            for shelf, arm in run.shelf_arms.items():
                if arm == C_CONTROL_ARM:
                    out[shelf] = CONTROL_ID
                elif arm in by_cond:
                    out[shelf] = by_cond[arm]
                else:
                    raise StageError(f"처리 등록부에 C 조건 {arm}의 처리가 없다")
            return out
        drun = next((r for r in self._all_d_runs() if r.run_no == run_no), None)
        if drun is None:
            raise StageError(f"작기 {run_no}가 C·D 설계에 없다")
        arms = {a.arm_id: a.treatment_id for a in self._design_d(drun.round_no).arms}
        return {shelf: arms[arm] for shelf, arm in drun.shelf_arms.items()}

    def _round_of_run(self, run_no: int) -> int:
        if self._is_c_run(run_no):
            return 1
        return next(r.round_no for r in self._all_d_runs() if r.run_no == run_no)

    # ------------------------------------------------------------ 잠금 사본 → 식물 행·단위
    def _lock_id(self, run_no: int) -> str:
        """작기의 유효한 잠금 승인 ID(없으면 StageError)."""
        return self._memo_get(("LOCK", run_no), lambda: self.run_scope(run_no).data_lock().review_id)

    def _unit_rows(self, run_no: int) -> list[dict]:
        """승인 잠금 사본에서 식물별 행(stats.unit_summaries 형식 + detected: 검출된 목표 성분, planned 키 없음)."""
        return self._memo_get(("ROWS", run_no), lambda: self._unit_rows_raw(run_no))

    def _unit_rows_raw(self, run_no: int) -> list[dict]:
        scope = self.run_scope(run_no)
        try:
            rec = scope.data_lock()
            snap = scope._snapshot(rec)
        except StageError as e:
            raise StageError(f"작기 {run_no}: {e}") from None
        return self._rows_from_snapshot(scope.plan, snap, run_no, self._round_of_run(run_no),
                                        self._shelf_treatments(run_no))

    def _rows_from_snapshot(self, plan: Round0Plan, snap: dict, run_no: int, rnd: int,
                            tids: dict[str, str]) -> list[dict]:
        """잠금 사본 하나 → 식물별 행. tids: 선반 ID → 처리 ID. 새 경로는 0차수 잠금 사본(run_no 0, 두 선반 모두
        대조군 TRT001)도 이 함수로 읽는다."""
        bundle = snap["bundle"]
        h = [HarvestRow.model_validate(x) for x in snap["rows"]["h"]]
        g = [GcmsRow.model_validate(x) for x in snap["rows"]["g"]]
        excl = set(bundle["exclusions"])
        conc = self._plant_conc(plan, g, bundle)
        full_map, _ = map_compounds(g, self.catalog, bundle["compound_mapping"])
        targets = set(self._targets())
        detected: dict[str, set] = {}
        measured: dict[str, set] = {}
        units: dict[str, str] = {}
        for x in g:
            if x.plant_id in excl or x.sample_id in excl or x.compound_raw not in full_map:
                continue
            cid = full_map[x.compound_raw]
            if cid not in targets:
                continue
            measured.setdefault(x.plant_id, set()).add(cid)
            units[x.plant_id] = x.unit      # 잠금 때 작기 내 단위 일치를 검사했다
            if is_detected(x.conc, x.lod):
                detected.setdefault(x.plant_id, set()).add(cid)
        shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
        rows = []
        for x in h:
            if x.plant_id in excl:
                continue
            c = conc.get(x.plant_id, {})
            tot = sum(c.values())
            rel = {k: v / tot * 100 for k, v in c.items()} if tot > 0 else {}
            present = [v for k, v in c.items() if k in targets and v > 0]
            shelf = shelf_of[x.plant_id]
            rows.append({"run_no": run_no, "round_no": rnd, "shelf_id": shelf, "treatment_id": tids[shelf],
                         "plant_id": x.plant_id, "fw": x.fresh_weight_g, "rel": rel,
                         "abs_total": (sum(present) if present and len(present) == len(targets) else None),
                         "conc_unit": units.get(x.plant_id), "measured": sorted(measured.get(x.plant_id, ())),
                         "detected": sorted(detected.get(x.plant_id, ()))})
        return rows

    def _planned(self, run_no: int) -> dict[tuple[int, str], int]:
        plan = self.run_scope(run_no).plan
        shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
        out: dict[tuple[int, str], int] = {}
        for pid in plan.gcms_samples:
            key = (run_no, shelf_of[pid])
            out[key] = out.get(key, 0) + 1
        return out

    def _units_for_runs(self, run_nos) -> list[UnitSummary]:
        rows, planned = [], {}
        for n in run_nos:
            rows += self._unit_rows(n)
            planned.update(self._planned(n))
        units = {row["conc_unit"] for row in rows if row["abs_total"] is not None}
        if len(units) > 1:
            raise StageError(f"작기 간 GC-MS 절대 함량 단위가 달라 강도를 비교할 수 없다: {sorted(units)}")
        return stats.unit_summaries(rows, self._outcomes(), self._lod_sub(), planned=planned)

    def _rounds_runs(self, k: int) -> list[int]:
        """차수 k 이전(C와 2..k−1) 작기 번호."""
        runs = [r.run_no for r in self.design.runs]
        for j in range(2, k):
            runs += [r.run_no for r in self._design_d(j).runs]
        return runs

    def _detect_share(self, run_nos) -> dict[str, float]:
        """목표 성분별 검출 비율(승인한 C·D GC-MS 식물 기준, LOD_BOUND 판정 재료)."""
        hits = {k: 0 for k in self._targets()}
        counts = dict(hits)
        for r in run_nos:
            for row in self._unit_rows(r):
                # 명시한 미검출은 분모에 포함하고 기록 자체가 빠진 성분은 분모에서 제외한다.
                for k in row["measured"]:
                    counts[k] += 1
                for k in row["detected"]:
                    hits[k] += 1
        return {k: (v / counts[k] if counts[k] else 0.0) for k, v in hits.items()}

    # ------------------------------------------------------------ 13. NEXT_ROUND
    @_command
    def next_round(self, inp: StageDInput | dict | None = None, revise: bool = False) -> Path:
        """NEXT_ROUND v(k) 검수지(설계 12.4절). k = 2면 inp(D 입력)가 필요하다(이미 있으면 생략 가능).
        C 설계가 짝 배치(PAIRED_SCREEN)면 새 경로(`_combo_next_round`)다. revise는 새 경로의 토의 회차
        (`d/round{k}/discussion/input.json`을 읽어 다시 계산)이며 옛 경로에서는 받지 않는다."""
        if self._paired():
            return self._combo_next_round(inp, revise=revise)
        if revise:
            raise StageError("--revise(토의 회차)는 새 경로(C 짝 배치)에서만 쓴다")
        k = self._current_round()
        nr = self.approved("NEXT_ROUND", k)
        if nr is not None and nr.meta_option in TERMINAL_OPTIONS:
            raise StageError(f"NEXT_ROUND v{k}가 {nr.meta_option}으로 승인되어 D가 끝났다(handoff·stop-report)")
        if self._started_runs_d(k):
            raise StageError(f"{k}차수 작기를 시작한 뒤에는 NEXT_ROUND v{k}를 다시 만들 수 없다")
        self._guard_later(k, f"NEXT_ROUND v{k}")
        new_input = False
        if k == 2 and inp is not None:
            try:
                inp = StageDInput.model_validate(_dump(inp))
            except ValueError as e:
                raise StageError(f"D 입력을 확인한다: {e}") from None
            new_input = True
        elif k == 2 and not self._p(D_INPUT).exists():
            raise StageError("NEXT_ROUND v2에는 D 입력(d_input)이 필요하다")
        elif k > 2 and inp is not None:
            raise StageError("D 입력은 NEXT_ROUND v2에서만 넣는다")
        else:
            inp = self.d_input()
        if inp.max_runs is None or inp.max_rounds is None:
            raise StageError("옛 경로(C 교차 배치)는 D 작기·차수 상한(max_runs·max_rounds)이 필요하다. 상한 없음(None)은 "
                             "새 경로(C 짝 배치)에서만 쓴다")
        form = self.form
        # G0-1: 앞 승인 사슬(실패하면 검수지를 만들지 않는다)
        t3 = self._require("TARGET", 3)
        if t3.cultivar_decision != "CONFIRM":
            raise StageError("G0-1: 0차수 결정이 CONFIRM이 아니다")
        self._require("DESIGN", 2)
        self._require("INTERPRETATION", 1)
        self._require("EVIDENCE_TABLE", 2)
        db2 = self.approved_db_v2()
        c_design = self.design
        c_report = Round1Report.model_validate(self._read("round1_report.json"))
        r0 = self.plan
        shelves = [s.shelf_id for s in r0.layout.shelves]
        if len(shelves) != 2:
            raise StageError("G0-3: D 배치는 선반 2개를 가정한다")
        # G0-6: 강도 기준점
        if inp.intensity_reference == "REFERENCE_SAMPLE":
            raise StageError("G0-6: 강도 기준점이 기준 시료인데 기준 시료 총함량 입력이 없다")
        if inp.intensity_reference == "POOLED_REFERENCE":
            raise StageError("G0-6: 합친 기준 자료(POOLED_REFERENCE)는 새 경로(C 짝 배치) 전용이다. 옛 경로는 같은 차수 "
                             "대조군(SAME_ROUND_CONTROL)을 쓴다")
        if form.target_aroma.target_type != "COMPONENT_SPEC":
            raise StageError("G0-6: 목표가 성분 사양(COMPONENT_SPEC)이 아니면 같은 차수 대조군을 강도 기준점으로 쓸 수 없다")
        # G0-2·G-k: 작기 잠금, 열린 이상 사건, 원장(정지 규칙 0: 검수지를 만들지 않는다)
        prev_runs = self._rounds_runs(k)
        blocked = []
        for n in prev_runs:
            scope = self.run_scope(n)
            if scope._cult().get("pending"):
                blocked.append(f"작기 {n}: 처리하지 않은 이상 사건")
            try:
                self._lock_id(n)
            except StageError:
                blocked.append(f"작기 {n}: 유효한 잠금 승인이 없다")
        if k >= 3:
            v = self._ledger().verify()
            if not v["ok"]:
                blocked.append(f"원장 검증 실패: {v['problems']}")
            for j in range(2, k):
                g = self._round_gate(j)
                if not g["ok"]:
                    blocked.append(f"{j}차수 원장 게이트: {g['problems']}")
        if blocked:
            raise StageError(f"정지 규칙 0(BLOCKED): {blocked}")

        duration, protocol, phash, tank = self._d_base()
        base = self._base_setpoints()
        steps = inp.factor_steps
        trace: list[str] = []
        # 탐색 공간과 처리 등록부
        if k == 2:
            conds, excluded = sp.eligible_factors(c_design, c_report, form, tank, steps, inp.max_factors)
            try:
                space = (sp.build_search_space(conds, form, steps, inp.evidence_margin, base, round_no=2,
                                               excluded=excluded) if conds else None)
            except ValueError as e:
                raise StageError(f"탐색 공간을 만들 수 없다: {e}") from None
            if space is None:
                trace.append(f"확인된 D 요인이 없다(NO_CONFIRMED_FACTOR): {excluded}")
        else:
            space = self._space()
            conds = []
        d_keys = [d.setpoint_key for d in space.dimensions] if space else []
        reg = self._registry()
        try:
            _, reg = sp.register(reg, base, round_no=1, source="CONTROL", steps=steps, duration_days=duration,
                                 protocol_hash=phash, d_keys=d_keys)
            for c in c_design.conditions:
                _, reg = sp.register(reg, {**base, c.setpoint_key: float(c.treatment_value)}, round_no=1,
                                     source="C_CONDITION", c_condition_id=c.condition_id, steps=steps,
                                     duration_days=duration, protocol_hash=phash, d_keys=d_keys)
        except ValueError as e:
            raise StageError(f"처리 등록부를 만들 수 없다: {e}") from None
        if new_input:
            self._write(D_INPUT, inp)
        self._write(TREATMENTS, reg)          # 대조군·C 조건 등록(멱등). 잠금 사본의 처리 대응에 쓴다
        regm = {r.treatment_id: r for r in reg}
        cond_tid = {r.c_condition_id: r.treatment_id for r in reg if r.c_condition_id}

        # G0-4: 측정 절차서 해시·재배 일수·선반별 탱크가 C와 D에서 같은가(표시)
        c_plan = super().run_plan(c_design.runs[0].run_no)
        g04 = (content_hash(_dump(c_plan.protocol)) == phash and c_plan.duration_days == duration
               and c_plan.layout.tank_per_shelf == tank)
        # 단위·분산·LOD_BOUND·d_floor
        all_units = self._units_for_runs(prev_runs)
        c_units = [u for u in all_units if u.round_no == 1]
        variance = stats.pooled_variance(all_units, inp.variance_prior)
        targets = self._targets()
        lod = acc.lod_bound(self._detect_share(prev_runs), inp.lod_bound_share)
        d_floor = acc.d_floor(targets, lod, self._lod_sub())
        dmax = form.acceptance.aroma_distance_max
        g05 = d_floor is None or d_floor <= dmax
        m_req = form.acceptance.rounds_meeting_required
        lock_ids = {n: self._lock_id(n) for n in prev_runs}
        space_tids = sp.in_space_ids(reg, space)   # 탐색 공간 안 처리(현 최적·확인·확정 대상, 검토 stop-F3)

        # 판정 이력(소급·동결)과 현 최적
        retro_details = None
        if k == 2:
            c_planned = {}
            for r in c_design.runs:
                c_planned.update(self._planned(r.run_no))
            history, retro_details = an.retro_round1(
                c_design, c_units, variance, reg, form, inp, g0_4_passed=g04,
                lock_review_ids={r.run_no: lock_ids[r.run_no] for r in c_design.runs}, planned=c_planned,
                c_report=c_report)
        else:
            history = self._history(k, reg)
        pooled = an.pooled_desirability(all_units, variance, form, inp)
        pooled_D = {t: v["D"] for t, v in pooled.items()}
        if k == 2:
            qualified = [cond_tid[c.condition_id] for c in conds]
            inc, inc_status, inc_trace = sr.initial_incumbent(
                history, qualified, retro_details["desirability"], condition_of={v: c for c, v in cond_tid.items()},
                m_req=m_req)
        else:
            prev = self._proposal(k - 1)
            rep = self._report_d(k - 1)
            cur = prev.incumbent.get("treatment_id")
            inc, inc_status, inc_trace = sr.next_incumbent(
                cur, prev.incumbent.get("status"), {a.treatment_id: a.acceptance for a in rep.arms}, rep.comparison,
                pooled_D, history=history, m_req=m_req, in_space=space_tids)
        settings = sr.setting_summary(history, m_req)
        trace += inc_trace
        # 실측 MEETS가 있으면 목표 거리는 도달한 것이라 G0-5를 통과로 둔다(stop_rule.evaluate와 같은 기준, 검토 stop-F1)
        g05 = g05 or bool(sr.measured_meets(history))

        # 대리 모델과 후보(탐색 공간이 있고 G0-5를 통과할 때)
        snap, prop, power, mde, lit = None, None, {}, None, None
        measured = self._measured_points(all_units, regm, space) if space else []
        if space is not None and g05:
            held = {(e.treatment_id, e.round_no) for e in history if e.status == "HELD"}
            exclude = {(u.run_no, u.shelf_id): f"판정 보류(HELD) 처리 {u.treatment_id}, {u.round_no}차수"
                       for u in all_units if (u.treatment_id, u.round_no) in held}
            cells, dropped = sg.build_cells(all_units, reg, space, exclude=exclude)
            baseline = sg.pooled_control_baseline(all_units, variance, sorted(targets), lod, self._lod_sub())
            lit = self._literature_prior(space, db2, inp)
            snap = sg.fit_surrogate(cells, space, variance, inp.prior, lod, baseline, list(lock_ids.values()),
                                    after_round=k - 1, seed=inp.seed, dropped=dropped, literature=lit)
            self.audit.append("D_SURROGATE_FIT", "DETERMINISTIC", round_no=k, model_version=snap.model_version,
                              status=snap.status)
            if snap.status != "MODEL_FAILED":
                power = acquire.mde_report(variance, EXPLORE_MULTIPLIER, snap, inp, form=form)
                mde = power["mde"]
            include = {t for t, s in settings.items() if not s["F"] and s["last"] != "HELD"} | {CONTROL_ID}
            tested = sp.levels_for_trust(reg, include, space)
            radius = self._radius(k, inp, trace)
            inc_point = {d.setpoint_key: float((regm[inc] if inc else regm[CONTROL_ID]).setpoints[d.setpoint_key])
                         for d in space.dimensions}
            prop = acquire.propose_candidates(
                snap, space, form, inp, tested=tested, radius=radius, incumbent_point=inc_point,
                incumbent_status=inc_status, measured=measured, tank_per_shelf=tank,
                ledger_overconfident=self._ledger_overconfident(k), mde=mde,
                lod_rel_pct=self.catalog.rules.feasibility.below_lod_relative_pct, literature=lit)
            trace += prop["trace"]
        elif space is not None:
            trace.append(f"G0-5 실패(d_floor {d_floor} > aroma_distance_max {dmax}): 대리 모델과 후보를 계산하지 않는다")

        # 정지 평가
        rounds_designed = k - 2
        runs_started = sum(len(self._started_runs_d(j)) for j in range(2, k + 1))
        budget = sr.budget_inputs(inp, runs_started=runs_started, rounds_designed=rounds_designed,
                                  gcms_samples_per_run=2 * protocol.gcms_plants_per_shelf,
                                  today=date.today().isoformat() if inp.deadline else None)
        pld = []
        if retro_details:
            fac = {c.condition_id: c.factor_code for c in c_design.conditions}
            in_space = {d.factor_code for d in space.dimensions} if space else set()
            pld = sorted({fac[c] for c in retro_details["plant_level_dependent"] if fac.get(c) in in_space})
        gates = {"blocked": [], "d_floor": d_floor, "aroma_distance_max": dmax, "no_factor": space is None,
                 "g0_4": g04, "plant_level_dependent": pld, "lod_bound": sorted(lod),
                 "G0-1": True, "G0-2": True, "G0-3": {"shelves": len(shelves), "factors": len(d_keys)},
                 "G0-6": inp.intensity_reference, "is_example": True,
                 "d_floor_infimum": acc.d_floor_infimum(targets, lod, self._lod_sub()),
                 "safety_rule_ids": [r.rule_id for r in inp.safety_rules],
                 "safety_rules_changed": self._safety_rules_vs_template(inp)}
        model = {"status": prop["status"] if prop else "NOT_RUN",
                 "pf_star": prop["pf_star"] if prop else None,
                 "pf_star_prev": self._proposal(k - 1).stop_eval.pf_star if k >= 3 else None,
                 "max_mean_improvement": prop["max_mean_improvement"] if prop else None,
                 "mde_D": mde, "pooled_D": pooled_D, "requires_ack": prop["requires_ack"] if prop else []}
        try:
            ev = sr.evaluate(history, reg, {"treatment_id": inc, "status": inc_status}, model, budget, gates,
                             inp.stop, m_req, after_round=k - 1, in_space=space_tids)
        except ValueError as e:
            raise StageError(f"정지 규칙을 평가할 수 없다: {e}") from None

        # CONTINUE 차수 처리(후보 등록)와 에이전트2
        final_arms: list[RoundArm] = []
        mods, exps, a2check = [], [], {"status": "NOT_CALLED", "reason": "CONTINUE가 허용 옵션에 없다"}
        if "CONTINUE" in ev.allowed_options and prop and prop["chosen"]:
            final_arms, reg = self._continue_arms(k, inc, prop["chosen"], reg, base, steps, duration, phash, d_keys)
            regm = {r.treatment_id: r for r in reg}
            mods, exps, a2check = self._agent2(k, final_arms, space, prop, snap, measured, inp, base, tank, db2,
                                               inc, inc_status, mde, regm)
        treatments = [r for r in reg if r.first_round <= k]
        proposal = NextRoundProposal(
            proposal_id=f"NXT-R{k}-001", round_no=k, d_input_hash=content_hash(inp), search_space=space,
            treatments_hash=content_hash(_dump(treatments)), acceptance_history=history,
            incumbent={"treatment_id": inc, "status": inc_status, "trace": inc_trace}, stop_eval=ev,
            surrogate_version=snap.model_version if snap else None,
            trust_box=prop["trust_box"] if prop else None, ranking=prop["ranking"] if prop else [],
            selection_mode=prop["selection_mode"] if prop else None, chosen=prop["chosen"] if prop else [],
            sensitivity=prop["sensitivity"] if prop else {}, flags=prop["flags"] if prop else [],
            power=power, modifications=mods, expected=exps, agent2_check=a2check, accepted_modifications=[],
            final_arms=final_arms,
            trace=trace + [f"G0-4 {'통과' if g04 else '실패(C 판정을 충족 차수로 세지 않음)'}",
                           f"G0-5 d_floor {d_floor}(LOD_BOUND {sorted(lod)}) 대 상한 {dmax}",
                           f"합동 분산: " + ", ".join(f"{o} ω̂² {v.unit_var:.4g}(ν {v.unit_var_df})"
                                                    for o, v in variance.items())])
        self._write(TREATMENTS, reg)
        if snap is not None:
            self._write(_rp(k, "surrogate"), snap)
        elif self._p(_rp(k, "surrogate")).exists():
            self._p(_rp(k, "surrogate")).unlink()
        if retro_details is not None:
            self._write(_rp(k, "retro"), {
                "arms": {t: _dump(a) for t, a in retro_details["arms"].items()},
                "comparison": _dump(retro_details["comparison"]), "effects": _dump(retro_details["effects"]),
                "condition_treatments": retro_details["condition_treatments"],
                "desirability": retro_details["desirability"],
                "plant_level_dependent": retro_details["plant_level_dependent"],
                "g0_4_passed": retro_details["g0_4_passed"], "trace": retro_details["trace"],
                "pooled_desirability": pooled})
        self._write(_rp(k, "next_round"), proposal)
        self.audit.append("D_NEXT_ROUND_PROPOSED", "DETERMINISTIC", round_no=k, hash=content_hash(proposal),
                          recommendation=ev.recommendation, reason_code=ev.reason_code)
        summary = {"proposal": _dump(proposal), "requires_ack": ev.requires_ack,
                   "recommended_target": ev.target_treatment, "reason_code": ev.reason_code,
                   "surrogate": ({"model_version": snap.model_version, "status": snap.status,
                                  "lod_bound": snap.lod_bound, "trace": snap.trace} if snap else None),
                   "pareto": prop["pareto"] if prop else [], "blocked_summary": prop["blocked_summary"] if prop else {},
                   "note": NEXT_ROUND_NOTE}
        if retro_details is not None:
            summary["retro"] = self._read(_rp(k, "retro"))
        if ev.recommendation == "ADJUST_TARGET" or "ADJUST_TARGET" in ev.allowed_options:
            summary["adjust_target_note"] = ("ADJUST_TARGET을 승인하면 D는 멈춘다. 목적 양식을 바꾸는 일은 A 단계 절차"
                                             "(REQUIREMENTS 재승인)이고, 목적 양식이 바뀌면 A·B·C·D 승인 사슬이 모두 무효가 된다")
        return self._sheet("NEXT_ROUND", k, None, summary,
                           edits_template={"accept_modifications": [{"modification_id": "", "reason": ""}],
                                           "set_candidate_value": [{"arm_id": f"R{k}-CAN", "factor_code": "",
                                                                    "value": None, "reason": ""}]},
                           extra_fields={"meta_option": None, "meta_target": None, "flag_acks": [],
                                         "recommendation": ev.recommendation, "recommended_target": ev.target_treatment,
                                         "allowed_options": ev.allowed_options, "requires_ack": ev.requires_ack})

    def _history(self, k: int, reg: list[TreatmentRecord]) -> list[AcceptanceEntry]:
        """동결된 판정 이력(k ≥ 3): NEXT_ROUND v2의 소급 판정 + 승인된 INTERPRETATION v2..v(k−1)의 판정."""
        nr2 = self._require("NEXT_ROUND", 2)
        out = [e.model_copy(update={"frozen_in_review_id": nr2.review_id})
               for e in self._proposal(2).acceptance_history if e.round_no == 1]
        for j in range(2, k):
            interp = self._require("INTERPRETATION", j)
            design = self._design_d(j)
            locks = [self._lock_id(r.run_no) for r in design.runs]
            out += an.acceptance_entries(self._report_d(j), design, reg, frozen_in_review_id=interp.review_id,
                                         lock_review_ids=locks)
        return out

    def _measured_points(self, units: list[UnitSummary], regm: dict, space: SearchSpace) -> list[dict]:
        """측정한 탐색 공간 안 설정(탐색 차원 값). 탐색 공간 밖 요인을 바꾼 처리는 넣지 않는다."""
        out, seen = [], set()
        for tid in sorted({u.treatment_id for u in units} | {CONTROL_ID}):
            rec = regm[tid]
            off = [k for k, v in space.fixed_setpoints.items()
                   if abs(rec.setpoints[k] - v) > 1e-9 * max(1.0, abs(v))]
            if off:
                continue
            p = {d.setpoint_key: float(rec.setpoints[d.setpoint_key]) for d in space.dimensions}
            key = tuple(sorted(p.items()))
            if key not in seen:
                seen.add(key)
                out.append(p)
        return out

    def _radius(self, k: int, inp: StageDInput, trace: list[str]) -> float:
        """차수 사이에 이어지는 신뢰 영역 반경 ρ(6.1절). 직전 차수 후보 비교와 원장 SURPRISE로 갱신한다."""
        if k == 2:
            trace.append(f"신뢰 영역 반경 처음 값 {inp.trust.init}(예시)")
            return inp.trust.init
        prev = self._proposal(k - 1)
        radius = prev.trust_box.radius if prev.trust_box else inp.trust.init
        rep = self._report_d(k - 1)
        cands = {a.treatment_id for a in rep.arms if a.role == "CANDIDATE"}
        cmp_ = next((c.result for c in rep.comparison if c.a_treatment in cands), None)
        surprise = any(s.get("grade") == "SURPRISE" for s in rep.ledger_scoring)
        new, note = sp.update_radius(radius, cmp_, surprise, inp.trust)
        trace.append(note)
        return new

    def _ledger_overconfident(self, k: int) -> bool:
        scores = []
        for j in range(2, k):
            scores += self._report_d(j).ledger_scoring
        cal = calibration(scores)
        return cal["status"] == "OVERCONFIDENT"

    def _literature_prior(self, space: SearchSpace, db2: dict, inp: StageDInput) -> dict | None:
        """문헌 사전(LAB_PLUS_LITERATURE, 민감도 전용, 5.3절). 근거 DB v2에서 D 요인의 묶음 가운데 v1 확실성
        (certainty_before, 연구실 층이 없으면 지금 확실성)이 높음·중간인 것만, 목표 성분 결과만 쓴다."""
        table = table_from_json(db2["evidence_table"])
        before = {x["bundle_id"]: x["certainty_before"] for x in db2.get("lab_layer", [])}
        dims = {d.factor_code: d for d in space.dimensions}
        levels = {c.factor_code: float(c.treatment_value) for c in self.design.conditions}
        targets = set(self._targets())
        entries = []
        for b in table.bundles:
            d = dims.get(b.factor)
            cert = before.get(b.bundle_id, str(getattr(b.certainty, "value", b.certainty)))
            outcome = b.outcome.split("@", 1)[0]
            if d is None or cert not in ("HIGH", "MODERATE") or outcome not in targets or b.factor not in levels:
                continue
            ws = [table.assessments[e].transfer_weight for e in b.experiment_ids if e in table.assessments]
            entries.append({"setpoint_key": d.setpoint_key, "outcome": outcome, "pooled_lnrr": b.pooled_lnrr,
                            "transfer_weight": (sum(ws) / len(ws)) if ws else 1.0, "c_level": levels[b.factor]})
        lit = sg.literature_prior(entries, space, inp.prior)
        return lit or None

    def _continue_arms(self, k: int, inc: str | None, chosen, reg, base, steps, duration, phash, d_keys):
        """CONTINUE 차수 처리: {CTL, INC, CAN} 또는 현 최적이 대조군이면 {CTL, CAN, CAN2}. 후보는 D_CANDIDATE로 등록한다."""
        regm = {r.treatment_id: r for r in reg}
        arms = [RoundArm(arm_id=f"R{k}-CTL", role="CONTROL", treatment_id=CONTROL_ID,
                         setpoints=regm[CONTROL_ID].setpoints)]
        if inc is not None:
            arms.append(RoundArm(arm_id=f"R{k}-INC", role="INCUMBENT", treatment_id=inc,
                                 setpoints=regm[inc].setpoints))
        names = ["CAN"] if inc is not None else ["CAN", "CAN2"]
        for name, c in zip(names, chosen):
            try:
                rec, reg = sp.register(reg, sp.full_setpoints(c.point, base), round_no=k, source="D_CANDIDATE",
                                       steps=steps, duration_days=duration, protocol_hash=phash, d_keys=d_keys)
            except ValueError as e:
                raise StageError(f"후보를 처리 등록부에 넣을 수 없다: {e}") from None
            arms.append(RoundArm(arm_id=f"R{k}-{name}", role="CANDIDATE", treatment_id=rec.treatment_id,
                                 setpoints=rec.setpoints, source="D_CANDIDATE"))
        return arms, reg

    def _evidence_by_factor(self, space: SearchSpace, db2: dict, k: int) -> tuple[dict[str, list[str]], set[str]]:
        """에이전트2 허용 근거 ID: D 요인의 승인 묶음 ID, 그 요인 C 조건의 효과 ID, 승인된 이전 D 차수의 EFF-D ID."""
        table = table_from_json(db2["evidence_table"])
        c_report = Round1Report.model_validate(self._read("round1_report.json"))
        fac = {c.condition_id: c.factor_code for c in self.design.conditions}
        out: dict[str, list[str]] = {}
        for d in space.dimensions:
            ids = {b.bundle_id for b in table.bundles if b.factor == d.factor_code}
            for res in c_report.results:
                if fac.get(res.condition_id) == d.factor_code:
                    ids |= {e.effect_id for e in res.effects}
            out[d.factor_code] = sorted(ids)
        allowed = {i for v in out.values() for i in v}
        for j in range(2, k):
            allowed |= {e.effect_id for e in self._report_d(j).effects}
        return out, allowed

    def _agent2(self, k, arms, space, prop, snap, measured, inp, base, tank, db2, inc, inc_status, mde, regm):
        """에이전트2(S18) 수정안·예상 결과. 실패하면 초안 없음으로 진행한다(H10). 검증을 통과한 수정안은 같은 스냅숏으로
        채점해 둔다(채택 여부는 연구원이 정한다)."""
        form = self.form
        box = prop["trust_box"]
        ev_by, allowed = self._evidence_by_factor(space, db2, k)
        preds = {a.arm_id: sg.predict_point(snap, a.setpoints, form, inp) for a in arms if a.role != "CONTROL"}
        table = slots.slot_table(arms, space, box, evidence_by_factor=ev_by,
                                 room_factors=slots.room_factor_codes(self.design.round1_input.factor_map, form),
                                 preds=preds)
        check_fn = slots.point_checker(space, box, measured, inp, base, form, tank_per_shelf=tank)
        feedback, past = [], []
        if k >= 3:
            j = self._read(_rp(k - 1, "judgments")) or {}
            feedback = [{"arm_id": r["arm_id"], "treatment_id": r["treatment_id"],
                         "feedback_to_agent2": r["feedback_to_agent2"]} for r in j.get("records", [])]
            past = self._report_d(k - 1).expectation_scoring
        context = {"task": f"{k}차수 후보 처리 수정안과 예상 결과(수치는 숫자 필드로만)",
                   "search_space": _dump(space), "trust_box": _dump(box), "factor_steps": inp.factor_steps,
                   "safety_rules": _dump(inp.safety_rules),
                   "candidates_top5": [{"point": c.point, "p_meet": c.p_meet, "cei": c.cei, "mean_D": c.mean_D,
                                        "flags": c.flags} for c in prop["ranking"][:5]],
                   "incumbent": {"treatment_id": inc, "status": inc_status},
                   "feedback_to_agent2": feedback, "past_expectation_scoring": past}
        key_outcomes = sorted(snap.outcomes)
        mods, exps, check, prov = slots.agent2_round(context, table, allowed, key_outcomes, check_fn, self.client, k,
                                                     max_mods=inp.max_modifications)
        if prov:
            self._log_prov([prov])
        arm_pts = {a.arm_id: a.setpoints for a in arms}
        inc_point = arm_pts.get(f"R{k}-INC", arm_pts[f"R{k}-CTL"])
        scored = []
        for m in mods:
            pt = {**arm_pts[m.arm_id], m.setpoint_key: m.proposed_value}
            s = acquire.score_points(snap, [pt], inc_point, space, form, inp, measured=measured, mde=mde,
                                     lod_rel_pct=self.catalog.rules.feasibility.below_lod_relative_pct,
                                     mode="CONSERVATIVE" if prop["conservative"] else "NORMAL")[0]
            scored.append(m.model_copy(update={"model_score": s}))
        return scored, exps, check

    # ------------------------------------------------------------ 13. NEXT_ROUND 수정 반영
    def _apply_next_round_edits(self, k: int, edits: dict, reviewer: str) -> str:
        """수정안 채택·직접 수정(7.1절). 합친 점을 하드 필터로 다시 검사하고 같은 스냅숏으로 다시 채점한 뒤 등록부와
        next_round.json을 다시 쓴다. 실패하면 쓰기 전에 StageError(직전 결과 유지). 새 경로는 트레이 배정
        (`_combo_apply_tray_assignment`)이다."""
        if self._paired():
            return self._combo_apply_tray_assignment(k, edits, reviewer)
        prop = self._proposal(k)
        snap = self._snapshot_d(k)
        space = prop.search_space
        if space is None or snap is None or not prop.final_arms:
            raise StageError("후보 처리가 없는 NEXT_ROUND에는 수정 항목을 쓸 수 없다")
        inp = self.d_input()
        form = self.form
        duration, _, phash, tank = self._d_base()
        base = self._base_setpoints()
        arms = {a.arm_id: a for a in prop.final_arms}
        dims = {d.factor_code: d for d in space.dimensions}
        mods = {m.modification_id: m for m in prop.modifications if m.valid and m.modification_id.startswith("MOD-")}
        changes: dict[str, dict[str, float]] = {}
        by: dict[str, list[str]] = {}
        researcher: dict[str, list[str]] = {}
        new_records: list[RoundModification] = []
        accepted = []
        for row in edits.get("accept_modifications", []) or []:
            mid = row.get("modification_id")
            m = mods.get(mid)
            if m is None or mid in accepted:
                raise StageError(f"수정안 선택이 잘못되었다(없는 ID이거나 중복): {row}")
            a = arms.get(m.arm_id)
            if a is None or a.role != "CANDIDATE":
                raise StageError(f"수정안 {mid}의 처리 {m.arm_id}는 후보 처리가 아니다")
            if m.setpoint_key in changes.get(m.arm_id, {}):
                raise StageError(f"같은 처리·요인에 수정이 둘 이상이다: {m.arm_id} {m.factor_code}")
            changes.setdefault(m.arm_id, {})[m.setpoint_key] = float(m.proposed_value)
            by.setdefault(m.arm_id, []).append(mid)
            accepted.append(mid)
        for i, row in enumerate(edits.get("set_candidate_value", []) or [], start=1):
            arm_id = row.get("arm_id") or f"R{k}-CAN"
            a = arms.get(arm_id)
            d = dims.get(row.get("factor_code"))
            v = row.get("value")
            if a is None or a.role != "CANDIDATE":
                raise StageError(f"직접 수정할 수 있는 처리는 후보뿐이다: {row}")
            if d is None:
                raise StageError(f"탐색 공간 밖 요인은 바꿀 수 없다: {row}")
            try:
                ok = not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(float(v))
            except (OverflowError, ValueError):       # 아주 큰 정수는 float로 바꿀 수 없다
                ok = False
            if not ok:
                raise StageError(f"직접 수정 값이 수가 아니다: {row}")
            if abs(float(v) - float(a.setpoints[d.setpoint_key])) < d.step / 2:
                # 에이전트2 수정안의 NO_CHANGE와 같은 기준. 바뀌지 않는 값을 연구원 수정으로 기록하면 그 처리의
                # 에이전트2 예상이 이유 없이 미채점(NOT_SCORED_CONDITION_MISMATCH)이 된다
                raise StageError(f"직접 수정 값이 지금 후보 값 {a.setpoints[d.setpoint_key]}에서 바뀌지 않는다"
                                 f"(차이 < 설정 간격의 절반 {d.step / 2:g}): {row}")
            if d.setpoint_key in changes.get(arm_id, {}):
                raise StageError(f"같은 처리·요인에 수정이 둘 이상이다: {arm_id} {d.factor_code}")
            changes.setdefault(arm_id, {})[d.setpoint_key] = float(v)
            rid = f"RES-R{k}-{i:03d}"
            researcher.setdefault(arm_id, []).append(rid)
            new_records.append(RoundModification(
                modification_id=rid, arm_id=arm_id, factor_code=d.factor_code, setpoint_key=d.setpoint_key,
                proposed_value=float(v), unit=d.unit, evidence_ids=[],
                rationale=f"연구원 직접 수정(AI 검증 전, {reviewer}): {row.get('reason')}"))
        if not changes:
            raise StageError("반영할 수정 항목이 없다")
        reg = self._registry()
        measured = self._measured_points(self._units_for_runs(self._rounds_runs(k)), {r.treatment_id: r for r in reg},
                                         space)
        acks = {a.get("flag") for a in (getattr(self, "_pending_acks", None) or []) if isinstance(a, dict)}
        inc_arm = arms.get(f"R{k}-INC") or arms[f"R{k}-CTL"]
        new_arms = dict(arms)
        scores: dict[str, object] = {}
        conservative = bool(prop.trust_box and prop.trust_box.mode == "CONSERVATIVE")
        for arm_id, ch in changes.items():
            pt = {**arms[arm_id].setpoints, **ch}
            # 등록부는 값을 간격 격자로 반올림해 저장한다. 원래 값과 반올림한 값(실제로 등록·재배되는 값)을 모두
            # 하드 필터로 검사한다(임계값 바로 아래 값이 반올림되어 부작용 규칙 위로 올라가는 경우, D 검수 2026-12-12)
            snapped = {**pt, **{d.setpoint_key: sp.snap(pt[d.setpoint_key], d.step, d.control_value)
                                for d in space.dimensions}}
            details: list[str] = []
            hits = sp.point_blocks(pt, space, prop.trust_box, measured, inp, base, form, tank_per_shelf=tank,
                                   details=details)
            hits += [h for h in sp.point_blocks(snapped, space, prop.trust_box, measured, inp, base, form,
                                                tank_per_shelf=tank, details=details) if h not in hits]
            if hits:
                raise StageError(f"{arm_id} 수정 점이 하드 필터 {hits}에 걸린다: {details}")
            s = acquire.score_points(snap, [pt], inc_arm.setpoints, space, form, inp, measured=measured,
                                     lod_rel_pct=self.catalog.rules.feasibility.below_lod_relative_pct,
                                     mde=prop.power.get("mde"),
                                     mode="CONSERVATIVE" if conservative else "NORMAL")[0]
            # 결정론 후보가 지켜야 하는 선택 자격(6.4절)을 수정 점에도 적용한다. 자격 밖이면 플래그를 달고 확인을 받는다.
            # 보수 모드에서는 사후 sd가 큰 점을 후보에서 빼고, EXPLOIT에서는 p_meet 하한이 있다(모두 예시값).
            # 수정 점의 민감도(6.7절)는 다시 계산하지 않으므로 그 표시를 단다
            extra = []
            if conservative and s.max_sd is not None and s.max_sd > inp.posterior_sd_flag and "CR-UNCERTAIN" not in s.flags:
                extra.append("CR-UNCERTAIN")
            if prop.selection_mode == "EXPLOIT" and s.p_meet is not None and s.p_meet < inp.stop.p_meet_min:
                extra.append("LOW_P_MEET")
            extra.append("SENSITIVITY_NOT_COMPUTED")
            s = s.model_copy(update={"flags": list(s.flags) + extra})
            ack_flags = set(acquire.FLAGS_REQUIRE_ACK) | {"LOW_P_MEET"} | ({"CR-UNCERTAIN"} if conservative else set())
            need = [f for f in s.flags if f in ack_flags and f not in acks]
            if need:
                raise StageError(f"{arm_id} 수정 점에 확인(flag_acks)이 필요한 플래그 {need}가 생긴다")
            source = "RESEARCHER" if arm_id in researcher else "D_MODIFIED"
            try:
                rec, reg = sp.register(reg, sp.full_setpoints(pt, base), round_no=k, source=source,
                                       modified_by=by.get(arm_id, []) + researcher.get(arm_id, []),
                                       steps=inp.factor_steps, duration_days=duration, protocol_hash=phash,
                                       d_keys=[d.setpoint_key for d in space.dimensions])
            except ValueError as e:
                raise StageError(f"수정 처리를 등록할 수 없다: {e}") from None
            # 이 차수 칸의 출처(등록부의 출처는 처음 등록의 것이라 다를 수 있다, 검토 safety-F06)
            new_arms[arm_id] = arms[arm_id].model_copy(update={
                "treatment_id": rec.treatment_id, "setpoints": rec.setpoints, "source": source,
                "modified_by": by.get(arm_id, []) + researcher.get(arm_id, [])})
            scores[arm_id] = s
        tids = [a.treatment_id for a in new_arms.values()]
        if len(set(tids)) != len(tids):
            raise StageError("수정 뒤 두 처리가 같은 설정이 되었다")
        mods_out = []
        for m in prop.modifications:
            if m.modification_id in accepted:
                m = m.model_copy(update={"model_score": scores[m.arm_id]})
            mods_out.append(m)
        for r in new_records:
            mods_out.append(r.model_copy(update={"model_score": scores[r.arm_id]}))
        new_prop = prop.model_copy(update={
            "treatments_hash": content_hash(_dump([r for r in reg if r.first_round <= k])),
            "final_arms": [new_arms[a.arm_id] for a in prop.final_arms], "modifications": mods_out,
            "accepted_modifications": accepted + [r.modification_id for r in new_records],
            "trace": prop.trace + [f"수정 반영({reviewer}): {arm}: {ch} → {new_arms[arm].treatment_id}, 같은 스냅숏 "
                                   f"재채점 p_meet {scores[arm].p_meet}, cEI {scores[arm].cei}"
                                   + (" [AI 검증 전 연구원 수정]" if arm in researcher else "")
                                   for arm, ch in changes.items()]})
        new_prop = NextRoundProposal.model_validate(new_prop.model_dump())
        self._write(TREATMENTS, reg)
        self._write(_rp(k, "next_round"), new_prop)
        return self._current_artifact_hash("NEXT_ROUND", k)

    # ------------------------------------------------------------ 13. DESIGN v(k+1)
    @_command
    def propose_design(self, redo: bool = False) -> Path:
        """NEXT_ROUND v(k)가 CONTINUE·CONFIRM_ROUND로 승인된 뒤 DESIGN v(k+1) 검수지(배치·측정 계획·사전 등록·
        원장 예측·등록 예상 결과). 지금 NEXT_ROUND 승인으로 만든 DESIGN v(k+1)이 이미 승인되어 있으면 다시 만들지 않고
        그 검수지를 돌려준다(다시 만들면 승인이 무효가 되고 원장에 새 순번 예측이 쌓인다). 다시 만들려면 redo=True."""
        if self._paired():
            return self._combo_propose_design(redo)
        k = self._current_round()
        nr = self._require("NEXT_ROUND", k)
        if nr.meta_option not in CONTINUE_OPTIONS:
            raise StageError(f"NEXT_ROUND v{k}가 {nr.meta_option}이라 차수를 설계하지 않는다")
        if self._started_runs_d(k):
            raise StageError(f"{k}차수 작기를 시작한 뒤에는 설계를 바꿀 수 없다")
        self._guard_later(k, f"DESIGN v{k + 1}")
        choice = self._recheck_choice(k, nr)
        problem = self._deadline_problem(k, nr.meta_option)
        if problem:
            raise StageError(problem)
        if not redo and self.approved("DESIGN", k + 1) is not None and self.sheet_path("DESIGN", k + 1).exists():
            return self.sheet_path("DESIGN", k + 1)
        prop = self._proposal(k)
        inp = self.d_input()
        form = self.form
        space = prop.search_space
        if space is None:
            raise StageError("탐색 공간이 없어(요인 0개) 차수를 설계할 수 없다")
        regm = self._reg_map()
        snap = self._snapshot_d(k)
        shelves = [s.shelf_id for s in self.plan.layout.shelves]
        duration, protocol, phash, tank = self._d_base()
        base = self._base_setpoints()
        if nr.meta_option == "CONTINUE":
            arms = list(prop.final_arms)
            if len(arms) < 2:
                raise StageError("CONTINUE 차수에 후보 처리가 없다")
        else:
            tgt = nr.meta_target
            if tgt not in regm:
                raise StageError(f"확인 대상 {tgt}가 처리 등록부에 없다")
            arms = [RoundArm(arm_id=f"R{k}-CTL", role="CONTROL", treatment_id=CONTROL_ID,
                             setpoints=regm[CONTROL_ID].setpoints),
                    RoundArm(arm_id=f"R{k}-CFM", role="CONFIRM_TARGET", treatment_id=tgt,
                             setpoints=regm[tgt].setpoints)]
        for a in arms:
            self._check_point(a.setpoints, space, inp, base, tank, a.arm_id)
        ids = [a.arm_id for a in arms]
        start = self._run_start(k)
        try:
            if len(arms) == 3:
                kind, mult = "EXPLORE", EXPLORE_MULTIPLIER
                runs, rand = layout.youden_runs(ids, shelves, start, k, inp.seed)
            else:
                kind = "EXPLORE" if nr.meta_option == "CONTINUE" else "CONFIRM"
                mult = CONFIRM_MULTIPLIER
                runs, rand = layout.confirm_runs(ids, shelves, start, k, inp.seed)
        except ValueError as e:
            raise StageError(f"배치를 만들 수 없다: {e}") from None
        started = sum(len(self._started_runs_d(j)) for j in range(2, k))
        if inp.max_runs is None:
            raise StageError("옛 경로는 D 작기 상한(max_runs)이 필요하다(None은 새 경로 전용)")
        if started + len(runs) > inp.max_runs:
            raise StageError(f"D 작기 상한 {inp.max_runs}(예시)을 넘는다: 시작 {started} + 이번 {len(runs)}")
        splan = layout.sample_plan(runs, protocol.gcms_plants_per_shelf)
        t3 = self._require("TARGET", 3)
        metrics = (sorted(snap.outcomes) + [AROMA_DISTANCE, DESIRABILITY]) if snap and snap.status != "MODEL_FAILED" \
            else []
        primary = ([(a.arm_id, f"R{k}-INC" if f"R{k}-INC" in ids else f"R{k}-CTL") for a in arms
                    if a.role == "CANDIDATE"] or [(a.arm_id, f"R{k}-CTL") for a in arms if a.role == "CONFIRM_TARGET"])
        seq = self._design_seq(k)
        design_id = f"DSN-R{k}-{seq:03d}"
        prereg = {"kind": kind, "arms": [{"arm_id": a.arm_id, "role": a.role, "treatment_id": a.treatment_id}
                                         for a in arms],
                  "primary_comparisons": [list(p) for p in primary], "acceptance": _dump(form.acceptance),
                  "target3_review_id": t3.review_id, "metrics": metrics,
                  "model_version": snap.model_version if snap else None,
                  "contrast_multiplier": mult, "duration_days": duration, "protocol_hash": phash,
                  "rules": "판정은 측정 모형(작기 + 선반 + 처리), 분산은 직전 합동값 고정, 판정 구간은 단위 구간과 식물 단위 "
                           "구간을 모두 덮는 양측 95%(예시). 차수 안 처리는 고정이다",
                  "is_example": True}
        plan_obj = {"design_id": design_id, "arms": _dump(arms), "runs": _dump(runs), "randomization": rand,
                    "sample_plan": splan, "preregistration": prereg}
        p_hash = layout.plan_hash(plan_obj)
        observe_by = (date.today() + timedelta(days=len(runs) * inp.run_cycle_days + inp.gcms_turnaround_days
                                               + inp.analysis_days)).isoformat()
        preds: list[LedgerPrediction] = []
        if metrics:
            for a in arms:
                if a.role == "CONTROL":
                    continue
                pp = sg.predict_point(snap, a.setpoints, form, inp, noise_multiplier=mult)
                for metric in metrics:
                    v = pp[metric]
                    pid = f"PRD-R{k}-{a.treatment_id}-{metric}" + (f"-{seq}" if seq > 1 else "")
                    preds.append(LedgerPrediction(
                        prediction_id=pid, round_no=k, treatment_id=a.treatment_id, arm_id=a.arm_id, metric=metric,
                        scale=v["scale"], mean=v["mean"], sd=v["sd"], lo80=v["lo80"], hi80=v["hi80"],
                        observe_by=observe_by, model_version=snap.model_version, target_review_id=t3.review_id,
                        design_id=design_id, plan_hash=p_hash))
        accepted = set(prop.accepted_modifications)
        acc_map: dict[str, list[str]] = {}
        researcher_arms = set()
        for m in prop.modifications:
            if m.modification_id in accepted:
                if m.modification_id.startswith("RES-"):
                    researcher_arms.add(m.arm_id)
                else:
                    acc_map.setdefault(m.arm_id, []).append(m.modification_id)
        expected = slots.register_expectations(prop.expected, acc_map, researcher_arms,
                                               {a.arm_id: a.treatment_id for a in arms})
        ev = prop.stop_eval
        choice_note = (f"NEXT_ROUND v{k} 선택 {nr.meta_option}" + (f"({nr.meta_target})" if nr.meta_target else "")
                       + f", 권고 {ev.recommendation}" + (f"({ev.target_treatment})" if ev.target_treatment else "")
                       + (" — 권고와 다른 선택(override_of_recommendation)" if choice["override_of_recommendation"]
                          else ""))
        design = RoundDesign(
            design_id=design_id, round_no=k, kind=kind, next_round_review_id=nr.review_id, arms=arms, runs=runs,
            randomization=rand, sample_plan=splan, preregistration=prereg, plan_hash=p_hash, predictions=preds,
            predictions_hash=predictions_hash(preds), expected=expected,
            trace=[choice_note,
                   f"{nr.meta_option}: {kind} {len(runs)}작기(작기 {runs[0].run_no}~{runs[-1].run_no}), 배치 시드 "
                   f"{rand['seed']}(예시)", f"원장 예측 {len(preds)}개(관측 잡음 배수 {mult:.4g}, 예시 설계)",
                   f"에이전트2 예상 {len(expected)}개 등록(채점 {sum(e.status == 'REGISTERED' for e in expected)}개)"]
            + ([] if metrics else ["대리 모델이 없거나 MODEL_FAILED라 원장 예측이 없다"]))
        self._write(_rp(k, "design"), design)
        self.audit.append("D_DESIGN_PROPOSED", "DETERMINISTIC", round_no=k, design_id=design_id,
                          hash=content_hash(design), plan_hash=p_hash, predictions_hash=design.predictions_hash)
        return self._sheet("DESIGN", k + 1, None, {
            "design": _dump(design),
            "note": "고칠 것이 있으면 거부하고 NEXT_ROUND를 다시 연다(수정 항목 없음). 승인하면 원장 예측이 등록되고, "
                    "작기를 시작하면 설계와 NEXT_ROUND를 다시 승인할 수 없다"})

    def _design_seq(self, k: int) -> int:
        """설계 순번: 원장에 이미 이 차수 설계의 예측이 있으면(재제안) 다음 순번을 쓴다(원장은 추가 전용)."""
        try:
            preds = self._ledger().predictions()
        except ValueError:
            preds = []
        used = [int(p.design_id.rsplit("-", 1)[1]) for p in preds if p.design_id.startswith(f"DSN-R{k}-")]
        return (max(used) + 1) if used else 1

    def _ledger_gate(self, design: RoundDesign, start_at: str | None) -> dict:
        """G-LEDGER(9.3절): 처리 × 지표 예측 모두, 사슬, 예측 묶음 해시, 등록 시각 < 작기 시작 시각."""
        metrics = design.preregistration.get("metrics") or []
        required = [(a.treatment_id, m) for a in design.arms if a.role != "CONTROL" for m in metrics]
        gate = self._ledger().check_gate(design.design_id, required, design.predictions_hash, start_at)
        if {(p.treatment_id, p.metric) for p in design.predictions} != set(required):
            gate = {**gate, "ok": False, "problems": gate["problems"] + ["MISSING: 설계의 예측이 사전 등록 지표와 다르다"]}
        return gate

    def _register_predictions(self, k: int) -> None:
        design = self._design_d(k)
        started = self._round_start_time(k)
        try:
            head = self._ledger().append(design.predictions, _now_us(), started_at=started)
        except ValueError as e:
            raise StageError(f"원장 등록 실패: {e}") from None
        self._memo_clear()
        self.audit.append("D_LEDGER_REGISTERED", "DETERMINISTIC", round_no=k, design_id=design.design_id,
                          n=len(design.predictions), head=head)

    # ------------------------------------------------------------ 14. INTERPRETATION v(k)
    @_command
    def analyze_round(self) -> Path:
        """원장 검증 → 측정 모형 판정(analysis.analyze_round) → 에이전트3 → INTERPRETATION v(k) 검수지.
        새 경로는 `_combo_analyze_round`(M_P 작기별·누적 판정)다."""
        if self._paired():
            return self._combo_analyze_round()
        k = self._current_round()
        self._guard_later(k, f"{k}차수 보고서·INTERPRETATION v{k}")
        nr = self._require("NEXT_ROUND", k)
        if nr.meta_option not in CONTINUE_OPTIONS:
            raise StageError(f"NEXT_ROUND v{k}가 {nr.meta_option}이라 분석할 차수가 없다")
        self._require("DESIGN", k + 1)
        design = self._design_d(k)
        locks = []
        for r in design.runs:
            scope = self.run_scope(r.run_no)
            if scope._cult().get("pending"):
                raise StageError(f"작기 {r.run_no}: 처리하지 않은 이상 사건이 있다")
            try:
                rec = scope.data_lock()
            except StageError:
                raise StageError(f"작기 {r.run_no}: 잠금 승인이 없다. 그 차수의 모든 잠금이 승인되어야 한다") from None
            locks.append(f"LOCK-{rec.version:06d}@v{rec.version}")
        gate = self._round_gate(k)
        if not gate["ok"]:
            raise StageError(f"LEDGER_TAMPERED: 원장 검증에 실패해 분석하지 않는다: {gate['problems']}")
        inp = self.d_input()
        form = self.form
        prev_runs = self._rounds_runs(k)
        units = self._units_for_runs(prev_runs + [r.run_no for r in design.runs])
        variance = stats.pooled_variance([u for u in units if u.round_no < k], inp.variance_prior)
        snap = self._snapshot_d(k)
        lod = snap.lod_bound if snap else sorted(acc.lod_bound(self._detect_share(prev_runs), inp.lod_bound_share))
        reg = self._registry()
        t3 = self._require("TARGET", 3)
        try:
            report = an.analyze_round(design, units, variance, reg, form, inp, self._ledger().for_design(design.design_id),
                                      design.expected, lod, snap, data_lock_ids=locks,
                                      ledger_check={k_: gate[k_] for k_ in ("ok", "problems", "n_predictions")},
                                      current_target_review_id=t3.review_id)
        except ValueError as e:
            raise StageError(f"{k}차수 판정을 계산할 수 없다: {e}") from None
        self._write(_rp(k, "report"), report)
        self.audit.append("D_ROUND_REPORT", "DETERMINISTIC", round_no=k, hash=content_hash(report),
                          acceptance={a.treatment_id: a.acceptance for a in report.arms},
                          round_outcome=report.round_outcome)
        space = self._space()
        regm = {r.treatment_id: r for r in reg}
        keys = [d.setpoint_key for d in space.dimensions] if space else []
        combo = {a.treatment_id for a in report.arms
                 if sum(abs(regm[a.treatment_id].setpoints[x] - regm[CONTROL_ID].setpoints[x]) > 1e-9 for x in keys) >= 2}
        c_report = Round1Report.model_validate(self._read("round1_report.json"))
        c_eff = {e.effect_id for r in c_report.results for e in r.effects}
        bundles = {b for c in self.design.conditions for b in c.bundle_ids}
        python, allowed = slots.judgment_inputs(report, bundle_ids=bundles, c_effect_ids=c_eff, combination=combo)
        numbers = an.number_table(report)
        recs, check, prov = slots.agent3_round(report, allowed, numbers, python, self.client)
        if prov:
            self._log_prov([prov])
        self._write(_rp(k, "judgments"), {"records": _dump(recs), "validation": check,
                                          "provenance": _dump(prov) if prov else None, "status": check["status"]})
        return self._sheet("INTERPRETATION", k, None, {
            "report": _dump(report), "judgments": self._read(_rp(k, "judgments")), "numbers": numbers,
            "note": "합격 판정·효과 판정·비교는 Python이 계산했고 승인과 함께 동결된다. 에이전트3 기록은 설명 초안이다. "
                    "고칠 것이 있으면 거부하고 사유를 남긴다(수정 항목 없음)"})

    # ------------------------------------------------------------ 15. 인계·중단 보고
    def _terminal(self, options: tuple[str, ...], name: str):
        k = self._current_round()
        later = sorted({r.version for r in self.reviews()
                        if r.kind == "NEXT_ROUND" and r.version > k and r.decision in APPROVED_DECISIONS})
        if later:
            raise StageError(f"상위 승인 무효: NEXT_ROUND v{later[-1]}까지 승인 기록이 있는데 지금 유효한 승인 사슬로는 "
                             f"{k}차수다. 무효가 된 승인: {self._invalid_chain() or '없음'}")
        nr = self._require("NEXT_ROUND", k)
        if nr.meta_option not in options:
            raise StageError(f"NEXT_ROUND v{k}의 결정이 {nr.meta_option}이다({'/'.join(options)} 승인 뒤에만)")
        # 승인 기록의 선택(meta_option·meta_target·flag_acks)을 정지 평가로 다시 검사한다(기록만 믿지 않는다)
        choice = self._recheck_choice(k, nr)
        # 서로 모순되는 종료 산출물을 함께 두지 않는다(같은 종류의 재실행은 같은 승인일 때만)
        for f, rid in self._terminal_files().items():
            if f != name or rid != nr.review_id:
                raise StageError(f"이미 다른 종료 산출물 {f}(NEXT_ROUND 승인 {rid})이 있다. 지금 승인 {nr.review_id}와 "
                                 "모순되는 종료 산출물을 만들지 않는다")
        return k, nr, choice

    def _decided_option(self) -> str | None:
        """지금 차수 NEXT_ROUND 승인의 메타 옵션(없으면 None). 종료 산출물 파일 이름을 고를 때만 쓴다."""
        nr = self.approved("NEXT_ROUND", self._current_round())
        return nr.meta_option if nr is not None else None

    def _recheck_choice(self, k: int, nr) -> dict:
        """승인된 NEXT_ROUND v(k)의 선택을 지금 next_round.json의 정지 평가로 다시 검사한다(8.6절, 실패하면 닫는다)."""
        if self._paired():
            return self._combo_recheck_choice(k, nr)
        try:
            return sr.check_choice(self._proposal(k).stop_eval, nr.meta_option, nr.meta_target, nr.reason,
                                   nr.flag_acks or [])
        except ValueError as e:
            raise StageError(f"NEXT_ROUND v{k} 승인 기록의 선택({nr.meta_option}, {nr.meta_target})이 정지 평가와 "
                             f"맞지 않는다: {e}") from None

    def _round_deadline_problem(self, k: int) -> str | None:
        """k차수 작기를 열 때(설계 승인·첫 작기 시작)의 납기 조건: 그 차수를 연 NEXT_ROUND v(k) 선택으로 다시 검사한다.
        E 단계가 다시 기르기([결정 E1-b])로 연 E 작기 차수는 NEXT_ROUND가 없어 E 단계가 덮어쓴다."""
        nr = self._require("NEXT_ROUND", k)
        return self._deadline_problem(k, nr.meta_option)

    def _round_space(self, k: int):
        """k차수 작기 계획의 하드 필터 재검사에 쓰는 탐색 공간. E 단계가 다시 기르기로 연 E 작기 차수는 덮어쓴다."""
        return self._proposal(k).search_space if self._paired() else self._space()

    def _deadline_problem(self, k: int, option: str | None) -> str | None:
        """다음 차수의 시료 상한과 오늘 기준 납기 조건을 다시 검사한다(3.5·8.6절)."""
        if self._paired():
            return self._combo_deadline_problem(k, option)
        ev = self._proposal(k).stop_eval
        b = ev.budget or {}
        if option not in CONTINUE_OPTIONS:
            return None
        inp = self.d_input()
        if not inp.deadline and inp.gcms_samples_max is None:
            return None
        today = date.today().isoformat()
        try:
            now = sr._budget(sr.budget_inputs(inp, runs_started=b["runs_started"],
                                              gcms_samples_per_run=self._gcms_per_run(),
                                              rounds_designed=b["rounds_designed"], today=today))
        except (KeyError, ValueError) as e:
            return f"시료·납기 조건을 다시 계산할 수 없다: {e}"
        if inp.gcms_samples_max is not None:
            count = now["gcms_samples_explore" if option == "CONTINUE" else "gcms_samples_confirm"]
            if now["gcms_samples_remaining"] < count:
                return f"GC-MS 시료 잔여 {now['gcms_samples_remaining']}개로는 {option}에 필요한 {count}개가 부족하다"
        if not inp.deadline:
            return None
        need, end = (("R_rem_explore", "explore_end") if option == "CONTINUE" else ("R_rem_confirm", "confirm_end"))
        if now[need] < 1:
            return (f"납기 조건: 제안한 날({b.get('today')})에는 {option}이 허용되었지만 오늘({today}) 기준 다음 차수 종료 "
                    f"예정 {now[end]}이 상한 {now['latest_round_end']}을 넘는다(예시 기간). next-round를 다시 실행한다")
        return None

    @_command
    def handoff(self) -> Path:
        """FINALIZE 승인 뒤 E 단계로 넘기는 것(`d/handoff_e.json`, 8.7절). 새 경로는 `_combo_handoff`."""
        if self._paired():
            return self._combo_handoff()
        k, nr, choice = self._terminal(("FINALIZE",), "d/handoff_e.json")
        prop = self._proposal(k)
        inp = self.d_input()
        form = self.form
        regm = self._reg_map()
        fid = nr.meta_target
        if fid not in regm:
            raise StageError(f"확정 처리 {fid}가 처리 등록부에 없다")
        # 확정 처리 설정값은 NEXT_ROUND v(k) 검수 대상(first_round ≤ k인 등록부 행)이어야 하고, 그 처리를 쓴 승인된
        # D 설계가 있으면 그 설계의 값과 같아야 한다(D 검수 2026-12-12)
        if regm[fid].first_round > k:
            raise StageError(f"확정 처리 {fid}의 등록 차수가 {k}차수 뒤다(NEXT_ROUND v{k} 검수 대상이 아니다)")
        for j in range(2, k):
            for a in self._design_d(j).arms:
                if a.treatment_id == fid and not _same_setpoints(a.setpoints, regm[fid].setpoints):
                    raise StageError(f"확정 처리 {fid}의 등록부 설정값이 승인된 {j}차수 설계와 다르다")
        space = prop.search_space
        snap = self._snapshot_d(k)
        runs = self._rounds_runs(k)
        units = self._units_for_runs(runs)
        variance = stats.pooled_variance(units, inp.variance_prior)
        pooled = an.pooled_desirability(units, variance, form, inp, draws=inp.acceptance_draws)
        measured = sorted({u.treatment_id for u in units})
        draft = []
        if snap is not None and snap.status != "MODEL_FAILED":
            for metric, v in sg.predict_point(snap, regm[fid].setpoints, form, inp,
                                              noise_multiplier=CONFIRM_MULTIPLIER).items():
                draft.append({"treatment_id": fid, "metric": metric, **v, "model_version": snap.model_version,
                              "note": "E 단계에서 등록·채점하는 초안(교차 2작기 관측 잡음 포함, 예시)"})
        dims = space.dimensions if space else []
        tested = {d.setpoint_key: [min(regm[t].setpoints[d.setpoint_key] for t in measured),
                                   max(regm[t].setpoints[d.setpoint_key] for t in measured)] for d in dims}
        duration, _, phash, _ = self._d_base()
        settings = prop.stop_eval.settings.get(fid, {})
        chain = [self._require("INTERPRETATION", 1).review_id] + [
            self._require("INTERPRETATION", j).review_id for j in range(2, k)]
        h = HandoffE(
            finalist_id=fid, finalist_setpoints=regm[fid].setpoints, control_setpoints=regm[CONTROL_ID].setpoints,
            history=prop.acceptance_history, model_version=prop.surrogate_version, predictions_draft=draft,
            measured_treatments=[regm[t] for t in measured],
            validity_inputs={"tested_levels_range": tested, "fixed_conditions": space.fixed_setpoints if space else {},
                             "cultivar": self.plan.cultivar, "protocol_hash": phash, "duration_days": duration,
                             "intensity_reference": inp.intensity_reference,
                             "evidence_db_v2_hash": self._db_v2_hash(),
                             "rounds_meeting": settings.get("M"), "meet_rounds": settings.get("meet_rounds"),
                             "pooled_desirability": pooled.get(fid), "next_round_review_id": nr.review_id,
                             "recommendation": prop.stop_eval.recommendation,
                             "recommended_target": prop.stop_eval.target_treatment,
                             "override_of_recommendation": choice["override_of_recommendation"],
                             "recommended_e_design": "2작기 교차(확정 처리 대 대조군) + 관능(예시)",
                             "acceptance_module": "herb_ai.stage_d.acceptance", "is_example": True},
            stop_eval_hash=content_hash(prop.stop_eval), interpretation_chain=chain, limitations=LIMITATIONS)
        self._write("d/handoff_e.json", h)
        self.audit.append("D_HANDOFF_SAVED", "DETERMINISTIC", finalist_id=fid, hash=content_hash(h))
        return self._p("d/handoff_e.json")

    @_command
    def stop_report(self) -> Path:
        """STOP이면 `d/stop_report.json`(생장 가이드 없음, 명세 B11), ADJUST_TARGET이면 `d/adjust_target.json`."""
        if self._paired():
            return self._combo_stop_report()
        name = "d/adjust_target.json" if self._decided_option() == "ADJUST_TARGET" else "d/stop_report.json"
        k, nr, choice = self._terminal(("STOP", "ADJUST_TARGET"), name)
        prop = self._proposal(k)
        ev = prop.stop_eval
        base = {"round_no": k, "next_round_review_id": nr.review_id, "decision": nr.meta_option,
                "recommendation": ev.recommendation, "reason_code": ev.reason_code,
                "override_of_recommendation": choice["override_of_recommendation"], "reason": nr.reason,
                "stop_eval_hash": content_hash(ev), "is_example": True}
        if nr.meta_option == "ADJUST_TARGET":
            out = {**base, "d_floor": ev.gates.get("d_floor"), "aroma_distance_max": ev.gates.get("aroma_distance_max"),
                   "lod_bound": ev.gates.get("lod_bound"), "pf_star": ev.pf_star,
                   "suggestions": ["검출 한계 미만 목표 성분을 목표에서 빼기", "허용 향 거리(aroma_distance_max) 다시 정하기",
                                   "바람직도 기준점(aroma_ref_multiple) 다시 보기"],
                   "note": "D는 권고하고 멈춘다. 목적 양식을 바꾸는 일은 A 단계 절차(REQUIREMENTS 재승인)이고, 목적 양식이 "
                           "바뀌면 A·B·C·D 승인 사슬이 모두 무효가 된다"}
            name = "d/adjust_target.json"
        else:
            ctl = ev.settings.get(CONTROL_ID, {})
            out = {**base, "guide": None, "budget": ev.budget, "gates": ev.gates, "settings": ev.settings,
                   "history": _dump(prop.acceptance_history), "eligible": ev.eligible,
                   "control_meets": ctl.get("last") == "MEETS",
                   "note": "중단 보고: 생장 가이드 없음(명세 B11). 보고서만 담는 GUIDE_RELEASE의 입력이다"
                           + (". 관행 조건(대조군)이 합격 기준을 충족했다. 더 나은 처리는 확인하지 못했다"
                              if ctl.get("last") == "MEETS" else ""),
                   "limitations": LIMITATIONS}
            name = "d/stop_report.json"
        self._write(name, out)
        self.audit.append("D_STOP_SAVED", "DETERMINISTIC", decision=nr.meta_option, hash=content_hash(out))
        return self._p(name)

    @_command
    def ledger_verify(self) -> dict:
        """원장 사슬 검증과 설계별 게이트 결과."""
        out = self._ledger().verify()
        designs = {}
        k = 2
        while self._p(_rp(k, "design")).exists():
            d = self._design_d(k)
            designs[d.design_id] = self._round_gate(k)
            k += 1
        return {**out, "designs": designs}

    # ------------------------------------------------------------ 검수 훅
    def _artifact(self, kind: str, version: int):
        if kind == "NEXT_ROUND" and version >= 2:
            return self._next_round_artifact(version)
        if kind == "DESIGN" and version >= 3:
            k = version - 1
            nr = self._require("NEXT_ROUND", k)
            if nr.meta_option not in CONTINUE_OPTIONS:
                raise StageError(f"NEXT_ROUND v{k}가 {nr.meta_option}이라 DESIGN v{version}이 없다")
            design = self._read(_rp(k, "design"))
            if design is None:
                raise StageError(f"{k}차수 설계가 없다")
            if design.get("next_round_review_id") != nr.review_id:
                raise StageError("설계가 지금 NEXT_ROUND 승인으로 만든 것이 아니다")
            return {"next_round_review_id": nr.review_id, "design": design}
        if kind == "INTERPRETATION" and version >= 2:
            k = version
            d = self._require("DESIGN", k + 1)
            design = self._design_d(k)
            locks = {str(r.run_no): self._lock_id(r.run_no) for r in design.runs}
            gate = self._round_gate(k)
            return {"design_review_id": d.review_id, "lock_review_ids": locks, "report": self._read(_rp(k, "report")),
                    "judgments": self._read(_rp(k, "judgments")),
                    "ledger_check": {x: gate[x] for x in ("ok", "problems", "n_predictions")}}
        if (kind == "EVIDENCE_TABLE" and version >= 3) or (kind == "TARGET" and version >= 4):
            raise StageError(f"D 단계에서는 {kind} v{version}을 만들지 않는다")
        return super()._artifact(kind, version)

    def _db_v2_hash(self) -> str:
        """지금 승인에 맞는 근거 DB v2의 내용 해시. 저장 시각(saved_at)과 v1 파일 해시(supersedes.hash, v1 저장 시각에
        따라 바뀐다)는 뺀다. 같은 내용을 다시 저장하기만 해도 D 승인이 모두 무효가 되던 것을 막는다(D 검수 2026-12-12).
        v1과의 연결은 approved_db_v2가 계속 검사하고, v1 승인 ID는 EVIDENCE_TABLE v2 검수 대상에 들어 있다."""
        db = self.approved_db_v2()
        body = {k: v for k, v in db.items() if k not in ("saved_at", "supersedes")}
        body["supersedes_file"] = (db.get("supersedes") or {}).get("file")
        return content_hash(body)

    def _next_round_artifact(self, k: int) -> dict:
        """NEXT_ROUND v(k) 검수 대상(9.1절). 새 경로는 대리 모델·소급 판정 대신 토의 회차(마지막 회차와 회차 목록 해시)를
        넣는다(`_combo_next_round_artifact`)."""
        if self._paired():
            return self._combo_next_round_artifact(k)
        prev = self._require("INTERPRETATION", 1 if k == 2 else k - 1)
        if k >= 3:
            nr_prev = self._require("NEXT_ROUND", k - 1)
            if nr_prev.meta_option not in CONTINUE_OPTIONS:
                raise StageError(f"NEXT_ROUND v{k - 1}가 {nr_prev.meta_option}이라 다음 차수가 없다")
        e2 = self._require("EVIDENCE_TABLE", 2)
        t3 = self._require("TARGET", 3)
        nxt = self._read(_rp(k, "next_round"))
        if nxt is None:
            raise StageError(f"{k}차수 다음 행동 제안이 없다")
        d_in = self._read(D_INPUT)
        if d_in is None or nxt.get("d_input_hash") != content_hash(StageDInput.model_validate(d_in)):
            raise StageError("D 입력이 제안을 만든 뒤 바뀌었다")
        locks = {str(n): self._lock_id(n) for n in self._rounds_runs(k)}
        # 처리 ID가 겹치는 등록부는 계산하지 않는다(실패하면 닫는다). 행의 first_round로 이 차수 이후 행을 빼는 것은
        # 다음 차수 제안이 행을 더해도 이 승인이 살아 있게 하려는 것이고, ID가 유일하므로 같은 ID를 숨길 수 없다
        treatments = [r for r in _unique_registry(self._read(TREATMENTS, [])) if r.get("first_round", 1) <= k]
        out = {"previous_interpretation_review_id": prev.review_id, "evidence_table_v2_review_id": e2.review_id,
               "evidence_db_v2_hash": self._db_v2_hash(), "target3_review_id": t3.review_id,
               "d_input": d_in, "lock_review_ids": locks, "treatments": treatments, "next_round": nxt,
               "surrogate": self._read(_rp(k, "surrogate"))}
        if k >= 3:
            out["design_review_id"] = self._require("DESIGN", k).review_id
        else:
            out["retro"] = self._read(_rp(k, "retro"))
        return out

    def approved(self, kind: str, version: int | None = None):
        if version is None:
            return self._approved(kind, version)
        with self._memo_scope():       # 승인 확인 1회 안에서도 같은 상위 승인을 다시 계산하지 않는다(파일을 쓰지 않는다)
            return self._memo_get(("APPROVED", kind, version), lambda: self._approved(kind, version))

    def _approved(self, kind: str, version: int | None):
        rec = super().approved(kind, version)
        if not rec:
            return rec
        v = rec.version
        try:
            if (kind == "NEXT_ROUND" and v >= 2) or (kind == "INTERPRETATION" and v >= 2):
                if rec.artifact_hash != self._current_artifact_hash(kind, v):
                    return None
            elif kind == "DESIGN" and v >= 3:
                if any(rid != rec.review_id for rid in self._started_runs_d(v - 1).values()):
                    return None
            elif kind == "NEXT_ROUND" or (kind == "EVIDENCE_TABLE" and v >= 3) or (kind == "TARGET" and v >= 4):
                return None
        except (StageError, ValueError):
            return None
        return rec

    def review_owner(self, kind: str, version: int):
        """작기 단위 검수(이상 사건·데이터 잠금)를 맡은 실행 범위(C·D 작기 모두). 아니면 프로젝트 자신."""
        if self._read("round1_design.json") is None:
            return self
        if kind == "OPERATION_EVENT" and version > 100:
            return self.run_scope(version // 100)
        if kind == "DATA_LOCK":
            for n in [r.run_no for r in self.design.runs] + [r.run_no for r in self._all_d_runs()]:
                scope = self.run_scope(n)
                if scope.lock_version() == version:
                    return scope
        return self

    @_command
    def apply_review(self, kind: str, version: int):
        self._memo_clear()
        self._pending_acks = None
        self._pending_choice = None
        n_before = len(self.reviews())
        try:
            rec = super().apply_review(kind, version)
        finally:
            self._memo_clear()
        if kind == "DESIGN" and version >= 3 and rec.decision != "REJECTED":
            if len(self.reviews()) == n_before:
                # 승인 저장과 원장 등록 사이에 중단된 경우만 재시도한다. 등록 완료 뒤의 유실은 덮지 않는다.
                design = self._design_d(version - 1)
                if any(e["event"] == "D_LEDGER_REGISTERED" and e.get("design_id") == design.design_id
                       for e in self.audit.read()):
                    return rec
            self._register_predictions(version - 1)
        return rec

    def _review_extra(self, kind: str, version: int, sheet: dict) -> dict:
        """NEXT_ROUND(v ≥ 2) 승인 기록에 권고와 다른 선택인지(override_of_recommendation, 8.6절)를 남긴다."""
        choice = getattr(self, "_pending_choice", None)
        if kind == "NEXT_ROUND" and version >= 2 and sheet.get("decision") != "REJECTED" and choice:
            return {"override_of_recommendation": bool(choice["override_of_recommendation"])}
        return {}

    def _check_sheet(self, kind: str, version: int, sheet: dict) -> None:
        edits = sheet.get("edits") or {}
        decision = sheet.get("decision")
        if (kind == "EVIDENCE_TABLE" and version >= 3) or (kind == "TARGET" and version >= 4):
            raise StageError(f"D 단계에서는 {kind} v{version} 검수를 받지 않는다")
        if kind == "NEXT_ROUND":
            if version < 2:
                raise StageError("NEXT_ROUND는 v2부터다")
            if self._started_runs_d(version):
                raise StageError(f"{version}차수 작기를 시작한 뒤에는 NEXT_ROUND v{version}를 다시 승인할 수 없다")
            done = self._terminal_files()
            if done:
                raise StageError(f"D 종료 산출물 {sorted(done)}을 만든 뒤에는 NEXT_ROUND v{version}를 다시 결정할 수 없다"
                                 "(모순되는 종료 산출물이 함께 남는다)")
            if self._paired():
                self._combo_check_next_round(version, sheet, edits, decision)
                return super()._check_sheet(kind, version, sheet)
            if set(edits) - set(EDIT_KEYS):
                raise StageError(f"NEXT_ROUND에서 고칠 수 있는 항목은 {EDIT_KEYS}뿐이다")
            for rows in edits.values():
                if not isinstance(rows, list):
                    raise StageError("수정 항목은 목록으로 쓴다")
                for row in rows:
                    why = row.get("reason") if isinstance(row, dict) else None
                    if not isinstance(why, str) or not why.strip():
                        raise StageError("수정 항목마다 사유가 필요하다")
            if decision != "REJECTED":
                opt = sheet.get("meta_option")
                if opt is None:
                    raise StageError("meta_option(다음 행동)이 필요하다")
                if any(edits.get(x) for x in edits) and opt != "CONTINUE":
                    raise StageError("수정안 채택·직접 수정은 meta_option이 CONTINUE일 때만 받는다")
                ev = self._proposal(version).stop_eval
                try:
                    self._pending_choice = sr.check_choice(ev, opt, sheet.get("meta_target"), sheet.get("reason"),
                                                           sheet.get("flag_acks") or [])
                except ValueError as e:
                    raise StageError(str(e)) from None
                problem = self._deadline_problem(version, opt)
                if problem:
                    raise StageError(problem)
                self._pending_acks = list(sheet.get("flag_acks") or [])
        if kind == "DESIGN" and version >= 3:
            if self._started_runs_d(version - 1):
                raise StageError(f"{version - 1}차수 작기를 시작한 뒤에는 DESIGN v{version}을 다시 승인할 수 없다")
            if any(edits.get(x) for x in edits):
                raise StageError("DESIGN에는 수정 항목이 없다. 고칠 것이 있으면 거부하고 NEXT_ROUND를 다시 연다")
            if decision != "REJECTED":
                problem = self._round_deadline_problem(version - 1)
                if problem:
                    raise StageError(problem)
                self._precheck_ledger(version - 1)
        if kind == "INTERPRETATION" and version >= 2 and any(edits.get(x) for x in edits):
            raise StageError("INTERPRETATION에는 수정 항목이 없다. 고칠 것이 있으면 거부하고 사유를 남긴다")
        super()._check_sheet(kind, version, sheet)

    def _precheck_ledger(self, k: int) -> None:
        """DESIGN 승인 전 원장 등록 가능 여부(사슬, 같은 ID 다른 내용)를 미리 본다(승인 뒤 등록 실패를 막는다)."""
        lg = self._ledger()
        v = lg.verify()
        if not v["ok"]:
            raise StageError(f"원장 사슬이 깨져 있어 설계를 승인할 수 없다: {v['problems']}")
        have = {e["prediction"]["prediction_id"]: e["prediction"] for e in lg.entries()}
        for p in self._design_d(k).predictions:
            old = have.get(p.prediction_id)
            if old is not None and canonical_json(old) != canonical_json(p.model_dump(mode="json")):
                raise StageError(f"원장에 다른 내용의 예측 {p.prediction_id}가 있다. 설계를 다시 제안한다")

    def _apply_edits(self, kind: str, edits: dict, reviewer: str) -> str:
        if kind == "NEXT_ROUND" and getattr(self, "_cur_version", 0) >= 2:
            return self._apply_next_round_edits(self._cur_version, edits, reviewer)
        return super()._apply_edits(kind, edits, reviewer)

    def _relock_downstream(self, run_no: int) -> list[str]:
        """그 작기 차수(C면 1)의 INTERPRETATION에 승인 기록이 있으면 다시 잠그거나 자료를 다시 넣을 때 STALE이 될(또는
        이미 무효인) 하류 승인 목록(없으면 빈 목록). 지금 유효한지가 아니라 승인 기록이 있었는지로 판단한다.
        먼저 잠금을 무효로 만든 뒤(같은 자료 재등록, 파일 삭제 등) force 없이 다시 잠그는 길을 막는다(D 검수 2026-12-12)."""
        k = self._round_of_run(run_no)
        if not self._ever_approved("INTERPRETATION", k):
            return []
        out = [f"INTERPRETATION v{k}"]
        if k == 1 and self._ever_approved("EVIDENCE_TABLE", 2):
            out.append("EVIDENCE_TABLE v2")
        j = max(2, k + 1)
        while True:
            found = [f"{kind} v{v}" for kind, v in (("NEXT_ROUND", j), ("DESIGN", j + 1), ("INTERPRETATION", j))
                     if self._ever_approved(kind, v)]
            if not found:
                return out
            out += found
            j += 1

    def _relock_blocked(self, run_no: int) -> str | None:
        """force로도 다시 잠글 수 없는 경우의 사유(없으면 None). 다음 차수 작기를 이미 시작했거나 D 종료 산출물이 있으면
        다시 잠근 뒤 하류 NEXT_ROUND를 다시 만들 수 없다(차수 시작 뒤 재제안 거부, 종료 뒤 재결정 거부). 그대로 두면 D가
        영구히 멈추므로 막는다(설계 9.3절의 두 규칙이 겹치는 곳, D 검수 2026-12-12. 복구 절차는 설계 결정이 필요하다)."""
        k = self._round_of_run(run_no)
        later = self._later_activity(max(1, k))
        return f"뒤 차수 활동 {later}이 있어 다시 잠글 수 없다" if later else None

    # ------------------------------------------------------------ 상태
    @_command
    def status(self) -> dict:
        s = super().status()
        has = self._p("reviews.json").exists()
        d = {"d_input": self._p(D_INPUT).exists(), "rounds": {}}
        k = 2
        while self._p(_rp(k, "next_round")).exists():
            nr = self.approved("NEXT_ROUND", k) if has else None
            row = {"NEXT_ROUND": bool(nr), "meta_option": nr.meta_option if nr else None,
                   "meta_target": nr.meta_target if nr else None,
                   "recommendation": self._proposal(k).stop_eval.recommendation,
                   "DESIGN": bool(self.approved("DESIGN", k + 1)) if has else False,
                   "INTERPRETATION": bool(self.approved("INTERPRETATION", k)) if has else False, "runs": {}}
            if self._p(_rp(k, "design")).exists():
                for r in self._design_d(k).runs:
                    c = self._read(f"{r.run_dir}cultivation.json") or {}
                    scope = DRunScope(self, r)
                    row["runs"][r.run_no] = {"day": c.get("day", 0), "harvested": c.get("harvested", False),
                                             "pending_event": bool(c.get("pending")), "locked": scope._has_lock()}
            d["rounds"][k] = row
            k += 1
        if self._p(LEDGER).exists():
            v = self._ledger().verify()
            d["ledger"] = {"ok": v["ok"], "n": v["n"], "head": v["head"]}
        if self._p(D_INPUT).exists():
            inp = self.d_input()
            started = sum(len(self._started_runs_d(j)) for j in range(2, k))
            designed = sum(1 for j in range(2, k) if has and self.approved("DESIGN", j + 1))
            if self._paired():
                cap = inp.combo.max_runs          # 새 경로는 combo.max_runs만 쓴다(None이면 상한 없음)
                d["remaining"] = {"runs": None if cap is None else cap - started, "rounds": None}
            else:
                d["remaining"] = {"runs": None if inp.max_runs is None else inp.max_runs - started,
                                  "rounds": None if inp.max_rounds is None else inp.max_rounds - designed}
            if inp.gcms_samples_max is not None:
                d["remaining"]["gcms_samples"] = inp.gcms_samples_max - started * self._gcms_per_run()
        if self._paired() and self._p(_rp(2, "next_round")).exists():
            d["combo"] = self._combo_status(k - 1, has)
        terminal = self._terminal_files()
        if terminal:
            d["terminal"] = {name: {"next_round_review_id": rid, "current": self._terminal_current(name, rid)}
                             for name, rid in terminal.items()}
        s["D"] = d
        return s

    def _terminal_current(self, name: str, review_id: str | None) -> bool:
        """마지막 저장 해시·결정과 현재 유효한 NEXT_ROUND 승인을 함께 대조한다."""
        rec = next((r for r in self.reviews() if r.review_id == review_id and r.kind == "NEXT_ROUND"), None)
        cur = self.approved("NEXT_ROUND", rec.version) if rec is not None else None
        option = TERMINAL_FILES[name]
        if cur is None or cur.review_id != review_id or cur.meta_option != option:
            return False
        output = self._read(name)
        if option == "FINALIZE" and cur.meta_target != output.get("finalist_id"):
            return False
        event = "D_HANDOFF_SAVED" if option == "FINALIZE" else "D_STOP_SAVED"
        saved = next((e for e in reversed(self.audit.read()) if e["event"] == event
                      and (option == "FINALIZE" or e.get("decision") == option)), None)
        return saved is not None and saved.get("hash") == content_hash(output)

    def verify_terminal(self) -> dict[str, bool]:
        """있는 D 종료 산출물마다 기록한 NEXT_ROUND 승인이 지금도 유효한지(8.7절 인계 파일을 읽는 쪽이 먼저 부른다)."""
        with self._memo_scope():
            return {name: self._terminal_current(name, rid) for name, rid in self._terminal_files().items()}
