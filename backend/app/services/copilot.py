from json import loads
from math import isfinite
from time import monotonic
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.api.v1.raster import get_sample, list_layers
from app.api.v1.orchestration import workspace_analysis_summary
from app.integrations.storage import InvalidObject
from app.models.inference import Artifact
from app.models.intelligence import WatchRun, WatchZone
from app.models.orchestration import Analysis
from app.schemas.temporal import Comparison
from app.services import batches, reports
from app.services.orchestration import workspace_access
from app.services.workspaces import NotFound


class CopilotContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis_id: UUID | None = None
    batch_id: UUID | None = None
    watch_zone_id: UUID | None = None
    temporal: Comparison | None = None
    experiment: str | None = Field(None, pattern=r"^EXP[0-9]{3}$")
    report: bool | None = None
    overview: bool | None = None
    gis: bool | None = None
    layer: Literal["vv", "vh", "water_mask", "water_probability"] | None = None
    longitude: float | None = Field(None, ge=-180, le=180, allow_inf_nan=False)
    latitude: float | None = Field(None, ge=-90, le=90, allow_inf_nan=False)
    region_id: int | None = Field(None, ge=0, le=1_000_000)
    region_geometry: Literal["original", "simplified"] | None = None

    @model_validator(mode="after")
    def check_tools(self):
        if (self.report or self.gis or self.layer or self.region_id is not None) and not self.analysis_id:
            raise ValueError("Select an analysis for this context.")
        if len({item is None for item in (self.layer, self.longitude, self.latitude)}) != 1:
            raise ValueError("Pixel sampling requires the layer and both coordinates.")
        if (self.region_id is None) != (self.region_geometry is None):
            raise ValueError("Select a region and geometry revision together.")
        return self


class Fact(BaseModel):
    label: str
    value: str | float | int | bool
    unit: str | None = None


class Evidence(BaseModel):
    title: str
    source: str
    link: str | None = None
    facts: list[Fact] = Field(default_factory=list)
    limitation: str | None = None


def facts(record, fields):
    result = []
    for key, label, unit in fields:
        value = record.get(key) if isinstance(record, dict) else None
        if type(value) in (int, float) and isfinite(value) or type(value) is bool:
            result.append(Fact(label=label, value=value, unit=unit))
        elif isinstance(value, str):
            result.append(Fact(label=label, value=value[:160], unit=unit))
    return result


def region_fact(db, request, analysis_id, context):
    artifact = db.scalar(select(Artifact).where(
        Artifact.analysis_id == analysis_id, Artifact.kind == "water_regions_" + context.region_geometry,
    ))
    if artifact is None or artifact.size_bytes > 8 * 1024**2:
        return []
    key, size, digest = artifact.object_key, artifact.size_bytes, artifact.sha256
    db.rollback()
    try:
        content = request.app.state.storage.read_document(key, size, digest, monotonic() + 5, 8 * 1024**2)
        collection = loads(content)
        features = collection.get("features", [])
        if collection.get("type") != "FeatureCollection" or not isinstance(features, list) or len(features) > 4000:
            return []
        for feature in features:
            props = feature["properties"]
            if props.get("region_id") == context.region_id:
                return facts(props, [("region_id", "Region", None), ("area_km2", "Recorded region area", "km²")])
    except (InvalidObject, ValueError, TypeError, AttributeError, KeyError, RecursionError):
        return []
    return []


def retrieve(db, request, response, user, wid, context):
    from app.api.v1.temporal import authorized_comparison
    from app.services.copilot_research import research

    uid = user.id
    workspace_access(db, wid, uid)
    base = f"#/app/{wid}/"
    evidence = []
    if context.overview:
        snapshot = workspace_analysis_summary(wid, db, user, include_measurements=False)
        evidence.append(Evidence(title="Workspace activity", source=f"Workspace {wid} · analysis-summary",
                                 link=base + "analytics", facts=[Fact(label="Analyses", value=snapshot.total),
                                   Fact(label="Window start UTC", value=snapshot.start.isoformat()),
                                   Fact(label="Window end UTC", value=snapshot.end.isoformat())]))
    if context.analysis_id:
        aid = context.analysis_id
        analysis = db.scalar(select(Analysis).where(Analysis.id == aid, Analysis.workspace_id == wid))
        if analysis is None:
            raise NotFound()
        summary = analysis.result_summary or {}
        values = [Fact(label="Status", value=analysis.status), Fact(label="Model version", value=analysis.model_version)]
        values += facts(summary.get("statistics"), [
            ("valid_pixels", "Valid pixels", "pixels"), ("invalid_pixels", "Invalid pixels", "pixels"),
            ("water_coverage", "Predicted water coverage", "%"),
        ])
        values += facts(summary.get("area_analytics"), [("water_area_m2", "Predicted water area", "m²")])
        values += facts(summary.get("model"), [("threshold", "Inference threshold", None)])
        evidence.append(Evidence(title="Analysis summary", source=f"Analysis {aid} · result_summary", link=base + f"studio/{aid}",
                                 facts=values, limitation="Predicted surface water requires independent evidence to establish flooding."))
        if context.report:
            report = reports.read_state(db, analysis)
            evidence.append(Evidence(title="Scientific report", source=f"Report {report.id} · {report.revision}",
                                     link=base + f"reports/{aid}", facts=[Fact(label="Report status", value=report.state)]))
        if context.gis:
            layers = list_layers(aid, db, user, response)
            evidence.append(Evidence(title="GIS layer readiness", source=f"Analysis {aid} · raster layers",
                                     link=base + f"explorer/{aid}",
                                     facts=[Fact(label=item.layer, value=item.state) for item in layers]))
        if context.region_id is not None:
            values = region_fact(db, request, aid, context)
            evidence.append(Evidence(title="Predicted water region", source=f"Analysis {aid} · {context.region_geometry} vector",
                                     link=base + f"explorer/{aid}", facts=values,
                                     limitation="Selected region area is unavailable." if not values else "This is a predicted surface-water region."))
        if context.layer:
            sample = get_sample(aid, context.layer, db, user, response, context.longitude, context.latitude)
            values = [Fact(label="Sample state", value=sample.state)]
            if sample.value is not None:
                values.append(Fact(label="Raster value", value=sample.value, unit=sample.units))
            evidence.append(Evidence(title="Canonical pixel sample", source=f"Analysis {aid} · {context.layer}",
                                     link=base + f"explorer/{aid}", facts=values,
                                     limitation="Model probability is an uncalibrated score."))
    if context.batch_id:
        batch = batches.get_batch(db, wid, uid, context.batch_id)
        evidence.append(Evidence(title="Batch summary", source=f"Batch {batch.id}",
                                 link=base + f"batches/{batch.id}", facts=[Fact(label="Status", value=batch.status),
                                                                          Fact(label="Listed child analyses", value=len(batch.children))]))
    if context.watch_zone_id:
        zone = db.scalar(select(WatchZone).where(WatchZone.workspace_id == wid, WatchZone.id == context.watch_zone_id))
        if zone is None:
            raise NotFound()
        run = db.scalar(select(WatchRun).where(WatchRun.workspace_id == wid, WatchRun.zone_id == zone.id,
                                               WatchRun.state == "succeeded").order_by(WatchRun.scheduled_at.desc()).limit(1))
        values = [Fact(label="Watch enabled", value=zone.enabled), Fact(label="Interval", value=zone.interval_hours, unit="hours")]
        data = run.context if run and run.context else {}
        values += facts(data, [(key, key.title(), None) for key in ("mode", "weather", "river", "catalog", "retrieved_at")])
        for series in data.get("series", [])[:3]:
            readings = series.get("readings", [])
            if readings:
                reading = readings[0]
                values += facts(reading, [("value", f"{series['source']} · {series['kind']} · {series['metric']} · {reading['valid_at']}", series["unit"])])
        for scene in data.get("scenes", [])[:3]:
            values += facts(scene, [("acquired_at", f"{scene['platform']} · {scene['id'][:32]}", None)])
        evidence.append(Evidence(title="Latest successful watch check", source=f"Watch zone {zone.id}",
                                 link=base + "activity", facts=values,
                                 limitation=("This zone has no successful check." if run is None else
                                             "The retrieval timestamp describes this saved snapshot. Forecasts are modeled and catalog compatibility is unverified.")))
    if context.temporal:
        result = authorized_comparison(wid, context.temporal, db, uid, "compare")
        evidence.append(Evidence(title="Temporal change", source=f"{result.revision} · {result.before.analysis_id} / {result.after.analysis_id}",
                                 link=base + "temporal",
                                 facts=[Fact(label=key.replace("_", " "), value=value, unit="m²") for key, value in result.area_m2.items()],
                                 limitation="Acquisition provenance is user-attested. These are predicted water changes."))
        if result.exposure:
            exposure = result.exposure
            evidence.append(Evidence(title="Synthetic exposure", source=exposure.source, link=base + "temporal",
                                     facts=[Fact(label="Footprints intersected", value=exposure.buildings_intersected),
                                            Fact(label="Estimated population intersection", value=exposure.estimated_population,
                                                 unit="people-equivalent")],
                                     limitation="Synthetic reference intersections cannot establish damage or displacement."))
    if context.experiment:
        evidence.extend(research(context.experiment, base))
    return evidence
