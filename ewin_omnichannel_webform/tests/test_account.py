from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFormConnection(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Account = cls.env["omnichannel.account"]
        cls.form_channel = cls.env.ref("ewin_omnichannel_webform.channel_webform")
        cls.email_channel = cls.env.ref("ewin_omnichannel_email.channel_email")
        cls.mailbox = cls.Account.create({
            "name": "Box", "channel_id": cls.email_channel.id, "email_address": "box@us.com", "state": "connected"})
        cls.account = cls.Account.create({
            "name": "Site", "channel_id": cls.form_channel.id, "form_website": "https://Example.com/contact",
            "form_mailbox_id": cls.mailbox.id})

    def _user(self, group):
        return self.env["res.users"].create({
            "name": group, "login": f"webform_{group}",
            "groups_id": [(4, self.env.ref(f"ewin_omnichannel_core.{group}").id)]})

    def test_a_form_connection_gets_its_key(self):
        self.assertGreaterEqual(len(self.account.form_key), 40)
        self.assertFalse(self.mailbox.form_key)

    def test_a_copy_has_a_key_of_its_own(self):
        copy = self.account.copy()
        self.assertTrue(copy.form_key)
        self.assertNotEqual(copy.form_key, self.account.form_key)

    def test_a_new_key_replaces_the_old_one(self):
        old = self.account.form_key
        self.account.action_form_new_key()
        self.assertGreaterEqual(len(self.account.form_key), 40)
        self.assertNotEqual(self.account.form_key, old)

    def test_only_an_administrator_sees_and_changes_the_key(self):
        operator = self._user("group_omni_operator")
        self.env.invalidate_all()
        for field in ("form_key", "form_last_request"):
            with self.assertRaises(AccessError):
                self.account.with_user(operator).read([field])
        with self.assertRaises(AccessError):
            self.account.with_user(operator).action_form_new_key()
        admin = self._user("group_omni_admin")
        self.account.with_user(admin).action_form_new_key()
        self.assertTrue(self.account.with_user(admin).form_key)

    def test_a_request_makes_no_contact(self):
        self.assertIs(self.account.connector_config["create_contacts"], False)

    def test_the_reply_goes_from_a_mailbox_of_the_company(self):
        with self.assertRaises(ValidationError):
            self.account.form_mailbox_id = self.account
        other = self.env["res.company"].create({"name": "Other"})
        theirs = self.Account.create({
            "name": "Theirs", "channel_id": self.email_channel.id, "email_address": "x@them.com",
            "company_id": other.id})
        with self.assertRaises(ValidationError):
            self.account.form_mailbox_id = theirs

    def test_deleting_the_mailbox_keeps_the_connection(self):
        self.mailbox.unlink()
        self.assertFalse(self.account.form_mailbox_id)

    def test_the_address_is_the_website(self):
        self.assertEqual(self.account._get_public_address(), "example.com")
        self.assertEqual(self.mailbox._get_public_address(), "box@us.com")

    def test_the_limit_is_sixty_an_hour(self):
        self.assertEqual(self.account.form_hourly_limit, 60)
