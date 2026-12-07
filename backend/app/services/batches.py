from uuid import UUID, uuid4

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.orchestration import OrchestrationSettings
from app.models.orchestration import Analysis, AnalysisBatch, AnalysisBatchChild, Upload
from app.schemas.batches import BatchChildView, BatchCreate, BatchPage, BatchSummary, BatchView
from app.services import orchestration as orchestration
from app.services.analysis_summary import Counts
from app.services.audit import record_event
from app.services.inference import requeue
from app.services.workspaces import NotFound

DISPATCH_FAILURES = {"dispatch_exhausted", "dispatch_lost"}


def file_limit(cfg: OrchestrationSettings) -> int:
    return min(cfg.batch_files, cfg.pending_analyses, cfg.global_analyses, cfg.max_backlog)


def create_batch(
    db: Session, cfg: OrchestrationSettings, wid: UUID, uid: UUID, payload: BatchCreate, key: str, request_id: str,
) -> BatchView:
    orchestration.admission_lock(db)
    orchestration.workspace_access(db, wid, uid, write=True)
    options = payload.options.model_dump()
    fingerprint = orchestration.request_fingerprint([[str(item) for item in payload.upload_ids], options])
    existing = db.scalar(select(AnalysisBatch).where(
        AnalysisBatch.workspace_id == wid, AnalysisBatch.creator_id == uid, AnalysisBatch.idempotency_key == key,
    ))
    if existing:
        if existing.fingerprint != fingerprint:
            raise orchestration.Conflict()
        return batch_view(db, existing)
    if len(payload.upload_ids) > file_limit(cfg):
        raise orchestration.LimitReached()
    uploads = {item.id: item for item in db.scalars(select(Upload).where(
        Upload.workspace_id == wid, Upload.id.in_(payload.upload_ids),
    ))}
    if len(uploads) != len(payload.upload_ids):
        raise NotFound()
    if any(item.status != "completed" for item in uploads.values()):
        raise orchestration.Conflict()
    orchestration.require_analysis_capacity(db, cfg, wid, len(uploads))
    batch = AnalysisBatch(id=uuid4(), workspace_id=wid, creator_id=uid, idempotency_key=key, fingerprint=fingerprint)
    db.add(batch)
    children = []
    for position, upload_id in enumerate(payload.upload_ids):
        upload = uploads[upload_id]
        analysis = orchestration.enqueue_analysis(
            db, cfg, uid, upload, options, f"batch.{batch.id.hex}.{position}",
            orchestration.analysis_fingerprint(upload, options), request_id,
        )
        children.append(AnalysisBatchChild(batch_id=batch.id, workspace_id=wid, position=position, analysis_id=analysis.id))
    db.flush()
    db.add_all(children)
    record_event(db, request_id, uid, "batch.create", "analysis_batch", batch.id, workspace_id=wid)
    db.commit()
    return batch_view(db, batch)


def summarize_batch(batch: AnalysisBatch, counts: Counts) -> BatchSummary:
    total = sum(counts.model_dump().values())
    if counts.pending_dispatch + counts.queued == total:
        status = "pending"
    elif counts.succeeded + counts.failed < total:
        status = "running"
    elif counts.succeeded == total:
        status = "succeeded"
    elif counts.failed == total:
        status = "failed"
    else:
        status = "partially_failed"
    return BatchSummary(id=batch.id, workspace_id=batch.workspace_id, created_at=batch.created_at,
                        counts=counts, total=total, status=status)


def child_analyses():
    return and_(Analysis.id == AnalysisBatchChild.analysis_id, Analysis.workspace_id == AnalysisBatchChild.workspace_id)


def batch_view(db: Session, batch: AnalysisBatch) -> BatchView:
    rows = db.execute(
        select(Analysis, Upload.filename, AnalysisBatchChild.retried_at)
        .select_from(AnalysisBatchChild).join(Analysis, child_analyses())
        .join(Upload, and_(Upload.id == Analysis.upload_id, Upload.workspace_id == Analysis.workspace_id))
        .where(AnalysisBatchChild.batch_id == batch.id, AnalysisBatchChild.workspace_id == batch.workspace_id)
        .order_by(AnalysisBatchChild.position)
    )
    children = [
        BatchChildView(analysis_id=analysis.id, upload_id=analysis.upload_id, filename=filename,
                       status=analysis.status, error_code=analysis.error_code, can_retry=retry_eligible(analysis, retried_at))
        for analysis, filename, retried_at in rows
    ]
    counts = Counts(**{status: sum(item.status == status for item in children) for status in Counts.model_fields})
    return BatchView(**summarize_batch(batch, counts).model_dump(), children=children)


def retry_eligible(analysis: Analysis, retried_at) -> bool:
    return (retried_at is None and analysis.status == "failed" and analysis.started_at is None
            and analysis.attempts == 0 and analysis.error_code in DISPATCH_FAILURES)


def retry_child(db, cfg, wid, uid, batch_id, analysis_id, request_id) -> BatchView:
    orchestration.admission_lock(db)
    orchestration.workspace_access(db, wid, uid, write=True)
    child = db.scalar(select(AnalysisBatchChild).where(
        AnalysisBatchChild.workspace_id == wid, AnalysisBatchChild.batch_id == batch_id,
        AnalysisBatchChild.analysis_id == analysis_id,
    ).with_for_update())
    if child is None:
        raise NotFound()
    batch = db.get(AnalysisBatch, batch_id)
    if child.retried_at is not None:
        return batch_view(db, batch)
    analysis = db.get(Analysis, analysis_id, with_for_update=True)
    if not retry_eligible(analysis, child.retried_at):
        raise orchestration.Conflict()
    orchestration.require_analysis_capacity(db, cfg, wid, 1)
    moment = orchestration.now()
    child.retried_at = moment
    analysis.queued_at = analysis.completed_at = None
    analysis.error_code = analysis.error_message = None
    requeue(db, analysis, cfg, request_id, moment)
    record_event(db, request_id, uid, "batch.child_retry", "analysis", analysis.id, workspace_id=wid)
    db.commit()
    return batch_view(db, batch)


def get_batch(db: Session, wid: UUID, uid: UUID, batch_id: UUID) -> BatchView:
    orchestration.workspace_access(db, wid, uid)
    batch = db.scalar(select(AnalysisBatch).where(AnalysisBatch.id == batch_id, AnalysisBatch.workspace_id == wid))
    if batch is None:
        raise NotFound()
    return batch_view(db, batch)


def list_batches(db: Session, cfg: OrchestrationSettings, wid: UUID, uid: UUID, limit: int, offset: int) -> BatchPage:
    orchestration.workspace_access(db, wid, uid)
    batches = list(db.scalars(select(AnalysisBatch).where(AnalysisBatch.workspace_id == wid)
                             .order_by(AnalysisBatch.created_at.desc(), AnalysisBatch.id.desc()).offset(offset).limit(limit + 1)))
    visible = batches[:limit]
    state_rows = db.execute(
        select(AnalysisBatchChild.batch_id, Analysis.status, func.count()).join(Analysis, child_analyses())
        .where(AnalysisBatchChild.workspace_id == wid, AnalysisBatchChild.batch_id.in_([batch.id for batch in visible]))
        .group_by(AnalysisBatchChild.batch_id, Analysis.status)
    )
    counts = {batch.id: {} for batch in visible}
    for batch_id, status, count in state_rows:
        counts[batch_id][status] = count
    return BatchPage(items=[summarize_batch(batch, Counts(**counts[batch.id])) for batch in visible],
                     next_offset=offset + limit if len(batches) > limit and offset + limit <= 10000 else None,
                     file_limit=file_limit(cfg))
