"""Populate only an isolated dashboard browser-test workspace."""
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import sys
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.models.identity import Workspace
from test_analysis_summary import seed

url = make_url(os.environ["PHASE453_TEST_DATABASE_URL"])
if (url.host, url.port, url.database) != ("127.0.0.1", 56435, "floodvision_test"):
    raise SystemExit("Select the disposable Phase 45.6D database.")
workspace_id = UUID(sys.argv[1])
engine = create_engine(url)
sessions = sessionmaker(engine)
with sessions() as db:
    workspace = db.get(Workspace, workspace_id)
    if not workspace or workspace.name != "Synthetic verification workspace":
        raise SystemExit("Select a dashboard browser-test workspace.")
    owner = workspace.creator_id
now = datetime.now(UTC)
seed(sessions, workspace_id, owner, now - timedelta(days=1), now - timedelta(seconds=1), geographic_fixture=True)
engine.dispose()
