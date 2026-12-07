from app.core.orchestration import OrchestrationSettings
from app.workers.broker import TASK_NAMES, create_celery
from app.workers.runner import resources
from app.workers.verification import verify_upload

settings = OrchestrationSettings()
app = create_celery(settings)


@app.task(name=TASK_NAMES["upload.verify"])
def consume_upload_verification(*, version, event_id, aggregate_id):
    with resources(settings) as (sessions, storage):
        return verify_upload(
            sessions, settings, storage, version=version, event_id=event_id, aggregate_id=aggregate_id,
        )
