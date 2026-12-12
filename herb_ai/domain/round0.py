"""B 단계(0차수: 기준 재배) 계약. 단계안 3장 B 5~8번.

사용자 결정(2026-12-12): 연구실 시험 시설은 방 1개·선반 2개·선반당 12주, 품종은 1개.
그래서 0차수는 품종 비교가 아니라 한 품종의 기준 재배(잡음·위치 효과·필요 반복 수 측정)다.
모든 수치(감시 허용 폭, 표본 수 등)는 예시값이다.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ShelfSpec(_M):
    shelf_id: str
    room_id: str
    layer: int                       # 아래에서부터 1


class FacilityLayout(_M):
    """연구실 시험 시설 정의(LAB). 시설이 바뀌면 이 데이터만 바꾼다."""
    facility_id: str
    shelves: list[ShelfSpec] = Field(min_length=1)
    rows_per_shelf: int = Field(ge=1)
    cols_per_shelf: int = Field(ge=1)
    is_example: bool = True

    @property
    def plants_per_shelf(self) -> int:
        return self.rows_per_shelf * self.cols_per_shelf


class Setpoints(_M):
    """관행 조건(앵커). 작기 동안 고정한다."""
    ppfd_umol_m2_s: float
    photoperiod_h: float
    far_red_ratio: float = 0.0
    air_temp_day_c: float
    air_temp_night_c: float
    rh_pct: float
    co2_ppm: float
    ec_ms_cm: float
    ph: float


VARIABLES = ("ppfd_umol_m2_s", "photoperiod_h", "far_red_ratio", "air_temp_day_c", "air_temp_night_c",
             "rh_pct", "co2_ppm", "ec_ms_cm", "ph")
# 목적 양식의 연구실 조절 범위(variable 이름) → 설정값 필드
RANGE_KEYS = {"ppfd": "ppfd_umol_m2_s", "photoperiod": "photoperiod_h", "far_red_ratio": "far_red_ratio",
              "air_temp": "air_temp_day_c", "rh": "rh_pct", "co2": "co2_ppm", "ec": "ec_ms_cm", "ph": "ph"}


class MonitorBand(_M):
    """감시 허용 폭(예시값). 측정값이 설정값에서 이만큼 넘게 벗어나면 이상이다."""
    variable: str
    abs_tol: float | None = None
    rel_tol: float | None = None
    persist_days: int = 1            # 연속 며칠 벗어나야 이상으로 보는가


class MeasurementProtocol(_M):
    """측정 절차서(단계안 5번). 연구원이 DESIGN 승인 때 확정한다."""
    leaf_position: str
    sampling_time: str
    storage: str
    analysis_method: str             # 예: 수증기 증류 GC-MS, 상대 함량
    quant_basis: Literal["ABSOLUTE", "RELATIVE"]
    gcms_plants_per_shelf: int = Field(ge=1)
    gcms_batch_size: int = Field(ge=1)
    weigh_fresh: bool = True
    weigh_dry: bool = False


class Round0Input(_M):
    """연구원이 넣는 0차수 입력(양식 틀: knowledge/templates/round0.<작물>.json)."""
    cultivar: str
    duration_days: int = Field(ge=1)
    setpoints: Setpoints
    layout: FacilityLayout
    protocol: MeasurementProtocol
    bands: list[MonitorBand]
    replicate_target: dict = Field(default_factory=lambda: {
        "detect_ratio": 1.2, "alpha": 0.05, "power": 0.8})   # 예시: 핵심 성분 20% 차이
    seed: int = 20261212


class PlantSlot(_M):
    plant_id: str
    shelf_id: str
    row: int
    col: int
    edge: bool


class Round0Plan(_M):
    plan_id: str
    project_id: str
    cultivar: str
    duration_days: int
    setpoints: Setpoints
    layout: FacilityLayout
    protocol: MeasurementProtocol
    bands: list[MonitorBand]
    plants: list[PlantSlot]
    gcms_samples: list[str]          # 시료로 뽑은 plant_id (선반·가장자리 층화 무작위)
    harvest_order: list[str]         # 무작위 수확 순서
    gcms_run_order: list[str]        # 무작위 분석 순서(선반이 배치와 겹치지 않게)
    gcms_batches: dict[str, list[str]]
    replicate_target: dict
    seed: int
    design_trace: list[str]
    is_example: bool = True
    # C 단계: 선반별 처리 설정값(선반 ID → {설정값 키: 값}). 0차수는 비어 있다
    shelf_setpoints: dict[str, dict[str, float]] = {}
    run_label: str | None = None

    def setpoint_for(self, variable: str, shelf_id: str | None) -> float:
        if shelf_id and variable in self.shelf_setpoints.get(shelf_id, {}):
            return self.shelf_setpoints[shelf_id][variable]
        return getattr(self.setpoints, variable)


class Reading(_M):
    day: int
    room_id: str
    shelf_id: str | None = None
    variable: str
    value: float
    sensor_id: str


class Anomaly(_M):
    anomaly_id: str
    day: int
    variable: str
    scope: str                       # 방 또는 선반 ID
    setpoint: float
    observed: float
    deviation: float
    band: str


class CorrectionProposal(_M):
    """보정안: 승인된 설정값으로 되돌리는 것만 허용한다(처리 조건 고정, 단계안 4장 1번)."""
    proposal_id: str
    anomaly_id: str
    variable: str
    scope: str
    restore_to: float                # = 승인된 설정값
    reason: str

    @model_validator(mode="after")
    def _only_restore(self) -> "CorrectionProposal":
        if not self.reason:
            raise ValueError("보정안에는 이유가 필요하다")
        return self


class HarvestRow(_M):
    plant_id: str
    shelf_id: str
    fresh_weight_g: float | None
    dry_weight_g: float | None = None
    note: str | None = None


class GcmsRow(_M):
    sample_id: str
    plant_id: str
    compound_raw: str
    conc: float | None               # None 또는 lod 미만이면 미검출
    unit: str
    lod: float | None
    batch_id: str
    method_id: str | None = None


class CompoundStats(_M):
    compound_id: str
    n: int
    detected_share: float
    rel_pct_geomean: float | None    # 상대 함량(%) 기하평균
    rel_pct_sd_log: float | None
    conc_geomean: float | None
    unit: str | None
    var_plant: float | None          # log 척도 분산 성분
    var_shelf: float | None
    shelf_effect_log: dict[str, float] = {}
    edge_effect_log: float | None = None
    shelves_needed: int | None = None


class BaselineReport(_M):
    report_id: str
    project_id: str
    plan_id: str
    cultivar: str
    chemotype: str
    compounds: list[CompoundStats]
    fresh_weight: CompoundStats | None
    key_compounds: list[str]
    shelves_needed_max: int | None
    plants_per_shelf_sampled: int
    data_lock_id: str
    warnings: list[str]
    method_trace: list[str]
    is_example: bool = True
