# EWIN Inbox — Core

The channel-agnostic heart of **EWIN Inbox**. It owns the whole conversation
domain — identities, conversations, messages, routing, the retry queue, the
Discuss mirror and reporting — and knows nothing about any specific messaging
provider. Every channel (Telegram, Email, Live Chat, WhatsApp, Messenger,
Instagram, Viber) is a thin addon that implements one contract against this
core.

Depends on `base`, `mail`, `contacts`.

## What it does

- **One inbox for every channel.** Conversations from all connected accounts
  land in the same list, with the same assignment, tagging, priority and
  reply tooling regardless of where the message came from.
- **Contact matching.** An inbound message is resolved to an
  `omnichannel.identity` (the customer as the provider knows them) and, from
  there, to a `res.partner`. The same person writing again reuses the existing
  identity, contact and open conversation — no duplicates. The conversation
  header shows the channel's logo, the contact name and the identity's channel
  address, so a display name shared by two people is never ambiguous; the
  block under the name has the whole address with a button that copies it.
  The connection a customer wrote to is read only there, and shown only when
  the channel has more than one: a reply through another would not reach them.
- **Tags and priority.** Both stand on the line above the conversation, between
  the buttons and the status, and change there without opening the block (which
  has them too). As the line narrows the buttons go into *Actions* one by one,
  then the tags are counted (*+3*), then they become one button with their
  number. On a phone both are in the conversation's menu. The filter menu over the
  list has the tags and an *Important* filter, and a card carries one star for
  a high priority, two for an urgent one.
- **Replying takes the conversation.** Answering an unassigned conversation
  assigns it to you — there is no separate Take click on the normal path. An
  internal note does not take it (writing a note is not answering the
  customer), and an existing assignment is never overridden, so a colleague's
  conversation stays theirs. The **Take** button remains for claiming a
  conversation without writing anything yet.
- **Realtime.** New messages and assignment changes are pushed over the bus to
  the assigned operator, so the open thread and the conversation list update
  without a manual reload.
- **Inbox is the queue.** It lists the conversations nobody has taken that
  still need an answer — *New* and *Open*, unassigned. Taking one moves it to
  **My Conversations**; dropping the *Unassigned* facet shows the whole
  floor's active work.
- **Counters on the menu.** **Inbox** and **My Conversations** each wear a
  badge counting conversations, not messages: red with the number that hold
  something the reader has not read, otherwise a plain one with the length of
  the list. Both move on their own over the bus, so nobody has to walk the
  menu to find out whether it holds anything new.
- **Discuss mirror.** Every conversation is mirrored into a `discuss.channel`,
  so operators get native Odoo unread badges and notifications, and can reply
  either from the Inbox composer or straight from Discuss — both paths reach
  the customer. The channel is authorized to the operator group, and a reply
  typed there is only forwarded to the customer if its author may write the
  conversation.
- **Delivery lifecycle.** Messages carry a real state machine
  (`received` → `scheduled` → `queued` → `processing` → `sent` → `delivered` →
  `read`, plus `failed` / `cancelled`), so a reply that never arrived is
  visible instead of silently lost. A failed reply shows the reason under its
  bubble with a Retry button, which sends it again once the cause is fixed.
- **Retry queue.** The first send attempt is synchronous, inside the operator's
  own request. Only failures fall back to `omnichannel.job` with exponential
  retries, so a healthy send is instant and a flaky provider does not block
  the UI.
- **A composer that keeps the lines.** The reply box is plain text and grows
  with what is written in it; a line break stays a line break and a blank
  line starts a new paragraph in the message the customer gets. A channel
  that signs its replies opens the composer with the signature under an empty
  first line, the caret on that line; anything the channel adds under the
  reply by itself — the email quote — is folded behind a `•••` at the bottom
  of the box and, unfolded, can be edited there; the edited copy is stored on
  the message (`quote_edited`, `quote_body`) and sent instead.
- **Quick replies.** Canned templates with a shortcut, optionally scoped to one
  channel, rendered against the current conversation.
- **Close reasons.** Closing a conversation can ask the operator why, from an
  admin-editable list of preset answers plus a free-text comment. The question
  is off by default and can be made optional or mandatory — mandatory means a
  conversation without an answer stays open. The reason is stored on the
  conversation and groupable in the Inbox and the reports. A reason belongs
  to one company or is shared by all of them, and a conversation only takes
  a reason of its own company or a shared one. Closing an already closed
  conversation changes nothing — who closed it, why and when stay as they
  were. A reopen clears the stored reason, including the automatic reopen
  when a customer writes into a closed thread or a scheduled reply goes out
  on one; the reopen posts the reason it cleared to the chatter, which from
  then on holds the only copy. A closed conversation cannot be set to
  *Wait for customer* — it has to be reopened first.
- **Setting a conversation aside reads it.** *Wait for customer* and closing
  mark the conversation read for everyone in its Discuss mirror: the ball is
  in the customer's court, and an unread number left on it would keep
  announcing work that is done.
- **Waiting for the customer.** *Wait for customer* parks a conversation in
  *Pending Customer* until the customer answers. Their next message ends the
  wait by itself, arriving unread: the conversation goes back to *Open* if it has an operator,
  and back to *New* — the queue the Inbox shows to whoever is free — if it
  does not.
- **Statistics.** An overview page counts requests (each "the customer wrote,
  the question was closed"): how many came in, got an answer, how fast, through
  which channel and who answered. Graph and pivot views over conversations and
  message volume stay beside it. See [Statistics](#statistics).

## Connecting channels

**EWIN Inbox → Configuration → Setup Wizard** opens a window that connects
channels one after another.

1. **Channels.** Pick the channels; each card says what it needs. Personal
   Telegram and WhatsApp accounts and a channel that is not on the list stand
   apart: EWIN connects them on request, the cards lead to the site. A channel
   whose module is missing links to Odoo Apps. A system administrator can
   install an available connector from the window: the page reloads and the
   window comes back on the next step. Other Inbox administrators are asked to
   turn to their Odoo administrator.
2. **One step per channel.** Telegram asks for the token of a new or an existing
   bot. Email asks for
   the address and password; the servers of Gmail, Yandex, Mail.ru and iCloud
   are filled in, other domains get the IMAP and SMTP fields, Microsoft 365 is
   not supported yet. Live Chat asks for the chat and who answers in it, and
   puts a new chat on a website that has none. WhatsApp, Messenger and
   Instagram ask for the values from the Meta app and give back the webhook
   address and verify token to paste there. Viber asks for the token of a bot
   Viber has issued. **Check and continue** checks the connection with the
   service and moves on once it is connected.
3. **Done** lists each connection with how to try it, and warns when Odoo is
   not reachable from the internet and a connected channel needs it to be
   (Viber and the Meta channels do, Telegram fetches its messages itself); the
   warning opens a short list of what to do about it.

The window writes into a draft connection. Leaving half way keeps the draft,
and the next wizard picks it up. Secrets typed in the window go to the
connection and never come back to the browser.

**Configuration → Channels** shows the same cards as a kanban: Connect for
what is not connected yet (it installs the connector when needed), Connections
and Add for what is. One connection opens as its form, several as a list.
**Configuration → Connections** lists the
connections themselves, with the technical settings in the form's *Advanced*
group. **Channel Types** (developer mode) keeps the technical channel records.
An Inbox without a connected channel offers the wizard on its empty screens to
Inbox administrators.

**More features**, the button in the top bar, opens the page of what EWIN sets
up on request: an AI consultant, personal accounts, other channels. Only Inbox
administrators see it, and Configuration → Settings can hide it. The links go
to `ewin.codes/go/inbox/` and carry only the topic and the reader's language;
the site picks the page. A module that brings one of these features extends
`omnichannel.extras.overview()` and fills the item's `status` and `action`.

### The configuration pages

The sections under Configuration share one header (`static/src/config`): the
title, Save and Cancel as buttons with words, an Actions button, and a guide
that says what the section is for and how to use it, opened and closed with
*How it works*. A record is saved with the button, and by itself when the user
leaves the page or, in a list, goes to another row; *Save* is inactive while
there is nothing to save and says *Saving...* while a save runs. A view gets the header
with `js_class="omni_config_list"` or `js_class="omni_config_form"`; the texts
of its guide go into `configSections`, by model, and a connector adds its own
the same way (see `ewin_omnichannel_whatsapp/static/src/template_section.js`).

## Data model

| Model | Purpose |
|---|---|
| `omnichannel.channel` | A channel *type* (Telegram, Email, …). Created by the connector addons as data. |
| `omnichannel.account` | One configured provider account. Holds credentials, defaults, the per-account `webhook_uuid`, and a `draft`/`connected`/`error`/`disabled` state. |
| `omnichannel.identity` | A customer as one provider knows them. Unique per `(account, external_id)`; links to `res.partner`. Its computed `handle` is the channel address to show an operator — `email`, `@username`, `phone` or the raw `external_id`, in that order. |
| `omnichannel.conversation` | A thread with one customer on one account. States `new`/`open`/`pending`/`closed`, priority, team, operator, tags, close reason, and the linked `discuss.channel`. Inherits `mail.thread`. |
| `omnichannel.message` | A single message, inbound or outbound, with type, body, attachments, provider ids and the delivery state machine — including `scheduled`, an operator-deferred reply waiting for its send time. |
| `omnichannel.episode` | A request: one "the customer wrote, the question was closed" inside a conversation, with its first replies and its close. What Statistics counts. |
| `omnichannel.event` | Raw provider events, deduplicated per `(account, external event id)` — this is what makes redelivered webhooks harmless. |
| `omnichannel.job` | The retry queue: `pending`/`running`/`done`/`failed`, `next_run_at`, `retry_count`, `max_retries`. |
| `omnichannel.team` | An operator team, used for routing and for the "my team" scope. |
| `omnichannel.tag` | Free-form conversation labels. A name is unique per company, and among the tags shared by every company. |
| `omnichannel.close.reason` | Preset answers for "why was this closed". Shipped with five defaults, editable under Configuration. |
| `omnichannel.template` | Canned reply with a shortcut, optionally channel-specific. |
| `omnichannel.error.log` | Operator-readable failure log, with the technical detail kept alongside the friendly text. |

`res.partner` gains `omni_source`, `omni_external_id`, `omni_username`,
`omni_first_contact`, the reverse `omni_identity_ids` and `omni_conversation_ids`,
plus a **Conversations** smart button on the contact form, so a contact created
from a chat still looks like an ordinary Odoo contact.

## How a message flows

**Inbound.** The connector's webhook (or poll) hands the core a *normalized
event* — a plain dict, identical in shape for every provider. From there
everything is channel-agnostic:

```
provider → connector.parse_webhook()
         → routing_service.process_event()
             → identity_service.find_or_create()      # customer identity
             → identity_service.ensure_partner()      # res.partner link
             → conversation_service.find_or_create()  # open or reopen a thread
             → connector.download_attachment()        # optional, per account
             → message_service.create_inbound()       # + Discuss mirror
```

**Inbound attachments.** What a connector downloads is stored as an
`ir.attachment` and then anchored on the conversation (`res_model` / `res_id`),
and the Discuss mirror is posted as the system user whenever no real user is
behind the request. Both halves are load-bearing. `message_post` keeps only the
attachments the *calling user* drafted on a composer, and a webhook runs as the
public user — the customer's file would be dropped from the very message that
announces it. And an attachment that hangs off no record is readable by its
creator alone (`ir.attachment.check`), which leaves the operator with a broken
thumbnail while a settings admin — exempt from that rule — sees the file and
cannot reproduce the complaint. Anchored on the conversation, access to a file
is access to the conversation it arrived in: the same answer in the inbox, in
the mirror and in the customer's chatter, all pointing at one binary.

**Outbound.** An operator reply — from the Inbox composer *or* from the mirrored
Discuss channel — becomes an `omnichannel.message` and is sent through the same
door:

```
message_service.create_outbound()
  → routing_service.deliver_outbound()   # first attempt, synchronous
      → connector.send_message()
      └ retriable failure → omnichannel.job → retried by cron
        terminal failure  → message state 'failed' + error log entry
```

Replies typed directly in Discuss are caught by an override of
`discuss.channel.message_post`. The core's own mirror posts carry an
`omni_mirror` context flag and are skipped, which is what keeps the mirror from
echoing messages back to the customer in a loop.

## Scheduled replies

An operator can defer a reply instead of sending it: pick a time in the
composer and **Send** becomes **Schedule**, parking the message until then. A
cross beside the time takes it back and the button returns to Send. One
primary button with one meaning at a time — there is only ever one thing to do
with what is in the composer, and offering two invites the wrong one. The
keyboard shortcut follows the button, so Enter never means something the
screen does not say.

`scheduled` is a state on the message, one step ahead of `queued` — not a
separate model and not a job-queue row — carrying `scheduled_at` (the send
time) and `scheduled_by` on the row itself. Rescheduling is therefore an
ordinary write, which is what makes "editable until it is sent" cheap to
guarantee.

```
message_service.create_outbound(scheduled_at=…)   # parks the row, sends nothing
  └ Omnichannel: Send scheduled messages (cron, 1 min)
      → message_service.release_scheduled()
          → Discuss mirror + chatter copy + conversation timestamps
          → routing_service.deliver_outbound()    # the ordinary send path
```

Nothing is mirrored to the thread or the customer's card while the reply
waits: both must keep showing what the customer has actually seen. For the
same reason `first_operator_message_at` — and so `first_response_seconds` — is
set when the message really goes out, not when it was planned. `sent_at` and
`scheduled_at` both survive delivery, so the row still carries what was
planned alongside what actually happened.

`release_scheduled` is the single door out of `scheduled`, whether the cron
calls it or an operator presses **Send now**. A conditional
`UPDATE … SET state = 'queued' WHERE id = %s AND state = 'scheduled'
RETURNING id` decides who releases a given row, so a caller that loses the
race gets `False` back and stops — never a second delivery. The same method
opens with an access check, so the operator-facing action is governed by the
ordinary access rules while the cron, running as the system, is not blocked
by them.

The cron, **`Omnichannel: Send scheduled messages`**, does not lock its whole
batch at once. It first collects the due rows with a plain, lock-free
`SELECT`, then — immediately before releasing each one — re-takes that single
row with `SELECT … FOR UPDATE SKIP LOCKED` and re-checks `scheduled_at <= now`
at that moment. The per-row re-check is what catches an operator who moved the
send time while a backlog was draining; a lock held across the whole batch
would not, because a commit releases every lock a transaction holds at once,
not one row at a time. `SKIP LOCKED` is what keeps two overlapping cron runs
off each other's rows instead of one blocking on the other.

- **Visible, without taking the chat's room.** A **Scheduled *n*** tab appears
  above the thread as soon as a reply is waiting and disappears when none is —
  the chat itself is never shortened. Opening it swaps the thread for the
  waiting replies drawn the same way: a bubble each, with the avatar and name
  of whoever scheduled it, grouped under the day it is due. Its count follows
  the same `omni.inbox` bus signal the thread does, so a reply the cron has
  just released leaves the tab on its own rather than at the next page reload.
  The pane reads its rows straight from the server rather than through a
  one2many of the conversation, because a one2many can only be refreshed by
  reloading the whole record — which would throw away whatever is half-typed in
  the composer. The conversation list carries a clock badge, and
  **EWIN Inbox → Scheduled** shows every pending send across all conversations.
  The Message Volume report
  excludes the `scheduled` and `cancelled` states by default — a removable
  "Real Volume" filter, not a hard domain, so a reply that has not gone out —
  or never will — does not inflate outbound volume, and the Scheduled and
  Cancelled filters on the same search view stay reachable for a reader who
  wants to see them.
- **Editable until it leaves.** Wording and send time can both be changed, and
  the reply can be sent early or cancelled, while the message is `scheduled`;
  afterwards `write` refuses. The rule lives in the model, not in the view,
  because any client can write over RPC.
- **Edited in the composer it was written in.** Clicking a waiting reply loads
  it back into the composer — same textarea, same quick replies, same
  send-later control. The primary button becomes **Reschedule** and Send is
  not offered at all: the reply already exists, so "send it now" belongs on the
  reply itself, in the pane. The keyboard shortcut applies the edit too, for
  the same reason — a second, hidden meaning for the same key is how a
  deferred reply goes out hours early. Called over RPC anyway, Send during an
  edit still delivers *that* row rather than leaving a duplicate behind.
  `composer_editing_message_id` is what holds reply and composer together, and
  an amber strip above the composer says so with a way back out.
- **Nothing outlives the reply.** A reply that leaves while it is open in a
  composer — cancelled from the pane, released by the cron — takes the editor
  down with it: `_release_composer_edit` clears the link from whichever
  conversation holds it, so no banner is left announcing an edit of something
  that no longer exists. Only the link goes; the operator's words stay in the
  composer, ready to be scheduled again as a new reply.

  `_apply_scheduled_edit` takes the row lock through `_check_reschedulable`
  before writing. That guard is load-bearing on the **Send** path in
  particular: Send changes the wording without touching the send time, so the
  model's own reschedule check never runs, and without the explicit lock an
  edit could land on a reply the cron delivered a moment earlier. The
  operator's text stays in the composer when that happens — it is theirs to
  schedule again, not ours to discard. Files already attached to the reply are
  kept and anything added while editing is appended: the composer never held
  them, so their absence from it is not a request to delete them.
- **Cancelling keeps the row** (`cancelled`): operators hold no unlink right on
  messages, and a decision not to send is worth recording.
- **Anyone who can see the conversation** may reschedule or cancel, author or
  not — otherwise a colleague's pending replies are stuck when they are away.
  Every action is posted to the conversation's chatter by name.
- **Accuracy is one minute**, bounded by the cron interval. The only rule on
  the time is that it must be strictly in the future, enforced on both create
  and reschedule.
- **A closed conversation is reopened** and the reply still goes out. Deferring
  is a commitment, and a silently swallowed reply is worse than a reopened
  thread.
- **A release that raises does not stop the batch, and is retried forever.**
  The message simply stays `scheduled` — there is deliberately no retry
  counter, since duplicating the job queue's own retry bookkeeping inside this
  cron would blur the distinction "Job queue and scheduled actions" below
  draws between the two. Each failed attempt is recorded as an
  `omnichannel.error.log` entry (category `internal`), which is the only way
  to notice a pending reply whose time has passed but never went out — the
  panel row alone looks no different from one still waiting its turn. Because
  the delivery attempt is synchronous inside the cron's own transaction, a
  crash between a successful send and that iteration's commit means the next
  tick resends it, the same trade-off the ordinary synchronous first attempt
  in `deliver_outbound` already makes.

## Menu badges

The two menus an operator lives in wear their own number, so the answer to
"is there anything new?" is on screen instead of one click away.

| Menu | Lists |
|---|---|
| **Inbox** | new and open conversations with no operator, the list Inbox shows |
| **My Conversations** | new and open conversations assigned to the reader |

Each badge counts conversations. It is red, with the number of conversations
holding something the reader has not read, while there is any; otherwise it
shows the length of the list, since whatever stays in it is still work.
`omni_menu_counters()` reads both with the caller's own rights, so the access
rules decide what an operator is told about, and by the same rules as the
cards, so a badge and its list agree.

A conversation waiting for the customer or closed is in neither: nothing in it
is anyone's work until the customer writes again, and that message returns it
to *New* or *Open*. Parking and closing also mark it read for every member of
its mirror, so the unread pill on its row in the list goes with it.

Neither is polled. The server pushes an empty `omni.menu.counters` over the
bus and the client asks for both numbers again:

- **to the operator group**, from `_notify_omni_event` — that is, on every new
  message, assignment and closure. `ir.websocket._build_bus_channel_list`
  subscribes every user to a channel per group they hold, so the unclaimed
  queue, which belongs to nobody and has no personal channel to aim at,
  needs no channel of its own. The ping carries no ids on purpose: it reaches
  operators whose access rules keep that conversation out of their own lists.
- **to one partner**, from `_mark_read` — reading is what makes the red badge
  fall, and the number is the reader's own.

On the client the numbers live in the `omni_menu_counters` service and the
badge is drawn by an extension of Odoo's three navbar templates
(`web.NavBar.SectionsMenu`, its `MoreDropdown` overflow and the phone
sidebar's `web.SectionMenu`). The service asks the server for nothing until
the navbar reports EWIN Inbox is the open app, so a user working in Sales pays
nothing for it. Odoo resolves OWL template inheritance in the browser, where a
target that has moved fails as a console message and an app that quietly
renders without its badges — `tests/test_menu_badge_assets.py` runs the same
lookups against the installed Odoo source, so an upgrade that renames a navbar
template fails the suite instead.

## Customer history

A conversation can be linked to the customer records it belongs to — a contact
(`res.partner`) out of the box, a CRM lead when `ewin_omnichannel_crm` is
installed. Every message is then copied into that record's chatter as an
internal log note, so the customer's own history holds the texts: the salesperson
reading a contact sees what was said on WhatsApp without opening the Inbox.

A contact carries both a **Conversations** smart button, which opens what is
already linked, and a **Link Conversation** button, which opens a picker and
attaches existing ones — the button an operator reaches for when they went
looking for a conversation on a contact that has none yet, which is exactly
when it must not be hidden. The picker itself,
`omnichannel.conversation.link.wizard`, is a single shared model: it writes a
`partner_id` by default, and a bridge overriding its `_link_values()` hook can
point the write at its own record instead — `ewin_omnichannel_crm` does this to
link a lead, reusing the same wizard and the same write-through-`write()`
guarantee, with its own picker form, rather than shipping a second,
near-identical wizard.

`omnichannel.history.service` owns those copies:

| Method | When | How |
|---|---|---|
| `mirror(message)` | a message is created | `message_post` with `mail.mt_note`, so the chatter refreshes live and no follower is emailed |
| `backfill(conversation, targets)` | a link is added | one batched `mail.message` create, ledger rows included |
| `purge(conversation, targets)` | a link is removed, or the conversation or one of its messages is deleted | deletes exactly the copies that link created |

Both paths produce the same copy: the timestamp of the message it represents —
a history stamped "now" reads as a single event rather than a conversation —
and the very same `ir.attachment` records, so one binary serves however many
records the history reaches. The live path links those attachments after
posting rather than passing them to `message_post`, which keeps only the
attachments the *calling user* drafted on a composer: an inbound webhook has no
real user behind it, and `sudo()` raises privileges without changing who is
calling.

Copies are tracked on `omnichannel.message.history_message_ids` (its other end
is `mail.message.omni_message_ids`, which is what lets a backfill write the
ledger in the same create as the copies). That ledger is what lets a
mis-attributed conversation be re-pointed without leaving one customer's texts
on another customer's card, and what makes deleting a message or a conversation
take its copies with it. `mail.mt_note` is an internal subtype, so the copies
are never visible to a portal user reading their own contact record.

Which records receive the history is a per-installation question, so core does
not hard-code it:

```python
class OmnichannelConversation(models.Model):
    _inherit = "omnichannel.conversation"

    @api.model
    def _history_link_fields(self):
        return super()._history_link_fields() + ["lead_id"]

    def _history_targets(self):
        return super()._history_targets() + [
            record for record in (self.lead_id,) if record]
```

That is the whole of what `ewin_omnichannel_crm` has to say about mirroring;
`write` and `unlink` in core diff the targets by `(model, id)` and call the
service themselves.

`ewin_omnichannel_crm` implements exactly that override to add CRM leads as a
second destination — see its own README.

Installing or upgrading core backfills the history of every conversation
already linked to a contact, so an existing database shows its past
immediately rather than only mirroring from the moment of install onward. It
runs once through `post_init_hook` on a fresh install and through
`migrations/18.0.1.1.0/post-migrate.py` on an upgrade, it is idempotent, and
it logs its progress — on a database with years of conversations it is the
slow part of the install.

Core's own pass only ever sees `_history_targets()` as core itself defines
it: Odoo migrates one module at a time, in dependency order, and runs each
module's post-migrate right after that module's own models are registered —
before a dependent like `ewin_omnichannel_crm` has extended anything. A
conversation linked to a lead and nothing else is walked past by core's
backfill, contact-only, with no error. Reaching it takes the bridge's own
pass, over the same conversations, once its own override is in force — see
`ewin_omnichannel_crm`'s README.

## Statistics

**Statistics → Overview** answers the questions an owner or a manager comes
with: how many people wrote, how many got an answer, how fast, through which
channels, and who did the answering. Every number is a link: a click opens
the list of what it counts.

### What is counted: requests

The unit is a **request** (`omnichannel.episode`): one "the customer wrote,
the question was closed" inside a conversation. A returning customer reuses
their old conversation, so counting conversations would hide them from the
new ones and stretch the time to resolve back to their first message months
ago. A request instead:

- **starts** with a customer message when the conversation has no open
  request (`started_at` is when that message arrived);
- **gets its first reply** from the first outbound message that is not an
  internal note, the bot's or a person's (`first_reply_at`). A person's first
  reply also sets `first_operator_reply_at`, `responder_id` and the
  first-response time; a bot reply sets `bot_replied`. A message sent with
  `not_an_answer` (the bot saying a person will take over) is not a reply:
  the customer is still waiting, in the request and in the Inbox;
- **closes** when the conversation is closed (`closed_at`, `closed_by`,
  `close_reason_id`);
- **ends in silence** when nobody closed it and the conversation has had no
  message for three days (`REQUEST_QUIET_DAYS`): the customer's next message
  starts a new request, and the old one is closed at the last message, by
  no one;
- **reopens** when an operator reopens the conversation by hand. A customer
  writing into a closed conversation starts a new request instead.

A conversation an operator started has no request until the customer
answers. The upgrade to 20.0.1.18.0 gives every existing conversation the one
request its own timestamps describe, in a single SQL statement.

### The tiles

The period is Today, 7 days (the default), 30 days or two dates, in the
user's time zone. Each tile compares itself with the period of the same
length right before it; a time going down is shown as good.

| Tile | Counts | A click opens |
|---|---|---|
| New requests | requests started in the period | those requests |
| Got an answer | the share of them with any reply, "231 of 248" | the ones without a reply |
| First response | the median time to a person's first reply | those requests, slowest first |
| Time to resolve | the median time from start to close, over requests someone closed in the period (one that ended in silence was not resolved) | those requests |
| Handled by the bot | the share where the bot replied and no person did, closed or not | those requests |
| Waiting for an answer now | new and open conversations whose customer wrote after the last reply; ignores the period. The caption gives the longest wait | those conversations |

Times are medians, so one conversation left overnight does not move the
number, and they are calendar time: a request that came in at night counts
the night. Below the tiles: new requests by hour, day or week (weeks past 60
days), requests per channel with each channel's first response, a table per
operator (requests answered first, first response, closed, time to resolve,
plus a Bot row) and the top five tags, or close reasons when there are no
tags, the rest gathered as Other. On the days the clocks change, Today has 23
or 25 hourly bars: every bar is one real hour.

Test conversations, such as those of a bot's test chat, are left out of every
number: the page counts within `omnichannel.conversation._omni_queue_domain()`,
which the add-on that makes them extends. Record rules apply as everywhere
else, so a manager sees their companies only.

**Conversations Analysis** and **Message Volume** stay under the same menu for
the questions the overview does not ask. Both are line charts by day; the
first one measures the average first response in minutes over the answered
conversations.

## The connector contract

A channel addon implements the `omnichannel.connector` AbstractModel and
registers itself as `omnichannel.connector.<channel_code>`. The core resolves it
by name from the account — it never imports a connector directly.

| Method | Responsibility |
|---|---|
| `validate_configuration` / `connect` / `disconnect` | Credential checks and the account's connected state |
| `register_webhook` / `remove_webhook` | Provider-side callback registration (no-op for polling channels) |
| `parse_webhook` | Raw provider payload → list of normalized events |
| `normalize_incoming_message` | Provider message → the universal message shape |
| `send_message` / `send_attachment` | Outbound delivery |
| `download_attachment` | Provider media → `ir.attachment` |
| `get_external_profile` | Customer profile lookup, where the provider offers one |
| `handle_provider_error` | Provider error → operator-friendly text + error log |
| `composer_signature` | Optional. Plain text the composer opens a reply with, below the operator's words, for the current user |
| `composer_quote` | Optional. HTML the channel sends under the next reply by itself, folded at the bottom of the reply box. A channel that has one honours `message.quote_edited` / `quote_body` when it sends |
| `send_typing` | Optional. Shows the customer that a reply is being written (Telegram `sendChatAction`, Live Chat typing); `typing=False` ends the hint (Live Chat clears it, Telegram ends it by itself when the message arrives). Swallows and logs its own errors; the default does nothing |
| `_notify_ui` | The toast a button answers with — implemented here, not per connector |

Unimplemented methods raise `NotImplementedError`, and the core tolerates that
where the capability is genuinely optional — a polling channel has no webhook
to register, and a provider without media has nothing to download.

Two rules bind the methods a button reaches — the account form's `connect`,
`register_webhook`, `remove_webhook` and whatever else a channel adds, and a
wizard's send just the same:

- **A provider failure is reported by returning, not by raising.** The failure
  path records what went wrong on the account — the error state, `last_error`,
  a journal row — and Odoo commits a request only when it returns successfully.
  Raising rolls that record away with the rest of the request, so the operator
  reads the message and the form behind it comes back looking untouched. A
  method with two callers — one that catches, like the poll cron isolating one
  account from the next, and one that does not, like a button — keeps raising
  and gets a thin wrapper for the button to call.
  `_notify_ui(text, kind="danger")` — defined once on the contract, so every
  connector answers the same way — returns a sticky red toast that says the
  same thing and lets the write land. A `UserError` stays right for what the
  user must fix *before* anything is attempted — a missing credential, a
  refused setting — because nothing has been written yet.
- **The secret of an inbound callback is compared with
  `ewin_omnichannel_core.tools.security.secret_equals`**, never with
  `hmac.compare_digest` directly. It compares bytes and refuses an unset
  expected value; SECURITY.md explains what each of those prevents.

### Bot replies and quoting

`omnichannel.message.service.create_outbound` takes three optional arguments
for automated replies (a bot bridge uses them):

- `sender_type="bot"`: the reply is written by a bot. It does not take an
  unassigned conversation and does not move `first_operator_message_at` or
  `last_operator_message_at`, so reports keep measuring people.
- `author_partner`: the contact shown as the author, when it is not the
  current user's.
- `reply_to`: a message of the same conversation the reply answers (stored in
  `reply_to_id`). Telegram (`reply_parameters`), Live Chat (`parent_id`),
  WhatsApp (`context.message_id`) and Messenger (`reply_to.mid`) send the reply
  as an answer to it; Instagram, Viber and email send it plain (email already
  replies in the thread).

## Job queue and scheduled actions

- **`Omnichannel: Process job queue`** — every minute. Runs due jobs, applies
  exponential backoff, and calls the target model's
  `_on_job_permanent_failure` hook once retries are exhausted. The queue itself
  stays channel-agnostic: it knows it may call that hook, not that it is
  dealing with messages.

  A job row names a model and a method, and this cron runs as superuser — so a
  model has to **publish** a method before the queue will call it, by listing
  the name in a `_job_methods` frozenset. The connector contract publishes
  `parse_webhook_job`, the routing service publishes `send_outbound`, and a row
  naming anything else fails terminally instead of being retried. Producers
  enqueue through `sudo()`; no group holds write on `omnichannel.job`.
- **`Omnichannel: Cleanup old events and logs`** — daily. Trims processed
  events and stale log entries so the idempotency table does not grow forever.
- **`Omnichannel: Send scheduled messages`** — every minute. Collects the due
  rows with a lock-free `SELECT`, then re-takes and releases them one at a
  time with `FOR UPDATE SKIP LOCKED`, re-checking the send time at that
  moment — so a reschedule that lands mid-run is honoured and two overlapping
  runs never fight over the same row. See "Scheduled replies" above.

## Security

Three groups, offered as one **EWIN Inbox** privilege on the user form
(each one implies the one before it):

- **Operator** (`group_omni_operator`) — works conversations; sees their own
  and their teams'. Never sees provider credentials.
- **Manager** (`group_omni_manager`) — sees every conversation in the company.
- **Administrator** (`group_omni_admin`) — configuration and credentials.

Provider secrets live on fields restricted to the admin group; connectors expose
a masked companion field so an operator can confirm *a* token is set without
reading it. That companion's compute reads the secret through `sudo()` on
purpose: it is the field the operator group sees *instead of* the secret, so
needing the access it stands in for would make the whole account form an
`AccessError` for exactly the group it was added for. Deriving a fixed-length
mask is not the access the connector's `_client()` guards.

Access is declared in `security/ir.access.csv`, Odoo 20's one access model.
Each role's permissions are rows with its group; permissions of different
groups add up. The operator's rows on conversations and messages carry the
operator scope as their domain — own, unassigned, or a team the operator is in,
a message taking its scope from its conversation — while the manager's rows
on the same models carry none, which is what lets a manager see the whole
company. Rows without a group are restrictions and bind every role: they keep
accounts, identities, conversations, messages, events, teams, templates, tags,
close reasons and error logs inside the user's companies. Templates, tags and
close reasons may be left company-less to be offered everywhere; a canned
reply carries prices and internal wording, so it is never company-blind.

Menus that read `omnichannel.*` are invisible to users outside these groups.
The install puts the `admin` user into **Administrator**, so whoever set the
database up can configure the Inbox at once; every other user gets a role on
their user form.

Three boundaries are worth naming, because each of them is somewhere a
reasonable reading would put the control elsewhere:

- **The mirror channel is authorized to the operator group, not to the
  conversation's scope.** `discuss.channel` expresses access as one group or as
  membership, and neither can express "the assigned operator, their team, and
  anyone the conversation is unassigned to". Restricting it to the group is
  what keeps the customer history and the internal notes away from the rest of
  the company; inside the inbox group the mirror is readable more widely than
  the conversation list is. Which conversations an operator *works* is still
  the domain of `access_conversation_operator`, and sending to the customer from the
  mirror is checked against the conversation, not against channel membership.
- **The account form's buttons ask for write on the account.** They connect,
  register webhooks and rotate credentials, all through `sudo()` inside the
  connector, and `call_button` reaches any public method on a model the caller
  can read — so the check lives in `_run_connector_action`, the one doorway
  they share, rather than in the menu that hides them.
- **An inbound message is credited to the correspondent who sent it**, not to
  the conversation's customer. Email threads on a quoted `Message-ID`, which
  anyone who has seen one message of a thread can quote; crediting the customer
  would file a stranger's words as theirs in the inbox, in Discuss, and in
  their contact and lead chatter.

## Writing a new connector

1. Create an addon depending on `ewin_omnichannel_core`.
2. Ship an `omnichannel.channel` data record with your `code`.
3. Extend `omnichannel.account` with the credential and preference fields your
   provider needs, putting secrets behind `group_omni_admin`.
4. Implement `omnichannel.connector.<code>` — at minimum `connect`,
   `parse_webhook` (or a poll cron), `send_message` and `handle_provider_error`.
5. Add a normalizer that turns the provider payload into the universal shape,
   and — for webhook channels — a public controller that authenticates the
   callback before handing it to the connector.
6. Ship the channel's brand marker: a 128×128 PNG at
   `static/src/img/channel_<code>.png`, with the code listed in
   `CHANNEL_AVATAR_CODES` in `omnichannel_conversation.py`. The conversation
   lists show it instead of the generic bubble, and it becomes the avatar of
   each mirrored Discuss channel; without it the channel's customers show up in
   the Discuss sidebar under a generic `#`. It has to be an image: Odoo's icon
   set, Material Symbols, draws no brands. A test fails for any connector
   channel that has none.
7. Override `omnichannel.account._get_public_address()` for your channel code
   — the address a customer writes to (a mailbox, `@bot`, phone, page), read
   under `sudo()`, an empty string when unknown — and call `super()` for every
   other code. The Telegram notifier names the inbox by it.
8. Give the setup wizard a step: a `data/omnichannel_setup_channel_data.xml`
   record in the core lists the channel; your addon inherits
   `omnichannel.setup.wizard` with `_omni_setup_step_<code>()` (the step's
   title, instructions, fields, copy blocks and notes over the defaults),
   `_omni_setup_write_<code>(fields)` (typed values into the draft connection;
   `_omni_setup_store` does it for plain fields) and
   `_omni_setup_check_<code>()` (check the connection, return a message when
   it fails). Override `_omni_setup_hint` for the Done line. No JavaScript is
   needed.

If your connector needs to react when a conversation actually closes (ending
a live session, notifying a third party, and so on), override
`_close(reason, note)`, not `action_close`. `action_close` is the button: with
the close-reason setting on `optional` or `required` it opens a wizard and
writes nothing, so any side effect hung off it fires before — or even without
— the conversation ever closing. `_close` is the one place every close, from
any source, actually goes through.

The core's `test_connector_contract.py` covers the contract itself; the shipped
connectors are the worked examples. `test_conversation.py` fails a connector
that ships no brand marker, and pins every glyph referenced against the
stylesheet Odoo actually serves.

## Out of scope

- **Bots and automation** — no chatbot, no auto-reply rules, no SLA escalation.
  Routing is account defaults plus manual assignment.
- **Skill-based or load-based routing** — teams and default operators only.
- **Cross-channel identity merge** — the same human on Telegram and WhatsApp is
  two identities; they can point at the same `res.partner`, but the core does
  not merge them automatically.
