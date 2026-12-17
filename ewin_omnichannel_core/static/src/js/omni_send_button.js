import { Component, onWillDestroy, signal, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useDateTimePicker } from "@web/core/datetime/datetime_picker_hook";
import { _t } from "@web/core/l10n/translation";
import { omniSend } from "./omni_composer";

const { DateTime } = luxon;

/**
 * The button that sends what the card holds, drawn on `composer_scheduled_at`.
 *
 * It says what it will do: Send, Send <when> once a moment is picked,
 * Reschedule while a waiting reply is being edited, Save note for a note. A
 * reply sent with it waits for the customer. The arrow beside it offers Send
 * later, which opens the date and time picker, and Send now once a moment is
 * picked. A picked moment has a cross that takes it back.
 */
export class OmniSendButtonField extends Component {
    static template = "ewin_omnichannel_core.OmniSendButtonField";
    static components = { Dropdown, DropdownItem };

    props = useProps(standardFieldProps);
    anchorRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        const component = this;
        // the hook reads these on every render, so they follow the record
        this.picker = useDateTimePicker({
            target: this.anchorRef,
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
        this.onPickerKey = this.onPickerKey.bind(this);
        onWillDestroy(() => this.disarmApply());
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

    /** The channel has no way to answer this customer: only a note can be saved. */
    get blocked() {
        return !this.isNote && Boolean(this.data.reply_blocked);
    }

    get editing() {
        return Boolean(this.data.composer_editing_message_id);
    }

    get hint() {
        return this.data.send_shortcut === "enter" ? _t("Enter") : _t("Ctrl+Enter");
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
            return _t("today %s", time);
        }
        if (+day === +today.plus({ days: 1 })) {
            return _t("tomorrow %s", time);
        }
        return `${when.toLocaleString({ month: "short", day: "numeric" })}, ${time}`;
    }

    get label() {
        if (this.isNote) {
            return _t("Save note");
        }
        if (this.editing) {
            return _t("Reschedule");
        }
        return this.when ? _t("Send %s", this.whenLabel) : _t("Send");
    }

    /** A plain Send: no note, no reply being edited, no moment picked. */
    get isPlain() {
        return !this.isNote && !this.editing && !this.when;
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
        return !this.isNote && !this.blocked;
    }

    /** Editing keeps a send time: the way out is the Editing strip's Cancel. */
    get canClear() {
        return Boolean(this.when) && !this.isNote && !this.editing;
    }

    get pickerValue() {
        return this.when || DateTime.local().plus({ hours: 1 }).startOf("hour");
    }

    async send() {
        await omniSend(this.props.record, this.orm, this.env);
    }

    async sendNow() {
        if (this.when) {
            await this.props.record.update({ [this.props.name]: false });
        }
        await this.send();
    }

    sendLater() {
        this.picker.open(0);
        this.armApply();
    }

    /**
     * The picker opens on a proposed moment (the next round hour), and Odoo's picker calls
     * onApply only for a value other than the one it opened on: Apply on the proposal would do
     * nothing. Apply (the button, or Enter) takes what the picker shows, proposal or not.
     */
    armApply() {
        this.disarmApply();
        document.addEventListener("click", this.onPickerKey, true);
        document.addEventListener("keydown", this.onPickerKey, true);
    }

    disarmApply() {
        document.removeEventListener("click", this.onPickerKey, true);
        document.removeEventListener("keydown", this.onPickerKey, true);
    }

    onPickerKey(ev) {
        const picker = document.querySelector(".o_datetime_picker");
        if (!picker) {
            this.disarmApply(); // closed some other way
            return;
        }
        // Apply is .o_apply up to Odoo 18, the primary of .o_datetime_buttons from 19 on
        const apply = ev.type === "click"
            ? ev.target.closest?.(".o_apply, .o_datetime_buttons .btn-primary")
            : ev.key === "Enter";
        if (!apply) {
            return;
        }
        this.disarmApply();
        const value = this.picker.state.value;
        if (value && !this.when) {
            this.props.record.update({ [this.props.name]: value });
        }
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
