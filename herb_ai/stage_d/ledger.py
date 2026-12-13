"""예측 원장(결정론, 추가 전용). 설계 docs/decisions/stage_d_design.md 8.4·9.3절(명세 P9 층, G-LEDGER).

- 파일 `d/ledger.jsonl`: 한 줄에 항목 하나. 항목 = {seq, prev_hash, registered_at, prediction, entry_hash}.
  `entry_hash` = SHA-256(정렬 JSON, 자기 해시 `entry_hash`를 뺀 항목), `prev_hash`는 앞 항목의 `entry_hash`
  (첫 항목은 "GENESIS")다. 그래서 한 줄을 고치거나 지우거나 순서를 바꾸면 `verify`가 잡는다.
- 추가는 멱등이다. 같은 예측 ID·같은 내용이면 다시 쓰지 않고, 같은 ID·다른 내용이면 거부한다(덮어쓰지 않는다).
- 작기 시작 게이트(`check_gate`): 처리 × 지표 예측이 모두 있고, 사슬이 이어지고, 예측 묶음 해시가 DESIGN 승인
  산출물과 같고, 등록 시각이 작기 시작 시각보다 앞이어야 한다. 해석 게이트도 같은 검사를 쓴다.
- 채점(`score`): z = (관측 − 평균)/sd(등록 sd에 설계 관측 잡음이 이미 들어 있으므로 se_관측을 다시 더하지 않는다.
  모형 sd만 넘길 때는 √(sd² + se_관측²)), 80% 구간 포함(in80), 구간 점수(α = 0.2, 예시),
  등급 HIT(in80) · MISS(|z| ≤ 2.5, 예시) · SURPRISE(|z| > 2.5) · UNOBSERVABLE(HELD로 관측 없음).
- 보정 통계(`calibration`): 채점 가능한 예측이 10개(예시) 미만이면 INSUFFICIENT로 표시만 한다.
`herb_ai.llm`·`herb_ai.agents`·`anthropic`을 import하지 않는다.
"""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Iterable

from pydantic import ValidationError

from herb_ai.core.hashing import canonical_json, content_hash
from herb_ai.domain.round_d import LedgerPrediction

GENESIS = "GENESIS"
INTERVAL_ALPHA = 0.2          # 80% 구간 점수의 α(예시)
SURPRISE_Z = 2.5              # SURPRISE 기준 |z|(예시, StopRuleSpec.surprise_z와 같은 값)
CALIBRATION_MIN_N = 10        # 보정 통계를 판단에 쓰는 최소 예측 수(예시)
NOMINAL_COVERAGE = 0.8        # 80% 구간의 명목 포함률
_WILSON_Z = 1.959963984540054   # 95% Wilson 구간


def predictions_hash(predictions: Iterable[LedgerPrediction | dict]) -> str:
    """예측 묶음 해시: 예측 ID 순으로 정렬한 예측 목록의 정렬 JSON SHA-256. DESIGN 산출물과 원장 게이트가 같이 쓴다."""
    preds = [_pred(p) for p in predictions]
    return content_hash([p.model_dump(mode="json") for p in sorted(preds, key=lambda p: p.prediction_id)])


def _pred(p) -> LedgerPrediction:
    return p if isinstance(p, LedgerPrediction) else LedgerPrediction.model_validate(p)


def _entry_hash(entry: dict) -> str:
    return content_hash({k: v for k, v in entry.items() if k != "entry_hash"})


def _time(s: str) -> datetime:
    try:
        return datetime.fromisoformat(str(s))
    except ValueError:
        raise ValueError(f"시각 형식(ISO 8601)이 아니다: {s}") from None


def _before(a: str, b: str) -> bool:
    try:
        return _time(a) < _time(b)
    except TypeError:
        raise ValueError(f"시간대가 있는 시각과 없는 시각을 비교할 수 없다: {a}, {b}") from None


class Ledger:
    """추가 전용 예측 원장(`d/ledger.jsonl`)."""

    def __init__(self, path):
        self.path = Path(path)

    # ------------------------------------------------------------ 읽기
    def _lines(self) -> list[str]:
        if not self.path.exists():
            return []
        return [l for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def entries(self) -> list[dict]:
        """모든 항목(파일 순서). 줄을 JSON으로 읽을 수 없으면 ValueError."""
        out = []
        for i, line in enumerate(self._lines(), 1):
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                raise ValueError(f"원장 {i}번째 줄을 읽을 수 없다") from None
        return out

    def head(self) -> str:
        """머리 해시(마지막 항목의 entry_hash, 비었으면 GENESIS)."""
        es = self.entries()
        return es[-1]["entry_hash"] if es else GENESIS

    def predictions(self) -> list[LedgerPrediction]:
        return [LedgerPrediction.model_validate(e["prediction"]) for e in self.entries()]

    def for_design(self, design_id: str) -> list[LedgerPrediction]:
        """한 DESIGN의 예측(등록 순서)."""
        return [p for p in self.predictions() if p.design_id == design_id]

    # ------------------------------------------------------------ 검증
    def verify(self) -> dict:
        """사슬 검증: {ok, n, head, problems}. 줄 형식, 순번, prev_hash 연결, entry_hash 재계산, 예측 형식,
        예측 ID 중복, 등록 시각 역행을 본다."""
        problems: list[str] = []
        prev, seen, last_t = GENESIS, set(), None
        n = 0
        for i, line in enumerate(self._lines(), 1):
            n = i
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                problems.append(f"{i}번째 줄: JSON이 아니다")
                prev = None
                continue
            if not isinstance(e, dict) or set(e) != {"seq", "prev_hash", "registered_at", "prediction", "entry_hash"}:
                problems.append(f"{i}번째 줄: 항목 키가 다르다")
                prev = e.get("entry_hash") if isinstance(e, dict) else None
                continue
            if e["seq"] != i:
                problems.append(f"{i}번째 줄: 순번 {e['seq']} ≠ {i}")
            if prev is not None and e["prev_hash"] != prev:
                problems.append(f"{i}번째 줄: prev_hash가 앞 항목과 이어지지 않는다")
            if _entry_hash(e) != e["entry_hash"]:
                problems.append(f"{i}번째 줄: entry_hash가 내용과 다르다(변조)")
            try:
                p = LedgerPrediction.model_validate(e["prediction"])
                if p.prediction_id in seen:
                    problems.append(f"{i}번째 줄: 예측 ID {p.prediction_id} 중복")
                seen.add(p.prediction_id)
            except ValidationError:
                problems.append(f"{i}번째 줄: 예측 형식이 아니다")
            try:
                t = _time(e["registered_at"])
                if last_t is not None and t < last_t:
                    problems.append(f"{i}번째 줄: 등록 시각이 앞 항목보다 이르다")
                last_t = t
            except (ValueError, TypeError):
                problems.append(f"{i}번째 줄: 등록 시각을 읽을 수 없다")
            prev = e["entry_hash"]
        head = prev if (n and prev) else (GENESIS if not n else None)
        return {"ok": not problems, "n": n, "head": head, "problems": problems}

    # ------------------------------------------------------------ 추가
    def append(self, predictions: Iterable[LedgerPrediction | dict], registered_at: str, *,
               started_at: str | None = None) -> str:
        """예측 묶음을 추가하고 머리 해시를 돌려준다(멱등).

        - 사슬이 깨져 있으면 추가하지 않는다(ValueError).
        - 이미 같은 내용으로 있는 예측은 건너뛴다. 같은 ID·다른 내용이면 ValueError.
        - started_at(그 차수 첫 작기 시작 시각)이 있고 새로 쓸 예측이 있으면 registered_at < started_at이어야 한다.
        """
        preds = [_pred(p) for p in predictions]
        ids = [p.prediction_id for p in preds]
        if len(set(ids)) != len(ids):
            raise ValueError("예측 묶음 안에 같은 예측 ID가 있다")
        _time(registered_at)
        check = self.verify()
        if not check["ok"]:
            raise ValueError(f"원장 사슬이 깨져 있어 추가하지 않는다: {check['problems']}")
        existing = {e["prediction"]["prediction_id"]: e["prediction"] for e in self.entries()}
        new = []
        for p in preds:
            dumped = p.model_dump(mode="json")
            if p.prediction_id in existing:
                if canonical_json(existing[p.prediction_id]) != canonical_json(dumped):
                    raise ValueError(f"예측 {p.prediction_id}은 이미 다른 내용으로 등록되어 있다(원장은 추가 전용)")
                continue
            new.append(dumped)
        if not new:
            return check["head"]
        if started_at is not None and not _before(registered_at, started_at):
            raise ValueError(f"작기 시작({started_at}) 뒤에는 예측을 등록할 수 없다")
        es = self.entries()
        if es and _before(registered_at, es[-1]["registered_at"]):
            raise ValueError("등록 시각이 원장의 마지막 항목보다 이르다")
        prev, seq = check["head"], len(es)
        lines = []
        for d in new:
            seq += 1
            e = {"seq": seq, "prev_hash": prev, "registered_at": registered_at, "prediction": d}
            e["entry_hash"] = _entry_hash(e)
            lines.append(canonical_json(e))
            prev = e["entry_hash"]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 마지막 JSON 레코드가 유효해도 파일 끝 개행은 생략되어 있을 수 있다.
        separator = ""
        if es:
            with self.path.open("rb") as tail:
                tail.seek(-1, 2)
                if tail.read(1) != b"\n":
                    separator = "\n"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(separator + "".join(l + "\n" for l in lines))
        return prev

    # ------------------------------------------------------------ 게이트
    def check_gate(self, design_id: str, required: Iterable[tuple[str, str]], expected_hash: str,
                   start_at: str | None) -> dict:
        """작기 시작·해석 게이트(G-LEDGER, 설계 9.3절): {ok, problems, n_predictions, head}.

        1. required의 (처리 ID, 지표)가 모두 그 DESIGN 예측으로 원장에 있다(빠지면 MISSING)
        2. 사슬이 처음부터 이어진다(CHAIN)
        3. 그 DESIGN 예측 묶음 해시가 DESIGN 승인 산출물의 해시(expected_hash)와 같다(HASH)
        4. 등록 시각이 작기 시작 시각 start_at보다 앞이다(LATE, start_at이 None이면 검사하지 않는다)
        """
        problems: list[str] = []
        check = self.verify()
        if not check["ok"]:
            problems.append(f"CHAIN: {check['problems']}")
            return {"ok": False, "problems": problems, "n_predictions": 0, "head": check["head"]}
        entries = [e for e in self.entries() if e["prediction"]["design_id"] == design_id]
        preds = [LedgerPrediction.model_validate(e["prediction"]) for e in entries]
        have = {(p.treatment_id, p.metric) for p in preds}
        missing = sorted(set(map(tuple, required)) - have)
        if missing:
            problems.append(f"MISSING: 원장에 없는 처리 × 지표 {missing}")
        if predictions_hash(preds) != expected_hash:
            problems.append("HASH: 원장의 예측 묶음 해시가 DESIGN 승인 산출물과 다르다")
        if start_at is not None:
            late = [e["prediction"]["prediction_id"] for e in entries if not _before(e["registered_at"], start_at)]
            if late:
                problems.append(f"LATE: 작기 시작 뒤에 등록된 예측 {late}")
        return {"ok": not problems, "problems": problems, "n_predictions": len(preds), "head": check["head"]}


# ---------------------------------------------------------------- 채점

def score(pred: LedgerPrediction | dict, observed: float | None, se_obs: float | None, z_cut: float = SURPRISE_Z, *,
          alpha: float = INTERVAL_ALPHA, current_target_review_id: str | None = None,
          sd_includes_obs_noise: bool = True) -> dict:
    """예측 하나 채점(설계 8.4절). observed가 None이면(HELD) UNOBSERVABLE이다.
    목표 승인 ID가 예측에 기록된 것과 다르면 예측에 기록된 기준으로 채점하고 comparison_break = True로 표시한다.

    z의 분모: 원장 예측 sd는 등록할 때 그 차수 설계의 관측 잡음(대비 분산 배수 × 단위 분산)을 이미 넣은
    예측 분포의 sd다(`surrogate.predict_point`의 noise_multiplier). 그래서 기본(sd_includes_obs_noise=True)은
    z = (관측 − 평균)/sd이고 se_obs는 기록만 한다. 관측 잡음을 한 번 더 더하면 z가 줄어 SURPRISE를 놓친다
    (검토 stats-D-STAT-03). 모형 불확실성만 담은 sd를 넘길 때만 False로 두어 √(sd² + se_obs²)를 쓴다.
    분모가 0이면 다른 쪽(se_obs)을 쓴다."""
    p = _pred(pred)
    out = {"prediction_id": p.prediction_id, "treatment_id": p.treatment_id, "arm_id": p.arm_id, "metric": p.metric,
           "scale": p.scale, "mean": p.mean, "sd": p.sd, "lo80": p.lo80, "hi80": p.hi80, "observed": observed,
           "se_obs": se_obs, "z": None, "in80": None, "interval_score": None, "grade": "UNOBSERVABLE",
           "comparison_break": (current_target_review_id is not None
                                and current_target_review_id != p.target_review_id)}
    if observed is None:
        return out
    if not math.isfinite(observed):
        raise ValueError("관측값이 유한하지 않다")
    se = float(se_obs or 0.0)
    if se < 0:
        raise ValueError("관측 표준오차는 0 이상이어야 한다")
    denom = (p.sd if p.sd > 0 else se) if sd_includes_obs_noise else math.sqrt(p.sd ** 2 + se ** 2)
    out["z_denominator"] = "PREDICTIVE_SD" if (sd_includes_obs_noise and p.sd > 0) else (
        "SE_OBS" if sd_includes_obs_noise else "SD_AND_SE_OBS")
    if denom > 0:
        z = (observed - p.mean) / denom
    else:
        z = 0.0 if observed == p.mean else math.copysign(math.inf, observed - p.mean)
    in80 = p.lo80 <= observed <= p.hi80
    width = p.hi80 - p.lo80
    pen = (2 / alpha) * ((p.lo80 - observed) if observed < p.lo80 else (observed - p.hi80) if observed > p.hi80 else 0.0)
    grade = "HIT" if in80 else ("MISS" if abs(z) <= z_cut else "SURPRISE")
    out.update(z=(z if math.isfinite(z) else None), in80=in80, interval_score=width + pen, grade=grade)
    return out


def _wilson(k: int, n: int) -> tuple[float, float]:
    p = k / n
    z2 = _WILSON_Z ** 2
    c = (p + z2 / (2 * n)) / (1 + z2 / n)
    h = _WILSON_Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, c - h), min(1.0, c + h)


def calibration(scores: Iterable[dict], min_n: int = CALIBRATION_MIN_N) -> dict:
    """원장 보정 통계(설계 5.4·8.4절): 80% 구간 포함률, Wilson 95% 구간, 평균 z, 평균 구간 점수, SURPRISE 수.

    status: n < min_n(예시 10)이면 INSUFFICIENT(표시만). 그 밖에는 Wilson 상한 < 0.8이면 OVERCONFIDENT(보수 모드로),
    Wilson 하한 > 0.8이면 UNDERCONFIDENT, 그 밖은 CALIBRATED. UNOBSERVABLE은 세지 않는다."""
    allx = list(scores)
    s = [x for x in allx if x.get("grade") != "UNOBSERVABLE" and x.get("in80") is not None]
    n = len(s)
    out = {"n": n, "n_unobservable": len(allx) - n, "coverage80": None, "wilson95": None, "mean_z": None, "mean_abs_z": None,
           "mean_interval_score": None, "n_surprise": sum(1 for x in s if x["grade"] == "SURPRISE"),
           "status": "INSUFFICIENT", "min_n": min_n, "nominal": NOMINAL_COVERAGE, "is_example": True}
    if n == 0:
        return out
    k = sum(1 for x in s if x["in80"])
    zs = [x["z"] for x in s if x.get("z") is not None]
    lo, hi = _wilson(k, n)
    out.update(coverage80=round(k / n, 6), wilson95=(round(lo, 6), round(hi, 6)),
               mean_z=round(sum(zs) / len(zs), 6) if zs else None,
               mean_abs_z=round(sum(abs(z) for z in zs) / len(zs), 6) if zs else None,
               mean_interval_score=round(sum(x["interval_score"] for x in s) / n, 6))
    if n >= min_n:
        out["status"] = "OVERCONFIDENT" if hi < NOMINAL_COVERAGE else (
            "UNDERCONFIDENT" if lo > NOMINAL_COVERAGE else "CALIBRATED")
    return out
