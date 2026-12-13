from odoo import fields, models
from odoo.addons.mail.tools.discuss import Store


class MailMessage(models.Model):
    _inherit = "mail.message"

    # The other end of omnichannel.message.history_message_ids. Declared so a
    # backfill can hand the ledger row to the same batched create that writes
    # the copies: linking afterwards would cost one statement per message, and
    # the whole point of batching there is that a conversation can be hundreds
    # of messages long.
    omni_message_ids = fields.Many2many(
        "omnichannel.message", "omni_message_history_rel",
        "mail_message_id", "omni_message_id", string="Mirrored Messages",
        copy=False,
        help="The conversation messages this chatter entry is a copy of.")

    def _store_extra_fields(self, res: Store.FieldList, *, format_reply):
        """A message of a conversation's thread says whose side it is on
        (``omniSide``: customer, bot or staff), so the Inbox draws the
        customer on the left and the company on the right. Only messages of a
        channel linked to a conversation carry it."""
        super()._store_extra_fields(res, format_reply=format_reply)
        messages = res.records if res.records is not None else self
        in_channels = messages.filtered(lambda m: m.model == "discuss.channel" and m.res_id)
        if not in_channels:
            return
        # sudo: the side is drawn for whoever sees the thread; it names no
        # record the reader could not already open
        channels = self.env["discuss.channel"].sudo().browse(set(in_channels.mapped("res_id")))
        linked = set(channels.filtered("omni_conversation_id").ids)
        mine = in_channels.filtered(lambda m: m.res_id in linked)
        if not mine:
            return
        omni = self.env["omnichannel.message"].sudo().search([("mail_message_id", "in", mine.ids)])
        sides = {m.mail_message_id.id: m._omni_side() for m in omni}
        states = {m.mail_message_id.id: m._omni_delivery_store() for m in omni}
        posting = self.env.context.get("omni_mirror_side")
        mine_ids = set(mine.ids)
        res.attr(
            "omniSide",
            lambda message: sides.get(message.id) or posting or "staff",
            predicate=lambda message: message.id in mine_ids,
        )
        for key in ("omniState", "omniError"):
            res.attr(
                key,
                lambda message, key=key: states.get(message.id, {}).get(key) or False,
                predicate=lambda message: message.id in mine_ids,
            )

    def _message_reaction(self, content, action, partner, guest, store: Store = None):
        """A reaction in a conversation's chat reaches the customer, and one
        the customer leaves in their channel shows in the chat: the service
        carries it across whichever way it goes."""
        super()._message_reaction(content, action, partner, guest, store=store)
        if not self.env.context.get("omni_reaction_echo"):
            self.env["omnichannel.message.service"].sudo()._omni_reaction_from_chat(
                self, content, action, partner, guest)
