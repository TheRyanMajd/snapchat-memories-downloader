"""CLI for bulk-extracting Snapchat mydata export zips."""

from __future__ import annotations

import argparse
import os
import sys
import zipfile
from pathlib import Path

from tqdm import tqdm

from . import __version__
from .immich import ImmichConfig
from .overlays import ffmpeg_available
from .process import count_memories, discover_zips, process_all


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="snap-memories",
        description=(
            "Bulk-extract Snapchat data-export zip files (mydata~*.zip) into an "
            "output folder. Processes one memory at a time and deletes temp files "
            "immediately to keep disk usage low."
        ),
    )
    parser.add_argument(
        "-i",
        "--input",
        type=Path,
        default=Path("input"),
        help="Folder containing mydata~*.zip files (default: ./input)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("output"),
        help="Folder for extracted / composited media (default: ./output)",
    )
    parser.add_argument(
        "--preserve-overlays",
        action="store_true",
        help=(
            "Merge each -overlay.png onto its matching -main photo/video. "
            "Videos require ffmpeg. Without this flag, only main media is exported."
        ),
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Re-process files even if the output already exists.",
    )
    immich = parser.add_argument_group("Immich upload")
    immich.add_argument(
        "--upload-immich",
        action="store_true",
        help="Upload each extracted file to an Immich server.",
    )
    immich.add_argument(
        "--immich-url",
        default=os.environ.get("IMMICH_URL"),
        help="Immich server URL (default: $IMMICH_URL).",
    )
    immich.add_argument(
        "--immich-api-key",
        default=os.environ.get("IMMICH_API_KEY"),
        help="Immich API key (default: $IMMICH_API_KEY).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _resolve_immich_config(args: argparse.Namespace) -> ImmichConfig | None:
    if not args.upload_immich:
        return None
    if not args.immich_url:
        print(
            "error: --upload-immich requires --immich-url or the IMMICH_URL environment variable.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if not args.immich_api_key:
        print(
            "error: --upload-immich requires --immich-api-key or the IMMICH_API_KEY environment variable.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    return ImmichConfig(url=args.immich_url, api_key=args.immich_api_key)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    input_dir = args.input.resolve()
    output_dir = args.output.resolve()
    immich_config = _resolve_immich_config(args)

    try:
        zips = discover_zips(input_dir)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if not zips:
        print(
            f"error: no .zip files found in {input_dir}\n"
            "Copy or move your Snapchat mydata~*.zip files into the input folder.",
            file=sys.stderr,
        )
        return 1

    print(f"Found {len(zips)} zip file(s) in {input_dir}")
    for path in zips:
        size_gb = path.stat().st_size / (1024**3)
        print(f"  - {path.name} ({size_gb:.2f} GiB)")

    if args.preserve_overlays:
        print("Overlay merging: ON")
        if not ffmpeg_available():
            print(
                "warning: ffmpeg not found on PATH — image overlays will still merge, "
                "but video overlays will fall back to the raw main file.",
                file=sys.stderr,
            )
    else:
        print("Overlay merging: OFF (pass --preserve-overlays to composite them)")

    if immich_config:
        print(f"Immich upload: ON ({immich_config.url})")

    try:
        total = count_memories(zips)
    except zipfile.BadZipFile as exc:
        print(f"error: failed to read zip contents: {exc}", file=sys.stderr)
        return 1

    print(f"Memories to process: {total}")
    output_dir.mkdir(parents=True, exist_ok=True)

    scratch_root = input_dir.parent / ".tmp"
    scratch_root.mkdir(parents=True, exist_ok=True)

    with tqdm(total=total, unit="file", desc="Processing") as bar:
        try:
            stats = process_all(
                input_dir,
                output_dir,
                preserve_overlays=args.preserve_overlays,
                skip_existing=not args.overwrite,
                progress=bar.update,
                immich_config=immich_config,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"\nerror: {exc}", file=sys.stderr)
            return 1

    print(
        f"Done. zips={stats.zips} memories={stats.memories} "
        f"merged={stats.merged} copied={stats.copied} "
        f"skipped_existing={stats.skipped_existing}"
    )
    if immich_config:
        print(
            f"Immich: uploaded={stats.uploaded} "
            f"duplicates={stats.upload_duplicates}"
        )
    if stats.video_overlays_skipped:
        print(
            f"warning: {stats.video_overlays_skipped} video overlay merge(s) "
            "fell back to the raw main file (install ffmpeg to merge them).",
            file=sys.stderr,
        )
    if stats.errors:
        print(f"Completed with {len(stats.errors)} warning(s)/error(s):", file=sys.stderr)
        for message in stats.errors[:20]:
            print(f"  - {message}", file=sys.stderr)
        if len(stats.errors) > 20:
            print(f"  ... and {len(stats.errors) - 20} more", file=sys.stderr)
        return 2

    return 0
