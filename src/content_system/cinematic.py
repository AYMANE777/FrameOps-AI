"""Cinematic fiction production. AI images and visual review are mandatory."""
from .telemetry import tracked
import hashlib
import json
import os
from pathlib import Path
import time

from . import media
from .cartoon import obj, string, cached_voice, read_cues, verified_animation_workflow
from .providers import (Ollama, comfy_image, comfy_video, gpu_slot, local_url, request,
                        resource_monitor, replace_workflow, upload_reference)
from .store import digest

MODE = "CINEMATIC_STORY_MODE"
STYLES = ("stylized-3d", "cinematic-cartoon", "photorealistic", "animal-story",
          "mystery", "fantasy", "educational")
STYLE_PROMPTS = {
    "stylized-3d": "original stylized 3D animated feature aesthetic, tactile materials",
    "cinematic-cartoon": "original hand-designed cinematic animated cartoon, expressive shapes",
    "photorealistic": "cinematic photorealism, natural skin and physical materials",
    "animal-story": "cinematic stylized animal storytelling, expressive natural anatomy",
    "mystery": "cinematic mystery, atmospheric lighting, controlled shadows",
    "fantasy": "original cinematic fantasy, richly textured environments",
    "educational": "cinematic educational visual storytelling, clear visual evidence",
}
OUTLINE = obj({
    "title": string(), "character": string(), "environment": string(),
    "scenes": {"type": "array", "minItems": 6, "maxItems": 8, "items": obj({
        "purpose": string(), "action": string(), "narration": string(), "emotion": string(),
        "location": string(), "sound": string()})}
})
CRITIQUE = obj({"hook": {"type": "integer"}, "progression": {"type": "integer"},
                "payoff": {"type": "integer"}, "specificity": {"type": "integer"},
                "reason": string()})


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def validate_outline(story, minimum_words=80):
    if not isinstance(story, dict) or any(not isinstance(story.get(k), str) or not story[k].strip()
                                          for k in ("title", "character", "environment")):
        raise ValueError("Incomplete cinematic identity")
    scenes = story.get("scenes")
    if not isinstance(scenes, list) or not 6 <= len(scenes) <= 8:
        raise ValueError("Expected six to eight cinematic scenes")
    for scene in scenes:
        if not isinstance(scene, dict) or any(not isinstance(scene.get(k), str) or not scene[k].strip()
                for k in ("purpose", "action", "narration", "emotion", "location", "sound")):
            raise ValueError("Incomplete cinematic scene")
    if not minimum_words <= sum(len(s["narration"].split()) for s in scenes) <= 130:
        raise ValueError("Cinematic narration outside word budget")
    if len({s["action"].strip().casefold() for s in scenes}) != len(scenes):
        raise ValueError("Repeated scene actions")
    return story


class CreativeDirector:
    @tracked
    def direct_hybrid(self, narration, actions, presets, store):
        """Select known artistic presets for a fixed, authored action sequence."""
        if not narration or len(narration) != len(actions):
            raise ValueError("Hybrid narration must match the action sequence")
        fields = {name: {"type": "string", "enum": sorted(values)}
                  for name, values in presets.items()}
        fields["action"] = {"type": "string", "enum": list(actions)}
        schema = obj({"shots": {"type": "array", "items": obj(fields),
                                 "minItems": len(actions), "maxItems": len(actions)}})
        beats = [{"action": action, "narration": line}
                 for action, line in zip(actions, narration)]
        prompt = (
            "Direct this short hybrid lighthouse sequence. The original character is "
            "Sera with a burgundy cap, teal coat and brass accessories. Keep her design "
            "consistent. There is a textured stone and timber chamber and a brass lantern. "
            "Time the approach, lever contact, reaction and outside reveal to the narration. "
            "Choose an appropriate camera, emotion and light mood for each beat. "
            "Keep each action in the given order. Return only shot preset data. "
            + json.dumps(beats)
        )
        with gpu_slot(store):
            result = Ollama(store=store).generate(prompt, schema=schema)
        return result.get("shots") if isinstance(result, dict) else None

    @tracked
    def expand_narration(self, story, store):
        """Expand short drafts in a separate bounded pass while preserving scene order."""
        validate_outline(story, minimum_words=55)
        schema = obj({"narration": {"type": "array", "items": string(),
                                    "minItems": len(story["scenes"]), "maxItems": len(story["scenes"])}})
        for attempt in range(2):
            count = sum(len(s["narration"].split()) for s in story["scenes"])
            if count >= 80:
                return validate_outline(story)
            prompt = ("Rewrite each scene narration in order, 15 to 18 spoken English words per scene. "
                      "Preserve the actions and add concrete sensory detail. Return one string per scene "
                      f"in the narration array. Current total is {count}; target 85 to 110 words. "
                      + json.dumps([{"action": s["action"], "narration": s["narration"]} for s in story["scenes"]]))
            if attempt:
                prompt += " The previous expansion was too short. Count the words in each sentence."
            with gpu_slot(store):
                result = Ollama(store=store).generate(prompt, schema=schema)
            lines = result.get("narration", [])
            if len(lines) == len(story["scenes"]) and all(isinstance(x, str) and x.strip() for x in lines):
                story = dict(story, scenes=[dict(s, narration=line) for s, line in zip(story["scenes"], lines)])
        return validate_outline(story)

    @tracked
    def write(self, topic, style, store):
        from .context import prompt_context
        if style not in STYLES:
            raise ValueError("Unknown cinematic style")
        prompt = (f"Write an original fictional 40-50 second cinematic short about {topic}. "
                  f"Style: {STYLE_PROMPTS[style]}. Describe one distinctive protagonist in detail "
                  "and a specific environment. Six to eight causally connected scenes. "
                  "Hook in first two seconds, clear objective, escalating obstacle, visual choices, "
                  "emotional payoff. Each action must advance the story. Narration total 85-110 words. "
                  "Write 14-17 spoken words per scene, at least 80 words in total. "
                  "Avoid existing franchises. Return the JSON contract. Relevant verified lessons: "
                  + prompt_context(store, topic + " cinematic"))
        for attempt in range(3):
            with gpu_slot(store):
                story = Ollama(store=store).generate(prompt, schema=OUTLINE)
            try:
                story = self.expand_narration(story, store)
                with gpu_slot(store):
                    review = Ollama(store=store).generate(
                        "Critique this fictional short. Score hook, causal progression, payoff and "
                        "specificity from 0 to 100. Identify weaknesses honestly. JSON only. "
                        + json.dumps(story), schema=CRITIQUE)
                scores = [review.get(k) for k in ("hook", "progression", "payoff", "specificity")]
                if all(type(x) is int and 65 <= x <= 100 for x in scores):
                    return dict(story, story_review=review, style=style)
                prompt += " Revise using this critique: " + json.dumps(review)
            except ValueError as exc:
                prompt += " Correct this validation failure: " + str(exc) + ". Count spoken words carefully."
        raise ValueError("Story failed the bounded creative review")


class CinematicStoryboard:
    """Assign varied, motivated camera coverage and explicit production instructions."""
    SHOTS = (("close-up", "slow push", "shallow"),
             ("wide establishing", "lateral track", "deep"),
             ("medium", "slow push", "moderate"),
             ("over-the-shoulder", "locked", "shallow"),
             ("reaction close-up", "subtle pull", "shallow"),
             ("wide", "slow pull", "deep"),
             ("medium", "lateral track", "moderate"),
             ("close-up", "locked", "shallow"))

    @tracked
    def build(self, story):
        validate_outline(story)
        result = []
        for i, scene in enumerate(story["scenes"]):
            size, movement, depth = self.SHOTS[i]
            lighting = ("motivated directional light with soft fill" if i < len(story["scenes"])-1
                        else "warmer resolved light")
            composition = "subject on a third, clear foreground and background separation"
            prompt = (f"{STYLE_PROMPTS[story['style']]}. Vertical 9:16. "
                      f"Original protagonist: {story['character']}. Environment: {story['environment']}. "
                      f"Location: {scene['location']}. Action and pose: {scene['action']}. "
                      f"Expression: {scene['emotion']}. Shot: {size}. Lighting: {lighting}. "
                      f"Depth of field: {depth}. Composition: {composition}. No text or watermark.")
            result.append(dict(scene, id=f"shot-{i+1}", camera=movement, shot_size=size,
                               lighting=lighting, depth_of_field=depth, composition=composition,
                               transition="cut", image_prompt=prompt,
                               animation_prompt=f"{scene['action']}. Camera: {movement}.",
                               narration=scene["narration"], dialogue="", speaker="",
                               characters=["protagonist"], duration=45/len(story["scenes"])))
        return result


def require_cuda():
    base = local_url(os.getenv("COMFY_URL", "http://127.0.0.1:8188"))
    stats = json.loads(request(base + "/system_stats", timeout=10))
    if not any(d.get("type") == "cuda" and d.get("vram_total", 0) > 0 for d in stats.get("devices", [])):
        raise RuntimeError("Cinematic production requires a CUDA ComfyUI device")
    return stats


def graph(name):
    return json.loads((Path(__file__).resolve().parents[2] / "workflows" / name).read_text(encoding="utf-8"))


def cached_asset(path, key, generate):
    path = Path(path)
    manifest = path.with_suffix(".json")
    if path.is_file() and manifest.is_file():
        saved = json.loads(manifest.read_text(encoding="utf-8"))
        if saved.get("key") == key and saved.get("sha") == digest(path):
            return path
    path.parent.mkdir(parents=True, exist_ok=True)
    generate(path)
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError("Image generation produced no asset")
    manifest.write_text(json.dumps({"key": key, "sha": digest(path)}), encoding="utf-8")
    return path


class ImageGenerationAgent:
    def __init__(self, store):
        self.store = store

    @tracked
    def text_image(self, path, prompt, seed):
        workflow = graph("z-image-text.json")
        workflow["8"]["inputs"]["seed"] = seed
        with gpu_slot(self.store), resource_monitor() as resources:
            comfy_image(workflow, prompt, path, self.store, allow_reduction=False)
        return resources

    @tracked
    def conditioned(self, path, prompt, reference, seed):
        workflow = graph("z-image-cartoon.json")
        with gpu_slot(self.store), resource_monitor() as resources:
            uploaded = upload_reference(reference)
            workflow = replace_workflow(workflow, {"{{REFERENCE_IMAGE}}": uploaded})
            workflow["9"]["inputs"]["seed"] = seed
            comfy_image(workflow, prompt, path, self.store, allow_reduction=False)
        return resources


def comparison_sheet(paths, output, labels):
    from PIL import Image, ImageDraw
    tile_w, tile_h = 270, 480
    sheet = Image.new("RGB", (tile_w * len(paths), tile_h + 26), "#181818")
    draw = ImageDraw.Draw(sheet)
    for i, (path, label) in enumerate(zip(paths, labels)):
        with Image.open(path) as im:
            im.thumbnail((tile_w, tile_h))
            sheet.paste(im.convert("RGB"), (i*tile_w + (tile_w-im.width)//2, (tile_h-im.height)//2))
        draw.text((i*tile_w+8, tile_h+5), label, fill="white")
    sheet.save(output)
    return output


class VisualQualityCritic:
    """Scores are provisional until calibrated against human-reviewed samples."""
    @tracked
    def evaluate(self, image, character, environment, scene, folder, store):
        from .vision import vision_json
        sheet = Path(folder) / "comparison.png"
        comparison_sheet([character, environment, image], sheet, ["Character", "Environment", "Candidate"])
        prompt = ("Compare the candidate to the character and environment references. "
                  "Judge identity, anatomy, composition, lighting, artifacts and scene action. "
                  "Return JSON with integer score (0-100), boolean identity, boolean anatomy, "
                  "boolean artifacts_absent, and reason. Scene action: " + scene["action"])
        with gpu_slot(store):
            review = vision_json(sheet, prompt)
        score = review.get("score")
        review["accepted"] = (type(score) is int and 70 <= score <= 100 and
                              all(review.get(k) is True for k in ("identity", "anatomy", "artifacts_absent")))
        return review


def generate_assets(store, story, scenes, folder, job):
    require_cuda()
    folder = Path(folder)
    agent, critic = ImageGenerationAgent(store), VisualQualityCritic()
    style = STYLE_PROMPTS[story["style"]]
    def reference(name, prompt, seed):
        path = folder / "references" / (name + ".png")
        key = fingerprint([prompt, seed, graph("z-image-text.json")])
        shared = folder.parent.parent / "cinematic-references" / (key + ".png")
        cached_asset(shared, key, lambda out: agent.text_image(out, prompt, seed))
        def copy_reference(out):
            import shutil
            shutil.copyfile(shared, out)
        return cached_asset(path, key + digest(shared), copy_reference)
    character = reference("character", f"{style}. Character reference portrait, full body, neutral pose, "
                          f"plain background. {story['character']}. No text.", 110)
    environment = reference("environment", f"{style}. Wide environment reference, no characters. "
                            + story["environment"], 111)
    images, reports = [], []
    for i, scene in enumerate(scenes):
        shot = folder / scene["id"]
        shot.mkdir(exist_ok=True)
        key = fingerprint([scene, digest(character), digest(environment), "z-image-v1"])
        selected = shot / "selected.png"
        manifest = shot / "review.json"
        if selected.is_file() and manifest.is_file():
            saved = json.loads(manifest.read_text(encoding="utf-8"))
            if saved.get("key") == key and saved.get("sha") == digest(selected) and saved.get("accepted"):
                images.append(str(selected))
                reports.append(saved)
                continue
        candidates = []
        for n in range(2):
            candidate = shot / f"candidate-{n}.png"
            seed = int(fingerprint([key, n])[:8], 16)
            resources = {}
            def generate(out):
                resources.update(agent.conditioned(out, scene["image_prompt"], character, seed))
            cached_asset(candidate, fingerprint([key, n]), generate)
            review = critic.evaluate(candidate, character, environment, scene, shot, store)
            candidates.append(dict(review, candidate=str(candidate), resources=resources))
        eligible = [c for c in candidates if c["accepted"]]
        if not eligible:
            manifest.write_text(json.dumps({"key": key, "candidates": candidates}, indent=2), encoding="utf-8")
            raise ValueError("No candidate passed visual review for " + scene["id"])
        winner = max(eligible, key=lambda c: c["score"])
        import shutil
        shutil.copyfile(winner["candidate"], selected)
        report = {"key": key, "sha": digest(selected), "accepted": True, "candidates": candidates}
        manifest.write_text(json.dumps(report, indent=2), encoding="utf-8")
        images.append(str(selected))
        reports.append(report)
        with store.db:
            store.event(job, "CINEMATIC_SCENE_REVIEW", json.dumps({"scene": scene["id"],
                        "score": winner["score"], "provisional": True}))
    comparison_sheet(images, folder / "contact-sheet.png", [s["id"] for s in scenes])
    return images, reports


class ProfessionalEditor:
    """Sequential 30 fps editing with varied camera moves and restrained captions."""
    @tracked
    def render(self, folder, images, voice, timings, scenes, animation):
        import subprocess
        folder = Path(folder).resolve()
        clips = folder / "cinematic-clips"
        clips.mkdir(exist_ok=True)
        ffmpeg = media.executable("ffmpeg")
        video_mode = animation.get("method") == "comfy_video"
        inputs = animation["clips"] if video_mode else images
        if not len(inputs) == len(timings) == len(scenes):
            raise ValueError("Cinematic timeline mismatch")
        for i, (source, duration) in enumerate(zip(inputs, timings)):
            out = clips / f"{i:02}.mp4"
            stamp = clips / f"{i:02}.json"
            key = fingerprint([digest(source), duration, scenes[i]["camera"], video_mode, 2])
            if out.is_file() and stamp.is_file():
                saved = json.loads(stamp.read_text(encoding="utf-8"))
                if saved.get("key") == key and saved.get("sha") == digest(out):
                    continue
            frames = max(1, round(duration * 30))
            if video_mode:
                inputs_args = ["-i", str(Path(source).resolve())]
                vf = ("fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                      f"tpad=stop_mode=clone:stop_duration={duration:.3f}")
            else:
                inputs_args = ["-loop", "1", "-i", str(Path(source).resolve())]
                move = scenes[i]["camera"]
                zoom = "1.03" if move == "locked" else f"min(1.0+on*0.00035,1.07)"
                x = (f"(iw-iw/zoom)*on/{frames}" if "lateral" in move else "iw/2-iw/zoom/2")
                vf = (f"scale=1152:2048:force_original_aspect_ratio=increase,crop=1152:2048,"
                      f"zoompan=z='{zoom}':x='{x}':y='ih/2-ih/zoom/2':d=1:s=1080x1920:fps=30")
            vf += ",eq=contrast=1.025:saturation=1.025,format=yuv420p"
            p = subprocess.run([ffmpeg, "-y", *inputs_args, "-vf", vf, "-t", str(duration),
                                "-an", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                                "-crf", "18", str(out)], capture_output=True, text=True, timeout=1800)
            if p.returncode:
                raise RuntimeError("Cinematic shot encoding failed")
            stamp.write_text(json.dumps({"key": key, "sha": digest(out)}), encoding="utf-8")
        listing = clips / "concat.txt"
        listing.write_text("".join(f"file '{i:02}.mp4'\n" for i in range(len(inputs))), encoding="utf-8")
        out = folder / "video.mp4"
        args = [ffmpeg, "-y", "-f", "concat", "-safe", "1", "-i", str(listing),
                "-i", str(Path(voice).resolve())]
        filters = ["[0:v]subtitles=captions.srt:force_style='FontSize=17,Outline=1.5,Shadow=0,MarginV=42'[v]"]
        audio = "[1:a]loudnorm[a]"
        manifest_path = os.getenv("CINEMATIC_AUDIO_MANIFEST")
        if manifest_path:
            assets = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
            beds = []
            for role in ("music", "ambience"):
                entry = assets.get(role)
                if not entry:
                    continue
                if not entry.get("license") or not entry.get("attribution") or not Path(entry["path"]).is_file():
                    raise ValueError("Audio assets require path, license and attribution")
                args += ["-stream_loop", "-1", "-i", str(Path(entry["path"]).resolve())]
                index = 2 + len(beds)
                filters.append(f"[{index}:a]volume=0.12,aresample=48000[bed{index}]")
                beds.append(f"[bed{index}]")
            if beds:
                filters += ["[1:a]asplit=2[voice][side]",
                            "".join(beds) + f"amix=inputs={len(beds)}:duration=longest[bed]",
                            "[bed][side]sidechaincompress=threshold=0.03:ratio=6[duck]"]
                audio = "[voice][duck]amix=inputs=2:duration=first,loudnorm[a]"
        filters.append(audio)
        args += ["-filter_complex", ";".join(filters), "-map", "[v]", "-map", "[a]",
                 "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "18",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
                 "-movflags", "+faststart", str(out)]
        p = subprocess.run(args, cwd=folder, capture_output=True, text=True, timeout=3600)
        if p.returncode:
            raise RuntimeError("Cinematic final encoding failed")
        (folder / "cinematic-render.json").write_text(json.dumps({
            "video": digest(out), "images": [digest(p) for p in images],
            "timings": timings, "motion": animation["method"]}), encoding="utf-8")
        return out


def final_review(video, images, timings, story, folder, store, scene_reports):
    from .vision import vision_json_many
    import re
    import subprocess
    folder = Path(folder)
    manifest = json.loads((folder / "cinematic-render.json").read_text(encoding="utf-8"))
    if manifest["video"] != digest(video) or manifest["images"] != [digest(p) for p in images]:
        raise ValueError("Cinematic render integrity failure")
    if manifest["timings"] != timings or len(images) != len(timings):
        raise ValueError("Cinematic timeline changed")
    report = media.qc(video)
    media.run([media.executable("ffmpeg"), "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], 1800)
    cues = read_cues(folder / "captions.srt")
    if not cues or any(b <= a or b > sum(timings)+0.1 or len(t.split()) > 8 for a, b, t in cues):
        raise ValueError("Invalid cinematic captions")
    p = subprocess.run([media.executable("ffmpeg"), "-i", str(video), "-vn", "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=900)
    match = re.search(r"max_volume:\s*(-?[\d.]+) dB", p.stderr)
    if p.returncode or not match or float(match[1]) >= 0:
        raise ValueError("Audio clipping or missing volume measurement")
    sheets, offset = [], 0.0
    for i, duration in enumerate(timings):
        for fraction in (.25, .75):
            frame = media.sample_frame(video, folder, offset + duration*fraction, f"qc-{i}-{fraction}.png")
            sheet = folder / f"review-{i}-{fraction}.png"
            comparison_sheet([folder / "references/character.png", folder / "references/environment.png", frame],
                             sheet, ["Character", "Environment", "Video frame"])
            sheets.append(sheet)
        offset += duration
    with gpu_slot(store):
        reviews = vision_json_many(sheets, "Compare video frame to character and environment references. "
            "Assess identity, anatomy, lighting, composition and artifacts. Return JSON with integer score "
            "(0-100), boolean identity, boolean anatomy, boolean artifacts_absent, and reason.")
    passed = len(reviews) == len(sheets) and all(
        type(r.get("score")) is int and 70 <= r["score"] <= 100 and
        all(r.get(k) is True for k in ("identity", "anatomy", "artifacts_absent")) for r in reviews)
    report.update(visual_reviews=reviews, provisional_scores=True, max_volume_db=float(match[1]),
                  story_review=story["story_review"], scenes=scene_reports,
                  motion=manifest["motion"], passed=passed,
                  rights_review="Human approval must verify asset rights and originality")
    (folder / "cinematic-qc.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if not passed:
        raise ValueError("Cinematic video visual review failed")
    return report


def produce_cinematic(store, jid, root):
    from .cartoon import AnimationAgent
    folder = (Path(root).resolve() / jid)
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        job = store.get(jid)
        state, data = job["state"], job["data"]
        if job["attempts"] >= 3:
            raise RuntimeError("Cinematic retry limit reached; inspect the failure")
        if state == "DISCOVERED":
            require_cuda()
            store.advance(jid, "VERIFIED", {"fiction": True, "sources": [],
                          "verification": "Original fictional cinematic story"})
        elif state == "VERIFIED":
            story = CreativeDirector().write(job["topic"], data.get("style", "stylized-3d"), store)
            store.checkpoint_draft(jid, story)
            store.advance(jid, "SCRIPTED", {"story": story})
        elif state == "SCRIPTED":
            story = data["story"]
            scenes = CinematicStoryboard().build(story)
            story = dict(story, scenes=scenes, narration=" ".join(s["narration"] for s in scenes))
            store.advance(jid, "STORYBOARDED", {"story": story})
        elif state == "STORYBOARDED":
            story = data["story"]
            scenes = story["scenes"]
            images, reviews = generate_assets(store, story, scenes, folder, jid)
            animation = AnimationAgent().prepare(images, scenes, folder, store, jid)
            characters = [{"id": "protagonist", "profile": {"name": "protagonist"}}]
            voice, duration, timings = cached_voice([dict(s, sound="") for s in scenes], characters, folder)
            if not 30 <= duration <= 60:
                raise ValueError("Measured cinematic narration must be 30–60 seconds")
            store.advance(jid, "ASSETS_READY", {"images": images, "scene_reviews": reviews,
                          "animation": animation, "voice": str(voice), "duration": duration,
                          "scene_timings": timings})
        elif state == "ASSETS_READY":
            video = ProfessionalEditor().render(folder, data["images"], data["voice"], data["scene_timings"],
                                                data["story"]["scenes"], data["animation"])
            store.advance(jid, "RENDERED", artifact=video)
        elif state == "RENDERED":
            report = final_review(job["artifact"], data["images"], data["scene_timings"],
                                  data["story"], folder, store, data["scene_reviews"])
            store.advance(jid, "QC_PASSED", {"qc": report})
        elif state == "QC_PASSED":
            store.advance(jid, "AWAITING_APPROVAL")
        else:
            return job


def revise_scene(store, jid, scene_id, note):
    """Invalidate only a pre-approval shot and its downstream preview."""
    if not isinstance(note, str) or not note.strip() or len(note) > 300:
        raise ValueError("A short visual revision note is required")
    with store.db:
        store.db.execute("BEGIN IMMEDIATE")
        job = store.get(jid)
        if job["data"].get("mode") != MODE or job["state"] not in (
                "STORYBOARDED", "ASSETS_READY", "RENDERED", "QC_PASSED", "AWAITING_APPROVAL"):
            raise ValueError("Cinematic scene cannot be revised in this state")
        data = job["data"]
        scene = next((s for s in data["story"]["scenes"] if s["id"] == scene_id), None)
        if not scene:
            raise ValueError("Unknown cinematic scene")
        revision = scene.get("revision", 0) + 1
        if revision > 3:
            raise ValueError("Scene revision limit reached")
        scene.update(revision=revision, image_prompt=scene["image_prompt"] +
                     f" Revision {revision}: {note.strip()}.")
        for key in ("images", "scene_reviews", "animation", "voice", "duration", "scene_timings", "qc"):
            data.pop(key, None)
        store.db.execute("DELETE FROM approval_tokens WHERE job=?", (jid,))
        store.db.execute("UPDATE jobs SET state='STORYBOARDED',data=?,artifact=NULL,hash=NULL,"
                         "approved_hash=NULL,expires=NULL,approver=NULL,attempts=0,updated=? WHERE id=?",
                         (json.dumps(data), time.time(), jid))
        store.event(jid, "CINEMATIC_SCENE_REVISION", scene_id + " revision " + str(revision))
