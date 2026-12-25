"""Regression coverage for trusted hybrid shot compilation and audio mix."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

from scripts import render_hybrid_keeper_v2 as hybrid


class HybridDirectionTests(unittest.TestCase):
    def test_direction_order_and_copy(self):
        result = hybrid.compile_direction(hybrid.DIRECTION)
        self.assertEqual([shot["action"] for shot in result], list(hybrid.ACTIONS))
        result[0]["emotion"] = "relief"
        self.assertEqual(hybrid.DIRECTION[0]["emotion"], "focus")
        with self.assertRaises(ValueError):
            hybrid.compile_direction(list(reversed(hybrid.DIRECTION)))

    def test_rejects_unknown_values_and_inline_code(self):
        for invalid in ({"camera": "eval('x')"}, {"action": "unsupported"}, {"script": "x"}, {"camera": []}):
            shots = [dict(shot) for shot in hybrid.DIRECTION]
            shots[0].update(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                hybrid.compile_direction(shots)

    def test_foley_preserves_duration_and_inserts_audio(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            voice = folder / "voice.wav"
            with wave.open(str(voice), "wb") as output:
                output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                output.writeframes(bytes(64000))
            with wave.open(str(hybrid.mix_foley(voice, [1]*4, folder)), "rb") as output:
                self.assertEqual(output.getnframes(), 32000)
                first, second = output.readframes(1000), output.readframes(7000)
                self.assertEqual(first, bytes(2000))
                self.assertNotEqual(second, bytes(14000))
