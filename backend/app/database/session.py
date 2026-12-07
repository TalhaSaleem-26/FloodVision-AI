from collections.abc import Iterator
from typing import Annotated

from anyio import to_thread
from fastapi import Depends, Request
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import ApplicationError
from app.database.config import PersistenceSettings

SCHEMA_HEAD = "0009_copilot"


class DatabaseUnavailable(ApplicationError):
    status = 503
    code = "database_unavailable"
    public_message = "Database service is unavailable."


class Database:
    def __init__(self, settings: PersistenceSettings):
        self.engine = create_engine(
            settings.database_url.get_secret_value(),
            pool_pre_ping=True, pool_size=settings.database_pool_size, max_overflow=0,
            pool_timeout=settings.database_pool_timeout, hide_parameters=True,
            connect_args={
                "connect_timeout": 2, "options": "-c statement_timeout=2000 -c timezone=UTC",
                **settings.connection_tls(),
            },
        )
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def connectivity(self) -> bool:
        with self.engine.connect() as connection:
            return connection.scalar(text("SELECT 1")) == 1

    def schema_compatible(self) -> bool:
        with self.engine.connect() as connection:
            return self._revisions(connection) == [SCHEMA_HEAD]

    @staticmethod
    def _revisions(connection: Connection) -> list[str]:
        return list(connection.scalars(text("SELECT version_num FROM alembic_version")))


def get_database(request: Request) -> Database:
    database = request.app.state.database
    if database is None:
        raise DatabaseUnavailable()
    return database


def get_session(database: Annotated[Database, Depends(get_database)]) -> Iterator[Session]:
    # Closing the request session rolls back an active transaction on any failure.
    with database.sessions() as session:
        yield session


DBSession = Annotated[Session, Depends(get_session)]


async def postgres_connectivity(request: Request) -> bool:
    return await to_thread.run_sync(get_database(request).connectivity, abandon_on_cancel=True)


async def postgres_schema(request: Request) -> bool:
    return await to_thread.run_sync(get_database(request).schema_compatible, abandon_on_cancel=True)
