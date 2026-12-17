from odoo.tests import TransactionCase, tagged

from ..hooks import keep_sender_names


@tagged("post_install", "-at_install")
class TestSenderName(TransactionCase):
    """Who a letter is from: the name of the connection is the operators' own and no customer sees it."""

    def setUp(self):
        super().setUp()
        self.env.company.name = "Acme Homes"
        self.channel = self.env.ref("ewin_omnichannel_email.channel_email")

    def _mailbox(self, name, **vals):
        return self.env["omnichannel.account"].create(
            {"name": name, "channel_id": self.channel.id, "email_address": "info@acme.com", **vals})

    def test_a_letter_is_from_the_company(self):
        self.assertEqual(self._mailbox("Email")._email_sender(), ("Acme Homes", "info@acme.com"))

    def test_a_name_of_its_own_comes_first(self):
        box = self._mailbox("Email", email_from_name="Acme Support")
        self.assertEqual(box._email_sender(), ("Acme Support", "info@acme.com"))

    def test_an_update_keeps_the_name_the_customers_already_see(self):
        """Up to 1.5 the name of the connection was the sender. One that a person chose stays; "Email", which the
        setup gave in the language of whoever ran it, does not."""
        self.env["res.lang"]._activate_lang("es_ES")
        card = self.env["omnichannel.setup.channel"].search([("code", "=", "email")])
        card.with_context(lang="es_ES").name = "Correo"
        chosen, default, translated = (self._mailbox(name) for name in ("Acme Sales", card.name, "Correo"))
        named = self._mailbox("Acme Rent", email_from_name="Rent desk")
        keep_sender_names(self.env)
        self.assertEqual(chosen.email_from_name, "Acme Sales")
        self.assertFalse(default.email_from_name)
        self.assertFalse(translated.email_from_name)
        self.assertEqual(named.email_from_name, "Rent desk")
