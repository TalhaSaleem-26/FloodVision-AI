import asyncio
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

from anyio import to_thread
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from starlette.responses import JSONResponse

from app.api.dependencies import get_settings
from app.core.config import Settings
from app.core.errors import ErrorResponse
from app.database.session import get_database, postgres_connectivity, postgres_schema
from app.services.orchestration import outbox_count

HealthCheck = Callable[[Request], Awaitable[bool]]
CheckStatus = Literal["healthy", "unhealthy", "unconfigured"]
router = APIRouter(prefix="/health", tags=["health"])
UNCONFIGURED = ("postgresql", "redis", "object_storage", "ml_workers")


class Liveness(BaseModel):
    status: Literal["live"] = "live"


class Readiness(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: dict[str, CheckStatus]


class ReadinessError(Readiness, ErrorResponse):
    pass


async def lifecycle_active(request: Request) -> bool:
    return request.app.state.started


def get_readiness_checks(request: Request) -> dict[str, HealthCheck]:
    checks = {"application": lifecycle_active}
    if request.app.state.database is not None:
        checks.update(postgresql=postgres_connectivity, database_schema=postgres_schema)
    if request.app.state.storage is not None:
        checks.update(object_storage=storage_connectivity, outbox_backlog=backlog_admissible)
    if request.app.state.redis is not None:
        checks["redis"] = broker_connectivity
    return checks


async def storage_connectivity(request: Request) -> bool:
    return await to_thread.run_sync(request.app.state.storage.check, abandon_on_cancel=True)


async def broker_connectivity(request: Request) -> bool:
    return await to_thread.run_sync(request.app.state.redis.ping, abandon_on_cancel=True)


async def backlog_admissible(request: Request) -> bool:
    def check():
        with get_database(request).sessions() as db:
            return outbox_count(db) < request.app.state.orchestration.max_backlog
    return await to_thread.run_sync(check, abandon_on_cancel=True)


async def run_check(
    check: HealthCheck, request: Request, timeout: float,
) -> CheckStatus:
    try:
        async with asyncio.timeout(timeout):
            return "healthy" if await check(request) else "unhealthy"
    except Exception:
        return "unhealthy"


@router.get("/live")
async def live() -> Liveness:
    return Liveness()


@router.get("/ready", response_model=Readiness, responses={503: {"model": ReadinessError}})
async def ready(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    checks: Annotated[dict[str, HealthCheck], Depends(get_readiness_checks)],
) -> Readiness | JSONResponse:
    results: dict[str, CheckStatus] = dict.fromkeys(UNCONFIGURED, "unconfigured")
    statuses = await asyncio.gather(*(
        run_check(check, request, settings.health_timeout_seconds) for check in checks.values()
    ))
    results.update(zip(checks, statuses, strict=True))
    if any(status == "unhealthy" and name != "redis" for name, status in zip(checks, statuses, strict=True)):
        body = ReadinessError(
            status="not_ready", checks=results, code="not_ready",
            message="A required readiness check failed.", request_id=request.state.request_id,
        )
        return JSONResponse(body.model_dump(), status_code=503)
    return Readiness(status="ready", checks=results)
