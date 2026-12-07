"""Create a synthetic SAR-shaped GeoTIFF and compare direct pipeline output.

Run inside the dedicated Linux worker to keep rasterio and torch out of the API.
"""

import base64
import json
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.transform import from_origin

from app.core.inference import InferenceSettings
from app.workers.inference_pipeline import InferencePipeline


def write_fixture(path, *, count=2, reversed_bands=False, crs="EPSG:4326", invalid=False, width=544):
    coordinates = np.arange(width, dtype=np.float32)
    pattern = coordinates[:, None] + coordinates[None, :]
    vv = np.where(pattern % 260 < 130, -19.0, -7.0).astype("float32")
    vh = (vv - 6).astype("float32")
    vv[:5, :5] = -9999
    vh[:5, :5] = -9999
    if invalid:
        vv.fill(-9999)
        vh.fill(-9999)
    with rasterio.open(
        path, "w", driver="GTiff", width=width, height=width, count=count, dtype="float32",
        crs=crs, transform=from_origin(67, 25, .0001, .0001), nodata=-9999, compress="deflate",
    ) as dataset:
        for index in range(1, count + 1):
            dataset.write(vv if index == 1 else vh, index)
        if count == 2:
            dataset.descriptions = ("VH", "VV") if reversed_bands else ("VV", "VH")


def main():
    limits = InferenceSettings()
    opts = {"export_rasters": True, "export_vectors": True, "calculate_area": True}
    with TemporaryDirectory(dir=limits.work_dir) as temp:
        root = Path(temp)
        source = root / "input.tif"
        fixtures = {}
        for name, params in {
            "valid": {}, "all_invalid": {"invalid": True}, "bands": {"count": 3},
            "order": {"reversed_bands": True}, "crs": {"crs": None},
            "oversized": {"width": 2001},
        }.items():
            write_fixture(source, **params)
            fixtures[name] = base64.b64encode(source.read_bytes()).decode()
        source.write_bytes(base64.b64decode(fixtures["valid"]))
        pipe = InferencePipeline(limits, "1.0.0")
        pipe.validate(source, opts)
        result = pipe.run(source, root / "direct", opts)
        comparison = {}
        for name in sorted(set(result.artifacts) - {"analysis_report", "manifest"}):
            with result.get_artifact_path(name).open("rb") as art:
                comparison[name] = file_digest(art, "sha256").hexdigest()
        print(json.dumps({
            "fixtures": fixtures, "direct": comparison, "statistics": result.statistics,
            "area": result.area_analytics, "timing": result.timing, "tiling": result.tiling,
        }))


if __name__ == "__main__":
    main()
