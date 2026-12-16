from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client import TelegramApiError

SEND = "odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client.TelegramApiClient.send_message"


@tagged("post_install", "-at_install")
class TestSendTest(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.channel = cls.env.ref("ewin_omnichannel_telegram.channel_telegram")
        cls.account = cls._account("Shop bot")
        cls.other = cls._account("Other bot")

    @classmethod
    def _account(cls, name):
        return cls.env["omnichannel.account"].create({
            "name": name, "channel_id": cls.channel.id, "tg_bot_token": "T", "tg_bot_username": "shop_bot"})

    def _chat(self, account, external_id, name):
        identity = self.env["omnichannel.identity"].create({
            "account_id": account.id, "external_id": external_id, "display_name": name})
        return self.env["omnichannel.conversation"].create({"account_id": account.id, "identity_id": identity.id})

    def _wizard(self, account):
        action = account.action_tg_send_test()
        self.assertEqual(action["res_model"], "omnichannel.telegram.test.wizard")
        return self.env[action["res_model"]].browse(action["res_id"])

    def test_the_button_offers_the_chats_of_this_bot_only(self):
        mine = self._chat(self.account, "11", "Max")
        self._chat(self.other, "22", "Ann")
        wizard = self._wizard(self.account)
        self.assertEqual(wizard.available_ids, mine.identity_id)
        self.assertFalse(wizard.identity_id, "the recipient is chosen by hand: the last one to write may be a customer")

    def test_the_test_goes_to_the_chosen_chat(self):
        chat = self._chat(self.account, "11", "Max")
        wizard = self._wizard(self.account)
        wizard.identity_id = chat.identity_id
        with patch(SEND, return_value={"message_id": 5}) as send:
            answer = wizard.action_send()
        self.assertEqual(send.call_args.args, ("11", wizard.body))
        self.assertEqual(answer["params"]["type"], "success")

    def test_nobody_wrote_to_the_bot_yet(self):
        wizard = self._wizard(self.account)
        self.assertFalse(wizard.available_ids)
        self.assertEqual(wizard.bot_url, "https://t.me/shop_bot")
        with patch(SEND) as send, self.assertRaises(UserError):
            wizard.action_send()
        self.assertFalse(send.called)

    def test_a_chat_of_another_bot_is_refused(self):
        stranger = self._chat(self.other, "22", "Ann")
        wizard = self._wizard(self.account)
        wizard.identity_id = stranger.identity_id
        with patch(SEND) as send, self.assertRaises(UserError):
            wizard.action_send()
        self.assertFalse(send.called)

    def test_a_refusal_is_told_in_plain_words(self):
        chat = self._chat(self.account, "11", "Max")
        wizard = self._wizard(self.account)
        wizard.identity_id = chat.identity_id
        with patch(SEND, side_effect=TelegramApiError(403, "Forbidden: bot was blocked by the user")):
            answer = wizard.action_send()
        self.assertEqual((answer["params"]["type"], answer["params"]["message"]),
                         ("danger", "The user has blocked the Telegram bot."))

    def test_an_operator_cannot_send_a_test(self):
        operator = new_test_user(
            self.env, "tg_test_operator", groups="base.group_user,ewin_omnichannel_core.group_omni_operator")
        with self.assertRaises(AccessError):
            self.account.with_user(operator).action_tg_send_test()
