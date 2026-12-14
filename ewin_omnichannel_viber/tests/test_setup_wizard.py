from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

CLIENT = "odoo.addons.ewin_omnichannel_viber.services.viber_api_client.ViberApiClient.get_account_info"


@tagged("post_install", "-at_install")
class TestSetupWizardViber(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["omnichannel.account"].search([("channel_code", "=", "viber"),
                                               ("state", "!=", "connected")]).unlink()

    def _wizard(self):
        Wizard = self.env["omnichannel.setup.wizard"]
        return Wizard.browse(Wizard.action_start(["viber"]))

    def _field(self, state, name):
        return next(field for field in state["channel"]["fields"] if field["name"] == name)

    def test_write_puts_the_token_into_the_connection_and_never_sends_it_back(self):
        wizard = self._wizard()
        state = wizard.wizard_write({"fields": {"viber_auth_token": "typed-secret-1"}})
        account = wizard.account_id.sudo()
        self.assertEqual(account.viber_auth_token, "typed-secret-1")
        field = self._field(state, "viber_auth_token")
        self.assertEqual((field["type"], field["value"], field["saved"]), ("secret", "", True))
        self.assertNotIn("typed-secret-1", str(state))

    def test_an_empty_field_is_named_before_the_service_is_asked(self):
        wizard = self._wizard()
        with patch(CLIENT) as call:
            state = wizard.action_check()
        call.assert_not_called()
        self.assertFalse(state["check_ok"])
        self.assertIn("Paste the bot token", state["check_message"])

    def test_the_check_connects_with_the_typed_values(self):
        wizard = self._wizard()
        wizard.wizard_write({"fields": {"viber_auth_token": "typed-secret-1"}})
        with patch(CLIENT, return_value={"name": "Acme", "uri": "acme", "id": "1"}):
            state = wizard.action_check()
        self.assertEqual(wizard.line_ids.account_id.state, "connected")
        self.assertEqual(state["step"], "done")

    def test_a_public_odoo_registers_the_webhook_after_the_check(self):
        self.env["ir.config_parameter"].sudo().set_param("web.base.url", "https://65.109.224.44")
        wizard = self._wizard()
        wizard.wizard_write({"fields": {"viber_auth_token": "typed-secret-1"}})
        register = "odoo.addons.ewin_omnichannel_viber.models.omnichannel_account.OmnichannelAccount." \
                   "action_viber_register_webhook"
        with patch(CLIENT, return_value={"name": "Acme", "uri": "acme", "id": "1"}), \
                patch(register) as registered:
            wizard.action_check()
        registered.assert_called_once()

    def test_the_step_says_viber_needs_an_application(self):
        state = self._wizard().wizard_state()
        self.assertIn("info@ewin.codes", str(state["channel"]["notes"]))
