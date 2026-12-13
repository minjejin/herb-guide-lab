"""명령줄 행렬(간결화 계획 4.1 보조 기록기 3, SP-01). 출발점은 분석 원형 `BAS/cli_matrix.py`다.

단계 명령줄(A·B·C·D)과 가상 시설 명령(`virtual_farm.run`)의 `main(argv)`를 **이 프로세스 안에서** 부르고 `SystemExit`을
잡는다(프로세스를 새로 띄우지 않는다, E-23). 행마다 종료 코드, 표준 출력 전체와 표준 오류 전체, 잡히지 않고 올라온
예외(트레이스백으로 끝나는 경로의 형 이름과 문구), 프로젝트 폴더가 새로 생겼는가, 실행 전후 작업 폴더의 차이(바뀐 파일의
sha256, 삭제, 빈 폴더 생김)를 남긴다. 절대 경로는 `<ROOT>`(그 묶음의 작업 폴더)로, 저장소 루트(양식 파일 경로가
트레이스백 문구에 나온다)는 `<REPO>`로 바꾼다.

- 프로젝트 상태는 골든 시나리오 끝 상태의 사본이다: `b_end`(b_only), `c_end`(c_only), `d_end`(d_finalize), 그리고
  d_finalize의 검수 반영 직전 사본(`sheets.capture_sheets`) `d_pre_design3`(DESIGN v3 승인 직전, 원장 미등록 설계),
  `d_pre_next_round2`(NEXT_ROUND v2 승인 직전, D 입력은 있고 D 작기는 없다), `d_pre_interpretation2`(INTERPRETATION v2
  승인 직전, D 작기는 잠갔고 그 하류 승인은 없다), `d_pre_next_round3`(NEXT_ROUND v3 승인 직전).
  `none`은 프로젝트가 없는 폴더다. 묶음마다 `<작업 폴더>/<묶음>/projects/P`(프로젝트)와 `corpus/P`(원문 저장소)에 새로
  복사하고 `--projects-dir`·`--corpus-dir`를 늘 절대 경로로 준다(저장소 안 `projects/`에 쓰지 않는다).
- 한 묶음의 단계(`Step`)는 같은 사본에서 차례로 돈다(예: C 복구 경로는 D 재잠금 → 잠금 승인 → C 재분석).
- 묶음마다 새 고정 시계(계수기 0부터) 안에서 돈다. 명령줄이 만드는 모의 클라이언트는 계수기를 진행하지 않는다.
  키 환경 변수는 고정 시계가 지운다(AUTO가 MOCK이 된다). argparse 도움말 폭이 터미널에 따라 바뀌지 않게
  `COLUMNS`를 고정한다. 경고 필터는 행마다 새로 시작한다(한 프로세스에서 처음 한 번만 보이는 경고가 행 순서에 기대지
  않게).
- 행 정의는 계획 4.1-3을 따른다(`groups()`).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import warnings
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import virtual_farm.run as _v_cli
from herb_ai.stage_a import cli as _a_cli
from herb_ai.stage_a.pipeline import fill_sheet
from herb_ai.stage_b import cli as _b_cli
from herb_ai.stage_c import cli as _c_cli
from herb_ai.stage_d import cli as _d_cli
from tests.golden.clock import GoldenClockError, frozen_clock
from tests.golden.manifest import REPO_ROOT, assert_no_root, build_end_state, recorder_header, scrub, tree, \
    tree_changes, tree_digest
from tests.golden.scenarios import REVIEWER, load_inputs
from tests.golden.sheets import capture_sheets

MAIN: dict[str, Callable[[list[str]], int]] = {"A": _a_cli.main, "B": _b_cli.main, "C": _c_cli.main, "D": _d_cli.main,
                                               "V": _v_cli.main}
PROJECT = "P"
COLUMNS = "100"                       # argparse 도움말 폭 고정
RELOCK_REASON = "성분명 매핑 재확인(시험)"
REJECT_REASON = "해석 재검토(시험)"
BAD_CROP = "NOPE"                     # 양식이 없는 작물 프로파일 ID
STATES = ("none", "b_end", "c_end", "d_end", "d_pre_design3", "d_pre_next_round2", "d_pre_interpretation2",
          "d_pre_next_round3")
CAPTURED = {"d_pre_design3": ("DESIGN", 3), "d_pre_next_round2": ("NEXT_ROUND", 2),
            "d_pre_interpretation2": ("INTERPRETATION", 2), "d_pre_next_round3": ("NEXT_ROUND", 3)}


@dataclass(frozen=True)
class Step:
    label: str
    cli: str
    argv: tuple[str, ...] | Callable[[Path], list[str]]   # 함수면 프로젝트 폴더를 받아 인자를 만든다
    project: bool = True                                   # False면 --project를 주지 않는다(argparse 오류 행)
    prepare: Callable[[Path], None] | None = None          # 실행 전 프로젝트 폴더 준비(검수지 채우기 등)


@dataclass(frozen=True)
class Group:
    name: str
    state: str
    steps: tuple[Step, ...] = field(default_factory=tuple)


def _newest_sheet(pdir: Path, kind: str) -> int:
    return max(int(p.stem.split("_v")[-1]) for p in (pdir / "reviews").glob(f"{kind}_v*.json"))


def _approve_newest_lock(pdir: Path) -> None:
    fill_sheet(pdir / "reviews" / f"DATA_LOCK_v{_newest_sheet(pdir, 'DATA_LOCK')}.json", "APPROVED", REVIEWER)


def _approve_interpretation_v1(pdir: Path) -> None:
    """C 복구 경로에서 다시 만든 해석 v1 검수지를 승인으로 채운다(그 뒤 근거 표 복구가 허용된다)."""
    fill_sheet(pdir / "reviews" / "INTERPRETATION_v1.json", "APPROVED", REVIEWER)


def _reject_interpretation_v1(pdir: Path) -> None:
    """C 해석 v1 검수지를 사유 있는 거부로 채운다. D가 끝난 프로젝트에서도 C 명령줄이 이 거부를 받아들인다(계획
    7.3 결함 후보). 그 뒤에는 D 활동이 있고 해석 승인은 무효이며 예전 승인 기록은 있다(복구 판정의 `_later_activity`만
    거부를 결정하는 상태)."""
    fill_sheet(pdir / "reviews" / "INTERPRETATION_v1.json", "REJECTED", REVIEWER, REJECT_REASON)


def _missing_file(pdir: Path) -> str:
    return str(pdir.parent.parent / "missing.json")


def _write_state_with_variant(pdir: Path) -> None:
    """가상 시설 상태 파일을 정답 변형 V1로 시작한 것처럼 둔다(설정·기록 파일은 없음). 그러면 변형 검사는 통과하고
    VirtualLab 생성자가 TruthVariantError를 낸다(지금은 try 밖이라 트레이스백, 계획 7.3)."""
    state = {"day": 0, "resolved": [], "stress_days": {}, "temp_excess": {}, "truth_variant": "V1"}
    (pdir / "virtual_farm_state.json").write_text(json.dumps(state, indent=1), encoding="utf-8")


def _common(cli: str, kind_command: tuple[str, ...]) -> tuple[Group, ...]:
    """모든 명령줄: 도움말, --project 누락(argparse 오류), 잘못된 --kind 값."""
    return (Group(f"{cli}:help", "none", (Step("--help", cli, ("--help",)),)),
            Group(f"{cli}:no_project", "none", (Step("--project 누락", cli, kind_command[:1], project=False),)),
            Group(f"{cli}:bad_kind", "none", (Step("잘못된 --kind", cli, (*kind_command, "--kind", "BOGUS")),)))


def _template_group(cli: str, command: str) -> Group:
    """A·B·C 양식 명령: --crop 없음(종료 2), 양식이 없는 작물(지금은 FileNotFoundError 트레이스백, 문구에 저장소 경로)."""
    return Group(f"{cli}:{command}", "none", (Step(f"{command}(--crop 없음)", cli, (command,)),
                                              Step(f"{command} --crop {BAD_CROP}", cli, (command, "--crop", BAD_CROP))))


def groups() -> tuple[Group, ...]:
    crop = load_inputs().crop
    out: list[Group] = []
    # A
    out += _common("A", ("review-apply",))
    out += [Group("A:review_no_kind", "b_end", (Step("review-apply(--kind 없음)", "A", ("review-apply",)),)),
            Group("A:status_missing", "none", (Step("없는 프로젝트의 status", "A", ("status",)),)),
            _template_group("A", "form-template"),
            Group("A:submit_missing_file", "none", (Step("submit-form(없는 파일)", "A",
                                                         lambda p: ["submit-form", "--file", _missing_file(p)]),)),
            # 빈 폴더의 LLM 명령: 표준 출력 "LLM 모드:", 앞 승인 없음 거부, 양식 명령이 아닌 명령의 프로젝트 폴더 생성
            Group("A:chemotype_empty", "none", (Step("빈 프로젝트의 chemotype --mode MOCK", "A",
                                                     ("chemotype", "--mode", "MOCK")),))]
    # B
    out += _common("B", ("review-apply",))
    out += [Group("B:lock_empty", "none", (Step("빈 프로젝트의 lock-data(앞 승인 없음)", "B", ("lock-data",)),)),
            Group("B:review_empty", "none", (Step("빈 프로젝트의 review-apply --kind DESIGN(검수지 없음)", "B",
                                                  ("review-apply", "--kind", "DESIGN")),)),
            _template_group("B", "round0-template"),
            Group("B:rebuild_on_d", "d_end", (Step("D 프로젝트의 lock-data", "B", ("lock-data",)),
                                               Step("D 프로젝트의 analyze", "B", ("analyze", "--mode", "MOCK")))),
            Group("B:submit_no_file", "b_end", (Step("submit-round0(--file 없음)", "B", ("submit-round0",)),)),
            Group("B:status", "b_end", (Step("status", "B", ("status",)),))]
    # C
    out += _common("C", ("review-apply",))
    out += [Group("C:recovery", "d_pre_next_round2", (
                Step("C 해석 유효: analyze 거부", "C", ("analyze", "--mode", "MOCK")),
                Step("C 근거 표 유효: update-evidence 거부", "C", ("update-evidence",)),
                Step("D 재잠금(--reason 없음)", "D", ("lock-data", "--run", "1", "--force-relock")),
                Step("D 재잠금(미리보기와 새 잠금)", "D",
                     ("lock-data", "--run", "1", "--force-relock", "--reason", RELOCK_REASON)),
                Step("D 새 잠금 승인", "D",
                     lambda p: ["review-apply", "--kind", "DATA_LOCK", "--version",
                                str(_newest_sheet(p, "DATA_LOCK"))], prepare=_approve_newest_lock),
                Step("C 해석 무효: analyze 복구", "C", ("analyze", "--mode", "MOCK")),
                Step("C update-evidence(해석 승인 전)", "C", ("update-evidence",)),
                Step("C 다시 만든 해석 v1 승인 반영", "C", ("review-apply", "--kind", "INTERPRETATION", "--version", "1"),
                     prepare=_approve_interpretation_v1),
                Step("C 근거 표 무효: update-evidence 복구", "C", ("update-evidence",)))),
            Group("C:recovery_after_d", "d_end", (Step("D 작기·종료 뒤 analyze 거부", "C", ("analyze", "--mode", "MOCK")),
                                                  Step("D 작기·종료 뒤 update-evidence 거부", "C",
                                                       ("update-evidence",)))),
            # 복구 판정(`herb_ai/stage_c/cli.py:64-66`)의 조건마다 그 조건만 거부를 결정하는 상태: D 활동만(해석 거부 뒤),
            # 복구 대상 밖 명령만(D 활동 없는 propose). 해석 유효만은 C:recovery 첫 행이다. 승인 기록이 한 번도 없는
            # 상태(`not _ever_approved`)는 D 입력이 해석·근거 표 승인 뒤에만 생기므로 제품 경로로 닿지 않는다
            Group("C:recovery_rejected_after_d", "d_end", (
                Step("D 종료 뒤 C 해석 v1 거부 반영", "C", ("review-apply", "--kind", "INTERPRETATION", "--version", "1"),
                     prepare=_reject_interpretation_v1),
                Step("해석 무효·D 활동 있음: analyze 거부", "C", ("analyze", "--mode", "MOCK")),
                Step("근거 표 무효·D 활동 있음: update-evidence 거부", "C", ("update-evidence",)),
                Step("D 활동 있음: propose 거부", "C", ("propose", "--mode", "MOCK")),
                Step("해석 거부 뒤 D status", "D", ("status",)))),
            Group("C:propose_on_d", "d_pre_next_round2", (
                Step("D 프로젝트의 propose(복구 대상 밖, D 활동 없음)", "C", ("propose", "--mode", "MOCK")),)),
            Group("C:propose_no_file", "c_end", (Step("propose(--file 없음)", "C", ("propose", "--mode", "MOCK")),)),
            _template_group("C", "round1-template"),
            Group("C:run_no_run", "c_end", (Step("lock-data(--run 없음)", "C", ("lock-data",)),
                                            Step("export-config(--run 없음)", "C", ("export-config",)))),
            Group("C:run_on_d", "d_end", (Step("D 프로젝트의 작기 명령", "C", ("lock-data", "--run", "1")),)),
            Group("C:review_no_kind", "c_end", (Step("review-apply(--kind 없음)", "C", ("review-apply",)),)),
            Group("C:status", "c_end", (Step("status", "C", ("status",)),))]
    # D
    out += _common("D", ("review-apply",))
    out += [Group("D:missing_project", "none", (Step("없는 프로젝트 폴더", "D", ("status",)),)),
            Group("D:template_bad_crop", "c_end", (Step(f"d-template --crop {BAD_CROP}", "D",
                                                        ("d-template", "--crop", BAD_CROP)),)),
            Group("D:template", "d_end", (Step("d-template(--crop 없음)", "D", ("d-template",)),
                                          Step("d-template", "D", ("d-template", "--crop", crop)),
                                          Step("d-template(초안 있음)", "D", ("d-template", "--crop", crop)),
                                          Step("d-template --overwrite", "D",
                                               ("d-template", "--crop", crop, "--overwrite")))),
            Group("D:relock_end", "d_end", (
                Step("lock-data --force-relock(--reason 없음)", "D", ("lock-data", "--run", "4", "--force-relock")),
                Step("lock-data --force-relock --reason(복구 불가 미리보기)", "D",
                     ("lock-data", "--run", "4", "--force-relock", "--reason", RELOCK_REASON)))),
            # 재잠금 미리보기의 셋째 꼴 "STALE이 될 하류 승인: 없음"과 하류 승인 없는 강제 재잠금 성공 경로
            # (목록 꼴은 C:recovery, "복구 불가" 꼴은 D:relock_end)
            Group("D:relock_no_downstream", "d_pre_interpretation2", (
                Step("lock-data --force-relock --reason(하류 승인 없음 미리보기)", "D",
                     ("lock-data", "--run", "3", "--force-relock", "--reason", RELOCK_REASON)),)),
            Group("D:review_next_round", "d_pre_next_round3", (
                Step("review-apply NEXT_ROUND(다음 안내)", "D", ("review-apply", "--kind", "NEXT_ROUND", "--version", "3")),)),
            Group("D:review_no_version", "d_end", (Step("review-apply(--version 없음)", "D",
                                                        ("review-apply", "--kind", "NEXT_ROUND")),)),
            Group("D:ledger_unregistered", "d_pre_design3", (Step("ledger-verify(미등록 설계 주의)", "D",
                                                                  ("ledger-verify",)),)),
            Group("D:ledger_end", "d_end", (Step("ledger-verify", "D", ("ledger-verify",)),)),
            Group("D:status", "d_end", (Step("status", "D", ("status",)),)),
            Group("D:llm_mock", "d_end", (Step("next-round --mode MOCK", "D", ("next-round", "--mode", "MOCK")),
                                          Step("analyze --mode MOCK", "D", ("analyze", "--mode", "MOCK"))))]
    # 가상 시설
    out += _common("V", ())
    out += [Group("V:bad_fault", "b_end", (Step("--fault BAD", "V", ("--fault", "BAD")),
                                           Step("--fault HVAC_FAILURE:x:1", "V", ("--fault", "HVAC_FAILURE:x:1")))),
            Group("V:truth_variant_state", "b_end", (Step("상태 파일의 정답 변형과 다름", "V", (),
                                                          prepare=_write_state_with_variant),)),
            Group("V:truth_variant_name", "b_end", (Step("--truth-variant NOPE", "V", ("--truth-variant", "NOPE")),)),
            Group("V:missing_project", "none", (Step("없는 프로젝트", "V", ()),))]
    return tuple(out)


# ------------------------------------------------------------------ 실행

def build_states(root: Path) -> dict[str, Path]:
    """프로젝트 상태(시나리오 폴더: p/와 c/)를 root 아래에 만든다."""
    root = Path(root)
    states = {"none": root / "none"}
    states["none"].mkdir(parents=True)
    for state, scenario in (("b_end", "b_only"), ("c_end", "c_only")):
        states[state] = root / state
        build_end_state(scenario, states[state])
    captured = capture_sheets(root / "d", targets=tuple(CAPTURED.values()))
    states["d_end"] = root / "d" / "scenario"
    states.update({state: captured[kv] for state, kv in CAPTURED.items()})
    return states


def _layout(state_dir: Path, work: Path) -> None:
    """시나리오 폴더(p/, c/)를 명령줄 꼴(projects/P, corpus/P)로 복사한다. 상태 `none`이면 빈 두 폴더."""
    (work / "projects").mkdir(parents=True)
    (work / "corpus").mkdir(parents=True)
    for src, dest in (("p", "projects"), ("c", "corpus")):
        if (state_dir / src).exists():
            shutil.copytree(state_dir / src, work / dest / PROJECT)


def _scrub(text: str, work: Path) -> str:
    """작업 폴더를 `<ROOT>`로 바꾼 뒤(작업 폴더가 저장소 안이어도 먼저 바뀐다) 저장소 루트를 `<REPO>`로 바꾼다."""
    text = scrub(text, work)
    for needle in sorted({str(REPO_ROOT.resolve()), str(REPO_ROOT), REPO_ROOT.as_posix()}, key=len, reverse=True):
        text = text.replace(needle, "<REPO>")
    return text


def _call(cli: str, argv: list[str]) -> tuple[object, str, str, str | None]:
    out, err = io.StringIO(), io.StringIO()
    code, raised = None, None
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), warnings.catch_warnings():
        try:
            code = MAIN[cli](argv)
        except SystemExit as e:
            code = e.code
        except GoldenClockError:
            raise
        except Exception as e:  # noqa: BLE001 - 트레이스백으로 끝나는 경로를 형 이름과 문구로 기록한다
            raised = f"{type(e).__name__}: {e}"
    return code, out.getvalue(), err.getvalue(), raised


def _run_group(group: Group, state_dir: Path, work: Path) -> list[dict]:
    _layout(state_dir, work)
    pdir = work / "projects" / PROJECT
    base = ["--projects-dir", str(work / "projects"), "--corpus-dir", str(work / "corpus")]
    rows = []
    with frozen_clock():
        for step in group.steps:
            if step.prepare:
                step.prepare(pdir)
            args = list(step.argv(pdir) if callable(step.argv) else step.argv)
            argv = args + (["--project", PROJECT] if step.project else []) + base
            existed, before = pdir.exists(), tree(work)
            code, stdout, stderr, raised = _call(step.cli, argv)
            rows.append({"group": group.name, "step": step.label, "cli": step.cli, "state": group.state,
                         "argv": [_scrub(a, work) for a in argv], "exit": code, "stdout": _scrub(stdout, work),
                         "stderr": _scrub(stderr, work), "traceback": None if raised is None else _scrub(raised, work),
                         "project_dir_created": not existed and pdir.exists(),
                         "changes": tree_changes(before, tree(work))})
    return rows


def run_cli_matrix(tmp: Path, progress: Callable[[str], None] | None = None) -> dict:
    """tmp(비어 있거나 없는 작업 폴더)에서 명령줄 행렬을 돌린다."""
    tmp = Path(tmp)
    if tmp.exists() and any(tmp.iterdir()):
        raise ValueError(f"작업 폴더가 비어 있지 않다: {tmp}")
    states = build_states(tmp / "states")
    saved = os.environ.get("COLUMNS")
    os.environ["COLUMNS"] = COLUMNS
    rows: list[dict] = []
    try:
        all_groups = groups()
        for i, group in enumerate(all_groups, 1):
            work = tmp / "work" / f"g{i:02d}"
            rows += _run_group(group, states[group.state], work)
            shutil.rmtree(work)
            if progress:
                progress(f"cli: {i}/{len(all_groups)} {group.name}")
    finally:
        if saved is None:
            os.environ.pop("COLUMNS", None)
        else:
            os.environ["COLUMNS"] = saved
    result = {**recorder_header("cli"), "columns": int(COLUMNS),
              "states": {s: tree_digest(states[s]) for s in STATES}, "rows": rows}
    result = json.loads(json.dumps(result, ensure_ascii=False))
    assert_no_root(result, tmp, "cli")
    return result
