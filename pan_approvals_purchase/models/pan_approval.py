# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict

from markupsafe import Markup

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
    # Every order line that was made for it, also of a cancelled order. At most one is ordered.
    purchase_line_ids = fields.Many2many(
        "purchase.order.line",
        "pan_approval_line_purchase_rel",
        "approval_line_id",
        "purchase_line_id",
        "Order Lines",
        readonly=True,
        copy=False,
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

    def _live_orders(self):
        orders = self.sudo().purchase_line_ids.order_id
        return orders.filtered(lambda order: order.state != "cancel")

    def _is_twice(self):
        """Alternatives wait next to each other until one of them is ordered. The lines that
        were not chosen from them have no quantity."""
        orders = self._live_orders()
        if len(orders) > 1 and "purchase_group_id" in orders._fields:
            ordered = self.sudo().purchase_line_ids.filtered(
                lambda x: x.state == "purchase" and x.product_qty
            )
            group = orders.purchase_group_id
            together = len(group) == 1 and group.order_ids >= orders
            return not together or len(ordered.order_id) > 1
        return len(orders) > 1

    def _check_order_lines(self, linked):
        if linked and not is_own(self.env):
            raise AccessError(self.env._("Use Create RFQ to order this."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        self._check_order_lines(lines.sudo().purchase_line_ids)
        return lines

    def write(self, vals):
        self._check_order_lines("purchase_line_ids" in vals)
        return super().write(vals)


class PanApprovalRequest(models.Model):
    _inherit = "pan.approval.request"

    creates_order = fields.Boolean(related="type_id.creates_order")
    to_order = fields.Boolean(compute="_compute_orders", search="_search_to_order")
    order_count = fields.Integer("Purchase Orders", compute="_compute_orders")

    @api.depends("state", "line_ids.purchase_line_ids.state")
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
                    (
                        "purchase_line_ids",
                        "not any",
                        [("order_id.state", "!=", "cancel")],
                    )
                ],
            ),
        ]

    def _orders(self):
        return self.line_ids._live_orders()

    def _lines_to_order(self):
        return self.sudo().line_ids.filtered(lambda line: not line._live_orders())

    def _check_not_used(self):
        super()._check_not_used()
        for request in self:
            if orders := request._orders():
                raise UserError(
                    self.env._(
                        "%(request)s was ordered. Cancel %(orders)s first.",
                        request=request.display_name,
                        orders=", ".join(orders.mapped("name")),
                    )
                )

    def action_create_order(self):
        """Asks for the product of what was only described, and for a vendor where there is none."""
        self.ensure_one()
        if self.to_order and not all(
            line.product_id and line.vendor_id for line in self._lines_to_order()
        ):
            self._check_can_order()
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Create RFQ"),
                "res_model": "pan.approval.order",
                "view_mode": "form",
                "views": [(False, "form")],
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

    def _create_orders(self, choices=()):
        """One request for quotation per vendor, as the user who asks for it. The choices give
        a line the product or the vendor it does not have, never another one, or leave it out:
        then it waits for a next order."""
        self.ensure_one()
        self._take()
        self._check_can_order()
        chosen = {choice.line_id: choice for choice in choices}
        by_vendor = defaultdict(list)
        left_out = self.env["pan.approval.line"]
        for line in self._lines_to_order():
            choice = chosen.get(line, self.env["pan.approval.order.line"])
            if choice.leave_out:
                left_out += line
                continue
            product = line.product_id or choice.product_id
            vendor = line.vendor_id or choice.vendor_id
            if not (product and vendor):
                raise UserError(
                    self.env._("Choose a product and a vendor for %s.", line.name)
                )
            by_vendor[vendor].append((line, product))
        if left_out and not by_vendor:
            raise UserError(self.env._("Everything is left out: nothing to order."))
        orders = self.env["purchase.order"]
        for partner, found in by_vendor.items():
            order = orders.create(
                {
                    "partner_id": partner.id,
                    "company_id": self.company_id.id,
                    "origin": self.number or self.name,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "name": line.name,
                                "product_qty": line.quantity,
                                "product_uom_id": (line.uom_id or product.uom_id).id,
                            }
                        )
                        for line, product in found
                    ],
                }
            )
            orders += order
            for (line, _product), order_line in zip(found, order.order_line):
                own(line).purchase_line_ids = [Command.link(order_line.id)]
        if orders:
            text = self.env._("Ordered: %s", ", ".join(orders.mapped("name")))
            chosen_products = [
                Markup("<br/>%s: %s") % (line.name, product.display_name)
                for found in by_vendor.values()
                for line, product in found
                if not line.product_id
            ]
            if left_out:
                names = ", ".join(line.name or "" for line in left_out)
                waits = self.env._("Left out for now: %s", names)
                chosen_products.append(Markup("<br/>%s") % waits)
            self._log({self.id: Markup("%s") % text + Markup().join(chosen_products)})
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
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", orders.ids)],
        }
        if len(orders) == 1:
            action.update(view_mode="form", views=[(False, "form")], res_id=orders.id)
        return action
