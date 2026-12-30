"""Download the two official PDFs named in the manifest and check their SHA-256.

    python scripts/fetch_sources.py

If the site is unreachable, download the files by hand from the addresses printed below and save them in
data/source_documents under the names shown. A file whose hash differs is refused: it may be a new edition,
which should be registered as a new version from the admin page.
"""
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

folder = Path(__file__).resolve().parents[1] / "data" / "source_documents"
failed = False
for v in json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["versions"]:
    path = folder / v["filename"]
    try:
        if path.exists():
            data = path.read_bytes()
        else:
            print("downloading", v["source_url"])
            req = urllib.request.Request(v["source_url"], headers={"User-Agent": "Mozilla/5.0 (constitution reader)"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
        if hashlib.sha256(data).hexdigest() != v["sha256"]:
            raise ValueError("the file does not match the recorded SHA-256")
        path.write_bytes(data)
        print("ok", v["filename"])
    except Exception as e:
        failed = True
        print(f"FAILED {v['filename']}: {e}\n  get it from {v['source_url']}", file=sys.stderr)
sys.exit(failed)
