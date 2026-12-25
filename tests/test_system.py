import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from content_system.store import Store, STAGES
from content_system.integrations import callback, publish
from content_system.pipeline import validate_story, DEMO
from content_system.providers import local_url, gpu_slot


class SystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "test.db")

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def awaiting(self):
        jid = self.store.create("A topic")
        artifact = self.root / "video.mp4"
        artifact.write_bytes(b"video")
        for state in STAGES[1:8]:
            self.store.advance(jid, state, artifact=artifact if state == "RENDERED" else None)
        return jid, artifact

    def test_transitions_and_dedup(self):
        jid = self.store.create("  A Topic ")
        with self.assertRaises(Exception):
            self.store.create("a topic")
        with self.assertRaises(ValueError):
            self.store.advance(jid, "RENDERED")
        with self.assertRaises(ValueError):
            self.store.advance(jid, "APPROVED")

    def test_approval_gate_and_mutation(self):
        jid, artifact = self.awaiting()
        with self.assertRaises(PermissionError):
            self.store.begin_publish(jid)
        with self.assertRaises(PermissionError):
            self.store.decide(jid, "approve", "bad", "good")
        self.store.decide(jid, "approve", "good", "good")
        artifact.write_bytes(b"changed")
        with self.assertRaises(PermissionError):
            self.store.begin_publish(jid)

    def test_expiry_and_single_publish(self):
        jid, _ = self.awaiting()
        self.store.decide(jid, "approve", "1", "1", ttl=-1)
        with self.assertRaises(PermissionError):
            self.store.begin_publish(jid)
        with self.store.db:
            self.store.db.execute("UPDATE jobs SET expires=? WHERE id=?", (time.time()+60, jid))
        self.store.begin_publish(jid)
        with self.assertRaises(PermissionError):
            self.store.begin_publish(jid)
        self.store.published(jid, "remote")
        self.assertEqual(self.store.get(jid)["state"], "PUBLISHED")

    def test_reject_and_regenerate(self):
        for action, expected in [("reject", "REJECTED"), ("regenerate", "REGENERATION_REQUESTED")]:
            if action == "regenerate":
                with self.store.db:
                    self.store.db.execute("UPDATE jobs SET topic_key='previous'")
            jid, _ = self.awaiting()
            self.store.decide(jid, action, "1", "1")
            self.assertEqual(self.store.get(jid)["state"], expected)
            with self.assertRaises(PermissionError):
                self.store.begin_publish(jid)

    def test_telegram_authentication(self):
        jid, _ = self.awaiting()
        with self.store.db:
            self.store.db.execute("INSERT INTO approval_tokens VALUES(?,?,?)",
                                  (jid, "nonce", self.store.get(jid)["hash"]))
        update = {"callback_query": {"from": {"id": 1}, "message": {"chat": {"id": 2}},
                                     "data": f"approve:{jid}:nonce"}}
        with self.assertRaises(PermissionError):
            callback(self.store, update, "9", "2")
        with self.assertRaises(PermissionError):
            callback(self.store, update, "1", "9")
        callback(self.store, update, "1", "2")
        with self.assertRaises(ValueError):
            callback(self.store, update, "1", "2")

    def test_memory_and_restart(self):
        self.store.remember("lesson", "GPU memory", "reduce context", True)
        self.store.remember("hypothesis", "GPU", "unverified", False)
        other = Store(self.root / "test.db")
        try:
            self.assertEqual(len(other.recall("GPU")), 1)
        finally:
            other.close()

    def test_gpu_serialization(self):
        with gpu_slot(self.store):
            with self.assertRaises(RuntimeError):
                with gpu_slot(self.store):
                    pass
        with gpu_slot(self.store):
            pass

    def test_provider_and_story_validation(self):
        with self.assertRaises(ValueError):
            local_url("http://example.com")
        self.assertEqual(validate_story(DEMO), DEMO)
        with self.assertRaises(ValueError):
            validate_story({"title": "", "narration": "x"})

    def test_cli_parser_regression(self):
        import sys
        from content_system.cli import main
        with patch.object(sys, "argv", ["content-system", "--help"]):
            with self.assertRaises(SystemExit) as e:
                main()
            self.assertEqual(e.exception.code, 0)

    def test_regeneration_is_idempotent(self):
        jid, _ = self.awaiting()
        self.store.decide(jid, "regenerate", "1", "1")
        child = self.store.regenerate(jid)
        self.assertEqual(child, self.store.regenerate(jid))
        self.assertEqual(self.store.get(child)["state"], "DISCOVERED")
        with self.assertRaises(PermissionError):
            self.store.begin_publish(child)

    def test_verified_lesson_requires_successful_test(self):
        from content_system.context import SelfLearningSkill
        skill = SelfLearningSkill(self.store)
        def fail():
            raise ValueError("test failed")
        with self.assertRaises(ValueError):
            skill.record_tested_solution("GPU", "solution", fail)
        self.assertEqual(skill.lessons("GPU"), [])
        skill.record_tested_solution("GPU", "solution", lambda: None)
        self.assertEqual(len(skill.lessons("GPU")), 1)

    def test_failed_jobs_do_not_repeat_in_worker(self):
        from content_system.worker import tick
        jid = self.store.create("failed job")
        self.store.failure(jid, ValueError())
        with patch("content_system.worker.produce") as produce:
            tick(self.store, self.root)
            produce.assert_not_called()

    def test_live_publish_disabled(self):
        jid, _ = self.awaiting()
        with patch.dict("os.environ", {"YOUTUBE_ENABLED": "false"}):
            with self.assertRaises(PermissionError):
                publish(self.store, jid, dry_run=False)
        self.assertTrue(publish(self.store, jid)["dry_run"])

    def test_pipeline_resumes_and_stops_for_approval(self):
        from content_system.pipeline import produce
        jid = self.store.create("fiction", {"demo": True})
        image = self.root / "image.png"
        audio = self.root / "voice.wav"
        video = self.root / "video.mp4"
        video.write_bytes(b"video")
        with patch("content_system.pipeline.media.artwork", return_value=image), \
             patch("content_system.pipeline.media.narrate_aligned", return_value=(audio, 12, "measured")), \
             patch("content_system.pipeline.media.captions"), \
             patch("content_system.pipeline.media.render", return_value=video), \
             patch("content_system.pipeline.media.qc", return_value={"passed": True}):
            result = produce(self.store, jid, self.root)
            self.assertEqual(result["state"], "AWAITING_APPROVAL")
            self.assertEqual(produce(self.store, jid, self.root)["state"], "AWAITING_APPROVAL")

    def test_oom_recovery_records_verified_lesson(self):
        from content_system.providers import Ollama
        import urllib.error
        import io
        model = Ollama("local:latest", store=self.store)
        err = urllib.error.HTTPError("http://localhost", 500, "error", {}, io.BytesIO(b"out of memory"))
        responses = [err, b'{"response":"{\\"ok\\":true}"}', b'{}']
        def fake(*args, **kwargs):
            value = responses.pop(0)
            if isinstance(value, Exception):
                raise value
            return value
        with patch.object(model, "tags", return_value=[{"name": "local:latest"}]), \
             patch("content_system.providers.request", side_effect=fake):
            self.assertEqual(model.generate("test"), {"ok": True})
        self.assertEqual(len(self.store.recall("Ollama CUDA local")), 1)


if __name__ == "__main__":
    unittest.main()
