"""연구원 검수 기록 (명세 5.2 `ApprovalRecord`의 단순화판).

승인 종류 이름은 명세의 12종 가운데 이 저장소가 쓰는 것만 쓴다. 새 종류를 만들지 않는다.
- REQUIREMENTS: 목적 양식 확정
- TARGET: 목표·합격 기준 + 실현 가능성 판정 (1차는 버전 1, 2차는 버전 2로 재승인)
- SCREENING: 1차 선별 결과
- EVIDENCE_TABLE: 추출 답·묶음·확실성 → 근거 DB 저장
B 단계(0차수):
- DESIGN: 0차수 계획서·측정 절차서
- OPERATION_EVENT: 작기 중 이상과 보정안(설정값 복귀만)
- DATA_LOCK: 수확·GC-MS 데이터 잠금(완결성, 성분명 매핑, 제외)
- TARGET 버전 3: 실측 기준 향 3차 판정 + 에이전트3 해석문 초안 + 품종 결정
C 단계(1차수):
- DESIGN 버전 2: 대표 조건·트레이 배치(짝 배치 기본, 옛 교차 배치)·에이전트2 수정안·예상 결과 등록
- OPERATION_EVENT·DATA_LOCK: 작기마다(버전 번호로 구분)
- INTERPRETATION: 효과·재현 판정(Python) + 에이전트3 판정 기록 초안
- EVIDENCE_TABLE 버전 2: 연구실 재현 결과로 갱신한 근거 표
D 단계(2차수~: 조합 최적화, 설계 docs/decisions/stage_d_design.md 9.1절):
- NEXT_ROUND 버전 k(k ≥ 2): k차수에 대한 다음 행동 결정(메타 옵션 FINALIZE / CONTINUE / CONFIRM_ROUND /
  STOP / ADJUST_TARGET)과 에이전트2 수정안 채택. 메타 옵션은 edits가 아니라 `meta_option`·`meta_target`·
  `flag_acks` 필드로 받는다(edits로 받으면 결정이 APPROVED_WITH_EDITS로 강제되기 때문이다)
- DESIGN 버전 k+1(≥ 3): k차수 배치·측정 계획·사전 등록·원장 예측
- OPERATION_EVENT·DATA_LOCK: D 작기마다(버전 번호로 구분)
- INTERPRETATION 버전 k(≥ 2): 차수 판정(Python) + 에이전트3 판정 기록 초안
E 단계(확인 재배와 마무리, docs/decisions/stage_e_paired.md):
- DESIGN 버전 K+1·DATA_LOCK·INTERPRETATION 버전 K: D가 FINALIZE한 차수 K 번호를 그대로 쓴다(확인 재배 작기 하나)
- GUIDE_RELEASE 버전 1: 생장 가이드 발행 또는 보고서만 발행. 명세 12종 안의 종류다. 연구원 선택은
  `meta_option`(RELEASE / REPORT_ONLY)으로 받는다. 연구원은 Python 판정을 낮추기만 할 수 있다
- [결정 E1-b] 연구원 확정(2026-12-14): E 판정이 보류(HELD)면 GUIDE_RELEASE vi에서 REGROW(같은 구성으로 E 작기를 하나 더
  기른다, 사유 필수)도 고를 수 있다. 그러면 i+1번째 E 작기가 DESIGN v(K+i+1)·DATA_LOCK·INTERPRETATION v(K+i)·
  GUIDE_RELEASE v(i+1)를 다시 거치고, 판정은 E 작기들을 합쳐 한다
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_serializer

ReviewKind = Literal["REQUIREMENTS", "TARGET", "SCREENING", "EVIDENCE_TABLE",
                     "DESIGN", "OPERATION_EVENT", "DATA_LOCK", "INTERPRETATION", "NEXT_ROUND", "GUIDE_RELEASE"]
Decision = Literal["APPROVED", "APPROVED_WITH_EDITS", "REJECTED"]
NextRoundOption = Literal["FINALIZE", "CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET"]   # D 정지 평가 권고
MetaOption = Literal["FINALIZE", "CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET", "RELEASE", "REPORT_ONLY",
                     "REGROW"]
META_OPTIONS: tuple[str, ...] = ("FINALIZE", "CONTINUE", "CONFIRM_ROUND", "STOP", "ADJUST_TARGET")   # NEXT_ROUND
# E 단계 GUIDE_RELEASE 선택. RELEASE = 생장 가이드 발행(Python 판정이 E_CONFIRMED일 때만), REPORT_ONLY = 보고서만
RELEASE_OPTIONS: tuple[str, ...] = ("RELEASE", "REPORT_ONLY")
# [결정 E1-b] 연구원 확정(2026-12-14): 판정 보류(HELD) 뒤 같은 구성으로 E 작기를 하나 더 기른다(GUIDE_RELEASE 선택).
# 허용 조건(HELD, regrow_on_hold RESEARCHER_CHOICE, E 단계가 끝나지 않음, 작기 상한)은 E 검수 훅이 검사한다
REGROW_OPTION = "REGROW"
GUIDE_RELEASE_OPTIONS: tuple[str, ...] = (*RELEASE_OPTIONS, REGROW_OPTION)

# D 단계 다음 행동 필드. 기본값이면 저장할 때 빼서 A·B·C 검수 기록의 직렬화(근거 DB에 넣는 승인 사본 포함)를
# 바이트 단위로 그대로 둔다. 기존 reviews.json은 이 키가 없어도 기본값으로 읽힌다.
_NEXT_ROUND_DEFAULTS = {"meta_option": None, "meta_target": None, "flag_acks": [], "override_of_recommendation": None}


class ReviewRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_id: str
    project_id: str
    kind: ReviewKind
    version: int
    decision: Decision
    reviewer: str
    reason: str | None
    artifact_hash: str               # 검수한 산출물의 내용 해시
    edits: list[dict] = []
    override_feasibility: bool = False
    cultivar_decision: Literal["CONFIRM", "ADJUST_TARGET", "STOP"] | None = None
    decided_at: str
    actor: Literal["HUMAN", "SIMULATED"] = "HUMAN"
    # D 단계 NEXT_ROUND(v ≥ 2)에서만 쓴다. 값의 의미 검사는 D 단계 검수 훅이 한다
    meta_option: MetaOption | None = None
    meta_target: str | None = None   # FINALIZE·CONFIRM_ROUND 대상 처리 ID
    flag_acks: list[dict] = []       # [{flag, reason}] 확인이 필요한 플래그의 연구원 확인
    # 정지 규칙 권고와 다른 선택인가(설계 8.6절). D 검수 훅이 check_choice로 계산해 넣는다(연구원이 쓰는 값이 아니다)
    override_of_recommendation: bool | None = None

    @model_serializer(mode="wrap")
    def _omit_default_next_round_fields(self, handler):
        data = handler(self)
        for key, default in _NEXT_ROUND_DEFAULTS.items():
            if key in data and data[key] == default:
                del data[key]
        return data
