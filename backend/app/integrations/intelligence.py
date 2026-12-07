import json
from collections import deque
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Literal
from uuid import UUID

import httpx
from pydantic import BaseModel, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

FORECAST = "https://api.open-meteo.com/v1/forecast"
DISCHARGE = "https://flood-api.open-meteo.com/v1/flood"
CATALOG = "https://stac.dataspace.copernicus.eu/v1/collections/sentinel-1-grd/items"
provider_slots = BoundedSemaphore(2)
provider_lock = Lock()
public_calls: deque[float] = deque()


class IntelligenceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FLOODVISION_INTELLIGENCE_", extra="ignore")
    provider_mode: Literal["disabled", "fixture", "public_noncommercial"] = "disabled"
    scheduler_enabled: bool = False
    operator_ids: tuple[UUID, ...] = ()


class Area(BaseModel):
    bounds: tuple[float, float, float, float]
    start: date
    end: date

    @field_validator("bounds")
    @classmethod
    def geographic_bounds(cls, bounds):
        west, south, east, north = bounds
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90 and east - west <= 5 and north - south <= 5):
            raise ValueError("Choose a WGS84 extent up to five degrees per axis without crossing the antimeridian.")
        return bounds


class Reading(BaseModel):
    valid_at: datetime
    value: float


class Series(BaseModel):
    source: str
    kind: Literal["forecast", "simulated"]
    metric: str
    unit: str
    point: tuple[float, float]
    readings: list[Reading]
    limitation: str


class Scene(BaseModel):
    id: str
    acquired_at: datetime
    platform: str
    product: str
    polarizations: list[str]
    bounds: tuple[float, float, float, float]
    dual_polarization: bool
    compatibility: Literal["unverified"] = "unverified"


class Context(BaseModel):
    mode: Literal["disabled", "fixture", "public_noncommercial"]
    retrieved_at: datetime
    area: Area
    weather: Literal["disabled", "available", "unavailable", "simulated"]
    river: Literal["disabled", "available", "unavailable", "simulated"]
    catalog: Literal["disabled", "available", "unavailable", "simulated"]
    series: list[Series]
    scenes: list[Scene]
    catalog_limited: bool = False


def fetch(client, url, params):
    deadline = monotonic() + 5
    try:
        with client.stream("GET", url, params=params) as response:
            response.raise_for_status()
            data = bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > 2_000_000 or monotonic() > deadline:
                    return None
        result = json.loads(data)
        return result if isinstance(result, dict) else None
    except (httpx.HTTPError, ValueError):
        return None


def admit_public_call():
    current = monotonic()
    with provider_lock:
        while public_calls and current - public_calls[0] >= 86400:
            public_calls.popleft()
        if len(public_calls) >= 240 or sum(current - moment < 3600 for moment in public_calls) >= 60:
            return False
        public_calls.append(current)
        return True


def parse_series(payload, field, source, limitation):
    if not payload:
        return None
    try:
        times = payload["daily"]["time"]
        values = payload["daily"][field]
        point = (float(payload["longitude"]), float(payload["latitude"]))
        unit = payload["daily_units"][field]
        if unit not in {"°C", "mm", "m³/s", "m3/s"} or not all(map(isfinite, point)):
            return None
        readings = [
            Reading(valid_at=datetime.fromisoformat(day).replace(tzinfo=UTC), value=value)
            for day, value in zip(times[:7], values[:7], strict=True)
            if type(value) in (int, float) and isfinite(value)
        ]
        return Series(source=source, kind="forecast", metric=field, unit=unit, point=point,
                      readings=readings, limitation=limitation) if readings else None
    except (ValueError, TypeError, KeyError):
        return None


def parse_scene(item):
    try:
        fields = item["properties"]
        acquired = datetime.fromisoformat(fields["datetime"])
        bounds = tuple(float(value) for value in item["bbox"])
        west, south, east, north = bounds
        if acquired.utcoffset() is None or not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            return None
        polarizations = [value for value in fields.get("sar:polarizations", []) if value in ("VV", "VH", "HH", "HV")]
        return Scene(id=str(item["id"])[:180], acquired_at=acquired, platform=str(fields.get("platform", "Sentinel-1"))[:50],
                     product=str(fields.get("product:type", "GRD"))[:50], polarizations=polarizations, bounds=bounds,
                     dual_polarization={"VV", "VH"} <= set(polarizations))
    except (KeyError, ValueError, TypeError):
        return None


def discover(settings: IntelligenceSettings, area: Area) -> Context:
    now = datetime.now(UTC)
    west, south, east, north = area.bounds
    point = (round((west + east) / 2, 3), round((south + north) / 2, 3))
    mode = settings.provider_mode
    reply = Context(mode=mode, area=area, retrieved_at=now, series=[], scenes=[], weather="disabled",
                    river="disabled", catalog="disabled")
    if mode == "disabled":
        return reply
    if mode == "fixture":
        reply.weather = reply.river = reply.catalog = "simulated"
        readings = [Reading(valid_at=datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=index), value=value)
                    for index, value in enumerate((0, 11, 4))]
        reply.series = [Series(source="Synthetic research fixture", kind="simulated", metric="precipitation_sum",
                               unit="mm", point=point, readings=readings, limitation="Synthetic values for interface verification.")]
        reply.series.append(Series(source="Synthetic research fixture", kind="simulated", metric="river_discharge",
                                  unit="m³/s", point=point, readings=[
                                      Reading(valid_at=item.valid_at, value=90 + item.value) for item in readings
                                  ], limitation="Synthetic discharge for interface verification."))
        if area.start <= date(2025, 1, 1) <= area.end:
            reply.scenes = [Scene(id="synthetic-grd-001", acquired_at=datetime(2025, 1, 1, tzinfo=UTC),
                                  platform="Synthetic Sentinel-1 example", product="Simulated GRD", bounds=area.bounds,
                                  polarizations=["VV", "VH"], dual_polarization=True)]
        return reply
    reply.weather = reply.river = reply.catalog = "unavailable"
    if not provider_slots.acquire(blocking=False):
        return reply
    try:
        if not admit_public_call():
            return reply
        with httpx.Client(timeout=4, trust_env=False, follow_redirects=False) as client:
            coordinates = {"longitude": point[0], "latitude": point[1]}
            weather = fetch(client, FORECAST, {**coordinates, "daily": "temperature_2m_max,precipitation_sum",
                                               "forecast_days": 5, "timezone": "UTC"})
            river = fetch(client, DISCHARGE, {**coordinates, "daily": "river_discharge", "forecast_days": 5})
            catalog = fetch(client, CATALOG, {"bbox": ",".join(map(str, area.bounds)),
                                             "datetime": f"{area.start}T00:00:00Z/{area.end}T23:59:59Z", "limit": 15})
            for field in ("temperature_2m_max", "precipitation_sum"):
                series = parse_series(weather, field, "Open-Meteo", "Modeled daily forecast at the provider grid point.")
                if series:
                    reply.series.append(series)
                    reply.weather = "available"
            discharge = parse_series(river, "river_discharge", "Open-Meteo / Copernicus GloFAS",
                                     "Modeled discharge for the provider-selected river near the requested point.")
            if discharge:
                reply.series.append(discharge)
                reply.river = "available"
            if catalog is not None and isinstance(catalog.get("features"), list):
                reply.catalog = "available"
                reply.scenes = [scene for item in catalog["features"][:15] if (scene := parse_scene(item))]
                reply.catalog_limited = any(isinstance(link, dict) and link.get("rel") == "next"
                                             for link in catalog.get("links", []))
        return reply
    finally:
        provider_slots.release()
