"""Render an original 3D educational short locally using Playwright and Three.js."""
import argparse
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
VENDOR = ROOT / ".local"
FILES = {
    "three.module.js": "c8211c69345d2e9949dc7a8ac969380497aa0600a5a8ac6a459c8cd02dd9cb8a",
    "three.core.js": "eb077d2417f61d3e6d9264c317cabc4ea35769ed6b0ab533067292a550784c20",
}
LINES = [
    "That thin line across the road is doing a surprisingly big job.",
    "On a cold morning, the bridge deck contracts and the gap opens a little.",
    "When sunlight heats the structure, its materials expand. Across a long span, even tiny changes add up.",
    "If that movement were fully restrained, it could create extra stress in the structure.",
    "Engineers often use expansion joints to let parts move while traffic crosses above.",
    "So the next time your tires go click, remember the bridge is making room for temperature.",
]
SOURCES = [
    "https://www.fhwa.dot.gov/bridge/pubs/hif17019.pdf",
    "https://www.transportation.gov/utc/design-integral-abutment-bridges-extreme-climates",
]


def provision():
    VENDOR.mkdir(exist_ok=True)
    for name, sha in FILES.items():
        path = VENDOR / name
        if not path.exists():
            url = "https://cdn.jsdelivr.net/npm/three@0.180.0/build/" + name
            with urllib.request.urlopen(url, timeout=90) as r:
                data = r.read()
            if hashlib.sha256(data).hexdigest() != sha:
                raise ValueError("Three.js checksum mismatch")
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError("Three.js checksum mismatch")


class Handler(BaseHTTPRequestHandler):
    scene_file = "bridge_scene.html"
    textures = {}

    def do_GET(self):
        if self.path == "/":
            path = ROOT / "scripts" / self.scene_file
            mime = "text/html"
        elif self.path.startswith("/vendor/") and self.path[8:] in FILES:
            path = VENDOR / self.path[8:]
            mime = "text/javascript"
        elif self.path in self.textures:
            path = self.textures[self.path]
            mime = "image/jpeg"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.end_headers()
        self.wfile.write(path.read_bytes())

    def log_message(self, *args):
        pass


def main(argv=None, *, scene_file="bridge_scene.html", lines=LINES, sources=SOURCES,
         output_name="bridge-short.mp4", default_output="data/bridge-explainer",
         min_duration=25, direction=None, soundtrack=None, prepared_voice=None,
         maximum_duration=65, textures=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=default_output)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--fps", type=int, choices=range(8, 31), default=15)
    parser.add_argument("--backend", choices=("software", "hardware"), default="software")
    args = parser.parse_args(argv)
    from content_system.webgl import WEBGL_DIAGNOSTIC, chromium_flags, verify_backend
    provision()
    folder = Path(args.output).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    scene_handler = type("SceneHandler", (Handler,), {
        "scene_file": scene_file, "textures": textures or {},
    })
    server = ThreadingHTTPServer(("127.0.0.1", 0), scene_handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    from playwright.sync_api import sync_playwright
    from content_system.cartoon import VoiceAudioAgent
    from content_system import media
    from PIL import Image, ImageDraw
    import io
    start = time.monotonic()
    try:
        with sync_playwright() as pw:
            chrome = os.getenv("CHROME_PATH") or "C:/Program Files/Google/Chrome/Application/chrome.exe"
            browser = pw.chromium.launch(headless=True, executable_path=chrome if Path(chrome).is_file() else None, args=chromium_flags(args.backend))
            page = browser.new_page(viewport={"width": 720, "height": 1280})
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.wait_for_function("window.ready === true", timeout=60000)
            backend_detail = verify_backend(args.backend, page.evaluate(WEBGL_DIAGNOSTIC))
            if direction is not None:
                page.evaluate("direction => window.setDirection(direction)", direction)
            def frame(shot, p, t):
                return base64.b64decode(page.evaluate(
                    "([s,p,t]) => window.renderFrame(s,p,t)", [shot, p, t]))
            if args.preview:
                sheet = Image.new("RGB", (180 * len(lines), 650), "#20262a")
                for i in range(len(lines)):
                    im = Image.open(io.BytesIO(frame(i, .5, i*5)))
                    im.thumbnail((180, 620))
                    sheet.paste(im, (i*180, 20))
                sheet.save(folder / "contact-sheet.png")
                if direction is not None:
                    character = page.evaluate("window.characterSheet()")
                    (folder / "character-sheet.png").write_bytes(base64.b64decode(character))
                    (folder / "environment.jpg").write_bytes(frame(min(2,len(lines)-1), .65, 9))
                (folder / "preview-renderer.json").write_text(json.dumps({
                    "renderer": backend_detail, "backend": args.backend,
                    "frames": len(lines)+int(direction is not None),
                    "seconds": round(time.monotonic()-start, 2),
                }, indent=2), encoding="utf-8")
                print("Preview:", folder / "contact-sheet.png", flush=True)
                browser.close()
                return
            scenes = [{"narration": line, "dialogue": "", "characters": ["narrator"],
                       "sound": ""} for line in lines]
            chars = [{"id": "narrator", "profile": {"name": "narrator"}}]
            voice, duration, timings = (prepared_voice if prepared_voice is not None
                                        else VoiceAudioAgent().generate(scenes, chars, folder))
            if not min_duration <= duration <= maximum_duration:
                raise ValueError("Unexpected narration duration")
            if soundtrack is not None:
                voice = soundtrack(voice, timings, folder)
            ffmpeg = media.executable("ffmpeg")
            out = folder / output_name
            cmd = [ffmpeg, "-y", "-f", "image2pipe", "-vcodec", "mjpeg", "-framerate", str(args.fps),
                   "-i", "-", "-i", str(voice), "-vf",
                   "fps=30,scale=1080:1920:flags=lanczos,subtitles=captions.srt:force_style='FontSize=17,Outline=1.5,Shadow=0,MarginV=42'",
                   "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "19",
                   "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-af", "loudnorm",
                   "-shortest", "-movflags", "+faststart", str(out)]
            with (folder / "encode.log").open("wb") as log:
                proc = subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE, stderr=log)
                try:
                    elapsed = 0.0
                    for i, length in enumerate(timings):
                        count = max(1, round(length * args.fps))
                        for j in range(count):
                            proc.stdin.write(frame(i, (j+.5)/count, elapsed+(j+.5)/args.fps))
                        elapsed += length
                        print(f"Rendered shot {i+1}/{len(lines)}", flush=True)
                finally:
                    proc.stdin.close()
                if proc.wait():
                    raise RuntimeError("Video encoding failed; inspect encode.log")
            browser.close()
            qc = media.qc(out)
            report = {"method": "Three.js WebGL scene rendered with Chromium",
                      "renderer": backend_detail, "backend": args.backend,
                      "render_fps": args.fps, "output_fps": 30, "seconds": round(time.monotonic()-start, 2),
                      "narration_seconds": duration, "scene_timings": timings, "sources": sources,
                      "technical_qc": qc, "visual_review": "Human review required",
                      "published": False}
            (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print("Video:", out, flush=True)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
