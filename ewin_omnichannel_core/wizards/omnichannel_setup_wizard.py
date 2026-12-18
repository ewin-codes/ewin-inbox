from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class OmnichannelSetupWizard(models.TransientModel):
    """The setup wizard: pick channels, install their modules, connect each, see how to try them.

    The record keeps the state and does the work; the setup window (a client action) reads the state with
    wizard_state(), writes what was typed with wizard_write() and calls the actions. A connector adds its own
    channel step by defining, for its channel code:

    - ``_omni_setup_step_<code>() -> dict``: how the step looks (see ``_omni_setup_step_default``);
    - ``_omni_setup_write_<code>(fields: dict)``: puts what was typed into the draft connection;
    - ``_omni_setup_check_<code>() -> str | False``: checks the connection; a message to show, or False.

    A secret typed in the window goes straight into the connection and never comes back to the browser.
    """

    _name = "omnichannel.setup.wizard"
    _description = "Channel Setup Wizard"

    step = fields.Selection(
        [("channels", "Channels"), ("install", "Install"), ("channel", "Channel"), ("done", "Done")],
        default="channels", required=True)
    line_ids = fields.One2many("omnichannel.setup.wizard.line", "wizard_id")
    current_line_id = fields.Many2one("omnichannel.setup.wizard.line")
    current_code = fields.Char(related="current_line_id.code")
    account_id = fields.Many2one(related="current_line_id.account_id")
    check_ok = fields.Boolean()
    check_message = fields.Char()

    # ---- start

    @api.model
    def action_start(self, codes=None):
        """A new wizard with a line for every channel of the catalog; ``codes`` picks them and moves on."""
        cards = self.env["omnichannel.setup.channel"].search([])
        if self._omni_setup_is_system():
            cards._omni_find_module_folders()
        wizard = self.create({"line_ids": [fields.Command.create({"setup_channel_id": card.id}) for card in cards]})
        if codes:
            wizard._omni_setup_select(codes)
            if wizard.line_ids.filtered("selected"):
                wizard._omni_setup_leave_channels()
        return wizard.id

    # ---- state for the window

    def write(self, vals):
        if vals.get("current_line_id"):
            line = self.env["omnichannel.setup.wizard.line"].browse(vals["current_line_id"])
            if any(line.wizard_id != wizard for wizard in self):
                raise AccessError(_("The setup wizard works only with its own channels."))
        return super().write(vals)

    def wizard_state(self):
        self.ensure_one()
        is_system = self._omni_setup_is_system()
        steps = [_("Channels")]
        if self._omni_setup_to_install():
            steps.append(_("Install"))
        channel_lines = self._omni_setup_channel_lines()
        steps += channel_lines.mapped("name") + [_("Done")]
        public_url = self.env["omnichannel.account"]._omni_public_url()
        if self.step == "channels":
            current = 0
        elif self.step == "install":
            current = 1
        elif self.step == "channel":
            current = len(steps) - 1 - len(channel_lines) + list(channel_lines).index(self.current_line_id)
        else:
            current = len(steps)
        return {
            "step": self.step,
            "steps": steps,
            "current": current,
            "cards": [{
                "code": line.code, "name": line.name, "need": line.need or "", "image_url": line.image_url or "",
                "kind": line.setup_kind, "module_state": line.module_state, "connected_label": line.setup_channel_id.connected_label,
                "selected": line.selected, "apps_url": line.apps_url or "",
                "contact_url": line.setup_channel_id.contact_url or "",
                "selectable": line._omni_setup_selectable(is_system),
            } for line in self.line_ids],
            "can_install": is_system,
            "install": [{"module": line.module_name, "name": line.name, "apps": line._omni_setup_extra_apps()}
                        for line in self._omni_setup_to_install()],
            "public_url": public_url,
            "check_ok": self.check_ok,
            "check_message": self.check_message or "",
            "channel": self.step == "channel" and self._omni_setup_step(),
            "done": [{
                "name": line.account_id.name, "image_url": line.image_url or "",
                "hint": self._omni_setup_hint(line.account_id),
            } for line in channel_lines if line.account_id.state == "connected"],
            "done_addons": [{"name": line.name, "image_url": line.image_url or ""}
                            for line in self._omni_setup_addon_lines() if line.module_state == "installed"],
            "done_offline": self.step == "done" and not public_url and any(
                line.needs_public_url for line in channel_lines if line.account_id.state == "connected"),
        }

    def _omni_setup_step(self):
        """The current channel's step: the connector's description over the defaults, plus a warning when the
        channel needs webhooks and Odoo cannot be reached from the internet."""
        step = self._omni_setup_step_default()
        own = getattr(self, f"_omni_setup_step_{self.current_code}", None)
        if own:
            step.update(own())
        if step.get("needs_public_url") and not self.env["omnichannel.account"]._omni_public_url():
            step["notes"] = [{
                "title": _("Odoo is not reachable from the internet"),
                "text": _("You can set up the connection now, but messages arrive only once Odoo opens at a public "
                          "https address."),
                "help": "public_url",
            }] + list(step.get("notes") or [])
        return step

    def _omni_setup_step_default(self):
        line = self.current_line_id
        return {
            "code": line.code,
            "title": _("Connect %s", line.name),
            "lead": _("Answer customers right in Odoo."),
            "image_url": line.image_url or "",
            "instructions": [],  # {"title", "text", "url", "url_label", "details"}
            "more": False,  # {"title", "text"}: a line under the instructions that opens on a click
            # {"name", "label", "type", "value", "saved", "placeholder", "hint", "required", "refresh", "options", "size"};
            # size "wide" and "small" put two fields side by side (a server and its port)
            "fields": [],
            # {"label", "value", "secret", "folded"}: secret is shown as dots until asked, folded puts a long value
            # (a code sample) under a line that opens on a click
            "copy": [],
            # {"title", "text", "help", "info"}; help "public_url" adds how to open Odoo to the internet, info makes
            # the note news instead of a warning
            "notes": [],
            "check_label": False,
            "needs_public_url": False,
        }

    def _omni_setup_hint(self, account):
        """How to try a connection on the Done step; connectors say it better for their channel."""
        address = account._get_public_address() or account.name
        return _("Write to %s: the message appears in the Inbox.", address)

    def _omni_setup_text_field(self, name, label, secret=False, **extra):
        """A required step field bound to the draft connection's field ``name``. A secret never travels back to
        the window: the step only says that it is saved."""
        value = self.account_id.sudo()[name] or ""
        field = {"name": name, "label": label, "type": "secret" if secret else "text", "required": True,
                 "value": "" if secret else value}
        if secret:
            field.update(saved=bool(value), hint=_("It is kept only in your Odoo."))
        return {**field, **extra}

    def _omni_setup_store(self, fields, names):
        """Write the typed values of ``names`` into the draft connection; an empty one keeps what is saved."""
        vals = {name: fields[name].strip() for name in names if (fields.get(name) or "").strip()}
        if vals:
            self._omni_setup_account().sudo().write(vals)

    def _omni_setup_missing(self):
        """A message naming the first required field of the current step that is still empty, else False."""
        for field in self._omni_setup_step()["fields"]:
            if field.get("required") and not (field.get("value") or field.get("saved")):
                return _("Fill in: %s", field["label"])
        return False

    # ---- what the window writes

    def wizard_write(self, vals):
        self.ensure_one()
        if self.step == "channels" and "selected" in vals:
            self._omni_setup_select(vals["selected"] or [])
        elif self.step == "channel" and isinstance(vals.get("fields"), dict):
            write = getattr(self, f"_omni_setup_write_{self.current_code}", None)
            if write:
                write(vals["fields"])
        return self.wizard_state()

    # ---- moving between steps

    def action_next(self):
        self.ensure_one()
        if self.step == "channels":
            self._omni_setup_leave_channels()
        return self.wizard_state()

    def action_back(self):
        self.ensure_one()
        lines = list(self._omni_setup_channel_lines())
        if self.step == "done" and lines:
            self._omni_setup_go_to(lines[-1])
        elif self.step == "channel" and self.current_line_id in lines and lines.index(self.current_line_id) > 0:
            self._omni_setup_go_to(lines[lines.index(self.current_line_id) - 1])
        else:
            self.write({"step": "channels", "current_line_id": False, "check_ok": False, "check_message": False})
        return self.wizard_state()

    def action_install(self):
        """Install the modules of the picked channels; the window reloads the page and opens the wizard again."""
        self.ensure_one()
        if not self._omni_setup_is_system():
            raise AccessError(_("Only an Odoo administrator can install modules."))
        lines = self._omni_setup_to_install()
        modules = self.env["ir.module.module"].sudo().search([("name", "in", lines.mapped("module_name"))])
        codes = self.line_ids.filtered("selected").mapped("code")
        if modules:
            modules.button_immediate_install()
        return {"reload": True, "codes": codes}

    def action_check(self):
        """Check the current channel's connection; once it is connected, go on to the next channel."""
        self.ensure_one()
        if self.step != "channel":
            return self.wizard_state()
        message = getattr(self, f"_omni_setup_check_{self.current_code}")()
        account = self.account_id
        ok = account.state == "connected"
        if ok:
            account.setup_pending = False
            self.current_line_id.needs_public_url = bool(self._omni_setup_step().get("needs_public_url"))
            lines = list(self._omni_setup_channel_lines())
            index = lines.index(self.current_line_id)
            if index + 1 < len(lines):
                self._omni_setup_go_to(lines[index + 1])
            else:
                self.write({"step": "done", "current_line_id": False, "check_ok": True, "check_message": False})
        else:
            self.write({"check_ok": False,
                        "check_message": message or account.last_error or _("The check did not pass.")})
        return self.wizard_state()

    # ---- helpers

    def _omni_setup_is_system(self):
        return self.env.user.has_group("base.group_system")

    def _omni_setup_select(self, codes):
        is_system = self._omni_setup_is_system()
        for line in self.line_ids:
            line.selected = line.code in codes and line._omni_setup_selectable(is_system)

    def _omni_setup_channel_lines(self):
        return self.line_ids.filtered(lambda line: line.selected and line.setup_kind in ("full", "short"))

    def _omni_setup_addon_lines(self):
        return self.line_ids.filtered(lambda line: line.selected and line.setup_kind == "addon")

    def _omni_setup_to_install(self):
        return self.line_ids.filtered(lambda line: line.selected and line.module_state == "installable")

    def _omni_setup_leave_channels(self):
        lines = self._omni_setup_channel_lines()
        if not lines and not self._omni_setup_addon_lines():
            raise UserError(_("Pick at least one channel"))
        if self._omni_setup_to_install():
            self.write({"step": "install", "current_line_id": False})
        elif lines:
            self._omni_setup_go_to(lines[0])
        else:
            # an add-on alone, already installed: nothing to connect
            self.write({"step": "done", "current_line_id": False})

    def _omni_setup_go_to(self, line):
        self.write({"step": "channel", "current_line_id": line.id, "check_ok": False, "check_message": False})
        self._omni_setup_account(create=self._omni_setup_draft_on_enter())

    def _omni_setup_draft_on_enter(self):
        """Whether the current channel's draft connection is made as soon as its step opens (a webhook address and
        token to copy need it). A connector whose connection cannot exist empty says False and makes it in its
        write with ``_omni_setup_account(vals)``; a draft left before is still taken up on entering."""
        return True

    def _omni_setup_account(self, vals=None, create=True):
        """The draft connection of the current channel in this company: the one this wizard made, else the last
        draft of the channel or the last one a wizard made and could not connect (a wizard left before), else a new
        one, made with ``vals`` on top (or none without ``create``). A broken connection made elsewhere is not
        taken over."""
        line = self.current_line_id
        if line.account_id:
            return line.account_id
        Account = self.env["omnichannel.account"]
        account = Account.search([("channel_code", "=", line.code), ("company_id", "=", self.env.company.id),
                                  "|", ("state", "=", "draft"),
                                  "&", ("setup_pending", "=", True), ("state", "!=", "connected")],
                                 order="id desc", limit=1)
        if not account and not create:
            return account
        if not account:
            channel = self.env["omnichannel.channel"].search([("code", "=", line.code)], limit=1)
            if not channel:
                raise UserError(_("The module of %s is not installed.", line.name))
            account = Account.create({"name": line.name, "channel_id": channel.id, "setup_pending": True,
                                      "company_id": self.env.company.id, **(vals or {})})
        line.account_id = account
        return account


class OmnichannelSetupWizardLine(models.TransientModel):
    _name = "omnichannel.setup.wizard.line"
    _description = "Channel Setup Wizard Line"
    _order = "sequence, id"

    wizard_id = fields.Many2one("omnichannel.setup.wizard", required=True, ondelete="cascade")
    setup_channel_id = fields.Many2one("omnichannel.setup.channel", required=True, ondelete="cascade")
    selected = fields.Boolean()
    account_id = fields.Many2one("omnichannel.account", ondelete="set null")
    needs_public_url = fields.Boolean(help="The channel's connection takes webhooks: set when its check passes.")
    code = fields.Char(related="setup_channel_id.code")
    name = fields.Char(related="setup_channel_id.name")
    need = fields.Char(related="setup_channel_id.need")
    sequence = fields.Integer(related="setup_channel_id.sequence", store=True)
    module_name = fields.Char(related="setup_channel_id.module_name")
    module_state = fields.Selection(related="setup_channel_id.module_state")
    setup_kind = fields.Selection(related="setup_channel_id.setup_kind")
    image_url = fields.Char(related="setup_channel_id.image_url")
    apps_url = fields.Char(related="setup_channel_id.apps_url")

    # The window never writes these models directly, but RPC reaches write and create: a line must not be pointed at
    # a connection the wizard then fills under sudo (another company's, say).
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._omni_setup_check_account(vals.get("account_id"))
        return super().create(vals_list)

    def write(self, vals):
        self._omni_setup_check_account(vals.get("account_id"))
        return super().write(vals)

    @api.model
    def _omni_setup_check_account(self, account_id):
        if not account_id:
            return
        account = self.env["omnichannel.account"].browse(account_id)
        if account.company_id != self.env.company:
            raise AccessError(_("The setup wizard works only with the connections of the current company."))
        account.check_access("write")

    def _omni_setup_extra_apps(self):
        """The Odoo apps that installing this channel's module brings along (Website for Live Chat, say)."""
        self.ensure_one()
        module = self.env["ir.module.module"].sudo().search([("name", "=", self.module_name)], limit=1)
        return ", ".join(module.upstream_dependencies().filtered("application").sorted("shortdesc").mapped("shortdesc"))

    def _omni_setup_selectable(self, is_system):
        self.ensure_one()
        if self.setup_kind == "contact":
            return False
        return self.module_state == "installed" or (is_system and self.module_state == "installable")
