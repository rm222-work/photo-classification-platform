import json
import uuid
from io import BytesIO

import structlog
from minio import Minio
from minio.error import S3Error

from .config import get_settings

logger = structlog.get_logger(__name__)

_CONTENT_TYPE_TO_EXT: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


def get_minio_client() -> Minio:
    settings = get_settings()
    return Minio(
        settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=settings.minio_secure,
    )


def _ensure_bucket_exists(client: Minio, bucket: str) -> None:
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        # Allow anonymous GET so the UI can load photos directly.
        # In production replace MinIO with S3 and use bucket ACLs or presigned URLs.
        policy = json.dumps({
            "Version": "2012-10-17",
            "Statement": [{
                "Effect": "Allow",
                "Principal": {"AWS": ["*"]},
                "Action": ["s3:GetObject"],
                "Resource": [f"arn:aws:s3:::{bucket}/*"],
            }],
        })
        client.set_bucket_policy(bucket, policy)
        logger.info("minio_bucket_created", bucket=bucket)


def get_photo_url(object_key: str, bucket: str) -> str:
    """
    Return the public URL for a stored photo.
    Constructed from MINIO_PUBLIC_ENDPOINT so the host is reachable by browsers,
    not the internal Docker service name.
    """
    settings = get_settings()
    base = settings.minio_public_endpoint.rstrip("/")
    return f"{base}/{bucket}/{object_key}"


def upload_photo_sync(file_bytes: bytes, content_type: str, bucket: str) -> str:
    """
    Upload photo bytes to MinIO and return the object key.
    Synchronous — call via asyncio.to_thread() from async handlers.
    Returns the object key only, never a raw path or URL.
    """
    client = get_minio_client()
    _ensure_bucket_exists(client, bucket)

    ext = _CONTENT_TYPE_TO_EXT.get(content_type, "jpg")
    object_key = f"photos/{uuid.uuid4()}.{ext}"

    client.put_object(
        bucket_name=bucket,
        object_name=object_key,
        data=BytesIO(file_bytes),
        length=len(file_bytes),
        content_type=content_type,
    )

    logger.info("photo_uploaded", object_key=object_key, bucket=bucket)
    return object_key


def delete_photo_sync(object_key: str, bucket: str) -> None:
    """Remove a photo from MinIO. Used for cleanup on submission failure."""
    try:
        client = get_minio_client()
        client.remove_object(bucket, object_key)
        logger.info("photo_deleted", object_key=object_key)
    except S3Error as exc:
        logger.warning("photo_delete_failed", object_key=object_key, error=str(exc))
