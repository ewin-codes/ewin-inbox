from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..services.telegram_api_client import TelegramApiError


class TelegramTestWizard(models.TransientModel):
    """A test message to one chat of the bot. The person is chosen by hand: the last one to write may be a customer."""

    _name = "omnichannel.telegram.test.wizard"
    _description = "Send a Telegram Test Message"

    account_id = fields.Many2one("omnichannel.account", required=True, ondelete="cascade")
    available_ids = fields.Many2many("omnichannel.identity", compute="_compute_available_ids")
    identity_id = fields.Many2one(
        "omnichannel.identity", string="Send to", domain="[('id', 'in', available_ids)]", ondelete="cascade")
    body = fields.Char(string="Text", default=lambda self: _("Test message from Odoo: the bot works."))
    bot_url = fields.Char(string="Your bot", compute="_compute_bot_url")

    @api.depends("account_id")
    def _compute_available_ids(self):
        for wizard in self:
            wizard.available_ids = self.env["omnichannel.identity"].search([("account_id", "=", wizard.account_id.id)])

    @api.depends("account_id")
    def _compute_bot_url(self):
        for wizard in self:
            username = wizard.account_id._get_public_address().lstrip("@")
            wizard.bot_url = f"https://t.me/{username}" if username else False

    def action_send(self):
        self.ensure_one()
        self.account_id.check_access("write")
        if not self.identity_id or self.identity_id.account_id != self.account_id:
            raise UserError(_("Choose who gets the test message."))
        if not (self.body or "").strip():
            raise UserError(_("Write the text of the test message."))
        connector = self.account_id._get_connector()
        try:
            connector._client(self.account_id).send_message(self.identity_id.external_id, self.body)
        except TelegramApiError as err:
            return connector._notify_ui(connector._friendly(err), kind="danger")
        answer = connector._notify_ui(_("The test message is sent: %s", self.identity_id.display_name))
        answer["params"]["next"] = {"type": "ir.actions.act_window_close"}
        return answer
