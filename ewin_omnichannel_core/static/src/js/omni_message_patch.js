/** @odoo-module **/

import { Message } from "@mail/core/common/message";
import { Thread } from "@mail/core/common/thread";
import { patch } from "@web/core/utils/patch";

/**
 * Inside a conversation's chat in the Inbox (the omni_discuss_thread widget
 * sets ``env.omniThread``) a message is drawn as a chat bubble: the customer on
 * the left, the bot and the company on the right, whoever is reading. The side
 * comes from the server (``omniSide``, see mail.message), not from who is
 * logged in. Everywhere else (Discuss, chat windows, chatter) nothing changes.
 */
patch(Message.prototype, {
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
