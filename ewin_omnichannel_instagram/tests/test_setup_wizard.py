from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

CLIENT = "odoo.addons.ewin_omnichannel_instagram.services.instagram_api_client.InstagramApiClient.get_me"


@tagged("post_install", "-at_install")
class TestSetupWizardInstagram(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["omnichannel.account"].search([("channel_code", "=", "instagram"),
                                               ("state", "!=", "connected")]).unlink()

    def _wizard(self):
        Wizard = self.env["omnichannel.setup.wizard"]
        return Wizard.browse(Wizard.action_start(["instagram"]))

    def _field(self, state, name):
        return next(field for field in state["channel"]["fields"] if field["name"] == name)

    def test_write_puts_the_token_into_the_connection_and_never_sends_it_back(self):
        wizard = self._wizard()
        state = wizard.wizard_write({"fields": {"ig_user_id": "1784", "ig_access_token": "typed-secret-1", "ig_app_secret": "app-typed"}})
        account = wizard.account_id.sudo()
        self.assertEqual(account.ig_access_token, "typed-secret-1")
        field = self._field(state, "ig_access_token")
        self.assertEqual((field["type"], field["value"], field["saved"]), ("secret", "", True))
        self.assertNotIn("typed-secret-1", str(state))
        self.assertEqual(self._field(state, "ig_user_id")["value"], "1784")

    def test_an_empty_field_is_named_before_the_service_is_asked(self):
        wizard = self._wizard()
        wizard.wizard_write({"fields": {"ig_access_token": "typed-secret-1"}})
        with patch(CLIENT) as call:
            state = wizard.action_check()
        call.assert_not_called()
        self.assertFalse(state["check_ok"])
        self.assertIn("Instagram account ID", state["check_message"])

    def test_the_check_connects_with_the_typed_values(self):
        wizard = self._wizard()
        wizard.wizard_write({"fields": {"ig_user_id": "1784", "ig_access_token": "typed-secret-1", "ig_app_secret": "app-typed"}})
        with patch(CLIENT, return_value={"user_id": "1784", "username": "acme"}):
            state = wizard.action_check()
        self.assertEqual(wizard.line_ids.account_id.state, "connected")
        self.assertEqual(state["step"], "done")

    def test_the_verify_token_is_ready_before_meta_calls(self):
        wizard = self._wizard()
        state = wizard.wizard_state()
        account = wizard.account_id.sudo()
        values = [row["value"] for row in state["channel"]["copy"]]
        self.assertTrue(account.ig_verify_token)
        self.assertIn(account.ig_verify_token, values)
        self.assertTrue(any(value.endswith("/omnichannel/webhook/instagram/" + account.webhook_uuid) for value in values))
        self.assertTrue(state["channel"]["needs_public_url"])
