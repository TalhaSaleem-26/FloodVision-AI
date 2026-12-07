from uuid import UUID

from sqlalchemy.orm import Session

from app.models.identity import AuditEvent


def record_event(
    db: Session, request_id: str, actor_id: UUID, action: str,
    resource_type: str, resource_id: UUID, *, workspace_id: UUID | None = None,
) -> None:
    db.add(AuditEvent(
        request_id=request_id, actor_id=actor_id, workspace_id=workspace_id,
        action=action, resource_type=resource_type, resource_id=resource_id,
    ))
