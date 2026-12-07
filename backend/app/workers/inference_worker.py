import json
import logging
from pathlib import Path
from socket import gethostname
from time import perf_counter

from app.core.inference import InferenceSettings
from app.core.orchestration import OrchestrationSettings
from app.workers.broker import TASK_NAMES, create_celery, queue_name
from app.workers.runner import resources


def main():
    started = perf_counter()
    cfg, limits = OrchestrationSettings(), InferenceSettings()
    logging.basicConfig(level=logging.INFO)
    if limits.task_seconds + limits.lease_seconds >= cfg.redis_visibility_seconds:
        raise SystemExit("Inference deadline and lease must fit inside the Redis visibility timeout.")
    try:
        from app.workers.inference_pipeline import InferencePipeline
        from app.workers.inference_task import execute

        pipeline = InferencePipeline(limits, cfg.model_version)
    except Exception:
        logging.error("inference_worker_bundle_initialization_failed")
        raise SystemExit(1) from None

    with resources(cfg) as (sessions, storage):
        app = create_celery(cfg)
        app.conf.update(worker_concurrency=1, task_time_limit=None, worker_enable_remote_control=False)
        worker_id = gethostname()[:100]

        @app.task(name=TASK_NAMES["analysis.run"])
        def infer(*, version, event_id, aggregate_id):
            return execute(
                sessions, cfg, limits, storage, pipeline, worker_id,
                version=version, event_id=event_id, aggregate_id=aggregate_id,
            )

        from celery.signals import worker_ready

        def mark_ready(**kwargs):
            ready.write_text(json.dumps({
                **pipeline.info, "startup_ms": round((perf_counter() - started) * 1000, 2),
            }), encoding="utf-8")

        ready = Path(limits.work_dir) / "worker-ready.json"
        ready.unlink(missing_ok=True)
        worker_ready.connect(mark_ready, weak=False)
        try:
            app.worker_main([
                "worker", "--pool=solo", "--concurrency=1", "--loglevel=INFO",
                "-Q", queue_name(cfg, "analysis.run"),
            ])
        finally:
            worker_ready.disconnect(mark_ready)
            ready.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
