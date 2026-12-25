"""Original cartoon production using the existing job and approval state machine."""
from .telemetry import tracked, settings as production
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import time
import wave

from . import media
from .providers import Ollama, comfy_image, comfy_video, gpu_slot, upload_reference, replace_workflow, resource_monitor
from .store import digest

MODE = "CARTOON_STORY_MODE"
COLORS = {"teal": "#39b8ad", "orange": "#ed873e", "purple": "#936ad3",
          "yellow": "#f2cb4e", "blue": "#5395df", "pink": "#e878a4"}
SHAPES = ("round", "oval", "square")
SCENE_FIELDS = ("location", "action", "camera", "visual", "dialogue", "narration", "sound")

def obj(properties):
    return {"type": "object", "properties": properties, "required": list(properties)}

def string():
    return {"type": "string"}

CHAR_SCHEMA = obj({"name": string(), "personality": string(), "appearance": string(),
                   "clothing": string(), "color": {"type": "string", "enum": list(COLORS)},
                   "accent": {"type": "string", "enum": list(COLORS)},
                   "shape": {"type": "string", "enum": list(SHAPES)},
                   "face": string(), "voice": string()})
SCENE_SCHEMA = obj({"id": string(), "duration": {"type": "number"},
                    "characters": {"type": "array", "items": string()},
                    "speaker": string(),
                    **{k: string() for k in SCENE_FIELDS}})
STORY_SCHEMA = obj({"title": string(), "hook": string(),
                    "characters": {"type": "array", "minItems": 1, "maxItems": 3, "items": CHAR_SCHEMA},
                    "scenes": {"type": "array", "minItems": 6, "maxItems": 10, "items": SCENE_SCHEMA}})

def validate_story(story):
    if not isinstance(story, dict) or not isinstance(story.get("title"), str) or not story["title"].strip():
        raise ValueError("Cartoon title required")
    if len(story["title"]) > 100 or not isinstance(story.get("hook"), str) or not story["hook"].strip():
        raise ValueError("Cartoon hook required")
    chars = story.get("characters")
    scenes = story.get("scenes")
    if not isinstance(chars, list) or not 1 <= len(chars) <= 3:
        raise ValueError("One to three characters required")
    names = set()
    for c in chars:
        if not isinstance(c, dict) or any(not isinstance(c.get(k), str) or not c[k].strip()
                                          for k in CHAR_SCHEMA["required"]):
            raise ValueError("Incomplete character")
        if c["color"] not in COLORS or c["accent"] not in COLORS or c["shape"] not in SHAPES:
            raise ValueError("Invalid character design")
        name = c["name"].strip().casefold()
        if name in names or len(name) > 60:
            raise ValueError("Invalid character name")
        names.add(name)
    if not isinstance(scenes, list) or not 6 <= len(scenes) <= 10:
        raise ValueError("Six to ten scenes required")
    ids = set()
    for s in scenes:
        if not isinstance(s, dict) or any(not isinstance(s.get(k), str) for k in SCENE_FIELDS):
            raise ValueError("Incomplete scene")
        if not isinstance(s.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", s["id"]) or s["id"] in ids:
            raise ValueError("Invalid scene ID")
        ids.add(s["id"])
        if type(s.get("duration")) not in (float, int) or not 1 <= s["duration"] <= 20:
            raise ValueError("Invalid scene duration")
        if not isinstance(s.get("characters"), list) or not s["characters"] or any(
                not isinstance(n, str) or n.casefold() not in names for n in s["characters"]):
            raise ValueError("Unknown scene character")
        if not (s["narration"].strip() or s["dialogue"].strip()):
            raise ValueError("Scene speech required")
        if s["dialogue"].strip() and s.get("speaker", "").casefold() not in {n.casefold() for n in s["characters"]}:
            raise ValueError("Dialogue speaker must appear in the scene")
    if not 30 <= sum(s["duration"] for s in scenes) <= 60:
        raise ValueError("Storyboard must span 30–60 seconds")
    return story

class CartoonStore:
    def __init__(self, store):
        self.store = store
        self.db = store.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS cartoon_characters(
          id TEXT PRIMARY KEY, name_key TEXT UNIQUE NOT NULL, profile TEXT NOT NULL,
          reference TEXT NOT NULL, reference_hash TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS cartoon_episodes(
          job TEXT NOT NULL, character TEXT NOT NULL, PRIMARY KEY(job,character));
        CREATE TABLE IF NOT EXISTS cartoon_scenes(
          job TEXT NOT NULL, scene TEXT NOT NULL, fingerprint TEXT NOT NULL,
          path TEXT NOT NULL, sha TEXT NOT NULL, metadata TEXT NOT NULL, PRIMARY KEY(job,scene));
        CREATE TABLE IF NOT EXISTS cartoon_clips(
          job TEXT NOT NULL, scene TEXT NOT NULL, fingerprint TEXT NOT NULL,
          path TEXT NOT NULL, sha TEXT NOT NULL, PRIMARY KEY(job,scene));
        """)

    def find_character(self, name):
        row = self.db.execute("SELECT * FROM cartoon_characters WHERE name_key=?",
                              (name.strip().casefold(),)).fetchone()
        if row:
            result = dict(row)
            result["profile"] = json.loads(result["profile"])
            return result
        return None

    def character(self, profile, root):
        existing = self.find_character(profile["name"])
        if existing:
            if not Path(existing["reference"]).is_file() or digest(existing["reference"]) != existing["reference_hash"]:
                raise ValueError("Character reference missing or changed")
            return existing
        import uuid
        cid = uuid.uuid4().hex
        folder = Path(root).resolve() / "characters" / cid
        folder.mkdir(parents=True, exist_ok=True)
        reference = draw_character_reference(profile, folder / "reference.png")
        with self.db:
            self.db.execute("INSERT INTO cartoon_characters VALUES(?,?,?,?,?,?)",
                            (cid, profile["name"].strip().casefold(), json.dumps(profile),
                             str(reference), digest(reference), time.time()))
        return self.find_character(profile["name"])

    def link(self, job, characters):
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO cartoon_episodes VALUES(?,?)",
                                [(job, c["id"]) for c in characters])

    def scene(self, job, sid, fingerprint):
        row = self.db.execute("SELECT * FROM cartoon_scenes WHERE job=? AND scene=?", (job, sid)).fetchone()
        if row and row["fingerprint"] == fingerprint:
            p = Path(row["path"])
            if p.is_file() and digest(p) == row["sha"]:
                return p
        return None

    def save_scene(self, job, sid, fingerprint, path, metadata):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO cartoon_scenes VALUES(?,?,?,?,?,?)",
                            (job, sid, fingerprint, str(Path(path).resolve()), digest(path), json.dumps(metadata)))

    def invalidate(self, job, sid):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            j = self.store.get(job)
            if j["data"].get("mode") != MODE or j["state"] not in (
                    "STORYBOARDED", "ASSETS_READY", "RENDERED", "QC_PASSED", "AWAITING_APPROVAL"):
                raise ValueError("Scene regeneration is unavailable in this state")
            if sid not in {s["id"] for s in j["data"].get("story", {}).get("scenes", [])}:
                raise ValueError("Unknown scene")
            self.db.execute("DELETE FROM cartoon_scenes WHERE job=? AND scene=?", (job, sid))
            self.db.execute("DELETE FROM cartoon_clips WHERE job=? AND scene=?", (job, sid))
            self.db.execute("DELETE FROM approval_tokens WHERE job=?", (job,))
            data = {k: v for k, v in j["data"].items() if k not in
                    ("images", "voice", "duration", "alignment", "qc", "scene_timings", "kit_manifest")}
            versions = data.get("scene_versions", {})
            versions[sid] = versions.get(sid, 0) + 1
            data["scene_versions"] = versions
            self.db.execute("UPDATE jobs SET state='STORYBOARDED',data=?,artifact=NULL,hash=NULL,"
                            "approved_hash=NULL,expires=NULL,approver=NULL,attempts=0,updated=? WHERE id=?",
                            (json.dumps(data), time.time(), job))
            self.store.event(job, "SCENE_REGENERATION", sid)

class CartoonStoryWriter:
    @tracked
    def write_bridge(self, idea, store, duration):
        from .kit import BEATS, bridge_story, validate_lines
        prompt = (f"Write an original English fictional short about {idea}. One continuous story. "
                  "Varro is the Roman guard. Write one vivid spoken sentence of 10 to 12 words per shot. "
                  "No dialogue, markup or stage directions. Start with a mystery. "
                  "Tell the tale as a storyteller, past tense. Explain why each event matters. Daylight throughout. Only wood rots here, never stone. Follow this plot in order. "
                  "The helmet inscription reads THE BRIDGE IS NOT SAFE. "
                  "hook: ask what the river told him. refuse: why he stopped a traveler. "
                  "collapse: years pass, empire falls. crazy: villagers tease him. "
                  "workers: workers remove his helmet. inside: they read his carved warning. "
                  "shock: they understand his sacrifice. under: twist, the whisper came from rotten beams. "
                  "Invent fresh spoken prose, 85 to 100 words across all eight sentences.")
        with gpu_slot(store):
            for attempt in range(2):
                lines = Ollama(store=store).generate(prompt, schema=obj({k: dict(string(), minLength=55, maxLength=80) for k in BEATS}))
                try:
                    validate_lines(lines)
                    break
                except ValueError as error:
                    if attempt:
                        raise
                    prompt += f" Rewrite. {error}. Avoid camera terms and night imagery."
        story = bridge_story()
        for scene in story["scenes"]:
            line = lines[scene["camera"]]
            scene.update(narration=line, duration=duration/len(BEATS))
        story.update(title=idea[:100], hook=lines["hook"])
        return validate_story(story)

    @tracked
    def write(self, idea, store, duration):
        prompt = (f"Create an original fictional cartoon short in English about {idea}. "
                  f"Target {duration} seconds, 6–10 scenes, 30–60 seconds total. "
                  "Start with a compelling hook in the first 2 seconds. Include a clear conflict, climax and ending. "
                  "Each scene needs id, duration, location, characters (names), action, camera, visual, "
                  "dialogue, narration and sound. Use 1–3 original characters, avoid existing franchises. "
                  "Character color and accent must be from teal, orange, purple, yellow, blue, pink. "
                  "Shape must be round, oval or square. Voice describes an original voice. "
                  "Use names exactly as listed in characters. Set speaker to the dialogue character's name, "
                  "or an empty string for no dialogue. Use scene IDs shot-1, shot-2, and so on. "
                  "Use about 85–115 spoken words total. Return the requested JSON.")
        with gpu_slot(store):
            story = Ollama(store=store).generate(prompt, schema=STORY_SCHEMA)
        # IDs are local identifiers, so assign them deterministically.
        scenes = story.get("scenes", [])
        for i, scene in enumerate(scenes, 1):
            scene["id"] = f"shot-{i}"
            scene["duration"] = duration / len(scenes)
        return validate_story(story)

class CharacterDesigner:
    @tracked
    def select(self, story, memory, root):
        return [memory.character(c, root) for c in story["characters"]]

class StoryboardAgent:
    @tracked
    def build(self, story, characters):
        profiles = {c["profile"]["name"].casefold(): c for c in characters}
        scenes = []
        for s in story["scenes"]:
            refs = [profiles[n.casefold()] for n in s["characters"]]
            descriptions = [character_prompt(c["profile"]) for c in refs]
            prompt = ("Original 2D cartoon, vertical 9:16, clean bold outlines, consistent character design. "
                      + "; ".join(descriptions) + f". Location: {s['location']}. Action: {s['action']}. "
                      f"Camera: {s['camera']}. Visual: {s['visual']}. No text or watermark.")
            scenes.append(dict(s, prompt=prompt, character_ids=[c["id"] for c in refs]))
        return scenes

def character_prompt(c):
    return (f"{c['name']}, {c['appearance']}, {c['shape']} shape, {c['color']} body, "
            f"{c['accent']} accents, {c['clothing']}, {c['face']}")

def draw_character(draw, c, x, y, scale=1):
    def box(a, b, d, e):
        return tuple(round(v) for v in (x+a*scale, y+b*scale, x+d*scale, y+e*scale))
    color, accent = COLORS[c["color"]], COLORS[c["accent"]]
    ink = "#243044"
    draw.ellipse(box(-105, 120, 105, 152), fill="#456073")
    draw.line(box(-58, 85, -75, 130), fill=ink, width=max(2, int(15*scale)))
    draw.line(box(58, 85, 75, 130), fill=ink, width=max(2, int(15*scale)))
    draw.line(box(-85, 10, -125, 55), fill=ink, width=max(2, int(14*scale)))
    draw.line(box(85, 10, 125, 55), fill=ink, width=max(2, int(14*scale)))
    body = box(-100, -105, 100, 105 if c["shape"] != "oval" else 125)
    if c["shape"] == "square":
        draw.rounded_rectangle(body, radius=int(30*scale), fill=color, outline=ink, width=max(2, int(6*scale)))
    else:
        draw.ellipse(body, fill=color, outline=ink, width=max(2, int(6*scale)))
    draw.rounded_rectangle(box(-75, 52, 75, 82), radius=int(12*scale), fill=accent, outline=ink)
    appearance = (c["appearance"] + " " + c["face"]).lower()
    if "antenna" in appearance:
        draw.line(box(0, -100, 0, -145), fill=ink, width=max(2, int(5*scale)))
        draw.ellipse(box(-13, -160, 13, -134), fill=accent, outline=ink)
    if "ear" in appearance or "horn" in appearance:
        for side in (-1, 1):
            points = [(x+side*a*scale, y+b*scale) for a, b in ((45, -85), (83, -140), (93, -65))]
            draw.polygon(points, fill=accent, outline=ink)
    for ex in (-38, 38):
        draw.ellipse(box(ex-18, -55, ex+18, -13), fill="white", outline=ink)
        draw.ellipse(box(ex-7, -43, ex+7, -20), fill=ink)
    draw.arc(box(-28, -12, 28, 30), 10, 170, fill=ink, width=max(2, int(5*scale)))
    draw.ellipse(box(-77, 0, -48, 15), fill=accent)
    draw.ellipse(box(48, 0, 77, 15), fill=accent)

def draw_character_reference(profile, path):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (576, 1024), "#e8f2ef")
    draw_character(ImageDraw.Draw(im), profile, 288, 480, 1.7)
    im.save(path)
    return path

def draw_scene(scene, profiles, index, path, version=0):
    from PIL import Image, ImageDraw
    if scene.get("demo_art"):
        return draw_meadow_scene(scene, profiles, path, version)
    im = Image.new("RGB", (576, 1024), "#b5e4e8")
    d = ImageDraw.Draw(im)
    text = " ".join(scene.get(k, "") for k in ("location", "action", "visual")).lower()
    night = any(k in text for k in ("space", "night", "moon", "stars"))
    water = any(k in text for k in ("ocean", "river", "sea", "rain", "water"))
    for y in range(1024):
        t = min(1, y/650)
        rgb = (int(31+55*t), int(39+65*t), int(85+65*t)) if night else (
            int(116+96*t), int(193+38*t), int(215+15*t))
        d.line((0, y, 576, y), fill=rgb)
    d.ellipse((400, 85, 490, 175), fill="#f9e7a1")
    d.polygon([(0, 535), (100, 400), (220, 500), (380, 380), (576, 510), (576, 730), (0, 730)],
              fill="#78a5a7")
    d.rectangle((0, 630, 576, 1024), fill="#6cb9c8" if water else "#95c78d")
    if water:
        for n in range(16):
            x, y = (n*79) % 560, 650+(n*43) % 350
            d.arc((x, y, x+32, y+10), 180, 350, fill="#b9e8df", width=3)
    else:
        for n in range(24):
            x, y = (n*83) % 570, 670+(n*47) % 340
            d.line((x, y, x+5, y-10), fill="#578961", width=3)
            if n % 4 == 0:
                d.ellipse((x-4, y-15, x+7, y-4), fill="#f0a0a0")
    if "door" in text:
        d.rounded_rectangle((345, 450, 490, 700), 55, fill="#b9794d", outline="#344557", width=6)
        d.ellipse((454, 585, 473, 604), fill="#f4d96f")
    elif "tree" in text or "forest" in text:
        d.rectangle((420, 430, 448, 690), fill="#886548")
        for x, y in ((395, 420), (445, 385), (475, 440)):
            d.ellipse((x-55, y-55, x+55, y+55), fill="#579b72", outline="#427658", width=3)
    elif "light" in text or "lantern" in text:
        d.line((445, 520, 445, 700), fill="#68554c", width=10)
        d.rounded_rectangle((417, 495, 473, 558), 12, fill="#ffdc73", outline="#68554c", width=5)
    else:
        d.polygon([(406, 690), (440, 635), (477, 690)], fill="#a991bb", outline="#344557")
    for n, profile in enumerate(profiles):
        px = (185 + index % 38 if len(profiles) == 1 else 576*(n+1)/(len(profiles)+1))
        y = 530 if any(k in text for k in ("float", "fly", "flying")) else 660
        draw_character(d, profile, px, y + (index % 3)*12, .95 if len(profiles) == 1 else .62)
    im.save(path)
    return path


def draw_meadow_scene(scene, profiles, path, variation):
    """Original illustrated set for the local demonstration."""
    from PIL import Image, ImageDraw
    n = int(scene["id"].split("-")[-1]) - 1
    im = Image.new("RGB", (576, 1024))
    d = ImageDraw.Draw(im)
    for y in range(1024):
        t = min(1, y / 620)
        d.line((0, y, 576, y), fill=(int(119+105*t), int(198+35*t), int(216+14*t)))
    delta = variation % 7
    d.ellipse((410+delta, 95, 501+delta, 186), fill="#ffdb77")
    for x, y in ((28, 180), (240, 112)):
        for dx, dy, r in ((0, 0, 27), (25, -10, 35), (58, 2, 26)):
            d.ellipse((x+dx-r, y+dy-r, x+dx+r, y+dy+r), fill="#eaf6ef")
    d.polygon([(0, 510), (100, 385), (205, 475), (350, 365), (490, 470), (576, 405),
               (576, 760), (0, 760)], fill="#74aaa2")
    d.ellipse((-180, 475, 780, 930), fill="#8cc48c")
    d.rectangle((0, 690, 576, 1024), fill="#91c786")
    d.polygon([(330, 680), (426, 680), (576, 1024), (160, 1024)], fill="#d7bb82")
    if n >= 3:
        d.polygon([(0, 735), (105, 720), (210, 735), (324, 690), (345, 708),
                   (230, 765), (110, 754), (0, 780)], fill="#68bfd1")
        d.line([(0, 745), (103, 735), (204, 750), (324, 700)], fill="#b7ecdf", width=4)
    # A small arched door appears in every shot.
    d.rounded_rectangle((315, 457, 468, 704), radius=65, fill="#6c8c72", outline="#344557", width=7)
    d.rounded_rectangle((329, 474, 454, 699), radius=53, fill="#764c42" if n == 5 else "#d89253",
                        outline="#453c42", width=5)
    if n < 5:
        for x in (354, 382, 410):
            d.line((x, 523, x, 685), fill="#b67442", width=3)
        d.ellipse((423, 585, 443, 605), fill="#f8d461", outline="#453c42", width=3)
    else:
        d.polygon([(330, 496), (374, 478), (374, 685), (330, 700)], fill="#d89253", outline="#453c42")
        d.ellipse((389, 532, 427, 570), fill="#ffe480")
        d.ellipse((400, 544, 406, 550), fill="#453c42")
        d.ellipse((414, 544, 420, 550), fill="#453c42")
    if n < 3:
        d.ellipse((350, 690, 413, 715), fill="#769c50", outline="#485d42", width=3)
    for i in range(34):
        x, y = (i*97+17) % 576, 790+(i*43) % 230
        d.line((x, y, x+4, y-9), fill="#548a60", width=2)
        if i % 4 == 0:
            d.ellipse((x-4, y-14, x+6, y-4), fill=("#f4a0ad" if i % 8 else "#ffdb77"))
    draw_character(d, profiles[0], 151 + (n % 3)*13 + delta, 665, .82)
    if n == 2:
        d.line((227, 690, 333, 656), fill="#80573e", width=7)
    im.save(path)
    return path


class CartoonImageAgent:
    def __init__(self, store, memory, art):
        self.store, self.memory, self.art = store, memory, art

    @tracked
    def generate(self, job, scene, characters, folder, version=0):
        folder.mkdir(parents=True, exist_ok=True)
        by_id = {c["id"]: c for c in characters}
        refs = [by_id[cid] for cid in scene["character_ids"]]
        art = self.art
        if art == "auto":
            art = choose_art()
        workflow_path = Path(os.getenv("CARTOON_COMFY_WORKFLOW") or
                             Path(__file__).resolve().parents[2] / "workflows/z-image-cartoon.json")
        workflow = json.loads(workflow_path.read_text(encoding="utf-8")) if art == "comfy" else None
        if art == "comfy" and not os.getenv("CARTOON_COMFY_WORKFLOW") and not z_models_available():
            raise RuntimeError("Z-Image model files are missing; configure local weights")
        if workflow and "{{REFERENCE_IMAGE}}" not in json.dumps(workflow):
            raise ValueError("Cartoon workflow must include a reference image placeholder")
        fingerprint = hashlib.sha256(json.dumps(
            [scene, [c["reference_hash"] for c in refs], art, workflow, version, 2],
            sort_keys=True).encode()).hexdigest()
        cached = self.memory.scene(job, scene["id"], fingerprint)
        if cached:
            return cached
        output = folder / "scene.png"
        if art == "illustration":
            draw_scene(scene, [c["profile"] for c in refs], int(fingerprint[:4], 16), output, version)
        elif art == "comfy":
            reference = refs[0]["reference"]
            if len(refs) > 1:
                from PIL import Image
                sheet = Image.new("RGB", (576, 1024), "#e8f2ef")
                for i, c in enumerate(refs):
                    with Image.open(c["reference"]) as im:
                        im.thumbnail((576 // len(refs), 1024))
                        sheet.paste(im, (i * (576 // len(refs)), (1024-im.height)//2))
                reference = str(folder / "references.png")
                sheet.save(reference)
            with gpu_slot(self.store), resource_monitor() as resources:
                uploaded = upload_reference(reference)
                graph = replace_workflow(workflow, {"{{REFERENCE_IMAGE}}": uploaded})
                for node in graph.values():
                    if node.get("class_type") == "KSampler":
                        node["inputs"]["seed"] = int(fingerprint[:8], 16)
                comfy_image(graph, scene["prompt"], output, self.store)
            with self.store.db:
                self.store.event(job, "CARTOON_IMAGE_RESOURCES", json.dumps(resources))
        else:
            raise ValueError("Unknown cartoon art mode")
        self.memory.save_scene(job, scene["id"], fingerprint, output,
                               {"art": art, "prompt": scene["prompt"], "version": version, "workflow": workflow})
        return output


def z_models_available():
    root = Path(os.getenv("Z_IMAGE_MODEL_DIR", "C:/Models/z-Image Turbo"))
    return all((root / name).is_file() for name in
               ("z_image_turbo_nvfp4.safetensors", "qwen_3_4b_fp4_mixed.safetensors", "ae.safetensors"))


def choose_art():
    """Production never silently substitutes procedural smoke-test artwork."""
    from .providers import local_url, request
    if not (z_models_available() or os.getenv("CARTOON_COMFY_WORKFLOW")):
        raise RuntimeError("Configure local image weights or explicitly select --art illustration")
    base = local_url(os.getenv("COMFY_URL", "http://127.0.0.1:8188"))
    try:
        stats = json.loads(request(base + "/system_stats", timeout=5))
    except OSError:
        raise RuntimeError("CUDA ComfyUI is unavailable; use --art illustration only for smoke tests") from None
    if not any(d.get("type") == "cuda" and d.get("vram_total", 0) > 0 for d in stats.get("devices", [])):
        raise RuntimeError("A CUDA ComfyUI device is required for production artwork")
    return "comfy"


class AnimationAgent:
    """Use a measured local workflow or retain the animated-still fallback."""
    @tracked
    def prepare(self, images, scenes, folder, store, job):
        workflow = os.getenv("CARTOON_ANIMATION_WORKFLOW")
        if not workflow:
            return {"method": "ffmpeg_pan_zoom", "clips": [str(p) for p in images]}
        graph, fingerprint = verified_animation_workflow(workflow)
        memory = CartoonStore(store)
        clips = []
        for image, scene in zip(images, scenes):
            key = hashlib.sha256((digest(image) + fingerprint + scene["action"]).encode()).hexdigest()
            row = memory.db.execute("SELECT * FROM cartoon_clips WHERE job=? AND scene=?",
                                    (job, scene["id"])).fetchone()
            if row and row["fingerprint"] == key and Path(row["path"]).is_file() and digest(row["path"]) == row["sha"]:
                clips.append(row["path"])
                continue
            with gpu_slot(store), resource_monitor() as resources:
                path = comfy_video(graph, image, scene["action"], Path(folder) / scene["id"] / "animation")
            with store.db:
                store.event(job, "CARTOON_VIDEO_RESOURCES", json.dumps(resources))
            validate_animation_clip(path)
            with memory.db:
                memory.db.execute("INSERT OR REPLACE INTO cartoon_clips VALUES(?,?,?,?,?)",
                                  (job, scene["id"], key, str(path), digest(path)))
            clips.append(str(path))
        return {"method": "comfy_video", "clips": clips}


def gpu_signature():
    import subprocess
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=name,driver_version,memory.total",
                                    "--format=csv,noheader,nounits"], timeout=10, text=True)
    return out.strip()


def validate_animation_clip(path):
    import subprocess
    p = subprocess.run([media.executable("ffmpeg"), "-i", str(path), "-f", "null", "-"],
                       capture_output=True, text=True, timeout=900)
    match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", p.stderr)
    if p.returncode or not match or "Video:" not in p.stderr:
        raise ValueError("Invalid animation clip")
    h, m, s = map(float, match.groups())
    if not 0 < h*3600 + m*60 + s <= 8:
        raise ValueError("Animation clips must be at most eight seconds")


def verified_animation_workflow(path):
    fingerprint = digest(path)
    report_path = os.getenv("CARTOON_ANIMATION_BENCHMARK")
    if not report_path:
        raise RuntimeError("Benchmark the animation workflow before enabling it")
    report = json.loads(Path(report_path).read_text(encoding="utf-8"))
    if (report.get("passed") is not True or report.get("workflow_sha256") != fingerprint
            or report.get("gpu") != gpu_signature() or not 0 < report.get("peak_mib", 0) <= 7600):
        raise RuntimeError("Animation benchmark does not match this workflow and GPU")
    return json.loads(Path(path).read_text(encoding="utf-8")), fingerprint


def benchmark_animation(workflow, image, report, store):
    import subprocess
    import threading
    import tempfile
    samples, stop = [], threading.Event()
    def monitor():
        while not stop.is_set():
            try:
                out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits"], timeout=5, text=True)
                samples.append(max(int(n) for n in out.split()))
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            stop.wait(1)
    signature = gpu_signature()
    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    start = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="animation-benchmark-") as tmp, gpu_slot(store):
            graph = json.loads(Path(workflow).read_text(encoding="utf-8"))
            clip = comfy_video(graph, image, "Gentle character movement", Path(tmp) / "clip")
            validate_animation_clip(clip)
    finally:
        stop.set()
        thread.join(timeout=6)
    peak = max(samples) if samples else 0
    result = {"passed": 0 < peak <= 7600, "workflow_sha256": digest(workflow), "gpu": signature,
              "peak_mib": peak, "seconds": round(time.monotonic()-start, 2)}
    Path(report).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def read_cues(path, offset=0):
    text = Path(path).read_text(encoding="utf-8")
    def seconds(s):
        h, m, sec, ms = map(int, re.split(r"[:,]", s))
        return h*3600 + m*60 + sec + ms/1000
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if len(lines) < 3:
            raise ValueError("Invalid caption block")
        start, end = lines[1].split(" --> ")
        cues.append((offset+seconds(start), offset+seconds(end), " ".join(lines[2:])))
    return cues


class VoiceAudioAgent:
    @tracked
    def generate(self, scenes, characters, folder):
        import tempfile
        folder = Path(folder)
        names = {c["profile"]["name"].casefold(): i+1 for i, c in enumerate(characters)}
        cues, frames, timings, elapsed, params = [], [], [], 0.0, None
        with tempfile.TemporaryDirectory(prefix="cartoon-voice-", dir=folder) as temp:
            for i, scene in enumerate(scenes):
                start = elapsed
                lines = [(scene["narration"], 0)]
                if scene["dialogue"].strip():
                    speaker = scene.get("speaker") or scene["characters"][0]
                    lines.append((scene["dialogue"], names[speaker.casefold()]))
                for j, (line, voice_index) in enumerate(lines):
                    if not line.strip():
                        continue
                    part = Path(temp) / f"{i}-{j}"
                    part.mkdir()
                    config = production.get()
                    provider = os.getenv("TTS_PROVIDER","sapi")
                    if "voice_index" in config:
                        from .submissions import voices
                        if config["voice_name"] not in voices():
                            raise ValueError("Selected SAPI voice unavailable")
                        voice_index += voices().index(config["voice_name"])
                        provider = "sapi"
                    voice, duration, _ = media.narrate_aligned(line, part, provider,
                                                              voice_index)
                    with wave.open(str(voice), "rb") as w:
                        p = w.getparams()
                        if params and (p.nchannels, p.sampwidth, p.framerate) != (params.nchannels, params.sampwidth, params.framerate):
                            raise ValueError("Incompatible voice formats")
                        params = p
                        frames.append(w.readframes(p.nframes))
                    cues.extend(read_cues(part / "captions.srt", elapsed))
                    elapsed += duration
                timings.append(elapsed-start)
        if not params:
            raise ValueError("No cartoon audio")
        voice = folder / "voice.wav"
        with wave.open(str(voice), "wb") as w:
            w.setnchannels(params.nchannels)
            w.setsampwidth(params.sampwidth)
            w.setframerate(params.framerate)
            w.writeframes(b"".join(frames))
        media.write_cues(cues, folder)
        add_original_effects(voice, scenes, timings)
        return voice, elapsed, timings


def cached_voice(scenes, characters, folder):
    folder = Path(folder)
    manifest = folder / "voice-cache.json"
    voice, captions = folder / "voice.wav", folder / "captions.srt"
    settings = [os.getenv(k, "") for k in ("TTS_PROVIDER", "KOKORO_VOICE", "KOKORO_CHARACTER_VOICES")]
    if "voice_name" in production.get():
        settings.append(production.get()["voice_name"])
    key = hashlib.sha256(json.dumps([scenes, [c["id"] for c in characters], settings],
                                    sort_keys=True).encode()).hexdigest()
    if manifest.is_file() and voice.is_file() and captions.is_file():
        saved = json.loads(manifest.read_text(encoding="utf-8"))
        if saved.get("key") == key and saved.get("voice") == digest(voice) and saved.get("captions") == digest(captions):
            return voice, saved["duration"], saved["timings"]
    voice, duration, timings = VoiceAudioAgent().generate(scenes, characters, folder)
    manifest.write_text(json.dumps({"key": key, "voice": digest(voice), "captions": digest(captions),
                                   "duration": duration, "timings": timings}), encoding="utf-8")
    return voice, duration, timings


def add_original_effects(voice, scenes, timings):
    """Mix quiet, original synthesized chimes at scene boundaries."""
    import array
    import math
    with wave.open(str(voice), "rb") as w:
        params = w.getparams()
        raw = w.readframes(params.nframes)
    if params.sampwidth != 2 or params.nchannels != 1:
        return
    samples = array.array("h", raw)
    rate = params.framerate
    offset = 0
    for i, (scene, duration) in enumerate(zip(scenes, timings)):
        if scene["sound"].strip():
            start = int(offset * rate)
            for n in range(min(int(rate * .18), len(samples)-start)):
                t = n / rate
                tone = int(650 * math.sin(2*math.pi*(440+55*(i%4))*t) * (1-t/.18))
                samples[start+n] = max(-32768, min(32767, samples[start+n] + tone))
        offset += duration
    with wave.open(str(voice), "wb") as w:
        w.setparams(params)
        w.writeframes(samples.tobytes())


class ShortsEditingAgent:
    @tracked
    def render(self, folder, images, voice, timings, animation=None):
        """Render one shot at a time to bound memory and preserve measured timing."""
        folder = Path(folder).resolve()
        if len(images) != len(timings) or not images or any(t <= 0 for t in timings):
            raise ValueError("Invalid scene timing")
        clips = folder / "clips"
        clips.mkdir(exist_ok=True)
        ffmpeg = media.executable("ffmpeg")
        offset = 0.0
        video_mode = bool(animation and animation["method"] == "comfy_video")
        inputs = animation["clips"] if video_mode else images
        if len(inputs) != len(timings):
            raise ValueError("Animation count mismatch")
        for i, (image, duration) in enumerate(zip(inputs, timings)):
            clip = clips / f"{i:02}.mp4"
            manifest = clips / f"{i:02}.json"
            key = hashlib.sha256(json.dumps([digest(image), duration, offset, digest(folder / "captions.srt"),
                                             video_mode, 1]).encode()).hexdigest()
            if clip.is_file() and manifest.is_file():
                saved = json.loads(manifest.read_text(encoding="utf-8"))
                if saved.get("key") == key and saved.get("sha") == digest(clip):
                    offset += duration
                    continue
            base = (f"fps=24,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                    f"tpad=stop_mode=clone:stop_duration={duration:.3f}" if video_mode else
                    "scale=576:1024,zoompan=z='min(zoom+0.0005,1.06)':"
                    "x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=576x1024:fps=24,scale=1080:1920")
            fades = (",fade=t=in:st=0:d=0.10" if i else "")
            if i < len(inputs)-1:
                fades += f",fade=t=out:st={max(0, duration-.1):.3f}:d=0.10"
            vf = (base + fades + f",setpts=PTS+{offset:.6f}/TB,"
                  "subtitles=captions.srt:force_style='FontSize=24,Outline=2,MarginV=55',setpts=PTS-STARTPTS")
            # Subtitle paths are resolved from the job directory.
            import subprocess
            input_args = [] if video_mode else ["-loop", "1"]
            p = subprocess.run([ffmpeg, "-y", *input_args, "-i", str(Path(image).resolve()), "-vf", vf,
                                "-t", str(duration), "-an", "-c:v", "libx264", "-threads", "2",
                                "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(clip)],
                               cwd=folder, capture_output=True, text=True, timeout=1800)
            if p.returncode:
                raise RuntimeError("Cartoon shot encoding failed")
            manifest.write_text(json.dumps({"key": key, "sha": digest(clip)}), encoding="utf-8")
            offset += duration
        listing = clips / "concat.txt"
        listing.write_text("".join(f"file '{i:02}.mp4'\n" for i in range(len(images))), encoding="utf-8")
        out = folder / "video.mp4"
        args = [ffmpeg, "-y", "-f", "concat", "-safe", "1", "-i", str(listing),
                "-i", str(Path(voice).resolve())]
        manifest = os.getenv("CARTOON_MUSIC_MANIFEST")
        if manifest:
            music = json.loads(Path(manifest).read_text(encoding="utf-8"))
            if not music.get("license") or not music.get("attribution") or not Path(music["path"]).is_file():
                raise ValueError("Music requires a local file, license and attribution")
            args += ["-stream_loop", "-1", "-i", str(Path(music["path"]).resolve()),
                     "-filter_complex", "[2:a]volume=0.10[m];[1:a][m]amix=inputs=2:duration=first,loudnorm[a]",
                     "-map", "0:v", "-map", "[a]"]
        else:
            args += ["-map", "0:v", "-map", "1:a", "-af", "loudnorm"]
        media.run(args + ["-c:v", "copy", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(out)], 900)
        (folder / "render-manifest.json").write_text(json.dumps({
            "images": [digest(p) for p in images], "timings": timings, "video": digest(out)
        }), encoding="utf-8")
        return out


def cartoon_qc(video, images, timings, folder, characters, art, store=None, animation=None):
    if len(images) != len(timings) or not 6 <= len(images) <= 10:
        raise ValueError("Scene count mismatch")
    if any(not Path(p).is_file() for p in images) or any(t <= 0 for t in timings):
        raise ValueError("Missing scene assets")
    manifest = json.loads((Path(folder) / "render-manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("images") != [digest(p) for p in images] or manifest.get("timings") != timings
            or manifest.get("video") != digest(video)):
        raise ValueError("Rendered scene order or artifact changed")
    for c in characters:
        if not Path(c["reference"]).is_file() or digest(c["reference"]) != c["reference_hash"]:
            raise ValueError("Character reference changed")
    cues = read_cues(Path(folder) / "captions.srt")
    if not cues or any(end <= start or len(text.split()) > 8 for start, end, text in cues):
        raise ValueError("Invalid subtitle timing or length")
    report = media.qc(video)
    media.run([media.executable("ffmpeg"), "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], 900)
    import subprocess
    probe = subprocess.run([media.executable("ffmpeg"), "-i", str(video)], capture_output=True, text=True)
    duration_match = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", probe.stderr)
    if not duration_match or "Video: h264" not in probe.stderr or "Audio: aac" not in probe.stderr:
        raise ValueError("Expected H.264 video and AAC audio")
    h, m, s = map(float, duration_match.groups())
    actual = h*3600 + m*60 + s
    if not 29.9 <= actual <= 60.1 or abs(actual-sum(timings)) > 1:
        raise ValueError("Video duration does not match scene audio")
    last_end = 0
    for start, end, text in cues:
        if start < last_end - .02 or end > sum(timings) + .05:
            raise ValueError("Subtitle timing is out of order")
        last_end = end
    report.update(duration=actual, scene_order="storyboard order",
                  character_references="hash verified", integrity="full decode passed",
                  asset_rights="Human review required for model, music and asset licenses")
    if art == "comfy" or (animation and animation.get("method") == "comfy_video"):
        from .vision import projector_path, vision_json_many
        if not projector_path():
            raise RuntimeError("Visual character review requires the local Qwen projector")
        with_refs = "; ".join(character_prompt(c["profile"]) for c in characters)
        offset, frames = 0.0, []
        for i, duration in enumerate(timings):
            frames.append(media.sample_frame(video, folder, offset + duration/2, f"cartoon-qc-{i}.png"))
            offset += duration
        if store:
            with gpu_slot(store):
                reviews = vision_json_many(frames, "Review this cartoon scene for defects and matching character designs: "
                                           + with_refs + ". Return JSON with passed (boolean) and reason.")
        else:
            reviews = vision_json_many(frames, "Review character designs: " + with_refs + ". Return JSON with passed and reason.")
        if any(r.get("passed") is not True for r in reviews):
            raise ValueError("Character visual review failed")
        report["character_vision"] = reviews
    else:
        report["character_vision"] = "Deterministic vector character design"
    return report


def demo_story():
    character = {"name": "Mira", "personality": "curious and patient",
                 "appearance": "a small round forest creature", "clothing": "a yellow scarf",
                 "color": "teal", "accent": "yellow", "shape": "round",
                 "face": "large eyes and pink cheeks", "voice": "bright and gentle"}
    lines = [
        ("Mira found a tiny door in the meadow. It was knocking from the inside.", "Who is there?"),
        ("She pulled the handle, but the door would not move. A leaf was stuck underneath.", ""),
        ("Mira tried a twig. It snapped, and the knocking grew louder in the quiet meadow.", ""),
        ("She noticed a little stream nearby. Its water could loosen the heavy, muddy leaf.", ""),
        ("Mira made a channel with her paws. Water rushed through, and the door swung open.", ""),
        ("A sleepy firefly floated out, carrying a lantern. Together they lit the path home.", "We did it!")
    ]
    scenes = [{"id": f"shot-{i+1}", "duration": 7, "characters": ["Mira"], "speaker": "Mira",
               "location": "sunny meadow", "action": action, "camera": "medium shot",
               "visual": action, "dialogue": dialogue, "narration": action,
               "sound": "gentle chime", "demo_art": True} for i, (action, dialogue) in enumerate(lines)]
    return validate_story({"title": "Mira and the Knocking Door", "hook": lines[0][0],
                           "characters": [character], "scenes": scenes})


def produce_cartoon(store, jid, root):
    import shutil
    minimum = int(os.getenv("MIN_FREE_GB", "2"))
    if minimum < 0:
        raise ValueError("MIN_FREE_GB must be nonnegative")
    folder = Path(root).resolve() / jid
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < minimum * 1024**3:
        raise RuntimeError("Insufficient free storage")
    memory = CartoonStore(store)
    while True:
        job = store.get(jid)
        state, data = job["state"], job["data"]
        from . import kit
        if data.get("renderer") == "stick":
            from .stick import produce_stick
            return produce_stick(store,jid,folder)
        use_kit = data.get("renderer") in ("kit","studio")
        if job["attempts"] >= 3 and state not in ("AWAITING_APPROVAL", "APPROVED"):
            raise RuntimeError("Retry limit reached; diagnose before retrying")
        if state == "DISCOVERED":
            store.advance(jid, "VERIFIED", {"fiction": True, "sources": [],
                          "verification": "Original fictional cartoon"})
        elif state == "VERIFIED":
            idea = job["topic"]
            if data.get("renderer") == "studio":
                from .studio import write
                try:
                    story = write(idea,store,data.get("target_seconds",45))
                except ValueError as exc:
                    data["generation"] = {"fallback":False,"error":str(exc)}
                    with store.db:
                        store.db.execute("UPDATE jobs SET data=? WHERE id=?",(json.dumps(data),jid))
                    raise
            elif data.get("cartoon_demo"):
                story = kit.bridge_story() if use_kit else demo_story()
            elif use_kit:
                story = CartoonStoryWriter().write_bridge(idea, store, data.get("target_seconds", 45))
            else:
                story = CartoonStoryWriter().write(idea, store, data.get("target_seconds", 45))
            store.checkpoint_draft(jid, story)
            store.advance(jid, "SCRIPTED", {"story": story, **({"generation":story["generation"]} if "generation" in story else {})})
        elif state == "SCRIPTED":
            story = validate_story(data["story"])
            if story.get("stage") == "studio":
                for c in story["characters"]:
                    old = memory.find_character(c["name"])
                    if old and old["profile"] != c:
                        previous = c["name"]
                        c["name"] += "-" + hashlib.sha256(json.dumps(c,sort_keys=True).encode()).hexdigest()[:8]
                        for scene in story["scenes"]:
                            scene["characters"] = [c["name"] if n==previous else n for n in scene["characters"]]
            chars = CharacterDesigner().select(story, memory, Path(root).resolve().parent)
            memory.link(jid, chars)
            scenes = StoryboardAgent().build(story, chars)
            story = dict(story, characters=[c["profile"] for c in chars], scenes=scenes,
                         narration=" ".join(s["narration"] + " " + s["dialogue"] for s in scenes).strip())
            store.advance(jid, "STORYBOARDED", {"story": story, "character_ids": [c["id"] for c in chars]})
        elif state == "STORYBOARDED":
            story = data["story"]
            chars = [memory.find_character(c["name"]) for c in story["characters"]]
            if use_kit:
                kit.plan(story, [s["duration"] for s in story["scenes"]], data["fps"])
                voice, duration, timings = cached_voice(story["scenes"], chars, folder)
                kit.plan(story, timings, data["fps"])
                store.advance(jid, "ASSETS_READY", {"voice": str(voice), "duration": duration,
                              "scene_timings": timings, "alignment": "voice agent cues"})
                continue
            art = data.get("resolved_art") or data.get("art", "auto")
            if art == "auto":
                art = choose_art()
            # Persist the choice before generating any assets so a restart cannot mix styles.
            if not data.get("resolved_art"):
                with store.db:
                    data["resolved_art"] = art
                    store.db.execute("UPDATE jobs SET data=? WHERE id=?", (json.dumps(data), jid))
            agent = CartoonImageAgent(store, memory, art)
            images = [agent.generate(jid, scene, chars, folder / scene["id"],
                      data.get("scene_versions", {}).get(scene["id"], 0)) for scene in story["scenes"]]
            animation = AnimationAgent().prepare(images, story["scenes"], folder, store, jid)
            voice, duration, timings = cached_voice(story["scenes"], chars, folder)
            if not 30 <= duration <= 60:
                raise ValueError("Measured cartoon narration must be 30–60 seconds")
            alignment = ("measured phrase durations" if os.getenv("TTS_PROVIDER", "sapi") == "sapi" and os.name == "nt"
                         else "scene-aligned with estimated phrase timing")
            store.advance(jid, "ASSETS_READY", {"images": list(map(str, images)), "voice": str(voice),
                          "duration": duration, "scene_timings": timings, "alignment": alignment,
                          "animation": animation})
        elif state == "ASSETS_READY":
            if use_kit:
                with gpu_slot(store, seconds=4500):
                    video, manifest = kit.render(folder, data)
                store.advance(jid, "RENDERED", {"kit_manifest": manifest}, artifact=video)
                continue
            video = ShortsEditingAgent().render(folder, data["images"], data["voice"], data["scene_timings"],
                                                data.get("animation"))
            store.advance(jid, "RENDERED", artifact=video)
        elif state == "RENDERED":
            if use_kit:
                store.advance(jid, "QC_PASSED", {"qc": kit.qc(job["artifact"], data)})
                continue
            chars = [memory.find_character(c["name"]) for c in data["story"]["characters"]]
            report = cartoon_qc(job["artifact"], data["images"], data["scene_timings"], folder,
                                chars, data["resolved_art"], store, data.get("animation"))
            report["captions"] = data.get("alignment", "unknown")
            store.advance(jid, "QC_PASSED", {"qc": report})
        elif state == "QC_PASSED":
            store.advance(jid, "AWAITING_APPROVAL")
        else:
            return job
