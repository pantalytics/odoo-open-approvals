# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.fields import Command


class PanApprovalOrder(models.TransientModel):
    """Asks for the products and vendors that the request does not have."""

    _name = "pan.approval.order"
    _description = "Order an Approved Request"

    request_id = fields.Many2one("pan.approval.request", required=True)
    line_ids = fields.One2many(
        "pan.approval.order.line",
        "wizard_id",
        compute="_compute_line_ids",
        store=True,
        readonly=False,
    )

    @api.depends("request_id")
    def _compute_line_ids(self):
        for wizard in self:
            wizard.request_id.check_access("read")
            wizard.line_ids = [
                Command.clear(),
                *[
                    Command.create({"line_id": line.id})
                    for line in wizard.request_id._lines_to_order()
                    if not (line.product_id and line.vendor_id)
                ],
            ]

    def action_create_order(self):
        self.ensure_one()
        return self.request_id._create_orders(self.line_ids)


class PanApprovalOrderLine(models.TransientModel):
    _name = "pan.approval.order.line"
    _description = "Product to Order"

    wizard_id = fields.Many2one("pan.approval.order", required=True, ondelete="cascade")
    line_id = fields.Many2one("pan.approval.line", required=True, ondelete="cascade")
    company_id = fields.Many2one(related="line_id.company_id", related_sudo=False)
    name = fields.Text(related="line_id.name", related_sudo=False)
    quantity = fields.Float(related="line_id.quantity", related_sudo=False)
    leave_out = fields.Boolean(
        help="Not in this order. The request stays under To Order."
    )
    has_product = fields.Boolean(compute="_compute_approved")
    has_vendor = fields.Boolean(compute="_compute_approved")
    product_id = fields.Many2one(
        "product.product",
        "Product",
        compute="_compute_product_id",
        store=True,
        readonly=False,
        domain="[('company_id', 'in', [company_id, False])]",
    )
    vendor_id = fields.Many2one(
        "res.partner",
        "Vendor",
        compute="_compute_vendor_id",
        store=True,
        readonly=False,
        domain="[('company_id', 'in', [company_id, False])]",
        context={"res_partner_search_mode": "supplier"},
    )

    @api.depends("line_id")
    def _compute_approved(self):
        for line in self:
            line.has_product = bool(line.line_id.product_id)
            line.has_vendor = bool(line.line_id.vendor_id)

    @api.depends("line_id")
    def _compute_product_id(self):
        for line in self:
            line.product_id = line.line_id.product_id or line.product_id

    @api.depends("line_id", "product_id")
    def _compute_vendor_id(self):
        for line in self:
            vendor = line.line_id.vendor_id
            if line.product_id and not vendor:
                product = line.product_id.with_company(line.company_id)
                vendor = product._select_seller(quantity=line.quantity).partner_id
            line.vendor_id = vendor or line.vendor_id
