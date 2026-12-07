from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class RasterLayer(Base):
    __tablename__ = "analysis_raster_layers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["analysis_id", "workspace_id"], ["analyses.id", "analyses.workspace_id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("analysis_id", "layer", "source_sha256", "revision",
                         name="uq_raster_layers_identity"),
        CheckConstraint("layer IN ('vv','vh','water_mask','water_probability')", name="layer"),
        CheckConstraint("state IN ('pending','ready','failed')", name="state"),
        CheckConstraint("source_sha256 ~ '^[0-9a-f]{64}$' AND attempts >= 0", name="identity"),
        CheckConstraint("(claim IS NULL) = (lease_until IS NULL)", name="lease"),
        CheckConstraint("(state = 'ready') = (descriptor IS NOT NULL)", name="publication"),
        CheckConstraint("state = 'pending' OR claim IS NULL", name="terminal_claim"),
        Index("ix_raster_layers_recovery", "state", "next_retry_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    analysis_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    layer: Mapped[str] = mapped_column(String(20))
    source_sha256: Mapped[str] = mapped_column(String(64))
    revision: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(8))
    attempts: Mapped[int]
    event_id: Mapped[UUID]
    claim: Mapped[UUID | None]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_retry_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(48))
    descriptor: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
