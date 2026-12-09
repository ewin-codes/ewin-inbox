from unittest.mock import patch

from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from .common import OmnichannelCase

OPERATOR_GROUP = "ewin_omnichannel_core.group_omni_operator"


@tagged("post_install", "-at_install")
class TestMenuCounters(OmnichannelCase):
    """What the Inbox and My Conversations menus wear.

    Each menu has two numbers of conversations: red, those with something the
    reader has not read; white, those read but still waiting for a reply. The
    navbar shows red when there is any, white otherwise.
    """

    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create(
            {"name": "Bot", "channel_id": self.channel.id})
        self.service = self.env["omnichannel.routing.service"]
        # Both numbers count the whole database, so every assertion below is
        # about how far this test moved them — a suite that demanded an exact
        # total would pass on an empty database and nowhere else.
        self.before = self._counters()

    def _counters(self, user=None):
        model = self.env["omnichannel.conversation"]
        return (model.with_user(user) if user else model).omni_menu_counters()

    def _moved(self, user=None, before=None):
        """How far this test moved each number: {"inbox": {"unread": n, "total": n}, "mine": {...}}."""
        now = self._counters(user)
        before = before or self.before
        return {menu: {key: now[menu][key] - before[menu][key] for key in now[menu]} for menu in now}

    def _event(self, uid="123", ext="1", text="Hello"):
        return {
            "event_id": "test:update:%s:%s" % (uid, ext),
            "external_message_id": "%s-%s" % (uid, ext),
            "external_user": {"id": uid, "name": "Ivan Petrov",
                              "username": "ivan", "language_code": "ru"},
            "conversation": {"external_id": uid, "type": "private"},
            "message": {"type": "text", "text": text, "attachments": [],
                        "reply_to_external_message_id": None},
            "raw_payload": {},
        }

    def _inbound(self, uid="123", ext="1", text="Hello"):
        return self.service.process_event(
            self.account, self._event(uid, ext, text))

    def _operator(self, login):
        return self.env["res.users"].create({
            "name": login, "login": login,
            "group_ids": [(4, self.env.ref(OPERATOR_GROUP).id)]})

    def _seen(self, conv, user=None):
        model = self.env["omnichannel.conversation"]
        (model.with_user(user) if user else model).action_seen(conv.ids)

    def _reply(self, conv, body="hi", **kw):
        with self._with_connector(self._fake_connector()):
            return self.env["omnichannel.message.service"].create_outbound(conv, body, **kw)

    # -- Inbox: the queue nobody has taken ---------------------------------

    def test_inbox_counts_conversations_not_messages(self):
        self._inbound(ext="1", text="first")
        self._inbound(ext="2", text="second")
        self.assertEqual(self._moved()["inbox"], {"unread": 1, "total": 1})

    def test_reading_moves_a_conversation_from_red_to_white(self):
        conv = self._inbound().conversation_id
        self._seen(conv)
        self.assertEqual(self._moved()["inbox"], {"unread": 0, "total": 1})

    def test_reading_is_the_readers_own(self):
        conv = self._inbound().conversation_id
        colleague = self._operator("counter_colleague_reader")
        before = self._counters(colleague)
        self._seen(conv)
        self.assertEqual(self._moved(colleague, before)["inbox"]["unread"], 0,
                         "my reading leaves a colleague's red badge alone")
        self.assertEqual(self._counters(colleague)["inbox"]["unread"],
                         before["inbox"]["unread"])

    def test_an_answer_takes_it_off_the_white_badge(self):
        conv = self._inbound().conversation_id
        self._seen(conv)
        self._reply(conv, "Soy el bot", sender_type="bot")
        conv.operator_id = False
        self.assertEqual(self._moved()["inbox"], {"unread": 0, "total": 0})

    def test_taking_a_conversation_moves_it_out_of_the_inbox(self):
        conv = self._inbound().conversation_id
        conv.action_take()
        self.assertEqual(self._moved()["inbox"], {"unread": 0, "total": 0})
        self.assertEqual(self._moved()["mine"], {"unread": 1, "total": 1})

    def test_a_set_aside_conversation_is_in_no_badge(self):
        conv = self._inbound().conversation_id
        conv.action_set_pending()
        other = self._inbound(uid="124").conversation_id
        other.write({"state": "closed"})
        self.assertEqual(self._moved()["inbox"], {"unread": 0, "total": 0})

    def test_an_operator_is_told_only_what_their_rules_let_them_see(self):
        """The counts are read with the caller's own rights: a conversation a colleague has taken is
        not in anyone else's badges."""
        colleague = self._operator("counter_colleague")
        operator = self._operator("counter_operator")
        before = self._counters(operator)
        theirs = self._inbound(uid="222", ext="1").conversation_id
        self.assertEqual(self._moved(operator, before)["inbox"]["unread"], 1)
        theirs.operator_id = colleague
        self.env.invalidate_all()
        self.assertEqual(self._moved(operator, before),
                         {"inbox": {"unread": 0, "total": 0}, "mine": {"unread": 0, "total": 0}})

    # -- My Conversations: mine ---------------------------------------------

    def test_mine_counts_my_conversations_by_the_same_rules(self):
        conv = self._inbound().conversation_id
        conv.operator_id = self.env.user
        self.assertEqual(self._moved()["mine"], {"unread": 1, "total": 1})
        self._seen(conv)
        self.assertEqual(self._moved()["mine"], {"unread": 0, "total": 1})
        self._reply(conv)
        self.assertEqual(self._moved()["mine"], {"unread": 0, "total": 0})

    def test_a_kept_open_answered_conversation_counts_white(self):
        """The badge counts the list: an answered conversation kept open is still work."""
        conv = self._inbound().conversation_id
        conv.operator_id = self.env.user
        self._seen(conv)
        self._reply(conv)
        conv.state = "open"
        self.assertEqual(self._moved()["mine"], {"unread": 0, "total": 1})

    def test_a_colleagues_conversation_is_not_mine(self):
        conv = self._inbound().conversation_id
        conv.operator_id = self._operator("counter_other")
        self.assertEqual(self._moved()["mine"], {"unread": 0, "total": 0})

    def test_the_customers_answer_brings_it_back(self):
        conv = self._inbound().conversation_id
        conv.operator_id = self.env.user
        self._seen(conv)
        self._reply(conv)
        conv.action_set_pending()
        self._inbound(ext="3", text="here is the photo")
        self.assertEqual(conv.state, "open")
        self.assertEqual(self._moved()["mine"], {"unread": 1, "total": 1})

    def test_the_inbox_list_is_the_queue_the_badge_counts(self):
        action = self.env.ref("ewin_omnichannel_core.action_conversation_inbox")
        defaults = {key for key, value in safe_eval(action.context).items()
                    if key.startswith("search_default_") and value}
        self.assertEqual(
            defaults,
            {"search_default_unassigned", "search_default_new",
             "search_default_open"})

    def test_my_list_is_what_the_mine_badge_counts(self):
        action = self.env.ref("ewin_omnichannel_core.action_conversation_my")
        defaults = {key for key, value in safe_eval(action.context).items()
                    if key.startswith("search_default_") and value}
        self.assertEqual(
            defaults,
            {"search_default_my", "search_default_new", "search_default_open",
             "search_default_not_test"})

    # -- keeping the badges honest over the bus ---------------------------

    def _pings(self, func):
        """Run func and return the (target, payload) of every badge ping."""
        sent = []
        original = type(self.env["bus.bus"])._sendone

        def _spy(bus_self, target, notification_type, message):
            if notification_type == "omni.menu.counters":
                sent.append((target, message))
            return original(bus_self, target, notification_type, message)

        with patch.object(type(self.env["bus.bus"]), "_sendone", _spy):
            func()
        return sent

    def test_an_unassigned_message_reaches_the_whole_floor(self):
        """Nobody owns the queue, so there is no personal channel to aim at.

        ir.websocket subscribes every user to a bus channel per group they
        hold, which is how one ping refreshes every operator's grey badge.
        """
        conv = self._inbound().conversation_id
        self.assertFalse(conv.operator_id)
        pings = self._pings(lambda: conv._notify_omni_event("message_received"))
        self.assertEqual(len(pings), 1)
        target, payload = pings[0]
        self.assertEqual(target, self.env.ref(OPERATOR_GROUP))
        self.assertEqual(
            payload, {},
            "the ping carries no ids: it reaches operators whose record "
            "rules keep this conversation out of their own lists")

    def test_reading_pings_the_reader_alone(self):
        conv = self._inbound().conversation_id
        pings = self._pings(lambda: self._seen(conv))
        self.assertEqual(len(pings), 1)
        self.assertEqual(pings[0][0], self.env.user.partner_id)

    def test_reading_again_pings_nobody(self):
        """Nothing new since the last reading: no number moved, nobody is pinged."""
        conv = self._inbound().conversation_id
        self._seen(conv)
        self.assertFalse(self._pings(lambda: self._seen(conv)))

    def test_reading_says_whether_anything_moved(self):
        """The widget reloads the cards only when the reading changed a number."""
        conv = self._inbound().conversation_id
        self.assertTrue(self.env["omnichannel.conversation"].action_seen([conv.id]))
        self.assertFalse(self.env["omnichannel.conversation"].action_seen([conv.id]))
