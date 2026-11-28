from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestAdminRole(TransactionCase):
    """The user who installs the module must be able to configure it.

    Configuration (and Settings in it) is gated by ``group_omni_admin``.
    Without granting it on install the administrator sees the conversations
    but no Configuration and no Reporting, and has to find the role in the
    user form before EWIN Inbox can be set up at all.
    """

    def test_admin_user_gets_the_administrator_role(self):
        admin = self.env.ref("base.user_admin")
        self.assertIn(
            self.env.ref("ewin_omnichannel_core.group_omni_admin"),
            admin.groups_id)

    def test_admin_user_sees_configuration_and_reporting(self):
        menus = self.env["ir.ui.menu"].with_user(self.env.ref("base.user_admin"))._visible_menu_ids()
        for xmlid in ("menu_omni_config", "menu_omni_settings", "menu_omni_reporting"):
            self.assertIn(self.env.ref("ewin_omnichannel_core." + xmlid).id, menus, xmlid)
