"""값 래퍼 `Quantity` (명세 6.1의 단순화판, A 단계용).

A 단계에서 쓰는 필드만 둔다: 값, 단위, 값 구분, 근거 ID, 예시값 표시.
측정 조건·품질 표시·검출 한계 필드는 B 단계(0차수 실측) 이후에 명세대로 더한다.
"""
from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator


class ValueKind(StrEnum):
    MEASURED = "measured"
    DERIVED = "derived"
    ESTIMATED = "estimated"
    SETPOINT = "setpoint"
    USER_INPUT = "user_input"
    LITERATURE = "literature"
    ASSUMED = "assumed"


KIND_STRENGTH = {
    ValueKind.MEASURED: 6,
    ValueKind.DERIVED: 5,
    ValueKind.SETPOINT: 4,
    ValueKind.USER_INPUT: 4,
    ValueKind.ESTIMATED: 3,
    ValueKind.LITERATURE: 2,
    ValueKind.ASSUMED: 1,
}

_REQUIRED_PREFIX = {
    ValueKind.LITERATURE: ("LIT:", "LIT-SYNTH:", "SRC:"),
    ValueKind.ASSUMED: ("ASM:",),
    ValueKind.MEASURED: ("MEAS:", "GCMS:", "HARV:"),
}


class Quantity(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float
    unit: str
    kind: ValueKind
    evidence_ids: tuple[str, ...]
    is_example: bool = False

    @model_validator(mode="after")
    def _check(self) -> "Quantity":
        if not self.evidence_ids:
            raise ValueError("Quantity에는 근거 ID가 최소 1개 필요하다")
        prefixes = _REQUIRED_PREFIX.get(self.kind)
        if prefixes and not any(e.startswith(prefixes) for e in self.evidence_ids):
            raise ValueError(f"{self.kind} 값의 근거 ID는 {prefixes} 중 하나로 시작해야 한다")
        return self


def derive(value: float, unit: str, inputs: list[Quantity], method_id: str,
           *, force_kind: ValueKind | None = None) -> Quantity:
    """명세 6.1 파생 규칙: 가장 약한 입력 종류를 물려받는다."""
    if not inputs:
        raise ValueError("파생값에는 입력이 필요하다")
    weakest = min((q.kind for q in inputs), key=lambda k: KIND_STRENGTH[k])
    if force_kind is not None:
        kind = min((force_kind, weakest), key=lambda k: KIND_STRENGTH[k])
    elif KIND_STRENGTH[weakest] >= 4:
        kind = ValueKind.DERIVED
    else:
        kind = weakest
    ids = sorted({e for q in inputs for e in q.evidence_ids} | {f"DRV:{method_id}"})
    return Quantity(value=value, unit=unit, kind=kind, evidence_ids=tuple(ids),
                    is_example=any(q.is_example for q in inputs))
