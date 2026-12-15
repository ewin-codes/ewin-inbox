import re

from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning

_VAR_RE = re.compile(r"\{\{(\d+)\}\}")


class WhatsAppTemplate(models.Model):
    _name = "omnichannel.whatsapp.template"
    _description = "WhatsApp Message Template"
    _order = "name, language"

    account_id = fields.Many2one(
        "omnichannel.account", string="Connection", required=True, ondelete="cascade", index=True)
    name = fields.Char(required=True)
    language = fields.Char(required=True)
    category = fields.Char()
    status = fields.Char()
    body_preview = fields.Text(string="Text")
    components = fields.Json(default=list)
    variables_count = fields.Integer(default=0)
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("wa_template_uniq", "unique(account_id, name, language)",
         "A template with this name and language already exists."),
    ]

    def action_load_from_meta(self):
        """The button of the list: the approved templates of every connected number, whatever is selected."""
        accounts = self.env["omnichannel.account"].search([
            ("channel_code", "=", "whatsapp"), ("state", "in", ("connected", "error"))])
        if not accounts:
            raise RedirectWarning(
                _("Connect WhatsApp first: the templates belong to your WhatsApp Business number."),
                self.env.ref("ewin_omnichannel_core.action_setup_channels").id, _("Open channels"))
        accounts.check_access("write")
        total = 0
        for account in accounts:
            connector = account._get_connector()
            count, refused = connector._load_templates(account)
            if refused:
                return connector._notify_ui(f"{account.name}: {refused}", kind="danger")
            total += count
        if not total:
            return connector._notify_ui(_("Meta has no approved templates for this number yet."), kind="warning")
        return connector._notify_ui(_("Templates loaded from Meta: %s", total))

    @api.model
    def _body_text(self, components):
        for comp in components or []:
            if (comp.get("type") or "").upper() == "BODY":
                return comp.get("text") or ""
        return ""

    @api.model
    def _count_variables(self, components):
        text = self._body_text(components)
        nums = {int(n) for n in _VAR_RE.findall(text)}
        return max(nums) if nums else 0

    def _build_components(self, variables):
        """Build the Graph 'components' payload from ordered variable values."""
        self.ensure_one()
        variables = variables or []
        params = [{"type": "text", "text": str(v)} for v in variables]
        if not params:
            return []
        return [{"type": "body", "parameters": params}]
