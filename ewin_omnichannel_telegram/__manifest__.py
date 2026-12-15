{
    "name": "EWIN Inbox: Telegram",
    "summary": "Telegram Bot connector for EWIN Inbox",
    "version": "19.0.1.3.0",
    "category": "Productivity/Discuss",
    "author": "EWIN.codes",
    "maintainer": "EWIN.codes",
    "website": "https://ewin.codes",
    "support": "info@ewin.codes",
    "license": "LGPL-3",
    "images": ["static/description/banner.png", "static/description/account_screenshot.png"],
    "depends": [
        "ewin_omnichannel_core",
    ],
    "data": [
        "data/telegram_channel_data.xml",
        "data/telegram_cron.xml",
        "security/ir.model.access.csv",
        "views/omnichannel_account_views.xml",
        "views/telegram_test_wizard_views.xml",
    ],
    "application": False,
    "installable": True,
}
