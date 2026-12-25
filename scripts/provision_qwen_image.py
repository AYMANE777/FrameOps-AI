"""Provision pinned Qwen-Image GGUF assets and the ComfyUI GGUF loader."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import PurePosixPath
import urllib.parse
from install_comfy_source import DEST, get
from provision_vision import download, metadata

LOADER = "6ea2651e7df66d7585f6ffee804b20e92fb38b8a"
ASSETS = [
    ("city96/Qwen-Image-gguf", "e77babc55af111419e1714a7a0a848b9cac25db7",
     "qwen-image-Q4_K_M.gguf", "diffusion_models"),
    ("Comfy-Org/Qwen-Image", "1f12b17be14c89b026c51a91d67c32f84bb047bc",
     "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", "text_encoders"),
    ("Comfy-Org/Qwen-Image", "1f12b17be14c89b026c51a91d67c32f84bb047bc",
     "split_files/vae/qwen_image_vae.safetensors", "vae"),
]


def install_loader():
    tree = json.loads(get(f"https://api.github.com/repos/city96/ComfyUI-GGUF/git/trees/{LOADER}?recursive=1"))
    if tree.get("truncated") or tree["sha"] != LOADER:
        raise ValueError("Invalid loader tree")
    files = [x for x in tree["tree"] if x["type"] == "blob" and
             (x["path"].endswith((".py", ".txt")) or x["path"] == "LICENSE")]

    def install(item):
        rel = PurePosixPath(item["path"])
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError("Invalid loader path")
        path = DEST.joinpath("custom_nodes", "ComfyUI-GGUF", *rel.parts)
        data = get(f"https://raw.githubusercontent.com/city96/ComfyUI-GGUF/{LOADER}/"
                   + urllib.parse.quote(str(rel)))
        sha = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if sha != item["sha"]:
            raise ValueError("Loader checksum mismatch")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(install, files))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--loader-only", action="store_true")
    parser.add_argument("--asset", type=int, choices=range(len(ASSETS)))
    args = parser.parse_args()
    if not DEST.exists():
        raise RuntimeError("Run install_comfy_source.py first")
    if args.loader_only:
        install_loader()
        return
    for i, (repo, rev, name, folder) in enumerate(ASSETS):
        if args.asset is not None and args.asset != i:
            continue
        info = metadata(f"https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true")
        entry = next(x for x in info["siblings"] if x["rfilename"] == name)
        target = DEST / "models" / folder / PurePosixPath(name).name
        target.parent.mkdir(parents=True, exist_ok=True)
        download(f"https://huggingface.co/{repo}/resolve/{rev}/{name}", target, entry["lfs"]["sha256"])


if __name__ == "__main__":
    main()
