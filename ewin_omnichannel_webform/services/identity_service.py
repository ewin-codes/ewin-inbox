from odoo import api, models


class IdentityService(models.AbstractModel):
    _inherit = "omnichannel.identity.service"

    @api.model
    def ensure_partner(self, identity, auto_create=True):
        """One customer of a form and of the mailbox that answers it is one contact.

        A request never makes a contact by itself (``create_contacts`` is off on the connection): it is made when
        somebody answers, and then takes what the form knows. What the contact already says stays.
        """
        if identity.partner_id:
            partner = identity.partner_id
        else:
            partner = self._form_twin(identity)
            if partner:
                identity.partner_id = partner
        is_new = not partner
        if not partner:
            partner = super().ensure_partner(identity, auto_create)
        if partner and auto_create and identity.account_id.channel_code == "webform":
            self._fill_from_form(partner, identity, is_new)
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
    def _fill_from_form(self, partner, identity, is_new):
        values = {name: identity[name] for name in ("email", "phone") if identity[name] and not partner[name]}
        if is_new or not partner.lang:
            code = (identity.language_code or "").replace("-", "_")
            installed = [lang for lang, _name in self.env["res.lang"].get_installed()]
            lang = next((lang for lang in installed if lang == code), None) or next(
                (lang for lang in installed if code and lang.split("_")[0] == code.split("_")[0].lower()), None)
            if lang:
                values["lang"] = lang
        if values:
            partner.write(values)
