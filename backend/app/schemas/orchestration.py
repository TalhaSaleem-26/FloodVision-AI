from datetime import datetime
from pathlib import PurePath
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.schemas.identity import InputModel


class UploadCreate(InputModel):
    filename: str = Field(min_length=5, max_length=120)
    content_type: Literal["image/tiff", "image/geotiff", "application/octet-stream"]
    size: int = Field(gt=0, le=128 * 1024**2)
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")

    @field_validator("filename")
    @classmethod
    def valid_filename(cls, value):
        if (value != value.strip() or any(c in value for c in "/\\:")
                or any(not c.isprintable() for c in value)
                or PurePath(value).suffix.lower() not in {".tif", ".tiff"}):
            raise ValueError("Provide a GeoTIFF filename without path components")
        return value


class UploadView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    filename: str
    content_type: str
    expected_size: int
    verified_size: int | None
    verified_sha256: str | None
    status: str
    error_code: str | None
    expires_at: datetime
    completed_at: datetime | None
    created_at: datetime


class UploadTarget(BaseModel):
    upload: UploadView
    url: str
    method: Literal["PUT"] = "PUT"
    headers: dict[str, str]


class UploadPage(BaseModel):
    items: list[UploadView]
    next_offset: int | None


class AnalysisOptions(InputModel):
    export_rasters: bool = True
    export_vectors: bool = False
    calculate_area: bool = True


class AnalysisCreate(InputModel):
    workspace_id: UUID
    upload_id: UUID
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)


class AnalysisView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    workspace_id: UUID
    upload_id: UUID
    options: AnalysisOptions
    model_version: str
    status: str
    error_code: str | None
    error_message: str | None
    created_at: datetime
    queued_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    stage: str | None
    result_summary: dict | None

    @computed_field
    @property
    def scientific_validation(self) -> str | None:
        if self.result_summary:
            return self.result_summary.get("scientific_validation")
        if self.error_code == "invalid_raster":
            return "rejected"
        if self.stage in {"processing", "publishing"}:
            return "accepted_structure"
        return None


class AnalysisListItem(AnalysisView):
    source_filename: str | None


class AnalysisPage(BaseModel):
    items: list[AnalysisListItem]
    next_offset: int | None


class ArtifactView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: str
    filename: str
    media_type: str
    size_bytes: int
    sha256: str
    model_version: str
    created_at: datetime


class ArtifactDownload(BaseModel):
    artifact: ArtifactView
    url: str
    expires_in: int
