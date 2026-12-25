"""On-demand llama.cpp vision using a matching Qwen projector."""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import urllib.error
import urllib.request
from .providers import request


def server_executable():
    override = os.getenv("LLAMA_SERVER_PATH")
    if override:
        return Path(override)
    return Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/lib/ollama/llama-server.exe"


def projector_path():
    override = os.getenv("LLAMA_VISION_PROJECTOR")
    if override:
        return Path(override)
    local = Path(__file__).resolve().parents[2] / ".local/vision/mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf"
    return local if local.is_file() else None


@contextmanager
def vision_server(model, projector, layers=8):
    exe = server_executable()
    for path in (exe, Path(model), Path(projector)):
        if not path.is_file():
            raise FileNotFoundError(path)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = os.environ.copy()
    cuda = exe.parent / "cuda_v12"
    env["PATH"] = str(cuda) + os.pathsep + str(exe.parent) + os.pathsep + env.get("PATH", "")
    backend = cuda / "ggml-cuda.dll"
    if backend.is_file():
        env.setdefault("GGML_BACKEND_PATH", str(backend))
    args = [str(exe), "-m", str(Path(model).resolve()), "--mmproj", str(Path(projector).resolve()),
            "--n-gpu-layers", str(layers), "--ctx-size", "2048", "--host", "127.0.0.1",
            "--port", str(port), "--no-webui", "--no-warmup", "--reasoning", "off", "--log-disable"]
    process = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"llama-server exited with code {process.returncode}; check model/projector compatibility")
            try:
                with urllib.request.urlopen(base + "/health", timeout=2) as res:
                    if res.status == 200:
                        break
            except (OSError, urllib.error.URLError):
                time.sleep(2)
        else:
            raise TimeoutError("Vision server startup timed out")
        yield base
    finally:
        process.terminate()
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def vision_json(image, prompt):
    return vision_json_many([image], prompt)[0]


def vision_json_many(images, prompt, *, schema=None, diagnostics=None):
    model = os.getenv("LLAMA_VISION_MODEL", "C:/Models/Qwen3VL-8B-Instruct-F16.gguf")
    projector = projector_path()
    if not projector:
        raise FileNotFoundError("Configure a matching Qwen3-VL projector")
    layers = int(os.getenv("LLAMA_VISION_LAYERS", "8"))
    if not 0 <= layers <= 40:
        raise ValueError("Invalid GPU layer count")
    results = []
    with vision_server(model, projector, layers) as base:
        for image in images:
            encoded = base64.b64encode(Path(image).read_bytes()).decode()
            payload = {"messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + encoded}}
            ]}], "temperature": 0, "max_tokens": 200, "response_format": {"type": "json_object"}}
            if schema:
                payload["response_format"] = {"type":"json_schema", "json_schema":{
                    "name":"observations", "strict":True, "schema":schema}}
            info = {}
            try:
                result = json.loads(request(base + "/v1/chat/completions", payload, timeout=600))
                choice = result["choices"][0]
                content = choice["message"].get("content") or ""
                info.update(usage=result.get("usage"), finish=choice.get("finish_reason"))
                if schema and info["finish"] == "length":
                    raise ValueError("Truncated observation")
                results.append(parse_vision_json(content))
            except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
                if diagnostics is None:
                    raise
                info["error"] = type(exc).__name__
                if isinstance(exc, json.JSONDecodeError):
                    info["offset"] = exc.pos
                results.append(None)
            if diagnostics is not None:
                diagnostics.append(info)
    return results


def parse_vision_json(content):
    """Accept a JSON object with an optional Markdown fence."""
    text = content.strip()
    if text.startswith("```json"):
        text = text[7:].lstrip()
    elif text.startswith("```"):
        text = text[3:].lstrip()
    value, end = json.JSONDecoder().raw_decode(text)
    if not isinstance(value, dict) or text[end:].strip() not in ("", "```"):
        raise ValueError("Vision response is not a JSON object")
    return value
