"""Private PNG renderer. Deploy without a public listener."""

from collections import OrderedDict
from base64 import b64encode
from concurrent.futures import Future
from threading import BoundedSemaphore, Lock
from hmac import compare_digest
import logging
from io import RawIOBase, SEEK_CUR, SEEK_END
from time import monotonic
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.orchestration import OrchestrationSettings
from app.core.raster import RasterSettings
from app.integrations.storage import S3Storage
from app.schemas.reports import ReportDocument, ReportMask
from app.schemas.temporal import TemporalWork
from app.workers.raster_rendering import SingleRaster, render_tile, sample_pixel

limits = RasterSettings()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
slots = BoundedSemaphore(2)
cache_lock = Lock()
cache = OrderedDict()
in_flight: dict[tuple, Future[bytes | None]] = {}
log = logging.getLogger(__name__)
sample_slots = BoundedSemaphore(1)
report_slots = BoundedSemaphore(1)
temporal_slots = BoundedSemaphore(1)


class Sample(BaseModel):
    key: str = Field(pattern=r"^workspaces/[a-f0-9-]{36}/(?:uploads/[a-f0-9-]{36}/sealed|analyses/[a-f0-9-]{36}/attempts/[a-f0-9-]{36}/water_(?:mask|probability)\.tif)$")
    layer: Literal["vv", "vh", "water_mask", "water_probability"]
    size: int = Field(gt=0, le=256 * 1024**2)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)


def authorize(authorization):
    if (not limits.renderer_token or not compare_digest(
            authorization.encode(), f"Bearer {limits.renderer_token.get_secret_value()}".encode())):
        raise HTTPException(404)


class Tile(BaseModel):
    key: str = Field(pattern=r"^raster/[a-f0-9-]{36}/[a-f0-9-]{36}/(?:vv|vh|water_mask|water_probability)/display-v1/[0-9a-f]{64}/[a-f0-9-]{36}\.tif$")
    layer: Literal["vv", "vh", "water_mask", "water_probability"]
    size: int = Field(gt=0, le=256 * 1024**2)
    z: int = Field(ge=0, le=22)
    x: int = Field(ge=0, le=4_194_303)
    y: int = Field(ge=0, le=4_194_303)


class RangeReader(RawIOBase):
    def __init__(self, storage, tile, deadline):
        self.storage, self.tile, self.deadline = storage, tile, deadline
        self.position = self.transferred = 0

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        position = offset + {0: 0, SEEK_CUR: self.position, SEEK_END: self.tile.size}[whence]
        if position < 0:
            raise OSError("Invalid raster offset")
        self.position = position
        return position

    def read(self, size=-1):
        available = max(0, self.tile.size - self.position)
        size = available if size < 0 else min(size, available)
        if not size:
            return b""
        if self.transferred + size > 24 * 1024**2 or monotonic() > self.deadline:
            raise OSError("Raster read budget exceeded")
        end = self.position + size - 1
        with self.storage.provider_call():
            result = self.storage.client.get_object(Bucket=self.storage.bucket, Key=self.tile.key,
                                                    Range=f"bytes={self.position}-{end}")
            body = result["Body"]
            try:
                if (result.get("ContentRange") != f"bytes {self.position}-{end}/{self.tile.size}"
                        or result.get("ContentLength") != size):
                    raise OSError("Invalid range response")
                data = body.read(size)
            finally:
                body.close()
        if len(data) != size:
            raise OSError("Incomplete raster range")
        self.position += size
        self.transferred += size
        return data


@app.post("/tile")
def tile_png(tile: Tile, authorization: Annotated[str, Header()] = ""):
    authorize(authorization)
    if (tile.layer != tile.key.split("/")[3] or tile.size > limits.max_bytes
            or tile.x >= 2 ** tile.z or tile.y >= 2 ** tile.z):
        raise HTTPException(422)
    cache_key = (tile.key, tile.size, tile.z, tile.x, tile.y)
    with cache_lock:
        saved = cache.pop(cache_key, None)
        if saved and saved[0] > monotonic():
            cache[cache_key] = saved
            return Response(saved[1], media_type="image/png", headers={"Cache-Control": "no-store"})
        flight = in_flight.get(cache_key)
        leader = flight is None
        if leader:
            if not slots.acquire(blocking=False):
                log.info("tile_capacity_rejected")
                raise HTTPException(429, headers={"Retry-After": "1"})
            flight = in_flight[cache_key] = Future()
    if not leader:
        try:
            png = flight.result(timeout=9)
        except TimeoutError:
            png = None
        if png is None:
            raise HTTPException(503, "Raster rendering unavailable")
        return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})
    png = None
    try:
        storage = S3Storage(OrchestrationSettings())
        try:
            deadline = monotonic() + 8
            opener = SingleRaster(tile.size, lambda: RangeReader(storage, tile, deadline))
            png = render_tile("layer.tif", tile.layer, tile.z, tile.x, tile.y, opener=opener)
        finally:
            storage.close()
    except Exception as error:
        png = None
        log.warning("tile_render_failed error_type=%s", type(error).__name__)
        raise HTTPException(503, "Raster rendering unavailable") from None
    finally:
        with cache_lock:
            if png is not None:
                cache[cache_key] = (monotonic() + 60, png)
                while len(cache) > 32:
                    cache.popitem(last=False)
            in_flight.pop(cache_key)
            flight.set_result(png)
            slots.release()
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/sample")
def sample(request: Sample, authorization: Annotated[str, Header()] = ""):
    authorize(authorization)
    suffix = "/sealed" if request.layer in {"vv", "vh"} else f"/{request.layer}.tif"
    if not request.key.endswith(suffix) or request.size > limits.max_bytes:
        return {"state": "unavailable"}
    if not sample_slots.acquire(blocking=False):
        raise HTTPException(429, headers={"Retry-After": "1"})
    try:
        storage = S3Storage(OrchestrationSettings())
        try:
            deadline = monotonic() + 5
            opener = SingleRaster(request.size, lambda: RangeReader(storage, request, deadline))
            return sample_pixel(opener, request.layer, request.longitude, request.latitude, limits.max_pixels)
        finally:
            storage.close()
    except Exception as error:
        log.warning("sample_failed error_type=%s", type(error).__name__)
        raise HTTPException(503, "Sampling temporarily unavailable") from None
    finally:
        sample_slots.release()


@app.post("/report/pdf")
def render_report(request: ReportDocument, authorization: Annotated[str, Header()] = ""):
    authorize(authorization)
    if not report_slots.acquire(blocking=False):
        raise HTTPException(429, headers={"Retry-After": "2"})
    try:
        from app.workers.report_pdf import build_pdf, mask_png

        preview = None
        if request.mask:
            storage = S3Storage(OrchestrationSettings())
            try:
                preview = mask_png(storage, request.mask, limits)
            finally:
                storage.close()
        return Response(build_pdf(request, preview), media_type="application/pdf", headers={"Cache-Control": "no-store"})
    except Exception as error:
        log.warning("report_render_failed error_type=%s", type(error).__name__)
        raise HTTPException(503, "Report rendering unavailable") from None
    finally:
        report_slots.release()


@app.post("/report/mask.png")
def report_snapshot(mask: ReportMask, authorization: Annotated[str, Header()] = ""):
    authorize(authorization)
    if not report_slots.acquire(blocking=False):
        raise HTTPException(429, headers={"Retry-After": "2"})
    try:
        from app.workers.report_pdf import mask_png

        storage = S3Storage(OrchestrationSettings())
        try:
            png, _, _ = mask_png(storage, mask, limits)
        finally:
            storage.close()
        return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})
    except Exception as error:
        log.warning("report_snapshot_failed error_type=%s", type(error).__name__)
        raise HTTPException(503, "Snapshot rendering unavailable") from None
    finally:
        report_slots.release()


@app.post("/temporal/{output}")
def render_temporal(output: Literal["compare", "export"], work: TemporalWork,
                    authorization: Annotated[str, Header()] = ""):
    authorize(authorization)
    if not temporal_slots.acquire(blocking=False):
        raise HTTPException(429, headers={"Retry-After": "2"})
    try:
        from app.workers.temporal import Incompatible, compare_stored

        storage = S3Storage(OrchestrationSettings())
        try:
            result = compare_stored(storage, work, export=output == "export")
            return {"tiff": b64encode(result).decode("ascii")} if output == "export" else result
        except Incompatible as error:
            return {"failure": str(error)}
        finally:
            storage.close()
    except Exception as error:
        log.warning("temporal_failed error_type=%s", type(error).__name__)
        raise HTTPException(503, "Temporal comparison temporarily unavailable") from None
    finally:
        temporal_slots.release()
