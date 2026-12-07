from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class RasterSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FLOODVISION_RASTER_", env_file=".env", extra="ignore")

    renderer_url: str | None = None
    renderer_token: SecretStr | None = Field(None, min_length=32)
    max_pixels: int = Field(16_777_216, ge=65_536, le=67_108_864)
    max_bytes: int = Field(100 * 1024**2, ge=1, le=256 * 1024**2)
    work_dir: str | None = None
    generation_seconds: int = Field(120, ge=15, le=240)
