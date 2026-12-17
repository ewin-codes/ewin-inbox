from odoo import _, fields, models

from ..tools.fields import host

NO_EMAIL = "no email"  # a choice of the step, not a name of a field

# What a developer copies. The key is not in them: the example ends up in chats and repositories.
CURL_EXAMPLE = """\
# The key stays on your server: never put it into the code of a page
curl -X POST '%(url)s' \\
  -H 'Authorization: Bearer YOUR_KEY' \\
  -H 'Content-Type: application/json' \\
  -d '{
    "request_id": "1001",
    "name": "Anna",
    "email": "anna@example.com",
    "phone": "+34 600 000 000",
    "message": "How much is it?",
    "page": "https://example.com/contact",
    "lang": "en"
  }'"""

WORDPRESS_EXAMPLE = """\
// Call it on the server, once your form has saved the request
$response = wp_remote_post( '%(url)s', array(
    'timeout' => 10,
    'headers' => array(
        'Authorization' => 'Bearer YOUR_KEY', // keep the key in wp-config.php
        'Content-Type'  => 'application/json',
    ),
    'body' => wp_json_encode( array(
        'request_id' => $request_id, // the same number again is not a second request
        'name'       => $name,
        'email'      => $email,
        'message'    => $message,
    ) ),
) );
$accepted = 200 === wp_remote_retrieve_response_code( $response ); // if not, send it again later"""


class OmnichannelSetupWizard(models.TransientModel):
    """The Website forms step of the setup wizard: the address and the key for the website, the mailbox that answers,
    and a request that has really arrived."""

    _inherit = "omnichannel.setup.wizard"

    form_without_email = fields.Boolean()

    def _omni_form_mailboxes(self):
        return self.env["omnichannel.account"].search([
            ("channel_code", "=", "email"), ("state", "=", "connected"), ("company_id", "=", self.env.company.id)])

    def _omni_setup_select(self, codes):
        """Requests are answered by email: without a mailbox its step comes first."""
        if "webform" in codes and "email" not in codes and not self._omni_form_mailboxes():
            codes = [*codes, "email"]
        return super()._omni_setup_select(codes)

    def _omni_form_no_mailbox(self):
        return _("Connect a mailbox first: your replies go out of it")

    def _omni_setup_step_webform(self):
        account = self.account_id.sudo()
        mailboxes = self._omni_form_mailboxes()
        url = account.form_webhook_url
        fields = [{
            "name": "website", "label": _("Website address"), "type": "text", "value": account.form_website or "",
            "placeholder": "https://example.com", "required": True,
        }]
        notes = []
        if mailboxes:
            chosen = account.form_mailbox_id if account.form_mailbox_id in mailboxes else mailboxes[0]
            fields.append({
                "name": "mailbox", "label": _("Replies go from"), "type": "select", "value": str(chosen.id),
                "options": [[str(box.id), box.email_address or box.name] for box in mailboxes]})
        else:
            notes.append({"title": self._omni_form_no_mailbox(),
                          "text": _("Go back, pick Email and connect it, then come back to this step.")})
        last = account.form_last_request or {}
        if last and not last.get("email"):
            fields.append({
                "name": "email_field", "label": _("Which field holds the email?"), "type": "select",
                "value": NO_EMAIL if self.form_without_email else account.form_email_field or "",
                "options": [["", _("Choose the field")]] + [
                    [name, f"{name}: {value[:60]}"] for name, value in last.get("fields") or []
                ] + [[NO_EMAIL, _("The form has no email")]]})
        notes += [
            {"title": _("Keep the captcha on your website"), "info": True,
             "text": _("A bot that fills in the form sends a real request, and it lands in the Inbox.")},
            {"title": _("Make the email a required field"), "info": True,
             "text": _("Replies from the Inbox go by email: a request without one can only be read.")},
        ]
        return {
            "title": _("Connect the forms of your website"),
            "lead": _("Every request becomes a conversation; you answer it right in Odoo, the customer gets an email."),
            "instructions": [
                {"title": _("Give the address and the key to whoever looks after your website"),
                 "text": _("The website keeps its requests as before and sends a copy of each one here.")},
                {"title": _("Send a request from your form"), "text": _("Type an email of your own in it.")},
                {"title": _("Press Check and continue")},
            ],
            "more": {
                "title": _("Is the website made in a builder, such as Tilda?"),
                "text": _("Open \"One address with the key\" below and paste that address where the builder asks for "
                          "a webhook: in Tilda it is the Webhook service for forms."),
            },
            "fields": fields,
            "copy": [
                {"label": _("Address"), "value": url},
                {"label": _("Key"), "value": account.form_key or "", "secret": True},
                {"label": _("Example for a developer: curl"), "value": CURL_EXAMPLE % {"url": url}, "folded": True},
                {"label": _("Example for a developer: WordPress"), "value": WORDPRESS_EXAMPLE % {"url": url},
                 "folded": True},
                {"label": _("One address with the key, for a website builder"),
                 "value": f"{url}?key={account.form_key or ''}", "secret": True, "folded": True},
            ],
            "notes": notes,
            "needs_public_url": True,
        }

    def _omni_setup_write_webform(self, fields):
        account = self._omni_setup_account().sudo()
        vals = {}
        if "website" in fields:
            website = (fields["website"] or "").strip()
            vals["form_website"] = website
            # the connection is called by its website until somebody gives it a name
            if host(website) and account.name in (self.current_line_id.name, host(account.form_website)):
                vals["name"] = host(website)
        if "mailbox" in fields:
            vals["form_mailbox_id"] = next(
                (box.id for box in self._omni_form_mailboxes() if str(box.id) == str(fields["mailbox"])), False)
        if fields.get("email_field"):
            self.form_without_email = fields["email_field"] == NO_EMAIL
            vals["form_email_field"] = False if self.form_without_email else fields["email_field"]
        account.write(vals)

    def _omni_setup_check_webform(self):
        account = self._omni_setup_account().sudo()
        missing = self._omni_setup_missing()
        if missing:
            return missing
        if not host(account.form_website):
            return _("Type the website address, for example https://example.com")
        if account.form_mailbox_id not in self._omni_form_mailboxes():
            return self._omni_form_no_mailbox()
        last = account.form_last_request
        if not last:
            return _("No request has arrived yet. Send one from your form and press Check again")
        if not last.get("email") and not self.form_without_email:
            if account.form_email_field:
                return _("Send one more request and press Check")
            return _("The request has arrived, but its email was not recognized. Choose the field that holds it")
        account.write({"state": "connected", "last_error": False})
        return False

    def _omni_setup_hint(self, account):
        if account.channel_code == "webform":
            return _("Send a request from your website: it appears in the Inbox.")
        return super()._omni_setup_hint(account)
