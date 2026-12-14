"""E 단계 단위 시험용 합성 자료(시험 고정 장치, 모두 가정값). 실제 연구 결과가 아니다.

트레이 충분 통계(`combo.Tray`)를 직접 만든다: 목표 성분 상대 조성(log), 주당 생체중(log), 강도(log).
기준 자료 = 대조(TRT001) 트레이 4개(0차수 두 선반, 작기 1·2의 한 선반), E 작기 = 작기 5(S1 확정 조합, S2 대조).
"""
from __future__ import annotations

import math

from herb_ai.domain.purpose import PurposeForm
from herb_ai.domain.round_d import FRESH_WEIGHT, INTENSITY, StageDInput
from herb_ai.domain.round_e import EProvisional
from herb_ai.stage_d import combo as cb
from tests.fixtures.stage_d_forms import REACHABLE_FORM, REACHABLE_TARGET
from tests.test_stage_d_combo_flow import DIN

FORM = PurposeForm.model_validate(REACHABLE_FORM)
D_INPUT = StageDInput.model_validate(DIN)
FINALIST = "TRT009"
E_RUN = 5
REF_KEYS = [(0, "S1"), (0, "S2"), (1, "S2"), (2, "S2")]
# 트레이마다 다른 작은 치우침(가정값): 잔차 자유도가 생기게
JITTER = {(0, "S1"): 0.02, (0, "S2"): -0.02, (1, "S2"): 0.01, (2, "S2"): -0.01, (E_RUN, "S1"): 0.0,
          (E_RUN, "S2"): 0.015}


def tray(run: int, shelf: str, tid: str, *, fw: float = 60.0, inten: float = 100.0, comp_shift: float = 0.0,
         n_gcms: int = 6, n_fw: int = 12, wv: float = 0.01) -> cb.Tray:
    j = JITTER.get((run, shelf), 0.0)
    y, wvar, n = {}, {}, {}
    for i, (c, v) in enumerate(sorted(REACHABLE_TARGET.items())):
        y[c] = math.log(v) + j + (comp_shift if i == 0 else 0.0)
        wvar[c], n[c] = wv, n_gcms
    y[FRESH_WEIGHT], wvar[FRESH_WEIGHT], n[FRESH_WEIGHT] = math.log(fw) + j, wv, n_fw
    y[INTENSITY], wvar[INTENSITY], n[INTENSITY] = math.log(inten) + j, wv, n_gcms
    return cb.Tray(run_no=run, shelf_id=shelf, treatment_id=tid, y=y, within_var=wvar, n_obs=n, n_fw=n_fw,
                   n_gcms=n_gcms, n_gcms_planned=n_gcms)


def trays(*, cfm_fw: float = 60.0, cfm_inten: float = 110.0, ref_gcms: int = 6, extra_ref: bool = False) -> list:
    out = [tray(r, s, "TRT001", n_gcms=ref_gcms) for r, s in REF_KEYS]
    out.append(tray(1, "S1", FINALIST, fw=58.0, inten=108.0))      # 앞 작기의 확정 조합(누적 판정 재료)
    out.append(tray(E_RUN, "S1", FINALIST, fw=cfm_fw, inten=cfm_inten))
    out.append(tray(E_RUN, "S2", "TRT001"))
    if extra_ref:
        out.append(tray(2, "S1", "TRT001"))
    return out


def composition(ts=None) -> dict:
    ts = ts if ts is not None else trays()
    ref = [t for t in ts if (t.run_no, t.shelf_id) in set(REF_KEYS)]
    return cb.reference_composition(ref).model_dump(mode="json")


def judge(ts=None, comp=None, provisional: EProvisional | None = None, **kw):
    from herb_ai.stage_e import judge as jd
    ts = ts if ts is not None else trays()
    return jd.judge_e(ts, e_run_no=E_RUN, round_no=3, cfm_shelves=["S1"], ctl_shelves=["S2"], cfm_id=FINALIST,
                      ctl_id="TRT001", composition=comp if comp is not None else composition(ts), form=FORM,
                      d_input=D_INPUT, provisional=provisional or EProvisional(),
                      finalist_trays=[(1, "S1")], **kw)
