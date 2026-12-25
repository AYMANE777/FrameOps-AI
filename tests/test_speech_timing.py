import unittest
from content_system.speech_timing import timeline


class SpeechTimingTests(unittest.TestCase):
    def setUp(self):
        self.story=dict(narration="Go, go! Stop.",scenes=[dict(narration="Go, go!"),dict(narration="Stop.")])
        self.entry=dict(sha256="abc",phrases=[[[1,"Go, go!"]],[[2,"Stop."]]],
            anchors=[dict(action=dict(word="go",occurrence=2),camera=dict(word="go")),{}],
            word_clock=dict(source="forced_alignment",sha256="abc",words=[
                dict(word="Go",start=.1,end=.3),dict(word="go",start=.5,end=.7),
                dict(word="Stop",start=1.2,end=1.9)]))

    def run_clock(self):
        return timeline(self.story,self.entry,2,30)

    def test_repeat(self):
        cues,durations,quality=self.run_clock()
        self.assertEqual(cues[0],(0,1.2,"Go, go!"))
        self.assertEqual(self.story["scenes"][0]["sync"],dict(action=15,camera=3))
        self.assertEqual(quality["basis"],"imported words")
        self.assertEqual(sum(s["frames"] for s in self.story["scenes"]),60)
        self.assertEqual(self.story["narration"],"Go, go! Stop.")

    def test_fallback(self):
        for override in [None,dict(source="estimate"),dict(sha256="different"),dict(words=[]),
                         dict(words=[dict(word="go",start=0,end=.5)]*3)]:
            self.setUp()
            if override is None:
                self.entry.pop("word_clock")
            else:
                self.entry["word_clock"].update(override)
            cues,_,quality=self.run_clock()
            self.assertEqual(quality["basis"],"estimated phrases")
            self.assertEqual(cues[0][1],1)
            self.assertEqual(self.story["scenes"][0]["sync"]["action"],0)

    def test_missing_occurrence(self):
        self.entry["anchors"][0]["action"]["occurrence"]=3
        with self.assertRaisesRegex(ValueError,"occurrence"):
            self.run_clock()

    def test_bad_phrase(self):
        self.entry["phrases"][0][0][0]=float("nan")
        with self.assertRaisesRegex(ValueError,"phrase"):
            self.run_clock()
