import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from content_system import cinematic as c
from content_system.cartoon import choose_art
from content_system.store import Store


def outline():
    return {"title": "The lantern", "character": "A river otter with a pale muzzle",
            "environment": "A rocky riverbank in a storm",
            "scenes": [{"purpose": f"Beat {i}", "action": f"Action {i}",
                        "narration": "The little otter carried the lantern through the cold river toward the distant shore.",
                        "emotion": "determined", "location": "riverbank", "sound": "rain"} for i in range(6)]}


class CinematicTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = Store(self.root / "test.sqlite")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_storyboard_has_distinct_coverage_and_contract(self):
        story = dict(outline(), style="animal-story")
        scenes = c.CinematicStoryboard().build(story)
        self.assertEqual(len(scenes), 6)
        self.assertGreaterEqual(len({s["shot_size"] for s in scenes}), 4)
        for s in scenes:
            for k in ("purpose", "image_prompt", "animation_prompt", "lighting", "composition", "depth_of_field"):
                self.assertTrue(s[k])

    def test_reject_repeated_actions_and_short_scripts(self):
        story = outline()
        story["scenes"][1]["action"] = story["scenes"][0]["action"]
        with self.assertRaises(ValueError):
            c.validate_outline(story)
        story = outline()
        story["scenes"][0]["narration"] = "Run."
        with self.assertRaises(ValueError):
            c.validate_outline(story)

    def test_cuda_check_rejects_cpu(self):
        with patch.object(c, "request", return_value=b'{"devices":[{"type":"cpu","vram_total":123}]}'):
            with self.assertRaises(RuntimeError):
                c.require_cuda()

    def test_default_art_never_silently_uses_illustration(self):
        with patch("content_system.cartoon.z_models_available", return_value=False), \
             patch.dict("os.environ", {"CARTOON_COMFY_WORKFLOW": ""}):
            with self.assertRaises(RuntimeError):
                choose_art()

    def test_cache_checks_content(self):
        path = self.root / "image.png"
        calls = []
        def generate(p):
            calls.append(1)
            p.write_bytes(b"asset")
        c.cached_asset(path, "key", generate)
        c.cached_asset(path, "key", generate)
        path.write_bytes(b"changed")
        c.cached_asset(path, "key", generate)
        self.assertEqual(len(calls), 2)

    def test_revision_invalidates_preview_and_is_bounded(self):
        story = dict(outline(), style="animal-story")
        story["scenes"] = c.CinematicStoryboard().build(story)
        jid = self.store.create("test", {"mode": c.MODE})
        for stage in ("VERIFIED", "SCRIPTED", "STORYBOARDED"):
            self.store.advance(jid, stage, {"story": story} if stage == "SCRIPTED" else None)
        artifact = self.root / "video.mp4"
        artifact.write_bytes(b"preview")
        for stage in ("ASSETS_READY", "RENDERED", "QC_PASSED", "AWAITING_APPROVAL"):
            self.store.advance(jid, stage, artifact=artifact if stage == "RENDERED" else None)
        c.revise_scene(self.store, jid, "shot-2", "Improve lighting")
        job = self.store.get(jid)
        self.assertEqual(job["state"], "STORYBOARDED")
        self.assertIsNone(job["hash"])
        self.assertEqual(job["data"]["story"]["scenes"][1]["revision"], 1)
        for _ in range(2):
            c.revise_scene(self.store, jid, "shot-2", "Improve lighting")
        with self.assertRaises(ValueError):
            c.revise_scene(self.store, jid, "shot-2", "Improve lighting")

    def test_revision_cannot_edit_approved_job(self):
        jid = self.store.create("approved", {"mode": c.MODE})
        artifact = self.root / "video.mp4"
        artifact.write_bytes(b"preview")
        for stage in ("VERIFIED", "SCRIPTED", "STORYBOARDED", "ASSETS_READY", "RENDERED",
                      "QC_PASSED", "AWAITING_APPROVAL"):
            self.store.advance(jid, stage, artifact=artifact if stage == "RENDERED" else None)
        self.store.decide(jid, "approve", "1", "1")
        with self.assertRaises(ValueError):
            c.revise_scene(self.store, jid, "shot-1", "Change lighting")
