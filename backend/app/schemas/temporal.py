from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

from app.schemas.reports import ReportMask

REVISION = "surface-water-change-v1"
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class Acquisition(BaseModel):
    analysis_id: UUID
    acquired_at: AwareDatetime
    reference: str = Field(min_length=3, max_length=160, pattern=r"^\S(?:[^\r\n]*\S)?$")


class Comparison(BaseModel):
    before: Acquisition
    after: Acquisition
    matching_sar_preprocessing: Literal[True]
    reference_fixture: bool = False


class TemporalWork(BaseModel):
    before: ReportMask
    after: ReportMask
    reference_fixture: bool


class Exposure(BaseModel):
    source: Literal["Synthetic reference v1"] = "Synthetic reference v1"
    reference_year: Literal[2025] = 2025
    buildings_intersected: int
    buildings_total: int
    road_intersected_m: float
    agricultural_intersected_m2: float
    estimated_population: float
    population_cell_bounds: tuple[float, float, float, float]
    population_cell_count: Literal[100] = 100
    administrative_intersected_m2: dict[str, float]
    footprint_windows: dict[str, tuple[int, int, int, int]]


class TemporalResult(BaseModel):
    revision: Literal["surface-water-change-v1"] = REVISION
    failure: str | None = None
    bounds: tuple[float, float, float, float] | None = None
    width: int = 0
    height: int = 0
    counts: dict[str, int] = Field(default_factory=dict)
    area_m2: dict[str, float] = Field(default_factory=dict)
    previews: dict[str, str] = Field(default_factory=dict)
    exposure: Exposure | None = None


class TemporalView(TemporalResult):
    before: Acquisition
    after: Acquisition
    source_mask_digests: tuple[Digest, Digest]
    model_version: str
    model_manifest: Digest
    threshold: Literal[0.5] = 0.5
    computed_at: datetime
