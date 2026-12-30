from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Optional

from app.core.config import get_settings


class PrivateObjectStorage:
    """Private object storage supporting real AWS S3 (via boto3) and local filesystem dev mode.

    Security guarantees:
    - Keys are organized strictly as `{organization_id}/{category}/{uuid}.{ext}` or
      `{organization_id}/{project_id}/{category}/{uuid}.{ext}`.
    - Path traversal segments (`..`) are rejected strictly.
    - S3 objects are uploaded privately with server-side encryption (AES256).
    - Cross-organization access helpers enforce key-prefix ownership.
    """

    def __init__(self):
        settings = get_settings()
        self.backend = settings.STORAGE_BACKEND.lower()
        self.root = Path(settings.LOCAL_STORAGE_PATH).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._s3_client = None

    def _is_s3_active(self) -> bool:
        s = get_settings()
        return s.STORAGE_BACKEND.lower() == "s3" and s.s3_configured

    def _get_s3_client(self):
        if self._s3_client is None:
            import boto3
            from botocore.config import Config

            s = get_settings()
            kwargs = {
                "region_name": s.AWS_REGION or "us-east-1",
                "aws_access_key_id": s.effective_s3_access_key,
                "aws_secret_access_key": s.effective_s3_secret_key,
                "config": Config(
                    signature_version="s3v4",
                    connect_timeout=5,
                    read_timeout=15,
                    retries={"max_attempts": 2, "mode": "standard"},
                ),
            }
            if s.S3_ENDPOINT_URL:
                kwargs["endpoint_url"] = s.S3_ENDPOINT_URL
            self._s3_client = boto3.client("s3", **kwargs)
        return self._s3_client

    def _validate_key(self, key: str) -> str:
        clean = key.lstrip("/\\").replace("\\", "/")
        if not clean or ".." in clean.split("/"):
            raise ValueError("Invalid storage key path traversal attempt.")
        return clean

    def _safe_path(self, key: str) -> Path:
        clean = self._validate_key(key)
        candidate = (self.root / clean).resolve()
        if not str(candidate).startswith(str(self.root)):
            raise ValueError("Invalid storage key path traversal attempt.")
        return candidate

    def verify_key_belongs_to_org(self, key: str, organization_id: str) -> bool:
        clean = self._validate_key(key)
        return clean.startswith(f"{organization_id}/")

    def build_key(
        self,
        organization_id: str,
        category: str,
        extension: str,
        project_id: Optional[str] = None,
    ) -> str:
        safe_org = "".join(ch for ch in organization_id if ch.isalnum() or ch in "-_")
        safe_cat = "".join(ch for ch in category if ch.isalnum() or ch in "-_")
        safe_ext = "".join(ch for ch in extension.lower() if ch.isalnum())[:10] or "bin"
        if project_id:
            safe_proj = "".join(ch for ch in project_id if ch.isalnum() or ch in "-_")
            return f"{safe_org}/{safe_proj}/{safe_cat}/{uuid.uuid4().hex}.{safe_ext}"
        return f"{safe_org}/{safe_cat}/{uuid.uuid4().hex}.{safe_ext}"

    def put_bytes(
        self,
        organization_id: str,
        category: str,
        extension: str,
        data: bytes,
        project_id: Optional[str] = None,
        content_type: str = "application/octet-stream",
    ) -> str:
        key = self.build_key(organization_id, category, extension, project_id=project_id)
        if self._is_s3_active():
            s = get_settings()
            client = self._get_s3_client()
            client.put_object(
                Bucket=s.effective_s3_bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                ServerSideEncryption="AES256",
            )
            return key

        path = self._safe_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def get_bytes(self, key: str) -> bytes:
        clean = self._validate_key(key)
        if self._is_s3_active():
            s = get_settings()
            client = self._get_s3_client()
            obj = client.get_object(Bucket=s.effective_s3_bucket, Key=clean)
            return obj["Body"].read()

        path = self._safe_path(clean)
        if not path.exists():
            raise FileNotFoundError(f"Storage object not found: {clean}")
        return path.read_bytes()

    def generate_presigned_download_url(
        self,
        key: str,
        organization_id: str,
        download_filename: Optional[str] = None,
        expires_seconds: Optional[int] = None,
    ) -> Optional[str]:
        """Generate a temporary private S3 presigned GET URL after enforcing tenant ownership."""
        if not self.verify_key_belongs_to_org(key, organization_id):
            raise PermissionError("Cross-organization storage access denied.")
        if not self._is_s3_active():
            return None
        s = get_settings()
        client = self._get_s3_client()
        params = {"Bucket": s.effective_s3_bucket, "Key": self._validate_key(key)}
        if download_filename:
            safe_fn = "".join(ch for ch in download_filename if ch.isalnum() or ch in "._- ")[:120] or "download"
            params["ResponseContentDisposition"] = f'attachment; filename="{safe_fn}"'
        return client.generate_presigned_url(
            ClientMethod="get_object",
            Params=params,
            ExpiresIn=int(expires_seconds or s.AWS_S3_PRESIGN_EXPIRE_SECONDS),
        )

    def exists(self, key: str) -> bool:
        try:
            clean = self._validate_key(key)
            if self._is_s3_active():
                s = get_settings()
                self._get_s3_client().head_object(Bucket=s.effective_s3_bucket, Key=clean)
                return True
            return self._safe_path(clean).exists()
        except Exception:
            return False

    def delete(self, key: str, organization_id: Optional[str] = None) -> bool:
        try:
            clean = self._validate_key(key)
            if organization_id and not self.verify_key_belongs_to_org(clean, organization_id):
                raise PermissionError("Cross-organization storage delete denied.")
            if self._is_s3_active():
                s = get_settings()
                self._get_s3_client().delete_object(Bucket=s.effective_s3_bucket, Key=clean)
                return True
            path = self._safe_path(clean)
            if path.exists():
                os.remove(path)
                return True
            return False
        except PermissionError:
            raise
        except Exception:
            return False

    def check_s3_health(self) -> dict:
        s = get_settings()
        if not s.s3_configured:
            return {
                "service": "s3",
                "label": "AWS S3 Private Bucket",
                "status": "Disconnected",
                "configured": False,
                "latency_ms": None,
                "message": "AWS_S3_BUCKET / AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY not configured (using local private storage).",
            }
        import time
        t0 = time.monotonic()
        try:
            client = self._get_s3_client()
            client.head_bucket(Bucket=s.effective_s3_bucket)
            return {
                "service": "s3",
                "label": f"AWS S3 ({s.effective_s3_bucket})",
                "status": "Connected",
                "configured": True,
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                "message": f"Private bucket reachable in region {s.AWS_REGION}.",
            }
        except Exception as exc:
            return {
                "service": "s3",
                "label": f"AWS S3 ({s.effective_s3_bucket})",
                "status": "Failed",
                "configured": True,
                "latency_ms": round((time.monotonic() - t0) * 1000, 1),
                "message": f"S3 head_bucket failed: {exc.__class__.__name__}",
            }


storage = PrivateObjectStorage()
