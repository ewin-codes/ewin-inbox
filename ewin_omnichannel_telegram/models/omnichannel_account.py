from odoo import _, api, fields, models


class OmnichannelAccount(models.Model):
    _inherit = "omnichannel.account"

    tg_bot_token = fields.Char(
        string="Bot Token", groups="ewin_omnichannel_core.group_omni_admin",
        copy=False)
    tg_bot_token_masked = fields.Char(
        string="Telegram Token", compute="_compute_tg_bot_token_masked")
    tg_bot_username = fields.Char(string="Bot Username")
    tg_bot_external_id = fields.Char(string="Telegram Bot ID")
    tg_webhook_secret = fields.Char(
        string="Webhook Secret", groups="ewin_omnichannel_core.group_omni_admin",
        copy=False)
    tg_webhook_status = fields.Char(
        string="Telegram Webhook Status", readonly=True)
    tg_polling = fields.Boolean(
        string="Telegram Fetches Messages", readonly=True, copy=False,
        help="Odoo is not reachable from the internet, so it asks Telegram for new messages every minute. "
             "Registering a webhook ends this.")
    tg_update_offset = fields.Integer(
        string="Telegram Next Update", readonly=True, copy=False)
    tg_api_base_url = fields.Char(
        string="Telegram API Base URL", default="https://api.telegram.org")
    tg_download_files = fields.Boolean(
        string="Telegram Download Files", default=True)
    tg_max_file_size = fields.Integer(
        string="Telegram Max File Size (MB)", default=20)
    tg_create_contacts = fields.Boolean(
        string="Telegram Auto-create Contacts", default=True)

    @api.depends("tg_bot_token")
    def _compute_tg_bot_token_masked(self):
        for acc in self:
            # sudo(): the credential is admin-only, and this compute backs
            # the field the operator group sees in its place on the same
            # form. Without it, opening the account form as an operator
            # raises AccessError from the very field that exists so they
            # never see the credential. Deriving a fixed-length mask is not
            # the access the connector's _client() guards.
            acc.tg_bot_token_masked = (
                "***************" if acc.sudo().tg_bot_token else "")

    def _tg_sync_config(self):
        """Mirror create_contacts flag into the universal connector_config."""
        for acc in self:
            if acc.channel_code != "telegram":
                continue
            cfg = dict(acc.connector_config or {})
            cfg["create_contacts"] = acc.tg_create_contacts
            acc.connector_config = cfg

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._tg_sync_config()
        return records

    def write(self, vals):
        if "tg_bot_token" in vals:
            # another bot numbers its updates its own way
            changed = self.filtered(lambda acc: acc.sudo().tg_bot_token != vals["tg_bot_token"])
            if changed and changed != self:
                (self - changed).write(vals)
                return changed.write(vals)
            if changed:
                vals = dict(vals, tg_update_offset=0)
        res = super().write(vals)
        if "tg_create_contacts" in vals:
            self._tg_sync_config()
        return res

    def _get_public_address(self):
        self.ensure_one()
        if self.channel_code != "telegram":
            return super()._get_public_address()
        # Typed by hand on the form, so it may already carry the "@".
        username = (self.sudo().tg_bot_username or "").lstrip("@")
        return f"@{username}" if username else ""

    def action_tg_check_connection(self):
        return self._run_connector_action("connect")

    def action_tg_register_webhook(self):
        return self._run_connector_action("register_webhook")

    def action_tg_remove_webhook(self):
        return self._run_connector_action("remove_webhook")

    def action_tg_webhook_info(self):
        return self._run_connector_action("tg_webhook_info")

    def action_tg_send_test(self):
        """Ask who gets the test: a bot writes only to those who wrote to it first."""
        self.ensure_one()
        self.check_access("write")
        wizard = self.env["omnichannel.telegram.test.wizard"].create({"account_id": self.id})
        return {
            "type": "ir.actions.act_window", "name": _("Send a Test Message"), "res_model": wizard._name,
            "res_id": wizard.id, "view_mode": "form", "views": [(False, "form")], "target": "new",
        }
