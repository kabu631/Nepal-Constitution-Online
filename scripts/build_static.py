"""Build the copy of the site that needs no server, for GitHub Pages: python scripts/build_static.py [/Folder-Name]

With --publish it only sends the copy built last to the gh-pages branch, as one commit that replaces the one before.

The API must be running (scripts/start.ps1): the pages are written from it. The result is in data/processed/site,
Nepali at the top and English under /en. Next.js uses the same build folder for this as for the normal site, so the
normal site is built again at the end; restart it afterwards. Publishing it is described in README.md.
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
API = os.environ.get("API_URL", "http://127.0.0.1:8765")
OUT = ROOT / "data" / "processed" / "site"
WEB = ROOT / "frontend"
NPX = "npx.cmd" if os.name == "nt" else "npx"


def build(lang: str, folder: str) -> Path:
    dist = WEB / ".next-static" / lang
    shutil.rmtree(dist, ignore_errors=True)
    env = {**os.environ, "STATIC_LANG": lang, "STATIC_ROOT": folder, "API_URL": API, "NEXT_TELEMETRY_DISABLED": "1"}
    subprocess.run([NPX, "next", "build"], cwd=WEB, env=env, check=True)
    return dist


def flatten(site: Path) -> None:
    """On Windows, Next.js writes the files for quick page changes to __next.read/x/__PAGE__.txt, but asks for __next.read.x.__PAGE__.txt."""
    for d in [d for d in site.rglob("__next.*") if d.is_dir()]:
        for f in [f for f in d.rglob("*") if f.is_file()]:
            f.rename(d.parent / ".".join(f.relative_to(d.parent).parts))
        shutil.rmtree(d)


def main(folder: str) -> None:
    from scripts.export_static_data import main as export

    if OUT.exists():
        shutil.rmtree(OUT)
    site = OUT / folder.strip("/")
    try:
        shutil.copytree(build("ne", folder), site)
        shutil.copytree(build("en", folder), site / "en")
    finally:
        subprocess.run([NPX, "next", "build"], cwd=WEB, check=True, stdout=subprocess.DEVNULL)
    flatten(site)
    export(site / "data")
    with urllib.request.urlopen(f"{API}/api/v1/facts") as r:
        (site / "data" / "facts.json").write_text(json.dumps(json.load(r), ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    (site / ".nojekyll").touch()  # GitHub would otherwise leave out the folders that start with "_"
    files = [p for p in site.rglob("*") if p.is_file()]
    print(f"{len(files)} files, {sum(p.stat().st_size for p in files) / 1e6:.0f} MB in {site}")


def publish(folder: str) -> None:
    site = OUT / folder.strip("/")
    if not (site / ".nojekyll").exists():
        raise SystemExit("Build the site first.")
    index = OUT / "index.tmp"
    env = {**os.environ, "GIT_INDEX_FILE": str(index)}

    def git(*a: str) -> str:
        return subprocess.run(["git", "-c", "core.autocrlf=false", *a], cwd=ROOT, env=env, check=True, capture_output=True, text=True).stdout.strip()

    try:
        git("--work-tree", str(site), "add", "-A", "-f", str(site))
        commit = git("commit-tree", git("write-tree"), "-m", "Static copy of the site")
        git("push", "--force", "origin", f"{commit}:refs/heads/gh-pages")  # this branch holds nothing but the built copy
    finally:
        index.unlink(missing_ok=True)
    print("Published", commit)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--publish"]
    (publish if "--publish" in sys.argv else main)(args[0] if args else "/Nepal-Constitution-Online")
