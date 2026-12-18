{
    "name": "Omnichannel: Live Chat",
    "summary": "Answer Odoo website Live Chat from Omnichannel Inbox, next to WhatsApp, Telegram and Email",
    "version": "20.0.1.3.0",
    "category": "Productivity/Discuss",
    "author": "EWIN.codes",
    "maintainer": "EWIN.codes",
    "website": "https://ewin.codes",
    "support": "info@ewin.codes",
    "license": "LGPL-3",
    "images": ["static/description/cover.gif"],
    "depends": [
        "ewin_omnichannel_inbox",
        "website_livechat",
    ],
    "data": [
        "data/livechat_channel_data.xml",
        "data/livechat_cron.xml",
        "views/omnichannel_account_views.xml",
    ],
    "application": False,
    "installable": True,
}
