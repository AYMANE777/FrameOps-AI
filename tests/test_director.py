import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch
from threading import Thread
from urllib.request import Request, urlopen
from content_system import dashboard

from content_system import director, stick_render, submissions
from content_system.store import Store


def row(action, actor="Nia", place="orchard", prop="honeycomb", recipient="none"):
    return dict(action=action, actor=actor, place=place, look="beekeeper", prop=prop,
                recipient=recipient, emotion="focus")


class DirectorTests(unittest.TestCase):
    def test_queue_and_retry(self):
        source = "  Nia lifted  a honeycomb in the orchard.\n\nShe inspected it.  "
        with tempfile.TemporaryDirectory() as td, patch.object(submissions, "options",
                return_value=dict(models=["qwen"], voices=["voice"])), patch.object(
                stick_render, "capture") as preview, patch("content_system.stick.Ollama") as model, patch(
                "content_system.director.sculpt") as build:
            client = model.return_value
            client.model = "qwen"
            client.tags.return_value = [dict(name="qwen", digest="abc")]
            client.generate.return_value = {"0": row("raise"), "1": row("inspect")}
            build.side_effect = lambda story, keys, client: {k: [k]*3 for k in keys}
            root = Path(td)
            fields = dict(idea=source, input_mode="script", model="qwen",
                renderer="stick", voice="voice", seconds=0, fps=24, review_plan=True)
            with dashboard.server(root, 0) as http:
                url = "http://" + http.host
                Thread(target=http.serve_forever, daemon=True).start()
                try:
                    request = Request(url + "/api/produce", data=json.dumps(fields).encode(),
                        headers={"Origin": url, "Content-Type": "application/json", "X-Studio": "produce"})
                    with urlopen(request, timeout=10) as response:
                        self.assertEqual(response.status, 202)
                        jid = json.load(response)["id"]
                finally:
                    http.shutdown()
                    http.production.shutdown()
            with closing(Store(root / "runtime.sqlite")) as store:
                job = store.get(jid)
                self.assertEqual(job["state"], "STORYBOARDED", job.get("error"))
                self.assertIsNone(job["approved_hash"])
            preview.assert_called_once()
            data = job["data"]
            story = data["story"]
            self.assertEqual(story["narration"], source)
            for s in story["scenes"]:
                self.assertEqual(source[slice(*s["span"])], s["narration"])
            self.assertEqual(build.call_count, 3)
            self.assertEqual(director.direct(data, preview.call_args.args[0], client), story)
            self.assertEqual(build.call_count, 3)
            client.generate.assert_called_once()
            shots = stick_render.plan(story, 24, 0, story["scenes"], True)["shots"]
            self.assertEqual(shots[0]["geometry"], shots[1]["geometry"])
            self.assertEqual(set(shots[0]["cast"][0]["geometry"]), {"head", "body", "costume"})
            self.assertEqual(set(shots[0]["geometry"]), {"building", "object", "terrain", "item"})

    def test_cache_integrity_and_retry(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            create = Mock(return_value={"x": 1})
            director.cached(folder, ["model", "a"], create)
            path = next(folder.glob("*.json"))
            path.write_text('{"hash":"wrong","value":2}')
            self.assertEqual(director.cached(folder, ["model", "a"], create), {"x": 1})
            director.cached(folder, ["model", "b"], create)
            self.assertEqual(create.call_count, 3)

    def test_two_places_and_props(self):
        client = Mock()
        client.generate.return_value = {"0": row("raise", "Zed", "Mars", "gyroscope"),
            "1": row("inspect", "Zed", "Venus", "sextant")}
        story = director.compile_script("Zed lifted a gyroscope on Mars. Zed inspected a sextant on Venus.",
                                        "auto", client)
        a, b = story["scenes"]
        self.assertEqual(a["actor_id"], b["actor_id"])
        self.assertNotEqual(a["place_id"], b["place_id"])
        self.assertNotEqual(a["prop_id"], b["prop_id"])
        for uid, asset in story["assets"].items():
            asset["parts"] = {k: [uid]*3 for k in director.GROUPS[asset["kind"]]}
        shots = stick_render.plan(story, 24, 0, story["scenes"], True)["shots"]
        for s, shot in zip(story["scenes"], shots):
            self.assertEqual(shot["geometry"]["object"][0], s["prop_id"])
            self.assertEqual(shot["geometry"]["building"][0], s["place_id"])

    def test_handoff(self):
        client = Mock()
        client.generate.return_value = {"0": row("give", recipient="Bo"),
                                        "1": row("inspect", actor="Bo", place="home")}
        text = "Nia gave Bo a honeycomb. Bo inspected it at home."
        a,b = director.compile_script(text, "auto", client)["scenes"]
        self.assertEqual(a["holder_after"], b["actor_id"])
        self.assertNotEqual(a["place_id"], b["place_id"])
        client.generate.return_value["1"] = row("inspect")
        with self.assertRaisesRegex(ValueError, "held"):
            director.compile_script(text, "auto", client)

    def test_grounded_mesh_selection(self):
        for kind, name, expected in [
            ("place", "Apple orchard", "orchard"), ("place", "Mars", "martian"),
            ("place", "Mars Street", "custom"), ("prop", "gyroscope", "gyro"),
            ("prop", "honeycomb", "comb"), ("prop", "sextant", "custom"),
            ("actor", "Mira", "eva"), ("actor", "Sam", "apiary")]:
            asset = dict(kind=kind, name=name, look="")
            self.assertEqual(stick_render.design(asset, "Mira the astronaut met Sam the beekeeper."), expected)

    def test_bad_directions(self):
        client = Mock()
        for bad in [row("idle"), row("give"), row("raise", prop="none"),
                    row("give", recipient="Nia"), row("unsupported")]:
            client.generate.return_value = {"0": bad}
            with self.assertRaises(ValueError):
                director.compile_script("Nia raised a honeycomb.", "auto", client)
        client.generate.return_value = {"0": row("run", prop="none")}
        with self.assertRaisesRegex(ValueError, "Unsupported action"):
            director.compile_script("Nia teleported.", "auto", client)
