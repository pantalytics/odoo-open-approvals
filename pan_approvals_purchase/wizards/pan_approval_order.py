# Copyright 2026 Pantalytics B.V.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class PanApprovalOrder(models.TransientModel):
    """Asks for the vendor of the products that have none."""

    _name = "pan.approval.order"
    _description = "Order an Approved Request"

    request_id = fields.Many2one("pan.approval.request", required=True)
    company_id = fields.Many2one(related="request_id.company_id")
    vendor_id = fields.Many2one(
        "res.partner",
        "Vendor",
        required=True,
        domain="[('company_id', 'in', [company_id, False])]",
        context={"res_partner_search_mode": "supplier"},
    )

    def action_create_order(self):
        self.ensure_one()
        return self.request_id._create_orders(self.vendor_id)
