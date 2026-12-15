from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from ..services.telegram_api_client import TelegramApiError

CLIENT = "odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client.TelegramApiClient"


@tagged("post_install", "-at_install")
class TestSetupWizardTelegram(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["omnichannel.account"].search([("channel_code", "=", "telegram"), ("state", "=", "draft")]).unlink()

    def _public(self, public=True):
        url = "https://odoo.example.com" if public else "http://localhost:8069"
        self.env["ir.config_parameter"].sudo().set_param("web.base.url", url)

    def _wizard(self):
        Wizard = self.env["omnichannel.setup.wizard"]
        return Wizard.browse(Wizard.action_start(["telegram"]))

    def _field(self, state, name):
        return next(field for field in state["channel"]["fields"] if field["name"] == name)

    def test_the_step_tells_how_to_get_a_token(self):
        step = self._wizard().wizard_state()["channel"]
        self.assertEqual(step["title"], "Connect Telegram")
        self.assertEqual(step["instructions"][0]["url"], "https://t.me/BotFather")
        self.assertEqual([field["name"] for field in step["fields"]], ["token"])
        self.assertEqual(step["fields"][0]["type"], "secret")

    def test_the_step_says_how_the_bot_username_ends(self):
        step = self._wizard().wizard_state()["channel"]
        self.assertIn("/newbot", step["instructions"][1]["title"])
        self.assertIn("ends in bot", step["instructions"][1]["text"])

    def test_the_step_helps_one_who_already_has_a_bot(self):
        more = self._wizard().wizard_state()["channel"]["more"]
        self.assertIn("Already have a Telegram bot?", more["title"])
        self.assertIn("/mybots", more["text"])

    def test_a_good_token_connects_the_bot_and_registers_the_webhook(self):
        self._public()
        wizard = self._wizard()
        with patch(f"{CLIENT}.get_me", return_value={"id": 7, "username": "lumen_bot"}), \
                patch(f"{CLIENT}.set_webhook") as set_webhook:
            wizard.wizard_write({"fields": {"token": "123:abc"}})
            account = wizard.account_id
            state = wizard.action_check()
        self.assertEqual((account.state, account.tg_bot_username), ("connected", "lumen_bot"))
        self.assertEqual(set_webhook.call_count, 1)
        self.assertEqual(state["step"], "done")
        self.assertIn("@lumen_bot", state["done"][0]["hint"])
        self.assertNotIn("123:abc", str(state))

    def test_without_a_public_address_no_webhook_is_registered(self):
        self._public(False)
        wizard = self._wizard()
        with patch(f"{CLIENT}.get_me", return_value={"id": 7, "username": "lumen_bot"}), \
                patch(f"{CLIENT}.get_webhook_info", return_value={"url": ""}), \
                patch(f"{CLIENT}.set_webhook") as set_webhook:
            wizard.wizard_write({"fields": {"token": "123:abc"}})
            account = wizard.account_id
            wizard.action_check()
        self.assertEqual((account.state, account.tg_polling), ("connected", True))
        self.assertFalse(set_webhook.called)

    def test_a_refused_webhook_falls_back_to_fetching_the_messages(self):
        self._public()
        wizard = self._wizard()
        refusal = TelegramApiError(400, "Bad Request: bad webhook: An HTTPS URL must be provided", retriable=False)
        with patch(f"{CLIENT}.get_me", return_value={"id": 7, "username": "lumen_bot"}), \
                patch(f"{CLIENT}.get_webhook_info", return_value={"url": ""}), \
                patch(f"{CLIENT}.set_webhook", side_effect=refusal):
            wizard.wizard_write({"fields": {"token": "123:abc"}})
            account = wizard.account_id
            state = wizard.action_check()
        self.assertEqual((account.state, account.tg_polling, account.last_error), ("connected", True, False))
        self.assertEqual(state["step"], "done")
        self.assertIn("within a minute", state["done"][0]["hint"])

    def test_a_bot_of_another_service_is_not_connected(self):
        self._public(False)
        wizard = self._wizard()
        with patch(f"{CLIENT}.get_me", return_value={"id": 7, "username": "lumen_bot"}), \
                patch(f"{CLIENT}.get_webhook_info", return_value={"url": "https://shop.example.com/hook"}):
            wizard.wizard_write({"fields": {"token": "123:abc"}})
            state = wizard.action_check()
        self.assertFalse(state["check_ok"])
        self.assertEqual(state["check_message"], "The bot already sends its messages to shop.example.com. "
                                                 "Disconnect it there or make a new bot.")

    def test_without_a_public_address_the_step_says_messages_come_once_a_minute(self):
        self._public(False)
        notes = self._wizard().wizard_state()["channel"]["notes"]
        self.assertEqual([(note["title"], note["info"]) for note in notes], [("Messages arrive once a minute", True)])

    def test_a_bad_token_says_so_without_the_token(self):
        wizard = self._wizard()
        with patch(f"{CLIENT}.get_me", side_effect=TelegramApiError(401, "Unauthorized", retriable=False)):
            wizard.wizard_write({"fields": {"token": "123:abc"}})
            state = wizard.action_check()
        self.assertFalse(state["check_ok"])
        self.assertEqual(state["check_message"], "The token did not work, copy it again")
        self.assertNotIn("123:abc", str(state))
        self.assertEqual(wizard.account_id.state, "error")

    def test_a_network_error_is_not_called_a_bad_token(self):
        wizard = self._wizard()
        down = TelegramApiError(0, "Network error: Max retries exceeded with url: /getMe", retriable=True)
        with patch(f"{CLIENT}.get_me", side_effect=down):
            wizard.wizard_write({"fields": {"token": "123:abc"}})
            state = wizard.action_check()
        self.assertFalse(state["check_ok"])
        self.assertNotIn("token did not work", state["check_message"])
        self.assertIn("Network error", state["check_message"])
        self.assertNotIn("123:abc", state["check_message"])

    def test_no_token_asks_for_one(self):
        wizard = self._wizard()
        with patch(f"{CLIENT}.get_me") as get_me:
            state = wizard.action_check()
        self.assertFalse(get_me.called)
        self.assertEqual(state["check_message"], "Paste the bot token")

    def test_a_saved_token_is_not_sent_back(self):
        wizard = self._wizard()
        wizard.wizard_write({"fields": {"token": "123:abc"}})
        field = self._field(self._wizard().wizard_state(), "token")
        self.assertEqual((field["value"], field["saved"]), ("", True))

    def test_an_empty_token_keeps_the_saved_one(self):
        wizard = self._wizard()
        wizard.wizard_write({"fields": {"token": "123:abc"}})
        wizard.wizard_write({"fields": {"token": ""}})
        self.assertEqual(wizard.account_id.tg_bot_token, "123:abc")
