import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.orchestration import OrchestrationSettings
from app.database.config import PersistenceSettings
from app.main import create_app


@pytest.mark.parametrize("values", [
    {"s3_access_key": "one"},
    {"s3_endpoint": "http://example.test/signed?q=secret"},
    {"redis_url": "https://redis.example.test"},
    {"redis_url": "redis://redis.example.test?ssl_cert_reqs=none"},
    {"s3_bucket": "invalid bucket"},
])
def test_invalid_config_is_rejected_without_echo(values):
    with pytest.raises(ValidationError) as caught:
        OrchestrationSettings(**values)
    assert "secret" not in str(caught.value) and "ssl_cert_reqs" not in str(caught.value)


def test_production_transport_requirements():
    with pytest.raises(ValueError, match="storage requires HTTPS"):
        OrchestrationSettings(s3_bucket="production", s3_endpoint="http://storage.example.test").validate_production()
    with pytest.raises(ValueError, match="Redis requires TLS"):
        OrchestrationSettings(redis_url="redis://redis.example.test").validate_production()
    settings = Settings(environment="production")
    storage = OrchestrationSettings(s3_bucket="production", redis_url="rediss://redis.example.test")
    db = PersistenceSettings(
        database_url="postgresql+psycopg://db.example.test/platform",
        auth_signing_key="synthetic production settings signing key",
        auth_origin="https://app.example.test",
    )
    with pytest.raises(ValueError, match="database TLS"):
        create_app(settings, db, storage)
    assert db.model_copy(update={
        "database_sslmode": "verify-full", "database_sslrootcert": "/configuration/ca.pem",
    }).connection_tls() == {"sslmode": "verify-full", "sslrootcert": "/configuration/ca.pem"}


def test_bootstrap_requires_explicit_endpoint():
    from app.integrations.bootstrap import main
    with pytest.raises(SystemExit, match="explicit S3 endpoint"):
        main()
