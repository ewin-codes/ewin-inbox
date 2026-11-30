from odoo import api, fields, models


class TestChatConnector(models.AbstractModel):
    """The Test chat channel: a reply stays in Odoo, where the tester reads it."""
    _name = "omnichannel.connector.test_chat"
    _inherit = "omnichannel.connector"
    _description = "Test chat connector"

    @api.model
    def validate_configuration(self, account):
        return True

    @api.model
    def connect(self, account):
        account.sudo().write({"state": "connected", "last_error": False})
        return True

    @api.model
    def disconnect(self, account):
        account.sudo().write({"state": "disabled"})
        return True

    @api.model
    def register_webhook(self, account):
        return True

    @api.model
    def remove_webhook(self, account):
        return True

    @api.model
    def parse_webhook(self, account, payload, headers):
        return []

    @api.model
    def send_message(self, account, message):
        message.write({"state": "sent", "external_message_id": f"test-{message.id}",
                       "sent_at": fields.Datetime.now(), "error_message": False, "error_code": False})
        return True

    @api.model
    def handle_provider_error(self, account, error):
        return False
