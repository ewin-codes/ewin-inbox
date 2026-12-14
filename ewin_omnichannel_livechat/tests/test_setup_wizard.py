from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSetupWizardLivechat(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(user=cls.env.ref("base.user_admin"))
        cls.env["omnichannel.account"].search([("channel_code", "=", "livechat"),
                                               ("state", "!=", "connected")]).unlink()
        cls.website = cls.env["website"].search([("company_id", "=", cls.env.company.id)], limit=1)
        cls.website.channel_id = False

    def _wizard(self):
        Wizard = self.env["omnichannel.setup.wizard"]
        return Wizard.browse(Wizard.action_start(["livechat"]))

    def _field(self, state, name):
        return next(field for field in state["channel"]["fields"] if field["name"] == name)

    def test_a_new_chat_goes_on_a_website_without_one(self):
        wizard = self._wizard()
        self.assertEqual(self._field(wizard.wizard_state(), "channel")["value"], "new")
        wizard.wizard_write({"fields": {"channel": "new", "user": str(self.env.user.id)}})
        wizard.action_check()
        account = wizard.line_ids.account_id
        self.assertEqual(account.state, "connected")
        self.assertEqual(account.livechat_channel_id.name, self.env.company.name)
        self.assertEqual(self.website.channel_id, account.livechat_channel_id)

    def test_a_website_with_another_chat_is_left_alone(self):
        main = self.env["im_livechat.channel"].create({"name": "Main chat"})
        shop = self.env["im_livechat.channel"].create({"name": "Shop chat"})
        self.website.channel_id = main
        wizard = self._wizard()
        self.assertEqual(self._field(wizard.wizard_state(), "channel")["value"], str(main.id))
        state = wizard.wizard_write({"fields": {"channel": str(shop.id), "user": str(self.env.user.id)}})
        self.assertIn("Main chat", str(state["channel"]["notes"]))
        wizard.action_check()
        account = wizard.line_ids.account_id
        self.assertEqual(account.state, "connected")
        self.assertEqual(account.livechat_channel_id, shop)
        self.assertEqual(self.website.channel_id, main)

    def test_the_chosen_user_answers_and_becomes_an_operator(self):
        user = self.env["res.users"].create({"name": "Olga", "login": "olga_setup_lc",
                                             "groups_id": [(6, 0, self.env.ref("base.group_user").ids)]})
        wizard = self._wizard()
        options = [option[0] for option in self._field(wizard.wizard_state(), "user")["options"]]
        self.assertIn(str(user.id), options)
        wizard.wizard_write({"fields": {"channel": "new", "user": str(user.id)}})
        wizard.action_check()
        account = wizard.line_ids.account_id
        self.assertEqual(account.livechat_bridge_user_id, user)
        self.assertIn(user, account.livechat_channel_id.user_ids)

    def test_the_current_user_answers_by_default(self):
        wizard = self._wizard()
        self.assertEqual(self._field(wizard.wizard_state(), "user")["value"], str(self.env.user.id))

    def test_the_hint_sends_to_the_website(self):
        wizard = self._wizard()
        wizard.wizard_write({"fields": {"channel": "new", "user": str(self.env.user.id)}})
        wizard.action_check()
        state = wizard.wizard_state()
        self.assertEqual(state["done"][0]["hint"], "Open your website and write in the chat.")

    def test_a_chat_another_connection_brings_is_not_offered(self):
        main = self.env["im_livechat.channel"].create({"name": "Main chat", "user_ids": [(4, self.env.user.id)]})
        self.website.channel_id = main
        self.env["omnichannel.account"].create({
            "name": "Main chat", "channel_id": self.env.ref("ewin_omnichannel_livechat.channel_livechat").id,
            "livechat_channel_id": main.id, "livechat_bridge_user_id": self.env.user.id, "state": "connected"})
        state = self._wizard().wizard_state()
        field = self._field(state, "channel")
        self.assertEqual(field["value"], "new")
        self.assertNotIn(str(main.id), [option[0] for option in field["options"]])
        self.assertIn("already comes to the Inbox", str(state["channel"]["notes"]))
