from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints, field_validator, model_validator

from app.models.identity import WorkspaceRole

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Description = Annotated[str, StringConstraints(max_length=1000)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(InputModel):
    email: Annotated[EmailStr, Field(max_length=254)]
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, email: str) -> str:
        normalized = email.lower()
        if len(normalized) > 254:
            raise ValueError("Email address exceeds the supported length")
        return normalized


class Registration(Login):
    display_name: Name
    password: SecretStr = Field(min_length=15, max_length=128)


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str
    platform_role: str
    created_at: datetime


class AccessToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class WorkspaceCreate(InputModel):
    name: Name
    description: Description | None = None


class WorkspaceUpdate(InputModel):
    name: Name | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def require_changes(self) -> "WorkspaceUpdate":
        if not self.model_fields_set or ("name" in self.model_fields_set and self.name is None):
            raise ValueError("Provide workspace changes and a non-null name when changing it")
        return self


class WorkspaceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    current_member_role: WorkspaceRole


class WorkspacePage(BaseModel):
    items: list[WorkspaceView]
    limit: int
    offset: int
    next_offset: int | None


class MemberRole(InputModel):
    role: WorkspaceRole


class MemberCreate(MemberRole):
    user_id: UUID


class MemberView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    role: WorkspaceRole
    created_at: datetime


class MemberPage(BaseModel):
    items: list[MemberView]
    next_offset: int | None
