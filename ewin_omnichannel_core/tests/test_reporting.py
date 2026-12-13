import ast
from unittest.mock import patch

from lxml import etree

from odoo.tests import tagged

from .common import OmnichannelCase

SEND_PATH = ("odoo.addons.ewin_omnichannel_telegram.services."
             "telegram_api_client.TelegramApiClient.send_message")


@tagged("post_install", "-at_install")
class TestReporting(OmnichannelCase):
    def setUp(self):
        super().setUp()
        # create_outbound delivers synchronously through a real connector, so
        # use the Telegram channel and mock the network call.
        self.tg_channel = self.env.ref(
            "ewin_omnichannel_telegram.channel_telegram", raise_if_not_found=False)
        if not self.tg_channel:
            self.skipTest("telegram module not installed")
        self.account = self.env["omnichannel.account"].create({
            "name": "Bot", "channel_id": self.tg_channel.id, "tg_bot_token": "T"})
        self.identity = self.env["omnichannel.identity"].create(
            {"account_id": self.account.id, "external_id": "123"})
        self.conv = self.env["omnichannel.conversation"].create({
            "name": "Conv", "account_id": self.account.id,
            "identity_id": self.identity.id})

    def test_first_response_seconds_measured(self):
        svc = self.env["omnichannel.message.service"]
        svc.create_inbound(
            self.conv, {"text": "hi", "type": "text",
                        "external_message_id": "c1"})
        self.assertTrue(self.conv.first_customer_message_at)
        self.assertEqual(self.conv.first_response_seconds, 0)  # no reply yet
        self.conv.first_customer_message_at = "2026-01-01 10:00:00"
        with patch(SEND_PATH, return_value={"message_id": 7}):
            svc.create_outbound(self.conv, "hello")
        self.conv.first_operator_message_at = "2026-01-01 10:02:00"
        self.conv.invalidate_recordset(["first_response_seconds"])
        self.assertEqual(self.conv.first_response_seconds, 120)

    def test_first_operator_time_is_set_once(self):
        svc = self.env["omnichannel.message.service"]
        with patch(SEND_PATH, return_value={"message_id": 1}):
            svc.create_outbound(self.conv, "first")
            first = self.conv.first_operator_message_at
            self.assertTrue(first)
            svc.create_outbound(self.conv, "second")
        self.assertEqual(self.conv.first_operator_message_at, first)

    def test_internal_note_is_not_a_response(self):
        svc = self.env["omnichannel.message.service"]
        svc.create_outbound(self.conv, "note", is_internal=True)
        self.assertFalse(self.conv.first_operator_message_at)


@tagged("post_install", "-at_install")
class TestConversationsAnalysis(OmnichannelCase):
    """Conversations Analysis reads the average first response in minutes,
    over the conversations somebody answered (a filter on by default)."""

    def setUp(self):
        super().setUp()
        account = self.env["omnichannel.account"].create(
            {"name": "Analysis", "channel_id": self.channel.id})
        Conversation = self.env["omnichannel.conversation"]
        self.convs = Conversation
        for ext, answered_after in (("a", 120), ("b", None)):
            identity = self.env["omnichannel.identity"].create(
                {"account_id": account.id, "external_id": ext})
            conv = Conversation.create({
                "name": ext, "account_id": account.id, "identity_id": identity.id,
                "first_customer_message_at": "2026-01-01 10:00:00"})
            if answered_after:
                conv.first_operator_message_at = f"2026-01-01 10:0{answered_after // 60}:00"
            self.convs |= conv

    def _answered_filter(self):
        arch = self.env["omnichannel.conversation"].get_view(
            self.env.ref("ewin_omnichannel_core.view_conversation_search").id, "search")["arch"]
        node = etree.fromstring(arch).xpath("//filter[@name='answered']")[0]
        return ast.literal_eval(node.get("domain"))

    def test_first_response_in_minutes(self):
        self.assertEqual(self.convs[0].first_response_minutes, 2.0)

    def test_the_answered_filter_skips_conversations_the_company_started(self):
        """An operator who wrote before the customer answered no question:
        such a conversation, or one the customer never wrote in, is not
        counted at 0 minutes."""
        account = self.convs[0].account_id
        Conversation = self.env["omnichannel.conversation"]
        for ext, customer_at in (("c", "2026-01-01 10:00:00"), ("d", False)):
            identity = self.env["omnichannel.identity"].create(
                {"account_id": account.id, "external_id": ext})
            self.convs |= Conversation.create({
                "name": ext, "account_id": account.id, "identity_id": identity.id,
                "first_customer_message_at": customer_at,
                "first_operator_message_at": "2026-01-01 09:00:00"})
        domain = [("id", "in", self.convs.ids)] + self._answered_filter()
        [(average,)] = Conversation._read_group(domain, [], ["first_response_minutes:avg"])
        self.assertEqual(average, 2.0)

    def test_the_average_skips_the_unanswered_by_default(self):
        action = self.env.ref("ewin_omnichannel_core.action_report_conversations")
        self.assertIn("search_default_answered", action.context)
        domain = [("id", "in", self.convs.ids)] + self._answered_filter()
        [(average,)] = self.env["omnichannel.conversation"]._read_group(
            domain, [], ["first_response_minutes:avg"])
        self.assertEqual(average, 2.0)

    def test_the_reply_target_id_is_not_offered_as_a_measure(self):
        # a message id summed up means nothing in Conversations Analysis
        info = self.env["omnichannel.conversation"].fields_get(
            ["composer_reply_mail_id"], ["aggregator"])
        self.assertFalse(info["composer_reply_mail_id"].get("aggregator"))
