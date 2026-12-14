import { Component, t, useProps } from "@odoo/owl";
import { OmniSetupIcon } from "./icon";

/** The steps of a setup window: the steps before the current one carry a check, the line up to it is coloured. */
export class OmniSetupStepper extends Component {
    static template = "ewin_omnichannel_core.OmniSetupStepper";
    static components = { OmniSetupIcon };
    props = useProps({ steps: t.array(), current: t.number() });

    stateOf(index) {
        return index < this.props.current ? "is-done" : index === this.props.current ? "is-current" : "";
    }
}
