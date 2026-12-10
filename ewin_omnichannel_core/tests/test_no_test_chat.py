"""The Inbox has no test chat of its own. What counts in the queue and its counters is a hook
(``_omni_queue_domain``) another module narrows; an upgrade without such a module drops the old test chat data."""
from unittest.mock import patch

from odoo.tests import tagged

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestNoTestChat(OmnichannelCase):
    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create({"name": "Queue", "channel_id": self.channel.id})
        self.Conv = self.env["omnichannel.conversation"]
        self.n = 0

    def _inbound(self, uid, account=None):
        self.n += 1
        return self.env["omnichannel.routing.service"].process_event(account or self.account, {
            "event_id": f"test:notest:{uid}:{self.n}",
            "external_message_id": f"{uid}-{self.n}",
            "external_user": {"id": uid, "name": "Ana", "username": "ana", "language_code": "es"},
            "conversation": {"external_id": uid, "type": "private"},
            "message": {"type": "text", "text": "Hola", "attachments": [], "reply_to_external_message_id": None},
            "raw_payload": {},
        }).conversation_id

    def _leaving_out(self, conv):
        return patch.object(type(self.Conv), "_omni_queue_domain", lambda model: [("id", "!=", conv.id)])

    def test_inbox_ships_no_test_chat(self):
        owned = self.env["ir.model.data"].search([
            ("module", "=", "ewin_omnichannel_core"),
            ("name", "in", ["model_omnichannel_test", "channel_test_chat", "action_test_chat",
                            "menu_omni_test_chat", "field_omnichannel_conversation__omni_is_test"])])
        self.assertFalse(owned)
        self.assertEqual(self.Conv._omni_queue_domain(), [])

    def test_counters_leave_out_what_the_hook_leaves_out(self):
        conv = self._inbound("801")
        counted = self.Conv.omni_menu_counters()["inbox"]
        with self._leaving_out(conv):
            self.assertEqual(self.Conv.omni_menu_counters()["inbox"],
                             {"unread": counted["unread"] - 1, "total": counted["total"] - 1})

    def test_upgrade_parking_leaves_out_what_the_hook_leaves_out(self):
        conv = self._inbound("802")
        with self._with_connector(self._fake_connector()):
            self.env["omnichannel.message.service"].with_context(omni_after_reply="open").create_outbound(
                conv, "Respuesta")
        self.assertEqual(conv.state, "open")
        with self._leaving_out(conv):
            self.assertFalse(self.Conv._omni_park_answered())
        self.assertEqual(conv.state, "open")

    def test_upgrade_drops_old_test_chat_data(self):
        channel = self.env["omnichannel.channel"].search([("code", "=", "test_chat")]) \
            or self.env["omnichannel.channel"].create({"name": "Test chat", "code": "test_chat"})
        test_account = self.env["omnichannel.account"].create({"name": "Test chat", "channel_id": channel.id})
        test_conv = self._inbound("test-abc", account=test_account)
        identity = test_conv.identity_id
        kept = self._inbound("803")
        self.Conv._omni_drop_test_chat()
        for record in (test_conv, identity, test_account, channel):
            self.assertFalse(record.exists(), record)
        self.assertTrue(kept.exists())
        self.assertTrue(kept.omni_message_ids)

    def test_upgrade_keeps_a_test_chat_another_module_took_over(self):
        channel = self.env["omnichannel.channel"].create({"name": "Sandbox", "code": "test_chat"})
        self.env["ir.model.data"].create({"module": "base", "name": "sandbox_channel_test_chat",
                                          "model": "omnichannel.channel", "res_id": channel.id})
        account = self.env["omnichannel.account"].create({"name": "Sandbox", "channel_id": channel.id})
        conv = self._inbound("test-kept", account=account)
        self.Conv._omni_drop_test_chat()
        for record in (conv, account, channel):
            self.assertTrue(record.exists(), record)
        self.Conv._omni_drop_test_chat(include_taken=True)
        for record in (conv, account, channel):
            self.assertFalse(record.exists(), record)

    def test_an_export_id_does_not_take_the_channel_over(self):
        channel = self.env["omnichannel.channel"].create({"name": "Exported", "code": "test_chat"})
        self.env["ir.model.data"].create({"module": "__export__", "name": "omnichannel_channel_x",
                                          "model": "omnichannel.channel", "res_id": channel.id})
        self.Conv._omni_drop_test_chat()
        self.assertFalse(channel.exists())
