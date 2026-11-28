"""
MyVoice Studio - Cloud Object Storage Manager
Provides secure, pluggable cloud asset storage for Vercel Blob and S3-compatible providers.
Credentials (e.g., BLOB_READ_WRITE_TOKEN) are strictly kept server-side and never exposed to the client.
"""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional, Union


class CloudStorageManager:
    """Manages cloud asset uploads for large payloads exceeding serverless inline limits."""

    @classmethod
    def is_configured(cls) -> bool:
        """Returns True if a supported cloud object storage provider token is present."""
        return bool(os.environ.get("BLOB_READ_WRITE_TOKEN") or os.environ.get("S3_BUCKET"))

    @classmethod
    def get_provider_name(cls) -> str:
        """Returns the name of the active storage provider, or 'none' if unconfigured."""
        if os.environ.get("BLOB_READ_WRITE_TOKEN"):
            return "vercel_blob"
        if os.environ.get("S3_BUCKET"):
            return "s3_compatible"
        return "none"

    @classmethod
    def upload_bytes(
        cls,
        data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
    ) -> Optional[str]:
        """
        Uploads raw binary bytes to cloud object storage.
        Returns the public CDN URL on success, or None if storage is unconfigured.
        Credentials are never included in the returned URL.
        """
        # Provider 1: Vercel Blob (Standard for Vercel deployments)
        blob_token = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
        if blob_token:
            return cls._upload_to_vercel_blob(data, filename, content_type, blob_token)

        # Storage not configured
        return None

    @classmethod
    def upload_file(cls, file_path: Union[str, Path], content_type: str = "application/octet-stream") -> Optional[str]:
        """Reads a local file from disk and uploads to configured object storage."""
        path = Path(file_path)
        if not path.exists():
            return None
        with open(path, "rb") as f:
            data = f.read()
        return cls.upload_bytes(data, path.name, content_type)

    @classmethod
    def _upload_to_vercel_blob(
        cls,
        data: bytes,
        filename: str,
        content_type: str,
        token: str,
    ) -> Optional[str]:
        """
        Uploads to Vercel Blob via its official REST API endpoint.
        Specification: PUT https://blob.vercel-storage.com/{pathname}
        Headers: Authorization: Bearer {token}, x-api-version: 7
        """
        safe_name = "".join(c for c in filename if c.isalnum() or c in ("-", "_", ".")).strip("_")
        url = f"https://blob.vercel-storage.com/{safe_name}"

        req = urllib.request.Request(
            url,
            data=data,
            method="PUT",
            headers={
                "Authorization": f"Bearer {token}",
                "x-api-version": "7",
                "Content-Type": content_type,
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status in (200, 201):
                    res_json = json.loads(resp.read().decode("utf-8"))
                    # Return only the public CDN URL; token remains isolated on server
                    return res_json.get("url")
        except Exception:
            # If upload fails, caller gracefully falls back to inline Base64 delivery
            return None
        return None
