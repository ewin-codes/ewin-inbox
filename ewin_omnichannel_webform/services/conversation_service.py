from odoo import api, models


class ConversationService(models.AbstractModel):
    _inherit = "omnichannel.conversation.service"

    @api.model
    def find_or_create(self, account, identity, reopen_closed=True, thread_external_ids=None):
        """A letter that answers our reply to a form request belongs to that request, not to a conversation of the
        mailbox."""
        if account.channel_code == "email" and thread_external_ids:
            answered = self.env["omnichannel.message"].search([
                ("account_id.form_mailbox_id", "=", account.id),
                ("external_message_id", "in", list(thread_external_ids)),
            ], limit=1, order="id desc")
            if answered:
                conversation = answered.conversation_id
                if conversation.state == "closed" and reopen_closed:
                    conversation.with_context(omni_reopen_keeps_request_closed=True).action_reopen()
                return conversation
        return super().find_or_create(account, identity, reopen_closed, thread_external_ids)
