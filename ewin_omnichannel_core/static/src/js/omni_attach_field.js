import { registry } from "@web/core/registry";
import {
    Many2ManyBinaryField,
    many2ManyBinaryField,
} from "@web/views/fields/many2many_binary/many2many_binary_field";
import { Many2XBinary } from "@web/views/fields/many2x_binary/many2x_binary";

/** Odoo's upload block, with a paperclip for a button. */
export class OmniMany2XBinary extends Many2XBinary {
    static template = "ewin_omnichannel_core.OmniMany2XBinary";
}

/**
 * Odoo's attachments field, with a paperclip for a button: it sits in the
 * reply card's bottom row beside the templates, and the files picked show
 * as small chips above that row.
 */
export class OmniAttachField extends Many2ManyBinaryField {
    static components = { ...Many2ManyBinaryField.components, Many2XBinary: OmniMany2XBinary };
}

registry.category("fields").add("omni_attach", {
    ...many2ManyBinaryField,
    component: OmniAttachField,
});
