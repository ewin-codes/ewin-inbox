from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Webhooks registered before reactions asked Telegram for messages only:
    register them again so the bots hear reactions too. A bot Telegram
    refuses keeps its old webhook; Register webhook on the account fixes it."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["omnichannel.connector.telegram"]._tg_refresh_webhooks()
