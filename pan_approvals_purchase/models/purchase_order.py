# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.addons.pan_approvals.models.guard import is_own, own
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command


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

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        # An alternative of Purchase Agreements is for the same approval.
        origin_id = self.env.context.get("origin_po_id")
        if origin_id and "purchase_group_id" in self._fields:
            for line in self.browse(origin_id).order_line:
                orders.order_line.filtered(
                    lambda x, line=line: x.product_id == line.product_id
                )._pan_take_approval(line)
        return orders

    def write(self, vals):
        res = super().write(vals)
        if vals.get("state", "cancel") != "cancel":
            self._pan_check_approved()
        return res

    def _pan_check_approved(self):
        """An order that comes back after it was cancelled: its request can be refused since,
        or ordered again."""
        lines = self.sudo().order_line.pan_approval_line_ids
        if not lines:
            return
        lines.request_id._lock_rows()
        for line in lines:
            if line.request_id.state != "approved":
                raise UserError(
                    self.env._(
                        "%s is not approved any more.", line.request_id.display_name
                    )
                )
            if line._is_twice():
                raise UserError(
                    self.env._(
                        "%(request)s would be ordered twice: %(orders)s.",
                        request=line.request_id.display_name,
                        orders=", ".join(line._live_orders().mapped("name")),
                    )
                )

    def action_merge(self):
        return super(PurchaseOrder, self.with_context(pan_merge=True)).action_merge()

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

    pan_approval_line_ids = fields.Many2many(
        "pan.approval.line",
        "pan_approval_line_purchase_rel",
        "purchase_line_id",
        "approval_line_id",
        "Approved Products",
        readonly=True,
        copy=False,
    )

    def _pan_check_link(self, linked):
        if linked and not is_own(self.env):
            raise AccessError(self.env._("Use Create RFQ to order this."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        self._pan_check_link(lines.sudo().pan_approval_line_ids)
        return lines

    def write(self, vals):
        self._pan_check_link("pan_approval_line_ids" in vals)
        res = super().write(vals)
        if vals.get("product_qty"):
            ordered = self.order_id.filtered(lambda order: order.state == "purchase")
            ordered._pan_check_approved()
        return res

    # Merging orders: what was approved goes along to the line that stays.

    def _pan_take_approval(self, gone):
        own(gone.sudo().pan_approval_line_ids).write(
            {"purchase_line_ids": [Command.link(line.id) for line in self]}
        )

    def _merge_po_line(self, rfq_line):
        res = super()._merge_po_line(rfq_line)
        self._pan_take_approval(rfq_line)
        return res

    def unlink(self):
        # Odoo first adds up the lines with the same product of the order that stays.
        if self.env.context.get("pan_merge"):
            for line in self:
                same = line.order_id.order_line.filtered(
                    lambda x, line=line: (
                        (x.product_id, x.product_uom_id)
                        == (line.product_id, line.product_uom_id)
                    )
                )
                (same - self)[:1]._pan_take_approval(line)
        return super().unlink()
