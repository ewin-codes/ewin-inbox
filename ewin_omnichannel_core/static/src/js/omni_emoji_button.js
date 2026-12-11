/** @odoo-module **/

import { Component, useRef } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useEmojiPicker } from "@web/core/emoji_picker/emoji_picker";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

/**
 * The smile beside the paperclip: Odoo's emoji picker, and the picked emoji
 * goes into the reply where the caret is.
 */
export class OmniEmojiButton extends Component {
    static template = "ewin_omnichannel_core.OmniEmojiButton";
    static props = { ...standardWidgetProps };

    setup() {
        this.buttonRef = useRef("button");
        useEmojiPicker(this.buttonRef, {
            onSelect: (emoji) =>
                this.env.bus.trigger("OMNI:INSERT_TEXT", {
                    resId: this.props.record.resId,
                    text: emoji,
                }),
        });
    }
}

registry.category("view_widgets").add("omni_emoji", { component: OmniEmojiButton });
