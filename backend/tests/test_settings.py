import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_defaults():
    settings = Settings()
    assert settings.model_dump() == {
        "app_name": "FloodVision AI API", "app_version": "0.1.0",
        "environment": "development", "debug": False, "api_prefix": "/api/v1",
        "host": "127.0.0.1", "port": 8000, "log_level": "INFO", "cors_origins": (),
        "cors_credentials": False, "docs_enabled": None, "health_timeout_seconds": 0.5,
    }
    assert settings.openapi_enabled


def test_dotenv_and_environment_precedence(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text(
        'FLOODVISION_APP_NAME="Test API"\nFLOODVISION_PORT=8001\n'
        'FLOODVISION_CORS_ORIGINS=["http://localhost:5173","https://[::1]:9443"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("FLOODVISION_PORT", "9001")
    settings = Settings()
    assert settings.app_name == "Test API"
    assert settings.port == 9001
    assert settings.cors_origins == ("http://localhost:5173", "https://[::1]:9443")
    assert Settings(port=9002).port == 9002


@pytest.mark.parametrize("overrides", [
    {"environment": "staging"}, {"port": 0}, {"port": 65536}, {"log_level": "TRACE"},
    {"api_prefix": "/api/"}, {"api_prefix": "api"}, {"api_prefix": "/health/live"},
    {"cors_origins": ["*"]}, {"cors_origins": ["https://host/path"]},
    {"cors_origins": ["https://user@host"]}, {"cors_origins": ["https://host?token=x"]},
    {"cors_origins": ["https://host#fragment"]}, {"cors_origins": ["https://host:443"]},
    {"cors_origins": ["https://host:zero"]}, {"cors_origins": ["https://host:0"]},
    {"cors_origins": ["https://HOST"]}, {"cors_credentials": True},
    {"cors_origins": ["https://example..com"]}, {"cors_origins": ["https://-example.com"]},
    {"cors_origins": ["https://example.com:"]}, {"cors_origins": ["https://example.com:0444"]},
    {"environment": "production", "debug": True},
    {"environment": "production", "docs_enabled": True},
    {"environment": "production", "cors_origins": ["http://localhost"]},
    {"health_timeout_seconds": 0}, {"health_timeout_seconds": 11}, {"app_version": "latest"},
])
def test_invalid_settings(overrides):
    with pytest.raises(ValidationError):
        Settings(**overrides)
