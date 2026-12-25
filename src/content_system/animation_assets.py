"""Cache original and licensed animation assets with verified provenance."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

from PIL import Image

WOOD = {
    "diff": (609525, "922505c35c2d0dc6a44da7ac77757134"),
    "nor_gl": (652441, "98d2313130880f8ed7b87e843f6ba149"),
    "rough": (299757, "69c9313315808cc9d858a648c2335fec"),
}
WOOD_SOURCE = "https://polyhaven.com/a/wood_planks"
WOOD_HOST = "https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/wood_planks"


def prepare_wood(cache):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    assets = {}
    for channel, (size, expected) in WOOD.items():
        name = f"wood_planks_{channel}_1k.jpg"
        path = cache / name
        url = f"{WOOD_HOST}/{name}"
        payload = path.read_bytes() if path.is_file() and path.stat().st_size == size else b""
        if hashlib.md5(payload, usedforsecurity=False).hexdigest() != expected:
            with urlopen(url, timeout=45) as response:
                payload = response.read(size+1)
        if len(payload) != size or hashlib.md5(payload, usedforsecurity=False).hexdigest() != expected:
            raise ValueError(f"Poly Haven catalog checksum mismatch for {channel}")
        if not path.is_file() or path.read_bytes() != payload:
            partial = path.with_suffix(".tmp")
            partial.write_bytes(payload)
            partial.replace(path)
        with Image.open(path) as image:
            if image.size != (1024, 1024) or image.format != "JPEG":
                raise ValueError("Unexpected PBR texture format")
        assets[channel] = {"path": str(path.resolve()), "url": url, "source": WOOD_SOURCE,
                           "author": "Amal Kumar", "license": "CC0-1.0", "attribution_required": False,
                           "sha256": hashlib.sha256(payload).hexdigest(), "dimensions": [1024,1024],
                           "category": "wood PBR texture", "compatibility": ["Three.js"]}
    return assets


def save_manifest(path, assets):
    Path(path).write_text(json.dumps(assets, indent=2), encoding="utf8")
