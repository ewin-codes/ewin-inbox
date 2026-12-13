from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import plaintext2html


class LivechatConnector(models.AbstractModel):
    _name = "omnichannel.connector.livechat"
    _inherit = "omnichannel.connector"
    _description = "Live Chat Connector"

    # -- configuration / lifecycle -------------------------------------
    @api.model
    def validate_configuration(self, account):
        if not account.livechat_channel_id:
            raise UserError(_("Set the Live Chat channel to bridge."))
        bridge = account.livechat_bridge_user_id
        if not bridge:
            raise UserError(_("Set the bridge operator user."))
        if bridge not in account.livechat_channel_id.user_ids:
            raise UserError(_(
                "The bridge operator must be an operator of the "
                "Live Chat channel '%s'.", account.livechat_channel_id.name))
        return True

    @api.model
    def connect(self, account):
        self.validate_configuration(account)
        account._livechat_ensure_bridge_presence()
        account.sudo().write({"state": "connected", "last_error": False})
        return self._notify_ui(_("Live Chat bridge connected."))

    @api.model
    def disconnect(self, account):
        account.sudo().write({"state": "disabled"})
        return True

    # internal channel: no external webhook
    @api.model
    def register_webhook(self, account):
        return True

    @api.model
    def remove_webhook(self, account):
        return True

    @api.model
    def parse_webhook(self, account, payload, headers):
        return True

    # -- outbound ------------------------------------------------------
    @api.model
    def send_message(self, account, message):
        from odoo.addons.ewin_omnichannel_core.models.omnichannel_job \
            import NonRetriableError
        conversation = message.conversation_id
        channel = conversation.livechat_channel_id
        if not channel or not channel.exists():
            raise NonRetriableError(_(
                "The livechat session is no longer available."))
        operator_partner = self._operator_partner(account, channel)
        text = message.body_text() or ""
        extra = {}
        parent = self._reply_parent(channel, message)
        if parent:
            extra["parent_id"] = parent.id
        mail_message = channel.sudo().with_context(
            omni_livechat_outbound=True).message_post(
            # the visitor's chat shows HTML: the reply's lines as line breaks
            body=plaintext2html(text) if text else "",
            author_id=operator_partner.id,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            attachment_ids=message.attachment_ids.ids,
            **extra,
        )
        message.write({
            "state": "sent",
            "external_message_id": str(mail_message.id),
            "sent_at": fields.Datetime.now(),
            "error_message": False, "error_code": False,
        })
        return True

    @api.model
    def _operator_partner(self, account, channel):
        return channel.livechat_agent_partner_ids[:1] \
            or account.livechat_bridge_user_id.partner_id

    @api.model
    def _reply_parent(self, channel, message):
        """The visitor's message of this session the reply answers, if any.
        An inbound Live Chat message keeps its mail.message id as the external
        id; a message of another session is never quoted."""
        ext = message.reply_to_id.external_message_id or ""
        if not ext.isdigit():
            return self.env["mail.message"]
        parent = self.env["mail.message"].sudo().browse(int(ext)).exists()
        if parent.model != "discuss.channel" or parent.res_id != channel.id:
            return self.env["mail.message"]
        return parent

    @api.model
    def chat_features(self, account):
        """Odoo's own chat: it quotes the answered message and shows every
        reaction, as many as are left."""
        return {"reply": True, "react": True}

    @api.model
    def send_reaction(self, account, message, content, action):
        """The operator's reaction on the same message in the visitor's chat."""
        channel = message.conversation_id.livechat_channel_id
        ext = message.external_message_id or ""
        if not channel or not channel.exists() or not ext.isdigit():
            return
        target = self.env["mail.message"].sudo().browse(int(ext)).exists()
        if target.model != "discuss.channel" or target.res_id != channel.id:
            return
        target.with_context(omni_reaction_echo=True)._message_reaction(
            content, action, self._operator_partner(account, channel),
            self.env["mail.guest"])

    @api.model
    def send_typing(self, account, conversation, typing=True):
        channel = conversation.livechat_channel_id
        if not channel or not channel.exists():
            return None
        partner = self._operator_partner(account, channel)
        member = channel.sudo().channel_member_ids.filtered(
            lambda m: m.partner_id == partner)
        # Odoo's chat window keeps a hint without an explicit stop for 60 s
        member[:1]._notify_typing(bool(typing))
        return None

    @api.model
    def download_attachment(self, account, provider_attachment):
        att = self.env["ir.attachment"].browse(
            provider_attachment.get("attachment_id")).exists()
        return att.sudo().copy() if att else self.env["ir.attachment"]
