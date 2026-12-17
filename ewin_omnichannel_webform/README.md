# EWIN Inbox — Website forms

Requests from the forms of any website as conversations in **EWIN Inbox**. The
website sends a copy of each request to one address with a secret key; operators
answer it like any other message, and the customer gets an email.

Depends on `ewin_omnichannel_core` and `ewin_omnichannel_email`.

## What it does

- **One address per website.** WordPress, a site of your own or a website
  builder: whatever can send an HTTP POST works. There is no form to embed and no
  script for your pages.
- **Fields under their usual names.** `email`, `your-name`, `Teléfono`,
  `сообщение`: the usual names in seven languages are recognized, and a form with
  a single email address needs no name for it at all. Everything else the visitor
  typed is listed in the message under its own name.
- **Replies by email** from a mailbox connected to the Inbox, with its signature.
  The subject is "Your request on example.com" in the language of the request, or
  your own. The customer's answer comes back to the same conversation.
- **A contact only after the first reply.** Most of what arrives through forms is
  sent by bots; a request makes no contact until somebody answers it. A customer
  the mailbox already knows is recognized.
- **Deals**, with `ewin_omnichannel_crm`: a button in the conversation, or a deal
  from every new request when the connection says so.

## Connecting a website

The setup wizard (**EWIN Inbox → Configuration → Setup Wizard → Website forms**)
shows the address, the key and ready examples, and checks the connection with a
real request from your form.

1. Connect the mailbox your replies go from, if there is none yet: the wizard
   puts that step first.
2. Give the address and the key to whoever looks after the website.
3. Send a request from your form and press **Check and continue**. If the email
   is not recognized, the wizard asks which field holds it.

**Good to know**

- **Save the request on the website first, then send it here.** If Odoo is being
  updated at that moment, nothing is lost and the website can send it again.
- **Make the email a required field.** A request without one can be read, but not
  answered from the Inbox: the reply box says so.
- **Keep the captcha on the website.** The key proves that the request comes from
  your website; only the website can tell a person from a bot.

## The API

`POST https://<your Odoo>/omnichannel/webhook/form/<id of the connection>`

```bash
curl -X POST 'https://odoo.example.com/omnichannel/webhook/form/<id>' \
  -H 'Authorization: Bearer YOUR_KEY' \
  -H 'Content-Type: application/json' \
  -d '{"request_id": "1001", "name": "Anna", "email": "anna@example.com",
       "phone": "+34 600 000 000", "message": "How much is it?",
       "page": "https://example.com/contact", "lang": "en"}'
```

The body is JSON, `application/x-www-form-urlencoded` or `multipart/form-data`.

| Field | What it is for |
|---|---|
| `email` | Who the reply goes to |
| `name`, or `first_name` and `last_name` | The name of the customer |
| `phone` | Shown in the message, kept on the contact the reply creates |
| `message` | The text of the request |
| `lang` | The language of the visitor, `es` or `pt-BR`. The operator sees it above the conversation; the subject of the reply, the line above the quote and a new contact take it |
| `page` | The page the request was sent from |
| `request_id` | The number of the request on the website: for 30 days the same number is not a second request |
| anything else | Listed in the message as `name: value` |

The number belongs to the whole connection. Two forms that count their requests
separately need different ones, `quote-17` and `contact-17`: otherwise the second
request is taken for a repeat of the first.

A contact that already exists is never changed by a request: anybody can type
somebody else's address into a form. What the form says stays in the conversation.

Fields whose names start with `_`, captcha answers and cookies are skipped. A file
is not taken: the message names it and says that it stayed on the website.

| Answer | When |
|---|---|
| `200 {"ok": true}` | The request is accepted |
| `200 {"ok": true, "duplicate": true}` | It is here already: the same `request_id`, or the same fields within 10 minutes |
| `400 bad_request` | The body is not a JSON object or a form |
| `400 too_many_fields` | More than 50 fields |
| `400 empty` | Nobody to answer and nothing to read |
| `401 unauthorized` | A wrong address, a wrong key or a disabled connection: one answer for all three |
| `413` | The body is over 64 KB |
| `429 too_many_requests` | Over the limit of the connection; `Retry-After` says when to try again |

On `429`, on a `5xx` and when there is no answer, send the request again later with
the same `request_id`. On another `4xx` repeating will not help.

## The key and the limit

- The key is made with the connection and shown to administrators of the Inbox.
  Keep it on the server of the website and never in the code of a page: whoever has
  it can send requests here. **New Key** on the connection replaces it at once.
- A website builder that has no place for a header gets one address:
  `https://<your Odoo>/omnichannel/webhook/form/<id>?key=YOUR_KEY`. An address ends
  up in the logs of Odoo and of the web server in front of it, so your own website
  should use the header.
- A connection takes 60 requests an hour; change the number on the connection, 0
  switches the limit off. The first refusal of the hour is written to the error log.

Requests without a key never reach the Inbox, but Odoo still has to answer them.
A limit in front of it stops a flood earlier, in nginx for example:

```nginx
limit_req_zone $binary_remote_addr zone=inbox_form:10m rate=30r/m;

location /omnichannel/webhook/form/ {
    limit_req zone=inbox_form burst=20 nodelay;
    limit_req_status 429;
    client_max_body_size 128k;
    proxy_pass http://odoo;
}
```

## How it works

- `controllers/webform_webhook.py` checks the key before it reads the body, then
  hands the fields over. A request that fails to process goes to the retry queue of
  the core, and the website still gets `200`: the request has arrived.
- `omnichannel.connector.webform` turns the fields into a message and sends replies
  through the email connector and the mailbox of the connection.
- `tools/field_names.py` holds the usual field names. A name that is missing there is
  set on the connection (**Advanced → Email Field** and the others).

## Data and external services

The module calls no external service. Requests come from your website, replies go out
through your mailbox.
