from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSetupOffer(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = new_test_user(cls.env, "offer_admin", groups="base.group_user,ewin_omnichannel_core.group_omni_admin")
        cls.operator = new_test_user(cls.env, "offer_operator", groups="base.group_user,ewin_omnichannel_core.group_omni_operator")
        cls.channel = cls.env["omnichannel.channel"].create({"name": "Offer Channel", "code": "offer_test"})
        # start from a company without connected channels
        cls.env["omnichannel.account"].search([("company_id", "=", cls.env.company.id),
                                              ("state", "=", "connected")]).write({"state": "error"})

    def _help(self, model="omnichannel.conversation", user=None):
        return self.env[model].with_user(user or self.admin).get_empty_list_help("<p>x</p>")

    def test_an_admin_without_a_connected_channel_is_offered_the_wizard(self):
        help = self._help()
        self.assertIn("ewin_omnichannel_core.action_setup_wizard", help)
        self.assertIn("o_omni_setup_offer", help)
        self.assertIn("Connect your first channel", help)

    def test_a_connected_channel_takes_the_offer_away(self):
        self.env["omnichannel.account"].create({"name": "A", "channel_id": self.channel.id, "state": "connected"})
        self.assertNotIn("action_setup_wizard", self._help())

    def test_a_draft_connection_keeps_the_offer(self):
        self.env["omnichannel.account"].create({"name": "A", "channel_id": self.channel.id, "state": "draft"})
        self.assertIn("action_setup_wizard", self._help())

    def test_a_connection_of_another_company_does_not_count(self):
        other = self.env["res.company"].create({"name": "Other"})
        self.env["omnichannel.account"].create({"name": "A", "channel_id": self.channel.id, "state": "connected",
                                                "company_id": other.id})
        self.assertIn("action_setup_wizard", self._help())

    def test_an_operator_is_not_offered_the_wizard(self):
        self.assertNotIn("action_setup_wizard", self._help(user=self.operator))

    def test_connections_offer_the_wizard_too(self):
        self.assertIn("action_setup_wizard", self._help("omnichannel.account"))

    def test_channel_types_are_for_developers(self):
        menu = self.env.ref("ewin_omnichannel_core.menu_omni_channel_types")
        self.assertIn(self.env.ref("base.group_no_one"), menu.groups_id)

    def test_channels_show_the_catalog_and_accounts_become_connections(self):
        self.assertEqual(self.env.ref("ewin_omnichannel_core.menu_omni_channels").action,
                         self.env.ref("ewin_omnichannel_core.action_setup_channels"))
        self.assertEqual(self.env.ref("ewin_omnichannel_core.menu_omni_accounts").name, "Connections")
        self.assertEqual(self.env.ref("ewin_omnichannel_core.action_account").name, "Connections")

    def test_connect_on_a_card_opens_the_wizard_on_its_channel(self):
        action = self.env.ref("ewin_omnichannel_core.setup_channel_telegram").with_user(self.admin).action_connect()
        self.assertEqual((action["tag"], action["target"]), ("ewin_omnichannel_core.setup_wizard", "new"))
        self.assertEqual(action["context"]["setup_codes"], ["telegram"])
        self.assertFalse(action["context"]["footer"])
