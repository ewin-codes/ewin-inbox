from odoo.tests import TransactionCase, tagged

from odoo.addons.ewin_omnichannel_webform.tools.fields import flatten


@tagged("post_install", "-at_install")
class TestSetupWizardForm(TransactionCase):
    """The Website forms step: where the site sends its requests, with what key, and whether one has arrived."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.config_parameter"].set_param("web.base.url", "https://odoo.example.com")
        cls.Account = cls.env["omnichannel.account"]
        cls.Account.search([("channel_code", "in", ("email", "webform"))]).unlink()

    def mailbox(self, address="box@us.com"):
        return self.Account.create({
            "name": "Box", "channel_id": self.env.ref("ewin_omnichannel_email.channel_email").id,
            "email_address": address, "state": "connected"})

    def wizard(self):
        Wizard = self.env["omnichannel.setup.wizard"]
        return Wizard.browse(Wizard.action_start(["webform"]))

    def send(self, account, data):
        self.env["omnichannel.connector.webform"].parse_webhook(
            account, {"fields": [list(pair) for pair in flatten(data)], "files": []})

    def test_without_a_mailbox_email_is_connected_first(self):
        wizard = self.wizard()
        self.assertEqual(wizard.current_code, "email")
        self.assertEqual(wizard.line_ids.filtered("selected").mapped("code"), ["email", "webform"])
        state = wizard.wizard_write({})
        self.assertEqual([card["code"] for card in state["cards"] if card["selected"]], ["email", "webform"])

    def test_with_a_mailbox_only_the_form(self):
        self.mailbox()
        self.assertEqual(self.wizard().line_ids.filtered("selected").mapped("code"), ["webform"])

    def test_a_mailbox_of_another_company_does_not_count(self):
        company = self.env["res.company"].create({"name": "Other"})
        self.mailbox().company_id = company
        self.assertEqual(self.wizard().current_code, "email")

    def test_the_step_gives_the_address_and_the_key(self):
        self.mailbox()
        wizard = self.wizard()
        account = wizard.account_id
        rows = wizard.wizard_state()["channel"]["copy"]
        address = f"https://odoo.example.com/omnichannel/webhook/form/{account.webhook_uuid}"
        self.assertEqual(rows[0]["value"], address)
        self.assertEqual(rows[1]["value"], account.form_key)
        self.assertEqual(rows[-1]["value"], f"{address}?key={account.form_key}")
        for row in rows:
            self.assertEqual(account.form_key in row["value"], bool(row.get("secret")), row["label"])
        examples = [row for row in rows if "YOUR_KEY" in row["value"]]
        self.assertEqual(len(examples), 2)
        for row in examples:
            self.assertTrue(row["folded"])
            self.assertIn(address, row["value"])

    def test_the_example_sends_what_the_inbox_reads(self):
        import json
        import re
        self.mailbox()
        wizard = self.wizard()
        curl = next(row["value"] for row in wizard.wizard_state()["channel"]["copy"] if "curl" in row["value"])
        data = json.loads(re.search(r"-d '(\{.*\})'", curl, re.DOTALL)[1])
        self.send(wizard.account_id, data)
        last = wizard.account_id.form_last_request
        self.assertEqual((last["email"], last["name"]), ("anna@example.com", "Anna"))

    def test_the_only_mailbox_is_chosen(self):
        box = self.mailbox()
        wizard = self.wizard()
        field = next(f for f in wizard.wizard_state()["channel"]["fields"] if f["name"] == "mailbox")
        self.assertEqual((field["value"], len(field["options"])), (str(box.id), 1))
        wizard.wizard_write({"fields": {"website": "https://www.Example.com/contact", "mailbox": field["value"]}})
        account = wizard.account_id
        self.assertEqual((account.form_mailbox_id, account.name), (box, "www.example.com"))

    def test_only_a_connected_mailbox_of_the_list_is_taken(self):
        self.mailbox()
        stranger = self.mailbox("other@us.com")
        stranger.state = "draft"
        wizard = self.wizard()
        for value in (str(stranger.id), "nonsense", ""):
            wizard.wizard_write({"fields": {"website": "example.com", "mailbox": value}})
            self.assertFalse(wizard.account_id.form_mailbox_id)

    def test_a_name_of_our_own_stays(self):
        box = self.mailbox()
        wizard = self.wizard()
        wizard.account_id.name = "Shop"
        wizard.wizard_write({"fields": {"website": "example.com", "mailbox": str(box.id)}})
        self.assertEqual(wizard.account_id.name, "Shop")

    def check(self, wizard, **fields):
        if fields:
            wizard.wizard_write({"fields": fields})
        return wizard.action_check()

    def test_the_check_waits_for_a_request(self):
        box = self.mailbox()
        wizard = self.wizard()
        self.assertIn("Website address", self.check(wizard, website="", mailbox=str(box.id))["check_message"])
        self.assertIn("website address", self.check(wizard, website="my site")["check_message"])
        state = self.check(wizard, website="example.com")
        self.assertEqual(state["check_message"],
                         "No request has arrived yet. Send one from your form and press Check again")
        account = wizard.account_id
        self.send(account, {"email": "anna@mail.com", "message": "Hi"})
        state = self.check(wizard)
        self.assertEqual((state["step"], account.state), ("done", "connected"))
        self.assertIn("Send a request from your website", state["done"][0]["hint"])

    def test_a_request_whose_email_is_not_recognized(self):
        box = self.mailbox()
        wizard = self.wizard()
        account = wizard.account_id
        self.check(wizard, website="example.com", mailbox=str(box.id))
        self.send(account, {"field_7": "anna@mail.com", "field_8": "bob@mail.com", "note": "Hi"})
        state = self.check(wizard)
        self.assertEqual((state["step"], account.state), ("channel", "draft"))
        field = next(f for f in state["channel"]["fields"] if f["name"] == "email_field")
        self.assertEqual([option[0] for option in field["options"]], ["", "field_7", "field_8", "note", "no email"])
        self.assertIn("anna@mail.com", field["options"][1][1])
        self.assertIn("Choose the field", state["check_message"])
        state = self.check(wizard, email_field="field_7")
        self.assertEqual(account.form_email_field, "field_7")
        self.assertEqual(state["check_message"], "Send one more request and press Check")
        self.send(account, {"field_7": "carl@mail.com", "note": "Hi"})
        self.assertEqual(self.check(wizard)["step"], "done")
        self.assertEqual(account.form_last_request["email"], "carl@mail.com")

    def test_a_form_without_an_email_can_be_connected(self):
        box = self.mailbox()
        wizard = self.wizard()
        account = wizard.account_id
        self.check(wizard, website="example.com", mailbox=str(box.id))
        self.send(account, {"phone": "+34 600", "note": "Call me"})
        self.assertIn("Choose the field", self.check(wizard)["check_message"])
        state = self.check(wizard, email_field="no email")
        self.assertEqual((state["step"], account.state), ("done", "connected"))
        self.assertFalse(account.form_email_field)
        self.send(account, {"email": "anna@mail.com", "message": "Hi"})
        self.assertEqual(account.form_last_request["email"], "anna@mail.com")

    def test_without_a_mailbox_the_check_says_so(self):
        box = self.mailbox()
        wizard = self.wizard()
        box.action_disable()
        state = wizard.wizard_state()
        self.assertIn("Connect a mailbox first", state["channel"]["notes"][0]["title"])
        self.send(wizard.account_id, {"email": "anna@mail.com", "message": "Hi"})
        state = self.check(wizard, website="example.com")
        self.assertIn("Connect a mailbox first", state["check_message"])
        self.assertEqual(wizard.account_id.state, "draft")

    def test_the_wizard_goes_on_with_the_same_connection(self):
        self.mailbox()
        account = self.wizard().account_id
        key = account.form_key
        self.assertEqual(self.wizard().account_id, account)
        self.assertEqual(account.form_key, key)

    def test_the_button_of_the_connection_checks_the_mailbox(self):
        box = self.mailbox()
        account = self.Account.create({
            "name": "Site", "channel_id": self.env.ref("ewin_omnichannel_webform.channel_webform").id,
            "form_mailbox_id": box.id, "form_website": "example.com"})
        self.assertEqual(account.action_form_check_connection()["params"]["type"], "success")
        self.assertEqual(account.state, "connected")
        box.action_disable()
        self.assertEqual(account.action_form_check_connection()["params"]["type"], "danger")
        self.assertEqual(account.state, "error")
        self.assertIn("Box", account.last_error)

    def test_the_form_of_the_connection_opens(self):
        self.mailbox()
        account = self.wizard().account_id
        view = self.Account.with_user(self.env.ref("base.user_admin")).get_view(view_type="form")
        for name in ("form_website", "form_mailbox_id", "form_webhook_url", "form_key", "form_hourly_limit",
                     "form_reply_subject", "form_email_field"):
            self.assertTrue(f'name="{name}"' in view["arch"], name)
        self.assertTrue(account.form_webhook_url.endswith(account.webhook_uuid))
