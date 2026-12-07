from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select

from app.api.v1.auth import CurrentUser
from app.database.session import DBSession
from app.integrations.intelligence import Area, Context, IntelligenceSettings, discover
from app.models.intelligence import Notification, WatchRun, WatchZone
from app.models.inference import AnalysisAttempt
from app.models.orchestration import Analysis, OutboxEvent
from app.schemas.identity import InputModel
from app.services.inference import MESSAGES
from app.services.orchestration import LimitReached, now, workspace_access
from app.services.workspaces import NotFound

router = APIRouter(tags=["environmental intelligence"])
Offset = Annotated[int, Query(ge=0, le=10000)]


class Discovery(Area):
    @model_validator(mode="after")
    def validate_dates(self):
        if not 0 <= (self.end - self.start).days <= 30:
            raise ValueError("Select a date range up to 31 days.")
        return self


class ZoneInput(InputModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    bounds: tuple[float, float, float, float]
    interval_hours: int = Field(default=24, ge=6, le=168)
    enabled: bool = False
    notify: bool = False

    @model_validator(mode="after")
    def extent(self):
        day = now().date()
        Area(bounds=self.bounds, start=day, end=day)
        return self


class ZoneView(ZoneInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    workspace_id: UUID
    next_check: datetime
    last_success: datetime | None


class ZoneToggle(InputModel):
    enabled: bool


class RunView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    state: str
    scheduled_at: datetime
    context: Context | None


class NotificationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    zone_id: UUID
    workspace_id: UUID
    title: str
    created_at: datetime
    read_at: datetime | None


class Capabilities(BaseModel):
    provider_mode: str
    scheduler_enabled: bool
    operator_access: bool


class OperationalStatus(BaseModel):
    queue: dict[str, int]
    job_states: dict[str, int]
    database: str
    worker_availability: str
    model_integrity: str
    resource_measurements: str
    active_worker_leases: int
    model_version: str
    latest_pipeline_ms: float | None
    recent_failures: list[str]


@router.get("/intelligence/operator")
def operator_status(user: CurrentUser, db: DBSession, request: Request) -> OperationalStatus:
    if user.id not in IntelligenceSettings().operator_ids:
        raise NotFound()
    queue = dict(db.execute(select(OutboxEvent.state, func.count()).group_by(OutboxEvent.state)).all())
    jobs = dict(db.execute(select(Analysis.status, func.count()).group_by(Analysis.status)).all())
    active = db.scalar(select(func.count(func.distinct(AnalysisAttempt.worker_id))).where(
        AnalysisAttempt.status == "active", AnalysisAttempt.lease_until > now(),
    ))
    latest = db.execute(select(Analysis.result_summary[("worker_timing", "pipeline_ms")],
                               Analysis.result_summary["peak_process_rss_kib"]).where(
        Analysis.status == "succeeded", Analysis.result_summary.is_not(None),
    ).order_by(Analysis.completed_at.desc().nulls_last()).limit(1)).first()
    timing, peak_rss = latest or (None, None)
    failures = list(db.scalars(select(Analysis.error_code).where(Analysis.status == "failed", Analysis.error_code.is_not(None))
                               .order_by(Analysis.completed_at.desc().nulls_last()).limit(8)))
    return OperationalStatus(queue=queue, job_states=jobs, database="available",
                             worker_availability="processing observed" if active else "unknown",
                             model_integrity="unknown",
                             resource_measurements=f"Last recorded peak process RSS {peak_rss} KiB"
                             if type(peak_rss) is int and peak_rss > 0 else "unavailable", active_worker_leases=active,
                             model_version=request.app.state.orchestration.model_version,
                             latest_pipeline_ms=timing if type(timing) in {int, float} else None,
                             recent_failures=[code if code in MESSAGES else "unknown_failure" for code in failures])


@router.get("/workspaces/{workspace_id}/intelligence/capabilities")
def capabilities(workspace_id: UUID, user: CurrentUser, db: DBSession) -> Capabilities:
    workspace_access(db, workspace_id, user.id)
    settings = IntelligenceSettings()
    return Capabilities(provider_mode=settings.provider_mode, scheduler_enabled=settings.scheduler_enabled,
                        operator_access=user.id in settings.operator_ids)


@router.post("/workspaces/{workspace_id}/intelligence/discovery")
def discovery(workspace_id: UUID, payload: Discovery, user: CurrentUser, db: DBSession) -> Context:
    uid = user.id
    workspace_access(db, workspace_id, uid)
    db.rollback()
    result = discover(IntelligenceSettings(), payload)
    workspace_access(db, workspace_id, uid)
    return result


@router.get("/workspaces/{workspace_id}/watch-zones")
def zones(workspace_id: UUID, user: CurrentUser, db: DBSession) -> list[ZoneView]:
    workspace_access(db, workspace_id, user.id)
    return [ZoneView.model_validate(row) for row in db.scalars(select(WatchZone).where(
        WatchZone.workspace_id == workspace_id,
    ).order_by(WatchZone.name, WatchZone.id).limit(12))]


@router.post("/workspaces/{workspace_id}/watch-zones", status_code=201)
def create_zone(workspace_id: UUID, payload: ZoneInput, user: CurrentUser, db: DBSession) -> ZoneView:
    workspace_access(db, workspace_id, user.id, write=True)
    if db.scalar(select(func.count()).select_from(WatchZone).where(WatchZone.workspace_id == workspace_id)) >= 12:
        raise LimitReached()
    row = WatchZone(workspace_id=workspace_id, next_check=now(), **payload.model_dump(mode="json"))
    db.add(row)
    db.commit()
    return ZoneView.model_validate(row)


def zone_for(db, workspace_id, zone_id, lock=False):
    query = select(WatchZone).where(WatchZone.workspace_id == workspace_id, WatchZone.id == zone_id)
    row = db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise NotFound()
    return row


@router.patch("/workspaces/{workspace_id}/watch-zones/{zone_id}")
def toggle_zone(workspace_id: UUID, zone_id: UUID, payload: ZoneToggle, user: CurrentUser, db: DBSession) -> ZoneView:
    workspace_access(db, workspace_id, user.id, write=True)
    row = zone_for(db, workspace_id, zone_id, lock=True)
    row.enabled = payload.enabled
    db.commit()
    return ZoneView.model_validate(row)


@router.get("/workspaces/{workspace_id}/watch-zones/{zone_id}/runs")
def history(workspace_id: UUID, zone_id: UUID, user: CurrentUser, db: DBSession) -> list[RunView]:
    workspace_access(db, workspace_id, user.id)
    zone_for(db, workspace_id, zone_id)
    return [RunView.model_validate(row) for row in db.scalars(select(WatchRun).where(
        WatchRun.workspace_id == workspace_id, WatchRun.zone_id == zone_id,
    ).order_by(WatchRun.scheduled_at.desc()).limit(12))]


@router.get("/workspaces/{workspace_id}/notifications")
def notifications(workspace_id: UUID, user: CurrentUser, db: DBSession, offset: Offset = 0) -> list[NotificationView]:
    workspace_access(db, workspace_id, user.id)
    return [NotificationView.model_validate(row) for row in db.scalars(select(Notification).where(
        Notification.workspace_id == workspace_id, Notification.recipient_id == user.id,
    ).order_by(Notification.created_at.desc(), Notification.id.desc()).offset(offset).limit(25))]


@router.post("/workspaces/{workspace_id}/notifications/{notification_id}/read")
def mark_read(workspace_id: UUID, notification_id: UUID, user: CurrentUser, db: DBSession) -> NotificationView:
    workspace_access(db, workspace_id, user.id)
    row = db.scalar(select(Notification).where(Notification.workspace_id == workspace_id,
                    Notification.recipient_id == user.id, Notification.id == notification_id).with_for_update())
    if row is None:
        raise NotFound()
    row.read_at = row.read_at or now()
    db.commit()
    return NotificationView.model_validate(row)
