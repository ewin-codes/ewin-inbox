/** @odoo-module **/

import { useRef } from "@odoo/owl";
import { Message } from "@mail/core/common/message";
import { Thread } from "@mail/core/common/thread";
import { useEmojiPicker } from "@web/core/emoji_picker/emoji_picker";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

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
            // the smile beside the bubble: the operator's reaction, which the
            // channel passes on to the customer where it can show one
            this.omniReactRef = useRef("omniReact");
            useEmojiPicker(this.omniReactRef, {
                onSelect: (emoji) => this.omniReact(emoji),
            });
        }
    },

    omniReact(emoji) {
        const mine = this.message.reactions.find(
            ({ content, personas }) =>
                content === emoji && this.props.thread?.effectiveSelf.in(personas)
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
                message.message_type !== "notification" &&
                (message.hasTextContent || message.subtype_description || message.edited ||
                    message.parentMessage) &&
                !(message.linkPreviewSquash && !message.parentMessage)
        );
    },

    omniReactedByMe(reaction) {
        const self = this.props.thread?.effectiveSelf;
        return Boolean(self && self.in(reaction.personas));
    },

    omniReactionTitle(reaction) {
        return reaction.personas.map((persona) => persona.name).join(", ");
    },

    /** A tap on a reaction: the operator's own goes, someone else's is joined. */
    omniToggleReaction(reaction) {
        if (this.omniReactedByMe(reaction)) {
            reaction.remove();
        } else {
            this.message.react(reaction.content);
        }
    },

    /** The ticks under a reply that went out: sent, read, failed. */
    get omniDelivery() {
        return this.env.omniThread ? this.message.omniState || false : false;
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
 * Odoo 19 opens a channel's thread with a "Welcome to #channel" heading. In a
 * conversation's chat the header above already names the customer, so the
 * thread starts with the messages, as a messenger does.
 */
patch(Thread.prototype, {
    get showStartMessage() {
        return !this.env.omniThread && super.showStartMessage;
    },
});
