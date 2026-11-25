from unittest.mock import patch

import requests

from odoo.tests import TransactionCase, tagged

from odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client import (
    TelegramApiClient,
    TelegramApiError,
)


@tagged("post_install", "-at_install")
class TestApiClientTokenRedaction(TransactionCase):
    def test_network_error_redacts_token(self):
        client = TelegramApiClient(
            token="123456:SECRETTOKEN", api_base_url="https://api.telegram.org")
        err_msg = (
            "HTTPSConnectionPool(host='api.telegram.org', port=443): "
            "Max retries exceeded with url: /bot123456:SECRETTOKEN/getMe")
        with patch("requests.post", side_effect=requests.ConnectionError(err_msg)):
            with self.assertRaises(TelegramApiError) as cm:
                client.get_me()
        self.assertNotIn("SECRETTOKEN", cm.exception.description)
        self.assertIn("/bot***", cm.exception.description)


@tagged("post_install", "-at_install")
class TestApiClientReplies(TransactionCase):
    def _post(self, call):
        class Resp:
            status_code = 200
            content = b"1"

            def json(self):
                return {"ok": True, "result": {"message_id": 9}}
        with patch("requests.post", return_value=Resp()) as post:
            call(TelegramApiClient(token="1:T"))
        return post.call_args.kwargs["data"]

    def test_send_message_reply_parameters(self):
        import json
        data = self._post(lambda c: c.send_message(555, "Hi", reply_to=77))
        self.assertNotIn("reply_to_message_id", data)
        self.assertEqual(json.loads(data["reply_parameters"]),
                         {"message_id": 77, "allow_sending_without_reply": True})

    def test_send_photo_reply_parameters(self):
        import json
        data = self._post(lambda c: c.send_photo(555, b"x", "a.png", "cap", reply_to=77))
        self.assertEqual(json.loads(data["reply_parameters"])["message_id"], 77)

    def test_send_chat_action(self):
        data = self._post(lambda c: c.send_chat_action(555, "typing"))
        self.assertEqual(data, {"chat_id": 555, "action": "typing"})
