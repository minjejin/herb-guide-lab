"""E 단계 종합 판정(결정론). 구현 결정 docs/decisions/stage_e_paired.md 5장.

거짓 확정 방지: E_CONFIRMED는 아래 조건이 **모두** 참일 때만이다. 하나라도 거짓이면 REPORT_ONLY(보고서만)이고
조건부 생장 가이드는 없다. 연구원은 GUIDE_RELEASE에서 판정을 낮추기만 할 수 있다(`downgrade_only`).

1. E_RUN_MEETS: E 판정(M_P)에서 확정 조합이 MEETS. [결정 E1-b] 다시 기른 경우 E 작기들의 확정 조합 트레이를 한 집단으로
   합친 판정이다(이름은 옛 판정 파일과 맞추려고 그대로 둔다)
2. CUMULATIVE_MEETS: [결정 E3] final_rule이 E_RUN_AND_CUMULATIVE일 때만 — 누적 판정도 MEETS
3. REFERENCE_OK: 합친 기준 자료 보류(HOLD_REFERENCE) 없음 + 기준 자료 구성 해시 = DESIGN 승인 때 동결한 값
4. SENSORY_GATE: 관능이 관문이면 PASS(정보 역할이면 늘 참)
5. CHAIN_VALID: 승인 사슬(DESIGN, DATA_LOCK, 관능 자료 해시)이 유효
6. SETPOINT_HASH: 내보낸 설정 파일의 확정 조합 설정값 해시 = D 인계 finalist_setpoints 해시
7. MEETS_COUNT: [결정 E3-a] 충족 작기 수 ≥ 목적 양식 rounds_meeting_required(합친 E 판정은 1회로 센다)

GUIDE_RELEASE 선택: 확정이면 RELEASE·REPORT_ONLY, 아니면 REPORT_ONLY. [결정 E1-b] E 판정이 보류(HELD)이고 다시 기르기를
허용할 때(`regrow_allowed`)만 REGROW도 고를 수 있다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

from herb_ai.domain.review import GUIDE_RELEASE_OPTIONS, REGROW_OPTION, RELEASE_OPTIONS
from herb_ai.domain.round_e import EGateResult, EProvisional, EVerdict, SensoryResult


class VerdictError(ValueError):
    """판정 규칙을 적용할 수 없다."""


def meets_count(e_meets: bool, d_meets: int, provisional: EProvisional) -> int:
    """[결정 E3-a] 연구원 확정(2026-12-14): True면 D 작기별 충족 횟수 + E 판정 1, False면 E 판정 하나만 센다.
    [결정 E1-b]로 E 작기를 합쳐 판정해도 E 판정은 1회로 센다."""
    return (int(d_meets) if provisional.count_d_runs_toward_required else 0) + (1 if e_meets else 0)


def decide(gate: EGateResult, sensory: SensoryResult, *, frozen_reference_hash: str, chain_ok: bool,
           chain_problems: list[str], setpoint_hash_ok: bool, d_meets_count: int, rounds_meeting_required: int,
           provisional: EProvisional, n_e_runs: int = 1) -> EVerdict:
    """n_e_runs: 합쳐 판정한 E 작기 수([결정 E1-b], 기본 1)."""
    rule = provisional.final_rule                            # [결정 E3] 연구원 확정(2026-12-14)
    if rule == "CUMULATIVE":
        raise VerdictError("final_rule CUMULATIVE는 E 작기 자료만으로 확정한다는 원칙과 맞지 않아 쓰지 않는다")
    acc = (gate.cfm or {}).get("acceptance") or "HELD"
    e_meets = acc == "MEETS"
    cond: dict[str, bool] = {"E_RUN_MEETS": e_meets}
    reasons: list[str] = []
    if not e_meets:
        what = "E 작기 판정" if n_e_runs <= 1 else f"E 판정(E 작기 {n_e_runs}개 합침)"
        reasons.append(f"{what}이 {acc}다" + (f"({gate.cfm.get('hold_reason')})"
                                                   if gate.cfm and gate.cfm.get("hold_reason") else ""))
    if rule == "E_RUN_AND_CUMULATIVE":
        cum = (gate.cumulative or {}).get("acceptance")
        cond["CUMULATIVE_MEETS"] = cum == "MEETS"
        if cum != "MEETS":
            reasons.append(f"누적 판정이 {cum}다")
    ref_ok = gate.reference_hold is None and gate.reference_ok and gate.reference_hash == frozen_reference_hash
    cond["REFERENCE_OK"] = ref_ok
    if not ref_ok:
        reasons.append("합친 기준 자료: " + (gate.reference_hold or "구성 해시가 DESIGN 승인 때 동결한 값과 다르다"))
    sens_ok = sensory.role == "INFO" or sensory.status == "PASS"
    cond["SENSORY_GATE"] = sens_ok
    if not sens_ok:
        reasons.append(f"관능 관문 {sensory.status}: " + "; ".join(sensory.reasons[-2:]))
    cond["CHAIN_VALID"] = bool(chain_ok)
    if not chain_ok:
        reasons.append(f"승인 사슬 문제: {chain_problems}")
    cond["SETPOINT_HASH"] = bool(setpoint_hash_ok)
    if not setpoint_hash_ok:
        reasons.append("내보낸 설정 파일의 확정 조합 설정값이 D 인계 설정값과 다르거나 내보낸 기록과 다르다")
    count = meets_count(e_meets, d_meets_count, provisional)
    cond["MEETS_COUNT"] = count >= int(rounds_meeting_required)
    if not cond["MEETS_COUNT"]:
        reasons.append(f"충족 작기 수 {count} < 필요 수 {rounds_meeting_required}"
                       f"(D 작기 포함 여부 {provisional.count_d_runs_toward_required}, [결정 E3-a])")
    outcome = "E_CONFIRMED" if all(cond.values()) else "REPORT_ONLY"
    return EVerdict(outcome=outcome, conditions=cond, reasons=reasons, e_acceptance=acc,
                    sensory_status=sensory.status, d_meets_count=int(d_meets_count),
                    rounds_meeting_required=int(rounds_meeting_required), final_rule=rule, n_e_runs=int(n_e_runs))


def regrow_allowed(verdict: EVerdict, provisional: EProvisional, *, n_e_runs: int, final: bool) -> tuple[bool, str]:
    """[결정 E1-b] 연구원 확정(2026-12-14): REGROW를 고를 수 있는가와 그 사유.
    E 판정이 보류(HELD)이고, regrow_on_hold가 RESEARCHER_CHOICE이고, E 단계가 끝나지 않았고, E 작기 수가
    [임시 결정 E1-b-cap] 상한(regrow_max_e_runs, 예시값)보다 작을 때만이다. FAILS·BORDERLINE·다른 조건 미충족은 보고서만."""
    if final:
        return False, "GUIDE_RELEASE를 승인해 E 단계가 끝났다"
    if provisional.regrow_on_hold != "RESEARCHER_CHOICE":
        return False, f"regrow_on_hold가 {provisional.regrow_on_hold}다(보고서만)"
    if verdict.outcome == "E_CONFIRMED" or verdict.e_acceptance != "HELD":
        return False, f"E 판정이 {verdict.e_acceptance}다(다시 기르기는 판정 보류(HELD)일 때만)"
    if int(n_e_runs) >= int(provisional.regrow_max_e_runs):
        return False, (f"E 작기 수 {n_e_runs}가 상한 {provisional.regrow_max_e_runs}에 이르렀다"
                       "([임시 결정 E1-b-cap], 예시값)")
    return True, "E 판정이 보류(HELD)라 연구원이 보고서만 또는 다시 기르기를 고른다([결정 E1-b])"


def allowed_options(verdict: EVerdict, regrow: bool = False) -> list[str]:
    """GUIDE_RELEASE에서 고를 수 있는 선택. 확정이 아니면 보고서만(regrow가 참이면 REGROW도)."""
    if verdict.outcome == "E_CONFIRMED":
        return list(RELEASE_OPTIONS)
    return ["REPORT_ONLY"] + ([REGROW_OPTION] if regrow else [])


def downgrade_only(verdict: EVerdict, option: str | None, regrow: bool = False) -> str:
    """연구원 선택 검사: 낮추기만 허용한다. REGROW는 regrow(= `regrow_allowed`)가 참일 때만. 돌려주는 값은 실제로 적용할
    선택."""
    if option not in GUIDE_RELEASE_OPTIONS:
        raise VerdictError(f"meta_option은 {' / '.join(GUIDE_RELEASE_OPTIONS)} 가운데 하나다")
    if option == "RELEASE" and verdict.outcome != "E_CONFIRMED":
        raise VerdictError(f"Python 판정이 {verdict.outcome}라 RELEASE를 고를 수 없다(연구원은 판정을 낮추기만 한다)")
    if option == REGROW_OPTION and not regrow:
        raise VerdictError("REGROW(다시 기르기)는 E 판정이 보류(HELD)이고 regrow_on_hold가 RESEARCHER_CHOICE이며 E 단계가 "
                           "끝나지 않았고 E 작기 수 상한 안일 때만 고를 수 있다([결정 E1-b])")
    return option
