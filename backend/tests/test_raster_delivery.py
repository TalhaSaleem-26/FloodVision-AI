from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import os
import subprocess
import sys
from time import monotonic, sleep
from threading import Thread
from uuid import UUID, uuid4

import pytest
import httpx
from sqlalchemy import select

from app.models.identity import Membership
from app.models.inference import AnalysisAttempt, Artifact
from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.models.raster import RasterLayer
from app.services.orchestration import now
from app.services.raster import object_key, recover
from app.workers.broker import Broker
from app.workers.outbox import dispatch
from test_orchestration import orchestration, initialize, transfer, verify
from test_postgres import PASSWORD, parallel, sign_in

pytestmark = pytest.mark.postgres


def test_raster_authorization_and_durable_identity(orchestration, monkeypatch, tmp_path):
    rasterio = pytest.importorskip("rasterio")
    import numpy as np
    from rasterio.transform import from_bounds
    from rasterio.warp import transform_bounds

    client, sessions, storage, cfg = orchestration
    owner, headers, _ = sign_in(client)
    viewer, viewer_headers, _ = sign_in(client)
    _, outsider, _ = sign_in(client)
    wid = UUID(client.post("/api/v1/workspaces", headers=headers, json={"name": "Raster fixture"}).json()["id"])
    source = tmp_path / "actual.tif"
    crs = os.getenv("PHASE456G_CRS", "EPSG:4326")
    transform = from_bounds(*transform_bounds("EPSG:4326", crs, .001, .001, .08, .08), 544, 544)
    yy, xx = np.indices((544, 544))
    random = np.random.default_rng(456)
    surface = -12 + 4 * np.sin(.035 * xx + .017 * yy) + random.normal(0, 2, xx.shape)
    channel = abs(xx - (260 + 100 * np.sin(.009 * yy))) < (18 + 9 * np.cos(.014 * yy))
    surface[channel] -= 14
    surface[(yy + .4 * xx) < 65] = -999
    vh = np.where(surface == -999, -999, surface - 8)
    with rasterio.open(source, "w", driver="GTiff", width=544, height=544, count=2, dtype="float32",
                       nodata=-999, crs=crs, transform=transform) as dataset:
        dataset.descriptions = ("VV", "VH")
        dataset.write(surface.astype("float32"), 1)
        dataset.write(vh.astype("float32"), 2)
    raw = source.read_bytes()
    upload = initialize(client, wid, headers, raw).json()
    transfer(upload, raw)
    uid = upload["upload"]["id"]
    assert verify(client, sessions, storage, cfg, uid, headers) == "completed"
    aid = uuid4()
    with sessions.begin() as db:
        db.add(Membership(workspace_id=wid, user_id=UUID(viewer["id"]), role="viewer"))
        db.add(Analysis(id=aid, workspace_id=wid, creator_id=UUID(owner["id"]), upload_id=UUID(uid),
                        status="succeeded", options={"export_rasters": False}, model_version="fixture",
                        idempotency_key=uuid4().hex, fingerprint="a" * 64,
                        result_summary={"geospatial_metadata": {"crs": crs}}))
    path = f"/api/v1/analyses/{aid}/raster-layers"
    listing = client.get(path, headers=viewer_headers)
    assert listing.status_code == 200
    assert listing.headers["cache-control"] == "private, no-store"
    assert [item["state"] for item in listing.json()] == [
        "not_requested", "not_requested", "unavailable", "unavailable",
    ]
    attempt_id = uuid4()
    with sessions.begin() as db:
        timestamp = now()
        db.add(AnalysisAttempt(id=attempt_id, analysis_id=aid, number=1, token=uuid4(),
                               worker_id="synthetic-fixture", status="succeeded", lease_until=timestamp,
                               heartbeat_at=timestamp, started_at=timestamp, completed_at=timestamp,
                               model_version="fixture"))
    canonical = {}
    for kind, data, nodata, dtype in [
        ("water_mask", np.where(surface == -999, -1, channel), -1, "int16"),
        ("water_probability", np.where(surface == -999, np.nan, np.where(channel, .9, .1)), np.nan, "float32"),
    ]:
        artifact_file = tmp_path / f"{kind}.tif"
        with rasterio.open(artifact_file, "w", driver="GTiff", width=544, height=544, count=1,
                           dtype=dtype, nodata=nodata, crs=crs, transform=transform) as dataset:
            dataset.write(data.astype(dtype), 1)
        content = artifact_file.read_bytes()
        digest = sha256(content).hexdigest()
        key = f"workspaces/{wid}/analyses/{aid}/attempts/{attempt_id}/{kind}.tif"
        storage.client.put_object(Bucket=cfg.s3_bucket, Key=key, Body=content, IfNoneMatch="*")
        with sessions.begin() as db:
            db.add(Artifact(analysis_id=aid, attempt_id=attempt_id, kind=kind, object_key=key,
                            filename=artifact_file.name, media_type="image/tiff", size_bytes=len(content),
                            sha256=digest, model_version="fixture"))
        canonical[kind] = (key, digest)
    explorer = os.getenv("PHASE456G_BROWSER") == "1"
    if explorer:
        storage.client.put_bucket_cors(Bucket=cfg.s3_bucket, CORSConfiguration={"CORSRules": [{
            "AllowedOrigins": ["http://127.0.0.1:4176"], "AllowedMethods": ["GET"],
        }]})
        for kind in ("water_regions_original", "water_regions_simplified"):
            content = json.dumps({"type": "FeatureCollection", "features": [{
                "type": "Feature", "properties": {"region_id": 1, "area_km2": 1.25},
                "geometry": {"type": "Polygon", "coordinates": [[[.032, .008], [.048, .008],
                             [.065, .06], [.047, .07], [.032, .008]]]},
            }]}).encode()
            key = f"fixtures/{wid}/{aid}/{kind}.geojson"
            storage.client.put_object(Bucket=cfg.s3_bucket, Key=key, Body=content, IfNoneMatch="*")
            with sessions.begin() as db:
                db.add(Artifact(analysis_id=aid, attempt_id=attempt_id, kind=kind, object_key=key,
                                filename=kind + ".geojson", media_type="application/geo+json",
                                size_bytes=len(content), sha256=sha256(content).hexdigest(), model_version="fixture"))
    assert client.get(path, headers=outsider).status_code == 404
    def sample_url(layer, longitude, latitude):
        return f"{path}/{layer}/sample?longitude={longitude}&latitude={latitude}"
    assert client.get(sample_url("vv", 180.1, 0), headers=viewer_headers).status_code == 422
    assert client.get(sample_url("vv", 0, 0), headers=outsider).status_code == 404
    assert client.post(path + "/vv", headers=viewer_headers).status_code == 403
    assert client.get(path + "/vv/tiles/1/2/0.png", headers=viewer_headers).status_code == 422
    assert client.get(path + "/vv/tiles/23/0/0.png", headers=viewer_headers).status_code == 422
    parallel_results = parallel(*(lambda: client.post(path + "/vv", headers=headers) for _ in range(6)))
    assert all(response.status_code == 202 for response in parallel_results)
    with sessions() as db:
        layers = db.scalars(select(RasterLayer).where(RasterLayer.analysis_id == aid)).all()
        assert len(layers) == 1 and layers[0].source_sha256 == sha256(raw).hexdigest()
        assert db.get(OutboxEvent, layers[0].event_id).kind == "raster.derive"
        assert db.get(Upload, UUID(uid)).verified_sha256 == sha256(raw).hexdigest()
        layer_id = layers[0].id
    root = Path(__file__).resolve().parents[1]
    token = uuid4().hex
    endpoint = "http://127.0.0.1:58905"
    monkeypatch.setenv("FLOODVISION_RASTER_RENDERER_URL", endpoint)
    monkeypatch.setenv("FLOODVISION_RASTER_RENDERER_TOKEN", token)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path),
           "FLOODVISION_DATABASE_URL": os.environ["PHASE453_TEST_DATABASE_URL"],
           "FLOODVISION_S3_ENDPOINT": cfg.s3_endpoint, "FLOODVISION_S3_ADDRESSING": "path",
           "FLOODVISION_S3_BUCKET": cfg.s3_bucket, "FLOODVISION_S3_ACCESS_KEY": cfg.s3_access_key.get_secret_value(),
           "FLOODVISION_S3_SECRET_KEY": cfg.s3_secret_key.get_secret_value(),
           "FLOODVISION_REDIS_URL": cfg.redis_url.get_secret_value(), "FLOODVISION_QUEUE_NAMESPACE": cfg.queue_namespace}
    commands = [
        ["uvicorn", "app.workers.raster_renderer:app", "--host", "127.0.0.1", "--port", "58905", "--no-access-log"],
        ["celery", "-A", "app.workers.raster_worker", "worker", "--pool=solo", "-Q", f"{cfg.queue_namespace}.raster"],
    ]
    storage_container = os.getenv("PHASE456F_STORAGE_CONTAINER")
    if storage_container:
        assert storage_container == "floodvision-phase456h-analytics-test-storage-1" or (
            storage_container.startswith("floodvision-phase456f-") and storage_container.endswith("-test-storage-1")
        )
        env.update(FLOODVISION_IO_TIMEOUT="1", FLOODVISION_STORAGE_RETRIES="1")
    browser_enabled = explorer or os.getenv("PHASE456F_BROWSER") == "1"
    if browser_enabled:
        env.update(FLOODVISION_AUTH_SIGNING_KEY="synthetic test signing key with at least 32 bytes",
                   FLOODVISION_AUTH_ORIGIN="http://127.0.0.1:4176", FLOODVISION_AUTH_COOKIE_SECURE="false")
        commands.append(["uvicorn", "app.main:create_app", "--factory", "--host", "127.0.0.1", "--port", "58906"])
    with (tmp_path / "services.log").open("w", encoding="utf-8") as log:
        def launch(command):
            return subprocess.Popen([sys.executable, "-m", *command], env=env, cwd=root,
                                    stdout=log, stderr=log)

        processes = [launch(command) for command in commands]
        try:
            start = monotonic()
            dispatch(sessions, cfg, Broker(cfg))
            while monotonic() - start < 30 and all(proc.poll() is None for proc in processes):
                with sessions() as db:
                    row = db.get(RasterLayer, layer_id)
                if row.state != "pending":
                    break
                sleep(.2)
            generation = monotonic() - start
            assert row.state == "ready", (row.error_code, (tmp_path / "services.log").read_text())
            result = storage.client.get_object(Bucket=cfg.s3_bucket, Key=object_key(row, row.event_id),
                                               Range="bytes=0-31")
            assert result["ResponseMetadata"]["HTTPStatusCode"] == 206
            assert len(result["Body"].read()) == 32
            result["Body"].close()
            tile = path + "/vv/tiles/12/2048/2047.png"
            start = monotonic()
            cold = client.get(tile, headers=viewer_headers)
            cold_time = monotonic() - start
            assert cold.status_code == 200, cold.text[:500]
            for layer, expected in [("vv", float(np.float32(surface[272, 272]))),
                                    ("water_mask", int(channel[272, 272])),
                                    ("water_probability", float(np.float32(.9 if channel[272, 272] else .1)))]:
                result = client.get(sample_url(layer, .04055, .04045), headers=viewer_headers)
                assert result.status_code == 200, result.text
                assert result.json() == {"state": "valid", "value": expected, "row": 272, "column": 272, "units": None}
            assert client.get(sample_url("water_mask", .002, .079), headers=viewer_headers).json()["state"] == "nodata"
            assert client.get(sample_url("vv", .081, .04), headers=viewer_headers).json()["state"] == "outside_coverage"
            start = monotonic()
            warm = client.get(tile, headers=viewer_headers)
            warm_time = monotonic() - start
            assert warm.content == cold.content
            assert warm.headers["cache-control"] == "private, no-store"
            if os.getenv("PHASE456G_BENCHMARK") == "1":
                def timed_tile(x, y):
                    started = monotonic()
                    response = client.get(path + f"/vv/tiles/13/{x}/{y}.png", headers=viewer_headers)
                    return (response.status_code, round(1000 * (monotonic() - started), 1))
                grid = [(4096, 4094), (4097, 4094), (4096, 4095), (4097, 4095)]
                for name in ("cold", "repeat"):
                    times = parallel(*(lambda x=x, y=y: timed_tile(x, y) for x, y in grid))
                    print(f"matched_tile_burst_{name}={times}")
                    assert all(status in {200, 429} for status, _ in times)
            if os.getenv("PHASE456L_TILE_BENCHMARK") == "1":
                for x in (8194, 8195, 8196):
                    tile_path = path + f"/vv/tiles/14/{x}/8189.png"

                    def identical_tile():
                        started = monotonic()
                        response = client.get(tile_path, headers=viewer_headers)
                        return response.status_code, round(1000 * (monotonic() - started), 1), sha256(response.content).hexdigest()

                    replies = parallel(*(identical_tile for _ in range(4)))
                    assert any(status == 200 for status, _, _ in replies)
                    assert len({digest for status, _, digest in replies if status == 200}) == 1
                    print(f"identical_cold_tile_x={x} replies={[(status, elapsed) for status, elapsed, _ in replies]}")
                    if os.getenv("PHASE456L_EXPECT_COALESCED") == "1":
                        assert all(status == 200 for status, _, _ in replies)
            cached = parallel(*(lambda: client.get(tile, headers=viewer_headers) for _ in range(4)))
            assert len(cached) == 4 and all(reply.status_code == 200 and reply.content == cold.content for reply in cached)
            if os.getenv("PHASE456L_RENDERER_REPLICAS") == "1":
                replica = launch(["uvicorn", "app.workers.raster_renderer:app", "--host", "127.0.0.1",
                                  "--port", "58907", "--no-access-log"])
                processes.append(replica)
                alternate = "http://127.0.0.1:58907"
                for _ in range(60):
                    try:
                        if httpx.get(alternate + "/openapi.json", timeout=.5).status_code in {200, 404}:
                            break
                    except httpx.TransportError:
                        sleep(.2)
                payload = {"key": object_key(row, row.event_id), "layer": "vv", "size": row.descriptor["size"],
                           "z": 12, "x": 2048, "y": 2047}
                replicas = parallel(*(lambda url=url: httpx.post(
                    url + "/tile", json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=10,
                ) for url in (endpoint, alternate)))
                assert all(reply.status_code == 200 and reply.content == cold.content for reply in replicas)
            assert client.get(tile, headers=outsider).status_code == 404
            assert client.get(tile).status_code == 401
            assert httpx.post(endpoint + "/tile", json={"key": object_key(row, row.event_id), "layer": "vv",
                                                       "size": row.descriptor["size"], "z": 12, "x": 2048,
                                                       "y": 2047}).status_code == 404
            print(f"generation_dispatch_seconds={generation:.3f} cold_tile_seconds={cold_time:.3f} "
                  f"warm_tile_seconds={warm_time:.3f} source_bytes={len(raw)} cog_bytes={row.descriptor['size']}")
            if os.name == "nt":
                renderer, worker = (process.pid for process in processes[:2])
                memory = subprocess.check_output([
                    "powershell", "-NoProfile", "-Command",
                    f"Get-CimInstance Win32_Process -Filter 'ParentProcessId = {renderer} OR ParentProcessId = {worker}' "
                    "| ForEach-Object { $sample = Get-Process -Id $_.ProcessId; "
                    "[pscustomobject]@{ parent = $_.ParentProcessId; peak_working_set_bytes = $sample.PeakWorkingSet64 } } "
                    "| ConvertTo-Json -Compress",
                ], text=True, timeout=10)
                print(f"renderer_pid={renderer} worker_pid={worker} peak_working_set_bytes={memory.strip()}")
            if storage_container:
                assert client.post(path + "/vh", headers=headers).status_code == 202
                subprocess.run(["docker", "pause", storage_container], check=True, capture_output=True)
                try:
                    uncached = path + "/vv/tiles/14/8192/8191.png"
                    replies = parallel(*(lambda: client.get(uncached, headers=viewer_headers) for _ in range(4)))
                    assert all(reply.status_code == 503 for reply in replies)
                    dispatch(sessions, cfg, Broker(cfg))
                    for _ in range(60):
                        with sessions() as db:
                            pending = db.scalar(select(RasterLayer).where(
                                RasterLayer.analysis_id == aid, RasterLayer.layer == "vh",
                            ))
                        if pending.error_code == "storage_unavailable":
                            break
                        sleep(.25)
                    assert pending.state == "pending" and pending.error_code == "storage_unavailable"
                finally:
                    subprocess.run(["docker", "unpause", storage_container], check=True, capture_output=True)
                with sessions.begin() as db:
                    db.get(RasterLayer, pending.id).next_retry_at = now() - timedelta(seconds=1)
                    recover(db, 20)
                dispatch(sessions, cfg, Broker(cfg))
                for _ in range(100):
                    with sessions() as db:
                        recovered = db.get(RasterLayer, pending.id)
                    if recovered.state != "pending":
                        break
                    sleep(.2)
                assert recovered.state == "ready" and recovered.attempts == 2
                assert recovered.event_id != pending.event_id
                assert client.get(uncached, headers=viewer_headers).status_code == 200
                with sessions() as db:
                    assert db.get(Analysis, aid).status == "succeeded"
                    assert db.get(Upload, UUID(uid)).verified_sha256 == sha256(raw).hexdigest()
            for kind, (key, digest) in canonical.items():
                assert client.post(path + "/" + kind, headers=headers).status_code == 202
                dispatch(sessions, cfg, Broker(cfg))
                for _ in range(80):
                    with sessions() as db:
                        prediction = db.scalar(select(RasterLayer).where(
                            RasterLayer.analysis_id == aid, RasterLayer.layer == kind,
                        ))
                    if prediction.state != "pending":
                        break
                    sleep(.2)
                assert prediction.state == "ready", prediction.error_code
                response = client.get(path + f"/{kind}/tiles/12/2048/2047.png", headers=viewer_headers)
                assert response.status_code == 200
                with storage.stream(key) as (_, body):
                    assert sha256(body.read()).hexdigest() == digest
            if os.getenv("PHASE456L_COG_VALIDATE") == "1":
                from rio_cogeo.cogeo import cog_validate

                with sessions() as db:
                    ready_layers = list(db.scalars(select(RasterLayer).where(
                        RasterLayer.analysis_id == aid, RasterLayer.state == "ready",
                    )))
                for layer in ready_layers:
                    local = tmp_path / f"validated-{layer.layer}.tif"
                    with storage.stream(object_key(layer, layer.event_id)) as (_, body):
                        local.write_bytes(body.read())
                    valid_cog, errors, warnings = cog_validate(local, strict=True, quiet=True)
                    assert valid_cog and errors == [] and warnings == [], (layer.layer, errors, warnings)
                print(f"independent_cog_validation={[item.layer for item in ready_layers]}")
            if browser_enabled:
                script = "tests/explorer-browser.mjs" if explorer else "tests/raster-browser.mjs"
                control = tmp_path / "outage-control"
                outage_storage = os.getenv("PHASE456G_OUTAGE_STORAGE")
                thread = None
                active = True
                paused = False

                def control_services():
                    nonlocal paused
                    while active:
                        sleep(.1)
                        if not control.exists():
                            continue
                        command = control.read_text()
                        if command not in {"api-down", "api-up", "renderer-down", "renderer-up", "storage-down", "storage-up"}:
                            continue
                        service, state = command.split("-")
                        if service == "storage":
                            subprocess.run(["docker", "pause" if state == "down" else "unpause", outage_storage],
                                           check=True, capture_output=True)
                            paused = state == "down"
                        else:
                            index = 2 if service == "api" else 0
                            if state == "down":
                                if os.name == "nt":
                                    subprocess.run(["taskkill", "/PID", str(processes[index].pid), "/T", "/F"],
                                                   check=True, capture_output=True)
                                else:
                                    processes[index].terminate()
                                processes[index].wait(timeout=10)
                            else:
                                processes[index] = launch(commands[index])
                        control.write_text("done")

                if explorer and outage_storage:
                    assert outage_storage.startswith("floodvision-phase456g-") and outage_storage.endswith("-test-storage-1")
                    thread = Thread(target=control_services)
                    thread.start()
                try:
                    subprocess.run(["node", script], cwd=root.parent / "frontend", check=True,
                                   timeout=240, env={**env, "FLOODVISION_LOCAL_API_PROXY": "http://127.0.0.1:58906",
                                                     "EXPLORER_OUTAGE_CONTROL": str(control) if thread else "",
                                                     "RASTER_TEST_RESULT": f"#/app/{wid}/studio/{aid}",
                                                     "RASTER_TEST_EMAIL": owner["email"], "RASTER_TEST_PASSWORD": PASSWORD,
                                                     "EXPLORER_TEST_VIEWER_EMAIL": viewer["email"],
                                                     "EXPLORER_TEST_VIEWER_ID": viewer["id"],
                                                     "EXPLORER_TEST_OWNER_AUTH": headers["Authorization"]})
                finally:
                    active = False
                    if thread:
                        thread.join()
                    if paused:
                        subprocess.run(["docker", "unpause", outage_storage], check=True, capture_output=True)
        finally:
            for proc in processes:
                proc.terminate()
            for proc in processes:
                proc.wait(timeout=10)
    with sessions.begin() as db:
        member = db.get(Membership, (wid, UUID(viewer["id"])))
        if member:
            db.delete(member)
    assert client.get(path, headers=viewer_headers).status_code == 404
    assert client.get(path + "/vv/tiles/1/0/0.png", headers=viewer_headers).status_code == 404
