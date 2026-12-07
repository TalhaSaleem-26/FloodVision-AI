from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.inference import InferenceSettings
from app.models.inference import AnalysisAttempt, Artifact
from app.models.orchestration import Analysis, OutboxEvent
from app.services import inference as state
from app.services.orchestration import now
from app.workers.artifact_cleanup import cleanup_attempts
from app.workers.artifacts import VerifiedArtifact, object_prefix
from app.workers.outbox import acknowledge, claim_event
from test_orchestration import ANALYSES, completed_upload, orchestration, workspace
from test_postgres import parallel

pytestmark = pytest.mark.postgres


def admitted(setup):
    client, sessions, storage, cfg = setup
    wid, headers = workspace(client)
    upload, _ = completed_upload(client, sessions, storage, cfg, wid, headers)
    response = client.post(ANALYSES, headers={**headers, "Idempotency-Key": uuid4().hex},
                           json={"workspace_id": wid, "upload_id": upload})
    assert response.status_code == 202
    aid = UUID(response.json()["id"])
    claim = claim_event(sessions, cfg)
    assert claim.aggregate_id == aid
    assert acknowledge(sessions, cfg, claim, True) == "published"
    return aid, claim.id, headers


def test_attempt_lease_concurrent_claim_and_recovery(orchestration):
    client, sessions, _, cfg = orchestration
    limits = InferenceSettings(max_attempts=2)
    aid, event_id, headers = admitted(orchestration)
    claims = parallel(*(
        lambda: state.claim_analysis(sessions, limits, event_id, aid, "synthetic-worker") for _ in range(2)
    ))
    assert sum(item is not None for item in claims) == 1
    active = next(item for item in claims if item)
    with sessions() as db:
        earlier = db.get(AnalysisAttempt, active.id).lease_until
    assert state.renew(sessions, limits, active)
    assert state.mark_stage(sessions, active, "processing")
    with sessions.begin() as db:
        row = db.get(AnalysisAttempt, active.id)
        assert row.lease_until > earlier
        row.lease_until = now() - timedelta(seconds=1)
    assert not state.renew(sessions, limits, active)
    assert not state.publish(sessions, active, [], {})
    state.reconcile(sessions, cfg, limits)
    assert client.get(f"{ANALYSES}/{aid}", headers=headers).json()["status"] == "pending_dispatch"
    with sessions.begin() as db:
        assert db.get(AnalysisAttempt, active.id).status == "abandoned"
        message = db.scalar(select(OutboxEvent).where(
            OutboxEvent.aggregate_id == aid, OutboxEvent.state == "pending",
        ))
        message.next_retry_at = now() - timedelta(seconds=1)
    new_event = claim_event(sessions, cfg)
    assert new_event.id != event_id
    assert state.claim_analysis(sessions, limits, event_id, aid, "old-worker") is None
    current = state.claim_analysis(sessions, limits, new_event.id, aid, "new-worker")
    assert current.number == 2 and current.token != active.token
    assert not state.publish(sessions, active, [], {})
    assert state.fail(sessions, cfg, limits, current, "storage_unavailable", True) == "failed"
    assert acknowledge(sessions, cfg, new_event, True) == "published"
    assert client.get(f"{ANALYSES}/{aid}", headers=headers).json()["status"] == "failed"
    assert state.claim_analysis(sessions, limits, new_event.id, aid, "duplicate") is None
    assert client.get(f"{ANALYSES}/{aid}/artifacts", headers=headers).json() == []


def test_publication_rollback_and_orphan_cleanup(orchestration):
    client, sessions, storage, cfg = orchestration
    limits = InferenceSettings()
    aid, event_id, headers = admitted(orchestration)
    claim = state.claim_analysis(sessions, limits, event_id, aid, "test-worker")
    artifact = VerifiedArtifact("manifest", Path("unused"), "manifest.json", "application/json", 2, "a" * 64)
    key = object_prefix(claim.workspace_id, aid, claim.id) + artifact.filename
    storage.client.put_object(Bucket=cfg.s3_bucket, Key=key, Body=b"{}")

    def fail_commit(session, flush_context, instances):
        if any(isinstance(row, Artifact) for row in session.new):
            raise SQLAlchemyError("synthetic publication commit failure")

    event.listen(sessions, "before_flush", fail_commit)
    try:
        with pytest.raises(SQLAlchemyError):
            state.publish(sessions, claim, [artifact], {"test": True})
    finally:
        event.remove(sessions, "before_flush", fail_commit)
    with sessions() as db:
        assert db.get(Analysis, aid).status == "running"
        assert db.scalar(select(Artifact).where(Artifact.analysis_id == aid)) is None
    assert client.get(f"{ANALYSES}/{aid}/artifacts", headers=headers).json() == []
    assert state.fail(sessions, cfg, limits, claim, "artifact_integrity", False) == "failed"
    with sessions.begin() as db:
        db.get(AnalysisAttempt, claim.id).completed_at = now() - timedelta(hours=1)
    cleanup_attempts(sessions, cfg, limits, storage)
    from app.integrations.storage import InvalidObject
    with pytest.raises(InvalidObject):
        storage.inspect(key)
    with sessions() as db:
        assert db.get(AnalysisAttempt, claim.id).cleaned_at is not None


def test_queued_message_recovery_uses_new_outbox_event(orchestration):
    client, sessions, _, cfg = orchestration
    limits = InferenceSettings()
    aid, old_event, headers = admitted(orchestration)
    with sessions.begin() as db:
        db.get(Analysis, aid).queued_at = now() - timedelta(hours=1)
    state.reconcile(sessions, cfg, limits)
    assert client.get(f"{ANALYSES}/{aid}", headers=headers).json()["status"] == "pending_dispatch"
    assert state.claim_analysis(sessions, limits, old_event, aid, "old-worker") is None
    with sessions.begin() as db:
        row = db.scalar(select(OutboxEvent).where(
            OutboxEvent.aggregate_id == aid, OutboxEvent.state == "pending",
        ))
        assert row.id != old_event
        row.next_retry_at = now() - timedelta(seconds=1)
    current = claim_event(sessions, cfg)
    job = state.claim_analysis(sessions, limits, current.id, aid, "new-worker")
    assert job.number == 1
    assert state.fail(sessions, cfg, limits, job, "invalid_raster", False) == "failed"
    assert acknowledge(sessions, cfg, current, True) == "published"
