# Backend integration guide

## Existing synchronous ML interface

Keep an authorized, verified bundle available to each inference worker. Construct `FloodInferencePipeline` once per worker after device assignment. Initialization loads the model and builds the tiled engine. Call `get_model_info()` for model readiness and version information. The loader protects its own initialization with a lock. The pipeline exposes a synchronous filesystem-based API. [Model loader](../ml/src/floodvision/inference/model_loader.py) · [Pipeline](../ml/src/floodvision/inference/pipeline.py)

```python
from pathlib import Path

from floodvision.inference.pipeline import FloodInferencePipeline
from floodvision.inference.pipeline_config import PipelineConfig

config = PipelineConfig(
    device="cpu",
    storage="auto",
    memory_budget_mib=128,
    work_dir=Path("outputs/scratch"),
)
pipeline = FloodInferencePipeline("artifacts/production", config=config)
result = pipeline.predict(
    input_path=Path("scene.tif"),
    output_dir=Path("outputs/job-example"),
    export_rasters=True,
    export_vectors=False,
    calculate_area=True,
)
payload = result.to_dict()
mask_path = result.get_artifact_path("water_mask")
```

Use a fresh local output directory and a validated VV/VH GeoTIFF. Choose vector export only when the job meets its geospatial and raster size constraints. Configuration is immutable after construction and controls storage, overlap, limits, and geometry behavior. Establish service budgets for upload bytes, raster dimensions, tile count, region count, scratch disk and total process memory. Automatic storage selection covers only accumulation buffers. [Configuration](../ml/src/floodvision/inference/pipeline_config.py) · [Storage and input contract](inference.md)

Use `to_dict()` for API serialization or `to_json()` for strict JSON text. Handle nullable statistics and inspect the warnings and selected geometry variant. Use registered names with `get_artifact_path()`, which checks path containment. Publish artifact metadata and controlled download references instead of sending local paths to clients. The returned artifact index includes the manifest and report. The on-disk manifest inventories the other published files and is not self-hashed. [Result serializer](../ml/src/floodvision/inference/pipeline_result.py) · [Artifact contract](geospatial.md#analysis-artifacts)

Map input validation and configuration failures to a client-facing rejection after sanitizing the message. Treat bundle integrity, model compatibility and unavailable worker devices as readiness or infrastructure failures. Prediction and geospatial exceptions can indicate invalid job data or execution failures, so inspect their context before deciding whether to retry. Preserve detailed errors in access-controlled service logs. The ML manager stages files and publishes a local directory only after verification. It offers no distributed transaction. [Exception classes](../ml/src/floodvision/inference/exceptions.py) · [Artifact manager](../ml/src/floodvision/inference/artifact_manager.py)

## Proposed application architecture

1. **FastAPI** validates job metadata and ownership, accepts or registers a staged upload, persists a job record, and returns a job ID with HTTP 202. Status and artifact endpoints check authorization. The API process does not run synchronous prediction on its event loop.
2. **Celery and Redis** queue job IDs. A worker obtains the object into an isolated job directory, checks input and scratch budgets, then runs the ML pipeline. Limit concurrent jobs per device. Treat each worker process as a separate model owner unless a shared execution design has been load-tested.
3. **PostgreSQL/PostGIS** stores job states, model version, input digest and output metadata. Use PostGIS for spatial queries when indexed geometry is needed. Store large raster and vector files in object storage.
4. **Object storage** receives completed files under job-scoped keys. Verify sizes and digests, then mark the job successful in the database only after all required files are available. Keep partial uploads out of successful result listings and reconcile failed attempts separately.
5. **Retries and concurrency** use a durable idempotency key and an attempt-specific local output directory. Retry transient infrastructure errors, classify deterministic validation failures as terminal, and enforce bounded worker time, queue depth and disk use. A cancellation request should remain pending until the worker has stopped and staging has been reconciled. Use polling or status notifications for the frontend.

This section describes proposed integration. The repository evidence covers the local ML interface and does not establish service throughput, multi-tenant isolation, distributed cancellation or operational alerting.

## Detailed workflow

### Proposed asynchronous backend

```mermaid
flowchart TD
    A["Proposed FastAPI job endpoint"] --> B["Proposed Redis and Celery queue"]
    A --> C["Proposed PostgreSQL and PostGIS job store"]
    B --> D["Proposed bounded worker"]
    D --> E["Implemented synchronous FloodInferencePipeline"]
    E --> F["Implemented local transactional artifact output"]
    F --> G["Proposed object storage"]
    G --> C
```

*Figure A11. Proposed service boundaries around the existing synchronous ML component. The queue, database and object storage integration are unimplemented.* [Source](../ml/src/floodvision/inference/pipeline.py)
