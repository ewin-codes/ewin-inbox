import { Component, proxy, t, useProps } from "@odoo/owl";
import { OmniSetupIcon } from "./icon";

/**
 * A block that opens on a click: "link" is a line of text with a chevron in front (details under a step),
 * "card" is a grey row with an icon, a title, a line under it and a chevron at the end (advanced settings).
 */
export class OmniSetupDisclosure extends Component {
    static template = "ewin_omnichannel_core.OmniSetupDisclosure";
    static components = { OmniSetupIcon };
    props = useProps({
        title: t.string(),
        subtitle: t.string().optional(),
        icon: t.string().optional(),
        variant: t.string().optional("link"),
        slots: t.object().optional(),
    });

    setup() {
        this.state = proxy({ open: false });
    }

    toggle() {
        this.state.open = !this.state.open;
    }
}
