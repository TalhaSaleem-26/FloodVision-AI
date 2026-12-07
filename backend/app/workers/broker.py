from ssl import CERT_REQUIRED

from celery import Celery
from kombu import Queue

TASK_NAMES = {
    "upload.verify": "floodvision.upload.verify.v1",
    "analysis.run": "floodvision.analysis.run.v1",
    "raster.derive": "floodvision.raster.derive.v1",
}


def queue_name(settings, kind):
    suffix = {"upload.verify": "verification", "analysis.run": "inference", "raster.derive": "raster"}[kind]
    return f"{settings.queue_namespace}.{suffix}"


def create_celery(settings):
    url = settings.redis_url.get_secret_value()
    app = Celery("floodvision", broker=url, set_as_current=False)
    app.conf.update(
        task_serializer="json", accept_content=["json"], task_ignore_result=True,
        result_backend=None, task_create_missing_queues=False, task_publish_retry=False,
        task_queues=tuple(Queue(queue_name(settings, kind)) for kind in TASK_NAMES),
        task_routes={name: {"queue": queue_name(settings, kind)} for kind, name in TASK_NAMES.items()},
        broker_connection_timeout=settings.io_timeout, broker_connection_retry_on_startup=True,
        broker_connection_max_retries=settings.retry_limit,
        broker_use_ssl={"ssl_cert_reqs": CERT_REQUIRED} if url.startswith("rediss://") else None,
        broker_transport_options={
            "socket_connect_timeout": settings.io_timeout, "socket_timeout": settings.io_timeout,
            "visibility_timeout": max(settings.redis_visibility_seconds, settings.verification_seconds * 4),
            "retry_on_timeout": False,
        },
        worker_prefetch_multiplier=1, worker_concurrency=1,
        task_acks_late=True, task_reject_on_worker_lost=True,
        task_time_limit=settings.verification_seconds + 30,
    )
    return app


class Broker:
    def __init__(self, settings):
        self.settings = settings
        self.app = create_celery(settings)

    def publish(self, event):
        with self.app.connection_for_write() as connection:
            self.app.send_task(
                TASK_NAMES[event.kind], kwargs={"event_id": str(event.id), **event.payload},
                task_id=str(event.id), queue=queue_name(self.settings, event.kind),
                connection=connection, retry=False,
            )
