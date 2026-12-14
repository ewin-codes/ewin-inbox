from odoo import _, models


class OmnichannelSetupWizard(models.TransientModel):
    """The Viber step of the setup wizard: the token of a bot Viber has issued."""

    _inherit = "omnichannel.setup.wizard"

    def _omni_setup_step_viber(self):
        return {
            "instructions": [
                {"title": _("Apply for a Viber bot"), "url": "https://www.forbusiness.viber.com/en/chatbots/",
                 "url_label": _("Viber for Business")},
                {"title": _("Paste the token of the bot Viber issued")},
            ],
            "fields": [self._omni_setup_text_field("viber_auth_token", _("Bot token"), secret=True)],
            "notes": [{"title": _("Viber issues a bot only after an application and a contract"),
                       "text": _("We can help: info@ewin.codes")}],
            "needs_public_url": True,
        }

    def _omni_setup_write_viber(self, fields):
        self._omni_setup_store(fields, ["viber_auth_token"])

    def _omni_setup_check_viber(self):
        account = self._omni_setup_account()
        if not account.sudo().viber_auth_token:
            return _("Paste the bot token")
        account.action_viber_check_connection()
        if account.state == "connected" and self.env["omnichannel.account"]._omni_public_url():
            account.action_viber_register_webhook()
        return False
