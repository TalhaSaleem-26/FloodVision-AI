from typing import Annotated, Literal
from uuid import UUID
from collections import OrderedDict
from threading import Lock
from time import monotonic

import httpx
from fastapi import APIRouter, Path, Query, Request, Response
from pydantic import BaseModel, ValidationError

from app.api.v1.auth import CurrentUser
from app.api.v1.orchestration import _visible_analysis
from app.core.errors import ApplicationError
from app.core.raster import RasterSettings
from app.database.session import DBSession
from app.services.orchestration import Conflict, admission_lock, workspace_access
from app.services.raster import LAYERS, current_layers, object_key, request_generation, sources

Layer = Literal["vv", "vh", "water_mask", "water_probability"]
Zoom = Annotated[int, Path(ge=0, le=22)]
Coordinate = Annotated[int, Path(ge=0, le=4_194_303)]
HEADERS = {"Cache-Control": "private, no-store"}
router = APIRouter(tags=["raster layers"])
sample_lock = Lock()
sample_counts = OrderedDict()

LEGENDS = {
    "vv": "VV source samples · display stretch −30 to +5 (intended for dB inputs)",
    "vh": "VH source samples · display stretch −35 to 0 (intended for dB inputs)",
    "water_mask": "Cyan · predicted surface water; slate · other valid pixels",
    "water_probability": "Dark blue to pale teal · 0 to 1 uncalibrated model probability",
}


class RasterUnavailable(ApplicationError):
    status = 503
    code = "raster_unavailable"
    public_message = "Raster delivery is temporarily unavailable."
    headers = HEADERS


class RasterCoordinates(ApplicationError):
    status = 422
    code = "invalid_tile_coordinates"
    public_message = "Tile coordinates are outside the requested zoom."
    headers = HEADERS


class RasterBusy(ApplicationError):
    status = 429
    code = "raster_busy"
    public_message = "Raster request capacity reached. Try again shortly."
    headers = {**HEADERS, "Retry-After": "1"}


class PixelSample(BaseModel):
    state: Literal["valid", "nodata", "outside_coverage", "unavailable"]
    value: float | None = None
    row: int | None = None
    column: int | None = None
    units: Literal["dB"] | None = None


def admit_sample(user_id):
    window = int(monotonic() // 10)
    with sample_lock:
        while sample_counts and next(iter(sample_counts))[0] < window:
            sample_counts.popitem(last=False)
        key = (window, user_id)
        count = sample_counts.get(key, 0)
        if count >= 32 or (not count and len(sample_counts) >= 2048):
            raise RasterBusy()
        sample_counts[key] = count + 1


class RasterView(BaseModel):
    layer: Layer
    state: Literal["unavailable", "not_requested", "pending", "ready", "failed"]
    bounds: tuple[float, float, float, float] | None = None
    min_zoom: int = 0
    max_zoom: int = 22
    legend: str


def view(layer, available, row=None):
    return RasterView(layer=layer, legend=LEGENDS[layer],
                      state=row.state if row else ("not_requested" if available else "unavailable"),
                      bounds=row.descriptor["bounds"] if row and row.descriptor else None)


@router.get("/analyses/{analysis_id}/raster-layers")
def list_layers(analysis_id: UUID, db: DBSession, user: CurrentUser, response: Response) -> list[RasterView]:
    analysis = _visible_analysis(db, user.id, analysis_id)
    available = sources(db, analysis)
    rows = current_layers(db, analysis, available)
    response.headers.update(HEADERS)
    return [view(layer, layer in available, rows.get(layer)) for layer in LAYERS]


@router.post("/analyses/{analysis_id}/raster-layers/{layer}", status_code=202)
def generate_layer(analysis_id: UUID, layer: Layer, db: DBSession, user: CurrentUser,
                   request: Request, response: Response) -> RasterView:
    analysis = _visible_analysis(db, user.id, analysis_id)
    admission_lock(db)
    workspace_access(db, analysis.workspace_id, user.id, write=True)
    source = sources(db, analysis).get(layer)
    if source is None:
        raise Conflict()
    row = request_generation(db, analysis, layer, source, request.state.request_id,
                             request.app.state.orchestration.max_backlog)
    result = view(layer, True, row)
    db.commit()
    response.headers.update(HEADERS)
    return result


@router.get("/analyses/{analysis_id}/raster-layers/{layer}/tiles/{z}/{x}/{y}.png",
            responses={200: {"content": {"image/png": {}}}}, response_class=Response)
def get_tile(analysis_id: UUID, layer: Layer, z: Zoom, x: Coordinate, y: Coordinate,
             db: DBSession, user: CurrentUser) -> Response:
    analysis = _visible_analysis(db, user.id, analysis_id)
    if x >= 2 ** z or y >= 2 ** z:
        raise RasterCoordinates()
    row = current_layers(db, analysis, sources(db, analysis)).get(layer)
    if not row or row.state != "ready":
        raise Conflict()
    config = RasterSettings()
    if not config.renderer_url or not config.renderer_token:
        raise RasterUnavailable()
    payload = {"key": object_key(row, row.event_id), "layer": layer, "size": row.descriptor["size"],
               "z": z, "x": x, "y": y}
    db.rollback()
    try:
        with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as connection:
            with connection.stream("POST", config.renderer_url.rstrip("/") + "/tile", json=payload,
                                   headers={"Authorization": "Bearer " + config.renderer_token.get_secret_value()}) as reply:
                if reply.status_code != 200 or reply.headers.get("content-type") != "image/png":
                    if reply.status_code == 429:
                        raise RasterBusy()
                    raise RasterUnavailable()
                png = bytearray()
                for chunk in reply.iter_bytes(chunk_size=8192):
                    png.extend(chunk)
                    if len(png) > 512 * 1024:
                        raise RasterUnavailable()
    except httpx.HTTPError:
        raise RasterUnavailable() from None
    _visible_analysis(db, user.id, analysis_id)
    return Response(bytes(png), media_type="image/png", headers=HEADERS)


@router.get("/analyses/{analysis_id}/raster-layers/{layer}/sample")
def get_sample(
    analysis_id: UUID, layer: Layer, db: DBSession, user: CurrentUser, response: Response,
    longitude: Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)],
    latitude: Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False)],
) -> PixelSample:
    user_id = user.id
    analysis = _visible_analysis(db, user_id, analysis_id)
    admit_sample(user_id)
    response.headers.update(HEADERS)
    raster = sources(db, analysis).get(layer)
    if raster is None:
        return PixelSample(state="unavailable")
    config = RasterSettings()
    if not config.renderer_url or not config.renderer_token:
        raise RasterUnavailable()
    key, size, _ = raster
    db.rollback()
    try:
        with httpx.Client(timeout=7, follow_redirects=False, trust_env=False) as client:
            with client.stream("POST", config.renderer_url.rstrip("/") + "/sample",
                               json={"key": key, "size": size, "layer": layer,
                                     "longitude": longitude, "latitude": latitude},
                               headers={"Authorization": "Bearer " + config.renderer_token.get_secret_value()}) as reply:
                if reply.status_code == 429:
                    raise RasterBusy()
                if reply.status_code != 200:
                    raise RasterUnavailable()
                body = bytearray()
                for chunk in reply.iter_bytes(chunk_size=512):
                    body.extend(chunk)
                    if len(body) > 1024:
                        raise RasterUnavailable()
                result = PixelSample.model_validate_json(body)
    except (httpx.HTTPError, ValidationError):
        raise RasterUnavailable() from None
    _visible_analysis(db, user_id, analysis_id)
    return result
