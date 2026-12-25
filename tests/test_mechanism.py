import hashlib
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock

from content_system import director, stick_render
from content_system.stick import signature


class MechanismTests(unittest.TestCase):
    def test_case_state(self):
        client=Mock()
        def row(action):
            return dict(actor="Lee",look="artisan",place="workshop",prop="clock",
                        recipient="none",action=action,emotion="focus")
        client.generate.return_value={"0":row("showGears")}
        with self.assertRaisesRegex(director.DirectionError,"Open the case"):
            director.compile_script("Lee saw a gear.", "auto",client)
        client.generate.return_value={"0":row("openCase"),"1":row("showGears")}
        story=director.compile_script("Lee opened the case. The gears turned.","auto",client)
        shots=stick_render.plan(story,24,0,story["scenes"],True)["shots"]
        self.assertEqual([s["motion"] for s in shots],["openCase","showGears"])
        self.assertTrue(all(s["prop"]=="clock" for s in shots))

    def test_recording_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"jobs"/"job"
            folder.mkdir(parents=True)
            base=Path(tmp)/"narration"/signature("Ryan\nTick.")
            base.parent.mkdir()
            story=dict(narration="Tick.",scenes=[dict(narration="Tick.",sound="click")])
            self.assertIsNone(stick_render.recorded_voice(folder,story,"Aiden",24))
            path=base.with_suffix(".wav")
            with wave.open(str(path),"wb") as w:
                w.setparams((1,2,24000,0,"NONE",""))
                w.writeframes(bytes(48000))
            entry=dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),phrases=[[[1,"Tick."]]])
            base.with_suffix(".json").write_text(json.dumps(entry))
            result=stick_render.recorded_voice(folder,story,"Ryan",24)
            self.assertEqual(result["story"]["scenes"][0]["frames"],24)
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                stick_render.recorded_voice(folder,story,"Ryan",24)
