/** @odoo-module **/

import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";

/** The Channels page: the channels EWIN connects on request come last, under their own title. */
export class OmniSetupChannelsRenderer extends KanbanRenderer {
    static template = "ewin_omnichannel_core.SetupChannelsRenderer";

    /** Whether the title goes before this card: the first card on request after one that is not. */
    startsExtras(record) {
        const records = this.props.list.records;
        const index = records.indexOf(record);
        return record.data.setup_kind === "contact" && index > 0 && records[index - 1].data.setup_kind !== "contact";
    }
}

registry.category("views").add("omni_setup_channels", { ...kanbanView, Renderer: OmniSetupChannelsRenderer });
