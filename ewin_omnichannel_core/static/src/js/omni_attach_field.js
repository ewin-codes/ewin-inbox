/** @odoo-module **/

import { registry } from "@web/core/registry";
import {
    Many2ManyBinaryField,
    many2ManyBinaryField,
} from "@web/views/fields/many2many_binary/many2many_binary_field";

/**
 * Odoo's attachments field, with a paperclip for a button: it sits in the
 * reply card's bottom row beside the templates, and the files picked show
 * as small chips above that row.
 */
export class OmniAttachField extends Many2ManyBinaryField {
    static template = "ewin_omnichannel_core.OmniAttachField";
}

registry.category("fields").add("omni_attach", {
    ...many2ManyBinaryField,
    component: OmniAttachField,
});
