import json
import os
import unittest
from unittest.mock import patch
from content_system import connections as links
from content_system import integrations as api


class ConnectionsTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{},clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        api.saved_telegram.cache_clear()
        self.addCleanup(api.saved_telegram.cache_clear)
        self.addCleanup(links._checks.clear)

    def test_private_chat_matches_reviewer(self):
        with patch.object(api,"telegram",side_effect=[dict(is_bot=True,username="test"),dict(type="private",id=42)]):
            with self.assertRaises(ValueError):
                links.verify_bot("123456:"+"a"*30,"42","43")

    def test_oauth_rejects_untrusted_endpoint(self):
        with self.assertRaises(ValueError):
            links.desktop_client({"installed":{"auth_uri":"https://example.org"}})

    def test_telegram_setup_and_redaction(self):
        token="123456:"+"b"*30
        with patch.object(api,"credential_store") as keyring,patch.object(links,"confirm") as confirm,patch.object(
                api,"telegram",side_effect=[dict(is_bot=True,username="review"),dict(type="private",id=42)]):
            keyring.return_value.get_password.return_value=json.dumps([token,"42","42"])
            result=links.perform("telegram","link",dict(token=token,chat="42",user="42"))
            confirm.assert_called_once()
            keyring.return_value.set_password.assert_called_once()
            self.assertTrue(result["checks"]["telegram"]["ok"])
            self.assertNotIn(token,json.dumps(result))

    def test_read_only_channel_check(self):
        with patch.object(api,"youtube_check",return_value={"channel_found":True}),patch.object(
                api,"credential_store") as keyring,patch.object(api,"publish") as publish:
            keyring.return_value.get_password.return_value=None
            result=links.perform("youtube","check",{})
            self.assertTrue(result["checks"]["youtube"]["ok"])
            self.assertFalse(result["youtube"]["publishing"])
            publish.assert_not_called()
