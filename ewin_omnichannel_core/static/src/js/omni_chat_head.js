import { Component, onMounted, onPatched, onWillDestroy, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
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
 * the channel's logo, the name, the address on the channel (@username, phone,
 * email) and the language of the customer. A click opens the customer and routing block under the bar, the same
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

/** Odoo's priority drawn with Lucide stars, in the block and in the line above the conversation; saved at once. */
export class OmniPriorityField extends PriorityField {
    static template = "ewin_omnichannel_core.OmniPriorityField";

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
 * The tags to choose from: a search, the tags with a check on the conversation's own,
 * and a new tag out of the text typed for those who may add tags.
 */
export class OmniTagMenu extends Component {
    static template = "ewin_omnichannel_core.OmniTagMenu";

    props = useProps({ chosen: t.array(), setTag: t.function(), close: t.function().optional() });
    inputRef = signal.ref();
    text = signal("");

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ active: 0, chosen: [...this.props.chosen], tags: [] });
        this.canCreate = false;
        onWillStart(async () => {
            [this.state.tags, this.canCreate] = await Promise.all([
                this.orm.searchRead("omnichannel.tag", [], ["name", "color"]),
                user.checkAccessRight("omnichannel.tag", "create"),
            ]);
        });
        onMounted(() => this.inputRef()?.focus());
    }

    get items() {
        const typed = this.text().trim();
        const text = typed.toLowerCase();
        const items = this.state.tags
            .filter((tag) => tag.name.toLowerCase().includes(text))
            .map((tag) => ({ id: tag.id, tag }));
        if (text && this.canCreate && !this.state.tags.some((tag) => tag.name.toLowerCase() === text)) {
            items.push({ id: "new", create: typed });
        }
        return items;
    }

    isChosen(tag) {
        return this.state.chosen.includes(tag.id);
    }

    onInput() {
        this.state.active = 0;
    }

    onKeydown(ev) {
        const items = this.items;
        if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
            ev.preventDefault();
            const step = ev.key === "ArrowDown" ? 1 : items.length - 1;
            this.state.active = items.length ? (this.state.active + step) % items.length : 0;
        } else if (ev.key === "Enter" && items[this.state.active]) {
            ev.preventDefault();
            this.choose(items[this.state.active]);
        }
    }

    async choose(item) {
        let tag = item.tag;
        if (!tag) {
            if (this.creating) {
                return;
            }
            this.creating = true;
            try {
                const [id, name] = await this.orm.call("omnichannel.tag", "name_create", [item.create]);
                tag = { id, name, color: 0 };
            } finally {
                this.creating = false;
            }
            this.state.tags.push(tag);
            this.text.set("");
            this.state.active = 0;
        }
        const on = !this.isChosen(tag);
        this.state.chosen = on
            ? [...this.state.chosen, tag.id]
            : this.state.chosen.filter((id) => id !== tag.id);
        await this.props.setTag(tag.id, on);
    }
}

/**
 * The priority and the tags on the line above the conversation, changed there and saved at
 * once. `shown` says how many tags have room: the others are counted ("+3"), and with none
 * of them the tags are one button with their number. Whatever is not drawn stays rendered,
 * hidden and out of the flow, so it can be measured (OmniStatusBarButtons does).
 */
export class OmniMarks extends Component {
    static template = "ewin_omnichannel_core.OmniMarks";
    static components = { OmniPriorityField };

    props = useProps({ record: t.object(), shown: t.number(), onChange: t.function() });
    tagsRef = signal.ref();

    setup() {
        this.menu = usePopover(OmniTagMenu, { position: "bottom-end", arrow: false, popoverClass: "o_omni_tag_popover" });
        onMounted(() => this.props.onChange());
        onPatched(() => this.props.onChange());
    }

    get tags() {
        return this.props.record.data.tag_ids.records.map((record) => ({
            id: record.resId,
            name: record.data.display_name,
            color: record.data.color || 0,
        }));
    }

    /** The tags past the room there is. */
    get rest() {
        return Math.max(this.tags.length - this.props.shown, 0);
    }

    /** No tag fits: one button stands for them all. */
    get folded() {
        return this.tags.length > 0 && this.props.shown < 1;
    }

    openMenu() {
        if (this.menu.isOpen) {
            this.menu.close();
            return;
        }
        // the row, not the button: the button gives its place to another one as tags come and go
        this.menu.open(this.tagsRef(), {
            chosen: this.tags.map((tag) => tag.id),
            setTag: (id, on) => this.setTag(id, on),
        });
    }

    async setTag(id, on) {
        const record = this.props.record;
        await record.data.tag_ids.addAndRemove(on ? { add: [id] } : { remove: [id] });
        await record.save();
    }
}

/** An element's width with its margins; nothing for one that is not drawn. */
function outerWidth(el) {
    const width = el.getBoundingClientRect().width;
    if (!width) {
        return 0;
    }
    const style = getComputedStyle(el);
    return width + (parseFloat(style.marginLeft) || 0) + (parseFloat(style.marginRight) || 0);
}

/** Widths one after another with the gap between them. */
function span(widths, gap) {
    return widths.reduce((sum, width) => sum + width, 0) + gap * Math.max(widths.length - 1, 0);
}

function gapOf(el) {
    return parseFloat(getComputedStyle(el).columnGap) || 0;
}

// the customer's name with its logo and address takes no more than this
const HEAD_MAX = 440;
// and narrows to its logo and the start of the name
const HEAD_MIN = 100;

/**
 * The form's buttons, the priority and the tags on one line, whatever the width. As the
 * line narrows the buttons go into a menu one by one (Take stays: it is the first thing
 * an operator does), then the tags are counted, then they become one button, then the
 * customer's address leaves the name. Nothing wraps onto a second line, which would take
 * back the height the compact header gave the chat.
 *
 * Every button stays rendered in the line so it can be measured; the ones past
 * the edge are hidden there and drawn again in the menu.
 */
export class OmniStatusBarButtons extends StatusBarButtons {
    static template = "ewin_omnichannel_core.OmniStatusBarButtons";
    static components = { ...StatusBarButtons.components, OmniMarks };

    line = useProps({ record: t.object().optional() });
    rowRef = signal.ref();

    setup() {
        super.setup();
        this.state = proxy({ fit: Infinity, shown: Infinity });
        this.measure = this.measure.bind(this);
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
            const bar = this.rowRef()?.closest(".o_form_statusbar");
            if (bar) {
                observer.observe(bar);
            }
            // the room for the buttons also changes when a neighbour in the
            // bar changes (the customer's name loads, the bot's mode changes)
            const slot = this.rowRef()?.parentElement;
            if (slot) {
                observer.observe(slot);
            }
        });
        onWillDestroy(() => observer?.disconnect());
    }

    get isSmall() {
        return this.uiService.isSmall;
    }

    measure() {
        const row = this.rowRef();
        const slot = row?.parentElement;
        const bar = row?.closest(".o_form_statusbar");
        if (!bar) {
            return;
        }
        const head = bar.querySelector(":scope > .o_widget_omni_chat_head");
        // a phone shows it all as a list in the header's menu: nothing folds
        if (this.isSmall) {
            slot.style.minWidth = "";
            this.setFit({ fit: Infinity, shown: Infinity });
            return;
        }
        const slotGap = gapOf(slot);
        const buttons = [...row.children];
        const buttonWidths = buttons.map(outerWidth);
        const buttonGap = gapOf(row);
        if (!bar.classList.contains("o_omni_tiny")) {
            this.moreWidth = slot.querySelector(".o_omni_sbb_more")?.offsetWidth || this.moreWidth || 110;
        }
        const buttonsWidth = (fit) =>
            span(buttonWidths.slice(0, fit), buttonGap) +
            (fit < buttons.length ? (fit ? slotGap : 0) + this.moreWidth : 0);
        const count = buttons.length;
        let least = buttons[0]?.querySelector("[name='action_take']") ? 1 : 0;
        if (least >= count || buttonsWidth(least) >= buttonsWidth(count)) {
            least = count; // a menu wider than the buttons it would hold saves nothing
        }

        const marks = slot.querySelector(".o_omni_marks");
        const tagWidths = marks ? [...marks.querySelectorAll(".o_omni_mark_tag")].map(outerWidth) : [];
        const marksWidth = (shown) => {
            if (!marks) {
                return 0;
            }
            const width = (selector) => outerWidth(marks.querySelector(selector));
            const tags = marks.querySelector(".o_omni_marks_tags");
            const parts = tagWidths.slice(0, shown);
            if (tagWidths.length && !shown) {
                parts.push(width(".o_omni_tags_count"));
            } else {
                if (shown < tagWidths.length) {
                    parts.push(width(".o_omni_tags_rest"));
                }
                parts.push(width(".o_omni_tags_add"));
            }
            return slotGap + width(".o_omni_marks_priority") + gapOf(marks) + span(parts, gapOf(tags));
        };

        // what the rest of the line leaves; the name counts whole, its subject gives way
        const statusButtons = [...bar.querySelectorAll(".o_field_statusbar button")].filter((el) => el.offsetWidth);
        const statusFolded = statusButtons.length === 1;
        const style = getComputedStyle(bar);
        const others = [...bar.children]
            .filter((el) => el !== slot && el !== head)
            // a status folded into one button may be squeezed under it
            .map((el) => Math.max(outerWidth(el), statusFolded && el.contains(statusButtons[0]) ? statusButtons[0].offsetWidth : 0))
            .filter(Boolean);
        const parts = others.length + 1 + (head ? 1 : 0);
        const room = bar.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
            - others.reduce((sum, width) => sum + width, 0) - gapOf(bar) * (parts - 1);
        const name = this.headWidths(head);

        // from everything on the line to the least there can be; the first that fits stays
        const steps = [];
        for (let fit = count; fit >= least; fit--) {
            steps.push({ fit, shown: tagWidths.length });
        }
        for (let shown = tagWidths.length - 1; shown >= 0; shown--) {
            steps.push({ fit: least, shown });
        }
        const need = (step) => buttonsWidth(step.fit) + marksWidth(step.shown);
        const found = steps.find((step) => need(step) + name.whole <= room + 0.5);
        let chosen = found || steps.at(-1);
        let minimum = need(chosen);
        // A tablet held upright: the status is one button already and the line is still too
        // long, so Take goes into the menu as well, then the menu's button loses its word
        // and the customer keeps the logo alone.
        let tiny = false;
        // the language gives way before Take does
        const noLang = !found && minimum + name.least > room;
        const headLeast = Math.max(HEAD_MIN, noLang ? name.bare : name.least);
        if (!found && statusFolded && minimum + headLeast > room) {
            chosen = { fit: least === count && count < 2 ? count : 0, shown: 0 };
            minimum = need(chosen);
            tiny = minimum + headLeast > room;
        }
        bar.classList.toggle("o_omni_tiny", tiny);
        bar.classList.toggle("o_omni_nolang", noLang);
        // without its address the name still has room of its own
        bar.classList.toggle("o_omni_tight", !found);
        if (head) {
            head.style.maxWidth = `${Math.min(HEAD_MAX, Math.max(found ? name.whole : name.short, Math.floor(room - need(chosen))))}px`;
            // The name outranks the status's steps: the room they would leave by folding to
            // the current one is the name's, and the language and the chevron are never cut.
            const status = statusButtons.length > 1 ? statusButtons[0].closest(".o_field_statusbar") : null;
            const current = status?.querySelector("button.o_arrow_button_current, button[aria-checked='true']");
            const spare = status && current ? Math.max(0, outerWidth(status) - current.offsetWidth) : 0;
            const keep = tiny ? 0 : Math.min(name.short, Math.max(headLeast, Math.floor(room + spare - need(chosen))));
            head.style.minWidth = keep ? `${keep}px` : "";
        }
        // the line's other parts narrow before the least that always stays
        slot.style.minWidth = tiny ? "max-content" : `${Math.ceil(found ? Math.min(...steps.map(need)) : minimum)}px`;
        this.setFit(chosen);
    }

    /** The customer's button with the address on the channel and without it. */
    headWidths(head) {
        const button = head?.querySelector(".o_omni_head");
        if (!button) {
            return { whole: 0, short: 0, least: 0, bare: 0 };
        }
        const style = getComputedStyle(button);
        const edges = ["paddingLeft", "paddingRight", "borderLeftWidth", "borderRightWidth"]
            .reduce((sum, name) => sum + (parseFloat(style[name]) || 0), 0);
        const width = (selector) => {
            const el = button.querySelector(selector);
            return el ? Math.max(el.scrollWidth, Math.ceil(el.getBoundingClientRect().width)) : 0;
        };
        const gap = gapOf(button);
        const short = edges + span(
            [".o_omni_head_logo", ".o_omni_head_name", ".o_omni_head_lang", ".o_omni_head_chevron"].map(width).filter(Boolean), gap);
        const handle = width(".o_omni_head_handle");
        // the logo, the start of the name, the language and the chevron: less than that cuts the chevron off
        const nameLeast = Math.min(width(".o_omni_head_name"), parseFloat(getComputedStyle(button.querySelector(".o_omni_head_name") || button).minWidth) || 0);
        const least = edges + span(
            [width(".o_omni_head_logo"), nameLeast, width(".o_omni_head_lang"), width(".o_omni_head_chevron")].filter(Boolean), gap);
        const lang = width(".o_omni_head_lang");
        return {
            least: Math.min(least, HEAD_MAX),
            bare: Math.min(lang ? least - lang - gap : least, HEAD_MAX),
            short: Math.min(short, HEAD_MAX),
            whole: Math.min(handle ? short + gap + handle : short, HEAD_MAX),
        };
    }

    setFit({ fit, shown }) {
        if (fit !== this.state.fit) {
            this.state.fit = fit;
        }
        if (shown !== this.state.shown) {
            this.state.shown = shown;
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
