import ast

from odoo.tests.common import TransactionCase, tagged
from odoo.tools.misc import file_open

INBOX = "ewin_omnichannel_inbox"
# they bring a whole Odoo application along (CRM, Website), so the customer picks them on their own
ADDONS = {"ewin_omnichannel_crm", "ewin_omnichannel_livechat"}


def manifest(module):
    with file_open(f"{module}/__manifest__.py") as handle:
        return ast.literal_eval(handle.read())


@tagged("post_install", "-at_install")
class TestStoreCard(TransactionCase):
    """Odoo Apps shows every module as a card of its own and packs a module with what it depends on: one card
    has to hold the whole inbox, and the parts must not stand beside it."""

    def setUp(self):
        super().setUp()
        self.channels = self.env["omnichannel.setup.channel"].search([("setup_kind", "!=", "contact")])

    def test_the_inbox_brings_every_channel(self):
        expected = set(self.channels.mapped("module_name")) - ADDONS
        expected |= {"ewin_omnichannel_core", "ewin_omnichannel_notify_telegram"}
        self.assertEqual(set(manifest(INBOX)["depends"]), expected)

    def test_the_parts_have_no_card(self):
        for module in manifest(INBOX)["depends"]:
            with self.subTest(module=module):
                data = manifest(module)
                self.assertEqual(data["category"], "Hidden")
                self.assertFalse(data["application"])

    def test_the_cards(self):
        for module in {INBOX} | ADDONS:
            with self.subTest(module=module):
                data = manifest(module)
                self.assertLessEqual(len(data["name"]), 25)
                self.assertNotIn("EWIN", data["name"])
                self.assertNotIn("Hidden", data["category"])
                # one picture: the store puts a "..._screenshot" on the card in place of the cover
                self.assertEqual(len(data["images"]), 1)
                self.assertNotIn("_screenshot", data["images"][0])
                with file_open(f"{module}/{data['images'][0]}", "rb") as handle:
                    self.assertTrue(handle.read(8))

    def test_a_missing_channel_is_found_in_the_store(self):
        for channel in self.channels:
            with self.subTest(channel=channel.code):
                page = channel.module_name if channel.module_name in ADDONS else INBOX
                self.assertTrue(channel.apps_url.endswith(f"/{page}"), channel.apps_url)
