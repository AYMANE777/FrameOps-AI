import json
import unittest
import os
from unittest.mock import patch
from content_system.stick_opening import clauses, check_mappings

from content_system.stick_opening import CATALOG, compile_beats, choices, validate


def response(rows):
    return dict(mappings={str(i): row for i, row in enumerate(rows)})


class OpeningTests(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads(CATALOG.read_bytes())

    @unittest.skipUnless(os.getenv("STICK_LIVE_MODEL"), "requires local Qwen")
    def test_stories(self):
        for script, actions, names in [
            ("Eli packed gold dust into an old shotgun. He aimed at the mine wall and fired. His partner stared at the glittering rock.", ["load", "aim", "fire", "stare"],
             ["Eli", "Eli", "Eli", "Partner"]),
            ("His partner picked up the shiny rock. Eli smiled and hid the shotgun.", ["pickUp", "smile", "hide"],
             ["Partner", "Eli", "Eli"]),
        ]:
            beats = compile_beats(script, "mine", self.catalog)
            self.assertEqual(script, " ".join(b["line"] for b in beats))
            self.assertEqual(actions, [b["action"] for b in beats])
            self.assertEqual(names, [b["cast"][0] for b in beats])

    @unittest.skipUnless(os.getenv("STICK_LIVE_MODEL"), "requires local Qwen")
    def test_unknowns_reported_together(self):
        with self.assertRaises(ValueError) as err:
            compile_beats("Eli danced and whistled. His partner hid a piano.", "mine", self.catalog)
        for token in ["danced", "whistled", "piano"]:
            self.assertIn(token, str(err.exception))

    def test_model_input(self):
        text = "Scout beamed.  She beamed again."
        self.catalog["characters"]["Scout"] = dict(description="Visitor", role="artisan", seed=50)
        self.catalog["sets"]["mine"]["cast"].append("Scout")
        with patch("content_system.stick_opening.Ollama.generate") as generate:
            generate.return_value = response([dict(line=line, selection=dict(actor="Scout", action="smile",
                prop="none", extras=[]), negated=False) for line in clauses(text)])
            generate.side_effect = [response([dict(line=line, negated=False, action="smile",
                target="none", instrument="none") for line in clauses(text)]), generate.return_value]
            beats = compile_beats(text, "mine", self.catalog)
            data = json.loads(generate.call_args.args[0])
            self.assertEqual(data["story"], text)
            self.assertEqual(data["characters"]["Scout"], "Visitor")
            self.assertTrue(all(a["description"] for a in data["actions"].values()))
            self.assertTrue(all(data["props"].values()))
            self.assertEqual(beats[1]["cast"], ["Scout"])

    def test_incompatible_target_blocks_valid_action(self):
        line = "Source sentence."
        with patch("content_system.stick_opening.Ollama.generate") as generate:
            generate.side_effect = [
                response([dict(line=line, action="aim", target="rock", instrument="shotgun", negated=False)]),
                response([dict(line=line, negated=False, selection=dict(
                    action="aim", actor="Partner", prop="shotgun", extras=["wall"]))])]
            with self.assertRaisesRegex(ValueError, "conflicting"):
                compile_beats(line, "mine", self.catalog)

    def test_invalid_interpretations(self):
        lines = ["A.", "B."]
        rows = [dict(line=line, actor="Partner", action="load", prop="shotgun",
                     extras=["goldDust"], negated=False) for line in lines]
        for result in [rows[::-1], rows[:1], rows*2, [rows[0]]*2]:
            with self.assertRaises(ValueError):
                check_mappings(lines, "mine", self.catalog, result)
        for key, val in dict(line="A!", actor="Mara", action="unsupported", prop="rock",
                             extras=[], negated=True).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_mappings(lines, "mine", self.catalog, [dict(rows[0], **{key:val}), rows[1]])
        for phrase in ["She never did.", "He didn’t.", "No.", "He could not."]:
            with self.assertRaisesRegex(ValueError, "negation"):
                check_mappings([phrase], "mine", self.catalog, [dict(rows[0], line=phrase)])

    def test_unsupported_aggregated(self):
        lines = ["A.", "B."]
        with self.assertRaises(ValueError) as err:
            check_mappings(lines, "mine", self.catalog, [dict(line=line, actor="Eli",
                action="unsupported", prop="unsupported", extras=[], negated=False) for line in lines])
        for line in lines:
            self.assertIn(line, str(err.exception))

    def test_reject_substitutions(self):
        beats = [dict(line="Reaction.", action="stare", cast=["Partner"], prop="rock", extras=[])]
        allowed = choices(beats[0], self.catalog)
        valid = {key: v[0] for key, v in allowed.items()}
        self.assertEqual(validate(beats, {"0": valid}, self.catalog)[0]["camera"], "portrait")
        for key, value in dict(camera="wide", actor="Eli", action="smile", prop="lamp",
                               emotion="joy", line="His partner smiled.").items():
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                validate(beats, {"0": {**valid, key: value}}, self.catalog)

    @unittest.skipUnless(os.getenv("STICK_LIVE_MODEL"), "requires local Qwen")
    def test_harbor(self):
        beats = compile_beats("Mara raised her lamp. A fishing boat answered with a single flash.",
                              "harbor", self.catalog)
        self.assertEqual([b["action"] for b in beats], ["liftLamp", "replyFlash"])
        self.assertEqual(beats[1]["cast"], [])
