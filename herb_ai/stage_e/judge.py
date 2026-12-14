"""E 단계 계측 판정(결정론). 구현 결정 docs/decisions/stage_e_paired.md 3장.

- 판정은 D 새 경로와 같은 식물 단위 모형 M_P다. `stage_d.combo.judge_run`을 그대로 부른다: E 작기 트레이와 D 인계 때
  동결한 합친 기준 자료 트레이만으로 맞춘다(작기별 판정). 집단은 E 작기 확정 조합 트레이 → "CFM", E 작기 대조 트레이 →
  "E_CTL"([결정 E1-a] 연구원 확정(2026-12-14): 기준 자료에 넣으면 기준 집단), 동결 기준 자료 트레이 → 기준 집단, 그 밖 → 제외.
- [결정 E1-b] 연구원 확정(2026-12-14): 보류 뒤 다시 기른 경우(`more_runs`) 모든 E 작기의 확정 조합 트레이를 한 집단 CFM으로,
  대조 트레이를 한 집단 E_CTL로 합치고, 동결 기준 자료와 함께 `combo.judge_groups`로 같은 M_P 판정을 한다(합친 E 판정).
  작기·선반 차이는 이때도 보정하지 않는다(사용자 가정 B6).
- 판정 보류는 `acceptance.hold_reason(..., unit_rules=False)` 경로다. 작기 1회·트레이 1개라는 이유로는 보류하지 않는다.
  기준 자료 보류는 `combo.reference_hold`(HOLD_REFERENCE)다. GC-MS 최소 시료·표본 비율 보류는 그대로 둔다.
- 작기·선반(공간) 차이는 보정하지 않고 경고도 내지 않는다(사용자 가정 B6). E 대조 대 기준 자료 차이는 숫자만 둔다.
- 예측 구간(가이드 expected): 확정 조합의 다음 연구실 트레이 하나 = μ̂ + θ̂_CFM, 분산 Var(μ̂ + θ̂) + ψ̂²/m(m = 트레이
  식물 수), 80% 정확한 t 구간(예시 수준). 향 거리는 성분별 같은 분포 표본을 거리로 옮긴 10%·90% 분위(몬테카를로).
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다. 계수·임계값은 모두 예시값이다.
"""
from __future__ import annotations

import hashlib
import math
from typing import Callable, Iterable, Mapping

import numpy as np

from herb_ai.core.hashing import content_hash
from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round_d import FRESH_WEIGHT, INTENSITY, StageDInput
from herb_ai.domain.round_e import EGateResult, EProvisional
from herb_ai.stage_d import acceptance as acc
from herb_ai.stage_d import combo as cb
from herb_ai.stage_d.analysis import _outcomes, _targets
from herb_ai.stage_d.stats import t_interval

E_CFM = "CFM"                 # E 작기 확정 조합 집단 이름
E_CTL = "E_CTL"               # E 작기 대조 집단 이름(기준 자료에 넣지 않을 때)
EXPECTED_LEVEL = 0.80         # 가이드 expected 예측 구간 수준(예시)
EXPECTED_DRAWS = 4000         # 향 거리 예측 구간 몬테카를로 표본 수(계산 설정, 예시)


class JudgeError(ValueError):
    """E 판정을 계산할 수 없다(연구원에게 보일 사유)."""


def group_of_e(*, e_run_no: int, cfm_shelves: Iterable[str], ctl_shelves: Iterable[str],
               ref_keys: Iterable[tuple[int, str]], include_e_ctl: bool,
               more_runs: Iterable[tuple[int, Iterable[str], Iterable[str]]] = ()) -> Callable:
    """트레이 → 집단. E 작기 확정 조합 트레이 → CFM, E 작기 대조 트레이 → include_e_ctl이면 기준 집단, 아니면 E_CTL,
    동결 기준 자료 트레이(작기, 선반) → 기준 집단, 나머지 → None(판정에 쓰지 않는다).
    more_runs: [결정 E1-b] 합쳐 판정할 다른 E 작기 (작기 번호, 확정 조합 선반, 대조 선반) 목록."""
    ref = {(int(r), str(s)) for r, s in ref_keys}
    runs = {int(e_run_no): ({str(s) for s in cfm_shelves}, {str(s) for s in ctl_shelves})}
    for r, c, t in more_runs:
        runs[int(r)] = ({str(s) for s in c}, {str(s) for s in t})

    def g(u):
        key = (int(u.run_no), str(u.shelf_id))
        if key[0] in runs:
            cfm, ctl = runs[key[0]]
            if key[1] in cfm:
                return E_CFM
            if key[1] in ctl:
                return cb.REFERENCE if include_e_ctl else E_CTL
            return None
        return cb.REFERENCE if key in ref else None
    return g


def reference_keys(composition: Mapping) -> list[tuple[int, str]]:
    """합친 기준 자료 구성(dict, `ReferenceComposition` dump) → (작기, 선반) 목록."""
    return sorted((int(e["run_no"]), str(e["shelf_id"])) for e in composition.get("entries") or [])


def reference_check(trays: Iterable, composition: Mapping) -> tuple[bool, str, list[str]]:
    """지금 잠금 자료의 기준 자료 트레이 구성이 동결 구성과 같은가. (같은가, 지금 해시, 문제 목록)."""
    keys = set(reference_keys(composition))
    ref = [t for t in trays if (int(t.run_no), str(t.shelf_id)) in keys]
    comp = cb.reference_composition(ref)
    problems = []
    if len(ref) != len(keys):
        problems.append(f"기준 자료 트레이 {len(keys)}개 가운데 {len(ref)}개만 잠금 자료에 있다")
    if comp.hash != composition.get("hash"):
        problems.append("기준 자료 구성 해시가 동결 값과 다르다(잠금·자료가 바뀌었다)")
    return not problems, comp.hash, problems


def _iv(x) -> dict | None:
    return None if x is None else {"mean": x.mean, "lo": x.lo, "hi": x.hi, "df": x.df}


def _seed(*parts) -> np.random.Generator:
    keys = [int(hashlib.sha256(str(p).encode("utf-8")).hexdigest()[:16], 16) for p in parts]
    return np.random.default_rng(keys)


def predictive_intervals(model: cb.PlantModel, group: str, form: PurposeForm, *, plants: Mapping[str, int],
                         level: float = EXPECTED_LEVEL, seed_key: str = "") -> dict:
    """확정 조합 트레이 하나의 다음 연구실 작기 예측 구간(가이드 expected, 예시 수준 80%).
    생체중(g/주)·강도비(기준 자료 대비): exp(추정 ± t·√(Var + ψ̂²/m)). 향 거리: 성분별 t 표본을 거리로 옮긴 분위."""
    out = {}
    targets = _targets(form)
    for name, outcome, absolute in (("fresh_weight_g_per_plant", FRESH_WEIGHT, True),
                                    ("intensity_ratio_vs_reference", INTENSITY, False)):
        if not model.has(group, outcome):
            continue
        of = model.outcomes[outcome]
        est, se = of.estimate(of.vector(group, level=absolute))
        m = max(1, int(plants.get(outcome, 1)))
        sd = math.sqrt(se ** 2 + of.psi2 / m)
        lo, hi = t_interval(est, sd, of.df, level)
        out[name] = {"point": math.exp(est), "lo": math.exp(lo), "hi": math.exp(hi), "level": level, "df": of.df,
                     "n_plants": m, "method": "M_P 예측: exp(μ̂+θ̂ ± t·√(Var + ψ̂²/m))"}
    keys = sorted(targets)
    if keys and all(model.has(group, k) for k in keys):
        rng = _seed("E-EXPECTED", seed_key, group)
        draws = []
        dfs = []
        points = {}
        for k in keys:
            of = model.outcomes[k]
            est, se = of.estimate(of.vector(group, level=True))
            points[k] = math.exp(est)
            m = max(1, int(plants.get(k, 1)))
            sd = math.sqrt(se ** 2 + of.psi2 / m)
            draws.append(est + sd * rng.standard_t(max(1, of.df), EXPECTED_DRAWS))
            dfs.append(of.df)
        comp = np.exp(np.vstack(draws))
        lt = np.log(np.array([targets[k] for k in keys]))
        lc = np.log(comp)
        cc = lc - lc.mean(axis=0, keepdims=True)
        ct = lt - lt.mean()
        d = np.sqrt(((cc - ct[:, None]) ** 2).sum(axis=0))
        point = acc.aitchison(points, targets)
        lo, hi = np.quantile(d, [(1 - level) / 2, 1 - (1 - level) / 2])
        if point is not None:
            out["aroma_distance"] = {"point": float(point), "lo": float(min(lo, point)), "hi": float(max(hi, point)),
                                     "level": level, "df": min(dfs), "n_plants": int(plants.get(keys[0], 1)),
                                     "method": "M_P 예측 표본(성분별 t)을 Aitchison 거리로 옮긴 분위"}
    return out


def judge_e(trays: list, *, e_run_no: int, round_no: int, cfm_shelves: Iterable[str], ctl_shelves: Iterable[str],
            cfm_id: str, ctl_id: str | None, composition: Mapping, form: PurposeForm, d_input: StageDInput,
            provisional: EProvisional, planned: Mapping | None = None, finalist_trays: Iterable[tuple[int, str]] = (),
            more_runs: Iterable[tuple[int, Iterable[str], Iterable[str]]] = ()) -> EGateResult:
    """E 작기 판정. trays: 0차수·C·D·E 트레이 요약(`combo.Tray`). composition: D 인계 합친 기준 자료 구성(동결).
    finalist_trays: 누적 판정(정보)에 넣을 앞 작기의 확정 조합 트레이 (작기, 선반).
    more_runs: [결정 E1-b] 연구원 확정(2026-12-14). 보류 뒤 다시 기른 경우 합쳐 판정할 앞 E 작기
    (작기 번호, 확정 조합 선반, 대조 선반) 목록. 비면 지금까지와 같은 작기별 판정(`combo.judge_run`)이다."""
    cfm_shelves, ctl_shelves = list(cfm_shelves), list(ctl_shelves)
    more = [(int(r), list(c), list(t)) for r, c, t in more_runs]
    e_runs = sorted({int(r) for r, _, _ in more} | {int(e_run_no)})
    include = bool(provisional.reference_includes_e_control)          # [결정 E1-a] 연구원 확정(2026-12-14)
    ok, h, problems = reference_check(trays, composition)
    keys = reference_keys(composition)
    gf = group_of_e(e_run_no=e_run_no, cfm_shelves=cfm_shelves, ctl_shelves=ctl_shelves, ref_keys=keys,
                    include_e_ctl=include, more_runs=more)
    roles = {E_CFM: "CONFIRM_TARGET", E_CTL: "CONTROL"}
    tids = {E_CFM: cfm_id, **({E_CTL: ctl_id} if ctl_id else {})}
    try:
        if not more:
            per = cb.judge_run(trays, e_run_no, form, d_input, group_of=gf, roles=roles, treatment_of=tids,
                               planned=planned)
        else:
            # [결정 E1-b] 합친 E 판정: 동결 기준 자료 + 모든 E 작기 트레이만으로 M_P를 맞춘다(작기별 판정과 같은 모형)
            sel = [u for u in trays if gf(u) == cb.REFERENCE or int(u.run_no) in e_runs]
            per = cb.judge_groups(sel, form, d_input, group_of=gf, roles=roles, treatment_of=tids, planned=planned,
                                  seed_key=int(e_run_no))
    except (cb.ComboError, ValueError) as e:
        raise JudgeError(f"E 작기 판정을 계산할 수 없다: {e}") from None
    cfm = per["results"].get(E_CFM)
    if cfm is None:
        raise JudgeError("E 작기에 확정 조합 트레이가 없다")
    missing = [r for r in e_runs if not any(int(u.run_no) == r and gf(u) == E_CFM for u in trays)]
    if more and missing:
        raise JudgeError(f"합쳐 판정할 E 작기 {missing}에 확정 조합 트레이가 없다")
    ctl = per["results"].get(E_CTL)
    ref = per["results"].get(cb.REFERENCE)
    of = per["model"].outcomes
    plants = {o: max(1, round(of[o].n_plants[E_CFM] / max(1, of[o].n_trays[E_CFM])))
              for o in _outcomes(form) if o in of and E_CFM in of[o].n_plants}
    expected = predictive_intervals(per["model"], E_CFM, form, plants=plants,
                                    seed_key=content_hash(composition) + str(e_run_no))
    vs = {}
    if ctl is not None:
        vs = {o: _iv(iv) for o, iv in sorted(ctl.contrast_vs_control.items())}
    cumulative = None
    if provisional.final_rule == "E_RUN_AND_CUMULATIVE":                # [결정 E3] 연구원 확정(2026-12-14)
        fin = {(int(r), str(s)) for r, s in finalist_trays}

        def gcum(u):
            g = gf(u)
            if g == E_CFM or (int(u.run_no), str(u.shelf_id)) in fin:
                return E_CFM
            return cb.REFERENCE if g == cb.REFERENCE else None
        try:
            cum = cb.judge_groups(trays, form, d_input, group_of=gcum, roles=roles, treatment_of=tids,
                                  planned=planned, seed_key=int(e_run_no))
            r = cum["results"].get(E_CFM)
            cumulative = {"acceptance": r.acceptance if r else None, "hold_reason": r.hold_reason if r else None,
                          "trays": sorted(fin) + sorted((int(u.run_no), str(u.shelf_id)) for u in trays
                                                         if gf(u) == E_CFM)}
        except (cb.ComboError, ValueError) as e:
            cumulative = {"acceptance": None, "hold_reason": f"누적 판정 계산 불가: {e}"}
    first = ("E 작기 판정: E 작기 트레이와 D 인계 때 동결한 합친 기준 자료 트레이만으로 M_P를 맞춘다(combo.judge_run)"
             if not more else
             f"합친 E 판정([결정 E1-b]): E 작기 {e_runs}의 확정 조합 트레이를 한 집단(CFM)으로, 대조 트레이를 한 집단으로 "
             "합치고 D 인계 때 동결한 합친 기준 자료 트레이와 함께 M_P를 맞춘다(combo.judge_groups)")
    trace = [cb.METHOD_NOTE, first,
             f"E 대조 트레이를 기준 자료에 넣는가: {include}([결정 E1-a] 연구원 확정(2026-12-14))",
             f"판정 구간 양측 {100 * d_input.acceptance_ci:g}%(정확한 t), 강도비 = 합친 기준 자료 대비(예시)",
             f"가이드 예측 구간 {100 * EXPECTED_LEVEL:g}%(예시): 트레이 하나 식물 수 {plants}"]
    return EGateResult(
        run_no=int(e_run_no), round_no=int(round_no), cfm=cfm.model_dump(mode="json"),
        e_control=ctl.model_dump(mode="json") if ctl is not None else None,
        reference={"acceptance": ref.acceptance, "aroma_distance": _iv(ref.aroma_distance),
                   "fresh_weight": _iv(ref.fresh_weight), "hold_reason": ref.hold_reason} if ref else None,
        reference_hold=per["reference_hold"], reference_hash=h, reference_ok=ok, cumulative=cumulative,
        expected=expected, e_control_vs_reference=vs, method_trace=trace + problems, e_runs=e_runs)
