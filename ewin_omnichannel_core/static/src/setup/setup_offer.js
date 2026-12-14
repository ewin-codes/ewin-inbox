/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { View } from "@web/views/view";

/**
 * The setup window opened from the card on an empty list: once it is closed the page reloads, so the card (read
 * once with the action) gives way to the conversations. A window left for another page closes with noReload.
 */
patch(View.prototype, {
    setup() {
        super.setup(...arguments);
        const action = useService("action");
        const handleActionLinks = this.handleActionLinks;
        this.handleActionLinks = (ev) => {
            const link = ev.target.closest("a[data-omni-setup]");
            if (!link) {
                return handleActionLinks(ev);
            }
            ev.preventDefault();
            ev.stopPropagation();
            return action.doAction(link.getAttribute("name"), {
                onClose: (info) => {
                    if (!info || !info.noReload) {
                        action.doAction({ type: "ir.actions.client", tag: "reload" });
                    }
                },
            });
        };
    },
});
