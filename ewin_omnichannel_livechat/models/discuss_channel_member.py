from odoo import fields, models


class DiscussChannelMember(models.Model):
    _inherit = "discuss.channel.member"

    def _set_last_seen_message(self, message, notify=True):
        """The visitor has seen the session up to ``message``: the operator's
        replies up to it are read, and the Inbox chat shows it."""
        super()._set_last_seen_message(message, notify=notify)
        channel = self.channel_id
        if channel.channel_type != "livechat" or self.partner_id == channel.livechat_operator_id:
            return
        if any(user._is_internal() for user in self.partner_id.user_ids):
            return  # an operator of the session, not its visitor
        conversation = self.env["omnichannel.conversation"].sudo().search(
            [("livechat_channel_id", "=", channel.id)], order="id desc", limit=1)
        if not conversation:
            return
        replies = self.env["omnichannel.message"].sudo().search([
            ("conversation_id", "=", conversation.id),
            ("direction", "=", "outbound"), ("is_internal", "=", False),
            ("state", "in", ("sent", "delivered")),
            ("external_message_id", "!=", False)])
        seen = replies.filtered(
            lambda m: m.external_message_id.isdigit()
            and int(m.external_message_id) <= message.id)
        if seen:
            seen.write({"state": "read", "read_at": fields.Datetime.now()})
