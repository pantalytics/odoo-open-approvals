// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Activity } from "@mail/core/web/activity";
import { ActivityListPopoverItem } from "@mail/core/web/activity_list_popover_item";

import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";

// A reminder to approve has Approve and Refuse, for the approver only.
const approval = {
    get isApproval() {
        return this.props.activity.activity_category === "pan_approval";
    },
    get canAnswerApproval() {
        const { state, user_id } = this.props.activity;
        return this.isApproval && state !== "done" && user_id?.id === user.userId;
    },
    async answerApproval(method) {
        const { res_model, res_id } = this.props.activity;
        const action = await this.env.services.orm.call(res_model, method, [[res_id]]);
        const refresh = () => this.approvalAnswered();
        if (action?.type) {
            this.env.services.action.doAction(action, { onClose: refresh });
        } else {
            await refresh();
        }
    },
};

function withApproval(target, extension) {
    patch(target, Object.create(null, Object.getOwnPropertyDescriptors(approval)));
    patch(target, extension);
}

withApproval(Activity.prototype, {
    async approvalAnswered() {
        const thread = this.thread;
        this.props.onActivityChanged(thread);
        await this.props.reloadParentView?.();
        await thread.fetchNewMessages();
    },
});

withApproval(ActivityListPopoverItem.prototype, {
    get hasCancelButton() {
        return !this.isApproval && super.hasCancelButton;
    },
    get hasEditButton() {
        return !this.isApproval && super.hasEditButton;
    },
    get hasMarkDoneButton() {
        return !this.isApproval && super.hasMarkDoneButton;
    },
    approvalAnswered() {
        this.props.onActivityChanged?.();
    },
});
