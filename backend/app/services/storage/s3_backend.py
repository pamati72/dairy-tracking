"""S3 storage backend.

Single bucket, per the agreed setting. Object keys are namespaced under
`documents/` so the bucket can be shared with other future uses (the IAM
policy in Terraform also scopes write access to that prefix).

Boto3 client is created lazily so module import doesn't require AWS creds.
"""
from __future__ import annotations

import logging
import os

from app.core.config import settings
from app.services.storage import StorageBackend

logger = logging.getLogger(__name__)


class S3StorageBackend(StorageBackend):
    name = "s3"

    def __init__(self) -> None:
        self._client = None
        self.bucket = settings.DOCUMENT_S3_BUCKET
        if not self.bucket:
            raise RuntimeError(
                "DOCUMENT_S3_BUCKET must be set when DOCUMENT_STORAGE_BACKEND=s3"
            )

    def _get_client(self):
        if self._client is None:
            try:
                import boto3  # type: ignore
            except ImportError as e:
                raise RuntimeError(
                    "boto3 is required for the S3 storage backend"
                ) from e
            region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
            self._client = (
                boto3.client("s3", region_name=region) if region
                else boto3.client("s3")
            )
        return self._client

    def put(self, key: str, content: bytes, content_type: str) -> str:
        client = self._get_client()
        client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=content,
            ContentType=content_type or "application/octet-stream",
            ServerSideEncryption="AES256",
        )
        return key

    def get(self, key: str) -> bytes:
        client = self._get_client()
        resp = client.get_object(Bucket=self.bucket, Key=key)
        return resp["Body"].read()

    def exists(self, key: str) -> bool:
        client = self._get_client()
        try:
            client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:  # botocore.ClientError 404
            return False

    def presigned_url(self, key: str, expires_in: int = 3600) -> str | None:
        client = self._get_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires_in,
        )
