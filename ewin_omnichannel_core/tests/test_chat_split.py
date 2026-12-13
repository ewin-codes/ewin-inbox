from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.mail.tools.discuss import Store
from odoo.tests import tagged

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestChatSplit(OmnichannelCase):
    """What the conversation list and its chat need from the server: the side of each message in the thread,
    and the start of the conversation's last message for its card."""

    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create(
            {"name": "Bot", "channel_id": self.channel.id})
        self.service = self.env["omnichannel.message.service"]

    def _event(self, text="Hola", uid="555", mtype="text", name="Ana Garcia"):
        return {
            "event_id": f"test:update:{uid}:{text}:{mtype}",
            "external_message_id": f"{uid}-{text}-{mtype}",
            "external_user": {"id": uid, "name": name, "username": "ana", "language_code": "es"},
            "conversation": {"external_id": uid, "type": "private"},
            "message": {"type": mtype, "text": text, "attachments": [], "reply_to_external_message_id": None},
            "raw_payload": {},
        }

    def _inbound(self, **kw):
        return self.env["omnichannel.routing.service"].process_event(self.account, self._event(**kw))

    @staticmethod
    def _rows(data, model):
        if isinstance(data, Store):
            data = data.as_dict()
        rows = data.get(model, [])
        return [rows] if isinstance(rows, dict) else rows

    def _side(self, mail_message):
        rows = self._rows(Store().add(mail_message, "_store_message_fields"), "mail.message")
        row = next(r for r in rows if r["id"] == mail_message.id)
        return row.get("omniSide")

    def _reply(self, conversation, body, **kw):
        with self._with_connector(self._fake_connector()):
            return self.service.create_outbound(conversation, body, **kw)

    # ---- the side of a message ----

    def test_customer_message_is_on_the_customer_side(self):
        msg = self._inbound()
        self.assertEqual(self._side(msg.mail_message_id), "customer")

    def test_customer_without_contact_is_on_the_customer_side(self):
        """Without a contact the mirror signs the customer's message as OdooBot: the side still says customer."""
        msg = self._inbound()
        msg.conversation_id.partner_id = False
        second = self.service.create_inbound(
            msg.conversation_id, {"type": "text", "text": "otra", "external_message_id": "x-2"})
        self.assertEqual(second.mail_message_id.author_id, self.env.ref("base.partner_root"))
        self.assertEqual(self._side(second.mail_message_id), "customer")

    def test_bot_and_operator_replies(self):
        conversation = self._inbound().conversation_id
        bot = self._reply(conversation, "Soy el bot", sender_type="bot")
        operator = self._reply(conversation, "Soy Maria")
        note = self._reply(conversation, "nota", is_internal=True)
        self.assertEqual(self._side(bot.mail_message_id), "bot")
        self.assertEqual(self._side(operator.mail_message_id), "staff")
        self.assertEqual(self._side(note.mail_message_id), "staff")

    def test_live_message_carries_its_side(self):
        """The bus sends a new message while it is posted, before the conversation's record links to it."""
        sent = []
        bus = type(self.env["bus.bus"])
        original = bus._sendone

        def record(this, target, notification_type, message):
            sent.append((notification_type, message))
            return original(this, target, notification_type, message)

        with patch.object(bus, "_sendone", record):
            msg = self._inbound(text="en vivo")
        sides = [row.get("omniSide") for kind, payload in sent if kind == "discuss.channel/new_message"
                 for row in self._rows(payload.get("store_data") or payload, "mail.message")
                 if row.get("id") == msg.mail_message_id.id]
        self.assertTrue(sides)
        self.assertEqual(set(sides), {"customer"})

    def test_message_outside_inbox_has_no_side(self):
        partner = self.env["res.partner"].create({"name": "Somebody"})
        message = partner.message_post(body="hello")
        self.assertIsNone(self._side(message))

    def _row(self, mail_message):
        rows = self._rows(Store().add(mail_message, "_store_message_fields"), "mail.message")
        return next(r for r in rows if r["id"] == mail_message.id)

    def test_a_failed_reply_tells_the_chat_why(self):
        """Under a failed bubble the operator sees why before pressing Retry."""
        conversation = self._inbound().conversation_id
        reply = self._reply(conversation, "Hola")
        self.assertFalse(self._row(reply.mail_message_id).get("omniError"))
        sent = []
        bus = type(self.env["bus.bus"])
        original = bus._sendone

        def record(this, target, notification_type, message):
            sent.append(message)
            return original(this, target, notification_type, message)

        with patch.object(bus, "_sendone", record):
            reply.write({"state": "failed", "error_message": "The bot token is invalid."})
        row = self._row(reply.mail_message_id)
        self.assertEqual(row.get("omniState"), "failed")
        self.assertEqual(row.get("omniError"), "The bot token is invalid.")
        # a Store given a bus channel hands the bus itself, read when the request ends
        pushed = [r.get("omniError") for payload in sent
                  for r in self._rows(payload if isinstance(payload, Store)
                                      else payload.get("store_data") or payload, "mail.message")
                  if r.get("id") == reply.mail_message_id.id]
        self.assertEqual(pushed, ["The bot token is invalid."])

    def test_an_empty_list_says_what_lands_there(self):
        """Nobody creates a conversation by hand: Odoo's own "Create new
        document" over an empty Inbox list asks for the impossible."""
        for xmlid in ("action_conversation_inbox", "action_conversation_my",
                      "action_conversation_all", "action_message_scheduled"):
            action = self.env.ref(f"ewin_omnichannel_core.{xmlid}")
            self.assertIn("o_view_nocontent", action.help or "", xmlid)

    # ---- the start of the last message ----

    def test_preview_follows_the_last_message(self):
        msg = self._inbound(text="<b>Hola</b>, ¿cuánto cuesta?")
        conversation = msg.conversation_id
        self.assertEqual(conversation.last_message_preview, "Hola, ¿cuánto cuesta?")
        self._reply(conversation, "<p>Es gratis</p>")
        self.assertEqual(conversation.last_message_preview, "Es gratis")

    def test_note_does_not_change_the_preview(self):
        conversation = self._inbound(text="Hola").conversation_id
        self._reply(conversation, "nota interna", is_internal=True)
        self.assertEqual(conversation.last_message_preview, "Hola")

    def test_message_without_text_is_named_by_its_kind(self):
        conversation = self._inbound(text="", mtype="image").conversation_id
        self.assertEqual(conversation.last_message_preview, "Photo")
        self.service.create_inbound(conversation, {"type": "voice", "text": "", "external_message_id": "v-1"})
        self.assertEqual(conversation.last_message_preview, "Voice message")

    def test_long_text_is_cut(self):
        conversation = self._inbound(text="palabra " * 60).conversation_id
        self.assertLessEqual(len(conversation.last_message_preview), 120)
        self.assertTrue(conversation.last_message_preview.startswith("palabra palabra"))

    def test_email_shows_the_subject(self):
        """A channel that carries a subject (email) shows it rather than the start of a letter."""
        conversation = self._inbound(text="Texto largo del correo").conversation_id
        conversation.subject = "Pedido 42"
        self.assertEqual(conversation.last_message_preview, "Pedido 42")
        self.service.create_inbound(conversation, {"type": "text", "text": "Re: hola", "external_message_id": "e-1"})
        self.assertEqual(conversation.last_message_preview, "Pedido 42")

    def test_scheduled_reply_changes_the_preview_when_it_leaves(self):
        conversation = self._inbound(text="Hola").conversation_id
        later = fields.Datetime.now() + timedelta(hours=1)
        scheduled = self._reply(conversation, "Mañana", scheduled_at=later)
        self.assertEqual(conversation.last_message_preview, "Hola")
        with self._with_connector(self._fake_connector()):
            self.service.release_scheduled(scheduled)
        self.assertEqual(conversation.last_message_preview, "Mañana")

    def test_preview_filled_for_old_conversations(self):
        conversation = self._inbound(text="Antigua").conversation_id
        conversation.last_message_preview = False
        self.env["omnichannel.conversation"]._omni_fill_previews()
        self.assertEqual(conversation.last_message_preview, "Antigua")

    # ---- the name on the card ----

    def test_card_name_is_the_contact_or_the_address(self):
        conversation = self._inbound(name="Ana Garcia").conversation_id
        self.assertEqual(conversation.customer_name, conversation.partner_id.display_name)
        conversation.partner_id = False
        self.assertEqual(conversation.customer_name, conversation.identity_id.display_name)
        self.assertNotIn("<", conversation.customer_name)

    def test_card_knows_whether_the_contact_has_a_picture(self):
        """Without a picture of their own the card shows initials, not Odoo's grey silhouette."""
        conversation = self._inbound().conversation_id
        self.assertFalse(conversation.customer_has_avatar)
        # 1x1 PNG
        conversation.partner_id.image_1920 = (
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
        conversation.invalidate_recordset(["customer_has_avatar"])
        self.assertTrue(conversation.customer_has_avatar)

    def test_messages_are_found_by_their_mirror_quickly(self):
        """Every Inbox message sent to the browser looks up its record by the mirror: that column is indexed."""
        self.env.cr.execute(
            "SELECT 1 FROM pg_indexes WHERE tablename = 'omnichannel_message' AND indexdef ILIKE %s",
            ["%(mail_message_id)%"])
        self.assertTrue(self.env.cr.fetchone())

    # ---- a mirror channel opens in Inbox, not as an Odoo chat window ----

    def test_mirror_channel_tells_the_client_its_conversation(self):
        conv = self._inbound().conversation_id
        channel = conv.discuss_channel_id
        self.assertTrue(channel)
        rows = self._rows(Store().add(channel, "_store_channel_fields"), "discuss.channel")
        row = next(r for r in rows if r["id"] == channel.id)
        self.assertEqual(row.get("omniConversationId"), conv.id)

    def test_ordinary_channel_has_no_conversation(self):
        channel = self.env["discuss.channel"].create({"name": "Team", "channel_type": "channel"})
        rows = self._rows(Store().add(channel, "_store_channel_fields"), "discuss.channel")
        row = next(r for r in rows if r["id"] == channel.id)
        self.assertFalse(row.get("omniConversationId"))
