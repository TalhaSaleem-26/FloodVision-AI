import base64
import json
import os
from datetime import timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import httpx
import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.orchestration import OrchestrationSettings
from app.database.config import PersistenceSettings
from app.main import create_app
from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.services.orchestration import now
from app.workers.broker import Broker, queue_name
from app.workers.outbox import acknowledge, claim_event, dispatch
from app.workers.verification import cleanup_uploads, recover_uploads, verify_upload
from test_postgres import ORIGIN, parallel, sign_in

pytestmark = pytest.mark.postgres
WORK = "/api/v1/workspaces"
ANALYSES = "/api/v1/analyses"
FIXTURE = b"II\x2a\x00synthetic-not-a-validated-SAR-raster"


@pytest.fixture
def orchestration(migrated):
    if os.environ.get("PHASE454_TEST_ENABLED") != "1":
        pytest.skip("Select disposable Phase 45.4 storage and Redis before running orchestration tests")
    cfg = OrchestrationSettings(
        s3_bucket=os.environ["PHASE454_TEST_S3_BUCKET"],
        s3_endpoint=os.environ["PHASE454_TEST_S3_ENDPOINT"], s3_addressing="path",
        s3_access_key=os.environ["PHASE454_TEST_S3_ACCESS_KEY"],
        s3_secret_key=os.environ["PHASE454_TEST_S3_SECRET_KEY"],
        redis_url=os.environ["PHASE454_TEST_REDIS_URL"],
        pending_uploads=2, pending_analyses=2, max_backlog=20, verification_seconds=10,
        queue_namespace=f"test-{uuid4().hex[:18]}",
    )
    assert cfg.s3_bucket == "floodvision-test"
    app = create_app(Settings(environment="test", health_timeout_seconds=2), PersistenceSettings(
        database_url=migrated, auth_signing_key="synthetic test signing key with at least 32 bytes",
        auth_origin=ORIGIN, auth_cookie_secure=False,
    ), cfg)
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, app.state.database.sessions, app.state.storage, cfg


def workspace(client):
    _, headers, _ = sign_in(client)
    response = client.post(WORK, headers=headers, json={"name": "Synthetic orchestration workspace"})
    assert response.status_code == 201
    return response.json()["id"], headers


def initialize(client, wid, headers, data=FIXTURE, **overrides):
    return client.post(f"{WORK}/{wid}/uploads", headers=headers, json={
        "filename": "synthetic.tif", "content_type": "image/tiff",
        "size": len(data), "sha256": sha256(data).hexdigest(), **overrides,
    })


def transfer(target, data=FIXTURE):
    with httpx.Client(trust_env=False, timeout=5) as client:
        response = client.put(target["url"], headers=target["headers"], content=data)
        assert response.status_code == 200


def verify(client, sessions, storage, cfg, upload_id, headers):
    result = client.post(f"/api/v1/uploads/{upload_id}/complete", headers=headers)
    assert result.status_code == 202 and result.json()["status"] == "verifying"
    with sessions() as db:
        event = db.scalar(select(OutboxEvent).where(
            OutboxEvent.aggregate_id == UUID(upload_id), OutboxEvent.kind == "upload.verify",
        ))
    status = verify_upload(sessions, cfg, storage, event_id=str(event.id), **event.payload)
    assert verify_upload(sessions, cfg, storage, event_id=str(event.id), **event.payload) == "ignored"
    # The direct consumer invocation models a delivery with a durable publication acknowledgement.
    with sessions.begin() as db:
        db.get(OutboxEvent, event.id).state = "published"
    return status


def completed_upload(client, sessions, storage, cfg, wid, headers):
    result = initialize(client, wid, headers)
    assert result.status_code == 201
    target = result.json()
    transfer(target)
    upload_id = target["upload"]["id"]
    assert verify(client, sessions, storage, cfg, upload_id, headers) == "completed"
    return upload_id, target


def test_batch_concurrent_replay_and_authorized_history(orchestration):
    client, sessions, storage, cfg = orchestration
    wid, owner_headers = workspace(client)
    viewer, viewer_headers, _ = sign_in(client)
    member_path = f"{WORK}/{wid}/members"
    assert client.post(member_path, headers=owner_headers, json={"user_id": viewer["id"], "role": "viewer"}).status_code == 201
    other, other_headers = workspace(client)
    upload_ids = [completed_upload(client, sessions, storage, cfg, wid, owner_headers)[0] for _ in range(2)]
    other_upload = completed_upload(client, sessions, storage, cfg, other, other_headers)[0]
    path = f"{WORK}/{wid}/batches"
    headers = {**owner_headers, "Idempotency-Key": uuid4().hex}
    payload = {"upload_ids": upload_ids}
    assert client.post(path, headers={**viewer_headers, "Idempotency-Key": uuid4().hex}, json=payload).status_code == 403
    assert client.post(path, headers=headers, json={"upload_ids": [upload_ids[0], other_upload]}).status_code == 404
    assert client.post(path, headers=headers, json={"upload_ids": [upload_ids[0]] * 2}).status_code == 422
    responses = parallel(*(lambda: client.post(path, headers=headers, json=payload) for _ in range(2)))
    assert [response.status_code for response in responses] == [202, 202]
    batch = responses[0].json()
    assert batch == responses[1].json()
    assert batch["status"] == "pending"
    assert [item["upload_id"] for item in batch["children"]] == upload_ids
    assert client.post(path, headers=headers, json={"upload_ids": upload_ids[::-1]}).status_code == 409
    assert client.post(path, headers={**headers, "Idempotency-Key": uuid4().hex}, json=payload).status_code == 429
    detail = f"{path}/{batch['id']}"
    assert client.get(detail, headers=viewer_headers).json() == batch
    assert client.get(detail, headers=other_headers).status_code == 404
    assert client.get(f"{WORK}/{other}/batches/{batch['id']}", headers=other_headers).status_code == 404
    ids = [UUID(item["analysis_id"]) for item in batch["children"]]
    with sessions.begin() as db:
        jobs = list(db.scalars(select(Analysis).where(Analysis.workspace_id == UUID(wid))))
        assert {item.id for item in jobs} == set(ids)
        events = list(db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_id.in_(ids))))
        assert len(events) == 2 and {item.kind for item in events} == {"analysis.run"}
        for event in events:
            event.state = "published"
        db.get(Analysis, ids[0]).status = "succeeded"
        failed = db.get(Analysis, ids[1])
        failed.status, failed.error_code, failed.completed_at = "failed", "dispatch_lost", now()
    history = client.get(path, headers=owner_headers).json()
    assert len(history["items"]) == 1 and history["next_offset"] is None
    assert history["items"][0]["status"] == "partially_failed"
    assert history["items"][0]["counts"]["failed"] == 1
    exported = client.get(detail + "/summary.csv", headers=viewer_headers)
    assert exported.status_code == 200 and exported.headers["cache-control"] == "private, no-store"
    assert all(str(item) in exported.text for item in ids)
    assert client.get(detail + "/summary.csv", headers=other_headers).status_code == 404
    assert client.get(detail, headers=viewer_headers).json()["children"][1]["can_retry"] is True
    retry_path = f"{detail}/analyses/{ids[1]}/retry"
    assert client.post(retry_path, headers=viewer_headers).status_code == 403
    assert client.post(f"{detail}/analyses/{ids[0]}/retry", headers=owner_headers).status_code == 409
    retries = parallel(*(lambda: client.post(retry_path, headers=owner_headers) for _ in range(2)))
    assert all(reply.status_code == 202 for reply in retries)
    assert all(reply.json()["children"][1]["analysis_id"] == str(ids[1]) for reply in retries)
    assert all(reply.json()["children"][1]["can_retry"] is False for reply in retries)
    with sessions.begin() as db:
        events = list(db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_id == ids[1])))
        assert sorted(event.state for event in events) == ["pending", "published"]
        for event in events:
            event.state = "published"
        db.get(Analysis, ids[1]).status = "failed"
    assert client.delete(f"{member_path}/{viewer['id']}", headers=owner_headers).status_code == 204
    assert client.get(detail, headers=viewer_headers).status_code == 404


def test_upload_integrity_private_sealed_objects_and_workspace_permissions(orchestration):
    client, sessions, storage, cfg = orchestration
    wid, headers = workspace(client)
    outsider, outsider_headers, _ = sign_in(client)
    for invalid in ({"filename": "../bad.tif"}, {"sha256": "invalid"}, {"size": 0}):
        assert initialize(client, wid, headers, **invalid).status_code == 422
    assert initialize(client, wid, headers, size=cfg.upload_bytes + 1).status_code == 422
    assert initialize(client, wid, outsider_headers).status_code == 404
    restricted = initialize(client, wid, headers)
    assert restricted.status_code == 201
    target = restricted.json()
    with httpx.Client(trust_env=False, timeout=5) as raw:
        wrong_body = b"x" * (len(FIXTURE) + 1)
        refused = raw.put(target["url"], headers={**target["headers"], "Content-Length": str(len(wrong_body))},
                          content=wrong_body)
        assert refused.status_code in {400, 403}
    transfer(target)
    upload_id = target["upload"]["id"]
    responses = parallel(*(
        lambda: client.post(f"/api/v1/uploads/{upload_id}/complete", headers=headers) for _ in range(2)
    ))
    assert [item.status_code for item in responses] == [202, 202]
    with sessions() as db:
        events = list(db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_id == UUID(upload_id))))
        upload = db.get(Upload, UUID(upload_id))
    assert len(events) == 1
    event = events[0]
    assert verify_upload(sessions, cfg, storage, event_id=str(event.id), **event.payload) == "completed"
    with sessions.begin() as db:
        db.get(OutboxEvent, event.id).state = "published"
    # The still-valid client target can replace staging, but cannot change the sealed object.
    transfer(target, b"x" * len(FIXTURE))
    with storage.stream(upload.sealed_key) as (size, body):
        assert size == len(FIXTURE) and body.read() == FIXTURE
    with pytest.raises(ClientError) as error:
        storage.client.put_object(Bucket=cfg.s3_bucket, Key=upload.sealed_key, Body=b"overwrite", IfNoneMatch="*")
    assert error.value.response["ResponseMetadata"]["HTTPStatusCode"] in {409, 412}
    with httpx.Client(trust_env=False, timeout=4) as raw:
        assert raw.get(f"{cfg.s3_endpoint}/{cfg.s3_bucket}/{upload.sealed_key}").status_code in {401, 403}
        assert raw.get(storage.download_url(upload.sealed_key)).content == FIXTURE
    view = client.get(f"/api/v1/uploads/{upload_id}", headers=headers)
    assert view.json()["verified_sha256"] == sha256(FIXTURE).hexdigest()
    assert "sealed_key" not in view.json()
    assert client.post(f"/api/v1/uploads/{upload_id}/complete", headers=headers).json()["status"] == "completed"
    assert client.get(f"/api/v1/uploads/{upload_id}", headers=outsider_headers).status_code == 404
    assert client.post(f"{WORK}/{wid}/members", headers=headers,
                       json={"user_id": outsider["id"], "role": "viewer"}).status_code == 201
    assert client.get(f"{WORK}/{wid}/uploads", headers=outsider_headers).status_code == 200
    assert initialize(client, wid, outsider_headers).status_code == 403
    assert client.post(f"/api/v1/uploads/{upload_id}/complete", headers=outsider_headers).status_code == 403
    assert client.post(ANALYSES, headers={**outsider_headers, "Idempotency-Key": "viewer"},
                       json={"workspace_id": wid, "upload_id": upload_id}).status_code == 403


def test_upload_failures_and_quota_release(orchestration):
    client, sessions, storage, cfg = orchestration
    wid, headers = workspace(client)
    first, second = (initialize(client, wid, headers).json() for _ in range(2))
    assert initialize(client, wid, headers).status_code == 429
    missing = first["upload"]["id"]
    assert verify(client, sessions, storage, cfg, missing, headers) == "failed"
    assert client.get(f"/api/v1/uploads/{missing}", headers=headers).json()["error_code"] == "object_missing"
    transfer(second, b"x" * len(FIXTURE))
    mismatch = second["upload"]["id"]
    assert verify(client, sessions, storage, cfg, mismatch, headers) == "failed"
    assert client.get(f"/api/v1/uploads/{mismatch}", headers=headers).json()["error_code"] == "digest_mismatch"
    wrong_size = initialize(client, wid, headers).json()
    wrong_id = wrong_size["upload"]["id"]
    with sessions() as db:
        raw_key = db.get(Upload, UUID(wrong_id)).staging_key
    storage.client.put_object(Bucket=cfg.s3_bucket, Key=raw_key, Body=b"short")
    assert verify(client, sessions, storage, cfg, wrong_id, headers) == "failed"
    assert client.get(f"/api/v1/uploads/{wrong_id}", headers=headers).json()["error_code"] == "size_mismatch"
    expiring = initialize(client, wid, headers).json()
    pending = UUID(expiring["upload"]["id"])
    transfer(expiring)
    with sessions.begin() as db:
        row = db.get(Upload, pending)
        row.expires_at = now() - timedelta(minutes=5)
        key = row.staging_key
    assert client.post(f"/api/v1/uploads/{pending}/complete", headers=headers).status_code == 409
    cleanup_uploads(sessions, cfg, storage)
    assert client.get(f"/api/v1/uploads/{pending}", headers=headers).json()["status"] == "expired"
    from app.integrations.storage import InvalidObject
    with pytest.raises(InvalidObject):
        storage.inspect(key)
    assert initialize(client, wid, headers).status_code == 201


def test_analysis_idempotency_outbox_routing_and_terminal_safety(orchestration):
    client, sessions, storage, cfg = orchestration
    wid, headers = workspace(client)
    outside, other_headers = workspace(client)
    pending = initialize(client, wid, headers).json()["upload"]["id"]
    request_headers = {**headers, "Idempotency-Key": "same-analysis"}
    assert client.post(ANALYSES, headers=request_headers, json={"workspace_id": wid, "upload_id": pending}).status_code == 409
    upload, _ = completed_upload(client, sessions, storage, cfg, wid, headers)
    data = {"workspace_id": wid, "upload_id": upload}
    assert client.post(ANALYSES, headers=headers, json=data).status_code == 422
    assert client.post(ANALYSES, headers={**other_headers, "Idempotency-Key": "other"},
                       json={**data, "workspace_id": outside}).status_code == 404
    responses = parallel(*(lambda: client.post(ANALYSES, headers=request_headers, json=data) for _ in range(2)))
    assert [r.status_code for r in responses] == [202, 202]
    aid = responses[0].json()["id"]
    assert responses[1].json()["id"] == aid
    assert responses[0].json()["status"] == "pending_dispatch"
    assert client.post(ANALYSES, headers=request_headers,
                       json={**data, "options": {"export_vectors": True}}).status_code == 409
    assert client.get(f"{ANALYSES}/{aid}", headers=other_headers).status_code == 404
    with sessions() as db:
        rows = list(db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_id == UUID(aid))))
        assert len(rows) == 1 and rows[0].state == "pending"
    broker = Broker(cfg)
    redis = cfg.redis_client()
    queue = queue_name(cfg, "analysis.run")
    assert redis.llen(queue) == 0
    event = claim_event(sessions, cfg)
    assert event.aggregate_id == UUID(aid)
    broker.publish(event)
    # Simulate losing the acknowledgment after real broker publication.
    with sessions.begin() as db:
        db.get(OutboxEvent, event.id).lease_until = now() - timedelta(seconds=1)
    assert dispatch(sessions, cfg, broker) == 1
    assert acknowledge(sessions, cfg, event, True) == "stale"
    assert redis.llen(queue) == 2
    message = json.loads(redis.lindex(queue, 0))
    assert message["headers"]["task"] == "floodvision.analysis.run.v1"
    args, kwargs, _ = json.loads(base64.b64decode(message["body"]))
    assert args == [] and kwargs == {"version": 1, "aggregate_id": aid, "event_id": str(event.id)}
    assert client.get(f"{ANALYSES}/{aid}", headers=headers).json()["status"] == "queued"
    with sessions.begin() as db:
        db.get(Analysis, UUID(aid)).status = "failed"
        row = db.get(OutboxEvent, event.id)
        row.state, row.next_retry_at = "pending", now()
    dispatch(sessions, cfg, broker)
    assert client.get(f"{ANALYSES}/{aid}", headers=headers).json()["status"] == "failed"
    for key in ("queued-1", "queued-2", "queued-3"):
        response = client.post(ANALYSES, headers={**headers, "Idempotency-Key": key}, json=data)
        assert response.status_code == (429 if key == "queued-3" else 202)
    page = client.get(f"{ANALYSES}?workspace_id={wid}&limit=1", headers=headers).json()
    assert len(page["items"]) == page["next_offset"] == 1
    assert client.get(f"{ANALYSES}?workspace_id={wid}", headers=other_headers).status_code == 404
    redis.close()
    # Clear only these newly admitted test events to isolate later dispatcher checks.
    with sessions.begin() as db:
        for row in db.scalars(select(OutboxEvent).join(Analysis, Analysis.id == OutboxEvent.aggregate_id)
                              .where(Analysis.workspace_id == UUID(wid))):
            row.state = "published"


def test_outbox_broker_outage_recovery_and_admission_backlog(orchestration):
    client, sessions, storage, cfg = orchestration
    wid, headers = workspace(client)
    upload_id, _ = completed_upload(client, sessions, storage, cfg, wid, headers)
    from pydantic import SecretStr
    unavailable = cfg.model_copy(update={"redis_url": SecretStr("redis://127.0.0.1:1/0"), "io_timeout": 0.1})
    from app.api.v1.orchestration import orchestration_state
    client.app.dependency_overrides[orchestration_state] = lambda: cfg.model_copy(update={"max_backlog": 1})
    try:
        data = {"workspace_id": wid, "upload_id": upload_id}
        valid = client.post(ANALYSES, headers={**headers, "Idempotency-Key": "accepted"}, json=data)
        assert valid.status_code == 202
        blocked = client.post(ANALYSES, headers={**headers, "Idempotency-Key": "blocked"}, json=data)
        assert blocked.status_code == 503 and blocked.json()["code"] == "backlog_full"
    finally:
        client.app.dependency_overrides.pop(orchestration_state)
    queued = UUID(valid.json()["id"])
    assert dispatch(sessions, unavailable, Broker(unavailable)) == 1
    with sessions.begin() as db:
        row = db.scalar(select(OutboxEvent).where(OutboxEvent.aggregate_id == queued))
        assert row.state == "pending" and row.attempts == 1 and row.next_retry_at > now()
        assert row.error_code == "broker_unavailable"
        row.next_retry_at = now() - timedelta(seconds=1)
    assert dispatch(sessions, cfg, Broker(cfg)) == 1
    assert client.get(f"{ANALYSES}/{queued}", headers=headers).json()["status"] == "queued"
    assert client.get("/health/ready").json()["checks"]["redis"] == "healthy"


def test_worker_recovery_and_dispatcher_claim_contention(orchestration):
    client, sessions, storage, cfg = orchestration
    wid, headers = workspace(client)
    target = initialize(client, wid, headers).json()
    transfer(target)
    upload_id = UUID(target["upload"]["id"])
    assert client.post(f"/api/v1/uploads/{upload_id}/complete", headers=headers).status_code == 202
    results = parallel(*(lambda: claim_event(sessions, cfg) for _ in range(2)))
    assert sum(row is not None for row in results) == 1
    event = next(row for row in results if row is not None)
    assert acknowledge(sessions, cfg, event, True) == "published"
    with sessions.begin() as db:
        db.get(Upload, upload_id).lease_until = now() - timedelta(seconds=1)
    recover_uploads(sessions, cfg)
    retry = claim_event(sessions, cfg)
    assert retry.id != event.id and retry.aggregate_id == upload_id
    assert verify_upload(sessions, cfg, storage, event_id=str(retry.id), **retry.payload) == "completed"
    assert acknowledge(sessions, cfg, retry, True) == "published"


def test_analysis_and_outbox_rollback_on_write_failure(orchestration):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError

    client, sessions, storage, cfg = orchestration
    wid, headers = workspace(client)
    upload, _ = completed_upload(client, sessions, storage, cfg, wid, headers)

    def fail_outbox(session, flush_context, instances):
        if any(isinstance(row, OutboxEvent) and row.kind == "analysis.run" for row in session.new):
            raise SQLAlchemyError("private synthetic database failure")

    event.listen(sessions, "before_flush", fail_outbox)
    try:
        result = client.post(ANALYSES, headers={**headers, "Idempotency-Key": "rollback"},
                             json={"workspace_id": wid, "upload_id": upload})
    finally:
        event.remove(sessions, "before_flush", fail_outbox)
    assert result.status_code == 503
    assert result.json()["code"] == "database_unavailable" and "private" not in result.text
    with sessions() as db:
        assert db.scalar(select(Analysis.id).where(Analysis.workspace_id == UUID(wid))) is None
        assert db.scalar(select(OutboxEvent.id).where(OutboxEvent.request_id == result.headers["X-Request-ID"])) is None


def test_outbox_exhaustion_is_terminal(orchestration):
    from pydantic import SecretStr

    client, sessions, storage, cfg = orchestration
    wid, headers = workspace(client)
    upload, _ = completed_upload(client, sessions, storage, cfg, wid, headers)
    response = client.post(ANALYSES, headers={**headers, "Idempotency-Key": "exhausted"},
                           json={"workspace_id": wid, "upload_id": upload})
    assert response.status_code == 202
    failed_broker = cfg.model_copy(update={
        "retry_limit": 1, "redis_url": SecretStr("redis://127.0.0.1:1/0"), "io_timeout": 0.1,
    })
    assert dispatch(sessions, failed_broker, Broker(failed_broker)) == 1
    aid = response.json()["id"]
    job = client.get(f"{ANALYSES}/{aid}", headers=headers).json()
    assert job["status"] == "failed" and job["error_code"] == "dispatch_exhausted"
    assert dispatch(sessions, cfg, Broker(cfg)) == 0
