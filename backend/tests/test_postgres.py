"""Integration tests run only against the explicitly selected empty Compose test database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api.v1.auth import COOKIE
from app.core.config import Settings
from app.database.config import PersistenceSettings
from app.main import create_app
from app.models.identity import AuditEvent, Membership, RefreshSession, User, Workspace

ORIGIN = "http://127.0.0.1:8013"
AUTH = "/api/v1/auth"
WORK = "/api/v1/workspaces"
PASSWORD = "Synthetic integration password 123"
pytestmark = pytest.mark.postgres


def app_for(url, *, secure=False):
    return create_app(Settings(environment="test", health_timeout_seconds=2), PersistenceSettings(
        database_url=url, auth_signing_key="synthetic test signing key for integration only",
        auth_origin=ORIGIN, auth_cookie_secure=secure,
    ))


@pytest.fixture
def api(migrated):
    app = app_for(migrated)
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, app.state.database.sessions
    assert app.state.database is None and app.state.security is None


def payload():
    return {"email": f"User-{uuid4().hex}@example.com", "display_name": "Synthetic user", "password": PASSWORD}


def sign_in(client, data=None):
    data = data or payload()
    account = client.post(AUTH + "/register", json=data)
    assert account.status_code == 201
    response = client.post(AUTH + "/token", json={k: data[k] for k in ("email", "password")}, headers={"Origin": ORIGIN})
    assert response.status_code == 200
    return account.json(), {"Authorization": "Bearer " + response.json()["access_token"]}, response


def parallel(*actions):
    barrier = Barrier(len(actions))

    def run(action):
        barrier.wait(timeout=5)
        return action()

    with ThreadPoolExecutor(max_workers=len(actions)) as pool:
        return list(pool.map(run, actions))


def test_readiness_and_rollback(api):
    client, sessions = api
    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["checks"] == {
        "application": "healthy", "postgresql": "healthy", "database_schema": "healthy",
        "redis": "unconfigured", "object_storage": "unconfigured", "ml_workers": "unconfigured",
    }
    with sessions() as db:
        with pytest.raises(IntegrityError):
            db.execute(text("INSERT INTO workspaces (id,name,creator_id) VALUES (:id,'x',:owner)"),
                       {"id": uuid4(), "owner": uuid4()})
        db.rollback()
        assert db.scalar(text("SELECT 1")) == 1
        candidate = f"{uuid4().hex}@example.com"
        db.add(User(email=candidate, display_name="x", password_hash="synthetic"))
        db.flush()
    with sessions() as db:
        assert db.scalar(select(User).where(User.email == candidate)) is None
        assert db.scalar(text("SELECT has_table_privilege(current_user, 'audit_events', 'INSERT')"))
        assert not db.scalar(text("SELECT has_table_privilege(current_user, 'audit_events', 'DELETE')"))
        assert not db.scalar(text("SELECT has_table_privilege(current_user, 'alembic_version', 'UPDATE')"))


def test_workspace_and_owner_rollback_together(api):
    client, sessions = api
    _, headers, _ = sign_in(client)
    name = f"Atomic failure {uuid4().hex}"

    def fail_membership(session, flush_context, instances):
        if any(isinstance(row, Membership) for row in session.new):
            raise SQLAlchemyError("synthetic write failure")

    event.listen(sessions, "before_flush", fail_membership)
    try:
        response = client.post(WORK, json={"name": name}, headers=headers)
    finally:
        event.remove(sessions, "before_flush", fail_membership)
    assert response.status_code == 503
    assert "synthetic write failure" not in response.text
    with sessions() as db:
        assert db.scalar(select(Workspace.id).where(Workspace.name == name)) is None
        assert db.scalar(select(AuditEvent.id).where(
            AuditEvent.request_id == response.headers["X-Request-ID"],
        )) is None


def test_database_failure_is_sanitized(migrated):
    from sqlalchemy.engine import make_url
    unavailable = make_url(migrated.get_secret_value()).set(port=1)
    with TestClient(app_for(unavailable.render_as_string(hide_password=False)), base_url=ORIGIN) as client:
        assert client.get("/health/live").status_code == 200
        failed = client.get("/health/ready")
        assert failed.status_code == 503
        assert failed.json()["checks"]["postgresql"] == "unhealthy"
        result = client.post(AUTH + "/register", json=payload())
        assert result.status_code == 503
        assert result.json()["code"] == "database_unavailable"
        assert "psycopg" not in result.text


def test_registration_limits_and_concurrent_duplicate(api):
    client, sessions = api
    data = payload()
    for invalid in ({"email": "invalid"}, {"password": "x" * 129}, {"platform_role": "administrator"}):
        assert client.post(AUTH + "/register", json={**data, **invalid}).status_code == 422
    over = client.post(AUTH + "/register", content="x" * 8193)
    assert over.status_code == 413 and over.json()["request_id"] == over.headers["X-Request-ID"]
    responses = parallel(*(lambda: client.post(AUTH + "/register", json=data) for _ in range(2)))
    assert sorted(result.status_code for result in responses) == [201, 409]
    assert client.post(AUTH + "/register", json=data).json()["code"] == "duplicate_account"
    record = next(result.json() for result in responses if result.status_code == 201)
    assert record["email"] == data["email"].lower() and record["platform_role"] == "user"
    assert "password_hash" not in record and "status" not in record
    with sessions() as db:
        match = db.scalar(select(User).where(User.email == record["email"]))
        assert match.password_hash.startswith("$argon2id$")


def test_login_origin_cookie_and_disabled_user(api, migrated):
    client, sessions = api
    data = payload()
    account, headers, logged_in = sign_in(client, data)
    assert client.get(AUTH + "/me", headers=headers).json()["id"] == account["id"]
    assert client.get(AUTH + "/me").status_code == 401
    token_data = {k: data[k] for k in ("email", "password")}
    for bad_origin in ({}, {"Origin": "https://unknown.example"}):
        assert client.post(AUTH + "/token", json=token_data, headers=bad_origin).status_code == 403
        assert client.post(AUTH + "/refresh", headers=bad_origin).status_code == 403
        assert client.post(AUTH + "/logout", headers=bad_origin).status_code == 403
    cookies = logged_in.headers["set-cookie"].lower()
    assert "httponly" in cookies and "samesite=strict" in cookies and "path=/api/v1/auth" in cookies
    assert "secure" not in cookies and "refresh_token" not in logged_in.json()
    with TestClient(app_for(migrated, secure=True), base_url=ORIGIN) as secure:
        response = secure.post(AUTH + "/token", json=token_data, headers={"Origin": ORIGIN})
        assert "Secure" in response.headers["set-cookie"]
    invalid = {"Origin": ORIGIN}
    generic = client.post(AUTH + "/token", json={**token_data, "password": "wrong"}, headers=invalid)
    unknown = client.post(AUTH + "/token", json={**token_data, "email": "unknown@example.com"}, headers=invalid)
    assert generic.status_code == unknown.status_code == 401
    assert generic.json()["message"] == unknown.json()["message"]
    from uuid import UUID
    with sessions.begin() as db:
        db.get(User, UUID(account["id"])).status = "disabled"
    assert client.get(AUTH + "/me", headers=headers).status_code == 401
    assert client.post(AUTH + "/token", json=token_data, headers=invalid).status_code == 401


def test_refresh_rotation_concurrent_reuse_and_logout(api):
    client, sessions = api
    _, headers, login = sign_in(client)
    first = login.cookies[COOKIE]
    client.cookies.clear()

    def rotate():
        return client.post(AUTH + "/refresh", headers={"Origin": ORIGIN, "Cookie": f"{COOKIE}={first}"})

    results = parallel(rotate, rotate)
    assert sorted(result.status_code for result in results) == [200, 401]
    winner = next(result for result in results if result.status_code == 200)
    assert winner.cookies[COOKIE] != first
    assert client.get(AUTH + "/me", headers=headers).status_code == 401
    assert client.get(AUTH + "/me", headers={
        "Authorization": "Bearer " + winner.json()["access_token"]
    }).status_code == 401
    with sessions() as db:
        assert db.scalar(select(AuditEvent.id).where(
            AuditEvent.request_id == next(r for r in results if r.status_code == 401).headers["X-Request-ID"],
            AuditEvent.action == "auth.refresh_reuse",
        ))
        assert db.scalar(select(RefreshSession).where(RefreshSession.digest == first)) is None

    _, headers, _ = sign_in(client)
    assert client.post(AUTH + "/logout", headers={"Origin": ORIGIN}).status_code == 204
    assert client.get(AUTH + "/me", headers=headers).status_code == 401
    assert client.post(AUTH + "/logout", headers={"Origin": ORIGIN}).status_code == 204


def test_expired_refresh_and_rehash(api):
    from uuid import UUID
    from argon2 import PasswordHasher
    client, sessions = api
    data = payload()
    user, _, _ = sign_in(client, data)
    with sessions.begin() as db:
        refresh = db.scalar(select(RefreshSession).where(RefreshSession.user_id == UUID(user["id"])))
        refresh.expires_at = datetime.now(UTC) - timedelta(seconds=5)
        db.get(User, UUID(user["id"])).password_hash = PasswordHasher(time_cost=1).hash(PASSWORD)
    assert client.post(AUTH + "/refresh", headers={"Origin": ORIGIN}).status_code == 401
    assert client.post(AUTH + "/token", json={"email": data["email"], "password": PASSWORD},
                       headers={"Origin": ORIGIN}).status_code == 200
    with sessions() as db:
        assert "m=19456,t=2,p=1" in db.get(User, UUID(user["id"])).password_hash


def test_workspaces_and_membership_policies(api):
    client, sessions = api
    owner, owner_headers, _ = sign_in(client)
    editor, editor_headers, _ = sign_in(client)
    viewer, viewer_headers, _ = sign_in(client)
    _, stranger_headers, _ = sign_in(client)
    first = client.post(WORK, json={"name": "First"}, headers=owner_headers)
    second = client.post(WORK, json={"name": "Second"}, headers=owner_headers)
    assert first.status_code == second.status_code == 201
    wid = first.json()["id"]
    path = f"{WORK}/{wid}"
    members = path + "/members"
    assert client.get(path, headers=stranger_headers).status_code == 404
    assert client.get(WORK, headers=stranger_headers).json()["items"] == []
    assert client.get(WORK + "?limit=0", headers=owner_headers).status_code == 422
    page = client.get(WORK + "?limit=1", headers=owner_headers).json()
    assert page["items"][0]["name"] == "Second" and page["next_offset"] == 1
    assert client.get(WORK + "?limit=1&offset=1", headers=owner_headers).json()["items"][0]["id"] == wid
    assert client.get(members, headers=owner_headers).json()["items"][0]["role"] == "owner"
    assert client.patch(path, json={"name": None}, headers=owner_headers).status_code == 422
    assert client.patch(path, json={"description": "Synthetic"}, headers=owner_headers).json()["description"] == "Synthetic"
    assert client.post(members, json={"user_id": str(uuid4()), "role": "viewer"}, headers=owner_headers).status_code == 404
    for account, headers, role in ((editor, editor_headers, "editor"), (viewer, viewer_headers, "viewer")):
        body = {"user_id": account["id"], "role": role}
        assert client.post(members, json=body, headers=owner_headers).status_code == 201
        assert client.post(members, json=body, headers=owner_headers).status_code == 409
        assert client.get(path, headers=headers).status_code == 200
        assert client.get(f"{WORK}/{second.json()['id']}", headers=headers).status_code == 404
        assert client.get(members, headers=headers).status_code == 403
        assert client.patch(path, json={"name": "denied"}, headers=headers).status_code == 403
        assert client.post(members, json=body, headers=headers).status_code == 403
        assert client.patch(f"{members}/{owner['id']}", json={"role": "viewer"}, headers=headers).status_code == 403
    assert client.delete(f"{members}/{owner['id']}", headers=owner_headers).status_code == 409
    assert client.delete(f"{members}/{viewer['id']}", headers=owner_headers).status_code == 204
    assert client.get(path, headers=viewer_headers).status_code == 404
    with sessions() as db:
        from uuid import UUID
        assert db.get(Workspace, UUID(wid)).creator_id == UUID(owner["id"])
        assert db.get(Membership, (UUID(wid), UUID(owner["id"]))).role == "owner"
        events = list(db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == UUID(wid))))
        assert {event.action for event in events} == {"workspace.create", "workspace.update", "member.add", "member.remove"}
        assert all(event.details == {} and event.request_id for event in events)


def test_workspace_views_report_the_current_callers_role(api):
    client, _ = api
    _, owner, _ = sign_in(client)
    member, caller, _ = sign_in(client)
    _, stranger, _ = sign_in(client)
    primary = client.post(WORK, json={"name": "Role test"}, headers=owner).json()
    secondary = client.post(WORK, json={"name": "Another workspace"}, headers=caller).json()
    assert set(primary) == {"id", "name", "description", "created_at", "updated_at", "current_member_role"}
    assert primary["current_member_role"] == secondary["current_member_role"] == "owner"
    path = f"{WORK}/{primary['id']}"
    roster = path + "/members"
    member_path = f"{roster}/{member['id']}"
    assert client.get(path).status_code == client.get(WORK).status_code == 401
    assert client.get(path, headers=stranger).status_code == 404
    assert client.post(roster, headers=owner, json={"user_id": member["id"], "role": "editor"}).status_code == 201
    for role in ("editor", "viewer"):
        assert client.get(path, headers=caller).json()["current_member_role"] == role
        items = client.get(WORK, headers=caller).json()["items"]
        assert {item["id"]: item["current_member_role"] for item in items} == {
            primary["id"]: role, secondary["id"]: "owner",
        }
        assert client.get(roster, headers=caller).status_code == 403
        assert client.get(path, headers=owner).json()["current_member_role"] == "owner"
        if role == "editor":
            assert client.patch(member_path, headers=owner, json={"role": "viewer"}).status_code == 200
    assert client.patch(path, headers=owner, json={"name": "Updated"}).json()["current_member_role"] == "owner"
    assert client.patch(path, headers=owner, json={"current_member_role": "viewer"}).status_code == 422
    assert client.post(WORK, headers=owner, json={"name": "Rejected", "current_member_role": "owner"}).status_code == 422
    assert client.delete(member_path, headers=owner).status_code == 204
    assert client.get(path, headers=caller).status_code == 404
    assert [item["id"] for item in client.get(WORK, headers=caller).json()["items"]] == [secondary["id"]]


def test_simultaneous_owner_demotions_preserve_an_owner(api):
    client, _ = api
    first, first_headers, _ = sign_in(client)
    second, second_headers, _ = sign_in(client)
    wid = client.post(WORK, json={"name": "Concurrent"}, headers=first_headers).json()["id"]
    path = f"{WORK}/{wid}/members"
    assert client.post(path, json={"user_id": second["id"], "role": "owner"}, headers=first_headers).status_code == 201
    results = parallel(
        lambda: client.patch(f"{path}/{first['id']}", json={"role": "editor"}, headers=first_headers),
        lambda: client.patch(f"{path}/{second['id']}", json={"role": "editor"}, headers=second_headers),
    )
    assert sorted(result.status_code for result in results) == [200, 409]
    remaining = next(headers for headers in (first_headers, second_headers)
                     if client.get(path, headers=headers).status_code == 200)
    roles = [item["role"] for item in client.get(path, headers=remaining).json()["items"]]
    assert sorted(roles) == ["editor", "owner"]
