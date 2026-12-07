from datetime import timedelta
from uuid import uuid4

from sqlalchemy import func, or_, select

from app.models.inference import Artifact
from app.integrations.storage import StorageUnavailable
from app.models.orchestration import Analysis, OutboxEvent, Upload
from app.models.raster import RasterLayer
from app.services.orchestration import BacklogFull, LimitReached, add_event, now, outbox_count

LAYERS = ("vv", "vh", "water_mask", "water_probability")
REVISION = "display-v1"
RETRY_LIMIT = 3


def sources(db, analysis):
    if analysis.status != "succeeded":
        return {}
    upload = db.get(Upload, analysis.upload_id)
    items = {}
    if upload and upload.status == "completed":
        items.update(dict.fromkeys(LAYERS[:2], (upload.sealed_key, upload.verified_size, upload.verified_sha256)))
    artifacts = db.scalars(select(Artifact).where(
        Artifact.analysis_id == analysis.id, Artifact.kind.in_(LAYERS[2:]),
    ))
    items.update({item.kind: (item.object_key, item.size_bytes, item.sha256) for item in artifacts})
    return items


def current_layers(db, analysis, available):
    rows = db.scalars(select(RasterLayer).where(
        RasterLayer.analysis_id == analysis.id, RasterLayer.revision == REVISION,
    ))
    return {row.layer: row for row in rows if row.layer in available
            and row.source_sha256 == available[row.layer][2]}


def schedule(db, row, request_id):
    event = add_event(db, "raster.derive", row.id, request_id)
    event.id = row.event_id = uuid4()
    row.state = "pending"
    row.attempts += 1
    row.claim = row.lease_until = row.error_code = None
    row.next_retry_at = now() + timedelta(minutes=15)


def object_key(row, event_id):
    return (f"raster/{row.workspace_id}/{row.analysis_id}/{row.layer}/"
            f"{row.revision}/{row.source_sha256}/{event_id}.tif")


def request_generation(db, analysis, layer, source, request_id, backlog_limit):
    rows = current_layers(db, analysis, {layer: source})
    row = rows.get(layer)
    if row and row.state != "failed":
        return row
    pending = db.scalar(select(func.count()).select_from(RasterLayer).where(
        RasterLayer.workspace_id == analysis.workspace_id, RasterLayer.state == "pending",
    ))
    if pending >= 12:
        raise LimitReached()
    if outbox_count(db) >= backlog_limit:
        raise BacklogFull()
    if row is None:
        row = RasterLayer(id=uuid4(), analysis_id=analysis.id, workspace_id=analysis.workspace_id,
                          source_sha256=source[2], revision=REVISION, layer=layer)
        db.add(row)
    elif row.next_retry_at > now():
        raise LimitReached()
    row.attempts = 0
    schedule(db, row, request_id)
    return row


def recover(db, batch):
    moment = now()
    rows = db.scalars(select(RasterLayer).where(
        RasterLayer.state == "pending", RasterLayer.next_retry_at <= moment,
    ).order_by(RasterLayer.next_retry_at).limit(batch).with_for_update(skip_locked=True))
    for row in rows:
        if row.attempts >= RETRY_LIMIT:
            row.state, row.error_code = "failed", "generation_exhausted"
            row.claim = row.lease_until = None
            row.next_retry_at = moment + timedelta(minutes=1)
        else:
            schedule(db, row, "raster-recovery")


def worker_source(db, row):
    analysis = db.get(Analysis, row.analysis_id)
    source = sources(db, analysis).get(row.layer)
    return source if source and source[2] == row.source_sha256 else None


def cleanup(sessions, storage, batch):
    with sessions.begin() as db:
        events = db.scalars(select(OutboxEvent).join(
            RasterLayer, RasterLayer.id == OutboxEvent.aggregate_id,
        ).where(
            OutboxEvent.kind == "raster.derive",
            OutboxEvent.state.in_(("published", "dead")),
            OutboxEvent.created_at < now() - timedelta(minutes=20),
            OutboxEvent.payload["cleaned"].as_boolean().is_(None),
            or_(OutboxEvent.id != RasterLayer.event_id, RasterLayer.state == "failed"),
        ).limit(batch).with_for_update(of=OutboxEvent, skip_locked=True))
        for event in events:
            row = db.get(RasterLayer, event.aggregate_id)
            try:
                storage.delete(object_key(row, event.id))
            except StorageUnavailable:
                return
            event.payload = {**event.payload, "cleaned": True}
