from odoo import _, models


# What Telegram answers to a wrong or revoked bot token
TOKEN_REFUSED = ("unauthorized", "not found")


class OmnichannelSetupWizard(models.TransientModel):
    """The Telegram step of the setup wizard: a bot token from @BotFather."""

    _inherit = "omnichannel.setup.wizard"

    def _omni_setup_step_telegram(self):
        account = self.account_id.sudo()
        return {
            "title": _("Connect Telegram"),
            "lead": _("Customers write to your bot, replies go from the Inbox."),
            "instructions": [
                {"title": _("Open @BotFather in Telegram"), "url": "https://t.me/BotFather",
                 "url_label": _("Open BotFather")},
                {"title": _("Send /newbot, pick a name and an address")},
                {"title": _("Copy the token it sends"),
                 "text": _("It looks like 1234567890:AAH... and gives the Inbox the right to answer as the bot.")},
            ],
            "fields": [{
                "name": "token", "label": _("Bot token"), "type": "secret", "value": "",
                "saved": bool(account.tg_bot_token), "placeholder": _("Paste the token"),
                "hint": _("The token is kept only in your Odoo."), "required": True,
            }],
            "needs_public_url": True,
        }

    def _omni_setup_write_telegram(self, fields):
        token = (fields.get("token") or "").strip()
        if token:
            self._omni_setup_account().sudo().tg_bot_token = token

    def _omni_setup_check_telegram(self):
        account = self._omni_setup_account()
        if not account.sudo().tg_bot_token:
            return _("Paste the bot token")
        account.action_tg_check_connection()
        if account.state != "connected":
            # Telegram answers a wrong token with 401 Unauthorized or 404 Not Found; anything else (no network,
            # a timeout, Telegram down) is said as it is, the token may be fine
            error = account.last_error or ""
            if not error or any(marker in error.lower() for marker in TOKEN_REFUSED):
                return _("The token did not work, copy it again")
            return _("Telegram did not answer: %s", error)
        if self.env["omnichannel.account"]._omni_public_url():
            account.action_tg_register_webhook()
            if account.state != "connected":
                return _("Telegram did not take the webhook: %s", account.last_error or "")
        return _("Bot @%s is connected", account.tg_bot_username)

    def _omni_setup_hint(self, account):
        if account.channel_code == "telegram" and account._get_public_address():
            return _("Write to %s in Telegram: the message appears in the Inbox.", account._get_public_address())
        return super()._omni_setup_hint(account)
