import logging

from markupsafe import Markup

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime

_logger = logging.getLogger(__name__)

def internal_badge(env):
    """The marker that opens an internal note mirrored into Discuss."""
    return Markup(
        '<span class="o_omni_internal_marker">'
        '<i class="oi" data-icon="lock"></i> %s</span>') % env._("Internal note")


class MessageService(models.AbstractModel):
    _name = "omnichannel.message.service"
    _description = "Omnichannel Message Service"

    @api.model
    def create_inbound(self, conversation, normalized_message, attachments=None,
                       identity=None):
        """Record what a correspondent sent into ``conversation``.

        ``identity`` is who sent *this* message, which is not always the
        conversation's customer: an email is threaded by the Message-ID it
        quotes, and any sender who has seen one message of a thread can quote
        it. Callers that resolved a sender pass it; the message is credited to
        that sender's contact so a stranger's words are never filed as the
        customer's own — in the inbox, in the Discuss mirror, or permanently in
        the customer's contact and lead chatter.
        """
        ext_id = normalized_message.get("external_message_id")
        if ext_id:
            existing = self.env["omnichannel.message"].search([
                ("account_id", "=", conversation.account_id.id),
                ("external_message_id", "=", ext_id),
                ("direction", "=", "inbound"),
            ], limit=1)
            if existing:
                return existing
        now = fields.Datetime.now()
        msg_type = normalized_message.get("type", "text")
        supported = {"text", "image", "document", "audio", "video", "voice",
                     "location", "contact", "sticker"}
        if msg_type not in supported and msg_type != "system":
            msg_type = "unsupported"
        body = normalized_message.get("text") or ""
        if msg_type == "unsupported":
            body = body or "[Unsupported message type — open the source channel to view.]"
        message = self.env["omnichannel.message"].create({
            "conversation_id": conversation.id,
            "direction": "inbound",
            "sender_type": "customer",
            "message_type": msg_type,
            "body": body,
            "external_message_id": normalized_message.get("external_message_id"),
            "external_reply_to_id": normalized_message.get("reply_to_external_message_id"),
            "state": "received",
            "received_at": now,
            "author_partner_id": (
                identity.partner_id.id if identity is not None
                else conversation.partner_id.id) or False,
            "attachment_ids": [(6, 0, (attachments or self.env["ir.attachment"]).ids)],
            "raw_payload": normalized_message.get("raw", {}),
        })
        # A customer answering one of the messages: the chat shows which.
        if message.external_reply_to_id:
            message.reply_to_id = self.env["omnichannel.message"].search([
                ("conversation_id", "=", conversation.id),
                ("external_message_id", "=", message.external_reply_to_id),
                ("id", "!=", message.id)], limit=1)
        conv_vals = {
            "last_message_at": now,
            "last_customer_message_at": now,
            "state": self._state_after_customer_message(conversation),
            **conversation._omni_preview_vals(message),
        }
        if not conversation.first_customer_message_at:
            conv_vals["first_customer_message_at"] = now
        quiet_since = conversation.last_message_at
        conversation.write(conv_vals)
        conversation._omni_episode_open(now, quiet_since)
        self._anchor_attachments(conversation, message.attachment_ids)
        self._mirror_to_discuss(conversation, message)
        self.env["omnichannel.history.service"].mirror(message)
        # keep the assigned operator subscribed to the mirror channel so the
        # Discuss systray notifies them of this inbound even when the record
        # is not open (membership may predate their assignment).
        conversation._sync_channel_members()
        conversation._notify_omni_event("message_received")
        return message

    @api.model
    def _state_after_customer_message(self, conversation):
        """Where a message from the customer leaves the conversation.

        New and Pending are both waiting for something the customer has just
        delivered: a New conversation someone has taken becomes their open
        work, and a Pending one stops waiting — back to Open if it has an
        operator, back to New, the queue anyone free picks from, if it does
        not. Open stays open. A closed conversation never reaches this point
        closed: finding it for a customer's message reopens it first.
        """
        if conversation.state not in ("new", "pending"):
            return conversation.state
        return "open" if conversation.operator_id else "new"

    @api.model
    def _anchor_attachments(self, conversation, attachments):
        """Give the files a record to belong to before they are mirrored.

        A connector stores what it downloads as a bare ``ir.attachment``:
        there is no message yet at that point, so there is nothing to attach
        it to. Left that way the file is readable by the user who created it
        and by no one else (``ir.attachment.check`` refuses an attachment that
        hangs off no record) — and that creator is the public user of a
        webhook request. The operator would get a broken thumbnail while a
        settings admin, who is exempt from that rule, sees the file and cannot
        reproduce the complaint.

        Anchored on the conversation, access to a file is access to the
        conversation it arrived in: the same answer in the inbox, in the
        Discuss mirror and in the customer's chatter, all pointing at one
        binary.
        """
        if attachments:
            attachments.sudo().write({
                "res_model": "omnichannel.conversation",
                "res_id": conversation.id,
            })

    @api.model
    def _omni_reaction_from_chat(self, mail_message, content, action, partner, guest):
        """An operator reacted in a conversation's chat: the customer gets the
        same reaction on the same message, where the channel can show one."""
        if mail_message.model != "discuss.channel" or not mail_message.res_id:
            return
        message = self.env["omnichannel.message"].search(
            [("mail_message_id", "=", mail_message.id)], limit=1)
        if not message or message.is_internal or not message.external_message_id:
            return
        # the customer's own reaction, mirrored here, goes nowhere back
        if guest or (partner and partner == message.conversation_id.partner_id):
            return
        account = message.account_id
        connector = account._get_connector(missing_ok=True)
        # a connector is an empty recordset, falsy: test for None
        features = connector.chat_features(account) if connector is not None else {}
        if not features.get("react"):
            return
        if action == "add" and features.get("react_single"):
            # The customer sees one reaction from the company: the chat drops
            # the operator's earlier one instead of showing two.
            others = self.env["mail.message.reaction"].sudo().search([
                ("message_id", "=", mail_message.id), ("partner_id", "=", partner.id),
                ("content", "!=", content)])
            echo = mail_message.sudo().with_context(omni_reaction_echo=True)
            for reaction in others:
                echo._message_reaction(reaction.content, "remove", partner, self.env["mail.guest"])
        try:
            connector.send_reaction(account, message, content, action)
        except Exception:  # noqa: BLE001
            # the reaction stays in the chat; a lost one is not worth failing the click
            _logger.warning("Reaction not delivered to %s", account.display_name, exc_info=True)

    @api.model
    def set_customer_reactions(self, message, contents):
        """The customer's reactions on ``message`` are now ``contents``: a
        channel that reports the whole set (Telegram, WhatsApp) has the chat
        show exactly that set, adding what is new and dropping what went."""
        mail = message.mail_message_id
        partner = message.conversation_id.partner_id
        if not mail or not partner:
            return False
        current = self.env["mail.message.reaction"].sudo().search([
            ("message_id", "=", mail.id), ("partner_id", "=", partner.id)]).mapped("content")
        echo = mail.sudo().with_context(omni_reaction_echo=True)
        guest = self.env["mail.guest"]
        for content in current:
            if content not in contents:
                echo._message_reaction(content, "remove", partner, guest)
        for content in contents:
            if content not in current:
                echo._message_reaction(content, "add", partner, guest)
        return True

    @api.model
    def mirror_reaction(self, conversation, external_message_id, content, action,
                        partner=None, guest=None):
        """The customer reacted to a message in their channel: the chat shows
        the reaction on the same message."""
        message = self.env["omnichannel.message"].search([
            ("conversation_id", "=", conversation.id),
            ("external_message_id", "=", str(external_message_id))], limit=1)
        if not message.mail_message_id:
            return
        message.mail_message_id.sudo().with_context(omni_reaction_echo=True)._message_reaction(
            content, action, partner or self.env["res.partner"],
            guest or self.env["mail.guest"])

    @api.model
    def _mirror_to_discuss(self, conversation, message):
        channel = conversation._ensure_discuss_channel()
        # An inbound arrives in a webhook request, which runs as the public
        # user, and ``message_post`` hands a non-internal poster only the
        # attachments that user drafted on a composer
        # (``mail.thread._process_attachments_for_post``) — sudo raises
        # privileges without changing who is calling, so the customer's file
        # would be dropped from the very message that announces it. The mirror
        # has no real user behind it, so post it as the system user: the file
        # then travels with the message that goes over the bus, instead of
        # appearing only after the operator reloads. An operator's own reply
        # keeps posting as the operator — they are the real author of that one.
        if not self.env.user._is_internal():
            channel = channel.with_user(SUPERUSER_ID).sudo()
        author = message.author_partner_id or conversation.partner_id \
            or self.env.ref("base.partner_root")
        # Internal notes stay in Odoo; prefix a visible badge so they are
        # obvious in the mirrored Discuss thread (they are not sent to the
        # customer). See discuss.channel override which skips forwarding them.
        body = Markup(message.body or "")
        if message.is_internal:
            body = internal_badge(self.env) + body
        # omni_mirror flags this as our own mirror so the discuss.channel
        # override does not treat it as an operator reply to forward.
        # The bus sends the new message to the thread while it is being posted,
        # before ``mail_message_id`` links it here: the side it is drawn on
        # travels in the context for that moment (see mail.message).
        side = message._omni_side()
        mail_message = channel.with_context(omni_mirror=True, omni_mirror_side=side).message_post(
            body=body,
            author_id=author.id,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            attachment_ids=message.attachment_ids.ids,
            # an answer shows what it answers, above it, as Discuss draws one
            parent_id=message.reply_to_id.mail_message_id.id or False,
        )
        message.mail_message_id = mail_message.id
        return mail_message

    @api.model
    def _finalize_send(self, conversation, message, is_internal=False,
                       operator=True):
        """Turn a created outbound row into a message the customer, the thread
        and the reports all agree happened.

        This is the one place that sequence lives: set the conversation clock,
        mirror to the customer-facing thread, record in history, notify
        subscribers, and hand to the delivery pipeline. Both ``create_outbound``
        (immediate reply) and ``release_scheduled`` call it; a change to this
        sequence cannot be applied to one path and forgotten in the other.

        The Discuss-reply path (``create_outbound_from_discuss``) finalizes
        separately because its message is already in the channel and must not
        be mirrored twice.

        ``operator`` is False for a reply nobody here typed (a bot): it moves
        the conversation clock but neither operator clock, so the first
        response in the reports stays a person's and "an operator answered a
        minute ago" means one did.
        """
        now = fields.Datetime.now()
        conv_vals = {"last_message_at": now, **conversation._omni_preview_vals(message)}
        if operator:
            conv_vals["last_operator_message_at"] = now
        if operator and not is_internal \
                and not conversation.first_operator_message_at:
            conv_vals["first_operator_message_at"] = now
        conversation.write(conv_vals)
        answers = not is_internal and not message.not_an_answer
        if answers:
            # A scheduled reply is its author's, whoever releases it: the cron
            # runs as the system user, "send now" as whoever clicked.
            conversation._omni_episode_reply(
                message.sender_type, now, message.scheduled_by or self.env.user)
        self._mirror_to_discuss(conversation, message)
        self.env["omnichannel.history.service"].mirror(message)
        conversation._notify_omni_event("message_sent")
        if answers:
            # Before the delivery: a delivery that fails at once brings it back.
            self._await_customer(conversation, message)
            # The first attempt is immediate (synchronous). Only retries go
            # through the ir.cron queue.
            self.env["omnichannel.routing.service"].deliver_outbound(message)

    @api.model
    def _await_customer(self, conversation, message=None):
        """A reply went out: the conversation waits for the customer.

        ``omni_after_reply="open"`` in the context keeps it open, and opens it
        if it was waiting already: for a caller that answers without handing
        the conversation over. A ``message`` written before the
        customer's latest message cannot answer it (a reply planned earlier,
        released now): nobody here has seen that message, so it stays in sight.
        """
        if self.env.context.get("omni_after_reply") == "open":
            conversation._omni_back_to_queue()
            return
        if message and self.env["omnichannel.message"].search_count([
                ("conversation_id", "=", conversation.id), ("direction", "=", "inbound"),
                ("id", ">", message.id)], limit=1):
            return
        conversation._omni_await_customer()

    @api.model
    def create_outbound(self, conversation, body, is_internal=False,
                        attachments=None, scheduled_at=None, quote=None,
                        sender_type="operator", reply_to=None,
                        author_partner=None, not_an_answer=False):
        """Write and deliver a reply.

        ``quote`` is the quote the operator edited under the reply, sent
        instead of the one the channel would build; None leaves that to the
        channel, and an empty string sends the reply without one.

        ``sender_type`` is who wrote it: "operator" (the current user) or
        "bot" for an automated reply, which neither takes the conversation nor
        counts as an operator's response. ``author_partner`` names the author
        when it is not the current user's contact. ``reply_to`` is the message
        of this conversation the reply answers: channels that can quote send
        the reply as an answer to it, the others send it plain.
        ``not_an_answer`` marks a notice that tells the customer something
        without answering them, such as a handoff to a person: it goes out
        like any reply, and the conversation still waits for an answer.
        """
        if reply_to and reply_to.conversation_id != conversation:
            raise UserError(_(
                "A reply can only quote a message of its own conversation."))
        if not is_internal:
            self._check_can_reply(conversation)
        operator = sender_type == "operator"
        extra = {
            "sender_type": sender_type,
            "reply_to_id": reply_to.id if reply_to else False,
            "author_partner_id": (
                author_partner or self.env.user.partner_id).id,
            "not_an_answer": not_an_answer,
        }
        if scheduled_at:
            if is_internal:
                raise UserError(_(
                    "An internal note is never delivered to the customer, so "
                    "there is nothing to schedule."))
            return self._create_scheduled(
                conversation, body, attachments, scheduled_at, quote=quote,
                extra=extra)
        # Replying to a customer takes an unassigned conversation automatically
        # (internal notes do not — writing a note is not answering the
        # customer, and a bot's reply is nobody's to take).
        if operator and not is_internal:
            conversation._ensure_operator()
        message = self.env["omnichannel.message"].create({
            "conversation_id": conversation.id,
            "direction": "outbound",
            "is_internal": is_internal,
            "message_type": "text",
            "body": body,
            "state": "queued" if not is_internal else "sent",
            "attachment_ids": [(6, 0, (attachments or self.env["ir.attachment"]).ids)],
            **extra,
            **self._quote_vals(quote),
        })
        self._finalize_send(conversation, message, is_internal,
                            operator=operator)
        return message

    @api.model
    def _check_can_reply(self, conversation):
        blocked = conversation._omni_reply_blocked()
        if blocked:
            raise UserError(blocked)

    @api.model
    def _quote_vals(self, quote):
        if quote is None:
            return {}
        return {"quote_edited": True, "quote_body": quote or False}

    @api.model
    def _create_scheduled(self, conversation, body, attachments, scheduled_at,
                          quote=None, extra=None):
        """Park an outbound reply until ``scheduled_at``.

        Everything an immediate reply does beyond creating the row is
        deliberately skipped and left to ``release_scheduled``:

        * no Discuss mirror and no chatter copy — the thread and the customer's
          card must keep showing what the customer has actually seen;
        * no conversation timestamps, and above all no
          ``first_operator_message_at`` — counting a reply from the moment it
          was *planned* would report a two-minute response on a conversation
          the customer waited a day for.

        Scheduling does take the conversation, though: committing to a reply is
        answering, the same as sending one.
        """
        extra = extra or {}
        if extra.get("sender_type", "operator") == "operator":
            conversation._ensure_operator()
        message = self.env["omnichannel.message"].create({
            "conversation_id": conversation.id,
            "direction": "outbound",
            "sender_type": "operator",
            "is_internal": False,
            "message_type": "text",
            "body": body,
            "author_partner_id": self.env.user.partner_id.id,
            **extra,
            "state": "scheduled",
            "scheduled_at": scheduled_at,
            "scheduled_by": self.env.uid,
            "attachment_ids": [
                (6, 0, (attachments or self.env["ir.attachment"]).ids)],
            **self._quote_vals(quote),
        })
        conversation.message_post(body=_(
            "Reply scheduled for %(when)s by %(user)s.",
            when=self._format_scheduled(scheduled_at),
            user=self.env.user.name))
        # The realtime signal is what refreshes the clock badge in the
        # conversation list; the panel itself is reloaded by the object button
        # the operator just pressed. See the spec's "Realtime, honestly".
        conversation._notify_omni_event("message_scheduled")
        # committing to a reply is answering: the conversation waits for the customer
        self._await_customer(conversation, message)
        return message

    @api.model
    def release_scheduled(self, message):
        """Let a scheduled message go — the single door out of ``scheduled``.

        The cron calls it when the time arrives and the panel's "send now"
        button calls it early, which is exactly why the database-level guard on
        the first line matters: both can genuinely fire in the same second, and
        the second caller has to be a no-op rather than a second delivery.

        The state transition is atomic: a conditional UPDATE ensures that only
        one transaction wins the race. The loser finds no rows to update and
        returns False immediately, never reaching the delivery logic.

        Everything ``_create_scheduled`` deferred happens here, in the order a
        reader would expect: the conversation is reopened if it was closed, its
        clock is set, the message appears in the thread and on the customer's
        card, and only then is it handed to the ordinary delivery path — first
        attempt synchronous, transient failure retried by ``omnichannel.job``.
        This method does not reimplement delivery; it releases the brake.

        Returns True if this call performed the release, False if another caller
        already won the race. Callers that post audit events (e.g. "sent by X")
        should post them only on True.
        """
        # Access control at the door: both the cron (superuser) and the "send now"
        # button (operator) go through here. Enforced at the database level, not
        # by checking after an UPDATE that may have no effect.
        message.check_access('write')
        # Flush first: invalidate_recordset below defaults to flush=True,
        # which would otherwise flush a still-pending ORM write to state
        # *after* this UPDATE has already run — overwriting the raw SQL's own
        # result in the wrong direction. Flushing here first means there is
        # nothing left dirty for that later call to flush.
        self.env.flush_all()
        # One statement decides who releases this message. A read followed by a
        # write cannot: the cron holds the row under FOR UPDATE SKIP LOCKED, so a
        # concurrent "send now" passes the state check, blocks on the write, and
        # resumes once the cron has committed — with a cached state that still
        # says scheduled. PostgreSQL re-evaluates this WHERE after the lock is
        # granted, so the loser updates no row and leaves without sending.
        self.env.cr.execute("""
            UPDATE omnichannel_message SET state = 'queued'
             WHERE id = %s AND state = 'scheduled'
         RETURNING id
        """, (message.id,))
        if not self.env.cr.fetchone():
            return False
        message.invalidate_recordset(["state"])
        # The UPDATE goes behind the ORM's back, so the dependency graph must
        # be notified by hand so dependent computed fields recompute.
        message.modified(["state"])
        # It has left: no composer may still claim to be editing it.
        message._release_composer_edit()
        conversation = message.conversation_id
        if conversation.state == "closed":
            # "Always send": a reply the operator committed to is not swallowed
            # because the thread was closed in the meantime. The request it was
            # planned in stays closed: the question was settled when it was.
            conversation.with_context(omni_reopen_keeps_request_closed=True).action_reopen()
        self._finalize_send(conversation, message, is_internal=False,
                            operator=message.sender_type == "operator")
        return True

    @api.model
    def _format_scheduled(self, when):
        """A send time in the reader's own timezone, for a chatter line."""
        return format_datetime(self.env, fields.Datetime.to_datetime(when))

    @api.model
    def create_outbound_from_discuss(self, conversation, mail_message):
        """An operator typed directly in the linked Discuss channel. Wrap
        the existing mail.message as an outbound omni message and deliver it to
        the provider — without re-mirroring, since it is already in the channel.
        Idempotent on mail_message_id."""
        existing = self.env["omnichannel.message"].search(
            [("mail_message_id", "=", mail_message.id)], limit=1)
        if existing:
            return existing
        self._check_can_reply(conversation)
        now = fields.Datetime.now()
        # An operator answering from the mirrored Discuss channel also takes
        # the conversation if it is still unassigned.
        conversation._ensure_operator()
        message = self.env["omnichannel.message"].create({
            "conversation_id": conversation.id,
            "direction": "outbound",
            "sender_type": "operator",
            "is_internal": False,
            "message_type": "text",
            "body": mail_message.body,
            "author_partner_id": mail_message.author_id.id,
            "mail_message_id": mail_message.id,
            "state": "queued",
            "attachment_ids": [(6, 0, mail_message.attachment_ids.ids)],
        })
        conv_vals = {
            "last_message_at": now,
            "last_operator_message_at": now,
            **conversation._omni_preview_vals(message),
        }
        if not conversation.first_operator_message_at:
            conv_vals["first_operator_message_at"] = now
        conversation.write(conv_vals)
        conversation._omni_episode_reply("operator", now, self.env.user)
        self.env["omnichannel.history.service"].mirror(message)
        conversation._notify_omni_event("message_sent")
        self._await_customer(conversation, message)
        self.env["omnichannel.routing.service"].deliver_outbound(message)
        return message
