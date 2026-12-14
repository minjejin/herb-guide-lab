"""E 단계 관능평가(결정론). 구현 결정 docs/decisions/stage_e_paired.md 4장.

- 시료: 같은 E 작기의 확정 조합 트레이와 대조 트레이에서 GC-MS 시료가 아닌 식물을 정렬 순서로 골라 만든다
  (`sample_assignment`). 맹검 부호는 운영체제 난수(secrets)로 만든다(`new_key`).
- 분석: 패널원별 (확정 조합 점수 − 대조 점수) 짝 차이의 평균과 정확한 t 구간(품질·이취 두 척도).
  관문 판정 = 비열등: 품질 차 하한 ≥ 품질 여유, 이취 차 상한 ≤ 이취 여유, 패널원 ≥ 최소 인원.
  여유·신뢰수준·최소 인원은 [결정 E2] 연구원 확정(2026-12-14) 값이며 `EProvisional`에서만 읽는다(모두 예시값).
- 관문인데 자료가 없거나 패널원이 모자라면 MISSING(면제 없음). 정보 역할이면 INFO_ONLY(자료 없으면 MISSING).
- [결정 E1-b] 연구원 확정(2026-12-14): E 작기를 다시 길러 여러 작기를 합쳐 판정할 때(`analyze_runs`)도 짝을 유지한다.
  패널원마다 두 시료를 모두 채점한 작기의 (확정 조합 − 대조) 차이를 평균해 패널원당 짝 차이 하나를 만들고, 그 짝 차이로
  구간을 낸다. 작기마다 맹검 부호가 다르다(작기마다 새로 만든다).
- 작기·선반 차이는 보정하지 않는다(사용자 가정 B6).
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import csv
import io
import math
import secrets
from typing import Iterable, Mapping

from herb_ai.core.hashing import content_hash
from herb_ai.domain.round_e import (
    SAMPLE_CODE,
    EProvisional,
    Interval,
    SensoryKey,
    SensoryProtocol,
    SensoryResult,
    SensoryScoreRow,
)
from herb_ai.stage_d.stats import t_interval

CSV_COLUMNS = ("panelist_id", "sample_code", "quality_score", "offflavor_score", "session_date")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"    # 헷갈리는 글자(I, O, 0, 1)를 뺀 부호 글자
CODE_LENGTH = 4


class SensoryError(ValueError):
    """관능 자료를 받을 수 없다(연구원에게 보일 사유)."""


def sensory_gate(role: str, form_required: bool) -> bool:
    """관능이 관문인가. [결정 E2] 연구원 확정(2026-12-14): FOLLOW_FORM이면 목적 양식 sensory_required를 따른다."""
    if role == "GATE":
        return True
    if role == "INFO":
        return False
    return bool(form_required)


def new_key(arm_ids: Iterable[str]) -> SensoryKey:
    """처리 칸마다 맹검 부호 하나를 운영체제 난수로 만든다(겹치지 않게)."""
    codes: dict[str, str] = {}
    for arm in arm_ids:
        while True:
            c = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if c not in codes:
                break
        codes[c] = str(arm)
    return SensoryKey(codes=codes)


def sample_assignment(plants: Iterable[tuple[str, str]], gcms_samples: Iterable[str], shelf_arms: Mapping[str, str],
                      plants_per_sample: int) -> dict[str, list[str]]:
    """처리 칸 → 관능 시료 식물 ID. plants: (식물 ID, 선반 ID). GC-MS 시료가 아닌 식물을 식물 ID 정렬 순서로
    plants_per_sample개 고른다. 모자라면 SensoryError."""
    gc = set(gcms_samples)
    out: dict[str, list[str]] = {}
    for shelf, arm in sorted(shelf_arms.items()):
        free = sorted(pid for pid, s in plants if s == shelf and pid not in gc)
        if len(free) < plants_per_sample:
            raise SensoryError(f"선반 {shelf}에 GC-MS 시료가 아닌 식물이 {len(free)}개라 관능 시료"
                               f"({plants_per_sample}개)를 만들 수 없다")
        out.setdefault(arm, []).extend(free[:plants_per_sample])
    return out


def parse_csv(text: str) -> list[SensoryScoreRow]:
    """관능 점수 CSV(열: panelist_id, sample_code, quality_score, offflavor_score, session_date) → 행."""
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    cols = tuple(reader.fieldnames or ())
    missing = [c for c in CSV_COLUMNS if c not in cols]
    if missing:
        raise SensoryError(f"관능 점수 CSV에 열 {missing}이 없다(열: {', '.join(CSV_COLUMNS)})")
    rows = []
    for i, r in enumerate(reader, start=2):
        try:
            rows.append(SensoryScoreRow(
                panelist_id=(r["panelist_id"] or "").strip(), sample_code=(r["sample_code"] or "").strip().upper(),
                quality_score=float(r["quality_score"]), offflavor_score=float(r["offflavor_score"]),
                session_date=(r["session_date"] or "").strip()))
        except (TypeError, ValueError) as e:
            raise SensoryError(f"관능 점수 CSV {i}번째 줄을 읽을 수 없다: {e}") from None
    if not rows:
        raise SensoryError("관능 점수 CSV에 자료 줄이 없다")
    return rows


def check_rows(rows: list[SensoryScoreRow], key: SensoryKey, protocol: SensoryProtocol,
               panel_ids: Iterable[str]) -> list[str]:
    """행 검사(문제 목록). 부호·패널원 등록·점수 범위·같은 패널원 같은 시료 중복."""
    problems = []
    panel = set(panel_ids)
    seen = set()
    for r in rows:
        if not SAMPLE_CODE.match(r.sample_code) or r.sample_code not in key.codes:
            problems.append(f"알 수 없는 시료 부호 {r.sample_code}")
        if panel and r.panelist_id not in panel:
            problems.append(f"등록되지 않은 패널원 {r.panelist_id}")
        for name, v in (("quality_score", r.quality_score), ("offflavor_score", r.offflavor_score)):
            if not (protocol.score_min <= v <= protocol.score_max):
                problems.append(f"{r.panelist_id} {r.sample_code} {name} {v:g}이 척도 "
                                f"{protocol.score_min:g}~{protocol.score_max:g} 밖이다")
        k = (r.panelist_id, r.sample_code)
        if k in seen:
            problems.append(f"패널원 {r.panelist_id}의 시료 {r.sample_code} 점수가 두 번 있다")
        seen.add(k)
    return problems


def _interval(xs: list[float], level: float) -> Interval:
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    lo, hi = t_interval(m, sd / math.sqrt(n), n - 1, level)
    return Interval(mean=m, lo=lo, hi=hi, df=n - 1, level=level)


def analyze(rows: list[SensoryScoreRow] | None, key: SensoryKey, *, cfm_arm: str, ctl_arm: str | None,
            protocol: SensoryProtocol, provisional: EProvisional, gate: bool, run_no: int,
            panel_ids: Iterable[str] = ()) -> SensoryResult:
    """관능 분석(E 작기 하나). rows가 None이거나 비면 MISSING. 행에 문제가 있으면 SensoryError(받기 전에 검사한다)."""
    return analyze_runs([SensoryRun(rows=rows, key=key, cfm_arm=cfm_arm, ctl_arm=ctl_arm, run_no=run_no)],
                        protocol=protocol, provisional=provisional, gate=gate, panel_ids=panel_ids)


class SensoryRun:
    """E 작기 하나의 관능 자료(점수 행, 맹검 부호, 처리 칸, 작기 번호)."""

    def __init__(self, *, rows: list[SensoryScoreRow] | None, key: SensoryKey, cfm_arm: str, ctl_arm: str | None,
                 run_no: int):
        self.rows, self.key, self.cfm_arm, self.ctl_arm, self.run_no = rows, key, cfm_arm, ctl_arm, int(run_no)


def _rows_hash(rows: list[SensoryScoreRow]) -> str:
    return content_hash([r.model_dump(mode="json") for r in sorted(rows, key=lambda r: (r.panelist_id, r.sample_code))])


def analyze_runs(runs: list[SensoryRun], *, protocol: SensoryProtocol, provisional: EProvisional, gate: bool,
                 panel_ids: Iterable[str] = ()) -> SensoryResult:
    """관능 분석(E 작기 하나 이상). [결정 E1-b] 여러 작기면 패널원별로 두 시료를 모두 채점한 작기의 짝 차이를 평균해
    패널원당 짝 차이 하나를 만든다. 작기 하나면 지금까지와 같은 결과다."""
    p = provisional                                     # [결정 E2] 연구원 확정(2026-12-14)
    role = "GATE" if gate else "INFO"
    margins = {"quality_margin": p.sensory_quality_margin, "offflavor_margin": p.sensory_offflavor_margin,
               "ci": p.sensory_ci, "min_panelists": p.sensory_min_panelists, "is_example": True}
    panel_ids = list(panel_ids)
    multi = len(runs) > 1
    if not any(r.rows for r in runs):
        return SensoryResult(role=role, status="MISSING", reasons=["관능 점수 자료가 없다"], margins=margins)
    if all(r.ctl_arm is None for r in runs):
        return SensoryResult(role=role, status="MISSING", margins=margins,
                             reasons=["E 작기에 대조 트레이가 없어 짝 차이를 계산할 수 없다"])
    diffs: dict[str, list[tuple[int, float, float]]] = {}
    reasons, ev, hashes = [], [], []
    for run in runs:
        if not run.rows:
            reasons.append(f"작기 {run.run_no}: 관능 점수 자료가 없다")
            continue
        if run.ctl_arm is None:
            reasons.append(f"작기 {run.run_no}: 대조 트레이가 없어 짝 차이를 계산할 수 없다")
            continue
        problems = check_rows(run.rows, run.key, protocol, panel_ids)
        if problems:
            raise SensoryError("관능 점수 자료 문제" + (f"(작기 {run.run_no})" if multi else "") + ": "
                               + "; ".join(problems))
        hashes.append(_rows_hash(run.rows))
        by: dict[str, dict[str, SensoryScoreRow]] = {}
        for r in run.rows:
            by.setdefault(r.panelist_id, {})[run.key.codes[r.sample_code]] = r
        for pid in sorted(by):
            s = by[pid]
            if run.cfm_arm not in s or run.ctl_arm not in s:
                reasons.append(f"패널원 {pid}" + (f"(작기 {run.run_no})" if multi else "")
                               + ": 두 시료 점수가 모두 있지 않아 뺐다")
                continue
            diffs.setdefault(pid, []).append((run.run_no, s[run.cfm_arm].quality_score - s[run.ctl_arm].quality_score,
                                              s[run.cfm_arm].offflavor_score - s[run.ctl_arm].offflavor_score))
            ev.append(f"MEAS:SENS:{run.run_no}:{pid}")
    per = []
    for pid in sorted(diffs):
        xs = diffs[pid]
        row = {"panelist_id": pid, "quality_diff": sum(x[1] for x in xs) / len(xs),
               "offflavor_diff": sum(x[2] for x in xs) / len(xs)}
        if multi:
            row["runs"] = [x[0] for x in xs]
        per.append(row)
    if multi:
        reasons.append("[결정 E1-b] 패널원별로 두 시료를 모두 채점한 작기의 짝 차이를 평균해 패널원당 짝 차이 하나로 썼다")
    data_hash = (hashes[0] if len(hashes) == 1 and not multi else content_hash(hashes)) if hashes else None
    n = len(per)
    if n < 2:
        return SensoryResult(role=role, status="MISSING", n_panelists=n, per_panelist=per, data_hash=data_hash,
                             evidence_ids=ev, margins=margins,
                             reasons=reasons + [f"짝 차이를 낸 패널원이 {n}명이라 구간을 낼 수 없다"])
    q = _interval([x["quality_diff"] for x in per], p.sensory_ci)
    o = _interval([x["offflavor_diff"] for x in per], p.sensory_ci)
    enough = n >= p.sensory_min_panelists
    noninf = enough and q.lo >= p.sensory_quality_margin and o.hi <= p.sensory_offflavor_margin
    reasons.append(f"품질 점수 차 {100 * p.sensory_ci:g}% 구간 [{q.lo:.3g}, {q.hi:.3g}], 기준 하한 ≥ "
                   f"{p.sensory_quality_margin:g}(예시)")
    reasons.append(f"이취 점수 차 {100 * p.sensory_ci:g}% 구간 [{o.lo:.3g}, {o.hi:.3g}], 기준 상한 ≤ "
                   f"{p.sensory_offflavor_margin:g}(예시)")
    if gate:
        if not enough:
            status = "MISSING"
            reasons.append(f"패널원 {n}명 < 최소 {p.sensory_min_panelists}명(예시)")
        else:
            status = "PASS" if noninf else "NOT_PASS"
    else:
        status = "INFO_ONLY"
    return SensoryResult(role=role, status=status, noninferior=noninf, n_panelists=n, quality_diff=q,
                         offflavor_diff=o, per_panelist=per, data_hash=data_hash, evidence_ids=ev, reasons=reasons,
                         margins=margins)
