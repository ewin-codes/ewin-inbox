from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.modules.module import get_module_path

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
        [("full", "Step by step"), ("short", "Short window"), ("contact", "On request"), ("addon", "Add-on")],
        required=True, default="short")
    need = fields.Char(string="What you need", translate=True)
    apps_url = fields.Char(string="Odoo Apps page")
    sequence = fields.Integer(default=10)
    module_state = fields.Selection(
        [("installed", "Installed"), ("installable", "Not installed"), ("missing", "Not on this server"),
         ("none", "No module")], compute="_compute_module_state")
    connected_count = fields.Integer(compute="_compute_connection_counts")
    connected_label = fields.Char(compute="_compute_connection_counts")
    error_count = fields.Integer(compute="_compute_connection_counts")
    connection_count = fields.Integer(compute="_compute_connection_counts")
    image_url = fields.Char(compute="_compute_image_url")
    contact_url = fields.Char(compute="_compute_contact_url")

    _code_uniq = models.Constraint(
        "unique(code)",
        "The channel code must be unique.",
    )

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

    def _omni_find_module_folders(self):
        """A module folder copied onto the server is known to Odoo only after Update Apps List: when a card's module
        is missing but its folder is there, refresh the list so the card can be installed at once."""
        if any(card.module_state == "missing" and get_module_path(card.module_name, display_warning=False)
               for card in self if card.module_name):
            self.env["ir.module.module"].sudo().update_list()
            self.invalidate_recordset(["module_state"])

    def action_install_module(self):
        """Install the card's module (an add-on's folder already on the server) and reload the same page: Odoo's own
        reload would open the new app's menu, away from the conversation the administrator came from."""
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(_("Only an Odoo administrator can install modules."))
        module = self.env["ir.module.module"].sudo().search([("name", "=", self.module_name)], limit=1)
        module.button_immediate_install()
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_open_apps(self):
        self.ensure_one()
        return {"type": "ir.actions.act_url", "url": self.apps_url, "target": "new"}

    def _connection_domain(self):
        """The connections to open from a card: connected ones and those that broke. What the wizard has not finished
        is not among them, Connect goes on with it."""
        return [("company_id", "=", self.env.company.id), ("channel_code", "in", self.mapped("code")),
                "|", ("state", "=", "connected"), "&", ("state", "=", "error"), ("setup_pending", "=", False)]

    @api.depends_context("lang", "company")
    def _compute_connection_counts(self):
        groups = self.env["omnichannel.account"].sudo()._read_group(
            self._connection_domain(), ["channel_code", "state"], ["__count"])
        count_of = {(code, state): count for code, state, count in groups}
        for card in self:
            card.connected_count = count_of.get((card.code, "connected"), 0)
            card.connected_label = "" if not card.connected_count else (
                _("1 connection") if card.connected_count == 1 else _("%s connections", card.connected_count))
            card.error_count = count_of.get((card.code, "error"), 0)
            card.connection_count = card.connected_count + card.error_count

    def action_open_connections(self):
        """The connection of this channel to look at or change, or their list when there are several."""
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("ewin_omnichannel_core.action_account")
        accounts = self.env["omnichannel.account"].search(self._connection_domain())
        if len(accounts) == 1:
            action.update(res_id=accounts.id, views=[(False, "form")], view_mode="form")
        else:
            action["domain"] = [("id", "in", accounts.ids)]
        return action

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
            if card.code == "other":
                card.image_url = "/ewin_omnichannel_core/static/src/img/channel_other.svg"
            elif card.code == "crm":
                card.image_url = "/ewin_omnichannel_core/static/src/img/addon_crm.svg"

    @api.depends("code", "setup_kind")
    @api.depends_context("lang")
    def _compute_contact_url(self):
        for card in self:
            card.contact_url = card.setup_kind == "contact" and self.env["omnichannel.extras"]._contact_url(card.code)
