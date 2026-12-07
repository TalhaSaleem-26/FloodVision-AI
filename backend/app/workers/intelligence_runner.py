import argparse
from time import sleep

from app.database.config import PersistenceSettings
from app.database.session import Database
from app.integrations.intelligence import IntelligenceSettings
from app.services.intelligence import tick


def main():
    parser = argparse.ArgumentParser(description="Run the bounded watch-zone scheduler")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    settings = IntelligenceSettings()
    if not settings.scheduler_enabled:
        return
    database = Database(PersistenceSettings())
    try:
        if not database.schema_compatible():
            raise SystemExit("Apply the current workspace schema before starting watch monitoring.")
        while True:
            tick(database.sessions, settings)
            if args.once:
                return
            sleep(15)
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
