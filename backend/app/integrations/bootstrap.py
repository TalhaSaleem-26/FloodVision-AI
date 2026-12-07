"""Explicit local bucket initialization. Run only against the selected local gateway."""

from app.core.orchestration import OrchestrationSettings
from app.integrations.storage import InvalidObject, S3Storage, StorageUnavailable


def main():
    settings = OrchestrationSettings()
    if not settings.s3_bucket or not settings.s3_endpoint:
        raise SystemExit("Specify an explicit S3 endpoint and bucket for bootstrap.")
    storage = S3Storage(settings)
    try:
        try:
            storage.check()
        except InvalidObject:
            with storage.provider_call():
                storage.client.create_bucket(Bucket=storage.bucket)
        storage.check()
    except StorageUnavailable:
        raise SystemExit("Private bucket initialization failed.") from None
    finally:
        storage.close()


if __name__ == "__main__":
    main()
