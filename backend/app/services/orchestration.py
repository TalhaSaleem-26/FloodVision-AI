import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.models.identity import Membership, Workspace, WorkspaceRole
from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.repositories.workspaces import workspace_for_member
from app.services.audit import record_event
from app.services.workspaces import NotFound

ACTIVE_ANALYSES = ("pending_dispatch", "queued", "running")
ACTIVE_EVENTS = ("pending", "claimed")


class MutationForbidden(ApplicationError):
    status = 403
    code = "workspace_write_forbidden"
    public_message = "Workspace editor or owner permission is required."


class LimitReached(ApplicationError):
    status = 429
    code = "quota_exceeded"
    public_message = "The requested operation exceeds its current quota."


class BacklogFull(ApplicationError):
    status = 503
    code = "backlog_full"
    public_message = "The job backlog has reached its safety limit."


class InvalidUpload(ApplicationError):
    status = 422
    code = "upload_limits"
    public_message = "The upload exceeds the configured per-file limit."


class Conflict(ApplicationError):
    status = 409
    code = "state_conflict"
    public_message = "The resource state conflicts with the requested operation."


def now():
    return datetime.now(UTC)


def workspace_access(db: Session, wid: UUID, uid: UUID, *, write=False):
    if write:
        ok = db.scalar(select(Workspace.id).where(Workspace.id == wid).with_for_update())
        member = db.get(Membership, (wid, uid)) if ok else None
        if member is None:
            raise NotFound()
        if member.role not in {WorkspaceRole.OWNER, WorkspaceRole.EDITOR}:
            raise MutationForbidden()
    elif workspace_for_member(db, wid, uid) is None:
        raise NotFound()


def outbox_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(OutboxEvent).where(
        OutboxEvent.state.in_(ACTIVE_EVENTS),
    ))


def admission_lock(db: Session) -> None:
    # Consistent order for global admission and workspace-specific mutations.
    db.execute(text("SELECT pg_advisory_xact_lock(45401)"))


def add_event(db, kind, aggregate_id, rid):
    event = OutboxEvent(
        kind=kind, aggregate_id=aggregate_id,
        request_id=rid, payload={"version": 1, "aggregate_id": str(aggregate_id)},
    )
    db.add(event)
    return event


def reserve_upload(db, cfg, wid, uid, payload, rid, *, staging_prefix="staging"):
    if payload.size > cfg.upload_bytes:
        raise InvalidUpload()
    wid, uid = UUID(str(wid)), UUID(str(uid))
    workspace_access(db, wid, uid, write=True)
    active = ("pending", "verifying")
    live = (Upload.status == "verifying") | ((Upload.status == "pending") & (Upload.expires_at > now()))
    pending, reserved = db.execute(select(func.count(), func.coalesce(func.sum(Upload.expected_size), 0))
                                   .where(Upload.workspace_id == wid, Upload.status.in_(active), live)).one()
    stored = db.scalar(select(func.coalesce(func.sum(Upload.verified_size), 0))
                       .where(Upload.workspace_id == wid, Upload.status == "completed"))
    if (pending >= cfg.pending_uploads or reserved + payload.size > cfg.reserved_bytes
            or stored + reserved + payload.size > cfg.stored_bytes):
        raise LimitReached()
    upload_id = uuid4()
    namespace = f"workspaces/{wid}/uploads/{upload_id}"
    upload = Upload(
        id=upload_id, workspace_id=wid, creator_id=uid, filename=payload.filename,
        content_type=payload.content_type, expected_size=payload.size,
        expected_sha256=payload.sha256.lower(), staging_key=f"{staging_prefix}/{namespace}",
        sealed_key=f"{namespace}/sealed", status="pending",
        expires_at=now() + timedelta(seconds=cfg.presign_seconds),
    )
    db.add(upload)
    record_event(db, rid, uid, "upload.initialize", "upload", upload_id, workspace_id=wid)
    return upload


def create_upload(db, storage, cfg, wid, uid, payload, rid):
    upload = reserve_upload(db, cfg, wid, uid, payload, rid)
    url = storage.upload_target(upload.staging_key, payload.content_type, payload.size)
    db.commit()
    return upload, url


def find_upload(db, upload_id, uid):
    upload = db.scalar(select(Upload).join(Membership, Membership.workspace_id == Upload.workspace_id)
                       .where(Upload.id == upload_id, Membership.user_id == uid))
    if upload is None:
        raise NotFound()
    return upload


def complete_upload(db, cfg, upload_id, uid, rid):
    admission_lock(db)
    source = find_upload(db, upload_id, uid)
    workspace_access(db, source.workspace_id, uid, write=True)
    upload = db.scalar(select(Upload).where(Upload.id == upload_id)
                       .with_for_update().execution_options(populate_existing=True))
    if upload.status in {"verifying", "completed"}:
        return upload
    if upload.status != "pending" or upload.expires_at <= now():
        raise Conflict()
    if outbox_count(db) >= cfg.max_backlog:
        raise BacklogFull()
    upload.status = "verifying"
    upload.lease_until = now() + timedelta(seconds=cfg.verification_seconds * 2)
    add_event(db, "upload.verify", upload.id, rid)
    record_event(db, rid, uid, "upload.request_verification", "upload", upload.id, workspace_id=upload.workspace_id)
    db.commit()
    return upload


def create_analysis(db, cfg, uid, payload, key, rid):
    admission_lock(db)
    workspace_access(db, payload.workspace_id, uid, write=True)
    upload = db.get(Upload, payload.upload_id)
    if upload is None or upload.workspace_id != payload.workspace_id:
        raise NotFound()
    if upload.status != "completed":
        raise Conflict()
    options = payload.options.model_dump()
    fingerprint = analysis_fingerprint(upload, options)
    existing = db.scalar(select(Analysis).where(
        Analysis.workspace_id == payload.workspace_id, Analysis.creator_id == uid,
        Analysis.idempotency_key == key,
    ))
    if existing:
        if existing.fingerprint != fingerprint:
            raise Conflict()
        return existing
    require_analysis_capacity(db, cfg, payload.workspace_id, 1)
    analysis = enqueue_analysis(db, cfg, uid, upload, options, key, fingerprint, rid)
    db.commit()
    return analysis


def request_fingerprint(payload):
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def analysis_fingerprint(upload, options):
    return request_fingerprint([str(upload.id), upload.verified_sha256, options])


def require_analysis_capacity(db, cfg, workspace_id, count):
    per_workspace = db.scalar(select(func.count()).select_from(Analysis).where(
        Analysis.workspace_id == workspace_id, Analysis.status.in_(ACTIVE_ANALYSES),
    ))
    total = db.scalar(select(func.count()).select_from(Analysis).where(Analysis.status.in_(ACTIVE_ANALYSES)))
    if per_workspace + count > cfg.pending_analyses or total + count > cfg.global_analyses:
        raise LimitReached()
    if outbox_count(db) + count > cfg.max_backlog:
        raise BacklogFull()


def enqueue_analysis(db, cfg, uid, upload, options, key, fingerprint, rid):
    analysis = Analysis(
        id=uuid4(), workspace_id=upload.workspace_id, creator_id=uid, upload_id=upload.id,
        options=options, model_version=cfg.model_version, fingerprint=fingerprint,
        idempotency_key=key, status="pending_dispatch", stage="pending_dispatch",
    )
    db.add(analysis)
    add_event(db, "analysis.run", analysis.id, rid)
    record_event(db, rid, uid, "analysis.create", "analysis", analysis.id, workspace_id=analysis.workspace_id)
    return analysis
