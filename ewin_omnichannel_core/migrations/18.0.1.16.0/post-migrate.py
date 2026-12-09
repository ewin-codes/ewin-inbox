from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """A reply now waits for the customer: what was answered before waits too."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["omnichannel.conversation"]._omni_park_answered()
