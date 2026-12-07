"""Read-only comparison of canonical categorical masks in their common native grid."""

from base64 import b64encode
from io import BytesIO
from math import atanh, cos, isclose, isfinite, radians, sin, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import numpy as np
import rasterio
from PIL import Image
from rasterio.io import MemoryFile
from rasterio.transform import array_bounds
from rasterio.windows import Window

from app.schemas.temporal import REVISION, Exposure, TemporalResult, TemporalWork

MAX_PIXELS = 1_048_576
MAX_BYTES = 24 * 1024**2
INVALID = 255
CLASSES = ("persistent_non_water", "newly_predicted_water", "receding_predicted_water", "persistent_predicted_water")
PALETTE = {
    0: (34, 51, 68), 1: (57, 218, 200), 2: (251, 166, 98), 3: (89, 145, 246), INVALID: (95, 93, 108),
}


class Incompatible(ValueError):
    pass


def validate_grid(raster):
    transform = raster.transform
    west, south, east, north = raster.bounds
    if (raster.count != 1 or raster.crs is None or raster.crs.to_epsg() != 4326
            or (raster.dtypes[0], raster.nodata) not in {("int8", -1), ("uint8", INVALID)}):
        raise Incompatible("The comparison requires a canonical 8-bit WGS84 mask with explicit nodata.")
    if (not all(map(isfinite, tuple(transform))) or transform.b or transform.d
            or not (0 < transform.a <= 1 and -1 <= transform.e < 0)
            or not (-180 <= west < east <= 180 and -90 <= south < north <= 90)):
        raise Incompatible("The comparison requires north-up WGS84 grids within supported geographic bounds.")


def intersect(first, second):
    for raster in (first, second):
        validate_grid(raster)
    a, b = first.transform, second.transform
    if not (isclose(a.a, b.a, rel_tol=1e-10) and isclose(a.e, b.e, rel_tol=1e-10)):
        raise Incompatible("The source masks have different spatial resolutions.")
    col, row = (b.c - a.c) / a.a, (b.f - a.f) / a.e
    if abs(col - round(col)) > 1e-6 or abs(row - round(row)) > 1e-6:
        raise Incompatible("The source grids are offset by fractional cells.")
    col, row = round(col), round(row)
    left, top = max(0, col), max(0, row)
    width = min(first.width, col + second.width) - left
    height = min(first.height, row + second.height) - top
    if width <= 0 or height <= 0:
        raise Incompatible("The source grids have no geographic overlap.")
    if width * height > MAX_PIXELS:
        raise Incompatible("The overlap exceeds the local comparison pixel limit.")
    window = Window(left, top, width, height)
    return window, Window(left - col, top - row, width, height)


def mask(raster, window):
    source = raster.read(1, window=window, masked=True)
    invalid = np.ma.getmaskarray(source)
    if np.any(~invalid & (source.data != 0) & (source.data != 1)):
        raise Incompatible("A source mask contains unsupported class values.")
    cells = source.data.astype(np.uint8)
    cells[invalid] = INVALID
    return cells


def latitude_integral(latitude):
    flattening = 1 / 298.257223563
    eccentricity = sqrt(2 * flattening - flattening**2)
    latitude_sine = sin(radians(latitude))
    scaled = eccentricity * latitude_sine
    return (latitude_sine / (1 - scaled**2) + atanh(scaled) / eccentricity) / 2


def cell_areas(transform, height):
    flattening = 1 / 298.257223563
    scale = 6378137**2 * (1 - (2 * flattening - flattening**2)) * radians(transform.a)
    edges = [latitude_integral(transform.f + index * transform.e) for index in range(height + 1)]
    return -np.diff(edges) * scale


def exposure_fixture(changed, transform, areas, bounds):
    height, width = changed.shape
    mid, west = (height + 1) // 2, (width + 1) // 2
    road_row = height // 2
    latitude = radians(transform.f + (road_row + 0.5) * transform.e)
    flattening = 1 / 298.257223563
    radius = 6378137 / sqrt(1 - (2 * flattening - flattening**2) * sin(latitude)**2)
    road_cell_length = radians(transform.a) * radius * cos(latitude)
    intersection = changed * areas[:, None]
    houses = [(0, 0), (height - 1, width - 1)]
    houses = list(dict.fromkeys(houses))
    return Exposure(
        buildings_intersected=sum(bool(changed[row, col]) for row, col in houses),
        buildings_total=len(houses),
        road_intersected_m=float(changed[road_row].sum()) * road_cell_length,
        agricultural_intersected_m2=float(intersection[:mid, :west].sum()),
        estimated_population=float(intersection.sum() * 100 / (areas.sum() * width)),
        population_cell_bounds=bounds,
        administrative_intersected_m2={"Synthetic north": float(intersection[:mid].sum()),
                                      "Synthetic south": float(intersection[mid:].sum())},
        footprint_windows={"building A": (0, 0, 1, 1), "building B": (width - 1, height - 1, 1, 1),
                           "road": (0, road_row, width, 1), "cropland": (0, 0, west, mid),
                           "north district": (0, 0, width, mid), "population": (0, 0, width, height)},
    )


def image(cells, palette):
    height, width = cells.shape
    ratio = min(1, 640 / max(width, height))
    rgb = np.zeros((height, width, 3), dtype=np.uint8)
    for value, color in palette.items():
        rgb[cells == value] = color
    with BytesIO() as content:
        preview = Image.fromarray(rgb).resize((max(1, round(width * ratio)), max(1, round(height * ratio))),
                                             Image.Resampling.NEAREST)
        preview.save(content, format="PNG")
        return b64encode(content.getvalue()).decode("ascii")


def compare(first, second, fixtures=False, export=False, source_digests=None):
    first_window, second_window = intersect(first, second)
    before, after = mask(first, first_window), mask(second, second_window)
    valid = (before != INVALID) & (after != INVALID)
    if not valid.any():
        raise Incompatible("The overlapping grids have no common valid coverage.")
    classes = np.full(before.shape, INVALID, dtype=np.uint8)
    classes[valid] = before[valid] * 2 + after[valid]
    transform = first.window_transform(first_window)
    height, width = classes.shape
    if export:
        with MemoryFile() as output:
            with output.open(driver="GTiff", width=width, height=height, count=1, dtype="uint8", nodata=INVALID,
                             crs=first.crs, transform=transform, compress="deflate") as destination:
                destination.write(classes, 1)
                provenance = {"before_sha256": source_digests[0], "after_sha256": source_digests[1]} if source_digests else {}
                destination.update_tags(revision=REVISION, **provenance,
                                        **{f"class_{index}": name for index, name in enumerate(CLASSES)})
            return output.read()
    areas = cell_areas(transform, height)
    bounds = array_bounds(height, width, transform)
    counts = {name: int((classes == index).sum()) for index, name in enumerate(CLASSES)}
    counts["invalid"] = int((~valid).sum())
    statistics = {name: float((classes == index).sum(axis=1) @ areas) for index, name in enumerate(CLASSES)}
    statistics["net_predicted_water_change"] = statistics[CLASSES[1]] - statistics[CLASSES[2]]
    statistics["comparable_valid"] = float(valid.sum(axis=1) @ areas)
    statistics["invalid"] = float((~valid).sum(axis=1) @ areas)
    mask_palette = {0: PALETTE[0], 1: PALETTE[3], INVALID: PALETTE[INVALID]}
    return TemporalResult(bounds=bounds, width=width, height=height, counts=counts, area_m2=statistics,
                          previews={"before": image(before, mask_palette), "after": image(after, mask_palette),
                                    "change": image(classes, PALETTE)},
                          exposure=exposure_fixture(classes == 1, transform, areas, bounds) if fixtures else None)


def compare_stored(storage, work: TemporalWork, export=False):
    with TemporaryDirectory(prefix="fv-temporal-") as temporary:
        before, after = (Path(temporary) / name for name in ("before.tif", "after.tif"))
        deadline = monotonic() + 8
        for location, artifact in ((before, work.before), (after, work.after)):
            storage.download_verified(artifact.key, location, artifact.size_bytes, artifact.sha256, deadline, MAX_BYTES)
        with rasterio.Env(GDAL_CACHEMAX=24_000_000, GDAL_PAM_ENABLED="NO", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
            with rasterio.open(before, driver="GTiff") as first, rasterio.open(after, driver="GTiff") as second:
                return compare(first, second, work.reference_fixture, export, (work.before.sha256, work.after.sha256))
