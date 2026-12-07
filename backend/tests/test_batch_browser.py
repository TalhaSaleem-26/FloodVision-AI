import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.models.inference import AnalysisAttempt, Artifact
from app.models.orchestration import Analysis
from test_analysis_summary import seed
from test_orchestration import orchestration  # noqa: F401
from test_postgres import PASSWORD, sign_in

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PHASE456H_BROWSER") != "1", reason="Requires isolated browser services"),
]


def test_analytics_and_batch_browser(orchestration, tmp_path):  # noqa: F811
    client, sessions, storage, cfg = orchestration
    account, headers, _ = sign_in(client)
    workspace = client.post("/api/v1/workspaces", headers=headers, json={"name": "Surface-water fixtures"}).json()
    alternate = client.post("/api/v1/workspaces", headers=headers, json={"name": "Empty comparison workspace"}).json()
    end = datetime.now(UTC)
    seed(sessions, UUID(workspace["id"]), UUID(account["id"]), end - timedelta(days=3), end, geographic_fixture=True)
    origin = "http://127.0.0.1:4176"
    api = "http://127.0.0.1:58906"
    storage.client.put_bucket_cors(Bucket=cfg.s3_bucket, CORSConfiguration={"CORSRules": [{
        "AllowedOrigins": [origin], "AllowedMethods": ["PUT"], "AllowedHeaders": ["Content-Type"],
    }]})
    root = Path(__file__).resolve().parents[1]
    env = {
        **os.environ, "FLOODVISION_DATABASE_URL": os.environ["PHASE453_TEST_DATABASE_URL"],
        "FLOODVISION_AUTH_SIGNING_KEY": "synthetic test signing key with at least 32 bytes",
        "FLOODVISION_AUTH_ORIGIN": origin, "FLOODVISION_AUTH_COOKIE_SECURE": "false",
        "FLOODVISION_S3_ENDPOINT": cfg.s3_endpoint, "FLOODVISION_S3_ADDRESSING": "path",
        "FLOODVISION_S3_BROWSER_ENDPOINT": cfg.s3_endpoint,
        "FLOODVISION_S3_BUCKET": cfg.s3_bucket, "FLOODVISION_S3_ACCESS_KEY": cfg.s3_access_key.get_secret_value(),
        "FLOODVISION_S3_SECRET_KEY": cfg.s3_secret_key.get_secret_value(),
        "FLOODVISION_REDIS_URL": cfg.redis_url.get_secret_value(), "FLOODVISION_QUEUE_NAMESPACE": cfg.queue_namespace,
        "FLOODVISION_LOCAL_API_PROXY": api, "BATCH_TEST_EMAIL": account["email"],
        "BATCH_TEST_PASSWORD": PASSWORD, "BATCH_TEST_WORKSPACE": workspace["id"],
        "BATCH_TEST_ALTERNATE": alternate["id"],
    }
    force_termination = os.getenv("PHASE456L_INFERENCE_KILL") == "1"
    multiple_workers = os.getenv("PHASE456L_INFERENCE_REPLICAS") == "1"
    assert not (force_termination and multiple_workers)
    if multiple_workers:
        env["BATCH_TEST_SCREENSHOTS"] = "docs/screenshots/phase-45-6l/workers"
    if force_termination:
        env.update(FLOODVISION_INFERENCE_RECONCILIATION_ENABLED="true", FLOODVISION_INFERENCE_LEASE_SECONDS="8",
                   FLOODVISION_INFERENCE_HEARTBEAT_SECONDS="1",
                   BATCH_TEST_SCREENSHOTS="docs/screenshots/phase-45-6l/recovery")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(root), os.environ.get("PYTHONPATH"))))
    commands = [
        ["uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", "58906"],
        ["app.workers.runner"],
        ["celery", "-A", "app.workers.celery_app", "worker", "--pool=solo", "-Q", f"{cfg.queue_namespace}.verification"],
    ]
    processes = []
    worker_names = []
    recovery = None
    stop_recovery = Event()
    logs = tmp_path / "services.log"
    with logs.open("w", encoding="utf-8") as log, ThreadPoolExecutor(max_workers=1) as executor:
        try:
            for command in commands:
                processes.append(subprocess.Popen([sys.executable, "-m", *command], env=env, cwd=tmp_path,
                                                  stdout=log, stderr=log))
            if os.getenv("PHASE456H_INFERENCE") == "1":
                worker_name, worker_env, command = inference_worker(root, env, tmp_path)
                worker_names.append(worker_name)
                worker = subprocess.Popen(command, env=worker_env, cwd=root, stdout=log, stderr=log)
                processes.append(worker)
                if os.getenv("PHASE456H_STORAGE_OUTAGE") == "1" or force_termination or multiple_workers:
                    wait_for_worker(worker_name, worker)
                    env["BATCH_TEST_STORAGE"] = "floodvision-phase456h-analytics-test-storage-1"
                if multiple_workers:
                    replica_name = worker_name + "-replica"
                    worker_names.append(replica_name)
                    replica_command = [replica_name if item == worker_name else item for item in command]
                    replica = subprocess.Popen(replica_command, env=worker_env, cwd=root, stdout=log, stderr=log)
                    processes.append(replica)
                    wait_for_worker(replica_name, replica)
                if force_termination:
                    replacement = worker_name + "-recovery"
                    worker_names.append(replacement)
                    replacement_command = [replacement if item == worker_name else item for item in command]

                    def start_replacement():
                        processes.append(subprocess.Popen(replacement_command, env=worker_env, cwd=root, stdout=log, stderr=log))

                    recovery = executor.submit(terminate_active_worker, sessions, UUID(workspace["id"]),
                                               worker_name, start_replacement, stop_recovery)
            browser = subprocess.run(["node", "tests/analytics-batch-browser.mjs"], env=env, cwd=root.parent / "frontend",
                                     timeout=120, check=False)
            assert browser.returncode == 0, "Isolated Chromium workflow failed. See sanitized browser diagnostics."
            if worker_names:
                path = f"/api/v1/workspaces/{workspace['id']}/batches"
                latest = client.get(path, headers=headers).json()["items"][0]
                assert latest["status"] == "partially_failed"
                detail = client.get(f"{path}/{latest['id']}", headers=headers).json()
                success = detail["children"][0]["analysis_id"]
                job = client.get(f"/api/v1/analyses/{success}", headers=headers).json()
                assert job["result_summary"]["model"]["threshold"] == 0.5
                assert job["result_summary"]["statistics"]["valid_pixels"] == 192 * 192
                assert job["result_summary"]["geospatial_metadata"]["crs"] == "EPSG:4326"
                with sessions() as db:
                    artifacts = list(db.scalars(select(Artifact).where(Artifact.analysis_id == UUID(success))))
                assert {"water_mask", "water_probability", "manifest"} <= {artifact.kind for artifact in artifacts}
                for artifact in artifacts:
                    with storage.stream(artifact.object_key) as (size, body):
                        assert size == artifact.size_bytes <= 3 * 1024**2
                        assert sha256(body.read()).hexdigest() == artifact.sha256
                if recovery:
                    abandoned = recovery.result(timeout=10)
                    with sessions() as db:
                        attempt = db.get(AnalysisAttempt, abandoned)
                        assert attempt.status == "abandoned" and attempt.error_code == "attempt_expired"
                        later = list(db.scalars(select(AnalysisAttempt).where(
                            AnalysisAttempt.analysis_id == attempt.analysis_id, AnalysisAttempt.number > attempt.number,
                        )))
                        assert any(item.status in {"succeeded", "failed"} for item in later)
                elif multiple_workers:
                    child_ids = [UUID(item["analysis_id"]) for item in detail["children"]]
                    with sessions() as db:
                        first_workers = set(db.scalars(select(AnalysisAttempt.worker_id).where(
                            AnalysisAttempt.analysis_id.in_(child_ids), AnalysisAttempt.number == 1,
                        )))
                    assert len(first_workers) == 2
                elif env.get("BATCH_TEST_STORAGE"):
                    child_ids = [UUID(item["analysis_id"]) for item in detail["children"]]
                    with sessions() as db:
                        failures = list(db.scalars(select(AnalysisAttempt.error_code)
                                                  .where(AnalysisAttempt.analysis_id.in_(child_ids))))
                    assert "storage_unavailable" in failures
        finally:
            stop_recovery.set()
            if recovery:
                try:
                    recovery.result(timeout=15)
                except Exception:
                    pass
            if env.get("BATCH_TEST_STORAGE"):
                subprocess.run(["docker", "unpause", env["BATCH_TEST_STORAGE"]], timeout=15, capture_output=True)
            for worker_name in worker_names:
                subprocess.run(["docker", "stop", "-t", "5", worker_name], timeout=20, capture_output=True)
            for process in processes:
                if process.poll() is None:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                    else:
                        process.terminate()
            for process in processes:
                process.wait(timeout=10)


def inference_worker(root, env, tmp_path):
    project = "floodvision-phase456h-analytics"
    db_url = make_url(env["FLOODVISION_DATABASE_URL"])
    assert db_url.host == "127.0.0.1" and db_url.database == "floodvision_test"
    assert env["FLOODVISION_QUEUE_NAMESPACE"].startswith("test-")
    fixture = tmp_path / "supported-sar.tif"
    interpreter = root.parent / "ml" / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([str(interpreter), str(root / "tests/make_batch_raster_fixture.py"), str(fixture)],
                   check=True, timeout=30)
    env["BATCH_TEST_VALID_RASTER"] = str(fixture)
    bundle = root.parent / "ml" / "artifacts" / "production"
    worker_env = {
        "FLOODVISION_DATABASE_URL": db_url.set(host=project + "-test-db-1", port=5432).render_as_string(hide_password=False),
        "FLOODVISION_S3_ENDPOINT": f"http://{project}-test-storage-1:9000",
        "FLOODVISION_REDIS_URL": env["FLOODVISION_REDIS_URL"].replace("127.0.0.1:56380", f"{project}-test-redis-1:6379"),
        "FLOODVISION_INFERENCE_BUNDLE_DIR": "/bundle",
        "FLOODVISION_INFERENCE_MANIFEST_SHA256": sha256((bundle / "manifest.json").read_bytes()).hexdigest(),
        "FLOODVISION_INFERENCE_WORK_DIR": "/work",
        "FLOODVISION_IO_TIMEOUT": "5" if os.getenv("PHASE456L_INFERENCE_REPLICAS") == "1" else "1",
        "FLOODVISION_STORAGE_RETRIES": "1",
    }
    for key in ("S3_BUCKET", "S3_ADDRESSING", "S3_ACCESS_KEY", "S3_SECRET_KEY", "QUEUE_NAMESPACE",
                "INFERENCE_LEASE_SECONDS", "INFERENCE_HEARTBEAT_SECONDS"):
        if "FLOODVISION_" + key not in env:
            continue
        worker_env["FLOODVISION_" + key] = env["FLOODVISION_" + key]
    name = project + "-inference-" + env["FLOODVISION_QUEUE_NAMESPACE"]
    mounts = [
        "--mount", f"type=bind,source={root / 'app'},target=/service/app,readonly",
        "--mount", f"type=bind,source={bundle},target=/bundle,readonly",
    ]
    options = [item for key in worker_env for item in ("--env", key)]
    command = [
        "docker", "run", "--rm", "--name", name, "--network", "floodvision-phase456g-mission3_default",
        "--memory", "1536m", "--cpus", "2", "--tmpfs", "/work:mode=1777,size=536870912",
        *mounts, *options, "floodvision-phase455-audit-4f356e92-inference-worker:latest",
    ]
    return name, {**env, **worker_env}, command


def wait_for_worker(name, worker):
    deadline = monotonic() + 25
    while worker.poll() is None and monotonic() < deadline:
        result = subprocess.run(["docker", "exec", name, "test", "-f", "/work/worker-ready.json"],
                                timeout=5, capture_output=True)
        if result.returncode == 0:
            return
        sleep(.5)
    raise AssertionError("The disposable inference worker did not become ready")


def terminate_active_worker(sessions, workspace_id, name, restart, stop):
    deadline = monotonic() + 65
    while not stop.is_set() and monotonic() < deadline:
        with sessions() as db:
            attempt = db.scalar(select(AnalysisAttempt.id).join(Analysis).where(
                Analysis.workspace_id == workspace_id, AnalysisAttempt.status == "active",
            ).limit(1))
        if attempt is not None:
            subprocess.run(["docker", "kill", "--signal", "KILL", name], check=True, timeout=10, capture_output=True)
            restart()
            return attempt
        stop.wait(.07)
    raise AssertionError("No active attempt was available for the disposable worker-kill test")
