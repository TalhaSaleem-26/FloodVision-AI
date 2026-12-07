from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AnalysisAttempt(Base):
    __tablename__ = "analysis_attempts"
    __table_args__ = (
        UniqueConstraint("analysis_id", "number", name="uq_attempts_analysis_number"),
        UniqueConstraint("id", "analysis_id", name="uq_attempts_id_analysis"),
        Index("ix_attempts_active_analysis", "analysis_id", unique=True,
              postgresql_where=text("status = 'active'")),
        Index("ix_attempts_status_lease", "status", "lease_until"),
        CheckConstraint("status IN ('active','succeeded','failed','abandoned')", name="status"),
        CheckConstraint("number > 0", name="positive_number"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    analysis_id: Mapped[UUID] = mapped_column(ForeignKey("analyses.id", ondelete="RESTRICT"))
    number: Mapped[int]
    token: Mapped[UUID] = mapped_column(unique=True)
    worker_id: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16))
    lease_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleaned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model_version: Mapped[str] = mapped_column(String(64))
    error_code: Mapped[str | None] = mapped_column(String(48))
    error_message: Mapped[str | None] = mapped_column(String(140))


class Artifact(Base):
    __tablename__ = "artifacts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["attempt_id", "analysis_id"], ["analysis_attempts.id", "analysis_attempts.analysis_id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("analysis_id", "kind", name="uq_artifacts_analysis_kind"),
        CheckConstraint("size_bytes > 0", name="positive_size"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    analysis_id: Mapped[UUID]
    attempt_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(48))
    object_key: Mapped[str] = mapped_column(String(240), unique=True)
    filename: Mapped[str] = mapped_column(String(80))
    media_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
