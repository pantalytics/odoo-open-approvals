# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict

from odoo import api, fields, models
from odoo.addons.pan_approvals.models.guard import is_own, own
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command


class PanApprovalType(models.Model):
    _inherit = "pan.approval.type"

    creates_order = fields.Boolean("Create RFQs", tracking=True)


class PanApprovalLine(models.Model):
    _inherit = "pan.approval.line"

    vendor_id = fields.Many2one(
        "res.partner",
        "Vendor",
        compute="_compute_vendor_id",
        store=True,
        readonly=False,
        ondelete="restrict",
        check_company=True,
    )
    purchase_line_id = fields.Many2one(
        "purchase.order.line",
        "Order Line",
        readonly=True,
        copy=False,
        index="btree_not_null",
        ondelete="set null",
    )

    @api.depends("product_id")
    def _compute_vendor_id(self):
        for line in self:
            if not line.product_id:
                line.vendor_id = False
                continue
            product = line.product_id.with_company(line.company_id or self.env.company)
            seller = product._select_seller(quantity=line.quantity, uom_id=line.uom_id)
            line.vendor_id = seller.partner_id

    def _check_order_line(self, vals):
        if vals.get("purchase_line_id") and not is_own(self.env):
            raise AccessError(self.env._("Use Create RFQ to order this."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines.sudo():
            self._check_order_line({"purchase_line_id": line.purchase_line_id})
        return lines

    def write(self, vals):
        self._check_order_line(vals)
        return super().write(vals)


class PanApprovalRequest(models.Model):
    _inherit = "pan.approval.request"

    creates_order = fields.Boolean(related="type_id.creates_order")
    to_order = fields.Boolean(compute="_compute_orders", search="_search_to_order")
    order_count = fields.Integer("Purchase Orders", compute="_compute_orders")

    @api.depends("state", "line_ids.purchase_line_id.state")
    def _compute_orders(self):
        for request in self:
            request.order_count = len(request._orders())
            request.to_order = (
                request.state == "approved"
                and request.creates_order
                and bool(request._lines_to_order())
            )

    def _search_to_order(self, operator, value):
        if operator != "in" or list(value) != [True]:
            return NotImplemented
        return [
            ("state", "=", "approved"),
            ("type_id.creates_order", "=", True),
            (
                "line_ids",
                "any",
                [
                    "|",
                    ("purchase_line_id", "=", False),
                    ("purchase_line_id.order_id.state", "=", "cancel"),
                ],
            ),
        ]

    def _orders(self):
        return self.sudo().line_ids.purchase_line_id.order_id

    def _lines_to_order(self):
        return self.sudo().line_ids.filtered(
            lambda line: line.purchase_line_id.order_id.state in (False, "cancel")
        )

    def _check_not_used(self):
        super()._check_not_used()
        for request in self:
            orders = request._orders().filtered(lambda o: o.state != "cancel")
            if orders:
                raise UserError(
                    self.env._(
                        "%(request)s was ordered. Cancel %(orders)s first.",
                        request=request.display_name,
                        orders=", ".join(orders.mapped("name")),
                    )
                )

    def _check_complete(self):
        if self.type_id.sudo().creates_order and any(
            not line.product_id for line in self.line_ids
        ):
            raise UserError(self.env._("Choose a product on every line."))
        return super()._check_complete()

    def action_create_order(self):
        """The vendor is asked for when a product has none."""
        self.ensure_one()
        if self.to_order and any(not line.vendor_id for line in self._lines_to_order()):
            self._check_can_order()
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Create RFQ"),
                "res_model": "pan.approval.order",
                "view_mode": "form",
                "target": "new",
                "context": {"default_request_id": self.id},
            }
        return self._create_orders()

    def _check_can_order(self):
        self.check_access("read")
        self.env["purchase.order"].check_access("create")
        self._check_state("approved")
        if not self.type_id.sudo().creates_order:
            raise UserError(self.env._("This approval type does not create orders."))

    def _create_orders(self, vendor=None):
        """One request for quotation per vendor, as the user who asks for it."""
        self.ensure_one()
        self._take()
        self._check_can_order()
        lines_by_vendor = defaultdict(self.env["pan.approval.line"].sudo().browse)
        for line in self._lines_to_order():
            lines_by_vendor[line.vendor_id or vendor or self.env["res.partner"]] |= line
        if not all(lines_by_vendor):
            raise UserError(self.env._("Choose a vendor."))
        orders = self.env["purchase.order"].with_company(self.company_id)
        for partner, lines in lines_by_vendor.items():
            order = orders.create(
                {
                    "partner_id": partner.id,
                    "company_id": self.company_id.id,
                    "origin": self.number or self.name,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": line.product_id.id,
                                "name": line.name,
                                "product_qty": line.quantity,
                                "product_uom_id": line.uom_id.id,
                            }
                        )
                        for line in lines
                    ],
                }
            )
            orders += order
            for line, order_line in zip(lines, order.order_line):
                own(line).purchase_line_id = order_line.id
        if orders:
            text = self.env._("Ordered: %s", ", ".join(orders.mapped("name")))
            self._log({self.id: text})
        return self.action_view_orders()

    def action_view_orders(self):
        self.ensure_one()
        self.check_access("read")
        orders = self._orders()
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Purchase Orders"),
            "res_model": "purchase.order",
            "view_mode": "list,form",
            "domain": [("id", "in", orders.ids)],
        }
        if len(orders) == 1:
            action.update(view_mode="form", res_id=orders.id)
        return action
