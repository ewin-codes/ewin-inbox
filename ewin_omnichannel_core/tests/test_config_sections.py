from lxml import etree

from odoo.tests import TransactionCase, tagged

SECTIONS = ("action_account", "action_team", "action_tag", "action_close_reason", "action_template", "action_error_log")


@tagged("post_install", "-at_install")
class TestConfigSections(TransactionCase):
    def _arch(self, action, view_type):
        return etree.fromstring(self.env[action.res_model].get_view(False, view_type)["arch"])

    def test_every_section_opens_with_the_inbox_header(self):
        for xmlid in SECTIONS:
            action = self.env.ref(f"ewin_omnichannel_core.{xmlid}")
            for view_type in ("list", "form"):
                with self.subTest(section=xmlid, view=view_type):
                    self.assertEqual(self._arch(action, view_type).get("js_class"), f"omni_config_{view_type}")

    def test_the_configuration_menu_leaves_more_features_to_the_button(self):
        menus = self.env["ir.ui.menu"].search([("parent_id", "=", self.env.ref("ewin_omnichannel_core.menu_omni_config").id)])
        self.assertNotIn(self.env.ref("ewin_omnichannel_core.action_extras"), menus.mapped("action"))
        self.assertTrue(menus)

    def test_an_archived_team_can_be_found(self):
        team = self.env["omnichannel.team"].create({"name": "Night shift", "active": False})
        search = self._arch(self.env.ref("ewin_omnichannel_core.action_team"), "search")
        domain = search.xpath("//filter[@name='inactive']/@domain")
        self.assertTrue(domain)
        self.assertIn(team, team.search([("active", "=", False)]))
