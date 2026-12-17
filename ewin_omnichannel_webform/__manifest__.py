{
    "name": "EWIN Inbox: Website forms",
    "summary": "Requests from the forms of any website as conversations in EWIN Inbox, answered by email",
    "version": "18.0.1.0.0",
    "category": "Productivity/Discuss",
    "author": "EWIN.codes",
    "maintainer": "EWIN.codes",
    "website": "https://ewin.codes",
    "support": "info@ewin.codes",
    "license": "LGPL-3",
    "images": ["static/description/banner.png"],
    "depends": [
        "ewin_omnichannel_email",
    ],
    "data": [
        "data/webform_channel_data.xml",
        "security/ir.model.access.csv",
        "views/omnichannel_account_views.xml",
    ],
    "application": False,
    "installable": True,
}
