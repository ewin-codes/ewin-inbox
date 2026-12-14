/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { OmniSetupIcon } from "./icon";

/**
 * A block that opens on a click: "link" is a line of text with a chevron in front (details under a step),
 * "card" is a grey row with an icon, a title, a line under it and a chevron at the end (advanced settings).
 */
export class OmniSetupDisclosure extends Component {
    static template = "ewin_omnichannel_core.OmniSetupDisclosure";
    static components = { OmniSetupIcon };
    static props = {
        title: String,
        subtitle: { type: String, optional: true },
        icon: { type: String, optional: true },
        variant: { type: String, optional: true },
        slots: Object,
    };
    static defaultProps = { variant: "link" };

    setup() {
        this.state = useState({ open: false });
    }

    toggle() {
        this.state.open = !this.state.open;
    }
}
