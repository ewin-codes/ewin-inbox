from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.ewin_omnichannel_email.tests.test_connector_outbound import SEND_PATH

from .common import FormCase


@tagged("post_install", "-at_install")
class TestFormDeal(FormCase):
    """With the CRM bridge a request can come with its deal, before there is a contact."""

    def setUp(self):
        super().setUp()
        if "create_lead_auto" not in self.account._fields:
            self.skipTest("EWIN Inbox: CRM is not installed")
        self.account.create_lead_auto = True

    def test_the_deal_has_what_the_form_says_and_then_the_contact(self):
        conv = self.request({"name": "Anna", "email": "anna@mail.com", "phone": "+34 600 100 200", "message": "Hi"})
        deal = conv.lead_id
        self.assertFalse(conv.partner_id)
        self.assertEqual((deal.contact_name, deal.email_from, deal.phone), ("Anna", "anna@mail.com", "+34 600 100 200"))
        with patch(SEND_PATH, return_value="<out@us.com>"):
            self.env["omnichannel.message.service"].create_outbound(conv, "<p>Hello</p>")
        self.assertTrue(conv.partner_id)
        self.assertEqual(deal.partner_id, conv.partner_id)
        self.assertEqual((deal.email_from, deal.phone), ("anna@mail.com", "+34 600 100 200"))
