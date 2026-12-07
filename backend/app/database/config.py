from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.core.config import Settings


class PersistenceSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FLOODVISION_", env_file=".env", env_file_encoding="utf-8",
        extra="ignore", frozen=True, hide_input_in_errors=True,
    )

    database_url: SecretStr | None = None
    migration_url: SecretStr | None = None
    database_pool_size: int = Field(5, ge=1, le=20)
    database_pool_timeout: float = Field(2, gt=0, le=10)
    database_sslmode: Literal["prefer", "require", "verify-ca", "verify-full"] = "prefer"
    database_sslrootcert: str | None = None
    auth_signing_key: SecretStr | None = None
    auth_origin: str = "http://127.0.0.1:8000"
    auth_cookie_secure: bool = True
    auth_cookie_samesite: Literal["strict", "lax"] = "strict"
    auth_access_seconds: int = Field(600, ge=60, le=900)
    auth_refresh_seconds: int = Field(604800, ge=300, le=2592000)
    auth_issuer: str = Field("floodvision-api", min_length=1, max_length=120)
    auth_audience: str = Field("floodvision-web", min_length=1, max_length=120)

    @field_validator("database_url", "migration_url")
    @classmethod
    def validate_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        try:
            url = make_url(value.get_secret_value())
            valid = url.drivername == "postgresql+psycopg" and url.database and not url.query
        except (ArgumentError, ValueError, TypeError):
            valid = False
        if not valid:
            raise ValueError("Expected a PostgreSQL Psycopg URL with a database and no query options")
        return value

    @field_validator("auth_origin")
    @classmethod
    def validate_auth_origin(cls, value: str) -> str:
        Settings.validate_origins((value,))
        return value

    @model_validator(mode="after")
    def validate_signing_key(self) -> "PersistenceSettings":
        if self.auth_signing_key and len(self.auth_signing_key.get_secret_value().encode()) < 32:
            raise ValueError("Authentication signing key must contain at least 32 bytes")
        return self

    def validate_api(self, settings: Settings) -> None:
        if self.database_url and not self.auth_signing_key:
            raise ValueError("A signing key is required when the API database is configured")
        if settings.environment == "production" and (
            not self.auth_cookie_secure
            or (self.database_url and not self.auth_origin.startswith("https://"))
        ):
            raise ValueError("Production authentication requires an HTTPS origin and secure cookies")
        if not self.auth_cookie_secure and not self.auth_origin.startswith((
            "http://localhost:", "http://127.0.0.1:", "http://[::1]:",
        )):
            raise ValueError("Insecure cookies require an explicit local HTTP origin")

    def connection_tls(self) -> dict[str, str]:
        options = {"sslmode": self.database_sslmode}
        if self.database_sslrootcert:
            options["sslrootcert"] = self.database_sslrootcert
        return options
