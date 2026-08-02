"""Composite Snapchat overlay PNGs onto photos and videos."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from .pairing import IMAGE_EXTS, VIDEO_EXTS


class OverlayError(RuntimeError):
    """Raised when an overlay cannot be applied."""


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def composite_image(main_path: Path, overlay_path: Path, output_path: Path) -> None:
    """Alpha-composite overlay onto an image, resizing the overlay to match."""
    with Image.open(main_path) as main_img, Image.open(overlay_path) as overlay_img:
        base = main_img.convert("RGBA")
        overlay = overlay_img.convert("RGBA")
        if overlay.size != base.size:
            overlay = overlay.resize(base.size, Image.Resampling.LANCZOS)
        merged = Image.alpha_composite(base, overlay)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        suffix = output_path.suffix.lower()
        if suffix in {".jpg", ".jpeg"}:
            merged.convert("RGB").save(output_path, quality=95, optimize=True)
        elif suffix == ".webp":
            merged.save(output_path, quality=95)
        else:
            # Keep transparency when the destination supports it.
            merged.save(output_path)


def composite_video(main_path: Path, overlay_path: Path, output_path: Path) -> None:
    """Overlay a PNG onto every frame of a video using ffmpeg."""
    if not ffmpeg_available():
        raise OverlayError(
            "ffmpeg is required to merge overlays onto videos. "
            "Install it (e.g. `brew install ffmpeg`) or run without --preserve-overlays."
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # scale2ref sizes the overlay to the decoded (rotation-aware) video frame.
    filter_complex = (
        "[1:v]format=rgba[ovr];"
        "[ovr][0:v]scale2ref=w=iw:h=ih[ovr_scaled][base];"
        "[base][ovr_scaled]overlay=0:0:format=auto"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(main_path),
        "-i",
        str(overlay_path),
        "-filter_complex",
        filter_complex,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    # Write to a sibling temp file first so a failed encode never leaves a partial output.
    with tempfile.NamedTemporaryFile(
        prefix=output_path.stem + ".",
        suffix=output_path.suffix,
        dir=output_path.parent,
        delete=False,
    ) as tmp:
        tmp_path = Path(tmp.name)

    try:
        cmd[-1] = str(tmp_path)
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise OverlayError(f"ffmpeg failed for {main_path.name}: {detail}")
        tmp_path.replace(output_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def composite_media(main_path: Path, overlay_path: Path, output_path: Path) -> None:
    suffix = main_path.suffix.lower()
    if suffix in IMAGE_EXTS:
        composite_image(main_path, overlay_path, output_path)
    elif suffix in VIDEO_EXTS:
        composite_video(main_path, overlay_path, output_path)
    else:
        raise OverlayError(f"Unsupported media type for overlay merge: {suffix}")
