"""Stream memories out of Snapchat export zips with low temporary disk use."""

from __future__ import annotations

import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from .overlays import OverlayError, composite_media
from .pairing import MemoryPair, build_pairs, orphan_overlays

if TYPE_CHECKING:
    from .immich import ImmichConfig


@dataclass
class ProcessStats:
    zips: int = 0
    memories: int = 0
    merged: int = 0
    copied: int = 0
    skipped_existing: int = 0
    uploaded: int = 0
    upload_duplicates: int = 0
    errors: list[str] = field(default_factory=list)
    orphan_overlays: int = 0
    video_overlays_skipped: int = 0


def discover_zips(input_dir: Path) -> list[Path]:
    """Find Snapchat export zips (and any .zip) in the input folder."""
    if not input_dir.is_dir():
        raise FileNotFoundError(f"Input folder not found: {input_dir}")

    zips = sorted(
        p
        for p in input_dir.iterdir()
        if p.is_file() and p.suffix.lower() == ".zip" and not p.name.startswith(".")
    )
    return zips


def _safe_extract_member(zf: zipfile.ZipFile, member_name: str, dest_dir: Path) -> Path:
    """Extract a single zip member into dest_dir, guarding against path traversal."""
    info = zf.getinfo(member_name)
    # Always flatten to the basename inside our private temp dir.
    target = dest_dir / Path(member_name).name
    if target.exists():
        target.unlink()

    # Manual extract avoids recreating nested zip folders we don't need.
    with zf.open(info, "r") as src, open(target, "wb") as dst:
        shutil.copyfileobj(src, dst, length=1024 * 1024)
    return target


def _maybe_upload(
    out_path: Path,
    *,
    immich_config: ImmichConfig | None,
    stats: ProcessStats,
) -> None:
    if immich_config is None:
        return
    from .immich import upload_asset

    result = upload_asset(out_path, immich_config)
    if result.ok:
        if result.duplicate:
            stats.upload_duplicates += 1
        else:
            stats.uploaded += 1
    else:
        stats.errors.append(f"immich upload {out_path.name}: {result.error}")


def process_pair(
    zf: zipfile.ZipFile,
    pair: MemoryPair,
    output_dir: Path,
    *,
    preserve_overlays: bool,
    temp_dir: Path,
    skip_existing: bool,
    stats: ProcessStats,
    immich_config: ImmichConfig | None = None,
) -> None:
    out_path = output_dir / pair.output_name
    if skip_existing and out_path.exists():
        stats.skipped_existing += 1
        _maybe_upload(out_path, immich_config=immich_config, stats=stats)
        return

    main_tmp = _safe_extract_member(zf, pair.main.name, temp_dir)
    overlay_tmp: Path | None = None

    try:
        should_merge = (
            preserve_overlays
            and pair.overlay is not None
        )
        if should_merge:
            assert pair.overlay is not None
            overlay_tmp = _safe_extract_member(zf, pair.overlay.name, temp_dir)
            try:
                composite_media(main_tmp, overlay_tmp, out_path)
                stats.merged += 1
            except OverlayError as exc:
                # Fall back to the raw main file so bulk runs keep moving.
                stats.errors.append(str(exc))
                if "ffmpeg" in str(exc).lower():
                    stats.video_overlays_skipped += 1
                shutil.copy2(main_tmp, out_path)
                stats.copied += 1
        else:
            shutil.copy2(main_tmp, out_path)
            stats.copied += 1
        stats.memories += 1
        _maybe_upload(out_path, immich_config=immich_config, stats=stats)
    finally:
        # Delete temps immediately — critical for low-storage devices.
        main_tmp.unlink(missing_ok=True)
        if overlay_tmp is not None:
            overlay_tmp.unlink(missing_ok=True)


def process_zip(
    zip_path: Path,
    output_dir: Path,
    *,
    preserve_overlays: bool,
    skip_existing: bool,
    progress_callback=None,
    immich_config: ImmichConfig | None = None,
) -> ProcessStats:
    stats = ProcessStats(zips=1)
    output_dir.mkdir(parents=True, exist_ok=True)

    scratch_root = output_dir.parent / ".tmp"
    scratch_root.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path) as zf, tempfile.TemporaryDirectory(
        prefix=f"snap_{zip_path.stem}_",
        dir=scratch_root,
    ) as tmp:
        tmp_dir = Path(tmp)
        names = zf.namelist()
        pairs = build_pairs(names)
        stats.orphan_overlays = len(orphan_overlays(names))

        for pair in pairs:
            try:
                process_pair(
                    zf,
                    pair,
                    output_dir,
                    preserve_overlays=preserve_overlays,
                    temp_dir=tmp_dir,
                    skip_existing=skip_existing,
                    stats=stats,
                    immich_config=immich_config,
                )
            except Exception as exc:  # noqa: BLE001 - keep bulk runs resilient
                stats.errors.append(f"{zip_path.name}: {pair.main.filename}: {exc}")
            if progress_callback is not None:
                progress_callback(1)

    return stats


def count_memories(zip_paths: list[Path]) -> int:
    total = 0
    for path in zip_paths:
        with zipfile.ZipFile(path) as zf:
            total += len(build_pairs(zf.namelist()))
    return total


def process_all(
    input_dir: Path,
    output_dir: Path,
    *,
    preserve_overlays: bool = False,
    skip_existing: bool = True,
    progress=None,
    immich_config: ImmichConfig | None = None,
) -> ProcessStats:
    zip_paths = discover_zips(input_dir)
    if not zip_paths:
        raise FileNotFoundError(
            f"No .zip files found in {input_dir}. "
            "Place your mydata~*.zip Snapchat export files there and try again."
        )

    combined = ProcessStats()
    for zip_path in zip_paths:
        zip_stats = process_zip(
            zip_path,
            output_dir,
            preserve_overlays=preserve_overlays,
            skip_existing=skip_existing,
            progress_callback=progress,
            immich_config=immich_config,
        )
        combined.zips += zip_stats.zips
        combined.memories += zip_stats.memories
        combined.merged += zip_stats.merged
        combined.copied += zip_stats.copied
        combined.skipped_existing += zip_stats.skipped_existing
        combined.uploaded += zip_stats.uploaded
        combined.upload_duplicates += zip_stats.upload_duplicates
        combined.orphan_overlays += zip_stats.orphan_overlays
        combined.video_overlays_skipped += zip_stats.video_overlays_skipped
        combined.errors.extend(zip_stats.errors)

    scratch_root = output_dir.parent / ".tmp"
    try:
        if scratch_root.exists() and not any(scratch_root.iterdir()):
            scratch_root.rmdir()
    except OSError:
        pass

    return combined
