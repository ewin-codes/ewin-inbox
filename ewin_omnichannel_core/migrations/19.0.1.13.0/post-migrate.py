from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Conversations that predate the card text get it from their last message."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["omnichannel.conversation"]._omni_fill_previews()
