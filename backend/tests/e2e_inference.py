"""Run the real inference workflow against an explicitly isolated local Compose project."""

import base64
import json
import os
import socket
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from uuid import UUID, uuid4

import httpx
import uvicorn
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url

from app.core.orchestration import OrchestrationSettings
from app.database.config import PersistenceSettings
from app.main import create_app
from app.models.inference import AnalysisAttempt
from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.workers.broker import Broker, queue_name
from app.workers.runner import resources

ORIGIN = "http://127.0.0.1:8015"
API = "/api/v1"
PASSWORD = "Synthetic inference verification password"


def poll(operation, timeout=45):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        try:
            result = operation()
            if result:
                return result
        except httpx.TransportError:
            pass
        sleep(0.2)
    raise AssertionError("The local inference workflow exceeded its polling deadline.")


def dispatcher():
    subprocess.run([sys.executable, "-B", "-m", "app.workers.runner", "--once"], check=True, timeout=25)


def account(client):
    data = {"email": f"test-{uuid4().hex}@example.com", "password": PASSWORD}
    assert client.post(API + "/auth/register", json={**data, "display_name": "Inference test"}).status_code == 201
    result = client.post(API + "/auth/token", json=data, headers={"Origin": ORIGIN})
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def verified_upload(client, headers, workspace, content):
    response = client.post(f"{API}/workspaces/{workspace}/uploads", headers=headers, json={
        "filename": "synthetic.tif", "content_type": "image/tiff",
        "size": len(content), "sha256": sha256(content).hexdigest(),
    })
    assert response.status_code == 201
    target = response.json()
    assert client.put(target["url"], headers=target["headers"], content=content).status_code == 200
    upload = target["upload"]["id"]
    path = f"{API}/uploads/{upload}"
    assert client.post(path + "/complete", headers=headers).status_code == 202
    dispatcher()
    def status():
        item = client.get(path, headers=headers).json()
        return item if item["status"] in {"completed", "failed"} else None
    assert poll(status)["status"] == "completed"
    return upload


def admit(client, headers, workspace, upload, options):
    response = client.post(f"{API}/analyses", headers={**headers, "Idempotency-Key": uuid4().hex},
                           json={"workspace_id": workspace, "upload_id": upload, "options": options})
    assert response.status_code == 202
    return response.json()["id"]


def terminal(client, headers, aid):
    def status():
        item = client.get(f"{API}/analyses/{aid}", headers=headers).json()
        return item if item["status"] in {"succeeded", "failed"} else None
    return poll(status)


def run(client, cfg, fixture, compose):
    assert poll(lambda: client.get("/health/ready")).status_code == 200
    headers, outsider = account(client), account(client)
    ws = client.post(API + "/workspaces", headers=headers, json={"name": "Synthetic inference verification"})
    assert ws.status_code == 201
    workspace = ws.json()["id"]
    files = {key: base64.b64decode(value) for key, value in fixture["fixtures"].items()}
    verified = verified_upload(client, headers, workspace, files["valid"])
    admission_started = monotonic()
    aid = admit(client, headers, workspace, verified, {"export_vectors": True})
    dispatcher()
    job = terminal(client, headers, aid)
    observed_ms = round((monotonic() - admission_started) * 1000, 2)
    if job["status"] != "succeeded":
        raise AssertionError("Actual inference failed with " + str(job["error_code"]))
    summary = job["result_summary"]
    assert summary["scientific_validation"] == "accepted_structure"
    assert summary["model"]["threshold"] == 0.5
    assert summary["statistics"] == fixture["statistics"]
    assert summary["area_analytics"] == fixture["area"]
    assert summary["tiling"]["total_tiles"] > 1
    path = f"{API}/analyses/{aid}/artifacts"
    artifacts = client.get(path, headers=headers).json()
    assert len(artifacts) >= 5
    for artifact in artifacts:
        item = client.get(f"{path}/{artifact['id']}/download", headers=headers)
        assert item.status_code == 200
        data = client.get(item.json()["url"])
        assert data.status_code == 200
        assert len(data.content) == artifact["size_bytes"]
        assert sha256(data.content).hexdigest() == artifact["sha256"]
        if artifact["kind"] in fixture["direct"]:
            assert artifact["sha256"] == fixture["direct"][artifact["kind"]]
    assert client.get(path, headers=outsider).status_code == 404
    assert client.get(f"{path}/{artifacts[0]['id']}/download", headers=outsider).status_code == 404
    with resources(cfg) as (sessions, _):
        with sessions() as db:
            assert db.scalar(text("SELECT current_database()")) == "floodvision_dev"
            assert db.get(Analysis, UUID(aid)).status == "succeeded"
            event = db.scalar(select(OutboxEvent).where(OutboxEvent.aggregate_id == UUID(aid)))
        Broker(cfg).publish(event)
        with cfg.redis_client() as redis:
            poll(lambda: redis.llen(queue_name(cfg, "analysis.run")) == 0)
        with sessions() as db:
            assert db.scalar(select(func.count()).select_from(AnalysisAttempt)
                             .where(AnalysisAttempt.analysis_id == UUID(aid))) == 1
    print("PASS real multi-tile CPU inference, GeoTIFF and vector artifacts, private delivery, "
          "cross-workspace denial, duplicate task, and direct byte-level raster comparison")
    print(json.dumps({
        "model": summary["model_provenance"], "timing": summary["timing"],
        "worker_timing": summary["worker_timing"], "tiling": summary["tiling"],
        "rss_kib": summary["peak_process_rss_kib"], "input_output_bytes": summary["input_and_output_bytes"],
        "client_observed_analysis_ms": observed_ms, "statistics": summary["statistics"],
        "water_area_km2": summary["area_analytics"]["water_area_km2"],
        "artifact_sizes": {item["kind"]: item["size_bytes"] for item in artifacts},
    }))

    for invalid in ("format", "bands", "order", "crs"):
        content = files.get(invalid, b"not a TIFF")
        upload = verified_upload(client, headers, workspace, content)
        bad = admit(client, headers, workspace, upload, {"export_rasters": False})
        dispatcher()
        failure = terminal(client, headers, bad)
        assert failure["status"] == "failed" and failure["error_code"] == "invalid_raster"
        assert client.get(f"{API}/analyses/{bad}/artifacts", headers=headers).json() == []

    upload = verified_upload(client, headers, workspace, files["all_invalid"])
    empty = admit(client, headers, workspace, upload, {
        "export_rasters": False, "export_vectors": False, "calculate_area": False,
    })
    dispatcher()
    blank = terminal(client, headers, empty)
    assert blank["status"] == "succeeded"
    assert blank["result_summary"]["statistics"]["valid_pixels"] == 0
    assert blank["result_summary"]["warnings"] and blank["result_summary"]["area_analytics"] is None
    assert blank["result_summary"]["model_provenance"] == summary["model_provenance"]
    assert len(client.get(f"{API}/analyses/{empty}/artifacts", headers=headers).json()) == 2
    print("PASS deterministic format/channel/order/CRS failures, all-invalid warnings, and omitted outputs")

    large = verified_upload(client, headers, workspace, files["oversized"])
    large_job = admit(client, headers, workspace, large, {"export_rasters": False})
    dispatcher()
    assert terminal(client, headers, large_job)["error_code"] == "resource_limit"

    # Fault injection in this test-only bucket. The browser has no sealed-key write grant.
    integrity = verified_upload(client, headers, workspace, files["valid"])
    with resources(cfg) as (sessions, storage):
        with sessions() as db:
            sealed = db.get(Upload, UUID(integrity)).sealed_key
        storage.client.put_object(Bucket=cfg.s3_bucket, Key=sealed, Body=b"x" * len(files["valid"]))
    integrity_job = admit(client, headers, workspace, integrity, {"export_rasters": False})
    dispatcher()
    assert terminal(client, headers, integrity_job)["error_code"] == "input_integrity"
    print("PASS real input byte-integrity rejection and raster resource-limit rejection")

    recovery = admit(client, headers, workspace, verified, {"export_rasters": False})
    subprocess.run(compose + ["stop", "storage"], check=True, timeout=25)
    try:
        dispatcher()
        def retry_reserved():
            with resources(cfg) as (sessions, _):
                with sessions() as db:
                    attempts = db.scalars(select(AnalysisAttempt).where(
                        AnalysisAttempt.analysis_id == UUID(recovery),
                    )).all()
                    return any(row.error_code == "storage_unavailable" for row in attempts)
        assert poll(retry_reserved, 35)
    finally:
        subprocess.run(compose + ["up", "-d", "--wait", "storage"], check=True, timeout=45)
    def recovered():
        dispatcher()
        item = client.get(f"{API}/analyses/{recovery}", headers=headers).json()
        return item if item["status"] in {"succeeded", "failed"} else None
    assert poll(recovered)["status"] == "succeeded"
    with resources(cfg) as (sessions, _):
        with sessions() as db:
            rows = db.scalars(select(AnalysisAttempt).where(
                AnalysisAttempt.analysis_id == UUID(recovery),
            ).order_by(AnalysisAttempt.number)).all()
            assert [row.status for row in rows] == ["failed", "succeeded"]
    print("PASS actual private storage outage followed by durable retry and successful inference")


def main():
    project = os.environ["PHASE455_PROJECT"]
    config = os.environ["PHASE455_ENV_FILE"]
    cfg = OrchestrationSettings()
    database = make_url(PersistenceSettings().database_url.get_secret_value())
    if (not project.startswith("floodvision-phase455-audit-")
            or database.host != "127.0.0.1" or database.database != "floodvision_dev"
            or cfg.queue_namespace != "floodvision-455-dev"
            or cfg.s3_endpoint != "http://127.0.0.1:59000"):
        raise SystemExit("Use only the explicitly dedicated Phase 45.5 verification project.")
    fixture = json.loads(Path(os.environ["PHASE455_FIXTURE"]).read_text(encoding="utf-8-sig"))
    compose = ["docker", "compose", "--env-file", config, "-p", project, "--profile", "orchestration"]
    app = create_app()
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 8015))
        listener.listen(16)
        thread = Thread(target=server.run, kwargs={"sockets": [listener]})
        thread.start()
        try:
            with httpx.Client(base_url=ORIGIN, timeout=5, trust_env=False) as client:
                run(client, cfg, fixture, compose)
        finally:
            server.should_exit = True
            thread.join(10)
    assert not thread.is_alive() and app.state.database is None
    print("PASS graceful API shutdown")


if __name__ == "__main__":
    main()
