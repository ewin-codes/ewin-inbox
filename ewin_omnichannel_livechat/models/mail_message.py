from odoo import models


class MailMessage(models.Model):
    _inherit = "mail.message"

    def _message_reaction(self, content, action, partner, guest, store=None):
        """A visitor's reaction in a bridged session shows in the Inbox chat,
        on the same message."""
        super()._message_reaction(content, action, partner, guest, store=store)
        if self.env.context.get("omni_reaction_echo") or self.model != "discuss.channel":
            return
        channel = self.env["discuss.channel"].sudo().browse(self.res_id)
        if channel.channel_type != "livechat":
            return
        conversation = self.env["omnichannel.conversation"].sudo().search(
            [("livechat_channel_id", "=", channel.id)], order="id desc", limit=1)
        if not conversation:
            return
        # an operator's reaction there (ours, echoed, or one typed in Discuss)
        if partner and any(user._is_internal() for user in partner.user_ids):
            return
        self.env["omnichannel.message.service"].sudo().mirror_reaction(
            conversation, self.id, content, action, partner=partner, guest=guest)
