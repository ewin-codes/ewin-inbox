from markupsafe import Markup

from odoo import api, models

# Lucide icons (lucide.dev): message-circle and plug
_SVG = ('<svg class="lucide lucide-%s" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">%s</svg>')
ICON_MESSAGE = Markup(_SVG % ("message-circle", (
    '<path d="M2.992 16.342a2 2 0 0 1 .094 1.167l-1.065 3.29a1 1 0 0 0 1.236 1.168l3.413-.998a2 2 0 0 1 1.099.092 '
    '10 10 0 1 0-4.777-4.719"/>')))
ICON_PLUG = Markup(_SVG % ("plug", (
    '<path d="M12 22v-5"/><path d="M15 8V2"/>'
    '<path d="M17 8a1 1 0 0 1 1 1v4a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V9a1 1 0 0 1 1-1z"/><path d="M9 8V2"/>')))


def setup_offer(env, help_message):
    """An Inbox administrator whose company has no connected channel yet sees the setup wizard instead of an
    empty list."""
    if not env.user.has_group("ewin_omnichannel_core.group_omni_admin"):
        return help_message
    if env["omnichannel.account"].sudo().search_count(
            [("state", "=", "connected"), ("company_id", "=", env.company.id)], limit=1):
        return help_message
    return Markup(
        '<div class="o_omni_setup_offer text-center mx-auto">'
        '<div class="o_omni_setup_offer_icon">%s</div>'
        '<h3 class="o_omni_setup_offer_title">%s</h3>'
        '<p class="o_omni_setup_offer_text">%s</p>'
        '<a type="action" name="ewin_omnichannel_core.action_setup_wizard" data-omni-setup="1" '
        'class="btn btn-primary btn-lg o_omni_setup_offer_button">%s<span>%s</span></a>'
        '<p class="o_omni_setup_offer_note">%s</p></div>') % (
        ICON_MESSAGE,
        env._("Connect your first channel"),
        env._("Customers write to Telegram, email, the website chat and other channels; all conversations land "
              "here."),
        ICON_PLUG,
        env._("Connect a channel"),
        env._("It takes a few minutes"))


class OmnichannelConversation(models.Model):
    _inherit = "omnichannel.conversation"

    @api.model
    def get_empty_list_help(self, help_message):
        return setup_offer(self.env, super().get_empty_list_help(help_message))


class OmnichannelAccount(models.Model):
    _inherit = "omnichannel.account"

    @api.model
    def get_empty_list_help(self, help_message):
        return setup_offer(self.env, super().get_empty_list_help(help_message))
