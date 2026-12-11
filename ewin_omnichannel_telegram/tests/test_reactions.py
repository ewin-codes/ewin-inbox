from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

SET_REACTION = ("odoo.addons.ewin_omnichannel_telegram.services."
                "telegram_api_client.TelegramApiClient.set_message_reaction")


@tagged("post_install", "-at_install")
class TestTelegramReactions(TransactionCase):
    """Reactions both ways: the operator's one reaction reaches the bot's chat,
    the customer's set of reactions shows in the Inbox."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        channel = cls.env.ref("ewin_omnichannel_telegram.channel_telegram")
        cls.account = cls.env["omnichannel.account"].create({
            "name": "Bot", "channel_id": channel.id,
            "tg_bot_token": "T", "tg_webhook_secret": "S"})
        cls.connector = cls.env["omnichannel.connector.telegram"]
        cls.headers = {"X-Telegram-Bot-Api-Secret-Token": "S"}
        cls.connector.parse_webhook(cls.account, {"update_id": 1, "message": {
            "message_id": 987, "date": 1700000000,
            "from": {"id": 123, "first_name": "Ivan"},
            "chat": {"id": 123, "type": "private"}, "text": "Hello"}}, cls.headers)
        cls.message = cls.env["omnichannel.message"].search(
            [("account_id", "=", cls.account.id)])
        cls.mail = cls.message.mail_message_id
        cls.customer = cls.message.conversation_id.partner_id
        cls.operator = cls.env.ref("base.user_admin").partner_id

    def _reactions(self, partner):
        return self.env["mail.message.reaction"].search([
            ("message_id", "=", self.mail.id), ("partner_id", "=", partner.id)]).mapped("content")

    def _customer_reacts(self, upd, *emojis):
        self.connector.parse_webhook(self.account, {"update_id": upd, "message_reaction": {
            "chat": {"id": 123, "type": "private"}, "message_id": 987,
            "user": {"id": 123, "first_name": "Ivan"}, "date": 1700000100,
            "old_reaction": [],
            "new_reaction": [{"type": "emoji", "emoji": e} for e in emojis]}}, self.headers)

    def _operator_reacts(self, content, action="add"):
        self.mail._message_reaction(content, action, self.operator, self.env["mail.guest"])

    def test_features(self):
        features = self.connector.chat_features(self.account)
        self.assertTrue(features["reply"] and features["react"] and features["react_single"])
        self.assertIn("👍", features["react_emojis"])
        self.assertNotIn("🙂", features["react_emojis"], "only Telegram's own list")

    def test_customer_reaction_shows_and_goes(self):
        self.assertTrue(self.mail and self.customer)
        self._customer_reacts(2, "🔥")
        self.assertEqual(self._reactions(self.customer), ["🔥"])
        self._customer_reacts(3, "👍")
        self.assertEqual(self._reactions(self.customer), ["👍"], "the new set replaces the old")
        self._customer_reacts(4)
        self.assertEqual(self._reactions(self.customer), [])
        self.assertEqual(len(self.env["omnichannel.message"].search(
            [("account_id", "=", self.account.id)])), 1, "a reaction is not a message")

    def test_customer_reaction_does_not_echo_back(self):
        with patch(SET_REACTION) as sent:
            self._customer_reacts(2, "🔥")
        sent.assert_not_called()

    def test_operator_reaction_is_one(self):
        with patch(SET_REACTION) as sent:
            self._operator_reacts("👍")
            sent.assert_called_with("123", 987, ["👍"])
            self._operator_reacts("🔥")
            sent.assert_called_with("123", 987, ["🔥"])
            self.assertEqual(self._reactions(self.operator), ["🔥"],
                             "the chat keeps the one reaction the customer sees")
            self._operator_reacts("🔥", "remove")
            sent.assert_called_with("123", 987, [])

    def test_operator_emoji_with_variation_selector(self):
        with patch(SET_REACTION) as sent:
            self._operator_reacts("❤️")
        sent.assert_called_with("123", 987, ["❤"])

    def test_webhook_asks_for_reactions(self):
        from odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client \
            import TelegramApiClient
        with patch.object(TelegramApiClient, "_call", return_value=True) as call:
            TelegramApiClient("T").set_webhook("https://x/hook", "S")
        self.assertIn("message_reaction", call.call_args.args[1]["allowed_updates"])
