from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged

from .test_connector_outbound import SEND_PATH

CLIENT_INIT = "odoo.addons.ewin_omnichannel_email.services.email_client.EmailClient.__init__"


@tagged("post_install", "-at_install")
class TestMailboxOfAccount(TransactionCase):
    """A connection can send its letters through the mailbox of another one:
    the sender, the server, the signature and the quoting are the mailbox's."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        channel = cls.env.ref("ewin_omnichannel_email.channel_email")
        cls.box_a, cls.box_b = cls.env["omnichannel.account"].create([{
            "name": name, "channel_id": channel.id, "email_address": f"{name}@{name}.com",
            "email_from_name": f"Team {name}", "email_password": "p", "email_signature": f"<p>Signed {name}</p>",
            "email_imap_host": f"imap.{name}.com", "email_smtp_host": f"smtp.{name}.com",
        } for name in ("a", "b")])
        identity = cls.env["omnichannel.identity"].create(
            {"account_id": cls.box_a.id, "external_id": "ann@x.com"})
        cls.conv = cls.env["omnichannel.conversation"].create(
            {"name": "Ann", "account_id": cls.box_a.id, "identity_id": identity.id})
        cls.env["omnichannel.message"].create({
            "conversation_id": cls.conv.id, "direction": "inbound", "sender_type": "customer",
            "body": "<p>A question</p>", "state": "delivered",
            "received_at": fields.Datetime.now() - timedelta(hours=1)})

    def setUp(self):
        super().setUp()
        Account = type(self.env["omnichannel.account"])
        self.startPatcher(patch.object(Account, "_email_mailbox", lambda account: self.box_b))
        self.startPatcher(patch.object(
            Account, "_email_subject", lambda account, conversation: "Your request on example.com"))

    def _send(self):
        with patch(SEND_PATH, return_value="<o@b.com>") as send, patch(CLIENT_INIT, return_value=None) as init:
            self.env["omnichannel.message.service"].create_outbound(self.conv, "<p>Hello</p>")
        self.assertEqual(init.call_args.args[0], self.box_b)
        return send.call_args.kwargs

    def test_the_letter_goes_out_of_the_mailbox_of_the_connection(self):
        letter = self._send()
        self.assertEqual((letter["from_name"], letter["from_addr"]), ("Team b", "b@b.com"))
        self.assertEqual(letter["to_addr"], "ann@x.com")
        self.assertTrue(letter["message_id"].endswith("@b.com>"))

    def test_the_subject_is_the_one_of_the_connection(self):
        self.assertEqual(self._send()["subject"], "Your request on example.com")

    def test_the_signature_is_the_one_of_the_mailbox(self):
        self.assertEqual(self.env["omnichannel.connector.email"].composer_signature(self.conv), "Signed b")

    def test_the_mailbox_decides_on_quoting(self):
        self.assertIn("A question", self._send()["html_body"])
        self.box_b.email_quote_history = False
        self.assertNotIn("A question", self._send()["html_body"])
        self.assertFalse(self.env["omnichannel.connector.email"].composer_quote(self.conv))

    def test_a_quoted_reply_of_ours_is_signed_by_the_mailbox(self):
        self._send()
        self.assertIn("Team b &lt;b@b.com&gt;", self._send()["html_body"])


@tagged("post_install", "-at_install")
class TestOwnMailbox(TransactionCase):
    def test_a_mailbox_answers_for_itself(self):
        account = self.env["omnichannel.account"].create({
            "name": "Box", "channel_id": self.env.ref("ewin_omnichannel_email.channel_email").id,
            "email_address": "box@us.com"})
        self.assertEqual(account._email_mailbox(), account)
        conv = self.env["omnichannel.conversation"].new({"name": "Ann"})
        self.assertEqual(account._email_subject(conv), "Ann")
        conv.subject = "Order 5"
        self.assertEqual(account._email_subject(conv), "Order 5")
        conv.name = conv.subject = False
        self.assertEqual(account._email_subject(conv), "(no subject)")
