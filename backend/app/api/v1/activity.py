from hashlib import sha256
from threading import BoundedSemaphore
from typing import Annotated
from uuid import UUID

import anyio
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.auth import CurrentUser, bearer, get_security
from app.core.errors import ApplicationError
from app.core.security import InvalidCredentials
from app.database.session import DBSession, get_database
from app.models.identity import AuditEvent
from app.models.intelligence import Notification, WatchZone
from app.models.orchestration import Analysis
from app.models.raster import RasterLayer
from app.models.reports import AnalysisReport
from app.services import auth, batches
from app.services.orchestration import workspace_access

router = APIRouter(tags=["workspace activity"])
stream_slots = BoundedSemaphore(8)
AUDIT_ACTIONS = ("analysis.create", "analysis.succeeded", "analysis.failed", "batch.create", "report.generate")


class ActivityEntry(BaseModel):
    id: UUID
    kind: str
    state: str
    analysis_id: UUID | None = None
    timestamp: str | None = None


class ActivitySnapshot(BaseModel):
    workspace_id: UUID
    recent: list[ActivityEntry]
    history: list[ActivityEntry]


def snapshot(db, cfg, wid, uid) -> ActivitySnapshot:
    workspace_access(db, wid, uid)
    jobs = list(db.scalars(select(Analysis).where(Analysis.workspace_id == wid)
                          .order_by(Analysis.created_at.desc(), Analysis.id.desc()).limit(12)))
    ids = [job.id for job in jobs]
    recent = [ActivityEntry(id=item.id, kind="analysis", state=item.status, analysis_id=item.id,
                            timestamp=(item.completed_at or item.started_at or item.queued_at or item.created_at).isoformat())
              for item in jobs]
    if ids:
        layers = db.scalars(select(RasterLayer).where(RasterLayer.workspace_id == wid, RasterLayer.analysis_id.in_(ids))
                           .order_by(RasterLayer.id).limit(24))
        recent.extend(ActivityEntry(id=item.id, kind=item.layer, state=item.state, analysis_id=item.analysis_id)
                      for item in layers)
        reports = db.scalars(select(AnalysisReport).where(AnalysisReport.workspace_id == wid,
                                                         AnalysisReport.analysis_id.in_(ids)).order_by(AnalysisReport.id).limit(24))
        recent.extend(ActivityEntry(id=item.id, kind="report", state=item.state, analysis_id=item.analysis_id)
                      for item in reports)
    recent.extend(ActivityEntry(id=item.id, kind="batch", state=item.status, timestamp=item.created_at.isoformat())
                  for item in batches.list_batches(db, cfg, wid, uid, 8, 0).items)
    zones = db.scalars(select(WatchZone).where(WatchZone.workspace_id == wid).order_by(WatchZone.id).limit(12))
    recent.extend(ActivityEntry(id=item.id, kind="watch zone", state="enabled" if item.enabled else "disabled",
                                timestamp=item.last_success.isoformat() if item.last_success else None) for item in zones)
    notices = db.scalars(select(Notification).where(Notification.workspace_id == wid, Notification.recipient_id == uid)
                         .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(12))
    recent.extend(ActivityEntry(id=item.id, kind="notification", state="read" if item.read_at else "unread",
                                timestamp=item.created_at.isoformat()) for item in notices)
    evidence = db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == wid, AuditEvent.action.in_(AUDIT_ACTIONS))
                          .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(20))
    history = [ActivityEntry(id=item.id, kind="event", state=item.action, timestamp=item.created_at.isoformat(),
                             analysis_id=item.resource_id if item.resource_type == "analysis" else None)
               for item in evidence]
    return ActivitySnapshot(workspace_id=wid, recent=recent, history=history)


@router.get("/workspaces/{workspace_id}/activity")
def activity(workspace_id: UUID, request: Request, db: DBSession, user: CurrentUser) -> ActivitySnapshot:
    return snapshot(db, request.app.state.orchestration, workspace_id, user.id)


@router.get("/workspaces/{workspace_id}/activity/stream")
async def activity_stream(
    workspace_id: UUID, request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    if credentials is None:
        raise InvalidCredentials()
    database, security = get_database(request), get_security(request)

    def read():
        with database.sessions() as db:
            uid, family = security.verify_access(credentials.credentials)
            auth.authenticated_user(db, uid, family)
            return snapshot(db, request.app.state.orchestration, workspace_id, uid).model_dump_json()

    initial = await anyio.to_thread.run_sync(read)

    async def messages():
        if not stream_slots.acquire(blocking=False):
            yield "event: unavailable\ndata: {}\n\n"
            return
        try:
            payload = initial
            previous = request.headers.get("last-event-id")
            for _ in range(12):
                current = sha256(payload.encode()).hexdigest()
                if current != previous:
                    yield f"id: {current}\nevent: workspace\ndata: {payload}\n\n"
                    previous = current
                else:
                    yield ": heartbeat\n\n"
                await anyio.sleep(4)
                if await request.is_disconnected():
                    return
                try:
                    payload = await anyio.to_thread.run_sync(read)
                except ApplicationError as failure:
                    event = {401: "reauthenticate", 403: "revoked", 404: "revoked"}.get(failure.status, "unavailable")
                    yield f"event: {event}\ndata: {{}}\n\n"
                    return
                except SQLAlchemyError:
                    yield "event: unavailable\ndata: {}\n\n"
                    return
        finally:
            stream_slots.release()

    return StreamingResponse(messages(), media_type="text/event-stream", headers={
        "Cache-Control": "private, no-store", "X-Accel-Buffering": "no",
    })
