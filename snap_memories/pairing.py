"""Pair Snapchat -main media with matching -overlay files across naming variants."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Iterable

# Snapchat export naming varies by account / era. Common forms:
#   2020-04-01_<id>-main.jpg
#   2020-04-01_<id>_-main.jpg
#   2020-04-01_<id>_main.jpg
# Overlay twin uses overlay instead of main (usually .png).
_MAIN_RE = re.compile(
    r"^(?P<stem>.+?)(?P<sep>[_-]?)(?P<label>main)$",
    re.IGNORECASE,
)
_OVERLAY_RE = re.compile(
    r"^(?P<stem>.+?)(?P<sep>[_-]?)(?P<label>overlay)$",
    re.IGNORECASE,
)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm"}
MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS
SKIP_NAMES = {"memories_history.html", "memories.html"}


@dataclass(frozen=True)
class ZipMember:
    """One file entry inside an export zip."""

    name: str  # posix path inside the zip

    @property
    def path(self) -> PurePosixPath:
        return PurePosixPath(self.name)

    @property
    def filename(self) -> str:
        return self.path.name

    @property
    def suffix(self) -> str:
        return self.path.suffix.lower()


@dataclass
class MemoryPair:
    """A main media file and optional overlay, identified by a shared stem."""

    key: str
    main: ZipMember
    overlay: ZipMember | None = None

    @property
    def output_name(self) -> str:
        """Filename for the processed output (drops the -main suffix)."""
        stem = PurePosixPath(self.main.filename).stem
        match = _MAIN_RE.match(stem)
        clean_stem = match.group("stem") if match else stem
        # Avoid trailing separators left by variants like "_-main"
        clean_stem = clean_stem.rstrip("_-")
        return f"{clean_stem}{self.main.suffix.lower()}"


def _classify_stem(stem: str) -> tuple[str, str] | None:
    """Return (pair_key, kind) where kind is 'main' or 'overlay'."""
    overlay = _OVERLAY_RE.match(stem)
    if overlay:
        key = overlay.group("stem").rstrip("_-").casefold()
        return key, "overlay"
    main = _MAIN_RE.match(stem)
    if main:
        key = main.group("stem").rstrip("_-").casefold()
        return key, "main"
    return None


def is_memory_media(member_name: str) -> bool:
    path = PurePosixPath(member_name)
    if path.name.lower() in SKIP_NAMES:
        return False
    if path.suffix.lower() not in MEDIA_EXTS | {".png"}:
        return False
    # Prefer memories/ (and chat_media/) paths; also accept flat roots.
    parts = {p.casefold() for p in path.parts[:-1]}
    if parts and not parts & {"memories", "chat_media", "chat media"}:
        # Allow files directly under a mydata~... root folder
        if len(path.parts) > 2:
            return False
    return _classify_stem(path.stem) is not None


def build_pairs(member_names: Iterable[str]) -> list[MemoryPair]:
    """Group zip member names into main/overlay pairs."""
    mains: dict[str, ZipMember] = {}
    overlays: dict[str, ZipMember] = {}

    for name in member_names:
        if name.endswith("/"):
            continue
        if not is_memory_media(name):
            continue
        member = ZipMember(name=name)
        classified = _classify_stem(PurePosixPath(name).stem)
        if classified is None:
            continue
        key, kind = classified
        if kind == "main":
            mains[key] = member
        else:
            overlays[key] = member

    pairs: list[MemoryPair] = []
    for key, main in sorted(mains.items(), key=lambda item: item[1].name):
        pairs.append(MemoryPair(key=key, main=main, overlay=overlays.pop(key, None)))

    # Orphan overlays (no matching main) are ignored for output; caller can warn.
    return pairs


def orphan_overlays(member_names: Iterable[str]) -> list[ZipMember]:
    names = list(member_names)
    pairs = {p.key for p in build_pairs(names)}
    orphans: list[ZipMember] = []
    for name in names:
        if name.endswith("/") or not is_memory_media(name):
            continue
        classified = _classify_stem(PurePosixPath(name).stem)
        if classified and classified[1] == "overlay" and classified[0] not in pairs:
            orphans.append(ZipMember(name=name))
    return orphans
