from alembic import context
from sqlalchemy import create_engine, pool

from app.database.base import Base
from app.database.config import PersistenceSettings
from app.models import copilot, identity, inference, intelligence, orchestration, raster, reports  # Import mapped tables before configuring metadata.


def include_object(obj, name, type_, reflected, compare_to):
    # Owned by PostGIS and present even before the application's first migration.
    return not (type_ == "table" and reflected and name == "spatial_ref_sys")


def migration_url():
    settings = PersistenceSettings()
    url = settings.migration_url or settings.database_url
    if url is None:
        raise RuntimeError("Configure an explicit migration database URL.")
    return url.get_secret_value()


if context.is_offline_mode():
    context.configure(url=migration_url(), target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(
        migration_url(), poolclass=pool.NullPool, hide_parameters=True,
        connect_args={
            "connect_timeout": 3, "options": "-c search_path=public",
            **PersistenceSettings().connection_tls(),
        },
    )
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=Base.metadata, include_object=include_object,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
