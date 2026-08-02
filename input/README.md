# Input folder

Put all Snapchat data-export zip files here — do **not** unzip them first.

Typical names:

- `mydata~1785598134443.zip`
- `mydata~1785598134443-2.zip`
- `mydata~1785598134443-3.zip`
- …

Then from the project root:

```bash
python -m snap_memories
# or, to composite stickers/captions onto media:
python -m snap_memories --preserve-overlays
```

See the main [README](../README.md) for setup details.
