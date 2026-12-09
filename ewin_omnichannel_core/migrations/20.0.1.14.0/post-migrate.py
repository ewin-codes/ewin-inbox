from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Reading marks start today: everything already there is read for everyone."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["omnichannel.conversation"]._omni_seen_baseline_init()
