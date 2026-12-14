/** @odoo-module **/

import { Component } from "@odoo/owl";
import { OmniSetupIcon } from "./icon";

/** The steps of a setup window: the steps before the current one carry a check, the line up to it is coloured. */
export class OmniSetupStepper extends Component {
    static template = "ewin_omnichannel_core.OmniSetupStepper";
    static components = { OmniSetupIcon };
    static props = { steps: Array, current: Number };

    stateOf(index) {
        return index < this.props.current ? "is-done" : index === this.props.current ? "is-current" : "";
    }
}
