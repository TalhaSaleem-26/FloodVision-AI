from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from redis import Redis


class OrchestrationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FLOODVISION_", env_file=".env", extra="ignore",
        frozen=True, hide_input_in_errors=True,
    )

    s3_bucket: str | None = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")
    s3_endpoint: str | None = None
    s3_browser_endpoint: str | None = None
    s3_region: str = "us-east-1"
    s3_addressing: Literal["auto", "path", "virtual"] = "auto"
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None
    redis_url: SecretStr | None = None
    queue_namespace: str = Field("floodvision", pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    io_timeout: float = Field(3, gt=0, le=30)
    storage_retries: int = Field(2, ge=1, le=5)
    presign_seconds: int = Field(300, ge=10, le=900)
    upload_bytes: int = Field(16 * 1024**2, ge=1, le=128 * 1024**2)
    pending_uploads: int = Field(4, ge=1, le=100)
    reserved_bytes: int = Field(32 * 1024**2, ge=1, le=10 * 1024**3)
    stored_bytes: int = Field(128 * 1024**2, ge=1, le=100 * 1024**3)
    pending_analyses: int = Field(10, ge=1, le=1000)
    batch_files: int = Field(10, ge=1, le=100)
    global_analyses: int = Field(100, ge=1, le=10000)
    max_backlog: int = Field(100, ge=1, le=10000)
    outbox_batch: int = Field(10, ge=1, le=100)
    retry_limit: int = Field(5, ge=1, le=20)
    verification_seconds: int = Field(90, ge=10, le=600)
    redis_visibility_seconds: int = Field(900, ge=300, le=14400)
    model_version: str = Field("1.0.0", min_length=1, max_length=64)

    @model_validator(mode="after")
    def validate_infrastructure(self):
        if bool(self.s3_access_key) != bool(self.s3_secret_key):
            raise ValueError("Configure both S3 credentials or use the provider chain")
        for endpoint in (self.s3_endpoint, self.s3_browser_endpoint):
            if endpoint:
                url = urlsplit(endpoint)
                if (url.scheme not in {"https", "http"} or not url.hostname or url.username
                        or url.path not in {"", "/"} or url.query or url.fragment):
                    raise ValueError("Storage endpoint must be an HTTP(S) origin")
        if self.redis_url:
            url = urlsplit(self.redis_url.get_secret_value())
            if url.scheme not in {"redis", "rediss"} or not url.hostname or url.query or url.fragment:
                raise ValueError("Broker requires a standard Redis URL without query parameters")
        return self

    def validate_production(self):
        if self.s3_bucket and any(endpoint and not endpoint.startswith("https://")
                                   for endpoint in (self.s3_endpoint, self.s3_browser_endpoint)):
            raise ValueError("Production storage requires HTTPS")
        if self.redis_url and not self.redis_url.get_secret_value().startswith("rediss://"):
            raise ValueError("Production Redis requires TLS")

    def redis_client(self):
        return Redis.from_url(
            self.redis_url.get_secret_value(), socket_connect_timeout=self.io_timeout,
            socket_timeout=self.io_timeout,
        )
