import { onMounted, onPatched, usePlugin } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";
import { OmniMenuCountersPlugin } from "./omni_menu_counters";

const APP_XMLID = "ewin_omnichannel_core.menu_omnichannel_root";

// Which menu wears which counts. Red: conversations with something the reader
// has not read yet. Once all is read, white: conversations nobody has answered.
const BADGES = {
    "ewin_omnichannel_core.menu_omni_inbox": {
        key: "inbox",
        unread: _t("Conversations nobody has taken, with messages you have not read"),
        total: _t("Conversations nobody has taken, waiting for someone here"),
    },
    "ewin_omnichannel_core.menu_omni_my": {
        key: "mine",
        unread: _t("Your conversations with messages you have not read"),
        total: _t("Your conversations waiting for you"),
    },
};

patch(NavBar.prototype, {
    setup() {
        super.setup();
        this.omniMenuCounters = usePlugin(OmniMenuCountersPlugin);
        // The app on screen changes with a render of the navbar, never
        // without one, so every mount and patch is where it is checked.
        // A badge widens its section, and the navbar decides what falls into
        // the "More" dropdown by measuring those widths — once per menu or
        // systray change, which a count arriving over the bus is not. A patch
        // that moved a count is therefore measured again.
        let measured = null;
        const sync = () => {
            this.omniMenuCounters.setActive(this.currentApp?.xmlid === APP_XMLID);
            const { inbox, mine } = this.omniMenuCounters.counters;
            const counts = `${inbox.unread}/${inbox.total}/${mine.unread}/${mine.total}`;
            if (measured !== null && counts !== measured) {
                this.adapt();
            }
            measured = counts;
        };
        onMounted(sync);
        onPatched(sync);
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
        const { unread, total } = this.omniMenuCounters.counters[badge.key];
        if (unread) {
            return { className: "text-bg-danger", title: badge.unread, count: unread };
        }
        if (total) {
            return { className: "text-bg-secondary", title: badge.total, count: total };
        }
        return null;
    },
});
