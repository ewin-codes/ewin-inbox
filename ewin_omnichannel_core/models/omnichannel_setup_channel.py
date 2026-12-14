from odoo import api, fields, models

from .omnichannel_conversation import CHANNEL_AVATAR_CODES, CHANNEL_AVATAR_URL

# A personal account card shows the logo of the messenger it belongs to
LOGO_OF = {"telegram_personal": "telegram", "whatsapp_personal": "whatsapp"}


class OmnichannelSetupChannel(models.Model):
    """A channel one can connect, whether its module is installed or not: the setup wizard and the Channels
    page list these. A connector's own channel type (omnichannel.channel) exists only once it is installed."""

    _name = "omnichannel.setup.channel"
    _description = "Channel to Connect"
    _order = "sequence, id"

    code = fields.Char(required=True)
    name = fields.Char(required=True, translate=True)
    module_name = fields.Char(help="Technical name of the connector module.")
    setup_kind = fields.Selection(
        [("full", "Step by step"), ("short", "Short window"), ("contact", "On request")],
        required=True, default="short")
    need = fields.Char(string="What you need", translate=True)
    apps_url = fields.Char(string="Odoo Apps page")
    sequence = fields.Integer(default=10)
    module_state = fields.Selection(
        [("installed", "Installed"), ("installable", "Not installed"), ("missing", "Not on this server"),
         ("none", "No module")], compute="_compute_module_state")
    connected_count = fields.Integer(compute="_compute_connected_count")
    image_url = fields.Char(compute="_compute_image_url")

    _sql_constraints = [("code_uniq", "unique(code)", "The channel code must be unique.")]

    @api.depends("module_name", "setup_kind")
    def _compute_module_state(self):
        names = [name for name in self.mapped("module_name") if name]
        modules = self.env["ir.module.module"].sudo().search([("name", "in", names)])
        state_of = {module.name: module.state for module in modules}
        for card in self:
            if card.setup_kind == "contact" or not card.module_name:
                card.module_state = "none"
                continue
            state = state_of.get(card.module_name)
            if state == "installed" or state == "to upgrade":
                card.module_state = "installed"
            elif state in ("uninstalled", "to install", "to remove"):
                card.module_state = "installable"
            else:
                card.module_state = "missing"

    def _compute_connected_count(self):
        groups = self.env["omnichannel.account"].sudo()._read_group(
            [("state", "=", "connected"), ("company_id", "=", self.env.company.id),
             ("channel_code", "in", self.mapped("code"))],
            ["channel_code"], ["__count"])
        count_of = dict(groups)
        for card in self:
            card.connected_count = count_of.get(card.code, 0)

    def action_connect(self):
        """The setup wizard, straight on this channel (or on installing its module first)."""
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("ewin_omnichannel_core.action_setup_wizard")
        action["context"] = {"footer": False, "dialog_size": "large", "setup_codes": [self.code]}
        return action

    @api.depends("code")
    def _compute_image_url(self):
        for card in self:
            code = LOGO_OF.get(card.code, card.code)
            card.image_url = CHANNEL_AVATAR_URL % code if code in CHANNEL_AVATAR_CODES else False
