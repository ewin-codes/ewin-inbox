"""Test conversations: a manager writes as a customer in the Test chat channel; the conversation stays out of the
operators' queue and nothing leaves Odoo."""
from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestTestChat(OmnichannelCase):
    def setUp(self):
        super().setUp()
        self.manager = new_test_user(self.env, login="omni_test_manager",
                                     groups="base.group_user,ewin_omnichannel_core.group_omni_manager")
        self.Test = self.env["omnichannel.test"].with_user(self.manager)

    def start(self):
        return self.env["omnichannel.conversation"].browse(self.Test.omni_test_start({}))

    def test_start_creates_test_conversation_for_tester(self):
        conv = self.start()
        self.assertEqual(conv.account_id.channel_code, "test_chat")
        self.assertEqual((conv.operator_id, conv.omni_tester_id), (self.manager, self.manager))
        self.assertTrue(conv.omni_is_test)
        self.assertNotEqual(self.start(), conv)  # every test starts a new conversation

    def test_send_enters_as_customer_message(self):
        conv = self.start()
        self.Test.omni_test_send(conv.id, "Hello")
        msg = conv.omni_message_ids.filtered(lambda m: m.direction == "inbound")
        self.assertEqual((len(msg), msg.sender_type), (1, "customer"))
        self.assertIn("Hello", msg.body)
        rows = self.Test.omni_test_messages(conv.id)
        self.assertEqual([(r["author"], r["notes"]) for r in rows], [("customer", [])])

    def test_reply_is_not_sent_outside(self):
        conv = self.start()
        message = self.env["omnichannel.message.service"].create_outbound(conv, "Hi there", sender_type="bot")
        self.assertEqual(message.state, "sent")
        self.assertEqual(self.Test.omni_test_messages(conv.id)[-1]["author"], "bot")

    def test_messages_carry_their_time(self):
        """The chat bubbles show when each message was written."""
        conv = self.start()
        self.Test.omni_test_send(conv.id, "Hello")
        row = self.Test.omni_test_messages(conv.id)[-1]
        self.assertEqual(row["at"], fields.Datetime.to_string(conv.omni_message_ids[-1].create_date))

    def test_test_conversation_not_in_queue(self):
        before = self.env["omnichannel.conversation"].with_user(self.manager).omni_menu_counters()
        conv = self.start()
        self.Test.omni_test_send(conv.id, "Hello")
        after = self.env["omnichannel.conversation"].with_user(self.manager).omni_menu_counters()
        self.assertEqual(after, before)
        queue = self.env["omnichannel.conversation"].search([("operator_id", "=", False)])
        self.assertNotIn(conv, queue)  # the tester is its operator: never in the unassigned queue
        for xmlid in ("action_conversation_my", "action_conversation_all"):
            self.assertIn("search_default_not_test", self.env.ref(f"ewin_omnichannel_core.{xmlid}").context)

    def test_other_user_cannot_read_my_test(self):
        conv = self.start()
        other = new_test_user(self.env, login="omni_test_other",
                              groups="base.group_user,ewin_omnichannel_core.group_omni_manager")
        with self.assertRaises(AccessError):
            self.env["omnichannel.test"].with_user(other).omni_test_messages(conv.id)
        with self.assertRaises(AccessError):
            self.env["omnichannel.test"].with_user(other).omni_test_send(conv.id, "x")

    def test_operator_without_manager_cannot_start(self):
        operator = new_test_user(self.env, login="omni_test_operator",
                                 groups="base.group_user,ewin_omnichannel_core.group_omni_operator")
        with self.assertRaises(AccessError):
            self.env["omnichannel.test"].with_user(operator).omni_test_start({})


@tagged("post_install", "-at_install")
class TestTestChatWindow(OmnichannelCase):
    def test_window_action_and_menu_for_managers(self):
        action = self.env.ref("ewin_omnichannel_core.action_test_chat")
        self.assertEqual((action.tag, action.target), ("ewin_omnichannel_core.test_chat", "new"))
        menu = self.env.ref("ewin_omnichannel_core.menu_omni_test_chat")
        self.assertEqual(menu.group_ids, self.env.ref("ewin_omnichannel_core.group_omni_manager"))
