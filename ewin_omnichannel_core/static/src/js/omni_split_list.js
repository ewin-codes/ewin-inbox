/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, onWillUpdateProps, status, useEffect, useRef, useState, useSubEnv } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { registry } from "@web/core/registry";
import { listView } from "@web/views/list/list_view";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";
import { FormCompiler } from "@web/views/form/form_compiler";
import { View } from "@web/views/view";
import { CallbackRecorder, useSetupAction } from "@web/search/action_hook";
import { SearchBarMenu } from "@web/search/search_bar_menu/search_bar_menu";
import { CheckboxItem } from "@web/core/dropdown/checkbox_item";
import { useDropdownState } from "@web/core/dropdown/dropdown_hooks";
import { user } from "@web/core/user";
import { useBus } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { useService } from "@web/core/utils/hooks";
import { OmniConversationListController } from "./omni_conversation_list";
import { toggleThreadSearch } from "./omni_thread_search";
import { OmniConversationFormRenderer } from "./omni_chat_head";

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
function badgeCount(value) {
    const count = value || 0;
    return count > 99 ? "99+" : count;
}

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
        return badgeCount(this.data.unread_count);
    }

    /** Read, but nobody has answered yet: the grey count. */
    get unanswered() {
        return this.data.unread_count ? 0 : badgeCount(this.data.unanswered_count);
    }

    /** One star for a high priority, two for an urgent one, as in the conversation. */
    get stars() {
        return Array.from({ length: Number(this.data.priority) || 0 }, (_, index) => index);
    }

    get priorityLabel() {
        const options = this.props.record.fields.priority?.selection || [];
        return options.find(([value]) => value === this.data.priority)?.[1] || "";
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

/** The tags in the menu of filters: several of them find the conversations that have any. */
export class OmniTagFilters extends Component {
    static template = "ewin_omnichannel_core.OmniTagFilters";
    static components = { CheckboxItem };
    static props = {};

    setup() {
        const orm = useService("orm");
        // the menu makes this component each time it opens, so a tag just added is there
        onWillStart(async () => {
            this.tags = this.item ? await orm.searchRead("omnichannel.tag", [], ["name"]) : [];
        });
        useBus(this.env.searchModel, "update", () => this.render());
    }

    /** The search view's "Tag" field. */
    get item() {
        return this.env.searchModel.getSearchItems((item) => item.type === "field" && item.fieldName === "tag_ids")[0];
    }

    get chosen() {
        const id = this.item.id;
        return this.env.searchModel.query
            .filter((element) => element.searchItemId === id && element.autocompleteValue)
            .map((element) => element.autocompleteValue);
    }

    isChosen(tag) {
        return this.chosen.some((value) => value.value === tag.id);
    }

    toggle(tag) {
        const model = this.env.searchModel;
        const { id, groupId } = this.item;
        if (!this.isChosen(tag)) {
            model.addAutoCompletionValues(id, { label: tag.name, operator: "=", value: tag.id });
            return;
        }
        // Odoo's search drops a field's values only together: the others come back, in one load
        const [last, ...others] = this.chosen.filter((value) => value.value !== tag.id).reverse();
        if (!last) {
            model.deactivateGroup(groupId);
            return;
        }
        model.blockNotification = true;
        try {
            model.deactivateGroup(groupId);
            others.reverse().forEach((value) => model.addAutoCompletionValues(id, value));
        } finally {
            model.blockNotification = false;
        }
        model.addAutoCompletionValues(id, last);
    }
}

/** Odoo's menu of filters and groupings with the tags beside the filters. */
export class OmniSearchBarMenu extends SearchBarMenu {
    static template = "ewin_omnichannel_core.OmniSearchBarMenu";
    static components = { ...SearchBarMenu.components, OmniTagFilters };
}

/**
 * The search over the cards, as Discuss's: one round field. What is typed finds a customer
 * or a word of the conversation; the filters and groupings of Odoo's search wait behind the
 * icon at its start, which counts the ones on.
 */
export class OmniListSearch extends Component {
    static template = "ewin_omnichannel_core.OmniListSearch";
    static components = { SearchBarMenu: OmniSearchBarMenu };
    static props = {};

    setup() {
        this.dropdownState = useDropdownState();
        this.state = useState({ text: this.textFacet?.values?.join(" ") || "" });
        this.applyLater = useDebounced(() => this.apply(), 350);
        useBus(this.env.searchModel, "update", () => this.render());
    }

    /** The search view's "Name or message" field. */
    get textItem() {
        return this.env.searchModel.getSearchItems((item) => item.type === "field" && item.fieldName === "name")[0];
    }

    get textFacet() {
        const item = this.textItem;
        return item && this.env.searchModel.facets.find((facet) => facet.groupId === item.groupId);
    }

    get filterCount() {
        const groupId = this.textItem?.groupId;
        return this.env.searchModel.facets.filter((facet) => facet.groupId !== groupId).length;
    }

    /** One search for the text typed: the previous one goes first, without a load of its own. */
    apply() {
        const model = this.env.searchModel;
        const item = this.textItem;
        const text = this.state.text.trim();
        if (!item || text === (this.textFacet?.values?.join(" ") || "")) {
            return;
        }
        if (this.textFacet) {
            model.blockNotification = true;
            try {
                model.deactivateGroup(item.groupId);
            } finally {
                model.blockNotification = false;
            }
        }
        if (text) {
            model.addAutoCompletionValues(item.id, { label: text, operator: "ilike", value: text });
        } else {
            model.deactivateGroup(item.groupId);
        }
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            this.apply();
        } else if (ev.key === "Escape" && this.state.text) {
            ev.stopPropagation();
            this.clear();
        }
    }

    clear() {
        this.state.text = "";
        this.apply();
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
        // a phone's header line: who, and through which channel
        title: { type: Object, optional: true },
    };

    setup() {
        this.state = useState({ menuOpen: false });
        // kept on an object of the panel's own: see the controller's titleCache
        this.viewCache = { key: null, props: null };
        const config = this.env.config;
        useSubEnv({
            // the form must not rename the page or step back in the breadcrumbs: the page is the list
            config: { ...config, setDisplayName: () => {}, historyBack: () => {} },
            omniSplitReload: () => this.props.reloadList(),
            // a phone keeps the form's buttons in the form's own control panel, which the panel has not
            omniSplitPanel: true,
        });
    }

    /** A phone keeps the form's buttons and status behind the header's menu. */
    toggleMenu() {
        this.state.menuOpen = !this.state.menuOpen;
    }

    /**
     * A tap on one of the form's buttons runs it and folds the menu; a tap
     * outside the menu folds it. Anything else inside keeps it open: the bot's
     * mode opens its list of modes from there, and a menu folded under it would
     * leave that list with nothing to hang from.
     */
    onPanelClick(ev) {
        if (!this.state.menuOpen || ev.target.closest(".o_omni_phone_menu")) {
            return;
        }
        const inMenu = ev.target.closest(".o_form_statusbar");
        if (inMenu && !ev.target.closest(".o_omni_sbb_row .btn")) {
            return;
        }
        this.state.menuOpen = false;
    }

    /** The magnifier of a phone's header line: the search over the conversation's messages. */
    toggleSearch() {
        toggleThreadSearch(this.env, this.props.resId);
    }

    /** On a phone the name in the header opens the customer and routing block. */
    toggleInfo(ev) {
        const info = ev.currentTarget.closest(".o_omni_split_panel_inner")?.querySelector("details.o_omni_info");
        if (info) {
            info.open = !info.open;
        }
    }

    /**
     * The same object while the same conversation is open. Fresh props make Odoo's form
     * reload its record, and the list reloads on every message: what the operator was
     * typing would be gone each time a customer wrote.
     */
    get viewProps() {
        const key = JSON.stringify([this.props.resModel, this.props.resId, this.props.context || {}]);
        const cache = this.viewCache;
        if (cache.key !== key) {
            cache.key = key;
            cache.props = {
                type: "form",
                resModel: this.props.resModel,
                resId: this.props.resId,
                context: this.props.context || {},
                display: { controlPanel: false },
                mode: "edit",
                __beforeLeave__: this.props.recorder,
            };
        }
        return cache.props;
    }
}

export class OmniSplitListController extends OmniConversationListController {
    static template = "ewin_omnichannel_core.SplitListView";
    static components = { ...OmniConversationListController.components, OmniSplitCards, OmniSplitPanel, OmniListSearch };

    setup() {
        super.setup();
        // A dialog that picks conversations (a lead's Link Conversation) wants Odoo's own list:
        // rows to tick and the search with its facets, not a conversation opening beside them.
        this.split = useState({ resId: null, open: !this.env.inDialog });
        this.splitRef = useRef("split");
        this.recorder = new CallbackRecorder();
        // Conversations opened since this page was: an answer takes a conversation out of the Inbox, and
        // the list would lose it, with the last one the whole list, while it is still open beside it.
        this.opened = new Set();
        // what the open conversation's card said, for when it leaves the list. A plain object of
        // the controller's own: a template calls getters on a context made from the controller,
        // and a value set on `this` there is gone by the next render.
        this.titleCache = { title: undefined };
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
        // Nothing opens by itself: an open conversation is a read one, and the newest
        // would never stay red. One that is open stays open when the filters no longer
        // find it (taken, answered, set to wait): only a click changes it.
        // Another filter or grouping is another list: the panel waits for a click.
        onWillUpdateProps(async (next) => {
            const key = (props) => JSON.stringify([props.domain, props.groupBy]);
            // a draft that could not be saved keeps its conversation open
            if (key(next) !== key(this.props)) {
                const saved = await this.saveDraft();
                this.opened.clear();
                if (saved) {
                    this.split.resId = null;
                } else {
                    this.opened.add(this.split.resId);
                }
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
    }

    /**
     * Who the open conversation is with, from its card. A conversation that has
     * left the list (taken, answered) keeps the title it had.
     */
    get splitTitle() {
        const record = this.model.root.records.find((r) => r.resId === this.split.resId);
        if (record) {
            const data = record.data;
            this.titleCache.title = {
                resId: record.resId,
                name: data.customer_name || "",
                icon: data.channel_icon || "",
            };
        }
        const title = this.titleCache.title;
        return title?.resId === this.split.resId ? title : undefined;
    }

    /** Save what the open conversation holds unsaved; false when it could not be saved. */
    async saveDraft() {
        const results = await Promise.all(this.recorder.callbacks.map((callback) => callback()));
        return !results.includes(false);
    }

    get className() {
        return `${super.className} o_omni_split_view`;
    }

    /**
     * Beside a conversation the list keeps its own line (the panel button and the search)
     * and gives Odoo's line above it (title, pager) to the conversation, as Odoo's Discuss
     * does. Opened from another page, the list keeps Odoo's line: its breadcrumbs lead back.
     */
    get ownBar() {
        return Boolean(this.split.open && (this.env.config.breadcrumbs?.length || 0) <= 1);
    }

    get display() {
        const display = super.display;
        return this.ownBar ? { ...display, controlPanel: false } : display;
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
        this.opened.add(record.resId);
    }

    async onBack() {
        if (await this.saveDraft()) {
            this.split.resId = null;
        }
    }

    onPageChangeScroll() {
        // the pager starts the new page at its top, whichever of cards or table is on screen
        const el = this.splitRef.el?.querySelector(".o_list_renderer");
        if (el) {
            el.scrollTop = 0;
        }
    }

    async reloadList() {
        // A button that opened another screen (Bot replies, Topics) has
        // replaced this list by the time it asks for a reload.
        if (status(this) === "destroyed") {
            return;
        }
        await this.omniReload();
    }

    /** What the search finds and, until the page is left or searched anew, what was opened here. */
    omniReload() {
        const { domain } = this.props;
        const stays = this.opened.size && domain.length;
        return this.model.root.load({
            domain: stays ? Domain.or([domain, [["id", "in", [...this.opened]]]]).toList(user.context) : domain,
        });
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

/**
 * The conversation form; inside the list's panel, its buttons (Take, Close...) refresh the cards.
 * A signal with ``refresh_form`` for the open conversation (a module wrote something the form
 * shows) reloads it, keeping what the operator is typing.
 */
export class OmniConversationFormController extends FormController {
    setup() {
        super.setup();
        const bus = useService("bus_service");
        let timer = null;
        const later = () => {
            clearTimeout(timer);
            timer = setTimeout(() => this.omniRefresh(), 400);
        };
        // the server says it to the operator, or to the whole floor when nobody has taken the conversation
        this._omniOnEvent = (payload) => {
            if (payload?.refresh_form && payload.conversation_id === this.model.root.resId) {
                later();
            }
        };
        bus.subscribe("omni.inbox", this._omniOnEvent);
        onWillUnmount(() => {
            clearTimeout(timer);
            bus.unsubscribe("omni.inbox", this._omniOnEvent);
        });
    }

    /**
     * Reload the open conversation without saving it: the reply being typed is the operator's
     * alone until they send it (another operator may have the same conversation open). What the
     * reply box holds goes back over what the server had, keystrokes made meanwhile included.
     */
    async omniRefresh() {
        const record = this.model.root;
        if (!record.resId) {
            return;
        }
        if (this._omniRefreshing) {
            this._omniAgain = true; // a signal during a reload: one more once it is done
            return;
        }
        this._omniRefreshing = true;
        try {
            do {
                this._omniAgain = false;
                const typing = Boolean(record.data.composer_body);
                await record.load();
                const box = this.rootRef.el?.querySelector("textarea.o_omni_composer_input");
                // keystrokes made during the load wait for it and land after it by themselves; what was
                // typed before it is put back from the box (an empty reply shows the signature: left alone)
                if (typing && box && box.value !== (record.data.composer_body || "")) {
                    await record.update({ composer_body: box.value });
                }
            } while (this._omniAgain);
        } finally {
            this._omniRefreshing = false;
        }
    }

    async afterExecuteActionButton(clickParams) {
        const result = await super.afterExecuteActionButton(...arguments);
        // the button may have opened another screen in place of this one
        if (status(this) !== "destroyed") {
            await this.env.omniSplitReload?.();
        }
        return result;
    }

    /** The star and the contact's name stand on the card, and a filter may ask for a tag: the list follows at once. */
    async onRecordSaved(record, changes) {
        const result = await super.onRecordSaved(...arguments);
        if ("priority" in changes || "partner_id" in changes || "tag_ids" in changes) {
            // not awaited: the save need not wait for the list
            this.env.omniSplitReload?.();
        }
        return result;
    }
}

/** Inside the list's panel a phone shows the form's buttons (Take, Close...) on the status bar. */
export class OmniConversationFormCompiler extends FormCompiler {
    /**
     * One line on top of the conversation: the message search and who it is with at the left end,
     * the buttons (folding into a menu when the line runs out), then on the right the fields
     * modules add (the bot's mode) and the status last.
     * The two widgets are written in the header but are not buttons, so they are taken out
     * before Odoo sorts the header into buttons and fields, and placed at the ends.
     */
    compileHeader(el, params) {
        if (params.asDropdownItems) {
            return super.compileHeader(el, params);
        }
        const header = el.cloneNode(true);
        const take = (name) => {
            const node = header.querySelector(`:scope > widget[name='${name}']`);
            node?.remove();
            return node;
        };
        const head = take("omni_chat_head");
        const search = take("omni_thread_search");
        const steps = take("omni_status_steps");
        // the status closes the line, after whatever fields modules add to the header
        const status = header.querySelector(":scope > field[widget='statusbar']");
        if (status) {
            header.append(status);
        }
        const compiled = super.compileHeader(header, params);
        compiled.classList.add("o_omni_statusbar");
        const buttons = [...compiled.children].find((child) => child.tagName === "StatusBarButtons");
        if (buttons) {
            const own = compiled.ownerDocument.createElement("OmniStatusBarButtons");
            for (const attr of buttons.attributes) {
                own.setAttribute(attr.name, attr.value);
            }
            own.setAttribute("t-if", "!__comp__.env.isSmall or __comp__.env.inDialog or __comp__.env.omniSplitPanel");
            own.setAttribute("record", "__comp__.props.record"); // the stars and the tags after the buttons
            own.append(...buttons.childNodes);
            buttons.replaceWith(own);
        }
        if (head) {
            compiled.prepend(this.compileNode(head, params));
        }
        if (search) {
            compiled.prepend(this.compileNode(search, params));
        }
        // a phone's menu ends with the status as steps; the line hides it
        if (steps) {
            compiled.append(this.compileNode(steps, params));
        }
        return compiled;
    }
}

registry.category("views").add("omni_conversation_form", {
    ...formView,
    Controller: OmniConversationFormController,
    Renderer: OmniConversationFormRenderer,
    Compiler: OmniConversationFormCompiler,
});
