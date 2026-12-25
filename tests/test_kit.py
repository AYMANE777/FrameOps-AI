import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess

from content_system import kit
from content_system.webgl import verify_backend


class KitTests(unittest.TestCase):
    def setUp(self):
        self.story = kit.bridge_story()
        self.spec = kit.plan(self.story, [5.02]*8, 24)

    def test_generated_lines(self):
        with self.assertRaises(ValueError):
            kit.validate_lines(kit.DEMO_LINES)
        with self.assertRaises(ValueError):
            kit.validate_lines(dict(kit.BEATS, hook="A wide shot of Varro"))
        with self.assertRaises(ValueError):
            kit.validate_lines(kit.BEATS)
        lines = {k:f"Varro waited patiently for a signal from the river below {i}."
                 for i,k in enumerate(kit.BEATS)}
        kit.validate_lines(lines)
        with self.assertRaises(ValueError):
            kit.validate_lines(dict(lines,hook="The river told him that the stone beneath his feet was rotting."))

    def test_rounding(self):
        self.assertEqual(sum(s["frames"] for s in self.spec["shots"]), round(40.16*24))
        self.assertEqual(self.spec["shots"][2]["light"], "golden")
        self.assertIn("2060", verify_backend("hardware", "NVIDIA RTX 2060 D3D11"))

    def test_reject(self):
        for times in ([5]*7, [float("nan")]*8, [0]*8, [True]*8):
            with self.assertRaises(ValueError):
                kit.plan(self.story, times, 24)
        self.story["scenes"][0]["camera"] = "../malicious.js"
        with self.assertRaises(ValueError):
            kit.plan(self.story, [5]*8, 30)

    @patch("shutil.which", return_value=None)
    def test_missing_node(self, _):
        with self.assertRaisesRegex(RuntimeError, "Node"):
            kit.capture(self.spec, ".")

    def test_recover_timeout_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            with patch.object(kit,"capture",side_effect=[subprocess.TimeoutExpired("node",1),
                                                         RuntimeError("second failure")]) as render:
                with self.assertRaisesRegex(RuntimeError,"second failure"):
                    kit.render(folder,dict(story=self.story, scene_timings=[5]*8, fps=24))
                self.assertEqual(render.call_count,2)
                self.assertEqual(list(folder.iterdir()),[])

    def test_contract_and_real_frame(self):
        import os
        if os.getenv("KIT_TEST_LIVE") != "1":
            self.skipTest("Set KIT_TEST_LIVE=1 for browser integration")
        with tempfile.TemporaryDirectory() as d:
            self.spec["shots"] = [dict(id="inside",frames=1,light="day")]
            with self.assertRaisesRegex(RuntimeError,"Invalid kit contract"):
                kit.capture(dict(self.spec,url="https://invalid"),d)
            self.assertEqual(kit.capture(self.spec,d)["count"],1)
            self.assertGreater((Path(d)/"00000.jpg").stat().st_size,10000)
