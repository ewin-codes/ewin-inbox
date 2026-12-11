from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Requests for the conversations so far.

    Statistics count requests ("the customer wrote, the question was closed"),
    which this version starts recording. Every conversation a customer has
    written in gets the one request its own clocks describe: when the customer
    first wrote, when a person first answered, whether the bot did, and how it
    was closed.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["omnichannel.episode"]._omni_backfill()
