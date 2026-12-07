import logging
from datetime import timedelta
from hashlib import sha256
from time import monotonic
from uuid import UUID, uuid4, uuid5

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.core.raster import RasterSettings
from app.integrations.storage import InvalidObject, StorageUnavailable
from app.models.inference import Artifact
from app.models.orchestration import Analysis, Upload
from app.models.reports import AnalysisReport
from app.schemas.reports import ReportArtifact, ReportDocument, ReportMask, ReportView
from app.services.audit import record_event
from app.services.orchestration import Conflict, LimitReached, now

REVISION = "scientific-v1"
MAX_PDF_BYTES = 2 * 1024**2
MAX_ATTEMPTS = 3
LEASE = timedelta(seconds=45)
MAX_GLOBAL_GENERATIONS = 2
log = logging.getLogger(__name__)


class ReportUnavailable(ApplicationError):
    status = 503
    code = "report_unavailable"
    public_message = "The scientific report is temporarily unavailable."


def report_id(analysis_id: UUID) -> UUID:
    return uuid5(analysis_id, "FloodVision-AI/analysis-report/" + REVISION)


def object_key(workspace_id, id):
    return f"workspaces/{workspace_id}/reports/{id}.pdf"


def read_state(db: Session, analysis: Analysis) -> ReportView:
    id = report_id(analysis.id)
    row = db.get(AnalysisReport, id, populate_existing=True)
    base = {"id": id, "analysis_id": analysis.id, "workspace_id": analysis.workspace_id, "revision": REVISION}
    if row is None:
        return ReportView(**base, state="not_generated")
    expired = row.state == "generating" and row.lease_until <= now()
    return ReportView(
        **base, state="failed" if expired else row.state, created_at=row.created_at,
        size_bytes=row.size_bytes, sha256=row.sha256,
        error_code="generation_expired" if expired else row.error_code,
        can_retry=(row.state == "failed" or expired) and row.attempts < MAX_ATTEMPTS,
    )


def snapshot(db: Session, analysis: Analysis, row: AnalysisReport) -> ReportDocument:
    upload = db.get(Upload, analysis.upload_id)
    if upload is None or upload.workspace_id != analysis.workspace_id or analysis.completed_at is None:
        raise Conflict()
    artifacts = list(db.scalars(select(Artifact).where(Artifact.analysis_id == analysis.id).order_by(Artifact.kind)))
    mask = report_mask(next((item for item in artifacts if item.kind == "water_mask"), None))
    return ReportDocument(
        report_id=row.id, analysis_id=analysis.id, created_at=row.created_at, analysis_at=analysis.completed_at,
        source_filename=upload.filename, source_sha256=upload.verified_sha256, model_version=analysis.model_version,
        measurements=analysis.result_summary or {}, mask=mask,
        artifacts=[ReportArtifact(kind=item.kind, filename=item.filename, size_bytes=item.size_bytes, sha256=item.sha256)
                   for item in artifacts],
    )


def claim(db: Session, analysis: Analysis, uid: UUID, request_id: str) -> tuple[ReportDocument, UUID] | None:
    if analysis.status != "succeeded":
        raise Conflict()
    id = report_id(analysis.id)
    row = db.get(AnalysisReport, id, with_for_update=True)
    moment = now()
    if row and (row.state == "ready" or row.attempts >= MAX_ATTEMPTS or
                (row.state == "generating" and row.lease_until > moment)):
        return None
    active = db.scalar(select(func.count()).select_from(AnalysisReport).where(
        AnalysisReport.state == "generating", AnalysisReport.lease_until > moment,
    ))
    if active >= MAX_GLOBAL_GENERATIONS:
        raise LimitReached()
    token = uuid4()
    if row is None:
        row = AnalysisReport(id=id, analysis_id=analysis.id, workspace_id=analysis.workspace_id, revision=REVISION,
                             attempts=0, created_at=moment)
        db.add(row)
    row.state, row.claim, row.lease_until = "generating", token, moment + LEASE
    row.attempts += 1
    row.error_code = None
    document = snapshot(db, analysis, row)
    record_event(db, request_id, uid, "report.generate", "analysis_report", id, workspace_id=analysis.workspace_id)
    db.commit()
    return document, token


def report_mask(artifact: Artifact | None) -> ReportMask | None:
    if artifact is None or artifact.size_bytes > 24 * 1024**2:
        return None
    return ReportMask(key=artifact.object_key, size_bytes=artifact.size_bytes, sha256=artifact.sha256)


def renderer_response(cfg: RasterSettings, path: str, payload: dict, media_type: str, max_bytes: int) -> bytes:
    if not cfg.renderer_url or not cfg.renderer_token:
        raise ReportUnavailable()
    deadline = monotonic() + 18
    try:
        with httpx.Client(timeout=12, follow_redirects=False, trust_env=False) as connection:
            with connection.stream("POST", cfg.renderer_url.rstrip("/") + path, json=payload,
                                   headers={"Authorization": "Bearer " + cfg.renderer_token.get_secret_value()}) as reply:
                if reply.status_code != 200 or reply.headers.get("content-type") != media_type:
                    raise ReportUnavailable()
                result = bytearray()
                for chunk in reply.iter_bytes(chunk_size=8192):
                    result.extend(chunk)
                    if len(result) > max_bytes or monotonic() > deadline:
                        raise ReportUnavailable()
    except httpx.HTTPError:
        raise ReportUnavailable() from None
    return bytes(result)


def render(document: ReportDocument, cfg: RasterSettings) -> bytes:
    pdf = renderer_response(cfg, "/report/pdf", document.model_dump(mode="json"), "application/pdf", MAX_PDF_BYTES)
    if not pdf.startswith(b"%PDF-") or not pdf.rstrip().endswith(b"%%EOF"):
        raise ReportUnavailable()
    return pdf


def generate(db: Session, document: ReportDocument, token: UUID, wid: UUID, storage, cfg: RasterSettings) -> None:
    pdf = None
    digest = None
    error = None
    try:
        pdf = render(document, cfg)
        digest = sha256(pdf).hexdigest()
        storage.publish_document(object_key(wid, document.report_id), pdf, digest, monotonic() + 10, MAX_PDF_BYTES)
    except (ReportUnavailable, StorageUnavailable, InvalidObject) as failure:
        log.warning("report_generation_failed error_type=%s", type(failure).__name__)
        error = "report_unavailable"
    row = db.get(AnalysisReport, document.report_id, with_for_update=True, populate_existing=True)
    if row is None or row.claim != token or row.lease_until <= now():
        db.rollback()
        return
    row.claim = row.lease_until = None
    row.state, row.error_code = ("failed", error) if error else ("ready", None)
    if error is None:
        row.size_bytes, row.sha256 = len(pdf), digest
    db.commit()


def download(storage, state: ReportView) -> bytes:
    if state.state != "ready":
        raise Conflict()
    try:
        return storage.read_document(object_key(state.workspace_id, state.id), state.size_bytes, state.sha256,
                                     monotonic() + 10, MAX_PDF_BYTES)
    except (StorageUnavailable, InvalidObject):
        raise ReportUnavailable() from None
