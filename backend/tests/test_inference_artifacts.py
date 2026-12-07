import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.inference import InferenceSettings
from app.workers.artifacts import ArtifactInvalid, verify_artifacts

OPTIONS = {"export_rasters": False, "export_vectors": False, "calculate_area": False}


@dataclass
class Metadata:
    filename: str
    relative_path: str
    media_type: str
    size_bytes: int
    sha256: str

    def to_dict(self):
        return asdict(self)


@pytest.fixture
def emitted(tmp_path):
    def create(name, body):
        (tmp_path / name).write_bytes(body)
        return Metadata(name, name, "application/json", len(body), sha256(body).hexdigest())

    report = create("analysis_report.json", b"{}")
    manifest = create("manifest.json", json.dumps({
        "analysis_id": "synthetic", "manifest_version": "1.0.0", "hash_algorithm": "SHA-256",
        "files": {"analysis_report": report.to_dict()},
    }).encode())
    return SimpleNamespace(
        artifacts={"analysis_report": report, "manifest": manifest}, analysis_id="synthetic",
        get_artifact_path=lambda kind: tmp_path / ("analysis_report.json" if kind == "analysis_report" else "manifest.json"),
    )


def test_verified_report_and_manifest(tmp_path, emitted):
    files = verify_artifacts(emitted, tmp_path, OPTIONS, 1_000_000)
    assert {item.kind for item in files} == {"analysis_report", "manifest"}


@pytest.mark.parametrize("tampering", ["path", "digest", "size", "extra", "manifest", "missing", "budget"])
def test_reject_malformed_artifact_set(tmp_path, emitted, tampering):
    report = emitted.artifacts["analysis_report"]
    budget = 1_000_000
    if tampering == "path":
        report.relative_path = "../outside.json"
    elif tampering == "digest":
        report.sha256 = "a" * 64
    elif tampering == "size":
        report.size_bytes += 1
    elif tampering == "extra":
        (tmp_path / "extra.json").touch()
    elif tampering == "manifest":
        content = b"{}"
        (tmp_path / "manifest.json").write_bytes(content)
        emitted.artifacts["manifest"].sha256 = sha256(content).hexdigest()
        emitted.artifacts["manifest"].size_bytes = len(content)
    elif tampering == "missing":
        emitted.artifacts.pop("manifest")
    else:
        budget = 1
    with pytest.raises(ArtifactInvalid):
        verify_artifacts(emitted, tmp_path, OPTIONS, budget)


@pytest.mark.parametrize("values", [
    {"device": "cuda"}, {"heartbeat_seconds": 30}, {"max_pixels": 100},
    {"scratch_bytes": 1024**2},
])
def test_reject_unsupported_worker_settings(values):
    with pytest.raises(ValidationError):
        InferenceSettings(**values)
