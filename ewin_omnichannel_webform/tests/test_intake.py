from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged

from .common import FormCase


@tagged("post_install", "-at_install")
class TestFormIntake(FormCase):
    """What a request of a form leaves in the Inbox."""

    def test_the_message_lists_every_field(self):
        message = self.intake({
            "name": "Anna", "email": "anna@mail.com", "phone": "+34 600", "message": "Line one\nLine two",
            "Budget": "5000", "page": "https://example.com/contact"}, files=["brief.pdf"])
        self.assertEqual(message.body, (
            "<p>Line one<br>Line two<br><br>Phone: +34 600<br>Budget: 5000<br>Page: https://example.com/contact<br>"
            "File: brief.pdf (stayed on the website)</p>"))
        self.assertFalse(message.external_message_id)  # not a letter: the first reply is not a "Re:"

    def test_a_repeat_without_a_number_is_known_for_ten_minutes(self):
        data = {"email": "a@b.co", "message": "Hi"}
        first = self.intake(data)
        event = self.env["omnichannel.event"].search([("account_id", "=", self.account.id)])
        event.received_at = fields.Datetime.now() - timedelta(minutes=5)
        self.assertFalse(self.intake(data))
        event.write({"received_at": fields.Datetime.now() - timedelta(minutes=11),
                     "external_event_id": event.external_event_id[:-3] + "000"})
        second = self.intake(data)
        self.assertTrue(second)
        self.assertEqual(first.conversation_id, second.conversation_id)

    def test_one_address_is_one_conversation(self):
        conv = self.request({"email": "a@b.co", "message": "Hi"})
        conv.action_close()
        self.assertEqual(self.request({"email": "A@B.co", "message": "Again"}), conv)
        self.assertNotEqual(conv.state, "closed")

    def test_a_known_customer_of_the_mailbox_is_recognized(self):
        partner = self.env["res.partner"].create({"name": "Anna Known", "email": "anna@mail.com", "phone": "111"})
        self.env["omnichannel.identity"].create({
            "account_id": self.mailbox.id, "external_id": "anna@mail.com", "partner_id": partner.id})
        conv = self.request({"name": "A.", "email": "anna@mail.com", "phone": "222", "message": "Hi"})
        self.assertEqual(conv.partner_id, partner)
        self.assertEqual((partner.name, partner.phone), ("Anna Known", "111"))

    def test_a_customer_of_the_form_is_recognized_by_the_mailbox(self):
        conv = self.request({"name": "Anna", "email": "anna@mail.com", "message": "Hi"})
        partner = self.env["omnichannel.identity.service"].ensure_partner(conv.identity_id, True)
        letter = self.env["omnichannel.identity"].create(
            {"account_id": self.mailbox.id, "external_id": "anna@mail.com"})
        self.assertEqual(self.env["omnichannel.identity.service"].ensure_partner(letter), partner)

    def test_the_contact_gets_what_the_form_knows(self):
        conv = self.request({"name": "Anna", "email": "anna@mail.com", "phone": "+34 600", "message": "Hi"})
        self.assertFalse(conv.partner_id)
        partner = self.env["omnichannel.identity.service"].ensure_partner(conv.identity_id, True)
        self.assertEqual((partner.name, partner.email, partner.phone), ("Anna", "anna@mail.com", "+34 600"))

    def test_a_stranger_changes_nothing_in_the_contact_of_a_customer(self):
        # anybody can type somebody else's address into a form, and our reply does not prove it
        partner = self.env["res.partner"].create({"name": "Anna Known", "email": "anna@mail.com", "lang": False})
        self.env["omnichannel.identity"].create({
            "account_id": self.mailbox.id, "external_id": "anna@mail.com", "partner_id": partner.id})
        conv = self.request({"name": "M.", "email": "anna@mail.com", "phone": "666", "lang": "en", "message": "Hi"})
        self.assertEqual(self.env["omnichannel.identity.service"].ensure_partner(conv.identity_id, True), partner)
        self.assertEqual((partner.name, partner.phone, partner.lang), ("Anna Known", False, False))
        self.assertIn("666", self.env["omnichannel.message"].search([("conversation_id", "=", conv.id)]).body)

    def test_the_contact_speaks_the_language_of_the_form(self):
        self.env["res.lang"]._activate_lang("es_ES")
        conv = self.request({"email": "anna@mail.com", "lang": "es", "message": "Hola"})
        self.assertEqual(self.env["omnichannel.identity.service"].ensure_partner(conv.identity_id, True).lang, "es_ES")
        other = self.request({"email": "ivan@mail.com", "lang": "xx", "message": "Hi"})
        self.assertTrue(self.env["omnichannel.identity.service"].ensure_partner(other.identity_id, True))

    def test_a_request_of_nobody_is_called_a_request(self):
        self.assertEqual(self.request({"message": "Hi"}).name, "Website request")

    def test_only_a_phone(self):
        conv = self.request({"phone": "+34 600-11", "message": "Call me"})
        self.assertEqual(conv.identity_id.external_id, "phone:3460011")
        self.assertEqual(conv.name, "+34 600-11")
        self.assertFalse(conv.identity_id.email)

    def test_no_contact_at_all(self):
        one = self.request({"message": "Nice site"})
        two = self.request({"message": "Nice site 2"})
        self.assertTrue(one and two)
        self.assertNotEqual(one, two)

    def test_a_later_request_without_a_name_keeps_the_name(self):
        conv = self.request({"name": "Anna", "email": "a@b.co", "message": "Hi"})
        self.request({"email": "a@b.co", "message": "Again"})
        self.assertEqual(conv.identity_id.display_name, "Anna")

    def test_the_chosen_fields_are_used(self):
        self.account.write({"form_email_field": "f7", "form_message_field": "f8"})
        message = self.intake({"email": "office@b.co", "f7": "anna@mail.com", "f8": "Hi"})
        self.assertEqual(message.conversation_id.identity_id.external_id, "anna@mail.com")
        self.assertTrue(message.body_text().startswith("Hi"))

    def test_the_last_request_is_kept_for_the_setup(self):
        self.intake({"x": "y" * 500, "email": "a@b.co", "name": "Anna"})
        last = self.account.form_last_request
        self.assertEqual((last["email"], last["name"]), ("a@b.co", "Anna"))
        self.assertEqual(last["fields"][0], ["x", "y" * 200])
        self.assertTrue(last["at"] and self.account.last_webhook_at)

    def test_a_failure_is_retried_from_the_queue(self):
        payload = {"fields": [["email", "a@b.co"], ["message", "Hi"]], "files": []}
        Routing = type(self.env["omnichannel.routing.service"])
        with patch.object(Routing, "process_event", side_effect=ValueError("boom")), self.assertRaises(ValueError):
            self.connector.parse_webhook(self.account, payload)
        job = self.env["omnichannel.job"].enqueue(
            "omnichannel.connector.webform", "parse_webhook_job", {"account_id": self.account.id, "payload": payload})
        job.run()
        self.assertEqual(job.state, "done")
        self.assertEqual(self.env["omnichannel.message"].search_count([("account_id", "=", self.account.id)]), 1)
        job.run()
        self.assertEqual(self.env["omnichannel.message"].search_count([("account_id", "=", self.account.id)]), 1)
