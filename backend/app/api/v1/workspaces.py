from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from app.api.v1.auth import CurrentUser
from app.database.session import DBSession
from app.models.identity import Workspace, WorkspaceRole
from app.repositories.workspaces import list_for_member
from app.schemas.identity import (
    MemberCreate, MemberPage, MemberRole, MemberView, WorkspaceCreate, WorkspacePage,
    WorkspaceUpdate, WorkspaceView,
)
from app.services import workspaces

router = APIRouter(prefix="/workspaces", tags=["workspaces"])
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=10000)]


def workspace_view(workspace: Workspace, role: WorkspaceRole) -> WorkspaceView:
    return WorkspaceView(
        id=workspace.id, name=workspace.name, description=workspace.description,
        created_at=workspace.created_at, updated_at=workspace.updated_at, current_member_role=role,
    )


@router.post("", status_code=201)
def create(payload: WorkspaceCreate, request: Request, db: DBSession, user: CurrentUser) -> WorkspaceView:
    return workspace_view(workspaces.create(db, user.id, payload, request.state.request_id), WorkspaceRole.OWNER)


@router.get("")
def list_workspaces(db: DBSession, user: CurrentUser, limit: Limit = 25, offset: Offset = 0) -> WorkspacePage:
    items = list_for_member(db, user.id, offset, limit + 1)
    return WorkspacePage(
        items=[workspace_view(workspace, role) for workspace, role in items[:limit]], limit=limit, offset=offset,
        next_offset=offset + limit if len(items) > limit and offset + limit <= 10000 else None,
    )


@router.get("/{workspace_id}")
def get(workspace_id: UUID, db: DBSession, user: CurrentUser) -> WorkspaceView:
    return workspace_view(*workspaces.get(db, workspace_id, user.id))


@router.patch("/{workspace_id}")
def update(
    workspace_id: UUID, payload: WorkspaceUpdate, request: Request, db: DBSession, user: CurrentUser,
) -> WorkspaceView:
    return workspace_view(
        workspaces.update(db, workspace_id, user.id, payload, request.state.request_id), WorkspaceRole.OWNER,
    )


@router.get("/{workspace_id}/members")
def list_members(
    workspace_id: UUID, db: DBSession, user: CurrentUser, limit: Limit = 25, offset: Offset = 0,
) -> MemberPage:
    items = workspaces.members(db, workspace_id, user.id, offset, limit + 1)
    return MemberPage(
        items=[MemberView.model_validate(item) for item in items[:limit]],
        next_offset=offset + limit if len(items) > limit and offset + limit <= 10000 else None,
    )


@router.post("/{workspace_id}/members", status_code=201)
def add_member(
    workspace_id: UUID, payload: MemberCreate, request: Request, db: DBSession, user: CurrentUser,
) -> MemberView:
    return MemberView.model_validate(
        workspaces.add_member(db, workspace_id, user.id, payload, request.state.request_id)
    )


@router.patch("/{workspace_id}/members/{user_id}")
def update_member(
    workspace_id: UUID, user_id: UUID, payload: MemberRole, request: Request, db: DBSession, user: CurrentUser,
) -> MemberView:
    return MemberView.model_validate(
        workspaces.change_member(db, workspace_id, user.id, user_id, payload.role, request.state.request_id)
    )


@router.delete("/{workspace_id}/members/{user_id}", status_code=204)
def remove_member(
    workspace_id: UUID, user_id: UUID, request: Request, db: DBSession, user: CurrentUser,
) -> Response:
    workspaces.change_member(db, workspace_id, user.id, user_id, None, request.state.request_id)
    return Response(status_code=204)
