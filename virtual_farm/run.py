"""가상 재배 시설로 B 단계 6~7번을 돌리는 명령. herb_ai 쪽 명령은 herb_ai.stage_b.cli.

python -m virtual_farm.run --project <ID> [--days N] [--fault HVAC_FAILURE:10:4.0] [--mode MOCK|CLAUDE|AUTO]
이상이 생기면 멈춘다. 연구원이 OPERATION_EVENT 검수지를 처리한 뒤 다시 실행하면 이어 간다.
작기가 끝나면 수확·GC-MS 결과를 프로젝트의 data/에 넣는다(그다음 lock-data).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from herb_ai.stage_a.cli import make_client
from herb_ai.stage_b.pipeline import StageB
from virtual_farm.lab import VirtualLab


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="virtual_farm.run")
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--days", type=int)
    ap.add_argument("--fault", action="append", default=[], help="종류:시작일:크기 (예: HVAC_FAILURE:10:4.0)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--mode", default="MOCK", choices=["AUTO", "MOCK", "CLAUDE"])
    a = ap.parse_args(argv)
    pdir = Path(a.projects_dir) / a.project
    st = StageB(pdir, Path(a.corpus_dir) / a.project, make_client(a.mode))
    cfg_path = pdir / "virtual_farm_config.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    else:
        faults = [{"kind": k, "start_day": int(d), "delta": float(x)} for k, d, x in (f.split(":") for f in a.fault)]
        cfg = {"seed": a.seed, "faults": faults}
        cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    lab = VirtualLab(st.form.crop_profile_id, cfg["seed"], cfg["faults"], pdir / "virtual_farm_state.json")
    st.start_cultivation(lab)
    r = st.run_days(lab, a.days)
    print(json.dumps(r, ensure_ascii=False, indent=1))
    if r["status"] == "DONE" and not st._cult()["harvested"]:
        print(json.dumps(st.harvest(lab), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
