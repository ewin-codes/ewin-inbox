from odoo import fields, models


class OmnichannelConversationSeen(models.Model):
    """How far an operator has read a conversation.

    Each operator's own, as in a messenger, and kept apart from the
    conversation's Discuss channel: reading a conversation from the queue must
    not make the reader a member of it (a member gets Odoo's own notifications
    and chat windows for every message).
    """

    _name = "omnichannel.conversation.seen"
    _description = "Conversation read by an operator"

    user_id = fields.Many2one("res.users", required=True, ondelete="cascade", index=True)
    conversation_id = fields.Many2one(
        "omnichannel.conversation", required=True, ondelete="cascade", index=True)
    # the last omnichannel.message of the conversation that was on the reader's screen
    seen_message_id = fields.Integer(required=True)

    _sql_constraints = [
        ("user_conversation_unique", "UNIQUE(user_id, conversation_id)",
         "One reading mark per operator and conversation."),
    ]
