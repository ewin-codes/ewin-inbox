from odoo import api, fields, models


class OmnichannelEpisode(models.Model):
    """A request: one "the customer wrote → the question was closed" cycle of
    a conversation.

    A conversation outlives its requests: a customer who comes back months
    later writes into the same conversation (the closed one is reopened), and
    the conversation's own clocks (``first_customer_message_at``,
    ``first_operator_message_at``) are set once and never again. Statistics
    count requests, so a returning customer is a new request with its own
    response and resolution times.

    The services write it, nobody else: the customer's message opens one,
    replies are recorded on the open one, closing the conversation closes it,
    and reopening the conversation by hand takes its last request back up.
    """

    _name = "omnichannel.episode"
    _description = "Request"
    _order = "started_at desc, id desc"
    _rec_name = "conversation_id"

    conversation_id = fields.Many2one(
        "omnichannel.conversation", required=True, ondelete="cascade",
        index=True, readonly=True)
    company_id = fields.Many2one(
        related="conversation_id.company_id", store=True, index=True)
    account_id = fields.Many2one(related="conversation_id.account_id", store=True)
    channel_id = fields.Many2one(
        related="conversation_id.channel_id", store=True, index=True)
    partner_id = fields.Many2one(
        related="conversation_id.partner_id", store=True, string="Customer")

    started_at = fields.Datetime(
        required=True, index=True, readonly=True,
        help="When the customer's message that opened the request arrived.")
    first_reply_at = fields.Datetime(
        readonly=True, help="The first reply the customer got, a person's or the bot's.")
    first_operator_reply_at = fields.Datetime(
        readonly=True, help="The first reply a person wrote.")
    first_response_seconds = fields.Integer(
        compute="_compute_first_response_seconds", store=True,
        string="First response (s)",
        help="Seconds from the start of the request to a person's first reply; "
             "empty while no person has answered.")
    responder_id = fields.Many2one(
        "res.users", readonly=True, index=True, string="Answered by",
        help="The person who answered the request first.")
    bot_replied = fields.Boolean(readonly=True)
    operator_replied = fields.Boolean(readonly=True)
    closed_at = fields.Datetime(readonly=True, index=True)
    closed_by = fields.Many2one("res.users", readonly=True, index=True)
    close_reason_id = fields.Many2one(
        "omnichannel.close.reason", readonly=True, string="Close Reason")
    state = fields.Selection(
        [("open", "Open"), ("closed", "Closed")],
        compute="_compute_state", store=True, index=True)

    @api.depends("started_at", "first_operator_reply_at")
    def _compute_first_response_seconds(self):
        for episode in self:
            start, end = episode.started_at, episode.first_operator_reply_at
            episode.first_response_seconds = (
                int((end - start).total_seconds()) if start and end and end >= start else False)

    @api.depends("closed_at")
    def _compute_state(self):
        for episode in self:
            episode.state = "closed" if episode.closed_at else "open"

    def _record_reply(self, sender_type, when, user):
        """A reply left in this request: a person's or the bot's."""
        for episode in self:
            vals = {}
            if not episode.first_reply_at:
                vals["first_reply_at"] = when
            if sender_type == "operator":
                vals["operator_replied"] = True
                if not episode.first_operator_reply_at:
                    vals.update(first_operator_reply_at=when, responder_id=user.id)
            elif sender_type == "bot":
                vals["bot_replied"] = True
            if vals:
                episode.write(vals)

    def action_open_conversation(self):
        """A row of the list opens the conversation the request belongs to."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "ewin_omnichannel_core.action_conversation_all")
        action.update(res_id=self.conversation_id.id, view_mode="form",
                      views=[(False, "form")])
        return action
