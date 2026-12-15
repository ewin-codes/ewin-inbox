/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { OmniSetupIcon } from "./icon";

const MODEL = "omnichannel.extras";
const INBOX_APP = "ewin_omnichannel_core.menu_omnichannel_root";
const BUTTON_CHANGED = "OMNI-EXTRAS:BUTTON-CHANGED";

/** The page of what EWIN can add to the Inbox: each item leads to the site, or to its settings once it is here. */
export class OmniExtras extends Component {
    static template = "ewin_omnichannel_core.Extras";
    static components = { OmniSetupIcon };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ items: [], buttonVisible: true });
        onWillStart(async () => {
            const { items, button_visible } = await this.orm.call(MODEL, "overview", []);
            Object.assign(this.state, { items, buttonVisible: button_visible });
        });
    }

    async toggleButton(ev) {
        this.state.buttonVisible = await this.orm.call(MODEL, "set_button_visible", [ev.target.checked]);
        this.env.bus.trigger(BUTTON_CHANGED, this.state.buttonVisible);
    }
}

registry.category("actions").add("ewin_omnichannel_core.extras", OmniExtras);

/** The way to that page, in the top bar of the Inbox app; Inbox administrators see it until one of them hides it. */
export class OmniExtrasButton extends Component {
    static template = "ewin_omnichannel_core.ExtrasButton";
    static components = { OmniSetupIcon };
    static props = {};

    setup() {
        this.action = useService("action");
        this.menu = useService("menu");
        const orm = useService("orm");
        this.state = useState({ inInbox: this.inInbox(), visible: false });
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => {
            this.state.inInbox = this.inInbox();
        });
        useBus(this.env.bus, BUTTON_CHANGED, (ev) => {
            this.state.visible = ev.detail;
        });
        onWillStart(async () => {
            this.state.visible = await orm.call(MODEL, "button_visible", []);
        });
    }

    inInbox() {
        return this.menu.getCurrentApp()?.xmlid === INBOX_APP;
    }

    open() {
        this.action.doAction("ewin_omnichannel_core.action_extras", { clearBreadcrumbs: true });
    }
}

registry.category("systray").add("ewin_omnichannel_core.extras", { Component: OmniExtrasButton }, { sequence: 110 });
