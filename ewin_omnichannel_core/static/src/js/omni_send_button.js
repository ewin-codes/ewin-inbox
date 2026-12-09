/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useDateTimePicker } from "@web/core/datetime/datetime_hook";
import { omniSend } from "./omni_composer";

const { DateTime } = luxon;

/**
 * The button that sends what the card holds, drawn on `composer_scheduled_at`.
 *
 * It says what it will do: Send, Send <when> once a moment is picked,
 * Reschedule while a waiting reply is being edited, Save note for a note. A
 * reply sent with it waits for the customer. The arrow beside it offers Send
 * now, Send and close, Send and keep open, and Send later, which opens the
 * date and time picker. A picked moment has a cross that takes it back.
 */
export class OmniSendButtonField extends Component {
    static template = "ewin_omnichannel_core.OmniSendButtonField";
    static components = { Dropdown, DropdownItem };
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        const component = this;
        // the hook reads these on every render, so they follow the record
        this.picker = useDateTimePicker({
            target: "anchor",
            get pickerProps() {
                return {
                    type: "datetime",
                    value: component.pickerValue,
                    minDate: DateTime.local().startOf("day"),
                };
            },
            onApply: (value) => {
                if (value) {
                    component.props.record.update({ [component.props.name]: value });
                }
            },
        });
    }

    get data() {
        return this.props.record.data;
    }

    get when() {
        return this.data[this.props.name] || null;
    }

    get isNote() {
        return Boolean(this.data.composer_is_internal);
    }

    get editing() {
        return Boolean(this.data.composer_editing_message_id);
    }

    get hint() {
        return this.data.send_shortcut === "enter" ? "Enter" : "Ctrl+Enter";
    }

    /** "today 15:00", "tomorrow 9:00", "Dec 12, 9:00" */
    get whenLabel() {
        const when = this.when;
        if (!when) {
            return "";
        }
        const time = when.toLocaleString(DateTime.TIME_SIMPLE);
        const today = DateTime.local().startOf("day");
        const day = when.startOf("day");
        if (+day === +today) {
            return `today ${time}`;
        }
        if (+day === +today.plus({ days: 1 })) {
            return `tomorrow ${time}`;
        }
        return `${when.toLocaleString({ month: "short", day: "numeric" })}, ${time}`;
    }

    get label() {
        if (this.isNote) {
            return "Save note";
        }
        if (this.editing) {
            return "Reschedule";
        }
        return this.when ? `Send ${this.whenLabel}` : "Send";
    }

    /** Which Lucide icon leads the button: send, clock or lock. */
    get icon() {
        if (this.isNote) {
            return "lock";
        }
        return this.editing || this.when ? "clock" : "send";
    }

    /** A note is saved, not sent: there is nothing to defer about it. */
    get hasMenu() {
        return !this.isNote;
    }

    /** Editing keeps a send time: the way out is the Editing strip's Cancel. */
    get canClear() {
        return Boolean(this.when) && !this.isNote && !this.editing;
    }

    get pickerValue() {
        return this.when || DateTime.local().plus({ hours: 1 }).startOf("hour");
    }

    /** Send and close, Send and keep open: for a reply leaving now, not a planned one. */
    get hasAfterChoice() {
        return !this.when && !this.editing;
    }

    async send() {
        await omniSend(this.props.record, this.orm, this.env);
    }

    async sendAndClose() {
        await omniSend(this.props.record, this.orm, this.env, "close");
    }

    async sendKeepOpen() {
        await omniSend(this.props.record, this.orm, this.env, "open");
    }

    async sendNow() {
        if (this.when) {
            await this.props.record.update({ [this.props.name]: false });
        }
        await this.send();
    }

    sendLater() {
        this.picker.open(0);
    }

    clear() {
        this.props.record.update({ [this.props.name]: false });
    }
}

export const omniSendButtonField = {
    component: OmniSendButtonField,
    supportedTypes: ["datetime"],
};

registry.category("fields").add("omni_send_button", omniSendButtonField);
