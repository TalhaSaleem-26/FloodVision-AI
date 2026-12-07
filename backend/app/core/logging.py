import json
import logging
from datetime import UTC, datetime

from app.core.config import Settings


class RequestFormatter(logging.Formatter):
    def __init__(self, structured: bool) -> None:
        super().__init__()
        self.structured = structured

    def format(self, record: logging.LogRecord) -> str:
        fields = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "service": record.service,
            "request_id": record.request_id,
            "method": record.method,
            "route": record.route,
            "status": record.status,
            "duration_ms": record.duration_ms,
        }
        if self.structured:
            return json.dumps(fields)
        return (
            "{timestamp} {level} {service} [{request_id}] "
            "{method} {route} {status} {duration_ms:.2f}ms"
        ).format(**fields)


def configure_request_logging(logger: logging.Logger, settings: Settings) -> logging.Handler:
    handler = logging.StreamHandler()
    handler.setFormatter(RequestFormatter(structured=settings.environment == "production"))
    logger.setLevel("DEBUG" if settings.debug else settings.log_level)
    logger.addHandler(handler)
    return handler
