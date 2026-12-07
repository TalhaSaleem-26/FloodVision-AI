from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AnalysisReport(Base):
    __tablename__ = "analysis_reports"
    __table_args__ = (
        ForeignKeyConstraint(
            ["analysis_id", "workspace_id"], ["analyses.id", "analyses.workspace_id"], ondelete="RESTRICT",
        ),
        UniqueConstraint("analysis_id", "revision", name="uq_analysis_reports_revision"),
        CheckConstraint("state IN ('generating', 'ready', 'failed')", name="state"),
        CheckConstraint("attempts BETWEEN 1 AND 3", name="attempts"),
        CheckConstraint("(state = 'generating') = (claim IS NOT NULL AND lease_until IS NOT NULL)", name="lease"),
        CheckConstraint("(state = 'ready') = (size_bytes IS NOT NULL AND sha256 IS NOT NULL)", name="publication"),
        CheckConstraint("size_bytes > 0 AND sha256 ~ '^[a-f0-9]{64}$'", name="integrity"),
        Index("ix_analysis_reports_active", "state", "lease_until"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    analysis_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    revision: Mapped[str] = mapped_column(String(24))
    state: Mapped[str] = mapped_column(String(10))
    attempts: Mapped[int]
    claim: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    size_bytes: Mapped[int | None]
    sha256: Mapped[str | None] = mapped_column(String(64))
    error_code: Mapped[str | None] = mapped_column(String(48))
