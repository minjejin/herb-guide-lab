"""검수지 변조 행렬(간결화 계획 4.1 보조 기록기 2, SP-01).

골든 시나리오 `d_finalize`를 돌리며 검수 반영(`apply_review`) 직전마다 부르는 `hook.on_sheet(kind, version, root)`로
그 순간의 시나리오 폴더를 사본으로 잡는다(`SheetCapture`). (종류, 버전)마다 **처음 승인 기록이 생기기 직전의 마지막
호출**을 남긴다(거부를 기대한 반영 앞의 호출은 덮어쓰고, 이미 기록이 있는 재반영 앞의 호출은 건너뛴다). 그래서 사본의
검수지는 그 시나리오에서 실제로 통과한 검수지다.

대상(`TARGETS`): TARGET v1~v3, SCREENING v1, EVIDENCE_TABLE v1·v2, DESIGN v1~v3, OPERATION_EVENT(0차수 v1, D 작기
v301), DATA_LOCK(0차수 v1, C 작기 v2), INTERPRETATION v1·v2, NEXT_ROUND v2·v3. 이상 사건과 잠금은 프로젝트 객체와 작기
범위 객체의 검사 사슬이 다르므로(부록 B 17번) 두 갈래를 모두 잡는다.

사본마다 검수지 JSON을 `ROWS`의 방식(하나 또는 두 개를 겹친 `COMBOS`)으로 바꾸고, 새 고정 시계 안에서 프로젝트를 새로
열어 `apply_review(kind, version)`를 부른다. 행마다 (대상, 변조 이름, 결과, 문구, 반영 뒤 바뀐 파일)를 남긴다.
- 결과: 통과면 `OK`, 예외면 예외 형 이름(잡히지 않은 KeyError·TypeError 등도 그대로). 문구: 통과면 "승인 ID 결정",
  예외면 `str(e)`(작업 폴더 경로는 `<ROOT>`, 객체 주소는 `0x?`).
- 바뀐 파일: 반영 전후 시나리오 폴더의 차이 {상대 경로: 새 sha256 | "삭제됨" | "빈 폴더 생김"}.
- 변조하지 않은 행(`none`)을 대상마다 먼저 둔다(통과 경로와 그때 바뀌는 파일).
- 특별 행: 없는 작기의 OPERATION_EVENT 9999(이상 사건 v301 사본에서), 검수지 없는 DATA_LOCK 99(잠금 v2 사본에서),
  d_finalize 끝 상태에서 같은 검수지의 재반영 셋(NEXT_ROUND v2·DESIGN v3는 2차수 작기 시작 뒤, NEXT_ROUND v4는 D 종료
  산출물 뒤. D `_check_sheet`의 재결정 거부 갈래).

변조 행(`ROWS`)은 계획 4.1-2의 목록(decision 누락, reviewer·reason 공백, kind·version 불일치, artifact_hash 변경,
edits 비dict, 허용 안 된 키, 사유 없는 행, 목록 아닌 행(원소가 dict가 아님), 수정 항목 값 null·문자열·dict, 수정 항목이
있는데 APPROVED, 사유 없는 REJECTED, override 비bool, 엉뚱한 종류의 cultivar_decision, meta 필드 오류)에 행을 더했다:
값이 빈 문자열(E-28의 "null·빈 문자열이면 통과"), 사유 있는 REJECTED(거부 기록 경로), flag_acks 비목록, meta_target 형 오류,
APPROVED_WITH_EDITS 요건 두 가지(수정 내용 없음, 사유 없음. 부록 B 13번), 수정 항목 검사 안의 순서를 보는 세 행(허용 안 된
키의 값이 목록도 아님, 둘째 수정 키의 사유 없는 행, 앞 키는 사유 없는 행이고 뒤 키는 목록이 아님), D NEXT_ROUND 갈래를
보는 두 행(meta_option 삭제, 사유 있는 올바른 수정 행. NEXT_ROUND v3(CONFIRM_ROUND)에서는 "CONTINUE일 때만" 거부, v2에서는
선택지 검사와 수정 반영 경로에 닿는다).

수정 항목(edits) 행은 대상마다 그 검수 종류가 받는 수정 키(`EDIT_KEY`, 없으면 `accept_modifications`)와 둘째 수정 키
(`EDIT_KEY2`, 수정 키가 둘 이상인 종류. 없으면 D NEXT_ROUND의 둘째 키 `set_candidate_value`이고 그 종류에서는 허용 안 된
키다)를 쓴다. 값이 참인 수정 행은 결정을 APPROVED_WITH_EDITS로 바꿔 종류별 수정 항목 검사까지 닿게 한다.

겹친 조합(`COMBOS`)은 부록 B 3~17번 검사에서 두 오류가 함께 있을 수 있는 인접 쌍을 덮는다(쌍과 덮는 조합은 `COMBOS` 옆
주석과 단계 0 기록 3.6·3.8). 함께 있을 수 없는 쌍은 8↔9(edits가 dict가 아니면 9번 키 검사가 없다)와 12↔13(12번은 결정이
APPROVED_WITH_EDITS가 아닐 때, 13번은 그것일 때만 난다)이다. 17번 안(D `_check_sheet`의 NEXT_ROUND 갈래)에서는
meta_option 없음 ↔ CONTINUE 전용 수정 쌍을 덮는다.
"""
from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

from tests.golden.clock import GoldenClockError, frozen_clock
from tests.golden.manifest import (
    assert_no_root, build_end_state, recorder_header, scrub, tree, tree_changes, tree_digest,
)
from tests.golden.scenarios import Hook, open_project

SCENARIO = "d_finalize"
TARGETS = (("TARGET", 1), ("TARGET", 2), ("TARGET", 3), ("SCREENING", 1), ("EVIDENCE_TABLE", 1),
           ("EVIDENCE_TABLE", 2), ("DESIGN", 1), ("DESIGN", 2), ("DESIGN", 3), ("OPERATION_EVENT", 1),
           ("OPERATION_EVENT", 301), ("DATA_LOCK", 1), ("DATA_LOCK", 2), ("INTERPRETATION", 1), ("INTERPRETATION", 2),
           ("NEXT_ROUND", 2), ("NEXT_ROUND", 3))
END = "end"            # 특별 행의 출발 사본: d_finalize 끝 상태(검수지는 마지막으로 통과한 그대로)
SPECIAL = ((("OPERATION_EVENT", 301), ("OPERATION_EVENT", 9999), "없는 작기의 이상 사건(검수지 없음)"),
           (("DATA_LOCK", 2), ("DATA_LOCK", 99), "검수지 없는 잠금 버전"),
           # D `_check_sheet`의 재결정 거부 갈래(SP-01a 검증 2회차 지적): 끝 상태에서 같은 검수지를 다시 반영한다
           (END, ("NEXT_ROUND", 2), "끝 상태 재반영(2차수 작기 시작 뒤)"),
           (END, ("NEXT_ROUND", 4), "끝 상태 재반영(D 종료 산출물 뒤)"),
           (END, ("DESIGN", 3), "끝 상태 재반영(2차수 작기 시작 뒤)"))
EDIT_KEY = {("SCREENING", 1): "decision_overrides", ("EVIDENCE_TABLE", 1): "answer_edits",
            ("EVIDENCE_TABLE", 2): "answer_edits", ("DATA_LOCK", 1): "exclusions", ("DATA_LOCK", 2): "exclusions",
            ("DESIGN", 2): "accept_modifications", ("NEXT_ROUND", 2): "accept_modifications",
            ("NEXT_ROUND", 3): "accept_modifications"}
DEFAULT_EDIT_KEY = "accept_modifications"
# 수정 키가 둘 이상인 종류의 둘째 키(수정 항목 검사가 키마다 도는 순서를 본다)
EDIT_KEY2 = {("EVIDENCE_TABLE", 1): "duplicates", ("EVIDENCE_TABLE", 2): "duplicates",
             ("DATA_LOCK", 1): "compound_mappings", ("DATA_LOCK", 2): "compound_mappings",
             ("NEXT_ROUND", 2): "set_candidate_value", ("NEXT_ROUND", 3): "set_candidate_value"}
DEFAULT_EDIT_KEY2 = "set_candidate_value"
TEST_REASON = "시험 사유(검수지 변조 행렬)"


def label(kind: str, version: int) -> str:
    return f"{kind} v{version}"


class SheetCapture(Hook):
    """검수 반영 직전의 시나리오 폴더를 대상마다 `dest/<종류>_v<버전>/`에 복사한다(처음 승인 기록 직전의 마지막 호출)."""

    def __init__(self, dest: Path, targets=TARGETS) -> None:
        self.dest = Path(dest)
        self.targets = set(targets)
        self.done: set[tuple[str, int]] = set()
        self.captured: dict[tuple[str, int], Path] = {}

    def on_sheet(self, kind: str, version: int, root: Path) -> None:
        key = (kind, version)
        if key not in self.targets or key in self.done:
            return
        reviews = Path(root) / "p" / "reviews.json"
        recs = json.loads(reviews.read_text(encoding="utf-8")) if reviews.exists() else []
        if any(r.get("kind") == kind and r.get("version") == version for r in recs):
            self.done.add(key)                       # 이미 기록이 있다: 재반영 앞의 호출이므로 잡지 않는다
            return
        out = self.dest / f"{kind}_v{version}"
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(root, out)
        self.captured[key] = out


# ------------------------------------------------------------------ 변조 행

def _edit_key(name: str, kv: tuple[str, int]) -> str:
    """`<KEY>`는 그 종류의 수정 키, `<KEY2>`는 둘째 수정 키, 그 밖의 이름은 그대로."""
    if name == "<KEY>":
        return EDIT_KEY.get(kv, DEFAULT_EDIT_KEY)
    if name == "<KEY2>":
        return EDIT_KEY2.get(kv, DEFAULT_EDIT_KEY2)
    return name


def _edits(mapping: dict) -> Callable[[dict, tuple[str, int]], None]:
    """edits를 mapping({키: 값}, 순서 그대로)으로 바꾼다. 값 하나라도 참이면(수정 내용이 있으면) decision을
    APPROVED_WITH_EDITS로, 사유가 비었으면 시험 사유를 넣어 공통 결정 검사(부록 B 12·13번)를 지나 종류별 수정 항목
    검사(9·17번)까지 닿게 한다. 값이 모두 거짓(null·빈 문자열)이면 원래 결정(APPROVED)을 그대로 둔다(C DESIGN v2는
    그대로 통과한다, E-28)."""
    def apply(s: dict, kv: tuple[str, int]) -> None:
        edits = {_edit_key(k, kv): v for k, v in mapping.items()}
        if len(edits) != len(mapping):
            raise ValueError(f"수정 키가 겹친다: {mapping} → {edits}")
        s["edits"] = edits
        if any(mapping.values()):
            s["decision"] = "APPROVED_WITH_EDITS"
            if not (isinstance(s.get("reason"), str) and s["reason"].strip()):
                s["reason"] = TEST_REASON
    return apply


def _set(**fields) -> Callable[[dict, tuple[str, int]], None]:
    def apply(s: dict, kv: tuple[str, int]) -> None:
        s.update(fields)
    return apply


def _del(name: str) -> Callable[[dict, tuple[str, int]], None]:
    def apply(s: dict, kv: tuple[str, int]) -> None:
        s.pop(name, None)
    return apply


def _kind_mismatch(s: dict, kv: tuple[str, int]) -> None:
    s["kind"] = "TARGET" if kv[0] == "REQUIREMENTS" else "REQUIREMENTS"


def _version_mismatch(s: dict, kv: tuple[str, int]) -> None:
    s["version"] = kv[1] + 1


def _edits_not_dict(s: dict, kv: tuple[str, int]) -> None:
    s["edits"] = ["x"]


def _edits_with_approved(s: dict, kv: tuple[str, int]) -> None:
    s["decision"] = "APPROVED"
    s["edits"] = {EDIT_KEY.get(kv, DEFAULT_EDIT_KEY): [{"reason": TEST_REASON}]}


def _cultivar_wrong(s: dict, kv: tuple[str, int]) -> None:
    """TARGET v3가 아니면 cultivar_decision을 넣고, TARGET v3면 허용되지 않은 값을 넣는다."""
    s["cultivar_decision"] = "MAYBE" if kv == ("TARGET", 3) else "CONFIRM"


def _meta_error(s: dict, kv: tuple[str, int]) -> None:
    """NEXT_ROUND면 허용되지 않은 meta_option, 아니면 NEXT_ROUND 밖의 meta_option."""
    s["meta_option"] = "BOGUS" if kv[0] == "NEXT_ROUND" else "CONTINUE"


def _awe_no_edits(s: dict, kv: tuple[str, int]) -> None:
    """APPROVED_WITH_EDITS인데 수정 내용이 없다(사유는 있다). 부록 B 13번."""
    s["decision"] = "APPROVED_WITH_EDITS"
    s.pop("edits", None)
    if not (isinstance(s.get("reason"), str) and s["reason"].strip()):
        s["reason"] = TEST_REASON


def _awe_no_reason(s: dict, kv: tuple[str, int]) -> None:
    """APPROVED_WITH_EDITS이고 사유 있는 수정 행이 있는데 검수지 reason이 null이다. 부록 B 13번."""
    s["decision"] = "APPROVED_WITH_EDITS"
    s["edits"] = {EDIT_KEY.get(kv, DEFAULT_EDIT_KEY): [{"reason": TEST_REASON}]}
    s["reason"] = None


ROWS: dict[str, Callable[[dict, tuple[str, int]], None]] = {
    "decision_missing": _del("decision"),
    "reviewer_blank": _set(reviewer="  "),
    "reason_blank": _set(reason="  "),
    "kind_mismatch": _kind_mismatch,
    "version_mismatch": _version_mismatch,
    "artifact_hash_changed": _set(artifact_hash="sha256:" + "0" * 64),
    "edits_not_dict": _edits_not_dict,                  # edits 형식 검사(8번)는 결정 검사보다 앞이라 결정을 바꾸지 않는다
    "edits_unknown_key": _edits({"unknown_key": [{"reason": TEST_REASON}]}),
    "edits_row_no_reason": _edits({"<KEY>": [{"reason": ""}]}),
    "edits_row_not_dict": _edits({"<KEY>": ["x"]}),
    "edits_value_null": _edits({"<KEY>": None}),
    "edits_value_empty_string": _edits({"<KEY>": ""}),
    "edits_value_string": _edits({"<KEY>": "ab"}),
    "edits_value_dict": _edits({"<KEY>": {"reason": TEST_REASON}}),
    "edits_with_approved": _edits_with_approved,
    "rejected_no_reason": _set(decision="REJECTED", reason=None),
    "rejected_with_reason": _set(decision="REJECTED", reason=TEST_REASON),
    "override_not_bool": _set(override_feasibility="yes"),
    "cultivar_decision_wrong": _cultivar_wrong,
    "meta_field_error": _meta_error,
    "flag_acks_not_list": _set(flag_acks="x"),
    # SP-01a 검증 지적 반영으로 더한 행
    "meta_target_not_string": _set(meta_target=123),                  # 부록 B 16번의 meta_target 형 검사
    "awe_no_edits": _awe_no_edits,                                    # 부록 B 13번
    "awe_no_reason": _awe_no_reason,                                  # 부록 B 13번
    "edits_unknown_key_not_list": _edits({"unknown_key": "ab"}),      # 수정 항목 검사: 허용 키 → 목록 순서
    "edits_second_key_no_reason": _edits({"<KEY2>": [{"reason": ""}]}),
    "edits_reason_then_not_list": _edits({"<KEY>": [{"reason": ""}], "<KEY2>": "ab"}),  # 키마다 목록 → 사유를 본다
    # SP-01a 검증 2회차 지적 반영으로 더한 행(D `_check_sheet`의 NEXT_ROUND 갈래, SP-15가 고치는 함수)
    "meta_option_missing": _del("meta_option"),                       # 결정은 그대로, "meta_option(다음 행동)이 필요하다"
    "edits_valid": _edits({"<KEY>": [{"reason": TEST_REASON}]}),      # 사유 있는 수정 행: 선택지 검사·수정 반영 경로
}
# 오류 두 개를 겹친 조합(검사 순서, 부록 B). 옆 주석은 덮는 인접 쌍(번호는 부록 B)이다. 5번(빈 reason 정리)과
# 10번(has_edits 계산)은 예외를 내지 않으므로 그 값을 쓰는 검사와의 순서만 본다
COMBOS = (("decision_missing", "reviewer_blank"),                   # 3↔4
          ("reviewer_blank", "kind_mismatch"),                      # 4↔6
          ("version_mismatch", "artifact_hash_changed"),            # 6↔7
          ("artifact_hash_changed", "edits_not_dict"),              # 7↔8
          ("edits_not_dict", "rejected_no_reason"),                 # 8↔11(9번이 없는 종류)
          ("edits_unknown_key", "override_not_bool"),               # 9↔14(A 종류), 14↔17(B·C·D 수정 항목 검사)
          ("edits_value_string", "override_not_bool"),              # 9↔14(A 종류)
          ("edits_row_no_reason", "rejected_no_reason"),            # 9↔11(A 종류), 10→11
          ("rejected_no_reason", "override_not_bool"),              # 11↔14
          ("edits_with_approved", "cultivar_decision_wrong"),       # 12↔15
          ("cultivar_decision_wrong", "meta_field_error"),          # 15↔16
          ("artifact_hash_changed", "meta_field_error"),            # 7↔16
          # SP-01a 검증 지적 반영으로 더한 조합
          ("rejected_with_reason", "reason_blank"),                 # 5→11(빈 reason을 정리한 뒤 거부 사유를 본다)
          ("edits_with_approved", "rejected_no_reason"),            # 11↔12
          ("awe_no_edits", "override_not_bool"),                    # 13↔14
          ("override_not_bool", "cultivar_decision_wrong"),         # 14↔15
          ("edits_row_no_reason", "meta_field_error"),              # 9↔16(A 종류), 16↔17(B·C·D 수정 항목 검사)
          # SP-01a 검증 3회차 지적 반영으로 더한 조합
          ("meta_option_missing", "edits_valid"),                   # 17번 안: D NEXT_ROUND meta_option 없음 ↔ CONTINUE 전용 수정
          ("edits_valid", "reason_blank"))                          # 5→13(빈 reason을 정리한 뒤 APPROVED_WITH_EDITS 요건을 본다)


def row_names() -> list[str]:
    return ["none", *ROWS, *("+".join(c) for c in COMBOS)]


def _tamper_sheet(path: Path, name: str, kv: tuple[str, int]) -> None:
    if name == "none":
        return
    s = json.loads(path.read_text(encoding="utf-8"))
    for part in name.split("+"):
        ROWS[part](s, kv)
    path.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def _apply(work: Path, kind: str, version: int) -> tuple[str, str, dict[str, str]]:
    before = tree(work)
    with frozen_clock():
        try:
            st = open_project(SCENARIO, work)
            rec = st.apply_review(kind, version)
            outcome, message = "OK", f"{rec.review_id} {rec.decision}"
        except GoldenClockError:
            raise
        except Exception as e:  # noqa: BLE001 - 예외 형·문구가 관찰값이다
            outcome, message = type(e).__name__, scrub(str(e), work)
    return outcome, message, tree_changes(before, tree(work))


def _fresh_copy(src: Path, work: Path) -> Path:
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(src, work)
    return work


def capture_sheets(root: Path, targets=TARGETS) -> dict[tuple[str, int], Path]:
    """d_finalize를 root/scenario에 돌리며 대상 검수지 직전 사본을 root/captured/에 잡는다(명령줄 행렬도 쓴다).
    root/scenario에는 d_finalize 끝 상태가 남는다."""
    cap = SheetCapture(Path(root) / "captured", targets)
    build_end_state(SCENARIO, Path(root) / "scenario", cap)
    missing = [label(*k) for k in targets if k not in cap.captured]
    if missing:
        raise ValueError(f"검수지 직전 사본을 잡지 못한 대상: {missing}")
    return cap.captured


def run_sheet_matrix(tmp: Path, progress: Callable[[str], None] | None = None) -> dict:
    """tmp(비어 있거나 없는 작업 폴더)에서 검수지 변조 행렬을 돌린다."""
    tmp = Path(tmp)
    if tmp.exists() and any(tmp.iterdir()):
        raise ValueError(f"작업 폴더가 비어 있지 않다: {tmp}")
    captured = capture_sheets(tmp)
    work = tmp / "work"
    rows: list[list] = []
    names = row_names()
    for i, kv in enumerate(TARGETS, 1):
        sheet_rel = Path("p") / "reviews" / f"{kv[0]}_v{kv[1]}.json"
        for name in names:
            _fresh_copy(captured[kv], work)
            _tamper_sheet(work / sheet_rel, name, kv)
            rows.append([label(*kv), name, *_apply(work, *kv)])
        if progress:
            progress(f"sheets: {i}/{len(TARGETS)} {label(*kv)}")
    end = tmp / "scenario"
    for src, (kind, version), what in SPECIAL:
        _fresh_copy(end if src == END else captured[src], work)
        rows.append([label(kind, version), what, *_apply(work, kind, version)])
    shutil.rmtree(work, ignore_errors=True)
    result = {**recorder_header("sheets"), "scenario": SCENARIO,
              "snapshots": {**{label(*kv): tree_digest(captured[kv]) for kv in TARGETS}, END: tree_digest(end)},
              "edit_keys": {label(*kv): EDIT_KEY.get(kv, DEFAULT_EDIT_KEY) for kv in TARGETS},
              "edit_keys2": {label(*kv): EDIT_KEY2.get(kv, DEFAULT_EDIT_KEY2) for kv in TARGETS},
              "row_names": names, "rows": rows}
    result = json.loads(json.dumps(result, ensure_ascii=False))
    assert_no_root(result, tmp, "sheets")
    return result
