import logging

from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class OmnichannelConversation(models.Model):
    _inherit = "omnichannel.conversation"

    lead_id = fields.Many2one(
        "crm.lead", string="Lead", index=True, copy=False,
        ondelete="set null",
        help="The CRM lead this conversation belongs to. One lead carries as "
             "many conversations as the customer starts; a conversation "
             "belongs to at most one lead.")
    lead_is_open = fields.Boolean(compute="_compute_lead_is_open")
    lead_is_lead = fields.Boolean(compute="_compute_lead_is_lead", string="CRM Uses Leads")

    @api.depends("lead_id.active", "lead_id.stage_id.is_won")
    def _compute_lead_is_open(self):
        for conv in self:
            conv.lead_is_open = conv._omni_lead_open()

    @api.depends_context("uid")
    def _compute_lead_is_lead(self):
        """Whether CRM works with leads here: its new records are called so."""
        self.lead_is_lead = self.env.user.has_group("crm.group_use_lead")

    def _omni_lead_open(self):
        """Whether the linked deal is still being worked on: not won, not lost."""
        self.ensure_one()
        # sudo: an operator who has no CRM still must not start a second one
        lead = self.sudo().lead_id
        return bool(lead) and lead.active and not lead.stage_id.is_won

    @api.model
    def _history_link_fields(self):
        return super()._history_link_fields() + ["lead_id"]

    def _history_targets(self):
        # A lead is deleted freely by whoever works the pipeline, and
        # ondelete="set null" then clears the link. Filtering on truthiness
        # here is what keeps a stale write from mirroring into nothing.
        return super()._history_targets() + [
            record for record in (self.lead_id,) if record]

    def write(self, vals):
        unnamed = self.browse()
        if vals.get("subject"):
            # a letter brings its subject after its message has made the deal
            unnamed = self.filtered(lambda conv: not conv.subject and conv.sudo().lead_id.name in {
                conv._omni_lead_name(), conv._omni_in_company_language()._omni_lead_name()})
        result = super().write(vals)
        for conv in unnamed:
            conv.sudo().lead_id.name = conv.subject
        if vals.get("partner_id"):
            # the deal of a request can be older than its contact
            for conv in self:
                if conv._omni_lead_open() and not conv.sudo().lead_id.partner_id:
                    lead = conv.sudo().lead_id
                    # the company goes along: crm would count it again, and a deal of nobody would lose it
                    lead.write({"partner_id": conv.partner_id.id, "company_id": lead.company_id.id})
        return result

    # ---- a deal for every new request

    def _omni_episode_open(self, when, quiet_since=None):
        current = self._omni_episode_current()
        episode = super()._omni_episode_open(when, quiet_since)
        if episode != current and self.account_id.create_lead_auto and not self._omni_lead_open() \
                and self.filtered_domain(self._omni_queue_domain()):
            self._omni_create_lead_auto()
        return episode

    def _omni_in_company_language(self):
        return self.with_context(lang=self.account_id.company_id.partner_id.lang)

    def _omni_create_lead_auto(self):
        """The deal of a request that has just come in. The message matters more than the deal: a failure goes to
        the error log and the message stays."""
        self.ensure_one()
        company = self.account_id.company_id
        # a webhook runs as nobody: the deal is made by the system, in the language of the company
        conv = self._omni_in_company_language().with_user(SUPERUSER_ID).with_company(company).with_context(
            omni_keep_history=True)
        try:
            with self.env.cr.savepoint():
                values = conv._prepare_lead_values()
                values["user_id"] = conv.operator_id.id or conv.account_id.default_user_id.id
                # crm leaves a deal of nobody without a company, and then every company sees it
                values["company_id"] = company.id
                conv.lead_id = conv.env["crm.lead"].create(values)
        except Exception as err:  # noqa: BLE001
            _logger.exception("No deal for conversation %s", self.id)
            self.env["omnichannel.error.log"].sudo().log(
                "internal", "Failed to create a deal from a new request",
                account=self.account_id, conversation_id=self.id, technical=str(err))

    # ---- the button

    def action_create_lead(self):
        """Open a lead seeded from this conversation, already linked to it.

        Refuses while the linked lead is open: quietly creating a second one
        would split a single customer's history across two records and leave
        the first looking abandoned. Re-pointing an existing link is the Lead
        field's job. Once the lead is won or lost the customer can come back
        with something new; the closed one keeps its history.
        """
        self.ensure_one()
        if self._omni_lead_open():
            raise UserError(_(
                "This conversation is already linked to the lead \"%s\". "
                "Change the Lead field to point it somewhere else.",
                self.sudo().lead_id.name))
        lead = self.env["crm.lead"].create(self._prepare_lead_values())
        self.with_context(omni_keep_history=True).lead_id = lead
        return {
            "type": "ir.actions.act_window",
            "name": _("Lead"),
            "res_model": "crm.lead",
            "res_id": lead.id,
            "view_mode": "form",
        }

    def _omni_lead_name(self):
        """What a lead is called when the conversation has no subject."""
        return _(
            "%(channel)s conversation with %(customer)s",
            channel=self.channel_id.name or _("Chat"),
            customer=self.partner_id.display_name or self.identity_id.display_name or self.name)

    def _prepare_lead_values(self):
        """Seed a lead from what the channel already knows about the customer.

        ``type`` is deliberately absent: ``crm.lead`` computes it from whether
        the user has the Leads feature enabled, and forcing "lead" on an
        installation that works straight in opportunities would create a
        record its own pipeline never shows.
        """
        self.ensure_one()
        identity = self.identity_id
        partner = self.partner_id
        return {
            "name": self.subject or self._omni_lead_name(),
            "partner_id": partner.id or False,
            # contact_name is the free-text stand-in crm.lead uses while no
            # contact exists; filling both would show the customer twice.
            "contact_name": False if partner else (
                identity.display_name or False),
            "email_from": identity.email or partner.email or False,
            "phone": identity.phone or partner.phone or False,
            "user_id": self.operator_id.id or self.env.uid,
        }
