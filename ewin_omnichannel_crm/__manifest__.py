{
    "name": "Omnichannel Inbox: CRM",
    "summary": "Turn chats from WhatsApp, Telegram, Email and other channels into CRM leads and deals",
    "version": "20.0.1.4.0",
    "category": "Productivity/Discuss",
    "author": "EWIN.codes",
    "maintainer": "EWIN.codes",
    "website": "https://ewin.codes",
    "support": "info@ewin.codes",
    "license": "LGPL-3",
    "images": ["static/description/cover.png"],
    "depends": [
        "ewin_omnichannel_inbox",
        "crm",
    ],
    "data": [
        "views/omnichannel_account_views.xml",
        "views/omnichannel_conversation_views.xml",
        "views/omnichannel_conversation_link_wizard_views.xml",
        "views/crm_lead_views.xml",
    ],
    "application": False,
    "installable": True,
}
