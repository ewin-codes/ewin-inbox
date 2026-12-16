from odoo import _, models


class OmnichannelSetupWizard(models.TransientModel):
    """The WhatsApp step of the setup wizard: values from the Meta app, the webhook address and token back to it."""

    _inherit = "omnichannel.setup.wizard"

    def _omni_setup_step_whatsapp(self):
        account = self.account_id.sudo()
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url") or ""
        return {
            "instructions": [
                {"title": _("Open your app in Meta for Developers"), "url": "https://developers.facebook.com/apps",
                 "url_label": _("Open Meta for Developers")},
                {"title": _("Copy the values below from the app"),
                 "text": _("WhatsApp > API Setup has the token, the phone number ID and the account ID; App settings > Basic has the app secret.")},
                {"title": _("Paste this address and token into your Meta app's webhook settings.")},
            ],
            "fields": [
                self._omni_setup_text_field("wa_access_token", _("Access token"), secret=True),
                self._omni_setup_text_field("wa_phone_number_id", _("Phone number ID")),
                self._omni_setup_text_field("wa_waba_id", _("WhatsApp Business Account ID")),
                self._omni_setup_text_field("wa_app_secret", _("App secret"), secret=True),
            ],
            "copy": [
                {"label": _("Webhook address"), "value": f"{base}/omnichannel/webhook/whatsapp/{account.webhook_uuid}"},
                {"label": _("Verify token"), "value": account.wa_verify_token or ""},
            ],
            "needs_public_url": True,
        }

    def _omni_setup_write_whatsapp(self, fields):
        self._omni_setup_store(fields, ["wa_access_token", "wa_phone_number_id", "wa_waba_id", "wa_app_secret"])

    def _omni_setup_check_whatsapp(self):
        missing = self._omni_setup_missing()
        if missing:
            return missing
        self._omni_setup_account().action_wa_check_connection()
        return False
