"""Pydantic request/response models for the public API (section 6.2)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    units: list[str]
    simulator_running: bool
    uptime_s: float


class ManipulatedVarModel(BaseModel):
    key: str
    label: str
    unit: str
    lo: float
    hi: float
    default: float


class GradeModel(BaseModel):
    key: str
    label: str
    target_mi: float
    target_density: float
    mi_tol: float
    density_tol: float


class UnitModel(BaseModel):
    key: str
    label: str
    process: str
    catalyst: str
    manipulated: list[ManipulatedVarModel]
    grades: list[GradeModel]
    current_setpoints: dict[str, float]
    active_grade: str | None = None


class SnapshotResponse(BaseModel):
    unit: str
    ts: datetime
    setpoints: dict[str, float]
    tags: dict[str, float]
    quality_now: dict[str, float]
    soft_sensor: dict[str, float]
    hybrid: dict[str, float]
    mwd: dict[str, list[float]]
    anomaly: dict
    model_version: str
    sensors: list[dict] | None = None
    energy: dict | None = None
    quality_index: dict | None = None
    active_grade: str | None = None


class PredictRequest(BaseModel):
    unit: str
    horizon_min: int = Field(60, ge=1, le=240)
    setpoints: dict[str, float] | None = None


class PredictResponse(BaseModel):
    unit: str
    horizon_min: int
    generated_at: datetime
    setpoints: dict[str, float]
    quality_final: dict[str, float]
    hybrid_quality_final: dict[str, float]
    trajectory: list[dict[str, float]]
    model_version: str


class WhatIfRequest(BaseModel):
    unit: str
    changes: dict[str, float]
    horizon_min: int = Field(120, ge=1, le=240)
    persist_as: str | None = None


class WhatIfResponse(BaseModel):
    unit: str
    horizon_min: int
    base_setpoints: dict[str, float]
    new_setpoints: dict[str, float]
    base_quality: dict[str, float]
    new_quality: dict[str, float]
    delta: dict[str, float]
    trajectory: list[dict[str, float]]
    scenario_id: int | None = None


class ScenarioBatchRequest(BaseModel):
    unit: str
    horizon_min: int = Field(120, ge=1, le=240)
    scenarios: list[dict] = Field(..., description="[{name, changes:{mv:value}}]")


class OptimizeRequest(BaseModel):
    unit: str
    grade: str | None = None
    target_mi: float | None = None
    target_density: float | None = None
    weights: dict[str, float] | None = None
    freeze: list[str] | None = None
    apply: bool = False


class SetpointUpdateRequest(BaseModel):
    setpoints: dict[str, float]
    actor: str = "operator"
    reason: str | None = None


class LabResultRequest(BaseModel):
    unit: str
    mi: float | None = None
    density: float | None = None
    ts: datetime | None = None
    source: str = "LIMS"


class AnomalyEventModel(BaseModel):
    id: int
    ts: datetime
    unit: str
    severity: str
    score: float
    message: str
    contributions: dict
    acknowledged: bool
