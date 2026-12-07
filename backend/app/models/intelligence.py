from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class WatchZone(Base):
    __tablename__ = "watch_zones"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id"),
        CheckConstraint("interval_hours BETWEEN 6 AND 168", name="interval"),
        Index("ix_watch_zones_due", "enabled", "next_check"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(300))
    bounds: Mapped[list] = mapped_column(JSONB)
    interval_hours: Mapped[int]
    enabled: Mapped[bool]
    notify: Mapped[bool]
    next_check: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_success: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WatchRun(Base):
    __tablename__ = "watch_runs"
    __table_args__ = (
        ForeignKeyConstraint(["zone_id", "workspace_id"], ["watch_zones.id", "watch_zones.workspace_id"], ondelete="RESTRICT"),
        UniqueConstraint("zone_id", "scheduled_at"),
        CheckConstraint("state IN ('running','succeeded','unavailable')", name="state"),
        CheckConstraint("attempts BETWEEN 1 AND 3", name="attempts"),
        Index("ix_watch_runs_recovery", "state", "lease_until"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    zone_id: Mapped[UUID]
    workspace_id: Mapped[UUID]
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(12))
    attempts: Mapped[int]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim: Mapped[UUID | None]
    context: Mapped[dict | None] = mapped_column(JSONB)


class Notification(Base):
    __tablename__ = "workspace_notifications"
    __table_args__ = (
        ForeignKeyConstraint(["zone_id", "workspace_id"], ["watch_zones.id", "watch_zones.workspace_id"], ondelete="RESTRICT"),
        UniqueConstraint("zone_id", "recipient_id", "scene_id"),
        Index("ix_workspace_notifications_recipient", "workspace_id", "recipient_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID]
    zone_id: Mapped[UUID]
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    scene_id: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(180))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
