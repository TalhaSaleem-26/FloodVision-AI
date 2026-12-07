from contextlib import contextmanager
from hashlib import sha256
from hmac import compare_digest
from io import BytesIO
from tempfile import TemporaryFile
from time import monotonic

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.errors import ApplicationError
from app.core.orchestration import OrchestrationSettings


class StorageUnavailable(ApplicationError):
    status = 503
    code = "storage_unavailable"
    public_message = "Object storage is unavailable."


class InvalidObject(Exception):
    def __init__(self, code: str):
        self.code = code


class S3Storage:
    def __init__(self, settings: OrchestrationSettings):
        self.settings = settings
        self.bucket = settings.s3_bucket
        credentials = {}
        if settings.s3_access_key:
            credentials = {
                "aws_access_key_id": settings.s3_access_key.get_secret_value(),
                "aws_secret_access_key": settings.s3_secret_key.get_secret_value(),
            }
        session = boto3.Session(region_name=settings.s3_region, **credentials)
        config = Config(
            signature_version="s3v4", connect_timeout=settings.io_timeout,
            read_timeout=settings.io_timeout,
            retries={"mode": "standard", "total_max_attempts": settings.storage_retries},
            s3={"addressing_style": settings.s3_addressing},
            request_checksum_calculation="when_required", response_checksum_validation="when_required",
        )
        self.client = session.client("s3", endpoint_url=settings.s3_endpoint, config=config)
        self.browser = (
            session.client("s3", endpoint_url=settings.s3_browser_endpoint, config=config)
            if settings.s3_browser_endpoint else self.client
        )

    def close(self):
        self.client.close()
        if self.browser is not self.client:
            self.browser.close()

    @contextmanager
    def provider_call(self):
        try:
            yield
        except ClientError as exc:
            status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if status == 404:
                raise InvalidObject("object_missing") from None
            raise StorageUnavailable() from None
        except (BotoCoreError, OSError):
            raise StorageUnavailable() from None

    def check(self):
        with self.provider_call():
            self.client.head_bucket(Bucket=self.bucket)
        return True

    def upload_target(self, key: str, content_type: str, size: int):
        with self.provider_call():
            return self.browser.generate_presigned_url(
                "put_object", Params={
                    "Bucket": self.bucket, "Key": key, "ContentType": content_type,
                    "ContentLength": size,
                }, ExpiresIn=self.settings.presign_seconds,
            )

    def download_url(self, key: str):
        with self.provider_call():
            return self.browser.generate_presigned_url(
                "get_object", Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=self.settings.presign_seconds,
            )

    def stage_sample(self, staging_key, contents):
        with self.provider_call():
            self.client.put_object(Bucket=self.bucket, Key=staging_key, Body=contents,
                                   ContentLength=len(contents), ContentType="image/tiff")

    def inspect(self, key: str):
        with self.provider_call():
            return self.client.head_object(Bucket=self.bucket, Key=key)

    @contextmanager
    def stream(self, key: str):
        with self.provider_call():
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            body = response["Body"]
            try:
                yield response["ContentLength"], body
            finally:
                body.close()

    def _read_verified(self, key, size, digest, deadline, target=None, max_bytes=None):
        if size > (self.settings.upload_bytes if max_bytes is None else max_bytes):
            raise InvalidObject("size_mismatch")
        actual = 0
        calculator = sha256()
        with self.stream(key) as (reported, body):
            if reported != size:
                raise InvalidObject("size_mismatch")
            while True:
                if monotonic() >= deadline:
                    raise StorageUnavailable()
                chunk = body.read(min(1024 * 1024, size - actual + 1))
                if not chunk:
                    break
                actual += len(chunk)
                if actual > size:
                    raise InvalidObject("size_mismatch")
                calculator.update(chunk)
                if target is not None:
                    target.write(chunk)
        if actual != size:
            raise InvalidObject("size_mismatch")
        if not compare_digest(calculator.hexdigest(), digest):
            raise InvalidObject("digest_mismatch")

    def seal(self, staging, sealed, size, digest):
        deadline = monotonic() + self.settings.verification_seconds
        # Retry after a committed S3 PUT can continue even if staging has since changed.
        try:
            self._read_verified(sealed, size, digest, deadline)
            return
        except InvalidObject as exc:
            if exc.code != "object_missing":
                raise
        with TemporaryFile() as contents:
            self._read_verified(staging, size, digest, deadline, contents)
            contents.seek(0)
            with self.provider_call():
                try:
                    self.client.put_object(
                        Bucket=self.bucket, Key=sealed, Body=contents, ContentLength=size,
                        ContentType="image/tiff", IfNoneMatch="*",
                    )
                except ClientError as exc:
                    if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") not in {409, 412}:
                        raise
            self._read_verified(sealed, size, digest, deadline)

    def delete(self, key: str):
        with self.provider_call():
            self.client.delete_object(Bucket=self.bucket, Key=key)

    def download_verified(self, key, destination, size, digest, deadline, max_bytes):
        with destination.open("xb") as output:
            self._read_verified(key, size, digest, deadline, output, max_bytes)

    def publish_verified(self, key, artifact, deadline, max_bytes):
        with artifact.path.open("rb") as body, self.provider_call():
            self.client.put_object(
                Bucket=self.bucket, Key=key, Body=body, ContentLength=artifact.size_bytes,
                ContentType=artifact.media_type, IfNoneMatch="*",
            )
        self._read_verified(key, artifact.size_bytes, artifact.sha256, deadline, max_bytes=max_bytes)

    def publish_document(self, key, body, digest, deadline, max_bytes):
        if not 0 < len(body) <= max_bytes:
            raise InvalidObject("size_mismatch")
        with self.provider_call():
            try:
                self.client.put_object(Bucket=self.bucket, Key=key, Body=body, ContentLength=len(body),
                                       ContentType="application/pdf", IfNoneMatch="*")
            except ClientError as exc:
                if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") not in {409, 412}:
                    raise
        self._read_verified(key, len(body), digest, deadline, max_bytes=max_bytes)

    def read_document(self, key, size, digest, deadline, max_bytes):
        output = BytesIO()
        self._read_verified(key, size, digest, deadline, target=output, max_bytes=max_bytes)
        return output.getvalue()
