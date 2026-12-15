/** @odoo-module **/

import { markup } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { View } from "@web/views/view";

/**
 * The offer to connect the first channel is the empty-list text of an action, and the web client keeps an action
 * once loaded: the offer would stay until the page is reloaded. So a view about to show it asks for the text again;
 * once a channel is connected (here, in another tab or by someone else) the answer carries no offer.
 */
patch(View.prototype, {
    async loadView(props) {
        const { actionId } = this.env.config;
        if (actionId && String(props.noContentHelp || "").includes("o_omni_setup_offer")) {
            const { help } = await rpc("/web/action/load", { action_id: actionId, context: props.context || {} });
            props = { ...props, noContentHelp: help ? markup(help) : undefined };
        }
        return super.loadView(props);
    },
});
