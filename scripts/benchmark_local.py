"""Benchmark a configured local vision server or ComfyUI workflow."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import threading
import time
import zlib

from content_system.providers import comfy_image, gpu_slot
from content_system.store import Store
from content_system.vision import vision_json


def color_image(path):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    row = bytes([255, 0, 0]) * 64 + bytes([0, 0, 255]) * 64
    data = zlib.compress((b"\0" + row) * 128)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 128, 128, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", data) + chunk(b"IEND", b""))


def monitor(stop, samples):
    while not stop.is_set():
        try:
            out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used",
                                           "--format=csv,noheader,nounits"], timeout=5,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            samples.append(max(int(x) for x in out.split()))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        stop.wait(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=("vision", "image"))
    p.add_argument("--workflow", default="workflows/qwen-image-gguf.json")
    a = p.parse_args()
    root = Path("data/benchmarks").resolve()
    root.mkdir(parents=True, exist_ok=True)
    store = Store("data/runtime.sqlite")
    stop, samples = threading.Event(), []
    thread = threading.Thread(target=monitor, args=(stop, samples), daemon=True)
    thread.start()
    start = time.monotonic()
    report = {"mode": a.mode}
    try:
        with gpu_slot(store):
            if a.mode == "vision":
                image = root / "vision-input.png"
                color_image(image)
                result = vision_json(image, 'Describe the colors on the left and right. Return JSON with left and right.')
                report["result"] = result
                report["passed"] = str(result.get("left", "")).lower() == "red" and str(result.get("right", "")).lower() == "blue"
            else:
                image = root / "qwen-image.png"
                comfy_image(json.loads(Path(a.workflow).read_text(encoding="utf-8")),
                            "A red ceramic cup on a wooden table, natural window light, no text", image, store)
                report["passed"] = image.is_file() and image.stat().st_size > 0
                report["bytes"] = image.stat().st_size
    except Exception as error:
        report.update(passed=False, error_type=type(error).__name__)
        raise
    finally:
        stop.set()
        thread.join(timeout=6)
        store.close()
        report.update(seconds=round(time.monotonic()-start, 2), peak_sampled_mib=max(samples) if samples else None)
        (root / (a.mode + "-report.json")).write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
