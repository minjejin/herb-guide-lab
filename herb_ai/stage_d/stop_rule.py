"""현 최적 갱신과 정지 규칙(결정론). 설계 docs/decisions/stage_d_design.md 4.4·8.6절(단계안 15번).

- 입력은 동결된 판정 이력(`AcceptanceEntry`)뿐이다. 나중에 합동 분산이 좋아져도 이전 판정을 고치지 않는다.
- M(s) = 설정 s가 MEETS를 받은 서로 다른 차수 수(C 1차수 소급 판정은 G0-4를 통과해 counts_toward_meeting일 때만),
  F(s) = FAILS 이력, last(s) = 최근 차수 판정, P(s) = INC·확인 대상으로 사전 등록된 D 차수에서 MEETS를 받았는가.
- Eligible = {s ≠ 대조군: M(s) ≥ 요구 차수, last(s) = MEETS, ¬F(s), P(s), 최근 차수 예측에 SURPRISE 없음 또는 확인됨,
  (탐색 공간 안 처리 목록을 받으면) s가 탐색 공간 안}.
- 규칙 0~6은 위에서부터 처음 맞는 것이 권고다. 권고는 NEXT_ROUND 검수지의 기본값이고 확정은 연구원이 한다.
  예외: D 요인이 0개면 규칙 1보다 STOP(NO_CONFIRMED_FACTOR)이 먼저다. G0-5는 d_floor ≤ 상한이거나 실측 MEETS가 있으면
  통과다(검토 stop-F1·stop-F8).
- 문턱(확률 0.9·0.1, ΔD 0.02, pf* 0.05·0.2, 작기 3·2)과 기간은 모두 예시값이다(`StopRuleSpec`, `StageDInput`).
`acquire`(후보 생성)를 import하지 않는다(명세 D9 정신: 정지 판단은 후보 생성 코드와 분리한다).
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Iterable

from herb_ai.domain.review import META_OPTIONS
from herb_ai.domain.round_d import (
    AcceptanceEntry, RoundComparison, StageDInput, StopEvaluation, StopRuleCheck, StopRuleSpec, TreatmentRecord,
)

CONTROL_ID = "TRT001"                    # 처리 등록부의 대조군 ID(설계 3.1절)
GRADE = {"MEETS": 2, "BORDERLINE": 1, "HELD": 0, "FAILS": -1}   # 등급 순서(현 최적 선택·교체)
EXPLORE_RUNS = 3                         # 탐색 차수 작기 수(유든, 예시 설계)
CONFIRM_RUNS = 2                         # 확인 차수 작기 수(교차, 예시 설계)
PLANT_LEVEL_DEPENDENT = "PLANT_LEVEL_DEPENDENT"   # C 유의 효과가 단위 분석에서 0을 포함(4.1절, v2 CONTINUE 때 확인)
SURPRISE_ON_FINALIST = "SURPRISE_ON_FINALIST"     # 최근 차수 SURPRISE가 있는 처리를 확정할 때 확인(8.4절)
# 부작용 규칙(d_input.safety_rules)이 비었거나 작물 양식의 규칙이 빠지거나 바뀌어 SAFETY 필터가 약해진 채로 작기를
# 여는 선택(CONTINUE·CONFIRM_ROUND)을 할 때 확인(flag_acks, 사유)이 필요하다(검토 safety-F13)
SAFETY_RULES_MISSING = "SAFETY_RULES_MISSING"
INCUMBENT_STATUSES = ("CONFIRMABLE", "PROVISIONAL", "CONTROL")
CONTINUE_OPTIONS = ("CONTINUE", "CONFIRM_ROUND")         # 다음 차수를 여는 메타 옵션(옛 경로·새 경로 공통)
TERMINAL_OPTIONS = ("FINALIZE", "STOP", "ADJUST_TARGET")  # D를 끝내는 메타 옵션(옛 경로·새 경로 공통)

# 규칙 번호 → 사유 코드(설계 8.6절). CONFIRMED_NO_CANDIDATE는 상한·정체가 아니라 후보가 없어 규칙 5에 온 경우다
REASON_CODES: dict[int, tuple[str, ...]] = {
    0: ("BLOCKED",),
    1: ("UNREACHABLE_FLOOR", "NO_FEASIBLE", "LOW_FEASIBLE_TWICE"),
    2: ("GOAL_MET",),
    3: ("CONTINUE",),
    4: ("CONFIRM_INCUMBENT",),
    5: ("CONFIRMED_AT_CAP", "CONFIRMED_AT_STAGNATION", "CONFIRMED_NO_CANDIDATE"),
    6: ("BUDGET", "STAGNATION", "NO_CANDIDATE", "NO_CONFIRMED_FACTOR"),
}


# ---------------------------------------------------------------- 판정 이력 요약

def _round_status(entries: list[AcceptanceEntry]) -> str:
    """한 차수에 같은 처리의 판정이 둘 이상이면(정상 흐름에서는 없다) 가장 낮은 등급을 쓴다(보수적)."""
    return min((e.status for e in entries), key=lambda s: GRADE[s])


def setting_summary(history: Iterable[AcceptanceEntry], m_req: int, *, control_id: str = CONTROL_ID,
                    surprise_acks: Iterable[str] = (), in_space: Iterable[str] | None = None) -> dict[str, dict]:
    """처리마다 {M, meet_rounds, F, last, last_round, P, surprise, surprise_acked, control, rounds, in_space, eligible,
    surprise_pending, can_confirm, can_finalize}(설계 8.6절 기호).

    - M: counts_toward_meeting인 MEETS 차수 수(서로 다른 차수, 연속 불요). F: FAILS 이력(소급 판정 포함).
    - surprise: 최근 차수 판정에 SURPRISE가 있었는가. surprise_acks에 있으면 연구원이 확인한 것이다.
    - in_space: 탐색 공간 안 처리 ID(고정 설정값이 0차수와 같고 D 차원만 바뀐 처리, `space.in_space_ids`).
      주면 그 밖의 처리(예: POSITIVE가 아닌 요인을 바꾼 C 조건)는 확정·확인 대상이 아니다(검토 stop-F3).
      None이면 제한하지 않는다.
    - eligible: 확정 자격. surprise_pending: SURPRISE만 빼면 자격이 있다(확인하면 확정 가능).
    - can_confirm: 측정한 탐색 공간 안 비대조군, ¬F, last ∈ {MEETS, BORDERLINE}(CONFIRM_ROUND 대상 조건,
      G0-5·예산은 따로).
    """
    acked = set(surprise_acks)
    space_ids = None if in_space is None else set(in_space)
    by: dict[str, list[AcceptanceEntry]] = {}
    for e in history:
        by.setdefault(e.treatment_id, []).append(e)
    out: dict[str, dict] = {}
    for tid in sorted(by):
        es = by[tid]
        rounds = sorted({e.round_no for e in es})
        per_round = {r: [e for e in es if e.round_no == r] for r in rounds}
        status = {r: _round_status(v) for r, v in per_round.items()}
        meet_rounds = [r for r in rounds if status[r] == "MEETS"
                       and all(e.counts_toward_meeting for e in per_round[r])]
        last_round = rounds[-1]
        last = status[last_round]
        F = any(e.status == "FAILS" for e in es)
        P = any(e.preregistered and e.role in ("INCUMBENT", "CONFIRM_TARGET") and e.status == "MEETS"
                and e.round_no >= 2 for e in es)
        surprise = any(e.surprise for e in per_round[last_round])
        is_ctl = tid == control_id
        ok_space = space_ids is None or tid in space_ids
        base_ok = (not is_ctl and ok_space and len(meet_rounds) >= m_req and last == "MEETS" and not F and P)
        eligible = base_ok and (not surprise or tid in acked)
        out[tid] = {"M": len(meet_rounds), "meet_rounds": meet_rounds, "F": F, "last": last,
                    "last_round": last_round, "P": P, "surprise": surprise, "surprise_acked": tid in acked,
                    "control": is_ctl, "rounds": rounds, "in_space": ok_space, "eligible": eligible,
                    "surprise_pending": base_ok and not eligible,
                    "can_confirm": (not is_ctl and ok_space and not F and last in ("MEETS", "BORDERLINE")),
                    "can_finalize": base_ok}
    return out


def incumbent_status(treatment_id: str | None, settings: dict[str, dict], *, control_id: str = CONTROL_ID) -> str:
    """현 최적 상태(4.4절): 비대조군 현 최적이 없으면 CONTROL, MEETS 1회 이상·FAILS 없음이면 CONFIRMABLE,
    그 밖은 PROVISIONAL."""
    if treatment_id is None or treatment_id == control_id:
        return "CONTROL"
    s = settings.get(treatment_id)
    if s is not None and s["M"] >= 1 and not s["F"]:
        return "CONFIRMABLE"
    return "PROVISIONAL"


def _best(tids: Iterable[str], pooled_D: dict[str, float | None]) -> str | None:
    """합동 바람직도(2차 추정)가 가장 큰 처리. 값이 없으면 가장 낮게 보고, 동률은 처리 ID 순."""
    def key(t):
        v = pooled_D.get(t)
        return (-(v if v is not None and math.isfinite(v) else -math.inf), t)
    tids = sorted(set(tids), key=key)
    return tids[0] if tids else None


def _cmp_get(c, name):
    return c.get(name) if isinstance(c, dict) else getattr(c, name)


def _cmp_result(comparisons, a: str, b: str) -> str | None:
    for c in comparisons:
        if (_cmp_get(c, "a_treatment"), _cmp_get(c, "b_treatment")) == (a, b):
            return _cmp_get(c, "result")
    return None


# ---------------------------------------------------------------- 4.4 현 최적

def initial_incumbent(entries: Iterable[AcceptanceEntry], qualified: Iterable[str],
                      desirability: dict[str, float | None], *, condition_of: dict[str, str] | None = None,
                      m_req: int = 2, control_id: str = CONTROL_ID) -> tuple[str | None, str, list[str]]:
    """2차수 첫 현 최적(4.4절): 4.1절 자격을 얻은 C 조건(qualified, 처리 ID) 가운데 FAILS가 없는 것에서
    (1) 소급 등급(MEETS > BORDERLINE > HELD), (2) 소급 단위 분석 바람직도, (3) condition_id 순으로 고른다.
    모두 FAILS(또는 없음)이면 (None, "CONTROL"). 돌려주는 값: (처리 ID | None, 상태, 추적 문장)."""
    entries = list(entries)
    settings = setting_summary(entries, m_req, control_id=control_id)
    cond = condition_of or {}
    pool = [t for t in sorted(set(qualified)) if t in settings and t != control_id and not settings[t]["F"]]
    trace = [f"자격 있는 C 조건 처리 {sorted(set(qualified))}, FAILS 없는 것 {pool}"]
    if not pool:
        trace.append("FAILS가 없는 자격 조건이 없다 → 현 최적은 대조군(CONTROL, 차수는 CTL·CAN·CAN2)")
        return None, "CONTROL", trace

    def key(t):
        d = desirability.get(t)
        return (-GRADE[settings[t]["last"]], -(d if d is not None and math.isfinite(d) else -math.inf),
                cond.get(t, t))
    best = sorted(pool, key=key)[0]
    st = incumbent_status(best, settings, control_id=control_id)
    trace.append(f"현 최적 {best}(소급 {settings[best]['last']}, 바람직도 {desirability.get(best)}) → {st}")
    return best, st, trace


def next_incumbent(current: str | None, status: str, round_results: dict[str, str], comparison,
                   pooled_D: dict[str, float | None], *, history: Iterable[AcceptanceEntry], m_req: int = 2,
                   control_id: str = CONTROL_ID, in_space: Iterable[str] | None = None,
                   incumbent_grade: str | None = None) -> tuple[str | None, str, list[str]]:
    """차수 k 판정 뒤 현 최적 갱신(4.4절, 위에서부터 처음 맞는 것). 동결된 판정만 쓴다.

    current: 지금 현 최적 처리 ID(None 또는 대조군 ID면 CONTROL), status: 지금 상태.
    round_results: {처리 ID: 이번 차수 합격 판정}, comparison: 이번 차수 비교(RoundComparison 또는 dict 목록),
    pooled_D: {처리 ID: 합동 바람직도(2차 추정)}, history: 이번 차수를 포함한 동결 판정 이력.
    in_space: 탐색 공간 안 처리 ID(`space.in_space_ids`). 주면 새 현 최적은 그 안에서만 고른다. 탐색 공간 밖
    요인을 바꾼 C 조건이 현 최적이 되면 다음 차수 설계가 RANGE 필터에 늘 걸리기 때문이다(검토 stop-F3).
    incumbent_grade: 현 최적이 이번 차수 판정(round_results)에 없을 때 규칙 2의 등급 비교에 쓸 현 최적 등급. 새 경로는
    동결된 작기별 판정 이력의 최신 판정을 넘긴다(현 최적은 보통 이번 작기에 없다). None이면 HELD(옛 경로 동작 그대로).
    1. 비대조군 현 최적이 이번 차수 FAILS(또는 FAILS 이력)면 강등: FAILS 이력이 없고 최근 판정이 MEETS·BORDERLINE인
       탐색 공간 안 측정 비대조군 가운데 합동 바람직도 최대, 없으면 CONTROL.
    2. 후보 대 현 최적 비교가 BETTER, 등급(후보) ≥ 등급(현 최적), 후보가 FAILS·HELD가 아니면 후보로 바꾼다.
    3. 현 최적이 CONTROL이면 대조군 대비 BETTER이고 FAILS·HELD가 아닌 후보 가운데 합동 바람직도 최대.
    4. 그 밖은 유지(교체 문턱 = 비교 BETTER의 확률 0.9와 ΔD ≥ 0.02, 예시).
    돌려주는 값: (새 현 최적 ID | None, 새 상태, 추적 문장)."""
    if status not in INCUMBENT_STATUSES:
        raise ValueError(f"알 수 없는 현 최적 상태: {status}")
    cur = None if current in (None, control_id) else current
    if (cur is None) != (status == "CONTROL"):
        raise ValueError("현 최적이 대조군인 것과 상태 CONTROL이 맞지 않는다")
    bad = [s for s in round_results.values() if s not in GRADE]
    if bad:
        raise ValueError(f"알 수 없는 합격 판정: {bad}")
    comparison = list(comparison or [])
    history = list(history)
    settings = setting_summary(history, m_req, control_id=control_id)
    space_ids = None if in_space is None else set(in_space)

    def _in(t: str) -> bool:
        return space_ids is None or t in space_ids

    cands = sorted(t for t in round_results if t not in (control_id, cur) and _in(t))
    trace = [f"현 최적 {cur or 'CONTROL'}({status}), 이번 차수 판정 {dict(sorted(round_results.items()))}"]
    if space_ids is not None:
        out_space = sorted(t for t in settings if not settings[t]["control"] and not _in(t))
        if out_space:
            trace.append(f"탐색 공간 밖 처리 {out_space}는 현 최적 후보에서 뺀다")

    def done(new, rule, why):
        st = incumbent_status(new, settings, control_id=control_id)
        trace.append(f"규칙 {rule}: {why} → 현 최적 {new or 'CONTROL'}({st})")
        return new, st, trace

    if cur is not None and (round_results.get(cur) == "FAILS" or settings.get(cur, {}).get("F")):
        pool = [t for t, s in settings.items() if not s["control"] and not s["F"] and s["last"] in ("MEETS", "BORDERLINE")
                and _in(t)]
        return done(_best(pool, pooled_D), 1, f"현 최적 {cur}가 FAILS(이력)라 강등, 후보군 {sorted(pool)}")
    if cur is not None:
        cur_grade = round_results.get(cur) or incumbent_grade or "HELD"
        if cur_grade not in GRADE:
            raise ValueError(f"알 수 없는 현 최적 등급: {cur_grade}")
        if cur not in round_results and incumbent_grade is not None:
            trace.append(f"현 최적 {cur}는 이번 차수에 없어 등급은 동결된 작기별 판정의 최신 값 {cur_grade}로 비교한다")
        ok = [c for c in cands if _cmp_result(comparison, c, cur) == "BETTER"
              and round_results[c] not in ("FAILS", "HELD")
              and GRADE[round_results[c]] >= GRADE[cur_grade]]
        if ok:
            return done(_best(ok, pooled_D), 2, f"현 최적 대비 BETTER이고 등급이 같거나 높은 후보 {ok}")
    else:
        ok = [c for c in cands if _cmp_result(comparison, c, control_id) == "BETTER"
              and round_results[c] not in ("FAILS", "HELD")]
        if ok:
            return done(_best(ok, pooled_D), 3, f"대조군 대비 BETTER이고 FAILS·HELD가 아닌 후보 {ok}")
    return done(cur, 4, "교체 조건을 채우는 후보가 없어 유지")


# ---------------------------------------------------------------- 8.6 예산

def measured_meets(history: Iterable[AcceptanceEntry]) -> list[str]:
    """G0-4를 통과한(충족 차수로 세는) MEETS 판정이 있는 처리 ID. MEETS는 그 차수 향 거리 구간 상한이
    aroma_distance_max 이하였다는 뜻이므로, 하나라도 있으면 목표 거리는 실측으로 도달한 것이다(G0-5, 검토 stop-F1)."""
    return sorted({e.treatment_id for e in history if e.status == "MEETS" and e.counts_toward_meeting})


def budget_inputs(d_input: StageDInput, *, runs_started: int, rounds_designed: int, today: str | None = None,
                  gcms_samples_per_run: int | None = None) -> dict:
    """`evaluate`의 budget 입력을 d_input에서 만든다. runs_started = 시작한 D 작기 수(중도 실패 포함),
    rounds_designed = DESIGN을 승인한 D 차수 수, today = 평가일(ISO 날짜, 납기가 있으면 필요),
    gcms_samples_per_run = 측정 절차서에 따른 작기당 계획 시료 수(시료 상한이 있으면 필요)."""
    out = {"max_runs": d_input.max_runs, "runs_started": int(runs_started), "max_rounds": d_input.max_rounds,
           "rounds_designed": int(rounds_designed), "deadline": d_input.deadline, "today": today,
           "run_cycle_days": d_input.run_cycle_days, "gcms_turnaround_days": d_input.gcms_turnaround_days,
           "analysis_days": d_input.analysis_days, "e_stage_days": d_input.e_stage_days,
           "report_days": d_input.report_days}
    if d_input.gcms_samples_max is not None:
        out.update(gcms_samples_max=d_input.gcms_samples_max, gcms_samples_per_run=gcms_samples_per_run)
    return out


def _budget(b: dict) -> dict:
    """B_rem, R_rem과 시료·납기 조건(3.5절, 계산값은 DERIVED). 납기가 있으면 다음 차수 종료 예정일이
    납기 − E 기간 − 보고 기간 이하여야 그 차수를 열 수 있다(탐색 3작기, 확인 2작기)."""
    need = ("max_runs", "runs_started", "max_rounds", "rounds_designed")
    if any(k not in b for k in need):
        raise ValueError(f"예산 입력에 {need}가 필요하다")
    if b["max_runs"] is None or b["max_rounds"] is None:
        # None(상한 없음)은 새 경로(PAIRED_COMBO)에서만 쓴다. 새 경로는 이 함수를 쓰지 않는다
        raise ValueError("옛 경로 정지 규칙에는 작기·차수 상한(max_runs·max_rounds)이 필요하다(None은 새 경로 전용)")
    B_rem = int(b["max_runs"]) - int(b["runs_started"])
    R_rem = int(b["max_rounds"]) - int(b["rounds_designed"])
    out = {"B_rem": B_rem, "R_rem": R_rem, "R_rem_explore": R_rem, "R_rem_confirm": R_rem,
           "max_runs": int(b["max_runs"]), "runs_started": int(b["runs_started"]),
           "max_rounds": int(b["max_rounds"]), "rounds_designed": int(b["rounds_designed"]),
           "deadline": b.get("deadline"), "source": "DERIVED", "is_example": True}
    if b.get("gcms_samples_max") is not None:
        per_run = b.get("gcms_samples_per_run")
        if type(per_run) is not int or per_run < 1:
            raise ValueError("GC-MS 시료 상한이 있으면 양의 정수 gcms_samples_per_run이 필요하다")
        # 시작한 D 작기는 계획량을 배정한 것으로 센다. 분석 결측으로 시료 예산을 되돌리지 않는다.
        used = out["runs_started"] * per_run
        remaining = b["gcms_samples_max"] - used
        out.update(gcms_samples_max=b["gcms_samples_max"], gcms_samples_per_run=per_run,
                   gcms_samples_used=used, gcms_samples_remaining=remaining,
                   gcms_samples_explore=EXPLORE_RUNS * per_run, gcms_samples_confirm=CONFIRM_RUNS * per_run)
        if remaining < out["gcms_samples_explore"]:
            out["R_rem_explore"] = 0
        if remaining < out["gcms_samples_confirm"]:
            out["R_rem_confirm"] = 0
    if b.get("deadline"):
        if not b.get("today"):
            raise ValueError("납기가 있으면 평가일(today)이 필요하다")
        dl, today = date.fromisoformat(b["deadline"]), date.fromisoformat(b["today"])
        tail = int(b.get("gcms_turnaround_days", 14)) + int(b.get("analysis_days", 7))
        cycle = int(b.get("run_cycle_days", 57))
        latest = dl - timedelta(days=int(b.get("e_stage_days", 135)) + int(b.get("report_days", 14)))
        ends = {"explore": today + timedelta(days=EXPLORE_RUNS * cycle + tail),
                "confirm": today + timedelta(days=CONFIRM_RUNS * cycle + tail)}
        out.update(today=b["today"], latest_round_end=latest.isoformat(),
                   explore_end=ends["explore"].isoformat(), confirm_end=ends["confirm"].isoformat())
        if ends["explore"] > latest:
            out["R_rem_explore"] = 0
        if ends["confirm"] > latest:
            out["R_rem_confirm"] = 0
    return out


# ---------------------------------------------------------------- 8.6 정지 규칙

def _stagnation_count(history: list[AcceptanceEntry], k: int) -> int:
    """k차수부터 거꾸로, 후보 비교가 모두 WORSE·UNDETERMINED인(HELD 아님) 연속 D 차수 수."""
    n = 0
    for r in range(k, 1, -1):
        cmps = [e.comparison for e in history if e.round_no == r and e.role == "CANDIDATE"]
        if cmps and all(c in ("WORSE", "UNDETERMINED") for c in cmps):
            n += 1
        else:
            break
    return n


def evaluate(history: Iterable[AcceptanceEntry], registry: Iterable[TreatmentRecord], incumbent: dict, model: dict,
             budget: dict, gates: dict, spec: StopRuleSpec, m_req: int, *, after_round: int,
             control_id: str = CONTROL_ID, surprise_acks: Iterable[str] = (),
             in_space: Iterable[str] | None = None) -> StopEvaluation:
    """정지 규칙 평가(8.6절). after_round = k(C 소급 판정 뒤면 1), 결과는 NEXT_ROUND v(k+1)의 기본값이다.

    incumbent: {"treatment_id": str | None, "status": CONFIRMABLE|PROVISIONAL|CONTROL}(4.4절 갱신 뒤 I).
    model: {"status": OK|NO_CANDIDATE|MODEL_FAILED|NOT_RUN(후보 선택 결과), "pf_star", "pf_star_prev"(직전 평가의 pf*),
            "max_mean_improvement", "mde_D", "pooled_D": {처리 ID: 2차 추정 바람직도}, "requires_ack": [CONTINUE 때 확인할
            후보 플래그]}. 빠진 값은 None으로 본다.
    budget: `budget_inputs`의 결과. gates: {"blocked": [규칙 0 사유](승인 사슬 무효·STALE·원장 실패·열린 이상 사건·
            잠그지 않은 작기), "d_floor", "aroma_distance_max"(필수), "no_factor"(D 요인 0개), "g0_4"(정보),
            "plant_level_dependent": [요인 코드](v2 CONTINUE 확인 필요), "d_floor_infimum"(정보, 참 하한),
            "safety_rule_ids": [부작용 규칙 ID](있으면 검사. 비었으면 SAFETY_RULES_MISSING 확인을 요구),
            "safety_rules_changed": [작물 양식에서 빠졌거나 조건이 바뀐 규칙 ID](있으면 SAFETY_RULES_MISSING 확인을 요구)}.
    surprise_acks: 연구원이 SURPRISE_ON_FINALIST로 확인한 처리 ID.
    in_space: 탐색 공간 안 처리 ID(`setting_summary` 참고). None이면 제한하지 않는다.
    돌려주는 StopEvaluation의 gates에는 계산한 "G0-5"(d_floor ≤ 상한 또는 실측 MEETS 있음), "G0-5_d_floor"(d_floor ≤
    상한), "G0-5_measured"(실측 MEETS 처리), "candidate"(후보 있음)가 더해지고, settings[s]에는
    can_confirm·can_finalize가 있다(`allowed_options`·`check_choice`가 쓴다).

    G0-5와 실측(검토 stop-F1·stats-D-STAT-02): d_floor는 LOD_BOUND를 전체 C·D 시료의 검출 비율로 정하고 나머지 목표
    성분이 목표 비율을 지킨다고 본 기준 거리이며 하한이 아니다. 그래서 G0-4를 통과한(충족 차수로 세는) MEETS 판정이
    하나라도 있으면(MEETS는 그 차수 거리 구간 상한 ≤ aroma_distance_max를 뜻한다) 목표 거리는 실측으로 도달했으므로
    G0-5를 통과로 둔다. 그러면 Eligible 처리의 확정(규칙 2·5)과 확인 차수가 d_floor에 막히지 않는다.

    규칙 순서(설계 8.6절)의 예외(검토 stop-F8): D 요인이 0개면 규칙 1보다 앞서 STOP(NO_CONFIRMED_FACTOR)을
    권고한다(설계 4.1절·11장 #23). 규칙 1의 사유는 추적에만 남긴다."""
    history = list(history)
    reg_ids = {t.treatment_id for t in registry}
    unknown = sorted({e.treatment_id for e in history} - reg_ids)
    if unknown:
        raise ValueError(f"등록부에 없는 처리의 판정: {unknown}")
    if after_round < 1:
        raise ValueError("after_round는 1 이상이다")
    if "aroma_distance_max" not in gates:
        raise ValueError("gates에 aroma_distance_max가 필요하다")
    k = int(after_round)
    st = spec
    settings = setting_summary(history, m_req, control_id=control_id, surprise_acks=surprise_acks,
                               in_space=in_space)
    inc_id = incumbent.get("treatment_id")
    inc_id = None if inc_id in (None, control_id) else inc_id
    inc_status = incumbent.get("status") or incumbent_status(inc_id, settings, control_id=control_id)
    if inc_status not in INCUMBENT_STATUSES or (inc_id is None) != (inc_status == "CONTROL"):
        raise ValueError(f"현 최적 입력이 맞지 않는다: {incumbent}")
    if inc_id is not None and inc_id not in reg_ids:
        raise ValueError(f"등록부에 없는 현 최적: {inc_id}")
    pooled_D = dict(model.get("pooled_D") or {})
    b = _budget(budget)
    trace: list[str] = []
    if "gcms_samples_max" in b:
        trace.append(f"GC-MS 시료 상한 {b['gcms_samples_max']}개, 시작한 D 작기에 {b['gcms_samples_used']}개 배정, "
                     f"잔여 {b['gcms_samples_remaining']}개 (탐색 {b['gcms_samples_explore']}개, "
                     f"확인 {b['gcms_samples_confirm']}개 필요)")

    # 게이트와 모형 입력
    blocked = [str(x) for x in (gates.get("blocked") or [])]
    d_floor, dmax = gates.get("d_floor"), float(gates["aroma_distance_max"])
    g05_floor = d_floor is None or d_floor <= dmax
    if d_floor is None:
        trace.append("d_floor를 계산할 수 없어(목표 성분 2개 미만 등) G0-5는 통과로 둔다")
    # 실측 MEETS(그 차수 거리 구간 상한 ≤ 상한값)가 있으면 목표 거리는 도달한 것이다(검토 stop-F1)
    measured = measured_meets(history)
    g05 = g05_floor or bool(measured)
    if not g05_floor:
        inf = gates.get("d_floor_infimum")
        trace.append(f"G0-5: d_floor {d_floor:.4g}(LOD_BOUND 성분은 대체값, 나머지 목표 성분은 목표 비율 유지) > 상한 "
                     f"{dmax}" + (f", 참 하한 {inf:.4g}(나머지 목표 성분을 함께 옮길 때)" if inf is not None else ""))
        if measured:
            trace.append(f"G0-5: 실측 MEETS 처리 {measured}가 있어 목표 거리는 실측으로 도달했다 → G0-5 통과로 둔다")
    no_factor = bool(gates.get("no_factor"))
    candidate = (model.get("status") == "OK") and not no_factor
    pf, pf_prev = model.get("pf_star"), model.get("pf_star_prev")
    mmi, mde = model.get("max_mean_improvement"), model.get("mde_D")
    gates_c = {**gates, "blocked": blocked, "G0-5": g05, "G0-5_d_floor": g05_floor, "G0-5_measured": measured,
               "candidate": candidate, "no_factor": no_factor, "model_status": model.get("status")}

    # 정체 g
    stag_n = _stagnation_count(history, k) if k >= 2 else 0
    thr = max(st.delta_min, st.mde_fraction * mde) if mde is not None else st.delta_min
    flat = mmi is not None and mmi < thr
    g = k >= 2 and stag_n >= st.stagnation_rounds and flat
    trace.append(f"정체: 차수 {k}, 비교 정체 연속 {stag_n}(필요 {st.stagnation_rounds}), 개선 평균 최대 {mmi} 대 "
                 f"문턱 {thr:.4g}(= max({st.delta_min}, {st.mde_fraction} × MDE {mde})) → {g}")

    eligible = sorted((t for t, s in settings.items() if s["eligible"]),
                      key=lambda t: (-(pooled_D.get(t) if pooled_D.get(t) is not None else -math.inf), t))
    e_star = eligible[0] if eligible else None
    s_inc = settings.get(inc_id) if inc_id else None
    # I_conf(설계 8.6절 표는 "M(I) = 요구 차수 − 1")를 "M(I) ≥ 요구 차수 − 1이고 I ∉ Eligible"로 넓혔다.
    # M(I)가 요구 차수에 닿았는데도 Eligible이 아닌 현 최적(사전 등록 재현 P가 없거나 SURPRISE 확인 대기)도 사전 등록
    # 확인 차수 한 번이면 확정할 수 있으므로 STOP(BUDGET) 대신 CONFIRM_ROUND를 권고한다(검토 stop-F7, 설계 8.6절 갱신).
    I_conf = bool(s_inc and not s_inc["eligible"] and s_inc["last"] == "MEETS" and s_inc["can_confirm"]
                  and s_inc["M"] >= m_req - 1)

    rule1_code = None
    if not g05:
        rule1_code = "UNREACHABLE_FLOOR"
    elif pf is not None and pf < st.p_meet_adjust:
        rule1_code = "NO_FEASIBLE"
    elif pf is not None and pf_prev is not None and pf < st.p_meet_low and pf_prev < st.p_meet_low:
        rule1_code = "LOW_FEASIBLE_TWICE"
    if no_factor and rule1_code is not None:
        trace.append(f"D 요인이 0개라 규칙 1({rule1_code})보다 STOP(NO_CONFIRMED_FACTOR)을 앞세운다(설계 4.1절). "
                     "목표 조정은 허용 옵션 ADJUST_TARGET으로 고를 수 있다")
    explore_ok = b["B_rem"] >= EXPLORE_RUNS and b["R_rem_explore"] >= 1
    confirm_ok = b["B_rem"] >= CONFIRM_RUNS and b["R_rem_confirm"] >= 1
    # D 요인이 0개면(4.1절) 목표 조정·확정·확인·계속을 권고하지 않는다(권고는 STOP, 허용 옵션은 STOP·ADJUST_TARGET뿐)
    conds = {
        0: bool(blocked),
        1: rule1_code is not None and not no_factor,
        2: not no_factor and inc_id is not None and inc_id in eligible,
        3: explore_ok and not g and candidate,
        4: not no_factor and I_conf and confirm_ok,
        5: not no_factor and bool(eligible),
        6: True,
    }
    rules = [
        StopRuleCheck(rule=0, inputs={"blocked": blocked}, thresholds={}, result=conds[0]),
        StopRuleCheck(rule=1, inputs={"d_floor": d_floor, "measured_meets": measured, "pf_star": pf,
                                      "pf_star_prev": pf_prev, "no_factor": no_factor},
                      thresholds={"aroma_distance_max": dmax, "p_meet_adjust": st.p_meet_adjust,
                                  "p_meet_low": st.p_meet_low}, result=conds[1]),
        StopRuleCheck(rule=2, inputs={"incumbent": inc_id, "eligible": eligible},
                      thresholds={"rounds_meeting_required": m_req}, result=conds[2]),
        StopRuleCheck(rule=3, inputs={"B_rem": b["B_rem"], "R_rem_explore": b["R_rem_explore"], "stagnation": g,
                                      "candidate": candidate, "model_status": model.get("status")},
                      thresholds={"B_rem_min": EXPLORE_RUNS, "R_rem_min": 1}, result=conds[3]),
        StopRuleCheck(rule=4, inputs={"I_conf": I_conf, "B_rem": b["B_rem"], "R_rem_confirm": b["R_rem_confirm"]},
                      thresholds={"B_rem_min": CONFIRM_RUNS, "R_rem_min": 1,
                                  "M_min": m_req - 1}, result=conds[4]),
        StopRuleCheck(rule=5, inputs={"eligible": eligible, "e_star": e_star}, thresholds={}, result=conds[5]),
        StopRuleCheck(rule=6, inputs={}, thresholds={}, result=True),
    ]
    fired = next(r for r in range(7) if conds[r])
    target, finalist = None, None
    if fired == 0:
        rec, code = None, "BLOCKED"
        trace.append(f"규칙 0: {blocked} → 권고 없음(검수지를 만들지 않는다)")
    elif fired == 1:
        rec, code = "ADJUST_TARGET", rule1_code
    elif fired == 2:
        rec, code, target, finalist = "FINALIZE", "GOAL_MET", inc_id, inc_id
    elif fired == 3:
        rec, code = "CONTINUE", "CONTINUE"
        if e_star:
            finalist = e_star
            trace.append(f"Eligible {eligible}가 있어 {e_star}를 예비 확정 후보로 기록한다")
    elif fired == 4:
        rec, code, target = "CONFIRM_ROUND", "CONFIRM_INCUMBENT", inc_id
    elif fired == 5:
        rec, target, finalist = "FINALIZE", e_star, e_star
        code = ("CONFIRMED_AT_STAGNATION" if g else
                "CONFIRMED_AT_CAP" if not explore_ok else "CONFIRMED_NO_CANDIDATE")
        trace.append("더 나은 처리는 확인하지 못했다(사유를 남긴다)")
    else:
        rec = "STOP"
        code = ("NO_CONFIRMED_FACTOR" if no_factor else "STAGNATION" if g else
                "BUDGET" if not explore_ok else "NO_CANDIDATE")
        ctl = settings.get(control_id)
        if ctl and ctl["last"] == "MEETS":
            trace.append("관행 조건(대조군)이 합격 기준을 충족했다. 더 나은 처리는 확인하지 못했다")
    if fired != 0:
        trace.append(f"규칙 {fired}: 권고 {rec}({code})" + (f", 대상 {target}" if target else ""))
    held = sorted(t for t, s in settings.items() if s["last"] == "HELD")
    if held:
        trace.append(f"경고: 최근 판정이 HELD인 처리 {held}(MEETS를 쌓지 못한다)")
    requires = [f for f in (model.get("requires_ack") or []) if isinstance(f, str)]
    if k == 1 and gates.get("plant_level_dependent"):
        requires.append(PLANT_LEVEL_DEPENDENT)
        trace.append(f"C 유의 효과가 단위 분석에서 0을 포함한 요인 {gates['plant_level_dependent']}: "
                     "CONTINUE를 고르면 확인(flag_acks)이 필요하다")
    if any(s["surprise_pending"] for s in settings.values()):
        requires.append(SURPRISE_ON_FINALIST)
    if "safety_rule_ids" in gates and not gates.get("safety_rule_ids"):
        requires.append(SAFETY_RULES_MISSING)
        trace.append("경고: 부작용 규칙(safety_rules)이 비어 있어 SAFETY 필터가 꺼져 있다. CONTINUE·CONFIRM_ROUND를 "
                     "고르면 확인(flag_acks, 사유)이 필요하다")
    elif gates.get("safety_rules_changed"):
        requires.append(SAFETY_RULES_MISSING)
        trace.append(f"경고: 작물 양식의 부작용 규칙 {list(gates['safety_rules_changed'])}이 D 입력에서 빠졌거나 조건이 "
                     "바뀌어 SAFETY 필터가 약해졌을 수 있다. CONTINUE·CONFIRM_ROUND를 고르면 확인(flag_acks, 사유)이 필요하다")
    requires = sorted(set(requires))
    ev = StopEvaluation(
        after_round=k, budget=b, gates=gates_c, settings=settings, eligible=eligible, incumbent_id=inc_id,
        incumbent_status=inc_status, finalist_id=finalist, stagnation=g if k >= 2 else None, mde_D=mde,
        pf_star=pf, rules=rules, recommendation=rec, reason_code=code, target_treatment=target,
        allowed_options=[], requires_ack=requires, trace=trace)
    allowed = allowed_options(ev)
    if rec is not None and rec not in allowed:
        raise AssertionError(f"권고 {rec}가 허용 옵션 {allowed} 밖이다(정지 규칙 구현 오류)")
    return ev.model_copy(update={"allowed_options": allowed})


def allowed_options(ev: StopEvaluation) -> list[str]:
    """연구원이 고를 수 있는 메타 옵션(8.6절 표). 규칙 0(BLOCKED)이면 빈 목록이다.
    STOP·ADJUST_TARGET은 늘 가능하다. D 요인이 0개면 이 둘뿐이다. G0-5가 실패하면 CONTINUE·CONFIRM_ROUND·FINALIZE는 없다.
    CONTINUE: B_rem ≥ 3, R_rem ≥ 1(시료·납기 포함), 후보 있음. CONFIRM_ROUND: B_rem ≥ 2, R_rem ≥ 1, 대상 처리 있음.
    FINALIZE: Eligible(또는 SURPRISE 확인 대기) 처리가 있음."""
    if ev.recommendation is None:
        return []
    g, b = ev.gates, ev.budget
    opts = {"STOP", "ADJUST_TARGET"}
    if not g.get("no_factor") and g.get("G0-5", True):
        if g.get("candidate") and b["B_rem"] >= EXPLORE_RUNS and b["R_rem_explore"] >= 1:
            opts.add("CONTINUE")
        if b["B_rem"] >= CONFIRM_RUNS and b["R_rem_confirm"] >= 1 and any(
                s.get("can_confirm") for s in ev.settings.values()):
            opts.add("CONFIRM_ROUND")
        if any(s.get("can_finalize") for s in ev.settings.values()):
            opts.add("FINALIZE")
    return [o for o in META_OPTIONS if o in opts]


def _why_not(ev: StopEvaluation, option: str) -> str:
    g, b = ev.gates, ev.budget
    if g.get("no_factor"):
        return f"{option}: 확인된 D 요인이 없어(NO_CONFIRMED_FACTOR) STOP·ADJUST_TARGET만 고를 수 있다"
    if not g.get("G0-5", True):
        return f"{option}: G0-5 실패(d_floor > aroma_distance_max)라 허용하지 않는다(명세 H07)"
    if option in ("CONTINUE", "CONFIRM_ROUND") and "gcms_samples_max" in b:
        need = b["gcms_samples_explore" if option == "CONTINUE" else "gcms_samples_confirm"]
        if b["gcms_samples_remaining"] < need:
            return f"{option}: 남은 GC-MS 시료 예산 {b['gcms_samples_remaining']}개가 필요량 {need}개보다 적다"
    if option == "CONTINUE":
        if b["B_rem"] < EXPLORE_RUNS or b["R_rem_explore"] < 1:
            return (f"CONTINUE: 남은 작기 {b['B_rem']}(< {EXPLORE_RUNS}) 또는 남은 차수 {b['R_rem_explore']}"
                    "(< 1, 납기 포함)라 상한에서 계속할 수 없다")
        return "CONTINUE: 후보가 없다(NO_CANDIDATE·MODEL_FAILED)"
    if option == "CONFIRM_ROUND":
        if b["B_rem"] < CONFIRM_RUNS or b["R_rem_confirm"] < 1:
            return f"CONFIRM_ROUND: 남은 작기 {b['B_rem']}(< {CONFIRM_RUNS}) 또는 남은 차수 {b['R_rem_confirm']}(< 1)"
        return "CONFIRM_ROUND: 확인할 수 있는 처리(측정, 탐색 공간 안, FAILS 없음, 최근 MEETS·BORDERLINE)가 없다"
    if option == "FINALIZE":
        return "FINALIZE: Eligible 처리가 없다(서로 다른 차수 충족, 최근 MEETS, FAILS 없음, 사전 등록 재현)"
    return f"{option}: 허용 옵션이 아니다"


def check_choice(ev: StopEvaluation, option: str, target: str | None = None, reason: str | None = None,
                 acks: Iterable[dict] | None = None) -> dict:
    """연구원 선택 검사(8.6절). 위반이면 ValueError. 통과하면 {override_of_recommendation, required_acks}를 돌려준다.

    - 규칙 0(BLOCKED)이면 어떤 선택도 받지 않는다. 메타 옵션은 `allowed_options` 안이어야 한다
      (G0-5 실패 뒤 CONTINUE, 상한·납기에서 CONTINUE, 조건 밖 FINALIZE는 거부).
    - FINALIZE·CONFIRM_ROUND는 대상(meta_target)이 필요하고 각 조건(can_finalize, can_confirm)을 채워야 한다.
      그 밖의 옵션에 대상을 주면 거부한다.
    - 권고와 다르면(대상이 달라도) 사유가 필요하다.
    - CONTINUE면 requires_ack의 후보 플래그(CR-EXTRAP, SENSITIVE_CHOICE, v2의 PLANT_LEVEL_DEPENDENT,
      SAFETY_RULES_MISSING)마다, CONFIRM_ROUND면 SAFETY_RULES_MISSING(있을 때), SURPRISE 확인 대기 처리를
      FINALIZE하면 SURPRISE_ON_FINALIST에 flag_acks{flag, reason}이 필요하다. 확인 항목은 모두 사유가 있어야 한다."""
    if ev.recommendation is None:
        raise ValueError("정지 규칙 0(BLOCKED): 승인 사슬·원장·작기 상태를 먼저 바로잡아야 한다")
    if option not in META_OPTIONS:
        raise ValueError(f"알 수 없는 메타 옵션: {option}")
    if option not in allowed_options(ev):
        raise ValueError(_why_not(ev, option))
    ack_map: dict[str, str] = {}
    for a in acks or []:
        if not isinstance(a, dict) or not isinstance(a.get("flag"), str) or not a["flag"].strip():
            raise ValueError(f"플래그 확인 형식이 아니다: {a}")
        if not isinstance(a.get("reason"), str) or not a["reason"].strip():
            raise ValueError(f"플래그 확인 {a.get('flag')}에 사유가 필요하다")
        ack_map[a["flag"]] = a["reason"]
    if option in ("FINALIZE", "CONFIRM_ROUND"):
        if not isinstance(target, str) or not target:
            raise ValueError(f"{option}에는 대상 처리(meta_target)가 필요하다")
        s = ev.settings.get(target)
        if option == "FINALIZE" and not (s and s.get("can_finalize")):
            raise ValueError(f"FINALIZE({target}): Eligible이 아니다(서로 다른 차수 충족·최근 MEETS·FAILS 없음·"
                             "사전 등록 재현이 필요하다)")
        if option == "CONFIRM_ROUND" and not (s and s.get("can_confirm")):
            raise ValueError(f"CONFIRM_ROUND({target}): 측정한 탐색 공간 안 비대조군, FAILS 없음, 최근 MEETS·BORDERLINE이어야 "
                             "한다")
    elif target is not None:
        raise ValueError(f"{option}에는 대상 처리를 주지 않는다")
    override = option != ev.recommendation or (
        option in ("FINALIZE", "CONFIRM_ROUND") and target != ev.target_treatment)
    if override and not (isinstance(reason, str) and reason.strip()):
        raise ValueError(f"권고 {ev.recommendation}({ev.target_treatment})와 다른 선택에는 사유가 필요하다")
    need: list[str] = []
    if option == "CONTINUE":
        need = [f for f in ev.requires_ack if f != SURPRISE_ON_FINALIST]
    elif option == "CONFIRM_ROUND" and SAFETY_RULES_MISSING in ev.requires_ack:
        need = [SAFETY_RULES_MISSING]
    elif option == "FINALIZE" and ev.settings[target].get("surprise_pending"):
        need = [SURPRISE_ON_FINALIST]
    missing = [f for f in need if f not in ack_map]
    if missing:
        raise ValueError(f"{option}: 확인(flag_acks)이 필요한 플래그 {missing}")
    return {"override_of_recommendation": override, "required_acks": need}
