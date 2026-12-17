import secrets

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.translate import code_translations

from ..tools.fields import host, languages


class OmnichannelAccount(models.Model):
    _inherit = "omnichannel.account"

    form_website = fields.Char(string="Website Address")
    form_mailbox_id = fields.Many2one(
        "omnichannel.account", string="Replies Go From", ondelete="set null", check_company=True,
        domain="[('channel_code', '=', 'email'), ('company_id', '=', company_id)]",
        help="The mailbox your replies are sent from. The customer's answer comes back to the same conversation.")
    form_key = fields.Char(
        string="Form Key", groups="ewin_omnichannel_core.group_omni_admin", copy=False,
        help="The website sends it with every request. Keep it on the server of the website: whoever has the key "
             "can send requests here. A website builder that cannot send it gets one address: add ?key= and the key "
             "to the address.")
    form_hourly_limit = fields.Integer(
        string="Requests an Hour", default=60,
        help="Requests above this number are refused until the hour is over. 0 switches the limit off.")
    form_reply_subject = fields.Char(
        string="Subject of the Reply", help="Empty: \"Your request on\" and the website, in the language of the request.")
    form_email_field = fields.Char(string="Email Field")
    form_name_field = fields.Char(string="Name Field")
    form_phone_field = fields.Char(string="Phone Field")
    form_message_field = fields.Char(string="Message Field")
    form_webhook_url = fields.Char(
        string="Address", compute="_compute_form_webhook_url",
        help="Where the website sends its requests.")
    form_last_request = fields.Json(groups="ewin_omnichannel_core.group_omni_admin", copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        accounts = super().create(vals_list)
        for account in accounts.filtered(lambda acc: acc.channel_code == "webform"):
            account.sudo().form_key = secrets.token_urlsafe(32)
            # most requests of a form come from bots: the contact is made when somebody answers
            account.connector_config = {**(account.connector_config or {}), "create_contacts": False}
        return accounts

    @api.constrains("form_mailbox_id", "company_id")
    def _check_form_mailbox(self):
        for account in self:
            mailbox = account.form_mailbox_id
            if mailbox and (mailbox.channel_code != "email" or mailbox.company_id != account.company_id):
                raise ValidationError(_("Replies can only go from a mailbox of the same company."))

    @api.depends("webhook_uuid", "channel_code")
    def _compute_form_webhook_url(self):
        base = self.env["ir.config_parameter"].sudo().get_param("web.base.url") or ""
        for account in self:
            account.form_webhook_url = (
                f"{base}/omnichannel/webhook/form/{account.webhook_uuid}"
                if account.channel_code == "webform" and account.webhook_uuid else "")

    def action_form_check_connection(self):
        return self._run_connector_action("connect")

    def action_form_new_key(self):
        """A new key; the old one stops working at once."""
        self.ensure_one()
        self.check_access("write")
        self.sudo().form_key = secrets.token_urlsafe(32)

    def _get_public_address(self):
        self.ensure_one()
        if self.channel_code != "webform":
            return super()._get_public_address()
        return host(self.sudo().form_website)

    # ---- the letters that answer a request ----

    def _omni_reply_channel(self):
        self.ensure_one()
        if self.channel_code != "webform":
            return super()._omni_reply_channel()
        return self.env.ref("ewin_omnichannel_email.channel_email")

    def _email_mailbox(self):
        self.ensure_one()
        if self.channel_code != "webform":
            return super()._email_mailbox()
        return self.sudo().form_mailbox_id

    def _email_subject(self, conversation):
        self.ensure_one()
        if self.channel_code != "webform":
            return super()._email_subject(conversation)
        return self.form_reply_subject or self._form_subject(conversation.identity_id.language_code)

    def _form_subject(self, language):
        """"Your request on example.com" in the language of the request, whether Odoo has that language switched on
        or not; in the language of the company when there is no translation."""
        source = "Your request on %s"
        site = host(self.form_website) or self.name
        known = self.env["res.lang"].sudo().with_context(active_test=False).search([]).mapped("code")
        for lang in languages(language, known):
            if lang.startswith("en_"):
                return source % site
            translation = code_translations.get_python_translations("ewin_omnichannel_webform", lang).get(source)
            if translation:
                return translation % site
        return self.with_context(lang=self.company_id.partner_id.lang).env._("Your request on %s", site)
