"""对象存储（MinIO / S3 兼容）访问封装。"""
from __future__ import annotations

import logging
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

_client = None


def get_s3_client():
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config

        _client = boto3.client(
            "s3",
            endpoint_url=settings.MINIO_ENDPOINT,
            aws_access_key_id=settings.MINIO_ACCESS_KEY,
            aws_secret_access_key=settings.MINIO_SECRET_KEY,
            region_name=settings.MINIO_REGION,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
    return _client


def ensure_bucket() -> str:
    bucket = settings.MINIO_BUCKET
    client = get_s3_client()
    try:
        client.head_bucket(Bucket=bucket)
    except Exception:
        try:
            client.create_bucket(Bucket=bucket)
        except Exception:
            logger.warning("MinIO bucket 创建失败，将回退本地存储")
            raise
    return bucket


def upload_file(local_path: Path, key: str, content_type: str = "application/zip") -> int:
    bucket = ensure_bucket()
    client = get_s3_client()
    client.upload_file(
        str(local_path),
        bucket,
        key,
        ExtraArgs={"ContentType": content_type},
    )
    return local_path.stat().st_size


def presigned_url(key: str, expires: int = 3600) -> str:
    bucket = settings.MINIO_BUCKET
    return get_s3_client().generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expires,
    )


def download_to(key: str, destination: Path) -> None:
    bucket = settings.MINIO_BUCKET
    destination.parent.mkdir(parents=True, exist_ok=True)
    get_s3_client().download_file(bucket, key, str(destination))


def delete_object(key: str) -> None:
    """删除对象存储中的报告文件；不存在时忽略。"""
    bucket = settings.MINIO_BUCKET
    get_s3_client().delete_object(Bucket=bucket, Key=key)
