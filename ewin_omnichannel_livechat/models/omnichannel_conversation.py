from odoo import _, fields, models
from odoo.addons.mail.tools.discuss import Store


class OmnichannelConversation(models.Model):
    _inherit = "omnichannel.conversation"

    livechat_channel_id = fields.Many2one(
        "discuss.channel", string="Live Chat Session", copy=False, index=True,
        help="The current livechat discuss.channel that transports this "
             "conversation to the visitor.")

    def _close(self, reason=None, note=None):
        # Taken before super(), which skips the already-closed ones and
        # leaves every record closed: the visitor hears of a closure once.
        closing = self.filtered(lambda conv: conv.state != "closed")
        res = super()._close(reason=reason, note=note)
        for conv in closing.filtered("livechat_channel_id"):
            channel = conv.livechat_channel_id
            if not channel.exists() or channel.livechat_end_dt:
                continue
            operator_partner = channel.livechat_operator_id \
                or conv.account_id.livechat_bridge_user_id.partner_id
            channel.sudo().with_context(
                omni_livechat_outbound=True).message_post(
                body=_("The operator has closed this conversation."),
                author_id=operator_partner.id,
                message_type="comment",
                subtype_xmlid="mail.mt_comment")
            # Ended without Odoo's _close_livechat_session(): that one tells
            # the chat "Visitor left the conversation", and the operator closed it.
            channel.sudo().livechat_end_dt = fields.Datetime.now()
            Store(bus_channel=channel).add(channel, "livechat_end_dt").bus_send()
        return res
