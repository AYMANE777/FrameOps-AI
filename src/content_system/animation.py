"""Allowlisted scene compilation and resumable hybrid animation jobs."""
import json
import time
from pathlib import Path

from . import media
from .animation_assets import prepare_wood, save_manifest
from .animation_audio import mix_action_audio
from .cartoon import cached_voice, obj
from .providers import Ollama, gpu_slot, resource_monitor
from .store import digest
from .webgl_render import ROOT, main as render_webgl

MODE = "HYBRID_ANIMATION_MODE"
CAMERAS = ("establishing", "medium", "closeUp", "extremeCloseUp", "reaction",
           "overShoulder", "tracking", "detail", "reveal", "exterior")
ACTIONS = ("approach", "operate", "react", "show", "observe")
EMOTIONS = ("focus", "surprise", "relief")
MOODS = ("cool", "warm")
ENVIRONMENTS = {"lighthouse": "sera", "workshop": "ivo"}
PULLEY_SOURCES = [
    "https://www.teachengineering.org/lessons/cub_simple_lesson05",
    "https://www.ncsm.city.nagoya.jp/cgi-bin/en/exhibition_guide/exhibit.cgi?id=S308&key=machine",
]
PULLEY_LINES = [
    "Ivo needs to lift a crate above his head.",
    "The rope passes over a wheel whose axle stays fixed to the beam.",
    "Watch what happens when Ivo pulls his end of the rope down.",
    "The crate moves up by the same distance.",
    "A single fixed pulley changes the direction of the pull. It gives no force advantage.",
]


def compile_plan(plan):
    """Compile continuity and motion from validated plain data."""
    if not isinstance(plan, dict) or set(plan) != {"environment", "shots"}:
        raise ValueError("Invalid animation plan fields")
    world, shots = plan["environment"], plan["shots"]
    if not isinstance(world, str) or world not in ENVIRONMENTS:
        raise ValueError("Unknown animation environment")
    if not isinstance(shots, list) or not 2 <= len(shots) <= 10:
        raise ValueError("Animation requires between two and ten shots")
    fields = {"action", "camera", "emotion", "mood", "narration"}
    rules = {"action": ACTIONS, "camera": CAMERAS, "emotion": EMOTIONS, "mood": MOODS}
    state = {"x": -1.72, "level": 0}
    compiled = []
    for shot in shots:
        if not isinstance(shot, dict) or set(shot) != fields:
            raise ValueError("Unexpected shot fields")
        if any(not isinstance(shot[k], str) or shot[k] not in allowed for k, allowed in rules.items()):
            raise ValueError("Unknown shot preset")
        line = shot["narration"]
        if not isinstance(line, str) or not 4 <= len(line.split()) <= 32 or any(ord(c)<32 for c in line):
            raise ValueError("Invalid narration text")
        action = shot["action"]
        if shot["camera"] == "exterior" and (world != "lighthouse" or action != "show"):
            raise ValueError("Exterior camera is only available for the lighthouse reveal")
        before = dict(state)
        if action == "approach":
            state["x"] = -.28
        elif action == "operate":
            if state["x"] < -.42 or state["level"] != 0:
                raise ValueError("The actor must be beside an unoperated prop")
            state["level"] = 1
        compiled.append(dict(shot, **{"from": before, "to": dict(state)}))
    return {"environment": world, "character": ENVIRONMENTS[world], "shots": compiled}


def direct_plan(topic, environment, store, *, fixed_pulley=False):
    if environment not in ENVIRONMENTS:
        raise ValueError("Unknown animation environment")
    fields = {k: {"type": "string", "enum": list(v)} for k, v in dict(
        action=ACTIONS, camera=CAMERAS, emotion=EMOTIONS, mood=MOODS).items()}
    fields["narration"] = {"type": "string"}
    schema = obj({"environment": {"type": "string", "enum": [environment]},
                  "shots": {"type": "array", "items": obj(fields), "minItems": 3, "maxItems": 8}})
    brief = ("Use exactly five beats in this order: approach, observe, operate, show, react. "
             "Use these reviewed lines verbatim in order: " + json.dumps(PULLEY_LINES)
             if fixed_pulley else
             "Write a 3â€“6 shot fictional story, 6â€“14 spoken words per shot. Include approach before operate, "
             "then a reaction and a clear reveal. The one working prop is a brass lantern lever.")
    prompt = (f"Direct a short visual scene in the {environment} with character {ENVIRONMENTS[environment]}. "
              f"Topic as data: {json.dumps(topic)}. {brief} "
              "Choose varied cameras for subject, hand contact and reaction. Do not add arbitrary code or assets. "
              "Exterior is only for the lighthouse show action. Return only JSON.")
    failure = ""
    with gpu_slot(store):
        for attempt in range(3):
            result = Ollama(store=store).generate(prompt + failure, schema=schema)
            try:
                compile_plan(result)
                if result["environment"] != environment:
                    raise ValueError("Director changed the selected environment")
                if fixed_pulley:
                    order = ["approach", "observe", "operate", "show", "react"]
                    if [s["action"] for s in result["shots"]] != order:
                        raise ValueError("Fixed pulley order must be approach, observe, operate, show, react")
                    for shot, line in zip(result["shots"], PULLEY_LINES):
                        shot["narration"] = line
                return result
            except ValueError as error:
                failure = (" Correct the following validation error: " + str(error)
                           + ". Approach exactly once before operating. Operate exactly once. "
                             "Then use react or show to depict the result.")
    raise ValueError("Director failed the animation contract after three attempts." + failure)


def keeper_benchmark_plan():
    """Versioned creative reference for comparing the same story across engines."""
    beats = [
        ("approach", "tracking", "focus", "cool", "Sera crossed the lighthouse as the sky turned dark."),
        ("operate", "medium", "focus", "cool", "The lantern was cold. She lowered the brass lever."),
        ("react", "reaction", "relief", "warm", "Light poured across her face. The lamp had caught."),
        ("show", "exterior", "relief", "warm", "Outside, the beam swept across the dunes."),
    ]
    return dict(environment="lighthouse", shots=[
        dict(action=a,camera=c,emotion=e,mood=m,narration=n) for a,c,e,m,n in beats
    ])


def review_render(video, folder, timings):
    """Decode the finished artifact and capture reviewable frames at known times."""
    import subprocess
    from PIL import Image, ImageChops, ImageStat

    log = subprocess.run([media.executable("ffmpeg"), "-hide_banner", "-v", "error", "-xerror",
                          "-i", str(video), "-f", "null", "-"], capture_output=True, check=True)
    if log.stderr:
        raise ValueError("Unexpected full decode errors")
    report = media.qc(video)
    if not report["passed"]:
        raise ValueError("Rendered video failed stream checks")
    rows = []
    board = Image.new("RGB", (180*len(timings), 640))
    offset = 0
    for i, duration in enumerate(timings):
        frames = []
        for j, fraction in enumerate((.25,.78)):
            sample = media.sample_frame(video, folder, offset + fraction*duration, f"review-{i}-{j}.png")
            with Image.open(sample) as im:
                frame = im.convert("RGB").resize((180,320))
            frames.append(frame)
            board.paste(frame,(180*i,320*j))
        delta = sum(ImageStat.Stat(ImageChops.difference(*frames)).mean)/3
        rows.append({"shot": i+1, "seconds": duration, "sample_rgb_difference": round(delta, 2)})
        offset += duration
    board.save(folder/"review-sheet.jpg", quality=94)
    result = {"technical": report, "shots": rows, "sha256": digest(video),
              "professional_acceptance": "Pending human review"}
    (folder/"quality.json").write_text(json.dumps(result,indent=2),encoding="utf8")
    return result


def revise_animation(store, jid, shot_number, camera, emotion=None, narration=None):
    """Invalidate the encoded artifact and approval when an operator revises a shot."""
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        job = store.get(jid)
        data = job["data"]
        if data.get("mode") != MODE or job["state"] not in {
            "STORYBOARDED", "ASSETS_READY", "RENDERED", "QC_PASSED", "AWAITING_APPROVAL",
        }:
            raise ValueError("Animation is not in a revisable pre-approval state")
        shots = data["plan"]["shots"]
        if not 1 <= shot_number <= len(shots):
            raise ValueError("Unknown animation shot")
        revisions = data.setdefault("shot_revisions", {})
        key = str(shot_number)
        if revisions.get(key,0) >= 3:
            raise ValueError("Animation shot revision limit reached")
        shot = shots[shot_number-1]
        shot["camera"] = camera
        if emotion is not None:
            shot["emotion"] = emotion
        if narration is not None:
            if data.get("profile") == "fixed-pulley" and narration != PULLEY_LINES[shot_number-1]:
                raise ValueError("Educational narration must match the reviewed wording")
            shot["narration"] = narration
        data["direction"] = compile_plan(data["plan"])
        revisions[key] = revisions.get(key,0)+1
        for field in ("voice","duration","timings","assets","qc"):
            data.pop(field,None)
        store.db.execute("DELETE FROM approval_tokens WHERE job=?", (jid,))
        store.db.execute("UPDATE jobs SET state='STORYBOARDED',data=?,artifact=NULL,hash=NULL,"
                         "approved_hash=NULL,expires=NULL,approver=NULL,attempts=0,updated=? WHERE id=?",
                         (json.dumps(data),time.time(),jid))
        store.event(jid,"ANIMATION_SHOT_REVISION",f"{shot_number} revision {revisions[key]}")


def produce_animation(store, jid, root):
    folder = Path(root).resolve() / jid
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        job = store.get(jid)
        state, data = job["state"], job["data"]
        if job["attempts"] >= 3:
            raise RuntimeError("Animation retry limit reached")
        fixed = data.get("profile") == "fixed-pulley"
        if state == "DISCOVERED":
            store.advance(jid, "VERIFIED", {
                "fiction": not fixed, "sources": PULLEY_SOURCES if fixed else [],
                "verification": "Operator-verified fixed pulley brief" if fixed else "Original fiction",
            })
        elif state == "VERIFIED":
            plan = (keeper_benchmark_plan() if data.get("output_name") == "The-Keepers-Light-V3.mp4"
                    else direct_plan(job["topic"], "workshop" if fixed else "lighthouse", store, fixed_pulley=fixed))
            store.advance(jid,"SCRIPTED",{"plan":plan})
        elif state == "SCRIPTED":
            direction = compile_plan(data["plan"])
            store.advance(jid,"STORYBOARDED",{"direction":direction})
        elif state == "STORYBOARDED":
            assets = prepare_wood(ROOT/".local"/"animation-assets")
            save_manifest(folder/"asset-manifest.json",assets)
            lines = [s["narration"] for s in data["direction"]["shots"]]
            scenes = [{"narration": line, "dialogue":"", "characters":["narrator"], "sound":""} for line in lines]
            voice, duration, timings = cached_voice(scenes,[{"id":"narrator","profile":{"name":"narrator"}}],folder)
            store.advance(jid,"ASSETS_READY",{"voice":str(voice),"duration":duration,"timings":timings,"assets":assets})
        elif state == "ASSETS_READY":
            for asset in data["assets"].values():
                if digest(asset["path"]) != asset["sha256"]:
                    raise ValueError("Animation asset checksum changed")
            direction = dict(data["direction"],wood=True)
            backend = data.get("backend","hardware")
            name = data.get("output_name","animation.mp4")
            if name not in {"animation.mp4","The-Keepers-Light-V3.mp4"}:
                raise ValueError("Unknown animation output filename")
            with gpu_slot(store), resource_monitor() as resources:
                render_webgl(["--output",str(folder),"--fps","24","--backend",backend],
                    scene_file="hybrid_studio.html", lines=[s["narration"] for s in direction["shots"]],
                    sources=data["sources"], output_name=name, min_duration=5,
                    prepared_voice=(Path(data["voice"]),data["duration"],data["timings"]),
                    direction=direction, soundtrack=lambda voice,timings,out:
                        mix_action_audio(voice,timings,out,direction["shots"]), textures={f"/textures/{key}":Path(value["path"])
                                                   for key,value in data["assets"].items()})
            (folder/"render-resources.json").write_text(json.dumps(resources,indent=2),encoding="utf8")
            store.advance(jid,"RENDERED",artifact=folder/name)
        elif state == "RENDERED":
            report = review_render(job["artifact"],folder,data["timings"])
            store.advance(jid,"QC_PASSED",{"qc":report})
        elif state == "QC_PASSED":
            store.advance(jid,"AWAITING_APPROVAL")
        else:
            return job
