"""Benchmark real Z-Image ComfyUI inference on an already running CUDA server."""
import argparse
import json
import os
from pathlib import Path
import time

from PIL import Image, ImageStat
from content_system.providers import comfy_image, gpu_slot, hardware, local_url, request, resource_monitor
from content_system.store import Store

SIZES = [(432, 768), (576, 1024), (720, 1280), (1080, 1920)]
PROMPT = ("An original cinematic illustration of a small red lighthouse on a rocky coast, "
          "sunrise, clear silhouette, detailed ocean waves, balanced vertical composition, no text")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", default="432x768,576x1024,720x1280,1080x1920")
    parser.add_argument("--upscale", action="store_true", help="Also save a Lanczos 1080x1920 output")
    args = parser.parse_args()
    sizes = [tuple(map(int, size.split("x"))) for size in args.sizes.split(",")]
    if any(len(s) != 2 or min(s) < 256 or max(s) > 1920 or any(n % 8 for n in s) for s in sizes):
        parser.error("Sizes must be multiples of eight between 256 and 1920")
    base = local_url(os.getenv("COMFY_URL", "http://127.0.0.1:8188"))
    stats = json.loads(request(base + "/system_stats"))
    devices = stats.get("devices", [])
    if not any(d.get("type") == "cuda" and d.get("vram_total", 0) > 0 for d in devices):
        raise SystemExit("A CUDA ComfyUI device is required; CPU results are not GPU benchmarks.")
    root = Path("data/benchmarks/z-image")
    root.mkdir(parents=True, exist_ok=True)
    workflow = json.loads((Path(__file__).resolve().parents[1] / "workflows/z-image-text.json").read_text())
    report = {"hardware": hardware(), "comfy_devices": devices, "results": []}
    store = Store("data/runtime.sqlite")
    try:
        for index, (width, height) in enumerate(sizes):
            graph = json.loads(json.dumps(workflow))
            graph["7"]["inputs"].update(width=width, height=height)
            graph["8"]["inputs"]["seed"] = 4200 + index
            image = root / f"{width}x{height}.png"
            image.unlink(missing_ok=True)
            row = {"width": width, "height": height}
            started = time.monotonic()
            try:
                with gpu_slot(store), resource_monitor() as resources:
                    comfy_image(graph, PROMPT, image, store, allow_reduction=False)
                row.update(resources)
                with Image.open(image) as im:
                    im.load()
                    if im.size != (width, height):
                        raise ValueError("Unexpected output size")
                    row["channel_stddev"] = ImageStat.Stat(im.convert("RGB")).stddev
                    if args.upscale:
                        im.resize((1080, 1920), Image.Resampling.LANCZOS).save(root / f"{width}x{height}-upscaled.png")
                row.update(passed=True, image=str(image))
            except Exception as error:
                row.update(passed=False, error_type=type(error).__name__)
                if "resources" in locals():
                    row.update(resources)
            row["seconds"] = round(time.monotonic() - started, 2)
            report["results"].append(row)
            (root / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(row), flush=True)
            if not row["passed"]:
                break
    finally:
        store.close()
    if not all(r["passed"] for r in report["results"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
