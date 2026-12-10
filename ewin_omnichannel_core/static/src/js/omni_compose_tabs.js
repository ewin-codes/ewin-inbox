import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { _t } from "@web/core/l10n/translation";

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

    props = useProps(standardFieldProps);

    setup() {
        this.uiService = useService("ui");
    }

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

    /** A phone has room for one word per tab. */
    get replyLabel() {
        return this.channelName && !this.uiService.isSmall ? _t("Reply in %s", this.channelName) : _t("Reply");
    }

    get noteLabel() {
        return this.uiService.isSmall ? _t("Note") : _t("Internal note");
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
