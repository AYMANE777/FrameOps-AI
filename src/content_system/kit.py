"""Closed shot vocabulary for Cartoon Short Kit's supplied bridge set."""
from .telemetry import current, tracked
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from . import media
from .webgl import verify_backend

BRIDGE = Path(__file__).resolve().parents[2] / "scripts/kit.mjs"
BEATS = {
    "hook": "daytime, lone guard stationed on a Roman bridge, introduce mystery",
    "refuse": "the guard blocks a traveler from crossing",
    "collapse": "years pass in golden light, the empire falls",
    "crazy": "two villagers mock the stubborn guard",
    "workers": "workers remove the sleeping elderly guard's helmet",
    "inside": "a carved warning inside the helmet",
    "shock": "the workers react in shock",
    "under": "rotting wooden supports below the bridge explain his actions",
}
DEMO_LINES = {
    "hook": "At sunrise, a Roman guard counted every footstep on the old wooden bridge.",
    "refuse": "One morning he heard an extra step. He stopped the entire town.",
    "collapse": "Seasons passed. Even as the empire crumbled, he kept listening for that sound.",
    "crazy": "The neighbors laughed. How could a bridge walk all by itself?",
    "workers": "Then two workers lifted his heavy helmet and noticed scratches in the metal.",
    "inside": "Inside, beneath a row of tiny tally marks, he had carved a warning.",
    "shock": "The bridge is not safe. Suddenly they heard it too.",
    "under": "Under their feet, each step made a rotten beam knock against the next.",
}


def validate_lines(lines):
    if not isinstance(lines, dict) or set(lines) != set(BEATS):
        raise ValueError("Missing or unexpected bridge narration")
    for key, line in lines.items():
        if (not isinstance(line, str) or not line.strip() or len(line)>240
                or line.strip().casefold() in (DEMO_LINES[key].casefold(), BEATS[key].casefold())
                or re.search(r"\b(stone|masonry)\b.{0,60}\brot(?:ten|ting|s)?\b",line,re.I)
                or re.search(r"\b(camera|wide shot|close.up|zoom|moonlight|midnight|pan to|cut to)\b",line,re.I)):
            raise ValueError("Invalid or copied bridge narration for " + key)
    if len(set(lines.values())) != len(lines) or not 78 <= len(" ".join(lines.values()).split()) <= 115:
        raise ValueError("Write eight distinct sentences totaling 85 to 100 words")


def bridge_story():
    from .cartoon import demo_story, validate_story
    story = demo_story()
    story["characters"][0].update(name="Varro", appearance="Roman guard", clothing="bronze helmet",
                                  color="orange", accent="yellow", face="lidded eyes")
    scenes = [dict(story["scenes"][0], id=k, duration=5, characters=["Varro"], speaker="Varro",
                   location="Roman bridge", action=BEATS[k], visual=BEATS[k], narration=v, dialogue="", camera=k,
                   demo_art=False) for k, v in DEMO_LINES.items()]
    return validate_story(dict(story, title="The Extra Footstep", scenes=scenes, hook=scenes[0]["narration"]))


def plan(story, timings, fps):
    from .cartoon import validate_story
    scenes = validate_story(story)["scenes"]
    if type(fps) is not int or fps not in (24, 30) or len(timings) != len(scenes):
        raise ValueError("Invalid kit frame rate or timing count")
    if any(type(t) not in (int, float) or not .1 <= t <= 20 for t in timings) or not 30 <= sum(timings) <= 60:
        raise ValueError("Kit requires 30-60 seconds of measured audio")
    if story.get("stage") == "studio":
        from .studio import directions
        return directions(story, timings, fps)
    if [c["name"] for c in story["characters"]] != ["Varro"]:
        raise ValueError("Kit bridge set requires Varro")
    shots, elapsed, start = [], 0., 0
    for scene, duration in zip(scenes, timings):
        key = scene["camera"]
        if key not in BEATS or scene["location"] != "Roman bridge":
            raise ValueError("Unsupported kit scene. Use Roman bridge and a named kit camera or select classic")
        elapsed += duration
        end = round(elapsed * fps)
        shots.append(dict(id=key, frames=end-start, light="golden" if key in ("collapse", "crazy") else "day"))
        start = end
    return dict(version=1, fps=fps, shots=shots)


def capture(spec, temp):
    try:
        import playwright
    except ImportError as exc:
        raise RuntimeError("Install playwright==1.60.0 in the active Python environment") from exc
    if os.getenv("KIT_WEBGL", "hardware") not in ("hardware", "software"):
        raise ValueError("Invalid KIT_WEBGL backend")
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Install Node 22.24 or later")
    driver = Path(playwright.__file__).parent / "driver/package"
    allowed = {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
               "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMSPEC", "HOME", "KIT_BROWSER",
               "KIT_WEBGL", "PLAYWRIGHT_BROWSERS_PATH", "PATHEXT"}
    env = {k:v for k,v in os.environ.items() if k.upper() in allowed}
    if current.get():
        env["SHOT_LOG"] = str(Path(temp).parent / "render.jsonl")
    proc = subprocess.Popen([node, str(BRIDGE), str(driver)], cwd=temp, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = proc.communicate(json.dumps(spec), timeout=1800)
    finally:
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            proc.kill()
            proc.wait()
    if proc.returncode:
        raise RuntimeError("Kit failed: " + next((line[:240] for line in err.splitlines()
                            if "Error:" in line or "launch:" in line), "check Chrome and kit assets"))
    result = json.loads(out)
    verify_backend(os.getenv("KIT_WEBGL", "hardware"), result["gpu"])
    if result["count"] != sum(s["frames"] for s in spec["shots"]):
        raise ValueError("Incomplete kit render")
    return result


@tracked
def render(folder, data):
    spec = plan(data["story"], data["scene_timings"], data["fps"])
    if data["story"].get("premise") and data["story"].get("stage") == "studio":
        from .art import design
        spec = design(data["story"], spec)
    video = folder / "video.mp4"
    with tempfile.TemporaryDirectory(dir=folder) as work:
        temp = Path(work)
        for attempt in range(2):
            try:
                result = capture(spec, temp)
                break
            except subprocess.TimeoutExpired:
                if attempt:
                    raise
        if current.get():
            store,jid = current.get()
            with store.db:
                store.event(jid,"ASSEMBLY_STARTED","FFmpeg")
        args = [media.executable("ffmpeg"), "-y", "-framerate", str(spec["fps"]), "-i", str(temp/"%05d.jpg"),
                "-i", str(folder/"voice.wav"), "-vf", "subtitles=captions.srt:force_style='FontSize=14,Outline=1,MarginV=27'",
                "-c:v", "libx264", "-threads", "4", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                "-af", "loudnorm", "-c:a", "aac", "-movflags", "+faststart", str(temp/video.name)]
        subprocess.run(args, cwd=folder, check=True, capture_output=True, timeout=900)
        (temp/video.name).replace(video)
    return video, dict(spec, **result)


def qc(video, data):
    from .cartoon import read_cues
    report = media.qc(video)
    cues = read_cues(Path(video).with_name("captions.srt"))
    end = 0
    for a, b, text in cues:
        if not text.strip() or a < end-.02 or b <= a or b > data["duration"]+.05:
            raise ValueError("Bad caption timing")
        end = b
    if not cues:
        raise ValueError("Missing captions")
    ff = media.executable("ffmpeg")
    p = subprocess.run([ff, "-xerror", "-i", str(video), "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=max(900,data["duration"]*2), check=True)
    frames = re.findall(r"frame=\s*(\d+)", p.stderr)
    volume = re.search(r"mean_volume: ([-.\d]+) dB", p.stderr)
    fps = data["fps"]
    if (not frames or int(frames[-1]) != round(data["duration"]*fps) or not volume
            or float(volume[1]) < -60 or f" {fps} fps" not in p.stderr
            or "Video: h264" not in p.stderr or "Audio: aac" not in p.stderr):
        raise ValueError("Kit frame count, FPS, codec or volume mismatch")
    with tempfile.TemporaryFile() as pcm:
        subprocess.run([ff, "-v", "error", "-i", str(video), "-ac", "1", "-ar", "16000",
                        "-f", "s16le", "-"], stdout=pcm, stderr=subprocess.PIPE, check=True,
                       timeout=max(120,data["duration"]*2))
        drift = abs(pcm.tell()/32000-int(frames[-1])/fps)
    if drift > .06:
        raise ValueError("Audio/video length mismatch")
    return dict(report, drift_seconds=drift, mean_db=float(volume[1]), frames=int(frames[-1]))
