import { Component, onWillDestroy, onWillStart, proxy, signal, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const { DateTime } = luxon;

/**
 * The test chat: the manager writes as a new customer of the Test chat channel and reads the conversation as
 * Inbox sees it. Options above the chat come from the server (bridges add theirs: a bot agent and version).
 */
export class OmniTestChat extends Component {
    static template = "ewin_omnichannel_core.OmniTestChat";

    props = useProps(standardActionServiceProps);
    feedRef = signal.ref();
    /** What the tester is typing. */
    text = signal("");

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        const bus = useService("bus_service");
        const given = (this.props.action.params && this.props.action.params.options) || {};
        this.state = proxy({ options: [], values: { ...given }, conversationId: null, messages: [],
                             sending: false });
        onWillStart(async () => {
            this.state.options = await this.orm.call("omnichannel.test", "omni_test_options", []);
            for (const option of this.state.options) {
                if (this.state.values[option.name] === undefined) {
                    this.state.values[option.name] = option.default ?? (option.choices[0] || [false])[0];
                }
            }
        });
        // the tester is the operator of the conversation: Inbox signals it on the tester's own bus channel
        onWillDestroy(
            bus.subscribe("omni.inbox", (payload) => {
                if (payload && payload.conversation_id === this.state.conversationId) {
                    this.load();
                }
            })
        );
    }

    isSelected(option, choice) {
        // templates see the component, not the globals: the comparison lives here
        return String(choice[0]) === String(this.state.values[option.name] ?? "");
    }

    onOption(option, ev) {
        const raw = ev.target.value;
        const choice = option.choices.find((c) => String(c[0]) === raw);
        this.state.values[option.name] = choice ? choice[0] : raw;
        this.state.conversationId = null;  // a new choice starts a new conversation
        this.state.messages = [];
    }

    async start() {
        this.state.conversationId = await this.orm.call("omnichannel.test", "omni_test_start", [this.state.values]);
        this.state.messages = [];
    }

    async load() {
        if (!this.state.conversationId) {
            return;
        }
        this.state.messages = await this.orm.call("omnichannel.test", "omni_test_messages",
                                                  [this.state.conversationId]);
        const feed = this.feedRef();
        if (feed) {
            setTimeout(() => (feed.scrollTop = feed.scrollHeight), 0);
        }
    }

    async send() {
        const text = this.text().trim();
        if (!text || this.state.sending) {
            return;
        }
        this.state.sending = true;
        try {
            if (!this.state.conversationId) {
                await this.start();
            }
            await this.orm.call("omnichannel.test", "omni_test_send", [this.state.conversationId, text]);
            this.text.set("");
            await this.load();
        } catch (error) {
            this.notification.add(_t("The message was not sent."), { type: "danger" });
            throw error;
        } finally {
            this.state.sending = false;
        }
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.send();
        }
    }

    async newConversation() {
        this.state.conversationId = null;
        this.state.messages = [];
    }

    openInInbox() {
        if (this.state.conversationId) {
            this.action.doAction({ type: "ir.actions.act_window", res_model: "omnichannel.conversation",
                                   res_id: this.state.conversationId, views: [[false, "form"]] });
        }
    }

    /** The customer writes on the left, the bot and the company answer on the right, as in the Inbox. */
    side(message) {
        return message.author === "customer" ? "left" : "right";
    }

    /** The author's name over a bubble on the right, only where the author changes. */
    showAuthor(index) {
        const message = this.state.messages[index];
        const before = this.state.messages[index - 1];
        return this.side(message) === "right" && (!before || before.author !== message.author);
    }

    clock(message) {
        return message.at ? DateTime.fromSQL(message.at, { zone: "utc" }).toLocal().toFormat("HH:mm") : "";
    }

    authorLabel(author) {
        return { customer: _t("You (customer)"), bot: _t("Bot"), operator: _t("Operator"),
                 system: _t("System") }[author] || author;
    }
}

registry.category("actions").add("ewin_omnichannel_core.test_chat", OmniTestChat);
