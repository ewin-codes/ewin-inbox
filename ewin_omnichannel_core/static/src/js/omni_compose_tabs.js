import { Component, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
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
        // What the scheduled pane above shows: it reads the waiting replies
        // itself, so its count runs ahead of the record's between reloads.
        this.scheduled = proxy({ count: null, open: false });
        useBus(this.env.bus, "OMNI:SCHEDULED_STATE", ({ detail }) => {
            if (detail?.resId === this.props.record.resId) {
                this.scheduled.count = detail.count;
                this.scheduled.open = detail.open;
            }
        });
    }

    get data() {
        return this.props.record.data;
    }

    get scheduledCount() {
        return this.scheduled.count ?? (this.data.scheduled_count || 0);
    }

    get scheduledLabel() {
        return this.uiService.isSmall ? "" : _t("Scheduled");
    }

    get backLabel() {
        return this.uiService.isSmall ? _t("Chat") : _t("Back to chat");
    }

    toggleScheduled() {
        this.env.bus.trigger("OMNI:SCHEDULED_TOGGLE", { resId: this.props.record.resId });
    }

    get isNote() {
        return Boolean(this.data[this.props.name]);
    }

    get editing() {
        return Boolean(this.data.composer_editing_message_id);
    }

    /** The channel the reply goes out in: a website form is answered by email. */
    get channelName() {
        return this.data.reply_channel_name || "";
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
