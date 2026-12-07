import os
from datetime import UTC, datetime, timedelta
from statistics import median
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, text

from app.models.orchestration import Analysis, Upload
from test_postgres import ORIGIN, app_for, sign_in

pytestmark = pytest.mark.postgres


def seed(sessions, wid, uid, start, end, *, geographic_fixture=False):
    with sessions.begin() as db:
        upload = Upload(workspace_id=wid, creator_id=uid, filename="summary-fixture.tif",
                        content_type="image/tiff", expected_size=1, expected_sha256="0" * 64,
                        staging_key=uuid4().hex, sealed_key=uuid4().hex, status="pending", expires_at=end)
        db.add(upload)
        db.flush()
        for status, created in [
            ("pending_dispatch", start), ("queued", start), ("running", start),
            ("succeeded", end - timedelta(hours=1)), ("failed", start), ("failed", end),
        ]:
            finished = created + timedelta(seconds=60) if status == "succeeded" else None
            db.add(Analysis(workspace_id=wid, creator_id=uid, upload_id=upload.id,
                            options={"export_rasters": False, "export_vectors": False, "calculate_area": False},
                            model_version="synthetic-test", status=status, idempotency_key=uuid4().hex,
                            fingerprint="0" * 64, created_at=created, started_at=created if finished else None,
                            queued_at=created if finished else None, completed_at=finished, attempts=2,
                            result_summary={
                                "statistics": {"water_coverage": 0},
                                "area_analytics": {"water_area_km2": 0},
                                "warnings": ["Synthetic warning"],
                                "timing": {"inference_ms": "not numeric"},
                                "geospatial_metadata": {"crs": "EPSG:3857", "bounds": {
                                    "left": 0, "bottom": 0, "right": 1113194.9079, "top": 1118889.9749,
                                }},
                            } if geographic_fixture and status == "succeeded" else None))


def test_summary_and_filtered_list(migrated):
    app = app_for(migrated)
    with TestClient(app, base_url=ORIGIN) as client:
        owner, headers, _ = sign_in(client)
        _, outsider, _ = sign_in(client)
        workspace = client.post("/api/v1/workspaces", json={"name": "Summary fixture"}, headers=headers).json()
        wid, uid = UUID(workspace["id"]), UUID(owner["id"])
        path = f"/api/v1/workspaces/{wid}/analysis-summary"
        start = datetime(2026, 1, 1, tzinfo=UTC)
        end = start + timedelta(days=3)
        dates = {"start": start.isoformat(), "end": end.isoformat()}
        assert client.get(path, headers=outsider).status_code == 404
        assert client.get(path).status_code == 401
        assert client.get(path, params={"start": dates["start"]}, headers=headers).status_code == 422
        empty = client.get(path, params=dates, headers=headers).json()
        assert empty["total"] == 0 and empty["processing_duration"] is None
        assert empty["distributions"] == {}
        assert len(empty["days"]) == 3
        seed(app.state.database.sessions, wid, uid, start, end, geographic_fixture=True)
        summary = client.get(path, params=dates, headers=headers).json()
        assert summary["total"] == 5
        assert set(summary["counts"].values()) == {1}
        assert sum(summary["days"][1]["counts"].values()) == 0
        assert summary["processing_duration"] == {"samples": 1, "mean_seconds": 60, "min_seconds": 60, "max_seconds": 60}
        zero = {"samples": 1, "minimum": 0, "p25": 0, "median": 0, "p75": 0, "maximum": 0}
        assert summary["distributions"]["water_coverage"] == zero
        assert summary["distributions"]["queue_seconds"] == zero
        assert "inference_ms" not in summary["distributions"]
        assert summary["geographic_references"] == {"EPSG:3857": 1}
        assert summary["geographic_cells"] == [{"west": 0, "south": 0, "analyses": 1}]
        assert summary["succeeded_with_warnings"] == 1
        overview = client.get(path, params={**dates, "include_measurements": "false"}, headers=headers).json()
        assert {key: overview[key] for key in ("total", "days", "counts", "processing_duration")} == {
            key: summary[key] for key in ("total", "days", "counts", "processing_duration")
        }
        assert overview["distributions"] == {} and overview["succeeded_with_warnings"] is None
        filtered = client.get(path, params={**dates, "model_version": "synthetic-test", "status": "failed"}, headers=headers).json()
        assert filtered["total"] == 1 and filtered["distributions"] == {}
        assert filtered["model_versions"] == ["synthetic-test"]
        page = client.get("/api/v1/analyses", params={**dates, "status": "succeeded", "workspace_id": str(wid)}, headers=headers).json()
        assert [item["status"] for item in page["items"]] == ["succeeded"]
        assert page["items"][0]["source_filename"] == "summary-fixture.tif"
        scoped = {"workspace_id": str(wid), **dates, "limit": 1}
        assert client.get("/api/v1/analyses", params={**scoped, "model_version": "absent"}, headers=headers).json()["items"] == []
        first = client.get("/api/v1/analyses", params=scoped, headers=headers).json()
        second = client.get("/api/v1/analyses", params={**scoped, "offset": first["next_offset"]}, headers=headers).json()
        assert first["items"][0]["id"] != second["items"][0]["id"]
        assert second["items"][0]["source_filename"] == "summary-fixture.tif"
        assert client.get("/api/v1/analyses", params=scoped, headers=outsider).status_code == 404
        assert client.get("/api/v1/analyses", headers=outsider).json()["items"] == []


@pytest.mark.skipif(os.getenv("PHASE456L_ANALYTICS_BENCHMARK") != "1", reason="Opt-in synthetic workload")
def test_analytics_query_benchmark(migrated):
    app = app_for(migrated)
    with TestClient(app, base_url=ORIGIN) as client:
        owner, headers, _ = sign_in(client)
        workspace = client.post("/api/v1/workspaces", json={"name": "Analytics performance fixture"}, headers=headers).json()
        wid, uid = UUID(workspace["id"]), UUID(owner["id"])
        end = datetime.now(UTC)
        start = end - timedelta(days=14)
        with app.state.database.sessions.begin() as db:
            upload = Upload(workspace_id=wid, creator_id=uid, filename="performance.tif",
                            content_type="image/tiff", expected_size=1, expected_sha256="0" * 64,
                            staging_key=uuid4().hex, sealed_key=uuid4().hex, status="pending", expires_at=end)
            db.add(upload)
            db.flush()
            for group in range(3):
                db.execute(insert(Analysis), [{
                    "id": uuid4(), "workspace_id": wid, "creator_id": uid, "upload_id": upload.id,
                    "model_version": "benchmark-v1", "options": {}, "status": "succeeded",
                    "idempotency_key": uuid4().hex, "fingerprint": "0" * 64,
                    "created_at": start + timedelta(days=group, minutes=index),
                    "queued_at": start + timedelta(days=group, minutes=index, seconds=1),
                    "started_at": start + timedelta(days=group, minutes=index, seconds=2),
                    "completed_at": start + timedelta(days=group, minutes=index, seconds=5),
                    "result_summary": {"statistics": {"water_coverage": index % 100, "valid_pixels": 4096},
                                       "geospatial_metadata": {"crs": "EPSG:4326", "bounds": {
                                           "left": 72, "bottom": 32.9, "right": 72.1, "top": 33,
                                       }}},
                } for index in range(500)])
            plan = db.execute(text(
                "EXPLAIN (ANALYZE, FORMAT JSON) SELECT count(*) FROM analyses "
                "WHERE workspace_id = :wid AND created_at >= :start AND created_at < :end"
            ), {"wid": wid, "start": start, "end": end}).scalar_one()[0]
            print(f"analytics_date_count_sql_ms={plan['Execution Time']} rows=1500")
        path = f"/api/v1/workspaces/{wid}/analysis-summary"
        filters = {"start": start.isoformat(), "end": end.isoformat()}
        for mode in ("true", "false"):
            elapsed = []
            for index in range(9):
                begin = perf_counter()
                response = client.get(path, headers=headers, params={**filters, "include_measurements": mode})
                duration = (perf_counter() - begin) * 1000
                assert response.status_code == 200 and response.json()["total"] == 1500
                if index >= 2:
                    elapsed.append(round(duration, 2))
            print(f"analytics_include_measurements={mode} median_ms={median(elapsed)} samples_ms={elapsed}")
