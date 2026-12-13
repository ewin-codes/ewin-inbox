import importlib.util
from datetime import timedelta
from itertools import count

from freezegun import freeze_time

from odoo import SUPERUSER_ID, fields
from odoo.tools.misc import file_path
from odoo.tests import new_test_user, tagged

from .common import OmnichannelCase


class EpisodeCase(OmnichannelCase):
    """A customer on an account of the test channel, writing in through the
    same doors a connector uses: find the conversation, then post into it."""

    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create({
            "name": "Requests", "channel_id": self.channel.id})
        self.identity = self.env["omnichannel.identity"].create({
            "account_id": self.account.id, "external_id": "cust-1"})
        self._ids = count(1)

    def _inbound(self, text):
        """The customer writes: the conversation is found (a closed one is
        reopened, as for a returning customer) and the message posted."""
        conv = self.env["omnichannel.conversation.service"].find_or_create(
            self.account, self.identity)
        self.env["omnichannel.message.service"].create_inbound(conv, {
            "text": text, "type": "text",
            "external_message_id": f"in-{next(self._ids)}"})
        return conv

    def _new_conversation(self):
        return self.env["omnichannel.conversation"].create({
            "name": "Started here", "account_id": self.account.id,
            "identity_id": self.identity.id})

    def _reply(self, conv, body, **kwargs):
        with self._with_connector(self._fake_connector()):
            return self.env["omnichannel.message.service"].create_outbound(
                conv, body, **kwargs)


@tagged("post_install", "-at_install")
class TestEpisode(EpisodeCase):

    def test_first_customer_message_opens_a_request(self):
        conv = self._inbound("hi")
        self.assertEqual(len(conv.episode_ids), 1)
        episode = conv.episode_ids
        self.assertEqual(episode.state, "open")
        self.assertEqual(episode.started_at, conv.first_customer_message_at)

    def test_second_message_stays_in_the_same_request(self):
        conv = self._inbound("hi")
        self._inbound("are you there?")
        self.assertEqual(len(conv.episode_ids), 1)

    def test_operator_reply_records_the_first_response(self):
        with freeze_time("2026-01-01 10:00:00"):
            conv = self._inbound("hi")
        with freeze_time("2026-01-01 10:03:00"):
            self._reply(conv, "hello")
        episode = conv.episode_ids
        self.assertEqual(episode.first_response_seconds, 180)
        self.assertEqual(episode.responder_id, self.env.user)
        self.assertTrue(episode.operator_replied)
        self.assertFalse(episode.bot_replied)

    def test_bot_reply_is_a_reply_but_not_a_response(self):
        conv = self._inbound("hi")
        self._reply(conv, "auto", sender_type="bot")
        episode = conv.episode_ids
        self.assertTrue(episode.first_reply_at)
        self.assertTrue(episode.bot_replied)
        self.assertFalse(episode.first_operator_reply_at)
        self.assertFalse(episode.responder_id)
        self.assertFalse(episode.operator_replied)
        self.assertFalse(episode.first_response_seconds)

    def test_note_is_not_a_reply(self):
        conv = self._inbound("hi")
        self._reply(conv, "note", is_internal=True)
        self.assertFalse(conv.episode_ids.first_reply_at)
        self.assertFalse(conv.episode_ids.operator_replied)

    def test_close_closes_the_request(self):
        conv = self._inbound("hi")
        conv._close()
        episode = conv.episode_ids
        self.assertEqual(episode.state, "closed")
        self.assertEqual(episode.closed_by, self.env.user)
        self.assertEqual(episode.closed_at, conv.closed_at)

    def test_returning_customer_opens_a_new_request(self):
        conv = self._inbound("hi")
        conv._close()
        again = self._inbound("me again")
        self.assertEqual(again, conv, "the customer's closed conversation is reused")
        first, second = conv.episode_ids.sorted("id")
        self.assertEqual((first.state, second.state), ("closed", "open"))
        self.assertTrue(first.closed_at)
        self.assertFalse(second.closed_at)

    def test_manual_reopen_continues_the_request(self):
        conv = self._inbound("hi")
        conv._close()
        conv.action_reopen()
        self.assertEqual(len(conv.episode_ids), 1)
        self.assertEqual(conv.episode_ids.state, "open")
        self.assertFalse(conv.episode_ids.closed_at)
        self.assertFalse(conv.episode_ids.closed_by)

    def test_reopened_by_hand_and_closed_again_keeps_the_second_close(self):
        conv = self._inbound("hi")
        with freeze_time(fields.Datetime.now() + timedelta(hours=1)):
            conv._close()
        conv.action_reopen()
        with freeze_time(fields.Datetime.now() + timedelta(hours=2)):
            conv._close()
        self.assertEqual(len(conv.episode_ids), 1)
        self.assertEqual(conv.episode_ids.closed_at, conv.closed_at)

    def test_scheduled_reply_counts_when_released(self):
        conv = self._inbound("hi")
        when = fields.Datetime.now() + timedelta(hours=1)
        message = self._reply(conv, "later", scheduled_at=when)
        self.assertFalse(conv.episode_ids.first_reply_at)
        with freeze_time(when), self._with_connector(self._fake_connector()):
            self.env["omnichannel.message.service"].release_scheduled(message)
        self.assertEqual(conv.episode_ids.first_reply_at, when)
        self.assertTrue(conv.episode_ids.operator_replied)

    def test_scheduled_reply_sent_by_the_cron_belongs_to_its_author(self):
        """The cron runs as the system user; the reply is still the
        operator's who wrote it."""
        anna = new_test_user(self.env, login="anna_sched", name="Anna",
                             groups="base.group_user,ewin_omnichannel_core.group_omni_operator")
        conv = self._inbound("hi")
        conv.operator_id = anna
        when = fields.Datetime.now() + timedelta(hours=1)
        with self._with_connector(self._fake_connector()):
            message = self.env["omnichannel.message.service"].with_user(anna).create_outbound(
                conv, "later", scheduled_at=when)
        with freeze_time(when), self._with_connector(self._fake_connector()):
            self.env["omnichannel.message.service"].with_user(SUPERUSER_ID).release_scheduled(
                message.with_user(SUPERUSER_ID))
        self.assertEqual(conv.episode_ids.responder_id, anna)

    def test_scheduled_reply_into_a_closed_conversation_leaves_its_request_closed(self):
        """A reply planned before the close goes out after it: the request
        the operator closed stays closed, with its close."""
        conv = self._inbound("hi")
        when = fields.Datetime.now() + timedelta(days=1)
        message = self._reply(conv, "a reminder tomorrow", scheduled_at=when)
        conv._close()
        closed_at = conv.episode_ids.closed_at
        with freeze_time(when), self._with_connector(self._fake_connector()):
            self.env["omnichannel.message.service"].release_scheduled(message)
        self.assertEqual(conv.episode_ids.state, "closed")
        self.assertEqual(conv.episode_ids.closed_at, closed_at)

    def test_reopened_by_hand_answered_and_closed_again_is_one_request(self):
        conv = self._inbound("hi")
        conv._close()
        conv.action_reopen()
        self._reply(conv, "one more thing")
        conv._close()
        self.assertEqual(len(conv.episode_ids), 1)
        self.assertTrue(conv.episode_ids.operator_replied)
        self.assertEqual(conv.episode_ids.closed_at, conv.closed_at)

    def test_customer_back_after_three_quiet_days_starts_a_new_request(self):
        """Nobody closed it, but three days of silence ended it: it ends when
        the conversation went quiet, closed by no one."""
        conv = self._inbound("hi")
        self._reply(conv, "hello")
        quiet_since = conv.last_message_at
        with freeze_time(quiet_since + timedelta(days=3, minutes=1)):
            self._inbound("me again")
        first, second = conv.episode_ids.sorted("id")
        self.assertEqual(first.state, "closed")
        self.assertEqual(first.closed_at, quiet_since)
        self.assertFalse(first.closed_by)
        self.assertEqual(second.state, "open")
        self.assertFalse(second.first_reply_at)

    def test_customer_back_within_three_days_goes_on_with_the_request(self):
        conv = self._inbound("hi")
        self._reply(conv, "hello")
        with freeze_time(conv.last_message_at + timedelta(days=2, hours=23)):
            self._inbound("one more question")
        self.assertEqual(len(conv.episode_ids), 1)
        self.assertEqual(conv.episode_ids.state, "open")

    def test_a_notice_is_not_an_answer(self):
        """The bot saying a person will take over answers nothing: the
        request stays unanswered and the customer is still waiting."""
        conv = self._inbound("hi")
        self._reply(conv, "A person will answer you shortly.",
                    sender_type="bot", not_an_answer=True)
        self.assertFalse(conv.episode_ids.first_reply_at)
        self.assertFalse(conv.episode_ids.bot_replied)
        self.assertEqual(conv.unanswered_count, 1)
        self.assertNotEqual(conv.state, "pending")

    def test_operator_started_conversation_has_no_request_until_the_customer_writes(self):
        conv = self._new_conversation()
        self._reply(conv, "hello first")
        self.assertFalse(conv.episode_ids)


@tagged("post_install", "-at_install")
class TestEpisodeBackfill(EpisodeCase):
    """The upgrade gives every conversation so far the one request its own
    clocks describe."""

    def _forget_requests(self):
        self.env["omnichannel.episode"].search([]).unlink()

    def test_backfill_makes_one_request_per_conversation_with_a_customer(self):
        conv = self._inbound("hi")
        self._reply(conv, "hello")
        conv._close()
        other = self._new_conversation()
        self._forget_requests()
        created = self.env["omnichannel.episode"]._omni_backfill()
        self.assertEqual(created, 1)
        episode = conv.episode_ids
        self.assertEqual(episode.started_at, conv.first_customer_message_at)
        self.assertEqual(episode.first_operator_reply_at, conv.first_operator_message_at)
        self.assertEqual(episode.first_reply_at, conv.first_operator_message_at)
        self.assertEqual(episode.responder_id, self.env.user)
        self.assertTrue(episode.operator_replied)
        self.assertFalse(episode.bot_replied)
        self.assertEqual(episode.state, "closed")
        self.assertEqual(episode.closed_by, conv.closed_by)
        self.assertEqual(episode.closed_at, conv.closed_at)
        self.assertEqual(episode.channel_id, self.channel)
        self.assertFalse(other.episode_ids, "no customer message, no request")

    def test_backfill_ignores_what_was_sent_before_the_customer_wrote(self):
        """The operator wrote first and the customer answered: nobody has
        replied to the customer yet."""
        conv = self._new_conversation()
        self._reply(conv, "hello first")
        with freeze_time(fields.Datetime.now() + timedelta(hours=1)):
            self.assertEqual(self._inbound("who is this?"), conv)
        self._forget_requests()
        self.env["omnichannel.episode"]._omni_backfill()
        episode = conv.episode_ids
        self.assertFalse(episode.first_reply_at)
        self.assertFalse(episode.operator_replied)
        self.assertFalse(episode.first_operator_reply_at)
        self.assertFalse(episode.first_response_seconds)
        self.assertFalse(episode.responder_id)

    def test_backfill_twice_creates_nothing_more(self):
        self._inbound("hi")
        self._forget_requests()
        self.env["omnichannel.episode"]._omni_backfill()
        self.assertEqual(self.env["omnichannel.episode"]._omni_backfill(), 0)

    def test_backfill_bot_only(self):
        conv = self._inbound("hi")
        self._reply(conv, "auto", sender_type="bot")
        self._forget_requests()
        self.env["omnichannel.episode"]._omni_backfill()
        episode = conv.episode_ids
        self.assertTrue(episode.bot_replied)
        self.assertFalse(episode.operator_replied)
        self.assertTrue(episode.first_reply_at)
        self.assertFalse(episode.responder_id)
        self.assertEqual(episode.state, "open")

    def test_backfill_ignores_notes(self):
        conv = self._inbound("hi")
        self._reply(conv, "note", is_internal=True)
        self._forget_requests()
        self.env["omnichannel.episode"]._omni_backfill()
        self.assertFalse(conv.episode_ids.first_reply_at)


@tagged("post_install", "-at_install")
class TestStatisticsMigration(OmnichannelCase):
    """The upgrade to 20.0.1.18.0 renames the reporting menu to Statistics."""

    def _migrate(self):
        path = file_path(
            "ewin_omnichannel_core/migrations/20.0.1.18.0/post-migrate.py"
        )
        spec = importlib.util.spec_from_file_location("omni_post_migrate", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "20.0.1.17.0")

    def test_old_menu_translations_give_way(self):
        """A database that said "Отчетность" for Reporting loses that word, so
        the module's translations can name the menu Statistics."""
        menu = self.env.ref("ewin_omnichannel_core.menu_omni_reporting")
        self.env.cr.execute(
            "UPDATE ir_ui_menu SET name = name || %s::jsonb WHERE id = %s",
            ['{"ru_RU": "Отчетность"}', menu.id],
        )
        self._migrate()
        self.env.cr.execute("SELECT name FROM ir_ui_menu WHERE id = %s", [menu.id])
        self.assertEqual(self.env.cr.fetchone()[0], {"en_US": "Statistics"})
