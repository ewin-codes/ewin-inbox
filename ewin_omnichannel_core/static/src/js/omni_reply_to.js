/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { htmlToTextContentInline } from "@mail/utils/common/format";

/**
 * Over the reply card: the message the next reply answers, picked with the
 * arrow on a message in the chat, and a cross to answer nothing in particular.
 * The message is read from the chat already on screen; the field keeps only
 * which one it is, so the choice survives a save and goes out with the send.
 */
export class OmniReplyToField extends Component {
    static template = "ewin_omnichannel_core.OmniReplyToField";
    static props = { ...standardFieldProps };

    setup() {
        this.store = useState(useService("mail.store"));
        useBus(this.env.bus, "OMNI:REPLY_TO", async (ev) => {
            const { resId, messageId } = ev.detail || {};
            if (resId !== this.props.record.resId || !messageId) {
                return;
            }
            await this.props.record.update({ [this.props.name]: messageId });
            const box = document.querySelector(".o_omni_composer_input");
            box?.focus();
        });
    }

    get messageId() {
        return this.props.record.data[this.props.name] || false;
    }

    get message() {
        return this.messageId ? this.store.Message.get(this.messageId) : null;
    }

    get author() {
        const message = this.message;
        return message?.author?.name || message?.email_from || "";
    }

    get excerpt() {
        const message = this.message;
        if (!message) {
            return "";
        }
        const text = htmlToTextContentInline(message.body || "").trim();
        return text || (message.attachment_ids?.length ? _t("Attachment") : "");
    }

    clear() {
        this.props.record.update({ [this.props.name]: 0 });
    }
}

registry.category("fields").add("omni_reply_to", {
    component: OmniReplyToField,
    supportedTypes: ["integer"],
});
