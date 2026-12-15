from urllib.parse import urlencode

from odoo import _, api, models
from odoo.exceptions import AccessError

SITE = "https://ewin.codes"
# The site's home page in each language it speaks; any other language gets the English one
SITE_HOME = {"ru": "/ru/home-ru/", "uk": "/uk/golovna/", "es": "/es/principal/", "de": "/de/startseite/"}
BUTTON_HIDDEN = "ewin_omnichannel_core.extras_button_hidden"
IMAGES = "/ewin_omnichannel_core/static/src/img/channel_%s.png"


class OmnichannelExtras(models.AbstractModel):
    """What EWIN can add to the Inbox on request. A module that brings one of these extends ``overview`` and fills
    the item's ``status`` (what it does now) and ``action`` (where it is set up)."""

    _name = "omnichannel.extras"
    _description = "Inbox Extras"

    @api.model
    def _contact_url(self, topic):
        """Where to reach EWIN about ``topic``. The link says only that it comes from the Inbox and what it is about."""
        home = SITE_HOME.get((self.env.lang or "en")[:2], "/")
        return f"{SITE}{home}?{urlencode({'from': 'inbox', 'topic': topic})}#contacts"

    @api.model
    def _is_admin(self):
        return self.env.user.has_group("ewin_omnichannel_core.group_omni_admin")

    @api.model
    def button_visible(self):
        """Whether the top bar shows the button: to those who decide what the Inbox has, unless they hid it."""
        return self._is_admin() and not self.env["ir.config_parameter"].sudo().get_param(BUTTON_HIDDEN)

    @api.model
    def set_button_visible(self, visible):
        if not self._is_admin():
            raise AccessError(_("Only Inbox administrators can change this."))
        self.env["ir.config_parameter"].sudo().set_param(BUTTON_HIDDEN, False if visible else "1")
        return self.button_visible()

    @api.model
    def overview(self):
        def item(code, name, text, lucide="", images=()):
            return {"code": code, "name": name, "text": text, "lucide": lucide, "images": [IMAGES % i for i in images],
                    "url": self._contact_url(code), "status": False, "action": False}
        return {
            "items": [
                item("ai", _("AI consultant EWIN AI"),
                     _("Answers customers by itself or prepares drafts for your team, in every connected channel."),
                     lucide="bot"),
                item("personal", _("Personal Telegram and WhatsApp"),
                     _("Receive messages from your own account instead of a bot or the business API."),
                     images=("telegram", "whatsapp")),
                item("other", _("Another channel"),
                     _("Need a channel that is not on the list? Tell us which one, and we will connect it."),
                     lucide="circle-plus"),
            ],
            "button_visible": self.button_visible(),
        }
