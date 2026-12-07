from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.identity import InputModel
from app.schemas.orchestration import AnalysisOptions
from app.services.analysis_summary import AnalysisStatus, Counts


class BatchCreate(InputModel):
    upload_ids: list[UUID] = Field(min_length=1, max_length=100)
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)

    @field_validator("upload_ids")
    @classmethod
    def distinct_uploads(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Provide each upload only once")
        return values


class BatchChildView(BaseModel):
    analysis_id: UUID
    upload_id: UUID
    filename: str
    status: AnalysisStatus
    error_code: str | None
    can_retry: bool


class BatchSummary(BaseModel):
    id: UUID
    workspace_id: UUID
    created_at: datetime
    status: Literal["pending", "running", "succeeded", "partially_failed", "failed"]
    counts: Counts
    total: int


class BatchView(BatchSummary):
    children: list[BatchChildView]


class BatchPage(BaseModel):
    items: list[BatchSummary]
    next_offset: int | None
    file_limit: int
