import json
import logging
from datetime import timedelta
from time import monotonic
from uuid import UUID, uuid4

from sqlalchemy import exists, func, select

from app.integrations.storage import InvalidObject, StorageUnavailable
from app.models.orchestration import OutboxEvent, Upload
from app.services.audit import record_event
from app.services.orchestration import ACTIVE_EVENTS, add_event, admission_lock, now, outbox_count

log = logging.getLogger(__name__)


def claim_upload(sessions, cfg, event_id, upload_id):
    moment = now()
    with sessions.begin() as db:
        event = db.get(OutboxEvent, event_id)
        if event is None or event.kind != "upload.verify" or event.aggregate_id != upload_id:
            return None
        row = db.get(Upload, upload_id, with_for_update=True)
        if (row is None or row.status != "verifying" or row.attempts >= cfg.retry_limit
                or (row.claim is not None and row.lease_until > moment)):
            return None
        row.claim = uuid4()
        row.lease_until = moment + timedelta(seconds=cfg.verification_seconds + 45)
        row.attempts += 1
        return row, event.request_id


def finish_upload(sessions, cfg, upload, rid, error=None, transient=False):
    with sessions.begin() as db:
        row = db.scalar(select(Upload).where(
            Upload.id == upload.id, Upload.status == "verifying", Upload.claim == upload.claim,
            Upload.lease_until > now(),
        ).with_for_update())
        if row is None:
            return "stale"
        row.claim = row.lease_until = None
        if transient and row.attempts < cfg.retry_limit:
            row.lease_until = now() + timedelta(seconds=min(120, 2 ** row.attempts))
            return "retry_pending"
        row.completed_at = now()
        if error:
            row.status, row.error_code = "failed", error
        else:
            row.status, row.error_code = "completed", None
            row.verified_size, row.verified_sha256 = row.expected_size, row.expected_sha256
        record_event(db, rid, row.creator_id, f"upload.{row.status}", "upload", row.id,
                     workspace_id=row.workspace_id)
        return row.status


def verify_upload(sessions, cfg, storage, *, version, event_id, aggregate_id):
    if version != 1:
        return "unsupported_version"
    try:
        event_uuid, upload_uuid = UUID(event_id), UUID(aggregate_id)
    except (ValueError, TypeError, AttributeError):
        return "invalid_payload"
    claimed = claim_upload(sessions, cfg, event_uuid, upload_uuid)
    if claimed is None:
        return "ignored"
    upload, rid = claimed
    started = monotonic()
    error, transient = None, False
    try:
        storage.seal(upload.staging_key, upload.sealed_key, upload.expected_size, upload.expected_sha256)
    except InvalidObject as exc:
        error = exc.code
    except StorageUnavailable:
        error, transient = "storage_unavailable", True
    status = finish_upload(sessions, cfg, upload, rid, error=error, transient=transient)
    log.info(json.dumps({
        "operation": "upload.verify", "upload_id": str(upload.id), "event_id": event_id,
        "attempt_id": str(upload.claim), "request_id": rid, "status": status, "error_code": error,
        "duration_ms": round((monotonic() - started) * 1000, 2),
    }))
    return status


def recover_uploads(sessions, cfg):
    moment = now()
    with sessions.begin() as db:
        admission_lock(db)
        available = cfg.max_backlog - outbox_count(db)
        rows = list(db.scalars(select(Upload).where(
            Upload.status == "verifying", Upload.lease_until <= moment,
            ~exists().where(
                OutboxEvent.aggregate_id == Upload.id, OutboxEvent.kind == "upload.verify",
                OutboxEvent.state.in_(ACTIVE_EVENTS),
            ),
        ).order_by(Upload.lease_until, Upload.id).limit(cfg.outbox_batch).with_for_update(skip_locked=True)))
        for row in rows:
            row.claim = None
            rid = uuid4().hex
            if row.attempts >= cfg.retry_limit or row.expires_at + timedelta(hours=2) <= moment:
                row.status, row.error_code, row.completed_at = "failed", "verification_exhausted", moment
                record_event(db, rid, row.creator_id, "upload.failed", "upload", row.id,
                             workspace_id=row.workspace_id)
            elif available > 0:
                available -= 1
                row.lease_until = moment + timedelta(seconds=cfg.verification_seconds * 2)
                add_event(db, "upload.verify", row.id, rid)


def cleanup_uploads(sessions, cfg, storage):
    moment = now()
    with sessions.begin() as db:
        rows = list(db.scalars(select(Upload).where(
            Upload.cleaned_at.is_(None), Upload.expires_at <= moment,
            Upload.status.in_(("pending", "completed", "expired", "failed")),
            func.greatest(Upload.completed_at, Upload.expires_at)
            <= moment - timedelta(seconds=cfg.verification_seconds * 2),
        ).order_by(Upload.expires_at, Upload.id).limit(cfg.outbox_batch).with_for_update(skip_locked=True)))
        for row in rows:
            if row.status == "pending":
                row.status = "expired"
                record_event(db, uuid4().hex, row.creator_id, "upload.expired", "upload", row.id,
                             workspace_id=row.workspace_id)
    for row in rows:
        try:
            storage.delete(row.staging_key)
            if row.status in {"expired", "failed"}:
                storage.delete(row.sealed_key)
        except (StorageUnavailable, InvalidObject):
            continue
        with sessions.begin() as db:
            current = db.get(Upload, row.id, with_for_update=True)
            if current.status == row.status:
                current.cleaned_at = moment
