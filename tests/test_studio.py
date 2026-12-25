import os
from pathlib import Path
import tempfile
import unittest

from content_system import kit, studio


def sample():
    return dict(hero=dict(name="Opal",species="fox",shape="oval",color="orange",accent="teal"),
                friend=dict(name="Luna",species="rabbit",shape="round",color="purple",accent="yellow"),
                prop="star", shots=[dict(world=w,light="sunset",action="release",camera="push",
                                         cast="hero",line="Opal and Luna share a secret.")
                                    for w in studio.OPTIONS["world"]])


class StudioTests(unittest.TestCase):
    def test_director(self):
        story=studio.compile_story("Opal's secret",sample(),42)
        plan=kit.plan(story,[7]*6,24)
        self.assertEqual(plan["version"],2)
        self.assertEqual(plan,kit.plan(story,[7]*6,24))
        self.assertEqual(len(set(x["camera"] for x in plan["shots"])),6)
        self.assertEqual([x["action"] for x in plan["shots"][-2:]],["lift","release"])
        self.assertTrue(all(x["cast"]==[0,1] for x in plan["shots"]))
        self.assertNotIn("Opal",str(plan))
        self.assertEqual(sum(x["frames"] for x in plan["shots"]),1008)
        self.assertNotEqual(plan["seed"],studio.seed("Ocean"))

    def test_unfinished(self):
        self.assertFalse(studio.finished("Pip finds the smallest star resting on a."))
        self.assertTrue(studio.finished("Pip finds the smallest star resting on a snowbank."))

    def test_reject(self):
        for key in ("camera","world","light","action","cast"):
            data=sample()
            data["shots"][0][key]="../evil.js"
            with self.assertRaises(ValueError):
                studio.compile_story("Bad direction",data,42)

    @unittest.skipUnless(os.getenv("KIT_TEST_LIVE")=="1","requires WebGL")
    def test_worlds(self):
        plan=kit.plan(studio.compile_story("Six worlds",sample(),42),[7]*6,24)
        for i,shot in enumerate(plan["shots"]):
            shot.update(frames=1,prop=studio.OPTIONS["prop"][i])
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(kit.capture(plan,folder)["count"],6)
            self.assertEqual(len({p.read_bytes() for p in Path(folder).glob("*.jpg")}),6)
            plan["shots"][0]["script"]="bad"
            with self.assertRaisesRegex(RuntimeError,"Invalid kit contract"):
                kit.capture(plan,folder)
