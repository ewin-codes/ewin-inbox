from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client \
    import TelegramApiError


@tagged("post_install", "-at_install")
class TestConnectorOutbound(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.channel = cls.env.ref("ewin_omnichannel_telegram.channel_telegram")
        cls.account = cls.env["omnichannel.account"].create({
            "name": "Bot", "channel_id": cls.channel.id, "tg_bot_token": "T"})
        cls.identity = cls.env["omnichannel.identity"].create(
            {"account_id": cls.account.id, "external_id": "555"})
        cls.conv = cls.env["omnichannel.conversation"].create({
            "name": "c", "account_id": cls.account.id,
            "identity_id": cls.identity.id})
        cls.connector = cls.env["omnichannel.connector.telegram"]

    def test_send_success_sets_sent(self):
        msg = self.env["omnichannel.message"].create({
            "conversation_id": self.conv.id, "direction": "outbound",
            "sender_type": "operator", "body": "Reply", "state": "queued"})
        with patch("odoo.addons.ewin_omnichannel_telegram.services."
                   "telegram_api_client.TelegramApiClient.send_message",
                   return_value={"message_id": 42}):
            self.connector.send_message(self.account, msg)
        self.assertEqual(msg.state, "sent")
        self.assertEqual(msg.external_message_id, "42")

    def test_blocked_user_non_retriable(self):
        # NOTE: intentionally NOT using self.assertRaises() here. Odoo's
        # TransactionCase.assertRaises wraps its block in a cr.savepoint()
        # that gets rolled back once the expected exception is caught, which
        # would silently undo the error-log row written just before the
        # raise. A plain try/except keeps that row visible for the assertion
        # below, matching what really happens in production (the job queue
        # catches NonRetriableError without rolling back the transaction).
        from odoo.addons.ewin_omnichannel_core.models.omnichannel_job \
            import NonRetriableError
        msg = self.env["omnichannel.message"].create({
            "conversation_id": self.conv.id, "direction": "outbound",
            "sender_type": "operator", "body": "Reply", "state": "queued"})
        err = TelegramApiError(403, "Forbidden: bot was blocked by the user",
                               retriable=False)
        raised = False
        with patch("odoo.addons.ewin_omnichannel_telegram.services."
                   "telegram_api_client.TelegramApiClient.send_message",
                   side_effect=err):
            try:
                self.connector.send_message(self.account, msg)
            except NonRetriableError:
                raised = True
        self.assertTrue(raised, "NonRetriableError was not raised")
        log = self.env["omnichannel.error.log"].search(
            [("account_id", "=", self.account.id)], limit=1)
        self.assertTrue(log)

    def test_send_outbound_retriable_error_leaves_message_queued(self):
        # A retriable TelegramApiError must NOT flip the message to "failed" —
        # the job queue will retry it and it may well succeed. See routing_service
        # .send_outbound: only NonRetriableError marks the message failed.
        routing = self.env["omnichannel.routing.service"]
        msg = self.env["omnichannel.message"].create({
            "conversation_id": self.conv.id, "direction": "outbound",
            "sender_type": "operator", "body": "Reply", "state": "queued"})
        err = TelegramApiError(429, "Too Many Requests", retriable=True)
        raised = False
        with patch("odoo.addons.ewin_omnichannel_telegram.services."
                   "telegram_api_client.TelegramApiClient.send_message",
                   side_effect=err):
            try:
                routing.send_outbound(msg.id)
            except TelegramApiError:
                raised = True
        self.assertTrue(raised, "the retriable error was not propagated to the job")
        self.assertEqual(msg.state, "queued")

    def test_send_outbound_non_retriable_error_marks_failed(self):
        routing = self.env["omnichannel.routing.service"]
        from odoo.addons.ewin_omnichannel_core.models.omnichannel_job \
            import NonRetriableError
        msg = self.env["omnichannel.message"].create({
            "conversation_id": self.conv.id, "direction": "outbound",
            "sender_type": "operator", "body": "Reply", "state": "queued"})
        err = TelegramApiError(403, "Forbidden: bot was blocked by the user",
                               retriable=False)
        raised = False
        with patch("odoo.addons.ewin_omnichannel_telegram.services."
                   "telegram_api_client.TelegramApiClient.send_message",
                   side_effect=err):
            try:
                routing.send_outbound(msg.id)
            except NonRetriableError:
                raised = True
        self.assertTrue(raised, "NonRetriableError was not propagated to the job")
        self.assertEqual(msg.state, "failed")

    def test_a_friendly_error_reaches_the_log_already_translated(self):
        """The friendly texts are module-level _lt terms. Passed on lazy,
        they are resolved deep inside the ORM, where no environment is in
        reach: the operator gets the English source and the server log a
        "no translation language detected" warning for every failed send."""
        with self.assertNoLogs("odoo.tools.translate", "WARNING"):
            summary = self.connector.handle_provider_error(
                self.account, TelegramApiError(
                    403, "Forbidden: bot was blocked by the user",
                    retriable=False))
        self.assertIsInstance(summary, str)


@tagged("post_install", "-at_install")
class TestConnectorReplies(TransactionCase):
    CLIENT = "odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client.TelegramApiClient"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        channel = cls.env.ref("ewin_omnichannel_telegram.channel_telegram")
        cls.account = cls.env["omnichannel.account"].create({
            "name": "Bot", "channel_id": channel.id, "tg_bot_token": "T"})
        identity = cls.env["omnichannel.identity"].create(
            {"account_id": cls.account.id, "external_id": "555"})
        cls.conv = cls.env["omnichannel.conversation"].create({
            "name": "c", "account_id": cls.account.id, "identity_id": identity.id})
        cls.connector = cls.env["omnichannel.connector.telegram"]

    def message(self, reply_ext="77", **vals):
        Message = self.env["omnichannel.message"]
        question = Message.create({
            "conversation_id": self.conv.id, "direction": "inbound", "sender_type": "customer",
            "body": "Q", "external_message_id": reply_ext})
        return Message.create({
            "conversation_id": self.conv.id, "direction": "outbound", "sender_type": "bot",
            "body": "Reply", "state": "queued", "reply_to_id": question.id, **vals})

    def test_reply_sends_reply_to_message_id(self):
        with patch(f"{self.CLIENT}.send_message", return_value={"message_id": 42}) as send:
            self.connector.send_message(self.account, self.message())
        send.assert_called_once_with("555", "Reply", reply_to=77)

    def test_reply_to_without_external_id_sends_plain(self):
        with patch(f"{self.CLIENT}.send_message", return_value={"message_id": 42}) as send:
            self.connector.send_message(self.account, self.message(reply_ext=False))
        send.assert_called_once_with("555", "Reply", reply_to=None)

    def test_reply_with_attachments_quotes_first_file(self):
        files = self.env["ir.attachment"].create([
            {"name": "a.png", "raw": b"x", "mimetype": "image/png"},
            {"name": "b.pdf", "raw": b"y", "mimetype": "application/pdf"}])
        msg = self.message(attachment_ids=[(6, 0, files.ids)])
        with patch(f"{self.CLIENT}.send_photo", return_value={"message_id": 1}) as photo, \
                patch(f"{self.CLIENT}.send_document", return_value={"message_id": 2}) as doc:
            self.connector.send_message(self.account, msg)
        self.assertEqual(photo.call_args.kwargs["reply_to"], 77)
        self.assertIsNone(doc.call_args.kwargs["reply_to"])

    def test_send_typing_calls_chat_action(self):
        with patch(f"{self.CLIENT}.send_chat_action", return_value=True) as action:
            self.assertIsNone(self.connector.send_typing(self.account, self.conv))
        action.assert_called_once_with("555", "typing")

    def test_send_typing_false_sends_nothing(self):
        """Telegram ends the chat action by itself when the message arrives; there is no call to stop it."""
        with patch(f"{self.CLIENT}.send_chat_action", return_value=True) as action:
            self.assertIsNone(self.connector.send_typing(self.account, self.conv, typing=False))
        action.assert_not_called()

    def test_send_typing_error_logged_not_raised(self):
        logs = self.env["omnichannel.error.log"].search_count([])
        with patch(f"{self.CLIENT}.send_chat_action",
                   side_effect=TelegramApiError(403, "Forbidden: bot was blocked by the user")):
            self.connector.send_typing(self.account, self.conv)
        self.assertEqual(self.env["omnichannel.error.log"].search_count([]), logs + 1)
