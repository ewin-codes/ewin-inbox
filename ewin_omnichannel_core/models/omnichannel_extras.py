from urllib.parse import urlencode

from odoo import _, api, models
from odoo.exceptions import UserError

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
    def bar(self):
        """The top bar of the Inbox app. A module that answers customers for the team gives a status (see
        ``_status``): every Inbox user sees it, in place of the button. Without one, the button: to those who decide
        what the Inbox has, unless the settings hide it."""
        status = self.env.user.has_group("ewin_omnichannel_core.group_omni_operator") and self._status() or None
        button = not status and self._is_admin() and not self.env["ir.config_parameter"].sudo().get_param(BUTTON_HIDDEN)
        return {"button": bool(button), "status": status}

    @api.model
    def _status(self):
        """None, or what answers the customers: {"name" (short, beside the dot), "level": "on", "part" or "off",
        "title", "rows": [{"id", "name", "text", "level", "choice"}], "choices": [[value, label]] offered for a row
        whose "choice" is set, "can_choose", "actions": [{"name", "action"}]}."""
        return None

    @api.model
    def status_choose(self, row_id, value):
        """The reader picks ``value`` for the row ``row_id`` of the status; gives the status again."""
        raise UserError(_("Nothing here can be chosen."))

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
