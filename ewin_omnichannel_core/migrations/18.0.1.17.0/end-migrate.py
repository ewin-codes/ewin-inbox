from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """The test chat left the Inbox. At the end of the upgrade, once every module had its turn, its old data
    goes unless another module took the channel over."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["omnichannel.conversation"]._omni_drop_test_chat()
