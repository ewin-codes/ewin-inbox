from email.message import EmailMessage
from itertools import count
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.ewin_omnichannel_email.tests.test_connector_outbound import SEND_PATH

from .common import FormCase


@tagged("post_install", "-at_install")
class TestFormReply(FormCase):
    """A request is answered by a letter, and the customer's letter comes back to the request."""

    def setUp(self):
        super().setUp()
        self.letters = count(1)

    def reply(self, conversation, **kwargs):
        """What the mail server was given for a reply to ``conversation``."""
        with patch(SEND_PATH, return_value="<out@us.com>") as send:
            message = self.env["omnichannel.message.service"].create_outbound(conversation, "<p>Hello</p>", **kwargs)
        self.assertEqual(message.state, "sent", message.error_message)
        return send.call_args.kwargs

    def agent(self, conversation):
        """An operator who has the conversation, without any right on contacts."""
        agent = new_test_user(self.env, "form_agent", "base.group_user,ewin_omnichannel_core.group_omni_operator")
        conversation.operator_id = agent
        return agent

    def mail_from(self, address, text, in_reply_to=None, mailbox=None):
        letter = EmailMessage()
        letter["From"] = address
        letter["To"] = "box@us.com"
        letter["Subject"] = "Re: A letter"
        letter["Message-ID"] = f"<in{next(self.letters)}@mail.com>"
        if in_reply_to:
            letter["In-Reply-To"] = letter["References"] = in_reply_to
        letter.set_content(text)
        return self.env["omnichannel.connector.email"]._process_raw(mailbox or self.mailbox, letter.as_bytes())

    def subject(self, lang):
        return self.account._email_subject(
            self.request({"email": f"{lang or 'none'}@mail.com".replace("/", ""), "message": "Hi", "lang": lang}))

    def test_the_first_answer_is_a_letter_of_its_own(self):
        kwargs = self.reply(self.request({"email": "anna@mail.com", "message": "Hi", "lang": "es"}))
        self.assertEqual((kwargs["to_addr"], kwargs["from_addr"]), ("anna@mail.com", "box@us.com"))
        self.assertEqual(kwargs["subject"], "Su solicitud en example.com")
        self.assertFalse(kwargs["in_reply_to"])
        self.assertFalse(kwargs["references"])
        self.assertIn("Hi", kwargs["html_body"])  # the request is quoted

    def test_the_subject_speaks_the_language_of_the_request(self):
        self.env.company.partner_id.lang = "en_US"
        self.assertEqual(self.subject("es-MX"), "Su solicitud en example.com")
        self.assertEqual(self.subject("pt"), "Sua solicitação em example.com")
        for lang in ("", "en", "xx", "../../es"):
            self.assertEqual(self.subject(lang), "Your request on example.com", lang)

    def test_a_subject_of_our_own(self):
        self.account.form_reply_subject = "Hello from us"
        self.assertEqual(self.subject("es"), "Hello from us")

    def test_the_customers_answer_comes_back_here(self):
        self.mail_from("anna@mail.com", "An older letter")  # her own email conversation exists
        conv = self.request({"email": "anna@mail.com", "message": "Hi"})
        sent = self.reply(conv)
        message = self.mail_from("anna@mail.com", "Thanks", in_reply_to=sent["message_id"])
        self.assertEqual(message.conversation_id, conv)
        self.assertEqual(message.author_partner_id, conv.partner_id)
        self.assertEqual(self.env["res.partner"].search_count([("email", "=", "anna@mail.com")]), 1)

    def test_the_next_answer_goes_on_with_the_thread(self):
        conv = self.request({"email": "anna@mail.com", "message": "Hi"})
        first = self.reply(conv)
        letter = self.mail_from("anna@mail.com", "Thanks", in_reply_to=first["message_id"])
        second = self.reply(conv)
        self.assertEqual(second["subject"], "Re: " + first["subject"])
        self.assertEqual(second["in_reply_to"], letter.external_message_id)
        self.assertEqual(second["references"], f"{first['message_id']} {letter.external_message_id}")

    def test_an_answer_opens_a_closed_request(self):
        conv = self.request({"email": "anna@mail.com", "message": "Hi"})
        sent = self.reply(conv)
        conv.action_close()
        self.assertEqual(self.mail_from("anna@mail.com", "Thanks", sent["message_id"]).conversation_id, conv)
        self.assertNotEqual(conv.state, "closed")

    def test_a_letter_to_another_mailbox_stays_there(self):
        sent = self.reply(self.request({"email": "anna@mail.com", "message": "Hi"}))
        other = self.mailbox.copy({"name": "Other", "email_address": "other@us.com"})
        message = self.mail_from("anna@mail.com", "Thanks", sent["message_id"], mailbox=other)
        self.assertEqual(message.account_id, other)

    def test_a_new_letter_is_an_email_conversation(self):
        conv = self.request({"email": "anna@mail.com", "message": "Hi"})
        self.assertNotEqual(self.mail_from("anna@mail.com", "Another matter").conversation_id, conv)

    def test_the_first_answer_makes_the_contact_and_a_note_does_not(self):
        conv = self.request({"email": "anna@mail.com", "name": "Anna", "message": "Hi"})
        self.env["omnichannel.message.service"].create_outbound(conv, "<p>Bot?</p>", is_internal=True)
        self.assertFalse(conv.partner_id)
        self.reply(conv)
        self.assertEqual((conv.partner_id.name, conv.partner_id.email), ("Anna", "anna@mail.com"))

    def test_an_answer_written_in_discuss_makes_the_contact_too(self):
        conv = self.request({"email": "anna@mail.com", "name": "Anna", "message": "Hi"})
        agent = self.agent(conv)
        with patch(SEND_PATH, return_value="<out@us.com>") as send:
            conv._ensure_discuss_channel().with_user(agent).message_post(
                body="Hello", message_type="comment", subtype_xmlid="mail.mt_comment")
        self.assertEqual(send.call_args.kwargs["to_addr"], "anna@mail.com")
        self.assertEqual(conv.partner_id.name, "Anna")

    def test_an_agent_without_rights_on_contacts_can_answer(self):
        conv = self.request({"email": "anna@mail.com", "name": "Anna", "message": "Hi"})
        agent = self.agent(conv)
        with patch(SEND_PATH, return_value="<out@us.com>") as send:
            message = self.env["omnichannel.message.service"].with_user(agent).create_outbound(
                conv.with_user(agent), "<p>Hello</p>")
        self.assertTrue(send.called, message.error_message)
        self.assertEqual(conv.partner_id.email, "anna@mail.com")

    def test_the_contact_an_agent_chose_stays(self):
        partner = self.env["res.partner"].create({"name": "Anna Known", "email": "other@mail.com"})
        conv = self.request({"email": "anna@mail.com", "phone": "222", "message": "Hi"})
        conv.partner_id = partner
        self.reply(conv)
        self.assertEqual((conv.partner_id, partner.email, partner.phone), (partner, "other@mail.com", False))

    def test_the_reply_tab_says_that_the_answer_is_an_email(self):
        email = self.env.ref("ewin_omnichannel_email.channel_email").name
        conv = self.request({"email": "a@b.co", "message": "Hi"})
        self.assertEqual(conv.reply_channel_name, email)

    def test_a_request_without_an_email_takes_no_reply(self):
        conv = self.request({"phone": "+34 600", "message": "Call me"})
        self.assertEqual(conv.reply_blocked, "No email in this request")
        with self.assertRaises(UserError), self.cr.savepoint():
            self.env["omnichannel.message.service"].create_outbound(conv, "<p>Hello</p>")
        self.assertFalse(conv.partner_id)
        self.assertFalse(self.request({"email": "a@b.co", "message": "Hi"}).reply_blocked)

    def test_a_mailbox_that_cannot_send_fails_the_message(self):
        for number, break_it in enumerate((
                self.mailbox.action_disable,
                lambda: self.mailbox.write({"state": "connected", "active": False}),
                lambda: self.account.write({"form_mailbox_id": False}))):
            break_it()
            conv = self.request({"email": f"anna{number}@mail.com", "message": "Hi"})
            with patch(SEND_PATH) as send:
                message = self.env["omnichannel.message.service"].create_outbound(conv, "<p>Hello</p>")
            self.assertFalse(send.called)
            self.assertEqual(message.state, "failed")
            self.assertIn("mailbox", message.error_message)

    def test_the_composer_shows_the_signature_and_the_quote_of_the_mailbox(self):
        self.mailbox.email_signature = "<p>Team Box</p>"
        conv = self.request({"email": "anna@mail.com", "message": "How much?"})
        self.assertIn("Team Box", self.connector.composer_signature(conv))
        self.assertIn("How much?", self.connector.composer_quote(conv))
        self.account.form_mailbox_id = False
        self.assertFalse(self.connector.composer_signature(conv))
        self.assertFalse(self.connector.composer_quote(conv))
