/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { configSections } from "@ewin_omnichannel_core/config/config_sections";

configSections.add("omnichannel.whatsapp.template", () => ({
    icon: "file-check",
    title: _t("What WhatsApp templates are for"),
    text: _t("WhatsApp lets a business write freely only within 24 hours of the customer's last message. After that only a template gets through: a text Meta has approved in advance. Templates are written in Meta, and here you see those you can send."),
    steps: [
        {
            text: _t("Create a template in WhatsApp Manager and wait until Meta approves it."),
            link: { url: "https://business.facebook.com/wa/manage/message-templates/", label: _t("Open WhatsApp Manager") },
        },
        { text: _t("Press Load from Meta: the approved templates will appear in this list.") },
        { text: _t("In a WhatsApp conversation, press Send WhatsApp Template, choose a template and fill in its values, for example the order number.") },
    ],
}));
