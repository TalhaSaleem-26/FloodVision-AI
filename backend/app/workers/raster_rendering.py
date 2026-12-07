"""Raster-only runtime. Import from isolated raster processes."""

from math import isfinite
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio._vsiopener import FileContainer
from rasterio.io import MemoryFile
from rasterio.shutil import copy
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform, transform_bounds
from rasterio.windows import Window

SIZE = 256
MAX_ZOOM = 22
WORLD = 20037508.342789244
PROBABILITY_RAMP = np.array([[24, 36, 70], [50, 140, 177], [134, 245, 225]])


class InvalidRaster(ValueError):
    pass


def sample_pixel(opener, layer, longitude, latitude, max_pixels):
    band = 2 if layer == "vh" else 1
    sar = layer in {"vv", "vh"}
    with rasterio.Env(GDAL_CACHEMAX=32_000_000, GDAL_NUM_THREADS="1", GDAL_PAM_ENABLED="NO"):
        with rasterio.open("layer.tif", driver="GTiff", opener=opener) as src:
            if (src.crs is None or src.crs.to_epsg() not in {4326, 3857}
                    or src.count != (2 if sar else 1) or src.width * src.height > max_pixels
                    or not src.transform.determinant or not all(map(isfinite, src.transform))):
                return {"state": "unavailable"}
            if sar and tuple((label or "").strip().casefold() for label in src.descriptions) != ("vv", "vh"):
                return {"state": "unavailable"}
            x, y = transform("EPSG:4326", src.crs, [longitude], [latitude])
            if not isfinite(x[0]) or not isfinite(y[0]):
                return {"state": "outside_coverage"}
            row, column = map(int, src.index(x[0], y[0]))
            if not (0 <= row < src.height and 0 <= column < src.width):
                return {"state": "outside_coverage"}
            height, width = src.block_shapes[band - 1]
            if height * width * np.dtype(src.dtypes[band - 1]).itemsize > 16 * 1024**2:
                return {"state": "unavailable"}
            sample = src.read(band, window=Window(column, row, 1, 1), masked=True)[0, 0]
            if np.ma.is_masked(sample) or not isfinite(sample):
                return {"state": "nodata", "row": row, "column": column}
            value = float(sample)
            if ((layer == "water_mask" and value not in (0, 1))
                    or (layer == "water_probability" and not 0 <= value <= 1)):
                return {"state": "unavailable"}
            unit = (src.units[band - 1] or "").strip().lower()
            return {"state": "valid", "value": value, "row": row, "column": column,
                    "units": "dB" if sar and unit in {"db", "decibel", "decibels"} else None}


class SingleRaster(FileContainer):
    def __init__(self, size, reader):
        self.length = size
        self.reader = reader

    def open(self, path, mode="rb", **kwargs):
        if not self.isfile(path) or mode not in {"r", "rb"}:
            raise FileNotFoundError()
        return self.reader()

    def isfile(self, path):
        return str(path) == "layer.tif"

    def isdir(self, path):
        return False

    def ls(self, path):
        return []

    def mtime(self, path):
        return 0

    def rm(self, path):
        raise PermissionError()

    def size(self, path):
        return self.length if self.isfile(path) else 0


def derive(source: Path, target: Path, layer: str, max_pixels: int):
    band = 2 if layer == "vh" else 1
    sar = layer in {"vv", "vh"}
    categorical = layer == "water_mask"
    staging = target.with_suffix(".intermediate.tif")
    with rasterio.Env(GDAL_CACHEMAX=32_000_000, GDAL_NUM_THREADS="1", GDAL_PAM_ENABLED="NO"):
        with rasterio.open(source, driver="GTiff") as src:
            if (src.crs is None or src.crs.to_epsg() not in {4326, 3857}
                    or src.width * src.height > max_pixels or src.count != (2 if sar else 1)
                    or not all(isfinite(value) for value in src.transform)
                    or not src.transform.determinant):
                raise InvalidRaster("unsupported_raster_metadata")
            bounds = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
            west, south, east, north = bounds
            if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
                raise InvalidRaster("unsupported_geographic_extent")
            tags = src.descriptions
            if sar and tuple((label or "").strip().casefold() for label in tags) != ("vv", "vh"):
                raise InvalidRaster("unverified_sar_bands")
            profile = {
                "driver": "GTiff", "width": src.width, "height": src.height, "count": 1,
                "dtype": "float32", "nodata": float("nan"), "crs": src.crs,
                "transform": src.transform, "tiled": True, "blockxsize": SIZE, "blockysize": SIZE,
                "compress": "deflate",
            }
            with rasterio.open(staging, "w", **profile) as dst:
                for _, window in dst.block_windows():
                    values = src.read(band, window=window, masked=True, out_dtype="float32").filled(np.nan)
                    values[~np.isfinite(values)] = np.nan
                    valid = values[np.isfinite(values)]
                    if ((categorical and np.any((valid != 0) & (valid != 1)))
                            or (layer == "water_probability" and np.any((valid < 0) | (valid > 1)))):
                        raise InvalidRaster("invalid_prediction_values")
                    dst.write(values, 1, window=window)
        copy(staging, target, driver="COG", BLOCKSIZE=SIZE, COMPRESS="DEFLATE",
             OVERVIEW_RESAMPLING="NEAREST" if categorical else "AVERAGE", NUM_THREADS="1")
        with rasterio.open(target) as cog:
            if cog.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG":
                raise InvalidRaster("invalid_cog_layout")
    return list(bounds)


def tile_bounds(z: int, x: int, y: int):
    if not 0 <= z <= MAX_ZOOM or not (0 <= x < 2 ** z and 0 <= y < 2 ** z):
        raise ValueError("invalid_tile_coordinates")
    step = 2 * WORLD / 2 ** z
    return -WORLD + x * step, WORLD - (y + 1) * step, -WORLD + (x + 1) * step, WORLD - y * step


def render_tile(source, layer: str, z: int, x: int, y: int, *, opener=None):
    transform = from_bounds(*tile_bounds(z, x, y), SIZE, SIZE)
    categorical = layer == "water_mask"
    with rasterio.Env(GDAL_CACHEMAX=32_000_000, GDAL_NUM_THREADS="1", GDAL_PAM_ENABLED="NO"):
        with rasterio.open(source, driver="GTiff", opener=opener) as cog, WarpedVRT(
            cog, crs="EPSG:3857", transform=transform, width=SIZE, height=SIZE,
            nodata=float("nan"), resampling=Resampling.nearest if categorical else Resampling.bilinear,
            warp_mem_limit=32,
        ) as vrt:
            values = vrt.read(1)
        valid = np.isfinite(values)
        rgba = np.zeros((4, SIZE, SIZE), dtype="uint8")
        samples = values[valid]
        if categorical:
            rgb = np.where(samples[:, None] == 1, [33, 199, 238], [38, 49, 66])
        elif layer == "water_probability":
            rgb = np.column_stack([np.interp(samples, [0, .5, 1], channel) for channel in PROBABILITY_RAMP.T])
        else:
            limits = (-30, 5) if layer == "vv" else (-35, 0)
            gray = np.interp(samples, limits, [0, 255])
            rgb = np.repeat(gray[:, None], 3, axis=1)
        rgba[:3, valid] = rgb.T
        rgba[3, valid] = 255
        with MemoryFile() as output:
            with output.open(driver="PNG", width=SIZE, height=SIZE, count=4, dtype="uint8") as image:
                image.write(rgba)
            return output.read()
