from odoo.tests import TransactionCase

from odoo.addons.ewin_omnichannel_webform.tools.fields import flatten


class FormCase(TransactionCase):
    """A website form connected to a mailbox."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env["omnichannel.account"]
        cls.mailbox = Account.create({
            "name": "Box", "channel_id": cls.env.ref("ewin_omnichannel_email.channel_email").id,
            "email_address": "box@us.com", "email_password": "p", "email_imap_host": "imap.us.com",
            "email_smtp_host": "smtp.us.com", "state": "connected"})
        cls.account = Account.create({
            "name": "Site", "channel_id": cls.env.ref("ewin_omnichannel_webform.channel_webform").id,
            "form_website": "https://example.com", "form_mailbox_id": cls.mailbox.id, "state": "connected"})
        cls.connector = cls.env["omnichannel.connector.webform"]

    def intake(self, data, files=()):
        """What the website sent, as the controller hands it over: the new message, or none for a repeat."""
        return self.connector.parse_webhook(
            self.account, {"fields": [list(pair) for pair in flatten(data)], "files": list(files)})

    def request(self, data):
        return self.intake(data).conversation_id
