/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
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

/** The way to that page, in the top bar of the Inbox app; Inbox administrators see it unless the settings hide it. */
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
