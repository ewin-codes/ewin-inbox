from odoo import fields, models


class OmnichannelAccount(models.Model):
    _inherit = "omnichannel.account"

    create_lead_auto = fields.Boolean(
        string="Create a deal from every new request",
        help="Off: a deal is created with the button in the conversation. Leave it off where bots write too: each of "
             "them would get a deal.")
