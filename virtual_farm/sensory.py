"""가상 관능 패널(가정값). E 단계 시험용으로 관능 점수 CSV를 만든다. 실제 관능평가 결과가 아니다.

가상 시설은 맹검 부호 파일(e/sensory_key.json)을 읽어 어느 부호가 확정 조합인지 안다(가상 시설만 정답을 안다).
점수: 품질은 기준 6, 이취는 기준 2에 패널원별 작은 잡음을 더하고 확정 조합 시료에 quality_shift·offflavor_shift를
더한다. 척도 1~9로 자른다. 모두 가정값이다. herb_ai는 이 모듈을 import하지 않는다.
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import numpy as np

BASE_QUALITY = 6.0          # 가정값
BASE_OFFFLAVOR = 2.0        # 가정값
NOISE_SD = 0.5              # 가정값
PANELIST_SD = 0.4           # 패널원별 치우침(가정값)


def panel_scores(codes: dict[str, str], cfm_arm: str, panelists: list[str], seed: int, *,
                 quality_shift: float = 0.0, offflavor_shift: float = 0.0, score_min: float = 1.0,
                 score_max: float = 9.0, session_date: str = "2026-12-14") -> str:
    """부호 → 처리 칸 표로 관능 점수 CSV 글자를 만든다."""
    rng = np.random.default_rng(seed)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["panelist_id", "sample_code", "quality_score", "offflavor_score", "session_date"])
    for p in panelists:
        bias = rng.normal(0.0, PANELIST_SD)
        for code in sorted(codes):
            is_cfm = codes[code] == cfm_arm
            q = BASE_QUALITY + bias + rng.normal(0.0, NOISE_SD) + (quality_shift if is_cfm else 0.0)
            o = BASE_OFFFLAVOR + rng.normal(0.0, NOISE_SD) + (offflavor_shift if is_cfm else 0.0)
            q = float(np.clip(round(q, 1), score_min, score_max))
            o = float(np.clip(round(o, 1), score_min, score_max))
            w.writerow([p, code, f"{q:g}", f"{o:g}", session_date])
    return buf.getvalue()


def write_panel_csv(pdir: Path, out: Path, seed: int, *, attempt: int = 1, **kw) -> Path:
    """E 프로젝트 폴더의 맹검 부호·E 설계·E 입력을 읽어 가상 관능 점수 CSV를 쓴다.
    attempt: 몇 번째 E 작기인가(다시 기른 작기는 e/attempt<i>/의 부호·설계를 읽는다. 패널원은 같은 등록 명단)."""
    pdir = Path(pdir)
    base = pdir / "e" if attempt <= 1 else pdir / "e" / f"attempt{attempt}"
    key = json.loads((base / "sensory_key.json").read_text(encoding="utf-8"))
    design = json.loads((base / "e_design.json").read_text(encoding="utf-8"))
    inp = json.loads((pdir / "e" / "e_input.json").read_text(encoding="utf-8"))
    panel = [p["panelist_id"] for p in inp.get("panel") or []]
    sens = inp.get("sensory") or {}
    text = panel_scores(key["codes"], design["cfm_arm"], panel, seed, score_min=sens.get("score_min", 1.0),
                        score_max=sens.get("score_max", 9.0), **kw)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out
