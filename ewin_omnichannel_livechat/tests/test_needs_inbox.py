from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestNeedsInbox(TransactionCase):
    def test_the_add_on_brings_the_whole_inbox(self):
        module = self.env["ir.module.module"].search([("name", "=", "ewin_omnichannel_livechat")])
        self.assertIn("ewin_omnichannel_inbox", module.dependencies_id.mapped("name"))
