import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { useMessageSearch } from "@mail/core/common/message_search_hook";
import { SearchMessageInput } from "@mail/core/common/search_message_input";
import { SearchMessageResult } from "@mail/core/common/search_message_result";

/** Ask the open conversation's thread to show or hide its search. */
export function toggleThreadSearch(env, resId) {
    env.bus.trigger("OMNI:SEARCH", { resId });
}

/** The magnifier in the conversation's header line. */
export class OmniThreadSearchButton extends Component {
    static template = "ewin_omnichannel_core.OmniThreadSearchButton";

    props = useProps(standardWidgetProps);

    onClick() {
        toggleThreadSearch(this.env, this.props.record.resId);
    }
}

registry.category("view_widgets").add("omni_thread_search", { component: OmniThreadSearchButton });

/**
 * Odoo Discuss's search, over the conversation's thread: the found messages in a list with
 * the words marked; a click on one scrolls the thread to it.
 */
export class OmniThreadSearch extends Component {
    static template = "ewin_omnichannel_core.OmniThreadSearch";
    static components = { SearchMessageInput, SearchMessageResult };

    props = useProps({ thread: t.object(), onClose: t.function() });

    setup() {
        this.messageSearch = useMessageSearch(this.props.thread);
        // after a jump the thread is on screen again; typing brings the list back
        this.state = proxy({ jumped: false });
    }

    get showResults() {
        return this.messageSearch.isActive && !this.state.jumped;
    }

    onInputKeydown(ev) {
        if (ev.key !== "Escape") {
            this.state.jumped = false;
        }
    }

    /** The whole card leads to its message, not only Odoo's Jump on hover. */
    onResultsClick(ev) {
        const card = ev.target.closest(".o-mail-MessageCardList > .card");
        if (card && !ev.target.closest(".o-mail-MessageCard-jump, a, button")) {
            card.querySelector(".o-mail-MessageCard-jump")?.click();
        }
    }

    onJump() {
        this.state.jumped = true;
    }
}
