import json
import os
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from content_system import dashboard,kit
from content_system.store import Store,digest
from content_system.telemetry import observe


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name).resolve()
        self.store=Store(self.root/"runtime.sqlite")
        self.jid=self.store.create("A story",{"private":"not-for-clients"})
        self.http=dashboard.server(self.root,0)
        self.url="http://"+self.http.host
        Thread(target=self.http.serve_forever,daemon=True).start()

    def tearDown(self):
        self.http.shutdown()
        self.http.server_close()
        self.store.close()
        self.temp.cleanup()

    def test_events_and_privacy(self):
        owner=self.store.claim("job:"+self.jid)
        with observe(self.store,self.jid), self.assertRaises(KeyError):
            kit.render(self.root,{})
        with urlopen(self.url+"/api/status") as response:
            raw=response.read()
        self.assertNotIn(b"not-for-clients",raw)
        job=json.loads(raw)["jobs"][0]
        self.assertTrue(job["active"])
        self.assertEqual(job["events"][-1]["state"],"AGENT_FAILED")
        self.store.release("job:"+self.jid,owner)
        self.assertFalse(dashboard.snapshot(self.root)["jobs"][0]["active"])

    def test_ranges_and_review(self):
        folder=self.root/"jobs"/self.jid
        folder.mkdir(parents=True)
        video=folder/"video.mp4"
        video.write_bytes(b"0123456789")
        version=digest(video)
        with self.store.db:
            self.store.db.execute("UPDATE jobs SET state='AWAITING_APPROVAL',artifact=?,hash=? WHERE id=?",
                                  (str(video),version,self.jid))
        with urlopen(Request(self.url+"/video/"+self.jid,headers={"Range":"bytes=2-5"})) as response:
            self.assertEqual(response.status,206)
            self.assertEqual(response.read(),b"2345")
        headers={"Origin":self.url,"X-Studio":"review"}
        def post(action,h=headers):
            return urlopen(Request(self.url+"/review/"+self.jid+"/"+action+"/"+version,headers=h,method="POST"))
        with patch.dict(os.environ,{"TELEGRAM_"+s:"fixture" for s in ("CHAT_ID","USER_ID","BOT_TOKEN")}),patch.object(dashboard.integrations,"notify") as notify:
            with self.assertRaises(HTTPError) as failure:
                post("approve",{})
            self.assertEqual(failure.exception.code,403)
            for decision in ("approve","reject","regenerate"):
                with post(decision) as r:
                    self.assertEqual(r.status,200)
                self.assertEqual(notify.call_args.args[2],decision)
                self.assertEqual(self.store.get(self.jid)["state"],"AWAITING_APPROVAL")
            video.write_bytes(b"changed")
            with self.assertRaises(HTTPError) as failure:
                post("approve")
            self.assertEqual(failure.exception.code,409)
            self.assertEqual(notify.call_count,3)
        self.assertIsNone(dashboard.artifact(self.root/"runtime.sqlite",dict(id=self.jid,artifact=__file__)))

    def test_review_keyboard_and_delete(self):
        from io import BytesIO
        from content_system import integrations
        folder=self.root/"jobs"/self.jid
        folder.mkdir(parents=True)
        video=folder/"video.mp4"
        video.write_bytes(b"review fixture")
        version=digest(video)
        with self.store.db:
            self.store.db.execute("UPDATE jobs SET state='AWAITING_APPROVAL',artifact=?,hash=? WHERE id=?",
                                  (str(video),version,self.jid))
        headers={"Origin":self.url,"X-Studio":"review"}
        req=Request(self.url+"/review/"+self.jid+"/send/"+version,headers=headers,method="POST")
        import urllib.request
        real=urllib.request.urlopen
        calls=[]
        def route(request,*args,**kwargs):
            if getattr(request,"full_url","").startswith("https://api.telegram.org/"):
                calls.append(request.data)
                return BytesIO(b'{"ok":true}')
            return real(request,*args,**kwargs)
        with patch.object(integrations,"telegram_config",return_value=("fixture","42","42")),patch.object(
                integrations,"telegram"),patch.object(urllib.request,"urlopen",side_effect=route):
            with urlopen(req) as response:
                self.assertEqual(response.status,200)
        self.assertEqual(len(calls),1)
        for action in ("approve","reject","regenerate"):
            self.assertIn((action+":"+self.jid+":").encode(),calls[0])
        self.assertEqual(self.store.get(self.jid)["state"],"AWAITING_APPROVAL")
        with self.assertRaises(ValueError):
            dashboard.delete_video(self.root,self.jid,"old")
        self.assertTrue(video.exists())
        dashboard.delete_video(self.root,self.jid,version)
        self.assertFalse(video.exists())
        self.assertEqual(self.store.get(self.jid)["state"],"DELETED")
        self.assertFalse(self.store.pending())
        self.assertFalse(dashboard.snapshot(self.root)["jobs"])
        self.assertFalse(self.store.db.execute("SELECT 1 FROM approval_tokens").fetchone())
        self.assertEqual(digest(next((self.root/".video-trash").glob("*.mp4"))),version)

    def test_failed_project_without_output(self):
        def row():
            return dashboard.snapshot(self.root)["jobs"][0]
        self.assertIsNone(row()["delete_version"])
        self.store.advance(self.jid,"VERIFIED")
        self.store.failure(self.jid,ValueError())
        version=row()["delete_version"]
        owner=self.store.claim("job:"+self.jid)
        with self.assertRaises(RuntimeError):
            dashboard.delete_video(self.root,self.jid,version)
        self.store.release("job:"+self.jid,owner)
        self.store.failure(self.jid,ValueError())
        with self.assertRaises(ValueError):
            dashboard.delete_video(self.root,self.jid,version)
        dashboard.delete_video(self.root,self.jid,row()["delete_version"])
        self.assertFalse(dashboard.snapshot(self.root)["jobs"])
        self.assertFalse(self.store.pending())
        self.assertFalse((self.root/".video-trash").exists())
        self.assertNotEqual(self.store.create("A story"),self.jid)

    def test_bridge_demo_uses_script(self):
        for scene in kit.bridge_story()["scenes"]:
            self.assertEqual(scene["narration"],kit.DEMO_LINES[scene["id"]])
