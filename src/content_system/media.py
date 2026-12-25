"""Local narration, animated still rendering and technical QC."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import wave


def executable(name):
    override = os.getenv(name.upper() + "_PATH")
    if override:
        return override
    found = shutil.which(name)
    if found:
        return found
    if name == "ffmpeg":
        root = Path(__file__).resolve().parents[2] / ".tools"
        matches = list(root.glob("imageio_ffmpeg/binaries/ffmpeg*.exe"))
        if matches:
            return str(matches[0])
        try:
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            pass
    raise RuntimeError(name + " unavailable; install FFmpeg and add it to PATH")


def run(args, timeout=900):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if p.returncode:
        raise RuntimeError(p.stderr[-2000:])
    return p.stdout


def narrate(text, folder, provider="sapi", voice_index=-1):
    folder = Path(folder).resolve()
    source, dest = folder / "narration.txt", folder / "voice.wav"
    source.write_text(text, encoding="utf-8")
    if provider == "kokoro":
        from kokoro_onnx import Kokoro
        import soundfile
        model = Kokoro(os.environ["KOKORO_MODEL"], os.environ["KOKORO_VOICES"])
        voices = [v.strip() for v in os.getenv("KOKORO_CHARACTER_VOICES", "").split(",") if v.strip()]
        voice = voices[max(0, voice_index) % len(voices)] if voices else os.getenv("KOKORO_VOICE", "af_heart")
        samples, rate = model.create(text, voice=voice, lang="en-us")
        soundfile.write(dest, samples, rate)
    elif provider == "sapi" and os.name == "nt":
        # Fixed script; narration is passed through a file, never as code.
        script = Path(__file__).with_name("sapi.ps1")
        run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", str(script), str(source), str(dest)], 180)
    else:
        raise ValueError("Use kokoro or Windows SAPI")
    with wave.open(str(dest)) as w:
        return dest, w.getnframes() / w.getframerate()


def captions(text, duration, folder):
    words = text.split()
    groups = [" ".join(words[i:i+7]) for i in range(0, len(words), 7)]
    if not groups:
        raise ValueError("Empty narration")
    def stamp(t):
        ms = round(t * 1000)
        return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
    blocks = []
    for i, group in enumerate(groups):
        blocks.append(f"{i+1}\n{stamp(duration*i/len(groups))} --> {stamp(duration*(i+1)/len(groups))}\n{group}\n")
    path = Path(folder) / "captions.srt"
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


def caption_segments(text, max_words=8):
    import re
    words = text.split()
    result, current = [], []
    for word in words:
        current.append(word)
        if len(current) >= max_words or (len(current) >= 4 and re.search(r"[.!?]$", word)):
            result.append(" ".join(current))
            current = []
    if current:
        result.append(" ".join(current))
    return result


def write_cues(cues, folder):
    def stamp(t):
        ms = round(t * 1000)
        return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"
    blocks = [f"{i+1}\n{stamp(start)} --> {stamp(end)}\n{text}\n"
              for i, (start, end, text) in enumerate(cues)]
    path = Path(folder) / "captions.srt"
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


def narrate_aligned(text, folder, provider="sapi", voice_index=-1, segments=None, speaker=None, cache=None):
    """Synthesize caption phrases separately and measure their actual PCM durations."""
    import tempfile
    folder = Path(folder).resolve()
    segments = caption_segments(text) if segments is None else segments
    if not segments:
        raise ValueError("Empty narration")
    if provider != "qwen3" and (provider != "sapi" or os.name != "nt"):
        voice, duration = narrate(text, folder, provider, voice_index)
        captions(text, duration, folder)
        return voice, duration, "estimated"
    with tempfile.TemporaryDirectory(prefix="speech-", dir=folder) as temp:
        tmp = Path(temp)
        if provider == "qwen3":
            from .qwen_voice import render
            render(segments, speaker, tmp, cache or folder/"qwen-cache")
        else:
            source = tmp / "segments.json"
            source.write_text(json.dumps(segments, ensure_ascii=False), encoding="utf-8")
            run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                 "-File", str(Path(__file__).with_name("sapi_segments.ps1")), str(source), str(tmp), str(voice_index)], 300)
        cues, frames, params, elapsed = [], [], None, 0.0
        for i, phrase in enumerate(segments):
            with wave.open(str(tmp / f"{i:04}.wav"), "rb") as w:
                p = w.getparams()
                if params and (p.nchannels, p.sampwidth, p.framerate) != (params.nchannels, params.sampwidth, params.framerate):
                    raise ValueError("Inconsistent speech format")
                params = p
                duration = p.nframes / p.framerate
                frames.append(w.readframes(p.nframes))
                cues.append((elapsed, elapsed+duration, phrase))
                elapsed += duration
        voice = folder / "voice.wav"
        with wave.open(str(voice), "wb") as out:
            out.setnchannels(params.nchannels)
            out.setsampwidth(params.sampwidth)
            out.setframerate(params.framerate)
            out.writeframes(b"".join(frames))
    write_cues(cues, folder)
    return voice, elapsed, "measured phrase durations"


def artwork(folder, title, prompt=""):
    from PIL import Image, ImageDraw, ImageFont
    import textwrap
    import random
    im = Image.new("RGB", (1080, 1920), "#142a44")
    d = ImageDraw.Draw(im)
    for y in range(1920):
        d.line((0, y, 1080, y), fill=(12+y*30//1920, 26+y*46//1920, 49+y*53//1920))
    rng = random.Random(title + prompt)
    for _ in range(180):
        x, y = rng.randrange(30, 1050), rng.randrange(80, 1200)
        r = rng.choice((1, 2, 3))
        d.ellipse((x-r, y-r, x+r, y+r), fill=rng.choice(("#52788d", "#799aab", "#a5bec7")))
    if "lighthouse" in (title + " " + prompt).lower() or "lantern" in title.lower():
        d.polygon([(500, 1050), (190, 1540), (850, 1540)], fill="#173e51")
        d.polygon([(0, 1320), (180, 1250), (330, 1290), (500, 1180), (730, 1310),
                   (1080, 1230), (1080, 1920), (0, 1920)], fill="#24576a")
        d.polygon([(385, 1290), (440, 920), (565, 920), (625, 1290)], fill="#d6dfd4")
        d.polygon([(415, 1080), (589, 1080), (601, 1160), (402, 1160)], fill="#c45f48")
        d.rectangle((430, 860, 575, 930), fill="#ffc96e", outline="#233f50", width=8)
        d.polygon([(410, 860), (500, 804), (595, 860)], fill="#b65441")
        d.rectangle((480, 1200, 523, 1290), fill="#233f50")
        for y in range(1410, 1880, 54):
            for x in range(-80, 1080, 170):
                d.arc((x, y, x+120, y+25), 190, 350, fill="#468094", width=4)
    else:
        # Original geometric illustration for topics without a local image model.
        for i in range(5):
            r = 285-i*42
            d.ellipse((540-r, 1260-r, 540+r, 1260+r),
                      fill=("#24576a", "#317184", "#3d8c96", "#60aeb0", "#a6d4c9")[i])
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 68)
    except OSError:
        font = ImageFont.load_default()
    d.multiline_text((90, 420), "\n".join(textwrap.wrap(title[:100], 20)), font=font,
                     fill="white", spacing=18)
    d.line((90, 350, 250, 350), fill="#62c6c2", width=8)
    path = Path(folder) / "scene.png"
    im.save(path)
    return path


def render(folder, image, audio, duration):
    folder = Path(folder).resolve()
    out = folder / "video.mp4"
    if isinstance(image, (list, tuple)) and len(image) > 1:
        args = [executable("ffmpeg"), "-y"]
        for item in image:
            args += ["-loop", "1", "-i", str(Path(item).resolve())]
        args += ["-i", str(Path(audio).resolve())]
        filters = []
        for i in range(len(image)):
            filters.append(f"[{i}:v]scale=1200:2134,zoompan=z='min(zoom+0.00015,1.08)':"
                           f"x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1080x1920:fps=24,"
                           f"trim=duration={duration/len(image):.3f},setpts=PTS-STARTPTS[v{i}]")
        labels = "".join(f"[v{i}]" for i in range(len(image)))
        filters.append(labels + f"concat=n={len(image)}:v=1:a=0,subtitles=captions.srt:force_style='FontSize=20,Outline=2,MarginV=55'[out]")
        args += ["-filter_complex", ";".join(filters), "-map", "[out]", "-map", f"{len(image)}:a",
                 "-t", str(round(duration, 3)), "-c:v", "libx264", "-preset", "veryfast",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-af", "loudnorm", "-movflags", "+faststart", str(out)]
        p = subprocess.run(args, cwd=folder, capture_output=True, text=True, timeout=1800)
        if p.returncode:
            raise RuntimeError(p.stderr[-2000:])
        return out
    if isinstance(image, (list, tuple)):
        image = image[0]
    # Use cwd and a fixed subtitle name to avoid Windows filter path escaping.
    args = [executable("ffmpeg"), "-y", "-loop", "1", "-i", str(Path(image).resolve()),
            "-i", str(Path(audio).resolve()), "-vf",
            "scale=1200:2134,zoompan=z='min(zoom+0.00015,1.08)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1080x1920:fps=24,subtitles=captions.srt:force_style='FontSize=20,Outline=2,MarginV=55'",
            "-t", str(round(duration, 3)), "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-af", "loudnorm", "-movflags", "+faststart", str(out)]
    p = subprocess.run(args, cwd=folder, capture_output=True, text=True, timeout=1800)
    if p.returncode:
        raise RuntimeError(p.stderr[-2000:])
    return out


def qc(video):
    try:
        probe = executable("ffprobe")
    except RuntimeError:
        # FFmpeg reports stream metadata on stderr even without ffprobe.
        p = subprocess.run([executable("ffmpeg"), "-i", str(video)], capture_output=True, text=True)
        import re
        size = re.search(r"Video:.*?\b(\d{3,5})x(\d{3,5})", p.stderr)
        if not size or tuple(map(int, size.groups())) != (1080, 1920) or "Audio:" not in p.stderr:
            raise ValueError("Invalid video streams")
        return {"passed": True, "method": "ffmpeg stream inspection", "captions": "estimated timing"}
    info = json.loads(run([probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]))
    streams = info["streams"]
    v = next(s for s in streams if s["codec_type"] == "video")
    if (v["width"], v["height"]) != (1080, 1920) or not any(s["codec_type"] == "audio" for s in streams):
        raise ValueError("Invalid video streams")
    return {"passed": True, "method": "ffprobe", "duration": info["format"]["duration"]}


def sample_frame(video, folder, seconds, name="qc-frame.png"):
    frame = Path(folder).resolve() / name
    run([executable("ffmpeg"), "-y", "-ss", str(max(0, seconds)), "-i", str(video),
         "-frames:v", "1", "-vf", "scale=540:960", str(frame)])
    if not frame.exists():
        raise RuntimeError("Frame extraction failed")
    return frame
