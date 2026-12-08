/** @odoo-module **/

import { Component, onMounted, onWillUnmount, onWillUpdateProps, useEffect, useRef, useState, useSubEnv } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";
import { FormCompiler } from "@web/views/form/form_compiler";
import { View } from "@web/views/view";
import { CallbackRecorder, useSetupAction } from "@web/search/action_hook";
import { OmniConversationListController } from "./omni_conversation_list";

const { DateTime } = luxon;

// rows loaded at a time; scrolling to the end of the list loads the next ones
const PAGE = 80;
const TYPING = new Set(["INPUT", "TEXTAREA", "SELECT"]);

/** Initials of a name for an avatar without a picture: "Chloé Laurent" -> "CL". */
export function initials(name) {
    const words = String(name || "").replace(/[@+_.\d]+/g, " ").trim().split(/\s+/).filter(Boolean);
    return (words.slice(0, 2).map((w) => w[0]).join("") || "?").toUpperCase();
}

/** Today a time, earlier a date: a chat list's way of saying when. */
export function cardTime(when, now = DateTime.local()) {
    if (!when) {
        return "";
    }
    const local = when.setZone ? when.setZone("default") : when;
    if (local.hasSame(now, "day")) {
        return local.toFormat("HH:mm");
    }
    return local.toLocaleString(local.hasSame(now, "year")
        ? { day: "numeric", month: "short" }
        : { day: "numeric", month: "short", year: "2-digit" });
}

/** One conversation in the list: who, where from, when, and the start of the last message. */
export class OmniConversationCard extends Component {
    static template = "ewin_omnichannel_core.ConversationCard";
    static props = { record: Object };

    get data() {
        return this.props.record.data;
    }

    get name() {
        return this.data.customer_name || "";
    }

    get partnerId() {
        const partner = this.data.partner_id;
        return Array.isArray(partner) ? partner[0] : partner?.id || false;
    }

    get avatarUrl() {
        return this.partnerId && this.data.customer_has_avatar
            ? `/web/image/res.partner/${this.partnerId}/avatar_128`
            : "";
    }

    get initials() {
        return initials(this.name);
    }

    get time() {
        return cardTime(this.data.last_message_at);
    }

    get unread() {
        const count = this.data.unread_count || 0;
        return count > 99 ? "99+" : count;
    }

    get hasScheduled() {
        return String(this.data.scheduled_badge || "").length > 0;
    }
}

/** The cards, one under another; the open one is marked. */
export class OmniSplitCards extends Component {
    static template = "ewin_omnichannel_core.SplitCards";
    static components = { OmniConversationCard };
    static props = { list: Object, split: Object, onOpen: Function };

    setup() {
        // a new selection re-renders the cards at once
        this.split = useState(this.props.split);
    }
}

/**
 * The open conversation: its whole form, as on its own page. The form is a fresh view per
 * conversation; whatever it holds unsaved (a half-written reply) is saved through `recorder`
 * before another one opens.
 */
export class OmniSplitPanel extends Component {
    static template = "ewin_omnichannel_core.SplitPanel";
    static components = { View };
    static props = {
        resModel: String,
        resId: { type: [Number, { value: null }], optional: true },
        context: { type: Object, optional: true },
        recorder: Object,
        reloadList: Function,
        isSmall: { type: Boolean, optional: true },
        onBack: Function,
    };

    setup() {
        const config = this.env.config;
        useSubEnv({
            // the form must not rename the page or step back in the breadcrumbs: the page is the list
            config: { ...config, setDisplayName: () => {}, historyBack: () => {} },
            omniSplitReload: () => this.props.reloadList(),
            // a phone keeps the form's buttons in the form's own control panel, which the panel has not
            omniSplitPanel: true,
        });
    }

    get viewProps() {
        return {
            type: "form",
            resModel: this.props.resModel,
            resId: this.props.resId,
            context: this.props.context || {},
            display: { controlPanel: false },
            mode: "edit",
            __beforeLeave__: this.props.recorder,
        };
    }
}

export class OmniSplitListController extends OmniConversationListController {
    static template = "ewin_omnichannel_core.SplitListView";
    static components = { ...OmniConversationListController.components, OmniSplitCards, OmniSplitPanel };

    setup() {
        super.setup();
        this.split = useState({ resId: null, open: true });
        this.splitRef = useRef("split");
        this.recorder = new CallbackRecorder();
        this.onKeydown = this.onKeydown.bind(this);
        this.onScroll = this.onScroll.bind(this);
        // leaving the list for another menu saves the open conversation's draft too
        useSetupAction({ beforeLeave: () => this.saveDraft() });
        onMounted(() => {
            window.addEventListener("keydown", this.onKeydown, true);
            this.splitRef.el?.addEventListener("scroll", this.onScroll, true);
        });
        onWillUnmount(() => {
            window.removeEventListener("keydown", this.onKeydown, true);
            this.splitRef.el?.removeEventListener("scroll", this.onScroll, true);
        });
        // another filter or grouping is another list: its first conversation opens
        onWillUpdateProps(async (next) => {
            const key = (props) => JSON.stringify([props.domain, props.groupBy]);
            // a draft that could not be saved keeps its conversation open
            if (key(next) !== key(this.props) && (await this.saveDraft())) {
                this.split.resId = null;
            }
        });
        // rows of a grouped list mark the open conversation themselves
        useEffect(
            () => {
                for (const row of this.splitRef.el?.querySelectorAll(".o_data_row") || []) {
                    const record = this.model.root.records.find((r) => r.id === row.dataset.id);
                    row.classList.toggle("o_omni_split_selected", !!record && record.resId === this.split.resId);
                }
            },
            () => [this.split.resId, this.model.root.records]
        );
        useEffect(
            () => this.selectFirst(),
            () => [this.split.open, this.model.root.records, this.model.root.records.length, this.env.isSmall]
        );
    }

    /**
     * A computer opens the first conversation when nothing is open. One that is open stays
     * open when it leaves the list (taken, answered, set to wait): only a click changes it.
     */
    selectFirst() {
        const root = this.model.root;
        if (!this.split.open || this.env.isSmall || root.isGrouped || this.split.resId) {
            return;
        }
        this.split.resId = root.records[0]?.resId ?? null;
    }

    /** Save what the open conversation holds unsaved; false when it could not be saved. */
    async saveDraft() {
        const results = await Promise.all(this.recorder.callbacks.map((callback) => callback()));
        return !results.includes(false);
    }

    get className() {
        return `${super.className} o_omni_split_view`;
    }

    get showCards() {
        const root = this.model.root;
        return Boolean(this.split.open && !root.isGrouped && root.records.length);
    }

    get showPanel() {
        // an empty list keeps Odoo's own help across the whole width, unless a conversation is open
        const root = this.model.root;
        return Boolean(this.split.open && (root.count || this.split.resId) && (!this.env.isSmall || this.split.resId));
    }

    async openRecord(record) {
        if (!this.split.open) {
            return super.openRecord(record);
        }
        if (record.resId === this.split.resId || !(await this.saveDraft())) {
            return;
        }
        this.split.resId = record.resId;
    }

    async onBack() {
        if (await this.saveDraft()) {
            this.split.resId = null;
        }
    }

    async togglePanel() {
        if (this.split.open && !(await this.saveDraft())) {
            return;
        }
        this.split.open = !this.split.open;
    }

    onPageChangeScroll() {
        // the pager starts the new page at its top, whichever of cards or table is on screen
        const el = this.splitRef.el?.querySelector(".o_list_renderer");
        if (el) {
            el.scrollTop = 0;
        }
    }

    async reloadList() {
        await this.model.root.load();
    }

    move(delta) {
        const records = this.model.root.records;
        if (!records.length) {
            return;
        }
        const index = records.findIndex((r) => r.resId === this.split.resId);
        const next = index === -1 ? records[0] : records[Math.min(Math.max(index + delta, 0), records.length - 1)];
        this.openRecord(next);
        this.splitRef.el?.querySelector(`.o_omni_split_card[data-res-id="${next.resId}"], .o_data_row[data-id="${next.id}"]`)
            ?.scrollIntoView({ block: "nearest" });
    }

    onKeydown(ev) {
        // arrows move through the list only while nothing else has the keyboard
        const target = ev.target;
        const root = this.splitRef.el;
        if (!this.split.open || !root?.isConnected || ev.altKey || ev.ctrlKey || ev.metaKey
            || TYPING.has(target.tagName) || target.isContentEditable
            || document.querySelector(".modal, .o_dialog")
            || target.closest?.(".dropdown-menu, .o-dropdown--menu, .o_popover, .o-overlay-item, .o_omni_split_panel")
            || !(target === document.body || target === document.documentElement || root.contains(target))) {
            return;
        }
        if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
            ev.preventDefault();
            ev.stopPropagation();
            this.move(ev.key === "ArrowDown" ? 1 : -1);
        }
    }

    async onScroll(ev) {
        const target = ev.target;
        if (!target.classList?.contains("o_omni_split_cards") || this.loadingMore) {
            return;
        }
        const root = this.model.root;
        const end = target.scrollTop + target.clientHeight >= target.scrollHeight - 40;
        if (end && root.records.length < root.count && !root.isGrouped) {
            this.loadingMore = true;
            try {
                await root.load({ limit: root.limit + PAGE });
            } finally {
                this.loadingMore = false;
            }
        }
    }
}

registry.category("views").add("omni_split_list", {
    ...listView,
    Controller: OmniSplitListController,
});

/** The conversation form; inside the list's panel, its buttons (Take, Close...) refresh the cards. */
export class OmniConversationFormController extends FormController {
    async afterExecuteActionButton(clickParams) {
        const result = await super.afterExecuteActionButton(...arguments);
        await this.env.omniSplitReload?.();
        return result;
    }
}

/** Inside the list's panel a phone shows the form's buttons (Take, Close...) on the status bar. */
export class OmniConversationFormCompiler extends FormCompiler {
    compileHeader(el, params) {
        const compiled = super.compileHeader(el, params);
        if (!params.asDropdownItems) {
            const buttons = [...compiled.children].find((child) => child.tagName === "StatusBarButtons");
            buttons?.setAttribute("t-if", "!__comp__.env.isSmall or __comp__.env.inDialog or __comp__.env.omniSplitPanel");
        }
        return compiled;
    }
}

registry.category("views").add("omni_conversation_form", {
    ...formView,
    Controller: OmniConversationFormController,
    Compiler: OmniConversationFormCompiler,
});
