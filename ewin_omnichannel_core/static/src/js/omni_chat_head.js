import { Component, onMounted, onPatched, onWillDestroy, proxy, signal, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Many2ManyTagsField, many2ManyTagsField } from "@web/views/fields/many2many_tags/many2many_tags_field";
import { PriorityField, priorityField } from "@web/views/fields/priority/priority_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { StatusBarButtons } from "@web/views/form/status_bar_buttons/status_bar_buttons";
import { FormRenderer } from "@web/views/form/form_renderer";
import { OmniSetupIcon } from "../setup/icon";

/**
 * Who the conversation is with, at the left end of the form's own status bar:
 * the channel's logo, the name and the address on the channel (@username, phone,
 * email). A click opens the customer and routing block under the bar, the same
 * block a phone opens from its header name.
 */
export class OmniChatHead extends Component {
    static template = "ewin_omnichannel_core.OmniChatHead";

    props = useProps(standardWidgetProps);

    setup() {
        this.state = proxy({ open: false });
    }

    get data() {
        return this.props.record.data;
    }

    _details(ev) {
        return ev.currentTarget
            .closest(".o_form_renderer, .o_form_view")
            ?.querySelector("details.o_omni_info");
    }

    toggleInfo(ev) {
        const details = this._details(ev);
        if (details) {
            details.open = !details.open;
            this.state.open = details.open;
        }
    }
}

registry.category("view_widgets").add("omni_chat_head", { component: OmniChatHead });

/** The customer's address on the channel, whole, with a button that copies it. */
export class OmniHandleField extends Component {
    static template = "ewin_omnichannel_core.OmniHandleField";
    static components = { OmniSetupIcon };

    props = useProps(standardFieldProps);

    setup() {
        this.notification = useService("notification");
        // a browser gives the clipboard to https pages only; elsewhere the text can still be selected
        this.canCopy = Boolean(browser.navigator.clipboard);
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    async copy() {
        await browser.navigator.clipboard.writeText(this.value);
        this.notification.add(_t("Copied"), { type: "success" });
    }
}

registry.category("fields").add("omni_handle", { component: OmniHandleField, supportedTypes: ["char"] });

/** Odoo 20 keeps a star until the form is left; here it is saved at once, as before, and the card shows it. */
export class OmniPriorityField extends PriorityField {
    async updateRecord(value) {
        await super.updateRecord(value);
        await this.props.record.save();
    }
}

registry.category("fields").add("omni_priority", {
    ...priorityField,
    component: OmniPriorityField,
    additionalClasses: ["o_field_priority"],
});

/** Tags in a box of the whole width: a click anywhere in it opens the list, the cross takes a tag away. */
export class OmniTagsField extends Many2ManyTagsField {
    static template = "ewin_omnichannel_core.OmniTagsField";

    openList(ev) {
        if (ev.target.closest("input, a, button, .o-autocomplete--dropdown-menu")) {
            return;
        }
        const input = ev.currentTarget.querySelector("input");
        input?.focus();
        input?.click();
    }
}

registry.category("fields").add("omni_tags", {
    ...many2ManyTagsField,
    component: OmniTagsField,
    additionalClasses: ["o_field_many2many_tags"],
});

/**
 * The form's buttons on one line, whatever the width: those that do not fit
 * fold into a menu at the end of the line instead of wrapping onto a second
 * one, which would take back the height the compact header gave the chat.
 *
 * Every button stays rendered in the line so it can be measured; the ones past
 * the edge are hidden there and drawn again in the menu.
 */
export class OmniStatusBarButtons extends StatusBarButtons {
    static template = "ewin_omnichannel_core.OmniStatusBarButtons";

    rowRef = signal.ref();

    setup() {
        super.setup();
        this.state = proxy({ fit: Infinity });
        // measured after every render: the buttons shown depend on the record
        onPatched(() => this.measure());
        let observer = null;
        let barWidth = null;
        onMounted(() => {
            this.measure();
            observer = new ResizeObserver((entries) => {
                this.measure();
                // Odoo's status folds its steps on a window resize only; the
                // bar also narrows when the list beside it widens.
                const width = Math.round(entries[0]?.contentRect.width || 0);
                if (barWidth !== null && width !== barWidth) {
                    window.dispatchEvent(new Event("resize"));
                }
                barWidth = width;
            });
            const row = this.rowRef();
            const bar = row?.closest(".o_form_statusbar");
            if (bar) {
                observer.observe(bar);
            }
            // the room for the buttons also changes when a neighbour in the
            // bar changes (the customer's name loads, the bot's mode changes)
            const slot = row?.parentElement;
            if (slot) {
                observer.observe(slot);
            }
        });
        onWillDestroy(() => observer?.disconnect());
    }

    measure() {
        const row = this.rowRef();
        if (!row) {
            return;
        }
        // a phone shows the buttons as a list in the header's menu: nothing folds
        if (this.uiService.isSmall) {
            if (this.state.fit !== Infinity) {
                this.state.fit = Infinity;
            }
            return;
        }
        // Every button stays in the row, the folded ones hidden and out of
        // the flow, so each is measured even while it sits in the menu.
        const slot = row.parentElement;
        const items = [...row.children];
        const available = slot.clientWidth;
        const gap = parseFloat(getComputedStyle(row).columnGap) || 0;
        const widths = items.map((item) => item.offsetWidth);
        const span = (count) =>
            widths.slice(0, count).reduce((sum, width) => sum + width, 0) +
            gap * Math.max(count - 1, 0);
        let fit = items.length;
        if (span(fit) > available + 0.5) {
            // the menu's button takes its place at the end of the row
            const more = slot.querySelector(".o_omni_sbb_more")?.offsetWidth || 110;
            const slotGap = parseFloat(getComputedStyle(slot).columnGap) || 0;
            while (fit > 0 && span(fit) + slotGap + more > available + 0.5) {
                fit--;
            }
        }
        if (fit !== this.state.fit) {
            this.state.fit = fit;
        }
    }

    get overflow() {
        return this.visibleSlotNames.slice(this.state.fit);
    }
}

/**
 * The conversation's status for a phone's menu: the four steps in order, the
 * current one marked. Odoo's status bar folds its steps into a menu of its own
 * when they do not fit a line, a menu inside a menu on a phone.
 */
export class OmniStatusSteps extends Component {
    static template = "ewin_omnichannel_core.OmniStatusSteps";
    static steps = ["new", "open", "pending", "closed"];

    props = useProps(standardWidgetProps);

    get steps() {
        const selection = this.props.record.fields.state?.selection || [];
        const labels = Object.fromEntries(selection);
        const current = this.props.record.data.state;
        return OmniStatusSteps.steps
            .filter((value) => labels[value])
            .map((value) => ({ value, label: labels[value], current: value === current }));
    }
}

registry.category("view_widgets").add("omni_status_steps", { component: OmniStatusSteps });

export class OmniConversationFormRenderer extends FormRenderer {
    static components = { ...FormRenderer.components, OmniStatusBarButtons };
}
