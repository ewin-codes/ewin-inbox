from odoo import api, models


class OmnichannelConnector(models.AbstractModel):
    _name = "omnichannel.connector"
    _description = "Omnichannel Connector Contract"

    # The one method the job queue may call on a connector. A webhook that
    # cannot be processed in its own request is retried through the queue,
    # which runs as superuser — so the entry point is published here by name
    # rather than every connector method being reachable by default.
    # See omnichannel.job._resolve_target.
    _job_methods = frozenset({"parse_webhook_job"})

    def validate_configuration(self, account):
        raise NotImplementedError

    def connect(self, account):
        raise NotImplementedError

    def disconnect(self, account):
        raise NotImplementedError

    def register_webhook(self, account):
        raise NotImplementedError

    def remove_webhook(self, account):
        raise NotImplementedError

    def parse_webhook(self, account, payload, headers):
        """Return a list of normalized event dicts (universal format)."""
        raise NotImplementedError

    def normalize_incoming_message(self, account, provider_event):
        raise NotImplementedError

    def send_message(self, account, message):
        raise NotImplementedError

    def send_attachment(self, account, message, attachment):
        raise NotImplementedError

    def download_attachment(self, account, provider_attachment):
        raise NotImplementedError

    def get_external_profile(self, account, external_user_id):
        raise NotImplementedError

    def handle_provider_error(self, account, error):
        raise NotImplementedError

    @api.model
    def chat_features(self, account):
        """What the conversation's chat offers for this channel, beyond text.

        Keys, all optional and false when absent:

        * ``reply``: a reply can answer a particular message and the customer
          sees which one;
        * ``react``: the operator's reaction reaches the customer;
        * ``react_single``: the channel keeps one reaction per sender, a new
          one replacing the last;
        * ``react_emojis``: the only reactions the channel accepts.

        The chat shows only what reaches the customer: an arrow or a smile
        that ends in the Inbox alone would tell the operator something
        happened that did not.
        """
        return {}

    @api.model
    def send_reaction(self, account, message, content, action):
        """Put the operator's reaction on ``message`` in the customer's
        channel (``action`` is "add" or "remove"). Called only for a channel
        whose ``chat_features`` offer ``react``; the default does nothing."""
        return None

    @api.model
    def send_typing(self, account, conversation, typing=True):
        """Show the customer that a reply is being written, where the channel
        can; ``typing=False`` ends the hint (the reply was sent, or none is
        coming). Optional: the default does nothing. A channel that implements
        it swallows its own errors and logs them - a typing hint never fails
        the reply it announces."""
        return None

    # ---- the composer ----
    # Optional: a channel that has nothing to add leaves both alone.

    @api.model
    def composer_signature(self, conversation):
        """Plain text a reply starts with, below the operator's own words.

        The composer shows it the moment it opens and sends it as part of the
        reply, so what the operator sees is what the customer gets. Read for
        the current user — a personal signature is the writer's own.
        """
        return ""

    @api.model
    def composer_quote(self, conversation):
        """HTML the channel will send under the next reply on its own — the
        email quote of the conversation so far, for instance — shown folded
        under the composer so it is no surprise. Empty when there is none."""
        return ""

    @api.model
    def reply_blocked(self, conversation):
        """Why this conversation cannot be answered through the channel: a
        short text shown in place of the reply box. Empty when it can. A note
        is written either way."""
        return ""

    @api.model
    def _notify_ui(self, message, kind="success"):
        """A toast on the account form, and how a button answers.

        A provider failure is reported this way and never by raising. The
        failure path records what went wrong on the account - the error
        state, ``last_error``, a journal row - and Odoo commits a request
        only when it returns successfully, so raising rolls that record
        away with the rest of the request: the user reads the message and
        the form behind it comes back looking untouched by it. A danger
        toast says the same sentence and lets the write land, and it is
        sticky because a failure should not disappear on its own.

        A ``UserError`` stays right for what the user must fix *before*
        anything is attempted - a credential that is not set, a setting
        that is refused - because nothing has been written at that point.
        """
        return {
            "type": "ir.actions.client", "tag": "display_notification",
            "params": {"message": message, "type": kind,
                       "sticky": kind != "success"},
        }
