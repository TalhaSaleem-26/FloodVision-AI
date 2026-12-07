import csv
from datetime import UTC, datetime
from io import StringIO
from uuid import UUID

from fastapi import APIRouter, Request, Response
from sqlalchemy import and_, select

from app.api.v1.auth import CurrentUser
from app.api.v1.orchestration import ModelVersion, _visible_analysis
from app.core.errors import ApplicationError
from app.core.raster import RasterSettings
from app.database.session import DBSession
from app.integrations.storage import StorageUnavailable
from app.models.inference import Artifact
from app.models.orchestration import Analysis, Upload
from app.schemas.orchestration import AnalysisView
from app.schemas.reports import ReportView
from app.services import batches, reports
from app.services.analysis_summary import AnalysisStatus, date_range
from app.services.orchestration import Conflict, admission_lock, workspace_access

router = APIRouter(tags=["reports and exports"])
PRIVATE = {"Cache-Control": "private, no-store"}
MAX_CSV_ROWS = 5000


class ExportRangeTooLarge(ApplicationError):
    status = 422
    code = "export_range_too_large"
    public_message = "This CSV export allows up to 5,000 analyses. Narrow the date range or filters."


def headers(filename, disposition="attachment"):
    return {**PRIVATE, "Content-Disposition": f'{disposition}; filename="{filename}"'}


def storage(request: Request):
    instance = request.app.state.storage
    if instance is None:
        raise StorageUnavailable()
    return instance


@router.get("/analyses/{analysis_id}/report")
def get_report(analysis_id: UUID, db: DBSession, user: CurrentUser, response: Response) -> ReportView:
    response.headers.update(PRIVATE)
    return reports.read_state(db, _visible_analysis(db, user.id, analysis_id))


@router.post("/analyses/{analysis_id}/report")
def generate_report(
    analysis_id: UUID, request: Request, db: DBSession, user: CurrentUser, response: Response,
) -> ReportView:
    uid = user.id
    analysis = _visible_analysis(db, uid, analysis_id)
    wid = analysis.workspace_id
    admission_lock(db)
    workspace_access(db, wid, uid, write=True)
    target = storage(request)
    cfg = RasterSettings()
    if not cfg.renderer_url or not cfg.renderer_token:
        raise reports.ReportUnavailable()
    claimed = reports.claim(db, analysis, uid, request.state.request_id)
    if claimed:
        reports.generate(db, *claimed, wid, target, cfg)
        analysis = _visible_analysis(db, uid, analysis_id)
    response.headers.update(PRIVATE)
    return reports.read_state(db, analysis)


@router.get("/analyses/{analysis_id}/report/pdf", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def get_pdf(analysis_id: UUID, request: Request, db: DBSession, user: CurrentUser) -> Response:
    uid = user.id
    state = reports.read_state(db, _visible_analysis(db, uid, analysis_id))
    db.rollback()
    pdf = reports.download(storage(request), state)
    _visible_analysis(db, uid, analysis_id)
    return Response(pdf, media_type="application/pdf", headers=headers(f"floodvision-{state.id}.pdf", "inline"))


@router.get("/analyses/{analysis_id}/exports/summary.json", response_class=Response,
            responses={200: {"content": {"application/json": {}}}})
def get_summary(analysis_id: UUID, db: DBSession, user: CurrentUser) -> Response:
    analysis = _visible_analysis(db, user.id, analysis_id)
    return Response(AnalysisView.model_validate(analysis).model_dump_json(), media_type="application/json",
                    headers=headers(f"floodvision-{analysis_id}.json"))


@router.get("/analyses/{analysis_id}/exports/mask-preview.png", response_class=Response,
            responses={200: {"content": {"image/png": {}}}})
def get_mask_preview(analysis_id: UUID, db: DBSession, user: CurrentUser) -> Response:
    uid = user.id
    analysis = _visible_analysis(db, uid, analysis_id)
    mask = reports.report_mask(db.scalar(select(Artifact).where(
        Artifact.analysis_id == analysis_id, Artifact.kind == "water_mask",
    )))
    if analysis.status != "succeeded" or mask is None:
        raise Conflict()
    db.rollback()
    png = reports.renderer_response(RasterSettings(), "/report/mask.png", mask.model_dump(mode="json"), "image/png", 512 * 1024)
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise reports.ReportUnavailable()
    _visible_analysis(db, uid, analysis_id)
    return Response(png, media_type="image/png", headers=headers(f"floodvision-mask-preview-{analysis_id}.png"))


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def csv_response(filename, columns, rows):
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(columns)
    writer.writerows([csv_cell(value) for value in row] for row in rows)
    return Response(output.getvalue(), media_type="text/csv", headers=headers(filename))


@router.get("/workspaces/{workspace_id}/batches/{batch_id}/summary.csv", response_class=Response,
            responses={200: {"content": {"text/csv": {}}}})
def batch_csv(workspace_id: UUID, batch_id: UUID, db: DBSession, user: CurrentUser) -> Response:
    batch = batches.get_batch(db, workspace_id, user.id, batch_id)
    rows = [(batch.id, child.analysis_id, child.upload_id, child.filename, child.status, child.error_code)
            for child in batch.children]
    return csv_response(f"floodvision-batch-{batch_id}.csv",
                        ("batch_id", "analysis_id", "upload_id", "filename", "status", "error_code"), rows)


def measurement(summary, group, key):
    section = summary.get(group)
    value = section.get(key) if isinstance(section, dict) else None
    return value if type(value) in (int, float) else None


@router.get("/workspaces/{workspace_id}/exports/analytics.csv", response_class=Response,
            responses={200: {"content": {"text/csv": {}}}})
def analytics_csv(
    workspace_id: UUID, db: DBSession, user: CurrentUser,
    start: datetime | None = None, end: datetime | None = None,
    status: AnalysisStatus | None = None, model_version: ModelVersion = None,
) -> Response:
    workspace_access(db, workspace_id, user.id)
    lower, upper = date_range(start, end, datetime.now(UTC))
    query = (
        select(Analysis, Upload.filename)
        .join(Upload, and_(Upload.id == Analysis.upload_id, Upload.workspace_id == Analysis.workspace_id))
        .where(Analysis.workspace_id == workspace_id, Analysis.created_at >= lower, Analysis.created_at < upper)
    )
    if status is not None:
        query = query.where(Analysis.status == status)
    if model_version is not None:
        query = query.where(Analysis.model_version == model_version)
    records = db.execute(query.order_by(Analysis.created_at, Analysis.id).limit(MAX_CSV_ROWS + 1)).all()
    if len(records) > MAX_CSV_ROWS:
        raise ExportRangeTooLarge()
    fields = (
        ("water_coverage_pct", "statistics", "water_coverage"), ("water_area_km2", "area_analytics", "water_area_km2"),
        ("valid_pixels", "statistics", "valid_pixels"), ("invalid_pixels", "statistics", "invalid_pixels"),
        ("water_regions", "vectorization", "region_count"), ("inference_ms", "timing", "inference_ms"),
        ("pipeline_ms", "worker_timing", "pipeline_ms"),
    )
    columns = ("analysis_id", "filename", "created_at_utc", "status", "model_version", *(field[0] for field in fields))
    rows = []
    for analysis, filename in records:
        summary = (analysis.result_summary or {}) if analysis.status == "succeeded" else {}
        rows.append((analysis.id, filename, analysis.created_at.astimezone(UTC).isoformat(), analysis.status,
                     analysis.model_version, *(measurement(summary, group, key) for _, group, key in fields)))
    return csv_response(f"floodvision-analytics-{workspace_id}.csv", columns, rows)
