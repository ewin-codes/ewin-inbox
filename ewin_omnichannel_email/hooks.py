def keep_sender_names(env):
    """Up to 1.5 a mailbox without a sender name wrote to customers under the name of its connection. The name a
    person gave it stays their sender; the one the setup gave ("Email", in the language of whoever ran it) goes."""
    card = env["omnichannel.setup.channel"].search([("code", "=", "email")])
    given = {card.with_context(lang=lang).name for lang, _name in env["res.lang"].get_installed()}
    mailboxes = env["omnichannel.account"].with_context(active_test=False).search(
        [("channel_code", "=", "email"), ("email_from_name", "in", (False, ""))])
    for mailbox in mailboxes:
        if mailbox.name not in given:
            mailbox.email_from_name = mailbox.name
