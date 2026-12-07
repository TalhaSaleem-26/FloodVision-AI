from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select

from app.core.errors import ApplicationError
from app.models.orchestration import Upload
from app.schemas.orchestration import UploadCreate
from app.services import orchestration
from app.services.workspaces import NotFound

ROOT = Path(__file__).resolve().parents[1] / "sample_assets"


class Sample(BaseModel):
    id: str
    name: str
    description: str
    filename: str
    source_type: str
    provenance: str
    usage: str
    width: int
    height: int
    bands: list[str]
    crs: str
    bounds: tuple[float, float, float, float]
    size: int
    sha256: str
    epoch: Literal["before", "after"] | None
    pair: str | None
    preview: str


class SampleUnavailable(ApplicationError):
    status = 503
    code = "sample_unavailable"
    public_message = "This catalog input failed its integrity check."


@lru_cache(maxsize=1)
def catalog():
    return {entry.id: entry for entry in
            (Sample.model_validate(item) for item in json.loads((ROOT / "catalog.json").read_bytes()))}


def prepare(db, storage, cfg, wid, uid, sample_id, rid):
    orchestration.workspace_access(db, wid, uid, write=True)
    sample = catalog().get(sample_id)
    if sample is None:
        raise NotFound()
    # A closed catalog, distinct staging namespace and workspace lock make selection replayable.
    prefix = "catalog/" + sample.id
    existing = db.scalar(select(Upload).where(
        Upload.workspace_id == wid, Upload.expected_sha256 == sample.sha256,
        Upload.staging_key.startswith(prefix + "/"),
        (Upload.status.in_(("completed", "verifying"))) |
        ((Upload.status == "pending") & (Upload.expires_at > orchestration.now())),
    ).order_by(Upload.created_at.desc()).limit(1))
    if existing is not None and existing.status in {"verifying", "completed"}:
        return existing
    try:
        contents = (ROOT / sample.filename).read_bytes()
    except OSError:
        raise SampleUnavailable() from None
    if len(contents) != sample.size or sha256(contents).hexdigest() != sample.sha256:
        raise SampleUnavailable()
    upload = existing or orchestration.reserve_upload(
        db, cfg, wid, uid, UploadCreate(filename=sample.filename, size=sample.size,
                                        sha256=sample.sha256, content_type="image/tiff"), rid,
        staging_prefix=prefix,
    )
    upload_id, key = upload.id, upload.staging_key
    # Release the workspace row before S3 I/O and the verifier's ordered admission locks.
    db.commit()
    storage.stage_sample(key, contents)
    return orchestration.complete_upload(db, cfg, upload_id, uid, rid)
