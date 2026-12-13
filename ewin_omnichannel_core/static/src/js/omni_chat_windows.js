import { DiscussChannel } from "@mail/discuss/core/common/discuss_channel_model";
import { Thread } from "@mail/core/common/thread_model";
import { patch } from "@web/core/utils/patch";

/**
 * A conversation's mirror channel lives in EWIN Inbox. Odoo would also show it
 * as a chat window or a bubble in the corner, over the reply panel, and an
 * operator answering there would skip everything Inbox adds (templates,
 * notes, scheduling). So such a channel never becomes a chat window: opening
 * it (from the messaging menu, for one) opens the conversation in Inbox, and a
 * window kept from an earlier visit is closed as soon as the channel loads.
 * Every other channel opens as Odoo always did.
 */
patch(DiscussChannel.prototype, {
    setup() {
        super.setup(...arguments);
        // A window saved open or folded on the server comes back with the
        // channel; the server learns it is closed, so it stays closed.
        this.onChange(
            () => [this.chatWindow, this.omniConversationId],
            function onChangeOmniChatWindow(chatWindow, omniConversationId) {
                if (chatWindow && omniConversationId) {
                    Promise.resolve().then(() => this.chatWindow?.close());
                }
            }
        );
    },

    get isOmniMirror() {
        return Boolean(this.omniConversationId);
    },

    openOmniConversation() {
        this.chatWindow?.close();
        this.store.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: "omnichannel.conversation",
            res_id: this.omniConversationId,
            views: [[false, "form"]],
            target: "current",
        });
    },

    // Odoo opens a channel from the messaging menu in Discuss, before any
    // chat window is asked for, so the mirror is caught here as well. Inside
    // the Discuss app itself the channel opens there, as in Odoo 18: no chat
    // window covers anything, and the operator chose Discuss.
    openChannel() {
        if (!this.isOmniMirror || this.store.discuss?.isActive) {
            return super.openChannel(...arguments);
        }
        this.openOmniConversation();
        return true;
    },

    get inChathubOnNewMessage() {
        return !this.isOmniMirror && super.inChathubOnNewMessage;
    },
});

patch(Thread.prototype, {
    async openChatWindow() {
        if (!this.channel?.isOmniMirror) {
            return super.openChatWindow(...arguments);
        }
        this.channel.openOmniConversation();
    },
});
