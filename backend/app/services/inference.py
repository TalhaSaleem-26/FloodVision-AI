from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.models.inference import AnalysisAttempt, Artifact
from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.services.audit import record_event
from app.services.orchestration import ACTIVE_EVENTS, add_event, admission_lock, now, outbox_count

TERMINAL = ("succeeded", "failed")
MESSAGES = {
    "invalid_raster": "The raster could not be accepted for inference.",
    "input_integrity": "The verified upload could no longer be read with its stored identity.",
    "resource_limit": "The analysis exceeded a worker resource limit.",
    "model_incompatible": "The loaded model does not match this analysis.",
    "area_incompatible": "Mapped area requires a north-up EPSG:4326 raster within supported geographic bounds.",
    "geospatial_error": "The requested geospatial outputs could not be produced.",
    "artifact_integrity": "Generated artifacts did not pass integrity checks.",
    "storage_unavailable": "Private object storage was temporarily unavailable.",
    "database_unavailable": "The analysis transaction encountered a database failure.",
    "internal_error": "An unexpected inference error occurred.",
    "attempt_expired": "The inference attempt stopped reporting progress.",
    "dispatch_lost": "The queued message could no longer be recovered.",
}


@dataclass(frozen=True)
class Claim:
    id: UUID
    token: UUID
    analysis_id: UUID
    workspace_id: UUID
    actor_id: UUID
    request_id: str
    model_version: str
    object_key: str
    size_bytes: int
    sha256: str
    options: dict
    number: int
    created_at: datetime


def claim_analysis(sessions, cfg, event_id, analysis_id, worker_id):
    with sessions.begin() as db:
        analysis = db.get(Analysis, analysis_id, with_for_update=True)
        if analysis is None or analysis.status not in {"pending_dispatch", "queued"}:
            return None
        event = db.scalar(select(OutboxEvent).where(
            OutboxEvent.aggregate_id == analysis_id, OutboxEvent.kind == "analysis.run",
        ).order_by(OutboxEvent.created_at.desc(), OutboxEvent.id.desc()).limit(1))
        moment = now()
        if (event is None or event.id != event_id or event.state not in {"claimed", "published"}
                or event.next_retry_at > moment or analysis.attempts >= cfg.max_attempts):
            return None
        upload = db.get(Upload, analysis.upload_id)
        if upload is None or upload.status != "completed":
            terminal_failure(analysis, "input_integrity", moment)
            return None
        attempt = AnalysisAttempt(
            id=uuid4(), token=uuid4(), analysis_id=analysis.id, number=analysis.attempts + 1,
            worker_id=worker_id, status="active", model_version=analysis.model_version,
            started_at=moment, heartbeat_at=moment, lease_until=moment + timedelta(seconds=cfg.lease_seconds),
        )
        db.add(attempt)
        analysis.attempts = attempt.number
        analysis.status, analysis.stage = "running", "claimed"
        analysis.started_at = analysis.started_at or moment
        analysis.queued_at = analysis.queued_at or moment
        return Claim(
            attempt.id, attempt.token, analysis.id, analysis.workspace_id, analysis.creator_id,
            event.request_id, attempt.model_version, upload.sealed_key, upload.verified_size,
            upload.verified_sha256, analysis.options, attempt.number, analysis.created_at,
        )


def _owned(db, claim):
    return db.scalar(select(AnalysisAttempt).where(
        AnalysisAttempt.id == claim.id, AnalysisAttempt.analysis_id == claim.analysis_id,
        AnalysisAttempt.token == claim.token, AnalysisAttempt.status == "active",
        AnalysisAttempt.lease_until > func.clock_timestamp(),
    ).with_for_update())


def renew(sessions, cfg, claim):
    with sessions.begin() as db:
        attempt = _owned(db, claim)
        if not attempt:
            return False
        attempt.heartbeat_at = now()
        attempt.lease_until = attempt.heartbeat_at + timedelta(seconds=cfg.lease_seconds)
        return True


def _lock_pair(db, claim):
    analysis = db.get(Analysis, claim.analysis_id, with_for_update=True)
    attempt = _owned(db, claim) if analysis and analysis.status == "running" else None
    return analysis, attempt


def mark_stage(sessions, claim, stage):
    with sessions.begin() as db:
        analysis, attempt = _lock_pair(db, claim)
        if not attempt:
            return False
        analysis.stage = stage
        return True


def publish(sessions, claim, files, summary):
    with sessions.begin() as db:
        analysis, attempt = _lock_pair(db, claim)
        if not attempt:
            return False
        for item in files:
            db.add(Artifact(
                analysis_id=analysis.id, attempt_id=attempt.id, kind=item.kind,
                object_key=item.object_key(claim), filename=item.filename, media_type=item.media_type,
                size_bytes=item.size_bytes, sha256=item.sha256, model_version=claim.model_version,
            ))
        moment = now()
        attempt.status, attempt.completed_at = "succeeded", moment
        analysis.status = analysis.stage = "succeeded"
        analysis.completed_at, analysis.result_summary = moment, summary
        record_event(db, claim.request_id, claim.actor_id, "analysis.succeeded", "analysis",
                     analysis.id, workspace_id=analysis.workspace_id)
        return True


def terminal_failure(analysis, code, moment):
    analysis.status = analysis.stage = "failed"
    analysis.error_code, analysis.error_message = code, MESSAGES[code]
    analysis.completed_at = moment


def requeue(db, analysis, cfg, rid, moment):
    analysis.status, analysis.stage = "pending_dispatch", "pending_dispatch"
    event = add_event(db, "analysis.run", analysis.id, rid)
    event.next_retry_at = moment + timedelta(seconds=min(60, 2 ** analysis.attempts))


def fail(sessions, cfg, limits, claim, code, retryable):
    with sessions.begin() as db:
        admission_lock(db)
        analysis, attempt = _lock_pair(db, claim)
        if not attempt:
            return "stale"
        moment = now()
        attempt.status, attempt.completed_at = "failed", moment
        attempt.error_code, attempt.error_message = code, MESSAGES[code]
        if retryable and analysis.attempts < limits.max_attempts and outbox_count(db) < cfg.max_backlog:
            requeue(db, analysis, cfg, claim.request_id, moment)
        else:
            terminal_failure(analysis, code, moment)
        record_event(db, claim.request_id, claim.actor_id, "analysis." + analysis.status, "analysis",
                     analysis.id, workspace_id=analysis.workspace_id)
        return analysis.status


def reconcile(sessions, cfg, limits):
    moment = now()
    with sessions.begin() as db:
        admission_lock(db)
        available = cfg.max_backlog - outbox_count(db)
        stale = db.execute(select(Analysis, AnalysisAttempt).join(
            AnalysisAttempt, AnalysisAttempt.analysis_id == Analysis.id,
        ).where(
            Analysis.status == "running", AnalysisAttempt.status == "active",
            AnalysisAttempt.lease_until <= moment,
        ).order_by(AnalysisAttempt.lease_until).limit(cfg.outbox_batch)
            .with_for_update(of=Analysis, skip_locked=True)).all()
        for analysis, earlier_attempt in stale:
            attempt = db.scalar(select(AnalysisAttempt).where(
                AnalysisAttempt.id == earlier_attempt.id,
                AnalysisAttempt.status == "active", AnalysisAttempt.lease_until <= moment,
            ).with_for_update().execution_options(populate_existing=True))
            if attempt is None:
                continue
            if analysis.attempts < limits.max_attempts and available <= 0:
                continue
            attempt.status, attempt.completed_at = "abandoned", moment
            attempt.error_code, attempt.error_message = "attempt_expired", MESSAGES["attempt_expired"]
            rid = uuid4().hex
            if analysis.attempts < limits.max_attempts:
                requeue(db, analysis, cfg, rid, moment)
                available -= 1
            else:
                terminal_failure(analysis, "attempt_expired", moment)
            record_event(db, rid, analysis.creator_id, "analysis." + analysis.status, "analysis",
                         analysis.id, workspace_id=analysis.workspace_id)

        if available <= 0:
            return
        cutoff = moment - timedelta(seconds=limits.queued_recovery_seconds)
        queued = db.scalars(select(Analysis).where(
            Analysis.status == "queued", Analysis.queued_at <= cutoff,
            ~exists().where(
                OutboxEvent.aggregate_id == Analysis.id, OutboxEvent.kind == "analysis.run",
                OutboxEvent.state.in_(ACTIVE_EVENTS),
            ),
        ).order_by(Analysis.queued_at, Analysis.id).limit(min(available, cfg.outbox_batch))
            .with_for_update(skip_locked=True))
        for analysis in queued:
            deliveries = db.scalar(select(func.count()).select_from(OutboxEvent).where(
                OutboxEvent.aggregate_id == analysis.id, OutboxEvent.kind == "analysis.run",
            ))
            if deliveries >= cfg.retry_limit + limits.max_attempts:
                terminal_failure(analysis, "dispatch_lost", moment)
            else:
                requeue(db, analysis, cfg, uuid4().hex, moment)
