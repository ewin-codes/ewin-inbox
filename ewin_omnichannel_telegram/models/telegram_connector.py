import logging
from urllib.parse import urlsplit

from odoo import _, _lt, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.ewin_omnichannel_core.tools.security import secret_equals

from ..services.telegram_api_client import UPDATES_LIMIT, TelegramApiClient, TelegramApiError

_logger = logging.getLogger(__name__)

# Module-level strings use _lt (lazy translation): _() at import time has no
# language context and would freeze the string in the source language. _lt
# defers the lookup to where an entry is read, and self.env._() resolves it
# there in that environment's language — handed on lazy, it would reach
# the ORM with no environment in reach and fall back to the source text.
FRIENDLY_ERRORS = {
    "bot was blocked by the user": _lt("The user has blocked the Telegram bot."),
    "chat not found": _lt("The Telegram chat was not found."),
    "unauthorized": _lt("The Telegram bot token is invalid."),
    "not enough rights": _lt("The bot lacks the required permissions."),
}


# The reactions a bot may set (ReactionTypeEmoji in the Bot API): any other
# emoji is refused. Written as Telegram sends them, without the variation
# selector (U+FE0F) an emoji keyboard adds to some of them.
TELEGRAM_REACTIONS = (
    "❤", "👍", "👎", "🔥", "🥰", "👏", "😁", "🤔", "🤯", "😱", "🤬", "😢",
    "🎉", "🤩", "🤮", "💩", "🙏", "👌", "🕊", "🤡", "🥱", "🥴", "😍", "🐳",
    "❤\u200d🔥", "🌚", "🌭", "💯", "🤣", "⚡", "🍌", "🏆", "💔", "🤨", "😐",
    "🍓", "🍾", "💋", "🖕", "😈", "😴", "😭", "🤓", "👻", "👨\u200d💻", "👀",
    "🎃", "🙈", "😇", "😨", "🤝", "✍", "🤗", "🫡", "🎅", "🎄", "☃", "💅",
    "🤪", "🗿", "🆒", "💘", "🙉", "🦄", "😘", "💊", "🙊", "😎", "👾",
    "🤷\u200d♂", "🤷", "🤷\u200d♀", "😡",
)


class TelegramConnector(models.AbstractModel):
    _name = "omnichannel.connector.telegram"
    _inherit = "omnichannel.connector"
    _description = "Telegram Connector"

    @api.model
    def _client(self, account):
        token = account.sudo().tg_bot_token
        if not token:
            raise UserError(_("Telegram bot token is not set."))
        return TelegramApiClient(token, account.tg_api_base_url or
                                 "https://api.telegram.org")

    @api.model
    def _webhook_url(self, account):
        base = self.env["ir.config_parameter"].sudo().get_str("web.base.url")
        return f"{base}/omnichannel/webhook/telegram/{account.webhook_uuid}"

    @api.model
    def _tg_identify(self, account):
        """Ask Telegram whose token this is. Returns the message of a refusal, or False once the bot is known."""
        try:
            me = self._client(account).get_me()
        except TelegramApiError as err:
            account._set_error(err.description)
            return self._friendly(err)
        account.sudo().write({
            "tg_bot_username": me.get("username"),
            "tg_bot_external_id": str(me.get("id")),
            "state": "connected",
            "last_error": False,
        })
        return False

    @api.model
    def connect(self, account):
        refused = self._tg_identify(account)
        if refused:
            return self._notify_ui(refused, kind="danger")
        if account.tg_webhook_status != "registered" and not account._omni_public_url():
            refused = self._tg_start_polling(account)
            if refused:
                return self._notify_ui(refused, kind="danger")
        return self._notify_ui(_("Connected as @%s", account.tg_bot_username))

    @api.model
    def _tg_start_polling(self, account):
        """Fetch this bot's messages from now on: Telegram cannot deliver them to an Odoo without a public https
        address. A bot that delivers to another address is left alone (a copy of the database on a test server must
        not take the messages of the real one). Returns the message of a refusal, or False."""
        try:
            url = self._client(account).get_webhook_info().get("url")
        except TelegramApiError as err:
            account._set_error(err.description)
            return self._friendly(err)
        if url:
            message = _("The bot already sends its messages to %s. Disconnect it there or make a new bot.",
                        urlsplit(url).hostname or url)
            account._set_error(message)
            return message
        account.sudo().write({
            "tg_polling": True, "tg_webhook_status": False, "state": "connected", "last_error": False})
        return False

    # ---- inbound polling ----
    @api.model
    def poll_all(self):
        accounts = self.env["omnichannel.account"].sudo().search([
            ("channel_code", "=", "telegram"), ("tg_polling", "=", True), ("state", "=", "connected")])
        for account in accounts:
            try:
                self.poll_account(account)
            except TelegramApiError as err:
                _logger.warning("Telegram poll of account %s failed: %s", account.id, err.description)
                if err.code == 401 or "webhook is active" in err.description.lower():
                    account._set_error(err.description)
                else:
                    account.last_error = err.description
            except Exception as err:  # noqa: BLE001 - isolate accounts
                self.env.cr.rollback()
                self.env["omnichannel.error.log"].log(
                    "provider", "Telegram poll failed", account=account, technical=str(err))
        return True

    @api.model
    def poll_account(self, account):
        """Every update is stored and committed on its own, and the next one to ask for with it: a stop half way
        neither loses a message nor brings it twice."""
        client = self._client(account)
        while True:
            updates = client.get_updates(account.tg_update_offset)
            for update in updates:
                try:
                    self._receive_update(account, update)
                except Exception:  # noqa: BLE001 - one bad update must not hold the others back
                    _logger.exception("Telegram update of account %s failed; queuing for retry", account.id)
                    self.env.cr.rollback()
                    self.env["omnichannel.job"].sudo().enqueue(
                        model="omnichannel.connector.telegram", method="receive_update_job",
                        args={"account_id": account.id, "payload": update}, company_id=account.company_id.id)
                account.tg_update_offset = update["update_id"] + 1
                self.env.cr.commit()
            if len(updates) < UPDATES_LIMIT:
                break
        if account.last_error:
            account.last_error = False
        return True

    @api.model
    def receive_update_job(self, account_id, payload):
        account = self.env["omnichannel.account"].browse(account_id).exists()
        if account:
            self._receive_update(account, payload)

    @api.model
    def register_webhook(self, account):
        import uuid as _uuid
        secret = account.sudo().tg_webhook_secret or _uuid.uuid4().hex
        url = self._webhook_url(account)
        try:
            self._client(account).set_webhook(url, secret)
        except TelegramApiError as err:
            account._set_error(err.description)
            return self._notify_ui(self._friendly(err), kind="danger")
        account.sudo().write({
            "tg_webhook_secret": secret,
            "tg_webhook_status": "registered",
            "tg_polling": False,
            "state": "connected",
        })
        return self._notify_ui(_("Webhook registered."))

    @api.model
    def _tg_refresh_webhooks(self):
        """Register every registered webhook again, with its own address and
        secret: Telegram keeps the updates it was first asked for, and a
        webhook from before reactions hears no reactions. A refusal is only
        logged; the account stays as it was. Returns the accounts refreshed."""
        accounts = self.env["omnichannel.account"].sudo().search([
            ("channel_id.code", "=", "telegram"),
            ("tg_webhook_status", "=", "registered")])
        refreshed = accounts.browse()
        for account in accounts:
            try:
                self._client(account).set_webhook(
                    self._webhook_url(account), account.tg_webhook_secret)
            except TelegramApiError as err:
                _logger.warning("Telegram webhook of account %s not refreshed: %s",
                                account.id, err.description)
                continue
            refreshed |= account
        return refreshed

    @api.model
    def remove_webhook(self, account):
        try:
            self._client(account).delete_webhook()
        except TelegramApiError as err:
            return self._notify_ui(self._friendly(err), kind="danger")
        account.sudo().write({"tg_webhook_status": "removed", "tg_polling": False})
        return self._notify_ui(_("Webhook removed."))

    @api.model
    def tg_webhook_info(self, account):
        try:
            info = self._client(account).get_webhook_info()
        except TelegramApiError as err:
            account._set_error(err.description)
            return self._notify_ui(self._friendly(err), kind="danger")
        account.sudo().write({
            "tg_webhook_status": info.get("url") and "registered" or "none"})
        # The whole reply, deliberately: it carries pending_update_count and
        # last_error_message, which are what this button is opened for when
        # Telegram has the webhook on file and updates still are not arriving.
        return self._notify_ui(str(info))

    @api.model
    def tg_send_test(self, account):
        raise UserError(_("Open a conversation to send a message; "
                          "test send requires a known chat id."))

    @api.model
    def parse_webhook(self, account, payload, headers):
        secret = account.sudo().tg_webhook_secret or ""
        got = headers.get("X-Telegram-Bot-Api-Secret-Token") or ""
        # Fail closed, like the controller and like the Meta connectors: an
        # unconfigured secret is a reason to refuse, not to wave the update through.
        if not secret_equals(got, secret):
            _logger.warning("Telegram webhook secret mismatch for account %s",
                            account.id)
            return False
        return self._receive_update(account, payload)

    @api.model
    def _receive_update(self, account, payload):
        """Take in one update, delivered or fetched; one that was handled before is skipped."""
        normalizer = self.env["omnichannel.telegram.normalizer"]
        event_id = normalizer.event_id_for(payload)
        event, created = self.env["omnichannel.event"].record(
            account, event_id, "message", payload)
        account.sudo().last_webhook_at = fields.Datetime.now()
        if not created and event.state in ("processed", "skipped"):
            return True  # genuine already-handled duplicate
        # pending or failed existing event -> fall through and (re)process it
        if payload.get("message_reaction"):
            self._receive_reaction(account, payload["message_reaction"])
            event.mark_processed()
            return True
        try:
            normalized = normalizer.normalize_update(account, payload)
            if normalized is None:
                event.write({"state": "skipped"})
                return True
            self.env["omnichannel.routing.service"].process_event(account, normalized)
            event.mark_processed()
        except Exception as err:  # noqa: BLE001
            event.mark_failed(str(err))
            self.env["omnichannel.error.log"].log(
                "internal", "Failed to process Telegram update",
                account=account, event_id=event.id, technical=str(err))
            raise
        return True

    @api.model
    def parse_webhook_job(self, account_id, payload, secret):
        account = self.env["omnichannel.account"].browse(account_id).exists()
        if not account:
            return
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret}
        self.parse_webhook(account, payload, headers)

    @api.model
    def send_message(self, account, message):
        conv = message.conversation_id
        chat_id = conv.identity_id.external_id
        client = self._client(account)
        reply_to = self._reply_to(message)
        try:
            if message.attachment_ids:
                result = self._send_with_attachments(
                    client, chat_id, message, reply_to=reply_to)
            else:
                result = client.send_message(
                    chat_id, message.body_text(), reply_to=reply_to)
        except TelegramApiError as err:
            self.handle_provider_error(account, err, message=message)
            if not err.retriable:
                from odoo.addons.ewin_omnichannel_core.models.omnichannel_job \
                    import NonRetriableError
                raise NonRetriableError(self._friendly(err))
            raise
        message.write({
            "state": "sent",
            "external_message_id": str(result.get("message_id")),
            "sent_at": fields.Datetime.now(),
            "error_message": False, "error_code": False,
        })
        return True

    @api.model
    def chat_features(self, account):
        """Telegram quotes the answered message, and a bot reacts with one
        emoji per message, from Telegram's own short list."""
        return {"reply": True, "react": True, "react_single": True,
                "react_emojis": list(TELEGRAM_REACTIONS)}

    @api.model
    def send_reaction(self, account, message, content, action):
        """Set the bot's one reaction to the operator's latest; none left in
        the chat takes it off in Telegram too."""
        if not (message.external_message_id or "").isdigit():
            return None
        allowed = [e.replace("\ufe0f", "") for e in message._omni_staff_reactions()]
        allowed = [e for e in allowed if e in TELEGRAM_REACTIONS]
        try:
            self._client(account).set_message_reaction(
                message.conversation_id.identity_id.external_id,
                int(message.external_message_id), allowed[-1:])
        except TelegramApiError as err:
            _logger.warning("Telegram refused the reaction: %s", err.description)
        return None

    @api.model
    def _receive_reaction(self, account, update):
        """The customer changed their reactions on a message: the update holds
        the whole new set, which the chat then shows."""
        chat_id = str((update.get("chat") or {}).get("id") or "")
        message_id = update.get("message_id")
        if not chat_id or message_id is None:
            return
        # a message id is unique within its chat only
        message = self.env["omnichannel.message"].search([
            ("account_id", "=", account.id),
            ("external_message_id", "=", str(message_id)),
            ("conversation_id.identity_id.external_id", "=", chat_id)], limit=1)
        if not message:
            return
        contents = [r["emoji"] for r in update.get("new_reaction") or []
                    if r.get("type") == "emoji" and r.get("emoji")]
        self.env["omnichannel.message.service"].set_customer_reactions(message, contents)

    @api.model
    def _reply_to(self, message):
        """The Telegram id of the message this reply answers, or None."""
        ext = message.reply_to_id.external_message_id or ""
        return int(ext) if ext.isdigit() else None

    @api.model
    def _send_with_attachments(self, client, chat_id, message, reply_to=None):
        result = None
        caption = message.body_text()
        for att in message.attachment_ids:
            data = att.raw.content
            if (att.mimetype or "").startswith("image/"):
                result = client.send_photo(chat_id, data, att.name, caption,
                                           reply_to=reply_to)
            else:
                result = client.send_document(chat_id, data, att.name, caption,
                                              reply_to=reply_to)
            # one quote per answer: the files after the first follow it
            caption = reply_to = None
        return result or {}

    @api.model
    def send_typing(self, account, conversation, typing=True):
        if not typing:  # Telegram ends the chat action itself when the message arrives
            return None
        try:
            self._client(account).send_chat_action(
                conversation.identity_id.external_id, "typing")
        except (TelegramApiError, UserError) as err:
            self.env["omnichannel.error.log"].log(
                "provider", _("Could not show typing in Telegram"),
                account=account, conversation_id=conversation.id,
                technical=getattr(err, "description", str(err)))
        return None

    @api.model
    def download_attachment(self, account, provider_attachment):
        if not account.tg_download_files:
            return self.env["ir.attachment"]
        client = self._client(account)
        try:
            file_info = client.get_file(provider_attachment["file_id"])
            data = client.download_file(file_info["file_path"])
            return self.env["omnichannel.telegram.attachment.service"].store(
                account, data, provider_attachment.get("filename", "file"),
                provider_attachment.get("mime_type"))
        except Exception as err:  # noqa: BLE001 (covers TelegramApiError + ValueError from store)
            self.env["omnichannel.error.log"].log(
                "attachment", "Failed to download Telegram file",
                account=account, technical=str(err))
            return self.env["ir.attachment"]

    @api.model
    def handle_provider_error(self, account, error, message=None):
        summary = self._friendly(error)
        vals = {"account": account, "code": str(getattr(error, "code", "")),
                "technical": getattr(error, "description", str(error))}
        if message is not None:
            vals["message_id"] = message.id
            vals["conversation_id"] = message.conversation_id.id
            message.write({"error_code": vals["code"],
                           "error_message": summary})
        self.env["omnichannel.error.log"].log("provider", summary, **vals)
        return summary

    @api.model
    def _friendly(self, error):
        desc = (getattr(error, "description", "") or "").lower()
        for key, msg in FRIENDLY_ERRORS.items():
            if key in desc:
                return self.env._(msg)
        return _("Telegram error: %s", getattr(error, "description", str(error)))
