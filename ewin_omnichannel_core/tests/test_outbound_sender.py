from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestOutboundSender(OmnichannelCase):
    """A reply may be written by the bot and may quote the message it answers."""

    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create(
            {"name": "Test", "channel_id": self.channel.id})
        self.identity = self.env["omnichannel.identity"].create(
            {"account_id": self.account.id, "external_id": "1"})
        self.conv = self.env["omnichannel.conversation"].create({
            "name": "c", "account_id": self.account.id,
            "identity_id": self.identity.id})
        self.connector = self._fake_connector()
        self.service = self.env["omnichannel.message.service"]
        self.bot = self.env["res.partner"].create({"name": "Lucia (bot)"})

    def inbound(self, conv=None, ext="in-1"):
        with self._with_connector(self.connector):
            return self.service.create_inbound(
                conv or self.conv, {"text": "Hola", "external_message_id": ext})

    def test_operator_reply_unchanged(self):
        with self._with_connector(self.connector):
            message = self.service.create_outbound(self.conv, "<p>Hi</p>")
        self.assertEqual(message.sender_type, "operator")
        self.assertEqual(message.author_partner_id, self.env.user.partner_id)
        self.assertEqual(self.conv.operator_id, self.env.user)
        self.assertTrue(self.conv.first_operator_message_at)
        self.assertFalse(message.reply_to_id)

    def test_bot_reply_does_not_take_conversation(self):
        with self._with_connector(self.connector):
            message = self.service.create_outbound(
                self.conv, "<p>Hola</p>", sender_type="bot", author_partner=self.bot)
        self.assertEqual((message.sender_type, message.author_partner_id), ("bot", self.bot))
        self.assertFalse(self.conv.operator_id)
        self.assertFalse(self.conv.first_operator_message_at)
        self.assertFalse(self.conv.last_operator_message_at)
        self.assertTrue(self.conv.last_message_at)
        self.assertEqual(self.connector.send_message.call_count, 1)
        self.assertEqual(message.state, "sent")

    def test_reply_to_recorded(self):
        question = self.inbound()
        with self._with_connector(self.connector):
            message = self.service.create_outbound(
                self.conv, "<p>60 EUR</p>", sender_type="bot", reply_to=question)
        self.assertEqual(message.reply_to_id, question)

    def test_reply_to_other_conversation_refused(self):
        other = self.env["omnichannel.conversation"].create({
            "name": "other", "account_id": self.account.id,
            "identity_id": self.identity.id})
        foreign = self.inbound(conv=other, ext="in-9")
        with self._with_connector(self.connector), self.assertRaises(UserError):
            self.service.create_outbound(self.conv, "<p>x</p>", reply_to=foreign)
