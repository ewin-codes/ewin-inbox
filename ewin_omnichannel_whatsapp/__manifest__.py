{
    "name": "EWIN Inbox: WhatsApp",
    "summary": "WhatsApp Business (Meta Cloud API) connector for EWIN Inbox",
    "version": "18.0.1.2.0",
    "category": "Productivity/Discuss",
    "author": "EWIN.codes",
    "maintainer": "EWIN.codes",
    "website": "https://ewin.codes",
    "support": "info@ewin.codes",
    "license": "LGPL-3",
    "images": ["static/description/banner.png"],
    "depends": [
        "ewin_omnichannel_core",
    ],
    "data": [
        "data/whatsapp_channel_data.xml",
        "security/ir.model.access.csv",
        "views/omnichannel_account_views.xml",
        "views/whatsapp_template_views.xml",
        "views/whatsapp_send_template_views.xml",
        "views/omnichannel_conversation_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "ewin_omnichannel_whatsapp/static/src/template_section.js",
        ],
    },
    "application": False,
    "installable": True,
}
