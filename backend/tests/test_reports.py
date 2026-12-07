import csv
import os
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from io import StringIO
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select

from app.models.inference import AnalysisAttempt, Artifact
from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.models.reports import AnalysisReport
from app.services.orchestration import now
from test_orchestration import completed_upload, orchestration  # noqa: F401
from test_postgres import PASSWORD, parallel, sign_in

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(os.getenv("PHASE456J_REPORTS") != "1", reason="Requires the isolated report renderer"),
]


def seed(orchestration, wid, headers, tmp_path, *, canonical=True, temporal_after=False):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    client, sessions, storage, cfg = orchestration
    upload_id, _ = completed_upload(client, sessions, storage, cfg, wid, headers)
    started = monotonic()
    created = client.post("/api/v1/analyses", headers={**headers, "Idempotency-Key": uuid4().hex}, json={
        "workspace_id": wid, "upload_id": upload_id, "options": {"export_rasters": canonical},
    })
    if os.getenv("PHASE456L_PLATFORM_BENCHMARK") == "1":
        print(f"analysis_submission_ms={1000 * (monotonic() - started):.2f}")
    assert created.status_code == 202
    aid = UUID(created.json()["id"])
    moment = now()
    with sessions.begin() as db:
        upload = db.get(Upload, UUID(upload_id))
        upload.filename = "+synthetic-sar.tif"
        analysis = db.get(Analysis, aid)
        analysis.status = analysis.stage = "succeeded"
        analysis.completed_at = moment
        analysis.started_at = analysis.queued_at = moment
        analysis.attempts = 1
        analysis.result_summary = {
            "model": {"threshold": 0.5},
            "model_provenance": {"model_name": "MobileNetV3 U-Net", "manifest_sha256": "0" * 64,
                                 "input_bands": ["VV", "VH"]},
            "geospatial_metadata": {"crs": "EPSG:4326", "width": 192, "height": 144,
                                    "bounds": {"left": 72, "bottom": 32.9712, "right": 72.0384, "top": 33}},
            "statistics": {"water_coverage": 36.8421052631579, "valid_pixels": 27360, "invalid_pixels": 288},
            "timing": {"inference_ms": 0},
            "worker_timing": {"pipeline_ms": 50},
            "peak_process_rss_kib": 4096,
            "warnings": ["Synthetic scene for format and visualization verification."],
        }
        for event in db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_id == aid)):
            event.state = "published"
        attempt = AnalysisAttempt(id=uuid4(), analysis_id=aid, number=1, token=uuid4(), worker_id="report-fixture",
                                  status="succeeded", model_version=analysis.model_version, started_at=moment,
                                  heartbeat_at=moment, lease_until=moment, completed_at=moment)
        db.add(attempt)
    if not canonical:
        return str(aid), None, None
    path = tmp_path / "water_mask.tif"
    values = np.zeros((144, 192), dtype="uint8")
    values[:, 41:111] = 1
    values[:, -2:] = 255
    nodata = 255
    if temporal_after:
        values = values.astype(np.int8)
        values[:, 41:61] = 0
        values[:, 111:131] = 1
        nodata = -1
    with rasterio.open(path, "w", driver="GTiff", width=192, height=144, count=1, dtype=values.dtype,
                       nodata=nodata, crs="EPSG:4326", transform=from_origin(72, 33, .0002, .0002)) as raster:
        raster.write(values, 1)
    content = path.read_bytes()
    digest = sha256(content).hexdigest()
    key = f"workspaces/{wid}/analyses/{aid}/attempts/{attempt.id}/water_mask.tif"
    storage.client.put_object(Bucket=cfg.s3_bucket, Key=key, Body=content, IfNoneMatch="*")
    with sessions.begin() as db:
        db.add(Artifact(analysis_id=aid, attempt_id=attempt.id, kind="water_mask", object_key=key, filename=path.name,
                        media_type="image/tiff", size_bytes=len(content), sha256=digest, model_version=analysis.model_version))
    return str(aid), key, digest


def wait_until_ready(origin, process):
    deadline = monotonic() + 12
    while process.poll() is None and monotonic() < deadline:
        try:
            if httpx.get(origin, timeout=.5, trust_env=False).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        sleep(.25)
    raise AssertionError("The disposable report service did not start")


def test_private_report_generation_and_exports(orchestration, monkeypatch, tmp_path):  # noqa: F811
    client, sessions, storage, cfg = orchestration
    account, headers, _ = sign_in(client)
    viewer, viewer_headers, _ = sign_in(client)
    outsider_account, outsider, _ = sign_in(client)
    wid = client.post("/api/v1/workspaces", headers=headers, json={"name": "Synthetic reporting fixtures"}).json()["id"]
    member = f"/api/v1/workspaces/{wid}/members"
    assert client.post(member, headers=headers, json={"user_id": viewer["id"], "role": "viewer"}).status_code == 201
    aid, canonical_key, canonical_hash = seed(orchestration, wid, headers, tmp_path)
    blank, _, _ = seed(orchestration, wid, headers, tmp_path, canonical=False)
    base = f"/api/v1/analyses/{aid}"
    path = base + "/report"
    token = uuid4().hex
    assert client.get(path, headers=outsider).status_code == 404
    assert client.get(path + "/pdf", headers=outsider).status_code == 404
    assert client.get(path, headers=viewer_headers).json()["state"] == "not_generated"
    assert client.post(path, headers=viewer_headers).status_code == 403
    monkeypatch.setenv("FLOODVISION_RASTER_RENDERER_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("FLOODVISION_RASTER_RENDERER_TOKEN", token)
    failure = client.post(path, headers=headers).json()
    assert failure["state"] == "failed" and failure["can_retry"]
    renderer = "http://127.0.0.1:58905"
    api = "http://127.0.0.1:58906"
    monkeypatch.setenv("FLOODVISION_RASTER_RENDERER_URL", renderer)
    env = {
        **os.environ, "FLOODVISION_DATABASE_URL": os.environ["PHASE453_TEST_DATABASE_URL"],
        "FLOODVISION_AUTH_SIGNING_KEY": "synthetic test signing key with at least 32 bytes",
        "FLOODVISION_AUTH_ORIGIN": "http://127.0.0.1:4176", "FLOODVISION_AUTH_COOKIE_SECURE": "false",
        "FLOODVISION_S3_ENDPOINT": cfg.s3_endpoint, "FLOODVISION_S3_ADDRESSING": "path", "FLOODVISION_S3_BUCKET": cfg.s3_bucket,
        "FLOODVISION_S3_ACCESS_KEY": cfg.s3_access_key.get_secret_value(), "FLOODVISION_S3_SECRET_KEY": cfg.s3_secret_key.get_secret_value(),
        "FLOODVISION_REDIS_URL": cfg.redis_url.get_secret_value(), "FLOODVISION_QUEUE_NAMESPACE": cfg.queue_namespace,
        "FLOODVISION_LOCAL_API_PROXY": api, "REPORT_TEST_EMAIL": account["email"], "REPORT_TEST_PASSWORD": PASSWORD,
        "REPORT_TEST_ROUTE": f"#/app/{wid}/reports/{aid}",
    }
    root = Path(__file__).resolve().parents[1]
    processes = []
    log_path = tmp_path / "reports.log"
    with log_path.open("w", encoding="utf-8") as log:
        try:
            processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.workers.raster_renderer:app",
                                               "--host", "127.0.0.1", "--port", "58905"], env=env,
                                              cwd=root, stdout=log, stderr=log))
            wait_until_ready(renderer, processes[-1])
            started = monotonic()
            submissions = parallel(*(lambda: client.post(path, headers=headers) for _ in range(2)))
            print(f"synthetic_report_generation_seconds={monotonic() - started:.3f}")
            assert all(reply.status_code == 200 and reply.json()["id"] == failure["id"] for reply in submissions)
            state = client.get(path, headers=viewer_headers).json()
            assert state["state"] == "ready", log_path.read_text(encoding="utf-8", errors="replace")
            with sessions() as db:
                reports = list(db.scalars(select(AnalysisReport).where(AnalysisReport.analysis_id == UUID(aid))))
                assert len(reports) == 1 and reports[0].attempts == 2
            assert client.post(path, headers=headers).json() == state
            pdf = client.get(path + "/pdf", headers=viewer_headers)
            assert pdf.status_code == 200 and pdf.headers["cache-control"] == "private, no-store"
            assert pdf.content.startswith(b"%PDF-") and sha256(pdf.content).hexdigest() == state["sha256"]
            assert "url" not in state
            png = client.get(base + "/exports/mask-preview.png", headers=viewer_headers)
            assert png.status_code == 200 and png.content.startswith(b"\x89PNG")
            assert client.get(base + "/exports/mask-preview.png", headers=outsider).status_code == 404
            assert client.get(base + "/exports/summary.json", headers=viewer_headers).json()["result_summary"]["model"]["threshold"] == .5
            csv_path = f"/api/v1/workspaces/{wid}/exports/analytics.csv"
            results = client.get(csv_path, headers=viewer_headers, params={"status": "succeeded"}).text
            rows = list(csv.DictReader(StringIO(results)))
            assert len(rows) == 2 and {row["filename"] for row in rows} == {"'+synthetic-sar.tif"}
            assert all(row["inference_ms"] == "0" and row["water_area_km2"] == "" for row in rows)
            assert client.get(csv_path, headers=outsider).status_code == 404
            assert client.delete(f"{member}/{viewer['id']}", headers=headers).status_code == 204
            assert client.get(path + "/pdf", headers=viewer_headers).status_code == 404
            with storage.stream(canonical_key) as (_, body):
                assert sha256(body.read()).hexdigest() == canonical_hash
            blank_path = f"/api/v1/analyses/{blank}/report"
            assert client.post(blank_path, headers=headers).json()["state"] == "ready"
            assert client.get(f"/api/v1/analyses/{blank}/exports/mask-preview.png", headers=headers).status_code == 409
            blank_pdf = client.get(blank_path + "/pdf", headers=headers)
            assert blank_pdf.status_code == 200 and blank_pdf.content.startswith(b"%PDF-")

            output = root.parent / "frontend/docs/screenshots/phase-45-6j" if os.getenv("PHASE456J_BROWSER") == "1" else tmp_path
            output.mkdir(parents=True, exist_ok=True)
            example = output / "synthetic-analysis-report.pdf"
            example.write_bytes(pdf.content)
            rendered = subprocess.check_output(["pdftotext", "-layout", str(example), "-"], text=True, encoding="utf-8")
            assert "Surface-water analysis" in rendered and "27,360 / 288" in rendered
            assert "Nearest" in rendered or "nearest-neighbor" in rendered
            assert "0.5" in rendered and canonical_hash in rendered and "Unavailable" in rendered
            if os.getenv("PHASE456J_BROWSER") == "1":
                fresh, _, _ = seed(orchestration, wid, headers, tmp_path, canonical=False)
                env["REPORT_TEST_FRESH"] = f"#/app/{wid}/reports/{fresh}"
                subprocess.run(["pdftoppm", "-r", "105", "-png", str(example), str(output / "synthetic-report-page")], check=True)
            platform = os.getenv("PHASE456K_PLATFORM") == "1"
            if platform:
                assert client.post(member, headers=headers, json={"user_id": viewer["id"], "role": "editor"}).status_code == 201
                alternate = client.post("/api/v1/workspaces", headers=headers, json={"name": "Empty integration workspace"}).json()
                upload = client.get(base, headers=headers).json()["upload_id"]
                started = monotonic()
                batch = client.post(f"/api/v1/workspaces/{wid}/batches",
                                    headers={**headers, "Idempotency-Key": uuid4().hex}, json={"upload_ids": [upload]})
                if os.getenv("PHASE456L_PLATFORM_BENCHMARK") == "1":
                    print(f"batch_submission_ms={1000 * (monotonic() - started):.2f}")
                assert batch.status_code == 202
                env.update(PLATFORM_WORKSPACE=wid, PLATFORM_OTHER_WORKSPACE=alternate["id"], PLATFORM_ANALYSIS=aid,
                           PLATFORM_BATCH=batch.json()["id"], PLATFORM_UPLOAD=upload, PLATFORM_MEMBER_ID=viewer["id"],
                           PLATFORM_MEMBER_EMAIL=viewer["email"], PLATFORM_OUTSIDER_EMAIL=outsider_account["email"])
                if os.getenv("PHASE459_COPILOT") == "1":
                    copilot = f"/api/v1/workspaces/{wid}/copilot/conversations"
                    created = client.post(copilot, headers=headers, json={"title": "Application evidence fixture"})
                    assert created.status_code == 201
                    record = copilot + "/" + created.json()["id"]
                    assert client.get(record, headers=viewer_headers).status_code == 404
                    start = monotonic()
                    answered = client.post(record + "/turns", headers=headers, json={
                        "id": str(uuid4()), "text": "Explain these records",
                        "context": {"analysis_id": aid, "report": True, "gis": True, "batch_id": batch.json()["id"],
                                    "layer": "water_mask", "longitude": 72.013, "latitude": 32.99}})
                    print(f"copilot_tool_turn_ms={1000 * (monotonic() - start):.2f}")
                    assert answered.status_code == 200, answered.text
                    cards = {item["title"]: item for item in answered.json()["evidence"]}
                    values = {fact["label"]: fact["value"] for fact in cards["Analysis summary"]["facts"]}
                    assert values["Valid pixels"] == 27360 and values["Predicted water coverage"] == 36.8421052631579
                    assert cards["Canonical pixel sample"]["facts"][1]["value"] == 1
                    assert cards["Scientific report"]["facts"][0]["value"] == "ready"
                    assert cards["Batch summary"]["facts"][1]["value"] == 1
                    start = monotonic()
                    assert client.get(record, headers=headers).status_code == 200
                    print(f"copilot_detail_ms={1000 * (monotonic() - start):.2f}")
                    watch = client.post(f"/api/v1/workspaces/{wid}/watch-zones", headers=headers,
                                        json={"name": "Copilot fixture watch", "bounds": [72, 32, 73, 33]})
                    assert watch.status_code == 201
                if os.getenv("PHASE458_TEMPORAL") == "1":
                    monkeypatch.setenv("FLOODVISION_INTELLIGENCE_OPERATOR_IDS", f'["{account["id"]}"]')
                    metrics = client.get("/api/v1/intelligence/operator", headers=headers)
                    assert metrics.status_code == 200 and metrics.json()["latest_pipeline_ms"] == 50
                    assert metrics.json()["resource_measurements"] == "Last recorded peak process RSS 4096 KiB"
                    after, after_key, after_hash = seed(orchestration, wid, headers, tmp_path, temporal_after=True)
                    env["PLATFORM_AFTER"] = after
                    compare_path = f"/api/v1/workspaces/{wid}/temporal"
                    comparison = {"before": {"analysis_id": aid, "acquired_at": "2025-01-01T12:00:00Z", "reference": "Synthetic acquisition A"},
                                  "after": {"analysis_id": after, "acquired_at": "2025-01-02T12:00:00Z", "reference": "Synthetic acquisition B"},
                                  "matching_sar_preprocessing": True, "reference_fixture": True}
                    assert client.post(compare_path, headers=outsider, json=comparison).status_code == 404
                    assert client.post(compare_path, headers=headers, json={**comparison, "before": {
                        "analysis_id": aid, "reference": "Timestamp unavailable",
                    }}).status_code == 422
                    fixture = client.post(compare_path, headers=viewer_headers, json=comparison)
                    assert fixture.status_code == 200, fixture.text
                    result = fixture.json()
                    assert result["counts"] == dict(persistent_non_water=14400, newly_predicted_water=2880,
                                                   receding_predicted_water=2880, persistent_predicted_water=7200, invalid=288)
                    assert result["source_mask_digests"] == [canonical_hash, after_hash]
                    assert abs(result["area_m2"]["net_predicted_water_change"]) < .001
                    assert result["exposure"]["road_intersected_m"] > 0
                    repeated = client.post(compare_path, headers=headers, json=comparison).json()
                    assert {key: value for key, value in result.items() if key != "computed_at"} == {
                        key: value for key, value in repeated.items() if key != "computed_at"}
                    export = client.post(compare_path + "/export.tif", headers=headers, json=comparison)
                    assert export.status_code == 200 and export.headers["cache-control"] == "private, no-store"
                    import rasterio
                    with rasterio.io.MemoryFile(export.content) as memory, memory.open() as derived:
                        assert derived.read(1)[0, [0, 41, 61, 111, 191]].tolist() == [0, 2, 3, 1, 255]
                        assert (derived.tags()["before_sha256"], derived.tags()["after_sha256"]) == (canonical_hash, after_hash)
                    for key, expected in ((canonical_key, canonical_hash), (after_key, after_hash)):
                        with storage.stream(key) as (_, body):
                            assert sha256(body.read()).hexdigest() == expected
            if os.getenv("PHASE456J_BROWSER") == "1" or platform:
                if os.getenv("PHASE457_ACTIVITY") == "1":
                    env["FLOODVISION_INTELLIGENCE_PROVIDER_MODE"] = "fixture"
                startup = monotonic()
                processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory",
                                                   "--host", "127.0.0.1", "--port", "58906"], env=env,
                                                  cwd=root, stdout=log, stderr=log))
                wait_until_ready(api + "/api/v1/info", processes[-1])
                if os.getenv("PHASE456L_PLATFORM_BENCHMARK") == "1":
                    print(f"api_startup_ms={1000 * (monotonic() - startup):.2f}")
                script = "tests/platform-browser.mjs" if platform else "tests/reports-browser.mjs"
                browser = subprocess.run(["node", script], env=env, cwd=root.parent / "frontend",
                                         timeout=240 if platform else 100, check=False)
                assert browser.returncode == 0, log_path.read_text(encoding="utf-8", errors="replace")
                if os.getenv("PHASE457_ACTIVITY") == "1":
                    with httpx.Client(timeout=10, trust_env=False) as transport:
                        path = f"{api}/api/v1/workspaces/{wid}/activity/stream"
                        with transport.stream("GET", path, headers={"Authorization": headers["Authorization"]}) as stream:
                            assert stream.status_code == 200
                            lines = stream.iter_lines()
                            first = next(lines)
                            assert first.startswith("id: ") and next(lines) == "event: workspace"
                            if os.name == "nt":
                                subprocess.run(["taskkill", "/PID", str(processes[-1].pid), "/T", "/F"],
                                               capture_output=True, check=True)
                            else:
                                processes[-1].kill()
                            processes[-1].wait(timeout=10)
                            with pytest.raises((httpx.RemoteProtocolError, httpx.ReadError)):
                                list(lines)
                        processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory",
                                                           "--host", "127.0.0.1", "--port", "58906"], env=env,
                                                          cwd=root, stdout=log, stderr=log))
                        wait_until_ready(api + "/api/v1/info", processes[-1])
                        with transport.stream("GET", path, headers={"Authorization": headers["Authorization"],
                                                                   "Last-Event-ID": first[4:]}) as stream:
                            assert stream.status_code == 200 and next(stream.iter_lines()) == ": heartbeat"
                if platform and os.getenv("PHASE456K_ACCOUNT") == "1":
                    env["FLOODVISION_ACCOUNT_SCREENSHOTS"] = "docs/screenshots/phase-45-6k/account"
                    subprocess.run(["node", "tests/account-browser.mjs"], env=env, cwd=root.parent / "frontend",
                                   timeout=180, check=True)
        finally:
            for process in processes:
                if process.poll() is None:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
                    else:
                        process.terminate()
            for process in processes:
                process.wait(timeout=10)
