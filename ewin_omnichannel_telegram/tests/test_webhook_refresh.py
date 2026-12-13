from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.ewin_omnichannel_telegram.services.telegram_api_client import (
    TelegramApiError)

SET_WEBHOOK = ("odoo.addons.ewin_omnichannel_telegram.services."
               "telegram_api_client.TelegramApiClient.set_webhook")


@tagged("post_install", "-at_install")
class TestWebhookRefresh(TransactionCase):
    """A webhook registered before reactions only asked Telegram for
    messages: the upgrade registers it again, with the same address and
    secret, so the bot hears reactions too."""

    def setUp(self):
        super().setUp()
        channel = self.env.ref("ewin_omnichannel_telegram.channel_telegram")
        Account = self.env["omnichannel.account"]
        self.registered = Account.create({
            "name": "Registered", "channel_id": channel.id, "tg_bot_token": "T1",
            "tg_webhook_secret": "s3cret", "tg_webhook_status": "registered"})
        self.removed = Account.create({
            "name": "Removed", "channel_id": channel.id, "tg_bot_token": "T2",
            "tg_webhook_status": "removed"})
        self.connector = self.env["omnichannel.connector.telegram"]

    def test_registered_webhooks_are_registered_again(self):
        with patch(SET_WEBHOOK) as set_webhook:
            refreshed = self.connector._tg_refresh_webhooks()
        self.assertEqual(refreshed, self.registered)
        set_webhook.assert_called_once_with(
            self.connector._webhook_url(self.registered), "s3cret")

    def test_a_refused_refresh_leaves_the_account_as_it_was(self):
        with patch(SET_WEBHOOK, side_effect=TelegramApiError(401, "Unauthorized", False)):
            refreshed = self.connector._tg_refresh_webhooks()
        self.assertFalse(refreshed)
        self.assertEqual(self.registered.tg_webhook_status, "registered")
        self.assertFalse(self.registered.last_error)
