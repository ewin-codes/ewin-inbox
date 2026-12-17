from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from ..services.email_client import EmailError

CLIENT = "odoo.addons.ewin_omnichannel_email.services.email_client.EmailClient"


@tagged("post_install", "-at_install")
class TestSetupWizardEmail(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["omnichannel.account"].search([("channel_code", "=", "email"), ("state", "!=", "connected")]).unlink()

    def _wizard(self):
        Wizard = self.env["omnichannel.setup.wizard"]
        return Wizard.browse(Wizard.action_start(["email"]))

    def _names(self, state):
        return [field["name"] for field in state["channel"]["fields"]]

    def test_the_step_starts_with_address_and_password_and_no_draft(self):
        wizard = self._wizard()
        state = wizard.wizard_state()
        self.assertEqual(self._names(state), ["address", "password", "from_name"])
        self.assertFalse(wizard.account_id)

    def test_a_gmail_address_fills_the_servers(self):
        wizard = self._wizard()
        state = wizard.wizard_write({"fields": {"address": "anna@googlemail.com", "password": ""}})
        account = wizard.account_id
        self.assertEqual((account.email_imap_host, account.email_imap_port), ("imap.gmail.com", 993))
        self.assertEqual((account.email_smtp_host, account.email_smtp_port, account.email_smtp_security),
                         ("smtp.gmail.com", 587, "starttls"))
        self.assertEqual(self._names(state), ["address", "password", "from_name"])
        self.assertIn("app password", state["channel"]["instructions"][0]["title"])
        self.assertEqual(state["channel"]["instructions"][0]["url"], "https://myaccount.google.com/apppasswords")

    def test_an_unknown_domain_shows_the_server_fields(self):
        wizard = self._wizard()
        state = wizard.wizard_write({"fields": {"address": "anna@example.org", "password": ""}})
        self.assertEqual(self._names(state),
                         ["address", "password", "from_name", "imap_host", "imap_port", "smtp_host", "smtp_port", "smtp_security"])
        state = wizard.wizard_write({"fields": {"address": "anna@example.org", "imap_host": "mail.example.org",
                                                "imap_port": "993", "smtp_host": "mail.example.org",
                                                "smtp_port": "465", "smtp_security": "ssl"}})
        account = wizard.account_id
        self.assertEqual((account.email_imap_host, account.email_smtp_port, account.email_smtp_security),
                         ("mail.example.org", 465, "ssl"))

    def test_a_good_login_connects_the_mailbox_and_never_sends_the_password_back(self):
        wizard = self._wizard()
        with patch(f"{CLIENT}.connect_imap"), patch(f"{CLIENT}.check_smtp"), patch(f"{CLIENT}.logout"):
            wizard.wizard_write({"fields": {"address": "anna@googlemail.com", "password": "typed-app-pass"}})
            account = wizard.account_id
            state = wizard.action_check()
        self.assertEqual(account.state, "connected")
        self.assertEqual(state["step"], "done")
        self.assertIn("anna@googlemail.com", state["done"][0]["hint"])
        self.assertNotIn("typed-app-pass", str(state))

    def test_a_refused_login_is_said_plainly_without_the_password(self):
        wizard = self._wizard()
        with patch(f"{CLIENT}.connect_imap", side_effect=EmailError("IMAP login refused: AUTHENTICATIONFAILED")), \
                patch(f"{CLIENT}.check_smtp"), patch(f"{CLIENT}.logout"):
            wizard.wizard_write({"fields": {"address": "anna@company.example", "password": "typed-app-pass",
                                            "imap_host": "mail.company.example",
                                            "smtp_host": "mail.company.example"}})
            state = wizard.action_check()
        self.assertFalse(state["check_ok"])
        self.assertIn("The mail server did not take the address and password", state["check_message"])
        self.assertNotIn("AUTHENTICATIONFAILED", state["check_message"])
        self.assertIn("Microsoft 365", state["check_message"])
        self.assertNotIn("typed-app-pass", state["check_message"])

    def test_a_microsoft_address_is_not_tried(self):
        wizard = self._wizard()
        with patch(f"{CLIENT}.connect_imap") as connect_imap:
            state = wizard.wizard_write({"fields": {"address": "anna@outlook.com", "password": "x"}})
            self.assertIn("Microsoft 365", state["channel"]["notes"][0]["text"])
            state = wizard.action_check()
        self.assertFalse(connect_imap.called)
        self.assertNotEqual(wizard.account_id.state, "connected")
        self.assertEqual(state["check_message"],
                         "Outlook and Microsoft 365 mailboxes are not supported yet; write to us: info@ewin.codes")

    def test_a_microsoft_address_makes_no_draft_and_keeps_no_password(self):
        wizard = self._wizard()
        state = wizard.wizard_write({"fields": {"address": "anna@outlook.com", "password": "typed-app-pass"}})
        self.assertFalse(wizard.account_id)
        self.assertFalse(self.env["omnichannel.account"].search([("email_address", "=", "anna@outlook.com")]))
        address = next(field for field in state["channel"]["fields"] if field["name"] == "address")
        self.assertEqual(address["value"], "anna@outlook.com")
        self.assertNotIn("typed-app-pass", str(state))

    def test_no_address_asks_for_one(self):
        state = self._wizard().action_check()
        self.assertEqual(state["check_message"], "Type the mailbox address")

    def test_a_draft_left_before_is_continued(self):
        first = self._wizard()
        first.wizard_write({"fields": {"address": "anna@googlemail.com", "password": "typed-app-pass"}})
        again = self._wizard()
        self.assertEqual(again.account_id, first.account_id)
        password = next(f for f in again.wizard_state()["channel"]["fields"] if f["name"] == "password")
        self.assertEqual((password["value"], password["saved"]), ("", True))

    def test_a_refused_password_of_a_known_provider_asks_for_an_app_password(self):
        wizard = self._wizard()
        refused = EmailError("IMAP login refused: b'[AUTHENTICATIONFAILED] Invalid credentials (Failure)'")
        with patch(f"{CLIENT}.connect_imap", side_effect=refused), \
                patch(f"{CLIENT}.check_smtp"), patch(f"{CLIENT}.logout"):
            wizard.wizard_write({"fields": {"address": "anna@googlemail.com", "password": "typed-app-pass"}})
            state = wizard.action_check()
        self.assertEqual(state["check_message"],
                         "Gmail did not take the password: it needs an app password, not your usual one")
        self.assertIn("AUTHENTICATIONFAILED", wizard.line_ids.account_id.last_error)

    def test_an_unreachable_server_is_not_called_a_refused_password(self):
        wizard = self._wizard()
        down = EmailError("cannot reach the IMAP server ([Errno -2] Name or service not known)")
        with patch(f"{CLIENT}.connect_imap", side_effect=down), \
                patch(f"{CLIENT}.check_smtp"), patch(f"{CLIENT}.logout"):
            wizard.wizard_write({"fields": {"address": "anna@googlemail.com", "password": "typed-app-pass"}})
            state = wizard.action_check()
        self.assertNotIn("did not take", state["check_message"])
        self.assertIn("cannot reach the IMAP server", state["check_message"])

    def test_the_sender_name_is_typed_here_and_the_company_is_the_default(self):
        self.env.company.name = "Acme Homes"
        wizard = self._wizard()
        field = wizard.wizard_state()["channel"]["fields"][2]
        self.assertEqual((field["name"], field["value"], field["placeholder"]), ("from_name", "", "Acme Homes"))
        self.assertFalse(field.get("required"))
        wizard.wizard_write({"fields": {"address": "anna@googlemail.com", "from_name": " Acme Support "}})
        self.assertEqual(wizard.account_id._email_sender()[0], "Acme Support")
        wizard.wizard_write({"fields": {"address": "anna@googlemail.com", "from_name": ""}})
        self.assertEqual(wizard.account_id._email_sender()[0], "Acme Homes")
