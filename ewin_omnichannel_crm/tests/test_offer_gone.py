from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOfferGone(TransactionCase):
    def test_the_real_create_deal_replaces_the_offer(self):
        arch = self.env["omnichannel.conversation"].get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertNotIn("action_offer_crm", arch)
        self.assertIn('name="action_create_lead"', arch)
