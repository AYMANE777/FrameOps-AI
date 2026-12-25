"""Fetch the pinned official Windows CUDA wheel with verified range downloads."""
import gzip
import html
from pathlib import Path
import re
import sys
import urllib.parse
import urllib.request
import hashlib
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

INDEX = "https://download.pytorch.org/whl/cu128/torch/"
HASHES = {
    "cp311": "90ef0c2454e5296a9fb021ddd42252e4ce1abe2c0a4988a173ef90a6cded0bf5",
    "cp312": "7c78215c3af4f62e63f2b2e360f1722fc719b0853c7ac22666483d9810613a4c",
}

def download_wheel(url, path, sha):
    """Download small verified HTTP ranges; retain completed ranges on interruption."""
    if path.exists():
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != sha:
                raise ValueError("Existing wheel checksum mismatch")
        return
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-0"}), timeout=60) as r:
        total = int(r.headers["Content-Range"].split("/")[-1])
    step = 1024 * 1024
    folder = path.with_suffix(path.suffix + ".ranges")
    folder.mkdir(exist_ok=True)
    old = path.with_suffix(path.suffix + ".chunks")
    def part(start):
        end = min(total, start + step) - 1
        dest = folder / str(start)
        if dest.exists() and dest.stat().st_size == end-start+1:
            return
        previous = old / str(start // (8*step) * (8*step))
        if previous.exists() and previous.stat().st_size == 8*step:
            with previous.open("rb") as f:
                f.seek(start % (8*step))
                dest.write_bytes(f.read(end-start+1))
            return
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    if r.status != 206 or r.headers.get("Content-Range") != f"bytes {start}-{end}/{total}":
                        raise RuntimeError("Invalid range response")
                    data = r.read(end-start+2)
                if len(data) != end-start+1:
                    raise RuntimeError("Incomplete range")
                dest.write_bytes(data)
                return
            except (OSError, RuntimeError):
                if attempt == 3:
                    raise
                time.sleep(attempt+1)
    starts = range(0, total, step)
    with ThreadPoolExecutor(max_workers=max(1, min(64, int(os.getenv("DOWNLOAD_WORKERS", "24"))))) as pool:
        futures = [pool.submit(part, start) for start in starts]
        for i, future in enumerate(as_completed(futures), 1):
            future.result()
            if i % 128 == 0:
                print(path.name, round(100*i/len(futures)), "%", flush=True)
    partial = path.with_suffix(path.suffix + ".part")
    with partial.open("wb") as out:
        for start in starts:
            with (folder / str(start)).open("rb") as inp:
                shutil.copyfileobj(inp, out)
    with partial.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != sha:
            raise ValueError("Wheel checksum mismatch")
    partial.rename(path)
    shutil.rmtree(folder)


def main():
    tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    if sys.platform != "win32" or tag not in HASHES:
        raise SystemExit("Use Windows Python 3.11 or 3.12")
    name = f"torch-2.11.0+cu128-{tag}-{tag}-win_amd64.whl"
    sha = HASHES[tag]
    with urllib.request.urlopen(urllib.request.Request(INDEX, headers={"Accept-Encoding": "gzip"}), timeout=45) as r:
        body = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
    links = [html.unescape(x) for x in re.findall(r'href="([^"]+)"', body.decode())]
    url = next(x for x in links if urllib.parse.unquote(x.split("#")[0]).endswith("/" + name))
    if url.split("#sha256=")[-1] != sha:
        raise ValueError("Official wheel digest changed")
    target = Path(__file__).resolve().parents[1] / ".local" / "wheels"
    target.mkdir(parents=True, exist_ok=True)
    download_wheel(url.split("#")[0], target / name, sha)


if __name__ == "__main__":
    main()
