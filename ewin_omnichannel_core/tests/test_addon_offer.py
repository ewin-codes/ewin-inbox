from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models import omnichannel_setup_channel


@tagged("post_install", "-at_install")
class TestAddonOffer(TransactionCase):
    """Create Deal stands in the conversation before the CRM add-on is there: it tells where to get it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Module = type(cls.env["ir.module.module"])
        cls.crm = cls.env.ref("ewin_omnichannel_core.setup_channel_crm")
        channel = cls.env["omnichannel.channel"].create({"name": "Offer Channel", "code": "offer_test"})
        account = cls.env["omnichannel.account"].create({"name": "Bot", "channel_id": channel.id})
        identity = cls.env["omnichannel.identity"].create({
            "account_id": account.id, "external_id": "offer-1", "display_name": "Ada"})
        cls.conv = cls.env["omnichannel.conversation"].create({
            "name": "Conv", "account_id": account.id, "identity_id": identity.id})
        cls.inbox_admin = new_test_user(cls.env, "inbox_admin_offer",
                                        groups="base.group_user,ewin_omnichannel_core.group_omni_admin")

    def test_create_deal_opens_the_offer_of_the_crm_add_on(self):
        action = self.conv.action_offer_crm()
        self.assertEqual((action["res_model"], action["res_id"], action["target"]),
                         ("omnichannel.setup.channel", self.crm.id, "new"))
        self.assertEqual(action["views"], [(self.env.ref("ewin_omnichannel_core.view_setup_channel_addon_offer").id, "form")])

    def test_only_a_system_administrator_gets_the_offer(self):
        with self.assertRaises(AccessError):
            self.conv.with_user(self.inbox_admin).action_offer_crm()

    def test_the_offer_finds_a_folder_copied_onto_the_server(self):
        self.crm.module_name = "ewin_no_such_module"
        with patch.object(omnichannel_setup_channel, "get_module_path", return_value="/mnt/extra-addons/x"), \
                patch.object(self.Module, "update_list", autospec=True, return_value=[0, 1]) as update:
            self.conv.action_offer_crm()
        update.assert_called_once()

    def test_install_installs_the_module_and_reloads_the_same_page(self):
        """Odoo's own reload would open the new app's menu: the administrator stays in the conversation instead."""
        module = self.env["ir.module.module"].search([("state", "=", "uninstalled")], limit=1)
        self.crm.module_name = module.name
        to_menu = {"type": "ir.actions.client", "tag": "reload", "params": {"menu_id": 5}}
        with patch.object(self.Module, "button_immediate_install", autospec=True, return_value=to_menu) as install:
            result = self.crm.action_install_module()
        self.assertEqual(install.call_args[0][0], module)
        self.assertEqual(result, {"type": "ir.actions.client", "tag": "reload"})

    def test_install_needs_the_system_group(self):
        with self.assertRaises(AccessError):
            self.crm.with_user(self.inbox_admin).action_install_module()

    def test_get_it_opens_the_store_page(self):
        action = self.crm.action_open_apps()
        self.assertEqual((action["type"], action["url"], action["target"]),
                         ("ir.actions.act_url", self.crm.apps_url, "new"))

    def test_the_button_is_for_system_administrators(self):
        arch = self.env.ref("ewin_omnichannel_core.view_conversation_form").arch
        self.assertRegex(arch, r'<button name="action_offer_crm"[^>]*groups="base.group_system"')
