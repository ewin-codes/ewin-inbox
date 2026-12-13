import uuid

from .common import LivechatCase
from odoo.tests import tagged


@tagged("post_install", "-at_install")
class TestLivechatOutbound(LivechatCase):
    def _website(self):
        return self.env["website"].search([], limit=1)

    def _open_conversation(self):
        # website.visitor.access_token defaults via a method that requires an
        # HTTP request (raises outside the frontend); set it explicitly, as
        # test_ingestion.py does.
        visitor = self.env["website.visitor"].create({
            "website_id": self._website().id,
            "access_token": uuid.uuid4().hex})
        channel = self._make_session(visitor=visitor)
        self._visitor_post(channel, body="hello")
        conv = self.env["omnichannel.conversation"].search(
            [("account_id", "=", self.account.id)], limit=1)
        conv.operator_id = self.env.user
        return conv, channel

    def test_operator_reply_reaches_the_livechat_channel(self):
        conv, channel = self._open_conversation()
        before = len(channel.message_ids)
        self.env["omnichannel.message.service"].create_outbound(
            conv, "Sure, I can help")
        self.assertTrue(any(
            "Sure, I can help" in (m.body or "")
            for m in channel.message_ids))
        self.assertGreater(len(channel.message_ids), before)
        out = conv.omni_message_ids.filtered(
            lambda m: m.direction == "outbound")
        self.assertEqual(out.state, "sent")

    def test_a_multi_line_reply_reaches_the_visitor_with_its_lines(self):
        conv, channel = self._open_conversation()
        self.env["omnichannel.message.service"].create_outbound(
            conv, "First line\nsecond line")
        posted = channel.message_ids.filtered(
            lambda m: "First line" in (m.body or ""))
        self.assertIn("First line<br>second line", posted.body)

    def test_outbound_is_not_reingested(self):
        conv, channel = self._open_conversation()
        self.env["omnichannel.message.service"].create_outbound(
            conv, "reply body")
        inbound = conv.omni_message_ids.filtered(
            lambda m: m.direction == "inbound")
        self.assertEqual(len(inbound), 1,
                         "our own outbound must not be ingested as inbound")

    def test_download_attachment_returns_independent_copy(self):
        att = self.env["ir.attachment"].create({
            "name": "f.txt", "datas": b"aGVsbG8="})
        result = self.account._get_connector().download_attachment(
            self.account, {"attachment_id": att.id})
        self.assertTrue(result)
        self.assertNotEqual(result.id, att.id)

    def test_reply_posts_with_parent(self):
        conv, channel = self._open_conversation()
        question = conv.omni_message_ids.filtered(lambda m: m.direction == "inbound")
        self.env["omnichannel.message.service"].create_outbound(
            conv, "Sure", sender_type="bot", reply_to=question)
        out = conv.omni_message_ids.filtered(lambda m: m.direction == "outbound")
        posted = self.env["mail.message"].browse(int(out.external_message_id))
        self.assertEqual(posted.parent_id.id, int(question.external_message_id))

    def test_reply_parent_from_other_channel_ignored(self):
        conv, channel = self._open_conversation()
        other = self._make_session(guest=self.env["mail.guest"].create({"name": "Visitor #2"}))
        foreign = self._visitor_post(other, body="elsewhere")
        question = conv.omni_message_ids.filtered(lambda m: m.direction == "inbound")
        question.external_message_id = str(foreign.id)
        self.env["omnichannel.message.service"].create_outbound(
            conv, "Sure", sender_type="bot", reply_to=question)
        out = conv.omni_message_ids.filtered(lambda m: m.direction == "outbound")
        self.assertFalse(self.env["mail.message"].browse(int(out.external_message_id)).parent_id)

    def test_send_typing_marks_operator_typing(self):
        from unittest.mock import patch
        conv, channel = self._open_conversation()
        Member = type(self.env["discuss.channel.member"])
        with patch.object(Member, "_notify_typing", autospec=True) as typing:
            self.env["omnichannel.connector.livechat"].send_typing(self.account, conv)
        member = typing.call_args.args[0]
        self.assertEqual(member.partner_id, self.bridge_user.partner_id)
        self.assertEqual(member.channel_id, channel)
        self.assertIs(typing.call_args.args[1], True)

    def test_send_typing_false_clears_it(self):
        """The bot's typing hint ends with its reply: Odoo's window would otherwise keep it for 60 s."""
        from unittest.mock import patch
        conv, channel = self._open_conversation()
        Member = type(self.env["discuss.channel.member"])
        with patch.object(Member, "_notify_typing", autospec=True) as typing:
            self.env["omnichannel.connector.livechat"].send_typing(self.account, conv, typing=False)
        self.assertEqual(typing.call_args.args[0].partner_id, self.bridge_user.partner_id)
        self.assertIs(typing.call_args.args[1], False)
