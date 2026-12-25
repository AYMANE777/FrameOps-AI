"""Story regressions. Fixtures exercise the real parser, review and staging boundary."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from content_system import studio, kit
from content_system.narrative import StoryError
from content_system.store import Store
from content_system.telemetry import observe

TOPICS = [
    "A blind astronaut discovers a mysterious civilization beneath an ocean planet",
    "A poor village baker accidentally creates a machine that predicts people's dreams",
]
LINES = [
    ["Kael felt the ocean currents hum against the metal of his diving suit.",
     "The ancient city replied to his sonar with a chorus of voices.",
     "He tapped out a greeting, and the inhabitants answered with his own pulse.",
     "Kael realized his ship had been disrupting their underwater choir.",
     "He shut down its engine, and their song guided him safely home."],
    ["Elias watched his bakery oven print a picture of tomorrow's dream.",
     "A villager recognized her nightmare and refused to sleep that night.",
     "Soon the frightened neighbors stopped buying his bread or resting.",
     "Elias dismantled the invention and baked rolls for his exhausted friends.",
     "That night he dreamed of fresh bread without knowing it beforehand."],
]


def review(i):
    return dict(advances=[True]*5, hero_and_traits=True, place=True, central_event=True,
                causality=True, resolution=True, name=["Kael","Elias"][i],
                protagonist=["Kael","Elias"][i],setting=["ocean planet","village bakery"][i],
                concept=TOPICS[i],conflict=LINES[i][2])


def blocking():
    actor=dict(species="fox",color="blue",accent="yellow",shape="round")
    return dict(hero=dict(actor,name="Leo"),friend=dict(actor,name="Pip"),prop="crystal",
                shots=[dict(world="snow",action="dance",light="day",camera="track",cast="both")
                       for _ in range(6)])


class GroundingTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db=Store(Path(temp.name)/"runtime.sqlite")
        self.addCleanup(self.db.close)

    def test_exact_topics_survive_unrelated_rigs(self):
        stories=[]
        for i,idea in enumerate(TOPICS):
            lines=[idea+"."]+LINES[i]
            jid=self.db.create(idea,{"text_model":"selected-local"})
            with observe(self.db,jid), patch.object(studio.Ollama,"generate",
                    side_effect=["\n".join(lines),review(i),blocking()]) as call:
                result=studio.write(idea,self.db,45)
            self.assertEqual(call.call_count,3)
            for args in call.call_args_list:
                self.assertIn(idea,args.args[0])
            self.assertEqual(result["generation"]["model"],"selected-local")
            self.assertFalse(result["generation"]["fallback"])
            self.assertEqual(result["characters"][0]["role"],["blind astronaut","poor village baker"][i])
            self.assertEqual([s["narration"] for s in result["scenes"]],lines)
            self.assertTrue(all(s["visual"]==idea for s in result["scenes"]))
            self.assertEqual(result["premise"]["setting"],review(i)["setting"])
            manifest=kit.plan(result,[7]*6,24)
            self.assertEqual({s["world"] for s in manifest["shots"]},[{"reef"},{"city"}][i])
            self.assertNotIn("crystal",json.dumps(manifest))
            self.assertNotIn(idea,json.dumps(manifest))
            stories.append(result)
        self.assertTrue(set(LINES[0]).isdisjoint(LINES[1]))
        self.assertNotEqual(stories[0]["premise"],stories[1]["premise"])

    def test_preserve_pasted_narration(self):
        from content_system.narrative import script_lines
        text = " ".join(f"During round {i} the basketball players move around the crowded court and slowly pass the ball to the other team." for i in range(6))
        self.assertGreater(len(text), 600)
        self.assertEqual(" ".join(script_lines(text, 8)), text)
        with self.assertRaisesRegex(StoryError, "incomplete"):
            script_lines(text[:600], 8)
        plan = blocking()
        plan["hero"]["name"] = "Team in white"
        with patch.object(studio.Ollama, "generate", side_effect=[dict(protagonist="players",
                setting="court", concept="basketball", conflict="passing"),plan]):
            story = studio.write(text,self.db,60)
        self.assertEqual(story["generation"]["semantic_review"], "verbatim")
        self.assertEqual(" ".join(s["narration"] for s in story["scenes"]), text)

    def test_honorific_is_not_a_shot_boundary(self):
        lines=[TOPICS[1]+"."]+LINES[1]
        lines[1]=lines[1].replace("Elias watched","Mrs. Green and Elias watched")
        with patch.object(studio.Ollama,"generate",
                          side_effect=["\n".join(lines),review(1),blocking()]):
            story=studio.write(TOPICS[1],self.db,45)
        self.assertEqual(story["scenes"][1]["narration"],lines[1])
        self.assertEqual(story["generation"]["attempts"],1)

    def test_reject_unrelated_middle_and_retry_limit(self):
        bad=review(0)
        bad["advances"][2]=False
        lines=[TOPICS[0]+"."]+LINES[0]
        lines[3]="A fox in the snow found an unrelated crystal."
        with patch.object(studio.Ollama,"generate",side_effect=["\n".join(lines),bad]*2) as gen:
            with self.assertRaisesRegex(StoryError,"scene relevance"):
                studio.write(TOPICS[0],self.db,45)
            self.assertEqual(gen.call_count,4)

    def test_invalid_output_and_unavailable_model(self):
        for response in ("invalid",None,{"lines":[]},ConnectionError("private context")):
            with patch.object(studio.Ollama,"generate",side_effect=[response,response]) as gen:
                with self.assertRaises(StoryError) as failure:
                    studio.write(TOPICS[1],self.db,45)
                self.assertNotIn("private context",str(failure.exception))
                self.assertLessEqual(gen.call_count,2)
