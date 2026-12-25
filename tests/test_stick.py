"""Adaptive v4 checks. No external messages or account operations."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from content_system import stick, stick_render, kit
from content_system.store import Store
from content_system.pipeline import produce
from content_system.cartoon import MODE


class AdaptiveTests(unittest.TestCase):
    def test_setting_keyword_boundaries(self):
        self.assertIsNone(stick.match("A miner searches the tunnel.", stick.SETS))
        self.assertEqual(stick.match("A boat crosses the sea.", stick.SETS), "harbor")
        self.assertEqual(stick.match("They visit villages.", stick.SETS), "village")

    def test_musical_note_is_not_a_letter(self):
        rows=stick.storyboard("She lifts a violin in the canyon. A note echoes.")["scenes"]
        self.assertEqual([r["visual"] for r in rows],["strings","strings"])
        self.assertEqual(rows[1]["action"],"play")
        self.assertEqual(stick.storyboard("She read a note.")["scenes"][0]["visual"],"letter")

    def test_action_boundary(self):
        self.assertEqual(stick.match("She lit the lamp",stick.ACTIONS),"raise")
        self.assertIsNone(stick.match("The little lamp",stick.ACTIONS))

    def test_short(self):
        story=stick.storyboard("She smiled.")
        self.assertEqual(len(story["scenes"]),1)
        self.assertEqual(story["scenes"][0]["emotion"],"joy")

    def test_scale(self):
        counts=[]
        for n in [1,8,73,3500]:
            text="\n\n".join(f"Day {i}: Lina stepped inside. She opened a book and read page {i}." for i in range(n))
            story=stick.storyboard(text)
            rows=story["scenes"]
            self.assertEqual(rows[-1]["chapter"],n)
            self.assertEqual(story["narration"],text)
            stick.verify(text,(r["narration"] for r in rows))
            counts.append(len(rows))
            self.assertEqual(sum(len(g) for _,g in stick_render.batches(rows)),len(rows))
        self.assertEqual(counts,sorted(set(counts)))

    def test_unpunctuated_end(self):
        text=("a long unbroken section " * 600)+"finalword"
        story=stick.storyboard(text)
        self.assertTrue(story["scenes"][-1]["narration"].endswith("finalword"))
        with self.assertRaises(ValueError):
            stick.verify(text,[s["narration"] for s in story["scenes"][:-1]])

    def test_period_and_science(self):
        historical=stick.storyboard("In 1741 a merchant crossed the market. He handed a coin to another merchant.")
        self.assertEqual(historical["style"],"heritage")
        self.assertEqual(historical["scenes"][1]["visual"],"coin")
        science=stick.storyboard("A scientist in the laboratory inspected the flask. The liquid turned blue.")
        self.assertEqual(science["scenes"][0]["location"],"lab")
        self.assertEqual(science["scenes"][0]["visual"],"flask")

    def test_handoff_and_continuity(self):
        text="Mara walked down the pier. Inside the workshop Theo found a lens. He handed Mara the glass. She lifted it. Two flashes lit the wall."
        rows=stick.storyboard(text)["scenes"]
        self.assertEqual([s["location"] for s in rows[:2]],["harbor","workshop"])
        self.assertEqual(rows[2]["characters"],["Theo","Mara"])
        self.assertEqual(rows[3]["characters"],["Mara"])
        self.assertEqual(len(rows[-1]["cast"]),1)
        self.assertEqual(rows[3]["visual"],"glass")

    def test_geometry_enrichment(self):
        story=stick.storyboard("Lina raised her oboe in an amphitheater. She read a note.")
        with patch.object(stick,"gpu_slot"),patch("content_system.art.sculpt",return_value={"building":[]}) as call:
            stick.design_missing(story,None)
        self.assertIn("oboe",call.call_args.args[0]["premise"]["focus"])
        self.assertEqual(story["scenes"][0]["location"],"sculpt")
        self.assertEqual(story["scenes"][0]["visual"],"sculpt")
        self.assertEqual(story["scenes"][1]["visual"],"letter")

    def test_research_requires_independent_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            db=Store(Path(folder)/"runtime.sqlite")
            try:
                jid=db.create("harbor report",dict(mode=MODE,renderer="stick",input_mode="research",fps=24))
                with patch("content_system.research.evidence",return_value=[{"source":"press"}]*2):
                    with self.assertRaisesRegex(ValueError,"Two named sources"):
                        produce(db,jid,Path(folder)/"jobs")
                self.assertIsNone(db.get(jid)["artifact"])
            finally:
                db.close()

    def test_regressions(self):
        for text in ("A blind astronaut discovers a mysterious civilization beneath an ocean planet",
                     "A poor village baker accidentally creates a machine that predicts people's dreams"):
            result=stick.storyboard(text)
            self.assertEqual(result["narration"],text)
            self.assertNotEqual(result["scenes"][0]["visual"],"crystal")

    def test_script_review_resume(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            db=Store(root/"runtime.sqlite")
            text="A clockmaker reads a book.\n\nHis friend brings a lantern."
            jid=db.create(text,dict(mode=MODE,renderer="stick",input_mode="script",review_plan=True,fps=24))
            with patch.object(stick_render,"capture") as capture:
                self.assertEqual(produce(db,jid,root/"jobs")["state"],"STORYBOARDED")
                db.close()
                db=Store(root/"runtime.sqlite")
                j=produce(db,jid,root/"jobs")
                self.assertEqual(j["data"]["story"]["narration"],text)
                self.assertIsNone(j["approved_hash"])
                self.assertEqual(capture.call_count,1)
            db.close()

    def test_ai_chapters(self):
        answers=[]
        for i in range(4):
            answers.extend([("Mira turned the key and opened the hidden gate. "*9)+f"She found gate {i}.",dict(relevant=True,continuous=True,complete=True)])
        with patch.object(stick,"gpu_slot"),patch.object(stick.Ollama,"generate",side_effect=answers) as client:
            text=stick.write(None,"A gatekeeper turns keys",170)
            self.assertEqual(len(text.splitlines()),7)
            self.assertIn("gate 2",client.call_args_list[6].args[0])

    @unittest.skipUnless(os.getenv("KIT_TEST_LIVE")=="1","needs Windows SAPI and hardware WebGL")
    def test_real_short_same_id(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            db=Store(root/"runtime.sqlite")
            try:
                text="Nia raised the lantern."
                jid=db.create(text,dict(mode=MODE,renderer="stick",input_mode="script",fps=24))
                job=produce(db,jid,root/"jobs")
                self.assertEqual(job["id"],jid)
                self.assertEqual(job["state"],"AWAITING_APPROVAL")
                self.assertEqual(job["data"]["story"]["narration"],text)
                self.assertLess(job["data"]["duration"],30)
                self.assertTrue(job["data"]["qc"]["passed"])
                self.assertTrue(Path(job["artifact"]).is_file())
                self.check_export(root,jid)
            finally:
                db.close()


    def check_export(self,root,jid):
        from threading import Thread
        from playwright.sync_api import sync_playwright
        from content_system import dashboard
        http=dashboard.server(root,0)
        Thread(target=http.serve_forever,daemon=True).start()
        url="http://"+http.host
        try:
            with sync_playwright() as context:
                browser=context.chromium.launch(channel="chrome")
                page=browser.new_page()
                errors=[]
                page.on("pageerror",lambda exc:errors.append(str(exc)))
                page.set_default_timeout(6000)
                page.goto(url+"/#projects")
                page.locator('[data-job="'+jid+'"]').first.click()
                self.assertIn("phrases",page.locator("dialog").inner_text())
                download=page.locator("dialog a[download]").get_attribute("href")
                response=page.request.get(url+download,headers={"Range":"bytes=0-511"})
                self.assertEqual(response.status,206)
                self.assertEqual(response.body()[4:8],b"ftyp")
                page.keyboard.press("Escape")
                page.goto(url+"/#render")
                page.locator("#main a[download]").first.wait_for()
                self.assertFalse(errors)
                browser.close()
        finally:
            http.shutdown()
            http.server_close()
            http.production.shutdown()
