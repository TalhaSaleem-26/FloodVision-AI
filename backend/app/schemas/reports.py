from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ReportView(BaseModel):
    id: UUID
    analysis_id: UUID
    workspace_id: UUID
    revision: str
    state: Literal["not_generated", "generating", "ready", "failed"]
    created_at: datetime | None = None
    size_bytes: int | None = None
    sha256: str | None = None
    error_code: str | None = None
    can_retry: bool = False


class ReportArtifact(BaseModel):
    kind: str = Field(max_length=48)
    filename: str = Field(max_length=80)
    size_bytes: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class ReportMask(BaseModel):
    key: str = Field(pattern=r"^workspaces/[a-f0-9-]{36}/analyses/[a-f0-9-]{36}/attempts/[a-f0-9-]{36}/water_mask\.tif$")
    size_bytes: int = Field(gt=0, le=256 * 1024**2)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class ReportDocument(BaseModel):
    report_id: UUID
    analysis_id: UUID
    created_at: datetime
    analysis_at: datetime
    source_filename: str = Field(max_length=120)
    model_version: str = Field(max_length=64)
    source_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    measurements: dict
    artifacts: list[ReportArtifact] = Field(max_length=20)
    mask: ReportMask | None = None
