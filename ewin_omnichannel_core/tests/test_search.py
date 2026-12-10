from lxml import etree

from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from .common import OmnichannelCase


@tagged("post_install", "-at_install")
class TestSearch(OmnichannelCase):
    """The list's search finds a conversation by the text of any of its messages."""

    def setUp(self):
        super().setUp()
        self.account = self.env["omnichannel.account"].create(
            {"name": "Bot", "channel_id": self.channel.id})

    def _inbound(self, text, uid):
        return self.env["omnichannel.routing.service"].process_event(self.account, {
            "event_id": f"test:{uid}:{text}", "external_message_id": f"{uid}-{text}",
            "external_user": {"id": uid, "name": f"Customer {uid}"},
            "conversation": {"external_id": uid, "type": "private"},
            "message": {"type": "text", "text": text, "attachments": [], "reply_to_external_message_id": None},
            "raw_payload": {},
        }).conversation_id

    def _search_by(self, field_name, text):
        arch = self.env["omnichannel.conversation"].get_view(view_type="search")["arch"]
        field = etree.fromstring(arch).xpath(f"//field[@name='{field_name}']")
        self.assertTrue(field, f"the search view offers no {field_name} field")
        domain = safe_eval(field[0].get("filter_domain"), {"self": text})
        return self.env["omnichannel.conversation"].search(domain)

    def _search_by_message(self, text):
        return self._search_by("omni_message_ids", text)

    def test_a_message_text_finds_its_conversation(self):
        rotterdam = self._inbound("Do you deliver to Rotterdam?", "1")
        other = self._inbound("Is the sofa available in grey?", "2")
        found = self._search_by_message("rotterdam")
        self.assertIn(rotterdam, found)
        self.assertNotIn(other, found)

    def test_an_internal_note_is_searched_too(self):
        conversation = self._inbound("Hello", "3")
        self.env["omnichannel.message.service"].create_outbound(
            conversation, "Escalated to logistics", is_internal=True)
        self.assertIn(conversation, self._search_by_message("logistics"))

    def test_the_line_over_the_cards_finds_a_name_or_a_message(self):
        """What is typed over the cards: the customer's name or a word of the conversation."""
        rotterdam = self._inbound("Do you deliver to Rotterdam?", "4")
        other = self._inbound("Is the sofa available in grey?", "5")
        self.assertIn(rotterdam, self._search_by("name", "rotterdam"))
        self.assertNotIn(other, self._search_by("name", "rotterdam"))
        by_name = self._search_by("name", "Customer 5")
        self.assertIn(other, by_name)
        self.assertNotIn(rotterdam, by_name)
