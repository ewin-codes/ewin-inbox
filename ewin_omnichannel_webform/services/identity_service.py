from odoo import api, models

from odoo.addons.ewin_omnichannel_core.tools.languages import languages


class IdentityService(models.AbstractModel):
    _inherit = "omnichannel.identity.service"

    @api.model
    def ensure_partner(self, identity, auto_create=True):
        """One customer of a form and of the mailbox that answers it is one contact.

        A request never makes a contact by itself (``create_contacts`` is off on the connection): it is made when
        somebody answers, and then takes what the form knows. A contact that was there before stays as it is: anybody
        can type somebody else's address into a form.
        """
        if identity.partner_id:
            partner = identity.partner_id
        else:
            partner = self._form_twin(identity)
            if partner:
                identity.partner_id = partner
        if not partner:
            partner = super().ensure_partner(identity, auto_create)
            if partner and identity.account_id.channel_code == "webform":
                self._fill_from_form(partner, identity)
        return partner

    @api.model
    def _form_twin(self, identity):
        """The contact of the same address in the mailbox of the form, or in the forms of the mailbox."""
        account = identity.account_id
        if account.channel_code == "webform":
            pair = account.form_mailbox_id
        elif account.channel_code == "email":
            pair = self.env["omnichannel.account"].search([("form_mailbox_id", "=", account.id)])
        else:
            pair = self.env["omnichannel.account"]
        if not pair:
            return self.env["res.partner"]
        return self.env["omnichannel.identity"].search([
            ("account_id", "in", pair.ids),
            ("external_id", "=", identity.external_id),
            ("partner_id", "!=", False),
        ], limit=1).partner_id

    @api.model
    def _fill_from_form(self, partner, identity):
        values = {name: identity[name] for name in ("email", "phone") if identity[name]}
        installed = [lang for lang, _name in self.env["res.lang"].get_installed()]
        values.update({"lang": lang for lang in languages(identity.language_code, installed)[:1]})
        if values:
            partner.write(values)
