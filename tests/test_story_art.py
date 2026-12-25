import unittest
from unittest.mock import patch

from content_system import art


class StoryArtTests(unittest.TestCase):
    def compile(self, hero, setting, lines):
        story = dict(topic=hero, premise=dict(protagonist=hero, setting=setting),
                     scenes=[dict(narration=s) for s in lines])
        spec = dict(fps=24, seed=321, actors=[dict(accent="#aa3344")],
                    shots=[dict(frames=98, light="day", camera="push") for _ in lines])
        return art.design(story, spec)

    def test_modular_design(self):
        with patch.object(art, "sculpt", side_effect=AssertionError):
            a = self.compile("blind astronaut", "ocean planet", ["She hears voices.", "She sings."])
            b = self.compile("village baker", "village", ["She creates a machine.", "They build a shelter."])
            cross = self.compile("chef", "underwater", ["He presses the machine."])
        self.assertTrue(a["blind"])
        self.assertEqual([s["move"] for s in a["shots"]], ["listen", "signal"])
        self.assertEqual([s["move"] for s in b["shots"]], ["operate", "build"])
        self.assertEqual([a["prop"], b["prop"]], ["sonar", "machine"])
        self.assertTrue(b["shelter"])
        self.assertFalse(cross["shelter"])
        self.assertEqual((cross["suit"], cross["place"], cross["prop"]), ("chef","sea","machine"))
        self.assertEqual(sum(s["frames"] for s in a["shots"]), 196)
        self.assertNotIn("actors", a)

    def parts(self):
        return {group: [dict(shape="box", color="red", x=0, y=y, z=0, w=.4, h=.6, d=.5)
                        for y in (-1.9, -1.5, 0)]
                for group in ("body", "head", "object", "building")}

    def test_fit_out_of_range_model_coordinates(self):
        head = art.normalize(self.parts())["head"]
        self.assertTrue(-1 <= head[0]["y"] < head[1]["y"] < head[2]["y"] <= 1)
        for invalid in (float("nan"), -1, 0, True):
            parts = self.parts()
            parts["object"][0]["h"] = invalid
            with self.assertRaises(ValueError):
                art.normalize(parts)

    def test_unsupported_features_request_geometry(self):
        with patch.object(art.Ollama, "generate", return_value=self.parts()) as generate:
            result = self.compile("pilot", "mountain", ["She finds the missing compass."])
        self.assertEqual(result["prop"], "sculpt")
        self.assertIn("pilot", generate.call_args.args[0])
        self.assertIn("mountain", generate.call_args.args[0])

    def test_no_legacy_fallback(self):
        with patch.object(art.Ollama, "generate", side_effect=RuntimeError("offline")):
            with self.assertRaisesRegex(RuntimeError, "offline"):
                self.compile("pilot", "cloud", ["She runs."])
