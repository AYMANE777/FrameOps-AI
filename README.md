# FrameOps-AI

**Local-first AI content research and production platform.**

FrameOps-AI combines research, story and scene planning, a Windows-first local dashboard, visual production workflows, voiceover integration, captions, quality checks and human approval. It is an experimental system, not a guaranteed fully autonomous video factory.

## Features

- Research and source review; story and storyboard planning.
- Local Ollama/Qwen integration and optional ComfyUI workflows.
- Procedural illustration, WebGL animation adapters and FFmpeg assembly.
- Local job state, bounded recovery, artifact review and approval invalidation.
- Optional Telegram review and YouTube publishing. Publishing is disabled by default.
- No model weights, private job data, account details or runtime databases are included. Only the selected demonstration media below is published.

## Production output / proof of work

These are actual output artifacts from the local FrameOps development pipeline, not mockups or stock footage. The original full-resolution videos are provided alongside lightweight, silent GIF previews.

| **Mia — The Backward Clock** | **Noor — Actor Motion / Rig Test** |
| :---: | :---: |
| [![Animated Mia preview](docs/proof/mia-preview.gif)](docs/proof/Mia-Backward-Clock-Proof.mp4) | [![Animated Noor preview](docs/proof/noor-preview.gif)](docs/proof/Noor-Silent-Rig-Preview.mp4) |
| [Watch full 1080p video (MP4)](docs/proof/Mia-Backward-Clock-Proof.mp4) | [Watch full rig motion (MP4)](docs/proof/Noor-Silent-Rig-Preview.mp4) |
| Story-driven animated short · 12.81 s · 1080×1920 · 24 fps · narration and captions | Character rig preview · 4.00 s · 1080×1920 · 24 fps · silent |

### Scene and mechanism validation

<img src="docs/proof/mia-still-1.jpg" width="210" alt="Mia beside the clock in the rendered workshop"> <img src="docs/proof/mia-still-2.jpg" width="210" alt="Close-up of clock hands"> <img src="docs/proof/mia-still-4.jpg" width="210" alt="Exposed clock gear mechanism">

Mia demonstrates story-specific character and environment design, camera framing, clock-hand motion, a mechanism reveal, and timed captions. The saved stream QC reported **passed**, 306 frames, 15 phrase cues, and approximately 14.7 ms audio/video duration difference. This is stream/timing evidence; visual fidelity and physical contact still require human review.

[All five scene stills and subtitle file](docs/proof) · [Caption cues](docs/proof/mia-captions.srt) · [Verified media metadata](docs/proof/output-metadata.json)

### Character consistency and motion

![Noor rig expression and pose contact sheet](docs/proof/noor-contact-sheet.jpg)

Noor demonstrates a consistent character across pose and expression changes, with a prop and a fixed environment. The original motion video and three inspection stills are included as evidence, rather than claiming an unevaluated animation benchmark.

These samples were rendered in the original local development environment. Reproducing the optional renderer requires its separately authorized local dependencies (see setup below).

## Architecture

```text
Research -> Story / shot planning -> Scene & asset production
                                      -> Voiceover / captions
                                      -> Assembly & quality checks
                                      -> Human review -> Optional publishing
```

Python orchestrates jobs and a loopback-only dashboard. Local integrations are configured separately.

## Setup (Windows / PowerShell)

Prerequisites: Python 3.11+, Windows, optional FFmpeg, Ollama, Chrome/Playwright, Node.js and ComfyUI depending on which renderer you use.

```powershell
git clone https://github.com/AYMANE777/FrameOps-AI.git
cd FrameOps-AI
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[media]"
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m content_system.cli --help
.\.venv\Scripts\python.exe -m content_system.cli dashboard
```

Open http://127.0.0.1:8765. Model downloads are not automatic. Install authorized model weights yourself, configure local model tags and paths, and consult `.env.example` for environment variable names. The application reads environment variables; do not commit an actual `.env`.

```powershell
$env:OLLAMA_URL = "http://127.0.0.1:11434"
$env:OLLAMA_MODEL = "your-local-model:latest"
$env:YOUTUBE_ENABLED = "false"
```

Use `config/Modelfile.*` as examples and change the model path before importing. The Windows-first defaults can be overridden where supported (`Z_IMAGE_MODEL_DIR`, `LLAMA_VISION_MODEL`, `QWEN_TTS_MODEL`, `CHROME_PATH`).

### Optional 3D kit

The third-party Cartoon Short Kit renderer itself is **not distributed** in this repository because its redistribution permission has not been established. The adapter is retained as an optional integration. If you have an independently authorized copy, place it locally in `vendor/cartoon-short-kit/` and run `python scripts/setup_kit.py` to fetch the separate pinned upstream dependencies. Review all applicable upstream terms first. The kit, studio, bridge and Stick 3D adapters require those assets; they are not functional out of the box in this public source release. Classic/non-kit paths remain available where their own dependencies are installed.

## Security and review

- Keep all tokens, Google OAuth credentials and model weights outside Git. Use private environment variables or the supported local credential store.
- Keep the dashboard on loopback; do not expose it to the public internet.
- Production, media and publishing depend on model/asset permissions. Review output and licenses before publication.
- Do not enable YouTube publishing until you have configured your own authorized account and reviewed the artifact.

## Tests

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_connections.py -v
```

See `tests/` for the wider suite. Media and optional renderer tests require local dependencies; this source snapshot does not bundle those assets. No claim of fresh end-to-end video or live-account testing is made.

## Third-party components

See `THIRD_PARTY.md` for integration provenance and requirements. This repository does not redistribute the third-party Cartoon Short Kit or the Lucide SVG sprites. External dependencies retain their own licenses.
