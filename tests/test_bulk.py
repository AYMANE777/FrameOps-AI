import os
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from content_system import dashboard
from content_system.store import Store, digest


@unittest.skipUnless(os.getenv("KIT_TEST_LIVE")=="1","requires Chrome")
class BulkTests(unittest.TestCase):
    def test_bulk_controls(self):
        from playwright.sync_api import sync_playwright
        with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
            root=Path(temp)
            store=Store(root/"runtime.sqlite")
            for i in range(2):
                jid=store.create("Review "+str(i))
                folder=root/"jobs"/jid
                folder.mkdir(parents=True)
                path=folder/"video.mp4"
                path.write_bytes(b"fixture")
                with store.db:
                    store.db.execute("UPDATE jobs SET state='AWAITING_APPROVAL',artifact=?,hash=? WHERE id=?",
                                     (str(path),digest(path),jid))
                store.failure(store.create("Draft "+str(i)),ValueError())
            store.close()
            http=dashboard.server(root,0)
            Thread(target=http.serve_forever,daemon=True).start()
            browser=pw.chromium.launch(channel="chrome")
            try:
                with patch.object(dashboard.integrations,"telegram_config",return_value=("fixture","42","42")),patch.object(
                        dashboard.integrations,"notify",side_effect=[None,RuntimeError()]) as notify:
                    page=browser.new_page()
                    page.set_default_timeout(4000)
                    page.on("pageerror",lambda e:print(e))
                    page.route("**/poster/**",lambda r:r.abort())
                    page.route("**/api/connections/telegram/sync",lambda r:r.fulfill(json={"applied":0}))
                    page.goto("http://"+http.host+"/#projects")
                    page.check("#allVisible")
                    self.assertEqual(page.inner_text("#count"),"4 selected")
                    self.assertIn("(2)",page.inner_text("#resendBatch"))
                    page.fill("#q","failed")
                    self.assertEqual(page.inner_text("#count"),"2 selected")
                    self.assertTrue(page.is_disabled("#resendBatch"))
                    page.once("dialog",lambda d:d.dismiss())
                    page.click("#deleteBatch")
                    self.assertEqual(len(dashboard.snapshot(root)["jobs"]),4)
                    page.once("dialog",lambda d:d.accept())
                    page.click("#deleteBatch")
                    page.get_by_text("Deleted: 2 of 2.").wait_for()
                    self.assertEqual(len(dashboard.snapshot(root)["jobs"]),2)
                    page.click('a[href="#approvals"]')
                    page.check("#allVisible")
                    page.click("#clearBatch")
                    self.assertEqual(page.inner_text("#count"),"0 selected")
                    page.locator("[data-select]").first.check()
                    self.assertTrue(page.locator("#allVisible").evaluate("el=>el.indeterminate"))
                    page.check("#allVisible")
                    page.once("dialog",lambda d:d.accept())
                    page.click("#resendBatch")
                    page.get_by_text("Sent for review: 1 of 2.",exact=False).wait_for()
                    self.assertEqual(notify.call_count,2)
                    self.assertEqual(page.inner_text("#count"),"1 selected")
                    self.assertTrue(all(j["state"]=="AWAITING_APPROVAL" for j in dashboard.snapshot(root)["jobs"]))
                    page.set_viewport_size({"width":390,"height":844})
                    self.assertLessEqual(page.evaluate("document.body.scrollWidth"),390)
            finally:
                browser.close()
                http.shutdown()
                http.server_close()
