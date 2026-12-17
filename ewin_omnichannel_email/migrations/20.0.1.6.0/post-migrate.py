from odoo import SUPERUSER_ID, api

from odoo.addons.ewin_omnichannel_email.hooks import keep_sender_names


def migrate(cr, version):
    keep_sender_names(api.Environment(cr, SUPERUSER_ID, {}))
