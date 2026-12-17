"""가상 재배 시설로 재배 실행(B 단계 6~7번, C 단계 10번, D 단계 14번)을 돌리는 명령. herb_ai 쪽 명령은 각 단계의 cli.

python -m virtual_farm.run --project <ID> [--run K] [--days N] [--fault HVAC_FAILURE:10:4.0] [--mode MOCK|CLAUDE|AUTO]
                           [--truth-variant V1]
--run K: 작기 K. D 단계 프로젝트(`StageD`)가 C 작기(1차수)와 D 작기(2차수~, 설계 d/round<k>/design.json)를 모두
  찾는다. 없으면 0차수(B 단계). D 작기는 시작 전에 원장 게이트(G-LEDGER)를 통과해야 한다.
--truth-variant: 가상 시설 정답 변형(virtual_farm/truth/variants/, 모두 가정값). 프로젝트 폴더의
  virtual_farm_variant.json에 처음 쓴 값을 기록하고, 다른 작기에서 다른 변형을 요청하면 거부한다(C와 D가 같은
  정답이어야 합동 분석이 성립한다). 주지 않으면 기록된 값을 쓰고, 기록이 없으면 기본 정답을 쓴다.
  작기 설정 virtual_farm_config.json에도 남겨 재개 때 같은 변형을 쓴다.
이상이 생기면 멈춘다. 연구원이 OPERATION_EVENT 검수지를 처리한 뒤 다시 실행하면 이어 간다.
작기가 끝나면 수확·GC-MS 결과를 그 작기의 data/에 넣는다(그다음 lock-data).
0차수는 검수(2026-12-12)된 가상 시설 계산 그대로다(facility_seed 없음). C·D 작기는 선반 고유 효과를
facility_seed(= --seed)로 작기마다 같게 두므로 C와 D 자료를 합칠 수 있다. 0차수와 C·D의 가상 선반 효과는 서로
다르다(가상 시설의 한계). 처리 반응의 기준점은 C·D 모두 0차수 설정값이다. 작기 K의 가상 시설 시드는 --seed + K × 101이다.
C·D 작기의 facility_seed는 프로젝트 안 모든 C·D 작기 설정에서 같아야 한다. 다른 --seed로 새 작기를 시작하면 거부한다(2).
승인 사슬이 무효(STALE)이거나 원장 게이트에 걸리면 "중단: …"을 쓰고 종료 코드 1을 돌려준다(정답 변형·선반 시드 거부는 2).
E 단계 프로젝트(e/e_input.json이 있다)는 `StageE`로 연다. E 확인 재배 작기도 --run K로 돌린다.
--sensory: E 작기를 수확한 뒤 가상 관능 패널(virtual_farm/sensory.py, 가정값) 점수 CSV를 만들어 관능 자료로 등록한다
  (먼저 `herb_ai.stage_e.cli sensory-sheet`). 실제 관능평가 결과가 아니다. 다시 기른 E 작기([결정 E1-b])면 그 작기의
  부호(e/attempt<i>/)로 만든다. 다시 기른 E 작기도 --run K로 기른다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from herb_ai.stage_a.cli import make_client
from herb_ai.stage_a.pipeline import StageError
from herb_ai.stage_d.pipeline import StageD
from herb_ai.stage_e.pipeline import StageE
from virtual_farm.lab import TruthVariantError, VirtualLab, load_truth, truth_hash

VARIANT_FILE = "virtual_farm_variant.json"
CONFIG_FILE = "virtual_farm_config.json"


def _recorded_configs(pdir: Path, skip: Path | None = None) -> dict[str, str | None]:
    """프로젝트 안의 모든 작기 설정(0차수, C·D 작기)에 남은 정답 변형. 키가 없는 설정은 기본 정답(None)이다."""
    out = {}
    for p in sorted(Path(pdir).rglob(CONFIG_FILE)):
        if skip is not None and p.resolve() == Path(skip).resolve():
            continue
        out[p.relative_to(pdir).as_posix()] = json.loads(p.read_text(encoding="utf-8")).get("truth_variant")
    return out


def check_truth_variant(pdir: Path, crop_profile_id: str, requested: str | None, cfg: dict | None,
                        cfg_path: Path | None = None) -> str | None:
    """이번 실행이 쓸 정답 변형을 정한다. 파일은 쓰지 않는다. 어긋나면 TruthVariantError.

    - cfg(이 작기 설정이 이미 있으면 재개): 그 설정의 변형을 쓴다. 요청이 다르면 거부한다.
    - 아니면 프로젝트 기록(virtual_farm_variant.json)의 변형, 기록도 없으면 요청값(없으면 기본 정답).
    - 프로젝트 기록과 다른 작기 설정에 남은 변형이 모두 같아야 한다(이 기능 전에 만든 설정은 기본 정답으로 본다).
    - 기록된 정답 해시와 지금 정답 파일의 해시가 같아야 한다(작기 사이에 정답 파일이 바뀌면 거부)."""
    lock_path = Path(pdir) / VARIANT_FILE
    lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else None
    if cfg is not None:
        effective, origin = cfg.get("truth_variant"), "이 작기 설정"
    elif lock is not None:
        effective, origin = lock["truth_variant"], VARIANT_FILE
    else:
        effective, origin = requested, None
    if requested is not None and requested != effective:
        raise TruthVariantError(f"요청한 정답 변형: {requested!r}, {origin}에 기록된 변형: {effective!r}. "
                                "C와 D 작기는 같은 정답이어야 한다")
    if lock is not None and lock["truth_variant"] != effective:
        raise TruthVariantError(f"이 작기 설정의 정답 변형({effective!r})이 {VARIANT_FILE}의 "
                                f"변형({lock['truth_variant']!r})과 다르다")
    others = {k: v for k, v in _recorded_configs(pdir, cfg_path).items() if v != effective}
    if others:
        raise TruthVariantError(f"다른 작기 설정의 정답 변형이 {effective!r}와 다르다: {others}")
    h = truth_hash(load_truth(crop_profile_id, effective))         # 변형 이름과 파일 형식도 여기서 검사한다
    if lock is not None and lock.get("truth_hash") != h:
        raise TruthVariantError(f"{VARIANT_FILE}에 기록한 뒤 정답 파일 내용이 바뀌었다(변형 {effective!r}). "
                                "같은 정답으로 합동 분석할 수 없다")
    return effective


def check_facility_seed(pdir: Path, requested: int, cfg: dict | None, cfg_path: Path | None = None) -> int:
    """C·D 작기의 선반 고유 효과 시드(facility_seed)를 정한다. 파일은 쓰지 않는다. 어긋나면 TruthVariantError.

    설계 9.4절: facility_seed = seed(C와 같음)여야 선반 고유 효과가 C와 D에서 같아 자료를 합칠 수 있다.
    - cfg(이 작기 설정이 이미 있으면 재개): 그 설정의 값을 쓴다(재개 때 --seed는 쓰지 않는다).
    - 아니면 요청값(--seed). 다른 C·D 작기 설정에 남은 facility_seed와 모두 같아야 한다(0차수 설정은 값이 없어 뺀다)."""
    if cfg is not None and cfg.get("facility_seed") is not None:
        return int(cfg["facility_seed"])
    others = {}
    for p in sorted(Path(pdir).rglob(CONFIG_FILE)):
        if cfg_path is not None and p.resolve() == Path(cfg_path).resolve():
            continue
        fs = json.loads(p.read_text(encoding="utf-8")).get("facility_seed")
        if fs is not None and int(fs) != int(requested):
            others[p.relative_to(pdir).as_posix()] = fs
    if others:
        raise TruthVariantError(f"요청한 가상 시설 선반 시드(--seed {requested})가 다른 작기 설정의 facility_seed와 "
                                f"다르다: {others}. C와 D 작기는 같은 선반 고유 효과여야 합동 분석이 성립한다")
    return int(requested)


def record_truth_variant(pdir: Path, crop_profile_id: str, variant: str | None, first_run: int) -> Path:
    """프로젝트의 정답 변형을 처음 한 번만 기록한다(이미 있으면 그대로 둔다)."""
    path = Path(pdir) / VARIANT_FILE
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "truth_variant": variant, "crop_profile_id": crop_profile_id,
            "truth_hash": truth_hash(load_truth(crop_profile_id, variant)), "first_run": first_run,
            "note": "가상 재배 시설 정답 변형(가정값). 처음 작기의 값으로 고정하며 다른 변형은 거부한다",
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="virtual_farm.run")
    ap.add_argument("--project", required=True)
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--days", type=int)
    ap.add_argument("--run", type=int, help="C·D 단계 작기 번호(없으면 0차수)")
    ap.add_argument("--fault", action="append", default=[], help="종류:시작일:크기 (예: HVAC_FAILURE:10:4.0)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--mode", default="MOCK", choices=["AUTO", "MOCK", "CLAUDE"])
    ap.add_argument("--truth-variant", default=None, help="가상 시설 정답 변형 이름(예: V1). 가정값")
    ap.add_argument("--sensory", action="store_true",
                    help="E 작기 수확 뒤 가상 관능 패널 점수를 만들어 등록한다(가정값, E 단계 프로젝트만)")
    a = ap.parse_args(argv)
    pdir = Path(a.projects_dir) / a.project
    cls = StageE if (pdir / "e" / "e_input.json").exists() else StageD
    st = cls(pdir, Path(a.corpus_dir) / a.project, make_client(a.mode))
    if a.sensory:
        return _sensory(st, pdir, a)
    scope, anchor = st, None
    try:
        if a.run:
            anchor = st.plan.setpoints.model_dump()   # 처리 반응 기준점 = 0차수 설정값(C·D 작기 모두)
            scope = st.run_scope(a.run)               # C 작기면 C 범위, D 작기면 D 범위
    except (StageError, ValueError, OSError) as e:
        print(f"중단: {e}", file=sys.stderr)
        return 1
    crop = st.form.crop_profile_id
    cfg_path = pdir / scope._r(CONFIG_FILE)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else None
    try:
        variant = check_truth_variant(pdir, crop, a.truth_variant, cfg, cfg_path)
        facility_seed = check_facility_seed(pdir, a.seed, cfg, cfg_path) if a.run else None
    except TruthVariantError as e:
        print(f"거부: {e}", file=sys.stderr)
        return 2
    new_cfg = cfg is None
    if new_cfg:
        faults = [{"kind": k, "start_day": int(d), "delta": float(x)} for k, d, x in (f.split(":") for f in a.fault)]
        cfg = {"seed": a.seed + (a.run or 0) * 101, "faults": faults}
        if a.run:
            cfg["facility_seed"] = facility_seed
        if variant is not None:                  # 기본 정답이면 설정 파일 형식을 그대로 둔다
            cfg["truth_variant"] = variant
    if variant is not None:
        print(f"가상 시설 정답 변형: {variant}(가정값)", file=sys.stderr)
    lab = VirtualLab(crop, cfg["seed"], cfg["faults"], pdir / scope._r("virtual_farm_state.json"),
                     facility_seed=cfg.get("facility_seed"), anchor_setpoints=anchor, truth_variant=variant)
    try:
        scope.start_cultivation(lab)
        if new_cfg:
            # 작기를 실제로 시작한 뒤에만 설정을 남긴다. 시작이 거부되면(G-LEDGER·STALE) 설정이 남지 않아,
            # 다시 실행할 때 그때의 인자(--seed·--fault·--truth-variant)를 쓴다
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
        record_truth_variant(pdir, crop, variant, a.run or 0)      # 작기를 실제로 시작한 뒤 처음 값을 고정한다
        r = scope.run_days(lab, a.days)
        print(json.dumps(r, ensure_ascii=False, indent=1))
        if r["status"] == "DONE" and not scope._cult()["harvested"]:
            print(json.dumps(scope.harvest(lab), ensure_ascii=False, indent=1))
    except (StageError, ValueError, OSError) as e:          # 승인 사슬 무효(STALE)·원장 게이트 등
        print(f"중단: {e}", file=sys.stderr)
        return 1
    return 0


def _sensory(st, pdir: Path, a) -> int:
    """E 작기 수확 뒤 가상 관능 점수를 만들어 등록한다."""
    from virtual_farm.sensory import write_panel_csv
    if not isinstance(st, StageE):
        print("중단: --sensory는 E 단계 프로젝트(e/e_input.json)에서만 쓴다", file=sys.stderr)
        return 1
    try:
        run = st._e_run()                       # 지금 E 작기(다시 기른 작기 포함, [결정 E1-b])
        if not st.run_scope(run.run_no)._cult().get("harvested"):
            raise StageError(f"E 작기 {run.run_no}를 아직 수확하지 않았다")
        out = write_panel_csv(pdir, pdir / st._f("e/virtual_sensory.csv"), a.seed + run.run_no * 101,
                              attempt=st._attempt())
        print(json.dumps(st.import_sensory(out), ensure_ascii=False, indent=1))
    except (StageError, ValueError, OSError) as e:
        print(f"중단: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
