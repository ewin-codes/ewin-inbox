/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { OmniSetupIcon } from "./icon";

const MODEL = "omnichannel.extras";
const INBOX_APP = "ewin_omnichannel_core.menu_omnichannel_root";

/** The page of what EWIN can add to the Inbox: each item leads to the site, or to its settings once it is here. */
export class OmniExtras extends Component {
    static template = "ewin_omnichannel_core.Extras";
    static components = { OmniSetupIcon };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ items: [] });
        onWillStart(async () => {
            this.state.items = (await this.orm.call(MODEL, "overview", [])).items;
        });
    }
}

registry.category("actions").add("ewin_omnichannel_core.extras", OmniExtras);

/** The way to that page, in the top bar of the Inbox app, for Inbox administrators unless the settings hide it.
 * Once a module answers customers for the team, its status stands there instead, for every Inbox user: what it
 * does in each channel, with a choice per channel for those who may make it. */
export class OmniExtrasButton extends Component {
    static template = "ewin_omnichannel_core.ExtrasButton";
    static components = { OmniSetupIcon, Dropdown, DropdownItem };
    static props = {};

    setup() {
        this.action = useService("action");
        this.menu = useService("menu");
        this.orm = useService("orm");
        this.state = useState({ inInbox: this.inInbox(), button: false, status: null });
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => {
            this.state.inInbox = this.inInbox();
            this.state.inInbox && this.load();
        });
        onWillStart(() => this.load());
    }

    /** Again when the status is opened: the channels may have changed since. */
    async load() {
        Object.assign(this.state, await this.orm.call(MODEL, "bar", []));
    }

    async choose(row, value) {
        this.state.status = await this.orm.call(MODEL, "status_choose", [row.id, value]);
    }

    choiceLabel(value) {
        return this.state.status.choices.find((choice) => choice[0] === value)?.[1] || "";
    }

    inInbox() {
        return this.menu.getCurrentApp()?.xmlid === INBOX_APP;
    }

    open() {
        this.action.doAction("ewin_omnichannel_core.action_extras", { clearBreadcrumbs: true });
    }
}

registry.category("systray").add("ewin_omnichannel_core.extras", { Component: OmniExtrasButton }, { sequence: 110 });
