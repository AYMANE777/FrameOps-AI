import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from content_system import media, qwen_voice, submissions


class VoiceTests(unittest.TestCase):
    def test_bounds(self):
        for lines,voice in [([], "Ryan"), (["x"*361], "Ryan"), (["abc"],"Other"), (["abc"]*41,"Ryan")]:
            with self.assertRaises(ValueError):
                qwen_voice.validate(lines,voice)

    def test_measured_cache_and_tamper(self):
        def fake(cmd, **kwargs):
            req=Path(cmd[-1])
            for i,_ in enumerate(json.loads(req.read_text())[1]):
                with wave.open(str(req.parent/f"take-{i}.wav"),"wb") as w:
                    w.setparams((1,2,24000,0,"NONE",""))
                    w.writeframes(bytes(24000))
        with tempfile.TemporaryDirectory() as wd, patch.object(qwen_voice.subprocess,"run",side_effect=fake) as run:
            def synth(speaker):
                return media.narrate_aligned("Tick. Tock.",wd,provider="qwen3",speaker=speaker,segments=["Tick.","Tock."])
            self.assertEqual(synth("Ryan")[1:],(1.0,"measured phrase durations"))
            synth("Ryan")
            self.assertEqual(run.call_count,1)
            next((Path(wd)/"qwen-cache").glob("*.wav")).write_bytes(b"bad")
            synth("Ryan")
            synth("Aiden")
            self.assertEqual(run.call_count,3)

    def test_submission(self):
        from content_system.store import Store
        from contextlib import closing
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as wd, patch.object(submissions,"options",return_value=dict(models=["local"],voices=list(qwen_voice.VOICES))):
            form=dict(idea="A clock.",renderer="stick",seconds=45,fps=24,model="local",voice=next(iter(qwen_voice.VOICES)))
            jid=submissions.submit(Path(wd),form,Mock())
            with closing(Store(Path(wd)/"runtime.sqlite")) as db:
                self.assertEqual(db.get(jid)["data"]["qwen_speaker"],"Ryan")
            with self.assertRaises(ValueError):
                submissions.submit(Path(wd),dict(form,renderer="studio"),Mock())

    def test_default_and_overrides(self):
        from content_system.store import Store
        from contextlib import closing
        from unittest.mock import Mock
        ryan, aiden = qwen_voice.VOICES
        for chosen, expected in [(None, ryan), (aiden, aiden), ("Zira", "Zira")]:
            with self.subTest(chosen=chosen), tempfile.TemporaryDirectory() as wd, patch.object(
                    submissions, "options", return_value=dict(models=["local"], voices=["David","Zira",ryan,aiden])):
                form=dict(idea="A clock.", renderer="stick", seconds=45, fps=24, model="local")
                if chosen:
                    form["voice"]=chosen
                jid=submissions.submit(Path(wd), form, Mock())
                with closing(Store(Path(wd)/"runtime.sqlite")) as db:
                    data=db.get(jid)["data"]
                    self.assertEqual(data["voice_name"],expected)
                    self.assertEqual(data.get("qwen_speaker"),qwen_voice.VOICES.get(expected))
                    if chosen=="Zira":
                        self.assertEqual(data["voice_index"],1)
        self.assertEqual(submissions.stick_default(["David","Zira"]),"David")
