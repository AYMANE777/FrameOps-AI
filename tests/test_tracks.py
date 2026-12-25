from unittest import TestCase
from unittest.mock import Mock
from content_system import director,stick_render


class TrackTests(TestCase):
    def compile(self,*actions):
        client=Mock()
        client.generate.return_value={str(i):dict(action=a,actor="Ari",look="coat",place="studio",prop=p,recipient=r,emotion=e)
            for i,(a,p,e,r) in enumerate(actions)}
        return director.compile_script(" ".join(f"Ari {e}." for a,p,e,r in actions),"auto",client)

    def test_target_and_carry(self):
        s=self.compile(("look","pen","scared","none"),("reach","pen","angry","none"),("hold","pen","happy","none"))
        shots=s["scenes"]
        self.assertEqual([x["tracks"][0]["contact"] for x in shots],["none","touch","grip"])
        self.assertEqual([x["holder_after"] for x in shots],[None,None,shots[0]["actor_id"]])
        self.assertEqual(shots[-1]["tracks"][0]["start"],"angry")
        self.assertEqual(shots[-1]["target_id"],shots[0]["prop_id"])

    def test_independent_receiver(self):
        s=self.compile(("give","key","laughing","Bo"))
        a,b=s["scenes"][0]["tracks"]
        self.assertEqual((a["end"],b["end"],b["action"]),("laughing","neutral","receive"))
        self.assertNotEqual(a["actor"],b["actor"])

    def test_reject(self):
        for a in ("look","hold","reach","swim"):
            with self.assertRaises(director.DirectionError):
                self.compile((a,"none","neutral","none"))

    def test_explicit_delivery(self):
        for cue,mood in [("in surprise","surprised"),("angrily","angry"),("happily","happy"),
                         ("in fear","scared"),("laughed","laughing"),("calmly","neutral")]:
            shot=self.compile(("gesture","none","neutral","none"))["scenes"][0]
            shot["narration"]=f"Ari waved {cue}."
            director.add_tracks([shot])
            track=shot["tracks"][0]
            self.assertEqual((track["end"],track["evidence"]),(mood,cue))

    def test_uncertain_emotion(self):
        for line in ("Ari waved happily but angrily.", "Ari saw Bo laughing.", "Ari was not scared."):
            self.assertEqual(director.affect(line,"Ari","Bo"),("neutral",None,"ambiguous"))
