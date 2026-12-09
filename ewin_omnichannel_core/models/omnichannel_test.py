import uuid

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class OmnichannelTest(models.AbstractModel):
    """The test chat window: a manager writes as a new customer and reads the conversation. The window may be
    opened by someone without Inbox rights (an EWIN AI manager through its bridge), so the methods work as the
    system and allow only the caller's own test conversations."""
    _name = "omnichannel.test"
    _description = "Inbox test chat"

    @api.model
    def _omni_test_allowed(self):
        """Hook: who may test. Bridges add their managers."""
        return self.env.user.has_group("ewin_omnichannel_core.group_omni_manager")

    @api.model
    def _omni_check(self, conversation_id=None):
        if not self._omni_test_allowed():
            raise AccessError(_("Only Inbox managers use the test chat."))
        if conversation_id is None:
            return None
        conv = self.env["omnichannel.conversation"].sudo().browse(int(conversation_id)).exists()
        if not conv or not conv.omni_is_test or conv.omni_tester_id != self.env.user:
            raise AccessError(_("This is not your test conversation."))
        return conv

    @api.model
    def _omni_test_account(self):
        Account = self.env["omnichannel.account"].sudo()
        channel = self.env.ref("ewin_omnichannel_core.channel_test_chat")
        account = Account.search([("channel_id", "=", channel.id), ("company_id", "=", self.env.company.id)],
                                 limit=1)
        if not account:
            # contacts come from the bot's actions (tagged Test), never from the anonymous test customer
            account = Account.create({"name": _("Test chat"), "channel_id": channel.id, "state": "connected",
                                      "company_id": self.env.company.id,
                                      "connector_config": {"create_contacts": False}})
        return account

    @api.model
    def omni_test_options(self):
        """Hook: choices the window shows above the chat, [{name, label, choices: [[value, label]], default}]."""
        self._omni_check()
        return []

    @api.model
    def omni_test_start(self, options):
        self._omni_check()
        account = self._omni_test_account()
        external_user = {"id": f"test-{uuid.uuid4().hex}", "name": _("Test customer")}
        identity = self.env["omnichannel.identity.service"].sudo().find_or_create(account, external_user)
        conv = self.env["omnichannel.conversation.service"].sudo().find_or_create(account, identity)
        conv.write({"operator_id": self.env.uid, "omni_tester_id": self.env.uid, "state": "open"})
        self._omni_test_started(conv, options or {})
        return conv.id

    @api.model
    def _omni_test_started(self, conv, options):
        """Hook: bridges read their options (the EWIN AI agent and version) into the conversation."""
        return None

    @api.model
    def omni_test_send(self, conversation_id, text):
        conv = self._omni_check(conversation_id)
        text = (text or "").strip()
        if text:
            self.env["omnichannel.routing.service"].sudo().process_event(conv.account_id, {
                "external_user": {"id": conv.identity_id.external_id},
                "message": {"type": "text", "text": text},
                "external_message_id": f"test-{uuid.uuid4().hex}",
            })
        return True

    @api.model
    def omni_test_messages(self, conversation_id):
        conv = self._omni_check(conversation_id)
        messages = conv.omni_message_ids.filtered(lambda m: not m.is_internal).sorted("id")
        rows = [{"id": m.id, "author": m.sender_type if m.direction == "outbound" else "customer",
                 "body": m.body_text() or "", "notes": [],
                 "at": fields.Datetime.to_string(m.create_date)} for m in messages]
        self._omni_test_notes(conv, rows)
        return rows

    @api.model
    def _omni_test_notes(self, conv, rows):
        """Hook: bridges add notes under messages (what the bot did)."""
        return None
