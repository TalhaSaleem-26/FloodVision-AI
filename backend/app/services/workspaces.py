from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.models.identity import Membership, User, Workspace, WorkspaceRole
from app.repositories.workspaces import workspace_for_member
from app.schemas.identity import MemberCreate, WorkspaceCreate, WorkspaceUpdate
from app.services.audit import record_event


class NotFound(ApplicationError):
    status = 404
    code = "not_found"
    public_message = "The requested resource was not found."


class Forbidden(ApplicationError):
    status = 403
    code = "forbidden"
    public_message = "Workspace owner permission is required."


class MembershipConflict(ApplicationError):
    status = 409
    code = "duplicate_membership"
    public_message = "The user is already a workspace member."


class FinalOwner(ApplicationError):
    status = 409
    code = "final_owner"
    public_message = "A workspace must retain at least one owner."


def create(db: Session, actor_id: UUID, payload: WorkspaceCreate, rid: str) -> Workspace:
    workspace = Workspace(creator_id=actor_id, **payload.model_dump())
    db.add(workspace)
    db.flush()
    db.add(Membership(workspace_id=workspace.id, user_id=actor_id, role=WorkspaceRole.OWNER))
    record_event(db, rid, actor_id, "workspace.create", "workspace", workspace.id, workspace_id=workspace.id)
    db.commit()
    return workspace


def get(db: Session, workspace_id: UUID, actor_id: UUID) -> tuple[Workspace, WorkspaceRole]:
    result = workspace_for_member(db, workspace_id, actor_id)
    if result is None:
        raise NotFound()
    workspace, role = result
    return workspace, role


def require_owner(db: Session, workspace_id: UUID, actor_id: UUID, *, lock: bool = False) -> Workspace:
    if lock:
        # Read membership only after acquiring the shared mutation lock for this workspace.
        workspace = db.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
        membership = db.get(Membership, (workspace_id, actor_id)) if workspace else None
        if membership is None:
            raise NotFound()
        role = membership.role
    else:
        result = workspace_for_member(db, workspace_id, actor_id)
        if result is None:
            raise NotFound()
        workspace, role = result
    if role != WorkspaceRole.OWNER:
        raise Forbidden()
    return workspace


def update(db: Session, wid: UUID, actor_id: UUID, payload: WorkspaceUpdate, rid: str) -> Workspace:
    workspace = require_owner(db, wid, actor_id, lock=True)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(workspace, field, value)
    record_event(db, rid, actor_id, "workspace.update", "workspace", wid, workspace_id=wid)
    db.commit()
    return workspace


def members(db: Session, wid: UUID, actor_id: UUID, offset: int, limit: int) -> list[Membership]:
    # Keep membership administration lists owner-only.
    require_owner(db, wid, actor_id)
    return list(db.scalars(select(Membership).where(Membership.workspace_id == wid)
                           .order_by(Membership.created_at, Membership.user_id).offset(offset).limit(limit)))


def add_member(db: Session, wid: UUID, actor_id: UUID, payload: MemberCreate, rid: str) -> Membership:
    require_owner(db, wid, actor_id, lock=True)
    if db.get(User, payload.user_id) is None:
        raise NotFound()
    if db.get(Membership, (wid, payload.user_id)) is not None:
        raise MembershipConflict()
    member = Membership(workspace_id=wid, user_id=payload.user_id, role=payload.role)
    db.add(member)
    record_event(db, rid, actor_id, "member.add", "membership", payload.user_id, workspace_id=wid)
    db.commit()
    return member


def change_member(
    db: Session, wid: UUID, actor_id: UUID, user_id: UUID, role: WorkspaceRole | None, rid: str,
) -> Membership:
    require_owner(db, wid, actor_id, lock=True)
    member = db.get(Membership, (wid, user_id))
    if member is None:
        raise NotFound()
    if member.role == WorkspaceRole.OWNER and role != WorkspaceRole.OWNER:
        owners = db.scalar(select(func.count()).select_from(Membership).where(
            Membership.workspace_id == wid, Membership.role == WorkspaceRole.OWNER,
        ))
        if owners <= 1:
            raise FinalOwner()
    if role is None:
        db.delete(member)
        action = "member.remove"
    else:
        member.role = role
        action = "member.role_change"
    record_event(db, rid, actor_id, action, "membership", user_id, workspace_id=wid)
    db.commit()
    return member
