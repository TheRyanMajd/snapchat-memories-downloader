# Snapchat Memories Downloader

CLI tool that bulk-extracts Snapchat data-export zip files (`mydata~*.zip`, `mydata~*-2.zip`, …) into a single output folder. It processes **one memory at a time** and deletes temp files immediately so large multi-gigabyte exports are friendlier on low-storage machines.

Optional overlay merging composites each transparent `-overlay.png` back onto its matching `-main` photo or video (the step Snapchat’s export skips).

## Setup

```bash
cd snapchat-memories-downloader
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

For **video** overlay merging, also install [ffmpeg](https://ffmpeg.org/):

```bash
brew install ffmpeg          # macOS
# sudo apt install ffmpeg    # Debian/Ubuntu
# choco install ffmpeg       # Windows (Chocolatey)
```

Image overlays only need Pillow (already in `requirements.txt`).

## Put your zip files here

1. Request your data in Snapchat (**Settings → My Data**), including Memories.
2. Download **every** zip Snapchat provides. Names look like:
   - `mydata~1785598134443.zip`
   - `mydata~1785598134443-2.zip`
   - `mydata~1785598134443-3.zip`
   - …
3. Drop **all** of those `.zip` files into the [`input/`](input/) folder. Do not unzip them yourself.

```text
input/
  mydata~1785598134443.zip
  mydata~1785598134443-2.zip
  mydata~1785598134443-3.zip
  ...
```

Naming can differ by account; any `.zip` in `input/` is processed. Inside each archive the tool looks for `memories/` files named like `…-main.jpg` / `…-main.mp4` with optional `…-overlay.png` twins.

## Usage

Extract mains only (default — fastest, lowest disk use):

```bash
python -m snap_memories
```

Extract **and** merge overlays onto photos/videos:

```bash
python -m snap_memories --preserve-overlays
```

Custom folders / overwrite existing outputs:

```bash
python -m snap_memories -i ./input -o ./output --preserve-overlays --overwrite
```

### Flags

| Flag | Meaning |
|------|---------|
| `-i` / `--input` | Folder with zip files (default: `input`) |
| `-o` / `--output` | Destination for media (default: `output`) |
| `--preserve-overlays` | Composite overlay PNGs onto matching main media |
| `--overwrite` | Re-process even if the output file already exists |

Finished files land in `output/` with the `-main` suffix removed, e.g. `2020-04-01_<id>.jpg`.

## How storage is kept low

- Zips are **not** fully extracted.
- Each memory’s main (and overlay, if merging) is streamed to a short-lived temp file.
- After that memory is written to `output/`, its temp files are deleted immediately.
- Only one zip’s working temp directory exists at a time.

Still leave free space roughly equal to your largest single media file (plus a little headroom for video encodes when using `--preserve-overlays`).

## Notes

- Without `--preserve-overlays`, overlay PNGs are skipped and only main media is exported.
- If ffmpeg is missing, photo overlays still merge; video overlays fall back to the raw main file and a warning is printed.
- Re-runs skip files that already exist in `output/` unless you pass `--overwrite`.
