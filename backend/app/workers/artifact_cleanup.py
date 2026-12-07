from datetime import timedelta

from sqlalchemy import exists, select

from app.integrations.storage import InvalidObject, StorageUnavailable
from app.models.inference import AnalysisAttempt, Artifact
from app.models.orchestration import Analysis
from app.services.orchestration import now
from app.workers.artifacts import FILES, object_prefix


def cleanup_attempts(sessions, cfg, limits, storage):
    cutoff = now() - timedelta(seconds=limits.task_seconds + limits.lease_seconds)
    with sessions() as db:
        rows = db.execute(select(AnalysisAttempt.id, AnalysisAttempt.analysis_id, Analysis.workspace_id)
                          .join(Analysis, Analysis.id == AnalysisAttempt.analysis_id).where(
            AnalysisAttempt.status.in_(("failed", "abandoned")),
            AnalysisAttempt.cleaned_at.is_(None), AnalysisAttempt.completed_at <= cutoff,
            ~exists().where(Artifact.attempt_id == AnalysisAttempt.id),
        ).order_by(AnalysisAttempt.completed_at, AnalysisAttempt.id).limit(cfg.outbox_batch)).all()
    for attempt_id, analysis_id, workspace_id in rows:
        prefix = object_prefix(workspace_id, analysis_id, attempt_id)
        try:
            for name, _ in FILES.values():
                storage.delete(prefix + name)
        except (InvalidObject, StorageUnavailable):
            continue
        with sessions.begin() as db:
            attempt = db.get(AnalysisAttempt, attempt_id, with_for_update=True)
            if attempt and attempt.status in {"failed", "abandoned"}:
                attempt.cleaned_at = now()
