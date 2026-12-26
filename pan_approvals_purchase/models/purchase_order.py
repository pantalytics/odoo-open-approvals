# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    pan_approval_count = fields.Integer(
        "Approval Requests", compute="_compute_pan_approval_count"
    )

    def _pan_approval_requests(self):
        return self.order_line.pan_approval_line_ids.request_id

    @api.depends("order_line.pan_approval_line_ids")
    def _compute_pan_approval_count(self):
        for order in self:
            order.pan_approval_count = len(order._pan_approval_requests())

    def action_pan_view_approvals(self):
        self.ensure_one()
        requests = self._pan_approval_requests()
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Approval Requests"),
            "res_model": "pan.approval.request",
            "view_mode": "list,form",
            "domain": [("id", "in", requests.ids)],
        }
        if len(requests) == 1:
            action.update(view_mode="form", res_id=requests.id)
        return action


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    pan_approval_line_ids = fields.One2many(
        "pan.approval.line", "purchase_line_id", "Approved Products", copy=False
    )
