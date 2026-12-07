from datetime import UTC, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import case, extract, func, select
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.models.orchestration import Analysis

AnalysisStatus = Literal["pending_dispatch", "queued", "running", "succeeded", "failed"]


class InvalidRange(ApplicationError):
    status = 422
    code = "invalid_date_range"
    public_message = "Supply both timestamps with explicit offsets and a positive range of at most 366 days."


class Counts(BaseModel):
    pending_dispatch: int = 0
    queued: int = 0
    running: int = 0
    succeeded: int = 0
    failed: int = 0


class Day(BaseModel):
    date: str
    counts: Counts


class Duration(BaseModel):
    samples: int
    mean_seconds: float
    min_seconds: float
    max_seconds: float


class Distribution(BaseModel):
    samples: int
    minimum: float
    p25: float
    median: float
    p75: float
    maximum: float


class GeographicCell(BaseModel):
    west: int
    south: int
    analyses: int


class Summary(BaseModel):
    start: datetime
    end: datetime
    generated_at: datetime
    total: int
    counts: Counts
    days: list[Day]
    processing_duration: Duration | None
    model_versions: list[str]
    distributions: dict[str, Distribution]
    succeeded_with_warnings: int | None
    geographic_references: dict[str, int]
    geographic_cells: list[GeographicCell]


def date_range(start: datetime | None, end: datetime | None, now: datetime):
    if start is None and end is None:
        last = datetime.combine(now.date() + timedelta(days=1), time.min, UTC)
        return last - timedelta(days=30), last
    if start is None or end is None or start.utcoffset() is None or end.utcoffset() is None:
        raise InvalidRange()
    try:
        start, end = start.astimezone(UTC), end.astimezone(UTC)
    except OverflowError:
        raise InvalidRange() from None
    if not timedelta() < end - start <= timedelta(days=366):
        raise InvalidRange()
    return start, end


def summarize(
    db: Session, workspace_id: UUID, start: datetime, end: datetime, now: datetime,
    status: AnalysisStatus | None = None, model_version: str | None = None, include_measurements: bool = True,
) -> Summary:
    scope = [Analysis.workspace_id == workspace_id, Analysis.created_at >= start, Analysis.created_at < end]
    versions = list(db.scalars(select(Analysis.model_version).where(*scope).distinct().order_by(Analysis.model_version))) if include_measurements else []
    if status is not None:
        scope.append(Analysis.status == status)
    if model_version is not None:
        scope.append(Analysis.model_version == model_version)
    day = func.date(func.timezone("UTC", Analysis.created_at))
    seconds = extract("epoch", Analysis.completed_at - Analysis.started_at)
    valid = (
        Analysis.status.in_(("succeeded", "failed"))
        & (Analysis.started_at >= Analysis.created_at)
        & (Analysis.completed_at >= Analysis.started_at)
    )
    rows = db.execute(
        select(day, Analysis.status, func.count(), func.count(seconds).filter(valid),
               func.sum(seconds).filter(valid), func.min(seconds).filter(valid), func.max(seconds).filter(valid))
        .where(*scope)
        .group_by(day, Analysis.status)
    )
    buckets = {}
    totals = dict.fromkeys(Counts.model_fields, 0)
    samples, summed = 0, 0.0
    low, high = None, None
    for date, status, count, sample_count, total_seconds, minimum, maximum in rows:
        buckets.setdefault(date, {})[status] = count
        totals[status] += count
        if sample_count:
            samples += sample_count
            summed += float(total_seconds)
            low = minimum if low is None else min(low, minimum)
            high = maximum if high is None else max(high, maximum)
    days = []
    current = start.date()
    last_day = (end - timedelta(microseconds=1)).date()
    while current <= last_day:
        days.append(Day(date=current.isoformat(), counts=Counts(**buckets.get(current, {}))))
        if current == last_day:
            break
        current += timedelta(days=1)
    duration = Duration(samples=samples, mean_seconds=summed / samples, min_seconds=low, max_seconds=high) if samples else None
    distributions, warning_count, references, cells = measure(db, scope, seconds, valid) if include_measurements else ({}, None, {}, [])
    return Summary(
        start=start, end=end, generated_at=now, total=sum(totals.values()), counts=Counts(**totals),
        days=days, processing_duration=duration, model_versions=versions, distributions=distributions,
        succeeded_with_warnings=warning_count, geographic_references=references, geographic_cells=cells,
    )


def measure(db, scope, seconds, valid):
    queue_seconds = extract("epoch", Analysis.started_at - Analysis.queued_at)
    summary = Analysis.result_summary
    succeeded = Analysis.status == "succeeded"
    values = {
        "processing_seconds": case((valid, seconds)),
        "queue_seconds": case((Analysis.queued_at >= Analysis.created_at, case((queue_seconds >= 0, queue_seconds)))),
    }
    for name, path in {
        "inference_ms": ("timing", "inference_ms"),
        "pipeline_ms": ("worker_timing", "pipeline_ms"),
        "water_coverage": ("statistics", "water_coverage"),
        "water_area_km2": ("area_analytics", "water_area_km2"),
        "valid_pixels": ("statistics", "valid_pixels"),
        "invalid_pixels": ("statistics", "invalid_pixels"),
        "water_regions": ("vectorization", "region_count"),
    }.items():
        field = summary[path]
        value = case((succeeded & (func.jsonb_typeof(field) == "number"), field.as_float()))
        upper_bound = 100 if name == "water_coverage" else float("inf")
        values[name] = case((value.between(0, upper_bound) & (value < float("inf")), value))
    measurements = select(*(value.label(name) for name, value in values.items())).where(*scope).subquery()
    aggregates = []
    for sample in measurements.c:
        aggregates.extend([
            func.count(sample), func.min(sample),
            *(func.percentile_cont(quantile).within_group(sample) for quantile in (0.25, 0.5, 0.75)),
            func.max(sample),
        ])
    row = db.execute(select(*aggregates)).one()
    distributions = {}
    for index, name in enumerate(values):
        count, low, p25, median, p75, high = row[index * 6:(index + 1) * 6]
        if count:
            distributions[name] = Distribution(samples=count, minimum=low, p25=p25, median=median, p75=p75, maximum=high)
    warnings = summary["warnings"]
    warning_count = db.scalar(select(func.count()).where(
        *scope, succeeded, case((func.jsonb_typeof(warnings) == "array", func.jsonb_array_length(warnings)), else_=0) > 0,
    ))
    crs = summary[("geospatial_metadata", "crs")].as_string()
    references = dict(db.execute(select(crs, func.count()).where(*scope, succeeded, crs.is_not(None))
                                 .group_by(crs).order_by(crs)).all())
    cells = geographic_cells(db, scope, succeeded, crs)
    return distributions, warning_count, references, cells


def geographic_cells(db, scope, succeeded, crs) -> list[GeographicCell]:
    bounds = Analysis.result_summary[("geospatial_metadata", "bounds")]
    coordinates = []
    for key in ("left", "bottom", "right", "top"):
        field = bounds[key]
        coordinates.append(case((func.jsonb_typeof(field) == "number", field.as_float())))
    left, bottom, right, top = coordinates
    center = func.ST_MakePoint((left + right) / 2, (bottom + top) / 2)
    point = case(
        ((crs == "EPSG:4326") & (left >= -180) & (right <= 180) & (bottom >= -90) & (top <= 90),
         func.ST_SetSRID(center, 4326)),
        ((crs == "EPSG:3857") & (left >= -20037508.35) & (right <= 20037508.35)
         & (bottom >= -20037508.35) & (top <= 20037508.35),
         func.ST_Transform(func.ST_SetSRID(center, 3857), 4326)),
    )
    centers = select(point.label("position")).where(*scope, succeeded, left < right, bottom < top).subquery()
    west = (func.least(17, func.floor(func.ST_X(centers.c.position) / 10)) * 10).label("west")
    south = (func.least(8, func.floor(func.ST_Y(centers.c.position) / 10)) * 10).label("south")
    return [
        GeographicCell(west=int(w), south=int(s), analyses=count)
        for w, s, count in db.execute(select(west, south, func.count()).where(centers.c.position.is_not(None))
                                      .group_by(west, south).order_by(south.desc(), west))
    ]
