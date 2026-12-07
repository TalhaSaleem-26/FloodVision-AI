from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import get_settings
from app.core.config import Settings

router = APIRouter(tags=["service"])


class ServiceInfo(BaseModel):
    name: str
    version: str
    api_version: str


@router.get("/info")
async def service_info(settings: Annotated[Settings, Depends(get_settings)]) -> ServiceInfo:
    return ServiceInfo(name=settings.app_name, version=settings.app_version, api_version="v1")
