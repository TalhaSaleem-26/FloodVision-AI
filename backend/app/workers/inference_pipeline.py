"""Only the dedicated worker imports the model and geospatial dependencies."""

from hashlib import file_digest
from pathlib import Path
from shutil import disk_usage
from time import perf_counter

import rasterio
import torch
from floodvision.inference.area_analyzer import AreaAnalyzer
from floodvision.inference.exceptions import GeospatialError, InputValidationError
from floodvision.inference.pipeline import FloodInferencePipeline
from floodvision.inference.pipeline_config import PipelineConfig
from floodvision.inference.validator import InputValidator


class ResourceLimit(Exception):
    pass


class BundleMismatch(Exception):
    pass


class AreaIncompatible(GeospatialError):
    pass


class InferencePipeline:
    def __init__(self, cfg, expected_model):
        start = perf_counter()
        if cfg.bundle_dir is None or cfg.work_dir is None or cfg.manifest_sha256 is None:
            raise BundleMismatch()
        self.cfg = cfg
        self.manifest_sha256 = self.manifest_hash(cfg.bundle_dir)
        if self.manifest_sha256 != cfg.manifest_sha256.lower():
            raise BundleMismatch()
        torch.set_num_threads(cfg.threads)
        torch.set_num_interop_threads(1)
        self.pipeline = FloodInferencePipeline(cfg.bundle_dir, config=PipelineConfig(
            device=cfg.device, require_crs=True, allow_unverified_band_order=False,
            max_pixels=cfg.max_pixels, max_tiles=cfg.max_tiles,
            max_vector_pixels=cfg.vector_pixels, max_regions=cfg.vector_regions,
            memory_budget_mib=cfg.accumulator_mib, work_dir=cfg.work_dir,
        ))
        info = self.pipeline.get_model_info()
        if (
            info["model_version"] != expected_model or info["threshold"] != 0.5
            or info["input_bands"] != ["VV", "VH"] or info["training_mode"]
            or (info["tile_height"], info["tile_width"]) != (512, 512)
        ):
            raise BundleMismatch()
        self.info = {
            **info, "manifest_sha256": self.manifest_sha256,
            "model_load_ms": round((perf_counter() - start) * 1000, 2),
        }
        self.validator = InputValidator(require_crs=True, allow_unverified_band_order=False)

    @staticmethod
    def manifest_hash(bundle_dir: Path):
        with (bundle_dir / "manifest.json").open("rb") as manifest:
            return file_digest(manifest, "sha256").hexdigest()

    def validate(self, source, options):
        with source.open("rb") as header:
            if header.read(4) not in {b"II*\0", b"MM\0*", b"II+\0", b"MM\0+"}:
                raise InputValidationError("A TIFF container is required.")
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_PAM_ENABLED="NO"):
            metadata = self.validator.validate_raster(source, require_tile_size=False)
        if options["calculate_area"]:
            try:
                AreaAnalyzer(metadata)
            except GeospatialError as exc:
                raise AreaIncompatible(str(exc)) from exc
        pixels = metadata.width * metadata.height
        estimated = source.stat().st_size + pixels * (130 if options["export_vectors"] else 24)
        if (
            pixels > self.cfg.max_pixels
            or (options["export_vectors"] and pixels > self.cfg.vector_pixels)
            or estimated > self.cfg.scratch_bytes or estimated > disk_usage(source.parent).free
        ):
            raise ResourceLimit()
        return metadata

    def run(self, source, output, options):
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_PAM_ENABLED="NO"):
            return self.pipeline.predict(source, output, **options)
