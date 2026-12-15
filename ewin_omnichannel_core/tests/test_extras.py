from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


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
        for lang, url in (("ru_RU", "https://ewin.codes/ru/home-ru/?from=inbox&topic=ai#contacts"),
                          ("en_US", "https://ewin.codes/?from=inbox&topic=ai#contacts")):
            self.assertEqual(self.Extras.with_context(lang=lang)._contact_url("ai"), url)

    def test_the_page_offers_the_consultant_personal_accounts_and_another_channel(self):
        items = self.Extras.with_user(self.admin).overview()["items"]
        self.assertEqual([item["code"] for item in items], ["ai", "personal", "other"])
        self.assertTrue(all(item["url"].startswith("https://ewin.codes/") and not item["status"] for item in items))

    def test_only_an_inbox_admin_sees_and_hides_the_button(self):
        self.assertTrue(self.Extras.with_user(self.admin).button_visible())
        self.assertFalse(self.Extras.with_user(self.operator).button_visible())
        with self.assertRaises(AccessError):
            self.Extras.with_user(self.operator).set_button_visible(False)
        self.Extras.with_user(self.admin).set_button_visible(False)
        self.assertFalse(self.Extras.with_user(self.admin).button_visible())
        self.Extras.with_user(self.admin).set_button_visible(True)
        self.assertTrue(self.Extras.with_user(self.admin).button_visible())

    def test_only_a_channel_on_request_has_a_link(self):
        cards = self.env["omnichannel.setup.channel"].search([])
        self.assertEqual(cards.filtered("contact_url").mapped("code"), ["telegram_personal", "whatsapp_personal", "other"])
        wizard = self.env["omnichannel.setup.wizard"]
        state = wizard.browse(wizard.action_start(None)).wizard_state()
        self.assertEqual([card["code"] for card in state["cards"] if card["contact_url"]],
                         ["telegram_personal", "whatsapp_personal", "other"])
