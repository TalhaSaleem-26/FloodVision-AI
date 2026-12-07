import json
import logging
from datetime import timedelta
from random import uniform
from time import monotonic
from uuid import uuid4

from sqlalchemy import and_, or_, select

from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.models.raster import RasterLayer
from app.services.orchestration import now

log = logging.getLogger(__name__)


def _terminal_failure(db, event, moment):
    if event.kind == "raster.derive":
        row = db.get(RasterLayer, event.aggregate_id, with_for_update=True)
        if row and row.event_id == event.id and row.state == "pending" and row.claim is None:
            row.state, row.error_code = "failed", "dispatch_exhausted"
            row.next_retry_at = moment + timedelta(minutes=1)
    elif event.kind == "analysis.run":
        row = db.get(Analysis, event.aggregate_id, with_for_update=True)
        if row and row.status == "pending_dispatch":
            row.status, row.error_code = "failed", "dispatch_exhausted"
            row.stage = "failed"
            row.error_message, row.completed_at = "Job dispatch retries were exhausted.", moment
    elif event.kind == "upload.verify":
        row = db.get(Upload, event.aggregate_id, with_for_update=True)
        if row and row.status == "verifying" and row.claim is None:
            row.status, row.error_code, row.completed_at = "failed", "dispatch_exhausted", moment


def claim_event(sessions, cfg):
    moment = now()
    with sessions.begin() as db:
        row = db.scalar(select(OutboxEvent).where(or_(
            and_(OutboxEvent.state == "pending", OutboxEvent.next_retry_at <= moment),
            and_(OutboxEvent.state == "claimed", OutboxEvent.lease_until <= moment),
        )).order_by(OutboxEvent.next_retry_at, OutboxEvent.created_at, OutboxEvent.id)
            .limit(1).with_for_update(skip_locked=True))
        if row is None:
            return None
        if row.attempts >= cfg.retry_limit:
            row.state, row.error_code = "dead", "dispatch_exhausted"
            row.claim = row.lease_until = None
            _terminal_failure(db, row, moment)
            # Count expired final claims towards the dispatcher's bounded work.
            return row
        row.state = "claimed"
        row.attempts += 1
        row.claim, row.lease_until = uuid4(), moment + timedelta(seconds=max(30, cfg.io_timeout * 4))
        return row


def acknowledge(sessions, cfg, event, published):
    moment = now()
    with sessions.begin() as db:
        row = db.scalar(select(OutboxEvent).where(
            OutboxEvent.id == event.id, OutboxEvent.state == "claimed", OutboxEvent.claim == event.claim,
            OutboxEvent.lease_until > moment,
        ).with_for_update())
        if row is None:
            return "stale"
        row.claim = row.lease_until = None
        if published:
            row.state, row.error_code, row.published_at = "published", None, moment
            if row.kind == "analysis.run":
                analysis = db.get(Analysis, row.aggregate_id, with_for_update=True)
                if analysis and analysis.status == "pending_dispatch":
                    analysis.status, analysis.queued_at = "queued", moment
                    analysis.stage = "queued"
        else:
            row.error_code = "broker_unavailable"
            if row.attempts >= cfg.retry_limit:
                row.state = "dead"
                _terminal_failure(db, row, moment)
            else:
                row.state = "pending"
                row.next_retry_at = moment + timedelta(seconds=min(120, 2 ** row.attempts) + uniform(0, 1))
        return row.state


def dispatch(sessions, cfg, broker):
    count = 0
    for _ in range(cfg.outbox_batch):
        event = claim_event(sessions, cfg)
        if event is None:
            break
        count += 1
        if event.state == "dead":
            continue
        started = monotonic()
        try:
            broker.publish(event)
        except Exception:
            # Bound retries and keep broker details out of logs.
            published = False
        else:
            published = True
        status = acknowledge(sessions, cfg, event, published)
        log.info(json.dumps({
            "operation": event.kind, "event_id": str(event.id), "request_id": event.request_id,
            "upload_id" if event.kind == "upload.verify" else "analysis_id": str(event.aggregate_id),
            "attempt_id": str(event.claim), "status": status,
            "error_code": None if published else "broker_unavailable",
            "duration_ms": round((monotonic() - started) * 1000, 2),
        }))
    return count
