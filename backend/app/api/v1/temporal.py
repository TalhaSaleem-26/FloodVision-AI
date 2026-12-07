from base64 import b64decode
from binascii import Error as EncodingError
from json import loads
from re import fullmatch
from uuid import UUID

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.v1.auth import CurrentUser
from app.core.errors import ApplicationError
from app.core.raster import RasterSettings
from app.database.session import DBSession
from app.models.inference import Artifact
from app.models.orchestration import Analysis
from app.schemas.temporal import Comparison, TemporalResult, TemporalView, TemporalWork
from app.services.orchestration import now, workspace_access
from app.services.reports import renderer_response, report_mask, ReportUnavailable
from app.services.workspaces import NotFound

router = APIRouter(tags=["temporal change"])
HEADERS = {"Cache-Control": "private, no-store"}


class UnsupportedComparison(ApplicationError):
    status = 422
    code = "unsupported_comparison"
    headers = HEADERS

    def __init__(self, message):
        self.public_message = message
        super().__init__()


class TemporalUnavailable(ApplicationError):
    status = 503
    code = "temporal_unavailable"
    public_message = "Temporal comparison is temporarily unavailable."
    headers = HEADERS


def authorized_comparison(workspace_id, comparison, db, uid, output):
    workspace_access(db, workspace_id, uid)
    ids = (comparison.before.analysis_id, comparison.after.analysis_id)
    if (ids[0] == ids[1] or comparison.before.acquired_at >= comparison.after.acquired_at
            or comparison.before.reference.casefold() == comparison.after.reference.casefold()):
        raise UnsupportedComparison("Choose two distinct analyses with independently documented, chronologically ordered acquisitions.")
    rows = db.scalars(select(Analysis).where(Analysis.workspace_id == workspace_id, Analysis.id.in_(ids)))
    analyses = {row.id: row for row in rows}
    if len(analyses) != 2:
        raise NotFound()
    versions = set()
    digests = set()
    sources = []
    for identifier in ids:
        analysis = analyses[identifier]
        summary = analysis.result_summary or {}
        provenance = summary.get("model_provenance") or {}
        digest = provenance.get("manifest_sha256")
        if (analysis.status != "succeeded" or (summary.get("model") or {}).get("threshold") != 0.5
                or provenance.get("input_bands") != ["VV", "VH"] or not isinstance(digest, str)
                or not fullmatch(r"[a-f0-9]{64}", digest)):
            raise UnsupportedComparison("Both analyses need a completed canonical mask with verified VV/VH model, bundle and threshold metadata.")
        versions.add(analysis.model_version)
        digests.add(digest)
        artifact = db.scalar(select(Artifact).where(Artifact.analysis_id == identifier, Artifact.kind == "water_mask"))
        source = report_mask(artifact)
        if source is None or artifact.model_version != analysis.model_version:
            raise UnsupportedComparison("Both analyses need an in-limit canonical mask tied to the recorded model.")
        sources.append(source)
    if len(versions) != 1 or len(digests) != 1:
        raise UnsupportedComparison("The two analyses used different model versions or bundle manifests.")
    work = TemporalWork(before=sources[0], after=sources[1], reference_fixture=comparison.reference_fixture)
    db.rollback()
    try:
        result = loads(renderer_response(RasterSettings(), f"/temporal/{output}", work.model_dump(mode="json"),
                                         "application/json", 5 * 1024**2))
    except (ReportUnavailable, ValueError):
        raise TemporalUnavailable() from None
    workspace_access(db, workspace_id, uid)
    if result.get("failure"):
        raise UnsupportedComparison(result["failure"])
    if output == "export":
        try:
            data = b64decode(result["tiff"], validate=True)
        except (KeyError, EncodingError, ValueError):
            raise TemporalUnavailable() from None
        if not data.startswith((b"II*\0", b"MM\0*")):
            raise TemporalUnavailable()
        return Response(data, media_type="image/tiff", headers={
            **HEADERS, "Content-Disposition": 'attachment; filename="floodvision-water-change-v1.tif"',
        })
    return TemporalView(
        **TemporalResult.model_validate(result).model_dump(),
        before=comparison.before, after=comparison.after, source_mask_digests=(sources[0].sha256, sources[1].sha256),
        model_version=versions.pop(), model_manifest=digests.pop(), computed_at=now(),
    )


@router.post("/workspaces/{workspace_id}/temporal")
def compare_masks(workspace_id: UUID, comparison: Comparison, db: DBSession, user: CurrentUser,
                  response: Response) -> TemporalView:
    response.headers.update(HEADERS)
    return authorized_comparison(workspace_id, comparison, db, user.id, "compare")


@router.post("/workspaces/{workspace_id}/temporal/export.tif", response_class=Response,
             responses={200: {"content": {"image/tiff": {}}}})
def export_comparison(workspace_id: UUID, comparison: Comparison, db: DBSession, user: CurrentUser):
    return authorized_comparison(workspace_id, comparison, db, user.id, "export")
