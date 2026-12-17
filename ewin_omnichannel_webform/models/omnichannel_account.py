import secrets

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..tools.fields import host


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
             "can send requests here.")
    form_hourly_limit = fields.Integer(
        string="Requests an Hour", default=60,
        help="Requests above this number are refused until the hour is over. 0 switches the limit off.")
    form_reply_subject = fields.Char(
        string="Subject of the Reply", help="Empty: \"Your request on\" and the website, in the language of the request.")
    form_email_field = fields.Char(string="Email Field")
    form_name_field = fields.Char(string="Name Field")
    form_phone_field = fields.Char(string="Phone Field")
    form_message_field = fields.Char(string="Message Field")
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
