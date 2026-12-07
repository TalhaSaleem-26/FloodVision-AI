from datetime import timedelta
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID, uuid4

from app.core.orchestration import OrchestrationSettings
from app.core.raster import RasterSettings
from app.integrations.storage import InvalidObject, StorageUnavailable
from app.models.raster import RasterLayer
from app.services.orchestration import now
from app.services.raster import REVISION, object_key, worker_source
from app.workers.artifacts import VerifiedArtifact
from app.workers.broker import TASK_NAMES, create_celery
from app.workers.raster_rendering import InvalidRaster, derive
from app.workers.runner import resources
from rasterio.errors import RasterioError

cfg = OrchestrationSettings()
limits = RasterSettings()
app = create_celery(cfg)
app.conf.update(worker_enable_remote_control=False)


def execute(sessions, storage, rid, event_id):
    token = uuid4()
    with sessions.begin() as db:
        row = db.get(RasterLayer, rid, with_for_update=True)
        if (row is None or row.event_id != event_id or row.claim is not None
                or row.state != "pending" or row.revision != REVISION):
            return "ignored"
        source = worker_source(db, row)
        row.claim = token
        row.lease_until = row.next_retry_at = now() + timedelta(seconds=limits.generation_seconds + 15)
        key, layer = object_key(row, event_id), row.layer
    deadline = monotonic() + limits.generation_seconds
    descriptor = None
    error = None
    transient = False
    try:
        if source is None:
            raise InvalidRaster("source_unavailable")
        with TemporaryDirectory(dir=limits.work_dir) as directory:
            original, cog = Path(directory) / "source.tif", Path(directory) / "layer.tif"
            source_key, source_size, source_digest = source
            storage.download_verified(source_key, original, source_size, source_digest, deadline, limits.max_bytes)
            bounds = derive(original, cog, layer, limits.max_pixels)
            size = cog.stat().st_size
            if size > limits.max_bytes or monotonic() >= deadline:
                raise InvalidRaster("generation_limit")
            with cog.open("rb") as handle:
                digest = file_digest(handle, "sha256").hexdigest()
            artifact = VerifiedArtifact(layer, cog, "layer.tif", "image/tiff", size, digest)
            storage.publish_verified(key, artifact, deadline, limits.max_bytes)
            descriptor = {"size": size, "sha256": digest, "bounds": bounds}
    except StorageUnavailable:
        error, transient = "storage_unavailable", True
    except InvalidObject:
        error = "source_integrity_failed"
    except (InvalidRaster, RasterioError, OSError):
        error = "raster_generation_failed"
    with sessions.begin() as db:
        row = db.get(RasterLayer, rid, with_for_update=True)
        if row.claim != token or row.event_id != event_id or row.lease_until <= now():
            return "stale"
        row.claim = row.lease_until = None
        row.error_code, row.descriptor = error, descriptor
        row.state = "ready" if descriptor else ("pending" if transient else "failed")
        row.next_retry_at = now() + timedelta(seconds=10 if transient else 60)
        state = row.state
    return state


@app.task(name=TASK_NAMES["raster.derive"], time_limit=limits.generation_seconds)
def generate(*, version, event_id, aggregate_id):
    if version != 1:
        return "ignored"
    with resources(cfg) as (sessions, storage):
        return execute(sessions, storage, UUID(aggregate_id), UUID(event_id))
