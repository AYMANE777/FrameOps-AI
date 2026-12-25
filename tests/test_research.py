import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from content_system import research, media
from content_system.pipeline import source_sentences, verify_story
from content_system.store import Store, process_alive


class ResearchTests(unittest.TestCase):
    def test_youtube_check_without_credentials_never_contacts_api(self):
        from content_system.integrations import youtube_check
        status = {"youtube": {"token_file_exists": False, "windows_credential_present": False}}
        with patch("content_system.integrations.readiness", return_value=status), \
             patch("content_system.integrations.youtube_service") as service:
            self.assertFalse(youtube_check()["authorized"])
            service.assert_not_called()

    def test_vision_json_fences(self):
        from content_system.vision import parse_vision_json
        self.assertEqual(parse_vision_json('```json\n{"left":"red"}\n'), {"left": "red"})
        self.assertEqual(parse_vision_json('{"left":"red"}```'), {"left": "red"})
        with self.assertRaises(ValueError):
            parse_vision_json('{"left":"red"} unexpected')

    def test_telegram_callback_payload_fits_limit(self):
        from content_system.integrations import approval_markup
        buttons = approval_markup("a" * 32, "b" * 20)["inline_keyboard"][0]
        self.assertEqual([b["text"] for b in buttons], ["Approve", "Reject", "Regenerate"])
        self.assertTrue(all(len(b["callback_data"].encode()) <= 64 for b in buttons))

    def test_telegram_all_actions_locally(self):
        from content_system.integrations import callback
        from content_system.store import STAGES
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"test.db")
            try:
                for action, state in (("approve", "APPROVED"), ("reject", "REJECTED"),
                                      ("regenerate", "REGENERATION_REQUESTED")):
                    jid = store.create(action)
                    video = Path(tmp)/(action + ".mp4")
                    video.write_bytes(b"preview")
                    for stage in STAGES[1:8]:
                        store.advance(jid, stage, artifact=video if stage == "RENDERED" else None)
                    with store.db:
                        store.db.execute("INSERT INTO approval_tokens VALUES(?,?,?)",
                                         (jid, "nonce", store.get(jid)["hash"]))
                    update = {"callback_query": {"from": {"id": 1}, "message": {"chat": {"id": 2}},
                                                "data": f"{action}:{jid}:nonce"}}
                    callback(store, update, "1", "2")
                    self.assertEqual(store.get(jid)["state"], state)
                    with self.assertRaises(ValueError):
                        callback(store, update, "1", "2")
            finally:
                store.close()

    def test_url_allowlist(self):
        self.assertTrue(research.allowed("https://www.nasa.gov/article/"))
        for url in ("http://nasa.gov", "https://nasa.gov.evil.test", "https://nasa.gov@evil.test",
                    "https://127.0.0.1", "https://nasa.gov:8443"):
            self.assertFalse(research.allowed(url), url)
        self.assertEqual(research.publisher("https://feeds.npr.org/1"), "npr.org")

    def test_rank_freshness_and_trend_link(self):
        now = time.time()
        rows = [{"title": "NASA launch update", "trend": "NASA launch", "timestamp": now, "url": "a"},
                {"title": "An unrelated article", "trend": "NASA launch", "timestamp": now, "url": "c"},
                {"title": "NASA launch", "timestamp": now-10*86400, "url": "b"}]
        self.assertEqual([r["url"] for r in research.rank("NASA launch", rows, now)], ["a"])

    def test_research_tries_second_article_from_publisher(self):
        now = time.time()
        rows = [{"title": "NASA launch", "source": source, "url": url, "timestamp": now}
                for source, url in (("a", "1"), ("a", "2"), ("b", "3"))]
        def extract(row):
            if row["url"] == "1":
                raise ValueError("unavailable")
            return dict(row, excerpt="A sufficiently detailed article.")
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"test.db")
            try:
                with patch.object(research, "search_articles", return_value=rows), \
                     patch.object(research, "snapshot", return_value=[]), \
                     patch.object(research, "extract", side_effect=extract):
                    result = research.evidence("NASA launch", store)
                self.assertEqual({r["source"] for r in result}, {"a", "b"})
                summary = store.db.execute("SELECT data FROM research_cache WHERE key='last-extraction-summary'").fetchone()
                self.assertEqual(json.loads(summary[0])["ValueError"], 1)
            finally:
                store.close()

    def test_sentence_indexes_preserve_numbers(self):
        rows = [{"source": "a", "excerpt": "The launch was Dec. 18. The team arrived safely in Florida."}]
        self.assertIn("Dec. 18.", source_sentences(rows)[0]["sentences"][0])

    def test_article_keeps_inline_names_and_numbers(self):
        parser = research.ArticleParser()
        parser.feed("<article><p>NASA launched <b>two</b> satellites on Friday.</p></article>")
        self.assertEqual(" ".join(parser.parts), "NASA launched two satellites on Friday.")

    def test_model_cannot_support_claim_with_unrelated_quotes(self):
        sources = [{"source": "a", "excerpt": "The launch took place on Friday morning."},
                   {"source": "b", "excerpt": "The launch took place on Friday morning."}]
        claim = {"claim": "Tennessee defeated Iowa at Neyland Stadium", "supported": True,
                 "evidence": [{"source_index": 0, "sentence_index": 0},
                              {"source_index": 1, "sentence_index": 0}]}
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"test.db")
            try:
                with patch("content_system.pipeline.Ollama.generate", return_value={"claims": [claim]}):
                    with self.assertRaises(ValueError):
                        verify_story({"narration": claim["claim"]}, sources, store)
            finally:
                store.close()

    def test_verifier_cannot_omit_a_sentence(self):
        sources = [{"source": "a", "excerpt": "The launch took place on Friday morning."},
                   {"source": "b", "excerpt": "The launch took place on Friday morning."}]
        claim = {"claim": "Friday launch", "supported": True,
                 "evidence": [{"source_index": 0, "sentence_index": 0},
                              {"source_index": 1, "sentence_index": 0}]}
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"test.db")
            try:
                with patch("content_system.pipeline.Ollama.generate", return_value={"claims": [claim]}):
                    with self.assertRaises(ValueError):
                        verify_story({"narration": "Friday launch. Seven astronauts died."}, sources, store)
            finally:
                store.close()

    def test_claims_require_distinct_sources_and_valid_indexes(self):
        sources = [{"source": "a", "excerpt": "The launch took place on Friday morning."},
                   {"source": "b", "excerpt": "The launch took place on Friday morning."}]
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"test.db")
            try:
                claim = {"claim": "Friday launch", "supported": True,
                         "evidence": [{"source_index": 0, "sentence_index": 0},
                                      {"source_index": 1, "sentence_index": 0}]}
                with patch("content_system.pipeline.Ollama.generate", return_value={"claims": [claim]}):
                    self.assertIn("quote", verify_story({"narration": "Friday launch."}, sources, store)[0]["evidence"][0])
                claim["evidence"][1]["sentence_index"] = 100
                with patch("content_system.pipeline.Ollama.generate", return_value={"claims": [claim]}):
                    with self.assertRaises(ValueError):
                        verify_story({"narration": "Friday launch."}, sources, store)
            finally:
                store.close()

    def test_caption_cues(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = media.write_cues([(0, 1.25, "Hello world"), (1.25, 3, "Next phrase")], tmp)
            content = path.read_text(encoding="utf-8")
            self.assertIn("00:00:01,250 --> 00:00:03,000", content)
            self.assertNotIn("\\n", content)

    def test_comfy_oom_reduces_and_records_only_after_success(self):
        from content_system.providers import comfy_image
        submitted = []
        def fake_request(url, payload=None, **kwargs):
            if url.endswith("/prompt"):
                submitted.append(payload["prompt"])
                return json.dumps({"prompt_id": str(len(submitted))}).encode()
            if "/history/" in url:
                pid = url.rsplit("/", 1)[-1]
                entry = ({"status": {"status_str": "error", "messages": ["CUDA out of memory"]}}
                         if pid == "1" else {"outputs": {"1": {"images": [
                             {"filename": "test.png", "subfolder": "", "type": "output"}]}}})
                return json.dumps({pid: entry}).encode()
            return b"image" if "/view?" in url else b"{}"
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"test.db")
            try:
                graph = {"1": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 512, "height": 768}}}
                with patch("content_system.providers.request", side_effect=fake_request):
                    comfy_image(graph, "test", Path(tmp)/"image.png", store)
                self.assertEqual(submitted[1]["1"]["inputs"]["width"], 384)
                self.assertEqual(graph["1"]["inputs"]["width"], 512)
                self.assertTrue(store.recall("ComfyUI image resolution"))
            finally:
                store.close()

    def test_comfy_missing_models_are_reported(self):
        import io
        import urllib.error
        from content_system.providers import ComfyValidationError, comfy_image
        body = json.dumps({"node_errors": {"1": {"errors": [{"type": "value_not_in_list"}]}}}).encode()
        error = urllib.error.HTTPError("http://127.0.0.1:8188/prompt", 400, "Bad Request", {}, io.BytesIO(body))
        def request(url, payload=None):
            if url.endswith("/prompt"):
                raise error
            return b"{}"
        graph = {"1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": "missing.gguf"}}}
        with patch("content_system.providers.request", side_effect=request):
            with self.assertRaisesRegex(ComfyValidationError, "model files"):
                comfy_image(graph, "test", Path("unused.png"))

    def test_memory_across_processes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp)/"memory.db")
            code = ("from content_system.store import Store; import sys; "
                    "s=Store(sys.argv[1]); ")
            subprocess.run([sys.executable, "-c", code +
                            "from content_system.context import SelfLearningSkill; "
                            "SelfLearningSkill(s).record_tested_solution('alignment','measured phrases',"
                            "lambda: None); s.close()", db], check=True)
            result = subprocess.check_output([sys.executable, "-c", code +
                "from content_system.context import SelfLearningSkill; "
                "print(SelfLearningSkill(s).lessons('alignment')[0]['summary']); s.close()", db], text=True)
            self.assertIn("measured phrases", result)

    def test_dead_owner_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"test.db")
            try:
                with store.db:
                    store.db.execute("INSERT INTO locks(name,owner,until,pid) VALUES(?,?,?,?)",
                                     ("job:test", "old", time.time()+3600, 99999999))
                self.assertFalse(process_alive(99999999))
                owner = store.claim("job:test")
                store.release("job:test", owner)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
