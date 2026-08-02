"""Upload extracted media to an Immich server."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import requests

_DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


@dataclass(frozen=True)
class ImmichConfig:
    """Connection settings for an Immich server."""

    url: str
    api_key: str

    def __post_init__(self) -> None:
        normalized = self.url.rstrip("/")
        if normalized.endswith("/api"):
            normalized = normalized[: -len("/api")]
        object.__setattr__(self, "url", normalized)


@dataclass
class UploadResult:
    """Outcome of a single asset upload attempt."""

    path: Path
    asset_id: str | None = None
    duplicate: bool = False
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def parse_date_from_filename(name: str) -> datetime | None:
    """Extract a YYYY-MM-DD date prefix from Snapchat output filenames."""
    match = _DATE_PREFIX_RE.match(Path(name).stem)
    if not match:
        return None
    try:
        dt = datetime.strptime(match.group(1), "%Y-%m-%d")
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc)


def _file_timestamps(path: Path) -> tuple[datetime, datetime]:
    """Return (created_at, modified_at) for Immich metadata."""
    stats = path.stat()
    filename_date = parse_date_from_filename(path.name)
    if filename_date is not None:
        return filename_date, filename_date
    mtime = datetime.fromtimestamp(stats.st_mtime, tz=timezone.utc)
    return mtime, mtime


def sha1_checksum(path: Path) -> str:
    """Compute SHA1 checksum for Immich duplicate detection."""
    digest = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def upload_asset(path: Path, config: ImmichConfig) -> UploadResult:
    """Upload a single file to Immich via POST /api/assets."""
    if not path.is_file():
        return UploadResult(path=path, error=f"file not found: {path}")

    created_at, modified_at = _file_timestamps(path)
    checksum = sha1_checksum(path)

    headers = {
        "Accept": "application/json",
        "x-api-key": config.api_key,
        "x-immich-checksum": checksum,
    }
    data = {
        "fileCreatedAt": created_at.isoformat(),
        "fileModifiedAt": modified_at.isoformat(),
        "filename": path.name,
        "isFavorite": "false",
    }

    try:
        with open(path, "rb") as fh:
            response = requests.post(
                f"{config.url}/api/assets",
                headers=headers,
                data=data,
                files={"assetData": (path.name, fh)},
                timeout=300,
            )
    except requests.RequestException as exc:
        return UploadResult(path=path, error=str(exc))

    if response.status_code in (200, 201):
        try:
            body = response.json()
        except ValueError:
            return UploadResult(path=path, error="invalid JSON response from Immich")
        return UploadResult(
            path=path,
            asset_id=body.get("id"),
            duplicate=response.status_code == 200 or body.get("duplicate", False),
        )

    detail = response.text.strip() or response.reason
    return UploadResult(
        path=path,
        error=f"HTTP {response.status_code}: {detail[:200]}",
    )
