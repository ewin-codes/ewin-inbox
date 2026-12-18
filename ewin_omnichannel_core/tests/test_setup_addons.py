from unittest.mock import patch

from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval

from ..models import omnichannel_setup_channel


@tagged("post_install", "-at_install")
class TestSetupAddons(TransactionCase):
    """The CRM add-on comes as a download of its own: the wizard offers it under the channels."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Wizard = cls.env["omnichannel.setup.wizard"]
        cls.Module = type(cls.env["ir.module.module"])
        if not cls.env["omnichannel.channel"].search([("code", "=", "telegram")]):
            cls.env["omnichannel.channel"].create({"name": "Telegram", "code": "telegram"})
        cls.env.ref("ewin_omnichannel_core.setup_channel_telegram").module_name = "ewin_omnichannel_core"
        cls.crm = cls.env.ref("ewin_omnichannel_core.setup_channel_crm")
        cls.inbox_admin = new_test_user(cls.env, "inbox_admin_addons",
                                        groups="base.group_user,ewin_omnichannel_core.group_omni_admin")

    def _wizard(self, codes=None, user=None):
        Wizard = self.Wizard.with_user(user) if user else self.Wizard
        return Wizard.browse(Wizard.action_start(codes))

    def _installable(self):
        self.crm.module_name = self.env["ir.module.module"].search([("state", "=", "uninstalled")], limit=1).name

    def _missing(self):
        self.crm.module_name = "ewin_no_such_module"

    def test_the_crm_add_on_is_a_card_of_its_own_kind(self):
        self.assertEqual((self.crm.setup_kind, self.crm.name), ("addon", "CRM"))
        self.assertEqual(self.env["omnichannel.setup.channel"].browse(self.crm.id).module_name, "ewin_omnichannel_crm")
        self.assertRegex(self.crm.apps_url, r"^https://apps\.odoo\.com/apps/modules/\d+\.0/ewin_omnichannel_crm$")
        self.assertTrue(self.crm.image_url)

    def test_an_add_on_alone_goes_through_the_install_step(self):
        self._installable()
        state = self._wizard(codes=["crm"]).wizard_state()
        self.assertEqual(state["step"], "install")
        self.assertEqual(state["steps"], ["Channels", "Install", "Done"])
        self.assertEqual([row["name"] for row in state["install"]], ["CRM"])

    def test_an_add_on_rides_along_with_a_channel(self):
        self._installable()
        state = self._wizard(codes=["crm", "telegram"]).wizard_state()
        self.assertEqual(state["steps"], ["Channels", "Install", "Telegram", "Done"])

    def test_an_installed_add_on_alone_ends_on_done(self):
        """After the reload the wizard opens again with the add-on alone: there is no channel to ask for."""
        self.crm.module_name = "ewin_omnichannel_core"
        state = self._wizard(codes=["crm"]).wizard_state()
        self.assertEqual(state["step"], "done")
        self.assertEqual(state["done"], [])
        self.assertEqual([row["name"] for row in state["done_addons"]], ["CRM"])

    def test_a_missing_add_on_cannot_be_selected(self):
        self._missing()
        state = self._wizard().wizard_write({"selected": ["crm"]})
        card = next(card for card in state["cards"] if card["code"] == "crm")
        self.assertEqual((card["kind"], card["module_state"], card["selected"]), ("addon", "missing", False))
        self.assertTrue(card["apps_url"])

    def test_a_folder_put_on_the_server_is_found_without_update_apps_list(self):
        self._missing()
        with patch.object(omnichannel_setup_channel, "get_module_path", return_value="/mnt/extra-addons/x"), \
                patch.object(self.Module, "update_list", autospec=True, return_value=[0, 1]) as update:
            self._wizard()
        update.assert_called_once()

    def test_no_folder_no_search_for_modules(self):
        self._missing()
        with patch.object(omnichannel_setup_channel, "get_module_path", return_value=None), \
                patch.object(self.Module, "update_list", autospec=True) as update:
            self._wizard()
        update.assert_not_called()

    def test_an_inbox_admin_does_not_refresh_the_module_list(self):
        self._missing()
        with patch.object(omnichannel_setup_channel, "get_module_path", return_value="/mnt/extra-addons/x"), \
                patch.object(self.Module, "update_list", autospec=True) as update:
            self._wizard(user=self.inbox_admin)
        update.assert_not_called()

    def test_the_channels_page_leaves_add_ons_out(self):
        action = self.env["ir.actions.actions"]._for_xml_id("ewin_omnichannel_core.action_setup_channels")
        codes = self.env["omnichannel.setup.channel"].search(safe_eval(action.get("domain") or "[]")).mapped("code")
        self.assertIn("telegram", codes)
        self.assertNotIn("crm", codes)
