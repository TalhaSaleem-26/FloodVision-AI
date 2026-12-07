"""Validate the pipeline's actual artifact set and generate private object keys."""

import json
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path

FILES = {
    "water_mask": ("water_mask.tif", "image/tiff"),
    "water_probability": ("water_probability.tif", "image/tiff"),
    "water_regions_original": ("water_regions_original.geojson", "application/geo+json"),
    "water_regions_simplified": ("water_regions_simplified.geojson", "application/geo+json"),
    "analysis_report": ("analysis_report.json", "application/json"),
    "manifest": ("manifest.json", "application/json"),
}


class ArtifactInvalid(Exception):
    pass


@dataclass(frozen=True)
class VerifiedArtifact:
    kind: str
    path: Path
    filename: str
    media_type: str
    size_bytes: int
    sha256: str

    def object_key(self, claim):
        return object_prefix(claim.workspace_id, claim.analysis_id, claim.id) + self.filename


def object_prefix(workspace_id, analysis_id, attempt_id):
    return f"workspaces/{workspace_id}/analyses/{analysis_id}/attempts/{attempt_id}/"


def verify_artifacts(result, output, options, max_bytes):
    root = output.resolve()
    required = {"manifest", "analysis_report"}
    if options["export_rasters"]:
        required.update(("water_mask", "water_probability"))
    if options["export_vectors"]:
        required.add("water_regions_original")
        if result.geometry_fidelity and result.geometry_fidelity.get("selected_variant") == "processed":
            required.add("water_regions_simplified")
    if set(result.artifacts) != required:
        raise ArtifactInvalid()
    expected_filenames = {FILES[kind][0] for kind in required}
    if set(path.name for path in root.iterdir()) != expected_filenames:
        raise ArtifactInvalid()
    verified = []
    total = 0
    for kind, item in result.artifacts.items():
        name, media_type = FILES[kind]
        expected = root / name
        if (
            item.filename != name or item.relative_path != name or expected.is_symlink()
            or not expected.is_file() or result.get_artifact_path(kind) != expected
        ):
            raise ArtifactInvalid()
        size = expected.stat().st_size
        total += size
        if size <= 0 or size != item.size_bytes or total > max_bytes:
            raise ArtifactInvalid()
        with expected.open("rb") as source:
            digest = file_digest(source, "sha256").hexdigest()
        if digest != item.sha256:
            raise ArtifactInvalid()
        verified.append(VerifiedArtifact(kind, expected, name, media_type, size, digest))
    manifest_file = root / "manifest.json"
    if manifest_file.stat().st_size > 64 * 1024:
        raise ArtifactInvalid()
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (ValueError, UnicodeError):
        raise ArtifactInvalid() from None
    expected = {kind: item.to_dict() for kind, item in result.artifacts.items() if kind != "manifest"}
    if manifest != {
        "manifest_version": "1.0.0", "analysis_id": result.analysis_id,
        "hash_algorithm": "SHA-256", "files": expected,
    }:
        raise ArtifactInvalid()
    return verified
