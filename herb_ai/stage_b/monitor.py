"""B 단계 6번: 작기 중 이상 감시와 보정안(결정론).

측정값이 승인 설정값에서 허용 폭(예시값) 넘게, 정해진 날수 이상 연속으로 벗어나면 이상이다.
보정안은 "승인된 설정값으로 되돌리기"만 낸다. 처리 조건은 작기 동안 바꾸지 않는다(단계안 4장 1번).
"""
from __future__ import annotations

from collections import defaultdict
from math import isclose

from herb_ai.domain.round0 import Anomaly, CorrectionProposal, MonitorBand, Reading, Round0Plan


def _tol(band: MonitorBand, sp: float) -> float:
    if band.abs_tol is not None:
        return band.abs_tol
    return abs(sp) * (band.rel_tol or 0.0)


class Monitor:
    def __init__(self, plan: Round0Plan, state: dict | None = None):
        self.plan = plan
        self.sp = plan.setpoints.model_dump()
        self.bands = {b.variable: b for b in plan.bands}
        st = state or {}
        self.streak: dict[str, int] = defaultdict(int, st.get("streak", {}))
        self.last_day = dict(st.get("last_day", {}))
        self.open: set[str] = set(st.get("open", []))   # 이상이 열린 (변수|범위)

    def _setpoint(self, var: str, r: Reading) -> float:
        """선반 측정값은 그 선반의 설정값, 방 측정값은 그 방 첫 선반의 설정값(처리 선반이 방을 따로 쓰면 그 방 설정값)."""
        shelf = r.shelf_id or next((s.shelf_id for s in self.plan.layout.shelves if s.room_id == r.room_id), None)
        return self.plan.setpoint_for(var, shelf)

    def state(self) -> dict:
        return {"streak": dict(self.streak), "last_day": self.last_day, "open": sorted(self.open)}

    def check(self, readings: list[Reading], next_id) -> list[Anomaly]:
        out = []
        by_key: dict[str, list[Reading]] = defaultdict(list)
        for r in readings:
            if r.variable in self.bands:
                by_key[f"{r.variable}|{r.shelf_id or r.room_id}"].append(r)
        for key, rs in sorted(by_key.items()):
            var, scope = key.split("|", 1)
            day = rs[0].day
            if any(r.day != day for r in rs) or day <= self.last_day.get(key, 0):
                raise ValueError("감시 측정값은 날짜순으로 하루씩 입력한다")
            if self.last_day.get(key) != day - 1:
                self.streak[key] = 0
            self.last_day[key] = day
            sp = self._setpoint(var, rs[0])
            obs = sum(r.value for r in rs) / len(rs)
            band = self.bands[var]
            tol = _tol(band, sp)
            if abs(obs - sp) > tol and not isclose(abs(obs - sp), tol, rel_tol=0, abs_tol=1e-12):
                self.streak[key] += 1
                if self.streak[key] >= band.persist_days and key not in self.open:
                    self.open.add(key)
                    out.append(Anomaly(anomaly_id=next_id(), day=rs[0].day, variable=var, scope=scope,
                                       setpoint=sp, observed=round(obs, 3), deviation=round(obs - sp, 3),
                                       band=f"±{tol:g} (예시), 연속 {band.persist_days}일"))
            else:
                self.streak[key] = 0
                self.open.discard(key)
        return out


def propose_correction(a: Anomaly, proposal_id: str) -> CorrectionProposal:
    return CorrectionProposal(
        proposal_id=proposal_id, anomaly_id=a.anomaly_id, variable=a.variable, scope=a.scope,
        restore_to=a.setpoint,
        reason=f"{a.day}일차 {a.scope}의 {a.variable} 측정값 {a.observed}가 승인 설정값 {a.setpoint}에서 "
               f"{a.deviation:+g} 벗어남(허용 {a.band}). 원인 점검 뒤 승인 설정값으로 되돌린다")
