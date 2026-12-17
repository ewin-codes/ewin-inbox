from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import OmnichannelCrmCase


@tagged("post_install", "-at_install")
class TestAutoLead(OmnichannelCrmCase):
    """A deal for every new request: by itself when the connection says so, with the button otherwise."""

    def inbound(self, text, **user):
        return self.env["omnichannel.routing.service"].process_event(self.account, {
            "event_id": text, "external_user": {"id": "777", "name": "Bob", "email": "bob@mail.com", **user},
            "message": {"type": "text", "text": text, "attachments": []}})

    def copies(self, lead, text):
        return self._history_notes(lead).filtered(lambda note: text in (note.body or ""))

    # ---- the switch

    def test_off_by_default_and_the_button_creates_the_deal(self):
        conv = self.inbound("Hi").conversation_id
        self.assertFalse(conv.lead_id)
        conv.action_create_lead()
        self.assertTrue(conv.lead_id)

    def test_on_a_new_request_comes_with_its_deal(self):
        self.account.create_lead_auto = True
        conv = self.inbound("Hi").conversation_id
        self.assertTrue(conv.lead_id)
        self.assertFalse(conv.lead_id.user_id)
        self.assertEqual(len(self.copies(conv.lead_id, "Hi")), 1)
        self.inbound("One more thing")
        self.assertEqual(self.env["crm.lead"].search_count([("omni_conversation_ids", "in", conv.ids)]), 1)
        self.assertEqual(len(self.copies(conv.lead_id, "One more thing")), 1)

    def test_the_deal_belongs_to_the_operator_of_the_connection(self):
        self.account.write({"create_lead_auto": True, "default_user_id": self.env.user.id})
        self.assertEqual(self.inbound("Hi").conversation_id.lead_id.user_id, self.env.user)

    def test_the_deal_of_a_company_is_not_seen_from_another(self):
        company = self.env["res.company"].create({"name": "Second"})
        self.account.write({"create_lead_auto": True, "company_id": company.id, "connector_config": {"create_contacts": False}})
        conv = self.inbound("Hi").conversation_id
        self.assertEqual(conv.lead_id.company_id, company)
        salesman = self.env["res.users"].create({
            "name": "First only", "login": "first_only", "company_id": self.env.company.id,
            "company_ids": [(6, 0, self.env.company.ids)],
            "groups_id": [(4, self.env.ref("sales_team.group_sale_manager").id)]})
        Lead = self.env["crm.lead"].with_user(salesman)
        self.assertFalse(Lead.search([("id", "=", conv.lead_id.id)]))
        # the contact comes with the first reply and must not open the deal to everybody
        conv.partner_id = self.env["res.partner"].create({"name": "Bob"})
        self.assertEqual(conv.lead_id.partner_id, conv.partner_id)
        self.env.flush_all()
        self.assertEqual(conv.lead_id.company_id, company)
        self.assertFalse(Lead.search([("id", "=", conv.lead_id.id)]))

    def test_a_webhook_of_nobody_creates_the_deal(self):
        self.account.create_lead_auto = True
        public = self.env.ref("base.public_user")
        conv = self.env["omnichannel.routing.service"].with_user(public).sudo().process_event(
            self.account.with_user(public).sudo(), {
                "event_id": "1", "external_user": {"id": "777", "name": "Bob"},
                "message": {"type": "text", "text": "Hi", "attachments": []}}).conversation_id
        self.assertTrue(conv.lead_id)
        self.assertFalse(conv.lead_id.user_id)
        self.assertNotIn(public.partner_id, conv.lead_id.message_ids.author_id)

    def test_a_thank_you_after_a_lost_deal_is_no_new_deal(self):
        self.account.create_lead_auto = True
        conv = self.inbound("Hi").conversation_id
        lost = conv.lead_id
        lost.action_set_lost()
        self.inbound("Thanks anyway")
        self.assertEqual(conv.lead_id, lost)

    def test_a_new_request_after_a_won_deal_gets_its_own(self):
        self.account.create_lead_auto = True
        conv = self.inbound("Hi").conversation_id
        won = conv.lead_id
        won.action_set_won()
        conv.action_close()
        self.inbound("I need another site")
        self.assertTrue(conv.lead_id)
        self.assertNotEqual(conv.lead_id, won)
        self.assertEqual(len(self.copies(won, "Hi")), 1)  # its history stays
        self.assertFalse(self.copies(won, "another site"))

    def test_a_new_request_goes_on_with_the_open_deal(self):
        self.account.create_lead_auto = True
        conv = self.inbound("Hi").conversation_id
        lead = conv.lead_id
        conv.action_close()
        self.inbound("And one more")
        self.assertEqual(conv.lead_id, lead)

    def test_a_failed_deal_does_not_lose_the_message(self):
        self.account.create_lead_auto = True
        with patch.object(type(self.env["crm.lead"]), "create", side_effect=ValueError("no")), \
                mute_logger("odoo.addons.ewin_omnichannel_crm.models.omnichannel_conversation"):
            message = self.inbound("Hi")
        self.assertTrue(message.exists())
        self.assertFalse(message.conversation_id.lead_id)
        self.assertTrue(self.env["omnichannel.error.log"].search(
            [("account_id", "=", self.account.id), ("category", "=", "internal")]))

    def test_a_conversation_outside_the_queue_makes_no_deal(self):
        self.account.create_lead_auto = True
        Conversation = type(self.env["omnichannel.conversation"])
        with patch.object(Conversation, "_omni_queue_domain", lambda conv: [("id", "=", 0)]):
            self.assertFalse(self.inbound("A trial").conversation_id.lead_id)

    def test_the_deal_takes_the_subject_of_the_letter(self):
        self.account.create_lead_auto = True
        conv = self.inbound("Hi").conversation_id
        conv.subject = "Quote for 500 units"  # the email channel knows it after the message
        self.assertEqual(conv.lead_id.name, "Quote for 500 units")
        conv.lead_id.name = "Ours"
        conv.subject = False
        conv.subject = "Another"
        self.assertEqual(conv.lead_id.name, "Ours")

    def test_the_deal_is_named_in_the_language_of_the_company(self):
        self.env["res.lang"]._activate_lang("es_ES")
        self.account.company_id.partner_id.lang = "es_ES"
        self.account.create_lead_auto = True
        conv = self.inbound("Hi").conversation_id
        spanish = conv.with_context(lang="es_ES")._omni_lead_name()
        self.assertEqual(conv.lead_id.name, spanish)
        self.assertNotEqual(spanish, conv.with_context(lang="en_US")._omni_lead_name())
        conv.with_context(lang="en_US").subject = "Quote"
        self.assertEqual(conv.lead_id.name, "Quote")

    # ---- the button

    def test_the_button_refuses_while_the_deal_is_open(self):
        conv = self._new_conv()
        self.assertFalse(conv.lead_is_open)
        conv.action_create_lead()
        self.assertTrue(conv.lead_is_open)
        with self.assertRaises(UserError):
            conv.action_create_lead()

    def test_the_button_is_back_after_the_deal_is_closed(self):
        conv = self._new_conv()
        self._new_message(conv, body="Need 500 units")
        conv.action_create_lead()
        lost = conv.lead_id
        lost.action_set_lost()
        self.assertFalse(conv.lead_is_open)
        conv.action_create_lead()
        self.assertNotEqual(conv.lead_id, lost)
        self.assertEqual(len(self.copies(lost, "Need 500 units")), 1)
        self.assertEqual(len(self.copies(conv.lead_id, "Need 500 units")), 1)

    def test_a_link_moved_by_hand_still_takes_its_copies_along(self):
        conv = self._new_conv(lead_id=self.lead.id)
        message = self._new_message(conv, body="Wrong lead")
        self.history.mirror(message)
        self.assertEqual(len(self.copies(self.lead, "Wrong lead")), 1)
        conv.lead_id = self.env["crm.lead"].create({"name": "Right"})
        self.assertFalse(self.copies(self.lead, "Wrong lead"))

    def test_the_button_is_called_as_crm_calls_its_records(self):
        conv = self._new_conv()
        group = self.env.ref("crm.group_use_lead")
        self.env.user.groups_id = [(3, group.id)]
        self.env.ref("base.group_user").implied_ids = [(3, group.id)]
        conv.invalidate_recordset()
        self.assertFalse(conv.with_user(self.env.user).lead_is_lead)
        self.env.user.groups_id = [(4, group.id)]
        conv.invalidate_recordset()
        self.assertTrue(conv.with_user(self.env.user).lead_is_lead)

    # ---- the contact

    def test_the_contact_of_the_conversation_reaches_its_deal(self):
        conv = self._new_conv()
        conv.action_create_lead()
        self.assertFalse(conv.lead_id.partner_id)
        conv.partner_id = self.partner
        self.assertEqual(conv.lead_id.partner_id, self.partner)

    def test_the_contact_of_a_deal_is_not_replaced(self):
        other = self.env["res.partner"].create({"name": "Other"})
        self.lead.partner_id = other
        conv = self._new_conv(lead_id=self.lead.id)
        conv.partner_id = self.partner
        self.assertEqual(self.lead.partner_id, other)

    def test_a_closed_deal_gets_no_contact(self):
        conv = self._new_conv()
        conv.action_create_lead()
        conv.lead_id.action_set_lost()
        conv.partner_id = self.partner
        self.assertFalse(conv.lead_id.partner_id)
