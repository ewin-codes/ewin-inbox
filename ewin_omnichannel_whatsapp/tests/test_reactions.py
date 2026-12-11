from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

SEND_REACTION = ("odoo.addons.ewin_omnichannel_whatsapp.services."
                 "whatsapp_api_client.WhatsAppApiClient.send_reaction")


@tagged("post_install", "-at_install")
class TestWhatsAppReactions(TransactionCase):
    """A reaction in WhatsApp is one emoji per sender on a message, both ways."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        channel = cls.env.ref("ewin_omnichannel_whatsapp.channel_whatsapp")
        cls.account = cls.env["omnichannel.account"].create({
            "name": "WA", "channel_id": channel.id,
            "wa_phone_number_id": "PN1", "wa_access_token": "T", "wa_app_secret": "S"})
        cls.connector = cls.env["omnichannel.connector.whatsapp"]
        cls.connector.parse_webhook(cls.account, cls._payload({
            "id": "wamid.1", "type": "text", "text": {"body": "Hello"}}), {})
        cls.message = cls.env["omnichannel.message"].search(
            [("account_id", "=", cls.account.id)])
        cls.mail = cls.message.mail_message_id
        cls.customer = cls.message.conversation_id.partner_id
        cls.operator = cls.env.ref("base.user_admin").partner_id

    @staticmethod
    def _payload(message):
        message = dict(message, **{"from": "15551230000", "timestamp": "1700000000"})
        return {"object": "whatsapp_business_account", "entry": [{"changes": [{
            "field": "messages", "value": {
                "messaging_product": "whatsapp",
                "metadata": {"phone_number_id": "PN1"},
                "contacts": [{"profile": {"name": "Ann"}, "wa_id": "15551230000"}],
                "messages": [message]}}]}]}

    def _customer_reacts(self, wamid, emoji):
        self.connector.parse_webhook(self.account, self._payload({
            "id": wamid, "type": "reaction",
            "reaction": {"message_id": "wamid.1", "emoji": emoji}}), {})

    def _reactions(self, partner):
        return self.env["mail.message.reaction"].search([
            ("message_id", "=", self.mail.id), ("partner_id", "=", partner.id)]).mapped("content")

    def test_customer_reaction_shows_and_goes(self):
        self._customer_reacts("wamid.r1", "😂")
        self.assertEqual(self._reactions(self.customer), ["😂"])
        self._customer_reacts("wamid.r2", "🙏")
        self.assertEqual(self._reactions(self.customer), ["🙏"])
        self._customer_reacts("wamid.r3", "")
        self.assertEqual(self._reactions(self.customer), [])
        self.assertEqual(len(self.env["omnichannel.message"].search(
            [("account_id", "=", self.account.id)])), 1, "a reaction is not a message")

    def test_operator_reaction_is_one(self):
        with patch(SEND_REACTION) as sent:
            self.mail._message_reaction("👍", "add", self.operator, self.env["mail.guest"])
            sent.assert_called_with("15551230000", "wamid.1", "👍")
            self.mail._message_reaction("🙂", "add", self.operator, self.env["mail.guest"])
            sent.assert_called_with("15551230000", "wamid.1", "🙂")
            self.assertEqual(self._reactions(self.operator), ["🙂"])
            self.mail._message_reaction("🙂", "remove", self.operator, self.env["mail.guest"])
            sent.assert_called_with("15551230000", "wamid.1", "")

    def test_features(self):
        self.assertEqual(self.connector.chat_features(self.account),
                         {"reply": True, "react": True, "react_single": True})
