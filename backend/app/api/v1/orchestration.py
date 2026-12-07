from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import and_, select

from app.api.v1.auth import CurrentUser
from app.api.v1.workspaces import Limit, Offset
from app.core.orchestration import OrchestrationSettings
from app.database.session import DBSession
from app.integrations.storage import StorageUnavailable
from app.models.identity import Membership
from app.models.inference import Artifact
from app.models.orchestration import Analysis, Upload
from app.schemas.batches import BatchCreate, BatchPage, BatchView
from app.schemas.orchestration import (
    AnalysisCreate, AnalysisListItem, AnalysisPage, AnalysisView, ArtifactDownload, ArtifactView,
    UploadCreate, UploadPage, UploadTarget, UploadView,
)
from app.services import batches, orchestration as service
from app.services import samples
from app.services.analysis_summary import AnalysisStatus, Summary, date_range, summarize
from app.services.workspaces import NotFound

router = APIRouter(tags=["uploads and analyses"])


def orchestration_state(request: Request):
    if request.app.state.storage is None:
        raise StorageUnavailable()
    return request.app.state.orchestration


Configured = Annotated[OrchestrationSettings, Depends(orchestration_state)]
Key = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_.-]{1,128}$")]
ModelVersion = Annotated[str | None, Query(min_length=1, max_length=64)]


@router.get("/samples")
def sample_catalog(user: CurrentUser) -> list[samples.Sample]:
    return list(samples.catalog().values())


@router.post("/workspaces/{workspace_id}/samples/{sample_id}/prepare", status_code=202)
def prepare_sample(
    workspace_id: UUID, sample_id: str, request: Request, db: DBSession, user: CurrentUser, cfg: Configured,
) -> UploadView:
    return UploadView.model_validate(samples.prepare(
        db, request.app.state.storage, cfg, workspace_id, user.id, sample_id, request.state.request_id,
    ))


@router.post("/workspaces/{workspace_id}/uploads", status_code=201)
def initialize_upload(
    workspace_id: UUID, payload: UploadCreate, request: Request, db: DBSession, user: CurrentUser, cfg: Configured,
) -> UploadTarget:
    upload, url = service.create_upload(
        db, request.app.state.storage, cfg, workspace_id, user.id, payload, request.state.request_id,
    )
    return UploadTarget(
        upload=UploadView.model_validate(upload), url=url,
        headers={"Content-Type": payload.content_type, "Content-Length": str(payload.size)},
    )


@router.get("/workspaces/{workspace_id}/uploads")
def list_uploads(
    workspace_id: UUID, db: DBSession, user: CurrentUser, limit: Limit = 25, offset: Offset = 0,
) -> UploadPage:
    service.workspace_access(db, workspace_id, user.id)
    items = list(db.scalars(select(Upload).where(Upload.workspace_id == workspace_id)
                            .order_by(Upload.created_at.desc(), Upload.id.desc()).offset(offset).limit(limit + 1)))
    return UploadPage(
        items=[UploadView.model_validate(row) for row in items[:limit]],
        next_offset=offset + limit if len(items) > limit and offset + limit <= 10000 else None,
    )


@router.get("/uploads/{upload_id}")
def get_upload(upload_id: UUID, db: DBSession, user: CurrentUser) -> UploadView:
    return UploadView.model_validate(service.find_upload(db, upload_id, user.id))


@router.post("/uploads/{upload_id}/complete", status_code=202)
def complete_upload(
    upload_id: UUID, request: Request, db: DBSession, user: CurrentUser, cfg: Configured,
) -> UploadView:
    return UploadView.model_validate(service.complete_upload(db, cfg, upload_id, user.id, request.state.request_id))


@router.post("/analyses", status_code=202)
def create_analysis(
    payload: AnalysisCreate, request: Request, db: DBSession, user: CurrentUser, key: Key, cfg: Configured,
) -> AnalysisView:
    return AnalysisView.model_validate(service.create_analysis(db, cfg, user.id, payload, key, request.state.request_id))


@router.post("/workspaces/{workspace_id}/batches", status_code=202)
def create_batch(
    workspace_id: UUID, payload: BatchCreate, request: Request, db: DBSession, user: CurrentUser,
    key: Key, cfg: Configured,
) -> BatchView:
    return batches.create_batch(db, cfg, workspace_id, user.id, payload, key, request.state.request_id)


@router.get("/workspaces/{workspace_id}/batches")
def list_batches(
    workspace_id: UUID, request: Request, db: DBSession, user: CurrentUser, limit: Limit = 25, offset: Offset = 0,
) -> BatchPage:
    return batches.list_batches(db, request.app.state.orchestration, workspace_id, user.id, limit, offset)


@router.get("/workspaces/{workspace_id}/batches/{batch_id}")
def get_batch(workspace_id: UUID, batch_id: UUID, db: DBSession, user: CurrentUser) -> BatchView:
    return batches.get_batch(db, workspace_id, user.id, batch_id)


@router.post("/workspaces/{workspace_id}/batches/{batch_id}/analyses/{analysis_id}/retry", status_code=202)
def retry_batch_child(
    workspace_id: UUID, batch_id: UUID, analysis_id: UUID, request: Request,
    db: DBSession, user: CurrentUser, cfg: Configured,
) -> BatchView:
    return batches.retry_child(db, cfg, workspace_id, user.id, batch_id, analysis_id, request.state.request_id)


@router.get("/analyses")
def list_analyses(
    db: DBSession, user: CurrentUser, workspace_id: UUID | None = None, limit: Limit = 25, offset: Offset = 0,
    start: datetime | None = None, end: datetime | None = None, status: AnalysisStatus | None = None,
    model_version: ModelVersion = None,
) -> AnalysisPage:
    query = (
        select(Analysis, Upload.filename)
        .join(Membership, Membership.workspace_id == Analysis.workspace_id)
        .outerjoin(Upload, and_(Upload.id == Analysis.upload_id, Upload.workspace_id == Analysis.workspace_id))
        .where(Membership.user_id == user.id)
    )
    if workspace_id is not None:
        service.workspace_access(db, workspace_id, user.id)
        query = query.where(Analysis.workspace_id == workspace_id)
    if start is not None or end is not None:
        lower, upper = date_range(start, end, datetime.now(UTC))
        query = query.where(Analysis.created_at >= lower, Analysis.created_at < upper)
    if status is not None:
        query = query.where(Analysis.status == status)
    if model_version is not None:
        query = query.where(Analysis.model_version == model_version)
    items = list(db.execute(query.order_by(Analysis.created_at.desc(), Analysis.id.desc())
                            .offset(offset).limit(limit + 1)))
    return AnalysisPage(
        items=[
            AnalysisListItem(
                **AnalysisView.model_validate(row).model_dump(exclude={"scientific_validation"}),
                source_filename=filename,
            )
            for row, filename in items[:limit]
        ],
        next_offset=offset + limit if len(items) > limit and offset + limit <= 10000 else None,
    )


@router.get("/workspaces/{workspace_id}/analysis-summary")
def workspace_analysis_summary(
    workspace_id: UUID, db: DBSession, user: CurrentUser,
    start: datetime | None = None, end: datetime | None = None,
    status: AnalysisStatus | None = None, model_version: ModelVersion = None, include_measurements: bool = True,
) -> Summary:
    service.workspace_access(db, workspace_id, user.id)
    now = datetime.now(UTC)
    lower, upper = date_range(start, end, now)
    return summarize(db, workspace_id, lower, upper, now, status, model_version, include_measurements)


@router.get("/analyses/{analysis_id}")
def get_analysis(analysis_id: UUID, db: DBSession, user: CurrentUser) -> AnalysisView:
    return AnalysisView.model_validate(_visible_analysis(db, user.id, analysis_id))


def _visible_analysis(db, user_id: UUID, analysis_id: UUID) -> Analysis:
    item = db.scalar(select(Analysis).join(Membership, Membership.workspace_id == Analysis.workspace_id)
                     .where(Analysis.id == analysis_id, Membership.user_id == user_id))
    if item is None:
        raise NotFound()
    return item


@router.get("/analyses/{analysis_id}/artifacts")
def list_artifacts(analysis_id: UUID, db: DBSession, user: CurrentUser) -> list[ArtifactView]:
    analysis = _visible_analysis(db, user.id, analysis_id)
    if analysis.status != "succeeded":
        return []
    rows = db.scalars(select(Artifact).where(Artifact.analysis_id == analysis_id).order_by(Artifact.kind))
    return [ArtifactView.model_validate(row) for row in rows]


@router.get("/analyses/{analysis_id}/artifacts/{artifact_id}/download")
def download_artifact(
    analysis_id: UUID, artifact_id: UUID, request: Request, db: DBSession, user: CurrentUser,
) -> ArtifactDownload:
    analysis = _visible_analysis(db, user.id, analysis_id)
    artifact = db.scalar(select(Artifact).where(Artifact.id == artifact_id,
                                               Artifact.analysis_id == analysis_id))
    if analysis.status != "succeeded" or artifact is None:
        raise NotFound()
    cfg = orchestration_state(request)
    return ArtifactDownload(
        artifact=ArtifactView.model_validate(artifact),
        url=request.app.state.storage.download_url(artifact.object_key),
        expires_in=cfg.presign_seconds,
    )
