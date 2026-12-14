"""단계 시작점 만들기(시연용). B·C·D 단계를 따로 실행해 볼 수 있게, 앞 단계를 끝낸 프로젝트를 만든다.

각 단계 명령은 같은 프로젝트 폴더에 앞 단계 승인 기록이 있어야 돈다(예: C는 A·B 승인이 있어야 한다).
이 스크립트는 앞 단계를 다음 재료로 자동으로 끝내고, 고른 단계의 첫 명령 직전에서 멈춘다.

- 가짜 논문 5편과 그 원문(tests/fixtures/stage_a/papers.py, 데이터만 있는 모듈)
- 모의 LLM(가짜 논문용 에이전트1 답이 등록된 `MockLLMClient(registry)`)
- 모의 연구원(SIMULATED): 모든 검수지를 승인한다. 실제 연구원 판단이 아니다
- 가상 재배 시설: 작기는 명령줄과 같은 `virtual_farm.run.main`으로 돌린다(설정·정답 변형 기록이 명령줄과 같다)
- 목적 양식: 도달 가능한 시험 양식(tests/fixtures/stage_d_forms.py `REACHABLE_FORM`, 가정값).
  예시 양식은 D 단계에서 G0-5에 걸려 곧바로 목표 조정(ADJUST_TARGET)으로 끝나기 때문이다.

만든 프로젝트는 시연용이다. 결과는 실제 연구 결과가 아니며 실제 장비는 쓰지 않는다.
프로젝트 폴더에 DEMO_README.txt를 남긴다.

사용(저장소 루트):
  python tools/make_stage_start.py --until B --project DEMO_B
  python tools/make_stage_start.py --until C --project DEMO_C
  python tools/make_stage_start.py --until D --project DEMO_D --variant V1
  python tools/make_stage_start.py --until D --project DEMO_D_OLD --d-layout crossover   (옛 교차 설계 D 경로)

--until B: A 단계 완료(TARGET v2 승인)          → B 단계 첫 명령은 round0-template
--until C: B 단계 완료(TARGET v3 CONFIRM 승인)  → C 단계 첫 명령은 round1-template
--until D: C 단계 완료(근거 DB v2 저장)          → D 단계 첫 명령은 d-template
  C 1차수 배치는 기본이 짝 배치(PAIRED_SCREEN, 1차수 양식 그대로)이고 D는 새 경로(PAIRED_COMBO)로 간다.
  `--d-layout crossover`를 주면 C를 옛 교차 설계(CROSSOVER)로 돌려 D가 옛 경로로 간다.
종료 코드: 0 성공, 1 단계 진행 중 거부, 2 사용법 오류(이미 있는 프로젝트 등).
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:          # `python tools/make_stage_start.py`로 실행해도 저장소 패키지를 찾게 한다
    sys.path.insert(0, str(ROOT))

import virtual_farm.run as vrun  # noqa: E402
from herb_ai.domain.literature import Publication  # noqa: E402
from herb_ai.knowledge.catalogs import DATA_DIR  # noqa: E402
from herb_ai.llm.mock_client import MockLLMClient  # noqa: E402
from herb_ai.stage_a.pipeline import StageError, fill_sheet  # noqa: E402
from herb_ai.stage_d.pipeline import StageD  # noqa: E402
from tests.fixtures.stage_a import papers as F  # noqa: E402  (데이터만 있는 시험 자료 모듈)
from tests.fixtures.stage_d_forms import REACHABLE_FORM  # noqa: E402

REVIEWER = "SIMULATED 연구원(시연용)"
ROUND0_FAULT = "HVAC_FAILURE:5:4.0"      # 0차수에 냉난방 고장 하나를 넣어 이상 사건 검수 흐름도 남긴다(예시)

DEMO_NOTE = """이 프로젝트는 tools/make_stage_start.py로 만든 시연용 프로젝트다.
- 가짜 논문 5편, 모의 LLM, 모의 연구원(SIMULATED, 모든 검수지 승인), 가상 재배 시설로 앞 단계를 자동으로 끝냈다.
- 목적 양식은 시험용 도달 가능 양식(가정값)이다. 실제 연구원이 정한 값이 아니다.
- 결과는 실제 연구 결과가 아니다. 실제 장비는 쓰지 않았다.
만든 설정: 시작 단계 {until}, 가상 시설 정답 변형 {variant}, 가상 시설 시드 {seed}, C 1차수 배치 {layout}
"""

NEXT = {
    "B": ["python -m herb_ai.stage_b.cli status --project {p}",
          "python -m herb_ai.stage_b.cli round0-template --crop {crop} --project {p}"],
    "C": ["python -m herb_ai.stage_c.cli status --project {p}",
          "python -m herb_ai.stage_c.cli round1-template --crop {crop} --project {p}"],
    "D": ["python -m herb_ai.stage_d.cli status --project {p}",
          "python -m herb_ai.stage_d.cli d-template --crop {crop} --project {p}"],
}


def _version(sheet: Path) -> int:
    return int(Path(sheet).stem.split("_v")[-1])


def _approve(st: StageD, sheet: Path, kind: str, reason: str | None = None, **kw) -> None:
    fill_sheet(sheet, "APPROVED", REVIEWER, reason, **kw)
    st.apply_review(kind, _version(sheet))


def _quiet(fn, *args):
    """가상 시설 명령의 긴 출력을 숨긴다. 거부되면 숨긴 오류 출력을 보여 준다."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*args)
    if code != 0:
        sys.stderr.write(err.getvalue())
        raise StageError(f"가상 재배 시설 명령이 거부됐다(종료 코드 {code})")
    return code


def _cultivate(open_st, base_args: list[str], run_no: int | None, extra: list[str]) -> None:
    """명령줄과 같은 가상 시설 명령으로 한 작기를 끝까지 돌리고, 이상 사건 검수와 자료 잠금 승인까지 한다."""
    run_args = ["--run", str(run_no)] if run_no else []
    _quiet(vrun.main, base_args + run_args + extra)
    while True:
        st = open_st()
        scope = st.run_scope(run_no) if run_no else st
        cult = scope._cult()
        if not cult.get("pending"):
            break
        v = cult["pending"]["version"]
        _approve(st, st.sheet_path("OPERATION_EVENT", v), "OPERATION_EVENT", "시연용 자동 승인")
        _quiet(vrun.main, base_args + run_args)         # 재개(설정 파일이 있어 처음 인자는 쓰지 않는다)
    if not cult.get("harvested"):
        raise StageError(f"작기 {run_no or 0}이 수확까지 가지 않았다")
    st = open_st()
    scope = st.run_scope(run_no) if run_no else st
    _approve(st, scope.lock_data(), "DATA_LOCK")


def build(until: str, project: str, projects_dir: Path, corpus_dir: Path, variant: str, seed: int,
          d_layout: str = "paired") -> StageD:
    """프로젝트를 until 단계의 시작 직전까지 만든다. 거부되면 StageError.
    d_layout: "paired"면 C를 1차수 양식의 짝 배치 그대로 돌리고(D 새 경로), "crossover"면 옛 교차 설계로 돌린다(D 옛 경로)."""
    pdir, cdir = projects_dir / project, corpus_dir / project

    def open_st() -> StageD:
        return StageD(pdir, cdir, MockLLMClient(F.registry()), actor="SIMULATED")

    st = open_st()
    form = {**REACHABLE_FORM, "project_id": project}
    crop = form["crop_profile_id"]
    templates = DATA_DIR / "templates"

    # ---- A 단계: 목적 양식 → 화학형 → 선별 → 추출 → 근거 DB → 실현 가능성 2차
    print("A 단계 진행 중(가짜 논문 5편)...")
    _approve(st, st.submit_form(form), "REQUIREMENTS")
    for k, p in F.PUBLICATIONS.items():
        st.add_publication(Publication.model_validate(p), role=F.ROLES[k])
        st.add_source_text(k, F.SOURCES[k], "fixture")
    _approve(st, st.run_chemotype(), "TARGET")
    _approve(st, st.screen(), "SCREENING")
    _approve(st, st.extract(), "EVIDENCE_TABLE")
    st.save_evidence_db()
    _approve(st, st.feasibility_stage2(), "TARGET", "시연용: 판정은 0차수 실측 뒤로 미룸", override_feasibility=True)
    if until == "B":
        return st

    # ---- B 단계: 0차수 설계 → 가상 재배 → 자료 잠금 → 분석(품종 확정)
    print("B 단계 진행 중(0차수 가상 재배)...")
    round0 = json.loads((templates / f"round0.{crop}.json").read_text(encoding="utf-8"))
    _approve(st, st.submit_round0(round0), "DESIGN")
    base = ["--project", project, "--projects-dir", str(projects_dir), "--corpus-dir", str(corpus_dir),
            "--mode", "MOCK"]
    # 정답 변형은 처음 작기(0차수)에서 프로젝트에 고정된다. 변형들은 0차수 기준점에서 같으므로 0차수 자료는 변형과 무관하다
    _cultivate(open_st, base, None, ["--seed", str(seed), "--fault", ROUND0_FAULT, "--truth-variant", variant])
    st = open_st()
    _approve(st, st.analyze(), "TARGET", "시연용: 품종 확정 후 진행", override_feasibility=True,
             cultivar_decision="CONFIRM")
    if until == "C":
        return st

    # ---- C 단계: 1차수 설계 → 작기별 가상 재배 → 해석 → 근거 표 v2 → 근거 DB v2
    print("C 단계 진행 중(1차수 가상 재배)...")
    round1 = json.loads((templates / f"round1.{crop}.json").read_text(encoding="utf-8"))
    if d_layout == "crossover":       # 옛 D 경로를 시연할 때만 C를 옛 교차 설계로 돌린다(작기 수 4는 예시값)
        round1 = {**round1, "layout": "CROSSOVER", "max_runs": 4}
    _approve(st, st.propose_round1(round1), "DESIGN")
    for run in open_st().design.runs:
        print(f"  C 작기 {run.run_no}")
        _cultivate(open_st, base, run.run_no, ["--seed", str(seed), "--truth-variant", variant])
    st = open_st()
    _approve(st, st.analyze_round1(), "INTERPRETATION")
    _approve(st, st.update_evidence(), "EVIDENCE_TABLE")
    st.save_evidence_db_v2()
    return st


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tools/make_stage_start.py",
                                 description="B·C·D 단계를 따로 실행해 보기 위한 시연용 시작점 프로젝트를 만든다")
    ap.add_argument("--until", required=True, choices=["B", "C", "D"], help="이 단계의 시작 직전까지 만든다")
    ap.add_argument("--project", required=True, help="만들 프로젝트 ID(예: DEMO_C)")
    ap.add_argument("--projects-dir", default="projects")
    ap.add_argument("--corpus-dir", default="corpus")
    ap.add_argument("--variant", default="V1",
                    help="가상 시설 정답 변형(가정값, 기본 V1). --until C·D에서 0차수부터 프로젝트에 고정된다")
    ap.add_argument("--seed", type=int, default=7,
                    help="가상 시설 시드(기본 7). 뒤 작기도 같은 --seed로 돌려야 한다")
    ap.add_argument("--d-layout", default="paired", choices=["paired", "crossover"],
                    help="C 1차수 배치(기본 paired: 짝 배치 → D 새 경로, crossover: 옛 교차 설계 → D 옛 경로)")
    ap.add_argument("--force", action="store_true", help="같은 이름의 프로젝트가 있으면 지우고 다시 만든다")
    a = ap.parse_args(argv)

    projects_dir, corpus_dir = Path(a.projects_dir), Path(a.corpus_dir)
    pdir, cdir = projects_dir / a.project, corpus_dir / a.project
    if pdir.exists() or cdir.exists():
        if not a.force:
            print(f"중단: {pdir} 또는 {cdir}가 이미 있다. 다른 --project 이름을 쓰거나 --force로 지우고 다시 만든다",
                  file=sys.stderr)
            return 2
        shutil.rmtree(pdir, ignore_errors=True)
        shutil.rmtree(cdir, ignore_errors=True)
    try:
        build(a.until, a.project, projects_dir, corpus_dir, a.variant, a.seed, a.d_layout)
    except (StageError, ValueError, OSError) as e:
        print(f"중단: {e}", file=sys.stderr)
        return 1
    variant = (f"{a.variant}" if a.until != "B" else
               "아직 고정되지 않음(B 단계 첫 가상 재배에서 --truth-variant 값으로 고정, 생략하면 기본 정답)")
    (pdir / "DEMO_README.txt").write_text(DEMO_NOTE.format(until=a.until, variant=variant, seed=a.seed, layout=a.d_layout),
                                          encoding="utf-8")
    print(f"\n완료: {pdir} 는 {a.until} 단계 시작 직전 상태다(시연용, 모의 연구원 승인).")
    print("다음 명령:")
    for c in NEXT[a.until]:
        print("  " + c.format(p=a.project, crop=REACHABLE_FORM["crop_profile_id"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
