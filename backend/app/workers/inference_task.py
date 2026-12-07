import json
import logging
import os
import resource
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread, Timer
from time import monotonic, perf_counter
from uuid import UUID

from floodvision.inference.exceptions import GeospatialError, InputValidationError, PreprocessingError
from sqlalchemy.exc import SQLAlchemyError

from app.integrations.storage import InvalidObject, StorageUnavailable
from app.services import inference as state
from app.services.orchestration import now
from app.workers.artifacts import ArtifactInvalid, verify_artifacts
from app.workers.inference_pipeline import AreaIncompatible, ResourceLimit

log = logging.getLogger(__name__)


class OwnershipLost(Exception):
    pass


class Heartbeat:
    def __init__(self, sessions, limits, claim):
        self.done = Event()
        self.lost = Event()
        self.thread = Thread(target=self.pulse, args=(sessions, limits, claim), daemon=True)
        self.deadline = Timer(limits.task_seconds, self.interrupt)
        self.deadline.daemon = True

    def __enter__(self):
        self.thread.start()
        self.deadline.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.done.set()
        self.deadline.cancel()
        self.thread.join(timeout=3)

    def pulse(self, sessions, limits, claim):
        while not self.done.wait(limits.heartbeat_seconds):
            try:
                if state.renew(sessions, limits, claim):
                    continue
            except SQLAlchemyError:
                log.warning("inference_heartbeat_database_unavailable")
                continue
            self.lost.set()
            return

    def interrupt(self):
        # One task per solo process. Exit so the supervisor can restart it and the lease can expire.
        os._exit(124)


def execute(sessions, cfg, limits, storage, pipeline, worker_id, *, version, event_id, aggregate_id):
    if version != 1:
        return "unsupported_version"
    try:
        event_uuid, analysis_uuid = UUID(event_id), UUID(aggregate_id)
    except (TypeError, ValueError, AttributeError):
        return "invalid_payload"
    try:
        claim = state.claim_analysis(sessions, limits, event_uuid, analysis_uuid, worker_id)
    except SQLAlchemyError:
        log.warning("inference_claim_database_unavailable")
        return "queue_recovery"
    if not claim:
        return "ignored"
    timing = {}
    started = perf_counter()

    def stage(name):
        if heartbeat.lost.is_set() or not state.mark_stage(sessions, claim, name):
            raise OwnershipLost()

    try:
        with Heartbeat(sessions, limits, claim) as heartbeat:
            if claim.model_version != pipeline.info["model_version"]:
                return state.fail(sessions, cfg, limits, claim, "model_incompatible", False)
            deadline = monotonic() + limits.task_seconds
            with TemporaryDirectory(prefix="fv-analysis-", dir=limits.work_dir) as directory:
                root = Path(directory)
                source, output = root / "input.tif", root / "results"
                stage("downloading")
                point = perf_counter()
                if claim.size_bytes > limits.max_input_bytes:
                    raise ResourceLimit()
                try:
                    storage.download_verified(
                        claim.object_key, source, claim.size_bytes, claim.sha256, deadline, limits.max_input_bytes,
                    )
                except InvalidObject:
                    return state.fail(sessions, cfg, limits, claim, "input_integrity", False)
                timing["download_ms"] = round((perf_counter() - point) * 1000, 2)
                stage("validating")
                point = perf_counter()
                pipeline.validate(source, claim.options)
                timing["validation_ms"] = round((perf_counter() - point) * 1000, 2)
                stage("processing")
                point = perf_counter()
                result = pipeline.run(source, output, claim.options)
                timing["pipeline_ms"] = round((perf_counter() - point) * 1000, 2)
                stage("publishing")
                point = perf_counter()
                files = verify_artifacts(result, output, claim.options, limits.scratch_bytes - claim.size_bytes)
                for item in files:
                    stage("publishing")
                    storage.publish_verified(item.object_key(claim), item, deadline, limits.scratch_bytes)
                timing["artifact_transfer_ms"] = round((perf_counter() - point) * 1000, 2)
                timing["attempt_to_commit_ms"] = round((perf_counter() - started) * 1000, 2)
                timing["elapsed_since_admission_ms"] = round((now() - claim.created_at).total_seconds() * 1000, 2)
                summary = {
                    key: value for key, value in result.to_dict().items() if key in {
                        "task", "deployment_status", "model", "geospatial_metadata", "statistics",
                        "tiling", "area_analytics", "vectorization", "geometry_processing",
                        "geometry_fidelity", "timing", "warnings", "limitations",
                    }
                }
                summary.update(
                    scientific_validation="accepted_structure", model_provenance=pipeline.info,
                    worker_timing=timing, peak_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    input_and_output_bytes=claim.size_bytes + sum(item.size_bytes for item in files),
                    input_sha256=claim.sha256, input_size_bytes=claim.size_bytes,
                    omitted_outputs={key: "not_requested" for key, value in claim.options.items() if not value},
                )
                if heartbeat.lost.is_set() or not state.publish(sessions, claim, files, summary):
                    return "stale"
                log.info(json.dumps({
                    "operation": "inference.succeeded", "analysis_id": str(claim.analysis_id),
                    "attempt_id": str(claim.id), "request_id": claim.request_id, "timing": timing,
                }))
                return "succeeded"
    except OwnershipLost:
        return "stale"
    except (InputValidationError, PreprocessingError):
        code, retry = "invalid_raster", False
    except (ResourceLimit, MemoryError, OSError):
        code, retry = "resource_limit", False
    except AreaIncompatible:
        code, retry = "area_incompatible", False
    except GeospatialError:
        code, retry = "geospatial_error", False
    except (ArtifactInvalid, InvalidObject):
        code, retry = "artifact_integrity", False
    except StorageUnavailable:
        code, retry = "storage_unavailable", True
    except SQLAlchemyError:
        code, retry = "database_unavailable", True
    except Exception:
        code, retry = "internal_error", False
    try:
        return state.fail(sessions, cfg, limits, claim, code, retry)
    except SQLAlchemyError:
        log.warning("inference_failure_persistence_unavailable")
        return "lease_recovery"
