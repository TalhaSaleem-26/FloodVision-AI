from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import Membership, Workspace


def workspace_for_member(db: Session, workspace_id: UUID, user_id: UUID):
    return db.execute(
        select(Workspace, Membership.role)
        .join(Membership)
        .where(Workspace.id == workspace_id, Membership.user_id == user_id)
    ).one_or_none()


def list_for_member(db: Session, user_id: UUID, offset: int, limit: int):
    return list(db.execute(
        select(Workspace, Membership.role).join(Membership).where(Membership.user_id == user_id)
        .order_by(Workspace.created_at.desc(), Workspace.id.desc()).offset(offset).limit(limit)
    ))
