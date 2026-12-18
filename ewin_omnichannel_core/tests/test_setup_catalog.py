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

    def test_the_catalog_lists_eleven_channels_and_the_crm_add_on_in_order(self):
        self.assertEqual(self.Catalog.search([]).mapped("code"), [
            "telegram", "email", "webform", "livechat", "whatsapp", "messenger",
            "instagram", "viber", "telegram_personal", "whatsapp_personal", "other", "crm"])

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

    def _telegram_card(self, *states):
        """The Telegram card of a new company with a connection in each of ``states``."""
        company = self.env["res.company"].create({"name": f"Fresh {self.env['res.company'].search_count([])}"})
        self.env.user.company_ids += company
        Account = self.env["omnichannel.account"].with_company(company)
        accounts = Account.browse()
        for state in states:
            accounts += Account.create({"name": f"Bot {state}", "channel_id": self.telegram.id, "state": state,
                                        "company_id": company.id})
        card = self.env.ref("ewin_omnichannel_core.setup_channel_telegram").with_company(company)
        card.invalidate_recordset()
        return card, accounts

    def test_one_connection_opens_as_a_form(self):
        card, account = self._telegram_card("connected")
        action = card.action_open_connections()
        self.assertEqual((card.connection_count, action["res_id"], action["views"]), (1, account.id, [(False, "form")]))

    def test_several_connections_open_as_a_list_of_the_channel(self):
        card, accounts = self._telegram_card("connected", "error")
        action = card.action_open_connections()
        self.assertEqual((card.connection_count, card.connected_count, card.error_count), (2, 1, 1))
        self.assertEqual(self.env["omnichannel.account"].search(action["domain"]), accounts)

    def test_the_label_says_how_many_connections_there_are(self):
        self.assertEqual(self._telegram_card()[0].connected_label, "")
        self.assertEqual(self._telegram_card("connected")[0].connected_label, "1 connection")
        self.assertEqual(self._telegram_card("connected", "connected")[0].connected_label, "2 connections")

    def test_what_the_wizard_has_not_finished_is_not_a_connection_to_open(self):
        card, accounts = self._telegram_card("draft", "error")
        accounts[1].setup_pending = True
        card.invalidate_recordset()
        self.assertEqual((card.connection_count, card.error_count), (0, 0))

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
