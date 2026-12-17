import hashlib
import json
import re
import time
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.fields import recognize

REPEAT_MINUTES = 10
LAST_REQUEST_VALUE = 200


class WebformConnector(models.AbstractModel):
    _name = "omnichannel.connector.webform"
    _inherit = "omnichannel.connector"
    _description = "Website Form Connector"

    # ---- what arrived ----

    @api.model
    def _read(self, account, payload):
        return recognize([tuple(pair) for pair in payload["fields"]], {
            role: account[f"form_{role}_field"] for role in ("email", "name", "phone", "message")})

    @api.model
    def is_empty(self, account, payload):
        """Nobody to answer and nothing to read."""
        request = self._read(account, payload)
        return not (request["email"] or request["phone"] or request["message"] or request["extra"]
                    or payload["files"])

    @api.model
    def _event_key(self, account, payload):
        """(the id of the request, whether the website gave it a number)."""
        number = self._read(account, payload)["request_id"]
        if number:
            return f"form:{number}", True
        content = json.dumps([payload["fields"], payload["files"]], ensure_ascii=False, sort_keys=True)
        return f"form:{hashlib.sha256(content.encode()).hexdigest()}", False

    @api.model
    def is_repeat(self, account, payload):
        """Whether this request is here already: the website did not get our answer and sent it again, or the
        visitor pressed the button twice."""
        key, numbered = self._event_key(account, payload)
        domain = [("account_id", "=", account.id), ("state", "in", ("processed", "skipped"))]
        if numbered:
            domain += [("external_event_id", "=", key)]
        else:
            domain += [("external_event_id", "=like", f"{key}:%"),
                       ("received_at", ">=", fields.Datetime.now() - timedelta(minutes=REPEAT_MINUTES))]
        return bool(self.env["omnichannel.event"].search_count(domain, limit=1))

    @api.model
    def request_limit_reached(self, account):
        """Whether the connection has had its requests for this hour; noted in the log once an hour."""
        if account.form_hourly_limit <= 0:
            return False
        hour_ago = fields.Datetime.now() - timedelta(hours=1)
        count = self.env["omnichannel.event"].search_count(
            [("account_id", "=", account.id), ("received_at", ">=", hour_ago)], limit=account.form_hourly_limit)
        if count < account.form_hourly_limit:
            return False
        Log = self.env["omnichannel.error.log"]
        if not Log.search_count([("account_id", "=", account.id), ("category", "=", "rate_limit"),
                                 ("create_date", ">=", hour_ago)], limit=1):
            Log.log("rate_limit", _("More requests than %s an hour: the rest are refused", account.form_hourly_limit),
                    account=account)
        return True

    # ---- into the Inbox ----

    @api.model
    def parse_webhook(self, account, payload, headers=None):
        """Write down a request: ``{"fields": [[name, value], ...], "files": [filename, ...]}``. Returns its
        message, or none when the request is here already."""
        Message = self.env["omnichannel.message"]
        if self.is_repeat(account, payload):
            return Message
        key, numbered = self._event_key(account, payload)
        event_id = key if numbered else f"{key}:{int(time.time())}"
        event, created = self.env["omnichannel.event"].record(account, event_id, "message", payload)
        if not created and event.state in ("processed", "skipped"):
            return Message
        request = self._read(account, payload)
        try:
            message = self.env["omnichannel.routing.service"].process_event(
                account, self._normalize(account, payload, request, event_id))
            event.mark_processed()
        except Exception as err:  # noqa: BLE001
            event.mark_failed(str(err))
            self.env["omnichannel.error.log"].log(
                "internal", "Failed to process a website form request",
                account=account, event_id=event.id, technical=str(err))
            raise
        now = fields.Datetime.now()
        account.sudo().write({
            "last_webhook_at": now,
            "form_last_request": {
                "at": now.isoformat(), "email": request["email"], "name": request["name"],
                "fields": [[name, value[:LAST_REQUEST_VALUE]] for name, value in payload["fields"]]},
        })
        return message

    @api.model
    def parse_webhook_job(self, account_id, payload):
        account = self.env["omnichannel.account"].browse(account_id).exists()
        if account:
            self.parse_webhook(account, payload)

    @api.model
    def _normalize(self, account, payload, request, event_id):
        """The universal event of the core. It has no external message id: a request is not a letter, and the first
        reply to it is a letter of its own."""
        digits = re.sub(r"\D", "", request["phone"])
        external_id = request["email"] or (digits and f"phone:{digits}") or f"request:{event_id}"
        known = self.env["omnichannel.identity"].search(
            [("account_id", "=", account.id), ("external_id", "=", external_id)], limit=1)
        return {
            "event_id": event_id,
            "external_user": {
                "id": external_id,
                "name": request["name"] or known.display_name or request["email"] or request["phone"]
                or self._texts(account)._("Website request"),
                "email": request["email"] or None,
                "phone": request["phone"] or None,
                "language_code": request["lang"] or None,
            },
            "message": {"type": "text", "text": self._body(account, payload, request), "attachments": []},
        }

    @api.model
    def _texts(self, account):
        """An environment in the language of the company: the website calls as nobody, with no language of its own."""
        return self.with_context(lang=account.company_id.partner_id.lang or self.env.lang).env

    @api.model
    def _body(self, account, payload, request):
        """The request as the operator reads it, in the language of the company; every value is escaped."""
        texts = self._texts(account)
        lines = []
        if request["phone"]:
            lines.append(texts._("Phone: %s", request["phone"]))
        lines += [f"{name}: {value}" for name, value in request["extra"]]
        if request["page"]:
            lines.append(texts._("Page: %s", request["page"]))
        lines += [texts._("File: %s (stayed on the website)", name) for name in payload["files"]]
        text = "\n\n".join(filter(None, (request["message"], "\n".join(lines))))
        return Markup("<p>%s</p>") % Markup("<br/>").join(escape(line) for line in text.splitlines())

    # ---- the reply: a letter out of the mailbox of the connection ----

    @api.model
    def reply_blocked(self, conversation):
        if conversation.identity_id.external_id.startswith(("phone:", "request:")):
            return _("No email in this request")
        return ""

    @api.model
    def composer_signature(self, conversation):
        if not conversation.account_id._email_mailbox():
            return ""
        return self.env["omnichannel.connector.email"].composer_signature(conversation)

    @api.model
    def composer_quote(self, conversation):
        if not conversation.account_id._email_mailbox():
            return ""
        return self.env["omnichannel.connector.email"].composer_quote(conversation)

    @api.model
    def _mailbox_problem(self, account):
        """Why replies cannot go out of the mailbox of the connection, "" when they can."""
        mailbox = account._email_mailbox()
        if not mailbox:
            return _("The connection has no mailbox to reply from: choose one in its settings.")
        if not mailbox.active or mailbox.state in ("draft", "disabled"):
            return _("The mailbox %s is not connected, so replies cannot be sent.", mailbox.name)
        return ""

    @api.model
    def connect(self, account):
        """Requests come by themselves; what can be checked is whether they can be answered."""
        problem = self._mailbox_problem(account)
        if problem:
            account._set_error(problem)
            return self._notify_ui(problem, kind="danger")
        account.sudo().write({"state": "connected", "last_error": False})
        return self._notify_ui(_("Replies go from %s.", account._email_mailbox().email_address))

    @api.model
    def send_message(self, account, message):
        problem = self._mailbox_problem(account)
        if problem:
            raise UserError(problem)
        return self.env["omnichannel.connector.email"].send_message(account, message)
