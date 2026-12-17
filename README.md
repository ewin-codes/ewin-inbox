# EWIN Inbox

Open-source omnichannel customer inbox for Odoo 20.

Receive and answer customer messages from Telegram, Email, Live Chat,
WhatsApp, Messenger, Instagram, Viber and the forms of your website in one
Odoo-native interface.

Messages are linked to Odoo contacts and mirrored into Discuss, with agent
assignment, delivery statuses, canned replies, retries and statistics.

Developed and maintained by [EWIN.codes](https://ewin.codes).

![Odoo](https://img.shields.io/badge/Odoo-20.0-714B67) ![License](https://img.shields.io/badge/license-LGPL--3-blue) ![Status](https://img.shields.io/badge/status-active%20development-orange) [![Odoo Apps](https://img.shields.io/badge/Odoo%20Apps-Omnichannel%20Inbox-714B67)](https://apps.odoo.com/apps/modules/20.0/ewin_omnichannel_inbox)

![EWIN Inbox: the queue as cards, the open conversation beside it](screenshots/inbox.png)

## Features

- A setup wizard: pick the channels, follow the short steps, and each
  connection is checked with the service before the next one
- One inbox for Telegram, Email, Live Chat, WhatsApp, Messenger, Instagram,
  Viber and website forms, with the same tools whatever the channel
- Requests from the forms of any website: it sends them to one address with a
  key, you answer from the Inbox, the customer gets an email and the answer comes
  back to the same conversation (`ewin_omnichannel_webform`)
- Conversations as cards beside the open one, like a messenger: the
  customer's avatar with the channel's logo, the start of the last message and
  its time; a click opens the conversation on the right, the arrow keys move
  through the list
- One round search field over the cards finds a customer by name or a
  conversation by any word of its messages, notes included; Odoo's filters and
  groupings wait behind its icon, which counts the ones on. A magnifier in the
  conversation's header searches its own messages and scrolls to the one you pick
- The thread reads like a chat: the customer on the left, your team on the
  right, internal notes in amber
- One reply card: a reply tab named after the customer's channel (**Reply in
  Telegram**) and an **Internal note** tab, attachments and quick replies at
  hand, Send on Enter or Ctrl+Enter as set in the settings
- Priority stars and tags in the conversation's header, changed there with a
  click; the list is filtered by either
- Unread like a messenger, for each operator: a red count on the card until
  you have read the new messages, a grey one while they wait for an answer;
  the menu badges count conversations the same way
- **Inbox** holds only what waits for an operator: new and open conversations
  nobody has taken. A reply moves a conversation to **Pending Customer** by
  itself, and the customer's next message brings it back
- Replying to an unassigned conversation takes it; **Take** claims one without
  writing
- Scheduled replies: the arrow beside Send picks a moment, the reply waits in
  a counted **Scheduled** list of its own and can be rewritten, rescheduled,
  sent early or cancelled until it leaves
- Email replies that read like email: the conversation so far quoted under
  each reply, and the operator's and the company's signatures
- Realtime list and thread, no manual reload
- Every conversation mirrored into Odoo Discuss; a reply typed there reaches
  the customer too
- Customer history: every message copied into the chatter of the linked
  contact, and of the linked CRM lead with `ewin_omnichannel_crm`
- CRM deals from a conversation with one button, or from every new request by
  themselves, set for each connection (`ewin_omnichannel_crm`)
- Telegram alerts: the assigned operator, or the team chat, gets a message in
  Telegram the moment a customer writes, with a link back into the
  conversation (`ewin_omnichannel_notify_telegram`)
- Close reasons: optional or mandatory, from a list you edit
- A phone layout: the list first, a tap opens the conversation full screen,
  its buttons behind one menu
- Delivery and read statuses where the channel reports them, a retry queue
  and an error log
- Statistics on one page: requests, answers, first response, time to resolve,
  messages by day, channels, operators and tags; a click on a number opens
  what it counts
- Interface in English, Spanish, French, German, Brazilian Portuguese,
  Russian and Ukrainian

## Screenshots

The data below is fictional, a furniture store with four operators.

**A conversation.** Noah writes from Telegram; the priority and the tags stand
in the header beside the buttons. His messages are on the left, the
operator's reply and an internal note on the right, the next answer being
typed in the reply card.

![A conversation](screenshots/conversation.png)

**Scheduled replies.** A reply waiting for tomorrow morning, opened from the
Scheduled button on the reply card. It can be edited, sent now or cancelled.

![Scheduled replies](screenshots/scheduled-replies.png)

**Email.** The subject sits in the header; a reply goes out as an email, the
conversation so far quoted below it.

![An email conversation](screenshots/email.png)

**Discuss.** Every conversation is mirrored into a Discuss channel that carries
the channel's own avatar. A reply typed there goes to the customer too.

![Discuss mirror](screenshots/discuss.png)

**On a phone.** The conversation takes the whole screen, the reply card fits
its width.

<img src="screenshots/phone.png" alt="A conversation on a phone" width="320">

**Statistics.** A week on one page: requests, messages and the first response by
day, channels, operators and tags. Every number opens the list behind it.

![Statistics](screenshots/statistics.png)

**Connecting channels.** The setup wizard: pick the channels, then go through a
short step for each.

![The setup wizard](screenshots/setup-wizard.png)

![Connecting a Telegram bot](screenshots/channel-setup.png)

## Channel status

| Channel | Status |
|---|---|
| Telegram | Tested |
| Email | Tested |
| Live Chat | Tested |
| WhatsApp | Tested |
| Messenger | Tested |
| Instagram | Tested |
| Viber | Tested |
| Website forms | Tested |

**Tested** means manually verified using a real provider account.

## Installation

On the Odoo Apps Store EWIN Inbox is called
[Omnichannel Inbox](https://apps.odoo.com/apps/modules/20.0/ewin_omnichannel_inbox):
one free download with the inbox, seven channels and the Telegram alerts. From
this repository:

1. Clone the repository (branch `20.0`).
2. Add the repository path to the Odoo `addons_path`.
3. Update the Apps list.
4. Install **Omnichannel Inbox** (`ewin_omnichannel_inbox`). The app in the menu
   is EWIN Inbox; its setup wizard connects the channels.
5. Two add-ons are installed on their own, because each needs another Odoo app:
   **Omnichannel Inbox: CRM** (`ewin_omnichannel_crm`) needs CRM,
   **Omnichannel: Live Chat** (`ewin_omnichannel_livechat`) needs Website.
6. Grant your operators their EWIN Inbox role. The `admin` user gets the
   Administrator role on install.

Or install from the command line:

```bash
odoo -d <db> -i ewin_omnichannel_inbox --stop-after-init
```

To have only some of the channels, install the core with the ones you need
instead, for example `-i ewin_omnichannel_core,ewin_omnichannel_telegram`.

> Menus that read `omnichannel.*` are visible only to users in an EWIN Inbox
> security group. The install puts the `admin` user into **EWIN Inbox /
> Administrator**; any other user needs a role granted on their user form.

## Requirements

- Odoo 20 (Odoo 19: branch `19.0`, Odoo 18: branch `18.0`)
- Public HTTPS endpoint for WhatsApp, Messenger, Instagram, Viber and website
  forms; Telegram, Email and Live Chat work without one
- Provider accounts and API credentials for selected channels
- IMAP and SMTP credentials for Email

## Limitations

- WhatsApp and Instagram are subject to Meta API rules and messaging windows.
- Delivery and read statuses depend on provider capabilities.
- The module does not bypass provider verification or messaging restrictions.

## Support

For bug reports, use GitHub Issues.

For implementation, customization and commercial support:

info@ewin.codes

## License

Licensed under the GNU Lesser General Public License v3.0.
See [LICENSE](LICENSE).

Copyright © 2026 EWIN.codes

---

## Architecture

EWIN Inbox is a shared, channel-agnostic core plus one thin connector addon per
channel. Adding a channel means writing an API client, a payload normalizer and a
webhook/poll entry point, not re-implementing the inbox.

```mermaid
flowchart LR
    P["Providers<br/>Telegram · WhatsApp · Email · Instagram<br/>Messenger · Viber · Live Chat · Website forms"]
    subgraph Connector["Connector addon, one per channel"]
      W[webhook / poll] --> N[normalizer]
      S[send_message] --> A[api_client]
    end
    subgraph Core["ewin_omnichannel_core"]
      R[routing_service] --> V[identity + conversation] --> M[message] --> D[(Discuss mirror)]
      M -->|operator reply| Q[retry queue]
    end
    P -->|inbound| W
    N --> R
    Q --> S
    A -->|outbound| P
```

- **`ewin_omnichannel_core`** owns the domain: channels, accounts, identities,
  conversations, messages, the routing service, the retry job queue, the Discuss
  mirror, reporting and canned templates. It knows nothing about any specific
  provider.
- **Customer history.** A conversation can be linked to a contact and, with
  `ewin_omnichannel_crm`, to a CRM lead. Every message is then copied into that
  record's chatter as an internal note, live, so the customer's own history holds
  what was said on any channel. One lead carries as many conversations as the
  customer starts; unlinking removes exactly the copies linking created.
- **Connector addons** implement one abstract contract (`omnichannel.connector`):
  parse an inbound provider event into a universal shape, and send an outbound
  message. Inbound always flows through `routing_service.process_event`; outbound
  always flows through `connector.send_message`.

Each module documents its own setup, security model and limits; follow the
links below.

| Channel | Module | Transport |
|---|---|---|
| | [`ewin_omnichannel_core`](ewin_omnichannel_core/README.md) | Shared domain, required by every connector |
| Telegram | [`ewin_omnichannel_telegram`](ewin_omnichannel_telegram/README.md) | Bot webhook, or polling once a minute where Odoo is not on the internet |
| Email | [`ewin_omnichannel_email`](ewin_omnichannel_email/README.md) | IMAP poll + SMTP |
| Live Chat | [`ewin_omnichannel_livechat`](ewin_omnichannel_livechat/README.md) | In-process (no webhook) |
| WhatsApp | [`ewin_omnichannel_whatsapp`](ewin_omnichannel_whatsapp/README.md) | Meta Cloud API (Graph) |
| Messenger | [`ewin_omnichannel_messenger`](ewin_omnichannel_messenger/README.md) | Meta Graph API (Pages) |
| Instagram | [`ewin_omnichannel_instagram`](ewin_omnichannel_instagram/README.md) | Instagram Graph API (business login) |
| Viber | [`ewin_omnichannel_viber`](ewin_omnichannel_viber/README.md) | Bot webhook |
| Website forms | [`ewin_omnichannel_webform`](ewin_omnichannel_webform/README.md) | HTTP API with a key; replies over the Email connector |

Three modules are not channels:

| Module | What it adds |
|---|---|
| [`ewin_omnichannel_inbox`](ewin_omnichannel_inbox/README.md) | Holds no code: installs the core, seven channels and the Telegram alerts at once |
| [`ewin_omnichannel_crm`](ewin_omnichannel_crm/README.md) | Links conversations to CRM leads and mirrors their texts into the lead's history |
| [`ewin_omnichannel_notify_telegram`](ewin_omnichannel_notify_telegram/README.md) | Notifies operators in Telegram when a customer writes: a second bot, not the connector's |

All modules use Odoo model names in the `omnichannel.*` namespace (e.g.
`omnichannel.conversation`); only the Odoo *module* names carry the `ewin_` prefix.

## Repository layout

```
ewin_omnichannel_inbox/       # everything at once: the core, seven channels and the alerts
ewin_omnichannel_core/        # shared domain + services + Discuss mirror + reporting
ewin_omnichannel_telegram/    # Telegram bot connector
ewin_omnichannel_email/       # Email (IMAP/SMTP) connector
ewin_omnichannel_livechat/    # Website Live Chat connector (in-process, no webhook)
ewin_omnichannel_whatsapp/    # WhatsApp Business (Meta Cloud API) connector
ewin_omnichannel_messenger/   # Facebook Messenger (Pages) connector
ewin_omnichannel_instagram/   # Instagram Direct (business login) connector
ewin_omnichannel_viber/       # Viber bot connector
ewin_omnichannel_webform/     # Website forms: an HTTP API with a key, replies by email
ewin_omnichannel_crm/         # CRM bridge: conversations ↔ leads (optional)
ewin_omnichannel_notify_telegram/  # Telegram notifications for operators (optional)
```

## Security

- Provider secrets (tokens, app secrets) are stored under an admin-only security
  group and never logged.
- Webhooks are authenticated per provider (e.g. WhatsApp and Instagram validate the
  `X-Hub-Signature-256` HMAC over the raw body with the Meta App Secret, constant-time;
  a website form sends the secret key of its connection),
  and every connector fails closed: no secret configured means the request is rejected,
  not waved through.
- Mail transports verify the server's certificate (IMAP and SMTP, implicit TLS and
  STARTTLS alike) before the mailbox password is sent.
- The retry queue calls only methods a model has published for it, and the cron that
  drains it runs as superuser, so that list is the whole of what it can be asked to do.
- The Discuss mirror of a conversation is authorized to the inbox operator group, and a
  reply typed there reaches the customer only if its author may write the conversation.
- Real secrets never live in the repo: provider credentials are entered in Odoo, and
  any local runtime config (`odoo.conf`, `.env`, certificates) is git-ignored.

## Contributing

Bug reports and pull requests are welcome, see [CONTRIBUTING.md](CONTRIBUTING.md).
For security reports, see [SECURITY.md](SECURITY.md).
