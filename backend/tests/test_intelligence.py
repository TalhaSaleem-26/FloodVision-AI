from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.integrations.intelligence import Area, IntelligenceSettings, discover
from app.models.intelligence import Notification, WatchRun, WatchZone
from app.services.intelligence import tick
from test_postgres import ORIGIN, app_for, parallel, sign_in

pytestmark = pytest.mark.postgres


def test_watch_scheduling_and_notification_isolation(migrated, monkeypatch):
    app = app_for(migrated)
    with TestClient(app, base_url=ORIGIN) as client:
        owner, owner_headers, _ = sign_in(client)
        member, member_headers, _ = sign_in(client)
        _, outsider_headers, _ = sign_in(client)
        wid = client.post("/api/v1/workspaces", headers=owner_headers, json={"name": "Watch fixture"}).json()["id"]
        path = f"/api/v1/workspaces/{wid}"
        sessions = app.state.database.sessions
        assert client.post(path + "/members", headers=owner_headers, json={"user_id": member["id"], "role": "viewer"}).status_code == 201
        assert client.get(path + "/activity", headers=outsider_headers).status_code == 404
        assert client.get(path + "/activity/stream", headers=outsider_headers).status_code == 404
        search = {"bounds": [72, 32, 73, 33], "start": "2025-01-01", "end": "2025-01-02"}
        response = client.post(path + "/intelligence/discovery", headers=member_headers, json=search)
        assert response.json()["catalog"] == "disabled"
        monkeypatch.setenv("FLOODVISION_INTELLIGENCE_PROVIDER_MODE", "fixture")
        fixture = client.post(path + "/intelligence/discovery", headers=member_headers, json=search).json()
        assert fixture["catalog"] == "simulated" and fixture["scenes"][0]["compatibility"] == "unverified"
        assert all(item["kind"] == "simulated" for item in fixture["series"])
        form = {"name": "Watch test", "bounds": search["bounds"], "enabled": True, "notify": True}
        assert client.post(path + "/watch-zones", headers=member_headers, json=form).status_code == 403
        created = client.post(path + "/watch-zones", headers=owner_headers, json=form)
        assert created.status_code == 201, created.text
        zid = UUID(created.json()["id"])
        zone_path = path + f"/watch-zones/{zid}"
        assert client.get(zone_path + "/runs", headers=outsider_headers).status_code == 404
        settings = IntelligenceSettings(provider_mode="fixture", scheduler_enabled=True)
        parallel(*(lambda: tick(sessions, settings) for _ in range(2)))
        runs = client.get(zone_path + "/runs", headers=member_headers).json()
        assert len(runs) == 1 and runs[0]["state"] == "succeeded"
        with sessions.begin() as db:
            run = db.get(WatchRun, UUID(runs[0]["id"]))
            run.state = "running"
            run.lease_until = datetime.now(UTC) - timedelta(seconds=1)
        tick(sessions, settings)
        with sessions.begin() as db:
            run = db.get(WatchRun, UUID(runs[0]["id"]))
            assert run.attempts == 2 and run.state == "succeeded"
            assert db.get(WatchZone, zid).last_success is not None
            assert db.scalars(select(Notification)).first() is None
            notice = Notification(workspace_id=UUID(wid), zone_id=zid, recipient_id=UUID(member["id"]),
                                  scene_id="notification-contract-fixture", title="Test notification")
            db.add(notice)
            db.flush()
            notice_path = path + f"/notifications/{notice.id}/read"
        assert (awaited := client.get(path + "/notifications", headers=owner_headers)).json() == [], awaited.text
        assert client.post(notice_path, headers=owner_headers).status_code == 404
        assert client.post(notice_path, headers=member_headers).json()["read_at"] is not None
        assert client.get("/api/v1/intelligence/operator", headers=owner_headers).status_code == 404
        monkeypatch.setenv("FLOODVISION_INTELLIGENCE_OPERATOR_IDS", f'["{owner["id"]}"]')
        assert client.get("/api/v1/intelligence/operator", headers=owner_headers).json()["database"] == "available"
        simulated = discover(settings, Area(bounds=tuple(search["bounds"]), start=date(2025, 1, 1), end=date(2025, 1, 2)))
        provider_response = simulated.model_copy(update={"mode": "public_noncommercial", "catalog": "available"})
        monkeypatch.setattr("app.services.intelligence.discover", lambda *_: provider_response)
        for _ in range(2):
            with sessions.begin() as db:
                db.get(WatchZone, zid).next_check = datetime.now(UTC) - timedelta(seconds=1)
            tick(sessions, IntelligenceSettings(provider_mode="public_noncommercial", scheduler_enabled=True))
        assert len(client.get(path + "/notifications", headers=owner_headers).json()) == 1
        assert len(client.get(path + "/notifications", headers=member_headers).json()) == 2
        assert client.delete(path + "/members/" + member["id"], headers=owner_headers).status_code == 204
        assert client.get(path + "/notifications", headers=member_headers).status_code == 404
