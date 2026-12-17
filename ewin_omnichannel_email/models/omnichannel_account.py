from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class OmnichannelAccount(models.Model):
    _inherit = "omnichannel.account"

    email_address = fields.Char(string="Email Address", copy=False)
    email_from_name = fields.Char(
        string="Sender Name",
        help="Who the customer sees as the sender of your letters, for example "
             "\"BenidormHomes Support\". Empty: the name of the company.")
    email_password = fields.Char(
        string="Password", groups="ewin_omnichannel_core.group_omni_admin",
        copy=False)
    email_password_masked = fields.Char(
        string="Password (masked)", compute="_compute_email_password_masked")
    email_imap_host = fields.Char(string="IMAP Host")
    email_imap_port = fields.Integer(string="IMAP Port", default=993)
    email_imap_ssl = fields.Boolean(string="IMAP SSL", default=True)
    email_smtp_host = fields.Char(string="SMTP Host")
    email_smtp_port = fields.Integer(string="SMTP Port", default=587)
    email_smtp_security = fields.Selection(
        [("none", "None"), ("starttls", "STARTTLS"), ("ssl", "SSL/TLS")],
        string="SMTP Security", default="starttls")
    email_folder = fields.Char(string="Mailbox Folder", default="INBOX")
    email_download_files = fields.Boolean(
        string="Email Download Files", default=True)
    email_max_file_size = fields.Integer(
        string="Email Max File Size (MB)", default=25)
    email_create_contacts = fields.Boolean(
        string="Email Auto-create Contacts", default=True)
    email_quote_history = fields.Boolean(
        string="Quote the Conversation", default=True,
        help="Put the conversation so far under every reply, quoted the way "
             "mail clients do, so the customer sees what is being answered. "
             "The thread in Odoo still shows each message once.")
    email_signature_operator = fields.Boolean(
        string="Operator's Signature",
        help="Start each reply with the writer's own signature — the one in "
             "their user preferences — below the line they type on.")
    email_signature = fields.Html(
        string="Signature",
        help="Put under every reply written to this mailbox's customers, "
             "after the operator's own signature when that is on — the place "
             "for the company's name, address and links. It is inserted into "
             "the reply as plain text, where the operator can still change "
             "it.")

    @api.depends("email_password")
    def _compute_email_password_masked(self):
        for acc in self:
            # sudo(): the credential is admin-only, and this compute backs
            # the field the operator group sees in its place on the same
            # form. Without it, opening the account form as an operator
            # raises AccessError from the very field that exists so they
            # never see the credential. Deriving a fixed-length mask is not
            # the access the connector's _client() guards.
            acc.email_password_masked = (
                "***************" if acc.sudo().email_password else "")

    def _email_sync_config(self):
        for acc in self:
            if acc.channel_code != "email":
                continue
            cfg = dict(acc.connector_config or {})
            cfg["create_contacts"] = acc.email_create_contacts
            acc.connector_config = cfg

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._email_sync_config()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "email_create_contacts" in vals:
            self._email_sync_config()
        return res

    @api.constrains("email_smtp_security", "channel_code")
    def _check_email_smtp_tls(self):
        for acc in self:
            if acc.channel_code == "email" and acc.email_smtp_security == "none":
                raise ValidationError(_(
                    "SMTP must use STARTTLS or SSL/TLS — plaintext auth is not "
                    "allowed."))

    @api.constrains("email_address", "channel_code")
    def _check_email_address(self):
        for acc in self:
            if acc.channel_code == "email" and not acc.email_address:
                raise ValidationError(_(
                    "Email Address is required for an email account (it is the "
                    "mailbox login and the From address)."))

    def _email_mailbox(self):
        """The email connection whose address, server, signature and quoting the letters of this one use. A channel
        without a mailbox of its own points it at one."""
        self.ensure_one()
        return self

    def _email_subject(self, conversation):
        """The subject of the letters of ``conversation``, without the "Re:"."""
        self.ensure_one()
        return conversation.subject or conversation.name or "(no subject)"

    def _email_sender(self):
        """(display name, address) the customer sees in the From line."""
        self.ensure_one()
        return (self.email_from_name or self.company_id.name, self.email_address)

    def _get_public_address(self):
        self.ensure_one()
        if self.channel_code != "email":
            return super()._get_public_address()
        return self.sudo().email_address or ""

    def action_email_check_connection(self):
        return self._run_connector_action("connect")

    def action_email_fetch_now(self):
        return self._run_connector_action("fetch_now")
