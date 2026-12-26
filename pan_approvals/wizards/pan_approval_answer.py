# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.addons.pan_approvals.models.pan_approval_request import MANAGER


class PanApprovalRefuse(models.TransientModel):
    """Asks for the reason. The request checks who refuses."""

    _name = "pan.approval.refuse"
    _description = "Refuse Requests"

    request_ids = fields.Many2many("pan.approval.request", required=True)
    reason = fields.Text(required=True)

    def action_refuse(self):
        self.ensure_one()
        changed = self.request_ids._answer("refused", self.reason)
        return changed or {"type": "ir.actions.act_window_close"}


class PanApprovalDelegate(models.TransientModel):
    """Asks who answers instead of whom. The request checks who delegates."""

    _name = "pan.approval.delegate"
    _description = "Delegate an Approval"

    request_id = fields.Many2one("pan.approval.request", required=True)
    company_id = fields.Many2one(related="request_id.company_id")
    old_user_ids = fields.Many2many(
        "res.users", compute="_compute_old_user_ids", context={"active_test": False}
    )
    old_user_id = fields.Many2one(
        "res.users",
        "Approver",
        required=True,
        compute="_compute_old_user_id",
        store=True,
        readonly=False,
        domain="[('id', 'in', old_user_ids)]",
        context={"active_test": False},
    )
    new_user_id = fields.Many2one(
        "res.users",
        "New Approver",
        required=True,
        domain="[('share', '=', False), ('company_ids', 'in', company_id)]",
    )
    reason = fields.Char(required=True)

    @api.depends("request_id")
    def _compute_old_user_ids(self):
        for wizard in self:
            users = wizard.request_id.approver_ids.filtered(
                lambda a: a.state in ("pending", "waiting")
            ).user_id
            manager = self.env.user.has_group(MANAGER)
            wizard.old_user_ids = users if manager else users & self.env.user

    @api.depends("old_user_ids")
    def _compute_old_user_id(self):
        for wizard in self:
            users = wizard.old_user_ids
            gone = users.filtered(lambda u: not u.sudo().active)
            wizard.old_user_id = (users & self.env.user or gone or users)[:1]

    def action_delegate(self):
        self.ensure_one()
        self.request_id._delegate(self.old_user_id, self.new_user_id, self.reason)
        if self.request_id.has_access("read"):
            return {"type": "ir.actions.act_window_close"}
        # Who gave away their own answer does not read the request any more.
        action = self.env["ir.actions.actions"]._for_xml_id(
            "pan_approvals.pan_approval_request_action_to_approve"
        )
        return {**action, "target": "main"}
