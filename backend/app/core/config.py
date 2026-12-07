"""Settings shared by the app factory and development launcher."""

import re
from ipaddress import IPv6Address
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FLOODVISION_", env_file=".env", env_file_encoding="utf-8",
        extra="ignore", frozen=True, hide_input_in_errors=True,
    )

    app_name: str = Field("FloodVision AI API", min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$")
    app_version: str = Field("0.1.0", pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    host: str = Field("127.0.0.1", min_length=1)
    port: int = Field(8000, ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    cors_origins: tuple[str, ...] = ()
    cors_credentials: bool = False
    docs_enabled: bool | None = None
    health_timeout_seconds: float = Field(0.5, gt=0, le=10)

    @field_validator("api_prefix")
    @classmethod
    def validate_prefix(cls, value: str) -> str:
        if not re.fullmatch(r"(?:/[a-z0-9][a-z0-9-]*)+", value):
            raise ValueError("API prefix must contain lowercase path segments")
        if value.split("/")[1] in {"health", "docs", "redoc"}:
            raise ValueError("API prefix overlaps an operational or documentation route")
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        for value in values:
            parts = urlsplit(value)
            host = parts.hostname or ""
            port = parts.port
            if ":" in host:
                authority = f"[{IPv6Address(host).compressed}]"
            else:
                labels = host.split(".")
                if len(host) > 253 or not all(
                    re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                    for label in labels
                ):
                    raise ValueError("CORS origins require a valid hostname")
                authority = host
            default_port = {"http": 80, "https": 443}.get(parts.scheme)
            if port is not None and port != default_port:
                authority += f":{port}"
            if (
                default_port is None
                or value != f"{parts.scheme}://{authority}"
                or port == 0
            ):
                raise ValueError("CORS origins must be explicit canonical HTTP(S) origins")
        return values

    @model_validator(mode="after")
    def validate_environment(self) -> "Settings":
        if self.cors_credentials and not self.cors_origins:
            raise ValueError("Credentialed CORS requires explicit origins")
        if self.environment == "production":
            if self.debug or self.docs_enabled:
                raise ValueError("Production disables debug and API documentation")
            if any(not origin.startswith("https://") for origin in self.cors_origins):
                raise ValueError("Production CORS origins must use HTTPS")
        return self

    @property
    def openapi_enabled(self) -> bool:
        if self.docs_enabled is None:
            return self.environment != "production"
        return self.docs_enabled
