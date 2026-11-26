from odoo.tests import tagged

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestConnectorContract(OmnichannelCase):
    def test_abstract_methods_raise(self):
        connector = self.env["omnichannel.connector"]
        with self.assertRaises(NotImplementedError):
            connector.send_message(None, None)

    def test_send_typing_default_noop(self):
        """Typing is optional: a channel that cannot show it inherits a no-op."""
        account = self.env["omnichannel.account"].create(
            {"name": "T", "channel_id": self.channel.id})
        identity = self.env["omnichannel.identity"].create(
            {"account_id": account.id, "external_id": "1"})
        conv = self.env["omnichannel.conversation"].create(
            {"name": "c", "account_id": account.id, "identity_id": identity.id})
        logs = self.env["omnichannel.error.log"].search_count([])
        self.assertIsNone(self.env["omnichannel.connector"].send_typing(account, conv))
        self.assertIsNone(self.env["omnichannel.connector"].send_typing(account, conv, typing=False))
        self.assertEqual(self.env["omnichannel.error.log"].search_count([]), logs)
