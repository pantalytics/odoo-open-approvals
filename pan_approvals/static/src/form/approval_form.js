// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { registry } from "@web/core/registry";
import { useBus } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

// Odoo saves a new record when the page closes or is hidden, touched or not, as long as nothing required is
// empty. The subject starts as the type, so only looking at a type would leave a draft.
export class ApprovalFormController extends FormController {
    setup() {
        super.setup();
        this.isTyping = false;
        useBus(this.model.bus, "FIELD_IS_DIRTY", (ev) => (this.isTyping = ev.detail));
    }
    get isUntouched() {
        const { isNew, dirty } = this.model.root;
        return isNew && !dirty && !this.isTyping;
    }
    async beforeUnload(ev) {
        if (!this.isUntouched) {
            return super.beforeUnload(ev);
        }
    }
    beforeVisibilityChange() {
        if (!this.isUntouched) {
            return super.beforeVisibilityChange();
        }
    }
}

registry.category("views").add("pan_approval_form", {
    ...formView,
    Controller: ApprovalFormController,
});
