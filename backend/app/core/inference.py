from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class InferenceSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="FLOODVISION_INFERENCE_", env_file=".env", extra="ignore", frozen=True,
        hide_input_in_errors=True,
    )

    bundle_dir: Path | None = None
    manifest_sha256: str | None = Field(None, pattern=r"^[a-fA-F0-9]{64}$")
    work_dir: Path | None = None
    reconciliation_enabled: bool = False
    device: Literal["cpu"] = "cpu"
    threads: int = Field(1, ge=1, le=16)
    lease_seconds: int = Field(60, ge=5, le=600)
    heartbeat_seconds: int = Field(10, ge=1, le=120)
    task_seconds: int = Field(180, ge=10, le=1800)
    max_attempts: int = Field(3, ge=1, le=10)
    queued_recovery_seconds: int = Field(600, ge=30, le=86400)
    max_input_bytes: int = Field(16 * 1024**2, ge=1, le=128 * 1024**2)
    max_pixels: int = Field(4_000_000, ge=1, le=16_000_000)
    max_tiles: int = Field(64, ge=1, le=256)
    vector_pixels: int = Field(500_000, ge=1, le=4_000_000)
    vector_regions: int = Field(5_000, ge=1, le=100_000)
    accumulator_mib: int = Field(64, ge=1, le=512)
    scratch_bytes: int = Field(512 * 1024**2, ge=1024**2, le=8 * 1024**3)

    @model_validator(mode="after")
    def validate_timing(self):
        if self.heartbeat_seconds * 2 >= self.lease_seconds:
            raise ValueError("Heartbeat interval must be less than half the attempt lease")
        if self.vector_pixels > self.max_pixels or self.max_input_bytes >= self.scratch_bytes:
            raise ValueError("Vector and input limits must fit inside raster and scratch budgets")
        return self
