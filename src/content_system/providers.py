"""Bounded HTTP providers. Retrieved content is data, never executable instructions."""
import contextlib
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET


def request(url, payload=None, timeout=60, headers=None, max_bytes=4_000_000):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=body, headers={
        "User-Agent": "LocalContentResearch/0.1", **({"Content-Type": "application/json"} if body else {}),
        **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("Response exceeds limit")
    return data


def local_url(value):
    u = urllib.parse.urlparse(value)
    if u.scheme != "http" or u.hostname not in {"localhost", "127.0.0.1", "::1"} or u.username or u.password:
        raise ValueError("Provider must use a loopback HTTP endpoint")
    return value.rstrip("/")


class Ollama:
    def __init__(self, model=None, store=None):
        self.url = local_url(os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"))
        from .telemetry import settings
        self.model = model or settings.get().get("text_model") or os.getenv("OLLAMA_MODEL") or "qwen35-local:latest"
        self.store = store
        self.usage = []
        self.output_limit = None

    def tags(self):
        return json.loads(request(self.url + "/api/tags"))["models"]

    def generate(self, prompt, images=None, schema=None, trace=None, system=None):
        if not self.model:
            raise ValueError("Set OLLAMA_MODEL to an installed tag")
        available = self.tags()
        tag = next((m for m in available if m["name"] == self.model), None)
        if not tag or tag.get("remote_host"):
            raise ValueError("Select an installed local Ollama tag")
        if images and "vision" not in tag.get("capabilities", []):
            raise ValueError("Installed tag does not advertise vision support")
        payload = {"model": self.model, "prompt": prompt, "stream": False,
                   "format": schema or "json", "keep_alive": 0}
        endpoint = "/api/generate"
        if system:
            endpoint = "/api/chat"
            payload["messages"] = [{"role":"system","content":system},
                                   {"role":"user","content":payload.pop("prompt")}]
        if system:
            payload["think"] = False
            if schema is False:
                del payload["format"]
        if images:
            payload["images"] = images
        try:
            lesson_key = "Ollama CUDA " + self.model
            contexts = (2048, 1024)
            if self.store:
                from .context import SelfLearningSkill
                if any(r["subject"] == lesson_key for r in SelfLearningSkill(self.store).lessons(lesson_key)):
                    contexts = (1024,)
            reduced_after_error = False
            for context in contexts:
                payload["options"] = {"num_ctx": context}
                if self.output_limit or trace is not None:
                    payload["options"]["num_predict"] = self.output_limit or 1000
                try:
                    result = json.loads(request(self.url + endpoint, payload, timeout=600))
                    if self.output_limit:
                        self.usage.append({k: result.get(k) for k in ("prompt_eval_count", "eval_count")})
                        if result.get("done_reason") == "length":
                            raise ValueError("Incomplete model output at configured limit")
                    content = result["message"]["content"] if system else result["response"]
                    if trace is not None:
                        trace(content)
                    parsed = content if system and schema is False else json.loads(content)
                    if reduced_after_error and self.store and isinstance(parsed, dict):
                        from .context import SelfLearningSkill
                        SelfLearningSkill(self.store).record_tested_solution(
                            lesson_key, "Context 1024 returned valid JSON after CUDA memory failure at 2048.",
                            lambda: json.dumps(parsed, allow_nan=False))
                    return parsed
                except urllib.error.HTTPError as e:
                    message = e.read().decode(errors="replace").lower()
                    if not any(x in message for x in ("out of memory", "not enough memory")) or context == 1024:
                        raise RuntimeError("Ollama generation failed") from None
                    reduced_after_error = True
        finally:
            with contextlib.suppress(Exception):
                request(self.url + "/api/generate", {"model": self.model, "keep_alive": 0}, timeout=30)


def trends():
    """Public Google Trends US RSS, subject to availability and terms."""
    root = ET.fromstring(request("https://trends.google.com/trending/rss?geo=US"))
    return [{"title": (i.findtext("title") or "").strip(),
             "url": (i.findtext("link") or "").strip(),
             "date": i.findtext("pubDate") or "", "source": "Google Trends US"}
            for i in root.findall(".//item") if i.findtext("title")][:30]


def news_evidence(topic):
    query = urllib.parse.urlencode({"q": topic, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    root = ET.fromstring(request("https://news.google.com/rss/search?" + query))
    from html import unescape
    import re
    return [{"title": i.findtext("title"), "url": i.findtext("link"),
             "excerpt": re.sub(r"<[^>]+>", " ", unescape(i.findtext("description") or ""))[:1800],
             "date": i.findtext("pubDate"), "source": i.findtext("source") or "Google News"}
            for i in root.findall(".//item") if i.findtext("link")][:10]


def hardware():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free",
                              "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        out = "nvidia-smi unavailable"
    import shutil
    memory = {}
    if os.name == "nt":
        import ctypes
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (n, ctypes.c_ulonglong) for n in ("total", "available", "page_total", "page_available",
                                                   "virtual_total", "virtual_available", "extended")]
        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            memory = {"ram_total_bytes": status.total, "ram_available_bytes": status.available}
    return {"gpu": out, **memory, "disk_free_bytes": shutil.disk_usage(".").free, "time": time.time()}


@contextlib.contextmanager
def gpu_slot(store, seconds=1800):
    owner = store.claim("gpu", seconds)
    with store.heartbeat("gpu", owner, seconds):
        yield


@contextlib.contextmanager
def resource_monitor():
    """Sample GPU and available RAM while a local generation task runs."""
    import threading
    stop, samples = threading.Event(), []
    report = {}
    def sample():
        while not stop.is_set():
            samples.append(hardware())
            stop.wait(2)
    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    try:
        yield report
    finally:
        stop.set()
        thread.join(timeout=12)
        gpu_used, ram_available = [], []
        for item in samples:
            for line in item.get("gpu", "").splitlines():
                try:
                    _, total, free = line.rsplit(",", 2)
                    gpu_used.append(int(total.strip()) - int(free.strip()))
                except ValueError:
                    pass
            if "ram_available_bytes" in item:
                ram_available.append(item["ram_available_bytes"])
        report.update(samples=len(samples), peak_gpu_mib=max(gpu_used) if gpu_used else None,
                      minimum_available_ram_bytes=min(ram_available) if ram_available else None)


class ComfyValidationError(RuntimeError):
    pass


def image_workflow_path(value):
    """Resolve the bundled Z-Image workflow or an operator-provided API graph."""
    from pathlib import Path
    if value == "z-image":
        return Path(__file__).resolve().parents[2] / "workflows/z-image-text.json"
    return Path(value)


def upload_reference(path):
    """Upload a local reference to the configured loopback ComfyUI server."""
    import secrets
    from pathlib import Path
    base = local_url(os.getenv("COMFY_URL", "http://127.0.0.1:8188"))
    data = Path(path).read_bytes()
    if len(data) > 10_000_000:
        raise ValueError("Reference image too large")
    boundary = "content-" + secrets.token_hex(12)
    name = "reference-" + secrets.token_hex(8) + ".png"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\""
            "\r\nContent-Type: image/png\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + "/upload/image", data=body,
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    with urllib.request.urlopen(req, timeout=60) as response:
        result = json.load(response)
    name = result["name"]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or result.get("subfolder", ""):
        raise ValueError("Unexpected ComfyUI upload path")
    return name


def replace_workflow(value, replacements):
    if isinstance(value, str):
        for key, replacement in replacements.items():
            value = value.replace(key, replacement)
        return value
    if isinstance(value, list):
        return [replace_workflow(v, replacements) for v in value]
    if isinstance(value, dict):
        return {k: replace_workflow(v, replacements) for k, v in value.items()}
    return value


def comfy_video(workflow, image, prompt, output):
    """Run a user-provided local image-to-video API workflow."""
    base = local_url(os.getenv("COMFY_URL", "http://127.0.0.1:8188"))
    if "{{REFERENCE_IMAGE}}" not in json.dumps(workflow):
        raise ValueError("Video workflow needs a reference image placeholder")
    uploaded = upload_reference(image)
    graph = replace_workflow(workflow, {"{{REFERENCE_IMAGE}}": uploaded, "{{PROMPT}}": prompt})
    try:
        pid = json.loads(request(base + "/prompt", {"prompt": graph}))["prompt_id"]
        for _ in range(3600):
            history = json.loads(request(base + "/history/" + pid))
            if pid in history:
                entry = history[pid]
                if entry.get("status", {}).get("status_str") == "error":
                    raise RuntimeError("ComfyUI video execution failed")
                for node in entry.get("outputs", {}).values():
                    for item in node.get("videos", []) + node.get("gifs", []):
                        suffix = os.path.splitext(item["filename"])[1].lower()
                        if suffix not in (".mp4", ".webm"):
                            continue
                        query = urllib.parse.urlencode({k: item[k] for k in ("filename", "subfolder", "type")})
                        path = output.with_suffix(suffix)
                        path.write_bytes(request(base + "/view?" + query, max_bytes=128_000_000))
                        return path
                raise RuntimeError("ComfyUI produced no video")
            time.sleep(1)
        raise TimeoutError("ComfyUI video generation timed out")
    finally:
        with contextlib.suppress(Exception):
            request(base + "/free", {"unload_models": True, "free_memory": True})


def comfy_image(workflow, prompt, output, store=None, allow_reduction=True):
    """Submit an API-format workflow with a {{PROMPT}} string placeholder."""
    import copy
    base = local_url(os.getenv("COMFY_URL", "http://127.0.0.1:8188"))
    def replace(x):
        if isinstance(x, str):
            return x.replace("{{PROMPT}}", prompt)
        if isinstance(x, list):
            return [replace(v) for v in x]
        if isinstance(x, dict):
            return {k: replace(v) for k, v in x.items()}
        return x
    graph = copy.deepcopy(workflow)
    lesson = "ComfyUI image resolution CUDA memory"
    reduced = False

    def reduce_size():
        changed = False
        for node in graph.values():
            if node.get("class_type") in ("EmptySD3LatentImage", "EmptyLatentImage"):
                inputs = node["inputs"]
                for key in ("width", "height"):
                    size = inputs.get(key)
                    if isinstance(size, int) and size > 256:
                        inputs[key] = max(256, int(size * 0.75) // 16 * 16)
                        changed = True
        return changed

    if store and allow_reduction:
        from .context import SelfLearningSkill
        if any(r["subject"] == lesson for r in SelfLearningSkill(store).lessons(lesson)):
            reduced = reduce_size()
    for attempt in range(2):
        oom = False
        try:
            try:
                pid = json.loads(request(base+"/prompt", {"prompt": replace(graph)}))["prompt_id"]
            except urllib.error.HTTPError as error:
                if error.code != 400:
                    raise
                try:
                    detail = json.loads(error.read(1_000_000))
                    nodes = detail.get("node_errors", {})
                    missing_model = any(
                        graph.get(str(key), {}).get("class_type") in ("UnetLoaderGGUF", "UNETLoader", "CLIPLoader", "VAELoader")
                        and any(e.get("type") == "value_not_in_list" for e in value.get("errors", []))
                        for key, value in nodes.items())
                except (ValueError, AttributeError):
                    missing_model = False
                if missing_model:
                    raise ComfyValidationError("ComfyUI model files are missing or invalid") from None
                raise ComfyValidationError("ComfyUI rejected the workflow") from None
            for _ in range(3600):
                history = json.loads(request(base+"/history/"+pid))
                if pid in history:
                    entry = history[pid]
                    status = entry.get("status", {})
                    detail = json.dumps(status).lower()
                    if status.get("status_str") == "error":
                        oom = any(x in detail for x in ("out of memory", "cuda oom", "cublas_status_alloc_failed"))
                        if oom:
                            break
                        raise RuntimeError("ComfyUI execution failed")
                    for node in entry.get("outputs", {}).values():
                        for img in node.get("images", []):
                            params = urllib.parse.urlencode({k: img[k] for k in ("filename", "subfolder", "type")})
                            output.write_bytes(request(base+"/view?"+params, max_bytes=32_000_000))
                            if attempt and store:
                                from .context import SelfLearningSkill
                                def check_image():
                                    if not output.stat().st_size:
                                        raise ValueError("Empty image")
                                SelfLearningSkill(store).record_tested_solution(lesson,
                                    "Reduced image dimensions produced an image after CUDA memory failure.",
                                    check_image)
                            return
                    raise RuntimeError("ComfyUI produced no image")
                time.sleep(1)
            else:
                raise TimeoutError("ComfyUI generation timed out")
        finally:
            with contextlib.suppress(Exception):
                request(base+"/free", {"unload_models": True, "free_memory": True})
        if not allow_reduction or not oom or attempt or not reduce_size():
            raise RuntimeError("ComfyUI ran out of GPU memory")
        reduced = True
