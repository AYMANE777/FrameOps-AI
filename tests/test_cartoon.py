import json
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from content_system import cartoon, media
from content_system.store import Store, STAGES


class CartoonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "runtime.sqlite")
        self.memory = cartoon.CartoonStore(self.store)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_story_validation_and_storyboard(self):
        story = cartoon.demo_story()
        self.assertEqual(len(story["scenes"]), 6)
        chars = cartoon.CharacterDesigner().select(story, self.memory, self.root)
        scenes = cartoon.StoryboardAgent().build(story, chars)
        self.assertEqual(scenes[0]["character_ids"], [chars[0]["id"]])
        self.assertIn("teal", scenes[0]["prompt"])
        self.assertIn("Location:", scenes[0]["prompt"])
        story["scenes"][0]["characters"] = ["Unknown"]
        with self.assertRaises(ValueError):
            cartoon.validate_story(story)

    def test_story_writer_uses_configured_provider_and_normalizes_ids(self):
        story = cartoon.demo_story()
        story["scenes"][0]["id"] = "Scene One"
        with patch("content_system.cartoon.Ollama.generate", return_value=story) as generate:
            result = cartoon.CartoonStoryWriter().write("a door", self.store, 45)
        self.assertEqual(result["scenes"][0]["id"], "shot-1")
        self.assertEqual(sum(s["duration"] for s in result["scenes"]), 45)
        self.assertEqual(generate.call_args.kwargs["schema"], cartoon.STORY_SCHEMA)

    def test_character_reference_survives_restart_and_detects_tampering(self):
        profile = cartoon.demo_story()["characters"][0]
        first = self.memory.character(profile, self.root)
        other = Store(self.root / "runtime.sqlite")
        try:
            second = cartoon.CartoonStore(other).character(dict(profile, color="orange"), self.root)
            self.assertEqual(first["id"], second["id"])
            self.assertEqual(second["profile"]["color"], "teal")
            Path(first["reference"]).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                cartoon.CartoonStore(other).character(profile, self.root)
        finally:
            other.close()

    def test_comfy_reference_and_scene_cache(self):
        story = cartoon.demo_story()
        chars = cartoon.CharacterDesigner().select(story, self.memory, self.root)
        scene = cartoon.StoryboardAgent().build(story, chars)[0]
        workflow = self.root / "workflow.json"
        workflow.write_text(json.dumps({"1": {"class_type": "LoadImage", "inputs": {"image": "{{REFERENCE_IMAGE}}"}}}))
        calls = []
        def generate(graph, prompt, output, store):
            calls.append(graph)
            output.write_bytes(b"generated")
        with patch.dict(os.environ, {"CARTOON_COMFY_WORKFLOW": str(workflow)}), \
             patch("content_system.cartoon.upload_reference", return_value="ref.png"), \
             patch("content_system.cartoon.resource_monitor", return_value=nullcontext({})), \
             patch("content_system.cartoon.comfy_image", side_effect=generate):
            agent = cartoon.CartoonImageAgent(self.store, self.memory, "comfy")
            one = agent.generate("job", scene, chars, self.root / "shot")
            two = agent.generate("job", scene, chars, self.root / "shot")
            self.assertEqual(one, two)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["1"]["inputs"]["image"], "ref.png")
            agent.generate("job", scene, chars, self.root / "shot", version=1)
            self.assertEqual(len(calls), 2)

    def test_illustration_and_animation_fallback(self):
        story = cartoon.demo_story()
        chars = cartoon.CharacterDesigner().select(story, self.memory, self.root)
        scenes = cartoon.StoryboardAgent().build(story, chars)
        with patch.dict(os.environ, {"CARTOON_ANIMATION_WORKFLOW": ""}):
            image = cartoon.CartoonImageAgent(self.store, self.memory, "illustration").generate(
                "job", scenes[0], chars, self.root / "shot")
            animation = cartoon.AnimationAgent().prepare([image], [scenes[0]], self.root, self.store, "job")
        self.assertTrue(image.is_file())
        self.assertEqual(animation["method"], "ffmpeg_pan_zoom")

    def test_animation_requires_matching_measured_benchmark(self):
        workflow = self.root / "workflow.json"
        workflow.write_text("{}")
        with patch.dict(os.environ, {"CARTOON_ANIMATION_BENCHMARK": ""}):
            with self.assertRaises(RuntimeError):
                cartoon.verified_animation_workflow(workflow)
        report = self.root / "report.json"
        report.write_text(json.dumps({"passed": True, "workflow_sha256": "wrong", "gpu": "test", "peak_mib": 4000}))
        with patch.dict(os.environ, {"CARTOON_ANIMATION_BENCHMARK": str(report)}), \
             patch("content_system.cartoon.gpu_signature", return_value="test"):
            with self.assertRaises(RuntimeError):
                cartoon.verified_animation_workflow(workflow)

    def test_comfy_video_provider_uses_local_reference(self):
        from content_system.providers import comfy_video
        calls = []
        def request(url, payload=None, **kwargs):
            calls.append((url, payload))
            if url.endswith("/prompt"):
                return b'{"prompt_id":"p"}'
            if "/history/" in url:
                return b'{"p":{"outputs":{"1":{"gifs":[{"filename":"clip.mp4","subfolder":"","type":"output"}]}}}}'
            if "/view?" in url:
                return b"video"
            return b"{}"
        graph = {"1": {"class_type": "LoadImage", "inputs": {"image": "{{REFERENCE_IMAGE}}"}}}
        with patch("content_system.providers.upload_reference", return_value="ref.png"), \
             patch("content_system.providers.request", side_effect=request):
            clip = comfy_video(graph, self.root / "ref.png", "move", self.root / "clip")
        self.assertEqual(clip.read_bytes(), b"video")
        self.assertEqual(calls[0][1]["prompt"]["1"]["inputs"]["image"], "ref.png")
        self.assertTrue(calls[-1][0].endswith("/free"))

    def test_voice_agent_aligns_scene_timings(self):
        def synth(text, folder, provider, index):
            path = folder / "voice.wav"
            with wave.open(str(path), "wb") as w:
                w.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                w.writeframes(b"\0\0" * 8000)
            media.write_cues([(0, 1, text)], folder)
            return path, 1.0, "measured"
        story = cartoon.demo_story()
        chars = [{"profile": story["characters"][0]}]
        with patch("content_system.cartoon.media.narrate_aligned", side_effect=synth):
            voice, seconds, timings = cartoon.VoiceAudioAgent().generate(story["scenes"], chars, self.root)
        self.assertEqual(seconds, 8)
        self.assertEqual(timings[0], 2)
        self.assertEqual(cartoon.read_cues(self.root / "captions.srt")[-1][1], 8)
        self.assertTrue(voice.is_file())

    def test_scene_invalidation_revokes_preview_and_cannot_touch_approved_job(self):
        job = self.store.create("cartoon", {"mode": cartoon.MODE})
        story = cartoon.demo_story()
        artifact = self.root / "video.mp4"
        artifact.write_bytes(b"video")
        for stage in STAGES[1:8]:
            self.store.advance(job, stage, {"story": story}, artifact if stage == "RENDERED" else None)
        self.memory.invalidate(job, "shot-1")
        state = self.store.get(job)
        self.assertEqual(state["state"], "STORYBOARDED")
        self.assertIsNone(state["hash"])
        self.assertEqual(state["data"]["scene_versions"]["shot-1"], 1)
        with self.assertRaises(PermissionError):
            self.store.begin_publish(job)
        for stage in STAGES[4:8]:
            self.store.advance(job, stage, artifact=artifact if stage == "RENDERED" else None)
        self.store.decide(job, "approve", "1", "1")
        with self.assertRaises(ValueError):
            self.memory.invalidate(job, "shot-1")

    def test_editor_renders_order_and_reuses_valid_shots(self):
        images = [self.root / f"{i}.png" for i in range(2)]
        for image in images:
            image.write_bytes(b"image")
        (self.root / "captions.srt").write_text("captions")
        voice = self.root / "voice.wav"
        voice.write_bytes(b"audio")
        calls = []
        def encode(args, **kwargs):
            calls.append(args)
            Path(args[-1]).write_bytes(b"clip")
            return subprocess.CompletedProcess(args, 0)
        def mux(args, *unused):
            Path(args[-1]).write_bytes(b"video")
        with patch("content_system.cartoon.media.executable", return_value="ffmpeg"), \
             patch("subprocess.run", side_effect=encode), patch("content_system.cartoon.media.run", side_effect=mux):
            editor = cartoon.ShortsEditingAgent()
            editor.render(self.root, images, voice, [2, 3])
            editor.render(self.root, images, voice, [2, 3])
        self.assertEqual(len(calls), 2)
        self.assertIn("1080:1920", calls[0][calls[0].index("-vf")+1])

    def test_cartoon_regeneration_preserves_mode_and_approval_gate(self):
        job = self.store.create("cartoon", {"mode": cartoon.MODE, "cartoon_demo": True, "art": "illustration"})
        artifact = self.root / "video.mp4"
        artifact.write_bytes(b"video")
        for stage in STAGES[1:8]:
            self.store.advance(job, stage, artifact=artifact if stage == "RENDERED" else None)
        self.store.decide(job, "regenerate", "1", "1")
        child = self.store.regenerate(job)
        self.assertEqual(self.store.get(child)["data"]["mode"], cartoon.MODE)
        self.assertTrue(self.store.get(child)["data"]["cartoon_demo"])
        with self.assertRaises(PermissionError):
            self.store.begin_publish(child)


if __name__ == "__main__":
    unittest.main()
