"""Export the identity and workspace subset from the local FastAPI factory."""
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "backend"))
from app.main import create_app

schema = create_app().openapi()
schema["paths"] = {
    path: operations for path, operations in schema["paths"].items()
    if (path.startswith(("/api/v1/auth/", "/api/v1/workspaces"))
        and "/analyses" not in path)
    or path.startswith(("/api/v1/analyses", "/api/v1/uploads/")) or path == "/api/v1/samples"
}
print(json.dumps(schema))
