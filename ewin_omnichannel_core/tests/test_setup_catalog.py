from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSetupCatalog(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Catalog = cls.env["omnichannel.setup.channel"]
        cls.telegram = cls.env["omnichannel.channel"].search([("code", "=", "telegram")], limit=1) or \
            cls.env["omnichannel.channel"].create({"name": "Telegram", "code": "telegram"})

    def test_the_catalog_lists_nine_channels_in_order(self):
        self.assertEqual(self.Catalog.search([]).mapped("code"), [
            "telegram", "email", "livechat", "whatsapp", "messenger", "instagram",
            "viber", "telegram_personal", "whatsapp_personal"])

    def test_module_state_follows_the_module(self):
        card = self.env.ref("ewin_omnichannel_core.setup_channel_telegram")
        card.module_name = "ewin_omnichannel_core"
        self.assertEqual(card.module_state, "installed")
        card.module_name = "ewin_no_such_module"
        self.assertEqual(card.module_state, "missing")
        uninstalled = self.env["ir.module.module"].search([("state", "=", "uninstalled")], limit=1)
        card.module_name = uninstalled.name
        self.assertEqual(card.module_state, "installable")
        uninstalled.state = "uninstallable"
        card.invalidate_recordset()
        self.assertEqual(card.module_state, "missing")
        self.assertEqual(self.env.ref("ewin_omnichannel_core.setup_channel_telegram_personal").module_state, "none")

    def test_connected_count_counts_this_companys_connected_accounts(self):
        Account = self.env["omnichannel.account"]
        other = self.env["res.company"].create({"name": "Other"})
        Account.create({"name": "A", "channel_id": self.telegram.id, "state": "connected"})
        Account.create({"name": "B", "channel_id": self.telegram.id, "state": "draft"})
        Account.create({"name": "C", "channel_id": self.telegram.id, "state": "connected", "company_id": other.id})
        before = Account.search_count([("channel_code", "=", "telegram"), ("state", "=", "connected"),
                                       ("company_id", "=", self.env.company.id)])
        card = self.env.ref("ewin_omnichannel_core.setup_channel_telegram")
        card.invalidate_recordset()
        self.assertEqual(card.connected_count, before)
        self.assertGreaterEqual(before, 1)

    def test_a_personal_card_shows_the_logo_of_its_messenger(self):
        self.assertEqual(self.env.ref("ewin_omnichannel_core.setup_channel_whatsapp_personal").image_url,
                         "/ewin_omnichannel_core/static/src/img/channel_whatsapp.png")
        self.assertEqual(self.env.ref("ewin_omnichannel_core.setup_channel_email").image_url,
                         "/ewin_omnichannel_core/static/src/img/channel_email.png")

    def _public(self, url):
        self.env["ir.config_parameter"].sudo().set_param("web.base.url", url)
        return self.env["omnichannel.account"]._omni_public_url()

    def test_private_addresses_are_not_public(self):
        for url in ("http://localhost:8069", "http://127.0.0.1:8069", "http://192.168.1.5", "http://10.0.0.2",
                    "http://172.20.0.3", "http://odoo.local", "http://odoo", "http://shop.localhost",
                    "http://169.254.1.1", "http://[::1]:8069"):
            self.assertFalse(self._public(url), url)

    def test_internet_address_is_public(self):
        for url in ("https://odoo.example.com", "http://65.109.224.44", "https://demo.ewin.codes:8443"):
            self.assertTrue(self._public(url), url)
