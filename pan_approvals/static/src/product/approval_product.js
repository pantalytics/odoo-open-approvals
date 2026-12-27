// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { registry } from "@web/core/registry";
import { buildM2OFieldDescription, Many2OneField } from "@web/views/fields/many2one/many2one_field";

import { xml } from "@odoo/owl";

// Something that is no product yet: what was typed in Product becomes the Description, or it
// would be gone with the line.
export class ApprovalProductField extends Many2OneField {
    static template = xml`
        <div class="d-contents" t-on-input="(ev) => this.input.typed = ev.target.value.trim()"
            t-on-focusout="keepTyped" t-on-keydown="onKeydown">
            <Many2One t-props="m2oProps"/>
        </div>`;

    // An object: what the template reads m2oProps from is not the component itself.
    input = { typed: "" };

    get m2oProps() {
        const { input } = this;
        const props = super.m2oProps;
        return {
            ...props,
            update: (value, options) => {
                input.typed = "";
                return props.update(value, options);
            },
        };
    }
    onKeydown(ev) {
        if (ev.key === "Escape") {
            this.input.typed = "";
        } else if (ev.key === "Enter") {
            this.keepTyped(ev); // the list leaves the line before the field does
        }
    }
    keepTyped(ev) {
        const { props } = this;
        const { typed } = this.input;
        this.input.typed = "";
        if (typed && !props.record.data[props.name] && !props.record.data.name) {
            props.record.update({ name: typed });
            ev.target.value = ""; // or it would look like a product until the line is left
        }
    }
}

registry.category("fields").add("pan_approval_product", {
    ...buildM2OFieldDescription(ApprovalProductField),
});
