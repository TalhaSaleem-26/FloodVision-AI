from contextlib import asynccontextmanager
from logging import Logger

from fastapi import FastAPI, Request
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.api.health import router as health_router
from app.api.v1.router import router as product_router
from app.api.v1.auth import router as auth_router
from app.api.v1.activity import router as activity_router
from app.api.v1.copilot import router as copilot_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.temporal import router as temporal_router
from app.api.v1.orchestration import router as orchestration_router
from app.api.v1.raster import router as raster_router
from app.api.v1.reports import router as reports_router
from app.api.v1.workspaces import router as workspace_router
from app.core.config import Settings
from app.core.errors import ErrorResponse, application_error, register_error_handlers
from app.core.logging import configure_request_logging
from app.core.orchestration import OrchestrationSettings
from app.core.middleware import (
    IdentityBodyLimit, InternalErrorBoundary, PublicCORSMiddleware, RequestContextMiddleware,
)
from app.core.security import Security
from app.database.config import PersistenceSettings
from app.database.session import Database, DatabaseUnavailable
from app.integrations.storage import S3Storage


def create_app(
    settings: Settings | None = None, persistence: PersistenceSettings | None = None,
    orchestration: OrchestrationSettings | None = None,
) -> FastAPI:
    settings = settings if settings is not None else Settings()
    persistence = persistence if persistence is not None else PersistenceSettings()
    persistence.validate_api(settings)
    orchestration = orchestration if orchestration is not None else OrchestrationSettings()
    if settings.environment == "production":
        orchestration.validate_production()
        if orchestration.s3_bucket and (
            not persistence.database_url or persistence.database_sslmode != "verify-full"
            or not orchestration.redis_url
        ):
            raise ValueError("Production orchestration requires authenticated database TLS and a TLS broker")
    logger = Logger("floodvision.requests")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        handler = configure_request_logging(logger, settings)
        try:
            if persistence.database_url:
                app.state.database = Database(persistence)
                app.state.security = await run_in_threadpool(Security, persistence)
            if orchestration.s3_bucket:
                app.state.storage = await run_in_threadpool(S3Storage, orchestration)
            if orchestration.redis_url:
                app.state.redis = orchestration.redis_client()
            app.state.started = True
            yield
        finally:
            app.state.started = False
            if app.state.storage is not None:
                await run_in_threadpool(app.state.storage.close)
                app.state.storage = None
            if app.state.redis is not None:
                await run_in_threadpool(app.state.redis.close)
                app.state.redis = None
            if app.state.database is not None:
                await run_in_threadpool(app.state.database.engine.dispose)
                app.state.database = None
                app.state.security = None
            logger.removeHandler(handler)
            handler.close()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="API foundation for the FloodVision AI surface-water research platform.",
        lifespan=lifespan,
        openapi_url="/openapi.json" if settings.openapi_enabled else None,
        docs_url="/docs" if settings.openapi_enabled else None,
        redoc_url="/redoc" if settings.openapi_enabled else None,
        responses={500: {"model": ErrorResponse}},
    )
    app.state.settings = settings
    app.state.started = False
    app.state.database = None
    app.state.security = None
    app.state.orchestration = orchestration
    app.state.storage = None
    app.state.redis = None
    app.include_router(health_router)
    app.include_router(product_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(activity_router, prefix=settings.api_prefix)
    app.include_router(copilot_router, prefix=settings.api_prefix)
    app.include_router(intelligence_router, prefix=settings.api_prefix)
    app.include_router(temporal_router, prefix=settings.api_prefix)
    app.include_router(workspace_router, prefix=settings.api_prefix)
    app.include_router(orchestration_router, prefix=settings.api_prefix)
    app.include_router(raster_router, prefix=settings.api_prefix)
    app.include_router(reports_router, prefix=settings.api_prefix)
    register_error_handlers(app)

    async def database_error(request: Request, exc: SQLAlchemyError):
        return await application_error(request, DatabaseUnavailable())

    app.add_exception_handler(SQLAlchemyError, database_error)
    app.add_middleware(IdentityBodyLimit, prefix=settings.api_prefix)
    app.add_middleware(InternalErrorBoundary)
    app.add_middleware(
        PublicCORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["X-Request-ID", "Authorization", "Content-Type", "Idempotency-Key", "Last-Event-ID"],
        expose_headers=["X-Request-ID"],
        allow_credentials=settings.cors_credentials,
    )
    app.add_middleware(RequestContextMiddleware, logger=logger, service=settings.app_name)
    return app
