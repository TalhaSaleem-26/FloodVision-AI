import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.database.session import SCHEMA_HEAD


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in os.environ:
        if key.upper().startswith("FLOODVISION_"):
            monkeypatch.delenv(key)


@pytest.fixture
def app():
    return create_app(Settings(environment="test"))


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client

# Shared integration database fixtures. The app fixtures remain per test.
ROOT = Path(__file__).resolve().parents[1]
CORE = {
    "users", "workspaces", "memberships", "refresh_sessions", "audit_events", "uploads",
    "analyses", "outbox_events", "analysis_attempts", "artifacts",
    "analysis_raster_layers", "analysis_batches", "analysis_batch_children", "analysis_reports",
    "watch_zones", "watch_runs", "workspace_notifications", "copilot_conversations",
}


@pytest.fixture(scope="session")
def database_urls():
    names = ("PHASE453_TEST_MIGRATION_URL", "PHASE453_TEST_DATABASE_URL")
    if not all(os.environ.get(name) for name in names):
        pytest.skip("Set both PHASE453_TEST_* URLs for the disposable PostgreSQL/PostGIS database")
    urls = tuple(SecretStr(os.environ[name]) for name in names)
    for name, url in zip(names, urls, strict=True):
        try:
            parsed = make_url(url.get_secret_value())
        except (ArgumentError, ValueError):
            pytest.fail(f"{name} must be a valid PostgreSQL URL", pytrace=False)
        if parsed.host != "127.0.0.1" or parsed.database != "floodvision_test":
            pytest.fail("Refusing to use a database outside the intended local disposable test database", pytrace=False)
    return urls


@pytest.fixture(scope="session")
def migrated(database_urls):
    from test_postgres import app_for
    migration_url, runtime_url = database_urls
    engine = create_engine(make_url(migration_url.get_secret_value()), hide_parameters=True,
                           connect_args={"connect_timeout": 3})
    config = Config(str(ROOT / "alembic.ini"))
    with pytest.MonkeyPatch.context() as env:
        env.setenv("FLOODVISION_MIGRATION_URL", migration_url.get_secret_value())
        try:
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT current_database()")) == "floodvision_test"
                assert connection.scalar(text("SELECT PostGIS_Version()"))
                existing = set(inspect(connection).get_table_names())
                if existing & (CORE | {"alembic_version"}):
                    pytest.fail("Start a fresh disposable test container before running the suite", pytrace=False)
            command.upgrade(config, "0001_postgis")
            with TestClient(app_for(runtime_url)) as client:
                result = client.get("/health/ready")
                assert result.status_code == 503
                assert result.json()["checks"]["database_schema"] == "unhealthy"
            command.upgrade(config, "0002_identity")
            existing_user = uuid4()
            with engine.begin() as connection:
                connection.execute(text(
                    "INSERT INTO users (id, email, display_name, password_hash) "
                    "VALUES (:id, 'migration-sentinel@example.com', 'Migration sentinel', 'synthetic')"
                ), {"id": existing_user})
            command.upgrade(config, "0003_orchestration")
            existing_event = uuid4()
            with engine.begin() as connection:
                connection.execute(text(
                    "INSERT INTO outbox_events (id, kind, aggregate_id, payload, request_id, state, attempts) "
                    "VALUES (:id, 'analysis.run', :aggregate, '{}', 'migration-check', 'published', 1)"
                ), {"id": existing_event, "aggregate": uuid4()})
            command.upgrade(config, "head")
            command.check(config)
            with engine.connect() as connection:
                schema = inspect(connection)
                assert CORE <= set(schema.get_table_names())
                assert schema.get_pk_constraint("memberships")["constrained_columns"] == ["workspace_id", "user_id"]
                assert schema.get_unique_constraints("users")[0]["name"] == "uq_users_email"
                assert connection.scalar(text("SELECT version_num FROM alembic_version")) == SCHEMA_HEAD
                assert connection.scalar(text("SELECT id FROM users WHERE id = :id"), {"id": existing_user})
                assert connection.scalar(text("SELECT id FROM outbox_events WHERE id = :id"), {"id": existing_event})
            command.downgrade(config, "0007_analysis_reports")
            with engine.connect() as connection:
                remaining = set(inspect(connection).get_table_names())
                assert "watch_zones" not in remaining and "analysis_reports" in remaining
            command.upgrade(config, "head")
            command.check(config)
            command.downgrade(config, "0006_analysis_batches")
            with engine.connect() as connection:
                remaining = set(inspect(connection).get_table_names())
                assert "analysis_reports" not in remaining and "analysis_batches" in remaining
            command.upgrade(config, "head")
            command.check(config)
            command.downgrade(config, "0005_raster_layers")
            with engine.connect() as connection:
                remaining = set(inspect(connection).get_table_names())
                assert not {"analysis_batches", "analysis_batch_children"} & remaining
                assert "analyses" in remaining and "analysis_raster_layers" in remaining
            command.upgrade(config, "head")
            command.check(config)
            command.downgrade(config, "0004_inference")
            with engine.connect() as connection:
                assert "analysis_raster_layers" not in inspect(connection).get_table_names()
                assert "artifacts" in inspect(connection).get_table_names()
                assert connection.scalar(text("SELECT id FROM outbox_events WHERE id = :id"), {"id": existing_event})
            command.upgrade(config, "head")
            command.check(config)
            command.downgrade(config, "0003_orchestration")
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT id FROM outbox_events WHERE id = :id"), {"id": existing_event})
                assert "artifacts" not in inspect(connection).get_table_names()
            command.downgrade(config, "0002_identity")
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT id FROM users WHERE id = :id"), {"id": existing_user})
                assert "uploads" not in inspect(connection).get_table_names()
            command.downgrade(config, "base")
            with engine.connect() as connection:
                assert not CORE & set(inspect(connection).get_table_names())
                assert connection.scalar(text("SELECT PostGIS_Version()"))
            command.upgrade(config, "head")
        except SQLAlchemyError as error:
            pytest.fail(f"Disposable database setup failed ({type(error).__name__}). Check fixture connectivity and migrations.", pytrace=False)
        finally:
            engine.dispose()
    return runtime_url
