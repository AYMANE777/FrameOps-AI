import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from content_system.prop_catalog import resolve, valid


class Props(unittest.TestCase):
    def test_matching(self):
        for name, expected in [("brass Compass", "pocket-compass"), ("lab flasks", "round-flask"),
                               ("compassion", "placeholder"), ("compass flask", "placeholder")]:
            source, parts = resolve(dict(kind="prop", name=name))
            self.assertEqual(source, expected)
            self.assertTrue(valid(parts))
            if source != "placeholder": self.assertAlmostEqual(min(p["y"]-p["h"] for p in parts)*.215+.14, -.085)

    def test_bad_cache(self):
        for a in [None, {}, {"parts": {"object": [{}]*3}}]:
            self.assertEqual(resolve(a)[0], "placeholder")

    def test_cache_fallback(self):
        parts = resolve({"kind":"prop","name":"compass"})[1]
        asset = dict(kind="prop",name="kite",parts=dict(object=parts))
        self.assertEqual(resolve(asset), ("cached", parts))
        with TemporaryDirectory() as d:
            bad = Path(d)/"bad.json"
            bad.write_text('[{"tags":["kite"]}]')
            self.assertEqual(resolve(asset,bad), ("cached",parts))
