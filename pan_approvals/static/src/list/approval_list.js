// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

// Approve and Refuse above the list say which version of each request was on the screen.
export class ApprovalListController extends ListController {
    setup() {
        super.setup();
        this.orm = useService("orm");
    }
    async beforeExecuteActionButton(clickParams) {
        const context = clickParams.buttonContext;
        if (context) {
            const rounds = new Map(
                this.model.root.selection.map((r) => [r.resId, r.data.submit_round])
            );
            // All pages selected: what was never on the screen is taken as it is now.
            const unseen = context.active_ids.filter((id) => !rounds.has(id));
            if (unseen.length) {
                const model = this.props.resModel;
                for (const r of await this.orm.read(model, unseen, ["submit_round"])) {
                    rounds.set(r.id, r.submit_round);
                }
            }
            context.pan_submit_rounds = [...rounds];
        }
        return super.beforeExecuteActionButton(clickParams);
    }
}

registry.category("views").add("pan_approval_list", {
    ...listView,
    Controller: ApprovalListController,
});
