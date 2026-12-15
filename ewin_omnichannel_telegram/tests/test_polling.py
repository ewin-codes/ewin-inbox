from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from ..services.telegram_api_client import TelegramApiError

CLIENT = "odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client.TelegramApiClient"


@tagged("post_install", "-at_install")
class TestPolling(TransactionCase):
    """Telegram cannot deliver to an Odoo that is not on the internet: such a bot's messages are fetched instead.

    The cursor's commit and rollback are patched out: each update is kept on its own, and a test transaction
    must not be committed."""

    def setUp(self):
        super().setUp()
        self.env["omnichannel.account"].search([("channel_code", "=", "telegram")]).tg_polling = False
        self.account = self.env["omnichannel.account"].create({
            "name": "Bot", "channel_id": self.env.ref("ewin_omnichannel_telegram.channel_telegram").id,
            "tg_bot_token": "T", "state": "connected", "tg_polling": True})
        self.connector = self.env["omnichannel.connector.telegram"]
        self.commit = self.enterContext(patch.object(self.env.cr, "commit"))
        self.rollback = self.enterContext(patch.object(self.env.cr, "rollback"))

    def _base(self, url):
        self.env["ir.config_parameter"].sudo().set_param("web.base.url", url)

    def _update(self, upd, text="Hello"):
        return {"update_id": upd, "message": {
            "message_id": upd + 1000, "date": 1700000000, "from": {"id": 5, "first_name": "Ivan"},
            "chat": {"id": 5, "type": "private"}, "text": text}}

    def _messages(self):
        return self.env["omnichannel.message"].search([("account_id", "=", self.account.id)])

    def _connect(self, info=None):
        with patch(f"{CLIENT}.get_me", return_value={"id": 7, "username": "lumen_bot"}), \
                patch(f"{CLIENT}.get_webhook_info", return_value=info or {"url": ""}):
            return self.connector.connect(self.account)

    def test_the_poll_brings_the_messages_into_the_inbox(self):
        with patch(f"{CLIENT}.get_updates", return_value=[self._update(10), self._update(11, "Anyone?")]) as get_updates:
            self.connector.poll_all()
        self.assertEqual(len(self._messages()), 2)
        self.assertEqual(self.account.tg_update_offset, 12)
        self.assertEqual(get_updates.call_args.args, (0,))
        with patch(f"{CLIENT}.get_updates", return_value=[]) as get_updates:
            self.connector.poll_all()
        self.assertEqual(get_updates.call_args.args, (12,))

    def test_only_connected_polling_bots_are_asked(self):
        self.account.tg_polling = False
        with patch(f"{CLIENT}.get_updates", return_value=[]) as get_updates:
            self.connector.poll_all()
            self.account.write({"tg_polling": True, "state": "disabled"})
            self.connector.poll_all()
        self.assertFalse(get_updates.called)

    def test_a_broken_update_goes_to_the_retry_queue_and_the_next_one_arrives(self):
        Routing = type(self.env["omnichannel.routing.service"])
        process = Routing.process_event

        def fail_first(service, account, normalized):
            if "bad" in str(normalized):
                raise ValueError("boom")
            return process(service, account, normalized)
        with patch(f"{CLIENT}.get_updates", return_value=[self._update(10, "bad"), self._update(11, "good")]), \
                patch.object(Routing, "process_event", fail_first), \
                mute_logger("odoo.addons.ewin_omnichannel_telegram.models.telegram_connector"):
            self.connector.poll_all()
        self.assertEqual(len(self._messages()), 1)
        self.assertEqual(self.account.tg_update_offset, 12)
        job = self.env["omnichannel.job"].search([("method", "=", "receive_update_job")], order="id desc", limit=1)
        self.assertEqual(job.args["payload"]["update_id"], 10)

    def test_a_network_failure_keeps_the_bot_connected_and_is_forgotten_later(self):
        with patch(f"{CLIENT}.get_updates", side_effect=TelegramApiError(0, "Network error: down")):
            self.connector.poll_all()
        self.assertEqual(self.account.state, "connected")
        self.assertIn("Network error", self.account.last_error)
        with patch(f"{CLIENT}.get_updates", return_value=[]):
            self.connector.poll_all()
        self.assertFalse(self.account.last_error)

    def test_a_revoked_token_is_an_error(self):
        with patch(f"{CLIENT}.get_updates", side_effect=TelegramApiError(401, "Unauthorized", retriable=False)):
            self.connector.poll_all()
        self.assertEqual(self.account.state, "error")

    def test_a_webhook_set_elsewhere_later_is_an_error(self):
        conflict = TelegramApiError(409, "Conflict: can't use getUpdates method while webhook is active; "
                                         "use deleteWebhook to delete the webhook first")
        with patch(f"{CLIENT}.get_updates", side_effect=conflict):
            self.connector.poll_all()
        self.assertEqual(self.account.state, "error")

    def test_check_connection_starts_the_polling_when_odoo_is_not_public(self):
        self.account.write({"tg_polling": False, "state": "draft"})
        self._base("http://localhost:8069")
        self._connect()
        self.assertEqual((self.account.state, self.account.tg_polling), ("connected", True))

    def test_check_connection_of_a_public_odoo_does_not_poll(self):
        self.account.write({"tg_polling": False, "state": "draft"})
        self._base("https://odoo.example.com")
        self._connect()
        self.assertEqual((self.account.state, self.account.tg_polling), ("connected", False))

    def test_a_bot_that_delivers_elsewhere_is_not_taken_over(self):
        self.account.write({"tg_polling": False, "state": "draft"})
        self._base("http://localhost:8069")
        with patch(f"{CLIENT}.delete_webhook") as delete_webhook:
            self._connect({"url": "https://shop.example.com/omnichannel/webhook/telegram/1"})
        self.assertFalse(delete_webhook.called)
        self.assertEqual((self.account.state, self.account.tg_polling), ("error", False))
        self.assertIn("shop.example.com", self.account.last_error)

    def test_a_registered_webhook_ends_the_polling(self):
        with patch(f"{CLIENT}.set_webhook"):
            self.connector.register_webhook(self.account)
        self.assertFalse(self.account.tg_polling)

    def test_another_bot_starts_from_its_own_first_update(self):
        self.account.tg_update_offset = 500
        self.account.tg_bot_token = "T"
        self.assertEqual(self.account.tg_update_offset, 500)
        self.account.tg_bot_token = "OTHER"
        self.assertEqual(self.account.tg_update_offset, 0)
