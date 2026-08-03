# Snapchat Memories Downloader

Extract Snapchat `mydata~*.zip` exports with very low disk usage.

- **No full unzip step**: each memory is processed one at a time.
- **In-place processing**: files are extracted/edited (overlay compositing), written directly to final output, and temp files are deleted immediately.
- **Storage needs**: you mainly need space for the final exported library (plus small temporary headroom).
- **Immich-ready**: can upload files to Immich directly during extraction.

## Setup

```bash
cd snapchat-memories-downloader
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Optional (needed only for **video** overlay merging):

```bash
brew install ffmpeg          # macOS
# sudo apt install ffmpeg    # Debian/Ubuntu
# choco install ffmpeg       # Windows
```

## Input

Before using this tool, follow Snapchat’s data export prerequisites:

1. Follow Snapchat’s guide: https://help.snapchat.com/hc/en-us/articles/7012305371156-How-do-I-download-my-data-from-Snapchat
2. Go to https://accounts.snapchat.com/v2/download-my-data, request your data export, and make sure Memories data is included.
3. When Snapchat delivers your export, download all zip parts.
4. Put every `.zip` into [`input/`](input/) (do **not** unzip manually).

```text
input/
  mydata~1785598134443.zip
  mydata~1785598134443-2.zip
  mydata~1785598134443-3.zip
  ...
```

## Usage

### Extract only (default)

```bash
python -m snap_memories
```

### Extract + preserve overlays

```bash
python -m snap_memories --preserve-overlays
```

### Direct upload to Immich while extracting

```bash
export IMMICH_URL="https://photos.example.com"
export IMMICH_API_KEY="your-api-key"
python -m snap_memories --upload-immich
```

Or pass credentials via flags:

```bash
python -m snap_memories --upload-immich \
  --immich-url http://192.168.1.123:2283 \
  --immich-api-key your-api-key
```

## Common flags

| Flag | Meaning |
| --- | --- |
| `-i`, `--input` | Zip folder (default: `input`) |
| `-o`, `--output` | Output folder (default: `output`) |
| `--preserve-overlays` | Merge `-overlay.png` into matching `-main` media |
| `--overwrite` | Re-process files even if output exists |
| `--upload-immich` | Upload each output file to Immich |
| `--immich-url` | Immich URL (or `IMMICH_URL`) |
| `--immich-api-key` | Immich API key (or `IMMICH_API_KEY`) |

## Notes

- Output files are written to `output/` with `-main` removed from names.
- Existing outputs are skipped unless `--overwrite` is used.
- Re-runs with `--upload-immich` are safe; Immich handles duplicates.
- Generate API keys in Immich: **Account Settings → API Keys**.
