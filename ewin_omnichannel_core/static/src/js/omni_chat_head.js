/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { StatusBarButtons } from "@web/views/form/status_bar_buttons/status_bar_buttons";
import { FormRenderer } from "@web/views/form/form_renderer";

/**
 * Who the conversation is with, at the left end of the form's own status bar:
 * the name and a chip with the channel. A click opens the customer and routing
 * block under the bar, the same block a phone opens from its header name.
 */
export class OmniChatHead extends Component {
    static template = "ewin_omnichannel_core.OmniChatHead";
    static props = { ...standardWidgetProps };

    setup() {
        this.state = useState({ open: false });
    }

    get data() {
        return this.props.record.data;
    }

    get channel() {
        const channel = this.data.channel_id;
        return (channel && (channel.display_name || channel[1])) || "";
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

    setup() {
        super.setup?.();
        this.rowRef = useRef("row");
        this.state = useState({ fit: Infinity });
        useEffect(() => this.measure());
        let observer = null;
        let barWidth = null;
        onMounted(() => {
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
            const bar = this.rowRef.el?.closest(".o_form_statusbar");
            if (bar) {
                observer.observe(bar);
            }
        });
        onWillUnmount(() => observer?.disconnect());
    }

    measure() {
        const row = this.rowRef.el;
        if (!row) {
            return;
        }
        const items = [...row.children];
        const available = row.clientWidth;
        const gap = parseFloat(getComputedStyle(row).columnGap) || 0;
        let used = 0;
        let fit = items.length;
        for (const [index, item] of items.entries()) {
            const next = used + (index ? gap : 0) + item.offsetWidth;
            if (next > available + 0.5) {
                fit = index;
                break;
            }
            used = next;
        }
        if (fit !== this.state.fit) {
            this.state.fit = fit;
        }
    }

    get overflow() {
        return this.visibleSlotNames.slice(this.state.fit);
    }
}

export class OmniConversationFormRenderer extends FormRenderer {
    static components = { ...FormRenderer.components, OmniStatusBarButtons };
}
