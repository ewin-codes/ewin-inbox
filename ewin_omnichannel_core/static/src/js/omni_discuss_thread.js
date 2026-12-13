import { Component, onWillDestroy, onWillStart, signal, useOnChange, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { useSubEnv } from "@web/owl2/utils";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Thread } from "@mail/core/common/thread";
import { useMessageScrolling } from "@mail/utils/common/hooks";
import { OmniThreadSearch } from "./omni_thread_search";

/**
 * Odoo's Thread with the per-message actions off. Replying, reacting and
 * editing belong to the composer below and to the channel the reply goes out
 * on; a reaction left on the mirror would reach nobody.
 */
export class OmniThread extends Thread {
    static template = "ewin_omnichannel_core.Thread";
}

/**
 * Read-only chat view of a conversation's mirror discuss.channel, rendered with
 * Odoo's native Thread component: realtime updates over the bus, auto-scroll to
 * the latest message, native attachment previews and avatars.
 */
export class OmniDiscussThreadField extends Component {
    static template = "ewin_omnichannel_core.OmniDiscussThreadField";
    static components = { Thread: OmniThread, OmniThreadSearch };

    props = useProps(standardFieldProps);
    thread = signal(undefined);
    /** Bumped to send the Thread to the newest message. */
    jumpPresent = signal(0);
    /** The search over the messages, opened by the magnifier of the header line. */
    searchOpen = signal(false);

    setup() {
        // the messages below are drawn as chat bubbles (omni_message_patch.js); a found
        // message is scrolled to and marked through messageHighlight, as in Discuss
        this.messageHighlight = useMessageScrolling({ thread: () => this.thread() });
        useSubEnv({
            omniThread: true,
            messageHighlight: this.messageHighlight,
            // what the channel passes on to the customer: the chat offers no more
            omniFeatures: () => this.props.record.data.omni_chat_features || {},
            // the arrow on a message: the reply card below answers that message
            omniReply: (message) =>
                this.env.bus.trigger("OMNI:REPLY_TO", {
                    resId: this.props.record.resId,
                    messageId: message.id,
                }),
        });
        this.store = useService("mail.store");
        this.orm = useService("orm");
        this.busService = useService("bus_service");
        onWillStart(() => this._loadThread(this.channelId));
        useOnChange(
            () => [this.channelId],
            (channelId) => this._loadThread(channelId),
            { initialRun: false }
        );
        // What this operator just sent or noted, from the reply card below.
        useBus(this.env.bus, "OMNI:SENT", (ev) => {
            if (ev.detail?.resId === this.props.record.resId) {
                this._refreshMessages();
            }
        });
        // The magnifier in the header line (or a phone's) opens and closes the search.
        useBus(this.env.bus, "OMNI:SEARCH", (ev) => {
            if (ev.detail?.resId === this.props.record.resId) {
                this.searchOpen.set(!this.searchOpen());
            }
        });
        // Coming back to the browser tab reads what arrived while it was away.
        const onVisibility = () => this._markSeen();
        document.addEventListener("visibilitychange", onVisibility);
        const unsubscribe = [
            // Realtime: the server pushes "omni.inbox" to the operator's own
            // bus channel on every new message in their conversations. Refetch
            // when the event is for the conversation currently shown, so
            // replies and inbound messages appear without a manual reload (a
            // freshly-assigned mirror channel is not yet live on the client's
            // bus until the next reload).
            this.busService.subscribe("omni.inbox", (payload) => {
                if (payload?.conversation_id !== this.props.record.resId) {
                    return;
                }
                // A scheduled reply is deliberately NOT in the thread yet, so
                // a refetch would find nothing and only jerk every open copy
                // of this conversation down to the newest message.
                if (payload.event === "message_scheduled") {
                    return;
                }
                this._refreshMessages();
            }),
            // A conversation nobody has taken has no operator to receive the
            // signal above, and whoever reads it from the queue is usually not
            // a member of its channel; the menu badges' signal reaches the
            // whole floor on every message of such a conversation.
            this.busService.subscribe("omni.menu.counters", () => {
                if (!this.props.record.data.operator_id) {
                    this._refreshMessages();
                }
            }),
        ];
        onWillDestroy(() => {
            unsubscribe.forEach((off) => off());
            document.removeEventListener("visibilitychange", onVisibility);
        });
    }

    get channelId() {
        const value = this.props.record.data[this.props.name];
        if (!value) {
            return false;
        }
        if (Array.isArray(value)) {
            return value[0] || false;
        }
        return value.id || false;
    }

    _jumpToPresent() {
        this.jumpPresent.set(this.jumpPresent() + 1);
    }

    /**
     * What is on screen is read, for this operator alone. A hidden tab reads
     * nothing: a message arriving there stays red until the operator is back.
     *
     * One reading at a time: a single message arrives by several signals at
     * once (the operator's, the floor's, the reply card's), and readings sent
     * side by side collide on the server. Those asked for meanwhile make one more.
     */
    async _markSeen() {
        if (this._seenRunning) {
            this._seenAgain = true;
            return;
        }
        this._seenRunning = true;
        try {
            do {
                this._seenAgain = false;
                await this._markSeenOnce();
            } while (this._seenAgain);
        } finally {
            this._seenRunning = false;
        }
    }

    async _markSeenOnce() {
        const resId = this.props.record.resId;
        if (!resId || document.visibilityState !== "visible") {
            return;
        }
        try {
            const moved = await this.orm.call("omnichannel.conversation", "action_seen", [[resId]]);
            if (moved) {
                await this.env.omniSplitReload?.();
            }
        } catch {
            // the counts catch up on the next reading
        }
    }

    async _refreshMessages() {
        const thread = this.thread();
        if (!thread) {
            return;
        }
        try {
            await this._fetchNewer(thread);
            this._jumpToPresent();
        } catch {
            // transient/access errors: keep the current view as-is
            return;
        }
        this._markSeen();
    }

    /**
     * Odoo 20 fetches nothing more for a channel already loaded: what comes
     * next is left to the bus, which reaches the channel's members only. The
     * reader of a conversation nobody has taken is usually not one, so the
     * newer messages are asked for here.
     */
    async _fetchNewer(thread) {
        if (!thread.isLoaded) {
            await thread.fetchNewMessages();
            return;
        }
        const after = thread.newestPersistentMessage?.id;
        const fetched = await thread.fetchMessages({ fetchParams: { after } });
        const known = new Set(thread.messages.map((message) => message.id));
        const fresh = fetched.filter((message) => !known.has(message.id));
        if (fresh.length) {
            thread.messages.push(...fresh.sort((a, b) => a.id - b.id));
        }
    }

    closeSearch() {
        this.searchOpen.set(false);
    }

    async _loadThread(channelId) {
        if (!channelId) {
            this.thread.set(undefined);
            return;
        }
        if (this.thread()?.id === channelId) {
            return;
        }
        const thread = this.store["mail.thread"].insert({
            model: "discuss.channel",
            id: channelId,
        });
        this.thread.set(thread);
        try {
            await thread.fetchNewMessages();
        } catch {
            // transient/access errors: the (possibly empty) thread still renders
        }
        // Open on the latest message (order "asc" -> newest at the bottom).
        this._jumpToPresent();
        // Opening the conversation counts as reading it.
        this._markSeen();
    }
}

export const omniDiscussThreadField = {
    component: OmniDiscussThreadField,
    supportedTypes: ["many2one"],
};

registry.category("fields").add("omni_discuss_thread", omniDiscussThreadField);
