from lxml import etree

from odoo.tests import tagged
from psycopg2 import IntegrityError
from odoo.tools import mute_logger
from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestIdentity(OmnichannelCase):
    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create(
            {"name": "Bot", "channel_id": self.channel.id})

    def test_identity_unique_per_account(self):
        self.env["omnichannel.identity"].create(
            {"account_id": self.account.id, "external_id": "123"})
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"):
            self.env["omnichannel.identity"].create(
                {"account_id": self.account.id, "external_id": "123"})

    def test_identity_company_from_account(self):
        ident = self.env["omnichannel.identity"].create(
            {"account_id": self.account.id, "external_id": "123"})
        self.assertEqual(ident.company_id, self.account.company_id)

    def _identity(self, **vals):
        return self.env["omnichannel.identity"].create(
            dict({"account_id": self.account.id, "external_id": "123"}, **vals))

    def test_handle_prefers_the_email_address(self):
        ident = self._identity(
            email="lena@example.com", username="lena", phone="+380671112233")
        self.assertEqual(ident.handle, "lena@example.com")

    def test_handle_falls_back_to_the_at_username(self):
        ident = self._identity(username="lena", phone="+380671112233")
        self.assertEqual(ident.handle, "@lena")

    def test_handle_falls_back_to_the_phone_number(self):
        ident = self._identity(phone="+380671112233")
        self.assertEqual(ident.handle, "+380671112233")

    def test_an_opaque_channel_id_is_no_handle(self):
        """A chat channel's own number (visitor:12, a Messenger id) tells the operator nothing."""
        self.assertFalse(self._identity().handle)
        self.assertFalse(self._identity(external_id="visitor:4821").handle)

    def test_an_address_kept_as_the_external_id_is_the_handle(self):
        """Email identities made before the email field: their id is the address."""
        self.assertEqual(self._identity(external_id="lena@example.com").handle, "lena@example.com")

    def test_identity_service_stores_the_email_from_the_profile(self):
        ident = self.env["omnichannel.identity.service"].find_or_create(
            self.account, {"id": "lena@example.com", "name": "Lena",
                           "email": "lena@example.com"})
        self.assertEqual(ident.email, "lena@example.com")

    def test_conversation_exposes_the_identity_handle(self):
        ident = self._identity(email="lena@example.com")
        conv = self.env["omnichannel.conversation"].create(
            {"name": "Lena", "account_id": self.account.id,
             "identity_id": ident.id})
        self.assertEqual(conv.identity_handle, "lena@example.com")

    def test_the_customer_block_shows_the_whole_address(self):
        """The header may cut a long one; the block that opens under it never does."""
        arch = etree.fromstring(self.env["omnichannel.conversation"].get_view(view_type="form")["arch"])
        fields = arch.xpath("//details//group//field[@name='identity_handle']")
        self.assertEqual([field.get("widget") for field in fields], ["omni_handle"])
        self.assertEqual(fields[0].get("invisible"), "not identity_handle")
