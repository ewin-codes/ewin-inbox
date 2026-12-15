from odoo import _, models


# What Telegram answers to a wrong or revoked bot token
TOKEN_REFUSED = ("unauthorized", "not found")


class OmnichannelSetupWizard(models.TransientModel):
    """The Telegram step of the setup wizard: a bot token from @BotFather."""

    _inherit = "omnichannel.setup.wizard"

    def _omni_setup_step_telegram(self):
        account = self.account_id.sudo()
        notes = []
        if not self.env["omnichannel.account"]._omni_public_url():
            notes.append({
                "title": _("Messages arrive once a minute"), "info": True,
                "text": _("Odoo is not reachable from the internet, so it asks Telegram for new messages itself. "
                          "Once Odoo opens at a public https address, press Register Webhook in the connection: "
                          "messages will arrive at once."),
            })
        return {
            "title": _("Connect Telegram"),
            "lead": _("Customers write to your bot; you get the messages and answer them right in Odoo."),
            "instructions": [
                {"title": _("Open @BotFather in Telegram"), "url": "https://t.me/BotFather",
                 "url_label": _("Open BotFather")},
                {"title": _("Send the command /newbot"),
                 "text": _("Give the bot a name and a username that ends in bot, for example mycompany_bot.")},
                {"title": _("Copy the token you get"), "text": _("It looks like 1234567890:AAH...")},
            ],
            "more": {
                "title": _("Already have a Telegram bot? Use its token."),
                "text": _("Send /mybots to @BotFather, pick the bot and press API Token. If the bot works with another "
                          "service, disconnect it there first: a bot delivers its messages to one place only."),
            },
            "fields": [{
                "name": "token", "label": _("Bot token"), "type": "secret", "value": "",
                "saved": bool(account.tg_bot_token), "placeholder": _("Paste the token"),
                "hint": _("The token is kept only in your Odoo."), "required": True,
            }],
            "notes": notes,
        }

    def _omni_setup_write_telegram(self, fields):
        token = (fields.get("token") or "").strip()
        if token:
            self._omni_setup_account().sudo().tg_bot_token = token

    def _omni_setup_check_telegram(self):
        account = self._omni_setup_account()
        if not account.sudo().tg_bot_token:
            return _("Paste the bot token")
        connector = self.env["omnichannel.connector.telegram"]
        if connector._tg_identify(account):
            # Telegram answers a wrong token with 401 Unauthorized or 404 Not Found; anything else (no network,
            # a timeout, Telegram down) is said as it is, the token may be fine
            error = account.last_error or ""
            if not error or any(marker in error.lower() for marker in TOKEN_REFUSED):
                return _("The token did not work, copy it again")
            return _("Telegram did not answer: %s", error)
        delivered = False
        if account._omni_public_url():
            account.action_tg_register_webhook()
            delivered = account.state == "connected"
        # no public address, or one that is no good for Telegram (no https, a bad certificate): fetch the messages
        refused = not delivered and connector._tg_start_polling(account)
        return refused or _("Bot @%s is connected", account.tg_bot_username)

    def _omni_setup_hint(self, account):
        if account.channel_code == "telegram" and account._get_public_address() and account.tg_polling:
            return _("Write to %s in Telegram: the message appears in the Inbox within a minute.",
                     account._get_public_address())
        if account.channel_code == "telegram" and account._get_public_address():
            return _("Write to %s in Telegram: the message appears in the Inbox.", account._get_public_address())
        return super()._omni_setup_hint(account)
