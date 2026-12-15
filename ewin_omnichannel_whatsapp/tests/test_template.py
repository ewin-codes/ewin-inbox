from unittest.mock import patch

from lxml import etree

from odoo.exceptions import RedirectWarning
from odoo.tests import TransactionCase, tagged

from odoo.addons.ewin_omnichannel_whatsapp.services.whatsapp_api_client import WhatsAppApiError


@tagged("post_install", "-at_install")
class TestTemplate(TransactionCase):
    def setUp(self):
        super().setUp()
        self.channel = self.env.ref("ewin_omnichannel_whatsapp.channel_whatsapp")
        self.account = self.env["omnichannel.account"].create({
            "name": "WA", "channel_id": self.channel.id,
            "wa_phone_number_id": "PN1", "wa_access_token": "T",
            "wa_waba_id": "WABA1"})

    def _remote(self):
        return [
            {"name": "hello", "language": "en_US", "category": "UTILITY",
             "status": "APPROVED", "components": [
                 {"type": "BODY", "text": "Hi {{1}}, order {{2}} ready."}]},
            {"name": "old", "language": "en_US", "category": "MARKETING",
             "status": "APPROVED", "components": [
                 {"type": "BODY", "text": "Promo"}]},
        ]

    def test_sync_upserts_and_archives(self):
        connector = self.env["omnichannel.connector.whatsapp"]
        with patch("odoo.addons.ewin_omnichannel_whatsapp.services."
                   "whatsapp_api_client.WhatsAppApiClient.list_templates",
                   return_value=self._remote()):
            connector.sync_templates(self.account)
        tpls = self.env["omnichannel.whatsapp.template"].search([
            ("account_id", "=", self.account.id)])
        self.assertEqual(len(tpls), 2)
        hello = tpls.filtered(lambda t: t.name == "hello")
        self.assertEqual(hello.variables_count, 2)
        # second sync without 'old' archives it
        with patch("odoo.addons.ewin_omnichannel_whatsapp.services."
                   "whatsapp_api_client.WhatsAppApiClient.list_templates",
                   return_value=self._remote()[:1]):
            connector.sync_templates(self.account)
        old = self.env["omnichannel.whatsapp.template"].search([
            ("account_id", "=", self.account.id), ("name", "=", "old")])
        self.assertFalse(old.active)

    def test_build_components_fills_variables(self):
        tpl = self.env["omnichannel.whatsapp.template"].create({
            "account_id": self.account.id, "name": "hello",
            "language": "en_US", "status": "APPROVED", "variables_count": 2,
            "components": [{"type": "BODY", "text": "Hi {{1}}, order {{2}}."}]})
        comps = tpl._build_components(["Ann", "A-100"])
        body = [c for c in comps if c["type"] == "body"][0]
        self.assertEqual(body["parameters"][0]["text"], "Ann")
        self.assertEqual(body["parameters"][1]["text"], "A-100")

    def _load(self, remote=None, error=None):
        with patch("odoo.addons.ewin_omnichannel_whatsapp.services.whatsapp_api_client.WhatsAppApiClient.list_templates",
                   return_value=remote, side_effect=error) as listed:
            return self.env["omnichannel.whatsapp.template"].action_load_from_meta(), listed

    def test_one_button_loads_the_templates_of_every_connected_number(self):
        second = self.account.copy({"name": "WA 2"})
        second.wa_access_token = "T2"
        (self.account | second).write({"state": "connected"})
        answer, listed = self._load(self._remote())
        self.assertEqual(listed.call_count, 2)
        self.assertEqual(answer["params"]["type"], "success")
        self.assertIn("4", answer["params"]["message"])
        self.assertEqual(self.env["omnichannel.whatsapp.template"].search_count(
            [("account_id", "in", (self.account | second).ids)]), 4)

    def test_loading_without_a_connected_number_says_what_to_do(self):
        self.env["omnichannel.account"].search([("channel_id", "=", self.channel.id)]).write({"state": "draft"})
        with self.assertRaises(RedirectWarning):
            self._load(self._remote())

    def test_a_refusal_of_meta_is_shown(self):
        self.account.state = "connected"
        answer, _listed = self._load(error=WhatsAppApiError(190, 0, "Invalid OAuth access token"))
        self.assertEqual(answer["params"]["type"], "danger")

    def test_templates_are_made_in_meta_not_here(self):
        for view_type in ("list", "form"):
            arch = etree.fromstring(self.env["omnichannel.whatsapp.template"].get_view(False, view_type)["arch"])
            self.assertEqual((arch.get("create"), arch.get("js_class")), ("0", f"omni_config_{view_type}"))
