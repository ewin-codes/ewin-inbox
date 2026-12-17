import { Component, markup, proxy, signal, t, useEffect, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { _t } from "@web/core/l10n/translation";
import { replyEnd, signatureBlock } from "./omni_signature";

/**
 * Reply box that sends on the configured keyboard shortcut (Enter or
 * Ctrl+Enter, from EWIN Inbox settings). The Send button still works for
 * mouse users. The textarea value is set imperatively so keystrokes never
 * trigger a re-render (no cursor jumps); external changes — cleared after
 * send, filled by a quick reply — are synced back through an effect.
 *
 * A channel that signs its replies (email) has the box open with the
 * signature below an empty first line, as a mail client does. Until the
 * operator types, the signature is on screen only — the record stays clean,
 * so opening a conversation is not an unsaved change — and a click or a Tab
 * into the box puts the caret on that first line instead of wherever the
 * pointer landed.
 *
 * A channel that sends something under the reply by itself (the email quote
 * of the conversation so far) has it folded behind a "•••" at the bottom of
 * the same box, as mail clients fold a quote. Unfolded, it is part of the
 * text — greyed, and editable: what the operator leaves there is what goes
 * out, deleting all of it included. Left untouched it is not stored at all
 * and the channel builds it at send time, so it still takes in whatever the
 * customer writes meanwhile.
 */
export class OmniComposerField extends Component {
    static template = "ewin_omnichannel_core.OmniComposerField";

    props = useProps({
        ...standardFieldProps,
        placeholder: t.string().optional(),
    });
    textareaRef = signal.ref();
    quoteRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.state = proxy({ quoteOpen: false });
        // The last value this widget wrote from a keystroke. The record
        // echoing it back is not an external change: re-showing the signature
        // then would put back what the operator just deleted.
        this.typed = null;
        // Same for the quote: once the operator edits it, the editor is the
        // source and must not be overwritten under their caret.
        this.quoteTyped = false;
        // a smile picked beside the paperclip goes where the caret is
        useBus(this.env.bus, "OMNI:INSERT_TEXT", (ev) => {
            const { resId, text } = ev.detail || {};
            const el = this.textareaRef();
            if (resId !== this.props.record.resId || !el || !text) {
                return;
            }
            el.focus();
            el.setRangeText(text, el.selectionStart, el.selectionEnd, "end");
            this.onInput({ target: el });
        });
        // Both effects re-run on what they read: the element once it is on
        // the page, and the record and the fold whenever they move.
        useEffect(() => this.syncReply());
        useEffect(() => this.syncQuote());
    }

    /** Show what the record holds, unless it is the echo of a keystroke. */
    syncReply() {
        const el = this.textareaRef();
        const value = this.value;
        const signature = this.signature;
        if (!el || (this.typed !== null && value === this.typed)) {
            return;
        }
        // Anything else is an external change, and it ends the echo
        // window: the box now shows what the record says, not what
        // was typed. Kept, the stale keystroke would swallow the next
        // external value that happens to repeat it — a reply typed,
        // scheduled and then opened for editing comes back as exactly
        // those words, and the box would stay empty.
        this.typed = null;
        const shown = value || signature;
        if (el.value !== shown) {
            el.value = shown;
            // After a send or a quick reply the next words go right
            // above the signature, not after it.
            const end = replyEnd(shown, signature);
            el.setSelectionRange(end, end);
            if (!value) {
                // A fresh reply starts with its quote folded again.
                this.state.quoteOpen = false;
            }
        }
        this.fitHeight();
    }

    /** Fill the unfolded quote, unless the operator is the one editing it. */
    syncQuote() {
        const el = this.quoteRef();
        const open = this.state.quoteOpen;
        const edited = this.quoteEdited;
        const quote = this.quoteHtml;
        if (!edited) {
            this.quoteTyped = false;
        }
        if (!open || !el || this.quoteTyped) {
            return;
        }
        el.innerHTML = quote;
    }

    get data() {
        return this.props.record.data;
    }

    get value() {
        return this.data[this.props.name] || "";
    }

    get signature() {
        return signatureBlock(this.data);
    }

    get shortcut() {
        return this.data.send_shortcut || "ctrl_enter";
    }

    /** Why the customer cannot be answered: shown in place of the box. A note is written as usual. */
    get blocked() {
        return (!this.data.composer_is_internal && this.data.reply_blocked) || "";
    }

    /**
     * Whether the channel sends anything under this reply by itself.
     *
     * An Html field reaches the record as a Markup object, and an object is
     * truthy even when it holds nothing — so the quote is measured, not
     * tested, or every chat channel would show an empty "•••".
     */
    get hasQuote() {
        return !this.data.composer_is_internal
            && (this.quoteEdited || String(this.data.composer_quote || "").length > 0);
    }

    get quoteEdited() {
        return Boolean(this.data.composer_quote_edited);
    }

    /** The operator's copy once they have changed it, the channel's before. */
    get quoteHtml() {
        const html = this.quoteEdited
            ? this.data.composer_quote_body
            : this.data.composer_quote;
        // Built on the server from sanitized message bodies, every added word
        // escaped there; an edited copy is sanitized again when it is saved.
        return markup(html || "");
    }

    /**
     * Grow with the text: a signature below the reply is only useful if it
     * is on screen. The box around it caps the height and scrolls past that.
     */
    fitHeight() {
        const el = this.textareaRef();
        if (!el) {
            return;
        }
        el.style.height = "auto";
        el.style.height = `${el.scrollHeight}px`;
    }

    /**
     * Nothing written yet: the box holds the signature alone, and the caret
     * belongs on the empty line above it.
     */
    placeCaret() {
        const el = this.textareaRef();
        const signature = this.signature;
        if (!el || !signature || el.value.slice(0, replyEnd(el.value, signature)).trim()) {
            return;
        }
        el.setSelectionRange(0, 0);
    }

    /** A click on the box's padding is a click into the reply. */
    onBoxClick(ev) {
        if (ev.target === ev.currentTarget) {
            this.textareaRef()?.focus();
        }
    }

    toggleQuote() {
        this.state.quoteOpen = !this.state.quoteOpen;
    }

    onInput(ev) {
        this.typed = ev.target.value;
        this.fitHeight();
        this.props.record.update({ [this.props.name]: ev.target.value });
    }

    onQuoteInput(ev) {
        this.quoteTyped = true;
        this.props.record.update({
            composer_quote_edited: true,
            composer_quote_body: ev.target.innerHTML,
        });
    }

    onKeydown(ev) {
        if (ev.key !== "Enter" || ev.isComposing) {
            return;
        }
        const withCtrl = ev.ctrlKey || ev.metaKey;
        const shouldSend =
            this.shortcut === "ctrl_enter" ? withCtrl : !ev.shiftKey && !withCtrl;
        if (!shouldSend) {
            return;
        }
        ev.preventDefault();
        this.send();
    }

    async send() {
        await omniSend(this.props.record, this.orm, this.env);
    }

    /** A note is for colleagues: the empty box says so. */
    get placeholder() {
        return this.data.composer_is_internal
            ? _t("Only your colleagues see this note...")
            : this.props.placeholder;
    }
}

/**
 * Send what the composer holds, the way its button says: Send, Schedule or
 * Reschedule, a note saved. The shortcut and the button share this, so the
 * key never does something the button on screen does not say. A hidden second
 * meaning for the same key is how a deferred reply goes out hours early.
 */
/** Send what the card holds, now or at the picked moment. */
export async function omniSend(record, orm, env) {
    const resId = record.resId;
    if (!resId) {
        return;
    }
    const deferred =
        !record.data.composer_is_internal &&
        (record.data.composer_editing_message_id || record.data.composer_scheduled_at);
    const method = deferred ? "action_schedule_reply" : "action_send_reply";
    await record.save();
    await orm.call("omnichannel.conversation", method, [[resId]]);
    await record.load();
    // The thread below shows what was sent: a note, or a reply in a
    // conversation nobody has taken, reaches no one over the bus.
    env.bus.trigger("OMNI:SENT", { resId });
    await env.omniSplitReload?.();
}

export const omniComposerField = {
    component: OmniComposerField,
    supportedTypes: ["text"],
    extractProps: ({ placeholder }) => ({ placeholder }),
};

registry.category("fields").add("omni_composer", omniComposerField);
