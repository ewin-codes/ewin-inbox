/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * The two tabs on top of the reply card: a reply that goes out through the
 * conversation's channel, or an internal note that stays in Odoo. Drawn on
 * `composer_is_internal`, which is all the switch ever was.
 *
 * A scheduled reply being edited cannot become a note, so the note tab is not
 * offered then: it would be a choice with no effect.
 */
export class OmniComposeTabsField extends Component {
    static template = "ewin_omnichannel_core.OmniComposeTabsField";
    static props = { ...standardFieldProps };

    get data() {
        return this.props.record.data;
    }

    get isNote() {
        return Boolean(this.data[this.props.name]);
    }

    get editing() {
        return Boolean(this.data.composer_editing_message_id);
    }

    get channelName() {
        const channel = this.data.channel_id;
        return (channel && (channel.display_name || channel[1])) || "";
    }

    get replyLabel() {
        return this.channelName ? `Reply in ${this.channelName}` : "Reply";
    }

    select(note) {
        if (note !== this.isNote) {
            this.props.record.update({ [this.props.name]: note });
        }
    }
}

export const omniComposeTabsField = {
    component: OmniComposeTabsField,
    supportedTypes: ["boolean"],
};

registry.category("fields").add("omni_compose_tabs", omniComposeTabsField);
