import json
import tempfile
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from threading import Thread

from content_system import dashboard,submissions
from content_system.store import Store
from content_system.providers import Ollama
from content_system.telemetry import observe


class CreationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name).resolve()
        self.http=dashboard.server(self.root,0)
        self.http.production.submit=Mock(return_value=Future())
        self.url="http://"+self.http.host
        Thread(target=self.http.serve_forever,daemon=True).start()
        self.form=dict(idea="A rabbit brings back the sun",renderer="studio",seconds=45,fps=24,
                       model="local:latest",voice="Zira")
        self.available=patch.object(submissions,"options",return_value=dict(models=["local:latest"],voices=["David","Zira"]))
        self.available.start()

    def tearDown(self):
        self.available.stop()
        self.http.shutdown()
        self.http.server_close()
        self.tmp.cleanup()

    def post(self,origin=None,**changes):
        headers={"Origin":origin or self.url,"Content-Type":"application/json","X-Studio":"produce"}
        request=Request(self.url+"/api/produce",data=json.dumps(dict(self.form,**changes)).encode(),headers=headers)
        with urlopen(request) as response:
            self.assertEqual(response.status,202)
            return json.load(response)["id"]

    def test_creation_and_model_scope(self):
        jid=self.post()
        self.http.production.submit.assert_called_once_with(submissions.run,self.root,jid)
        store=Store(self.root/"runtime.sqlite")
        try:
            job=store.get(jid)
            self.assertEqual(job["state"],"DISCOVERED")
            self.assertEqual(job["data"]["voice_index"],1)
            before=Ollama().model
            with observe(store,jid):
                self.assertEqual(Ollama().model,"local:latest")
                self.assertEqual(Ollama("explicit").model,"explicit")
            self.assertEqual(Ollama().model,before)
            with self.assertRaises(HTTPError) as duplicate:
                self.post()
            self.assertEqual(duplicate.exception.code,409)
            self.assertEqual(self.http.production.submit.call_count,1)
        finally:
            store.close()

    def test_kit_selects_story_driven_renderer(self):
        jid=self.post(renderer="kit")
        store=Store(self.root/"runtime.sqlite")
        try:
            self.assertEqual(store.get(jid)["data"]["renderer"],"studio")
        finally:
            store.close()

    def test_creation_guards(self):
        for fields in [dict(origin="https://example.org"),dict(publish=True),dict(model="cloud"),
                       dict(voice="missing"),dict(seconds=True),dict(renderer="bad"),dict(idea=" "),
                       dict(renderer="illustration",fps=30)]:
            with self.assertRaises(HTTPError) as e:
                self.post(**fields)
            self.assertIn(e.exception.code,(400,403))
        self.http.production.submit.assert_not_called()

    def test_large_script_and_plan_rejection(self):
        original="  "+"The clockmaker moved a brass key. "*550+"\n\nThe door opened.\n"
        jid=self.post(renderer="stick",input_mode="script",seconds=0,style="heritage",
                      review_plan=True,model="",idea=original)
        db=Store(self.root/"runtime.sqlite")
        try:
            self.assertEqual(db.get(jid)["topic"],original)
            db.advance(jid,"VERIFIED")
            db.advance(jid,"SCRIPTED")
            db.advance(jid,"STORYBOARDED",dict(preview_ready=True))
            url=self.url+"/api/plan/"+jid+"/reject"
            with self.assertRaises(HTTPError) as err:
                urlopen(Request(url,data=b""))
            self.assertEqual(err.exception.code,403)
            req=Request(url,headers={"X-Studio":"plan","Origin":self.url},data=b"")
            with urlopen(req) as response:
                self.assertEqual(response.status,200)
            self.assertEqual(db.get(jid)["state"],"REJECTED")
            with self.assertRaises(HTTPError) as stale:
                urlopen(req)
            self.assertEqual(stale.exception.code,409)
            self.assertIsNone(db.get(jid)["approved_hash"])
        finally:
            db.close()
