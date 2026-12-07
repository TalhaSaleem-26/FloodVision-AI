from datetime import datetime
from threading import BoundedSemaphore
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.api.v1.auth import CurrentUser
from app.database.session import DBSession
from app.models.copilot import Conversation
from app.models.identity import Workspace
from app.services.audit import record_event
from app.services.copilot import CopilotContext, Evidence, retrieve
from app.services.copilot_provider import Settings, availability, handle
from app.services.copilot_research import methodology
from app.services.orchestration import LimitReached, now, workspace_access
from app.services.workspaces import NotFound

def private_response(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/workspaces/{workspace_id}/copilot", tags=["copilot"],
                   dependencies=[Depends(private_response)])
slots = BoundedSemaphore(2)


class Title(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=80)


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    id: UUID
    text: str = Field(min_length=1, max_length=1000)
    context: CopilotContext = Field(default_factory=CopilotContext)


class Turn(BaseModel):
    id: UUID
    question: str
    answer: str
    context: CopilotContext
    evidence: list[Evidence]
    provider: str


class ConversationItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    updated_at: datetime


class ConversationDetail(ConversationItem):
    messages: list[Turn]


class ProviderState(BaseModel):
    mode: str = "grounded_local"
    external_available: bool = False


def owner_scope(wid, uid):
    return (Conversation.workspace_id == wid, Conversation.owner_id == uid)


def entry(db, wid, uid, cid, *, lock=False):
    if lock:
        db.scalar(select(Workspace.id).where(Workspace.id == wid).with_for_update())
    workspace_access(db, wid, uid)
    query = select(Conversation).where(*owner_scope(wid, uid), Conversation.id == cid)
    item = db.scalar(query.with_for_update() if lock else query)
    if item is None:
        raise NotFound()
    return item


@router.get("/provider")
def state(workspace_id: UUID, db: DBSession, user: CurrentUser) -> ProviderState:
    workspace_access(db, workspace_id, user.id)
    mode = availability(Settings())
    return ProviderState(mode=mode, external_available=mode == "external_configured")


@router.get("/conversations")
def conversations(workspace_id: UUID, db: DBSession, user: CurrentUser,
                  offset: Annotated[int, Query(ge=0, le=30)] = 0) -> list[ConversationItem]:
    workspace_access(db, workspace_id, user.id)
    return [ConversationItem.model_validate(row) for row in db.scalars(select(Conversation).where(
        *owner_scope(workspace_id, user.id),
    ).order_by(Conversation.updated_at.desc(), Conversation.id).offset(offset).limit(10))]


@router.post("/conversations", status_code=201)
def create(workspace_id: UUID, payload: Title, request: Request, db: DBSession, user: CurrentUser) -> ConversationItem:
    uid = user.id
    db.scalar(select(Workspace.id).where(Workspace.id == workspace_id).with_for_update())
    workspace_access(db, workspace_id, uid)
    if db.scalar(select(func.count()).select_from(Conversation).where(*owner_scope(workspace_id, uid))) >= 30:
        raise LimitReached()
    item = Conversation(workspace_id=workspace_id, owner_id=uid, title=payload.title, messages=[])
    db.add(item)
    db.flush()
    record_event(db, request.state.request_id, uid, "copilot.create", "copilot_conversation", item.id, workspace_id=workspace_id)
    view = ConversationItem.model_validate(item)
    db.commit()
    return view


@router.get("/conversations/{cid}")
def detail(workspace_id: UUID, cid: UUID, db: DBSession, user: CurrentUser, response: Response) -> ConversationDetail:
    response.headers["Cache-Control"] = "private, no-store"
    return ConversationDetail.model_validate(entry(db, workspace_id, user.id, cid))


@router.patch("/conversations/{cid}")
def rename(workspace_id: UUID, cid: UUID, payload: Title, request: Request, db: DBSession, user: CurrentUser) -> ConversationItem:
    item = entry(db, workspace_id, user.id, cid, lock=True)
    item.title, item.updated_at = payload.title, now()
    record_event(db, request.state.request_id, user.id, "copilot.rename", "copilot_conversation", cid, workspace_id=workspace_id)
    view = ConversationItem.model_validate(item)
    db.commit()
    return view


@router.delete("/conversations/{cid}", status_code=204)
def delete(workspace_id: UUID, cid: UUID, request: Request, db: DBSession, user: CurrentUser) -> None:
    db.delete(entry(db, workspace_id, user.id, cid, lock=True))
    record_event(db, request.state.request_id, user.id, "copilot.delete", "copilot_conversation", cid, workspace_id=workspace_id)
    db.commit()


@router.post("/conversations/{cid}/turns")
def turn(workspace_id: UUID, cid: UUID, question: Question, request: Request, db: DBSession,
         user: CurrentUser, response: Response) -> Turn:
    response.headers["Cache-Control"] = "private, no-store"
    uid = user.id
    item = entry(db, workspace_id, uid, cid)
    for saved in item.messages:
        if saved["id"] == str(question.id):
            return Turn.model_validate(saved)
    if len(item.messages) >= 30 or not slots.acquire(blocking=False):
        raise LimitReached()
    try:
        sources = retrieve(db, request, response, user, workspace_id, question.context)
        method = methodology(question.text, f"#/app/{workspace_id}/")
        if method:
            sources.append(method)
        answer, mode = handle(Settings(), question.text, sources)
        result = Turn(id=question.id, question=question.text, context=question.context,
                      answer=answer, evidence=sources, provider=mode)
        db.rollback()
        item = entry(db, workspace_id, uid, cid, lock=True)
        for saved in item.messages:
            if saved["id"] == str(question.id):
                return Turn.model_validate(saved)
        if len(item.messages) >= 30:
            raise LimitReached()
        item.messages = [*item.messages, result.model_dump(mode="json")]
        item.updated_at = now()
        record_event(db, request.state.request_id, uid, "copilot.answer", "copilot_conversation", cid, workspace_id=workspace_id)
        db.commit()
        return result
    finally:
        slots.release()
