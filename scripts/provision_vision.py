"""Download pinned official llama.cpp Windows CUDA and Qwen vision assets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = Path(__file__).resolve().parents[1] / ".local" / "vision"
RELEASE = "b13521"
REPO = "Qwen/Qwen3-VL-8B-Instruct-GGUF"


def metadata(url):
    req = urllib.request.Request(url, headers={"User-Agent": "LocalContentResearch/0.2"})
    with urllib.request.urlopen(req, timeout=60) as response:
        return json.load(response)


def download(url, path, sha):
    if not sha or len(sha) != 64:
        raise ValueError("Missing SHA256")
    if path.exists():
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() == sha:
                print("Verified", path.name, flush=True)
                return
        raise ValueError("Existing file failed checksum: " + path.name)
    headers = {"User-Agent": "LocalContentResearch/0.2", "Range": "bytes=0-0"}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=90) as r:
        total = int(r.headers["Content-Range"].split("/")[-1])
    chunks = path.with_suffix(path.suffix + ".chunks")
    chunks.mkdir(exist_ok=True)
    step = 8 * 1024 * 1024
    def part(start):
        end = min(total, start + step) - 1
        dest = chunks / str(start)
        if dest.exists() and dest.stat().st_size == end-start+1:
            return
        for attempt in range(3):
            try:
                h = {"User-Agent": "LocalContentResearch/0.2", "Range": f"bytes={start}-{end}"}
                with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r:
                    if r.status != 206 or r.headers.get("Content-Range") != f"bytes {start}-{end}/{total}":
                        raise RuntimeError("Invalid range response")
                    data = r.read(end-start+2)
                if len(data) != end-start+1:
                    raise RuntimeError("Incomplete range")
                dest.write_bytes(data)
                return
            except (OSError, RuntimeError):
                if attempt == 2:
                    raise
    with ThreadPoolExecutor(max_workers=max(1, min(24, int(os.getenv("DOWNLOAD_WORKERS", "6"))))) as pool:
        futures = [pool.submit(part, start) for start in range(0, total, step)]
        for i, future in enumerate(as_completed(futures), 1):
            future.result()
            if i % 16 == 0:
                print(path.name, round(100*i/len(futures)), "%", flush=True)
    partial = path.with_suffix(path.suffix + ".part")
    with partial.open("wb") as out:
        for start in range(0, total, step):
            with (chunks / str(start)).open("rb") as inp:
                import shutil
                shutil.copyfileobj(inp, out)
    with partial.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != sha:
            raise ValueError("Checksum mismatch: " + path.name)
    partial.rename(path)
    import shutil
    shutil.rmtree(chunks)
    print("Verified", path.name, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--skip-model", action="store_true")
    p.add_argument("--projector-only", action="store_true",
                   help="Use the installed Ollama llama-server and existing F16 model")
    a = p.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    if not a.projector_only:
        gh = metadata(f"https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{RELEASE}")
        names = [f"llama-{RELEASE}-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"]
        for name in names:
            asset = next(x for x in gh["assets"] if x["name"] == name)
            download(asset["browser_download_url"], ROOT / name, (asset.get("digest") or "").removeprefix("sha256:"))
            with zipfile.ZipFile(ROOT / name) as archive:
                archive.extractall(ROOT / "bin")
    if not a.skip_model:
        info = metadata(f"https://huggingface.co/api/models/{REPO}?blobs=true")
        names = ["mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf"]
        if not a.projector_only:
            names.insert(0, "Qwen3VL-8B-Instruct-Q4_K_M.gguf")
        for name in names:
            entry = next(x for x in info["siblings"] if x["rfilename"] == name)
            download(f"https://huggingface.co/{REPO}/resolve/main/{name}", ROOT / name, entry["lfs"]["sha256"])
    print("Provisioned", ROOT, flush=True)


if __name__ == "__main__":
    main()
