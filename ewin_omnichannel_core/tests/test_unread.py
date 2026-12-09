from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import OmnichannelCase

OPERATOR_GROUP = "ewin_omnichannel_core.group_omni_operator"


@tagged("post_install", "-at_install")
class TestUnread(OmnichannelCase):
    """Unread and unanswered, as a messenger has them.

    Unread is the reader's own: what the customer wrote since this operator
    last had the conversation on screen. Unanswered is the conversation's:
    what the customer wrote since anyone (the bot too) last replied.
    """

    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create(
            {"name": "Bot", "channel_id": self.channel.id})
        self.Conv = self.env["omnichannel.conversation"]
        # kept open: an answered conversation would wait for the customer and
        # count nothing, and these tests are about what the counts say
        self.service = self.env["omnichannel.message.service"].with_context(omni_after_reply="open")
        self.anna = self._operator("unread_anna")
        self.boris = self._operator("unread_boris")
        self.n = 0

    def _operator(self, login):
        return self.env["res.users"].create({
            "name": login, "login": login,
            "groups_id": [(4, self.env.ref(OPERATOR_GROUP).id)]})

    def _inbound(self, text="Hola", uid="777"):
        self.n += 1
        return self.env["omnichannel.routing.service"].process_event(self.account, {
            "event_id": f"test:unread:{uid}:{self.n}",
            "external_message_id": f"{uid}-{self.n}",
            "external_user": {"id": uid, "name": "Ana", "username": "ana", "language_code": "es"},
            "conversation": {"external_id": uid, "type": "private"},
            "message": {"type": "text", "text": text, "attachments": [], "reply_to_external_message_id": None},
            "raw_payload": {},
        }).conversation_id

    def _reply(self, conv, body="Respuesta", **kw):
        with self._with_connector(self._fake_connector()):
            return self.service.create_outbound(conv, body, **kw)

    def _counts(self, conv, user):
        conv = conv.with_user(user)
        conv.invalidate_recordset(["unread_count", "unanswered_count"])
        return conv.unread_count, conv.unanswered_count

    def _seen(self, conv, user):
        self.Conv.with_user(user).action_seen([conv.id])

    def test_a_new_message_is_unread_and_unanswered_for_everyone(self):
        conv = self._inbound()
        self._inbound("¿Hay alguien?")
        self.assertEqual(self._counts(conv, self.anna), (2, 2))
        self.assertEqual(self._counts(conv, self.boris), (2, 2))

    def test_opening_reads_it_for_that_operator_only(self):
        conv = self._inbound()
        self._seen(conv, self.anna)
        self.assertEqual(self._counts(conv, self.anna), (0, 1))
        self.assertEqual(self._counts(conv, self.boris), (1, 1))
        self.assertNotIn(self.anna.partner_id, conv.discuss_channel_id.channel_member_ids.partner_id,
                         "reading does not join the conversation's channel")

    def test_the_bot_answer_is_an_answer_but_not_a_reading(self):
        conv = self._inbound()
        self._reply(conv, "Soy el bot", sender_type="bot")
        self.assertEqual(self._counts(conv, self.anna), (1, 0))

    def test_a_failed_or_waiting_reply_is_not_an_answer(self):
        conv = self._inbound()
        failed = self._reply(conv, "No llegó", sender_type="bot")
        failed.state = "failed"
        later = fields.Datetime.now() + timedelta(hours=1)
        scheduled = self._reply(conv, "Mañana", scheduled_at=later)
        self.assertEqual(self._counts(conv, self.anna)[1], 1)
        with self._with_connector(self._fake_connector()):
            self.service.release_scheduled(scheduled)
        self.assertEqual(self._counts(conv, self.anna)[1], 0)

    def test_a_note_is_not_an_answer(self):
        conv = self._inbound()
        self._reply(conv, "nota", is_internal=True)
        self.assertEqual(self._counts(conv, self.anna)[1], 1)

    def test_a_new_message_after_reading_is_unread_again(self):
        conv = self._inbound()
        self._seen(conv, self.anna)
        self._inbound("Otra cosa")
        self.assertEqual(self._counts(conv, self.anna), (1, 2))

    def test_set_aside_conversations_count_nothing(self):
        conv = self._inbound()
        conv.action_set_pending()
        self.assertEqual(self._counts(conv, self.anna), (0, 0))
        other = self._inbound(uid="778")
        other.write({"state": "closed"})
        self.assertEqual(self._counts(other, self.anna), (0, 0))

    def test_replying_reads_it_for_the_one_who_replied(self):
        conv = self._inbound()
        conv = conv.with_user(self.anna)
        conv.sudo().write({"operator_id": self.anna.id})
        conv.composer_body = "Hola, ¿en qué te ayudo?"
        with self._with_connector(self._fake_connector()):
            conv.action_send_reply()
        self.assertEqual(self._counts(conv, self.anna), (0, 0))

    def test_the_reading_is_written_before_the_reply_leaves(self):
        """A clash on the reading mark (the thread marks it on every live message)
        must happen before the reply reaches the customer: a retried send after
        delivery would send it twice."""
        conv = self._inbound()
        last_inbound = max(conv.omni_message_ids.ids)
        conv = conv.with_user(self.anna)
        conv.sudo().write({"operator_id": self.anna.id})
        conv.composer_body = "Hola"
        connector = self._fake_connector()
        sent = connector.send_message.side_effect
        seen_at_delivery = []

        def send_message(account, message):
            mark = self.env["omnichannel.conversation.seen"].sudo().search(
                [("user_id", "=", self.anna.id), ("conversation_id", "=", conv.id)])
            seen_at_delivery.append(mark.seen_message_id)
            return sent(account, message)

        connector.send_message.side_effect = send_message
        with self._with_connector(connector):
            conv.action_send_reply()
        self.assertEqual(len(seen_at_delivery), 1)
        self.assertGreaterEqual(seen_at_delivery[0], last_inbound)

    def test_without_a_mark_the_baseline_counts_as_read(self):
        """What existed when the module learned about reading is read for everyone."""
        conv = self._inbound()
        last = max(conv.omni_message_ids.ids)
        self.env["ir.config_parameter"].sudo().set_param("ewin_omnichannel.seen_baseline", str(last))
        self.assertEqual(self._counts(conv, self.boris), (0, 1))
        self._inbound("Nuevo")
        self.assertEqual(self._counts(conv, self.boris), (1, 2))

    def test_the_migration_marks_everything_so_far_as_read(self):
        conv = self._inbound()
        self.Conv._omni_seen_baseline_init()
        self.assertEqual(self._counts(conv, self.anna)[0], 0)
