from odoo import _, fields, models
from odoo.exceptions import UserError


class OmnichannelSetupWizard(models.TransientModel):
    """The Live Chat step of the setup wizard: a chat channel on the website and who answers in it."""

    _inherit = "omnichannel.setup.wizard"

    livechat_choice = fields.Char(help="The chat channel picked on the Live Chat step, or 'new'.")

    def _omni_livechat_website(self):
        return self.env["website"].sudo().search([("company_id", "=", self.env.company.id)], limit=1)

    def _omni_livechat_taken(self, account):
        """Chat channels another live connection already brings into the Inbox."""
        return self.env["omnichannel.account"].sudo().search([
            ("channel_code", "=", "livechat"), ("state", "!=", "disabled"), ("id", "!=", account.id),
        ]).livechat_channel_id

    def _omni_livechat_choice(self, account):
        if self.livechat_choice:
            return self.livechat_choice
        if account.livechat_channel_id:
            return str(account.livechat_channel_id.id)
        website_chat = self._omni_livechat_website().channel_id
        if website_chat and website_chat not in self._omni_livechat_taken(account):
            return str(website_chat.id)
        return "new"

    def _omni_setup_step_livechat(self):
        account = self.account_id.sudo()
        choice = self._omni_livechat_choice(account)
        user = account.livechat_bridge_user_id or self.env.user
        users = self.env["res.users"].search([("share", "=", False), ("company_ids", "in", self.env.company.id)])
        taken = self._omni_livechat_taken(account)
        channels = self.env["im_livechat.channel"].sudo().search([("id", "not in", taken.ids)])
        notes = []
        website_chat = self._omni_livechat_website().channel_id
        if website_chat and choice != str(website_chat.id):
            notes.append({"title": _("Your website shows the chat %s", website_chat.name),
                          "text": _("It already comes to the Inbox.") if website_chat in taken else
                          _("The wizard leaves it there. Pick it above to answer its visitors in the Inbox.")})
        return {
            "title": _("Connect the website chat"),
            "lead": _("The chat button appears on your website pages."),
            "fields": [
                {"name": "channel", "label": _("Chat"), "type": "select", "value": choice, "refresh": True,
                 "options": [[str(channel.id), channel.name] for channel in channels]
                 + [["new", _("Create a new one")]]},
                {"name": "user", "label": _("Answers in the chat"), "type": "select", "value": str(user.id),
                 "options": [[str(option.id), option.name] for option in users | user]},
            ],
            "notes": notes,
        }

    def _omni_setup_write_livechat(self, fields):
        account = self._omni_setup_account().sudo()
        choice = fields.get("channel")
        if choice:
            self.livechat_choice = choice
            account.livechat_channel_id = False if choice == "new" else int(choice)
        if fields.get("user"):
            account.livechat_bridge_user_id = int(fields["user"])

    def _omni_setup_check_livechat(self):
        account = self._omni_setup_account().sudo()
        if self._omni_livechat_choice(account) == "new":
            account.livechat_channel_id = self.env["im_livechat.channel"].sudo().create(
                {"name": self.env.company.name})
            self.livechat_choice = str(account.livechat_channel_id.id)
        if not account.livechat_bridge_user_id:
            account.livechat_bridge_user_id = self.env.user
        channel = account.livechat_channel_id
        channel.user_ids = [(4, account.livechat_bridge_user_id.id)]
        website = self._omni_livechat_website()
        if website and not website.channel_id:
            website.channel_id = channel
        try:
            account.action_livechat_check_connection()
        except UserError as error:
            return str(error)
        if account.state != "connected":
            return account.last_error
        return _("The chat %s is connected", channel.name)

    def _omni_setup_hint(self, account):
        if account.channel_code == "livechat":
            return _("Open your website and write in the chat.")
        return super()._omni_setup_hint(account)
