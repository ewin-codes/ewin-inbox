from odoo import api, models


class MessageService(models.AbstractModel):
    _inherit = "omnichannel.message.service"

    @api.model
    def create_outbound(self, conversation, body, is_internal=False, *args, **kwargs):
        if not is_internal:
            self._contact_of_request(conversation)
        return super().create_outbound(conversation, body, is_internal, *args, **kwargs)

    @api.model
    def create_outbound_from_discuss(self, conversation, mail_message):
        self._contact_of_request(conversation)
        return super().create_outbound_from_discuss(conversation, mail_message)

    @api.model
    def _contact_of_request(self, conversation):
        """Somebody answers a form request: now it is a customer, and a contact."""
        if conversation.account_id.channel_code != "webform" or conversation._omni_reply_blocked():
            return
        # whoever may answer may not always create contacts
        partner = self.env["omnichannel.identity.service"].sudo().ensure_partner(conversation.identity_id.sudo())
        if not conversation.partner_id:
            conversation.sudo().partner_id = partner
