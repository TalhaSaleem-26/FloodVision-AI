import asyncio
import json
import re
import runpy

import httpx
import pytest


def test_workspace_role_openapi(app):
    schemas = app.openapi()["components"]["schemas"]
    workspace = schemas["WorkspaceView"]
    assert workspace["properties"]["current_member_role"] == {"$ref": "#/components/schemas/WorkspaceRole"}
    assert "current_member_role" in workspace["required"]
    assert schemas["WorkspaceRole"]["enum"] == ["owner", "editor", "viewer"]
    for name in ("WorkspaceCreate", "WorkspaceUpdate"):
        assert "current_member_role" not in schemas[name]["properties"]
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from app.api.dependencies import get_settings
from app.api.health import get_readiness_checks
from app.core.config import Settings
from app.core.errors import ApplicationError
from app.core.middleware import request_id_context
from app.main import create_app


def test_factory_isolation_lifespan_and_logging(app, capsys):
    other = create_app()
    assert app is not other
    assert not app.state.started and not other.state.started
    for _ in range(2):
        with TestClient(app) as client:
            assert app.state.started and not other.state.started
            assert client.get("/health/live").json() == {"status": "live"}
        assert not app.state.started
    assert capsys.readouterr().err.count("GET /health/live 200") == 2


def test_service_version_and_di(app, client):
    response = client.get("/api/v1/info")
    assert response.json() == {"name": "FloodVision AI API", "version": "0.1.0", "api_version": "v1"}
    assert client.get("/api/v2/info").status_code == 404
    assert client.get("/api/v1/health/live").status_code == 404
    app.dependency_overrides[get_settings] = lambda: Settings(app_name="Override", app_version="1.2.3")
    assert client.get("/api/v1/info").json()["name"] == "Override"
    assert client.get("/api/v1/info").json()["version"] == "1.2.3"


def test_custom_prefix_and_openapi():
    with TestClient(create_app(Settings(api_prefix="/service/v1", app_version="2.1.3"))) as client:
        assert client.get("/api/v1/info").status_code == 404
        assert client.get("/service/v1/info").status_code == 200
        assert client.get("/docs").status_code == 200
        assert client.get("/redoc").status_code == 200
        schema = client.get("/openapi.json").json()
        assert schema["info"]["version"] == "2.1.3"
        assert "/service/v1/info" in schema["paths"]
        assert "503" in schema["paths"]["/health/ready"]["get"]["responses"]


@pytest.mark.parametrize("settings", [
    {"environment": "production"}, {"docs_enabled": False},
])
def test_disabled_documentation(settings):
    with TestClient(create_app(Settings(**settings))) as client:
        for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
            assert client.get(path).status_code == 404


def test_launcher_uses_settings(monkeypatch):
    monkeypatch.setenv("FLOODVISION_PORT", "9000")
    monkeypatch.setenv("FLOODVISION_HOST", "0.0.0.0")
    calls = []
    monkeypatch.setattr("uvicorn.run", lambda app, **kwargs: calls.append((app, kwargs)))
    runpy.run_module("app", run_name="__main__")
    app, kwargs = calls[0]
    assert app.state.settings.port == 9000
    assert kwargs["host"] == "0.0.0.0"
    assert kwargs["port"] == 9000
    assert kwargs["access_log"] is False


def test_readiness_reports_actual_scope(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {
            "application": "healthy", "postgresql": "unconfigured", "redis": "unconfigured",
            "object_storage": "unconfigured", "ml_workers": "unconfigured",
        },
    }


def test_readiness_failure_and_timeout(app, client):
    app.dependency_overrides[get_settings] = lambda: Settings(health_timeout_seconds=0.01)

    async def unhealthy(request):
        return False

    async def broken(request):
        raise RuntimeError("secret check detail")

    async def slow(request):
        await asyncio.sleep(60)
        pytest.fail("the check should have timed out")

    async def healthy(request):
        return True

    app.dependency_overrides[get_readiness_checks] = lambda: {
        "failure": unhealthy, "exception": broken, "timeout": slow, "working": healthy,
    }
    response = client.get("/health/ready", headers={"X-Request-ID": "readiness"})
    data = response.json()
    assert response.status_code == 503
    assert data["status"] == data["code"] == "not_ready"
    assert data["request_id"] == "readiness"
    assert {name: data["checks"][name] for name in ("failure", "exception", "timeout", "working")} == {
        "failure": "unhealthy", "exception": "unhealthy", "timeout": "unhealthy", "working": "healthy",
    }
    assert "secret" not in response.text


def test_readiness_before_lifespan(app):
    response = TestClient(app).get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["application"] == "unhealthy"


@pytest.mark.parametrize("headers", [
    {}, {"X-Request-ID": "with spaces"}, {"X-Request-ID": "x" * 65},
    [("X-Request-ID", "one"), ("X-Request-ID", "two")],
])
def test_generate_id_for_missing_or_invalid_header(client, headers):
    response = client.get("/health/live", headers=headers)
    assert re.fullmatch("[0-9a-f]{32}", response.headers["X-Request-ID"])
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_concurrent_request_context(app):
    async def run():
        started = asyncio.Event()

        @app.get("/context")
        async def inspect(request: Request):
            first = request_id_context.get()
            if first == "one":
                await started.wait()
            else:
                started.set()
            return [first, request_id_context.get(), request.state.request_id]

        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                results = await asyncio.wait_for(
                    asyncio.gather(*(
                        client.get("/context", headers={"X-Request-ID": rid})
                        for rid in ("one", "two")
                    )),
                    timeout=2,
                )
                for result, rid in zip(results, ("one", "two"), strict=True):
                    assert result.json() == [rid] * 3
                    assert result.headers["X-Request-ID"] == rid
        assert request_id_context.get() is None

    asyncio.run(run())


def test_error_contracts(app):
    class AnalysisConflict(ApplicationError):
        status = 409
        code = "analysis_conflict"
        public_message = "The requested operation conflicts."

    @app.get("/application-error")
    async def application():
        raise AnalysisConflict("private details")

    @app.get("/http-error")
    async def http():
        raise HTTPException(401, detail="private details", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/validate")
    async def validate(value: int):
        return value

    @app.get("/no-body")
    async def no_body():
        raise HTTPException(304, headers={"ETag": '"revision"'})

    @app.get("/nonstandard")
    async def nonstandard():
        raise HTTPException(499, detail="private details")

    @app.get("/boom")
    async def boom():
        raise RuntimeError("private details")

    with TestClient(app) as client:
        for method, path, status, code in (
            ("GET", "/application-error", 409, "analysis_conflict"),
            ("GET", "/http-error", 401, "http_401"),
            ("GET", "/validate?value=secret", 422, "validation_error"),
            ("GET", "/boom", 500, "internal_error"),
            ("GET", "/absent", 404, "http_404"),
            ("POST", "/api/v1/info", 405, "http_405"),
        ):
            response = client.request(method, path, headers={"X-Request-ID": "test-id"})
            assert response.status_code == status
            assert set(response.json()) == {"code", "message", "request_id"}
            assert response.json()["code"] == code
            assert response.json()["request_id"] == response.headers["X-Request-ID"] == "test-id"
            assert "secret" not in response.text and "private details" not in response.text
            if status == 401:
                assert response.headers["WWW-Authenticate"] == "Bearer"
            if status == 405:
                assert response.headers["Allow"] == "GET"
        cached = client.get("/no-body")
        assert cached.status_code == 304 and cached.content == b""
        assert cached.headers["ETag"] == '"revision"'
        assert client.get("/nonstandard").json()["message"] == "HTTP request failed."


def test_cors_and_unexpected_errors():
    origin = "https://frontend.example"
    app = create_app(Settings(cors_origins=(origin,), cors_credentials=True, debug=True))

    @app.get("/boom")
    async def boom():
        raise ValueError("C:/private/path")

    with TestClient(app) as client:
        headers = {"Origin": origin, "Access-Control-Request-Method": "GET",
                   "Access-Control-Request-Headers": "X-Request-ID, Authorization, Last-Event-ID"}
        good = client.options("/api/v1/info", headers=headers)
        assert good.status_code == 200
        assert good.headers["Access-Control-Allow-Origin"] == origin
        assert good.headers["Access-Control-Allow-Credentials"] == "true"
        assert "Last-Event-ID" in good.headers["Access-Control-Allow-Headers"]
        assert "X-Request-ID" in good.headers
        bad = client.options("/api/v1/info", headers={**headers, "Origin": "https://other.example"})
        assert bad.status_code == 400
        assert bad.json()["request_id"] == bad.headers["X-Request-ID"]
        assert "Access-Control-Allow-Origin" not in bad.headers
        failure = client.get("/boom", headers={"Origin": origin})
        assert failure.status_code == 500
        assert failure.headers["Access-Control-Allow-Origin"] == origin
        assert "X-Request-ID" in failure.headers["Access-Control-Expose-Headers"]
        assert "private" not in failure.text and "Traceback" not in failure.text


def test_structured_logs_exclude_sensitive_input(capsys):
    app = create_app(Settings(environment="production"))

    @app.post("/items/{item_id}")
    async def item(item_id: str):
        raise RuntimeError("private-exception")

    with TestClient(app) as client:
        assert client.post(
            "/items/private-segment?token=private-query",
            headers={"Authorization": "Bearer private-token", "Cookie": "id=private-cookie",
                     "X-Request-ID": "safe-id"},
            content="private-body",
        ).status_code == 500
        assert client.get("/private-unknown").status_code == 404

    logs = capsys.readouterr().err
    assert "private" not in logs
    found, missing = [json.loads(line) for line in logs.splitlines()]
    assert set(found) == {"timestamp", "level", "service", "request_id", "method", "route", "status", "duration_ms"}
    assert found["method"] == "POST" and found["service"] == "FloodVision AI API"
    assert found["route"] == "/items/{item_id}" and found["status"] == 500
    assert found["request_id"] == "safe-id" and found["level"] == "ERROR"
    assert found["duration_ms"] >= 0
    assert missing["route"] == "<unmatched>"
