import argparse
import logging
from contextlib import contextmanager
from time import sleep

from sqlalchemy.exc import SQLAlchemyError

from app.core.orchestration import OrchestrationSettings
from app.core.inference import InferenceSettings
from app.database.config import PersistenceSettings
from app.database.session import Database
from app.integrations.storage import S3Storage
from app.workers.broker import Broker
from app.workers.outbox import dispatch
from app.workers.verification import cleanup_uploads, recover_uploads
from app.workers.artifact_cleanup import cleanup_attempts
from app.services.inference import reconcile
from app.services.raster import cleanup as cleanup_rasters, recover


@contextmanager
def resources(cfg):
    db = Database(PersistenceSettings())
    storage = None
    try:
        storage = S3Storage(cfg)
        yield db.sessions, storage
    finally:
        if storage is not None:
            storage.close()
        db.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="FloodVision transactional outbox")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    cfg = OrchestrationSettings()
    limits = InferenceSettings()
    broker = Broker(cfg)
    with resources(cfg) as (sessions, storage):
        while True:
            try:
                recover_uploads(sessions, cfg)
                with sessions.begin() as db:
                    recover(db, cfg.outbox_batch)
                if limits.reconciliation_enabled:
                    reconcile(sessions, cfg, limits)
                count = dispatch(sessions, cfg, broker)
                cleanup_uploads(sessions, cfg, storage)
                cleanup_rasters(sessions, storage, cfg.outbox_batch)
                if limits.reconciliation_enabled:
                    cleanup_attempts(sessions, cfg, limits, storage)
            except SQLAlchemyError:
                logging.warning("outbox_database_unavailable")
                if args.once:
                    raise SystemExit(1) from None
                sleep(1)
                continue
            if args.once:
                print(f"outbox_events_processed={count}")
                return
            sleep(1)


if __name__ == "__main__":
    main()
