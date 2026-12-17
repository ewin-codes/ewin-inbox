from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests.common import tagged

from .common import OmnichannelCase

REASON = "No email in this request"


def conversation(env, account):
    identity = env["omnichannel.identity"].create(
        {"account_id": account.id, "external_id": "form-1", "display_name": "Anna"})
    return env["omnichannel.conversation"].create(
        {"name": "Anna", "account_id": account.id, "identity_id": identity.id})


@tagged("post_install", "-at_install")
class TestReplyBlocked(OmnichannelCase):
    """A channel can have no way to answer a particular conversation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.account = cls.env["omnichannel.account"].create(
            {"name": "Form", "channel_id": cls.channel.id, "state": "connected"})
        cls.conv = conversation(cls.env, cls.account)
        cls.service = cls.env["omnichannel.message.service"]

    def setUp(self):
        super().setUp()
        connector = self.env["omnichannel.connector"]
        self.startPatcher(self._with_connector(connector))
        self.blocked = self.startPatcher(
            patch.object(type(connector), "reply_blocked", return_value=REASON))

    def test_a_blocked_conversation_takes_no_reply(self):
        with self.assertRaisesRegex(UserError, REASON):
            self.service.create_outbound(self.conv, "<p>Hi</p>")
        self.assertFalse(self.conv.omni_message_ids)
        self.assertFalse(self.conv.operator_id)

    def test_a_blocked_conversation_takes_no_scheduled_reply(self):
        with self.assertRaisesRegex(UserError, REASON):
            self.service.create_outbound(
                self.conv, "<p>Hi</p>", scheduled_at=fields.Datetime.now() + timedelta(hours=1))
        self.assertFalse(self.conv.omni_message_ids)

    def test_the_reply_tab_names_the_channel_of_the_answer(self):
        self.assertEqual(self.conv.reply_channel_name, self.channel.name)

    def test_a_note_is_still_written(self):
        note = self.service.create_outbound(self.conv, "<p>Call them</p>", is_internal=True)
        self.assertTrue(note.is_internal)

    def test_a_reply_typed_in_discuss_is_refused(self):
        mail = self.env["mail.message"].create({"body": "<p>Hi</p>", "message_type": "comment"})
        with self.assertRaisesRegex(UserError, REASON):
            self.service.create_outbound_from_discuss(self.conv, mail)
        self.assertFalse(self.conv.omni_message_ids)

    def test_the_field_shows_the_reason(self):
        self.conv.invalidate_recordset()
        self.assertEqual(self.conv.reply_blocked, REASON)

    def test_the_reason_is_read_anew_for_every_reply(self):
        self.assertEqual(self.conv.reply_blocked, REASON)
        self.blocked.return_value = ""
        self.assertTrue(self.service.create_outbound(self.conv, "<p>Hi</p>"))


@tagged("post_install", "-at_install")
class TestReplyNotBlocked(OmnichannelCase):
    def test_channels_do_not_block_by_default(self):
        account = self.env["omnichannel.account"].create({"name": "Any", "channel_id": self.channel.id})
        conv = conversation(self.env, account)
        self.assertEqual(self.env["omnichannel.connector"].reply_blocked(conv), "")
        self.assertFalse(conv.reply_blocked)
