"""생장 가이드 조립(결정론). 구현 결정 docs/decisions/stage_e_paired.md 6장.

- E 종합 판정이 E_CONFIRMED일 때만 `build_guide`가 생장 가이드를 만든다(아니면 GuideError → `build_report_only`).
- [결정 E4] 연구원 확정(2026-12-14): 형식은 JSON 원본 + Python 결정론 Markdown 표(`render_guide_markdown`). 목적별 변형 1개,
  단계 WHOLE_CYCLE 1개.
- [결정 E4-a] 연구원 확정(2026-12-14): 가상 재배 시설 자료가 섞이거나 예시값이 들어가면 늘 TEST_ONLY. 측정 자료가 모두
  실측 CSV이고 예시값이 없을 때만 DELIVERABLE 후보다(그래도 GUIDE_RELEASE 승인이 있어야 발행한다).
- 농장주용 이탈 점검 규칙은 0차수 감시 허용 폭(MonitorBand)에서 기계적으로 만든다. 정보 제공이며 제어 명령이 아니다.
- 한계 문장은 사실만 적는다. 작기·선반 차이는 보정하지 않으며 그에 관한 경고 문구는 두지 않는다(사용자 가정 B6).
같은 입력이면 같은 바이트를 만든다. `herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

from typing import Iterable, Mapping

from herb_ai.core.hashing import content_hash
from herb_ai.core.quantity import Quantity, ValueKind
from herb_ai.domain.guide import (
    EquipmentRequirement,
    FarmerRule,
    FieldValidationProtocol,
    GrowthGuide,
    GuideScope,
    GuideVariant,
    QuantityRange,
    StageSetpoints,
    ValidityDomain,
)
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round0 import MonitorBand
from herb_ai.domain.round_e import EGateResult, EProvisional, EVerdict, ReportOnlySummary, SensoryResult

# 설정값 이름 → 단위(표시용)
VARIABLE_UNITS = {"ppfd_umol_m2_s": "umol/m2/s", "photoperiod_h": "h", "far_red_ratio": "ratio",
                  "air_temp_day_c": "C", "air_temp_night_c": "C", "rh_pct": "%", "co2_ppm": "ppm",
                  "ec_ms_cm": "mS/cm", "ph": "pH"}
# 판정 지표 → (ArmRoundResult 키, 단위)
METRICS = {"aroma_distance": ("aroma_distance", "aitchison"),
           "fresh_weight_g_per_plant": ("fresh_weight", "g/plant"),
           "intensity_ratio_vs_reference": ("intensity_ratio", "ratio")}
WHOLE_CYCLE = "WHOLE_CYCLE"
RECORDS_REQUIRED = ["일별 환경 기록(설정값 이름별)", "수확일과 주당 생체중", "GC-MS 시료 ID와 상대 조성",
                    "설정값에서 벗어난 기간과 조치"]


class GuideError(ValueError):
    """생장 가이드를 만들 수 없다(보고서만 발행한다)."""


def target_id(form: PurposeForm) -> str:
    """목표(향 조성과 합격 기준)의 결정론 ID."""
    return "TGT-" + content_hash([form.target_aroma.model_dump(mode="json"),
                                  form.acceptance.model_dump(mode="json")])[7:19]


def delivery_status(origins: Iterable[str], example_reasons: Iterable[str], provisional: EProvisional) -> str:
    """[결정 E4-a] 연구원 확정(2026-12-14): 실측 CSV만이고 예시값이 없을 때만 DELIVERABLE."""
    if provisional.guide_status_rule != "CSV_ONLY_DELIVERABLE":
        raise GuideError(f"알 수 없는 가이드 상태 규칙 {provisional.guide_status_rule}")
    origins = list(origins)
    if not origins or any(o != "CSV" for o in origins) or list(example_reasons):
        return "TEST_ONLY"
    return "DELIVERABLE"


def _q(value: float, unit: str, kind: ValueKind, ev: Iterable[str], example: bool) -> Quantity:
    return Quantity(value=float(value), unit=unit, kind=kind, evidence_ids=tuple(sorted(set(ev))), is_example=example)


def _range(point: float, lo: float, hi: float, unit: str, kind: ValueKind, ev: list[str], *, level: float | None,
           n_units: int | None, method_id: str, example: bool) -> QuantityRange:
    lo, hi = min(lo, point), max(hi, point)
    return QuantityRange(point=_q(point, unit, kind, ev, example), lo=_q(lo, unit, kind, ev, example),
                         hi=_q(hi, unit, kind, ev, example), level=level, n_units=n_units, method_id=method_id)


def _rules(bands: Iterable[MonitorBand], setpoints: Mapping[str, float], source: str) -> list[FarmerRule]:
    out, seen = [], set()
    for b in sorted(bands, key=lambda b: b.variable):
        seen.add(b.variable)
        unit = VARIABLE_UNITS.get(b.variable, "")
        tol = b.abs_tol if b.abs_tol is not None else b.rel_tol
        kind = "ABS" if b.abs_tol is not None else "REL"
        width = f"{tol:g} {unit}" if kind == "ABS" else f"설정값의 {100 * tol:g}%"
        out.append(FarmerRule(
            rule_id=f"FR-{b.variable}", variable=b.variable,
            trigger=f"{b.variable} 측정값이 설정값 {setpoints.get(b.variable, 0):g} {unit}에서 {width} 넘게 "
                    f"{b.persist_days}일 이상 벗어남",
            check="센서 보정 상태와 장비 설정값을 확인한다",
            suggested_response="설정값으로 되돌리고 벗어난 기간과 조치를 기록한다",
            derived_from=source, tolerance=float(tol), tolerance_kind=kind, persist_days=b.persist_days))
    for v in sorted(set(setpoints) - seen):
        out.append(FarmerRule(
            rule_id=f"FR-CHECK-{v}", variable=v, trigger=f"{v}는 감시 허용 폭이 정해지지 않았다",
            check="작기 기록에서 설정값이 유지되었는지 확인한다",
            suggested_response="설정값과 다르면 값과 기간을 기록한다", derived_from=source))
    return out


def build_guide(*, project_id: str, form: PurposeForm, handoff: Mapping, verdict: EVerdict, gate: EGateResult,
                sensory: SensoryResult, provisional: EProvisional, cultivation_method: str, bands: Iterable[MonitorBand],
                setpoints: Mapping[str, float], design_id: str, design_review_id: str, data_lock_ids: list[str],
                origins: Iterable[str], example_reasons: Iterable[str], duration_days: int, gcms_samples: int,
                acceptance_ci: float, band_source: str, run_lines: list[str] | None = None) -> GrowthGuide:
    """E_CONFIRMED일 때만 생장 가이드를 만든다. setpoints: 확정 조합 전체 설정값(승인된 E 설계, 내보낸 설정 파일과
    같은 값). data_lock_ids: E 작기 잠금 승인 ID. origins: E 작기 측정 자료 출처(CSV / VIRTUAL_FARM).
    run_lines: E 작기 수에 관한 한계 문장([결정 E1-b] 합친 판정이면 작기 수와 다시 기른 경위). 없으면 작기 1회 문장."""
    if verdict.outcome != "E_CONFIRMED":
        raise GuideError(f"E 종합 판정이 {verdict.outcome}라 생장 가이드를 만들지 않는다(보고서만)")
    if not cultivation_method:
        raise GuideError("재배 방식(cultivation_method)이 비어 있다")
    example_reasons = list(example_reasons)
    origins = sorted(set(origins))
    status = delivery_status(origins, example_reasons, provisional)
    example = status == "TEST_ONLY" or bool(example_reasons)
    fid = str(handoff["finalist_id"])
    vin = handoff.get("validity_inputs") or {}
    run = "+".join(str(r) for r in (gate.e_runs or [gate.run_no]))      # 합친 E 판정이면 "4+5"([결정 E1-b])
    sp_ev = [f"DSN:{design_id}", f"APR:{design_review_id}"]
    meas_ev = [f"MEAS:LOCK:{x}" for x in data_lock_ids]
    sp = {k: _q(v, VARIABLE_UNITS.get(k, ""), ValueKind.SETPOINT, sp_ev, False) for k, v in sorted(setpoints.items())}
    recipe = [StageSetpoints(stage=WHOLE_CYCLE, start_day=0, end_day=int(duration_days), setpoints=sp)]
    observed = {}
    for name, (key, unit) in METRICS.items():
        iv = (gate.cfm or {}).get(key)
        if not iv or iv.get("lo") is None or iv.get("hi") is None:
            raise GuideError(f"E 작기 판정 구간 {name}이 없다")
        observed[name] = _range(iv["mean"], iv["lo"], iv["hi"], unit, ValueKind.DERIVED, meas_ev,
                                level=acceptance_ci, n_units=None, method_id=f"M_P:E-RUN{run}", example=example)
    expected = {}
    for name, (_, unit) in METRICS.items():
        e = gate.expected.get(name)
        if e is None:
            continue
        expected[name] = _range(e["point"], e["lo"], e["hi"], unit, ValueKind.ESTIMATED,
                                meas_ev + [f"MODEL:M_P:E-RUN{run}"], level=e.get("level"),
                                n_units=e.get("n_plants"), method_id=f"M_P-PREDICT:E-RUN{run}", example=True)
    control = handoff.get("control_setpoints") or {}
    tested = vin.get("tested_levels_range") or {}
    equipment = []
    for k, v in sorted(setpoints.items()):
        c = control.get(k)
        if c is None or abs(float(c) - float(v)) <= 1e-9 * max(1.0, abs(float(c))):
            continue
        rng = tested.get(k) or [v, v]
        equipment.append(EquipmentRequirement(
            variable=k, required_range=(float(min(rng[0], v)), float(max(rng[1], v))),
            reason=f"관행 조건({float(c):g} {VARIABLE_UNITS.get(k, '')})과 다른 설정값이라 농장 장비가 이 값을 "
                   "낼 수 있는지 확인한다", evidence_ids=sp_ev))
    tid = target_id(form)
    a = form.acceptance
    objective = {"target_id": tid, "aroma_distance_max": a.aroma_distance_max,
                 "intensity_min_ratio": a.intensity_min_ratio, "yield_min_g_per_plant": a.yield_min_g_per_plant}
    variant = GuideVariant(
        variant_id="V1", objective=objective, is_primary=True, stage_recipe=recipe,
        stage_setpoints_hash=content_hash([s.model_dump(mode="json") for s in recipe]), expected=expected,
        observed=observed, supporting_treatment_ids=[fid], equipment_requirements=equipment,
        sensory_confirmed=sensory.role == "GATE" and sensory.status == "PASS")
    fixed = {k: _q(v, VARIABLE_UNITS.get(k, ""), ValueKind.SETPOINT, sp_ev, False)
             for k, v in sorted((vin.get("fixed_conditions") or {}).items())}
    validity = ValidityDomain(
        crop_profile_id=form.crop_profile_id, cultivar=str(vin.get("cultivar") or ""),
        cultivation_method=cultivation_method,
        explored_ranges={k: (float(r[0]), float(r[1])) for k, r in sorted(tested.items())},
        fixed_conditions=fixed, target_id=tid, target_version=3,
        measurement_basis="목표 성분 부분조성의 Aitchison 거리, 주당 생체중, 목표 성분 총함량 강도비(합친 기준 자료 대비)",
        data_lock_ids=list(data_lock_ids), model_version=str(handoff.get("model_version") or "M_P"))
    form_ev = [f"FORM:{project_id}"]
    accept = {"aroma_distance_max": _q(a.aroma_distance_max, "aitchison", ValueKind.USER_INPUT, form_ev, True),
              "intensity_min_ratio": _q(a.intensity_min_ratio, "ratio", ValueKind.USER_INPUT, form_ev, True),
              "yield_min_g_per_plant": _q(a.yield_min_g_per_plant, "g/plant", ValueKind.USER_INPUT, form_ev, True)}
    field = FieldValidationProtocol(acceptance=accept, gcms_samples=int(gcms_samples),
                                    records_required=list(RECORDS_REQUIRED))
    limits = guide_limitations(sensory, status, example_reasons, origins, run_lines=run_lines)
    evidence = sorted(set(sp_ev + meas_ev + list(sensory.evidence_ids) + [f"MODEL:M_P:E-RUN{run}"]))
    body = dict(version=1, crop_profile_id=form.crop_profile_id, target_id=tid, target_version=3,
                scope=GuideScope(), variants=[variant], validity=validity,
                deviation_playbook=_rules(bands, setpoints, band_source), field_validation=field, limitations=limits,
                evidence_ids=evidence, delivery_status=status,
                provenance_grade={"origins": origins, "example_reasons": example_reasons,
                                  "basis": "MEASURED_CONFIRMED", "verdict_conditions": dict(verdict.conditions)},
                is_example=True)
    draft = GrowthGuide(guide_id="GG-0", **body)
    gid = "GG-" + content_hash(draft.model_dump(mode="json", exclude={"guide_id"}))[7:19]
    return draft.model_copy(update={"guide_id": gid})


ONE_RUN_LINE = "E 확인 재배 작기 1회의 결과다"


def guide_limitations(sensory: SensoryResult, status: str, example_reasons: list[str], origins: list[str], *,
                      run_lines: list[str] | None = None) -> list[str]:
    """한계 문장(사실만, 경고 어조 없음). run_lines가 있으면 작기 1회 문장 대신 쓴다([결정 E1-b])."""
    out = list(run_lines or [ONE_RUN_LINE]) + [
           "기준 자료는 과거 작기 대조 트레이를 합친 것이며 작기·선반 차이를 보정하지 않는다(사용자 가정 B6)",
           "연구실 시험 시설(LAB)에서 얻은 결과다. 농장 시설에서는 현장 확인 작기 1회를 거친다",
           "판정 기준·예측 구간 수준·관능 기준은 예시값이다"]
    if sensory.status == "MISSING":
        out.append("관능 자료 없음")
    elif sensory.role == "INFO":
        out.append("관능평가는 정보로만 기록했다(관문이 아니다)")
    if status == "TEST_ONLY":
        why = []
        if any(o != "CSV" for o in origins):
            why.append(f"측정 자료 출처 {origins}")
        why += example_reasons
        out.append(f"농장 제공 불가(완성본 아님, TEST_ONLY)다: {why}")
    return out


def build_report_only(*, source: str, verdict: EVerdict, handoff: Mapping, gate: EGateResult | None,
                      sensory: SensoryResult | None, note: str, run_lines: list[str] | None = None
                      ) -> ReportOnlySummary:
    """보고서만 발행할 때의 요약. 생장 가이드가 아니다. run_lines는 `guide_limitations`와 같다([결정 E1-b])."""
    lim = list(run_lines or [ONE_RUN_LINE]) + [
           "기준 자료는 과거 작기 대조 트레이를 합친 것이며 작기·선반 차이를 보정하지 않는다(사용자 가정 B6)",
           "판정 기준은 예시값이다"]
    return ReportOnlySummary(source=source, reasons=list(verdict.reasons), finalist_id=str(handoff["finalist_id"]),
                             e_acceptance=verdict.e_acceptance, sensory_status=verdict.sensory_status,
                             conditions=dict(verdict.conditions), limitations=lim, note=note)


def _fmt(x: float | None) -> str:
    return "-" if x is None else f"{x:.4g}"


def render_guide_markdown(guide: GrowthGuide) -> str:
    """생장 가이드 JSON → 결정론 Markdown 표. 숫자는 모두 가이드 JSON에서만 온다."""
    lines = []
    if guide.delivery_status == "TEST_ONLY":
        lines += ["> 농장 제공 불가(완성본 아님, TEST_ONLY): 가상 재배 자료나 예시값으로 만든 생장 가이드다.", ""]
    lines += [f"# 생장 가이드 {guide.guide_id} (판 {guide.version})", "",
              f"- 작물 프로파일: {guide.crop_profile_id}",
              f"- 품종: {guide.validity.cultivar}",
              f"- 재배 방식: {guide.validity.cultivation_method}",
              f"- 목표 ID: {guide.target_id}",
              f"- 제공 상태: {guide.delivery_status}", ""]
    for v in guide.variants:
        lines += [f"## 목적별 변형 {v.variant_id}", "", "### 설정값", "", "| 단계 | 시작일 | 종료일 | 설정값 이름 | 값 | 단위 |",
                  "|---|---|---|---|---|---|"]
        for s in v.stage_recipe:
            for k, q in s.setpoints.items():
                lines.append(f"| {s.stage} | {s.start_day} | {s.end_day} | {k} | {_fmt(q.value)} | {q.unit} |")
        lines += ["", "### E 작기 판정 구간(실측)", "", "| 지표 | 점 | 하한 | 상한 | 수준 | 단위 |", "|---|---|---|---|---|---|"]
        for k, r in v.observed.items():
            lines.append(f"| {k} | {_fmt(r.point.value)} | {_fmt(r.lo.value)} | {_fmt(r.hi.value)} | "
                         f"{_fmt(r.level)} | {r.point.unit} |")
        lines += ["", "### 다음 연구실 작기 예측 구간(추정, 예시 수준)", "", "| 지표 | 점 | 하한 | 상한 | 수준 | 단위 |",
                  "|---|---|---|---|---|---|"]
        for k, r in v.expected.items():
            lines.append(f"| {k} | {_fmt(r.point.value)} | {_fmt(r.lo.value)} | {_fmt(r.hi.value)} | "
                         f"{_fmt(r.level)} | {r.point.unit} |")
        if v.equipment_requirements:
            lines += ["", "### 농장 설비 확인", "", "| 설정값 이름 | 필요 범위 | 이유 |", "|---|---|---|"]
            for e in v.equipment_requirements:
                lines.append(f"| {e.variable} | {_fmt(e.required_range[0])}~{_fmt(e.required_range[1])} | {e.reason} |")
        lines += ["", f"- 관능 확인: {'예' if v.sensory_confirmed else '아니오'}", ""]
    lines += ["## 시험한 범위", "", "| 설정값 이름 | 하한 | 상한 |", "|---|---|---|"]
    for k, (lo, hi) in guide.validity.explored_ranges.items():
        lines.append(f"| {k} | {_fmt(lo)} | {_fmt(hi)} |")
    lines += ["", "## 이탈 점검 규칙(정보 제공)", "", "| 규칙 | 조건 | 확인 | 조치 |", "|---|---|---|---|"]
    for r in guide.deviation_playbook:
        lines.append(f"| {r.rule_id} | {r.trigger} | {r.check} | {r.suggested_response} |")
    f = guide.field_validation
    lines += ["", "## 현장 확인 작기", "", f"- 작기 수: {f.cycles}", f"- GC-MS 시료 수: {f.gcms_samples}"]
    for k, q in f.acceptance.items():
        lines.append(f"- 합격 기준 {k}: {_fmt(q.value)} {q.unit}")
    lines += ["", "## 한계", ""] + [f"- {x}" for x in guide.limitations] + [""]
    return "\n".join(lines)
