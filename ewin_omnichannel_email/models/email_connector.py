import email
import logging
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import html2plaintext, is_html_empty

_logger = logging.getLogger(__name__)

BR_WITH_ATTRIBUTES = re.compile(r"<br\b[^>]*>", re.IGNORECASE)
# the end of a <div> followed by more: Odoo's editor writes a line per <div>
DIV_BREAK = re.compile(r"</div>(?=\s*(?:<div\b|<p\b|[^<\s]))", re.IGNORECASE)


class EmailConnector(models.AbstractModel):
    _name = "omnichannel.connector.email"
    _inherit = "omnichannel.connector"
    _description = "Email Connector"

    # ---- connection ----
    @api.model
    def _require_tls(self, account):
        if account.email_smtp_security == "none":
            raise UserError(_("SMTP must use STARTTLS or SSL/TLS."))

    @api.model
    def connect(self, account):
        """Verify BOTH the inbound (IMAP) and outbound (SMTP) paths so the
        operator learns immediately if either side is misconfigured, instead of
        discovering a broken SMTP only when a reply silently fails to send."""
        from ..services.email_client import EmailClient, EmailError
        self._require_tls(account)
        client = EmailClient(account)
        errors = []
        try:
            client.connect_imap()
        except EmailError as err:
            errors.append(_("IMAP (incoming): %s", err))
        finally:
            client.logout()
        try:
            client.check_smtp()
        except EmailError as err:
            errors.append(_("SMTP (outgoing): %s", err))
        if errors:
            summary = " · ".join(errors)
            account._set_error(summary)
            return self._notify_ui(
                _("Connection check failed — %s", summary), kind="danger")
        account.sudo().write({"state": "connected", "last_error": False})
        return self._notify_ui(_("Connection OK — IMAP and SMTP both work."))

    @api.model
    def fetch_now(self, account):
        """The Fetch Now button: poll the mailbox once and say how it went.

        ``poll_account`` keeps raising, because that is how ``poll_all``
        isolates one account from the next - it catches and moves on. A
        button has no such caller, so the failure is caught, recorded and
        reported here instead. Only a failure the mailbox will not recover
        from on its own flips the state; a timeout or a refused connection
        is the last thing that went wrong, not a reason to disable the
        account behind the operator's back.
        """
        from ..services.email_client import EmailError
        if not account.email_imap_host:
            # poll_account skips such an account quietly, for the cron; the
            # button must not answer "Mailbox polled." for a poll never made
            return self._notify_ui(
                _("Mailbox poll failed - %s", "IMAP server is not set."), kind="danger")
        try:
            self.poll_account(account)
        except EmailError as err:
            summary = _("Mailbox poll failed - %s", err)
            self.env["omnichannel.error.log"].log(
                "provider", summary, account=account, technical=str(err))
            if err.retriable:
                account.sudo().last_error = summary
            else:
                account._set_error(summary)
            return self._notify_ui(summary, kind="danger")
        return self._notify_ui(_("Mailbox polled."))

    # ---- inbound polling ----
    @api.model
    def poll_all(self):
        accounts = self.env["omnichannel.account"].search([
            ("channel_code", "=", "email"),
            ("active", "=", True),
            ("state", "!=", "disabled"),
        ])
        for account in accounts:
            try:
                self.poll_account(account)
            except Exception as err:  # noqa: BLE001 - isolate accounts
                self.env["omnichannel.error.log"].log(
                    "provider", "Email poll failed", account=account,
                    technical=str(err))
        return True

    @api.model
    def poll_account(self, account):
        from ..services.email_client import EmailClient
        if not account.email_imap_host:
            return True
        client = EmailClient(account)
        client.connect_imap()
        try:
            for uid, raw in client.fetch_unseen():
                try:
                    self._process_raw(account, raw)
                    self.env.cr.commit()
                except Exception as err:  # noqa: BLE001 - keep polling
                    self.env.cr.rollback()
                    self.env["omnichannel.error.log"].log(
                        "internal", "Failed to process email",
                        account=account, technical=str(err))
                    continue
                # Past the commit the email is stored, so a refused \Seen
                # flag loses nothing: the next poll fetches it again and the
                # event's idempotency key skips it. Reported apart so the log
                # does not send anyone looking for a message that arrived.
                try:
                    client.mark_seen(uid)
                except Exception as err:  # noqa: BLE001 - keep polling
                    self.env["omnichannel.error.log"].log(
                        "internal",
                        "Email stored but not marked as read on the server",
                        account=account, technical=str(err))
        finally:
            client.logout()
        return True

    @api.model
    def _process_raw(self, account, raw):
        msg = email.message_from_bytes(raw)
        normalizer = self.env["omnichannel.email.normalizer"]
        normalized = normalizer.normalize_message(account, msg)
        if not normalized:
            return self.env["omnichannel.message"]
        event, created = self.env["omnichannel.event"].record(
            account, normalized["event_id"], "message",
            normalized["raw_payload"])
        if not created and event.state in ("processed", "skipped"):
            return self.env["omnichannel.message"].search(
                [("account_id", "=", account.id),
                 ("external_message_id", "=", normalized["external_message_id"])],
                limit=1)
        try:
            message = self.env["omnichannel.routing.service"].process_event(
                account, normalized)
            self._post_process(account, message, normalized)
            event.mark_processed()
        except Exception as err:  # noqa: BLE001
            event.mark_failed(str(err))
            raise
        return message

    @api.model
    def _post_process(self, account, message, normalized):
        conv = message.conversation_id
        subject = normalized["message"].get("subject")
        # Store the subject in its own field (conv.name stays the customer,
        # like chat channels). Set it once, from the first inbound message.
        if subject and len(conv.omni_message_ids) == 1 and not conv.subject:
            conv.subject = subject[:200]
            # Surface the subject in the Discuss sidebar too, where operators
            # actually read — the mirror channel was created (with the customer
            # name) before the subject was known.
            if conv.discuss_channel_id:
                conv.discuss_channel_id.name = "%s · %s" % (
                    conv.name or account.name, subject[:120])
        partner = conv.partner_id
        addr = normalized["external_user"]["id"]
        # Only the correspondent this conversation belongs to may fill in the
        # customer's address: a threaded reply can come from any sender, and
        # writing theirs onto the customer's contact would redirect everything
        # else Odoo sends to that contact.
        if (partner and not partner.email and addr
                and message.author_partner_id == partner):
            partner.email = addr

    # ---- attachments ----
    @api.model
    def download_attachment(self, account, provider_attachment):
        if not account.email_download_files:
            return self.env["ir.attachment"]
        data = provider_attachment.get("data") or b""
        if not data:
            return self.env["ir.attachment"]
        try:
            return self.env["omnichannel.email.attachment.service"].store(
                account, data, provider_attachment.get("filename", "file"),
                provider_attachment.get("mime_type"))
        except Exception as err:  # noqa: BLE001
            self.env["omnichannel.error.log"].log(
                "attachment", "Failed to store email attachment",
                account=account, technical=str(err))
            return self.env["ir.attachment"]

    # ---- the composer ----
    @api.model
    def composer_signature(self, conversation):
        """The writer's own signature, then the mailbox's, as plain text.

        It goes into the composer, so the reply is sent — and kept in the
        thread — exactly as the operator saw it. Both are HTML fields edited
        in an HTML editor; the composer is a textarea, so they arrive as text,
        a line per line.
        """
        account = conversation.account_id._email_mailbox()
        signatures = []
        if account.email_signature_operator:
            signatures.append(self.env.user.signature)
        signatures.append(account.email_signature)
        texts = [self._signature_text(signature)
                 for signature in signatures if not is_html_empty(signature)]
        return "\n".join(text for text in texts if text)

    @api.model
    def _signature_text(self, html):
        """A signature as plain text, a line per line.

        ``html2plaintext`` turns only a bare ``<br>`` into a line break, and
        Odoo stores a user's signature with ``data-o-mail-quote`` on every
        tag — so "--<br data-o-mail-quote='1'>Name" would come out as
        "-- Name". The attributes are dropped from line breaks first. Odoo's
        editor writes each line as a ``<div>``, which ``html2plaintext`` runs
        together: a ``<div>`` that something follows ends with a break.
        """
        html = DIV_BREAK.sub("</div><br/>", BR_WITH_ATTRIBUTES.sub("<br/>", html))
        return html2plaintext(html).strip()

    @api.model
    def composer_quote(self, conversation):
        return self.env["omnichannel.email.reply"].quote_for_next_reply(
            conversation)

    # ---- outbound ----
    @api.model
    def send_message(self, account, message):
        from email.utils import make_msgid
        from ..services.email_client import EmailClient, EmailError
        conv = message.conversation_id
        to_addr = conv.identity_id.external_id
        mailbox = account._email_mailbox()
        # The From address is the mailbox address (also the auth login). It is
        # required by a constraint, but guard defensively so a bad record fails
        # clearly instead of a cryptic smtplib error on a False address.
        from_name, from_addr = mailbox._email_sender()
        if not from_addr:
            from odoo.addons.ewin_omnichannel_core.models.omnichannel_job \
                import NonRetriableError
            raise NonRetriableError(
                "This Email account has no address configured; set "
                "'Email Address' before sending.")
        # Reply keeps the thread's Subject line (conv.subject), not conv.name
        # (which is the customer for email, same as chat channels).
        last_inbound = self.env["omnichannel.message"].search([
            ("conversation_id", "=", conv.id),
            ("direction", "=", "inbound"),
            ("external_message_id", "!=", False),
        ], order="id desc", limit=1)
        in_reply_to = last_inbound.external_message_id or None
        subject = account._email_subject(conv)
        # "Re:" only on a reply. A first email to someone who has never
        # written to us is not one, and a stranger reading "Re:" goes looking
        # for a letter they never sent.
        if last_inbound and not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"
        domain = from_addr.split("@")[-1] if "@" in from_addr else "ewin"
        message_id = make_msgid(domain=domain)
        # The body as the customer receives it — the reply, the signatures,
        # the conversation quoted — and the whole thread in References.
        reply = self.env["omnichannel.email.reply"]
        client = EmailClient(mailbox)
        try:
            client.send(
                from_addr=from_addr, from_name=from_name,
                to_addr=to_addr, subject=subject,
                html_body=reply.html(message), message_id=message_id,
                in_reply_to=in_reply_to,
                references=reply.references(message) or in_reply_to,
                attachments=message.attachment_ids)
        except EmailError as err:
            self.handle_provider_error(account, err, message=message)
            if not err.retriable:
                from odoo.addons.ewin_omnichannel_core.models.omnichannel_job \
                    import NonRetriableError
                raise NonRetriableError(str(err))
            raise
        message.write({
            "state": "sent",
            "external_message_id": message_id,
            "sent_at": fields.Datetime.now(),
            "error_message": False, "error_code": False,
        })
        return True

    @api.model
    def handle_provider_error(self, account, error, message=None):
        summary = str(error)
        vals = {"account": account, "technical": summary}
        if message is not None:
            vals["message_id"] = message.id
            vals["conversation_id"] = message.conversation_id.id
            message.write({"error_message": summary})
        self.env["omnichannel.error.log"].log("provider", summary, **vals)
        return summary
