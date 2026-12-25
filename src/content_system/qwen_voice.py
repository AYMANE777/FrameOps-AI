"""Offline CustomVoice worker. Only the isolated Python process imports torch."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import wave

ENV = Path(__file__).resolve().parents[2] / ".local/qwen-tts"
PYTHON = ENV / "Scripts/python.exe"
MODEL = Path(os.getenv("QWEN_TTS_MODEL", "C:/Models/Qwen3-TTS-12Hz-1.7B-CustomVoice"))
REV = "0c0e3051f131929182e2c023b9537f8b1c68adfe"
VOICES = {"Qwen3-TTS Ryan (Stick 3D)": "Ryan", "Qwen3-TTS Aiden (Stick 3D)": "Aiden"}
STYLE = "Speak in natural conversational American English with genuine curiosity, brisk clear pacing and light emphasis. Avoid a commercial announcer tone."


def ready():
    return all(p.is_file() for p in (PYTHON, ENV/"verified-manifest.json",
        MODEL/"model.safetensors", MODEL/"speech_tokenizer/model.safetensors"))


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate(lines, speaker):
    if speaker not in VOICES.values() or not isinstance(lines, list) or not 1 <= len(lines) <= 40:
        raise ValueError("Invalid Qwen3-TTS batch")
    if any(not isinstance(t, str) or not t.strip() or len(t)>360 or len(t.split())>48 for t in lines):
        raise ValueError("Qwen3-TTS phrase outside supported bounds")


def render(lines, speaker, tmp, cache):
    validate(lines, speaker)
    cache.mkdir(parents=True, exist_ok=True)
    missing = {}
    outputs = []
    for i, text in enumerate(lines):
        key = hashlib.sha256(json.dumps([REV, STYLE, speaker, text, 1]).encode()).hexdigest()
        path = cache/(key+".wav")
        check = path.with_suffix(".sha256")
        if not (path.exists() and check.exists() and digest(path)==check.read_text()):
            missing[key] = text
        outputs.append((path, tmp/f"{i:04}.wav"))
    if missing:
        request = tmp/"request.json"
        request.write_text(json.dumps([speaker, list(missing.values())]),encoding="utf8")
        subprocess.run([str(PYTHON), "-I", "-B", str(Path(__file__).resolve()), str(request.resolve())],
                       check=True, timeout=120+80*len(missing))
        for i, key in enumerate(missing):
            source = tmp/f"take-{i}.wav"
            with wave.open(str(source)) as f:
                if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (24000,1,2) or not 0 < f.getnframes() < 720000:
                    raise ValueError("Invalid Qwen3-TTS audio")
            path = cache/(key+".wav")
            source.replace(path)
            path.with_suffix(".sha256").write_text(digest(path))
    for path, dest in outputs:
        shutil.copyfile(path, dest)


def worker(request):
    speaker, lines = json.loads(request.read_text(encoding="utf8"))
    validate(lines, speaker)
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1")
    import soundfile as sf
    import torch
    from qwen_tts import Qwen3TTSModel
    if json.loads((ENV/"verified-manifest.json").read_text())["sha"] != REV:
        raise ValueError("Unexpected model revision")
    model = Qwen3TTSModel.from_pretrained(str(MODEL),device_map="cuda:0",dtype=torch.bfloat16,
                                          attn_implementation="sdpa",local_files_only=True)
    with torch.inference_mode():
        for i, text in enumerate(lines):
            waves, rate = model.generate_custom_voice(text=text,language="English",speaker=speaker,
                                                      instruct=STYLE,max_new_tokens=384)
            sf.write(request.parent/f"take-{i}.wav",waves[0],rate)


if __name__ == "__main__":
    import sys
    worker(Path(sys.argv[1]))
