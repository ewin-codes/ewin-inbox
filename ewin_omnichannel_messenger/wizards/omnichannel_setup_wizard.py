from odoo import _, models


class OmnichannelSetupWizard(models.TransientModel):
    """The Messenger step of the setup wizard: values from the Meta app, the webhook address and token back to it."""

    _inherit = "omnichannel.setup.wizard"

    def _omni_setup_step_messenger(self):
        account = self.account_id.sudo()
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url") or ""
        return {
            "instructions": [
                {"title": _("Open your app in Meta for Developers"), "url": "https://developers.facebook.com/apps",
                 "url_label": _("Open Meta for Developers")},
                {"title": _("Copy the values below from the app"),
                 "text": _("Messenger > Settings has the page and its token; App settings > Basic has the app secret.")},
                {"title": _("Paste this address and token into your Meta app's webhook settings.")},
            ],
            "fields": [
                self._omni_setup_text_field("mg_page_id", _("Page ID")),
                self._omni_setup_text_field("mg_page_access_token", _("Page access token"), secret=True),
                self._omni_setup_text_field("mg_app_secret", _("App secret"), secret=True),
            ],
            "copy": [
                {"label": _("Webhook address"), "value": f"{base}/omnichannel/webhook/messenger/{account.webhook_uuid}"},
                {"label": _("Verify token"), "value": account.mg_verify_token or ""},
            ],
            "needs_public_url": True,
        }

    def _omni_setup_write_messenger(self, fields):
        self._omni_setup_store(fields, ["mg_page_id", "mg_page_access_token", "mg_app_secret"])

    def _omni_setup_check_messenger(self):
        missing = self._omni_setup_missing()
        if missing:
            return missing
        self._omni_setup_account().action_mg_check_connection()
        return False
