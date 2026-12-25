"""Fetch a pinned official ComfyUI source tree, verifying Git blob hashes."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import time
import urllib.parse
import urllib.request

COMMIT = "3345662d7ab15b79fad722a618152b8d3d4dc7a7"
ROOT = Path(__file__).resolve().parents[1] / ".local"
DEST = ROOT / "comfy-source" / COMMIT


def get(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "LocalContentResearch/0.2",
                                                       "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=45) as r:
                body = r.read()
                return gzip.decompress(body) if r.headers.get("Content-Encoding") == "gzip" else body
        except (OSError, ValueError):
            if attempt == 3:
                raise
            time.sleep(attempt + 1)


def main():
    ROOT.mkdir(exist_ok=True)
    tree = ROOT / "comfy-tree.json"
    if not tree.exists():
        tree.write_bytes(get(f"https://api.github.com/repos/Comfy-Org/ComfyUI/git/trees/{COMMIT}?recursive=1"))
    info = json.loads(tree.read_bytes())
    if info.get("truncated") or info.get("sha") != COMMIT:
        raise ValueError("Unexpected source tree")
    files = [x for x in info["tree"] if x["type"] == "blob" and
             (x["path"].endswith((".py", ".json", ".yaml", ".txt", ".toml", ".jinja2")) or x["path"] == "LICENSE")
             and not x["path"].startswith(("tests/", "tests-unit/", "tests-inference/", ".github/", "docs/", "blueprints/"))]
    def fetch_file(item):
        rel = PurePosixPath(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("Invalid source path")
        dest = DEST.joinpath(*rel.parts)
        def matches(data):
            return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == item["sha"]
        if dest.exists() and matches(dest.read_bytes()):
            return
        url = f"https://raw.githubusercontent.com/Comfy-Org/ComfyUI/{COMMIT}/" + urllib.parse.quote(str(rel))
        data = get(url)
        if not matches(data):
            raise ValueError("Blob checksum mismatch " + str(rel))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    with ThreadPoolExecutor(max_workers=20) as pool:
        futures = [pool.submit(fetch_file, f) for f in files]
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            if n % 100 == 0:
                print(n, "/", len(files), flush=True)
    print("ComfyUI source ready", DEST, flush=True)


if __name__ == "__main__":
    main()
