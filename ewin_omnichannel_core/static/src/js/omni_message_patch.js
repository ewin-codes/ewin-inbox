import { Component, proxy, signal, t, useProps } from "@odoo/owl";
import { usePopover } from "@web/core/popover/popover_hook";
import { Message } from "@mail/core/common/message";
import { Thread } from "@mail/core/common/thread";
import { useEmojiPicker } from "@web/core/emoji_picker/emoji_picker";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

/**
 * The reactions a channel with a short list of its own accepts (Telegram), as
 * a strip of emoji over the bubble: the full picker would offer hundreds the
 * customer would never get.
 */
export class OmniReactionStrip extends Component {
    static template = "ewin_omnichannel_core.OmniReactionStrip";

    props = useProps({
        emojis: t.array(t.string()),
        onSelect: t.function(),
        close: t.function(),
    });

    pick(emoji) {
        this.props.onSelect(emoji);
        this.props.close();
    }
}

/**
 * Inside a conversation's chat in the Inbox (the omni_discuss_thread widget
 * sets ``env.omniThread``) a message is drawn as a chat bubble: the customer on
 * the left, the bot and the company on the right, whoever is reading. The side
 * comes from the server (``omniSide``, see mail.message), not from who is
 * logged in. Everywhere else (Discuss, chat windows, chatter) nothing changes.
 */
patch(Message.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.env.omniThread) {
            this.omniRetryState = proxy({ busy: false });
            // the smile beside the bubble: the operator's reaction, which the
            // channel passes on to the customer
            this.omniReactRef = signal.ref();
            if (this.omniFeatures.react_emojis) {
                this.omniStrip = usePopover(OmniReactionStrip, { position: "top" });
            } else {
                useEmojiPicker(this.omniReactRef, {
                    onSelect: (emoji) => this.omniReact(emoji),
                });
            }
        }
    },

    get omniFeatures() {
        return this.env.omniFeatures?.() || {};
    },

    /** The smile opens the channel's own short list where it has one. */
    omniOpenReactions() {
        if (!this.omniStrip) {
            return; // the emoji picker listens on the button itself
        }
        if (this.omniStrip.isOpen) {
            this.omniStrip.close();
            return;
        }
        this.omniStrip.open(this.omniReactRef(), {
            emojis: this.omniFeatures.react_emojis,
            onSelect: (emoji) => this.omniReact(emoji),
        });
    },

    omniReact(emoji) {
        if (!this.omniFeatures.react) {
            return;
        }
        const self = this.message.effectiveSelf;
        const mine = this.message.reactions.find(
            ({ content, personas }) => content === emoji && self?.in(personas)
        );
        if (!mine) {
            this.message.react(emoji);
        }
    },

    /** Whether the bubble is drawn, and so holds the reactions on its last line. */
    get omniReactsInBubble() {
        const message = this.message;
        return Boolean(
            this.env.omniThread &&
                !message.is_transient &&
                !["notification", "tracking"].includes(message.message_type) &&
                (message.hasTextContent || message.subtype_id?.description || message.edited ||
                    message.parent_id) &&
                !(message.linkPreviewSquash && !message.parent_id)
        );
    },

    omniReactedByMe(reaction) {
        const self = this.message.effectiveSelf;
        return Boolean(self && self.in(reaction.personas));
    },

    omniReactionTitle(reaction) {
        return reaction.personas.map((persona) => persona.name).join(", ");
    },

    /** A tap on a reaction: the operator's own goes, someone else's is joined. */
    omniToggleReaction(reaction) {
        if (this.omniReactedByMe(reaction)) {
            reaction.remove();
            return;
        }
        // joining the customer's reaction is a reaction of one's own
        const allowed = this.omniFeatures.react_emojis;
        if (allowed && !allowed.includes(reaction.content.replace(/\ufe0f/g, ""))) {
            return;
        }
        this.omniReact(reaction.content);
    },

    /** The ticks under a reply that went out: sent, read, failed. */
    get omniDelivery() {
        return this.env.omniThread ? this.message.omniState || false : false;
    },

    /** Retry under a failed reply: the bubble takes the outcome from the answer. */
    async omniRetry() {
        if (this.omniRetryState.busy) {
            return;
        }
        this.omniRetryState.busy = true;
        try {
            const delivery = await this.env.services.orm.call(
                "omnichannel.message", "action_retry_chat_message", [this.message.id]);
            Object.assign(this.message, delivery);
        } finally {
            this.omniRetryState.busy = false;
        }
    },

    get omniDeliveryTitle() {
        return {
            read: _t("Read"),
            failed: _t("Not delivered"),
            queued: _t("Sending"),
            scheduled: _t("Sending"),
        }[this.omniDelivery] || _t("Sent");
    },

    get omniSide() {
        return this.env.omniThread ? this.message.omniSide || "staff" : null;
    },

    get isAlignedRight() {
        if (this.env.omniThread) {
            return this.omniSide !== "customer";
        }
        return super.isAlignedRight;
    },

    get attClass() {
        const classes = super.attClass;
        if (this.env.omniThread) {
            classes["o_omni_msg"] = true;
            classes[`o_omni_side_${this.omniSide}`] = true;
        }
        return classes;
    },
});

/**
 * Odoo opens a channel's thread with a "Welcome to #channel" heading. In a
 * conversation's chat the header above already names the customer, so the
 * thread starts with the messages, as a messenger does.
 */
patch(Thread.prototype, {
    get showStartMessage() {
        return !this.env.omniThread && super.showStartMessage;
    },
});
