"""골든 시나리오(간결화 계획 4.1, SP-00). 시험 모듈(`tests.test_*`, `tests/fixtures`)을 import하지 않는 자립 절차다.

절차는 기준 커밋(58d9997)의 시험 흐름(`tests/test_stage_b.py`, `tests/test_stage_c.py`, `tests/test_stage_d.py`의
고정 장치·도우미)과 저장소 밖 분석 원형(`mch/golden.py`, `TST/golden_frozen.py`)에서 옮겨 왔다. 입력은 `tests/golden/inputs/*.json`에
동결했다(목적 양식, 모의 응답 등록부, 원문 자료, 0·1차수 입력, D 입력, 가상 시설 고장 목록, 수정 경로 초안,
b_only의 화학형 문헌 변형, d_finalize의 납기·GC-MS 시료 상한 덧씌우기). 모두 시험용 가정값이다.

- 제품의 공개 API와 `fill_sheet`만 쓴다. 검수 반영(`apply_review`) 직전마다 `hook.on_sheet(kind, version, root)`를 부른다
  (거부를 기대하는 반영 앞에서도 부른다. SP-01 검수지 변조 행렬이 쓴다).
- 기대한 거부는 (예외 형 이름, 문구)로 모아 돌려준다. 문구 안의 프로젝트 폴더 경로는 `<ROOT>`로 바꾼다.
- 시나리오는 `tests.golden.clock.frozen_clock()` 안에서 돌린다(`tests.golden.manifest.run_scenario`).
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from herb_ai.domain.literature import Publication
from herb_ai.domain.round_d import NextRoundProposal, RoundDesign
from herb_ai.llm.mock_client import MockLLMClient
from herb_ai.stage_a.pipeline import fill_sheet
from herb_ai.stage_b.pipeline import StageB
from herb_ai.stage_c.pipeline import StageC
from herb_ai.stage_d.pipeline import StageD
from tests.golden.clock import GoldenClockError, ticking_client
from virtual_farm.lab import VirtualLab

INPUTS_DIR = Path(__file__).resolve().parent / "inputs"
REVIEWER = "sim"                          # SIMULATED 연구원 이름(시험)
ACTOR = "SIMULATED"
ACK_REASON = "SIMULATED 연구원 확인(시험)"
# 가상 시설 시드(시험 고정값). 기준 커밋 시험과 같은 값이다
ROUND0_SEED = 7                           # 0차수 작기
FACILITY_SEED = 7                         # 1차수 이상 작기의 선반 고유 효과(C와 D가 같아야 자료를 합칠 수 있다)
C_ONLY_SEED_BASE = 100                    # c_only의 C 작기 n 시드 = 100 + n
D_C_SEEDS = (601, 602)                    # D 시나리오의 C 작기 시드
D_SEED_BASE = 500                         # D 작기 n 시드 = 500 + 101·n
D_VARIANT = "V1"                          # D 시나리오의 가상 시설 정답 변형(가정값). c_only·b_only는 기본 정답


class ScenarioError(AssertionError):
    """시나리오 절차가 기대한 경로를 벗어났다(기대한 거부가 없거나 문구가 다르거나 상태가 다르다)."""


class Hook:
    """시나리오 관찰 지점. 기본은 아무것도 하지 않는다."""

    def on_sheet(self, kind: str, version: int, root: Path) -> None:
        """검수 반영 직전. root는 시나리오 폴더(그 안에 `p/` 프로젝트, `c/` 원문 저장소)."""


@dataclass(frozen=True)
class Inputs:
    forms: dict
    registry: dict
    sources: dict
    round0: dict
    round1: dict
    stage_d: dict
    faults: dict
    edits: dict
    chem_below_lod: dict
    d_budget: dict

    @property
    def crop(self) -> str:
        return self.forms["example"]["crop_profile_id"]


def _read(name: str):
    return json.loads((INPUTS_DIR / name).read_text(encoding="utf-8"))


def load_inputs() -> Inputs:
    """동결 입력을 새로 읽는다(시나리오마다 새 객체라 앞 시나리오의 변경이 남지 않는다)."""
    reg = {(e["key"][0], e["key"][1]): e["draft"] for e in _read("mock_registry.json")}
    return Inputs(forms=_read("forms.json"), registry=reg, sources=_read("sources.json"),
                  round0=_read("round0_input.json"), round1=_read("round1_input.json"),
                  stage_d=_read("stage_d_input.json"), faults=_read("faults.json"), edits=_read("edits.json"),
                  chem_below_lod=_read("chem_below_lod.json"), d_budget=_read("d_budget.json"))


def make_client(inputs: Inputs | None = None):
    """모의 클라이언트(동결 등록부) + 고정 시계 계수기 감싸개."""
    inputs = inputs or load_inputs()
    return ticking_client(MockLLMClient(inputs.registry))


@dataclass
class Ctx:
    root: Path
    hook: Hook
    inputs: Inputs
    refusals: list[list[str]] = field(default_factory=list)

    def open(self, cls):
        return cls(self.root / "p", self.root / "c", make_client(self.inputs), actor=ACTOR)

    def apply(self, st, kind: str, version: int):
        self.hook.on_sheet(kind, version, self.root)
        return st.apply_review(kind, version)

    def refuse(self, fn: Callable[[], object], contains: str) -> None:
        """거부를 기대하는 호출. 예외 형과 문구를 기록한다. 예외가 없거나 문구에 contains가 없으면 시나리오 실패."""
        try:
            fn()
        except (GoldenClockError, ScenarioError):
            raise
        except Exception as e:  # 예외 형까지 기록한다
            msg = str(e).replace(str(self.root), "<ROOT>")
            self.refusals.append([type(e).__name__, msg])
            if contains not in msg:
                raise ScenarioError(f"거부 문구가 다르다: {contains!r} 기대, 실제 {type(e).__name__}: {msg}") from e
            return
        raise ScenarioError(f"거부를 기대했는데 통과했다({contains!r})")

    def refuse_review(self, st, kind: str, version: int, contains: str) -> None:
        self.refuse(lambda: self.apply(st, kind, version), contains)


def _expect(cond: bool, msg: str) -> None:
    if not cond:
        raise ScenarioError(msg)


def _sheet(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _set_fields(path: Path, **fields) -> None:
    """검수지 필드를 직접 바꾼다(fill_sheet는 None 값을 덮어쓰지 않는다). 연구원이 JSON을 고치는 것과 같다."""
    raw = _sheet(path)
    raw.update(fields)
    Path(path).write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")


def _version(sheet: Path) -> int:
    return int(Path(sheet).stem.split("_v")[-1])


def _acks(sheet: dict) -> list[dict]:
    return [{"flag": f, "reason": ACK_REASON} for f in sheet["requires_ack"]]


# ------------------------------------------------------------------ 공통 절차

def _stage_a(ctx: Ctx, st, form: dict) -> None:
    """A 단계 1~4번(근거 DB까지)과 TARGET v2."""
    fill_sheet(st.submit_form(form), "APPROVED", REVIEWER)
    ctx.apply(st, "REQUIREMENTS", 1)
    src = ctx.inputs.sources
    for key, pub in src["publications"].items():
        st.add_publication(Publication.model_validate(pub), role=src["roles"][key])
        st.add_source_text(key, src["source_texts"][key], "fixture")
    fill_sheet(st.run_chemotype(), "APPROVED", REVIEWER)
    ctx.apply(st, "TARGET", 1)
    fill_sheet(st.screen(), "APPROVED", REVIEWER)
    ctx.apply(st, "SCREENING", 1)
    fill_sheet(st.extract(), "APPROVED", REVIEWER)
    ctx.apply(st, "EVIDENCE_TABLE", 1)
    st.save_evidence_db()


def _target2(ctx: Ctx, st, reason: str) -> None:
    fill_sheet(st.feasibility_stage2(), "APPROVED", REVIEWER, reason, override_feasibility=True)
    ctx.apply(st, "TARGET", 2)


def _lab(ctx: Ctx, st, scope, seed: int, faults, variant: str | None) -> VirtualLab:
    run = scope is not st                 # 1차수 이상 작기(선반 고유 효과·처리 반응 기준점을 준다)
    return VirtualLab(ctx.inputs.crop, seed, list(faults), Path(scope.dir) / f"{scope.run_dir}vf.json",
                      facility_seed=FACILITY_SEED if run else None,
                      anchor_setpoints=dict(ctx.inputs.round0["setpoints"]) if run else None, truth_variant=variant)


def _cultivate(ctx: Ctx, st, scope, seed: int, faults=(), variant: str | None = None) -> list[int]:
    """한 작기를 끝까지 돌리고 잠근다. 검수 반영은 프로젝트(st)에서 한다(작기 찾기도 함께 지난다)."""
    lab = _lab(ctx, st, scope, seed, faults, variant)
    scope.start_cultivation(lab)
    r = scope.run_days(lab)
    events = []
    while r["status"] == "ANOMALY":
        fill_sheet(r["sheet"], "APPROVED", REVIEWER)
        events.append(_version(r["sheet"]))
        ctx.apply(st, "OPERATION_EVENT", events[-1])
        r = scope.run_days(lab)
    _expect(r["status"] == "DONE", f"작기가 끝나지 않았다: {r}")
    scope.harvest(lab)
    sheet = scope.lock_data()
    fill_sheet(sheet, "APPROVED", REVIEWER)
    ctx.apply(st, "DATA_LOCK", _version(sheet))
    return events


def _round0(ctx: Ctx, st, fault_key: str, variant: str | None) -> None:
    fill_sheet(st.submit_round0(ctx.inputs.round0), "APPROVED", REVIEWER)
    ctx.apply(st, "DESIGN", 1)
    _cultivate(ctx, st, st, ROUND0_SEED, ctx.inputs.faults[fault_key], variant)


def _target3_confirm(ctx: Ctx, st) -> None:
    fill_sheet(st.analyze(), "APPROVED", REVIEWER, "진행", override_feasibility=True, cultivar_decision="CONFIRM")
    ctx.apply(st, "TARGET", 3)


def _c_runs(ctx: Ctx, st, seeds, variant: str | None) -> None:
    for run, seed in zip(st.design.runs, seeds):
        _cultivate(ctx, st, st.run_scope(run.run_no), seed, (), variant)


def _finish_c(ctx: Ctx, st) -> None:
    fill_sheet(st.analyze_round1(), "APPROVED", REVIEWER)
    ctx.apply(st, "INTERPRETATION", 1)
    fill_sheet(st.update_evidence(), "APPROVED", REVIEWER)
    ctx.apply(st, "EVIDENCE_TABLE", 2)
    st.save_evidence_db_v2()


def _build_d_c(ctx: Ctx, form_key: str) -> StageD:
    """D 시나리오 공통: StageD로 A·B·C를 끝낸다(C 작기 잠금, INTERPRETATION v1, EVIDENCE_TABLE v2, 근거 DB v2)."""
    st = ctx.open(StageD)
    _stage_a(ctx, st, ctx.inputs.forms[form_key])
    _target2(ctx, st, "미룸")
    _round0(ctx, st, "round0_hvac_day5", D_VARIANT)
    _target3_confirm(ctx, st)
    fill_sheet(st.propose_round1(ctx.inputs.round1), "APPROVED", REVIEWER)
    ctx.apply(st, "DESIGN", 2)
    _c_runs(ctx, st, D_C_SEEDS, D_VARIANT)
    _finish_c(ctx, st)
    return st


def _design_runs(sheet_path: Path) -> list:
    return RoundDesign.model_validate(_sheet(sheet_path)["summary"]["design"]).runs


def _approve_design(ctx: Ctx, st, version: int) -> list:
    """D 설계를 제안·승인하고 그 설계의 작기 목록을 돌려준다."""
    path = st.propose_design()
    fill_sheet(st.sheet_path("DESIGN", version), "APPROVED", REVIEWER)
    ctx.apply(st, "DESIGN", version)
    return _design_runs(path)


def _run_round(ctx: Ctx, st, runs, faults_first=()) -> None:
    for i, r in enumerate(runs):
        _cultivate(ctx, st, st.run_scope(r.run_no), D_SEED_BASE + 101 * r.run_no,
                   faults_first if i == 0 else (), D_VARIANT)


def _interpret(ctx: Ctx, st, k: int) -> None:
    fill_sheet(st.analyze_round(), "APPROVED", REVIEWER)
    ctx.apply(st, "INTERPRETATION", k)


# ------------------------------------------------------------------ 시나리오

def _use_chem_below_lod(ctx: Ctx, st) -> None:
    """화학형 문헌 변형(`inputs/chem_below_lod.json`): 원문에 개화기 수확 표 한 쪽을 더하고, 그 쪽의 둘째 실험
    (에스트라골 0.03%, 문헌 검출 한계 0.1% 미만)을 담은 추출 초안을 모의 클라이언트에 등록한다. 그래서
    `build_cultivar_baseline`의 0.1% 미만 문헌값 대체 갈래가 돈다."""
    v = ctx.inputs.chem_below_lod
    key = v["publication_key"]
    ctx.inputs.sources["source_texts"][key] = [*ctx.inputs.sources["source_texts"][key], v["extra_page"]]
    st.client.register("extract", key, v["extract_draft"])


def b_only(root: Path, hook: Hook) -> list[list[str]]:
    """StageB: 근거 부족 판정 강행, 이상 사건, 제외 수정 검수(DATA_LOCK), TARGET v3 거부 두 번 뒤 승인.
    화학형 문헌은 0.1% 미만 문헌값이 있는 변형을 쓴다(다른 시나리오는 미검출만 있는 원래 초안)."""
    ctx = Ctx(root, hook, load_inputs())
    st = ctx.open(StageB)
    _use_chem_below_lod(ctx, st)
    _stage_a(ctx, st, ctx.inputs.forms["example"])
    sheet2 = st.feasibility_stage2()
    fill_sheet(sheet2, "APPROVED", REVIEWER)
    ctx.refuse_review(st, "TARGET", 2, "override")                      # 근거 부족 판정은 강행 사유가 필요하다
    fill_sheet(sheet2, "APPROVED", REVIEWER, "0차수 실측까지 미룸", override_feasibility=True)
    ctx.apply(st, "TARGET", 2)
    ctx.refuse(st.export_config, "DESIGN")                              # DESIGN 승인 전
    fill_sheet(st.submit_round0(ctx.inputs.round0), "APPROVED", REVIEWER)
    ctx.apply(st, "DESIGN", 1)
    lab = VirtualLab(ctx.inputs.crop, ROUND0_SEED, list(ctx.inputs.faults["round0_hvac_day10"]),
                     Path(st.dir) / "vf.json")
    st.start_cultivation(lab)
    r = st.run_days(lab)
    _expect(r["status"] == "ANOMALY" and r["day"] == 10, f"이상 사건이 없다: {r}")
    _expect(st.run_days(lab)["status"] == "WAITING_REVIEW", "검수 전 진행")
    ctx.refuse(lambda: st.harvest(lab), "작기가 끝나지 않았거나")                             # 검수 전에는 수확하지 않는다
    fill_sheet(r["sheet"], "APPROVED", REVIEWER)
    ctx.apply(st, "OPERATION_EVENT", _version(r["sheet"]))
    r = st.run_days(lab)
    _expect(r == {"status": "DONE", "day": 36}, f"작기 끝이 다르다: {r}")
    st.harvest(lab)
    sheet = st.lock_data()
    ctx.refuse(st.analyze, "DATA_LOCK 승인이 없다")                                          # 잠금 승인 전
    fill_sheet(sheet, "APPROVED_WITH_EDITS", REVIEWER, "이상 개체 제외",
               edits={"exclusions": [{"id": "S1-r1c1", "reason": "줄기 손상"}]})
    ctx.apply(st, "DATA_LOCK", 1)
    sheet3 = st.analyze()
    fill_sheet(sheet3, "APPROVED", REVIEWER)
    ctx.refuse_review(st, "TARGET", 3, "cultivar_decision")
    fill_sheet(sheet3, "APPROVED", REVIEWER, cultivar_decision="CONFIRM")
    ctx.refuse_review(st, "TARGET", 3, "override")                      # 근거 부족인데 확정
    fill_sheet(sheet3, "APPROVED", REVIEWER, "기준 재배 결과가 목표 조성에 가깝다", override_feasibility=True,
               cultivar_decision="CONFIRM")
    ctx.apply(st, "TARGET", 3)
    return ctx.refusals


def c_only(root: Path, hook: Hook) -> list[list[str]]:
    """StageC: ADJUST_TARGET에서 CONFIRM으로 재결정, 1차수 작기 2개, INTERPRETATION v1, 근거 DB v2."""
    ctx = Ctx(root, hook, load_inputs())
    st = ctx.open(StageC)
    _stage_a(ctx, st, ctx.inputs.forms["example"])
    _target2(ctx, st, "미룸")
    _round0(ctx, st, "round0_hvac_day5", None)
    fill_sheet(st.analyze(), "APPROVED", REVIEWER, "목표 조정", cultivar_decision="ADJUST_TARGET")
    ctx.apply(st, "TARGET", 3)
    ctx.refuse(lambda: st.propose_round1(ctx.inputs.round1), "ADJUST_TARGET")   # 품종 확정이 아니면 1차수 안 함
    _target3_confirm(ctx, st)
    sheet = st.propose_round1(ctx.inputs.round1)
    ctx.refuse(lambda: st.run_plan(1), "DESIGN v2 승인")                              # DESIGN v2 승인 전
    fill_sheet(sheet, "APPROVED", REVIEWER)
    ctx.apply(st, "DESIGN", 2)
    _c_runs(ctx, st, [C_ONLY_SEED_BASE + r.run_no for r in st.design.runs], None)
    _finish_c(ctx, st)
    return ctx.refusals


def d_finalize(root: Path, hook: Hook) -> list[list[str]]:
    """StageD 도달 가능 양식 + V1: NEXT_ROUND v2(CONTINUE, 확인 플래그) → DESIGN v3(멱등 재반영) → 작기 3·4·5
    → INTERPRETATION v2 → NEXT_ROUND v3(CONFIRM_ROUND) → DESIGN v4 → 작기 6·7 → INTERPRETATION v3
    → NEXT_ROUND v4(FINALIZE) → handoff. 거부 경로와 끝 상태의 재잠금·재제안 거부를 함께 기록한다.
    D 입력에는 납기와 GC-MS 시료 상한을 경계에 맞춰 덧씌운다(`inputs/d_budget.json`, 흐름과 거부 문구는 바뀌지
    않는다). 그래서 정지 평가의 오늘 날짜, 납기·시료 재검사, status의 남은 시료 수가 골든에서 돈다."""
    ctx = Ctx(root, hook, load_inputs())
    st = _build_d_c(ctx, "reachable")
    p2 = st.next_round({**ctx.inputs.stage_d, **ctx.inputs.d_budget["overlay"]})
    s2 = _sheet(p2)
    fill_sheet(p2, "APPROVED", REVIEWER, meta_option="CONTINUE")
    ctx.refuse_review(st, "NEXT_ROUND", 2, "PLANT_LEVEL_DEPENDENT")      # 확인 없이 CONTINUE는 거부
    fill_sheet(p2, "APPROVED", REVIEWER, "확정해 본다", meta_option="FINALIZE", meta_target="TRT002")
    ctx.refuse_review(st, "NEXT_ROUND", 2, "FINALIZE")                   # Eligible이 아니면 확정 거부
    fill_sheet(p2, "APPROVED", REVIEWER, meta_option="CONTINUE", meta_target="TRT002", flag_acks=_acks(s2))
    ctx.refuse_review(st, "NEXT_ROUND", 2, "대상")                       # CONTINUE에 대상을 주면 거부
    _set_fields(p2, meta_target=None)
    fill_sheet(p2, "APPROVED", REVIEWER, meta_option="CONTINUE", flag_acks=_acks(s2))
    ctx.apply(st, "NEXT_ROUND", 2)
    runs2 = _approve_design(ctx, st, 3)
    ctx.apply(st, "DESIGN", 3)                                          # 같은 검수지 재반영(멱등 경로)
    _run_round(ctx, st, runs2, ctx.inputs.faults["light_dim_day3"])
    _interpret(ctx, st, 2)
    p3 = st.next_round()
    s3 = _sheet(p3)
    rec, tgt = s3["recommendation"], s3["recommended_target"]
    _expect((rec, tgt) == ("CONFIRM_ROUND", "TRT002"), f"NEXT_ROUND v3 권고가 다르다: {rec}, {tgt}")
    fill_sheet(p3, "APPROVED", REVIEWER, meta_option=rec, meta_target=tgt)
    ctx.apply(st, "NEXT_ROUND", 3)
    runs3 = _approve_design(ctx, st, 4)
    _run_round(ctx, st, runs3)
    _interpret(ctx, st, 3)
    p4 = st.next_round()
    s4 = _sheet(p4)
    fill_sheet(p4, "APPROVED", REVIEWER, "더 본다", meta_option="CONTINUE")
    ctx.refuse_review(st, "NEXT_ROUND", 4, "CONTINUE")                   # 상한에서 계속은 거부
    _expect((s4["recommendation"], s4["recommended_target"]) == ("FINALIZE", "TRT002"), "NEXT_ROUND v4 권고")
    fill_sheet(p4, "APPROVED", REVIEWER, None, meta_option=s4["recommendation"], meta_target=s4["recommended_target"])
    ctx.apply(st, "NEXT_ROUND", 4)
    st.handoff()
    # 끝 상태의 거부: 확정이면 중단 보고 없음, D 끝, 재잠금 정책(D·C 작기, force 포함), 상위 재생성·재제안
    ctx.refuse(st.stop_report, "FINALIZE")
    ctx.refuse(st.next_round, "D가 끝났다")
    for run in (4, 1):
        ctx.refuse(lambda run=run: st.run_scope(run).lock_data(), "다시 잠글 수 없다")
        ctx.refuse(lambda run=run: st.run_scope(run).lock_data(force=True, reason="성분명 매핑 재확인(시험)"),
                   "다시 잠글 수 없다")
    ctx.refuse(st.lock_data, "0차수 데이터 잠금")
    ctx.refuse(st.analyze_round1, "다시 하지 않는다")
    ctx.refuse(st.propose_design, "FINALIZE")
    return ctx.refusals


def d_stop_example(root: Path, hook: Hook) -> list[list[str]]:
    """StageD 예시 양식: G0-5 실패 → NEXT_ROUND v2 권고 ADJUST_TARGET. CONTINUE·FINALIZE·CONFIRM_ROUND와 사유 없는
    STOP은 거부, 사유가 있는 STOP 승인 → 설계 거부 → 중단 보고(stop_report)."""
    ctx = Ctx(root, hook, load_inputs())
    st = _build_d_c(ctx, "example")
    p = st.next_round(ctx.inputs.stage_d)
    s = _sheet(p)
    _expect(s["recommendation"] == "ADJUST_TARGET", f"권고가 다르다: {s['recommendation']}")
    for option, target in (("CONTINUE", None), ("FINALIZE", "TRT002"), ("CONFIRM_ROUND", "TRT002")):
        fill_sheet(p, "APPROVED", REVIEWER, "시험", meta_option=option, meta_target=target)
        ctx.refuse_review(st, "NEXT_ROUND", 2, "G0-5")
        _set_fields(p, meta_target=None)
    fill_sheet(p, "APPROVED", REVIEWER, None, meta_option="STOP")
    ctx.refuse_review(st, "NEXT_ROUND", 2, "사유")                       # 권고와 다르면 사유가 필요하다
    fill_sheet(p, "APPROVED", REVIEWER, "목표 조정 대신 중단 보고(시험)", meta_option="STOP")
    ctx.apply(st, "NEXT_ROUND", 2)
    ctx.refuse(st.propose_design, "STOP")
    st.stop_report()
    return ctx.refusals


def edits(root: Path, hook: Hook) -> list[list[str]]:
    """수정 경로(--all에서만): C DESIGN v2 에이전트2 수정안 채택(거부 두 번 뒤), D NEXT_ROUND v2 에이전트2 수정안 채택
    (확인 플래그 동의), NEXT_ROUND v2를 다시 만들어 연구원 직접 수정(set_candidate_value) 승인 → DESIGN v3
    → 작기 3·4·5 → INTERPRETATION v2."""
    ctx = Ctx(root, hook, load_inputs())
    st = ctx.open(StageD)
    _stage_a(ctx, st, ctx.inputs.forms["reachable"])
    _target2(ctx, st, "미룸")
    _round0(ctx, st, "round0_hvac_day5", D_VARIANT)
    _target3_confirm(ctx, st)
    st.client.register("propose_modification", "round1:agent2", ctx.inputs.edits["c_agent2_draft"])
    sheet = st.propose_round1(ctx.inputs.round1)
    mod_c = st.design.modifications[0].modification_id
    for bad, msg in (([{"modification_id": mod_c, "reason": ""}], "사유"),
                     ([{"modification_id": "MOD-999", "reason": "없는 수정안(시험)"}], "없는 ID")):
        fill_sheet(sheet, "APPROVED_WITH_EDITS", REVIEWER, "수정안 채택", edits={"accept_modifications": bad})
        ctx.refuse_review(st, "DESIGN", 2, msg)
    fill_sheet(sheet, "APPROVED_WITH_EDITS", REVIEWER, "수정안 채택",
               edits={"accept_modifications": [{"modification_id": mod_c, "reason": "효과 크기 확인(시험)"}]})
    ctx.apply(st, "DESIGN", 2)
    _expect(st.design.accepted_modifications == [mod_c], "C 수정안이 반영되지 않았다")
    _c_runs(ctx, st, D_C_SEEDS, D_VARIANT)
    _finish_c(ctx, st)
    # NEXT_ROUND v2: 에이전트2 수정안 채택. 사유 없는 채택과, 수정 점에 새로 생긴 플래그(CR-EXTRAP)를 확인하지 않은
    # 채택은 거부된다
    p = st.next_round(ctx.inputs.stage_d)
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    _expect(s["recommendation"] == "CONTINUE", f"NEXT_ROUND v2 권고가 다르다: {s['recommendation']}")
    mod = next(m for m in prop.modifications if m.valid)
    accept = {"accept_modifications": [{"modification_id": mod.modification_id, "reason": ""}],
              "set_candidate_value": []}
    fill_sheet(p, "APPROVED_WITH_EDITS", REVIEWER, "수정안 채택", meta_option="CONTINUE", flag_acks=_acks(s),
               edits=accept)
    ctx.refuse_review(st, "NEXT_ROUND", 2, "사유")
    accept["accept_modifications"][0]["reason"] = "문헌 방향과 같은 한 칸 이동(시험)"
    fill_sheet(p, "APPROVED_WITH_EDITS", REVIEWER, "수정안 채택", meta_option="CONTINUE", flag_acks=_acks(s),
               edits=accept)
    ctx.refuse_review(st, "NEXT_ROUND", 2, "확인(flag_acks)")
    fill_sheet(p, "APPROVED_WITH_EDITS", REVIEWER, "수정안 채택", meta_option="CONTINUE",
               flag_acks=_acks(s) + [{"flag": "CR-EXTRAP", "reason": ACK_REASON}], edits=accept)
    ctx.apply(st, "NEXT_ROUND", 2)
    # NEXT_ROUND v2를 다시 만들고 연구원이 후보 값을 직접 고친다(막히지 않은 다른 순위 점)
    p = st.next_round()
    s = _sheet(p)
    prop = NextRoundProposal.model_validate(s["summary"]["proposal"])
    dim = prop.search_space.dimensions[0]
    chosen = prop.chosen[0].point[dim.setpoint_key]
    value = next(c.point[dim.setpoint_key] for c in prop.ranking
                 if c.point[dim.setpoint_key] != chosen and not c.blocked_by)
    fill_sheet(p, "APPROVED_WITH_EDITS", REVIEWER, "연구원 직접 수정", meta_option="CONTINUE", flag_acks=_acks(s), edits={
        "accept_modifications": [],
        "set_candidate_value": [{"factor_code": dim.factor_code, "value": value, "reason": "현장 조건에 맞춘 값(시험)"}]})
    ctx.apply(st, "NEXT_ROUND", 2)
    runs2 = _approve_design(ctx, st, 3)
    _run_round(ctx, st, runs2)
    _interpret(ctx, st, 2)
    return ctx.refusals


SCENARIOS: dict[str, Callable[[Path, Hook], list[list[str]]]] = {
    "b_only": b_only, "c_only": c_only, "d_finalize": d_finalize, "d_stop_example": d_stop_example, "edits": edits,
}
DEFAULT_SCENARIOS = ("b_only", "c_only", "d_finalize", "d_stop_example")   # 기본(pytest 포함). edits는 --all에서만
STAGE_OF = {"b_only": StageB, "c_only": StageC, "d_finalize": StageD, "d_stop_example": StageD, "edits": StageD}


def open_project(name: str, root: Path):
    """시나리오 폴더의 프로젝트를 시나리오와 같은 클래스·모의 클라이언트로 새로 연다(명령줄이 여는 것과 같다)."""
    inputs = load_inputs()
    return STAGE_OF[name](Path(root) / "p", Path(root) / "c", make_client(inputs), actor=ACTOR)
