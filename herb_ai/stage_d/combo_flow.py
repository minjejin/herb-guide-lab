"""D 단계 새 경로(PAIRED_COMBO) 흐름: 작기 단위 조합 토의 반복. 명세 docs/decisions/stage_d_paired_combo.md 2·3·6~9장.

`StageD`가 이 믹스인을 상속한다. C 설계 layout이 PAIRED_SCREEN이면(`_paired()`) `StageD`의 공개 메서드와 검수 훅이
여기의 `_combo_*` 메서드로 위임한다. CROSSOVER 경로는 이 파일을 쓰지 않는다.

차수 하나 = 작기 하나 = 트레이 두 개다. 흐름:
1. `next-round`(토의 회차 1): 게이트 → 처리 등록부(대조군·C 조건) → 합친 기준 자료(0차수 두 트레이 + C 대조 트레이 +
   앞 D 차수 대조 트레이) → 작기별 판정 이력(k = 2면 C 작기를 M_P로 다시 판정) → 현 최적 → 요인 표 → 예측 모형 M_A
   → 조합 열거·채점·순위표 두 정렬 → 정지 권고 → 에이전트3 지난 의견·에이전트2 쌍 초안 → Python 기본 쌍 등록
   → [NEXT_ROUND v(k)] 검수지. 회차마다 `d/round{k}/discussion/rNN.json`을 남긴다.
2. `next-round --revise`: 연구원이 쓴 `d/round{k}/discussion/input.json`(메모·요인 더하기·요인 고정·상호작용)으로
   같은 잠금 자료를 다시 계산하고 에이전트2가 다시 초안을 낸다. 회차 수 상한은 없다.
3. 승인: meta_option과(CONTINUE·CONFIRM_ROUND면) edits.tray_assignment. 새 처리는 승인 반영 중에 등록한다.
4. DESIGN v(k+1): 고정 배정(`layout.combo_run`), 측정 계획, 원장 예측(합친 기준 자료 대비, M_A + ψ²/식물 수 잡음).
5. INTERPRETATION v(k): M_P 작기별 판정(확정 근거)과 누적 판정(정보용), 새 조합 대 현 최적 비교, 가법 대비, 원장 채점.

작기·선반(공간) 차이는 보정하지 않고 그에 관한 경고 문구도 넣지 않는다(사용자 가정 B6). 교차 쌍 소급 판정, 합동 분산,
대리 모델, 식물 수준 의존 확인은 부르지 않는다. [결정 P1~P4] 값은 `StageDInput.combo`에서만 읽는다.
요인 수는 변수다. 판정·순위·배치·정지 판단은 Python이 하고 에이전트 문자열은 실행하지 않는다(호출은 `slots`만).
계수·임계값·횟수·기간은 모두 예시값이다.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

from pydantic import ValidationError

from herb_ai.core.hashing import content_hash
from herb_ai.domain.review import META_OPTIONS
from herb_ai.domain.round1 import Round1Report
from herb_ai.domain.round_d import (
    AROMA_DISTANCE, DESIRABILITY, FRESH_WEIGHT, INTENSITY, AcceptanceEntry, AddInteraction, ComboRoundProposal,
    DiscussionInput, HandoffE, LedgerPrediction, RoundArm, RoundDesign, RoundReport, StageDInput, TrayAssignment,
)
from herb_ai.stage_a.pipeline import StageError, _dump, table_from_json
from herb_ai.stage_c.analysis import score_expectations
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d import analysis as an
from herb_ai.stage_d import combo as cb
from herb_ai.stage_d import layout
from herb_ai.stage_d import slots
from herb_ai.stage_d import space as sp
from herb_ai.stage_d import stop_rule as sr
from herb_ai.stage_d.ledger import calibration, predictions_hash
from herb_ai.stage_d.ledger import score as ledger_score

CONTROL_ID = cb.CONTROL_ID
D_INPUT = "d/d_input.json"
TREATMENTS = "d/treatments.json"
APPROVED_DECISIONS = ("APPROVED", "APPROVED_WITH_EDITS")
EDIT_KEY = "tray_assignment"
AGENT2_RANK_ROWS = 10          # 에이전트2와 검수지에 보이는 순위표 줄 수(표시 설정이며 판단 기준이 아니다, 예시값)
ROLE_NAMES = {"COMBO": "CAN", "REGROW": "CFM", "INCUMBENT": "INC", "CONTROL": "CTL"}   # 처리 칸 ID 이름(R{k}-이름)
COMBO_NOTE = (
    "meta_option에 FINALIZE / CONTINUE / CONFIRM_ROUND / STOP / ADJUST_TARGET 가운데 하나를 쓴다(allowed_options 안). "
    "FINALIZE·CONFIRM_ROUND는 meta_target(처리 ID)이 필요하다. 권고(recommendation)와 다르게 고르면 reason이 필요하다. "
    "requires_ack의 플래그는 flag_acks에 {flag, reason}으로 확인한다. CONTINUE·CONFIRM_ROUND에서 Python 기본 쌍"
    "(default_pairs)과 다른 트레이를 쓰려면 edits.tray_assignment에 트레이 두 개를 {shelf_id, source, ref, reason}으로 쓴다"
    "(source: RANK = 순위표 후보 ID, AGENT2 = 에이전트2 쌍 트레이 ID 또는 쌍 ID, REGROW = 다시 기를 처리 ID, CTL = 대조, "
    "INCUMBENT = 현 최적 다시 재배). 토의하려면 d/round{k}/discussion/input.json에 notes·include_factors·fix_factors·"
    "add_interaction을 쓰고 `next-round --revise`를 실행한다(연구원 메모는 에이전트2에게 참고 데이터로만 간다). "
    "응답하지 않으면 아무것도 진행하지 않는다")
# 새 경로 인계 한계(명세 9장). 작기·선반 차이와 그 보정에 관한 문구는 넣지 않는다(사용자 가정 B6)
COMBO_LIMITATIONS = [
    "예측 모형 M_A는 요인 주효과의 가법 모형이다(연구원이 승인한 상호작용만 더한다). 재지 않은 조합의 예측은 가법 가정에 "
    "기댄다",
    "요인마다 두 수준(0차수 값과 C 시험 값)만 시험했다. 생장 가이드는 시험한 수준 조합 가운데 최선이다",
    "확정 자격은 작기별 판정(그 작기 트레이와 합친 기준 자료)으로만 센다. 모든 작기를 합친 누적 판정은 정보용이다",
    "판정은 차수마다 동결하며 나중에 자료가 늘어도 고치지 않는다",
    "가상 재배 시설 정답은 모두 가정값이다. 실제 장비 작동 경로는 없다",
]
_REVISION = re.compile(r"^r(\d+)\.json$")


def _rp(k: int, name: str) -> str:
    return f"d/round{k}/{name}.json"


def _disc(k: int, name: str) -> str:
    return f"d/round{k}/discussion/{name}"


def _same_setpoints(a: dict, b: dict) -> bool:
    return set(a) == set(b) and all(abs(float(a[k]) - float(b[k])) <= 1e-9 * max(1.0, abs(float(b[k]))) for k in a)


def _latest_status(history, treatment_id: str) -> str | None:
    """동결된 작기별 판정 이력에서 처리의 최신 작기 판정(같은 작기에 둘 이상이면 낮은 등급). 이력에 없으면 None."""
    mine = [e for e in history if e.treatment_id == treatment_id]
    if not mine:
        return None
    last = max(e.round_no for e in mine)
    return min((e.status for e in mine if e.round_no == last), key=lambda s: sr.GRADE[s])


def _group_fn(ref_keys):
    """합친 기준 자료 트레이(작기, 선반)는 기준 집단(REF), 그 밖의 트레이는 처리 ID 집단."""
    ref = {(int(r), str(s)) for r, s in ref_keys}

    def g(u):
        return cb.REFERENCE if (int(u.run_no), str(u.shelf_id)) in ref else u.treatment_id
    return g


def _additive_summary(ma: cb.AdditiveModel, k: int) -> dict:
    """M_A 요약(계수·ψ̂²·자유도)과 모형 버전(요약 해시 앞 12자리). 같은 자료면 같은 버전이다."""
    outs = {o: {"coef": {c: float(v) for c, v in zip(ma.columns, oa.coef)}, "psi2": float(oa.psi2), "df": int(oa.df),
                "n_plants": int(oa.n_plants)} for o, oa in sorted(ma.outcomes.items())}
    body = {"factor_codes": list(ma.factor_codes), "interactions": [list(p) for p in ma.interactions],
            "columns": list(ma.columns), "outcomes": outs, "failed": dict(ma.failed), "trace": list(ma.trace)}
    return {"model_version": f"M_A-R{k}-" + content_hash(body).split(":", 1)[1][:12], **body, "is_example": True}


def _result_view(r) -> dict:
    """판정 결과(ArmRoundResult)의 요약(검수지·누적 판정 표시용)."""
    def iv(x):
        return None if x is None else {"mean": x.mean, "lo": x.lo, "hi": x.hi}
    return {"acceptance": r.acceptance, "desirability": r.desirability, "effect_judgment": r.effect_judgment,
            "hold_reason": r.hold_reason, "aroma_distance": iv(r.aroma_distance), "fresh_weight": iv(r.fresh_weight),
            "intensity_ratio": iv(r.intensity_ratio), "n_plants": (r.plant_level or {}).get("n_plants")}


def _cand_view(c) -> dict:
    return {"candidate_id": c.candidate_id, "factors_on": list(c.factors_on), "p_meet": c.p_meet,
            "pred_delta_d": c.pred_delta_d, "p_better": c.p_better, "pred_sd": c.pred_sd,
            "pred_log_delta": dict((c.pred or {}).get("LOG_DELTA") or {})}


def _combo_check_choice(ev, option: str, target: str | None, reason: str | None, acks) -> dict:
    """연구원 선택 검사(새 경로, 명세 8장). 위반이면 ValueError. 옛 `stop_rule.check_choice`와 같은 규칙을
    `ComboStopEvaluation`(allowed_options·settings·requires_ack)으로 적용한다."""
    if ev.recommendation is None:
        raise ValueError("정지 규칙 0(BLOCKED): 승인 사슬·원장·작기 상태를 먼저 바로잡아야 한다")
    if option not in META_OPTIONS:
        raise ValueError(f"알 수 없는 메타 옵션: {option}")
    if option not in ev.allowed_options:
        raise ValueError(f"{option}: 허용 옵션 {ev.allowed_options} 밖이다(정지 규칙 평가 참고)")
    ack_map: dict[str, str] = {}
    for a in acks or []:
        if not isinstance(a, dict) or not isinstance(a.get("flag"), str) or not a["flag"].strip():
            raise ValueError(f"플래그 확인 형식이 아니다: {a}")
        if not isinstance(a.get("reason"), str) or not a["reason"].strip():
            raise ValueError(f"플래그 확인 {a.get('flag')}에 사유가 필요하다")
        ack_map[a["flag"]] = a["reason"]
    s = None
    if option in ("FINALIZE", "CONFIRM_ROUND"):
        if not isinstance(target, str) or not target:
            raise ValueError(f"{option}에는 대상 처리(meta_target)가 필요하다")
        s = ev.settings.get(target)
        if option == "FINALIZE" and not (s and s.get("can_finalize")):
            raise ValueError(f"FINALIZE({target}): 확정 자격이 없다(작기별 판정 충족 횟수·예측을 미리 등록한 다시 재배·"
                             "최신 판정 FAILS 없음이 필요하다)")
        if option == "CONFIRM_ROUND" and not (s and s.get("can_confirm")):
            raise ValueError(f"CONFIRM_ROUND({target}): 대조군이 아니고 최신 작기별 판정이 MEETS·BORDERLINE(또는 다시 기른 "
                             "결과가 깨끗한 MEETS가 아님)이며 아직 확정 "
                             "자격이 없는 처리여야 한다")
    elif target is not None:
        raise ValueError(f"{option}에는 대상 처리를 주지 않는다")
    override = option != ev.recommendation or (
        option in ("FINALIZE", "CONFIRM_ROUND") and target != ev.target_treatment)
    if override and not (isinstance(reason, str) and reason.strip()):
        raise ValueError(f"권고 {ev.recommendation}({ev.target_treatment})와 다른 선택에는 사유가 필요하다")
    need: list[str] = []
    if option == "CONTINUE":
        need = [f for f in ev.requires_ack if f != sr.SURPRISE_ON_FINALIST]
    elif option == "CONFIRM_ROUND" and sr.SAFETY_RULES_MISSING in ev.requires_ack:
        need = [sr.SAFETY_RULES_MISSING]
    elif option == "FINALIZE" and s.get("surprise_pending"):
        need = [sr.SURPRISE_ON_FINALIST]
    if cb.REGROW_RESULT_ODD in ev.requires_ack and cb.REGROW_RESULT_ODD not in need:
        need.append(cb.REGROW_RESULT_ODD)   # [결정 P2] 어떤 선택이든 재실험 여부를 연구원이 사유로 밝힌다
    missing = [f for f in need if f not in ack_map]
    if missing:
        raise ValueError(f"{option}: 확인(flag_acks)이 필요한 플래그 {missing}")
    return {"override_of_recommendation": override, "required_acks": need}


class ComboFlowMixin:
    """새 경로 메서드 묶음. `StageD`가 상속하며 여기의 메서드는 `StageD`의 공통 도우미(_read·_write·_require·
    _lock_id·_unit_rows·_planned·_history·_round_gate 등)를 쓴다. 이름은 모두 `_combo_`로 시작한다
    (`StageC` 메서드를 가리지 않는다)."""

    # ------------------------------------------------------------ 경로 선택
    def _paired(self) -> bool:
        """C 설계 layout이 PAIRED_SCREEN인가(새 경로). C 설계가 없거나 CROSSOVER(키 없음 포함)면 옛 경로."""
        def f():
            d = self._read("round1_design.json")
            return isinstance(d, dict) and (d.get("round1_input") or {}).get("layout") == "PAIRED_SCREEN"
        return self._memo_get(("PAIRED",), f)

    # ------------------------------------------------------------ 공통 도우미
    def _combo_shelves(self) -> list[str]:
        shelves = sorted(s.shelf_id for s in self.plan.layout.shelves)
        if len(shelves) != 2:
            raise StageError("G0-3: 새 경로 배치는 선반 2개를 가정한다")
        return shelves

    def _combo_rooms_split(self) -> bool:
        """두 트레이(선반)가 다른 방인가(0차수 배치의 방 ID). 다른 방이면 방 단위 설정값도 트레이마다 다를 수 있다."""
        return len({s.room_id for s in self.plan.layout.shelves}) > 1

    def _combo_room_ok(self, a: dict, b: dict) -> str | None:
        # 후보마다 불리므로 방 단위 키와 방 구성은 명령 메모에 한 번만 읽는다(파일을 쓰면 메모가 비워진다)
        keys, split = self._memo_get(("COMBO_ROOM",), lambda: (sp.room_keys(self.form), self._combo_rooms_split()))
        return cb.pair_room_problem(a, b, keys, same_room=not split)

    def _combo_check_point(self, setpoints: dict, space, inp: StageDInput, base: dict, tank: bool, what: str) -> None:
        """하드 필터 재검사(RANGE·SAFETY·GRANULARITY·SETPOINTS, 두 수준 모드라 신뢰 영역·외삽은 없다). 방이 나뉘면
        방 단위 키 변경으로 생긴 GRANULARITY는 받는다. 걸리면 StageError."""
        if space is None:
            raise StageError("요인 표가 비어(요인 0개) D 작기를 만들 수 없다")
        details: list[str] = []
        hits = self._combo_filter_nodup(space, inp, base, tank)(setpoints, details)
        if hits:
            raise StageError(f"{what}: 하드 필터 {hits}에 걸린다: {details}")

    def _combo_filter_nodup(self, space, inp: StageDInput, base: dict, tank: bool):
        """이미 잰 처리(대조·현 최적·다시 재배)를 다시 검사하는 필터: RANGE·SAFETY·GRANULARITY·SETPOINTS만 본다
        (DUPLICATE·신뢰 영역·외삽 없음). 방이 나뉘면 방 단위 키 변경으로 생긴 GRANULARITY는 받는다."""
        form, split = self.form, self._combo_rooms_split()

        def f(setpoints: dict, details: list[str] | None = None) -> list[str]:
            notes: list[str] = []
            hits = sp.point_blocks(setpoints, space, None, [], inp, base, form, tank_per_shelf=tank,
                                   skip=("TRUST", "EXTRAP", "DUPLICATE"), details=notes)
            if split and "GRANULARITY" in hits and not [
                    n for n in notes if n.startswith("GRANULARITY") and "방 단위 키" not in n]:
                hits = [h for h in hits if h != "GRANULARITY"]
                notes = [n for n in notes if not n.startswith("GRANULARITY")]
            if details is not None:
                details.extend(notes)
            return hits
        return f

    def _combo_round0_rows(self):
        """0차수 승인 잠금 사본의 식물 행(작기 번호 0, 두 선반 모두 대조군 TRT001), 계획 시료 수, 잠금 승인 ID."""
        def f():
            try:
                rec = self.data_lock()
                snap = self._snapshot(rec)
            except StageError as e:
                raise StageError(f"0차수 잠금 사본: {e}") from None
            plan = self.plan
            shelves = [s.shelf_id for s in plan.layout.shelves]
            rows = self._rows_from_snapshot(plan, snap, 0, 0, {s: CONTROL_ID for s in shelves})
            shelf_of = {p.plant_id: p.shelf_id for p in plan.plants}
            planned: dict[tuple[int, str], int] = {}
            for pid in plan.gcms_samples:
                key = (0, shelf_of[pid])
                planned[key] = planned.get(key, 0) + 1
            return rows, planned, rec.review_id
        return self._memo_get(("COMBO_ROUND0",), f)

    def _combo_trays(self, run_nos) -> tuple[list, dict]:
        """0차수와 주어진 C·D 작기의 트레이 요약(`combo.Tray`)과 계획 시료 수."""
        rows0, planned0, lock0 = self._combo_round0_rows()
        rows, planned, locks = list(rows0), dict(planned0), {0: lock0}
        for n in run_nos:
            rows += self._unit_rows(n)
            planned.update(self._planned(n))
            locks[n] = self._lock_id(n)
        units = {r["conc_unit"] for r in rows if r["abs_total"] is not None}
        if len(units) > 1:
            raise StageError(f"작기 간 GC-MS 절대 함량 단위가 달라 강도를 비교할 수 없다: {sorted(units)}")
        trays = cb.summarize_trays(rows, self._outcomes(), self._lod_sub(), planned=planned, lock_ids=locks)
        return trays, planned

    def _combo_fit(self, k: int, factors, interactions) -> dict:
        """차수 k 이전 자료(0차수, C, 2..k−1)로 합친 기준 자료와 예측 모형 M_A를 만든다(결정론).
        기준 자료 = 대조군(TRT001) 트레이 모두. 돌려주는 값: {trays, planned, runs, ref_keys, reference, group_of,
        on_of(측정한 처리 → 켜진 요인 집합, 두 수준으로 표현할 수 있는 것만), ma, additive}."""
        runs = self._rounds_runs(k)
        trays, planned = self._combo_trays(runs)
        ref = [t for t in trays if t.treatment_id == CONTROL_ID]
        ref_keys = sorted((t.run_no, t.shelf_id) for t in ref)
        gf = _group_fn(ref_keys)
        regm = self._reg_map()
        base = self._base_setpoints()
        on_of = {}
        for tid in sorted({t.treatment_id for t in trays} - {CONTROL_ID}):
            if tid not in regm:
                raise StageError(f"처리 등록부에 없는 처리 {tid}의 트레이가 있다")
            on = cb.factors_on(regm[tid].setpoints, factors, base)
            if on is not None:
                on_of[tid] = on
        ma, summary = None, {}
        if factors:
            try:
                ma = cb.fit_additive(trays, {cb.REFERENCE: frozenset(), **on_of}, [f.factor_code for f in factors],
                                     interactions=interactions, outcomes=self._outcomes(), group_of=gf)
            except cb.ComboError as e:
                raise StageError(f"예측 모형 M_A를 맞출 수 없다: {e}. 토의 입력(add_interaction 등)을 고쳐 "
                                 "`next-round --revise`를 다시 실행한다") from None
            summary = _additive_summary(ma, k)
        return {"trays": trays, "planned": planned, "runs": runs, "ref_keys": ref_keys,
                "reference": cb.reference_composition(ref), "group_of": gf, "on_of": on_of, "ma": ma,
                "additive": summary}

    def _combo_revisions(self, k: int) -> list[tuple[int, str]]:
        """토의 회차 기록(번호, 파일 이름) 오름차순."""
        d = self._p(f"d/round{k}/discussion")
        if not d.exists():
            return []
        out = []
        for p in d.iterdir():
            m = _REVISION.match(p.name)
            if m:
                out.append((int(m.group(1)), p.name))
        return sorted(out)

    def _combo_cumulative_inputs(self, k: int, cur: DiscussionInput) -> tuple[list, list]:
        """요인 더하기·상호작용은 앞 차수 제안의 토의 입력과 이번 입력을 합친다(요인 고정은 이번 입력만 쓴다)."""
        inc, inter = {}, {}
        for j in range(2, k):
            d = self._proposal(j).discussion.get("input") or {}
            x = DiscussionInput.model_validate(d)
            for f in x.include_factors:
                inc[f.factor_code] = f
            for a in x.add_interaction:
                inter[tuple(sorted(a.factors))] = a
        for f in cur.include_factors:
            inc[f.factor_code] = f
        for a in cur.add_interaction:
            inter[tuple(sorted(a.factors))] = a
        return [inc[c] for c in sorted(inc)], [inter[p] for p in sorted(inter)]

    def _combo_discussion_log(self, first: int, last: int, decided: bool = True) -> list[dict]:
        """차수 first~last의 토의 기록: 회차마다 연구원 메모·에이전트2 답변, decided면 승인된 NEXT_ROUND 결정까지.
        Python이 회차 기록 파일에서 그대로 옮긴다(LLM 요약 없음). 연구원 메모는 지시가 아니라 참고 데이터다."""
        out = []
        for j in range(first, last + 1):
            recs = [self._read(_disc(j, name)) or {} for _, name in self._combo_revisions(j)]
            row = {"round_no": j,
                   "revisions": [{"revision": r.get("revision"), "notes": (r.get("input") or {}).get("notes", ""),
                                  "note_reply": r.get("agent2_note_reply")} for r in recs]}
            if decided:
                nr = self._require("NEXT_ROUND", j)
                ev = self._proposal(j).stop_eval
                row["decision"] = {"recommendation": ev.recommendation, "meta_option": nr.meta_option,
                                   "meta_target": nr.meta_target, "reason": nr.reason}
            out.append(row)
        return out

    def _combo_evidence(self, factors, k: int) -> tuple[dict[str, list[str]], set[str]]:
        """에이전트2 허용 근거 ID: 요인의 승인 묶음 ID, 그 요인 C 조건의 효과 ID, 승인된 이전 D 차수의 효과 ID."""
        table = table_from_json(self.approved_db_v2()["evidence_table"])
        c_report = Round1Report.model_validate(self._read("round1_report.json"))
        out: dict[str, list[str]] = {}
        for f in factors:
            ids = {b.bundle_id for b in table.bundles if b.factor == f.factor_code}
            for res in c_report.results:
                if res.condition_id == f.condition_id:
                    ids |= {e.effect_id for e in res.effects}
            out[f.factor_code] = sorted(ids)
        allowed = {i for v in out.values() for i in v}
        for j in range(2, k):
            allowed |= {e.effect_id for e in self._report_d(j).effects}
        return out, allowed

    def _combo_budget(self, inp: StageDInput, runs_started: int) -> dict:
        """작기 하나를 더 열 수 있는가(작기 상한 `combo.max_runs`, GC-MS 시료 상한, 납기). 계산값은 예시 기간에 따른다."""
        per_run = self._gcms_per_run()
        today = date.today()
        cap = inp.combo.max_runs
        out = {"max_runs": cap, "runs_started": int(runs_started), "gcms_samples_per_run": per_run,
               "gcms_samples_max": inp.gcms_samples_max, "deadline": inp.deadline, "today": today.isoformat(),
               "is_example": True}
        problems = []
        if cap is not None and runs_started + 1 > cap:
            problems.append(f"D 작기 상한 {cap}(예시)에 닿았다: 시작한 D 작기 {runs_started}")
        if inp.gcms_samples_max is not None:
            rem = inp.gcms_samples_max - runs_started * per_run
            out["gcms_samples_remaining"] = rem
            if rem < per_run:
                problems.append(f"GC-MS 시료 잔여 {rem}개로는 작기 하나에 필요한 {per_run}개가 부족하다")
        if inp.deadline:
            end = today + timedelta(days=inp.run_cycle_days + inp.gcms_turnaround_days + inp.analysis_days)
            latest = date.fromisoformat(inp.deadline) - timedelta(days=inp.e_stage_days + inp.report_days)
            out.update(next_run_end=end.isoformat(), latest_run_end=latest.isoformat())
            if end > latest:
                problems.append(f"납기 조건: 오늘({today.isoformat()}) 시작하면 작기 종료 예정 {end.isoformat()}이 상한 "
                                f"{latest.isoformat()}을 넘는다(예시 기간)")
        out["problems"] = problems
        return out

    def _combo_deadline_problem(self, k: int, option: str | None) -> str | None:
        """작기를 여는 선택(CONTINUE·CONFIRM_ROUND)에 작기 상한·시료 상한·오늘 기준 납기 조건을 다시 검사한다."""
        if option not in sr.CONTINUE_OPTIONS:
            return None
        started = sum(len(self._started_runs_d(j)) for j in range(2, k))
        b = self._combo_budget(self.d_input(), started)
        return "; ".join(b["problems"]) or None

    def _combo_ctx(self, k: int, prop: ComboRoundProposal, reg) -> dict:
        """트레이 배정 해석에 쓰는 재료(제안 파일에서 다시 만든다)."""
        regm = {r.treatment_id: r for r in reg}
        inp = self.d_input()
        base = self._base_setpoints()
        _, _, phash, tank = self._d_base()
        factors = list(prop.factors)
        space = prop.search_space
        measured = sorted(set(prop.cumulative.get("measured") or []) | {CONTROL_ID})
        on_of = {}
        for t in measured:
            if t in regm:
                on = cb.factors_on(regm[t].setpoints, factors, base)
                if on is not None:
                    on_of[t] = on
        pts = (self._measured_points([SimpleNamespace(treatment_id=t) for t in measured if t in regm], regm, space)
               if space is not None else [])
        hard = (cb.combo_hard_filter(space, self.form, inp, base, pts, tank_per_shelf=tank,
                                     rooms_split=self._combo_rooms_split()) if space is not None else None)
        trays = {}
        for p in prop.agent2_pairs:
            for t in p["trays"]:
                trays[t["tray_id"]] = {**t, "pair_id": p["pair_id"]}
        return {"inp": inp, "base": base, "tank": tank, "phash": phash, "factors": factors, "space": space,
                "measured": set(measured), "on_of": on_of, "measured_on": {frozenset(v) for v in on_of.values()},
                "hard": hard, "candidates": {c.candidate_id: c for c in prop.candidates}, "agent2_trays": trays,
                "agent2_pairs": {p["pair_id"]: p for p in prop.agent2_pairs},
                "incumbent": prop.incumbent.get("treatment_id"),
                "regrow_target": (prop.stop_eval.target_treatment
                                  if prop.stop_eval.recommendation == "CONFIRM_ROUND" else None),
                "d_keys": sorted({c.setpoint_key for c in self.design.conditions})}

    def _combo_agent2_same(self, setpoints: dict, ctx: dict, regm: dict, option: str | None,
                           target: str | None) -> str | None:
        """에이전트2 트레이 설정이 이미 등록된 처리와 같은가: 대조군 설정이면 대조군 ID, 현 최적·이번 선택의 확정 대상
        (CONFIRM_ROUND meta_target)·정지 권고의 확정 대상과 같으면 그 처리 ID(REGROW로 해석), 아니면 None(새 조합).
        에이전트2 스키마에는 트레이 역할이 없어 "현 최적 다시 재배"도 조합(요인 목록)으로 적기 때문이다."""
        if CONTROL_ID in regm and _same_setpoints(setpoints, regm[CONTROL_ID].setpoints):
            return CONTROL_ID
        for t in dict.fromkeys([ctx["incumbent"], target if option == "CONFIRM_ROUND" else None,
                                ctx.get("regrow_target")]):
            if t is not None and t != CONTROL_ID and t in regm and _same_setpoints(setpoints, regm[t].setpoints):
                return t
        return None

    def _combo_resolve(self, k: int, rows, ctx: dict, reg, option: str, target: str | None):
        """트레이 배정 두 줄 → (정렬된 선반 순서의 처리 칸 두 개, 선반을 채운 배정, 새 등록부). 새 조합(RANK·AGENT2)은
        하드 필터(RANGE·SAFETY·SETPOINTS·DUPLICATE)·이미 잰 조합·방 규칙을 다시 검사하고 처리 등록부에 등록한다.
        REGROW는 측정한 비대조군 처리, INCUMBENT는 지금 현 최적이어야 한다. CONFIRM_ROUND면 대상의 REGROW가 있어야 한다.
        AGENT2 트레이는 설정값으로 역할을 정한다(`_combo_agent2_same`): 현 최적·확정 대상과 같으면 REGROW, 대조 설정이면
        대조, 그 밖은 새 조합. AGENT2 ref가 쌍 ID면 두 줄 모두 같은 쌍 ID여야 한다(한 줄이면 트레이 ID를 쓴다).
        실패하면 StageError(등록부는 바꾸지 않는다: 새 등록부를 돌려줄 뿐 쓰지 않는다)."""
        shelves = self._combo_shelves()
        try:
            rows = [r if isinstance(r, TrayAssignment) else TrayAssignment.model_validate(r) for r in rows]
        except (ValidationError, TypeError) as e:
            raise StageError(f"트레이 배정 형식이 잘못되었다: {e}") from None
        if len(rows) != 2:
            raise StageError(f"트레이 배정은 두 줄(트레이 두 개)이다: {len(rows)}줄")
        given = [r.shelf_id for r in rows if r.shelf_id is not None]
        if any(s not in shelves for s in given) or len(set(given)) != len(given):
            raise StageError(f"트레이 배정의 선반 ID는 {shelves} 가운데 서로 다른 값이다: {given}")
        free = [s for s in shelves if s not in given]
        filled = []
        for r in rows:
            filled.append(r if r.shelf_id is not None else r.model_copy(update={"shelf_id": free.pop(0)}))
        filled.sort(key=lambda r: shelves.index(r.shelf_id))
        regm = {r.treatment_id: r for r in reg}
        inp, base, space = ctx["inp"], ctx["base"], ctx["space"]
        duration = self._d_base()[0]
        plan = []
        for i, row in enumerate(filled):
            what = f"트레이 {row.shelf_id}({row.source}{':' + row.ref if row.ref else ''})"
            mod: list[str] = []
            src, tid = None, None
            if row.source == "RANK":
                c = ctx["candidates"].get(row.ref)
                if c is None or c.filtered_reason or c.p_meet is None:
                    raise StageError(f"{what}: 순위표에 없는 후보이거나 필터에 걸린 후보다")
                sps, role, src = dict(c.setpoints), "COMBO", "D_CANDIDATE"
            elif row.source == "AGENT2":
                tray = ctx["agent2_trays"].get(row.ref)
                if tray is None and row.ref in ctx["agent2_pairs"]:
                    # 쌍 ID는 두 줄 모두 같은 쌍 ID일 때만 받는다(정렬된 선반 순서로 T1·T2). 한 줄이면 트레이를 정할 수 없다
                    if sum(1 for r in filled if r.source == "AGENT2" and r.ref == row.ref) != 2:
                        raise StageError(f"{what}: 쌍 ID {row.ref}는 두 줄 모두 같은 쌍 ID일 때만 쓴다. 한 줄에만 에이전트2 "
                                         f"트레이를 쓰려면 트레이 ID({row.ref}-T1 또는 {row.ref}-T2)를 쓴다")
                    tray = {**ctx["agent2_pairs"][row.ref]["trays"][i], "pair_id": row.ref}
                if tray is None:
                    raise StageError(f"{what}: 검증을 통과한 에이전트2 쌍 트레이가 아니다")
                sps = dict(tray["setpoints"])
                # 에이전트2 트레이의 역할은 설정값으로 정한다: 대조 설정이면 대조, 현 최적이나 확정 대상(다시 기를 처리)과
                # 같은 설정이면 예측을 미리 등록하고 다시 기르는 REGROW, 그 밖은 새 조합(COMBO)
                tid = self._combo_agent2_same(sps, ctx, regm, option, target)
                if tid == CONTROL_ID:
                    role = "CONTROL"
                elif tid is not None:
                    role = "REGROW"
                else:
                    role, src, mod = "COMBO", "D_MODIFIED", [tray["pair_id"]]
            elif row.source == "REGROW":
                sps, role, tid = None, "REGROW", row.ref or target
            elif row.source == "INCUMBENT":
                inc = ctx["incumbent"]
                if inc is None or inc == CONTROL_ID:
                    raise StageError(f"{what}: 현 최적이 대조군이라 INCUMBENT 트레이를 쓸 수 없다(CTL을 쓴다)")
                if row.ref is not None and row.ref != inc:
                    raise StageError(f"{what}: 지금 현 최적은 {inc}다")
                sps, role, tid = dict(regm[inc].setpoints), "INCUMBENT", inc
            else:
                sps, role, tid = dict(regm[CONTROL_ID].setpoints), "CONTROL", CONTROL_ID
            if role == "REGROW":
                t = tid
                if t is None or t == CONTROL_ID or t not in ctx["measured"] or t not in regm:
                    raise StageError(f"{what}: 다시 기를 처리는 이미 잰 비대조군 처리여야 한다: {t}")
                if t not in ctx["on_of"]:
                    raise StageError(f"{what}: {t}는 요인 표의 두 수준 조합으로 표현할 수 없어 다시 기르지 않는다")
                sps = dict(regm[t].setpoints)
            if role == "COMBO":
                hits = ctx["hard"](sps) if ctx["hard"] is not None else ["NO_FACTOR"]
                if hits:
                    raise StageError(f"{what}: 하드 필터 {hits}에 걸린다")
                on = cb.factors_on(sps, ctx["factors"], base)
                if on is None:
                    raise StageError(f"{what}: 요인 표의 두 수준 조합이 아니다")
                if frozenset(on) in ctx["measured_on"]:
                    raise StageError(f"{what}: 이미 잰 조합이다(다시 기르려면 REGROW)")
            else:
                self._combo_check_point(sps, space, inp, base, ctx["tank"], what)
            plan.append((row, role, sps, src, mod, tid))
        if all(p[1] == "CONTROL" for p in plan):
            raise StageError("두 트레이가 모두 대조면 판정할 처리가 없다")
        if option == "CONFIRM_ROUND" and not any(p[1] == "REGROW" and p[5] == target for p in plan):
            raise StageError(f"CONFIRM_ROUND({target})에는 그 처리를 다시 기르는 REGROW 트레이가 있어야 한다")
        room = self._combo_room_ok(plan[0][2], plan[1][2])
        if room:
            raise StageError(room)
        arms_by_tid: dict[str, RoundArm] = {}
        counts: dict[str, int] = {}
        out = []
        for row, role, sps, src, mod, tid in plan:
            if role == "COMBO":
                try:
                    rec, reg = sp.register(reg, sps, round_no=k, source=src, modified_by=mod, steps=inp.factor_steps,
                                           duration_days=duration, protocol_hash=ctx["phash"], d_keys=ctx["d_keys"])
                except ValueError as e:
                    raise StageError(f"새 조합을 처리 등록부에 넣을 수 없다: {e}") from None
                if rec.treatment_id in ctx["measured"]:
                    raise StageError(f"트레이 {row.shelf_id}: 이미 잰 처리 {rec.treatment_id}와 같은 설정이다(REGROW를 쓴다)")
            else:
                rec = {r.treatment_id: r for r in reg}[tid]
            arm = arms_by_tid.get(rec.treatment_id)
            if arm is not None and arm.role != role:
                raise StageError(f"같은 처리 {rec.treatment_id}에 역할이 둘이다({arm.role}, {role})")
            if arm is None:
                counts[role] = counts.get(role, 0) + 1
                name = ROLE_NAMES[role] + ("" if counts[role] == 1 else str(counts[role]))
                arm = RoundArm(arm_id=f"R{k}-{name}", role=role, treatment_id=rec.treatment_id, setpoints=rec.setpoints,
                               source=src, modified_by=mod)
                arms_by_tid[rec.treatment_id] = arm
            out.append(arm)
        return out, filled, reg

    # ------------------------------------------------------------ 13. NEXT_ROUND(토의 회차)
    def _combo_next_round(self, inp, revise: bool) -> Path:
        """새 경로 NEXT_ROUND v(k) 검수지(명세 6장 1·2번). revise면 토의 입력 파일을 읽어 다시 계산한다."""
        k = self._current_round()
        nr = self.approved("NEXT_ROUND", k)
        if nr is not None and nr.meta_option in sr.TERMINAL_OPTIONS:
            raise StageError(f"NEXT_ROUND v{k}가 {nr.meta_option}으로 승인되어 D가 끝났다(handoff·stop-report)")
        if self._started_runs_d(k):
            raise StageError(f"{k}차수 작기를 시작한 뒤에는 NEXT_ROUND v{k}를 다시 만들 수 없다")
        self._guard_later(k, f"NEXT_ROUND v{k}")
        new_input, trace = False, []
        if k == 2 and inp is not None:
            try:
                inp = StageDInput.model_validate(_dump(inp))
            except ValueError as e:
                raise StageError(f"D 입력을 확인한다: {e}") from None
            new_input = True
            if inp.intensity_reference == "REFERENCE_SAMPLE":
                raise StageError("G0-6: 새 경로는 강도 기준점으로 합친 기준 자료(POOLED_REFERENCE)를 쓴다. 기준 시료"
                                 "(REFERENCE_SAMPLE) 총함량 입력은 아직 없다")
            if inp.intensity_reference == "SAME_ROUND_CONTROL":
                inp = inp.model_copy(update={"intensity_reference": "POOLED_REFERENCE"})
                trace.append("G0-6: 새 경로라 강도 기준점을 합친 기준 자료(POOLED_REFERENCE)로 바꿨다(같은 차수 대조군이 "
                             "없을 수 있다)")
        elif k == 2 and not self._p(D_INPUT).exists():
            raise StageError("NEXT_ROUND v2에는 D 입력(d_input)이 필요하다")
        elif k > 2 and inp is not None:
            raise StageError("D 입력은 NEXT_ROUND v2에서만 넣는다")
        else:
            inp = self.d_input()
        if inp.intensity_reference != "POOLED_REFERENCE":
            raise StageError("G0-6: 새 경로 D 입력의 강도 기준점은 POOLED_REFERENCE여야 한다")
        # 토의 회차 입력
        revs = self._combo_revisions(k)
        if revise:
            try:
                raw = self._read(_disc(k, "input.json"))
            except json.JSONDecodeError as e:
                raise StageError(f"토의 입력 {_disc(k, 'input.json')}의 JSON 형식 오류: {e}") from None
            if raw is None:
                raise StageError(f"토의 입력 {_disc(k, 'input.json')}이 없다. notes·include_factors·fix_factors·"
                                 "add_interaction을 쓰고 다시 실행한다")
            try:
                disc = DiscussionInput.model_validate(raw)
            except ValidationError as e:
                raise StageError(f"토의 입력을 확인한다: {e}") from None
        elif revs:
            disc = DiscussionInput.model_validate(self._read(_disc(k, revs[-1][1]))["input"])
        else:
            disc = DiscussionInput()
        revision = (revs[-1][0] + 1) if revs else 1
        form = self.form
        # G0-1: 앞 승인 사슬
        t3 = self._require("TARGET", 3)
        if t3.cultivar_decision != "CONFIRM":
            raise StageError("G0-1: 0차수 결정이 CONFIRM이 아니다")
        self._require("DESIGN", 2)
        self._require("INTERPRETATION", 1)
        self._require("EVIDENCE_TABLE", 2)
        c_design = self.design
        c_report = Round1Report.model_validate(self._read("round1_report.json"))
        shelves = self._combo_shelves()
        # G0-2·G-k: 작기 잠금, 열린 이상 사건, 원장(정지 규칙 0: 검수지를 만들지 않는다)
        prev_runs = self._rounds_runs(k)
        blocked = []
        for n in prev_runs:
            if self.run_scope(n)._cult().get("pending"):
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
        # 트레이 한 개의 GC-MS 시료가 판정 최소보다 적으면 모든 작기별 판정이 HELD라 확정할 수 없다(늦은 발견 방지)
        n_g, min_g = protocol.gcms_plants_per_shelf, inp.min_gcms_samples
        if n_g < min_g and k == 2:
            raise StageError(f"트레이당 GC-MS 시료 {n_g}개가 판정 최소 min_gcms_samples {min_g}개(예시)보다 적어 모든 "
                             "작기별 판정이 HELD가 된다. 0차수 측정 절차서의 gcms_plants_per_shelf를 늘리거나 D 입력의 "
                             "min_gcms_samples를 사유와 함께 낮춘다")
        if n_g <= min_g:
            trace.append(f"트레이당 GC-MS 시료 {n_g}개, 판정 최소 {min_g}개(예시): "
                         + ("시료가 하나라도 빠지면 그 트레이 판정은 HELD다" if n_g == min_g else "모든 판정이 HELD다"))
        base = self._base_setpoints()
        d_keys = sorted({c.setpoint_key for c in c_design.conditions})
        reg = self._registry()
        try:
            _, reg = sp.register(reg, base, round_no=1, source="CONTROL", steps=inp.factor_steps,
                                 duration_days=duration, protocol_hash=phash, d_keys=d_keys)
            for c in c_design.conditions:
                _, reg = sp.register(reg, {**base, c.setpoint_key: float(c.treatment_value)}, round_no=1,
                                     source="C_CONDITION", c_condition_id=c.condition_id, steps=inp.factor_steps,
                                     duration_days=duration, protocol_hash=phash, d_keys=d_keys)
        except ValueError as e:
            raise StageError(f"처리 등록부를 만들 수 없다: {e}") from None
        if new_input:
            self._write(D_INPUT, inp)
        self._write(TREATMENTS, reg)          # 대조군·C 조건 등록(멱등). 잠금 사본의 처리 대응에 쓴다
        regm = {r.treatment_id: r for r in reg}
        cond_tid = {r.c_condition_id: r.treatment_id for r in reg if r.c_condition_id}

        # G0-4: 측정 절차서 해시·재배 일수·선반별 탱크가 C와 D에서 같은가(같지 않으면 C 판정을 충족 횟수로 세지 않는다)
        c_plan = self.run_plan(c_design.runs[0].run_no)
        g04 = (content_hash(_dump(c_plan.protocol)) == phash and c_plan.duration_days == duration
               and c_plan.layout.tank_per_shelf == tank)
        m_req = form.acceptance.rounds_meeting_required
        rooms_split = self._combo_rooms_split()

        # 요인 표와 탐색 공간(토의 입력의 요인 더하기 반영)
        inc_f, inter = self._combo_cumulative_inputs(k, disc)
        try:
            factors, excluded = cb.eligible_combo_factors(c_report, c_design, form, inp, include_factors=inc_f,
                                                          rooms_split=rooms_split, registry=reg)
            space = (cb.combo_search_space(c_design, factors, form, inp, base, round_no=k, excluded=excluded)
                     if factors else None)
        except ValueError as e:
            raise StageError(f"요인 표를 만들 수 없다: {e}") from None
        if not factors:
            trace.append(f"조합 요인이 없다(NO_CONFIRMED_FACTOR): {excluded}")
        codes = [f.factor_code for f in factors]
        bad_fix = sorted({x.factor_code for x in disc.fix_factors} - set(codes))
        if bad_fix:
            raise StageError(f"토의 입력 fix_factors의 요인 {bad_fix}가 요인 표 {codes}에 없다")

        # 합친 기준 자료·M_A
        fit = self._combo_fit(k, factors, inter)
        trays, planned, gf = fit["trays"], fit["planned"], fit["group_of"]
        reference = fit["reference"]
        measured = sorted({t.treatment_id for t in trays} - {CONTROL_ID})
        lock_ids = {n: self._lock_id(n) for n in prev_runs}

        # 작기별 판정 이력(확정 자격의 근거)과 C 작기 판정(k = 2)
        c_per_run = {}
        if k == 2:
            history = []
            for run in c_design.runs:
                try:
                    res = cb.judge_run(trays, run.run_no, form, inp, group_of=gf, planned=planned)
                except (cb.ComboError, ValueError) as e:
                    raise StageError(f"C 작기 {run.run_no}를 M_P로 판정할 수 없다: {e}") from None
                for g, r in sorted(res["results"].items()):
                    if g == cb.REFERENCE:
                        continue
                    history.append(AcceptanceEntry(
                        treatment_id=g, setting_key=regm[g].setting_key, round_no=1, role="C_CONDITION",
                        status=r.acceptance, comparison=None, preregistered=False, counts_toward_meeting=g04,
                        lock_review_ids=[lock_ids[run.run_no]]))
                    c_per_run[g] = {"run_no": run.run_no, **_result_view(r)}
        else:
            history = self._history(k, reg)
        # 누적 판정(정보용, 선택 효과 때문에 확정 자격에 쓰지 않는다)
        try:
            cum = cb.judge_groups(trays, form, inp, group_of=gf, planned=planned, seed_key=k)
        except (cb.ComboError, ValueError) as e:
            raise StageError(f"누적 판정을 계산할 수 없다: {e}") from None
        cumulative = {"measured": measured,
                      "results": {g: _result_view(r) for g, r in sorted(cum["results"].items())},
                      "reference_hold": cum["reference_hold"], "c_per_run": c_per_run,
                      "note": "누적 판정은 모든 작기를 합친 정보용 값이다. 확정 자격은 작기별 판정으로만 센다"}
        pooled_D = {g: r.desirability for g, r in cum["results"].items() if g != cb.REFERENCE}

        # 현 최적
        if k == 2:
            qualified = [f.treatment_id for f in factors if f.treatment_id]
            desir = {t: v.get("desirability") for t, v in c_per_run.items()}
            inc, inc_status, inc_trace = sr.initial_incumbent(
                history, qualified, desir, condition_of={v: c for c, v in cond_tid.items()}, m_req=m_req)
        else:
            prev = self._proposal(k - 1)
            rep = self._report_d(k - 1)
            prev_inc = prev.incumbent.get("treatment_id")
            # 현 최적은 보통 이번 작기에 없다. 등급 비교에는 동결된 작기별 판정 이력의 최신 판정을 쓴다
            inc_grade = (_latest_status(history, prev_inc)
                         if prev_inc is not None and prev_inc != CONTROL_ID else None)
            try:
                inc, inc_status, inc_trace = sr.next_incumbent(
                    prev_inc, prev.incumbent.get("status"),
                    {a.treatment_id: a.acceptance for a in rep.arms}, rep.comparison, pooled_D, history=history,
                    m_req=m_req, in_space=set(fit["on_of"]) | {CONTROL_ID}, incumbent_grade=inc_grade)
            except ValueError as e:
                raise StageError(f"현 최적을 갱신할 수 없다: {e}") from None
        trace += inc_trace
        inc_on = frozenset() if inc is None else fit["on_of"].get(inc)
        if inc_on is None:
            trace.append(f"현 최적 {inc}를 두 수준 조합으로 표현할 수 없어 기준 자료 대비로 채점한다")
            inc_on = frozenset()

        # 조합 열거·채점·순위표
        targets = self._targets()
        lod = sorted(acc.lod_bound(self._detect_share(prev_runs), inp.lod_bound_share))
        d_floor = acc.d_floor(targets, set(lod), self._lod_sub())
        dmax = form.acceptance.aroma_distance_max
        scored, info, rank = [], {}, {"confirm": [], "info": []}
        ma = fit["ma"]
        model_problem = None
        if space is not None and ma is not None:
            meas_pts = self._measured_points(trays, regm, space)
            hard = cb.combo_hard_filter(space, form, inp, base, meas_pts, tank_per_shelf=tank, rooms_split=rooms_split)
            measured_on = [frozenset()] + [frozenset(v) for v in fit["on_of"].values()]
            try:
                cands, info = cb.enumerate_combos(factors, base, inp, measured=measured_on,
                                                  fix_factors=disc.fix_factors, hard_filter=hard)
            except cb.ComboError as e:
                raise StageError(f"{e}. d/round{k}/discussion/input.json에 fix_factors를 쓰고 `next-round --revise`를 "
                                 "실행한다") from None
            try:
                scored = cb.score_combos(ma, cands, inc_on, form, inp, lod_bound=lod, seed_key=k)
                rank = cb.rank_tables(scored)
            except cb.ComboError as e:
                model_problem = str(e)
                scored = cands
                trace.append(f"예측 모형 M_A로 채점하지 못했다(후보 없음으로 본다): {e}")
        # 가법 대비(측정한 다요인 조합, 누적 M_P)
        additivity = []
        ftid = {f.factor_code: f.treatment_id for f in factors}
        for tid, on in sorted(fit["on_of"].items()):
            groups = [ftid.get(c) for c in on]
            if len(on) < 2 or any(g is None for g in groups):
                continue
            try:
                a = cb.additivity_contrast(cum["model"], tid, groups, outcomes=self._outcomes(),
                                           level=inp.acceptance_ci)
            except cb.ComboError as e:
                additivity.append({"treatment_id": tid, "factors_on": sorted(on), "skipped": str(e)})
                continue
            additivity.append({"treatment_id": tid, "factors_on": sorted(on), **a})

        # 정지 평가
        runs_started = sum(len(self._started_runs_d(j)) for j in range(2, k + 1))
        safety_changed = self._safety_rules_vs_template(inp)
        gates = {"blocked": [], "d_floor": d_floor, "aroma_distance_max": dmax, "no_factor": not factors,
                 "g0_4": g04, "lod_bound": lod, "G0-1": True, "G0-2": True,
                 "G0-3": {"shelves": len(shelves), "factors": len(factors)}, "G0-6": inp.intensity_reference,
                 "rooms_split": rooms_split, "room_keys": sorted(sp.room_keys(form)),
                 "safety_rule_ids": [r.rule_id for r in inp.safety_rules], "safety_rules_changed": safety_changed,
                 "model_problem": model_problem, "is_example": True}
        # E 단계가 받을 수 없는 처리는 확정·재실험 후보에서 뺀다(확정한 뒤 E 설계에서 막히지 않게)
        not_fin: dict[str, str] = {}
        check = self._combo_filter_nodup(space, inp, base, tank) if space is not None else None
        for t in sorted({e.treatment_id for e in history} - {CONTROL_ID}):
            if t not in regm:
                not_fin[t] = "처리 등록부에 없다"
            elif t not in fit["on_of"]:
                not_fin[t] = "요인 표의 두 수준 조합으로 표현할 수 없다(E 설계·예측 불가)"
            elif check is None:
                not_fin[t] = "탐색 공간이 없다(요인 0개)"
            else:
                details: list[str] = []
                hits = check(regm[t].setpoints, details)
                if hits:
                    not_fin[t] = f"하드 필터 {hits}에 걸린다: {details}"
        try:
            ev = cb.combo_stop_evaluate(history, inp.combo, m_req, inp.stop, scored, runs_started=runs_started,
                                        incumbent_id=inc, gates=gates, not_finalizable=not_fin)
        except (ValueError, AssertionError) as e:
            raise StageError(f"정지 규칙을 평가할 수 없다: {e}") from None
        budget = self._combo_budget(inp, runs_started)
        if budget["problems"]:
            allowed = [o for o in ev.allowed_options if o not in sr.CONTINUE_OPTIONS]
            upd = {"allowed_options": allowed,
                   "trace": ev.trace + [f"작기를 열 수 없다: {budget['problems']}"]}
            if ev.recommendation in sr.CONTINUE_OPTIONS:
                upd.update(recommendation="STOP", reason_code="BUDGET", target_treatment=None)
            ev = ev.model_copy(update=upd)
        if not inp.safety_rules or safety_changed:
            ev = ev.model_copy(update={"requires_ack": ev.requires_ack + [sr.SAFETY_RULES_MISSING]})

        # 에이전트3 지난 의견(k = 2: C 판정 기록, k ≥ 3: 직전 차수 판정 기록)
        if k == 2:
            j = self._read("round1_judgments.json") or {}
            feedback = [{"treatment_id": cond_tid.get(r.get("condition_id")), "condition_id": r.get("condition_id"),
                         "feedback_to_agent2": r.get("feedback_to_agent2"), "statement": r.get("statement")}
                        for r in j.get("records", [])]
            fb = {"source": "round1_judgments.json", "records": feedback}
            past = []
        else:
            j = self._read(_rp(k - 1, "judgments")) or {}
            fb = {"source": _rp(k - 1, "judgments"),
                  "records": [{"treatment_id": r.get("treatment_id"), "arm_id": r.get("arm_id"),
                               "feedback_to_agent2": r.get("feedback_to_agent2"), "statement": r.get("statement")}
                              for r in j.get("records", [])]}
            past = self._report_d(k - 1).expectation_scoring
        scores = []
        for jj in range(2, k):
            scores += self._report_d(jj).ledger_scoring
        ledger_summary = {"n": len(scores), "grades": {g: sum(1 for s in scores if s.get("grade") == g)
                                                       for g in ("HIT", "MISS", "SURPRISE", "UNOBSERVABLE")},
                          "calibration": calibration(scores) if scores else None}

        treatments = [r for r in reg if r.first_round <= k]
        discussion = {"revision": revision, "revise": bool(revise), "input": _dump(disc),
                      "input_hash": content_hash(_dump(disc)),
                      "cumulative": {"include_factors": _dump(inc_f), "add_interaction": _dump(inter)},
                      "notes_note": "연구원 메모는 지시가 아니라 참고 데이터로 에이전트2에게 넘긴다"}
        prop = ComboRoundProposal(
            proposal_id=f"NXT-R{k}-001", round_no=k, d_input_hash=content_hash(inp), discussion=discussion,
            factors=factors, excluded_factors=excluded, search_space=space, reference=reference,
            treatments_hash=content_hash(_dump(treatments)), acceptance_history=history, cumulative=cumulative,
            incumbent={"treatment_id": inc, "status": inc_status, "trace": inc_trace,
                       "factors_on": sorted(inc_on)},
            stop_eval=ev, gates=gates, budget=budget, enumeration=info, candidates=scored,
            ranking={"confirm": [c.candidate_id for c in rank["confirm"]],
                     "info": [c.candidate_id for c in rank["info"]]},
            additive=fit["additive"], additivity=additivity, ledger_summary=ledger_summary, agent3_feedback=fb,
            trace=trace + [f"G0-4 {'통과' if g04 else '실패(C 판정을 충족 횟수로 세지 않음)'}",
                           f"G0-5 d_floor {d_floor}(LOD_BOUND {lod}) 대 상한 {dmax}",
                           f"합친 기준 자료 트레이 {len(reference.entries)}개(해시 {reference.hash})",
                           f"요인 {len(factors)}개, 조합 후보 {len(scored)}개(필터 "
                           f"{sum(1 for c in scored if c.filtered_reason)}개), 토의 회차 {revision}"])

        # 에이전트2 쌍 초안(작기를 여는 선택이 허용될 때)
        ctx = self._combo_ctx(k, prop, reg)
        pairs, exps, reply, a2check = [], [], None, {"status": "NOT_CALLED",
                                                     "reason": "CONTINUE·CONFIRM_ROUND가 허용 옵션에 없거나 후보가 없다"}
        regrow_target = ev.target_treatment if ev.recommendation == "CONFIRM_ROUND" else None
        if set(ev.allowed_options) & set(sr.CONTINUE_OPTIONS) and rank["confirm"]:
            ev_by, allowed_ids = self._combo_evidence(factors, k)
            # 현 최적·확정 대상과 같은 조합은 이미 잰 조합이어도 받는다(트레이 배정에서 REGROW로 해석한다)
            regrow_ons = {frozenset(ctx["on_of"][t]) for t in (regrow_target, inc)
                          if t is not None and t != CONTROL_ID and ctx["on_of"].get(t)}
            hard_nodup = self._combo_filter_nodup(space, inp, base, tank)

            def resolve(on):
                s = frozenset(on)
                if s in regrow_ons:
                    sps = cb.combo_setpoints(on, factors, base)
                    hits = hard_nodup(sps)
                    return (None, hits[0]) if hits else (sps, None)
                if s in ctx["measured_on"]:
                    return None, "ALREADY_MEASURED"
                sps = cb.combo_setpoints(on, factors, base)
                hits = ctx["hard"](sps)
                return (None, hits[0]) if hits else (sps, None)

            prev_draft = None
            if revs:
                last = self._read(_disc(k, revs[-1][1])) or {}
                prev_draft = {"pairs": last.get("agent2_pairs"), "note_reply": last.get("agent2_note_reply")}
            context = {
                "task": f"{k}차수(작기 하나, 트레이 두 개)에 기를 조합 쌍 초안과 연구원 메모 답변(수치는 숫자 필드로만)",
                "factors": {f.factor_code: {"setpoint_key": f.setpoint_key, "unit": f.unit,
                                            "control_value": f.control_value, "tested_value": f.tested_value,
                                            "origin": f.origin, "room_level": f.room_level,
                                            "evidence_ids": ev_by.get(f.factor_code, [])} for f in factors},
                "ranking_confirm": [_cand_view(c) for c in rank["confirm"][:AGENT2_RANK_ROWS]],
                "ranking_info": [_cand_view(c) for c in rank["info"][:AGENT2_RANK_ROWS]],
                "acceptance_history": [{"treatment_id": e.treatment_id, "round_no": e.round_no, "role": e.role,
                                        "status": e.status, "comparison": e.comparison} for e in history],
                "reference": {"trays": len(reference.entries), "hash": reference.hash},
                "additivity_departs": [{"treatment_id": a["treatment_id"], "outcomes": a.get("departs", [])}
                                       for a in additivity if a.get("departs")],
                "ledger_summary": ledger_summary,
                "stop": {"recommendation": ev.recommendation, "reason_code": ev.reason_code,
                         "target": ev.target_treatment, "allowed_options": ev.allowed_options},
                "incumbent": {"treatment_id": inc, "factors_on": sorted(inc_on)},
                "regrow_target": regrow_target,
                "regrow_target_factors_on": sorted(ctx["on_of"].get(regrow_target) or []) if regrow_target else None,
                "rooms_split": rooms_split, "room_keys": sorted(sp.room_keys(form)),
                "researcher_notes": disc.notes, "agent3_feedback": fb, "previous_draft": prev_draft,
                # 연구원 메모 누적(2026-12-17): 이번 차수 앞 회차 전부 + 지난 차수 회차·승인 결정
                "discussion_history": self._combo_discussion_log(k, k, decided=False)[0]["revisions"],
                "previous_rounds_discussion": self._combo_discussion_log(2, k - 1),
                "past_expectation_scoring": past}
            cmap = {c.candidate_id: {"factors_on": list(c.factors_on), "filtered": c.filtered_reason} for c in scored}
            pairs, exps, reply, a2check, prov = slots.agent2_combo(
                context, cmap, codes, resolve, self._combo_room_ok, allowed_ids, self._outcomes(), self.client, k,
                revision, max_pairs=inp.max_modifications)
            if prov:
                self._log_prov([prov])
        prop = prop.model_copy(update={"agent2_pairs": pairs, "agent2_note_reply": reply, "agent2_check": a2check,
                                       "expected": exps})

        # Python 기본 쌍(메타 옵션별)을 만들고 새 처리는 지금 등록한다(DESIGN 단계에서 등록하지 않는다)
        ctx = self._combo_ctx(k, prop, reg)
        defaults: dict[str, list[TrayAssignment]] = {}
        if "CONTINUE" in ev.allowed_options:
            tr = cb.default_pair(rank["confirm"], inp.combo, shelves, incumbent_id=inc,
                                 pair_ok=lambda a, b: self._combo_room_ok(a.setpoints, b.setpoints) is None)
            if tr:
                defaults["CONTINUE"] = tr
        if "CONFIRM_ROUND" in ev.allowed_options:
            for t, s in sorted(ev.settings.items()):
                if s.get("can_confirm") and t in ctx["on_of"]:
                    compat = [c for c in rank["confirm"] if self._combo_room_ok(regm[t].setpoints, c.setpoints) is None]
                    defaults[f"CONFIRM_ROUND:{t}"] = cb.default_pair(compat, inp.combo, shelves, regrow_target=t,
                                                                     incumbent_id=inc)
        pair_arms: dict[str, list[RoundArm]] = {}
        for key, tr in list(defaults.items()):
            option, _, target = key.partition(":")
            try:
                arms, filled, reg = self._combo_resolve(k, tr, ctx, reg, option, target or None)
            except StageError as e:
                prop.trace.append(f"기본 쌍 {key}를 만들 수 없다: {e}")
                defaults.pop(key)
                continue
            defaults[key] = filled
            pair_arms[key] = arms
        treatments = [r for r in reg if r.first_round <= k]
        prop = ComboRoundProposal.model_validate({**prop.model_dump(), "default_pairs": _dump(defaults),
                                                  "pair_arms": _dump(pair_arms),
                                                  "treatments_hash": content_hash(_dump(treatments))})
        self._write(TREATMENTS, reg)
        self._write(_rp(k, "next_round"), prop)
        record = {**discussion, "agent2_pairs": pairs, "agent2_note_reply": reply, "agent2_check": a2check,
                  "expected": _dump(exps), "next_round_hash": content_hash(prop)}
        self._write(_disc(k, f"r{revision:02d}.json"), record)
        for stale in ("surrogate", "retro"):          # 옛 경로 산출물이 남아 있으면 지운다(새 경로는 쓰지 않는다)
            if self._p(_rp(k, stale)).exists():
                self._p(_rp(k, stale)).unlink()
        self.audit.append("D_NEXT_ROUND_PROPOSED", "DETERMINISTIC", round_no=k, hash=content_hash(prop),
                          recommendation=ev.recommendation, reason_code=ev.reason_code, path="PAIRED_COMBO",
                          revision=revision)
        cand = {c.candidate_id: c for c in scored}
        summary = {
            "path": "PAIRED_COMBO", "proposal": _dump(prop), "requires_ack": ev.requires_ack,
            "recommended_target": ev.target_treatment, "reason_code": ev.reason_code,
            "ranking_confirm_top": [_cand_view(cand[i]) for i in prop.ranking.get("confirm", [])[:AGENT2_RANK_ROWS]],
            "ranking_info_top": [_cand_view(cand[i]) for i in prop.ranking.get("info", [])[:AGENT2_RANK_ROWS]],
            "default_pairs": _dump(defaults), "agent2_pairs": pairs, "agent2_note_reply": reply,
            "discussion": {"revision": revision, "input_file": _disc(k, "input.json"),
                           "revisions": [f"r{n:02d}" for n, _ in self._combo_revisions(k)]},
            "note": COMBO_NOTE}
        if "ADJUST_TARGET" in ev.allowed_options:
            summary["adjust_target_note"] = ("ADJUST_TARGET을 승인하면 D는 멈춘다. 목적 양식을 바꾸는 일은 A 단계 절차"
                                             "(REQUIREMENTS 재승인)이고, 목적 양식이 바뀌면 A·B·C·D 승인 사슬이 모두 무효가 된다")
        return self._sheet("NEXT_ROUND", k, None, summary,
                           edits_template={EDIT_KEY: [{"shelf_id": s, "source": "RANK | AGENT2 | REGROW | CTL | INCUMBENT",
                                                       "ref": None, "reason": ""} for s in shelves]},
                           extra_fields={"meta_option": None, "meta_target": None, "flag_acks": [],
                                         "recommendation": ev.recommendation, "recommended_target": ev.target_treatment,
                                         "allowed_options": ev.allowed_options, "requires_ack": ev.requires_ack})

    # ------------------------------------------------------------ 13. NEXT_ROUND 검수 검사·트레이 배정 반영
    def _combo_check_next_round(self, version: int, sheet: dict, edits: dict, decision) -> None:
        """새 경로 NEXT_ROUND 검수지 검사(명세 6장 3번). 수정 항목은 tray_assignment뿐이고 CONTINUE·CONFIRM_ROUND에서만
        받는다. 배정은 등록부를 바꾸지 않고 미리 해석해 본다(실패하면 승인 기록 전에 거부)."""
        self._pending_option = None
        self._pending_target = None
        if set(edits) - {EDIT_KEY}:
            raise StageError(f"새 경로 NEXT_ROUND에서 고칠 수 있는 항목은 {EDIT_KEY}뿐이다")
        rows = edits.get(EDIT_KEY) or []
        if not isinstance(rows, list):
            raise StageError("수정 항목은 목록으로 쓴다")
        for row in rows:
            why = row.get("reason") if isinstance(row, dict) else None
            if not isinstance(why, str) or not why.strip():
                raise StageError("트레이 배정마다 사유(reason)가 필요하다")
        if decision == "REJECTED":
            return
        opt = sheet.get("meta_option")
        if opt is None:
            raise StageError("meta_option(다음 행동)이 필요하다")
        if rows and opt not in sr.CONTINUE_OPTIONS:
            raise StageError("트레이 배정(tray_assignment)은 meta_option이 CONTINUE·CONFIRM_ROUND일 때만 받는다")
        prop = self._proposal(version)
        target = sheet.get("meta_target")
        try:
            choice = _combo_check_choice(prop.stop_eval, opt, target, sheet.get("reason"),
                                         sheet.get("flag_acks") or [])
        except ValueError as e:
            raise StageError(str(e)) from None
        problem = self._combo_deadline_problem(version, opt)
        if problem:
            raise StageError(problem)
        if opt in sr.CONTINUE_OPTIONS:
            if rows:
                reg = self._registry()
                self._combo_resolve(version, rows, self._combo_ctx(version, prop, reg), reg, opt, target)
            else:
                key = "CONTINUE" if opt == "CONTINUE" else f"CONFIRM_ROUND:{target}"
                if key not in prop.pair_arms:
                    raise StageError(f"{key}의 Python 기본 쌍이 없다(남은 후보가 없거나 방 규칙에 걸린다). "
                                     f"edits.{EDIT_KEY}로 트레이 두 개를 정한다")
        self._pending_choice = choice
        self._pending_acks = list(sheet.get("flag_acks") or [])
        self._pending_option = opt
        self._pending_target = target

    def _combo_apply_tray_assignment(self, k: int, edits: dict, reviewer: str) -> str:
        """승인 반영 중 트레이 배정(명세 6장 3번): 새 처리 등록·하드 필터·방 규칙·재해시. next_round.json의
        approved_assignment·approved_arms를 쓴다. 실패하면 쓰기 전에 StageError."""
        rows = edits.get(EDIT_KEY) or []
        if not rows:
            raise StageError("반영할 트레이 배정이 없다")
        option = getattr(self, "_pending_option", None)
        target = getattr(self, "_pending_target", None)
        prop = self._proposal(k)
        reg = self._registry()
        arms, filled, reg = self._combo_resolve(k, rows, self._combo_ctx(k, prop, reg), reg, option, target)
        treatments = [r for r in reg if r.first_round <= k]
        text = ", ".join(f"{a.arm_id}({a.treatment_id})" for a in arms)
        new_prop = ComboRoundProposal.model_validate({
            **prop.model_dump(), "approved_assignment": _dump(filled), "approved_arms": _dump(arms),
            "treatments_hash": content_hash(_dump(treatments)),
            "trace": prop.trace + [f"트레이 배정 반영({reviewer}, {option}): {text}"] + (
                ["INCUMBENT 트레이는 비교용이라 확정 자격(충족 작기)에 세지 않는다. 세려면 예측을 미리 등록한 REGROW로 둔다"]
                if any(a.role == "INCUMBENT" for a in arms) else [])})
        self._write(TREATMENTS, reg)
        self._write(_rp(k, "next_round"), new_prop)
        return self._current_artifact_hash("NEXT_ROUND", k)

    def _combo_recheck_choice(self, k: int, nr) -> dict:
        try:
            return _combo_check_choice(self._proposal(k).stop_eval, nr.meta_option, nr.meta_target, nr.reason,
                                       nr.flag_acks or [])
        except ValueError as e:
            raise StageError(f"NEXT_ROUND v{k} 승인 기록의 선택({nr.meta_option}, {nr.meta_target})이 정지 평가와 "
                             f"맞지 않는다: {e}") from None

    def _combo_next_round_artifact(self, k: int) -> dict:
        """새 경로 NEXT_ROUND v(k) 검수 대상: 옛 경로 항목(대리 모델·소급 판정 제외) + 0차수 잠금 + 토의 회차(마지막 회차
        기록과 회차 목록 해시). 회차를 더하면(`--revise`) 승인은 STALE이 된다."""
        prev = self._require("INTERPRETATION", 1 if k == 2 else k - 1)
        if k >= 3:
            nr_prev = self._require("NEXT_ROUND", k - 1)
            if nr_prev.meta_option not in sr.CONTINUE_OPTIONS:
                raise StageError(f"NEXT_ROUND v{k - 1}가 {nr_prev.meta_option}이라 다음 차수가 없다")
        e2 = self._require("EVIDENCE_TABLE", 2)
        t3 = self._require("TARGET", 3)
        nxt = self._read(_rp(k, "next_round"))
        if nxt is None:
            raise StageError(f"{k}차수 다음 행동 제안이 없다")
        d_in = self._read(D_INPUT)
        if d_in is None or nxt.get("d_input_hash") != content_hash(StageDInput.model_validate(d_in)):
            raise StageError("D 입력이 제안을 만든 뒤 바뀌었다")
        locks = {"0": self.data_lock().review_id}
        locks.update({str(n): self._lock_id(n) for n in self._rounds_runs(k)})
        treatments = [r for r in (self._read(TREATMENTS, []) or []) if r.get("first_round", 1) <= k]
        ids = [r.get("treatment_id") for r in treatments]
        if len(set(ids)) != len(ids):
            raise StageError("처리 등록부(d/treatments.json)에 같은 처리 ID가 둘 이상이다")
        revs = self._combo_revisions(k)
        if not revs:
            raise StageError(f"{k}차수 토의 회차 기록이 없다")
        records = [self._read(_disc(k, name)) for _, name in revs]
        out = {"previous_interpretation_review_id": prev.review_id, "evidence_table_v2_review_id": e2.review_id,
               "evidence_db_v2_hash": self._db_v2_hash(), "target3_review_id": t3.review_id, "d_input": d_in,
               "lock_review_ids": locks, "treatments": treatments, "next_round": nxt,
               "discussion": {"last": records[-1], "revisions_hash": content_hash([content_hash(r) for r in records])}}
        if k >= 3:
            out["design_review_id"] = self._require("DESIGN", k).review_id
        return out

    # ------------------------------------------------------------ 13. DESIGN v(k+1)
    def _combo_design_arms(self, k: int, nr, prop: ComboRoundProposal) -> list[RoundArm]:
        """승인된 트레이: 승인 기록에 tray_assignment 수정이 있으면 approved_arms, 없으면 메타 옵션의 Python 기본 쌍."""
        if any(isinstance(e, dict) and EDIT_KEY in e for e in (nr.edits or [])):
            if not prop.approved_arms:
                raise StageError("승인 기록에 트레이 배정이 있는데 next_round.json에 반영된 배정이 없다")
            return list(prop.approved_arms)
        key = "CONTINUE" if nr.meta_option == "CONTINUE" else f"CONFIRM_ROUND:{nr.meta_target}"
        arms = prop.pair_arms.get(key)
        if not arms:
            raise StageError(f"{key}의 Python 기본 쌍이 없다. NEXT_ROUND v{k}를 tray_assignment로 다시 승인한다")
        return list(arms)

    def _combo_propose_design(self, redo: bool) -> Path:
        """새 경로 DESIGN v(k+1)(명세 7장): 작기 하나 고정 배정, 측정 계획, 원장 예측(합친 기준 자료 대비), 사전 등록,
        에이전트2 예상 등록. 다시 만들 때의 규칙은 옛 경로와 같다(redo)."""
        k = self._current_round()
        nr = self._require("NEXT_ROUND", k)
        if nr.meta_option not in sr.CONTINUE_OPTIONS:
            raise StageError(f"NEXT_ROUND v{k}가 {nr.meta_option}이라 차수를 설계하지 않는다")
        if self._started_runs_d(k):
            raise StageError(f"{k}차수 작기를 시작한 뒤에는 설계를 바꿀 수 없다")
        self._guard_later(k, f"DESIGN v{k + 1}")
        choice = self._combo_recheck_choice(k, nr)
        problem = self._combo_deadline_problem(k, nr.meta_option)
        if problem:
            raise StageError(problem)
        if not redo and self.approved("DESIGN", k + 1) is not None and self.sheet_path("DESIGN", k + 1).exists():
            return self.sheet_path("DESIGN", k + 1)
        prop = self._proposal(k)
        inp = self.d_input()
        form = self.form
        space = prop.search_space
        if space is None:
            raise StageError("요인 표가 비어(요인 0개) 차수를 설계할 수 없다")
        regm = self._reg_map()
        shelves = self._combo_shelves()
        duration, protocol, phash, tank = self._d_base()
        base = self._base_setpoints()
        by_shelf = self._combo_design_arms(k, nr, prop)
        arms = list({a.arm_id: a for a in by_shelf}.values())
        for a in arms:
            rec = regm.get(a.treatment_id)
            if rec is None or not _same_setpoints(a.setpoints, rec.setpoints):
                raise StageError(f"{a.arm_id}: 처리 등록부의 {a.treatment_id} 설정값이 승인된 배정과 다르다")
            self._combo_check_point(a.setpoints, space, inp, base, tank, a.arm_id)
        if nr.meta_option == "CONFIRM_ROUND" and not any(
                a.role == "REGROW" and a.treatment_id == nr.meta_target for a in arms):
            raise StageError(f"CONFIRM_ROUND({nr.meta_target})의 배정에 그 처리의 REGROW 트레이가 없다")
        room = self._combo_room_ok(by_shelf[0].setpoints, by_shelf[1].setpoints)
        if room:
            raise StageError(room)
        run_no = self._run_start(k)
        started = sum(len(self._started_runs_d(j)) for j in range(2, k))
        cap = inp.combo.max_runs
        if cap is not None and started + 1 > cap:
            raise StageError(f"D 작기 상한 {cap}(예시)을 넘는다: 시작 {started} + 이번 1")
        try:
            runs, rand = layout.combo_run([a.arm_id for a in by_shelf], shelves, run_no, k)
            splan = layout.sample_plan(runs, protocol.gcms_plants_per_shelf)
            # 새 경로 산출물에는 배치 순서 문구를 넣지 않는다(사용자 가정 B6). 식물 선택·분석 순서는 작기 계획이 정한다
            splan["rule"] = "한 작기의 시료는 같은 GC-MS 배치에서 분석한다(식물 선택·분석 순서는 작기 계획이 정한다)"
        except ValueError as e:
            raise StageError(f"배치를 만들 수 없다: {e}") from None
        # M_A를 NEXT_ROUND 때와 같은 자료로 다시 맞춘다(모형 버전·합친 기준 자료 해시가 같아야 한다)
        fit = self._combo_fit(k, prop.factors, _cumulative_interactions(prop))
        if fit["reference"].hash != prop.reference.hash:
            raise StageError("합친 기준 자료 구성이 NEXT_ROUND 때와 다르다. next-round를 다시 실행한다")
        if fit["additive"].get("model_version") != prop.additive.get("model_version"):
            raise StageError("예측 모형 M_A가 NEXT_ROUND 때와 다르다. next-round를 다시 실행한다")
        ma = fit["ma"]
        t3 = self._require("TARGET", 3)
        need = set(self._targets()) | {FRESH_WEIGHT, INTENSITY}
        ok_model = ma is not None and need <= set(ma.outcomes)
        metrics = (self._outcomes() + [AROMA_DISTANCE, DESIRABILITY]) if ok_model else []
        regrow = [a.arm_id for a in arms if a.role == "REGROW"]
        if regrow and not metrics:
            # REGROW 트레이는 "예측을 미리 등록한 다시 재배"라서 확정 자격에 센다. 원장 예측이 없으면 그 뜻이 성립하지 않는다
            raise StageError(f"다시 기르는 트레이 {regrow}가 있는데 예측 모형 M_A가 없거나 맞추지 못한 결과가 있어 원장 예측을 "
                             "등록할 수 없다. 예측을 미리 등록하지 않은 다시 재배는 확정 자격에 셀 수 없으므로 설계하지 않는다"
                             "(NEXT_ROUND를 다시 열어 토의 입력이나 트레이 배정을 바꾼다)")
        inc = prop.incumbent.get("treatment_id")
        inc_arm = next((a.arm_id for a in arms if a.treatment_id == inc), None)
        primary = [[a.arm_id, inc_arm or (inc or cb.REFERENCE)] for a in arms if a.role == "COMBO"]
        seq = self._design_seq(k)
        design_id = f"DSN-R{k}-{seq:03d}"
        prereg = {"kind": "COMBO_RUN", "path": "PAIRED_COMBO",
                  "arms": [{"arm_id": a.arm_id, "role": a.role, "treatment_id": a.treatment_id} for a in arms],
                  "primary_comparisons": primary, "acceptance": _dump(form.acceptance),
                  "target3_review_id": t3.review_id, "metrics": metrics,
                  "model_version": prop.additive.get("model_version"), "reference": _dump(prop.reference),
                  "reference_hash": prop.reference.hash, "incumbent_id": inc,
                  "rules": "판정은 식물 단위 모형 M_P(합친 기준 자료 대비). 확정 판정은 이 작기 트레이와 합친 기준 자료만으로 "
                           "하고(작기별 판정), 누적 판정은 정보용이다. 판정 구간은 양측 95%(예시). 차수 안 처리는 고정이다",
                  "duration_days": duration, "protocol_hash": phash, "is_example": True}
        plan_obj = {"design_id": design_id, "arms": _dump(arms), "runs": _dump(runs), "randomization": rand,
                    "sample_plan": splan, "preregistration": prereg}
        p_hash = layout.plan_hash(plan_obj)
        observe_by = (date.today() + timedelta(days=inp.run_cycle_days + inp.gcms_turnaround_days
                                               + inp.analysis_days)).isoformat()
        fw_n = min(Counter(p.shelf_id for p in self.plan.plants).values(), default=1)
        preds: list[LedgerPrediction] = []
        if metrics:
            for a in arms:
                if a.role == "CONTROL":
                    continue
                on = cb.factors_on(a.setpoints, prop.factors, base)
                if on is None:
                    raise StageError(f"{a.arm_id}: 요인 표의 두 수준 조합으로 표현할 수 없어 예측할 수 없다")
                n_trays = sum(1 for b in by_shelf if b.arm_id == a.arm_id)
                plants = {o: n_trays * (fw_n if o == FRESH_WEIGHT else protocol.gcms_plants_per_shelf)
                          for o in self._outcomes()}
                try:
                    pp = cb.predict_combo(ma, sorted(on), form, inp, plants=plants, seed_key=run_no)
                except cb.ComboError as e:
                    raise StageError(f"{a.arm_id} 원장 예측을 만들 수 없다: {e}") from None
                for metric in metrics:
                    v = pp[metric]
                    pid = f"PRD-R{k}-{a.treatment_id}-{metric}" + (f"-{seq}" if seq > 1 else "")
                    preds.append(LedgerPrediction(
                        prediction_id=pid, round_no=k, treatment_id=a.treatment_id, arm_id=a.arm_id, metric=metric,
                        scale=v["scale"], reference_basis="POOLED_REFERENCE", mean=v["mean"], sd=v["sd"],
                        lo80=v["lo80"], hi80=v["hi80"], observe_by=observe_by,
                        model_version=prop.additive["model_version"], target_review_id=t3.review_id,
                        design_id=design_id, plan_hash=p_hash))
        # 에이전트2 예상: 쌍 트레이 설정이 이번 차수에 놓인 처리와 같으면 등록(REGISTERED), 다르면 미채점
        reg = self._registry()
        d_keys = sorted({c.setpoint_key for c in self.design.conditions})
        tray_tid = {}
        for p in prop.agent2_pairs:
            for t in p["trays"]:
                try:
                    rec, _ = sp.register(reg, t["setpoints"], round_no=k, source="D_MODIFIED",
                                         steps=inp.factor_steps, duration_days=duration, protocol_hash=phash,
                                         d_keys=d_keys)
                except ValueError:
                    rec = None
                tray_tid[t["tray_id"]] = rec.treatment_id if rec is not None and rec.treatment_id in regm else None
        expected = slots.register_combo_expectations(
            prop.expected, tray_tid, {a.treatment_id: a.arm_id for a in arms if a.role != "CONTROL"})
        ev = prop.stop_eval
        choice_note = (f"NEXT_ROUND v{k} 선택 {nr.meta_option}" + (f"({nr.meta_target})" if nr.meta_target else "")
                       + f", 권고 {ev.recommendation}" + (f"({ev.target_treatment})" if ev.target_treatment else "")
                       + (" — 권고와 다른 선택(override_of_recommendation)" if choice["override_of_recommendation"]
                          else ""))
        design = RoundDesign(
            design_id=design_id, round_no=k, kind="COMBO_RUN", next_round_review_id=nr.review_id, arms=arms,
            runs=runs, randomization=rand, sample_plan=splan, preregistration=prereg, plan_hash=p_hash,
            predictions=preds, predictions_hash=predictions_hash(preds), expected=expected,
            trace=[choice_note,
                   f"작기 {run_no}: " + ", ".join(f"{s}={a.arm_id}({a.treatment_id}, {a.role})"
                                                for s, a in zip(shelves, by_shelf)) + "(정렬된 선반 순서로 고정 배정)",
                   f"원장 예측 {len(preds)}개(합친 기준 자료 대비, M_A + ψ̂²/식물 수 잡음, 예시)",
                   f"에이전트2 예상 {len(expected)}개 등록(채점 {sum(e.status == 'REGISTERED' for e in expected)}개)"]
            + ([] if metrics else ["예측 모형 M_A가 없거나 맞추지 못한 결과가 있어 원장 예측이 없다"]))
        self._write(_rp(k, "design"), design)
        self.audit.append("D_DESIGN_PROPOSED", "DETERMINISTIC", round_no=k, design_id=design_id,
                          hash=content_hash(design), plan_hash=p_hash, predictions_hash=design.predictions_hash,
                          path="PAIRED_COMBO")
        return self._sheet("DESIGN", k + 1, None, {
            "design": _dump(design),
            "note": "고칠 것이 있으면 거부하고 NEXT_ROUND를 다시 연다(수정 항목 없음). 승인하면 원장 예측이 등록되고 "
                    "합친 기준 자료 구성이 동결된다. 작기를 시작하면 설계와 NEXT_ROUND를 다시 승인할 수 없다"})

    # ------------------------------------------------------------ 14. INTERPRETATION v(k)
    def _combo_analyze_round(self) -> Path:
        """새 경로 분석(명세 7장): 원장 검증 → M_P 작기별 판정(확정 근거)·누적 판정(정보용) → 새 조합 대 현 최적 비교
        → 가법 대비 → 원장·예상 채점 → 에이전트3 → INTERPRETATION v(k)."""
        k = self._current_round()
        self._guard_later(k, f"{k}차수 보고서·INTERPRETATION v{k}")
        nr = self._require("NEXT_ROUND", k)
        if nr.meta_option not in sr.CONTINUE_OPTIONS:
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
        prop = self._proposal(k)
        pre = design.preregistration
        run = design.runs[0]
        trays, planned = self._combo_trays(self._rounds_runs(k) + [run.run_no])
        # 합친 기준 자료는 DESIGN 승인 때 동결한 구성을 쓴다(이번 작기 대조 트레이는 다음 차수부터 더해진다)
        ref_keys = {(int(e["run_no"]), str(e["shelf_id"])) for e in pre["reference"]["entries"]}
        ref = [t for t in trays if (t.run_no, t.shelf_id) in ref_keys]
        comp = cb.reference_composition(ref)
        if len(ref) != len(ref_keys) or comp.hash != pre["reference_hash"]:
            raise StageError("합친 기준 자료 구성이 DESIGN 승인 때와 다르다(잠금·자료가 바뀌었다). 분석하지 않는다")
        gf = _group_fn(ref_keys)
        arms = {a.arm_id: a for a in design.arms}
        for t in trays:
            if t.run_no == run.run_no:
                arm = arms[run.shelf_arms[t.shelf_id]]
                if arm.treatment_id != t.treatment_id:
                    raise StageError(f"작기 {t.run_no} 선반 {t.shelf_id}: 트레이 처리 {t.treatment_id}가 설계 배치와 다르다")
        roles = {a.treatment_id: a.role for a in design.arms}
        try:
            per = cb.judge_run(trays, run.run_no, form, inp, group_of=gf, roles=roles, planned=planned, round_no=k)
            cum = cb.judge_groups(trays, form, inp, group_of=gf, planned=planned, seed_key=k)
        except (cb.ComboError, ValueError) as e:
            raise StageError(f"{k}차수 판정을 계산할 수 없다: {e}") from None
        res = {}
        for a in design.arms:
            r = per["results"].get(a.treatment_id)
            if r is None:
                raise StageError(f"{a.arm_id}({a.treatment_id})의 작기별 판정이 없다")
            res[a.arm_id] = r.model_copy(update={"arm_id": a.arm_id, "role": a.role})
        ref_res = per["results"].get(cb.REFERENCE)
        ctl_tids = {a.treatment_id for a in design.arms if a.role == "CONTROL"}
        effects = [e for e in per["effects"] if e.treatment_id not in ctl_tids]
        # 새 조합 대 현 최적 비교(누적 M_P: 현 최적은 보통 이번 작기에 없다). 현 최적이 대조군이면 합친 기준 자료 대비
        inc = pre.get("incumbent_id")
        b_group = inc if (inc and inc in cum["results"]) else cb.REFERENCE
        b_tid = inc if b_group == inc else CONTROL_ID
        comps = []
        for a in design.arms:
            if a.role != "COMBO":
                continue
            look = {a.treatment_id: res[a.arm_id], b_group: cum["results"].get(b_group)}
            look = {g: r for g, r in look.items() if r is not None}
            comps.append(cb.compare_arms(cum["model"], a.treatment_id, b_group, form, inp, results=look,
                                         comparison_id=f"CMP-D:R{k}:{a.treatment_id}:{b_tid}",
                                         treatment_of={b_group: b_tid}, seed_key=k))
        combo_arms = [a for a in design.arms if a.role == "COMBO"]
        improved = any(c.result == "BETTER" and res[a.arm_id].acceptance not in ("FAILS", "HELD")
                       for c, a in zip(comps, combo_arms))
        outcome = "IMPROVED" if improved else ("HELD" if any(c.result == "HELD" for c in comps) else "NOT_IMPROVED")
        # 가법 대비(두 요인 이상 켠 새 조합, 누적 M_P)
        base = self._base_setpoints()
        ftid = {f.factor_code: f.treatment_id for f in prop.factors}
        additivity, combination = [], set()
        for a in design.arms:
            if a.role == "CONTROL":
                continue
            on = cb.factors_on(a.setpoints, prop.factors, base) or frozenset()
            if len(on) < 2:
                continue
            combination.add(a.treatment_id)
            groups = [ftid.get(c) for c in sorted(on)]
            if any(g is None for g in groups):
                additivity.append({"treatment_id": a.treatment_id, "factors_on": sorted(on),
                                   "skipped": "요인의 C 처리 ID가 없다"})
                continue
            try:
                row = cb.additivity_contrast(cum["model"], a.treatment_id, groups, outcomes=self._outcomes(),
                                             level=inp.acceptance_ci)
            except cb.ComboError as e:
                row = {"skipped": str(e)}
            additivity.append({"treatment_id": a.treatment_id, "factors_on": sorted(on), **row})
        # 원장 채점(합친 기준 자료 대비 Δlog·향 거리 log 비·바람직도)
        t3 = self._require("TARGET", 3)
        arm_of_tid = {a.treatment_id: a.arm_id for a in design.arms}
        d_ref = ref_res.aroma_distance.mean if (ref_res is not None and ref_res.aroma_distance is not None) else None
        scoring = []
        for p in sorted(self._ledger().for_design(design.design_id), key=lambda p: p.prediction_id):
            arm = arm_of_tid.get(p.treatment_id)
            if arm is None or arms[arm].role == "CONTROL":
                raise StageError(f"예측 {p.prediction_id}의 처리 {p.treatment_id}가 이 차수의 비대조군 처리가 아니다")
            r = res[arm]
            obs, se = None, None
            if r.acceptance != "HELD":
                if p.metric == AROMA_DISTANCE:
                    if r.aroma_distance is not None and r.aroma_distance.mean > 0 and d_ref and d_ref > 0:
                        obs = math.log(r.aroma_distance.mean) - math.log(d_ref)
                elif p.metric == DESIRABILITY:
                    obs = r.desirability
                elif p.metric in r.contrast_vs_control:
                    iv = r.contrast_vs_control[p.metric]
                    obs, se = iv.mean, iv.se
            try:
                scoring.append(ledger_score(p, obs, se, inp.stop.surprise_z, current_target_review_id=t3.review_id))
            except ValueError as e:
                raise StageError(f"원장 채점 실패({p.prediction_id}): {e}") from None
        # 에이전트2 예상 채점(처리별, REGISTERED만)
        exp_rows = []
        for a in design.arms:
            if a.role == "CONTROL":
                continue
            mine = [e for e in design.expected if e.treatment_id == a.treatment_id]
            reg_x = [e for e in mine if e.status == "REGISTERED"]
            for row in score_expectations(reg_x, [e for e in effects if e.treatment_id == a.treatment_id]):
                exp_rows.append({**row, "treatment_id": a.treatment_id, "arm_id": a.arm_id})
            for e in mine:
                if e.status != "REGISTERED":
                    exp_rows.append({"expectation_id": e.expectation_id, "source": e.source, "outcome": e.outcome,
                                     "treatment_id": a.treatment_id, "arm_id": a.arm_id,
                                     "result": e.status or "NOT_REGISTERED"})
        known = set(arm_of_tid)
        for e in design.expected:
            if e.treatment_id not in known:
                exp_rows.append({"expectation_id": e.expectation_id, "source": e.source, "outcome": e.outcome,
                                 "treatment_id": e.treatment_id, "arm_id": e.arm_id, "result": "NOT_IN_ROUND"})
        warnings = []
        held = [f"{r.treatment_id}({r.hold_reason})" for r in res.values() if r.acceptance == "HELD"]
        if held:
            warnings.append(f"판정 보류 처리: {held}")
        if per["reference_hold"]:
            warnings.append(f"합친 기준 자료: {per['reference_hold']}")
        if any(c.result == "HELD" for c in comps):
            warnings.append("HELD 비교는 정체로 세지 않는다")
        departs = [a["treatment_id"] for a in additivity if a.get("departs")]
        if departs:
            warnings.append(f"가법에서 벗어남: {departs}(다음 토의 검수지에 올린다)")
        st = inp.stop
        method = [
            cb.METHOD_NOTE,
            "확정 판정(작기별 판정): 이 작기 트레이와 DESIGN 승인 때 동결한 합친 기준 자료 트레이만으로 M_P를 맞춘다",
            "누적 판정: 모든 작기를 합친 M_P(정보용, 확정 자격에 쓰지 않는다)",
            f"판정 구간: 양측 {100 * inp.acceptance_ci:g}%(정확한 t), 강도비 = 합친 기준 자료 대비(POOLED_REFERENCE)",
            f"비교: 누적 M_P 결합 표본 바람직도, BETTER = P ≥ {st.better_prob} 그리고 E[ΔD] ≥ {st.better_delta}, "
            f"WORSE = P ≤ {st.worse_prob}(예시)",
            "가법 대비 L = θ_조합 − Σ θ_요인(구간이 0을 벗어나면 가법에서 벗어남)",
            f"바람직도 기준점: 향 점수 0 = 기준 자료 거리 × {inp.desirability['aroma_ref_multiple']}, "
            f"수량 점수 1 = 기준 자료 × {inp.desirability['yield_ref_ratio']}(예시)",
        ]
        report = RoundReport(
            report_id=f"RPT-R{k}-001", round_no=k, design_id=design.design_id,
            units=self._units_for_runs([run.run_no]), variance={}, arms=[res[a.arm_id] for a in design.arms],
            effects=effects, comparison=comps, round_outcome=outcome, ledger_scoring=scoring,
            expectation_scoring=exp_rows, interaction_check=None, distance_dominance=None, data_lock_ids=locks,
            ledger_check={x: gate[x] for x in ("ok", "problems", "n_predictions")}, warnings=warnings,
            method_trace=method,
            combo={"path": "PAIRED_COMBO", "model": "M_P", "reference": _dump(comp), "reference_hash": comp.hash,
                   "reference_judgment": _result_view(ref_res) if ref_res is not None else None,
                   "reference_hold": per["reference_hold"], "incumbent_at_design": inc,
                   "cumulative": {g: _result_view(r) for g, r in sorted(cum["results"].items())},
                   "additivity": additivity, "is_example": True})
        self._write(_rp(k, "report"), report)
        self.audit.append("D_ROUND_REPORT", "DETERMINISTIC", round_no=k, hash=content_hash(report),
                          acceptance={a.treatment_id: a.acceptance for a in report.arms},
                          round_outcome=report.round_outcome, path="PAIRED_COMBO")
        c_report = Round1Report.model_validate(self._read("round1_report.json"))
        c_eff = {e.effect_id for r in c_report.results for e in r.effects}
        bundles = {b for c in self.design.conditions for b in c.bundle_ids}
        python, allowed = slots.judgment_inputs(report, bundle_ids=bundles, c_effect_ids=c_eff,
                                                combination=combination)
        numbers = an.number_table(report)
        recs, check, prov = slots.agent3_round(report, allowed, numbers, python, self.client)
        if prov:
            self._log_prov([prov])
        self._write(_rp(k, "judgments"), {"records": _dump(recs), "validation": check,
                                          "provenance": _dump(prov) if prov else None, "status": check["status"]})
        return self._sheet("INTERPRETATION", k, None, {
            "report": _dump(report), "judgments": self._read(_rp(k, "judgments")), "numbers": numbers,
            "note": "작기별 판정·누적 판정·비교·가법 대비는 Python이 계산했고 승인과 함께 동결된다. 확정 자격은 작기별 "
                    "판정으로만 센다. 에이전트3 기록은 설명 초안이다. 고칠 것이 있으면 거부하고 사유를 남긴다(수정 항목 없음)"})

    # ------------------------------------------------------------ 15. 인계·중단 보고
    def _combo_handoff(self) -> Path:
        """FINALIZE 승인 뒤 `d/handoff_e.json`(명세 9장). 판정은 M_P, 예측은 M_A(합친 기준 자료 대비)다."""
        k, nr, choice = self._terminal(("FINALIZE",), "d/handoff_e.json")
        prop = self._proposal(k)
        inp = self.d_input()
        form = self.form
        regm = self._reg_map()
        fid = nr.meta_target
        if fid not in regm:
            raise StageError(f"확정 처리 {fid}가 처리 등록부에 없다")
        if regm[fid].first_round > k:
            raise StageError(f"확정 처리 {fid}의 등록 차수가 {k}차수 뒤다(NEXT_ROUND v{k} 검수 대상이 아니다)")
        for j in range(2, k):
            for a in self._design_d(j).arms:
                if a.treatment_id == fid and not _same_setpoints(a.setpoints, regm[fid].setpoints):
                    raise StageError(f"확정 처리 {fid}의 등록부 설정값이 승인된 {j}차수 설계와 다르다")
        base = self._base_setpoints()
        fit = self._combo_fit(k, prop.factors, _cumulative_interactions(prop))
        measured = sorted({t.treatment_id for t in fit["trays"]})
        draft = []
        on = cb.factors_on(regm[fid].setpoints, prop.factors, base)
        ma = fit["ma"]
        pred_problem = ("예측 모형 M_A가 없다" if ma is None else
                        "확정 처리를 요인 표의 두 수준 조합으로 표현할 수 없다" if on is None else None)
        duration, protocol, phash, _ = self._d_base()
        if ma is not None and on is not None:
            first_shelf = self._combo_shelves()[0]
            fw_n = sum(1 for p in self.plan.plants if p.shelf_id == first_shelf)
            plants = {o: (fw_n if o == FRESH_WEIGHT else protocol.gcms_plants_per_shelf) for o in self._outcomes()}
            try:
                pp = cb.predict_combo(ma, sorted(on), form, inp, plants=plants, seed_key=k)
            except cb.ComboError as e:
                pp, pred_problem = {}, f"예측 모형 M_A로 예측하지 못했다: {e}"
            for metric, v in pp.items():
                draft.append({"treatment_id": fid, "metric": metric, **v,
                              "model_version": prop.additive.get("model_version"),
                              "note": "E 단계에서 등록·채점하는 초안(합친 기준 자료 대비, M_A + 트레이 하나 식물 수 잡음, 예시)"})
        dims = prop.search_space.dimensions if prop.search_space else []
        tested = {}
        for d in dims:
            vals = [regm[t].setpoints[d.setpoint_key] for t in measured
                    if t in regm and d.setpoint_key in regm[t].setpoints]
            if not vals:
                raise StageError(f"잰 처리의 처리 등록부 설정값에 탐색 공간 키 {d.setpoint_key}가 없어 시험 범위를 쓸 수 없다")
            tested[d.setpoint_key] = [min(vals), max(vals)]
        if CONTROL_ID not in regm:
            raise StageError("관행 대조가 처리 등록부에 없다")
        settings = prop.stop_eval.settings.get(fid, {})
        chain = [self._require("INTERPRETATION", 1).review_id] + [
            self._require("INTERPRETATION", j).review_id for j in range(2, k)]
        h = HandoffE(
            finalist_id=fid, finalist_setpoints=regm[fid].setpoints, control_setpoints=regm[CONTROL_ID].setpoints,
            history=prop.acceptance_history, model_version=prop.additive.get("model_version"),
            predictions_draft=draft, measured_treatments=[regm[t] for t in measured],
            validity_inputs={"path": "PAIRED_COMBO", "tested_levels_range": tested,
                             "fixed_conditions": prop.search_space.fixed_setpoints if prop.search_space else {},
                             "factors": _dump(prop.factors), "cultivar": self.plan.cultivar, "protocol_hash": phash,
                             "duration_days": duration, "intensity_reference": "POOLED_REFERENCE",
                             "reference_composition": _dump(prop.reference), "measured_runs": fit["runs"],
                             "evidence_db_v2_hash": self._db_v2_hash(),
                             "judgment_model": "M_P(식물 단위, 합친 기준 자료 대비)",
                             "prediction_model": "M_A(요인 주효과 가법 + 승인한 상호작용)",
                             "rounds_meeting": len(settings.get("meet_rounds") or []),
                             "meet_rounds": settings.get("meet_rounds"),
                             "qualifying_rounds": settings.get("qualifying_rounds"),
                             "rounds_meeting_required": form.acceptance.rounds_meeting_required,
                             "cumulative_judgment": (prop.cumulative.get("results") or {}).get(fid),
                             "next_round_review_id": nr.review_id,
                             "recommendation": prop.stop_eval.recommendation,
                             "recommended_target": prop.stop_eval.target_treatment,
                             "override_of_recommendation": choice["override_of_recommendation"],
                             "recommended_e_design": "E 설계에서 정함",
                             "discussion_log": self._combo_discussion_log(2, k),
                             "prediction_problem": pred_problem,
                             "acceptance_module": "herb_ai.stage_d.acceptance", "is_example": True},
            stop_eval_hash=content_hash(prop.stop_eval), interpretation_chain=chain, limitations=COMBO_LIMITATIONS)
        self._write("d/handoff_e.json", h)
        self.audit.append("D_HANDOFF_SAVED", "DETERMINISTIC", finalist_id=fid, hash=content_hash(h))
        return self._p("d/handoff_e.json")

    def _combo_stop_report(self) -> Path:
        """STOP이면 `d/stop_report.json`(생장 가이드 없음), ADJUST_TARGET이면 `d/adjust_target.json`."""
        name = "d/adjust_target.json" if self._decided_option() == "ADJUST_TARGET" else "d/stop_report.json"
        k, nr, choice = self._terminal(("STOP", "ADJUST_TARGET"), name)
        prop = self._proposal(k)
        ev = prop.stop_eval
        base = {"round_no": k, "path": "PAIRED_COMBO", "next_round_review_id": nr.review_id,
                "decision": nr.meta_option, "recommendation": ev.recommendation, "reason_code": ev.reason_code,
                "override_of_recommendation": choice["override_of_recommendation"], "reason": nr.reason,
                "stop_eval_hash": content_hash(ev), "is_example": True}
        if nr.meta_option == "ADJUST_TARGET":
            pf = max((c.p_meet for c in prop.candidates if c.p_meet is not None and not c.filtered_reason),
                     default=None)
            out = {**base, "d_floor": prop.gates.get("d_floor"), "aroma_distance_max": prop.gates.get("aroma_distance_max"),
                   "lod_bound": prop.gates.get("lod_bound"), "pf_star": pf,
                   "suggestions": ["검출 한계 미만 목표 성분을 목표에서 빼기", "허용 향 거리(aroma_distance_max) 다시 정하기",
                                   "바람직도 기준점(aroma_ref_multiple) 다시 보기"],
                   "note": "D는 권고하고 멈춘다. 목적 양식을 바꾸는 일은 A 단계 절차(REQUIREMENTS 재승인)이고, 목적 양식이 "
                           "바뀌면 A·B·C·D 승인 사슬이 모두 무효가 된다"}
            name = "d/adjust_target.json"
        else:
            ctl_meets = (prop.cumulative.get("results") or {}).get(cb.REFERENCE, {}).get("acceptance") == "MEETS"
            out = {**base, "guide": None, "budget": prop.budget, "gates": prop.gates, "settings": ev.settings,
                   "history": _dump(prop.acceptance_history), "eligible": ev.eligible,
                   "remaining_candidates": sum(1 for c in prop.candidates if c.p_meet is not None
                                               and not c.filtered_reason),
                   "control_meets": ctl_meets,
                   "note": "중단 보고: 생장 가이드 없음(명세 B11). 보고서만 담는 GUIDE_RELEASE의 입력이다"
                           + (". 합친 기준 자료(관행 조건)가 합격 기준을 충족했다. 더 나은 처리는 확인하지 못했다"
                              if ctl_meets else ""),
                   "limitations": COMBO_LIMITATIONS}
            name = "d/stop_report.json"
        self._write(name, out)
        self.audit.append("D_STOP_SAVED", "DETERMINISTIC", decision=nr.meta_option, hash=content_hash(out))
        return self._p(name)

    # ------------------------------------------------------------ 상태
    def _combo_status(self, last_k: int, has: bool) -> dict:
        """새 경로 상태 요약: 합친 기준 자료 구성, 남은 후보 수, 현 최적과 그 작기별 판정 횟수, 필요 충족 횟수, 토의 회차 수."""
        prop = self._proposal(last_k)
        inc = prop.incumbent.get("treatment_id")
        s = prop.stop_eval.settings.get(inc, {}) if inc else {}
        return {"path": "PAIRED_COMBO", "round": last_k,
                "reference": {"trays": len(prop.reference.entries),
                              "plants": sum(e.n_plants for e in prop.reference.entries), "hash": prop.reference.hash},
                "factors": [f.factor_code for f in prop.factors],
                "remaining_candidates": sum(1 for c in prop.candidates if c.p_meet is not None and not c.filtered_reason),
                "incumbent": inc, "incumbent_measured_runs": len(s.get("rounds") or []),
                "incumbent_qualifying_rounds": s.get("qualifying_rounds") or [],
                "rounds_meeting_required": self.form.acceptance.rounds_meeting_required,
                "regrow_before_finalize": self.d_input().combo.regrow_before_finalize,
                "discussion_revisions": len(self._combo_revisions(last_k)),
                "recommendation": prop.stop_eval.recommendation}


def _cumulative_interactions(prop: ComboRoundProposal) -> list:
    """제안에 기록한 누적 상호작용(토의 입력)."""
    return [AddInteraction.model_validate(x) for x in (prop.discussion.get("cumulative") or {}).get("add_interaction", [])]
