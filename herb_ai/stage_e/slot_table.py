"""S14 보고서·S15 생장 가이드 설명문의 슬롯 값 표(결정론). 구현 결정 docs/decisions/stage_e_paired.md 7장.

결과 문서의 숫자는 이 표에서만 온다. 에이전트3은 `{{q:키}}`(숫자), `{{v:키}}`(상태·ID 같은 값), `{{c:키}}`(근거 ID
목록) 슬롯만 쓰고 숫자를 직접 쓰지 않는다. 슬롯 채우기는 `herb_ai.reporting.render`가 한다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import re
from typing import Mapping

from herb_ai.domain.guide import GrowthGuide
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round_e import EGateResult, EVerdict, SensoryResult
from herb_ai.stage_e.guide import METRICS

KEY_OK = re.compile(r"^[A-Za-z0-9_.\-]{1,60}$")


def _num(x) -> str | None:
    if x is None:
        return None
    return f"{float(x):.4g}"


# 설정값 변수의 표시 이름(단위 포함). 변수 키·단위에 숫자가 들어 있어(예: m2, co2) 에이전트3이 직접 쓰면
# 슬롯 밖 숫자 검사(LITERAL_NUMBER)에 걸린다. 그래서 이름도 값 슬롯(v:setpoint_<키>_label)으로 준다(E 실제 API 시험 2026-12-14).
VARIABLE_LABELS = {
    "ppfd_umol_m2_s": "광량(PPFD, μmol m⁻² s⁻¹)", "photoperiod_h": "광주기(시간)", "far_red_ratio": "원적색 비율",
    "air_temp_day_c": "낮 기온(℃)", "air_temp_night_c": "밤 기온(℃)", "rh_pct": "상대습도(%)",
    "co2_ppm": "이산화탄소 농도(ppm)", "ec_ms_cm": "양액 전기전도도(mS/cm)", "ph": "양액 pH",
}


def _key(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.\-]", "_", str(s))[:60]


def slot_values(*, verdict: EVerdict, gate: EGateResult, sensory: SensoryResult, form: PurposeForm,
                handoff: Mapping, guide: GrowthGuide | None, mode: str, lock_ids: list[str],
                design_id: str, design_ids: list[str] | None = None, regrows: list[dict] | None = None
                ) -> dict[str, str]:
    """슬롯 키("q:..."/"v:..."/"c:...") → 표시 문자열. 값이 없는 슬롯은 넣지 않는다(쓰면 슬롯 검사에서 걸린다).
    [결정 E1-b] E 작기를 합쳐 판정했으면(gate.e_runs가 둘 이상) 합친 작기 수·작기 번호와, 다시 기르기 기록(regrows:
    [{attempt, run_no, e_acceptance, hold_reason, review_id}])마다 그 작기의 판정·보류 사유 슬롯을 더한다.
    design_ids: 합친 E 작기들의 설계 ID(없으면 design_id 하나)."""
    out: dict[str, str] = {}

    def q(k: str, x) -> None:
        s = _num(x)
        if s is not None:
            out[f"q:{_key(k)}"] = s

    def v(k: str, x) -> None:
        if x is not None:
            out[f"v:{_key(k)}"] = str(x)

    def c(k: str, ids) -> None:
        ids = sorted({str(i) for i in ids or []})
        if ids:
            out[f"c:{_key(k)}"] = ", ".join(ids)

    v("mode", mode)
    v("outcome", verdict.outcome)
    v("e_acceptance", verdict.e_acceptance)
    v("final_rule", verdict.final_rule)
    v("finalist_id", handoff.get("finalist_id"))
    v("design_id", design_id)
    v("sensory_status", sensory.status)
    v("sensory_role", sensory.role)
    v("reference_hold", gate.reference_hold or "없음")
    for name, ok in verdict.conditions.items():
        v(f"cond_{name}", "충족" if ok else "미충족")
    q("run_no", gate.run_no)
    q("d_meets_count", verdict.d_meets_count)
    q("rounds_required", verdict.rounds_meeting_required)
    a = form.acceptance
    q("criteria_aroma_distance_max", a.aroma_distance_max)
    q("criteria_intensity_min_ratio", a.intensity_min_ratio)
    q("criteria_yield_min", a.yield_min_g_per_plant)
    for name, (key, _) in METRICS.items():
        iv = (gate.cfm or {}).get(key) or {}
        for part in ("mean", "lo", "hi"):
            q(f"e_{name}_{part}", iv.get(part))
        e = gate.expected.get(name) or {}
        for part in ("point", "lo", "hi"):
            q(f"expected_{name}_{part}", e.get(part))
    for o, iv in sorted((gate.e_control_vs_reference or {}).items()):
        for part in ("mean", "lo", "hi"):
            q(f"ctl_vs_ref_{o}_{part}", (iv or {}).get(part))
    if sensory.quality_diff is not None:
        for part in ("mean", "lo", "hi"):
            q(f"sensory_quality_{part}", getattr(sensory.quality_diff, part))
            q(f"sensory_offflavor_{part}", getattr(sensory.offflavor_diff, part))
    q("sensory_n", sensory.n_panelists)
    q("sensory_quality_margin", sensory.margins.get("quality_margin"))
    q("sensory_offflavor_margin", sensory.margins.get("offflavor_margin"))
    c("locks", [f"MEAS:LOCK:{x}" for x in lock_ids])
    c("sensory", sensory.evidence_ids)
    c("design", [f"DSN:{d}" for d in (design_ids or [design_id])])
    runs = list(gate.e_runs or [gate.run_no])
    if len(runs) > 1:                                         # [결정 E1-b] 합친 E 판정
        q("e_runs_n", len(runs))
        v("e_runs", ", ".join(str(r) for r in runs))
        for r in regrows or []:
            a = int(r["attempt"])
            v(f"regrow{a}_run_no", r.get("run_no"))
            v(f"regrow{a}_e_acceptance", r.get("e_acceptance"))
            v(f"regrow{a}_hold_reason", r.get("hold_reason") or "없음")
            v(f"regrow{a}_review_id", r.get("review_id"))
    if guide is not None:
        v("guide_id", guide.guide_id)
        v("delivery_status", guide.delivery_status)
        v("cultivation_method", guide.validity.cultivation_method)
        v("cultivar", guide.validity.cultivar)
        var = guide.variants[0]
        for s in var.stage_recipe:
            for k, x in s.setpoints.items():
                q(f"setpoint_{k}", x.value)
                v(f"setpoint_{k}_label", VARIABLE_LABELS.get(k, k))
        for r in var.equipment_requirements:
            v(f"equipment_{r.variable}_label", VARIABLE_LABELS.get(r.variable, r.variable))
            q(f"equipment_{r.variable}_lo", r.required_range[0])
            q(f"equipment_{r.variable}_hi", r.required_range[1])
        q("field_gcms_samples", guide.field_validation.gcms_samples)
        q("field_cycles", guide.field_validation.cycles)
        c("guide", guide.evidence_ids)
    bad = [k for k in out if not KEY_OK.match(k.split(":", 1)[1])]
    if bad:
        raise ValueError(f"슬롯 키 형식 오류: {bad}")
    return out


def allowed_evidence(values: Mapping[str, str]) -> set[str]:
    """문서가 인용할 수 있는 근거 ID(슬롯 표의 c: 값 전체)."""
    out = set()
    for k, s in values.items():
        if k.startswith("c:"):
            out |= {x.strip() for x in s.split(",") if x.strip()}
    return out
