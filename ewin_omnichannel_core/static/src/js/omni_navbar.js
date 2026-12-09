/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { NavBar } from "@web/webclient/navbar/navbar";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { useEffect, useState } from "@odoo/owl";

const APP_XMLID = "ewin_omnichannel_core.menu_omnichannel_root";

// Which menu wears which counts. Red: conversations with something the reader
// has not read yet. Once all is read, white: conversations nobody has answered.
const BADGES = {
    "ewin_omnichannel_core.menu_omni_inbox": {
        key: "inbox",
        unread: _t("Conversations nobody has taken, with messages you have not read"),
        unanswered: _t("Conversations nobody has taken, still waiting for an answer"),
    },
    "ewin_omnichannel_core.menu_omni_my": {
        key: "mine",
        unread: _t("Your conversations with messages you have not read"),
        unanswered: _t("Your conversations still waiting for an answer"),
    },
};

patch(NavBar.prototype, {
    setup() {
        super.setup();
        this.omniMenuCounters = useService("omni_menu_counters");
        this.omniCounters = useState(this.omniMenuCounters.counters);
        useEffect(
            () => {
                this.omniMenuCounters.setActive(this.currentApp?.xmlid === APP_XMLID);
            },
            () => [this.currentApp?.xmlid]
        );
        // A badge widens its section, and the navbar decides what falls into
        // the "More" dropdown by measuring those widths — once per menu or
        // systray change, which a count arriving over the bus is not.
        useEffect(
            () => {
                this.adapt();
            },
            () => [
                this.omniCounters.inbox.unread,
                this.omniCounters.inbox.unanswered,
                this.omniCounters.mine.unread,
                this.omniCounters.mine.unanswered,
            ]
        );
    },

    /**
     * The badge a navbar section wears, or null for the sections that wear
     * none — which is every section of every other app, and ours while the
     * count is zero.
     */
    omniMenuBadge(section) {
        const badge = BADGES[section.xmlid];
        if (!badge) {
            return null;
        }
        const { unread, unanswered } = this.omniCounters[badge.key];
        if (unread) {
            return { className: "text-bg-danger", title: badge.unread, count: unread };
        }
        if (unanswered) {
            return { className: "text-bg-secondary", title: badge.unanswered, count: unanswered };
        }
        return null;
    },
});
