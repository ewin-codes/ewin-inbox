from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSetupWizard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Wizard = cls.env["omnichannel.setup.wizard"]
        Channel = cls.env["omnichannel.channel"]
        for code, name in (("telegram", "Telegram"), ("livechat", "Live Chat")):
            if not Channel.search([("code", "=", code)]):
                Channel.create({"name": name, "code": code})
        # the catalog cards of telegram and live chat point at a module that is installed in any test database
        for code in ("telegram", "livechat"):
            cls.env.ref(f"ewin_omnichannel_core.setup_channel_{code}").module_name = "ewin_omnichannel_core"
        cls.inbox_admin = new_test_user(cls.env, "inbox_admin", groups="base.group_user,ewin_omnichannel_core.group_omni_admin")
        cls.operator = new_test_user(cls.env, "inbox_operator", groups="base.group_user,ewin_omnichannel_core.group_omni_operator")

    def _wizard(self, codes=None, user=None):
        Wizard = self.Wizard.with_user(user) if user else self.Wizard
        return Wizard.browse(Wizard.action_start(codes))

    def _connects(self, ok=True):
        """Stand in for a connector's check: the draft becomes connected (or fails)."""
        def check(wizard):
            wizard.account_id.state = "connected" if ok else "error"
            wizard.account_id.last_error = False if ok else "The token did not work"
        return check

    def _uninstalled_card(self, code="viber"):
        card = self.env.ref(f"ewin_omnichannel_core.setup_channel_{code}")
        card.module_name = self.env["ir.module.module"].search([("state", "=", "uninstalled")], limit=1).name
        return card

    def test_start_lists_the_catalog(self):
        state = self._wizard().wizard_state()
        self.assertEqual(len(state["cards"]), 10)
        self.assertEqual((state["step"], state["current"]), ("channels", 0))

    def test_start_with_an_installed_channel_goes_to_its_step(self):
        state = self._wizard(codes=["telegram"]).wizard_state()
        self.assertEqual((state["step"], state["channel"]["code"]), ("channel", "telegram"))
        self.assertEqual(state["steps"], ["Channels", "Telegram", "Done"])
        self.assertEqual(state["current"], 1)

    def test_entering_a_channel_step_makes_a_draft_connection(self):
        wizard = self._wizard(codes=["telegram"])
        self.assertEqual((wizard.account_id.state, wizard.account_id.channel_code), ("draft", "telegram"))

    def test_write_selects_and_next_walks_the_channels_in_catalog_order(self):
        wizard = self._wizard()
        wizard.wizard_write({"selected": ["livechat", "telegram"]})
        self.assertEqual(wizard.action_next()["channel"]["code"], "telegram")
        cls = type(self.Wizard)
        with patch.object(cls, "_omni_setup_check_telegram", self._connects(), create=True), \
                patch.object(cls, "_omni_setup_check_livechat", self._connects(), create=True):
            self.assertEqual(wizard.action_check()["channel"]["code"], "livechat")
            state = wizard.action_check()
        self.assertEqual((state["step"], state["current"]), ("done", len(state["steps"])))
        self.assertEqual(len(state["done"]), 2)

    def test_a_failed_check_stays_on_the_step(self):
        wizard = self._wizard(codes=["telegram"])
        with patch.object(type(self.Wizard), "_omni_setup_check_telegram", self._connects(ok=False), create=True):
            state = wizard.action_check()
        self.assertEqual((state["step"], state["channel"]["code"]), ("channel", "telegram"))
        self.assertEqual((state["check_ok"], state["check_message"]), (False, "The token did not work"))

    def test_back_from_the_first_channel_returns_to_the_cards(self):
        wizard = self._wizard(codes=["telegram"])
        self.assertEqual(wizard.action_back()["step"], "channels")

    def test_next_without_a_channel_says_so(self):
        with self.assertRaises(UserError):
            self._wizard().action_next()

    def test_a_contact_card_cannot_be_selected(self):
        wizard = self._wizard()
        state = wizard.wizard_write({"selected": ["telegram_personal"]})
        self.assertFalse([card for card in state["cards"] if card["selected"]])

    def test_write_ignores_unknown_keys(self):
        wizard = self._wizard()
        wizard.wizard_write({"step": "done", "check_ok": True})
        self.assertEqual((wizard.step, wizard.check_ok), ("channels", False))

    def test_a_channel_not_installed_is_not_selected_by_an_inbox_admin(self):
        self._uninstalled_card()
        wizard = self._wizard(user=self.inbox_admin)
        state = wizard.wizard_write({"selected": ["viber"]})
        self.assertFalse(state["can_install"])
        self.assertFalse([card for card in state["cards"] if card["selected"]])

    def test_install_needs_the_system_group(self):
        self._uninstalled_card()
        wizard = self._wizard(user=self.inbox_admin)
        with self.assertRaises(AccessError):
            wizard.action_install()

    def test_a_channel_not_installed_goes_through_the_install_step(self):
        self._uninstalled_card()
        wizard = self._wizard(codes=["viber", "telegram"])
        state = wizard.wizard_state()
        self.assertEqual(state["step"], "install")
        self.assertEqual(state["steps"], ["Channels", "Install", "Telegram", "Viber", "Done"])
        self.assertEqual([row["name"] for row in state["install"]], ["Viber"])

    def test_install_installs_the_installable_and_asks_for_a_reload(self):
        card = self._uninstalled_card()
        wizard = self._wizard(codes=["viber", "telegram"])
        Module = type(self.env["ir.module.module"])
        with patch.object(Module, "button_immediate_install", autospec=True) as install:
            result = wizard.action_install()
        self.assertEqual(install.call_args[0][0].mapped("name"), [card.module_name])
        self.assertEqual(result, {"reload": True, "codes": ["telegram", "viber"]})

    def test_reopening_continues_the_draft_instead_of_copying_it(self):
        account = self._wizard(codes=["telegram"]).account_id
        self.assertEqual(self._wizard(codes=["telegram"]).account_id, account)

    def test_reopening_continues_a_connection_whose_check_failed(self):
        wizard = self._wizard(codes=["telegram"])
        with patch.object(type(self.Wizard), "_omni_setup_check_telegram", self._connects(ok=False), create=True):
            wizard.action_check()
        self.assertEqual(wizard.account_id.state, "error")
        self.assertEqual(self._wizard(codes=["telegram"]).account_id, wizard.account_id)

    def test_a_broken_connection_made_elsewhere_is_left_alone(self):
        broken = self.env["omnichannel.account"].create({
            "name": "Old bot", "state": "error",
            "channel_id": self.env["omnichannel.channel"].search([("code", "=", "telegram")]).id})
        self.assertNotEqual(self._wizard(codes=["telegram"]).account_id, broken)

    def test_a_connected_channel_gets_another_connection(self):
        first = self._wizard(codes=["telegram"]).account_id
        first.state = "connected"
        self.assertNotEqual(self._wizard(codes=["telegram"]).account_id, first)

    def test_a_draft_of_another_company_is_not_picked_up(self):
        other = self.env["res.company"].create({"name": "Other"})
        theirs = self.env["omnichannel.account"].create({
            "name": "Theirs", "company_id": other.id,
            "channel_id": self.env["omnichannel.channel"].search([("code", "=", "telegram")]).id})
        self.assertNotEqual(self._wizard(codes=["telegram"]).account_id, theirs)

    def test_an_operator_cannot_start_the_wizard(self):
        with self.assertRaises(AccessError):
            self._wizard(user=self.operator)

    def test_an_inbox_admin_walks_the_wizard(self):
        state = self._wizard(codes=["telegram"], user=self.inbox_admin).wizard_state()
        self.assertEqual(state["channel"]["code"], "telegram")

    def test_a_step_does_not_repeat_the_text_of_the_card(self):
        self.assertEqual(self._wizard(codes=["telegram"])._omni_setup_step_default()["lead"],
                         "Answer customers right in Odoo.")

    def test_a_step_warns_when_odoo_is_not_reachable(self):
        self.env["ir.config_parameter"].sudo().set_param("web.base.url", "http://localhost:8069")
        wizard = self._wizard(codes=["telegram"])
        with patch.object(type(self.Wizard), "_omni_setup_step_telegram",
                          lambda self: {"needs_public_url": True}, create=True):
            notes = wizard.wizard_state()["channel"]["notes"]
        self.assertEqual(notes[0]["title"], "Odoo is not reachable from the internet")
        self.assertIn("You can set up the connection now", notes[0]["text"])
        self.assertEqual(notes[0]["help"], "public_url")

    def test_the_install_step_names_the_apps_that_come_along(self):
        card = self.env.ref("ewin_omnichannel_core.setup_channel_viber")
        card.module_name = "mrp_account"  # needs Manufacturing and Inventory, not installed in a test database
        wizard = self._wizard()
        wizard.wizard_write({"selected": ["viber"]})
        row = wizard.action_next()["install"][0]
        self.assertIn("Manufacturing", row["apps"])
        self.assertIn("Inventory", row["apps"])

    def test_the_install_step_names_no_apps_when_none_come_along(self):
        card = self.env.ref("ewin_omnichannel_core.setup_channel_viber")
        card.module_name = "mrp"
        self.env["ir.module.module"].search([("name", "in", ("stock", "mrp"))]).filtered(
            lambda module: module.name == "stock").state = "installed"
        wizard = self._wizard()
        wizard.wizard_write({"selected": ["viber"]})
        self.assertEqual(wizard.action_next()["install"][0]["apps"], "")

    def test_the_menu_opens_the_client_action(self):
        action = self.env.ref("ewin_omnichannel_core.action_setup_wizard")
        self.assertEqual((action._name, action.tag, action.target),
                         ("ir.actions.client", "ewin_omnichannel_core.setup_wizard", "new"))

    def _finish(self, codes, public_url):
        """Pass the given channels with checks that connect; only Telegram says it needs webhooks."""
        self.env["ir.config_parameter"].sudo().set_param("web.base.url", public_url)
        wizard = self._wizard(codes=codes)
        cls = type(self.Wizard)
        with patch.object(cls, "_omni_setup_check_telegram", self._connects(), create=True), \
                patch.object(cls, "_omni_setup_check_livechat", self._connects(), create=True), \
                patch.object(cls, "_omni_setup_step_telegram", lambda self: {"needs_public_url": True}, create=True), \
                patch.object(cls, "_omni_setup_step_livechat", lambda self: {"needs_public_url": False}, create=True):
            for _code in codes:
                state = wizard.action_check()
        return wizard, state

    def test_done_lists_each_connection_with_how_to_try_it(self):
        wizard, state = self._finish(["telegram", "livechat"], "http://localhost:8069")
        self.assertEqual(len(state["done"]), 2)
        accounts = wizard.line_ids.account_id
        self.assertEqual([row["name"] for row in state["done"]], accounts.mapped("name"))
        self.assertTrue(all(row["hint"] for row in state["done"]))
        telegram = accounts.filtered(lambda account: account.channel_code == "telegram")
        self.assertIn(telegram._get_public_address() or telegram.name, state["done"][0]["hint"])

    def test_done_warns_about_an_unreachable_odoo_only_for_webhook_channels(self):
        _wizard, state = self._finish(["livechat"], "http://localhost:8069")
        self.assertFalse(state["done_offline"])
        _wizard, state = self._finish(["telegram"], "http://localhost:8069")
        self.assertTrue(state["done_offline"])
        _wizard, state = self._finish(["telegram"], "https://65.109.224.44")
        self.assertFalse(state["done_offline"])

    def _foreign_account(self):
        other = self.env["res.company"].create({"name": "Other company"})
        channel = self.env["omnichannel.channel"].search([("code", "=", "livechat")], limit=1)
        return self.env["omnichannel.account"].create({"name": "Their chat", "channel_id": channel.id,
                                                       "company_id": other.id, "state": "connected"})

    def test_a_line_cannot_be_pointed_at_a_connection_of_another_company(self):
        foreign = self._foreign_account()
        wizard = self._wizard(codes=["livechat"], user=self.inbox_admin)
        with self.assertRaises(AccessError):
            wizard.line_ids.write({"account_id": foreign.id})
        with self.assertRaises(AccessError):
            wizard.write({"line_ids": [(0, 0, {"setup_channel_id": wizard.line_ids[0].setup_channel_id.id,
                                               "account_id": foreign.id})]})

    def test_the_current_line_is_one_of_the_wizard(self):
        mine = self._wizard(codes=["livechat"], user=self.inbox_admin)
        theirs = self._wizard(codes=["livechat"])
        with self.assertRaises(AccessError):
            mine.write({"current_line_id": theirs.line_ids[0].id})

    def test_an_inbox_administrator_goes_through_a_channel(self):
        wizard = self._wizard(codes=["livechat"], user=self.inbox_admin)
        with patch.object(type(self.Wizard), "_omni_setup_check_livechat", self._connects(), create=True):
            state = wizard.action_check()
        self.assertEqual(state["step"], "done")
        self.assertEqual(wizard.line_ids.account_id.company_id, self.env.company)
