from ast import literal_eval

from lxml import etree

from odoo.tests import tagged

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestCustomerBlock(OmnichannelCase):
    """The block under the customer's name: what an operator needs, and nothing that breaks a conversation."""

    def setUp(self):
        super().setUp()
        self.account = self._account("First bot")
        self.identity = self.env["omnichannel.identity"].create(
            {"account_id": self.account.id, "external_id": "1", "display_name": "Lena", "username": "lena"})
        self.conv = self._conversation(self.identity)

    def _account(self, name, **vals):
        return self.env["omnichannel.account"].create(
            dict({"name": name, "channel_id": self.channel.id, "state": "connected"}, **vals))

    def _conversation(self, identity, **vals):
        return self.env["omnichannel.conversation"].create(
            dict({"name": "Lena", "account_id": identity.account_id.id, "identity_id": identity.id}, **vals))

    def _block(self):
        arch = etree.fromstring(self.env["omnichannel.conversation"].get_view(view_type="form")["arch"])
        return {field.get("name"): field for field in arch.xpath("//details/group//field")}

    def test_the_technical_profile_is_not_offered(self):
        self.assertNotIn("identity_id", self._block())

    def test_the_line_above_the_conversation_reads_the_block_fields(self):
        """The stars and the tags of the line are the block's own fields: without them it has nothing to show."""
        block = self._block()
        self.assertEqual(block["priority"].get("widget"), "omni_priority")
        self.assertEqual(literal_eval(block["tag_ids"].get("options"))["color_field"], "color")

    def test_the_connection_cannot_be_changed(self):
        """Another connection would send the replies to an address it does not know."""
        field = self._block()["account_id"]
        self.assertEqual(field.get("readonly"), "1")
        self.assertEqual(field.get("invisible"), "not has_other_accounts")

    def test_the_connection_matters_once_the_channel_has_two(self):
        self.assertFalse(self.conv.has_other_accounts)
        self._account("Unfinished bot", state="draft")
        self.conv.invalidate_recordset(["has_other_accounts"])
        self.assertFalse(self.conv.has_other_accounts)
        self._account("Second bot")
        self.conv.invalidate_recordset(["has_other_accounts"])
        self.assertTrue(self.conv.has_other_accounts)

    def test_the_name_on_the_channel_is_shown_when_it_is_another_one(self):
        self.conv.partner_id = self.env["res.partner"].create({"name": "Lena"})
        self.assertFalse(self.conv.identity_name)
        self.conv.partner_id = self.env["res.partner"].create({"name": "Elena Vogel"})
        self.assertEqual(self.conv.identity_name, "Lena")

    def test_the_list_finds_important_conversations_and_tags(self):
        Conversation = self.env["omnichannel.conversation"]
        tag = self.env["omnichannel.tag"].create({"name": "Delivery"})
        other = self.env["omnichannel.identity"].create({"account_id": self.account.id, "external_id": "2"})
        urgent = self._conversation(other, priority="2", tag_ids=[(6, 0, tag.ids)])
        arch = etree.fromstring(Conversation.get_view(view_type="search")["arch"])
        self.assertTrue(arch.xpath("//field[@name='tag_ids']"))
        domain = arch.xpath("//filter[@name='important']/@domain")
        self.assertEqual(len(domain), 1)
        ours = [("account_id", "=", self.account.id)]
        self.assertEqual(Conversation.search(ours + literal_eval(domain[0])), urgent)
        self.assertEqual(Conversation.search(ours + [("tag_ids", "=", tag.id)]), urgent)

    def test_the_operator_sees_the_language_of_the_customer(self):
        self.env["res.lang"]._activate_lang("es_ES")
        for code, name in (("es", "Spanish"), ("pt-BR", "Portuguese"), ("uk_UA", "Ukrainian"),
                           ("Deutsch", "Deutsch"), (False, False)):
            self.identity.language_code = code
            self.assertEqual(self.conv.customer_language, name, code)
        self.identity.language_code = "es"
        self.assertEqual(self.conv.with_context(lang="es_ES").customer_language, "Español")
        self.assertEqual(self._block()["customer_language"].get("invisible"), "not customer_language")

    def test_the_header_names_the_language_by_its_short_code(self):
        for code, short in (("es", "ES"), ("pt-BR", "PT"), ("uk_UA", "UK"), ("Deutsch", False), (False, False)):
            self.identity.language_code = code
            self.assertEqual(self.conv.customer_language_code, short, code)
        arch = self.env["omnichannel.conversation"].get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn('name="customer_language_code"', arch)
