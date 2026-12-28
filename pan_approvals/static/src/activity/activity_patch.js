// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Activity } from "@mail/core/web/activity";
import { ActivityListPopoverItem } from "@mail/core/web/activity_list_popover_item";

import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";

// A reminder to approve has Approve and Refuse, for the approver only. The server gives the
// round of a reminder only: an activity of the same type without an answer behind it has none.
const approval = {
    get isApproval() {
        return Boolean(this.props.activity.pan_submit_round);
    },
    get canAnswerApproval() {
        const { state, user_id } = this.props.activity;
        return this.isApproval && state !== "done" && user_id?.id === user.userId;
    },
    async answerApproval(method) {
        const { res_model, res_id, pan_submit_round } = this.props.activity;
        // Next to the form it is about what the form shows, which can be older.
        const { data, resId, resModel } = this.env.model?.root || {};
        const shown = resModel === res_model && resId === res_id;
        const round = shown ? data.submit_round : pan_submit_round;
        const action = await this.env.services.orm.call(res_model, method, [[res_id]], {
            context: { pan_submit_rounds: [[res_id, round]] },
        });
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
