from odoo import _, fields, models

# Mailbox providers whose servers the wizard knows: domain -> (imap host, imap port, smtp host, smtp port, smtp
# security, provider name, the page of app passwords). Each of them lets an app in only with an app password.
EMAIL_PRESETS = {}
for _domains, _preset in (
    (("gmail.com", "googlemail.com"),
     ("imap.gmail.com", 993, "smtp.gmail.com", 587, "starttls", "Gmail", "https://myaccount.google.com/apppasswords")),
    (("yandex.ru", "ya.ru", "yandex.com"),
     ("imap.yandex.ru", 993, "smtp.yandex.ru", 465, "ssl", "Yandex Mail", "https://id.yandex.ru/security/app-passwords")),
    (("mail.ru", "bk.ru", "inbox.ru", "list.ru"),
     ("imap.mail.ru", 993, "smtp.mail.ru", 465, "ssl", "Mail.ru", "https://account.mail.ru/user/2-step-auth/passwords/")),
    (("icloud.com", "me.com"),
     ("imap.mail.me.com", 993, "smtp.mail.me.com", 587, "starttls", "iCloud Mail", "https://account.apple.com/account/manage")),
):
    for _domain in _domains:
        EMAIL_PRESETS[_domain] = _preset

# Microsoft lets no app into IMAP and SMTP with a password; its sign-in (OAuth) is not there yet
MICROSOFT_DOMAINS = ("outlook.com", "hotmail.com", "live.com", "msn.com")

# What the connection check writes when a server answered and refused the login (the IMAP and the SMTP side); a
# server that could not be reached reads "cannot reach" and is not a refused password
REFUSED_MARKERS = ("imap login refused", "authentication failed")

SERVER_FIELDS = ("imap_host", "imap_port", "smtp_host", "smtp_port", "smtp_security")


def _domain(address):
    return address.rsplit("@", 1)[-1].strip().lower() if "@" in (address or "") else ""


class OmnichannelSetupWizard(models.TransientModel):
    """The Email step of the setup wizard: a mailbox address and its password; the servers of known providers are
    filled in. An email connection cannot exist without its address, so its draft is made on the first address."""

    _inherit = "omnichannel.setup.wizard"

    # An Outlook address stays here and makes no draft: such a mailbox cannot connect, its password is not kept
    email_typed_address = fields.Char()

    def _omni_setup_draft_on_enter(self):
        return self.current_code != "email" and super()._omni_setup_draft_on_enter()

    def _omni_setup_microsoft_text(self):
        return _("Outlook and Microsoft 365 mailboxes are not supported yet; write to us: info@ewin.codes")

    def _omni_setup_email_address(self):
        return self.email_typed_address or self.account_id.sudo().email_address or ""

    def _omni_setup_step_email(self):
        account = self.account_id.sudo()
        address = self._omni_setup_email_address()
        domain = _domain(address)
        preset = EMAIL_PRESETS.get(domain)
        fields = [
            {"name": "address", "label": _("Mailbox address"), "type": "email", "value": address,
             "placeholder": _("name@company.com"), "refresh": True, "required": True,
             "hint": _("Customers write to this address; replies go from it.")},
            {"name": "password", "label": _("Password"), "type": "secret", "value": "",
             "saved": bool(account.email_password), "placeholder": _("Paste the password"),
             "hint": _("The password is kept only in your Odoo."), "required": True},
            {"name": "from_name", "label": _("Sender name"), "type": "text", "value": account.email_from_name or "",
             "placeholder": (account.company_id or self.env.company).name,
             "hint": _("Customers see it as the sender of your letters. Empty: the name of the company.")},
        ]
        if domain and not preset and domain not in MICROSOFT_DOMAINS:
            fields += [
                {"name": "imap_host", "label": _("IMAP server (incoming)"), "type": "text", "size": "wide",
                 "value": account.email_imap_host or "", "placeholder": f"imap.{domain}"},
                {"name": "imap_port", "label": _("IMAP port"), "type": "number", "size": "small",
                 "value": str(account.email_imap_port or 993)},
                {"name": "smtp_host", "label": _("SMTP server (outgoing)"), "type": "text", "size": "wide",
                 "value": account.email_smtp_host or "", "placeholder": f"smtp.{domain}"},
                {"name": "smtp_port", "label": _("SMTP port"), "type": "number", "size": "small",
                 "value": str(account.email_smtp_port or 587)},
                {"name": "smtp_security", "label": _("SMTP security"), "type": "select",
                 "value": account.email_smtp_security if account.email_smtp_security in ("starttls", "ssl")
                 else "starttls",
                 "options": [["starttls", "STARTTLS"], ["ssl", "SSL/TLS"]]},
            ]
        instructions = []
        if preset:
            instructions.append({
                "title": _("%s needs an app password, not your usual one", preset[5]),
                "text": _("Turn on two-step sign-in in the account, then make an app password and paste it below."),
                "url": preset[6], "url_label": _("Open app passwords"),
            })
        notes = []
        if domain in MICROSOFT_DOMAINS:
            notes.append({"title": _("Outlook is not supported yet"), "text": self._omni_setup_microsoft_text()})
        return {
            "title": _("Connect a mailbox"),
            "lead": _("Letters to this address land in the Inbox, replies go from it."),
            "instructions": instructions,
            "fields": fields,
            "notes": notes,
        }

    def _omni_setup_write_email(self, fields):
        address = (fields.get("address") or "").strip()
        if address:
            self.email_typed_address = address if _domain(address) in MICROSOFT_DOMAINS else False
        if self.email_typed_address:
            return
        account = self.account_id or self._omni_setup_account(create=False)
        if not account and not address:
            return
        if not account:
            account = self._omni_setup_account(vals={"email_address": address})
        vals = {}
        old_domain = _domain(account.sudo().email_address)
        if address:
            vals["email_address"] = address
        domain = _domain(address or account.sudo().email_address)
        preset = EMAIL_PRESETS.get(domain)
        if domain != old_domain and not preset:
            # another provider: the servers of the old one would only mislead
            vals.update(email_imap_host=False, email_smtp_host=False)
        if preset:
            vals.update(email_imap_host=preset[0], email_imap_port=preset[1], email_imap_ssl=True,
                        email_smtp_host=preset[2], email_smtp_port=preset[3], email_smtp_security=preset[4])
        else:
            if fields.get("imap_host"):
                vals["email_imap_host"] = fields["imap_host"].strip()
            if fields.get("smtp_host"):
                vals["email_smtp_host"] = fields["smtp_host"].strip()
            for key in ("imap_port", "smtp_port"):
                if str(fields.get(key) or "").strip().isdigit():
                    vals[f"email_{key}"] = int(fields[key])
            if fields.get("smtp_security") in ("starttls", "ssl"):
                vals["email_smtp_security"] = fields["smtp_security"]
        if "from_name" in fields:
            vals["email_from_name"] = (fields["from_name"] or "").strip()
        if fields.get("password"):
            vals["email_password"] = fields["password"]
        account.sudo().write(vals)

    def _omni_setup_check_email(self):
        account = self.account_id
        address = self._omni_setup_email_address()
        if not address:
            return _("Type the mailbox address")
        domain = _domain(address)
        if domain in MICROSOFT_DOMAINS:
            return self._omni_setup_microsoft_text()
        if not account.sudo().email_password:
            return _("Type the password")
        if not account.sudo().email_imap_host or not account.sudo().email_smtp_host:
            return _("Type the IMAP and SMTP servers of the mailbox")
        account.action_email_check_connection()
        if account.state == "connected":
            return False
        message = account.last_error or _("The check did not pass.")
        refused = any(marker in message.lower() for marker in REFUSED_MARKERS)
        if refused and domain in EMAIL_PRESETS:
            return _("%s did not take the password: it needs an app password, not your usual one",
                     EMAIL_PRESETS[domain][5])
        if refused:
            message = _("The mail server did not take the address and password")
        if domain not in EMAIL_PRESETS:
            message = "%s\n%s" % (message, self._omni_setup_microsoft_text())
        return message

    def _omni_setup_hint(self, account):
        if account.channel_code == "email" and account._get_public_address():
            return _("Send a letter to %s: it appears in the Inbox.", account._get_public_address())
        return super()._omni_setup_hint(account)
