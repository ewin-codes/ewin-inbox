from urllib.parse import urlencode

from odoo import _, api, models

# The site picks the page by topic and language, so an installed module never holds an outdated address
SITE_LINK = "https://ewin.codes/go/inbox/"
BUTTON_HIDDEN = "ewin_omnichannel_core.extras_button_hidden"
IMAGES = "/ewin_omnichannel_core/static/src/img/channel_%s.png"


class OmnichannelExtras(models.AbstractModel):
    """What EWIN can add to the Inbox on request. A module that brings one of these extends ``overview`` and fills
    the item's ``status`` (what it does now) and ``action`` (where it is set up)."""

    _name = "omnichannel.extras"
    _description = "Inbox Extras"

    @api.model
    def _contact_url(self, topic):
        """Where to reach EWIN about ``topic``. The link carries only the topic and the reader's language."""
        return f"{SITE_LINK}?{urlencode({'topic': topic, 'lang': self.env.lang or 'en_US'})}"

    @api.model
    def _is_admin(self):
        return self.env.user.has_group("ewin_omnichannel_core.group_omni_admin")

    @api.model
    def button_visible(self):
        """Whether the top bar shows the button: to those who decide what the Inbox has, unless the settings hide it."""
        return self._is_admin() and not self.env["ir.config_parameter"].sudo().get_param(BUTTON_HIDDEN)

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
        }
