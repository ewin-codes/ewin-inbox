from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install")
class TestExtras(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Extras = cls.env["omnichannel.extras"]
        cls.admin = new_test_user(cls.env, "extras_admin", groups="base.group_user,ewin_omnichannel_core.group_omni_admin")
        cls.operator = new_test_user(
            cls.env, "extras_operator", groups="base.group_user,ewin_omnichannel_core.group_omni_operator")

    def test_the_link_opens_the_site_in_the_readers_language(self):
        self.env["res.lang"]._activate_lang("ru_RU")
        for lang, url in (("ru_RU", "https://ewin.codes/go/inbox/?topic=ai&lang=ru_RU"),
                          ("en_US", "https://ewin.codes/go/inbox/?topic=ai&lang=en_US")):
            self.assertEqual(self.Extras.with_context(lang=lang)._contact_url("ai"), url)

    def test_the_page_offers_the_consultant_personal_accounts_and_another_channel(self):
        items = self.Extras.with_user(self.admin).overview()["items"]
        self.assertEqual([item["code"] for item in items], ["ai", "personal", "other"])
        self.assertTrue(all(item["url"].startswith("https://ewin.codes/") and not item["status"] for item in items))

    def test_only_an_inbox_admin_sees_the_button_and_the_settings_hide_it(self):
        self.assertEqual(self.Extras.with_user(self.admin).bar(), {"button": True, "status": None})
        self.assertEqual(self.Extras.with_user(self.operator).bar(), {"button": False, "status": None})
        Settings = self.env["res.config.settings"]
        self.assertTrue(Settings.create({}).omni_extras_button)
        Settings.create({"omni_extras_button": False}).execute()
        self.assertFalse(self.Extras.with_user(self.admin).bar()["button"])
        self.assertFalse(Settings.create({}).omni_extras_button)
        Settings.create({"omni_extras_button": True}).execute()
        self.assertTrue(self.Extras.with_user(self.admin).bar()["button"])

    def test_a_status_takes_the_place_of_the_button_for_every_inbox_user(self):
        status = {"name": "Bot", "level": "on", "title": "The bot answers", "rows": [], "choices": [],
                  "can_choose": False, "actions": []}
        outsider = new_test_user(self.env, "extras_outsider", groups="base.group_user")
        with patch.object(type(self.Extras), "_status", lambda self: status):
            self.assertEqual(self.Extras.with_user(self.admin).bar(), {"button": False, "status": status})
            self.assertEqual(self.Extras.with_user(self.operator).bar(), {"button": False, "status": status})
            self.assertEqual(self.Extras.with_user(outsider).bar(), {"button": False, "status": None})

    def test_a_choice_needs_a_module_that_gives_a_status(self):
        with self.assertRaises(UserError):
            self.Extras.with_user(self.admin).status_choose(1, "on")

    def test_only_a_channel_on_request_has_a_link(self):
        cards = self.env["omnichannel.setup.channel"].search([])
        self.assertEqual(cards.filtered("contact_url").mapped("code"), ["telegram_personal", "whatsapp_personal", "other"])
        wizard = self.env["omnichannel.setup.wizard"]
        state = wizard.browse(wizard.action_start(None)).wizard_state()
        self.assertEqual([card["code"] for card in state["cards"] if card["contact_url"]],
                         ["telegram_personal", "whatsapp_personal", "other"])

    def test_the_channels_page_sets_the_cards_on_request_apart(self):
        view = self.env.ref("ewin_omnichannel_core.view_setup_channel_kanban")
        self.assertIn('js_class="omni_setup_channels"', view.arch)
        action = self.env.ref("ewin_omnichannel_core.action_setup_channels")
        cards = self.env["omnichannel.setup.channel"].search(safe_eval(action.domain))
        kinds = cards.mapped("setup_kind")
        # the renderer draws the title once, before the first card on request: those come last
        self.assertEqual(kinds[-3:], ["contact"] * 3)
        self.assertNotIn("contact", kinds[:-3])
