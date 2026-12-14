from odoo import _, models


class OmnichannelSetupWizard(models.TransientModel):
    """The Instagram step of the setup wizard: values from the Meta app, the webhook address and token back to it."""

    _inherit = "omnichannel.setup.wizard"

    def _omni_setup_step_instagram(self):
        account = self.account_id.sudo()
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url") or ""
        return {
            "instructions": [
                {"title": _("Open your app in Meta for Developers"), "url": "https://developers.facebook.com/apps",
                 "url_label": _("Open Meta for Developers")},
                {"title": _("Copy the values below from the app"),
                 "text": _("Instagram > API setup has the account ID and the token; App settings > Basic has the app secret.")},
                {"title": _("Paste this address and token into your Meta app's webhook settings.")},
            ],
            "fields": [
                self._omni_setup_text_field("ig_user_id", _("Instagram account ID")),
                self._omni_setup_text_field("ig_access_token", _("Access token"), secret=True),
                self._omni_setup_text_field("ig_app_secret", _("App secret"), secret=True),
            ],
            "copy": [
                {"label": _("Webhook address"), "value": f"{base}/omnichannel/webhook/instagram/{account.webhook_uuid}"},
                {"label": _("Verify token"), "value": account.ig_verify_token or ""},
            ],
            "needs_public_url": True,
        }

    def _omni_setup_write_instagram(self, fields):
        self._omni_setup_store(fields, ["ig_user_id", "ig_access_token", "ig_app_secret"])

    def _omni_setup_check_instagram(self):
        missing = self._omni_setup_missing()
        if missing:
            return missing
        self._omni_setup_account().action_ig_check_connection()
        return False
