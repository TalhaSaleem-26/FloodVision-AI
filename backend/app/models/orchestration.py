from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Upload(Base):
    __tablename__ = "uploads"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        CheckConstraint("status IN ('pending','verifying','completed','failed','expired')", name="status"),
        CheckConstraint("expected_size > 0", name="positive_size"),
        CheckConstraint(
            "status <> 'completed' OR (verified_size IS NOT NULL AND verified_sha256 IS NOT NULL "
            "AND verified_size = expected_size AND verified_sha256 = expected_sha256 AND completed_at IS NOT NULL)",
            name="completed_integrity",
        ),
        Index("ix_uploads_workspace_created", "workspace_id", "created_at", "id"),
        Index("ix_uploads_status_expiry", "status", "expires_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"))
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    filename: Mapped[str] = mapped_column(String(120))
    content_type: Mapped[str] = mapped_column(String(64))
    expected_size: Mapped[int] = mapped_column(BigInteger)
    expected_sha256: Mapped[str] = mapped_column(String(64))
    staging_key: Mapped[str] = mapped_column(String(220), unique=True)
    sealed_key: Mapped[str] = mapped_column(String(220), unique=True)
    verified_size: Mapped[int | None] = mapped_column(BigInteger)
    verified_sha256: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleaned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(48))
    claim: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        ForeignKeyConstraint(
            ["upload_id", "workspace_id"], ["uploads.id", "uploads.workspace_id"], ondelete="RESTRICT",
        ),
        UniqueConstraint("workspace_id", "creator_id", "idempotency_key", name="uq_analyses_idempotency"),
        UniqueConstraint("id", "workspace_id", name="uq_analyses_id_workspace"),
        CheckConstraint("status IN ('pending_dispatch','queued','running','succeeded','failed')", name="status"),
        Index("ix_analyses_workspace_created", "workspace_id", "created_at", "id"),
        Index("ix_analyses_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"))
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    upload_id: Mapped[UUID]
    options: Mapped[dict] = mapped_column(JSONB)
    model_version: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(48))
    error_message: Mapped[str | None] = mapped_column(String(140))
    stage: Mapped[str | None] = mapped_column(String(24))
    result_summary: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint("state IN ('pending','claimed','published','dead')", name="state"),
        Index("ix_outbox_events_dispatch", "state", "next_retry_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(32))
    aggregate_id: Mapped[UUID]
    payload: Mapped[dict] = mapped_column(JSONB)
    request_id: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(12), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    next_retry_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    claim: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(48))


class AnalysisBatch(Base):
    __tablename__ = "analysis_batches"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_analysis_batches_id_workspace"),
        UniqueConstraint("workspace_id", "creator_id", "idempotency_key", name="uq_analysis_batches_idempotency"),
        Index("ix_analysis_batches_workspace_created", "workspace_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"))
    creator_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnalysisBatchChild(Base):
    __tablename__ = "analysis_batch_children"
    __table_args__ = (
        ForeignKeyConstraint(
            ["batch_id", "workspace_id"], ["analysis_batches.id", "analysis_batches.workspace_id"], ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["analysis_id", "workspace_id"], ["analyses.id", "analyses.workspace_id"], ondelete="RESTRICT",
        ),
        UniqueConstraint("analysis_id"),
        CheckConstraint("position >= 0 AND position < 100", name="position"),
    )

    batch_id: Mapped[UUID] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID]
    analysis_id: Mapped[UUID]
    retried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
