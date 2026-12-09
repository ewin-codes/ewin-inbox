from datetime import timedelta
from unittest.mock import MagicMock, patch

from odoo import fields
from odoo.tests import tagged

from odoo.addons.ewin_omnichannel_core.models.omnichannel_job import NonRetriableError

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestWaiting(OmnichannelCase):
    """A reply puts the conversation in the customer's court.

    Inbox and My Conversations list only what waits for someone here: once
    anyone (the bot too) has answered, the conversation waits for the
    customer, and the customer's next message brings it back.
    """

    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create(
            {"name": "Waiting", "channel_id": self.channel.id})
        self.Conv = self.env["omnichannel.conversation"]
        self.service = self.env["omnichannel.message.service"]
        self.n = 0

    def _inbound(self, text="Hola", uid="555"):
        self.n += 1
        return self.env["omnichannel.routing.service"].process_event(self.account, {
            "event_id": f"test:waiting:{uid}:{self.n}",
            "external_message_id": f"{uid}-{self.n}",
            "external_user": {"id": uid, "name": "Ana", "username": "ana", "language_code": "es"},
            "conversation": {"external_id": uid, "type": "private"},
            "message": {"type": "text", "text": text, "attachments": [], "reply_to_external_message_id": None},
            "raw_payload": {},
        }).conversation_id

    def _reply(self, conv, body="Respuesta", **kw):
        with self._with_connector(self._fake_connector()):
            return self.service.create_outbound(conv, body, **kw)

    def _compose(self, conv, body="Respuesta"):
        conv.write({"composer_body": body})

    def _send(self, conv, after=None):
        with self._with_connector(self._fake_connector()):
            return conv.action_send_reply(**({"after": after} if after else {}))

    def test_an_operator_reply_waits_for_the_customer(self):
        conv = self._inbound()
        self._compose(conv)
        self._send(conv)
        self.assertEqual(conv.state, "pending")
        self.assertEqual(conv.operator_id, self.env.user, "answering still takes it")

    def test_a_note_changes_nothing(self):
        conv = self._inbound()
        conv.action_take()
        self._reply(conv, "nota", is_internal=True)
        self.assertEqual(conv.state, "open")

    def test_send_and_keep_open_stays_open(self):
        conv = self._inbound()
        self._compose(conv)
        self._send(conv, after="open")
        self.assertEqual(conv.state, "open")
        self.assertTrue(conv.omni_message_ids.filtered(lambda m: m.direction == "outbound"))

    def test_send_and_close_closes(self):
        conv = self._inbound()
        self._compose(conv)
        self._send(conv, after="close")
        self.assertEqual(conv.state, "closed")
        self.assertTrue(conv.omni_message_ids.filtered(lambda m: m.direction == "outbound"))

    def test_send_and_close_asks_for_the_reason_when_one_is_wanted(self):
        self.env["ir.config_parameter"].sudo().set_param(
            "ewin_omnichannel.close_reason_policy", "required")
        conv = self._inbound()
        self._compose(conv)
        action = self._send(conv, after="close")
        self.assertEqual(action["res_model"], "omnichannel.close.wizard")
        self.assertNotEqual(conv.state, "closed")

    def test_a_scheduled_reply_waits_at_once(self):
        conv = self._inbound()
        self._reply(conv, scheduled_at=fields.Datetime.now() + timedelta(hours=2))
        self.assertEqual(conv.state, "pending")

    def test_a_reply_planned_before_a_new_customer_message_leaves_it_in_sight(self):
        """Written before the customer's new message, the reply cannot answer it: nobody here has seen it."""
        conv = self._inbound()
        scheduled = self._reply(conv, scheduled_at=fields.Datetime.now() + timedelta(hours=2))
        self._inbound("¿Y bien?")
        self.assertEqual(conv.state, "open")
        with self._with_connector(self._fake_connector()):
            self.service.release_scheduled(scheduled)
        self.assertEqual(conv.state, "open")

    def test_rescheduling_after_a_new_customer_message_waits(self):
        conv = self._inbound()
        scheduled = self._reply(conv, scheduled_at=fields.Datetime.now() + timedelta(hours=2))
        self._inbound("¿Y bien?")
        conv.action_edit_scheduled(scheduled.id)
        conv.write({"composer_body": "Mañana a las diez",
                    "composer_scheduled_at": fields.Datetime.now() + timedelta(hours=3)})
        conv.action_schedule_reply()
        self.assertEqual(conv.state, "pending")

    def test_send_and_close_keeps_a_failed_reply_in_sight(self):
        conv = self._inbound()
        self._compose(conv)
        connector = MagicMock()
        connector.send_message.side_effect = NonRetriableError("blocked by the user")
        with self._with_connector(connector):
            conv.action_send_reply(after="close")
        self.assertEqual(conv.state, "open")

    def test_send_and_keep_open_opens_a_waiting_conversation(self):
        conv = self._inbound()
        self._reply(conv)
        self.assertEqual(conv.state, "pending")
        self._compose(conv, "Una cosa más")
        self._send(conv, after="open")
        self.assertEqual(conv.state, "open")

    def test_a_reply_released_into_a_closed_conversation_waits(self):
        conv = self._inbound()
        scheduled = self._reply(conv, scheduled_at=fields.Datetime.now() + timedelta(hours=2))
        conv._close()
        with self._with_connector(self._fake_connector()):
            self.service.release_scheduled(scheduled)
        self.assertEqual(conv.state, "pending")

    def test_a_bot_reply_waits(self):
        conv = self._inbound()
        self._reply(conv, "Soy el bot", sender_type="bot")
        self.assertEqual(conv.state, "pending")
        self.assertFalse(conv.operator_id, "a bot's reply is nobody's to take")

    def test_a_reply_from_discuss_waits(self):
        conv = self._inbound()
        channel = conv._ensure_discuss_channel()
        mail_message = channel.with_context(omni_mirror=True).message_post(
            body="Desde Discuss", message_type="comment", subtype_xmlid="mail.mt_comment")
        with patch("odoo.addons.ewin_omnichannel_core.services."
                   "routing_service.RoutingService.deliver_outbound"):
            self.service.create_outbound_from_discuss(conv, mail_message)
        self.assertEqual(conv.state, "pending")

    def test_a_failed_reply_brings_it_back(self):
        conv = self._inbound()
        connector = MagicMock()
        connector.send_message.side_effect = NonRetriableError("blocked by the user")
        with self._with_connector(connector):
            message = self.service.create_outbound(conv, "Respuesta")
        self.assertEqual(message.state, "failed")
        self.assertEqual(conv.state, "open", "the operator who answered still has it")

    def test_a_reply_that_fails_after_its_retries_brings_it_back(self):
        conv = self._inbound()
        message = self._reply(conv, "Soy el bot", sender_type="bot")
        self.assertEqual(conv.state, "pending")
        self.env["omnichannel.routing.service"]._on_job_permanent_failure(
            "send_outbound", {"message_id": message.id}, "gone")
        self.assertEqual(conv.state, "new", "nobody has it: back to the queue anyone picks from")

    def test_the_upgrade_parks_what_is_already_answered(self):
        """Answered before replies waited for the customer, they would sit in the lists until the next reply."""
        keep_open = self.service.with_context(omni_after_reply="open")
        answered = self._inbound(uid="701")
        with self._with_connector(self._fake_connector()):
            keep_open.create_outbound(answered, "Respuesta")
        unanswered = self._inbound(uid="702")
        with self._with_connector(self._fake_connector()):
            keep_open.create_outbound(unanswered, "Respuesta")
        self._inbound("¿Y?", uid="702")
        noted = self._inbound(uid="703")
        keep_open.create_outbound(noted, "nota", is_internal=True)
        empty = self.Conv.create({"account_id": self.account.id, "identity_id": answered.identity_id.id})
        parked = self.Conv._omni_park_answered()
        self.assertEqual(parked, answered)
        self.assertEqual(answered.state, "pending")
        self.assertEqual((unanswered.state, noted.state, empty.state), ("open", "new", "new"))

    def test_the_customer_brings_it_back_unread(self):
        conv = self._inbound()
        self._compose(conv)
        self._send(conv)
        self._inbound("Gracias, otra pregunta")
        self.assertEqual(conv.state, "open")
        conv.invalidate_recordset(["unread_count", "unanswered_count"])
        self.assertEqual((conv.unread_count, conv.unanswered_count), (1, 1))
